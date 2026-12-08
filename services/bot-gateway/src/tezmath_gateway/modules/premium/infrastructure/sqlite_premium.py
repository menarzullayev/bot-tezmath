import uuid

from tezmath_gateway.shared.db import get_db


class SqlitePremiumStore:
    async def activate(self, user_id: int, months: int, method: str, amount: int) -> None:
        db = await get_db()
        await db.execute(
            """UPDATE users SET is_premium=1,
               subscription_end=datetime('now',? || ' months'),
               updated_at=datetime('now') WHERE id=?""",
            (f"+{months}", user_id),
        )
        await db.execute(
            """INSERT INTO transactions (id, user_id, amount, method, status)
               VALUES (?,?,?,?,'completed')""",
            (str(uuid.uuid4()), user_id, amount, method),
        )
        await db.commit()
