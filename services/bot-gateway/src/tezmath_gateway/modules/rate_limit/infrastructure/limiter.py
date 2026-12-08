import logging
from collections import defaultdict
from datetime import date

from redis.asyncio import Redis

from tezmath_gateway.shared.config import get_settings
from tezmath_gateway.shared.redis import make_redis, redis_value

logger = logging.getLogger(__name__)

# In-memory store: {(user_id, date_str): count}
_counters: dict[tuple[int, str], int] = defaultdict(int)


class RedisOrMemoryRateLimit:
    def __init__(self, redis_url: str = "") -> None:
        self.redis: Redis | None = make_redis(redis_url) if redis_url else None

    async def is_allowed(self, user_id: int, is_premium: bool) -> tuple[bool, int]:
        if is_premium:
            return True, 999999

        limit = get_settings().free_daily_limit
        today = str(date.today())  # noqa: DTZ011 legacy: server-local day, as before

        if self.redis:
            try:
                key = f"rate_limit:{user_id}:{today}"
                count = await redis_value(self.redis.incr(key))
                if count == 1:
                    await redis_value(self.redis.expire(key, 86400))  # 24 hours

                remaining = max(0, limit - count)
                return count <= limit, remaining
            except Exception as e:
                logger.error(f"Redis error: {e}")
                # Fallback to in-memory if Redis fails

        key2 = (user_id, today)
        _counters[key2] += 1
        count = _counters[key2]
        remaining = max(0, limit - count)
        return count <= limit, remaining
