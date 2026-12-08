from datetime import timedelta
from typing import Any

from sqlalchemy import case, func, select

from tezmath_gateway.shared.db import get_engine
from tezmath_gateway.shared.schema import solutions, transactions, users, utcnow


class SqlAdminStatsStore:
    async def stats(self) -> dict[str, Any]:
        # Cutoffs are UTC midnights, as the old date('now', ...) comparisons were.
        today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        week_ago = today - timedelta(days=7)
        month_start = today.replace(day=1)
        engine = await get_engine()
        async with engine.connect() as conn:
            u = (
                await conn.execute(
                    select(
                        func.count().label("total_users"),
                        func.sum(users.c.is_premium).label("premium_users"),
                        func.sum(case((users.c.created_at >= week_ago, 1), else_=0)).label(
                            "new_users_7d"
                        ),
                    )
                )
            ).one()
            s = (
                await conn.execute(
                    select(
                        func.count().label("total_solutions"),
                        func.sum(case((solutions.c.created_at >= today, 1), else_=0)).label(
                            "today_solutions"
                        ),
                    )
                )
            ).one()
            revenue = (
                await conn.execute(
                    select(func.coalesce(func.sum(transactions.c.amount), 0)).where(
                        transactions.c.status == "completed",
                        transactions.c.created_at >= month_start,
                    )
                )
            ).scalar()
        return {
            "total_users": u.total_users or 0,
            "premium_users": int(u.premium_users or 0),
            "new_users_7d": int(u.new_users_7d or 0),
            "total_solutions": s.total_solutions or 0,
            "today_solutions": int(s.today_solutions or 0),
            "monthly_revenue": int(revenue or 0),
        }
