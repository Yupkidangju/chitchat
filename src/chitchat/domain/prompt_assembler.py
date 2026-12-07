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
    AssembledPrompt,
    MESSAGE_FRAMING_OVERHEAD_TOKENS,
    MessageSlot,
    PromptBlock,
    estimate_tokens,
)
from chitchat.domain.provider_contracts import PromptBlockKind

logger = logging.getLogger(__name__)

# FD-05: 월드북 전체 삽입 토큰 상한
WORLD_ENTRY_MAX_INSERT_TOKENS = 5000


def _truncate_text_to_tokens(text: str, max_tokens: int) -> str:
    """텍스트를 지정 토큰 예산 이하로 안전하게 절단한다."""
    if max_tokens <= 0 or not text:
        return ""
    if estimate_tokens(text) <= max_tokens:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if estimate_tokens(text[:mid]) <= max_tokens:
            low = mid
        else:
            high = mid - 1
    return text[:low].rstrip()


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
    # [FD-05] 2단계 예산 배분을 위한 분리 입력
    scene_state_text: str | None = None,
    ai_persona_blocks: list[PromptBlock] | None = None,
    dynamic_state_blocks: list[PromptBlock] | None = None,
    # [R2-H06] 빈 히스토리 오버플로 재시도 시 월드북 토큰 예산 축소 지원
    worldbook_max_tokens: int = WORLD_ENTRY_MAX_INSERT_TOKENS,
) -> AssembledPrompt:
    """프롬프트를 2단계 예산 우선순위(spec.md §19.2.3, §19.4.2 FD-05)로 조립한다.

    1단계(필수·연속성): system_base + current_input -> scene_state -> dynamic_state
    2단계(잔여 예산): ai_persona -> user_persona -> worldbook(5000캡) -> lorebook -> chat_history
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

    enabled_map = {kind: enabled for kind, enabled in normalized}

    # 캐릭터별 AI 페르소나 블록
    resolved_ai_blocks: list[PromptBlock] = (
        list(ai_persona_blocks)
        if ai_persona_blocks is not None
        else ([PromptBlock.create("ai_persona", ai_persona_text)] if ai_persona_text else [])
    )
    # 캐릭터별 동적 상태 블록 (ai_persona 활성 여부와 독립적으로 Stage 1 우선 배분)
    resolved_dynamic_blocks: list[PromptBlock] = (
        list(dynamic_state_blocks)
        if dynamic_state_blocks is not None
        else (
            [PromptBlock.create("ai_persona", dynamic_state_text, source_category="dynamic_state")]
            if dynamic_state_text
            else []
        )
    )

    system_base_block = (
        PromptBlock.create("system_base", system_base)
        if system_base.strip()
        else PromptBlock(kind="system_base", content="", token_estimate=0)
    )
    current_input_block = PromptBlock.create("current_input", current_input)

    candidates: dict[str, list[PromptBlock]] = {
        "system_base": [system_base_block] if system_base_block.content else [],
        "user_persona": [PromptBlock.create("user_persona", user_persona_text)] if user_persona_text else [],
        "ai_persona": resolved_ai_blocks,
        "worldbook": list(worldbook_blocks),
        "lorebook": list(lorebook_blocks),
        "current_input": [current_input_block],
    }

    # --- 1단계: 필수·연속성 선할당 (system_base + current_input -> scene_state -> dynamic_state) ---
    base_framing = MESSAGE_FRAMING_OVERHEAD_TOKENS * (2 if system_base_block.content else 1)
    required_tokens = system_base_block.token_estimate + current_input_block.token_estimate + base_framing
    if required_tokens > available:
        raise ValueError("필수 system/current input이 total context budget을 초과합니다.")

    selected: dict[str, list[PromptBlock]] = {kind: [] for kind in allowed}
    selected["system_base"] = list(candidates["system_base"])
    selected["current_input"] = list(candidates["current_input"])
    used_tokens = required_tokens

    selected_scene_blocks: list[PromptBlock] = []
    if scene_state_text and scene_state_text.strip():
        scene_block = PromptBlock.create("system_base", scene_state_text, source_category="scene_state")
        extra_framing = 0 if system_base_block.content else MESSAGE_FRAMING_OVERHEAD_TOKENS
        if used_tokens + extra_framing + scene_block.token_estimate <= available:
            selected_scene_blocks.append(scene_block)
            used_tokens += extra_framing + scene_block.token_estimate
        else:
            remaining = available - used_tokens - extra_framing
            truncated_scene = _truncate_text_to_tokens(scene_state_text, remaining)
            if truncated_scene:
                trunc_block = PromptBlock.create("system_base", truncated_scene, source_category="scene_state")
                selected_scene_blocks.append(trunc_block)
                used_tokens += extra_framing + trunc_block.token_estimate

    selected_dynamic_blocks: list[PromptBlock] = []
    for dyn_block in resolved_dynamic_blocks:
        extra_framing = (
            0
            if (system_base_block.content or selected_scene_blocks or selected_dynamic_blocks)
            else MESSAGE_FRAMING_OVERHEAD_TOKENS
        )
        if used_tokens + extra_framing + dyn_block.token_estimate <= available:
            selected_dynamic_blocks.append(dyn_block)
            used_tokens += extra_framing + dyn_block.token_estimate
        else:
            # R2-M06: Stage 1 dynamic_state 예산 초과 관측성 경고 기록
            logger.warning(
                "Stage 1 dynamic_state 블록이 컨텍스트 예산(%d) 초과로 생략되었습니다: source_id=%s, tokens=%d",
                available, dyn_block.source_id, dyn_block.token_estimate,
            )

    # --- 2단계: 잔여 예산 배분 (ai_persona -> user_persona -> worldbook(상한) -> lorebook -> chat_history) ---
    stage2_order = ("ai_persona", "user_persona", "worldbook", "lorebook")
    for block_kind in stage2_order:
        if not enabled_map.get(block_kind, False):
            continue
        wb_tokens = 0
        for block in candidates.get(block_kind, []):
            if block_kind == "worldbook" and wb_tokens + block.token_estimate > worldbook_max_tokens:
                continue
            if used_tokens + block.token_estimate <= available:
                selected[block_kind].append(block)
                used_tokens += block.token_estimate
                if block_kind == "worldbook":
                    wb_tokens += block.token_estimate

    include_history = enabled_map.get("chat_history", False)
    included_indices: list[int] = []
    if include_history:
        for idx in range(len(history_messages) - 1, -1, -1):
            tokens = estimate_tokens(history_messages[idx][1]) + MESSAGE_FRAMING_OVERHEAD_TOKENS
            if used_tokens + tokens > available:
                break
            included_indices.insert(0, idx)
            used_tokens += tokens

    # FD-05 / R2-M06: 히스토리 절단 후 또는 다중 히스토리 선행 assistant 제거
    initial_truncated = len(history_messages) - len(included_indices)
    if initial_truncated > 0 or len(included_indices) > 1:
        while included_indices and history_messages[included_indices[0]][0] == "assistant":
            included_indices.pop(0)

    history_blocks = [
        PromptBlock(
            kind="chat_history",
            content=history_messages[idx][1],
            token_estimate=estimate_tokens(history_messages[idx][1]),
        )
        for idx in included_indices
    ]

    # --- PromptOrder 상대 배치 & blocks 목록 조립 ---
    history_pos = next(
        (pos for pos, (kind, en) in enumerate(normalized) if kind == "chat_history" and en),
        len(normalized),
    )

    all_blocks: list[PromptBlock] = []
    pre_history_parts: list[str] = []
    post_history_parts: list[str] = []
    dynamic_emitted = False

    for pos, (block_kind, enabled) in enumerate(normalized):
        if block_kind == "system_base":
            for b in selected["system_base"]:
                all_blocks.append(b)
                if b.content.strip():
                    pre_history_parts.append(b.content)
            for b in selected_scene_blocks:
                all_blocks.append(b)
                if b.content.strip():
                    pre_history_parts.append(b.content)
            if not enabled_map.get("ai_persona", False) and selected_dynamic_blocks:
                for b in selected_dynamic_blocks:
                    all_blocks.append(b)
                    if b.content.strip():
                        pre_history_parts.append(b.content)
                dynamic_emitted = True
            continue

        if block_kind == "ai_persona":
            if enabled:
                for b in selected["ai_persona"]:
                    all_blocks.append(b)
                    if b.content.strip():
                        if pos > history_pos and included_indices:
                            post_history_parts.append(b.content)
                        else:
                            pre_history_parts.append(b.content)
            if selected_dynamic_blocks and not dynamic_emitted:
                for b in selected_dynamic_blocks:
                    all_blocks.append(b)
                    if b.content.strip():
                        # R2-H05: ai_persona와 동일한 배치 위치(전/후)로 dynamic_state 정렬
                        if enabled and pos > history_pos and included_indices:
                            post_history_parts.append(b.content)
                        else:
                            pre_history_parts.append(b.content)
                dynamic_emitted = True
            continue

        if not enabled:
            continue

        if block_kind == "chat_history":
            all_blocks.extend(history_blocks)
        elif block_kind == "current_input":
            all_blocks.extend(selected["current_input"])
        else:
            for b in selected.get(block_kind, []):
                all_blocks.append(b)
                if b.content.strip():
                    if pos > history_pos and included_indices:
                        post_history_parts.append(b.content)
                    else:
                        pre_history_parts.append(b.content)

    # --- 최종 MessageSlot 조립 & 엄격한 역할 교대 정규화 (R2-H05/R2-M06: 중간 system 금지 + 선행 assistant 금지) ---
    messages: list[MessageSlot] = []
    if pre_history_parts:
        messages.append(MessageSlot(role="system", content="\n\n".join(pre_history_parts)))

    has_user_turn = False
    for idx in included_indices:
        role, content = history_messages[idx]
        if not content:
            continue
        # R2-M06: Provider 대화 슬롯은 반드시 user로 시작해야 하므로 선행 assistant는 슬롯에서 제외
        if not has_user_turn and role == "assistant":
            continue
        if role == "user":
            has_user_turn = True
        if messages and messages[-1].role == role:
            messages[-1].content = f"{messages[-1].content}\n\n{content}"
        else:
            messages.append(MessageSlot(role=role, content=content))  # type: ignore[arg-type]

    # R2-H05: Post-History 컨텍스트는 중간 system 슬롯 대신 current_input의 구조화 프리픽스로 결합
    effective_current_input = (
        "[장면 참고 맥락]\n"
        + "\n\n".join(post_history_parts)
        + f"\n\n[현재 입력]\n{current_input}"
        if post_history_parts
        else current_input
    )

    if messages and messages[-1].role == "user":
        messages[-1].content = f"{messages[-1].content}\n\n{effective_current_input}"
    else:
        messages.append(MessageSlot(role="user", content=effective_current_input))

    result = AssembledPrompt(
        blocks=all_blocks,
        messages=messages,
        total_tokens=sum(block.token_estimate for block in all_blocks),
        history_count=len(included_indices),
        # FD-12 (LOW): chat_history 비활성 시 truncated_count=0 보고
        truncated_count=(len(history_messages) - len(included_indices)) if include_history else 0,
        budget_tokens=context_budget,
    )
    if history_message_ids and include_history:
        included_set = set(included_indices)
        result.truncated_history_message_ids = [
            history_message_ids[index]
            for index in range(min(len(history_message_ids), len(history_messages)))
            if index not in included_set
        ][-64:]

    logger.info(
        "프롬프트 조립 완료: %d 블록, %d 토큰, 히스토리 %d/%d",
        len(all_blocks), result.total_tokens, result.history_count,
        result.history_count + result.truncated_count,
    )
    return result
