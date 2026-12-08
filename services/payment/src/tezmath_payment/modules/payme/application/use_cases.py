"""Use cases for Payme JSON-RPC methods."""

import logging
import time
from typing import Any, Protocol

from tezmath_payment.modules.payme.domain.rpc import (
    ORDER_NOT_FOUND,
    TRANSACTION_NOT_FOUND,
    state_for,
)

logger = logging.getLogger(__name__)


class UnknownPaymeMethodError(Exception):
    """The JSON-RPC method is not implemented."""


class PaymeStore(Protocol):
    async def order_exists(self, order_id: str) -> bool: ...

    async def set_processing(self, payme_id: str, order_id: str) -> None: ...

    async def mark_completed(self, payme_id: str) -> int | None: ...

    async def mark_cancelled(self, payme_id: str) -> None: ...

    async def find_status(self, payme_id: str) -> tuple[str, Any] | None: ...

    async def grant_premium(self, user_id: int) -> None: ...


def _now_ms() -> int:
    return int(time.time() * 1000)


async def check_perform(store: PaymeStore, params: dict[str, Any]) -> dict[str, Any]:
    order_id = params.get("account", {}).get("order_id")
    if not await store.order_exists(order_id):
        return {"error": {"code": ORDER_NOT_FOUND, "message": "Order not found"}}
    return {"allow": True}


async def create_transaction(store: PaymeStore, params: dict[str, Any]) -> dict[str, Any]:
    order_id = params["account"]["order_id"]
    payme_id = params["id"]
    await store.set_processing(payme_id, order_id)
    return {"create_time": _now_ms(), "transaction": payme_id, "state": 1}


async def perform_transaction(store: PaymeStore, params: dict[str, Any]) -> dict[str, Any]:
    payme_id = params["id"]
    user_id = await store.mark_completed(payme_id)
    if user_id is not None:
        await store.grant_premium(user_id)
    return {"perform_time": _now_ms(), "transaction": payme_id, "state": 2}


async def cancel_transaction(store: PaymeStore, params: dict[str, Any]) -> dict[str, Any]:
    payme_id = params["id"]
    await store.mark_cancelled(payme_id)
    return {"cancel_time": _now_ms(), "transaction": payme_id, "state": -1}


async def check_transaction(store: PaymeStore, params: dict[str, Any]) -> dict[str, Any]:
    payme_id = params["id"]
    found = await store.find_status(payme_id)
    if found is None:
        return {"error": {"code": TRANSACTION_NOT_FOUND, "message": "Transaction not found"}}
    status, created_at = found
    return {
        "create_time": int(created_at.timestamp() * 1000),
        "transaction": payme_id,
        "state": state_for(status),
    }


async def get_statement(store: PaymeStore, params: dict[str, Any]) -> dict[str, Any]:
    return {"transactions": []}


HANDLERS = {
    "CheckPerformTransaction": check_perform,
    "CreateTransaction": create_transaction,
    "PerformTransaction": perform_transaction,
    "CancelTransaction": cancel_transaction,
    "CheckTransaction": check_transaction,
    "GetStatement": get_statement,
}


async def dispatch(store: PaymeStore, method: Any, params: dict[str, Any]) -> dict[str, Any]:
    handler = HANDLERS.get(method)
    if handler is None:
        raise UnknownPaymeMethodError(str(method))
    return await handler(store, params)
