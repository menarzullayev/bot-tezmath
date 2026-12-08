import asyncpg

from tezmath_notification.shared import observability
from tezmath_notification.shared.config import get_settings

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        try:
            _pool = await asyncpg.create_pool(
                dsn=get_settings().database_url, min_size=2, max_size=5
            )
        except OSError, asyncpg.PostgresError:
            observability.mark_db_down()
            raise
        observability.mark_db_ok()
    return _pool
