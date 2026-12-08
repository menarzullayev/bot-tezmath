from typing import Any

from tezmath_gateway.shared.db import get_db


async def _fetchone(db: Any, sql: str) -> Any:
    cursor = await db.execute(sql)
    return await cursor.fetchone()


class SqliteAdminStatsStore:
    async def stats(self) -> dict[str, Any]:
        db = await get_db()
        u = await _fetchone(
            db,
            """SELECT COUNT(*) AS total_users, SUM(is_premium) AS premium_users,
                      SUM(CASE WHEN created_at >= date('now','-7 days') THEN 1 ELSE 0 END)
                      AS new_users_7d
               FROM users""",
        )
        s = await _fetchone(
            db,
            """SELECT COUNT(*) AS total_solutions,
                      SUM(CASE WHEN created_at >= date('now') THEN 1 ELSE 0 END) AS today_solutions
               FROM solutions""",
        )
        r = await _fetchone(
            db,
            """SELECT COALESCE(SUM(amount),0) AS monthly_revenue FROM transactions
               WHERE status='completed' AND created_at >= date('now','start of month')""",
        )
        return {
            "total_users": u["total_users"] or 0,
            "premium_users": u["premium_users"] or 0,
            "new_users_7d": u["new_users_7d"] or 0,
            "total_solutions": s["total_solutions"] or 0,
            "today_solutions": s["today_solutions"] or 0,
            "monthly_revenue": r["monthly_revenue"] or 0,
        }
