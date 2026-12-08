import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from tezmath_notification.shared.schema import users


async def fetch_recipient_ids(engine: AsyncEngine) -> list[int]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            sa.select(users.c.telegram_id).where(users.c.is_banned.is_(False)).order_by(users.c.id)
        )
        return [int(r.telegram_id) for r in rows]
