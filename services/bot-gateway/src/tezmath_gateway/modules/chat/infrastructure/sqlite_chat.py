from typing import Any

from tezmath_gateway.shared.db import get_db


class SqliteChatStore:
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
        db = await get_db()
        await db.execute(
            """INSERT INTO chat_messages
                   (chat_id, user_id, username, full_name, text, has_image, image_desc, file_id)
               VALUES (?,?,?,?,?,?,?,?)""",
            (chat_id, user_id, username, full_name, text, int(has_image), image_desc, file_id),
        )
        await db.commit()

    async def recent(self, chat_id: int, limit: int) -> list[dict[str, Any]]:
        db = await get_db()
        cursor = await db.execute(
            """SELECT full_name, username, text, has_image, image_desc, file_id
               FROM chat_messages
               WHERE chat_id=?
               ORDER BY created_at DESC
               LIMIT ?""",
            (chat_id, limit),
        )
        rows = list(await cursor.fetchall())
        return [dict(r) for r in reversed(rows)]
