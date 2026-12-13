"""add_model_and_chat_profile_fk_indexes

Revision ID: 0b4d8e2f6a11
Revises: f94c1a7b3e20
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0b4d8e2f6a11"
down_revision: Union[str, None] = "f94c1a7b3e20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """PROV-M07: model_profiles/chat_profiles 누락 FK 인덱스 보강."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    mp_indexes = {idx["name"] for idx in inspector.get_indexes("model_profiles")}
    if "ix_model_profiles_provider_profile" not in mp_indexes:
        op.create_index(
            "ix_model_profiles_provider_profile",
            "model_profiles",
            ["provider_profile_id"],
        )

    cp_indexes = {idx["name"] for idx in inspector.get_indexes("chat_profiles")}
    if "ix_chat_profiles_model_profile" not in cp_indexes:
        op.create_index(
            "ix_chat_profiles_model_profile",
            "chat_profiles",
            ["model_profile_id"],
        )


def downgrade() -> None:
    """PROV-M07: model_profiles/chat_profiles FK 인덱스 롤백."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    cp_indexes = {idx["name"] for idx in inspector.get_indexes("chat_profiles")}
    if "ix_chat_profiles_model_profile" in cp_indexes:
        op.drop_index("ix_chat_profiles_model_profile", table_name="chat_profiles")

    mp_indexes = {idx["name"] for idx in inspector.get_indexes("model_profiles")}
    if "ix_model_profiles_provider_profile" in mp_indexes:
        op.drop_index("ix_model_profiles_provider_profile", table_name="model_profiles")
