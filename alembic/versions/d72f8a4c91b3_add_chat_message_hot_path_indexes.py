"""add_chat_message_hot_path_indexes

Revision ID: d72f8a4c91b3
Revises: b41f0c8e2d90
Create Date: 2026-08-28
"""

from typing import Sequence, Union

from alembic import op


revision: str = "d72f8a4c91b3"
down_revision: Union[str, None] = "b41f0c8e2d90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_chat_messages_session_created_id",
        "chat_messages",
        ["session_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_chat_messages_session_role",
        "chat_messages",
        ["session_id", "role"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_chat_messages_session_role", table_name="chat_messages")
    op.drop_index("ix_chat_messages_session_created_id", table_name="chat_messages")
