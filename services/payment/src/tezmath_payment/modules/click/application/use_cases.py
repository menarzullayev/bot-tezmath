"""Use cases for Click prepare and complete callbacks."""

from typing import Any, Protocol


class ClickStore(Protocol):
    async def transaction_exists(self, order_id: str) -> bool: ...

    async def mark_cancelled(self, order_id: str) -> None: ...

    async def mark_completed(self, order_id: str) -> int | None: ...

    async def grant_premium(self, user_id: int) -> None: ...


async def prepare(store: ClickStore, merchant_trans_id: str, click_trans_id: int) -> dict[str, Any]:
    if not await store.transaction_exists(merchant_trans_id):
        return {"error": -5, "error_note": "Order not found"}
    return {
        "click_trans_id": click_trans_id,
        "merchant_trans_id": merchant_trans_id,
        "merchant_prepare_id": click_trans_id,
        "error": 0,
        "error_note": "Success",
    }


async def complete(store: ClickStore, merchant_trans_id: str, error: int) -> dict[str, Any]:
    if error != 0:
        await store.mark_cancelled(merchant_trans_id)
        return {"error": 0, "error_note": "Cancelled"}
    user_id = await store.mark_completed(merchant_trans_id)
    if user_id is not None:
        await store.grant_premium(user_id)
    return {"error": 0, "error_note": "Success", "merchant_trans_id": merchant_trans_id}
