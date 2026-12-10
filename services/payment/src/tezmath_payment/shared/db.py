"""Engine for the payment database. DATABASE_URL names the backend; the async driver is chosen here.

A plain `postgresql://` (or mysql/sqlite) URL is accepted; existing config keeps working (0008.43).
"""

import asyncio

import sqlalchemy as sa
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tezmath_payment.shared import observability
from tezmath_payment.shared.config import get_settings

_DRIVERS = {
    "postgresql": "postgresql+asyncpg",
    "postgres": "postgresql+asyncpg",
    "mysql": "mysql+asyncmy",
    "sqlite": "sqlite+aiosqlite",
}

_engine: AsyncEngine | None = None
DB_TIMEOUT_S = 2.0  # a hung database is not ready; the check gives up after this


async def check_live() -> bool:
    """One live round trip per minute: records the result and returns it (2 s timeout)."""
    try:
        async with asyncio.timeout(DB_TIMEOUT_S):
            engine = await get_engine()
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
    except Exception:  # any failure, a timeout included, means not ready
        observability.mark_db_down()
        return False
    observability.mark_db_ok()
    return True


def async_url(raw: str) -> URL:
    url = make_url(raw)
    backend = url.get_backend_name()
    driver = _DRIVERS.get(backend)
    if driver is None:
        raise ValueError(f"unsupported DATABASE_URL backend: {backend}")
    return url.set(drivername=driver)


async def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        engine = create_async_engine(async_url(get_settings().database_url), pool_pre_ping=True)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
        except OSError, SQLAlchemyError:
            observability.mark_db_down()
            await engine.dispose()
            raise
        observability.mark_db_ok()
        _engine = engine
    return _engine
