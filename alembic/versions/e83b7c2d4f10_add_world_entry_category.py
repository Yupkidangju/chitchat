"""add_world_entry_category

Revision ID: e83b7c2d4f10
Revises: d72f8a4c91b3
Create Date: 2026-08-29
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e83b7c2d4f10"
down_revision: Union[str, None] = "d72f8a4c91b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "world_entries",
        sa.Column("category", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("world_entries", "category")
