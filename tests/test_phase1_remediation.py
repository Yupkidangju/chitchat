"""Phase 1 회귀 테스트: FD-02(full), FD-03(category), FD-04, FD-05, FD-06."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.app import create_app
from chitchat.api.dependencies import (
    get_chat_service,
    get_dynamic_state_engine,
    get_profile_service,
    get_repos,
)
from chitchat.api.routes import chat as chat_routes
from chitchat.api.routes.chat import _stream_ai_response
from chitchat.api.routes.profiles import router as profiles_router
from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatProfileRow,
    LoreEntryRow,
    LorebookRow,
    ModelCacheRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
    WorldEntryRow,
    WorldbookRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.lorebook_matcher import match_lore_entries
from chitchat.domain.profiles import LoreEntryData, WorldEntryData
from chitchat.domain.prompt_assembler import assemble_prompt
from chitchat.domain.prompt_blocks import PromptBlock, estimate_tokens
from chitchat.domain.provider_contracts import ChatStreamChunk
from chitchat.domain.scene import SceneState, TurnResult
from chitchat.providers.base import ProviderApiError
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import (
    PostTurnAnalyzer,
    validate_player_commitments,
)
from chitchat.services.profile_service import ProfileService
from chitchat.services.prompt_service import PromptService
from chitchat.services.state_codec import decode_scene_state


def _repos() -> RepositoryRegistry:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_fk(connection: object, _record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return RepositoryRegistry(sessionmaker(bind=engine, expire_on_commit=False))


def _seed_runtime(
    repos: RepositoryRegistry,
    *,
    lorebook_ids: list[str] | None = None,
    worldbook_ids: list[str] | None = None,
    supports_json_mode: int = 0,
    source_persona: dict[str, Any] | None = None,
    relationships_text: str = "",
    personality_text: str = "차분하고 신중함",
    speaking_style_text: str = "정중한 존댓말",
    goals_text: str = "",
    restrictions_text: str = "",
    weaknesses_text: str = "",
    context_window: int = 8192,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="MockProvider", provider_kind="gemini",
        enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="mock-model",
        display_name="Mock Model", context_window_tokens=context_window, max_output_tokens=2048,
        supported_parameters_json=json.dumps(["max_output_tokens"]),
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=supports_json_mode,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Default Model", provider_profile_id="prov_1",
        model_id="mock-model", settings_json='{"max_output_tokens": 1024}',
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="여행자 카이", description="고서관을 찾은 탐험가",
        speaking_style="담백한 어조", boundaries="내 행동을 대신 확정하지 않는다",
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="미라", role_name="고서관 관리자",
        personality=personality_text, speaking_style=speaking_style_text,
        goals=goals_text, restrictions=restrictions_text,
        relationships=relationships_text, weaknesses=weaknesses_text,
        source_persona_json=json.dumps(source_persona or {}, ensure_ascii=False),
        enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="RP Profile", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json=json.dumps(lorebook_ids or []),
        worldbook_ids_json=json.dumps(worldbook_ids or []),
        prompt_order_json="[]",
        system_base="당신은 동적 세계관 RP 진행자입니다.",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


# ============================================================
# FD-04: 한국어 35+턴 RP, SceneState 진화/해소/FIFO 퇴거, 오탐 0건
# ============================================================


class _SequentialJsonAdapter:
    def __init__(self, payloads: list[str | dict[str, Any]]) -> None:
        self._payloads = list(payloads)
        self.requests: list[Any] = []

    async def stream_chat(self, _profile: object, request: Any, _api_key: object):
        self.requests.append(request)
        item = self._payloads.pop(0)
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        yield ChatStreamChunk(delta=text, finish_reason="stop")


@pytest.mark.asyncio
async def test_fd04_korean_35_turn_rp_scene_evolution_resolve_and_fifo_eviction() -> None:
    """FD-04 필수 게이트: 36턴 한국어 자연 RP에서 추가->갱신->해소->FIFO 퇴거(32/64) 및 삽입순 유지 검증."""
    repos = _repos()
    _seed_runtime(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("36턴 한국어 RP", "cp_1", "up_1")

    # 36턴에 걸쳐 이벤트/사실/훅 35개+ 추가, 일부 해소(새 대사에 옛 문구 verbatim 없음!),
    # 임의 플래그 키 66개 추가(영어 11단어 화이트리스트 밖), 합성 한국어 situation_summary 갱신
    payloads: list[dict[str, Any]] = []
    turn_texts: list[tuple[str, str]] = []

    for turn in range(1, 37):
        rev = turn  # 매 턴 revision이 1씩 증가
        if turn == 1:
            user_txt = "안으로 들어간다. 오래된 고서관 복도를 천천히 살핀다."
            asst_txt = "미라가 촛불을 들어 어두운 지하 서고 입구를 비추며 비밀 금고가 잠겨 있다고 말했다."
            patch = {
                "expected_revision": rev,
                "location": "지하 서고 입구",
                "time_label": "깊은 밤",
                "situation_summary": "플레이어가 미라와 함께 지하 서고 입구에서 잠긴 금고를 발견했다.",
                "events_added": ["지하 서고 탐색 시작"],
                "facts_added": ["비밀 금고가 현재 잠겨 있다"],
                "hooks_added": ["금고를 열 청동 열쇠의 행방"],
                "flags_set": {"secret_vault_sealed": True, "candle_lit": True},
                "evidence": [
                    {"operation": "location_set", "canonical_target": "지하 서고 입구", "normalized_claim": "지하 서고 입구", "source_message": "assistant", "source_span": "어두운 지하 서고 입구를 비추며"},
                    {"operation": "time_set", "canonical_target": "깊은 밤", "normalized_claim": "깊은 밤", "source_message": "assistant", "source_span": "촛불을 들어 어두운"},
                    {"operation": "summary_set", "canonical_target": "플레이어가 미라와 함께 지하 서고 입구에서 잠긴 금고를 발견했다.", "normalized_claim": "지하 서고 탐색과 금고 발견 요약", "source_message": "assistant", "source_span": "지하 서고 입구를 비추며 비밀 금고가 잠겨 있다고 말했다"},
                    {"operation": "event_add", "canonical_target": "지하 서고 탐색 시작", "normalized_claim": "지하 서고 탐색", "source_message": "assistant", "source_span": "어두운 지하 서고 입구를 비추며"},
                    {"operation": "fact_add", "canonical_target": "비밀 금고가 현재 잠겨 있다", "normalized_claim": "비밀 금고 잠김", "source_message": "assistant", "source_span": "비밀 금고가 잠겨 있다고 말했다"},
                    {"operation": "hook_add", "canonical_target": "금고를 열 청동 열쇠의 행방", "normalized_claim": "금고 열쇠 행방", "source_message": "assistant", "source_span": "비밀 금고가 잠겨 있다고 말했다"},
                    {"operation": "flag_set", "canonical_target": "secret_vault_sealed", "normalized_claim": "비밀 금고가 잠겨 있음", "source_message": "assistant", "source_span": "비밀 금고가 잠겨 있다고 말했다"},
                    {"operation": "flag_set", "canonical_target": "candle_lit", "normalized_claim": "촛불을 켬", "source_message": "assistant", "source_span": "미라가 촛불을 들어"},
                ],
            }
            payloads.append({
                "summary": "지하 서고 입구 도착 및 금고 발견",
                "outcome": "scene_transition",
                "player_commitments": ["안으로 들어간다"],
                "npc_actions": ["미라가 촛불로 입구를 비췄다"],
                "established_facts": ["비밀 금고가 현재 잠겨 있다"],
                "unresolved_hooks": ["금고를 열 청동 열쇠의 행방"],
                "scene_patch": patch,
                "character_updates": [],
            })
        elif turn == 2:
            # 해소/제거 테스트: 새 대사에 과거 원문("비밀 금고가 현재 잠겨 있다", "금고를 열 청동 열쇠의 행방")이 verbatim으로 없어도 해소 성공!
            user_txt = "정면 책상 서랍에서 열쇠를 꺼내 자물쇠를 돌린다."
            asst_txt = "철컥 소리와 함께 무거운 철문이 열리고 내부 문서가 모습을 드러냈다."
            patch = {
                "expected_revision": rev,
                "events_resolved": ["지하 서고 탐색 시작"],
                "facts_removed": ["비밀 금고가 현재 잠겨 있다"],
                "hooks_resolved": ["금고를 열 청동 열쇠의 행방"],
                "events_added": ["금고 개방 완료"],
                "facts_added": ["금고 안에서 고대 문서를 확보했다"],
                "hooks_added": ["고대 문서의 암호 해독"],
                "flags_set": {"secret_vault_sealed": False, "ancient_scroll_found": True},
                "evidence": [
                    {"operation": "event_resolve", "canonical_target": "지하 서고 탐색 시작", "normalized_claim": "탐색 완료", "source_message": "assistant", "source_span": "무거운 철문이 열리고"},
                    {"operation": "fact_remove", "canonical_target": "비밀 금고가 현재 잠겨 있다", "normalized_claim": "잠금 해제됨", "source_message": "assistant", "source_span": "무거운 철문이 열리고"},
                    {"operation": "hook_resolve", "canonical_target": "금고를 열 청동 열쇠의 행방", "normalized_claim": "열쇠를 찾아 사용함", "source_message": "user", "source_span": "열쇠를 꺼내 자물쇠를 돌린다"},
                    {"operation": "event_add", "canonical_target": "금고 개방 완료", "normalized_claim": "금고 철문이 열림", "source_message": "assistant", "source_span": "무거운 철문이 열리고"},
                    {"operation": "fact_add", "canonical_target": "금고 안에서 고대 문서를 확보했다", "normalized_claim": "내부 문서 확보", "source_message": "assistant", "source_span": "내부 문서가 모습을 드러냈다"},
                    {"operation": "hook_add", "canonical_target": "고대 문서의 암호 해독", "normalized_claim": "문서 해독 필요", "source_message": "assistant", "source_span": "내부 문서가 모습을 드러냈다"},
                    {"operation": "flag_set", "canonical_target": "secret_vault_sealed", "normalized_claim": "철문이 열림", "source_message": "assistant", "source_span": "무거운 철문이 열리고"},
                    {"operation": "flag_set", "canonical_target": "ancient_scroll_found", "normalized_claim": "문서 발견", "source_message": "assistant", "source_span": "내부 문서가 모습을 드러냈다"},
                ],
            }
            payloads.append({
                "summary": "금고를 열고 고대 문서를 확보함",
                "outcome": "action_succeeded",
                "player_commitments": ["정면 책상 서랍에서 열쇠를 꺼내 자물쇠를 돌린다"],
                "npc_actions": [],
                "established_facts": [],
                "unresolved_hooks": [],
                "scene_patch": patch,
                "character_updates": [],
            })
        else:
            # 3~36턴(34턴): 매 턴 이벤트 1개, 사실 1개, 훅 1개, 플래그 2개 추가 -> 총 35개(상한 32 초과) / 플래그 70개(상한 64 초과)
            user_txt = f"나는 {turn}번째 단서 기록실 안으로 들어가 단서{turn}를 조사한다."
            asst_txt = f"미라가 {turn}번째 단서 기록실에서 사건{turn}과 사실{turn}, 복선{turn}을 확인하고 표식{turn}을 남겼다."
            ev_name = f"사건{turn} 진행"
            fact_name = f"사실{turn} 확인됨"
            hook_name = f"복선{turn} 추적 필요"
            flag_a = f"clue_alpha_{turn:02d}"
            flag_b = f"clue_beta_{turn:02d}"
            patch = {
                "expected_revision": rev,
                "events_added": [ev_name],
                "facts_added": [fact_name],
                "hooks_added": [hook_name],
                "flags_set": {flag_a: True, flag_b: turn},
                "evidence": [
                    {"operation": "event_add", "canonical_target": ev_name, "normalized_claim": ev_name, "source_message": "assistant", "source_span": f"사건{turn}과 사실{turn}"},
                    {"operation": "fact_add", "canonical_target": fact_name, "normalized_claim": fact_name, "source_message": "assistant", "source_span": f"사건{turn}과 사실{turn}"},
                    {"operation": "hook_add", "canonical_target": hook_name, "normalized_claim": hook_name, "source_message": "assistant", "source_span": f"복선{turn}을 확인하고"},
                    {"operation": "flag_set", "canonical_target": flag_a, "normalized_claim": f"표식{turn}", "source_message": "assistant", "source_span": f"표식{turn}을 남겼다"},
                    {"operation": "flag_set", "canonical_target": flag_b, "normalized_claim": f"단서{turn}", "source_message": "user", "source_span": f"단서{turn}를 조사한다"},
                ],
            }
            payloads.append({
                "summary": f"{turn}턴 단서 조사",
                "outcome": "observation",
                "player_commitments": [],
                "npc_actions": [],
                "established_facts": [],
                "unresolved_hooks": [],
                "scene_patch": patch,
                "character_updates": [],
            })
        turn_texts.append((user_txt, asst_txt))

    analyzer = PostTurnAnalyzer(repos, _Registry(_SequentialJsonAdapter(payloads)), MagicMock(), dse)

    for turn_idx, (u_txt, a_txt) in enumerate(turn_texts, start=1):
        u_msg = chat.save_user_message(session.id, u_txt)
        a_msg = chat.save_assistant_message(session.id, a_txt)
        tr, next_scene, updates = await analyzer.analyze_turn(
            session.id, u_msg.id, a_msg.id, u_txt, a_txt, turn_idx,
        )
        assert tr.analysis_status == "applied", f"Turn {turn_idx} failed: {tr.analysis_error}"
        assert next_scene is not None
        repos.apply_post_turn_result(
            turn_result=tr, next_scene_state=next_scene, dynamic_state_updates=updates,
        )

    final_row = repos.scene_states.get_by_session_id(session.id)
    assert final_row is not None
    final_scene = decode_scene_state(final_row.state_blob, expected_session_id=session.id)
    assert final_scene.revision == 37
    assert final_scene.location == "지하 서고 입구"
    assert "금고" in final_scene.situation_summary
    # Turn 2에서 해소된 항목이 사라졌는지 확인
    assert "지하 서고 탐색 시작" not in final_scene.active_events
    assert "비밀 금고가 현재 잠겨 있다" not in final_scene.active_facts
    assert "금고를 열 청동 열쇠의 행방" not in final_scene.unresolved_hooks
    # FIFO 퇴거 검증: 상한 32/64 유지 + 가장 오래된 항목 퇴거 + 최신 항목이 맨 뒤에 삽입순 유지
    assert len(final_scene.active_events) == 32
    assert len(final_scene.active_facts) == 32
    assert len(final_scene.unresolved_hooks) == 32
    assert len(final_scene.scene_flags) == 64
    assert final_scene.active_events[-1] == "사건36 진행"
    assert final_scene.active_events[0] == "사건5 진행"
    assert "금고 개방 완료" not in final_scene.active_events  # FIFO evicted!
    assert "clue_beta_36" in final_scene.scene_flags
    assert "candle_lit" not in final_scene.scene_flags  # FIFO evicted!


def test_fd04_korean_non_commitment_zero_false_positives() -> None:
    """FD-04: 한국어 정상 선언문 4종 오탐 0건 + 실제 부정/조건/질문 차단 유지."""
    assert validate_player_commitments("안으로 들어간다.", ["안으로 들어간다"]) == ["안으로 들어간다"]
    assert validate_player_commitments("안녕하세요.", ["안녕하세요"]) == ["안녕하세요"]
    assert validate_player_commitments("정면.", ["정면"]) == ["정면"]
    assert validate_player_commitments("정면 돌파한다.", ["정면 돌파한다"]) == ["정면 돌파한다"]
    assert validate_player_commitments("나는 피아니스트다.", ["나는 피아니스트다"]) == ["나는 피아니스트다"]

    # 실제 부정/조건/질문은 여전히 거부되어야 함
    for text, claim in [
        ("나는 안 간다.", "나는 안 간다"),
        ("아니 그건 거짓말이다.", "아니 그건 거짓말이다"),
        ("열쇠가 있으면 문을 연다.", "열쇠가 있으면 문을 연다"),
        ("문을 열까?", "문을 열까"),
    ]:
        with pytest.raises(ValueError, match="선언 절"):
            validate_player_commitments(text, [claim])


@pytest.mark.asyncio
async def test_fd04_scene_patch_null_no_autopromotion_partial_isolation_and_json_mode() -> None:
    """FD-04: scene_patch=null 자동 승격 제거, scene_patch 실패 시 partial 격리, 닫히지 않은 펜스 복구, json_mode 활성화."""
    repos = _repos()
    _seed_runtime(repos, supports_json_mode=1)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("부분 실패 격리 테스트", "cp_1", "up_1")

    # 1. scene_patch=null + established_facts/unresolved_hooks 존재 시 크래시하지 않고 정상 처리
    payload_null_patch = {
        "summary": "사실 언급",
        "outcome": "dialogue",
        "player_commitments": [],
        "npc_actions": ["미라가 전설을 설명했다"],
        "established_facts": ["고대 도서관은 백 년 전 지어졌다"],
        "unresolved_hooks": ["사라진 초대 관장의 행방"],
        "scene_patch": None,
        "character_updates": [{
            "character_id": "ai_1",
            "relationship_changes": {"trust": 3},
            "memories": [{"trigger": "shared_experience", "content": "전설을 함께 이야기함", "impact": "친밀감 증가"}],
            "emotional_state": "온화함",
            "event": None,
        }],
    }
    # 2. scene_patch는 invalid(근거 없음)이지만 character_updates는 valid -> analysis_status == "partial" + character_updates 보존!
    payload_partial = (
        "```json\n"
        + json.dumps({
            "summary": "신뢰 상승",
            "outcome": "dialogue",
            "player_commitments": [],
            "npc_actions": [],
            "established_facts": [],
            "unresolved_hooks": [],
            "scene_patch": {"expected_revision": 1, "facts_added": ["근거 없는 환각 사실"], "evidence": []},
            "character_updates": [{
                "character_id": "ai_1",
                "relationship_changes": {"trust": 4},
                "memories": [],
                "emotional_state": "신뢰함",
                "event": None,
            }],
        }, ensure_ascii=False)
        # 의도적으로 닫는 ``` 펜스를 누락해 복구 파싱 검증
    )

    adapter = _SequentialJsonAdapter([payload_null_patch, payload_partial])
    analyzer = PostTurnAnalyzer(repos, _Registry(adapter), MagicMock(), dse)

    # 프롬프트 템플릿에 // 주석이 없어야 하고 evidence 예시가 포함되어야 한다
    prompt_str = analyzer._build_prompt(
        SceneState(session_id=session.id),
        [dse.create_initial_state("ai_1", session.id)],
        "미라",
        "[user]: 안녕",
    )
    assert "// " not in prompt_str
    assert '"evidence"' in prompt_str

    u1 = chat.save_user_message(session.id, "도서관 역사 알려줘")
    a1 = chat.save_assistant_message(session.id, "백 년 전에 지어졌습니다.")
    tr1, next_scene1, updates1 = await analyzer.analyze_turn(session.id, u1.id, a1.id, u1.content, a1.content, 1)
    assert tr1.analysis_status == "applied"
    assert next_scene1 is None
    assert len(updates1) == 1
    assert adapter.requests[0].json_mode is True
    repos.apply_post_turn_result(turn_result=tr1, next_scene_state=next_scene1, dynamic_state_updates=updates1)

    u2 = chat.save_user_message(session.id, "고마워 미라")
    a2 = chat.save_assistant_message(session.id, "천만에요.")
    tr2, next_scene2, updates2 = await analyzer.analyze_turn(session.id, u2.id, a2.id, u2.content, a2.content, 2)
    assert tr2.analysis_status == "partial"
    assert tr2.scene_patch is None
    assert next_scene2 is None
    assert len(updates2) == 1
    assert updates2[0].relationship_state.trust > updates1[0].relationship_state.trust
    repos.apply_post_turn_result(turn_result=tr2, next_scene_state=next_scene2, dynamic_state_updates=updates2)


# ============================================================
# FD-05: 한국어 토큰 추정, 2단계 예산 우선순위, 역할 교대, 메타/중복 정리, 400 재시도
# ============================================================


def test_fd05_korean_token_estimation_2stage_budget_post_history_and_role_alternation() -> None:
    """FD-05: 한국어 토큰 추정, dynamic_state 필수 우선순위, 후행 배치, 역할 교대, 빈 system_base 방어."""
    assert estimate_tokens("") == 1
    assert estimate_tokens("a" * 100) == 25
    assert estimate_tokens("가" * 40) == 60

    # 1. ai_persona가 비활성이고 worldbook이 거대해도 scene_state + dynamic_state가 Stage 1으로 보존된다
    order_no_ai = [
        ("system_base", True),
        ("ai_persona", False),
        ("worldbook", True),
        ("chat_history", True),
        ("lorebook", True),
        ("current_input", True),
    ]
    assembled = assemble_prompt(
        prompt_order=order_no_ai,
        system_base="SYS_BASE",
        scene_state_text="[현재 장면 상태(SceneState)]\n- 장소: 고서관",
        user_persona_text=None,
        ai_persona_text="DISABLED_AI_PERSONA",
        dynamic_state_blocks=[
            PromptBlock.create("ai_persona", "[동적 상태: 미라]\n신뢰: 80/100", source_id="ai_1", source_category="dynamic_state"),
        ],
        worldbook_blocks=[PromptBlock.create("worldbook", "W" * 4000)],
        lorebook_blocks=[PromptBlock.create("lorebook", "[로어] 후행 로어", source_id="le_1")],
        history_messages=[
            ("user", "첫 질문"),
            ("assistant", "첫 답변"),
            ("user", "취소된 고아 입력"),
        ],
        current_input="이어지는 입력",
        context_budget=400,
        max_output_tokens=100,
    )
    assert "[현재 장면 상태(SceneState)]" in assembled.messages[0].content
    assert "[동적 상태: 미라]" in assembled.messages[0].content
    assert "DISABLED_AI_PERSONA" not in assembled.messages[0].content

    # 2. R2-H05: chat_history 뒤에 배치된 lorebook은 중간 role="system" 없이 마지막 current_input user 메시지의 구조화 프리픽스로 결합된다
    lore_msg_indices = [
        idx for idx, m in enumerate(assembled.messages) if "후행 로어" in m.content
    ]
    assert len(lore_msg_indices) == 1
    assert lore_msg_indices[0] == len(assembled.messages) - 1
    assert assembled.messages[-1].role == "user"
    assert assembled.messages[-1].content.index("후행 로어") < assembled.messages[-1].content.index("이어지는 입력")
    assert sum(1 for m in assembled.messages if m.role == "system") == 1

    # 3. 역할 교대 정규화: 고아 user + current_input이 연속 user, user로 나가지 않으며 절단 후 선행 assistant 제거
    alt_result = assemble_prompt(
        prompt_order=[
            ("system_base", True),
            ("chat_history", True),
            ("current_input", True),
        ],
        system_base="SYS",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[],
        lorebook_blocks=[],
        history_messages=[
            ("user", "아주 오래된 질문 " + "가" * 100),
            ("assistant", "잘린 짝의 답변"),
            ("user", "최근 질문"),
            ("user", "고아 연속 질문"),
        ],
        current_input="현재 질문",
        context_budget=260,
        max_output_tokens=60,
    )
    non_system_roles = [m.role for m in alt_result.messages if m.role != "system"]
    assert non_system_roles[0] == "user"
    for prev_role, next_role in zip(non_system_roles, non_system_roles[1:]):
        assert prev_role != next_role, f"연속 동일 역할 발생: {non_system_roles}"

    # 4. 빈 system_base + 다른 시스템 블록 부재 시 빈 system MessageSlot 생성 금지
    empty_sys = assemble_prompt(
        prompt_order=[("system_base", True), ("current_input", True)],
        system_base="",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[],
        lorebook_blocks=[],
        history_messages=[],
        current_input="안녕",
        context_budget=4096,
    )
    assert all(len(m.content) >= 1 for m in empty_sys.messages)
    assert empty_sys.messages[-1].role == "user"


def test_fd05_lorebook_continue_scenestate_scan_worldbook_cap_and_persona_dedup() -> None:
    """FD-05: 로어북 continue·SceneState 스캔·8개 오프바이원 수정, 월드북 전역정렬+5000캡, 페르소나 중복/모순 제거."""
    # 1. Lorebook break -> continue 검증 및 title 포함
    big = LoreEntryData(id="le_big", lorebook_id="lb_1", title="거대 로어", activation_keys=["유물"], content="가" * 200, priority=500)
    small = LoreEntryData(id="le_small", lorebook_id="lb_1", title="작은 로어", activation_keys=["유물"], content="짧은 설명", priority=100)
    matched = match_lore_entries([big, small], ["유물"], max_tokens=100)
    assert [b.source_id for b in matched] == ["le_small"]
    assert "작은 로어" in matched[0].content

    # 2. PromptService 통합 검증
    repos = _repos()
    repos.lorebooks.upsert(LorebookRow(id="lb_1", name="L", description=""))
    repos.worldbooks.upsert(WorldbookRow(id="wb_1", name="W1", description=""))
    repos.worldbooks.upsert(WorldbookRow(id="wb_2", name="W2", description=""))

    repos.lore_entries.upsert(LoreEntryRow(
        id="le_scene", lorebook_id="lb_1", title="지하서고 비밀",
        activation_keys_json='["지하서고"]', content="지하서고는 봉인되어 있다.", priority=200, enabled=1,
    ))
    repos.lore_entries.upsert(LoreEntryRow(
        id="le_8th", lorebook_id="lb_1", title="여덟번째 기억",
        activation_keys_json='["여덟번째키워드"]', content="8번째 전 메시지도 스캔된다.", priority=150, enabled=1,
    ))
    # 다중 월드북 전역 priority 정렬 + 5000 토큰 상한 검증
    repos.world_entries.upsert(WorldEntryRow(
        id="we_low", worldbook_id="wb_1", title="낮은 항목", category="culture",
        content="낮은 우선순위 배경", priority=100, enabled=1,
    ))
    repos.world_entries.upsert(WorldEntryRow(
        id="we_high", worldbook_id="wb_2", title="높은 항목", category="history",
        content="높은 우선순위 배경", priority=500, enabled=1,
    ))

    source_persona = {
        "core_dynamic": {"core_wants": ["지식 수호"], "core_fears": ["서고 소실"]},
        "social_model": {
            "general_style": "신중함",
            "relationship_state": {"trust": 15, "familiarity": 5},
        },
        "habits": {"speech": "정중한 말투", "gestures": "안경을 고쳐 쓴다"},
        "response_rules": {"rule_1": "메타 발언 금지"},
        "behavior_rules": {"when_uncertain": "신중히 관찰"},
    }
    _seed_runtime(
        repos,
        lorebook_ids=["lb_1"],
        worldbook_ids=["wb_1", "wb_2"],
        source_persona=source_persona,
        personality_text=json.dumps(source_persona["core_dynamic"], ensure_ascii=False),
        speaking_style_text=json.dumps(source_persona["habits"]["speech"], ensure_ascii=False),
        goals_text=json.dumps(source_persona["core_dynamic"]["core_wants"], ensure_ascii=False),
        restrictions_text=json.dumps(source_persona["response_rules"], ensure_ascii=False),
        relationships_text=json.dumps(source_persona["social_model"], ensure_ascii=False),
        weaknesses_text=json.dumps(source_persona["core_dynamic"]["core_fears"], ensure_ascii=False),
    )

    chat_svc = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
    session = chat_svc.create_session("메타 통합 테스트", "cp_1", "up_1")

    # create_session이 present_character_ids를 활성 AI 페르소나 ID로 초기화했는지 확인
    scene_row = repos.scene_states.get_by_session_id(session.id)
    assert scene_row is not None
    initial_scene = decode_scene_state(scene_row.state_blob, expected_session_id=session.id)
    assert initial_scene.present_character_ids == ["ai_1"]

    # SceneState에 장소 "지하서고" 설정
    from chitchat.services.state_codec import encode_scene_state
    initial_scene.location = "지하서고"
    scene_row.state_blob = encode_scene_state(initial_scene)
    repos.scene_states.upsert(scene_row)

    # 8개 히스토리: 가장 오래된(인덱스 0, 뒤에서 8번째) 메시지에 여덟번째키워드 포함
    history = [("user", "여덟번째키워드 언급")] + [("assistant", f"일반 대화 {i}") for i in range(7)]
    assembled = PromptService(repos).build_prompt(
        chat_profile_id="cp_1",
        user_persona_id="up_1",
        history_messages=history,
        current_input="오늘 어때?",
        context_budget=16000,
        session_id=session.id,
    )
    sys_text = assembled.messages[0].content

    # SceneState present_character_ids가 ULID 대신 이름으로 매핑됨
    assert "- 등장 캐릭터: 미라" in sys_text
    assert "ai_1" not in sys_text
    # SceneState 텍스트로 로어북 매칭 + 8번째 히스토리 로어북 매칭
    assert "le_scene" in assembled.matched_lore_entry_ids
    assert "le_8th" in assembled.matched_lore_entry_ids
    assert "지하서고 비밀" in sys_text
    # UserPersona.name + WorldEntry.title/category 포함 + 다중 월드북 전역 priority 정렬
    assert "여행자 카이" in sys_text
    assert "[history] 높은 항목" in sys_text
    assert "[culture] 낮은 항목" in sys_text
    assert sys_text.index("높은 항목") < sys_text.index("낮은 항목")
    # 정적 relationship_state 제거 + 4개 중복 섹션 단일화
    assert '"relationship_state"' not in sys_text
    assert sys_text.count("메타 발언 금지") == 1
    assert sys_text.count("정중한 말투") == 1
    assert sys_text.count("지식 수호") == 1
    assert sys_text.count("서고 소실") == 1


@pytest.mark.asyncio
async def test_fd05_context_overflow_400_retries_once_with_shrunk_context() -> None:
    """FD-05: Provider 400 컨텍스트 초과 시 히스토리/로어북 50% 축소 후 정확히 1회 재시도한다."""
    repos = _repos()
    _seed_runtime(repos, context_window=8192)

    class _OverflowOnceAdapter:
        def __init__(self) -> None:
            self.attempts: list[int] = []

        async def stream_chat(self, _profile: object, request: Any, _api_key: object):
            self.attempts.append(len(request.messages))
            if len(self.attempts) == 1:
                raise ProviderApiError(
                    "HTTP 400: maximum context length exceeded",
                    provider_kind="openrouter",
                    status_code=400,
                )
            yield ChatStreamChunk(delta="축소 재시도 성공 응답입니다.", finish_reason="stop")

    adapter = _OverflowOnceAdapter()
    chat_svc = ChatService(repos, _Registry(adapter), MagicMock(), PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
    session = chat_svc.create_session("8K 초과 재시도", "cp_1", "up_1")

    # 10개 히스토리 사전 적재
    for i in range(5):
        chat_svc.save_user_message(session.id, f"사용자 히스토리 메시지 {i} " + "가" * 30)
        chat_svc.save_assistant_message(session.id, f"어시스턴트 응답 {i} " + "나" * 30)

    finished: list[str] = []
    errors: list[str] = []
    await chat_svc.start_user_turn(
        session.id, "최신 질문입니다.",
        lambda _d: None,
        lambda full_text, *_rest: finished.append(full_text),
        errors.append,
    )
    assert errors == []
    assert finished == ["축소 재시도 성공 응답입니다."]
    assert len(adapter.attempts) == 2
    assert adapter.attempts[1] < adapter.attempts[0]


# ============================================================
# FD-02 (Phase 1): analyzing -> done 이벤트, Stop 보존, WS 30s ping/pong, turn_result_status
# ============================================================


@pytest.mark.asyncio
async def test_fd02_ws_analyzing_event_and_stop_during_analysis_preserves_message() -> None:
    """FD-02: analyzing 이벤트 발행 및 analyzing 중 Stop 시 커밋된 AI 응답이 DB에 보존된다."""
    repos = _repos()
    _seed_runtime(repos)

    analysis_started = asyncio.Event()
    release_analysis = asyncio.Event()

    class _SlowPTA:
        async def analyze_turn(self, **kwargs: Any) -> tuple[TurnResult, None, list[Any]]:
            analysis_started.set()
            await release_analysis.wait()
            return (
                TurnResult(
                    session_id=kwargs["session_id"],
                    user_message_id=kwargs["user_msg_id"],
                    assistant_message_id=kwargs["assistant_msg_id"],
                    turn_number=kwargs["turn_number"],
                    summary="완료",
                    outcome="no_state_change",
                    analysis_status="no_change",
                    dynamic_state_mode="unchanged",
                ),
                None,
                [],
            )

    class _FastAdapter:
        async def stream_chat(self, _p: object, _r: Any, _k: object):
            yield ChatStreamChunk(delta="이미 완성된 AI 응답입니다.", finish_reason="stop")

    class _FakeWS:
        def __init__(self) -> None:
            self.sent: list[dict[str, Any]] = []

        async def send_json(self, payload: dict[str, Any]) -> None:
            self.sent.append(payload)

    # 1. 정상 흐름: chunk -> analyzing -> done
    chat_svc = ChatService(
        repos, _Registry(_FastAdapter()), MagicMock(), PromptService(repos),  # type: ignore[arg-type]
        DynamicStateEngine(), post_turn_analyzer=_SlowPTA(),
    )
    session = chat_svc.create_session("Analyzing 테스트", "cp_1", "up_1")
    ws1 = _FakeWS()
    release_analysis.set()
    await _stream_ai_response(ws1, chat_svc, session.id, "첫 인사")  # type: ignore[arg-type]
    types1 = [item["type"] for item in ws1.sent]
    assert types1 == ["chunk", "analyzing", "done"]
    assert ws1.sent[1]["message_id"] == ws1.sent[2]["message_id"]

    # GET /api/sessions/{id} 에 turn_result_status 포함 확인 + dynamic-state topic_comfort + turn-result character_names 확인
    app = FastAPI()
    app.include_router(chat_routes.router, prefix="/api")
    dse = DynamicStateEngine()
    app.dependency_overrides[get_chat_service] = lambda: chat_svc
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_dynamic_state_engine] = lambda: dse
    client = TestClient(app)
    sess_resp = client.get(f"/api/sessions/{session.id}")
    assert sess_resp.status_code == 200
    asst_msgs = [m for m in sess_resp.json()["messages"] if m["role"] == "assistant"]
    assert len(asst_msgs) == 1
    assert asst_msgs[0]["turn_result_status"] == "no_change"

    # dynamic-state 응답에 topic_comfort 포함 확인 (FD-07)
    ds_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds_row is not None
    ds_obj = dse.decompress_state(ds_row.state_blob, expected_character_id="ai_1", expected_session_id=session.id)
    ds_obj.relationship_state.topic_comfort["고서관 역사"] = 85
    ds_row.state_blob = dse.compress_state(ds_obj)
    repos.dynamic_states.upsert(ds_row)

    ds_resp = client.get(f"/api/sessions/{session.id}/dynamic-state")
    assert ds_resp.status_code == 200
    assert ds_resp.json()["characters"][0]["topic_comfort"] == {"고서관 역사": 85}

    # turn-result 응답에 character_names 매핑 포함 확인 (FD-07)
    tr_resp = client.get(f"/api/messages/{asst_msgs[0]['id']}/turn-result")
    assert tr_resp.status_code == 200
    assert tr_resp.json()["character_names"] == {"ai_1": "미라"}

    # 2. analyzing 단계 중 Stop(취소) -> 커밋된 AI 응답이 DB에 보존됨
    analysis_started.clear()
    release_analysis.clear()
    ws2 = _FakeWS()
    task = asyncio.create_task(_stream_ai_response(ws2, chat_svc, session.id, "두 번째 인사"))  # type: ignore[arg-type]
    await asyncio.wait_for(analysis_started.wait(), timeout=2.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert repos.chat_messages.count_by_session_role(session.id, "assistant") == 2
    saved_msgs = repos.chat_messages.get_by_session(session.id)
    assert saved_msgs[-1].content == "이미 완성된 AI 응답입니다."


@pytest.mark.asyncio
async def test_fd02_ws_keepalive_ping_pong_and_idle_close(monkeypatch: pytest.MonkeyPatch) -> None:
    """FD-02: WS 유휴 시 ping 송신, pong 수신 시 정상 유지, 무응답 누적 시 정상 종료(TimeoutError 미전파)."""
    repos = _repos()
    _seed_runtime(repos)
    chat_svc = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
    session = chat_svc.create_session("Keepalive 테스트", "cp_1", "up_1")
    cap = chat_svc.issue_ws_capability(session.id)

    monkeypatch.setattr(chat_routes, "WS_KEEPALIVE_INTERVAL_SECONDS", 0.03)
    monkeypatch.setattr(chat_routes, "WS_IDLE_CLOSE_SECONDS", 0.09)

    class _KeepaliveWS:
        def __init__(self) -> None:
            self.headers = {
                "origin": "http://127.0.0.1:8000",
                "sec-websocket-protocol": f"chitchat, {cap}",
            }
            self.client = type("Client", (), {"host": "127.0.0.1"})()
            self.sent: list[dict[str, Any]] = []
            self.closed_code: int | None = None
            self.pong_sent = False

        async def accept(self, subprotocol: str | None = None) -> None:
            return None

        async def receive_text(self) -> str:
            if not self.pong_sent and any(m.get("type") == "ping" for m in self.sent):
                self.pong_sent = True
                return json.dumps({"type": "pong"})
            await asyncio.sleep(1.0)
            return ""

        async def send_json(self, payload: dict[str, Any]) -> None:
            self.sent.append(payload)

        async def close(self, code: int = 1000, reason: str = "") -> None:
            self.closed_code = code

    ws = _KeepaliveWS()
    await chat_routes.chat_websocket(ws, session.id, chat_svc)  # type: ignore[arg-type]
    assert any(m.get("type") == "ping" for m in ws.sent)
    assert ws.pong_sent is True
    assert ws.closed_code == 1000


# ============================================================
# FD-06: 글로벌 예외 핸들러(422/404/409 + details) & FD-03 WorldEntry.category
# ============================================================


def test_fd06_global_exception_handlers_and_validation_details() -> None:
    """FD-06: ValueError->422, LookupError/KeyError->404, IntegrityError->409, validation details 반환."""
    app = create_app()

    class _ErrorRaisingProfileService:
        mode = "value"

        def get_all_lorebooks(self) -> list[Any]:
            if self.mode == "value":
                raise ValueError("잘못된 상태 값입니다.")
            if self.mode == "lookup":
                raise KeyError("missing_secret_internal_key")
            raise IntegrityError("INSERT INTO secret_table ...", {}, Exception("UNIQUE constraint failed"))

    err_svc = _ErrorRaisingProfileService()
    app.dependency_overrides[get_profile_service] = lambda: err_svc
    client = TestClient(app, raise_server_exceptions=False)

    err_svc.mode = "value"
    r_val = client.get("/api/lorebooks")
    assert r_val.status_code == 422
    assert r_val.json()["error"]["code"] == "VALIDATION_ERROR"

    err_svc.mode = "lookup"
    r_lookup = client.get("/api/lorebooks")
    assert r_lookup.status_code == 404
    assert r_lookup.json()["error"]["code"] == "NOT_FOUND"
    assert "missing_secret_internal_key" not in r_lookup.text

    err_svc.mode = "integrity"
    r_int = client.get("/api/lorebooks")
    assert r_int.status_code == 409
    assert r_int.json()["error"]["code"] == "CONFLICT"
    assert "secret_table" not in r_int.text

    # validation_error_handler가 details(field, message)를 반환해야 한다
    r_pydantic = client.post("/api/lorebooks", json={"name": ""})
    assert r_pydantic.status_code == 422
    body = r_pydantic.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(body["error"].get("details"), list)
    assert any("name" in d["field"] for d in body["error"]["details"])


def test_fd03_world_entry_category_crud() -> None:
    """FD-03 (HIGH-11): WorldEntry.category가 Domain/POST/PUT/GET 전 계층에 연결된다."""
    repos = _repos()
    repos.worldbooks.upsert(WorldbookRow(id="wb_cat", name="카테고리 월드북", description=""))

    # Domain 모델 지원 확인
    domain_entry = WorldEntryData(
        id="we_1", worldbook_id="wb_cat", title="대륙 연대기",
        category="history", content="오랜 역사가 흐른 대륙", priority=300,
    )
    assert domain_entry.category == "history"

    app = FastAPI()
    app.include_router(profiles_router, prefix="/api")
    svc = ProfileService(repos)
    app.dependency_overrides[get_profile_service] = lambda: svc
    client = TestClient(app)

    create_resp = client.post("/api/worldbooks/wb_cat/entries", json={
        "title": "왕국 건국사",
        "category": "history",
        "content": "제1왕국은 북부 산맥에서 시작되었다.",
        "priority": 400,
        "enabled": True,
    })
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["category"] == "history"

    update_resp = client.put(f"/api/world-entries/{created['id']}", json={
        "title": "왕국 건국사 (개정)",
        "category": "factions",
        "content": "수정된 건국사 내용",
        "priority": 350,
        "enabled": True,
    })
    assert update_resp.status_code == 200
    assert update_resp.json()["category"] == "factions"

    get_resp = client.get(f"/api/worldbooks/entries/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["category"] == "factions"
