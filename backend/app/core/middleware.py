import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings

try:
    import redis
except ImportError:
    redis = None


class RateLimiter:
    def __init__(self):
        self._redis = None
        self._local: Dict[str, Deque[float]] = defaultdict(deque)
        if redis and settings.REDIS_URL and settings.APP_ENV != "test":
            try:
                client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.time()
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                redis_key = f"ratelimit:{key}"
                pipe.zremrangebyscore(redis_key, 0, now - window_seconds)
                pipe.zadd(redis_key, {f"{now}": now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds)
                _, _, count, _ = pipe.execute()
                return count <= limit
            except Exception:
                pass

        q = self._local[key]
        cutoff = now - window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    @property
    def redis_connected(self) -> bool:
        if self._redis is None:
            return False
        try:
            self._redis.ping()
            return True
        except Exception:
            return False


rate_limiter = RateLimiter()


class SecurityAndRateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path

        # Skip rate limit on health check and WebSocket upgrade
        if not path.startswith("/health") and not path.startswith("/ws"):
            if path.startswith(f"{settings.API_V1_PREFIX}/auth/login"):
                limit = min(settings.RATE_LIMIT_REQUESTS, 30)
                bucket = f"{client_ip}:login"
            else:
                limit = settings.RATE_LIMIT_REQUESTS
                bucket = f"{client_ip}:api"
            if not rate_limiter.is_allowed(bucket, limit, settings.RATE_LIMIT_WINDOW_SECONDS):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please try again shortly."},
                )

        # CSRF double-submit check for state-changing requests authenticated solely via cookie
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            has_auth_header = bool(request.headers.get("authorization"))
            has_auth_cookie = bool(request.cookies.get("access_token"))
            if has_auth_cookie and not has_auth_header:
                csrf_cookie = request.cookies.get("csrf_token")
                csrf_header = request.headers.get("x-csrf-token")
                if not csrf_cookie or csrf_cookie != csrf_header:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF validation failed"},
                    )

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "microphone=(self), camera=()"
        return response
