import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from tezmath_payment.modules.orders.application.create_order import create_order
from tezmath_payment.modules.orders.domain.checkout import UnknownPaymentMethodError
from tezmath_payment.modules.orders.infrastructure.repository import OrderRepository
from tezmath_payment.shared.config import get_settings
from tezmath_payment.shared.db import get_engine

router = APIRouter()
logger = logging.getLogger(__name__)


def verify_internal_key(x_internal_key: str = Header(...)) -> None:
    if x_internal_key != get_settings().internal_api_key:
        raise HTTPException(status_code=403, detail="Forbidden")


class OrderRequest(BaseModel):
    user_id: int
    method: str  # payme | click
    amount: int  # UZS
    period: str  # monthly | yearly


class OrderResponse(BaseModel):
    order_id: str
    payment_url: str
    amount: int


@router.post("", response_model=OrderResponse, dependencies=[Depends(verify_internal_key)])
async def create_order_endpoint(req: OrderRequest) -> OrderResponse:
    repo = OrderRepository(await get_engine())
    try:
        order_id, payment_url = await create_order(
            repo,
            get_settings(),
            user_id=req.user_id,
            method=req.method,
            amount=req.amount,
            period=req.period,
        )
    except UnknownPaymentMethodError:
        raise HTTPException(status_code=400, detail="Unknown method") from None
    logger.info(f"Order created: {order_id} user={req.user_id} method={req.method}")
    return OrderResponse(order_id=order_id, payment_url=payment_url, amount=req.amount)
