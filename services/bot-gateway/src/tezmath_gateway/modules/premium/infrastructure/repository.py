import uuid
from calendar import monthrange
from datetime import datetime

from tezmath_gateway.shared.db import get_engine
from tezmath_gateway.shared.schema import transactions, users, utcnow


def add_months(moment: datetime, months: int) -> datetime:
    """Calendar month addition; the day is clamped to the month's last day."""
    index = moment.month - 1 + months
    year, month = moment.year + index // 12, index % 12 + 1
    day = min(moment.day, monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


class SqlPremiumStore:
    async def activate(self, user_id: int, months: int, method: str, amount: int) -> None:
        now = utcnow()
        engine = await get_engine()
        async with engine.begin() as conn:
            await conn.execute(
                users.update()
                .where(users.c.id == user_id)
                .values(
                    is_premium=1,
                    subscription_end=add_months(now, months),
                    updated_at=now,
                )
            )
            await conn.execute(
                transactions.insert().values(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    amount=amount,
                    method=method,
                    status="completed",
                    created_at=now,
                )
            )
