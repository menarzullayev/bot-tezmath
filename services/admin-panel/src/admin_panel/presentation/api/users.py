from typing import Any

from fastapi import APIRouter, Depends, Query

from admin_panel.modules.users.application import use_cases
from admin_panel.modules.users.infrastructure.repository import UserRepository
from admin_panel.presentation.deps import verify_token
from admin_panel.shared.db import get_engine

router = APIRouter(dependencies=[Depends(verify_token)])


@router.get("")
async def list_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    search: str = Query(""),
    is_premium: bool | None = Query(None),
) -> dict[str, Any]:
    store = UserRepository(await get_engine())
    return await use_cases.list_users(store, page, per_page, search, is_premium)


@router.patch("/{user_id}/ban")
async def toggle_ban(user_id: int, banned: bool) -> dict[str, bool]:
    store = UserRepository(await get_engine())
    await use_cases.toggle_ban(store, user_id, banned)
    return {"ok": True}
