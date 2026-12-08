"""State characterization of the payment flows on a real PostgreSQL (0008.45).

Each flow calls the HTTP API and then checks the rows it must leave behind. They run unchanged
before (asyncpg) and after (SQLAlchemy) the repository port. Needs PAYMENT_TEST_DATABASE_URL, e.g.
postgresql://ci:ci@127.0.0.1:5432/ci_payment; skipped otherwise.
"""

import asyncio
import base64
import hashlib
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

for _key, _value in {
    "DATABASE_URL": os.environ.get("PAYMENT_TEST_DATABASE_URL", "postgresql://x:x@localhost/x"),
    "REDIS_URL": "redis://localhost:6379",
    "INTERNAL_API_KEY": "test-internal-key",
    "PAYME_MERCHANT_ID": "merchant-1",
    "PAYME_SECRET_KEY": "payme-secret",
    "CLICK_MERCHANT_ID": "click-merchant",
    "CLICK_SERVICE_ID": "click-service",
    "CLICK_SECRET_KEY": "click-secret",
}.items():
    os.environ.setdefault(_key, _value)

TEST_DB = os.environ.get("PAYMENT_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="needs PAYMENT_TEST_DATABASE_URL (PostgreSQL)")

INTERNAL = {"X-Internal-Key": "test-internal-key"}
ORDER_ID = "11111111-2222-3333-4444-555555555555"

# The two tables payment uses; the shared users table is owned by bot-gateway (0008.45 decision).
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    is_premium BOOLEAN NOT NULL DEFAULT FALSE,
    subscription_end TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount INT NOT NULL,
    method VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    period VARCHAR(16) NOT NULL DEFAULT 'monthly',
    payme_id TEXT,
    cancel_time TIMESTAMPTZ,
    perform_time TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


async def _run(sql: str, *args: Any) -> list[asyncpg.Record]:
    conn = await asyncpg.connect(TEST_DB)
    try:
        await conn.execute(SCHEMA)
        return await conn.fetch(sql, *args)
    finally:
        await conn.close()


def _db(sql: str, *args: Any) -> list[asyncpg.Record]:
    return asyncio.run(_run(sql, *args))


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """A fresh settings and pool per test, pointed at the test database."""
    from tezmath_payment.runtime.app import app
    from tezmath_payment.shared import config, db

    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    config.get_settings.cache_clear()
    db._pool = None
    _db("TRUNCATE transactions, users RESTART IDENTITY CASCADE")
    with TestClient(app) as test_client:
        yield test_client
    config.get_settings.cache_clear()
    db._pool = None


def _user(telegram_id: int = 42, premium: bool = False, end: datetime | None = None) -> int:
    row = _db(
        "INSERT INTO users (telegram_id, is_premium, subscription_end) "
        "VALUES ($1, $2, $3) RETURNING id",
        telegram_id,
        premium,
        end,
    )
    return int(row[0]["id"])


def _order(user_id: int, tx_id: str = ORDER_ID, status: str = "pending", payme_id: str | None = None) -> None:
    _db(
        "INSERT INTO transactions (id, user_id, amount, method, status, period, payme_id) "
        "VALUES ($1, $2, 1000, 'click', $3, 'monthly', $4)",
        tx_id,
        user_id,
        status,
        payme_id,
    )


def _tx(tx_id: str) -> asyncpg.Record:
    return _db("SELECT * FROM transactions WHERE id = $1", tx_id)[0]


def _user_row(user_id: int) -> asyncpg.Record:
    return _db("SELECT * FROM users WHERE id = $1", user_id)[0]


def _click_sign(click_trans_id: int, service_id: str, paydoc: int, merchant_trans_id: str,
                amount: str, action: int, sign_time: str) -> str:
    key = f"{click_trans_id}{service_id}click-secret{merchant_trans_id}{amount}{action}{sign_time}"
    return hashlib.md5(key.encode(), usedforsecurity=False).hexdigest()


def _complete_form(error: int = 0) -> dict[str, Any]:
    form: dict[str, Any] = {
        "click_trans_id": 500,
        "service_id": 12345,
        "click_paydoc_id": 600,
        "merchant_trans_id": ORDER_ID,
        "amount": "1000.0",
        "action": 0,
        "sign_time": "2026-12-08 10:00:00",
        "merchant_prepare_id": 500,
        "error": error,
        "error_note": "Success" if error == 0 else "Failed",
    }
    form["sign_string"] = _click_sign(500, "12345", 600, ORDER_ID, "1000.0", 0, "2026-12-08 10:00:00")
    return form


def _payme_auth() -> dict[str, str]:
    token = base64.b64encode(b"Paycom:payme-secret").decode()
    return {"Authorization": f"Basic {token}"}


def _rpc(method: str, params: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def test_state_order_payme_leaves_a_pending_row(client: TestClient) -> None:
    _user(telegram_id=7)
    uid = int(_db("SELECT id FROM users WHERE telegram_id = 7")[0]["id"])
    body = {"user_id": uid, "method": "payme", "amount": 1000, "period": "monthly"}
    data = client.post("/api/v1/orders", headers=INTERNAL, json=body).json()
    row = _tx(data["order_id"])
    assert (row["user_id"], row["amount"], row["method"], row["status"], row["period"]) == (
        uid, 1000, "payme", "pending", "monthly",
    )  # fmt: skip


def test_state_click_error_cancels_the_order(client: TestClient) -> None:
    _order(_user())
    data = client.post("/api/v1/click/complete", data=_complete_form(error=-9)).json()
    assert data == {"error": 0, "error_note": "Cancelled"}
    assert _tx(ORDER_ID)["status"] == "cancelled"


def test_state_click_success_completes_and_grants_one_month(client: TestClient) -> None:
    uid = _user(premium=False, end=None)
    _order(uid)
    before = datetime.now(UTC)
    data = client.post("/api/v1/click/complete", data=_complete_form()).json()
    assert data["error"] == 0
    assert _tx(ORDER_ID)["status"] == "completed"
    user = _user_row(uid)
    assert user["is_premium"] is True
    end = user["subscription_end"]
    assert before + timedelta(days=28) <= end <= before + timedelta(days=32)


def test_state_click_success_without_order_grants_nothing(client: TestClient) -> None:
    uid = _user(premium=False)
    client.post("/api/v1/click/complete", data=_complete_form())
    assert _user_row(uid)["is_premium"] is False


def test_state_payme_create_sets_processing(client: TestClient) -> None:
    _order(_user())
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(),
        json=_rpc("CreateTransaction", {"id": "pm-1", "account": {"order_id": ORDER_ID}}),
    ).json()["result"]  # fmt: skip
    assert result["state"] == 1
    row = _tx(ORDER_ID)
    assert (row["status"], row["payme_id"]) == ("processing", "pm-1")


def test_state_payme_perform_completes_and_grants_premium(client: TestClient) -> None:
    uid = _user(premium=False, end=None)
    _order(uid, status="processing", payme_id="pm-1")
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("PerformTransaction", {"id": "pm-1"})
    ).json()["result"]  # fmt: skip
    assert result["state"] == 2
    row = _tx(ORDER_ID)
    assert row["status"] == "completed" and row["perform_time"] is not None
    assert _user_row(uid)["is_premium"] is True


def test_state_payme_cancel_sets_cancel_time(client: TestClient) -> None:
    _order(_user(), status="processing", payme_id="pm-1")
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CancelTransaction", {"id": "pm-1"})
    ).json()["result"]  # fmt: skip
    assert result["state"] == -1
    row = _tx(ORDER_ID)
    assert row["status"] == "cancelled" and row["cancel_time"] is not None
