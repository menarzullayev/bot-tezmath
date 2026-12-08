"""Test database helpers: migrate with Alembic, reset, and raw SQL with '?' placeholders.

DATABASE_URL names the backend (SQLite temp file when unset). The shared PostgreSQL and MySQL
servers are used only through their own database (0008.50).
"""

import asyncio
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tezmath_gateway.shared.db import async_url, get_engine
from tezmath_gateway.shared.schema import metadata

ROOT = Path(__file__).resolve().parents[1]
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def create_payment_transactions(url: str) -> None:
    """Stand-in for payment's migration: `transactions` is payment's table, not this service's."""

    async def run() -> None:
        engine = create_async_engine(async_url(url), poolclass=NullPool)
        async with engine.begin() as conn:
            await conn.run_sync(metadata.tables["transactions"].create, checkfirst=True)
        await engine.dispose()

    asyncio.run(run())


def migrate(url: str) -> None:
    """Run `alembic upgrade head` against url (blocking; call from a worker thread)."""
    os.environ["DATABASE_URL"] = url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")


async def reset_schema(url: str) -> None:
    engine = create_async_engine(async_url(url), poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(metadata.drop_all)
        await conn.execute(text("DROP TABLE IF EXISTS alembic_version_gateway"))
    await engine.dispose()


class _Result:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    async def fetchone(self) -> Any:
        return self._rows[0] if self._rows else None

    async def fetchall(self) -> list[Any]:
        return list(self._rows)


def _sqlite_text(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return value


def _coerce(value: Any) -> Any:
    if isinstance(value, str) and _DATETIME.match(value):
        return datetime.fromisoformat(value)
    return value


class SqlConn:
    """Runs one raw statement per call in its own transaction (test helper only)."""

    async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _Result:
        counter = iter(range(len(params)))
        named = re.sub(r"\?", lambda _m: f":p{next(counter)}", sql)
        values = {f"p{i}": _coerce(v) for i, v in enumerate(params)}
        engine = await get_engine()
        if engine.dialect.name == "sqlite":
            # sqlite3's default datetime adapter is deprecated: pass the storage format explicitly
            values = {k: _sqlite_text(v) for k, v in values.items()}
        async with engine.begin() as conn:
            result = await conn.execute(text(named), values)
            rows = list(result.mappings().all()) if result.returns_rows else []
        return _Result(rows)

    async def commit(self) -> None:  # every execute commits; kept for call-site parity
        return None
