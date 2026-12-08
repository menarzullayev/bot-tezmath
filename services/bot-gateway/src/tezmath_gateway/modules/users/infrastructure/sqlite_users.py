import secrets
import string
from typing import Any

from tezmath_gateway.shared.db import get_db


def _rand_code() -> str:
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(8))


class SqliteUserStore:
    async def get_or_create(
        self, *, telegram_id: int, username: str | None, full_name: str
    ) -> dict[str, Any]:
        db = await get_db()
        cursor = await db.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,))
        row = await cursor.fetchone()

        if row:
            # quirk kept (pinned by tests): the returned dict is the row read before this UPDATE
            await db.execute(
                """UPDATE users SET username=?, full_name=?, updated_at=datetime('now')
                   WHERE telegram_id=?""",
                (username, full_name, telegram_id),
            )
            await db.commit()
            return dict(row)

        cursor = await db.execute(
            "INSERT INTO users (telegram_id, username, full_name, referral_code) VALUES (?,?,?,?)",
            (telegram_id, username, full_name, _rand_code()),
        )
        await db.commit()
        cursor = await db.execute("SELECT * FROM users WHERE id=?", (cursor.lastrowid,))
        row = await cursor.fetchone()
        if row is None:
            raise RuntimeError("inserted user row not found")
        return dict(row)

    async def set_language(self, user_id: int, lang: str) -> None:
        db = await get_db()
        await db.execute(
            "UPDATE users SET language=?, updated_at=datetime('now') WHERE id=?",
            (lang, user_id),
        )
        await db.commit()

    async def apply_referral(self, user_id: int, ref_code: str) -> None:
        db = await get_db()
        cursor = await db.execute("SELECT id FROM users WHERE referral_code=?", (ref_code,))
        row = await cursor.fetchone()
        if row and row["id"] != user_id:
            await db.execute(
                "UPDATE users SET referred_by=? WHERE id=? AND referred_by IS NULL",
                (row["id"], user_id),
            )
            await db.commit()

    async def ban(self, telegram_id: int) -> None:
        db = await get_db()
        await db.execute(
            "UPDATE users SET is_banned=1, updated_at=datetime('now') WHERE telegram_id=?",
            (telegram_id,),
        )
        await db.commit()

    async def is_banned(self, telegram_id: int) -> bool:
        db = await get_db()
        cursor = await db.execute("SELECT is_banned FROM users WHERE telegram_id=?", (telegram_id,))
        row = await cursor.fetchone()
        return bool(row and row["is_banned"])
