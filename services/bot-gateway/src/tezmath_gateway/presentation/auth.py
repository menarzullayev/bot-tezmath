from typing import Any

from aiogram.types import User

from tezmath_gateway.modules.users.application.authorize import authorize
from tezmath_gateway.presentation.container import Container


async def authorize_user(container: Container, tg_user: User | None) -> dict[str, Any] | None:
    """Return the stored user, or None when the sender is missing or banned."""
    if tg_user is None:
        return None
    return await authorize(
        container.users,
        telegram_id=tg_user.id,
        username=tg_user.username,
        full_name=tg_user.full_name,
    )
