"""Premium grant shared by the Click and Payme flows (0008.45).

PostgreSQL's `GREATEST(NOW(), end) + interval '1 month'` is computed here so the SQL stays
portable: the new end is max(now, current end) plus one calendar month, clamped to the month's
last day. The read and the write run in one transaction, locking the row where supported.
"""

import calendar
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection

from tezmath_payment.shared.schema import users


def add_one_month(moment: datetime) -> datetime:
    year = moment.year + moment.month // 12
    month = moment.month % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


async def grant_premium(conn: AsyncConnection, user_id: int) -> None:
    now = datetime.now(UTC)
    row = (
        await conn.execute(
            sa.select(users.c.subscription_end).where(users.c.id == user_id).with_for_update()
        )
    ).first()
    if row is None:
        return
    end = row.subscription_end
    base = end if end is not None and end > now else now
    await conn.execute(
        sa.update(users)
        .where(users.c.id == user_id)
        .values(is_premium=True, subscription_end=add_one_month(base))
    )
