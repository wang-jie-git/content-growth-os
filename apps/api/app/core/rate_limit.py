"""Fixed-window request limits backed by Redis (ADR-0023).

The counters live in Redis, not process memory, so every API replica enforces the same
budget. Redis errors fail closed: an unavailable limiter must not silently disable
protection on an internet-facing API.
"""

from __future__ import annotations

import json
import time

import redis
from fastapi import HTTPException, Request, Response
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.errors import RateLimited


class RedisRateLimiter:
    def __init__(self, *, url: str, client: redis.Redis | None = None) -> None:
        self._client = client or redis.Redis.from_url(url, socket_connect_timeout=1.0, socket_timeout=1.0)

    def hit(self, *, scope: str, identity: str, limit: int) -> None:
        """Count one request; raise ``RateLimited`` once this identity exceeds the budget."""
        if limit <= 0:
            return
        window_seconds = 60
        window = int(time.time()) // window_seconds
        key = f"cgos:ratelimit:{scope}:{identity}:{window}"
        try:
            count = self._client.incr(key)
            if count == 1:
                self._client.expire(key, window_seconds + 1)
        except RedisError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error": {
                        "code": "RATE_LIMITER_UNAVAILABLE",
                        "message": "请求限流服务暂不可用，请稍后重试",
                        "details": {"scope": scope},
                    }
                },
            ) from exc
        if count > limit:
            retry_after = max((window + 1) * window_seconds - int(time.time()), 1)
            raise RateLimited(
                "请求过于频繁，请稍后重试",
                details={
                    "scope": scope,
                    "limit": limit,
                    "window_seconds": window_seconds,
                    "retry_after_seconds": retry_after,
                },
            )


_limiter: RedisRateLimiter | None = None


def get_rate_limiter(settings=None) -> RedisRateLimiter:  # type: ignore[no-untyped-def]
    global _limiter
    if _limiter is None:
        _limiter = RedisRateLimiter(url=(settings or get_settings()).redis_url)
    return _limiter


def reset_rate_limiter_for_tests() -> None:
    global _limiter
    _limiter = None


def retry_after_header(_request: Request, exception: RateLimited) -> Response | None:
    """Expose Retry-After on 429 so clients and gateways back off correctly."""
    if exception.status_code != 429:
        return None
    body = exception.to_payload()
    return Response(
        status_code=429,
        content=json.dumps(body, ensure_ascii=False),
        media_type="application/json",
        headers={"Retry-After": str(exception.details.get("retry_after_seconds", 60))},
    )
