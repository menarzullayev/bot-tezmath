"""Test-only facade: the old flat query API, backed by the new module stores.

Lets the characterization assertions of PR1 stay byte-for-byte the same while the code moves.
"""

from typing import Any

from tezmath_gateway.modules.admin.infrastructure.repository import SqlAdminStatsStore
from tezmath_gateway.modules.chat.infrastructure.repository import SqlChatStore
from tezmath_gateway.modules.premium.infrastructure.repository import SqlPremiumStore
from tezmath_gateway.modules.solutions.infrastructure.repository import SqlSolutionStore
from tezmath_gateway.modules.users.infrastructure.repository import SqlUserStore

_users = SqlUserStore()
_solutions = SqlSolutionStore()
_premium = SqlPremiumStore()
_chat = SqlChatStore()
_admin = SqlAdminStatsStore()


async def get_or_create_user(**kwargs: Any) -> dict[str, Any]:
    return await _users.get_or_create(**kwargs)


async def is_user_banned(telegram_id: int) -> bool:
    return await _users.is_banned(telegram_id)


async def ban_user(telegram_id: int) -> None:
    await _users.ban(telegram_id)


async def get_user_stats(user_id: int) -> dict[str, Any]:
    return await _solutions.user_stats(user_id)


async def get_solution_history(user_id: int, limit: int = 5) -> list[dict[str, Any]]:
    return await _solutions.history(user_id, limit)


async def save_solution(**kwargs: Any) -> int:
    return await _solutions.save(**kwargs)


async def save_solution_rating(solution_id: int, user_id: int, stars: int) -> None:
    await _solutions.rate(solution_id, user_id, stars)


async def update_user_language(user_id: int, lang: str) -> None:
    await _users.set_language(user_id, lang)


async def apply_referral(user_id: int, ref_code: str) -> None:
    await _users.apply_referral(user_id, ref_code)


async def activate_premium(user_id: int, months: int, method: str, amount: int) -> None:
    await _premium.activate(user_id, months, method, amount)


async def save_chat_message(**kwargs: Any) -> None:
    await _chat.save_message(**kwargs)


async def get_recent_chat_messages(chat_id: int, limit: int = 10) -> list[dict[str, Any]]:
    return await _chat.recent(chat_id, limit)


async def get_admin_stats() -> dict[str, Any]:
    return await _admin.stats()
