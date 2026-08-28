"""remediate_turn_state_integrity

Revision ID: b41f0c8e2d90
Revises: a1c6a13881f4
Create Date: 2026-08-28
"""

import json
from typing import Any, Sequence, Union

from alembic import op
import sqlalchemy as sa
import zstandard as zstd


revision: str = "b41f0c8e2d90"
down_revision: Union[str, None] = "a1c6a13881f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DEFAULT_PROMPT_ORDER = [
    {"kind": "system_base", "enabled": True, "order_index": 0},
    {"kind": "ai_persona", "enabled": True, "order_index": 10},
    {"kind": "worldbook", "enabled": True, "order_index": 20},
    {"kind": "lorebook", "enabled": True, "order_index": 30},
    {"kind": "user_persona", "enabled": True, "order_index": 40},
    {"kind": "chat_history", "enabled": True, "order_index": 50},
    {"kind": "current_input", "enabled": True, "order_index": 60},
]
_PROMPT_KINDS = {item["kind"] for item in _DEFAULT_PROMPT_ORDER}
_MAX_COMPRESSED_STATE_BYTES = 1 * 1024 * 1024
_MAX_DECOMPRESSED_STATE_BYTES = 4 * 1024 * 1024


def _text(value: object) -> str:
    if value in (None, "", [], {}):
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _rewrite_dynamic_blob(
    blob: bytes, legacy_id: str, ai_id: str, expected_session_id: str,
) -> bytes:
    if len(blob) > _MAX_COMPRESSED_STATE_BYTES:
        raise RuntimeError("legacy DynamicState 압축 blob이 1 MiB 상한을 초과합니다.")
    try:
        raw = zstd.ZstdDecompressor().decompress(
            blob, max_output_size=_MAX_DECOMPRESSED_STATE_BYTES,
        )
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(
            f"legacy DynamicState({legacy_id}) blob이 손상되어 canonical migration을 중단합니다."
        ) from exc
    if not isinstance(data, dict) or data.get("character_id") not in {legacy_id, ai_id}:
        raise RuntimeError(f"legacy DynamicState({legacy_id}) payload identity가 row와 다릅니다.")
    if data.get("session_id") != expected_session_id:
        raise RuntimeError(f"legacy DynamicState({legacy_id}) payload session이 row와 다릅니다.")
    data["character_id"] = ai_id
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > _MAX_DECOMPRESSED_STATE_BYTES:
        raise RuntimeError("legacy DynamicState 해제 payload가 4 MiB 상한을 초과합니다.")
    compressed = zstd.ZstdCompressor(level=3).compress(encoded)
    if len(compressed) > _MAX_COMPRESSED_STATE_BYTES:
        raise RuntimeError("canonical DynamicState 압축 blob이 1 MiB 상한을 초과합니다.")
    return compressed


def _migrate_legacy_personas(connection: Any) -> None:
    """PersonaCard를 이름 추측 없이 deterministic ID 기반 AIPersona로 승격한다."""
    rows = connection.execute(sa.text(
        "SELECT id, name, age, gender, occupation, core_tension, persona_json, enabled "
        "FROM persona_cards"
    )).mappings().all()
    id_map: dict[str, str] = {}
    for row in rows:
        legacy_id = str(row["id"])
        ai_id = f"ai_legacy_{legacy_id.removeprefix('pc_')}"
        id_map[legacy_id] = ai_id
        exists = connection.execute(
            sa.text("SELECT 1 FROM ai_personas WHERE id=:id"), {"id": ai_id},
        ).first()
        if exists:
            continue
        try:
            source = json.loads(row["persona_json"] or "{}")
        except (json.JSONDecodeError, TypeError):
            source = {}
        fixed = source.get("fixed_canon", {}) if isinstance(source, dict) else {}
        identity = fixed.get("identity", {}) if isinstance(fixed, dict) else {}
        appearance = fixed.get("appearance", {}) if isinstance(fixed, dict) else {}
        living = fixed.get("living", {}) if isinstance(fixed, dict) else {}
        skills = fixed.get("skills", {}) if isinstance(fixed, dict) else {}
        core = source.get("core_dynamic", {}) if isinstance(source, dict) else {}
        social = source.get("social_model", {}) if isinstance(source, dict) else {}
        habits = source.get("habits", {}) if isinstance(source, dict) else {}
        name = str(row["name"])
        name_exists = connection.execute(
            sa.text("SELECT 1 FROM ai_personas WHERE name=:name"), {"name": name},
        ).first()
        if name_exists:
            name = f"{name} (legacy {legacy_id[-6:]})"
        connection.execute(sa.text(
            "INSERT INTO ai_personas "
            "(id,name,role_name,personality,speaking_style,goals,restrictions,enabled,"
            "age,gender,appearance,backstory,relationships,skills,interests,weaknesses,source_persona_json) "
            "VALUES (:id,:name,:role,:personality,:speech,:goals,:restrictions,:enabled,"
            ":age,:gender,:appearance,:backstory,:relationships,:skills,:interests,:weaknesses,:source)"
        ), {
            "id": ai_id,
            "name": name,
            "role": _text(identity.get("occupation") or row["occupation"] or row["name"]),
            "personality": _text(core) or _text(row["core_tension"]) or "legacy persona",
            "speech": _text(habits.get("speech")) or _text(appearance.get("voice")) or "natural",
            "goals": _text(core.get("core_wants")),
            "restrictions": _text(source.get("response_rules")),
            "enabled": int(row["enabled"]),
            "age": _text(identity.get("age") or row["age"]),
            "gender": _text(identity.get("gender") or row["gender"]),
            "appearance": _text(appearance),
            "backstory": _text(living),
            "relationships": _text(social),
            "skills": _text(skills.get("main_skills") or skills),
            "interests": _text(skills.get("hobbies")),
            "weaknesses": _text(core.get("core_fears") or skills.get("weak_areas")),
            "source": json.dumps(source, ensure_ascii=False),
        })

    for legacy_id, ai_id in id_map.items():
        states = connection.execute(sa.text(
            "SELECT id, session_id, state_blob FROM dynamic_states WHERE character_id=:legacy_id"
        ), {"legacy_id": legacy_id}).mappings().all()
        for state in states:
            rewritten = _rewrite_dynamic_blob(
                state["state_blob"], legacy_id, ai_id, state["session_id"],
            )
            connection.execute(sa.text(
                "UPDATE dynamic_states SET character_id=:ai_id, state_blob=:blob WHERE id=:id"
            ), {"ai_id": ai_id, "blob": rewritten, "id": state["id"]})

    profiles = connection.execute(sa.text(
        "SELECT id, ai_persona_ids_json FROM chat_profiles"
    )).mappings().all()
    for profile in profiles:
        try:
            ids = json.loads(profile["ai_persona_ids_json"] or "[]")
        except (json.JSONDecodeError, TypeError):
            ids = []
        mapped = [id_map.get(str(item), str(item)) for item in ids]
        connection.execute(sa.text(
            "UPDATE chat_profiles SET ai_persona_ids_json=:value WHERE id=:id"
        ), {"value": json.dumps(mapped, ensure_ascii=False), "id": profile["id"]})


def _preflight_legacy_dynamic_blobs(connection: Any) -> None:
    """SQLite DDL 전에 모든 legacy blob을 검증해 partial migration을 막는다."""
    persona_ids = {
        str(row[0]) for row in connection.execute(sa.text("SELECT id FROM persona_cards"))
    }
    existing_ai_ids = {
        str(row[0]) for row in connection.execute(sa.text("SELECT id FROM ai_personas"))
    }
    states = connection.execute(sa.text(
        "SELECT character_id, session_id, state_blob FROM dynamic_states"
    )).mappings().all()
    for state in states:
        character_id = str(state["character_id"])
        if character_id in persona_ids:
            ai_id = f"ai_legacy_{character_id.removeprefix('pc_')}"
            _rewrite_dynamic_blob(
                state["state_blob"], character_id, ai_id, state["session_id"],
            )
        elif character_id not in existing_ai_ids:
            raise RuntimeError(
                f"DynamicState character_id({character_id})가 canonical/legacy entity에 없습니다."
            )


def _migrate_prompt_orders(connection: Any) -> None:
    rows = connection.execute(sa.text(
        "SELECT id, prompt_order_json FROM chat_profiles"
    )).mappings().all()
    for row in rows:
        try:
            raw = json.loads(row["prompt_order_json"] or "[]")
        except (json.JSONDecodeError, TypeError):
            raw = []
        normalized: list[dict[str, object]] = []
        seen: set[str] = set()
        if isinstance(raw, list):
            for index, item in enumerate(raw):
                if isinstance(item, str):
                    kind = "current_input" if item == "user_message" else item
                    enabled = True
                elif isinstance(item, dict):
                    kind = str(item.get("kind", ""))
                    enabled = bool(item.get("enabled", True))
                else:
                    continue
                if kind not in _PROMPT_KINDS or kind in seen:
                    continue
                seen.add(kind)
                normalized.append({
                    "kind": kind,
                    "enabled": True if kind in {"system_base", "current_input"} else enabled,
                    "order_index": index * 10,
                })
        for default in _DEFAULT_PROMPT_ORDER:
            if default["kind"] not in seen:
                normalized.append(dict(default))
        normalized.sort(key=lambda item: int(item["order_index"]))
        for index, item in enumerate(normalized):
            item["order_index"] = index * 10
        connection.execute(sa.text(
            "UPDATE chat_profiles SET prompt_order_json=:value WHERE id=:id"
        ), {"value": json.dumps(normalized, ensure_ascii=False), "id": row["id"]})


def upgrade() -> None:
    connection = op.get_bind()
    _preflight_legacy_dynamic_blobs(connection)
    op.add_column(
        "ai_personas",
        sa.Column("source_persona_json", sa.Text(), server_default="{}", nullable=False),
    )
    _migrate_legacy_personas(connection)
    _migrate_prompt_orders(connection)
    invalid = connection.execute(sa.text(
        "SELECT COUNT(*) FROM dynamic_states ds "
        "LEFT JOIN ai_personas ai ON ai.id = ds.character_id "
        "WHERE ai.id IS NULL"
    )).scalar_one()
    if invalid:
        raise RuntimeError(
            "canonical AIPersona에 연결되지 않은 legacy DynamicState가 있습니다. "
            "명시적 character mapping 후 migration을 다시 실행하세요."
        )

    op.create_table(
        "dynamic_states_v12",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("character_id", sa.Text(), nullable=False),
        sa.Column("session_id", sa.Text(), nullable=False),
        sa.Column("state_blob", sa.LargeBinary(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("turn_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["character_id"], ["ai_personas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["chat_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "character_id", name="uq_dynamic_states_session_character"),
    )
    connection.execute(sa.text(
        "INSERT INTO dynamic_states_v12 "
        "SELECT id, character_id, session_id, state_blob, version, turn_count, updated_at "
        "FROM dynamic_states"
    ))

    op.create_table(
        "memories_v12",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("dynamic_state_id", sa.Text(), nullable=False),
        sa.Column("trigger_type", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("emotional_impact", sa.Text(), nullable=False),
        sa.Column("turn_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["dynamic_state_id"], ["dynamic_states_v12.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    connection.execute(sa.text(
        "INSERT INTO memories_v12 "
        "SELECT id, dynamic_state_id, trigger_type, content, emotional_impact, turn_number, created_at "
        "FROM memories"
    ))
    op.drop_table("memories")
    op.drop_table("dynamic_states")
    op.rename_table("dynamic_states_v12", "dynamic_states")
    op.rename_table("memories_v12", "memories")
    op.create_index("ix_dynamic_states_session", "dynamic_states", ["session_id"])
    op.create_index("ix_dynamic_states_character", "dynamic_states", ["character_id"])
    op.create_index("ix_memories_state", "memories", ["dynamic_state_id"])
    op.create_index("ix_memories_trigger", "memories", ["trigger_type"])
    op.create_index(
        "uq_turn_results_session_user", "turn_results",
        ["session_id", "user_message_id"], unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_turn_results_session_user", table_name="turn_results")
    # canonical AIPersona FK를 legacy PersonaCard FK로 되돌리는 downgrade는
    # 명시적 mapping 없이는 안전하지 않으므로 fail-stop한다.
    raise RuntimeError("character identity migration은 자동 downgrade할 수 없습니다.")
