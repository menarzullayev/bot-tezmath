"""Recipient query on a real database (0008.45): banned users are excluded, id order is kept.

users belongs to bot-gateway; the table here is a stand-in with the columns the query reads.
Runs against DATABASE_URL.
"""

import os

import asyncpg
import pytest

from tezmath_notification.runtime import worker
from tezmath_notification.shared import db

TEST_DB = os.environ["DATABASE_URL"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    is_banned BOOLEAN NOT NULL DEFAULT FALSE
)
"""


async def _seed(rows: list[tuple[int, bool]]) -> None:
    conn = await asyncpg.connect(TEST_DB)
    try:
        await conn.execute(SCHEMA)
        await conn.execute("TRUNCATE users RESTART IDENTITY")
        for telegram_id, banned in rows:
            await conn.execute(
                "INSERT INTO users (telegram_id, is_banned) VALUES ($1, $2)", telegram_id, banned
            )
    finally:
        await conn.close()


@pytest.fixture
def fresh_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "_pool", None)


@pytest.mark.asyncio
async def test_recipients_exclude_banned_users_in_id_order(fresh_pool: None) -> None:
    await _seed([(10, False), (20, True), (30, False), (40, False)])
    assert await worker._load_recipients() == [10, 30, 40]


@pytest.mark.asyncio
async def test_no_unbanned_users_means_empty_audience(fresh_pool: None) -> None:
    await _seed([(10, True)])
    assert await worker._load_recipients() == []
