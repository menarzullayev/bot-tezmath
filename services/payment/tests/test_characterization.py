"""Characterization of the payment flows on a real database (0008.45).

HTTP tests pin the responses; state tests pin the rows left behind. Both run against DATABASE_URL
and replace no driver, so the same assertions hold on the asyncpg code and on the SQLAlchemy port.
"""

import base64
import datetime as dt
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from support import (
    INTERNAL,
    ORDER_ID,
    add_order,
    add_user,
    click_complete_form,
    click_sign,
    payme_auth,
    rpc,
    tx_row,
    user_row,
)

# --- orders -----------------------------------------------------------------


def test_order_requires_internal_key(client: TestClient) -> None:
    body = {"user_id": 7, "method": "payme", "amount": 1000, "period": "monthly"}
    assert client.post("/api/v1/orders", json=body).status_code == 422
    assert (
        client.post("/api/v1/orders", headers={"X-Internal-Key": "bad"}, json=body).status_code
        == 403
    )


def test_order_payme_inserts_pending_and_returns_encoded_url(client: TestClient) -> None:
    uid = add_user(telegram_id=7)
    body = {"user_id": uid, "method": "payme", "amount": 1000, "period": "monthly"}
    resp = client.post("/api/v1/orders", headers=INTERNAL, json=body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["amount"] == 1000
    assert data["payment_url"].startswith("https://checkout.paycom.uz/")
    encoded = data["payment_url"].rsplit("/", 1)[1]
    payload = base64.b64decode(encoded).decode()
    assert payload == f"m=merchant-1;ac.order_id={data['order_id']};a=100000"
    row = tx_row(data["order_id"])
    assert (row["user_id"], row["amount"], row["method"], row["status"], row["period"]) == (
        uid,
        1000,
        "payme",
        "pending",
        "monthly",
    )


def test_order_click_url_has_service_and_transaction_param(client: TestClient) -> None:
    uid = add_user(telegram_id=9)
    body = {"user_id": uid, "method": "click", "amount": 5000, "period": "yearly"}
    data = client.post("/api/v1/orders", headers=INTERNAL, json=body).json()
    url = data["payment_url"]
    assert url.startswith("https://my.click.uz/services/pay?")
    assert "service_id=click-service" in url
    assert "merchant_id=click-merchant" in url
    assert "amount=5000" in url
    assert f"transaction_param={data['order_id']}" in url


def test_order_unknown_method_is_400(client: TestClient) -> None:
    uid = add_user(telegram_id=1)
    body = {"user_id": uid, "method": "cash", "amount": 1, "period": "monthly"}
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
    base["sign_string"] = click_sign(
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


def test_click_prepare_order_missing(client: TestClient) -> None:
    data = client.post("/api/v1/click/prepare", data=_click_form()).json()
    assert data == {"error": -5, "error_note": "Order not found"}


def test_click_prepare_success(client: TestClient) -> None:
    add_order(add_user())
    data = client.post("/api/v1/click/prepare", data=_click_form()).json()
    assert data == {
        "click_trans_id": 500,
        "merchant_trans_id": ORDER_ID,
        "merchant_prepare_id": 500,
        "error": 0,
        "error_note": "Success",
    }


def test_click_complete_bad_sign(client: TestClient) -> None:
    form = click_complete_form()
    form["sign_string"] = "00"
    assert client.post("/api/v1/click/complete", data=form).json() == {
        "error": -1,
        "error_note": "Invalid sign",
    }


def test_click_complete_error_cancels_order(client: TestClient) -> None:
    add_order(add_user())
    data = client.post("/api/v1/click/complete", data=click_complete_form(error=-9)).json()
    assert data == {"error": 0, "error_note": "Cancelled"}
    assert tx_row(ORDER_ID)["status"] == "cancelled"


def test_click_complete_success_marks_completed_and_grants_premium(client: TestClient) -> None:
    uid = add_user(premium=False, end=None)
    add_order(uid)
    before = datetime.now(UTC)
    data = client.post("/api/v1/click/complete", data=click_complete_form()).json()
    assert data == {"error": 0, "error_note": "Success", "merchant_trans_id": ORDER_ID}
    assert tx_row(ORDER_ID)["status"] == "completed"
    user = user_row(uid)
    assert user["is_premium"] is True
    # state: one calendar month from now (the state test of the same flow, 0008.45)
    assert before + timedelta(days=28) <= user["subscription_end"] <= before + timedelta(days=32)


def test_click_complete_success_without_order_row_grants_nothing(client: TestClient) -> None:
    uid = add_user(premium=False)
    data = client.post("/api/v1/click/complete", data=click_complete_form()).json()
    assert data["error"] == 0
    assert user_row(uid)["is_premium"] is False


# --- Payme ------------------------------------------------------------------


def test_payme_without_auth_is_401(client: TestClient) -> None:
    assert client.post("/api/v1/payme", json=rpc("GetStatement")).status_code == 401


def test_payme_wrong_password_is_401(client: TestClient) -> None:
    resp = client.post("/api/v1/payme", headers=payme_auth("nope"), json=rpc("GetStatement"))
    assert resp.status_code == 401


def test_payme_unknown_method(client: TestClient) -> None:
    data = client.post("/api/v1/payme", headers=payme_auth(), json=rpc("Nope")).json()
    assert data == {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {"code": -32601, "message": "Method not found"},
    }


def test_payme_check_perform_found_and_missing(client: TestClient) -> None:
    add_order(add_user())
    params = {"account": {"order_id": ORDER_ID}, "amount": 100000}
    ok = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CheckPerformTransaction", params)
    )
    assert ok.json()["result"] == {"allow": True}

    params = {"account": {"order_id": "00000000-0000-0000-0000-000000000000"}, "amount": 100000}
    missing = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CheckPerformTransaction", params)
    )
    assert missing.json()["result"] == {"error": {"code": -31050, "message": "Order not found"}}


def test_payme_create_transaction_sets_processing(client: TestClient) -> None:
    add_order(add_user())
    params = {"id": "pm-1", "account": {"order_id": ORDER_ID}}
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CreateTransaction", params)
    ).json()["result"]
    assert result["transaction"] == "pm-1"
    assert result["state"] == 1
    assert isinstance(result["create_time"], int)
    row = tx_row(ORDER_ID)
    assert (row["status"], row["payme_id"]) == ("processing", "pm-1")


def test_payme_perform_transaction_completes(client: TestClient) -> None:
    uid = add_user(premium=False, end=None)
    add_order(uid, status="processing", payme_id="pm-1")
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("PerformTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == 2
    assert result["transaction"] == "pm-1"
    assert isinstance(result["perform_time"], int)
    row = tx_row(ORDER_ID)
    assert row["status"] == "completed"
    assert row["perform_time"] is not None
    assert user_row(uid)["is_premium"] is True


def test_payme_cancel_transaction(client: TestClient) -> None:
    add_order(add_user(), status="processing", payme_id="pm-1")
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CancelTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == -1
    assert result["transaction"] == "pm-1"
    row = tx_row(ORDER_ID)
    assert row["status"] == "cancelled"
    assert row["cancel_time"] is not None


def test_payme_check_transaction_states(client: TestClient) -> None:
    add_order(add_user(), status="completed", payme_id="pm-1")
    created = tx_row(ORDER_ID)["created_at"]
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CheckTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == 2
    assert result["create_time"] == int(created.timestamp() * 1000)

    client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CancelTransaction", {"id": "pm-1"})
    )
    cancelled = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CheckTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert cancelled["state"] == -1

    missing = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CheckTransaction", {"id": "pm-x"})
    ).json()["result"]
    assert missing == {"error": {"code": -31003, "message": "Transaction not found"}}


def test_payme_get_statement_is_empty(client: TestClient) -> None:
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("GetStatement", {})
    ).json()["result"]
    assert result == {"transactions": []}


def test_payme_db_error_is_reported_in_rpc_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tezmath_payment.shared import config, db

    monkeypatch.setenv("DATABASE_URL", "postgresql://ci:ci@127.0.0.1:1/unreachable")
    config.get_settings.cache_clear()
    db._pool = None
    data = client.post(
        "/api/v1/payme",
        headers=payme_auth(),
        json=rpc("CheckPerformTransaction", {"account": {"order_id": ORDER_ID}}),
    ).json()
    assert data["error"]["code"] == -31008


# --- state: rows left behind by the flows (0008.45) ------------------------


def test_state_order_payme_leaves_a_pending_row(client: TestClient) -> None:
    uid = add_user(telegram_id=7)
    data = client.post(
        "/api/v1/orders",
        headers=INTERNAL,
        json={"user_id": uid, "method": "payme", "amount": 1000, "period": "monthly"},
    ).json()
    row = tx_row(data["order_id"])
    assert (row["user_id"], row["amount"], row["method"], row["status"], row["period"]) == (
        uid,
        1000,
        "payme",
        "pending",
        "monthly",
    )


def test_state_click_success_grants_one_month_from_now_when_expired(client: TestClient) -> None:
    expired = datetime.now(UTC) - timedelta(days=90)
    uid = add_user(premium=True, end=expired)
    add_order(uid)
    before = datetime.now(UTC)
    client.post("/api/v1/click/complete", data=click_complete_form())
    end = user_row(uid)["subscription_end"]
    # max(now, old end) + 1 month: an expired subscription restarts from now
    assert before + timedelta(days=28) <= end <= before + timedelta(days=32)


def test_state_click_success_extends_an_active_subscription(client: TestClient) -> None:
    active_end = datetime.now(UTC) + timedelta(days=10)
    uid = add_user(premium=True, end=active_end)
    add_order(uid)
    client.post("/api/v1/click/complete", data=click_complete_form())
    # max(now, end) + 1 month: an active subscription is extended from its end date, not from now
    end = user_row(uid)["subscription_end"]
    assert active_end + timedelta(days=28) <= end <= active_end + timedelta(days=32)


def test_state_payme_create_sets_processing(client: TestClient) -> None:
    add_order(add_user())
    result = client.post(
        "/api/v1/payme",
        headers=payme_auth(),
        json=rpc("CreateTransaction", {"id": "pm-1", "account": {"order_id": ORDER_ID}}),
    ).json()["result"]
    assert result["state"] == 1
    row = tx_row(ORDER_ID)
    assert (row["status"], row["payme_id"]) == ("processing", "pm-1")


def test_state_payme_perform_completes_and_grants_premium(client: TestClient) -> None:
    uid = add_user(premium=False, end=None)
    add_order(uid, status="processing", payme_id="pm-1")
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("PerformTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == 2
    row = tx_row(ORDER_ID)
    assert row["status"] == "completed"
    assert row["perform_time"] is not None
    assert user_row(uid)["is_premium"] is True


def test_state_payme_cancel_sets_cancel_time(client: TestClient) -> None:
    add_order(add_user(), status="processing", payme_id="pm-1")
    result = client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("CancelTransaction", {"id": "pm-1"})
    ).json()["result"]
    assert result["state"] == -1
    row = tx_row(ORDER_ID)
    assert row["status"] == "cancelled"
    assert row["cancel_time"] is not None


def test_state_timestamps_are_timezone_aware(client: TestClient) -> None:
    add_order(add_user(), status="processing", payme_id="pm-1")
    client.post(
        "/api/v1/payme", headers=payme_auth(), json=rpc("PerformTransaction", {"id": "pm-1"})
    )
    row = tx_row(ORDER_ID)
    assert row["perform_time"].tzinfo is not None
    assert row["perform_time"].utcoffset() == dt.timedelta(0)
