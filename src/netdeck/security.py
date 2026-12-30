"""Browser-facing protections: Host allow-list, Origin checks, security headers.

The app has no login and listens on loopback only, so the threats are other
web pages in the same browser: DNS rebinding (blocked by the Host check) and
cross-site requests (blocked by the Origin / Sec-Fetch-Site / content-type
checks). Proxy headers (X-Forwarded-*) are ignored on purpose. AI agents are no
browsers and send no Origin, so /mcp accepts that and checks a key (agent.py).
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path

from starlette.types import ASGIApp, Receive, Scope, Send

from netdeck.agent import PATH as AGENT_PATH

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def script_hashes(index_html: Path) -> list[str]:
    """CSP hashes of the inline scripts in the built SPA entry page."""
    if not index_html.exists():
        return []
    html = index_html.read_text(encoding="utf-8")
    hashes = []
    pattern = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script[^>]*>", re.S | re.I)
    for match in pattern.finditer(html):
        digest = hashlib.sha256(match.group(1).encode("utf-8")).digest()
        hashes.append(f"'sha256-{base64.b64encode(digest).decode()}'")
    return hashes


def content_security_policy(hashes: list[str]) -> str:
    script_src = " ".join(["'self'", *hashes])
    return "; ".join(
        [
            "default-src 'self'",
            f"script-src {script_src}",
            # Svelte transitions and the embedded calculator use inline styles.
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data:",
            "font-src 'self'",
            "connect-src 'self'",
            "media-src 'self' data:",
            "worker-src 'self'",
            "manifest-src 'self'",
            "frame-src 'self'",
            "frame-ancestors 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
        ]
    )


class SecurityMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        port: int,
        extra_hosts: list[str],
        csp: str,
    ) -> None:
        self.app = app
        self.canonical = f"localhost:{port}"
        self.redirect_hosts = {f"127.0.0.1:{port}", f"[::1]:{port}"}
        self.allowed = {self.canonical} | {_with_port(h, port) for h in extra_hosts}
        self.csp = csp
        self.port = port

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = _headers(scope)
        host = headers.get("host", "").lower()
        method = scope["method"]

        is_api = scope["path"].startswith("/api/")
        started = False

        async def send_with_headers(message: dict) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                extra = [
                    (b"content-security-policy", self.csp.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cross-origin-opener-policy", b"same-origin"),
                    (b"cross-origin-resource-policy", b"same-origin"),
                ]
                if is_api and not any(
                    key == b"cache-control" for key, _ in message.get("headers", [])
                ):
                    extra.append((b"cache-control", b"no-store"))
                message["headers"] = list(message.get("headers", [])) + extra
            await send(message)

        if host in self.redirect_hosts and host not in self.allowed:
            if method in SAFE_METHODS:
                path = scope.get("raw_path", scope["path"].encode()).decode("latin-1")
                query = scope.get("query_string", b"").decode("latin-1")
                location = f"http://{self.canonical}{path}" + (f"?{query}" if query else "")
                await _respond(
                    send_with_headers, 307, {"detail": "Redirect"}, [(b"location", location)]
                )
            else:
                await _respond(send_with_headers, 403, {"detail": "Use http://localhost"})
            return
        if host not in self.allowed:
            await _respond(send_with_headers, 421, {"detail": "Unknown host"})
            return

        if method not in SAFE_METHODS:
            error = self._check_state_change(headers, host, scope["path"])
            if error:
                await _respond(send_with_headers, 403, {"detail": error})
                return

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            # The server's own answer to an unexpected error would lack the headers.
            if not started:
                await _respond(send_with_headers, 500, {"error": "Internal Server Error"})
            raise

    def _check_state_change(self, headers: dict[str, str], host: str, path: str) -> str | None:
        origin = headers.get("origin")
        if origin is None and path == AGENT_PATH:
            pass
        elif origin != f"http://{host}":
            return "Cross-origin request rejected"
        fetch_site = headers.get("sec-fetch-site")
        if fetch_site is not None and fetch_site != "same-origin":
            return "Cross-site request rejected"
        content_type = headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            return "JSON content type required"
        return None


def _with_port(host: str, port: int) -> str:
    """Normalise an allowed host name to the `host:port` form of a Host header."""
    host = host.strip().lower()
    if host.startswith("["):
        return host if "]:" in host else f"{host}:{port}"
    if host.count(":") > 1:  # bare IPv6 address
        return f"[{host}]:{port}"
    return host if ":" in host else f"{host}:{port}"


def _headers(scope: Scope) -> dict[str, str]:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}


async def _respond(
    send: Send, status: int, body: dict, headers: list[tuple[bytes, str]] | None = None
) -> None:
    payload = json.dumps(body).encode()
    raw = [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]
    raw += [(k, v.encode("latin-1")) for k, v in headers or []]
    await send({"type": "http.response.start", "status": status, "headers": raw})
    await send({"type": "http.response.body", "body": payload})
