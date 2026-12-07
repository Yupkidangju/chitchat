# src/chitchat/services/prompt_service.py
# [v1.0.0] 프롬프트 조립 오케스트레이션 서비스
#
# ChatProfile에서 참조된 엔티티들을 로드하고,
# prompt_assembler + lorebook_matcher를 호출하여 AssembledPrompt를 생성한다.
from __future__ import annotations
import json
import logging
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.dynamic_state import MemoryEntry
from chitchat.domain.lorebook_matcher import match_lore_entries
from chitchat.domain.profiles import LoreEntryData
from chitchat.domain.prompt_assembler import assemble_prompt
from chitchat.domain.prompt_blocks import AssembledPrompt, PromptBlock
from chitchat.domain.prompt_order import prompt_order_tuples
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.state_codec import decode_scene_state

logger = logging.getLogger(__name__)


def _strip_json_keys(raw_value: str, keys_to_strip: set[str]) -> str:
    """JSON 객체 문자열에서 지정 키를 제거해 반환한다. 비-JSON 문자열은 그대로 반환한다."""
    if not raw_value:
        return ""
    try:
        parsed = json.loads(raw_value)
    except (json.JSONDecodeError, TypeError):
        return raw_value
    if not isinstance(parsed, dict):
        return raw_value
    cleaned = {k: v for k, v in parsed.items() if k not in keys_to_strip}
    return json.dumps(cleaned, ensure_ascii=False) if cleaned else ""


class PromptService:
    """프롬프트 조립 오케스트레이션."""

    def __init__(self, repos: RepositoryRegistry) -> None:
        self._repos = repos

    def build_prompt(
        self,
        chat_profile_id: str,
        user_persona_id: str,
        history_messages: list[tuple[str, str]],
        current_input: str,
        context_budget: int,
        max_output_tokens: int = 2048,
        history_message_ids: list[str] | None = None,
        session_id: str | None = None,
        lorebook_max_tokens: int = 3000,
        worldbook_max_tokens: int = 5000,
    ) -> AssembledPrompt:
        """ChatProfile 기반으로 프롬프트를 조립한다."""
        # ChatProfile 로드
        cp = self._repos.chat_profiles.get_by_id(chat_profile_id)
        if not cp:
            raise ValueError(f"ChatProfile을 찾을 수 없습니다: {chat_profile_id}")

        # SceneState 로드 및 이름 매핑 (FD-05: 모든 필드 비어 있으면 빈 헤더 생략)
        scene_text = ""
        if session_id:
            scene_row = self._repos.scene_states.get_by_session_id(session_id)
            if scene_row:
                state = decode_scene_state(
                    scene_row.state_blob, expected_session_id=session_id,
                )
                state_data = state.model_dump()

                scene_lines: list[str] = []
                if state_data.get("location"):
                    scene_lines.append(f"- 장소: {state_data['location']}")
                if state_data.get("time_label"):
                    scene_lines.append(f"- 시간대: {state_data['time_label']}")
                if state_data.get("present_character_ids"):
                    mapped_names: list[str] = []
                    for cid in state_data["present_character_ids"]:
                        p_row = self._repos.ai_personas.get_by_id(cid)
                        mapped_names.append(p_row.name if p_row else cid)
                    scene_lines.append(f"- 등장 캐릭터: {', '.join(mapped_names)}")
                if state_data.get("situation_summary"):
                    scene_lines.append(f"- 상황 요약: {state_data['situation_summary']}")
                if state_data.get("active_events"):
                    scene_lines.append(f"- 활성 이벤트: {', '.join(state_data['active_events'])}")
                if state_data.get("active_facts"):
                    scene_lines.append(f"- 확정 사실: {', '.join(state_data['active_facts'])}")
                if state_data.get("unresolved_hooks"):
                    scene_lines.append(f"- 미해결 훅: {', '.join(state_data['unresolved_hooks'])}")
                if state_data.get("scene_flags"):
                    flags_str = ", ".join(f"{k}={v}" for k, v in state_data["scene_flags"].items())
                    scene_lines.append(f"- 장면 플래그: {flags_str}")
                if state_data.get("rolling_digest"):
                    scene_lines.append(f"- 장기 누적 요약: {state_data['rolling_digest']}")

                # FD-11 / R2-M02: 직전 TurnResult 1건만 경량(defer blob) 조회해 연속성 블록 주입
                latest_tr = self._repos.turn_results.get_latest_by_session_id(session_id)
                if latest_tr is not None and latest_tr.analysis_status != "failed":
                    try:
                        tr_payload = json.loads(latest_tr.result_json or "{}")
                    except (json.JSONDecodeError, TypeError):
                        tr_payload = {}
                    commitments = [
                        str(c).strip() for c in (tr_payload.get("player_commitments") or [])
                        if isinstance(c, str) and c.strip()
                    ]
                    npc_acts = [
                        str(a).strip() for a in (tr_payload.get("npc_actions") or [])
                        if isinstance(a, str) and a.strip()
                    ]
                    if commitments:
                        scene_lines.append(f"- 직전 플레이어 확정 행동: {', '.join(commitments[:6])}")
                    if npc_acts:
                        scene_lines.append(f"- 직전 NPC 행동: {', '.join(npc_acts[:6])}")

                if scene_lines:
                    scene_text = "\n".join(["[현재 장면 상태(SceneState)]", *scene_lines])

        # prompt_order 파싱
        raw_order = json.loads(cp.prompt_order_json)
        prompt_order = prompt_order_tuples(raw_order)

        # UserPersona 텍스트 (FD-05: UserPersona.name 명시적 포함)
        up_text: str | None = None
        up = self._repos.user_personas.get_by_id(user_persona_id)
        if up and up.enabled:
            parts = [f"[사용자: {up.name}]", up.description]
            if up.speaking_style:
                parts.append(f"말투: {up.speaking_style}")
            if up.boundaries:
                parts.append(f"경계: {up.boundaries}")
            up_text = "\n".join(parts)

        # AIPersona 텍스트 (캐릭터별 독립 블록, 정적 relationship_state 제거 및 4개 중복 섹션 단일화)
        ai_ids = json.loads(cp.ai_persona_ids_json)
        ai_persona_blocks: list[PromptBlock] = []
        for aid in ai_ids:
            ai = self._repos.ai_personas.get_by_id(aid)
            if ai and ai.enabled:
                header = f"[캐릭터: {ai.name}]"
                lines = [header]
                basic_parts: list[str] = []
                if getattr(ai, "age", ""):
                    basic_parts.append(f"나이: {ai.age}")
                if getattr(ai, "gender", ""):
                    basic_parts.append(f"성별: {ai.gender}")
                basic_parts.append(f"역할: {ai.role_name}")
                lines.append(" / ".join(basic_parts))

                # FD-05 (HIGH-02): personality에서 core_wants/core_fears 중복 제거, relationships에서 정적 relationship_state 제거
                personality_strip: set[str] = set()
                if ai.goals:
                    personality_strip.add("core_wants")
                if getattr(ai, "weaknesses", ""):
                    personality_strip.add("core_fears")
                cleaned_personality = (
                    _strip_json_keys(ai.personality, personality_strip)
                    if personality_strip
                    else ai.personality
                )
                cleaned_relationships = _strip_json_keys(
                    getattr(ai, "relationships", ""), {"relationship_state"},
                )

                _ext_fields = [
                    ("외모", getattr(ai, "appearance", "")),
                    ("성격", cleaned_personality),
                    ("말투", ai.speaking_style),
                    ("배경", getattr(ai, "backstory", "")),
                    ("인간관계", cleaned_relationships),
                    ("특기", getattr(ai, "skills", "")),
                    ("취미", getattr(ai, "interests", "")),
                    ("약점", getattr(ai, "weaknesses", "")),
                    ("목표", ai.goals),
                    ("제한", ai.restrictions),
                ]
                for label, value in _ext_fields:
                    if value:
                        lines.append(f"{label}: {value}")
                try:
                    source = json.loads(ai.source_persona_json or "{}")
                except (json.JSONDecodeError, TypeError) as exc:
                    raise ValueError(f"페르소나 '{ai.id}' source JSON이 손상되었습니다.") from exc

                # response_rules(ai.restrictions) 및 habits.speech(ai.speaking_style) 중복 주입 차단
                runtime_sections = [
                    ("행동 규칙", "behavior_rules"),
                    ("감정 역학", "emotional_dynamics"),
                    ("기억 정책", "memory_policy"),
                    ("응답 규칙", "response_rules"),
                    ("습관/몸짓", "habits"),
                ]
                for label, key in runtime_sections:
                    value = source.get(key)
                    if not isinstance(value, dict) or not value:
                        continue
                    if key == "response_rules" and ai.restrictions:
                        continue
                    if key == "habits" and ai.speaking_style:
                        filtered_habits = {hk: hv for hk, hv in value.items() if hk != "speech"}
                        if not filtered_habits:
                            continue
                        lines.append(f"{label}: {json.dumps(filtered_habits, ensure_ascii=False)}")
                    else:
                        lines.append(f"{label}: {json.dumps(value, ensure_ascii=False)}")

                ai_persona_blocks.append(
                    PromptBlock.create("ai_persona", "\n".join(lines), source_id=ai.id)
                )

        # DynamicState 캐릭터별 독립 블록 (FD-05 / CRIT-07 + FD-11 아카이브 연관 기억 검색 + R2-H02 세션 턴 기준 최신성)
        dynamic_state_blocks: list[PromptBlock] = []
        if session_id:
            state_engine = DynamicStateEngine()
            retrieval_query = f"{current_input}\n{scene_text}" if scene_text else current_input
            session_turn_count = self._repos.chat_messages.count_by_session_role(session_id, "assistant")
            for aid in ai_ids:
                row = self._repos.dynamic_states.get_by_character_session(aid, session_id)
                persona = self._repos.ai_personas.get_by_id(aid)
                if row is not None and persona is not None and persona.enabled:
                    dynamic_state = state_engine.decompress_state(
                        row.state_blob,
                        expected_character_id=aid,
                        expected_session_id=session_id,
                    )
                    archived_rows = self._repos.dynamic_states.get_memories_for_dynamic_state(row.id)
                    archived_entries = [
                        MemoryEntry(
                            id=mr.id,
                            trigger_type=mr.trigger_type,
                            content=mr.content,
                            emotional_impact=mr.emotional_impact,
                            turn_number=mr.turn_number,
                            created_at_iso=mr.created_at,
                        )
                        for mr in archived_rows
                    ]
                    merged_memories = [*archived_entries, *dynamic_state.memories]
                    selected_memories = state_engine.score_and_select_memories(
                        merged_memories,
                        retrieval_query,
                        current_turn=session_turn_count,
                        limit=6,
                    )
                    dyn_text = state_engine.build_dynamic_prompt_block(
                        dynamic_state,
                        persona.name,
                        retrieved_memories=selected_memories,
                    )
                    dynamic_state_blocks.append(
                        PromptBlock.create(
                            "ai_persona", dyn_text, source_id=aid, source_category="dynamic_state",
                        )
                    )

        # Worldbook 블록 (FD-05 / HIGH-05: 다중 월드북 전역 priority desc 정렬 + title/category 본문 포함)
        wb_ids = json.loads(cp.worldbook_ids_json)
        all_world_entries = []
        for wid in wb_ids:
            for entry in self._repos.world_entries.get_by_worldbook(wid):
                if entry.enabled:
                    all_world_entries.append(entry)
        all_world_entries.sort(key=lambda e: (-e.priority, e.title.casefold()))

        wb_blocks: list[PromptBlock] = []
        for entry in all_world_entries:
            header = f"[{entry.category}] {entry.title}" if entry.category else f"[{entry.title}]"
            wb_blocks.append(PromptBlock.create(
                "worldbook",
                f"{header}\n{entry.content}",
                source_id=entry.id,
                source_category=entry.category or None,
            ))

        # Lorebook 매칭
        # FD-03 / CRIT-04: enabled=True 엔트리만 역직렬화하고 손상 행은 경고 후 건너뛴다.
        lb_ids = json.loads(cp.lorebook_ids_json)
        all_lore_entries: list[LoreEntryData] = []
        for lid in lb_ids:
            # [v0.1.4] mypy 타입 추론 혼선 방지: WorldEntryRow와 다른 변수명 사용
            for lore_entry in self._repos.lore_entries.get_by_lorebook(lid):
                if not lore_entry.enabled:
                    continue
                try:
                    raw_keys = json.loads(lore_entry.activation_keys_json)
                    all_lore_entries.append(LoreEntryData(
                        id=lore_entry.id,
                        lorebook_id=lore_entry.lorebook_id,
                        title=lore_entry.title,
                        activation_keys=raw_keys,
                        content=lore_entry.content,
                        priority=lore_entry.priority,
                        enabled=True,
                    ))
                except (json.JSONDecodeError, TypeError, ValueError) as exc:
                    logger.warning(
                        "손상된 LoreEntry를 건너뜁니다 (id=%s, lorebook_id=%s): %s",
                        lore_entry.id, lore_entry.lorebook_id, exc,
                    )

        # FD-05 / HIGH-05: 최근 8개 히스토리 전체 + current_input + SceneState 텍스트 포함 스캔
        recent_texts = [content for _, content in history_messages[-8:]]
        extra_scan_texts = [current_input]
        if scene_text:
            extra_scan_texts.append(scene_text)
        lb_blocks = match_lore_entries(
            all_lore_entries,
            recent_texts,
            max_tokens=lorebook_max_tokens,
            extra_scan_texts=extra_scan_texts,
        )

        # 조립
        assembled = assemble_prompt(
            prompt_order=prompt_order,
            system_base=cp.system_base,
            user_persona_text=up_text,
            ai_persona_text=None,
            ai_persona_blocks=ai_persona_blocks,
            worldbook_blocks=wb_blocks,
            lorebook_blocks=lb_blocks,
            history_messages=history_messages,
            current_input=current_input,
            context_budget=context_budget,
            max_output_tokens=max_output_tokens,
            history_message_ids=history_message_ids,
            dynamic_state_blocks=dynamic_state_blocks,
            scene_state_text=scene_text or None,
            worldbook_max_tokens=worldbook_max_tokens,
        )

        # [v0.1.4] spec §12.6: matched_lore_entry_ids를 lorebook 블록의 source_id에서 수집
        assembled.matched_lore_entry_ids = [
            b.source_id for b in assembled.blocks
            if b.kind == "lorebook" and b.source_id
        ]

        return assembled
