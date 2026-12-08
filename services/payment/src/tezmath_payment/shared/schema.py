"""Tables this service reads or writes (0008.45).

`transactions` is owned here (Alembic 0001). `users` belongs to bot-gateway: payment only reads
and updates it, and Alembic never creates or changes it (include_object in alembic/env.py).
"""

from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

metadata = sa.MetaData()


class UTCDateTime(TypeDecorator[datetime]):
    """Aware UTC datetimes on every engine; MySQL and SQLite store naive UTC (0008.43)."""

    impl = sa.DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime: payment stores only aware UTC times")
        utc = value.astimezone(UTC)
        return utc if dialect.name == "postgresql" else utc.replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
    sa.Column("telegram_id", sa.BigInteger, nullable=False, unique=True),
    sa.Column("is_premium", sa.Boolean, nullable=False, default=False),
    sa.Column("subscription_end", UTCDateTime(), nullable=True),
)

transactions = sa.Table(
    "transactions",
    metadata,
    sa.Column("id", sa.String(64), primary_key=True),
    sa.Column("user_id", sa.BigInteger, nullable=False),
    sa.Column("amount", sa.Integer, nullable=False),
    sa.Column("method", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, default="pending"),
    sa.Column("period", sa.String(16), nullable=False, default="monthly"),
    sa.Column("payme_id", sa.Text, nullable=True),
    sa.Column("cancel_time", UTCDateTime(), nullable=True),
    sa.Column("perform_time", UTCDateTime(), nullable=True),
    sa.Column("created_at", UTCDateTime(), nullable=False),
)
