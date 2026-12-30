"""Allow PUBLIC_DATASET label_source on app_feature_samples for real UCI NATICUSdroid ingestion.

Revision ID: 0003_add_public_dataset_source
Revises: 0002_align_unique_indexes
Create Date: 2026-12-29 23:45:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0003_add_public_dataset_source"
down_revision: Union[str, None] = "0002_align_unique_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_feature_sample_source", "app_feature_samples", type_="check")
    op.create_check_constraint(
        "ck_feature_sample_source",
        "app_feature_samples",
        "label_source IN ('PUBLIC_DATASET', 'SEED_CORPUS', 'LLM_VERIFIED', 'ADMIN_CONFIRMED', 'USER_FEEDBACK')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_feature_sample_source", "app_feature_samples", type_="check")
    op.create_check_constraint(
        "ck_feature_sample_source",
        "app_feature_samples",
        "label_source IN ('SEED_CORPUS', 'LLM_VERIFIED', 'ADMIN_CONFIRMED', 'USER_FEEDBACK')",
    )
