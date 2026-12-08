import secrets
import string
from typing import Any

from sqlalchemy import select, update

from tezmath_gateway.shared.db import get_engine
from tezmath_gateway.shared.schema import users, utcnow


def _rand_code() -> str:
    # 8 chars, as before; secrets keeps the code unguessable
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(8))


class SqlUserStore:
    async def get_or_create(
        self, *, telegram_id: int, username: str | None, full_name: str
    ) -> dict[str, Any]:
        engine = await get_engine()
        async with engine.begin() as conn:
            row = (
                (await conn.execute(select(users).where(users.c.telegram_id == telegram_id)))
                .mappings()
                .first()
            )
            if row is not None:
                # quirk kept (pinned by tests): the returned dict is the row read before this UPDATE
                await conn.execute(
                    update(users)
                    .where(users.c.telegram_id == telegram_id)
                    .values(username=username, full_name=full_name, updated_at=utcnow())
                )
                return dict(row)

            now = utcnow()
            result = await conn.execute(
                users.insert().values(
                    telegram_id=telegram_id,
                    username=username,
                    full_name=full_name,
                    referral_code=_rand_code(),
                    created_at=now,
                    updated_at=now,
                )
            )
            pk = result.inserted_primary_key
            if pk is None:
                raise RuntimeError("user insert returned no primary key")
            created = (
                (await conn.execute(select(users).where(users.c.id == pk[0]))).mappings().one()
            )
            return dict(created)

    async def set_language(self, user_id: int, lang: str) -> None:
        engine = await get_engine()
        async with engine.begin() as conn:
            await conn.execute(
                update(users)
                .where(users.c.id == user_id)
                .values(language=lang, updated_at=utcnow())
            )

    async def apply_referral(self, user_id: int, ref_code: str) -> None:
        engine = await get_engine()
        async with engine.begin() as conn:
            referrer = (
                await conn.execute(select(users.c.id).where(users.c.referral_code == ref_code))
            ).first()
            if referrer is not None and referrer.id != user_id:
                await conn.execute(
                    update(users)
                    .where(users.c.id == user_id, users.c.referred_by.is_(None))
                    .values(referred_by=referrer.id)
                )

    async def ban(self, telegram_id: int) -> None:
        engine = await get_engine()
        async with engine.begin() as conn:
            await conn.execute(
                update(users)
                .where(users.c.telegram_id == telegram_id)
                .values(is_banned=1, updated_at=utcnow())
            )

    async def active_telegram_ids(self) -> list[int]:
        engine = await get_engine()
        async with engine.connect() as conn:
            result = await conn.execute(
                select(users.c.telegram_id).where(users.c.is_banned == 0).order_by(users.c.id)
            )
            return [int(value) for value in result.scalars()]

    async def is_banned(self, telegram_id: int) -> bool:
        engine = await get_engine()
        async with engine.connect() as conn:
            value = (
                await conn.execute(
                    select(users.c.is_banned).where(users.c.telegram_id == telegram_id)
                )
            ).scalar()
        return bool(value)
