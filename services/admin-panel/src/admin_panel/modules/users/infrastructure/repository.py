from typing import Any

import asyncpg

from admin_panel.shared.paging import page_offset


class UserRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list_users(
        self, page: int, per_page: int, search: str, is_premium: bool | None
    ) -> dict[str, Any]:
        offset = page_offset(page, per_page)
        conditions: list[str] = []
        params: list[Any] = []

        if search:
            params.append(f"%{search}%")
            conditions.append(f"(full_name ILIKE ${len(params)} OR username ILIKE ${len(params)})")

        if is_premium is not None:
            params.append(is_premium)
            conditions.append(f"is_premium = ${len(params)}")

        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        params += [per_page, offset]

        async with self._pool.acquire() as conn:
            # S608: only fixed SQL fragments are interpolated; every value is a bind parameter
            rows = await conn.fetch(
                "SELECT id, telegram_id, username, full_name, is_premium, is_banned, created_at "  # noqa: S608
                f"FROM users {where} ORDER BY created_at DESC "
                f"LIMIT ${len(params) - 1} OFFSET ${len(params)}",
                *params,
            )
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM users {where}",  # noqa: S608
                *params[:-2],
            )

        return {"total": total, "page": page, "items": [dict(r) for r in rows]}

    async def set_banned(self, user_id: int, banned: bool) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET is_banned = $1, updated_at = NOW() WHERE id = $2",
                banned,
                user_id,
            )
