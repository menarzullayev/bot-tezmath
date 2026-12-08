"""Initial schema: the `transactions` table payment owns (0008.45).

Frozen on purpose: this revision does not import the application models. The table is created
only if missing, so a database that already has the legacy table
(database/migrations/001_initial.sql) is adopted in place: its rows and constraints stay.
The legacy foreign key to `users` is not recreated here, because `users` belongs to bot-gateway.
Downgrade does nothing: payment history
is never dropped by a migration.

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("transactions"):
        return
    op.create_table(
        "transactions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("period", sa.String(16), nullable=False, server_default="monthly"),
        sa.Column("payme_id", sa.Text, nullable=True),
        sa.Column("cancel_time", _TZ, nullable=True),
        sa.Column("perform_time", _TZ, nullable=True),
        sa.Column("created_at", _TZ, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_transactions_user_id", "transactions", ["user_id"])
    op.create_index("idx_transactions_status", "transactions", ["status"])
    op.create_index("idx_transactions_created_at", "transactions", ["created_at"])


def downgrade() -> None:
    """No-op: the payment history is never dropped by a migration."""
