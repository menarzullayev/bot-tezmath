"""A PostgreSQL database built by the legacy SQL keeps its rows through `alembic upgrade` (0008.45).

The DDL below is the transactions/users part of database/migrations/001_initial.sql. Skipped on
other engines: the legacy schema is PostgreSQL-only; the SQLite and MySQL legs cover the new schema.
"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncConnection

from support import TEST_DB, db

SERVICE = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    not TEST_DB.startswith("postgresql"), reason="legacy schema is PostgreSQL (001_initial.sql)"
)

LEGACY_DDL = [
    """CREATE TABLE users (
        id BIGSERIAL PRIMARY KEY,
        telegram_id BIGINT UNIQUE NOT NULL,
        is_premium BOOLEAN NOT NULL DEFAULT FALSE,
        subscription_end TIMESTAMPTZ
    )""",
    """CREATE TABLE transactions (
        id TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        amount INT NOT NULL,
        method VARCHAR(32) NOT NULL CHECK (method IN ('payme', 'click', 'stars')),
        status VARCHAR(32) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'processing', 'completed', 'cancelled')),
        period VARCHAR(16) NOT NULL DEFAULT 'monthly',
        payme_id TEXT,
        cancel_time TIMESTAMPTZ,
        perform_time TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )""",
    "INSERT INTO users (telegram_id, is_premium) VALUES (42, TRUE)",
    "INSERT INTO transactions (id, user_id, amount, method, status, period) "
    "VALUES ('legacy-1', 1, 1000, 'click', 'completed', 'monthly')",
]


async def _legacy(conn: AsyncConnection) -> None:
    await conn.execute(
        sa.text("DROP TABLE IF EXISTS transactions, users, alembic_version_payment CASCADE")
    )
    for statement in LEGACY_DDL:
        await conn.exec_driver_sql(statement)


async def _drop(conn: AsyncConnection) -> None:
    await conn.execute(
        sa.text("DROP TABLE IF EXISTS transactions, users, alembic_version_payment CASCADE")
    )


async def _rows(conn: AsyncConnection) -> list[tuple[str, int, str]]:
    result = await conn.execute(sa.text("SELECT id, amount, status FROM transactions ORDER BY id"))
    return [(str(r[0]), int(r[1]), str(r[2])) for r in result.all()]


def test_alembic_upgrade_keeps_legacy_rows() -> None:
    db(_legacy, schema=False)
    try:
        config = Config(str(SERVICE / "alembic.ini"))
        config.set_main_option("script_location", str(SERVICE / "alembic"))
        command.upgrade(config, "head")
        assert db(_rows, schema=False) == [("legacy-1", 1000, "completed")]
    finally:
        db(_drop, schema=False)
