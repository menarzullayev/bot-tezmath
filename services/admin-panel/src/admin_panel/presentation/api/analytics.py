from typing import Any

from fastapi import APIRouter, Depends

from admin_panel.modules.analytics.application import use_cases
from admin_panel.modules.analytics.infrastructure.repository import AnalyticsRepository
from admin_panel.presentation.deps import verify_token
from admin_panel.shared.db import get_engine

router = APIRouter(dependencies=[Depends(verify_token)])


@router.get("/overview")
async def overview() -> dict[str, Any]:
    return await use_cases.overview(AnalyticsRepository(await get_engine()))


@router.get("/daily")
async def daily_stats(days: int = 30) -> list[dict[str, Any]]:
    return await use_cases.daily(AnalyticsRepository(await get_engine()), days)
