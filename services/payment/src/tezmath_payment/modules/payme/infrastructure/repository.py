from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from tezmath_payment.shared.schema import transactions
from tezmath_payment.shared.subscriptions import grant_premium


class PaymeRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def order_exists(self, order_id: str) -> bool:
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.select(transactions.c.amount).where(transactions.c.id == order_id)
                )
            ).first()
        return row is not None

    async def set_processing(self, payme_id: str, order_id: str) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                sa.update(transactions)
                .where(transactions.c.id == order_id)
                .values(payme_id=payme_id, status="processing")
            )

    async def mark_completed(self, payme_id: str) -> int | None:
        async with self._engine.begin() as conn:
            row = (
                await conn.execute(
                    sa.select(transactions.c.user_id)
                    .where(transactions.c.payme_id == payme_id)
                    .with_for_update()
                )
            ).first()
            if row is None:
                return None
            await conn.execute(
                sa.update(transactions)
                .where(transactions.c.payme_id == payme_id)
                .values(status="completed", perform_time=datetime.now(UTC))
            )
        return int(row.user_id)

    async def mark_cancelled(self, payme_id: str) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                sa.update(transactions)
                .where(transactions.c.payme_id == payme_id)
                .values(status="cancelled", cancel_time=datetime.now(UTC))
            )

    async def find_status(self, payme_id: str) -> tuple[str, Any] | None:
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.select(transactions.c.status, transactions.c.created_at).where(
                        transactions.c.payme_id == payme_id
                    )
                )
            ).first()
        if row is None:
            return None
        return str(row.status), row.created_at

    async def grant_premium(self, user_id: int) -> None:
        async with self._engine.begin() as conn:
            await grant_premium(conn, user_id)
