from contextlib import suppress
from datetime import datetime
from typing import Any

from tezmath_gateway.shared.db import get_db


class SqliteSolutionStore:
    async def save(
        self,
        *,
        user_id: int,
        input_type: str,
        input_text: str,
        solution_text: str,
        model_used: str,
        tokens_used: int,
    ) -> int:
        db = await get_db()
        cursor = await db.execute(
            """INSERT INTO solutions
               (user_id, input_type, input_text, solution_text, model_used, tokens_used)
               VALUES (?,?,?,?,?,?)""",
            (user_id, input_type, input_text, solution_text, model_used, tokens_used),
        )
        await db.commit()
        return cursor.lastrowid or 0

    async def rate(self, solution_id: int, user_id: int, stars: int) -> None:
        db = await get_db()
        await db.execute(
            "UPDATE solutions SET rating=? WHERE id=? AND user_id=?",
            (stars, solution_id, user_id),
        )
        await db.commit()

    async def history(self, user_id: int, limit: int) -> list[dict[str, Any]]:
        db = await get_db()
        cursor = await db.execute(
            """SELECT id, input_text, created_at FROM solutions
               WHERE user_id=? ORDER BY created_at DESC LIMIT ?""",
            (user_id, limit),
        )
        result: list[dict[str, Any]] = []
        for r in await cursor.fetchall():
            d = dict(r)
            with suppress(Exception):  # legacy: keep the raw value if it does not parse
                d["created_at"] = datetime.fromisoformat(d["created_at"])
            result.append(d)
        return result

    async def user_stats(self, user_id: int) -> dict[str, Any]:
        db = await get_db()
        cursor = await db.execute(
            """SELECT COUNT(s.id) AS total_solutions,
                      COALESCE(AVG(s.rating), 0.0) AS avg_rating,
                      u.created_at AS joined_at
               FROM users u
               LEFT JOIN solutions s ON s.user_id = u.id
               WHERE u.id=?
               GROUP BY u.created_at""",
            (user_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return {"total_solutions": 0, "avg_rating": 0.0, "joined_at": "—"}
        return {
            "total_solutions": row["total_solutions"],
            "avg_rating": round(float(row["avg_rating"]), 1),
            "joined_at": str(row["joined_at"])[:10],
        }
