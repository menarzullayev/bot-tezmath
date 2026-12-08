from typing import Any

import asyncpg

from admin_panel.shared.paging import page_offset


class PaymentRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list_payments(self, page: int, per_page: int, status: str | None) -> dict[str, Any]:
        offset = page_offset(page, per_page)
        where = "WHERE t.status = $1" if status else ""
        params: list[Any] = ([status] if status else []) + [per_page, offset]

        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                f"""SELECT t.id, t.user_id, u.username, u.full_name,
                           t.amount, t.method, t.status, t.created_at
                    FROM transactions t
                    JOIN users u ON u.id = t.user_id
                    {where}
                    ORDER BY t.created_at DESC
                    LIMIT ${len(params) - 1} OFFSET ${len(params)}""",  # noqa: S608
                *params,
            )
            total = await conn.fetchval(
                f"SELECT COUNT(*) FROM transactions t {where}",  # noqa: S608
                *params[:-2],
            )

        return {"total": total, "page": page, "items": [dict(r) for r in rows]}
