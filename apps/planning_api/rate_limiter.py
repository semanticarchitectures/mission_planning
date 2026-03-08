"""Rate limiter configuration for API endpoints."""

from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.middleware import SlowAPIMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])


class SSEAwareRateLimitMiddleware:
    """Pure-ASGI rate-limit middleware that skips buffering for SSE endpoints.

    ``SlowAPIMiddleware`` (and all ``BaseHTTPMiddleware`` subclasses) buffer the
    full response body before forwarding it to the client.  That design
    deadlocks Server-Sent-Events streams, which never terminate.

    This wrapper detects paths ending in ``/stream`` and routes those requests
    directly to the inner ASGI app, bypassing ``SlowAPIMiddleware`` entirely.
    All other paths still go through ``SlowAPIMiddleware``.
    """

    def __init__(self, inner_app: ASGIApp) -> None:
        self._inner_app = inner_app
        self._rate_limited_app = SlowAPIMiddleware(inner_app)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") == "http" and scope.get("path", "").endswith("/stream"):
            # SSE path — no buffering, no rate limiting overhead
            await self._inner_app(scope, receive, send)
        else:
            await self._rate_limited_app(scope, receive, send)
