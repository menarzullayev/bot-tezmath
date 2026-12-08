from typing import Any

from sqlalchemy import select

from tezmath_gateway.shared.db import get_engine
from tezmath_gateway.shared.schema import chat_messages, utcnow


class SqlChatStore:
    async def save_message(
        self,
        *,
        chat_id: int,
        user_id: int,
        username: str | None,
        full_name: str,
        text: str | None,
        has_image: bool,
        image_desc: str | None,
        file_id: str | None = None,
    ) -> None:
        engine = await get_engine()
        async with engine.begin() as conn:
            await conn.execute(
                chat_messages.insert().values(
                    chat_id=chat_id,
                    user_id=user_id,
                    username=username,
                    full_name=full_name,
                    text=text,
                    has_image=int(has_image),
                    image_desc=image_desc,
                    file_id=file_id,
                    created_at=utcnow(),
                )
            )

    async def recent(self, chat_id: int, limit: int) -> list[dict[str, Any]]:
        engine = await get_engine()
        async with engine.connect() as conn:
            rows = await conn.execute(
                select(
                    chat_messages.c.full_name,
                    chat_messages.c.username,
                    chat_messages.c.text,
                    chat_messages.c.has_image,
                    chat_messages.c.image_desc,
                    chat_messages.c.file_id,
                )
                .where(chat_messages.c.chat_id == chat_id)
                .order_by(chat_messages.c.created_at.desc(), chat_messages.c.id.desc())
                .limit(limit)
            )
            return [dict(r) for r in reversed(list(rows.mappings()))]
