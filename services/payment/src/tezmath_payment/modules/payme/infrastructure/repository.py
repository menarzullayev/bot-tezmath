from typing import Any

import asyncpg


class PaymeRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def order_exists(self, order_id: str) -> bool:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow("SELECT amount FROM transactions WHERE id = $1", order_id)
        return row is not None

    async def set_processing(self, payme_id: str, order_id: str) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE transactions SET payme_id = $1, status = 'processing' WHERE id = $2",
                payme_id,
                order_id,
            )

    async def mark_completed(self, payme_id: str) -> int | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "UPDATE transactions SET status = 'completed', perform_time = NOW() "
                "WHERE payme_id = $1 RETURNING user_id, amount, period",
                payme_id,
            )
        return int(row["user_id"]) if row else None

    async def mark_cancelled(self, payme_id: str) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE transactions SET status = 'cancelled', cancel_time = NOW() "
                "WHERE payme_id = $1",
                payme_id,
            )

    async def find_status(self, payme_id: str) -> tuple[str, Any] | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM transactions WHERE payme_id = $1", payme_id)
        if row is None:
            return None
        return str(row["status"]), row["created_at"]

    async def grant_premium(self, user_id: int) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """UPDATE users SET is_premium = TRUE,
                   subscription_end = GREATEST(NOW(), subscription_end) + ('1 month')::interval
                   WHERE id = $1""",
                user_id,
            )
