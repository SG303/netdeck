"""Command line: launcher, server, setup, stop, update and restore."""

from __future__ import annotations

import argparse
import asyncio
import logging
import logging.handlers
import socket
import sys
from pathlib import Path

from netdeck import __version__, backup, lifecycle
from netdeck.config import PORT, Config, default_data_dir, standard_data_dir

log = logging.getLogger("netdeck")


def setup_logging(cfg: Config, console: bool) -> None:
    cfg.log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        cfg.log_dir / "netdeck.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if console and sys.stderr is not None:
        stream = logging.StreamHandler()
        stream.setFormatter(fmt)
        root.addHandler(stream)


def _sockets(cfg: Config) -> list[socket.socket]:
    sockets = []
    for host in cfg.bind_hosts:
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if family == socket.AF_INET6:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        try:
            sock.bind((host, cfg.port))
        except OSError as exc:
            sock.close()
            if family == socket.AF_INET6 and sockets:
                log.warning("IPv6 loopback not available (%s); listening on IPv4 only", exc)
                continue
            raise
        sock.listen(128)
        sock.set_inheritable(True)
        sockets.append(sock)
    return sockets


def server_config(app):
    import uvicorn
    from uvicorn.protocols.http.auto import AutoHTTPProtocol

    class Protocol(AutoHTTPProtocol):
        def connection_made(self, transport) -> None:
            # asyncio leaves TCP_NODELAY off here, so small answers would wait for
            # a delayed ACK. On Windows only the connection itself can set it.
            sock = transport.get_extra_info("socket")
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            super().connection_made(transport)

    return uvicorn.Config(
        app,
        http=Protocol,
        log_config=None,
        access_log=False,
        timeout_graceful_shutdown=3,
        proxy_headers=False,
        server_header=False,
    )


def serve(cfg: Config, open_browser: bool) -> int:
    import uvicorn

    from netdeck.app import create_app

    if lifecycle.is_running(cfg.port):
        log.info("netdeck is already running")
        if open_browser:
            lifecycle.open_app(cfg.port)
        return 0
    try:
        sockets = _sockets(cfg)
    except OSError as exc:
        log.error("Port %d is in use by another program: %s", cfg.port, exc)
        return 1
    app = create_app(cfg)

    class Server(uvicorn.Server):
        def handle_exit(self, sig, frame) -> None:
            # End the open event streams first, so shutdown does not wait for them.
            app.state.broker.close()
            super().handle_exit(sig, frame)

    server = Server(server_config(app))
    token = app.state.shutdown_token

    def request_exit() -> None:
        app.state.broker.close()
        server.should_exit = True

    app.state.request_exit = request_exit

    async def when_ready() -> None:
        while not server.started:
            await asyncio.sleep(0.1)
        # Only a server that answers publishes its stop token (netdeck stop).
        lifecycle.write_runtime(cfg.data_dir, cfg.port, token)
        if open_browser:
            lifecycle.open_app(cfg.port)

    async def run() -> None:
        ready = asyncio.create_task(when_ready())
        await server.serve(sockets=sockets)
        ready.cancel()

    try:
        asyncio.run(run())
    finally:
        lifecycle.remove_runtime(cfg.data_dir, token)
    return 0 if server.started else 1


def app_path(value: str) -> str:
    if (
        not value.startswith("/")
        or value.startswith("//")
        or any(c in value for c in "@\\:")
        or not value.isprintable()
    ):
        raise argparse.ArgumentTypeError("expected a local application path")
    return value


def launch(cfg: Config, path: str = "/") -> int:
    """Open the app; start the server in the background first if needed."""
    if not lifecycle.is_running(cfg.port):
        lifecycle.spawn_server(["--data-dir", str(cfg.data_dir)])
        if not lifecycle.wait_until_running(cfg.port):
            log.error("netdeck did not start; see %s", cfg.log_dir / "netdeck.log")
            return 1
    lifecycle.open_app(cfg.port, path)
    return 0


def stop(cfg: Config) -> int:
    try:
        stopped = lifecycle.stop_server(cfg.data_dir)
    except lifecycle.StopError as exc:
        print(exc)
        return 1
    print("netdeck stopped." if stopped else "netdeck is not running.")
    return 0


def restore(cfg: Config, file: Path) -> int:
    from netdeck.app import migration_sets
    from netdeck.db import Database
    from netdeck.registry import modules

    if lifecycle.is_running(cfg.port):
        print("netdeck is running. Stop it first or restore from the settings page.")
        return 1
    if not file.is_file():
        print(f"File not found: {file}")
        return 1
    # Restore verifies the input and snapshots the live state before replacement.
    # Only the restored database needs migration.
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    try:
        backup.recover_restore(db, cfg)
        backup.restore_backup(db, cfg, file, migration_sets(modules()))
        db.migrate(migration_sets(modules()))
    except backup.BackupError as exc:
        print(f"Restore failed: {exc}")
        return 1
    finally:
        db.close()
    print(f"Restored {file}")
    return 0


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return a.samefile(b)  # also with other case, short names or links
    except OSError:
        return a == b


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="netdeck", description="Network engineering cockpit")
    parser.add_argument("--version", action="version", version=f"netdeck {__version__}")
    parser.add_argument("--data-dir", type=Path, default=None, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")

    p_open = sub.add_parser("open", help="open the app, starting the server if needed (default)")

    p_open.add_argument("path", nargs="?", type=app_path, default="/")
    p_serve = sub.add_parser("serve", help="run the server in the foreground")
    p_serve.add_argument("--no-browser", action="store_true", help="do not open the app")
    p_serve.add_argument(
        "--dev",
        action="store_true",
        help="development mode: listen on all interfaces (0.0.0.0) and accept --dev-host names",
    )
    p_serve.add_argument(
        "--dev-host",
        action="append",
        default=[],
        metavar="HOST",
        help="extra host name or IP accepted in development mode (repeatable)",
    )
    p_serve.add_argument("--port", type=int, default=PORT, help="port (development mode only)")
    p_serve.add_argument("--static-dir", type=Path, default=None, help=argparse.SUPPRESS)
    p_serve.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        dest="serve_data_dir",
        help="data directory (default: %%LOCALAPPDATA%%\\netdeck)",
    )

    p_setup = sub.add_parser("setup", help="create the app menu entry (Windows, Linux)")
    group = p_setup.add_mutually_exclusive_group()
    group.add_argument(
        "--autostart",
        dest="autostart",
        action="store_true",
        default=None,
        help="also start netdeck when you sign in",
    )
    group.add_argument("--no-autostart", dest="autostart", action="store_false")

    sub.add_parser("stop", help="stop the running server")

    p_update = sub.add_parser("update", help="install the latest release from GitHub")
    p_update.add_argument("-y", "--yes", action="store_true", help="do not ask before updating")

    p_restore = sub.add_parser("restore", help="restore a backup file (server must be stopped)")
    p_restore.add_argument("file", type=Path)

    args = parser.parse_args(argv)
    data_dir = getattr(args, "serve_data_dir", None) or args.data_dir or default_data_dir()
    cfg = Config(data_dir=Path(data_dir).resolve())
    command = args.command or "open"

    if command == "serve":
        if (args.port != PORT or args.dev_host) and not args.dev:
            parser.error("--port and --dev-host need --dev")
        if args.dev:
            # Everyone in the network can reach development mode without a login.
            given = getattr(args, "serve_data_dir", None) or args.data_dir
            real = [d.resolve() for d in (standard_data_dir(), default_data_dir())]
            if given is None or any(_same_dir(cfg.data_dir, d) for d in real):
                parser.error("--dev needs --data-dir with a directory other than the normal one")
        cfg.dev = args.dev
        cfg.port = args.port
        cfg.extra_hosts = args.dev_host
        cfg.static_dir = args.static_dir
        setup_logging(cfg, console=True)
        if cfg.dev:
            log.warning("Development mode: listening on all interfaces, port %d", cfg.port)
        sys.exit(serve(cfg, open_browser=not args.no_browser and not cfg.dev))
    setup_logging(cfg, console=command != "open")
    if command == "open":
        sys.exit(launch(cfg, getattr(args, "path", "/")))
    if command == "setup":
        if not lifecycle.DESKTOP_SUPPORTED:
            print("netdeck setup creates app menu entries and only runs on Windows and Linux.")
            sys.exit(1)
        autostart = args.autostart
        if autostart is None:
            answer = input("Start netdeck automatically when you sign in? [y/N] ")
            autostart = answer.strip().lower() in ("y", "yes", "j", "ja")
        for path in lifecycle.setup(autostart):
            print(f"Created {path}")
        sys.exit(launch(cfg))
    if command == "restore":
        sys.exit(restore(cfg, args.file))
    if command == "stop":
        sys.exit(stop(cfg))
    if command == "update":
        from netdeck import update

        sys.exit(update.run(cfg, __version__, assume_yes=args.yes))
