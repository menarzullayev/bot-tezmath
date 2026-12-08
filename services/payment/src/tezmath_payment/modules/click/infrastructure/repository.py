import asyncpg


class ClickRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def transaction_exists(self, order_id: str) -> bool:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow("SELECT id FROM transactions WHERE id = $1", order_id)
        return row is not None

    async def mark_cancelled(self, order_id: str) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE transactions SET status = 'cancelled' WHERE id = $1", order_id
            )

    async def mark_completed(self, order_id: str) -> int | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "UPDATE transactions SET status = 'completed' WHERE id = $1 RETURNING user_id",
                order_id,
            )
        return int(row["user_id"]) if row else None

    async def grant_premium(self, user_id: int) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET is_premium = TRUE, "
                "subscription_end = GREATEST(NOW(), subscription_end) + '1 month'::interval "
                "WHERE id = $1",
                user_id,
            )
