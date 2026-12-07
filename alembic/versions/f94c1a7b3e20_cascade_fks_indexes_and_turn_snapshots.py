"""cascade_fks_indexes_and_turn_snapshots

Revision ID: f94c1a7b3e20
Revises: e83b7c2d4f10
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f94c1a7b3e20"
down_revision: Union[str, None] = "e83b7c2d4f10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    if is_sqlite:
        bind.execute(sa.text("PRAGMA foreign_keys=OFF"))

    # 1. chat_messages: 실제 SQLite DDL에 session_id ON DELETE CASCADE 반영
    chat_messages_table = sa.Table(
        "chat_messages",
        sa.MetaData(),
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("chat_sessions.id", name="fk_chat_messages_session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("prompt_snapshot_json", sa.Text(), nullable=True),
        sa.Column("token_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Index("ix_chat_messages_session_created_id", "session_id", "created_at", "id"),
        sa.Index("ix_chat_messages_session_role", "session_id", "role"),
    )
    with op.batch_alter_table("chat_messages", copy_from=chat_messages_table, recreate="always"):
        pass

    # 2. turn_results: user_message_id/assistant_message_id ON DELETE CASCADE + 턴 스냅샷 컬럼 추가
    turn_results_existing = sa.Table(
        "turn_results",
        sa.MetaData(),
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("chat_sessions.id", name="fk_turn_results_session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_message_id",
            sa.Text(),
            sa.ForeignKey("chat_messages.id", name="fk_turn_results_user_msg_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "assistant_message_id",
            sa.Text(),
            sa.ForeignKey("chat_messages.id", name="fk_turn_results_assistant_msg_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("analysis_status", sa.Text(), nullable=False),
        sa.Column("source_scene_revision", sa.Integer(), nullable=False),
        sa.Column("applied_scene_revision", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Index("ix_turn_results_session", "session_id"),
        sa.Index("ix_turn_results_user_msg", "user_message_id"),
        sa.UniqueConstraint("session_id", "user_message_id", name="uq_turn_results_session_user"),
    )
    with op.batch_alter_table("turn_results", copy_from=turn_results_existing, recreate="always") as batch_op:
        batch_op.add_column(sa.Column("pre_scene_blob", sa.LargeBinary(), nullable=True))
        batch_op.add_column(sa.Column("pre_dynamic_blobs_json", sa.Text(), nullable=True))

    # 3. 누락 FK 인덱스 추가 (FD-08)
    inspector = sa.inspect(bind)
    lore_indexes = {idx["name"] for idx in inspector.get_indexes("lore_entries")}
    if "ix_lore_entries_lorebook" not in lore_indexes:
        op.create_index("ix_lore_entries_lorebook", "lore_entries", ["lorebook_id"])

    world_indexes = {idx["name"] for idx in inspector.get_indexes("world_entries")}
    if "ix_world_entries_worldbook" not in world_indexes:
        op.create_index("ix_world_entries_worldbook", "world_entries", ["worldbook_id"])

    session_indexes = {idx["name"] for idx in inspector.get_indexes("chat_sessions")}
    if "ix_chat_sessions_chat_profile" not in session_indexes:
        op.create_index("ix_chat_sessions_chat_profile", "chat_sessions", ["chat_profile_id"])

    if is_sqlite:
        bind.execute(sa.text("PRAGMA foreign_keys=ON"))


def downgrade() -> None:
    op.drop_index("ix_chat_sessions_chat_profile", table_name="chat_sessions")
    op.drop_index("ix_world_entries_worldbook", table_name="world_entries")
    op.drop_index("ix_lore_entries_lorebook", table_name="lore_entries")
    with op.batch_alter_table("turn_results", recreate="always") as batch_op:
        batch_op.drop_column("pre_dynamic_blobs_json")
        batch_op.drop_column("pre_scene_blob")
