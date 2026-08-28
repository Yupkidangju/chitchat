# src/chitchat/domain/prompt_assembler.py
# [v1.0.0] 프롬프트 조립 엔진 v2
#
# [v0.1.0b0 → v1.0.0 변경사항]
# - dynamic_state_text 파라미터 추가: 동적 상태 블록을 ai_persona 뒤에 주입
# - DynamicStateEngine.build_dynamic_prompt_block()의 출력을 받아 프롬프트에 반영
#
# spec.md §12.1~§12.3 알고리즘을 구현한다:
# 1. PromptOrderItem 순서대로 활성 블록을 수집한다.
# 2. system_base, user_persona, ai_persona, dynamic_state, worldbook 블록을 고정 삽입한다.
# 3. lorebook 블록은 match_lore_entries()에서 매칭된 것만 삽입한다.
# 4. chat_history 블록은 남은 예산으로 최신 메시지부터 삽입한다.
# 5. current_input 블록은 사용자의 현재 입력을 삽입한다.
from __future__ import annotations
import logging
from chitchat.domain.prompt_blocks import (
    AssembledPrompt, MessageSlot, PromptBlock, estimate_tokens,
)
from chitchat.domain.provider_contracts import PromptBlockKind

logger = logging.getLogger(__name__)


def assemble_prompt(
    prompt_order: list[tuple[PromptBlockKind, bool]],
    system_base: str,
    user_persona_text: str | None,
    ai_persona_text: str | None,
    worldbook_blocks: list[PromptBlock],
    lorebook_blocks: list[PromptBlock],
    history_messages: list[tuple[str, str]],
    current_input: str,
    context_budget: int,
    max_output_tokens: int = 2048,
    history_message_ids: list[str] | None = None,
    # [v1.0.0] 동적 상태 블록 — DynamicStateEngine.build_dynamic_prompt_block() 출력
    dynamic_state_text: str | None = None,
) -> AssembledPrompt:
    """프롬프트를 조립한다.

    [v1.0.0] dynamic_state_text가 주어지면 ai_persona 블록 뒤에 동적 상태를 주입한다.
    이를 통해 캐릭터의 현재 관계/기억/감정 상태가 프롬프트에 실시간 반영된다.

    Args:
        prompt_order: (PromptBlockKind, enabled) 튜플 리스트 (order_index 정렬됨).
        system_base: 시스템 기본 프롬프트.
        user_persona_text: 사용자 페르소나 텍스트 (없으면 None).
        ai_persona_text: AI 페르소나 텍스트 (없으면 None).
        worldbook_blocks: 월드북 블록 리스트.
        lorebook_blocks: 로어북 매칭 결과 블록 리스트.
        history_messages: 히스토리 메시지 리스트 [(role, content), ...] (오래된 것부터).
        current_input: 현재 사용자 입력.
        context_budget: 컨텍스트 윈도우 토큰 수.
        max_output_tokens: 최대 출력 토큰 수 (예산에서 차감).
        history_message_ids: 히스토리 메시지 ID 리스트.
        dynamic_state_text: 동적 상태 블록 텍스트 (v1.0.0 신규).

    Returns:
        조립 완료된 AssembledPrompt.
    """
    if len(current_input.encode("utf-8")) > 32 * 1024:
        raise ValueError("현재 입력은 UTF-8 32 KiB를 초과할 수 없습니다.")
    # 오래된 프로필의 output 값이 context보다 큰 경우에도 input 절반은 보존한다.
    output_reserve = min(max_output_tokens, max(1, context_budget // 2))
    available = context_budget - output_reserve

    allowed = {"system_base", "user_persona", "ai_persona", "worldbook", "lorebook", "chat_history", "current_input"}
    normalized: list[tuple[str, bool]] = []
    seen: set[str] = set()
    for kind, enabled in prompt_order:
        if kind not in allowed:
            raise ValueError(f"지원하지 않는 PromptBlockKind입니다: {kind}")
        if kind in seen:
            raise ValueError(f"중복 PromptBlockKind입니다: {kind}")
        seen.add(kind)
        normalized.append((kind, enabled))
    for required in ("system_base", "current_input"):
        if required not in seen:
            normalized.append((required, True))
        elif not next(enabled for kind, enabled in normalized if kind == required):
            raise ValueError(f"필수 block은 비활성화할 수 없습니다: {required}")

    candidates: dict[str, list[PromptBlock]] = {
        "system_base": [PromptBlock.create("system_base", system_base)],
        "user_persona": [PromptBlock.create("user_persona", user_persona_text)] if user_persona_text else [],
        "ai_persona": [PromptBlock.create("ai_persona", ai_persona_text)] if ai_persona_text else [],
        "worldbook": worldbook_blocks,
        "lorebook": lorebook_blocks,
        "current_input": [PromptBlock.create("current_input", current_input)],
    }
    if dynamic_state_text:
        candidates["ai_persona"].append(PromptBlock.create("ai_persona", dynamic_state_text))

    required_tokens = sum(
        block.token_estimate
        for required_kind in ("system_base", "current_input")
        for block in candidates[required_kind]
    )
    if required_tokens > available:
        raise ValueError("필수 system/current input이 total context budget을 초과합니다.")

    selected: dict[str, list[PromptBlock]] = {kind: [] for kind in allowed}
    selected["system_base"] = candidates["system_base"]
    selected["current_input"] = candidates["current_input"]
    used_tokens = required_tokens
    for block_kind, enabled in normalized:
        if not enabled or block_kind in {"system_base", "current_input", "chat_history"}:
            continue
        for block in candidates.get(block_kind, []):
            if used_tokens + block.token_estimate <= available:
                selected[block_kind].append(block)
                used_tokens += block.token_estimate

    include_history = any(kind == "chat_history" and enabled for kind, enabled in normalized)
    included_indices: list[int] = []
    if include_history:
        for idx in range(len(history_messages) - 1, -1, -1):
            tokens = estimate_tokens(history_messages[idx][1])
            if used_tokens + tokens > available:
                break
            included_indices.insert(0, idx)
            used_tokens += tokens
    history_blocks = [
        PromptBlock(kind="chat_history", content=history_messages[idx][1], token_estimate=estimate_tokens(history_messages[idx][1]))
        for idx in included_indices
    ]

    all_blocks: list[PromptBlock] = []
    for block_kind, enabled in normalized:
        if not enabled:
            continue
        all_blocks.extend(
            history_blocks if block_kind == "chat_history" else selected.get(block_kind, [])
        )

    system_parts = [
        block.content for block in all_blocks
        if block.kind in ("system_base", "user_persona", "ai_persona", "worldbook", "lorebook")
    ]
    messages: list[MessageSlot] = []
    if system_parts:
        messages.append(MessageSlot(role="system", content="\n\n".join(system_parts)))
    for idx in included_indices:
        role, content = history_messages[idx]
        messages.append(MessageSlot(role=role, content=content))  # type: ignore[arg-type]
    messages.append(MessageSlot(role="user", content=current_input))

    result = AssembledPrompt(
        blocks=all_blocks,
        messages=messages,
        total_tokens=sum(block.token_estimate for block in all_blocks),
        history_count=len(included_indices),
        truncated_count=len(history_messages) - len(included_indices),
        budget_tokens=context_budget,
    )
    if history_message_ids and include_history:
        result.truncated_history_message_ids = [
            history_message_ids[index]
            for index in range(min(len(history_message_ids), len(history_messages)))
            if index not in set(included_indices)
        ][-64:]

    logger.info(
        "프롬프트 조립 완료: %d 블록, %d 토큰, 히스토리 %d/%d",
        len(all_blocks), result.total_tokens, result.history_count,
        result.history_count + result.truncated_count,
    )
    return result
