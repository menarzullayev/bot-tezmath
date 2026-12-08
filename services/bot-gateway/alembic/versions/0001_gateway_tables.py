"""Gateway tables: users (owned here), solutions, transactions, chat_messages (0008.45).

Create-if-missing: a database that already has a table (the legacy SQLite schema, or payment's
transactions table) keeps its rows and columns. Downgrade does nothing, so no data is dropped.

Revision ID: 0001
Revises:
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _create_missing(table: str, *columns: sa.Column | sa.Index, indexes: tuple = ()) -> None:
    if sa.inspect(op.get_bind()).has_table(table):
        return
    op.create_table(table, *columns)
    for name, cols in indexes:
        op.create_index(name, table, cols)


def upgrade() -> None:
    _create_missing(
        "users",
        sa.Column("id", _PK, primary_key=True, autoincrement=True),
        sa.Column("telegram_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("language", sa.String(8), nullable=False, server_default="uz"),
        sa.Column("is_premium", sa.Integer, nullable=False, server_default="0"),
        sa.Column("is_banned", sa.Integer, nullable=False, server_default="0"),
        sa.Column("subscription_end", sa.DateTime, nullable=True),
        sa.Column("referral_code", sa.String(16), nullable=True, unique=True),
        sa.Column("referred_by", _PK, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    _create_missing(
        "solutions",
        sa.Column("id", _PK, primary_key=True, autoincrement=True),
        sa.Column("user_id", _PK, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("input_type", sa.String(16), nullable=False),
        sa.Column("input_text", sa.Text, nullable=False),
        sa.Column("solution_text", sa.Text, nullable=False),
        sa.Column("model_used", sa.String(64), nullable=False),
        sa.Column("tokens_used", sa.Integer, nullable=False),
        sa.Column("rating", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        indexes=(("idx_solutions_user_created", ["user_id", "created_at"]),),
    )
    _create_missing(
        "transactions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", _PK, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("period", sa.String(16), nullable=False, server_default="monthly"),
        sa.Column("payme_id", sa.Text, nullable=True),
        sa.Column("cancel_time", sa.DateTime, nullable=True),
        sa.Column("perform_time", sa.DateTime, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        indexes=(
            ("idx_transactions_user_id", ["user_id"]),
            ("idx_transactions_status", ["status"]),
            ("idx_transactions_created_at", ["created_at"]),
        ),
    )
    _create_missing(
        "chat_messages",
        sa.Column("id", _PK, primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger, nullable=False),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("text", sa.Text, nullable=True),
        sa.Column("has_image", sa.Integer, nullable=False),
        sa.Column("image_desc", sa.Text, nullable=True),
        sa.Column("file_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        indexes=(("idx_chat_messages_lookup", ["chat_id", "created_at"]),),
    )


def downgrade() -> None:
    """No-op: user, solution and payment history is never dropped by a migration."""
