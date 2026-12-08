"""Tables ai-solver reads and writes (0008.45). It owns none: `users` belongs to bot-gateway and
`solutions` is defined by database/migrations and read by admin-panel. Nothing here is migrated.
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
            raise ValueError("naive datetime: ai-solver stores only aware UTC times")
        utc = value.astimezone(UTC)
        return utc if dialect.name == "postgresql" else utc.replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


solutions = sa.Table(
    "solutions",
    metadata,
    sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
    sa.Column("user_id", sa.BigInteger, nullable=False),
    sa.Column("input_type", sa.String(32), nullable=False),
    sa.Column("input_text", sa.Text, nullable=False),
    sa.Column("solution_text", sa.Text, nullable=False),
    sa.Column("model_used", sa.String(64), nullable=False),
    sa.Column("tokens_used", sa.Integer, nullable=False),
    sa.Column("created_at", UTCDateTime(), nullable=False),
)

users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
    sa.Column("telegram_id", sa.BigInteger, nullable=False, unique=True),
)
