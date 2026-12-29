"""
Phase 5.3.5 — Global IP-level throttle.

Coarse, middleware-level limiter applied to EVERY route (not just auth). This
catches scraping / burst abuse patterns that the per-endpoint limits in
auth.py wouldn't (e.g. someone hammering /api/reports). Per-endpoint and
per-account limits still apply on top of this — this is just a floor.
"""
from __future__ import annotations

from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import settings
from app.services.rate_limiter import RateLimiter
from app.services.redis_client import get_redis_client


class GlobalRateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "GET" and request.url.path in {"/", "/ready"}:
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        limiter = RateLimiter(get_redis_client())

        try:
            result = await limiter.hit(
                "global_ip",
                ip,
                limit=settings.global_rate_limit,
                window_seconds=settings.global_rate_limit_window_seconds,
            )
        except RedisError:
            return JSONResponse(status_code=503, content={"error_code": "ERR_RATE_LIMIT_UNAVAILABLE"})

        if not result.allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "status": "error",
                    "error_code": "ERR_RATE_LIMITED",
                    "message": "Too many requests. Please slow down.",
                },
                headers={"Retry-After": str(result.retry_after)},
            )

        return await call_next(request)
