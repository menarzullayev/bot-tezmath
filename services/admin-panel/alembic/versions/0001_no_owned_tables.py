"""Baseline revision: admin-panel owns no tables (0008.45).

It reads `users`, `solutions` and `transactions`, which other services own and migrate. The
revision exists so the migration chain is checked by alembic-roundtrip like the other services.

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No tables to create."""


def downgrade() -> None:
    """No tables to drop."""
