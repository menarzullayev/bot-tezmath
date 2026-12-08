"""Recipient query on a real database (0008.45): banned users are excluded, id order is kept.

users belongs to bot-gateway; the table here is a stand-in with the columns the query reads.
Runs against DATABASE_URL on PostgreSQL, MySQL or SQLite (0008.43).
"""

import os

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tezmath_notification.runtime import worker
from tezmath_notification.shared import db
from tezmath_notification.shared.db import async_url
from tezmath_notification.shared.schema import metadata, users

TEST_DB = os.environ["DATABASE_URL"]


async def _seed(rows: list[tuple[int, bool]]) -> None:
    engine = create_async_engine(async_url(TEST_DB), poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
            await conn.execute(sa.delete(users))
            for telegram_id, banned in rows:
                await conn.execute(
                    sa.insert(users).values(telegram_id=telegram_id, is_banned=banned)
                )
    finally:
        await engine.dispose()


@pytest.fixture
def fresh_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "_engine", None)


@pytest.mark.asyncio
async def test_recipients_exclude_banned_users_in_id_order(fresh_engine: None) -> None:
    await _seed([(10, False), (20, True), (30, False), (40, False)])
    assert await worker._load_recipients() == [10, 30, 40]


@pytest.mark.asyncio
async def test_no_unbanned_users_means_empty_audience(fresh_engine: None) -> None:
    await _seed([(10, True)])
    assert await worker._load_recipients() == []
