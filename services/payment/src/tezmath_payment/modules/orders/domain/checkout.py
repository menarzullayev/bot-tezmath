"""Checkout rules for orders: amount units and hosted payment URLs."""

import base64

PAYME_BASE = "https://checkout.paycom.uz"
CLICK_BASE = "https://my.click.uz/services/pay"


class UnknownPaymentMethodError(Exception):
    """The requested payment method is not supported."""


def to_tiyin(amount_uzs: int) -> int:
    """Payme works in tiyin (1/100 UZS)."""
    return amount_uzs * 100


def payme_checkout_url(merchant_id: str, order_id: str, amount_tiyin: int) -> str:
    payload = f"m={merchant_id};ac.order_id={order_id};a={amount_tiyin}"
    return f"{PAYME_BASE}/{base64.b64encode(payload.encode()).decode()}"


def click_checkout_url(service_id: str, merchant_id: str, amount: int, order_id: str) -> str:
    return (
        f"{CLICK_BASE}?service_id={service_id}&merchant_id={merchant_id}"
        f"&amount={amount}&transaction_param={order_id}"
    )
