"""Add user avatar_data and INSTALL_BLOCKED event type.

Revision ID: 0004_avatar_and_install_guard
Revises: 0003_add_public_dataset_source
Create Date: 2026-12-30 16:30:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_avatar_and_install_guard"
down_revision: Union[str, None] = "0003_add_public_dataset_source"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("avatar_data", sa.Text(), nullable=False, server_default=""),
    )
    op.drop_constraint("ck_sec_event_type", "security_events", type_="check")
    op.create_check_constraint(
        "ck_sec_event_type",
        "security_events",
        "event_type IN ('AD_POPUP', 'ILLEGAL_JUMP', 'SETTINGS_HIJACK', 'BLOCKED_LAUNCH', 'INSTALL_BLOCKED')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_sec_event_type", "security_events", type_="check")
    op.create_check_constraint(
        "ck_sec_event_type",
        "security_events",
        "event_type IN ('AD_POPUP', 'ILLEGAL_JUMP', 'SETTINGS_HIJACK', 'BLOCKED_LAUNCH')",
    )
    op.drop_column("users", "avatar_data")
