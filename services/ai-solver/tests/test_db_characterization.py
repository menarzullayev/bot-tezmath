"""save_solution on a real database (0008.45): the row is written and its id returned.

solutions is written here and read by admin-panel; users belongs to bot-gateway. Stand-in tables
with the columns the insert and the readers use. Runs on PostgreSQL, MySQL or SQLite (0008.43).
"""

import os

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tezmath_ai_solver.runtime import worker
from tezmath_ai_solver.shared import db
from tezmath_ai_solver.shared.db import async_url
from tezmath_ai_solver.shared.schema import metadata, solutions, users

TEST_DB = os.environ["DATABASE_URL"]


@pytest.fixture
def fresh_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "_engine", None)


@pytest.mark.asyncio
async def test_save_solution_inserts_and_returns_id(fresh_engine: None) -> None:
    engine = create_async_engine(async_url(TEST_DB), poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
            await conn.execute(sa.delete(solutions))
            await conn.execute(sa.delete(users))
            user = await conn.execute(sa.insert(users).values(telegram_id=7))
            user_id = int(user.inserted_primary_key[0])

        solution_id = await worker.save_solution(user_id, "text", "in", "out", "m", 3)

        async with engine.connect() as conn:
            row = (
                await conn.execute(sa.select(solutions).where(solutions.c.id == solution_id))
            ).one()
    finally:
        await engine.dispose()
    assert (row.user_id, row.input_type, row.input_text) == (user_id, "text", "in")
    assert (row.solution_text, row.model_used, row.tokens_used) == ("out", "m", 3)
    assert row.created_at is not None
