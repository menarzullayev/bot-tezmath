from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from admin_panel.shared.paging import page_offset
from admin_panel.shared.schema import transactions, users


class PaymentRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def list_payments(self, page: int, per_page: int, status: str | None) -> dict[str, Any]:
        offset = page_offset(page, per_page)
        condition = transactions.c.status == status if status else sa.true()

        async with self._engine.connect() as conn:
            rows = await conn.execute(
                sa.select(
                    transactions.c.id,
                    transactions.c.user_id,
                    users.c.username,
                    users.c.full_name,
                    transactions.c.amount,
                    transactions.c.method,
                    transactions.c.status,
                    transactions.c.created_at,
                )
                .select_from(transactions.join(users, users.c.id == transactions.c.user_id))
                .where(condition)
                .order_by(transactions.c.created_at.desc())
                .limit(per_page)
                .offset(offset)
            )
            total = await conn.scalar(
                sa.select(sa.func.count()).select_from(transactions).where(condition)
            )

        return {"total": total, "page": page, "items": [dict(r._mapping) for r in rows]}
