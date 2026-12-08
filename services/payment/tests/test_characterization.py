"""Characterization tests for the payment routers (orders, Click, Payme).

They pin the current behaviour through HTTP only, with asyncpg replaced by a fake pool,
so the same tests run before and after the L3 move (only the app import line changes).
"""

import base64
import datetime as dt
import hashlib
import os
from typing import Any

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ.setdefault("PAYME_MERCHANT_ID", "merchant-1")
os.environ.setdefault("PAYME_SECRET_KEY", "payme-secret")
os.environ.setdefault("CLICK_MERCHANT_ID", "click-merchant")
os.environ.setdefault("CLICK_SERVICE_ID", "click-service")
os.environ.setdefault("CLICK_SECRET_KEY", "click-secret")

import asyncpg
import pytest
from fastapi.testclient import TestClient

from tezmath_payment.runtime.app import app

INTERNAL = {"X-Internal-Key": "test-internal-key"}
ORDER_ID = "11111111-2222-3333-4444-555555555555"


class FakeConn:
    def __init__(self, pool: FakePool) -> None:
        self.pool = pool

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        self.pool.fetch_calls.append((sql, args))
        return self.pool.fetchrow_results.pop(0) if self.pool.fetchrow_results else None

    async def execute(self, sql: str, *args: Any) -> str:
        self.pool.exec_calls.append((sql, args))
        return "OK"


class _Acquire:
    def __init__(self, pool: FakePool) -> None:
        self.conn = FakeConn(pool)

    async def __aenter__(self) -> FakeConn:
        return self.conn

    async def __aexit__(self, *exc: object) -> None:
        return None


class FakePool:
    def __init__(self) -> None:
        self.fetchrow_results: list[Any] = []
        self.fetch_calls: list[tuple[str, tuple[Any, ...]]] = []
        self.exec_calls: list[tuple[str, tuple[Any, ...]]] = []

    def acquire(self) -> _Acquire:
        return _Acquire(self)

    def reset(self) -> None:
        self.fetchrow_results = []
        self.fetch_calls = []
        self.exec_calls = []


FAKE = FakePool()


async def _fake_create_pool(**_kwargs: Any) -> FakePool:
    return FAKE


@pytest.fixture(autouse=True)
def fake_db(monkeypatch: pytest.MonkeyPatch) -> FakePool:
    monkeypatch.setattr(asyncpg, "create_pool", _fake_create_pool)
    FAKE.reset()
    return FAKE


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _click_sign(
    click_trans_id: int,
    service_id: str,
    paydoc: int,
    merchant_trans_id: str,
    amount: str,
    action: int,
    sign_time: str,
) -> str:
    key = f"{click_trans_id}{service_id}click-secret{merchant_trans_id}{amount}{action}{sign_time}"
    return hashlib.md5(key.encode(), usedforsecurity=False).hexdigest()


# --- orders -----------------------------------------------------------------


def test_order_requires_internal_key(client: TestClient) -> None:
    body = {"user_id": 7, "method": "payme", "amount": 1000, "period": "monthly"}
    assert client.post("/api/v1/orders", json=body).status_code == 422
    assert (
        client.post("/api/v1/orders", headers={"X-Internal-Key": "bad"}, json=body).status_code
        == 403
    )


def test_order_payme_inserts_pending_and_returns_encoded_url(
    client: TestClient, fake_db: FakePool
) -> None:
    body = {"user_id": 7, "method": "payme", "amount": 1000, "period": "monthly"}
    resp = client.post("/api/v1/orders", headers=INTERNAL, json=body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["amount"] == 1000
    assert data["payment_url"].startswith("https://checkout.paycom.uz/")
    encoded = data["payment_url"].rsplit("/", 1)[1]
    payload = base64.b64decode(encoded).decode()
    assert payload == f"m=merchant-1;ac.order_id={data['order_id']};a=100000"
    sql, args = fake_db.exec_calls[0]
    assert "INSERT INTO transactions" in sql
    assert "'pending'" in sql
    assert args == (data["order_id"], 7, 1000, "payme", "monthly")


def test_order_click_url_has_service_and_transaction_param(
    client: TestClient, fake_db: FakePool
) -> None:
    body = {"user_id": 9, "method": "click", "amount": 5000, "period": "yearly"}
    data = client.post("/api/v1/orders", headers=INTERNAL, json=body).json()
    url = data["payment_url"]
    assert url.startswith("https://my.click.uz/services/pay?")
    assert "service_id=click-service" in url
    assert "merchant_id=click-merchant" in url
    assert "amount=5000" in url
    assert f"transaction_param={data['order_id']}" in url


def test_order_unknown_method_is_400(client: TestClient) -> None:
    body = {"user_id": 1, "method": "cash", "amount": 1, "period": "monthly"}
    assert client.post("/api/v1/orders", headers=INTERNAL, json=body).status_code == 400


# --- Click ------------------------------------------------------------------


def _click_form(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "click_trans_id": 500,
        "service_id": 12345,
        "click_paydoc_id": 600,
        "merchant_trans_id": ORDER_ID,
        "amount": "1000.0",
        "action": 0,
        "sign_time": "2026-12-08 10:00:00",
    }
    base["sign_string"] = _click_sign(
        500, "12345", 600, ORDER_ID, "1000.0", 0, "2026-12-08 10:00:00"
    )
    base.update(over)
    return base


def test_click_prepare_bad_sign(client: TestClient) -> None:
    form = _click_form(sign_string="00")
    assert client.post("/api/v1/click/prepare", data=form).json() == {
        "error": -1,
        "error_note": "Invalid sign",
    }


def test_click_prepare_order_missing(client: TestClient, fake_db: FakePool) -> None:
    fake_db.fetchrow_results = [None]
    data = client.post("/api/v1/click/prepare", data=_click_form()).json()
    assert data == {"error": -5, "error_note": "Order not found"}


def test_click_prepare_success(client: TestClient, fake_db: FakePool) -> None:
    fake_db.fetchrow_results = [{"id": ORDER_ID}]
    data = client.post("/api/v1/click/prepare", data=_click_form()).json()
    assert data == {
        "click_trans_id": 500,
        "merchant_trans_id": ORDER_ID,
        "merchant_prepare_id": 500,
        "error": 0,
        "error_note": "Success",
    }


def _complete_form(error: int = 0, **over: Any) -> dict[str, Any]:
    form = _click_form(
        **{k: v for k, v in over.items() if k != "sign_string"},
    )
    form.update(
        {
            "merchant_prepare_id": 500,
            "error": error,
            "error_note": "Success" if error == 0 else "Failed",
        }
    )
    form["sign_string"] = _click_sign(
        500, "12345", 600, ORDER_ID, "1000.0", 0, "2026-12-08 10:00:00"
    )
    return form


def test_click_complete_bad_sign(client: TestClient) -> None:
    form = _complete_form()
    form["sign_string"] = "00"
    assert client.post("/api/v1/click/complete", data=form).json() == {
        "error": -1,
        "error_note": "Invalid sign",
    }


def test_click_complete_error_cancels_order(client: TestClient, fake_db: FakePool) -> None:
    data = client.post("/api/v1/click/complete", data=_complete_form(error=-9)).json()
    assert data == {"error": 0, "error_note": "Cancelled"}
    sql, args = fake_db.exec_calls[0]
    assert "status = 'cancelled'" in sql
    assert args == (ORDER_ID,)


def test_click_complete_success_marks_completed_and_grants_premium(
    client: TestClient, fake_db: FakePool
) -> None:
    fake_db.fetchrow_results = [{"user_id": 42}]
    data = client.post("/api/v1/click/complete", data=_complete_form()).json()
    assert data == {"error": 0, "error_note": "Success", "merchant_trans_id": ORDER_ID}
    assert "status = 'completed'" in fake_db.fetch_calls[0][0]
    sql, args = fake_db.exec_calls[0]
    assert "is_premium = TRUE" in sql
    assert args == (42,)


def test_click_complete_success_without_order_row_grants_nothing(
    client: TestClient, fake_db: FakePool
) -> None:
    fake_db.fetchrow_results = [None]
    data = client.post("/api/v1/click/complete", data=_complete_form()).json()
    assert data["error"] == 0
    assert fake_db.exec_calls == []


# --- Payme ------------------------------------------------------------------


def _payme_auth(password: str = "payme-secret") -> dict[str, str]:  # noqa: S107
    token = base64.b64encode(f"Paycom:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def _rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


def test_payme_without_auth_is_401(client: TestClient) -> None:
    assert client.post("/api/v1/payme", json=_rpc("GetStatement")).status_code == 401


def test_payme_wrong_password_is_401(client: TestClient) -> None:
    resp = client.post("/api/v1/payme", headers=_payme_auth("nope"), json=_rpc("GetStatement"))
    assert resp.status_code == 401


def test_payme_unknown_method(client: TestClient) -> None:
    data = client.post("/api/v1/payme", headers=_payme_auth(), json=_rpc("Nope")).json()
    assert data == {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {"code": -32601, "message": "Method not found"},
    }


def test_payme_check_perform_found_and_missing(client: TestClient, fake_db: FakePool) -> None:
    params = {"account": {"order_id": ORDER_ID}, "amount": 100000}
    fake_db.fetchrow_results = [{"amount": 1000}]
    ok = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CheckPerformTransaction", params)
    )
    assert ok.json()["result"] == {"allow": True}

    fake_db.fetchrow_results = [None]
    missing = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CheckPerformTransaction", params)
    )
    assert missing.json()["result"] == {"error": {"code": -31050, "message": "Order not found"}}


def test_payme_create_transaction_sets_processing(client: TestClient, fake_db: FakePool) -> None:
    params = {"id": "pm-1", "account": {"order_id": ORDER_ID}}
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CreateTransaction", params)
    ).json()["result"]
    assert result["transaction"] == "pm-1"
    assert result["state"] == 1
    assert isinstance(result["create_time"], int)
    sql, args = fake_db.exec_calls[0]
    assert "status = 'processing'" in sql
    assert args == ("pm-1", ORDER_ID)


def test_payme_perform_transaction_completes(client: TestClient, fake_db: FakePool) -> None:
    fake_db.fetchrow_results = [{"user_id": 42, "amount": 1000, "period": "monthly"}]
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("PerformTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == 2
    assert result["transaction"] == "pm-1"
    assert isinstance(result["perform_time"], int)
    assert "status = 'completed'" in fake_db.fetch_calls[0][0]
    assert fake_db.exec_calls[0][1] == (42,)


def test_payme_cancel_transaction(client: TestClient, fake_db: FakePool) -> None:
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CancelTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == -1
    assert result["transaction"] == "pm-1"
    assert "status = 'cancelled'" in fake_db.exec_calls[0][0]


def test_payme_check_transaction_states(client: TestClient, fake_db: FakePool) -> None:
    created = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.UTC)
    fake_db.fetchrow_results = [{"status": "completed", "created_at": created}]
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CheckTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == 2
    assert result["create_time"] == int(created.timestamp() * 1000)

    fake_db.fetchrow_results = [{"status": "cancelled", "created_at": created}]
    cancelled = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CheckTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert cancelled["state"] == -1

    fake_db.fetchrow_results = [None]
    missing = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("CheckTransaction", {"id": "pm-x"})
    ).json()["result"]
    assert missing == {"error": {"code": -31003, "message": "Transaction not found"}}


def test_payme_get_statement_is_empty(client: TestClient) -> None:
    result = client.post(
        "/api/v1/payme", headers=_payme_auth(), json=_rpc("GetStatement", {})
    ).json()["result"]
    assert result == {"transactions": []}


def test_payme_db_error_is_reported_in_rpc_error(client: TestClient, fake_db: FakePool) -> None:
    async def boom(sql: str, *args: Any) -> Any:
        raise RuntimeError("db down")

    fake_db.fetchrow_results = []
    original = FakeConn.fetchrow
    FakeConn.fetchrow = boom  # type: ignore[method-assign]  # test-only monkeypatch of the fake
    try:
        data = client.post(
            "/api/v1/payme",
            headers=_payme_auth(),
            json=_rpc("CheckPerformTransaction", {"account": {"order_id": ORDER_ID}}),
        ).json()
    finally:
        FakeConn.fetchrow = original  # type: ignore[method-assign]
    assert data["error"] == {"code": -31008, "message": "db down"}
