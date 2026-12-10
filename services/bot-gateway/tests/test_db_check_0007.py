"""The live database check: a working database, a failing one, and one that hangs past the
timeout (0008.11c). The working case uses a real SQLite file in the temp directory."""

import asyncio
from typing import Any

import pytest

from tezmath_gateway.shared import config, db, observability


@pytest.fixture(autouse=True)
def _fresh_engine() -> Any:
    db._engine = None
    yield
    db._engine = None


async def test_a_working_database_passes_the_check(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'check.db'}")
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST-TOKEN-FOR-DB-CHECK")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    config.get_settings.cache_clear()
    try:
        assert await db.check_live() is True
        assert observability._db_ok_at is not None
    finally:
        await db.dispose_engine()
        config.get_settings.cache_clear()


async def test_a_failing_database_fails_the_check(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refused() -> Any:
        raise ConnectionRefusedError("database refused the connection")

    monkeypatch.setattr(db, "get_engine", refused)
    assert await db.check_live() is False
    assert observability._db_ok_at is None


async def test_a_hanging_database_times_out_and_fails_the_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(db, "DB_TIMEOUT_S", 0.05)

    async def hangs() -> Any:
        await asyncio.sleep(3600)

    monkeypatch.setattr(db, "get_engine", hangs)
    assert await asyncio.wait_for(db.check_live(), timeout=5) is False
    assert observability._db_ok_at is None
