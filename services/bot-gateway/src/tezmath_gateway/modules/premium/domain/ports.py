from typing import Any, Protocol

PREMIUM_PRICE_UZS = 30_000
PREMIUM_PRICE_STARS = 150


class PremiumStore(Protocol):
    async def activate(self, user_id: int, months: int, method: str, amount: int) -> None: ...


class PaymentGateway(Protocol):
    async def create_order(
        self, *, user_id: int, method: str, amount: int, period: str
    ) -> dict[str, Any] | None: ...
