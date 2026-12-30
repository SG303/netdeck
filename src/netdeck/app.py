"""FastAPI application: core API, module routers and the bundled UI."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import secrets
import sqlite3
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Route

from netdeck import __version__, agent, backup, lifecycle, messages
from netdeck.brand import brand, save_brand
from netdeck.config import Config, bundled_static_dir
from netdeck.core import Core
from netdeck.db import CORE_MIGRATIONS, Database, MigrationSet, newer_modules
from netdeck.events import EventBroker
from netdeck.registry import Module, Service, modules
from netdeck.security import SecurityMiddleware, content_security_policy, script_hashes
from netdeck.settings import Settings

log = logging.getLogger(__name__)

DAILY_CHECK_S = 600

# Set in a database that starts empty: the UI then follows the language of the browser. Without
# it the data is from before there was a choice, and the UI stays German.
LANGUAGE_KEY = "ui.default_language"


class StartupError(RuntimeError):
    pass


def migration_sets(mods: list[Module]) -> list[MigrationSet]:
    return [CORE_MIGRATIONS, *(m.migrations for m in mods if m.migrations)]


def prepare_database(cfg: Config, mods: list[Module]) -> Database:
    """Open the database and migrate it; back up first if there is data to protect."""
    cfg.ensure_dirs()
    existed = cfg.db_path.exists() and cfg.db_path.stat().st_size > 0
    db = Database(cfg.db_path)
    backup.recover_restore(db, cfg)
    sets = migration_sets(mods)
    if newer_modules(db.schema_versions(), sets):
        needed = Settings(db).get(backup.VERSION_KEY) or "a newer version"
        db.close()
        raise StartupError(
            f"The data was last used by netdeck {needed}, which changed the database. This is "
            f"netdeck {__version__}: install {needed} again, or go back to a backup from before "
            "the update with `netdeck restore <file>`. Nothing was changed."
        )
    pending = db.pending_migrations(sets)
    if pending and existed:
        names = ", ".join(f"{m} {s.version}" for m, s in pending)
        try:
            second = _second_location(db)
            backup.create_backup(
                db, cfg, "migration", f"vor Migration ({names})", second_location=second
            )
        except Exception as exc:
            db.close()
            raise StartupError(
                f"Backup before the database migration failed, not starting: {exc}"
            ) from exc
    db.migrate(sets)
    settings = Settings(db)
    if not existed:
        settings.set(LANGUAGE_KEY, "browser")
    if settings.get(backup.VERSION_KEY) != __version__:
        try:
            settings.set(backup.VERSION_KEY, __version__)
        except sqlite3.Error as exc:  # only a note for an older version, no reason to stop
            log.warning("Could not note the version: %s", exc)
    return db


def _second_location(db: Database) -> str:
    try:
        return Settings(db).get("backup.second_location") or ""
    except Exception:  # settings table does not exist before the first migration
        return ""


class SettingsBody(BaseModel):
    second_location: str = Field(default="", max_length=1000)


class AutostartBody(BaseModel):
    enabled: bool


class AgentBody(BaseModel):
    enabled: bool


class AgentWriteBody(BaseModel):
    write: bool


class RestoreBody(BaseModel):
    name: str = Field(max_length=200)


class EmptyBody(BaseModel):
    pass


def create_app(cfg: Config) -> FastAPI:
    mods = modules()
    static_dir = cfg.static_dir or bundled_static_dir()
    broker = EventBroker()
    state: dict = {}

    async def start_services(core: Core) -> dict[str, Service]:
        services: dict[str, Service] = {}
        for module in mods:
            if module.service:
                svc = module.service(core)
                await svc.start()
                services[module.id] = svc
        return services

    async def stop_services(services: dict[str, Service]) -> None:
        for svc in reversed(list(services.values())):
            await svc.stop()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = prepare_database(cfg, mods)
        core = Core(cfg=cfg, db=db, settings=Settings(db), broker=broker)
        state["core"] = core
        app.state.core = core
        app.state.services = await start_services(core)
        daily = asyncio.create_task(_daily_backups(core), name="daily-backups")
        log.info("netdeck %s started, data in %s", __version__, cfg.data_dir)
        try:
            yield
        finally:
            daily.cancel()
            broker.close()
            await agent_endpoint.close()
            await stop_services(app.state.services)
            db.close()
            log.info("netdeck stopped")

    app = FastAPI(
        title="netdeck",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.exception_handler(StarletteHTTPException)
    async def add_code(request: Request, exc: StarletteHTTPException) -> Response:
        code = messages.code(exc.detail) if isinstance(exc.detail, str) else None
        if code is None:
            return await http_exception_handler(request, exc)
        body = {"detail": exc.detail, "code": code}
        return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)

    app.get("/api/brand")(brand)
    app.put("/api/brand")(save_brand)
    app.state.broker = broker
    # Stop token for `netdeck stop`; the CLI's serve() publishes it in the data
    # directory and sets request_exit (see lifecycle.stop_server).
    app.state.shutdown_token = secrets.token_urlsafe(32)
    app.state.request_exit = None
    csp = content_security_policy(script_hashes(static_dir / "index.html"))
    app.add_middleware(SecurityMiddleware, port=cfg.port, extra_hosts=cfg.extra_hosts, csp=csp)

    agent_endpoint = agent.AgentEndpoint(app, cfg, mods)
    app.router.routes.append(Route(agent.PATH, agent_endpoint))

    def core_of(request: Request) -> Core:
        return request.app.state.core

    # Core API -----------------------------------------------------------------

    @app.get("/api/health")
    def health(request: Request) -> JSONResponse:
        """503 when the database does not respond. A restore is work, not a failure."""
        db = core_of(request).db
        ok = db.restoring or db.responds()
        return JSONResponse(
            {"app": "netdeck", "status": "ok" if ok else "error", "version": __version__},
            200 if ok else 503,
        )

    @app.get("/api/modules")
    async def list_modules() -> list[dict]:
        return [m.as_dict() for m in mods]

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        return StreamingResponse(
            broker.stream(),
            media_type="text/event-stream",
            headers={"cache-control": "no-store", "x-accel-buffering": "no"},
        )

    @app.get("/api/system")
    async def system(request: Request) -> dict:
        core = core_of(request)
        last = backup.latest(cfg.backup_dir)
        return {
            "version": __version__,
            "data_dir": str(cfg.data_dir),
            "data_dir_display": _display_path(cfg.data_dir),
            "log_file": str(cfg.log_dir / "netdeck.log"),
            "platform": sys.platform,
            "dev": cfg.dev,
            "autostart": {
                "supported": lifecycle.DESKTOP_SUPPORTED,
                "enabled": lifecycle.autostart_enabled(),
            },
            "agent": {
                "enabled": agent.enabled(cfg),
                "write": agent.may_write(cfg),
                "url": cfg.origin + agent.PATH,
            },
            "backup": {
                "last": backup.as_dict(last) if last else None,
                "keep": backup.KEEP,
                "second_location": _second_location(core.db),
                **backup.status(cfg, _second_location(core.db)),
            },
        }

    @app.put("/api/system/autostart")
    async def autostart(body: AutostartBody) -> dict:
        if not lifecycle.DESKTOP_SUPPORTED:
            raise HTTPException(409, "Autostart gibt es nur unter Windows und Linux.")
        try:
            await asyncio.to_thread(lifecycle.set_autostart, body.enabled)
        except Exception as exc:
            raise HTTPException(500, f"Autostart konnte nicht geändert werden: {exc}") from exc
        return {"enabled": lifecycle.autostart_enabled()}

    @app.put("/api/system/agent")
    async def agent_access(body: AgentBody) -> dict:
        """Turn agent access on (always with a new key, returned once) or off."""
        if body.enabled:
            return {"enabled": True, "write": False, "key": agent.enable(cfg)}
        agent.disable(cfg)
        return {"enabled": False, "write": False, "key": None}

    @app.put("/api/system/agent/write")
    async def agent_writing(body: AgentWriteBody) -> dict:
        """Allow or forbid the current key to change records."""
        if not agent.allow_writing(cfg, body.write):
            raise HTTPException(409, "Zuerst den Zugriff einschalten.")
        return {"enabled": True, "write": body.write, "key": None}

    @app.post("/api/system/open-data-dir")
    async def open_data_dir(body: EmptyBody) -> dict:
        if not lifecycle.DESKTOP_SUPPORTED:
            raise HTTPException(409, "Nur unter Windows und Linux verfügbar.")
        try:
            lifecycle.open_folder(cfg.data_dir)
        except OSError as exc:
            raise HTTPException(500, f"Datenordner konnte nicht geöffnet werden: {exc}") from exc
        return {"ok": True}

    @app.post("/api/system/shutdown", status_code=202)
    async def shutdown(body: EmptyBody, request: Request, background: BackgroundTasks) -> dict:
        token = request.headers.get(lifecycle.TOKEN_HEADER, "").encode()
        if not secrets.compare_digest(token, request.app.state.shutdown_token.encode()):
            raise HTTPException(403, "Invalid stop token")
        if request.app.state.request_exit is None:
            raise HTTPException(409, "This server cannot be stopped this way.")
        log.info("Stop requested")
        background.add_task(request.app.state.request_exit)
        return {"ok": True}

    @app.put("/api/settings/backup")
    async def backup_settings(body: SettingsBody, request: Request) -> dict:
        core = core_of(request)
        location = body.second_location.strip()
        if location:
            try:
                location = str(backup.check_location(location))
            except backup.BackupError as exc:
                raise HTTPException(422, str(exc)) from exc
        core.settings.set("backup.second_location", location)
        return {"second_location": location}

    @app.get("/api/backups")
    async def list_backups() -> list[dict]:
        return [backup.as_dict(b) for b in backup.list_backups(cfg.backup_dir)]

    @app.post("/api/backups", status_code=201)
    async def create_backup(body: EmptyBody, request: Request) -> dict:
        core = core_of(request)
        second = _second_location(core.db)
        try:
            info = await asyncio.to_thread(
                backup.create_backup,
                core.db,
                cfg,
                "manual",
                "",
                second,
            )
        except backup.BackupError as exc:
            broker.publish("core.backups")
            raise HTTPException(422, str(exc)) from exc
        broker.publish("core.backups")
        state = backup.status(cfg, second)["second"]
        return {**backup.as_dict(info), "second_failed": bool(state and state["message"])}

    @app.post("/api/backups/restore")
    async def restore(body: RestoreBody, request: Request) -> dict:
        core = core_of(request)
        path = cfg.backup_dir / Path(body.name).name
        if not path.is_file() or path.name != body.name:
            raise HTTPException(404, "Sicherung nicht gefunden.")
        if core.db.restoring:
            raise HTTPException(409, "Wiederherstellung läuft bereits.")
        core.db.restoring = True
        try:
            await stop_services(request.app.state.services)
            sets = migration_sets(mods)
            await asyncio.to_thread(backup.restore_backup, core.db, cfg, path, sets)
            core.db.migrate(sets)
            core.settings.set(backup.VERSION_KEY, __version__)
        except backup.BackupError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            core.db.restoring = False
            request.app.state.services = await start_services(core)
        broker.publish("core.restored")
        return {"ok": True}

    for module in mods:
        if module.router:
            app.include_router(module.router)

    # Bundled UI -----------------------------------------------------------------

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def api_not_found(rest: str) -> JSONResponse:
        return JSONResponse({"detail": "Not found"}, status_code=404)

    @app.get("/{path:path}")
    async def ui(path: str, request: Request):
        if not (static_dir / "index.html").exists():
            return PlainTextResponse(
                "The UI is not built. Run `npm run build` in frontend/.", status_code=503
            )
        # Resolve first, then require the result to stay inside the UI directory.
        root = os.path.realpath(static_dir)
        resolved = os.path.realpath(os.path.join(root, path))
        if resolved == root or resolved.startswith(root + os.sep):
            candidate = Path(resolved)
            if candidate.is_dir() and (candidate / "index.html").is_file():
                candidate = candidate / "index.html"
            if candidate == Path(root) / "index.html":
                return entry_page(request)
            if candidate.is_file():
                return FileResponse(candidate, headers=_cache_headers(path))
            # Agents probe /.well-known/ for a sign-in, which netdeck does not have.
            if path.startswith(("apps/", "_app/", ".well-known/")) or Path(path).suffix:
                return PlainTextResponse("Not found", status_code=404)
        return entry_page(request)

    def entry_page(request: Request) -> HTMLResponse:
        html = (static_dir / "index.html").read_text(encoding="utf-8")
        default = core_of(request).settings.get(LANGUAGE_KEY)
        if default:
            html = html.replace("<html ", f'<html data-language="{default}" ', 1)
        return HTMLResponse(html, headers={"cache-control": "no-cache"})

    return app


def _cache_headers(path: str) -> dict[str, str]:
    if path.startswith("_app/immutable/"):
        return {"cache-control": "public, max-age=31536000, immutable"}
    return {"cache-control": "no-cache"}


def _display_path(path: Path) -> str:
    local = os.environ.get("LOCALAPPDATA")
    if sys.platform == "win32" and local and str(path).lower().startswith(local.lower()):
        return "%LOCALAPPDATA%" + str(path)[len(local) :]
    home = str(Path.home())
    if str(path).startswith(home):
        return "~" + str(path)[len(home) :]
    return str(path)


async def _daily_backups(core: Core) -> None:
    """Create a daily backup while netdeck runs."""
    while True:
        try:
            last = backup.latest(core.cfg.backup_dir, "daily")
            due = last is None or (
                datetime.fromisoformat(last.created_at) < datetime.now(UTC) - timedelta(days=1)
                if last.created_at
                else True
            )
            if due:
                await asyncio.to_thread(
                    backup.create_backup,
                    core.db,
                    core.cfg,
                    "daily",
                    "",
                    core.settings.get("backup.second_location") or "",
                )
                core.broker.publish("core.backups")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Daily backup failed")
            core.broker.publish("core.backups")
        await asyncio.sleep(DAILY_CHECK_S)
