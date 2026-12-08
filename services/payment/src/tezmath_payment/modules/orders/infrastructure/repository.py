from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from tezmath_payment.shared.schema import transactions


class OrderRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def insert_pending(
        self, order_id: str, user_id: int, amount: int, method: str, period: str
    ) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                sa.insert(transactions).values(
                    id=order_id,
                    user_id=user_id,
                    amount=amount,
                    method=method,
                    status="pending",
                    period=period,
                    created_at=datetime.now(UTC),
                )
            )
