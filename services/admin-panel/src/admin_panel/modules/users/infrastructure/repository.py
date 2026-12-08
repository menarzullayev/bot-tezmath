from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from admin_panel.shared.paging import page_offset
from admin_panel.shared.schema import users


class UserRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def list_users(
        self, page: int, per_page: int, search: str, is_premium: bool | None
    ) -> dict[str, Any]:
        offset = page_offset(page, per_page)
        conditions: list[sa.ColumnElement[bool]] = []
        if search:
            pattern = f"%{search}%"
            conditions.append(
                sa.or_(users.c.full_name.ilike(pattern), users.c.username.ilike(pattern))
            )
        if is_premium is not None:
            conditions.append(users.c.is_premium == is_premium)
        condition = sa.and_(sa.true(), *conditions)

        async with self._engine.connect() as conn:
            rows = await conn.execute(
                sa.select(
                    users.c.id,
                    users.c.telegram_id,
                    users.c.username,
                    users.c.full_name,
                    users.c.is_premium,
                    users.c.is_banned,
                    users.c.created_at,
                )
                .where(condition)
                .order_by(users.c.created_at.desc())
                .limit(per_page)
                .offset(offset)
            )
            total = await conn.scalar(
                sa.select(sa.func.count()).select_from(users).where(condition)
            )

        return {"total": total, "page": page, "items": [dict(r._mapping) for r in rows]}

    async def set_banned(self, user_id: int, banned: bool) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                sa.update(users)
                .where(users.c.id == user_id)
                .values(is_banned=banned, updated_at=datetime.now(UTC))
            )
