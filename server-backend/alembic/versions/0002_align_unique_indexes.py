"""Drop redundant duplicate unique index ix_users_username (covered by users_username_key) so alembic check is 100% clean.

Revision ID: 0002_align_unique_indexes
Revises: 0001_initial_16_tables
Create Date: 2026-12-29 20:40:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0002_align_unique_indexes"
down_revision: Union[str, None] = "0001_initial_16_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_users_username", table_name="users")


def downgrade() -> None:
    op.create_index("ix_users_username", "users", ["username"], unique=True)
