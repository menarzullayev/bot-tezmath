"""Redis client helpers (typed, redis-py 5.3.1 stubs are loose)."""

from collections.abc import Awaitable
from typing import cast

from redis.asyncio import Redis


async def redis_value[T](call: Awaitable[T] | T) -> T:
    """Await a Redis command result: redis-py stubs type each command as `Awaitable[T] | T`."""
    return await cast(Awaitable[T], call)


def make_redis(url: str) -> Redis:
    return cast(Redis, Redis.from_url(url, decode_responses=True))
