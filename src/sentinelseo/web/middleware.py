"""HTTP middleware for the local engine: workspace owner scope, dev CORS and
the local-only (Host/Origin) guard. All request-level policy lives here."""
from __future__ import annotations

import json
import os
from typing import Any

from fastapi.middleware.cors import CORSMiddleware

from sentinelseo.db.session import set_current_owner


class _OwnerScopeMiddleware:
    """Route each request's database work to the caller's workspace.

    The signed-in UI sends its workspace id in `X-Scrawly-Owner`; this binds the
    request (and every SessionLocal() it opens) to that workspace's own database,
    so a user's clients, crawls and audits are never visible to anyone else. A
    missing header (the anonymous public-audit window) falls back to the shared
    base DB. Runs as pure ASGI middleware so the ContextVar it sets is visible to
    the sync endpoints executed on the threadpool.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            owner = ""
            for key, value in scope.get("headers", []):
                if key == b"x-scrawly-owner":
                    owner = value.decode("latin-1")
                    break
            set_current_owner(owner)
        await self.app(scope, receive, send)

_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]", "testserver"})

def _allowed_hosts() -> frozenset[str]:
    extra = {h.strip().lower() for h in os.getenv("SCRAWLY_ALLOWED_HOSTS", "").split(",")
             if h.strip()}
    return _LOCAL_HOSTS | extra

def _host_of(value: str) -> str:
    """Host part of a Host header value (``127.0.0.1:8000``, ``[::1]:8000``)."""
    v = value.strip().lower()
    if v.startswith("["):
        end = v.find("]")
        return v[: end + 1] if end != -1 else v
    return v.split(":", 1)[0]

def _request_blocked(method: str, host_header: str, origin: str) -> bool:
    allowed = _allowed_hosts()
    if _host_of(host_header) not in allowed:
        return True
    if method in ("GET", "HEAD", "OPTIONS") or not origin:
        return False
    from urllib.parse import urlparse

    origin_host = (urlparse(origin).hostname or "").lower()   # "null" -> ""
    return origin_host not in allowed

class _LocalOnlyMiddleware:
    """Refuse requests that don't come from this machine's own app window."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            headers = dict(scope.get("headers") or [])
            host = headers.get(b"host", b"").decode("latin-1")
            origin = headers.get(b"origin", b"").decode("latin-1")
            if _request_blocked(str(scope.get("method", "GET")), host, origin):
                body = json.dumps({"detail": {
                    "code": "forbidden_origin",
                    "message": "This request didn't come from the Scrawly app."}}).encode()
                await send({"type": "http.response.start", "status": 403,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)

def configure_middleware(app: Any) -> None:
    """Install the owner-scope, optional dev CORS and local-only middleware."""
    app.add_middleware(_OwnerScopeMiddleware)
    dev_origins = [o.strip() for o in os.getenv("SCRAWLY_DEV_CORS_ORIGINS", "").split(",")
                   if o.strip()]
    if dev_origins:
        app.add_middleware(CORSMiddleware, allow_origins=dev_origins,
                           allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(_LocalOnlyMiddleware)   # added last = runs first
