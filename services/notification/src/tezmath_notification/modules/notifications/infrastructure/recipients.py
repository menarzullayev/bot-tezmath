import asyncpg


async def fetch_recipient_ids(pool: asyncpg.Pool) -> list[int]:
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT telegram_id FROM users WHERE is_banned = FALSE ORDER BY id")
    return [int(r["telegram_id"]) for r in rows]
