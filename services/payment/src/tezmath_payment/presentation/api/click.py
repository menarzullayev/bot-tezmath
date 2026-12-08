import logging
from typing import Any

from fastapi import APIRouter, Form

from tezmath_payment.modules.click.application import use_cases
from tezmath_payment.modules.click.domain.signature import click_sign_matches
from tezmath_payment.modules.click.infrastructure.repository import ClickRepository
from tezmath_payment.shared.config import get_settings
from tezmath_payment.shared.db import get_engine

router = APIRouter()
logger = logging.getLogger(__name__)


def _signed(
    click_trans_id: int,
    service_id: int,
    merchant_trans_id: str,
    amount: float,
    action: int,
    sign_time: str,
    sign_string: str,
) -> bool:
    return click_sign_matches(
        click_trans_id=click_trans_id,
        service_id=service_id,
        merchant_trans_id=merchant_trans_id,
        amount=amount,
        action=action,
        sign_time=sign_time,
        sign_string=sign_string,
        secret_key=get_settings().click_secret_key,
    )


@router.post("/prepare")
async def click_prepare(
    click_trans_id: int = Form(...),
    service_id: int = Form(...),
    click_paydoc_id: int = Form(...),
    merchant_trans_id: str = Form(...),
    amount: float = Form(...),
    action: int = Form(...),
    sign_time: str = Form(...),
    sign_string: str = Form(...),
) -> dict[str, Any]:
    if not _signed(
        click_trans_id, service_id, merchant_trans_id, amount, action, sign_time, sign_string
    ):
        return {"error": -1, "error_note": "Invalid sign"}
    store = ClickRepository(await get_engine())
    return await use_cases.prepare(store, merchant_trans_id, click_trans_id)


@router.post("/complete")
async def click_complete(
    click_trans_id: int = Form(...),
    service_id: int = Form(...),
    click_paydoc_id: int = Form(...),
    merchant_trans_id: str = Form(...),
    merchant_prepare_id: int = Form(...),
    amount: float = Form(...),
    action: int = Form(...),
    error: int = Form(...),
    error_note: str = Form(...),
    sign_time: str = Form(...),
    sign_string: str = Form(...),
) -> dict[str, Any]:
    if not _signed(
        click_trans_id, service_id, merchant_trans_id, amount, action, sign_time, sign_string
    ):
        return {"error": -1, "error_note": "Invalid sign"}
    store = ClickRepository(await get_engine())
    result = await use_cases.complete(store, merchant_trans_id, error)
    if error == 0:
        logger.info(f"Click payment completed: {merchant_trans_id}")
    return result
