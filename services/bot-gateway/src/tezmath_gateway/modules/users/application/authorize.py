import logging
from typing import Any

from tezmath_gateway.modules.users.domain.ports import UserStore

logger = logging.getLogger(__name__)


async def authorize(
    store: UserStore, *, telegram_id: int, username: str | None, full_name: str
) -> dict[str, Any] | None:
    """Upsert the Telegram user; return None when banned (same rule as the old AuthMiddleware)."""
    user = await store.get_or_create(
        telegram_id=telegram_id, username=username, full_name=full_name
    )
    if user.get("is_banned"):
        logger.warning(f"Banned user attempt: {telegram_id}")
        return None
    return user
