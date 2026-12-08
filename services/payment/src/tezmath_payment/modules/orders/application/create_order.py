"""Use case: create a pending order and return the hosted checkout URL."""

import uuid
from typing import Protocol

from tezmath_payment.modules.orders.domain.checkout import (
    UnknownPaymentMethodError,
    click_checkout_url,
    payme_checkout_url,
    to_tiyin,
)


class OrderStore(Protocol):
    async def insert_pending(
        self, order_id: str, user_id: int, amount: int, method: str, period: str
    ) -> None: ...


class CheckoutConfig(Protocol):
    payme_merchant_id: str
    click_merchant_id: str
    click_service_id: str


async def create_order(
    store: OrderStore,
    config: CheckoutConfig,
    *,
    user_id: int,
    method: str,
    amount: int,
    period: str,
) -> tuple[str, str]:
    """Return (order_id, payment_url). The pending row is written before the method check."""
    order_id = str(uuid.uuid4())
    await store.insert_pending(order_id, user_id, amount, method, period)
    if method == "payme":
        url = payme_checkout_url(config.payme_merchant_id, order_id, to_tiyin(amount))
    elif method == "click":
        url = click_checkout_url(
            config.click_service_id, config.click_merchant_id, amount, order_id
        )
    else:
        raise UnknownPaymentMethodError(method)
    return order_id, url
