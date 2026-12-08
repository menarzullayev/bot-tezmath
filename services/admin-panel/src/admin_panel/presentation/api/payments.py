from typing import Any

from fastapi import APIRouter, Depends, Query

from admin_panel.modules.payments.application import use_cases
from admin_panel.modules.payments.infrastructure.repository import PaymentRepository
from admin_panel.presentation.deps import verify_token
from admin_panel.shared.db import get_engine

router = APIRouter(dependencies=[Depends(verify_token)])


@router.get("")
async def list_payments(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    status: str | None = Query(None),
) -> dict[str, Any]:
    store = PaymentRepository(await get_engine())
    return await use_cases.list_payments(store, page, per_page, status)
