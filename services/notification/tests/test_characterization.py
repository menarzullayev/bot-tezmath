"""Characterization tests for the broadcast worker: recipient query, batching and counters.

Complements test_smoke.py and test_http_transport.py; only the import line changes in the L3 move.
"""

import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("BOT_TOKEN", "123456:fake-token")

import pytest

from tezmath_notification.runtime import worker


def _message(payload: dict) -> MagicMock:
    message = MagicMock()
    message.body = json.dumps(payload).encode()
    message.process.return_value.__aenter__ = AsyncMock(return_value=None)
    message.process.return_value.__aexit__ = AsyncMock(return_value=False)
    return message


def _pool(rows: list[dict]) -> tuple[MagicMock, AsyncMock]:
    conn = AsyncMock()
    conn.fetch = AsyncMock(return_value=rows)
    pool = MagicMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


@pytest.mark.asyncio
async def test_recipients_exclude_banned_users_in_id_order():
    pool, conn = _pool([{"telegram_id": 1}])
    send = AsyncMock(return_value=True)
    with (
        patch.object(worker, "get_pool", AsyncMock(return_value=pool)),
        patch.object(worker, "send_message", send),
        patch.object(worker, "DELAY_BETWEEN_BATCHES", 0),
    ):
        await worker.process_broadcast(_message({"message": "hi", "job_id": "j"}))

    sql = conn.fetch.call_args.args[0]
    assert "WHERE is_banned = FALSE" in sql
    assert "ORDER BY id" in sql


@pytest.mark.asyncio
async def test_batches_of_25_with_sent_and_failed_counts(caplog):
    caplog.set_level("INFO")
    rows = [{"telegram_id": i} for i in range(1, 61)]  # 60 users -> batches of 25, 25, 10
    pool, _ = _pool(rows)
    # every 10th recipient fails
    send = AsyncMock(side_effect=lambda uid, _text: uid % 10 != 0)
    sleeps = AsyncMock()
    with (
        patch.object(worker, "get_pool", AsyncMock(return_value=pool)),
        patch.object(worker, "send_message", send),
        patch.object(worker, "DELAY_BETWEEN_BATCHES", 0),
        patch.object(worker.asyncio, "sleep", sleeps),
    ):
        await worker.process_broadcast(_message({"message": "hi", "job_id": "job-7"}))

    assert send.await_count == 60
    assert sleeps.await_count == 3
    assert "Broadcast job=job-7 done: sent=54 failed=6" in caplog.text


@pytest.mark.asyncio
async def test_empty_audience_sends_nothing():
    pool, _ = _pool([])
    send = AsyncMock(return_value=True)
    with (
        patch.object(worker, "get_pool", AsyncMock(return_value=pool)),
        patch.object(worker, "send_message", send),
    ):
        await worker.process_broadcast(_message({"message": "hi", "job_id": "e"}))
    send.assert_not_awaited()
