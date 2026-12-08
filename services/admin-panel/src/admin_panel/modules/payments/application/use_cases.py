from typing import Any, Protocol


class PaymentStore(Protocol):
    async def list_payments(
        self, page: int, per_page: int, status: str | None
    ) -> dict[str, Any]: ...


async def list_payments(
    store: PaymentStore, page: int, per_page: int, status: str | None
) -> dict[str, Any]:
    return await store.list_payments(page, per_page, status)
