"""Phase 3 회귀 테스트: FD-11(VibeSmith 심리 루프, 연관 기억 검색, 64+ 롤링 요약, 수치 안정화) & FD-12(어댑터/매퍼/런타임 제약)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.config.user_preferences import UserPreferences
from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatProfileRow,
    ModelCacheRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.prompt_assembler import assemble_prompt
from chitchat.domain.provider_contracts import (
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatStreamChunk,
    ModelGenerationSettings,
    ProviderProfileData,
)
from chitchat.domain.scene import TurnResult
from chitchat.providers.capability_mapper import (
    map_gemini_model,
    map_openrouter_model,
)
from chitchat.providers.lmstudio_provider import LMStudioProvider
from chitchat.providers.openrouter_provider import OpenRouterProvider
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import PostTurnAnalyzer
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


def _seed_multichar_runtime(repos: RepositoryRegistry) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="MockProvider", provider_kind="openrouter",
        base_url="https://openrouter.ai/api/v1", enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="mock-model",
        display_name="Mock Model", context_window_tokens=8192, max_output_tokens=512,
        supported_parameters_json=json.dumps(["temperature", "max_output_tokens"]),
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=1,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Default Model", provider_profile_id="prov_1",
        model_id="mock-model",
        settings_json=json.dumps({
            "temperature": 0.7,
            "top_k": 40,          # 미지원 파라미터 -> 런타임 필터링되어야 함
            "seed": 123,          # 미지원 파라미터 -> 런타임 필터링되어야 함
            "max_output_tokens": 2048,  # capability 512 초과 -> 512로 클램핑되어야 함
        }),
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="여행자", description="고서관 탐험가",
    ))
    mira_source = {
        "core_dynamic": {
            "core_wants": ["고서관의 비밀 보존"],
            "core_fears": ["신뢰한 이의 배신"],
            "core_tension": "지식을 나누고 싶지만 상처받기 두려움",
        },
        "social_model": {
            "trust_builders": "약속을 지키고 조용히 경청하는 태도",
            "trust_breakers": "금서를 무단으로 열람하는 행동",
            "fears_from_user": "갑작스러운 추궁",
            "relationship_state": {"trust": 84, "familiarity": 50},
        },
        "emotional_dynamics": {
            "default_baseline": "절제된 평온",
            "stress_response": "침묵으로 거리 두기",
        },
        "memory_policy": {
            "important_triggers": ["promise_kept", "boundary_violation"],
        },
    }
    kai_source = {
        "core_dynamic": {
            "core_wants": ["잃어버린 지도 복원"],
            "core_fears": ["무능함 노출"],
        },
        "social_model": {
            "trust_builders": "탐험 성과를 인정해 줌",
            "trust_breakers": "동료를 버리고 도망침",
            "fears_from_user": "비웃음",
            "relationship_state": {"trust": 40, "familiarity": 30},
        },
        "emotional_dynamics": {
            "default_baseline": "차분한 호기심",
        },
        "memory_policy": {
            "important_triggers": ["shared_experience"],
        },
    }
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_mira", name="미라", role_name="고서관 관리자",
        personality="신중함", speaking_style="존댓말",
        source_persona_json=json.dumps(mira_source, ensure_ascii=False),
        enabled=1,
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_kai", name="카이", role_name="지도 제작자",
        personality="호기심 많음", speaking_style="친근한 어조",
        source_persona_json=json.dumps(kai_source, ensure_ascii=False),
        enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="MultiChar RP", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_mira", "ai_kai"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]",
        prompt_order_json="[]", system_base="system",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


# ============================================================
# FD-11: 멀티캐릭터 VibeSmith 심리 주입, topic_comfort/방어전략, 체감/회귀, 기억 중복·길이·turn_number
# ============================================================


@pytest.mark.asyncio
async def test_fd11_multicharacter_vibesmith_psychology_topic_comfort_defense_and_diminishing() -> None:
    """FD-11: 멀티캐릭터 심리 정책 주입, topic_comfort/active_defense_strategy 갱신, 80+ 체감, 감정 baseline 회귀."""
    repos = _repos()
    _seed_multichar_runtime(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("멀티캐릭터 심리", "cp_1", "up_1")

    # 카이의 현재 감정을 격앙 상태로 설정 -> 변화 없는 턴에 default_baseline("차분한 호기심") 방향으로 회귀해야 함
    kai_row = repos.dynamic_states.get_by_character_session("ai_kai", session.id)
    assert kai_row is not None
    kai_state = dse.decompress_state(kai_row.state_blob, expected_character_id="ai_kai", expected_session_id=session.id)
    kai_state.current_emotional_state = "격앙됨"
    kai_row.state_blob = dse.compress_state(kai_state)
    repos.dynamic_states.upsert(kai_row)

    long_memory_text = (
        "미라가 고서관 지하 금서고에서 플레이어와 나눈 약속을 오래도록 기억하기로 결심했고, "
        "금서의 봉인 절차와 열쇠 관리 규칙, 그리고 고대 사서들이 남긴 경고 문구의 의미까지 상세히 설명해 주며 "
        "오랜 경계심을 한 꺼풀 내려놓았다."
    )
    assert len(long_memory_text) > 120

    captured_prompts: list[str] = []

    class _CapturingAnalyzerAdapter:
        async def stream_chat(self, _p: object, request: ChatCompletionRequest, _k: object):
            captured_prompts.append(request.messages[0].content)
            payload = {
                "summary": "미라와 금서고 약속, 카이 진정",
                "outcome": "dialogue",
                "player_commitments": [],
                "npc_actions": ["미라가 규칙을 설명했다"],
                "established_facts": [],
                "unresolved_hooks": [],
                "scene_patch": None,
                "character_updates": [
                    {
                        "character_id": "ai_mira",
                        "relationship_changes": {"trust": 6},  # trust=84 >= 80 -> 50% 감쇠 (+3 -> 87)
                        "topic_comfort_changes": {"고서관": 15, "금서": -25},  # -25 -> -20 클램핑 (50->30)
                        "active_defense_strategy": "침묵으로 거리 두기",
                        "memories": [
                            {"trigger": "promise_kept", "content": long_memory_text, "impact": "trust+3"},
                            {"trigger": "promise_kept", "content": long_memory_text, "impact": "trust+3"},  # 중복
                        ],
                        "emotional_state": "신중한 안도",
                        "event": None,
                    },
                    {
                        "character_id": "ai_kai",
                        "relationship_changes": {"trust": 0},
                        "memories": [],
                        "emotional_state": "",  # 변화 없음 -> default_baseline("차분한 호기심") 방향 회귀
                        "event": None,
                    },
                ],
            }
            yield ChatStreamChunk(delta=json.dumps(payload, ensure_ascii=False), finish_reason="stop")

    analyzer = PostTurnAnalyzer(repos, _Registry(_CapturingAnalyzerAdapter()), MagicMock(), dse)
    u1 = chat.save_user_message(session.id, "약속을 지킬게, 미라.")
    a1 = chat.save_assistant_message(session.id, "알겠습니다. 금서고 규칙을 알려드리죠.")

    tr, next_scene, updates = await analyzer.analyze_turn(
        session.id, u1.id, a1.id, u1.content, a1.content, 1,
    )
    assert tr.analysis_status == "applied"
    assert len(captured_prompts) == 1
    prompt = captured_prompts[0]
    # 두 캐릭터 모두 id <-> name 매핑 및 VibeSmith 심리 정책이 주입되었는지 확인
    assert "ai_mira" in prompt and "미라" in prompt
    assert "ai_kai" in prompt and "카이" in prompt
    assert "약속을 지키고 조용히 경청하는 태도" in prompt
    assert "금서를 무단으로 열람하는 행동" in prompt
    assert "절제된 평온" in prompt
    assert "차분한 호기심" in prompt

    by_char = {st.character_id: st for st in updates}
    mira_updated = by_char["ai_mira"]
    assert mira_updated.relationship_state.trust == 87  # 84 + max(1, 6 // 2) = 87
    assert mira_updated.relationship_state.topic_comfort["고서관"] == 65
    assert mira_updated.relationship_state.topic_comfort["금서"] == 30
    assert mira_updated.active_defense_strategy == "침묵으로 거리 두기"
    # 중복 기억 제거 + 100자 절단 없음 + turn_number=1 (off-by-one 수정)
    assert len(mira_updated.memories) == 1
    assert mira_updated.memories[0].content == long_memory_text
    assert mira_updated.memories[0].turn_number == 1

    # 음수 감소는 80+에서도 감쇠 없이 전액 반영
    dse.update_relationship(mira_updated, {"trust": -6})
    assert mira_updated.relationship_state.trust == 81

    # 카이 감정 baseline 회귀 확인
    kai_updated = by_char["ai_kai"]
    assert "차분한 호기심" in kai_updated.current_emotional_state


# ============================================================
# FD-11: memories 테이블 아카이브(>32개) + 연관 기억 검색
# ============================================================


def test_fd11_memories_table_archive_and_associative_retrieval_beyond_32() -> None:
    """FD-11: 32개 라이브 윈도우 초과 기억도 memories 테이블에 아카이브 유지되고 연관 키워드로 검색/주입된다."""
    repos = _repos()
    _seed_multichar_runtime(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("장기 기억 아카이브", "cp_1", "up_1")

    # 40턴에 걸쳐 기억 40개 생성 (1턴 기억에 고유 키워드 "황금 나침반" + 높은 emotional_impact)
    first_mem_id = ""
    for turn in range(1, 41):
        u_msg = chat.save_user_message(session.id, f"턴 {turn} 입력")
        a_msg = chat.save_assistant_message(session.id, f"턴 {turn} 응답")
        ds_row = repos.dynamic_states.get_by_character_session("ai_mira", session.id)
        assert ds_row is not None
        state = dse.decompress_state(ds_row.state_blob, expected_character_id="ai_mira", expected_session_id=session.id)
        mem_content = (
            "황금 나침반을 지하 탑에서 함께 발견했다"
            if turn == 1
            else f"평범한 일상 대화 기록 #{turn}"
        )
        mem_impact = "trust+10, familiarity+8" if turn == 1 else "trust+1"
        mem = dse.add_memory(state, "shared_experience", mem_content, mem_impact, turn_number=turn)
        if turn == 1:
            first_mem_id = mem.id
        dse.bound_live_state(state)
        dse.increment_turn(state)
        tr = TurnResult(
            session_id=session.id,
            user_message_id=u_msg.id,
            assistant_message_id=a_msg.id,
            turn_number=turn,
            summary=f"턴 {turn} 요약",
            outcome="dialogue",
            analysis_status="applied",
            dynamic_state_mode="ai",
        )
        repos.apply_post_turn_result(turn_result=tr, next_scene_state=None, dynamic_state_updates=[state])

    ds_row = repos.dynamic_states.get_by_character_session("ai_mira", session.id)
    assert ds_row is not None
    live_state = dse.decompress_state(ds_row.state_blob, expected_character_id="ai_mira", expected_session_id=session.id)
    # 라이브 blob은 32개 상한 유지 (1턴 기억은 라이브 윈도우에서 밀려남)
    assert len(live_state.memories) == 32
    assert all(m.id != first_mem_id for m in live_state.memories)

    # memories 테이블에는 40개 전부 아카이브 보존 + 원본 mem.id 유지!
    archived_rows = repos.dynamic_states.get_memories_for_dynamic_state(ds_row.id)
    assert len(archived_rows) == 40
    assert any(r.id == first_mem_id for r in archived_rows)

    # PromptService가 "황금 나침반" 입력 시 memories 테이블에서 1턴 아카이브 기억을 연관 검색해 주입!
    assembled = PromptService(repos).build_prompt(
        chat_profile_id="cp_1",
        user_persona_id="up_1",
        history_messages=[],
        current_input="그때 찾은 황금 나침반은 지금 어디에 있어?",
        context_budget=16000,
        session_id=session.id,
    )
    assert "황금 나침반을 지하 탑에서 함께 발견했다" in assembled.messages[0].content


# ============================================================
# FD-11: 64메시지+ 롤링 요약(SceneState.rolling_digest) & 직전 TurnResult 연속성 블록
# ============================================================


def test_fd11_rolling_digest_beyond_64_messages_and_prior_turn_continuity() -> None:
    """FD-11: 64메시지 초과 시 SceneState.rolling_digest 유지 + 직전 TurnResult commitments/npc_actions 프롬프트 주입."""
    repos = _repos()
    _seed_multichar_runtime(repos)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("장기 68메시지 세션", "cp_1", "up_1")

    # 34턴 (68개 메시지 > 64) 생성
    for turn in range(1, 35):
        u_msg = chat.save_user_message(session.id, f"{turn}턴 사용자 발화")
        a_msg = chat.save_assistant_message(session.id, f"{turn}턴 미라 응답")
        tr = TurnResult(
            session_id=session.id,
            user_message_id=u_msg.id,
            assistant_message_id=a_msg.id,
            turn_number=turn,
            summary=f"제{turn}장: 서고의 고대 문서를 조사했다.",
            outcome="dialogue",
            player_commitments=["북쪽 탑 문을 열었다"] if turn == 34 else [],
            npc_actions=["미라가 등불을 높이 들었다"] if turn == 34 else [],
            analysis_status="applied" if turn == 34 else "no_change",
            dynamic_state_mode="ai" if turn == 34 else "unchanged",
        )
        repos.apply_post_turn_result(turn_result=tr, next_scene_state=None, dynamic_state_updates=[])

    digest = chat.refresh_rolling_digest(session.id)
    assert digest
    assert len(digest) <= 1200
    assert "제1장" in digest or "제2장" in digest

    scene_row = repos.scene_states.get_by_session_id(session.id)
    assert scene_row is not None
    scene = decode_scene_state(scene_row.state_blob, expected_session_id=session.id)
    assert scene.rolling_digest == digest

    assembled = PromptService(repos).build_prompt(
        chat_profile_id="cp_1",
        user_persona_id="up_1",
        history_messages=[],
        current_input="다음으로 무엇을 볼까?",
        context_budget=16000,
        session_id=session.id,
    )
    sys_content = assembled.messages[0].content
    assert digest in sys_content
    assert "북쪽 탑 문을 열었다" in sys_content
    assert "미라가 등불을 높이 들었다" in sys_content


# ============================================================
# FD-12: capability_mapper null 안전성, Gemini json_mode, usage-only 청크, 런타임 파라미터 적용, chat_history disabled
# ============================================================


@pytest.mark.asyncio
async def test_fd12_capability_mapper_provider_usage_chunks_and_runtime_enforcement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FD-12: capability_mapper null 안전화, Gemini json_mode, OpenRouter/LM Studio usage-only 청크, 런타임 파라미터 강제."""
    # 1. capability_mapper null-safety & Gemini 2.5 supports_json_mode
    gem_null = map_gemini_model({
        "name": "models/gemini-2.5-flash",
        "supported_response_mime_types": None,
        "supported_generation_methods": ["generateContent"],
    })
    assert gem_null.supports_json_mode is True

    gem_all_null = map_gemini_model({
        "name": "models/gemini-pro",
        "supported_response_mime_types": None,
        "supported_generation_methods": None,
    })
    assert gem_all_null.supports_json_mode is False

    or_null = map_openrouter_model({
        "id": "vendor/null-model",
        "supported_parameters": None,
        "top_provider": None,
    })
    assert or_null.supported_parameters == set()
    assert or_null.supports_json_mode is False

    # 2. OpenRouter & LM Studio 마지막 usage-only SSE 청크 수용 확인
    sse_lines = [
        'data: {"choices": [{"delta": {"content": "안녕"}, "finish_reason": null}]}',
        'data: {"choices": [{"delta": {"content": "!"}, "finish_reason": "stop"}]}',
        'data: {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20}}',
        "data: [DONE]",
    ]

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        async def aiter_lines(self):
            for line in sse_lines:
                yield line

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    class _FakeAsyncClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def stream(self, *_args: Any, **_kwargs: Any):
            return _FakeResp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    req = ChatCompletionRequest(
        provider_profile_id="prov_1",
        model_id="m",
        settings=ModelGenerationSettings(temperature=0.5),
        messages=[ChatCompletionMessage(role="user", content="hi")],
    )
    or_chunks = [
        c async for c in OpenRouterProvider().stream_chat(
            ProviderProfileData(id="p", name="OR", provider_kind="openrouter", base_url="https://openrouter.ai/api/v1"),
            req,
            "sk-test",
        )
    ]
    assert any(c.usage == {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20} for c in or_chunks)

    lm_chunks = [
        c async for c in LMStudioProvider().stream_chat(
            ProviderProfileData(id="p2", name="LM", provider_kind="lm_studio", base_url="http://127.0.0.1:1234/v1"),
            req,
            None,
        )
    ]
    assert any(c.usage == {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20} for c in lm_chunks)

    # 3. ChatService 런타임 supported_parameters 필터링 + max_output_tokens 클램핑 + streaming_enabled 반영
    repos = _repos()
    _seed_multichar_runtime(repos)
    captured_reqs: list[ChatCompletionRequest] = []

    class _InspectReqAdapter:
        async def stream_chat(self, _p: object, request: ChatCompletionRequest, _k: object):
            captured_reqs.append(request)
            yield ChatStreamChunk(delta="응답", finish_reason="stop")
            yield ChatStreamChunk(delta="", finish_reason=None, usage={"total_tokens": 33})

    UserPreferences.reset()
    UserPreferences.instance().streaming_enabled = False
    try:
        chat = ChatService(repos, _Registry(_InspectReqAdapter()), MagicMock(), PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
        session = chat.create_session("런타임 파라미터 강제", "cp_1", "up_1")
        captured_usage: list[dict[str, object] | None] = []
        await chat.start_user_turn(
            session.id, "테스트",
            lambda _d: None,
            lambda _t, usage, *_r: captured_usage.append(usage),
            lambda _e: None,
        )
    finally:
        UserPreferences.reset()

    assert len(captured_reqs) == 1
    sent_req = captured_reqs[0]
    assert sent_req.settings.temperature == 0.7
    assert sent_req.settings.top_k is None  # 미지원 파라미터 제거됨
    assert sent_req.settings.seed is None   # 미지원 파라미터 제거됨
    assert sent_req.settings.max_output_tokens == 512  # capability.max_output_tokens로 클램핑됨
    assert sent_req.stream is False  # UserPreferences.streaming_enabled 반영
    assert captured_usage == [{"total_tokens": 33}]  # trailing usage-only 청크 손실 없음

    # 4. GeminiProvider chunk.text ValueError 안전 가드 및 _model_to_dict mime_types 전달 검증
    from chitchat.providers.gemini_provider import GeminiProvider, _model_to_dict

    class _FakeGeminiModel:
        name = "models/gemini-2.5-pro"
        display_name = "Gemini 2.5 Pro"
        description = "test"
        input_token_limit = 1048576
        output_token_limit = 65536
        supported_generation_methods = ["generateContent"]
        supported_response_mime_types = ["text/plain", "application/json"]

    raw_gem = _model_to_dict(_FakeGeminiModel())
    assert raw_gem["supported_response_mime_types"] == ["text/plain", "application/json"]
    assert map_gemini_model(raw_gem).supports_json_mode is True

    class _BlockedChunk:
        candidates = []
        usage_metadata = None

        @property
        def text(self) -> str:
            raise ValueError("safety filter blocked")

    class _TextChunk:
        text = "안전한 텍스트"
        candidates = []
        usage_metadata = None

    class _FakeGeminiClient:
        class models:  # noqa: N801
            @staticmethod
            def generate_content_stream(**_kw: Any):
                return iter([_BlockedChunk(), _TextChunk()])

    gem_prov = GeminiProvider()
    monkeypatch.setattr(gem_prov, "_create_client", lambda _key: _FakeGeminiClient())
    gem_chunks = [
        c async for c in gem_prov.stream_chat(
            ProviderProfileData(id="pg", name="Gem", provider_kind="gemini"),
            req,
            "gem-key",
        )
    ]
    assert [c.delta for c in gem_chunks] == ["", "안전한 텍스트"]

    # 5. LOW: chat_history 비활성 시 truncated_count == 0
    disabled_hist = assemble_prompt(
        prompt_order=[("system_base", True), ("chat_history", False), ("current_input", True)],
        system_base="SYS",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[],
        lorebook_blocks=[],
        history_messages=[("user", "old1"), ("assistant", "old2")],
        current_input="now",
        context_budget=4096,
    )
    assert disabled_hist.history_count == 0
    assert disabled_hist.truncated_count == 0
