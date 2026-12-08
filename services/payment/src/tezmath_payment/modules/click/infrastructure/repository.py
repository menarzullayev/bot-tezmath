import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from tezmath_payment.shared.schema import transactions
from tezmath_payment.shared.subscriptions import grant_premium


class ClickRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def transaction_exists(self, order_id: str) -> bool:
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.select(transactions.c.id).where(transactions.c.id == order_id)
                )
            ).first()
        return row is not None

    async def mark_cancelled(self, order_id: str) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                sa.update(transactions)
                .where(transactions.c.id == order_id)
                .values(status="cancelled")
            )

    async def mark_completed(self, order_id: str) -> int | None:
        async with self._engine.begin() as conn:
            row = (
                await conn.execute(
                    sa.select(transactions.c.user_id)
                    .where(transactions.c.id == order_id)
                    .with_for_update()
                )
            ).first()
            if row is None:
                return None
            await conn.execute(
                sa.update(transactions)
                .where(transactions.c.id == order_id)
                .values(status="completed")
            )
        return int(row.user_id)

    async def grant_premium(self, user_id: int) -> None:
        async with self._engine.begin() as conn:
            await grant_premium(conn, user_id)
