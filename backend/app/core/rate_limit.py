import json
import threading
import time
from collections import defaultdict, deque

from fastapi import status
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client IP and route bucket."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int, int]:
        """Record a request if under limit; return (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                oldest = bucket[0]
                retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
                return False, 0, retry_after

            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            if len(self._hits) > 1024:
                stale_keys = [
                    k for k, dq in self._hits.items() if k != key and (not dq or dq[-1] <= cutoff)
                ]
                for stale in stale_keys:
                    del self._hits[stale]
            return True, remaining, 0

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (primarily for test isolation)."""
        with self._lock:
            self._hits.clear()


rate_limiter = InMemoryRateLimiter()


def _resolve_bucket_and_limit(path: str) -> tuple[str, int] | None:
    settings = get_settings()
    if path in {"/", "/docs", "/redoc", "/openapi.json"} or path.endswith("/health"):
        return None
    if "/auth/" in path:
        return "auth", settings.RATE_LIMIT_AUTH_REQUESTS_PER_MINUTE
    if (
        "/papers/upload" in path
        or "/rag/" in path
        or "/agents/" in path
        or "/graph/rag" in path
        or "/graph/extract" in path
        or "/evaluation/run" in path
    ):
        return "ai", settings.RATE_LIMIT_AI_REQUESTS_PER_MINUTE
    return "api", settings.RATE_LIMIT_REQUESTS_PER_MINUTE


def _extract_client_ip(scope: Scope) -> str:
    for name, value in scope.get("headers", ()):
        if name.lower() == b"x-forwarded-for":
            return value.decode("latin-1").split(",")[0].strip()
    client = scope.get("client")
    if client and client[0]:
        return str(client[0])
    return "unknown"


class RateLimitMiddleware:
    """Pure ASGI sliding-window rate limiter supporting SSE streaming without buffering."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", ""))
        if not settings.RATE_LIMIT_ENABLED or method == "OPTIONS":
            await self.app(scope, receive, send)
            return

        bucket_info = _resolve_bucket_and_limit(path)
        if bucket_info is None:
            await self.app(scope, receive, send)
            return

        bucket_name, limit = bucket_info
        client_ip = _extract_client_ip(scope)
        allowed, remaining, retry_after = rate_limiter.check(
            key=f"{bucket_name}:{client_ip}",
            limit=limit,
        )

        if not allowed:
            body = json.dumps(
                {
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": (
                            f"Rate limit exceeded for {bucket_name} endpoints. "
                            f"Retry in {retry_after}s."
                        ),
                    }
                }
            ).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": status.HTTP_429_TOO_MANY_REQUESTS,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode("ascii")),
                        (b"retry-after", str(retry_after).encode("ascii")),
                        (b"x-ratelimit-limit", str(limit).encode("ascii")),
                        (b"x-ratelimit-remaining", b"0"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        async def send_with_rate_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-ratelimit-limit", str(limit).encode("ascii")))
                headers.append((b"x-ratelimit-remaining", str(remaining).encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_rate_headers)
