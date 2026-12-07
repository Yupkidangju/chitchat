"""Round 2 Batch B 회귀 테스트: R2-H04, R2-H05, R2-H06, R2-M01, R2-M02, R2-M03, R2-M06."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.app import create_app
from chitchat.api.dependencies import get_profile_service, get_repos
from chitchat.db.models import (
    AIPersonaRow,
    Base,
    ChatProfileRow,
    ModelCacheRow,
    ModelProfileRow,
    ProviderProfileRow,
    UserPersonaRow,
    WorldbookRow,
    WorldEntryRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.prompt_assembler import assemble_prompt
from chitchat.domain.prompt_blocks import PromptBlock
from chitchat.domain.provider_contracts import (
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatStreamChunk,
    ModelGenerationSettings,
    ProviderProfileData,
)
from chitchat.domain.scene import SceneState, TurnResult
from chitchat.providers.base import ProviderApiError
from chitchat.providers.lmstudio_provider import LMStudioProvider
from chitchat.providers.openrouter_provider import OpenRouterProvider
from chitchat.services.chat_service import ChatService, _is_context_overflow_error
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.post_turn_analyzer import (
    PostTurnAnalyzer,
    validate_player_commitments,
    validate_scene_mutation_evidence,
)
from chitchat.services.profile_service import ProfileService
from chitchat.services.prompt_service import PromptService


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


def _seed(repos: RepositoryRegistry, *, supported_params: list[str] | None = None, max_out: int = 2048) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="MockProv", provider_kind="openrouter",
        base_url="https://openrouter.ai/api/v1", enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="mock-model",
        display_name="Mock Model", context_window_tokens=16384, max_output_tokens=max_out,
        supported_parameters_json=json.dumps(
            supported_params if supported_params is not None else ["temperature", "max_output_tokens"]
        ),
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=1,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Default Model", provider_profile_id="prov_1",
        model_id="mock-model", settings_json='{"max_output_tokens": 512}',
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="모험가", description="탐험가", enabled=1,
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="세라", role_name="사서", personality="차분함", speaking_style="존댓말",
        source_persona_json=json.dumps({
            "emotional_dynamics": {"default_baseline": "절제된 평온"},
        }, ensure_ascii=False),
        enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="Profile A", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json="[]", worldbook_ids_json="[]",
        prompt_order_json="[]", system_base="system",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


# ============================================================
# R2-H04: claim_bridged 환각 차단 및 character_enter/leave 이름 발화 근거 필수화
# ============================================================


def test_r2_h04_evidence_blocks_hallucinated_claim_bridge_and_missing_character_name() -> None:
    """R2-H04: target과 무관한 claim_bridged 우회 및 대사에 이름 없는 character_enter/leave 차단."""
    # 1. 대사는 "촛불이 깜빡인다"인데 canonical_target은 환각 "왕국이 멸망했다", normalized_claim만 span과 연결된 경우 -> 거부되어야 함
    hallucinated_fact = {
        "expected_revision": 1,
        "facts_added": ["왕국이 완전히 멸망했다"],
        "evidence": [{
            "operation": "fact_add",
            "canonical_target": "왕국이 완전히 멸망했다",
            "normalized_claim": "촛불이 깜빡이며 불길함",
            "source_message": "assistant",
            "source_span": "촛불이 깜빡인다",
        }],
    }
    with pytest.raises(ValueError, match="앵커|연결"):
        validate_scene_mutation_evidence(
            "안으로 들어간다.",
            "방 안에서 촛불이 깜빡인다.",
            hallucinated_fact,
            current_scene=SceneState(session_id="cs_1"),
        )

    # 2. character_enter: 대사에 "세라" 이름이 전혀 없는데 normalized_claim만 "세라"로 채운 경우 -> 거부되어야 함
    hallucinated_enter = {
        "expected_revision": 1,
        "characters_entered": ["ai_1"],
        "evidence": [{
            "operation": "character_enter",
            "canonical_target": "ai_1",
            "normalized_claim": "세라",
            "source_message": "assistant",
            "source_span": "복도가 조용하다",
        }],
    }
    with pytest.raises(ValueError, match="캐릭터|이름|근거"):
        validate_scene_mutation_evidence(
            "주위를 둘러본다.",
            "어두운 복도가 조용하다.",
            hallucinated_enter,
            character_names={"ai_1": "세라"},
            current_scene=SceneState(session_id="cs_1"),
        )


# ============================================================
# R2-H05 & R2-M06: Post-History 구조화 user prefix, 단일 선행 assistant 제거, Stage 1 초과 로깅, prompt_order 정규화
# ============================================================


def test_r2_h05_and_m06_post_history_user_prefix_single_assistant_drop_and_prompt_order_norm(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """R2-H05/M06: Post-History 중간 system 슬롯 금지(user prefix 결합), 단일 선행 assistant 제거, Stage 1 초과 경고, prompt_order 정규화."""
    # 1. Post-History 블록(lorebook)을 chat_history 뒤에 배치 -> 중간 role="system" 없이 마지막 user 메시지에 구조화 프리픽스 결합
    assembled = assemble_prompt(
        prompt_order=[
            ("system_base", True),
            ("chat_history", True),
            ("lorebook", True),
            ("current_input", True),
        ],
        system_base="SYS_BASE",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[],
        lorebook_blocks=[PromptBlock.create("lorebook", "[로어] 후행 로어 내용", source_id="le_1")],
        history_messages=[
            ("user", "첫 질문"),
            ("assistant", "첫 답변"),
        ],
        current_input="현재 사용자 입력",
        context_budget=4096,
    )
    roles = [m.role for m in assembled.messages]
    # 선두 system 1개만 존재, 중간 system 슬롯 절대 없음
    assert roles.count("system") == 1
    assert roles == ["system", "user", "assistant", "user"]
    final_user_text = assembled.messages[-1].content
    assert "[장면 참고 맥락]" in final_user_text
    assert "[로어] 후행 로어 내용" in final_user_text
    assert "[현재 입력]" in final_user_text
    assert final_user_text.index("후행 로어 내용") < final_user_text.index("현재 사용자 입력")

    # 2. R2-M06: 단일 선행 assistant 메시지도 Provider messages에서 제거되어 user 우선 교대 보장 (+ 절단 후 단일 고아 assistant 완전 제거)
    single_asst = assemble_prompt(
        prompt_order=[("system_base", True), ("chat_history", True), ("current_input", True)],
        system_base="SYS",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[],
        lorebook_blocks=[],
        history_messages=[("assistant", "고아 어시스턴트 인사")],
        current_input="안녕",
        context_budget=4096,
    )
    assert [m.role for m in single_asst.messages] == ["system", "user"]

    trunc_single_asst = assemble_prompt(
        prompt_order=[("system_base", True), ("chat_history", True), ("current_input", True)],
        system_base="SYS",
        user_persona_text=None,
        ai_persona_text=None,
        worldbook_blocks=[],
        lorebook_blocks=[],
        history_messages=[("user", "가" * 300), ("assistant", "절단 후 고아")],
        current_input="안녕",
        context_budget=240,
        max_output_tokens=60,
    )
    assert trunc_single_asst.history_count == 0
    assert [m.role for m in trunc_single_asst.messages] == ["system", "user"]

    # 3. R2-M06: Stage 1 dynamic_state 예산 초과 시 warning 로그 관측
    with caplog.at_level("WARNING", logger="chitchat.domain.prompt_assembler"):
        assemble_prompt(
            prompt_order=[("system_base", True), ("current_input", True)],
            system_base="SYS",
            user_persona_text=None,
            ai_persona_text=None,
            worldbook_blocks=[],
            lorebook_blocks=[],
            history_messages=[],
            current_input="hi",
            context_budget=120,
            max_output_tokens=40,
            dynamic_state_blocks=[
                PromptBlock.create("ai_persona", "매우 긴 동적 상태 " + "가" * 300, source_id="ai_big", source_category="dynamic_state"),
            ],
        )
    assert any("dynamic_state" in rec.message for rec in caplog.records)

    # 4. R2-M06: update_chat_profile_prompt_order()가 잘못된/중복 prompt_order를 정규화/검증
    repos = _repos()
    _seed(repos)
    svc = ProfileService(repos)
    with pytest.raises(ValueError):
        svc.update_chat_profile_prompt_order("cp_1", '[{"kind":"system_base","enabled":false}]')


# ============================================================
# R2-H06: OpenRouter/LM Studio HTTP 400 -> ProviderApiError(status_code=400),
#         비-오버플로 400 재시도 차단, 빈 히스토리 시 worldbook/lorebook 50% 축소 재시도
# ============================================================


@pytest.mark.asyncio
async def test_r2_h06_provider_400_api_error_selective_retry_and_empty_history_worldbook_shrink(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R2-H06: OpenRouter/LM Studio 400 시 ProviderApiError(status_code=400), 비-오버플로 400 미재시도, 빈 히스토리 월드북 50% 축소."""
    # 1. OpenRouterProvider & LMStudioProvider HTTP 400 -> ProviderApiError(status_code=400) with summarized body
    class _Fake400Resp:
        status_code = 400

        async def aread(self) -> bytes:
            return b'{"error": {"message": "This model maximum context length is 8192 tokens"}}'

        @property
        def text(self) -> str:
            return '{"error": {"message": "This model maximum context length is 8192 tokens"}}'

        def raise_for_status(self) -> None:
            req = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
            raise httpx.HTTPStatusError("400 Bad Request", request=req, response=self)  # type: ignore[arg-type]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    class _FakeClient:
        def __init__(self, **_kw: Any) -> None:
            pass

        def stream(self, *_a: Any, **_kw: Any):
            return _Fake400Resp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    req = ChatCompletionRequest(
        provider_profile_id="prov_1", model_id="m",
        settings=ModelGenerationSettings(temperature=0.5),
        messages=[ChatCompletionMessage(role="user", content="hi")],
    )

    with pytest.raises(ProviderApiError) as or_exc:
        async for _ in OpenRouterProvider().stream_chat(
            ProviderProfileData(id="p", name="OR", provider_kind="openrouter", base_url="https://openrouter.ai/api/v1"),
            req, "sk-test",
        ):
            pass
    assert or_exc.value.status_code == 400
    assert _is_context_overflow_error(or_exc.value) is True

    with pytest.raises(ProviderApiError) as lm_exc:
        async for _ in LMStudioProvider().stream_chat(
            ProviderProfileData(id="p2", name="LM", provider_kind="lm_studio", base_url="http://127.0.0.1:1234/v1"),
            req, None,
        ):
            pass
    assert lm_exc.value.status_code == 400
    assert _is_context_overflow_error(lm_exc.value) is True

    # 2. 비-오버플로 400 ("model not loaded")은 컨텍스트 초과로 오판하지 않아야 함
    non_overflow = ProviderApiError("LM Studio 요청 실패: HTTP 400 (model not loaded)", provider_kind="lm_studio", status_code=400)
    assert _is_context_overflow_error(non_overflow) is False

    # 3. 빈 히스토리 세션에서 오버플로 400 발생 시 worldbook/lorebook 예산이 50% 축소되어 1회 재시도 성공
    repos = _repos()
    _seed(repos)
    repos.worldbooks.upsert(WorldbookRow(id="wb_1", name="BigWB", description=""))
    for i in range(6):
        repos.world_entries.upsert(WorldEntryRow(
            id=f"we_{i}", worldbook_id="wb_1", title=f"설정 {i}", category="lore",
            content="가" * 500, priority=100 - i, enabled=1,
        ))
    cp = repos.chat_profiles.get_by_id("cp_1")
    assert cp is not None
    cp.worldbook_ids_json = '["wb_1"]'
    repos.chat_profiles.upsert(cp)

    seen_sys_lens: list[int] = []

    class _ShrinkVerifyAdapter:
        async def stream_chat(self, _p: object, request: ChatCompletionRequest, _k: object):
            seen_sys_lens.append(len(request.messages[0].content))
            if len(seen_sys_lens) == 1:
                raise ProviderApiError("HTTP 400: maximum context length exceeded", provider_kind="openrouter", status_code=400)
            yield ChatStreamChunk(delta="축소 후 성공", finish_reason="stop")

    chat = ChatService(repos, _Registry(_ShrinkVerifyAdapter()), MagicMock(), PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
    session = chat.create_session("빈 히스토리 축소", "cp_1", "up_1")
    finished: list[str] = []
    await chat.start_user_turn(session.id, "시작하자", lambda _d: None, lambda t, *_r: finished.append(t), lambda _e: None)
    assert finished == ["축소 후 성공"]
    assert len(seen_sys_lens) == 2
    assert seen_sys_lens[1] < seen_sys_lens[0]


# ============================================================
# R2-M01 & R2-M02: 균형 슬라이딩 rolling_digest (초기 앵커 + 최신 유실 중반) & 경량 turn_results 조회
# ============================================================


def test_r2_m01_and_m02_balanced_sliding_rolling_digest_and_deferred_turn_result_queries() -> None:
    """R2-M01/M02: 80턴 장기 세션에서 rolling_digest가 초기 앵커(T1)와 최신 유실 구간(T45~T48)을 모두 포함하며 deferred 조회 제공."""
    repos = _repos()
    _seed(repos)
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), DynamicStateEngine())  # type: ignore[arg-type]
    session = chat.create_session("80턴 슬라이딩 요약", "cp_1", "up_1")

    # 80턴 (160메시지 -> 최근 32턴 밖 48턴이 overflow 구간, 총 요약 길이 >> 1200자)
    for t in range(1, 81):
        u = chat.save_user_message(session.id, f"U{t}")
        a = chat.save_assistant_message(session.id, f"A{t}")
        repos.apply_post_turn_result(
            turn_result=TurnResult(
                session_id=session.id, user_message_id=u.id, assistant_message_id=a.id,
                turn_number=t,
                summary=f"사건기록_{t:02d}: 고대 성채의 제{t}구역을 탐사하고 단서를 수집했다.",
                outcome="dialogue",
                analysis_status="no_change",
                dynamic_state_mode="unchanged",
            ),
            next_scene_state=None,
            dynamic_state_updates=[],
        )

    digest = chat.refresh_rolling_digest(session.id)
    assert len(digest) <= 1200
    assert "T1:" in digest          # 초기 앵커 보존
    assert "T48:" in digest         # 최신 유실 중반 구간 보존 (T1~T25에서 고착되지 않음!)

    # R2-M02: 경량 조회 메서드 존재 및 최신 1건 반환 검증
    latest = repos.turn_results.get_latest_by_session_id(session.id)
    assert latest is not None
    assert '"turn_number":80' in latest.result_json.replace(" ", "")
    summaries = repos.turn_results.get_summaries_by_session_id(session.id)
    assert len(summaries) == 80


# ============================================================
# R2-M03: PostTurnAnalyzer capability 필터, active_defense_strategy 보존,
#         no_change 감정 baseline 회귀, player_commitments 부분 격리, 앞면/가면 오탐 제거
# ============================================================


@pytest.mark.asyncio
async def test_r2_m03_post_turn_analyzer_capability_defense_preservation_baseline_regression_and_commitments() -> None:
    """R2-M03: 앞면/가면 오탐 제거, player_commitments 부분 격리, capability 필터, active_defense_strategy 템플릿/보존, no_change 회귀."""
    # 1. "앞면" / "가면" 한국어 정상 선언 절 허용
    assert validate_player_commitments("앞면 표지를 넘긴다.", ["앞면 표지를 넘긴다"]) == ["앞면 표지를 넘긴다"]
    assert validate_player_commitments("가면 무도회에 입장한다.", ["가면 무도회에 입장한다"]) == ["가면 무도회에 입장한다"]

    # 2. capability가 temperature 미지원 + max_output_tokens=512인 모델에서 PostTurnAnalyzer 요청 확인
    repos = _repos()
    _seed(repos, supported_params=["max_output_tokens"], max_out=512)
    dse = DynamicStateEngine()
    chat = ChatService(repos, _Registry(MagicMock()), MagicMock(), PromptService(repos), dse)  # type: ignore[arg-type]
    session = chat.create_session("분석기 보강", "cp_1", "up_1")

    # 세라에게 활성 방어전략 + 격앙 감정 설정
    ds_row = repos.dynamic_states.get_by_character_session("ai_1", session.id)
    assert ds_row is not None
    st = dse.decompress_state(ds_row.state_blob, expected_character_id="ai_1", expected_session_id=session.id)
    st.active_defense_strategy = "침묵으로 거리 두기"
    st.current_emotional_state = "격앙됨"
    ds_row.state_blob = dse.compress_state(st)
    repos.dynamic_states.upsert(ds_row)

    captured_requests: list[ChatCompletionRequest] = []

    class _NoChangeAndBadCommitmentAdapter:
        async def stream_chat(self, _p: object, request: ChatCompletionRequest, _k: object):
            captured_requests.append(request)
            payload = {
                "summary": "조용한 대치",
                "outcome": "dialogue",
                # 1건 유효 + 1건 무효(질문문) -> 유효 1건만 남기고 턴 전체 실패하지 않아야 함!
                "player_commitments": ["가면 쓰고 입장한다", "문을 열까"],
                "npc_actions": [],
                "established_facts": [],
                "unresolved_hooks": [],
                "scene_patch": None,
                "character_updates": [],  # no_change 성격이지만 격앙됨 -> baseline("절제된 평온")으로 회귀해야 함!
            }
            yield ChatStreamChunk(delta=json.dumps(payload, ensure_ascii=False), finish_reason="stop")

    pta = PostTurnAnalyzer(repos, _Registry(_NoChangeAndBadCommitmentAdapter()), MagicMock(), dse)
    u = chat.save_user_message(session.id, "가면 쓰고 입장한다. 문을 열까?")
    a = chat.save_assistant_message(session.id, "세라가 숨을 고른다.")

    tr, _ns, updates = await pta.analyze_turn(session.id, u.id, a.id, u.content, a.content, 1)
    assert len(captured_requests) == 1
    req = captured_requests[0]
    # capability 필터링 검증: temperature 제거(None), max_output_tokens <= 512
    assert req.settings.temperature is None
    assert req.settings.max_output_tokens == 512
    # 프롬프트 템플릿에 "active_defense_strategy": "" 기본값이 없어야 함
    assert '"active_defense_strategy": ""' not in req.messages[0].content

    # player_commitments 부분 격리: 유효 항목만 보존, 턴은 failed가 아님
    assert tr.analysis_status == "applied"
    assert tr.player_commitments == ["가면 쓰고 입장한다"]

    # no_change(character_updates=[])에서도 격앙 감정 -> default_baseline("절제된 평온") 방향 회귀 + 방어전략 유지
    assert len(updates) == 1
    assert "절제된 평온" in updates[0].current_emotional_state
    assert updates[0].active_defense_strategy == "침묵으로 거리 두기"


# ============================================================
# R2-M06: 부재 부모 북 엔트리 생성 HTTP 404 + 비도메인 ValueError 원문 비노출
# ============================================================


def test_r2_m06_missing_parent_book_returns_404_and_non_domain_value_error_sanitized() -> None:
    """R2-M06: 없는 Lorebook/Worldbook에 엔트리 생성 시 404 반환, JSONDecodeError 등 비도메인 ValueError 내부 메시지 비노출."""
    repos = _repos()
    app = create_app()
    svc = ProfileService(repos)
    app.dependency_overrides[get_repos] = lambda: repos
    app.dependency_overrides[get_profile_service] = lambda: svc
    client = TestClient(app, raise_server_exceptions=False)

    r_lore = client.post("/api/lorebooks/lb_missing/entries", json={
        "title": "제목", "activation_keys": ["키"], "content": "본문", "priority": 100, "enabled": True,
    })
    assert r_lore.status_code == 404

    r_world = client.post("/api/worldbooks/wb_missing/entries", json={
        "title": "제목", "category": "lore", "content": "본문", "priority": 100, "enabled": True,
    })
    assert r_world.status_code == 404

    # 비도메인 ValueError(JSONDecodeError) 원문이 응답 본문에 노출되지 않아야 함
    class _ParserFailSvc:
        def get_all_lorebooks(self) -> list[Any]:
            json.loads("{secret_internal_token")
            return []

    app.dependency_overrides[get_profile_service] = lambda: _ParserFailSvc()
    r_err = client.get("/api/lorebooks")
    assert r_err.status_code == 422
    assert "Expecting" not in r_err.text
    assert "secret_internal_token" not in r_err.text
