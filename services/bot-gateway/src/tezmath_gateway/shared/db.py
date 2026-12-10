"""Async engine for bot-gateway. DATABASE_URL names the backend (0008.43); SQLite when unset."""

import asyncio
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tezmath_gateway.shared import observability
from tezmath_gateway.shared.config import get_settings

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


def resolve_database_url() -> str:
    settings = get_settings()
    return settings.database_url or f"sqlite:///{settings.sqlite_path}"


def _sqlite_pragmas(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


async def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        url = async_url(resolve_database_url())
        engine = create_async_engine(url, pool_pre_ping=True)
        if url.get_backend_name() == "sqlite":
            event.listen(engine.sync_engine, "connect", _sqlite_pragmas)
        _engine = engine
    return _engine


async def dispose_engine() -> None:
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None
