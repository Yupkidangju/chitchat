"""PromptOrder의 단일 정규화·검증 경계."""

from __future__ import annotations

from typing import Any, cast

from pydantic import TypeAdapter, ValidationError

from chitchat.domain.profiles import PromptOrderItem
from chitchat.domain.provider_contracts import PromptBlockKind


DEFAULT_PROMPT_ORDER: list[dict[str, object]] = [
    {"kind": "system_base", "enabled": True, "order_index": 0},
    {"kind": "ai_persona", "enabled": True, "order_index": 10},
    {"kind": "worldbook", "enabled": True, "order_index": 20},
    {"kind": "lorebook", "enabled": True, "order_index": 30},
    {"kind": "user_persona", "enabled": True, "order_index": 40},
    {"kind": "chat_history", "enabled": True, "order_index": 50},
    {"kind": "current_input", "enabled": True, "order_index": 60},
]

_ORDER_ADAPTER = TypeAdapter(list[PromptOrderItem])
_REQUIRED_ENABLED = {"system_base", "current_input"}


def normalize_prompt_order(raw: Any) -> list[dict[str, object]]:
    """저장/API 입력을 strict object schema로 정규화한다."""
    if raw == []:
        return [dict(item) for item in DEFAULT_PROMPT_ORDER]
    if not isinstance(raw, list) or any(not isinstance(item, dict) for item in raw):
        raise ValueError("지원하지 않는 PromptOrder 형식입니다. 객체 배열이 필요합니다.")
    try:
        items = _ORDER_ADAPTER.validate_python(raw)
    except ValidationError as exc:
        raise ValueError(f"지원하지 않는 PromptOrder 항목입니다: {exc}") from exc

    seen: set[PromptBlockKind] = set()
    for item in items:
        if item.kind in seen:
            raise ValueError(f"PromptOrder에 중복 kind가 있습니다: {item.kind}")
        seen.add(item.kind)
        if item.kind in _REQUIRED_ENABLED and not item.enabled:
            raise ValueError(f"필수 PromptOrder block은 비활성화할 수 없습니다: {item.kind}")

    missing = _REQUIRED_ENABLED - cast(set[str], seen)
    if missing:
        raise ValueError(f"필수 PromptOrder block이 누락되었습니다: {sorted(missing)}")

    ordered = sorted(items, key=lambda item: item.order_index)
    return [item.model_dump() for item in ordered]


def prompt_order_tuples(raw: Any) -> list[tuple[PromptBlockKind, bool]]:
    """정규화된 PromptOrder를 assembler 입력으로 변환한다."""
    return [
        (cast(PromptBlockKind, item["kind"]), bool(item["enabled"]))
        for item in normalize_prompt_order(raw)
    ]
