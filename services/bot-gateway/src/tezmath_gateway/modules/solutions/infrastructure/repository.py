from typing import Any

from sqlalchemy import func, select, update

from tezmath_gateway.shared.db import get_engine
from tezmath_gateway.shared.schema import solutions, users, utcnow


class SqlSolutionStore:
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
        engine = await get_engine()
        async with engine.begin() as conn:
            result = await conn.execute(
                solutions.insert().values(
                    user_id=user_id,
                    input_type=input_type,
                    input_text=input_text,
                    solution_text=solution_text,
                    model_used=model_used,
                    tokens_used=tokens_used,
                    created_at=utcnow(),
                )
            )
        pk = result.inserted_primary_key
        if pk is None:
            raise RuntimeError("solution insert returned no primary key")
        return int(pk[0])

    async def rate(self, solution_id: int, user_id: int, stars: int) -> None:
        engine = await get_engine()
        async with engine.begin() as conn:
            await conn.execute(
                update(solutions)
                .where(solutions.c.id == solution_id, solutions.c.user_id == user_id)
                .values(rating=stars)
            )

    async def history(self, user_id: int, limit: int) -> list[dict[str, Any]]:
        engine = await get_engine()
        async with engine.connect() as conn:
            rows = await conn.execute(
                select(solutions.c.id, solutions.c.input_text, solutions.c.created_at)
                .where(solutions.c.user_id == user_id)
                .order_by(solutions.c.created_at.desc(), solutions.c.id.desc())
                .limit(limit)
            )
            return [dict(r) for r in rows.mappings()]

    async def user_stats(self, user_id: int) -> dict[str, Any]:
        engine = await get_engine()
        async with engine.connect() as conn:
            joined = (
                await conn.execute(select(users.c.created_at).where(users.c.id == user_id))
            ).scalar()
            if joined is None:
                return {"total_solutions": 0, "avg_rating": 0.0, "joined_at": "—"}
            agg = (
                await conn.execute(
                    select(
                        func.count(solutions.c.id).label("total"),
                        func.avg(solutions.c.rating).label("avg"),
                    ).where(solutions.c.user_id == user_id)
                )
            ).one()
        avg = float(agg.avg) if agg.avg is not None else 0.0
        return {
            "total_solutions": int(agg.total),
            "avg_rating": round(avg, 1),
            "joined_at": str(joined)[:10],
        }
