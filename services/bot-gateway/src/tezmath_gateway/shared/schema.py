"""Tables bot-gateway reads and writes (0008.43, 0008.45).

`users` is owned here: payment and admin-panel read it. `transactions` has the same shape as the
payment service's table (payment's Alembic 0001 is create-if-missing too), so either service may
create it first.
Timestamps are naive UTC on every backend, set in Python so the engines agree.
"""

from datetime import UTC, datetime

import sqlalchemy as sa

metadata = sa.MetaData()

# SQLite needs INTEGER for autoincrement keys; PostgreSQL and MySQL take BIGINT.
_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


users = sa.Table(
    "users",
    metadata,
    sa.Column("id", _PK, primary_key=True, autoincrement=True),
    sa.Column("telegram_id", sa.BigInteger, nullable=False, unique=True),
    sa.Column("username", sa.String(255), nullable=True),
    sa.Column("full_name", sa.String(255), nullable=False),
    sa.Column("language", sa.String(8), nullable=False, default="uz"),
    sa.Column("is_premium", sa.Integer, nullable=False, default=0),
    sa.Column("is_banned", sa.Integer, nullable=False, default=0),
    sa.Column("subscription_end", sa.DateTime, nullable=True),
    sa.Column("referral_code", sa.String(16), nullable=True, unique=True),
    sa.Column("referred_by", _PK, sa.ForeignKey("users.id"), nullable=True),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.Column("updated_at", sa.DateTime, nullable=False, default=utcnow),
)

solutions = sa.Table(
    "solutions",
    metadata,
    sa.Column("id", _PK, primary_key=True, autoincrement=True),
    sa.Column("user_id", _PK, sa.ForeignKey("users.id"), nullable=False),
    sa.Column("input_type", sa.String(16), nullable=False),
    sa.Column("input_text", sa.Text, nullable=False, default=""),
    sa.Column("solution_text", sa.Text, nullable=False),
    sa.Column("model_used", sa.String(64), nullable=False, default=""),
    sa.Column("tokens_used", sa.Integer, nullable=False, default=0),
    sa.Column("rating", sa.Integer, nullable=True),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.Index("idx_solutions_user_created", "user_id", "created_at"),
)

transactions = sa.Table(
    "transactions",
    metadata,
    sa.Column("id", sa.String(64), primary_key=True),
    sa.Column("user_id", _PK, sa.ForeignKey("users.id"), nullable=False),
    sa.Column("amount", sa.Integer, nullable=False),
    sa.Column("method", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, default="pending"),
    sa.Column("period", sa.String(16), nullable=False, default="monthly"),
    sa.Column("payme_id", sa.Text, nullable=True),
    sa.Column("cancel_time", sa.DateTime, nullable=True),
    sa.Column("perform_time", sa.DateTime, nullable=True),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
)

chat_messages = sa.Table(
    "chat_messages",
    metadata,
    sa.Column("id", _PK, primary_key=True, autoincrement=True),
    sa.Column("chat_id", sa.BigInteger, nullable=False),
    sa.Column("user_id", sa.BigInteger, nullable=False),
    sa.Column("username", sa.String(255), nullable=True),
    sa.Column("full_name", sa.String(255), nullable=False, default=""),
    sa.Column("text", sa.Text, nullable=True),
    sa.Column("has_image", sa.Integer, nullable=False, default=0),
    sa.Column("image_desc", sa.Text, nullable=True),
    sa.Column("file_id", sa.String(255), nullable=True),
    sa.Column("created_at", sa.DateTime, nullable=False, default=utcnow),
    sa.Index("idx_chat_messages_lookup", "chat_id", "created_at"),
)
