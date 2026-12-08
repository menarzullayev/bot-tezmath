"""Tables notification reads (0008.45). It owns none: `users` belongs to bot-gateway.

Only the columns the broadcast query reads are declared; nothing here is created or migrated.
"""

import sqlalchemy as sa

metadata = sa.MetaData()

users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
    sa.Column("telegram_id", sa.BigInteger, nullable=False, unique=True),
    sa.Column("is_banned", sa.Boolean, nullable=False, default=False),
)
