from datetime import UTC, datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from admin_panel.shared.schema import solutions, transactions, users


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


class AnalyticsRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def overview(self) -> dict[str, Any]:
        now = datetime.now(UTC)
        week_ago = now - timedelta(days=7)
        month = _month_start(now)
        async with self._engine.connect() as conn:
            u = (
                await conn.execute(
                    sa.select(
                        sa.func.count().label("total"),
                        sa.func.count(sa.case((users.c.is_premium.is_(True), 1))).label("premium"),
                        sa.func.count(
                            sa.case((users.c.created_at >= sa.func.current_date(), 1))
                        ).label("today_new"),
                        sa.func.count(sa.case((users.c.created_at >= week_ago, 1))).label(
                            "week_new"
                        ),
                    ).select_from(users)
                )
            ).one()
            s = (
                await conn.execute(
                    sa.select(
                        sa.func.count().label("total"),
                        sa.func.count(
                            sa.case((solutions.c.created_at >= sa.func.current_date(), 1))
                        ).label("today"),
                        sa.func.coalesce(sa.func.avg(solutions.c.rating), 0).label("avg_rating"),
                    ).select_from(solutions)
                )
            ).one()
            r = (
                await conn.execute(
                    sa.select(
                        # SUM is DECIMAL on MySQL; cast so every engine returns a plain integer.
                        sa.cast(
                            sa.func.coalesce(
                                sa.func.sum(
                                    sa.case(
                                        (transactions.c.created_at >= month, transactions.c.amount)
                                    )
                                ),
                                0,
                            ),
                            sa.BigInteger,
                        ).label("monthly"),
                        sa.cast(
                            sa.func.coalesce(sa.func.sum(transactions.c.amount), 0),
                            sa.BigInteger,
                        ).label("total"),
                    )
                    .select_from(transactions)
                    .where(transactions.c.status == "completed")
                )
            ).one()
        return {
            "users": dict(u._mapping),
            "solutions": dict(s._mapping),
            "revenue": dict(r._mapping),
        }

    async def daily(self, days: int) -> list[dict[str, Any]]:
        day = sa.func.date(solutions.c.created_at)
        cutoff = datetime.now(UTC) - timedelta(days=days)
        async with self._engine.connect() as conn:
            rows = await conn.execute(
                sa.select(
                    day.label("date"),
                    sa.func.count().label("solutions"),
                    sa.func.count(sa.distinct(solutions.c.user_id)).label("active_users"),
                )
                .where(solutions.c.created_at >= cutoff)
                .group_by(day)
                .order_by(day)
            )
            return [dict(r._mapping) for r in rows]
