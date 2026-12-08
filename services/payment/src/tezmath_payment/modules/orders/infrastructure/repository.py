import asyncpg


class OrderRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert_pending(
        self, order_id: str, user_id: int, amount: int, method: str, period: str
    ) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO transactions (id, user_id, amount, method, status, period, created_at)
                VALUES ($1, $2, $3, $4, 'pending', $5, NOW())
                """,
                order_id,
                user_id,
                amount,
                method,
                period,
            )
