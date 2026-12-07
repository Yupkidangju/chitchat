"""Phase 0 회귀 테스트: CRIT-01(FD-01), CRIT-03(FD-02), CRIT-04/CRIT-05(FD-03)."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from chitchat.api.dependencies import get_profile_service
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
    WorldbookRow,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.domain.profiles import LoreEntryData
from chitchat.domain.provider_contracts import ChatStreamChunk
from chitchat.domain.scene import TurnResult
from chitchat.domain.vibe_fill import (
    WORLD_CATEGORIES,
    parse_lore_response,
    parse_world_response,
)
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.profile_service import ProfileService
from chitchat.services.prompt_service import PromptService
from chitchat.services.vibe_fill_service import VibeFillService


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
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    repos.providers.upsert(ProviderProfileRow(
        id="prov_1", name="MockProvider", provider_kind="gemini",
        enabled=1, timeout_seconds=10,
    ))
    repos.model_cache.upsert(ModelCacheRow(
        id="mc_1", provider_profile_id="prov_1", model_id="mock-model",
        display_name="Mock Model", context_window_tokens=8192, max_output_tokens=2048,
        supported_parameters_json=json.dumps(["max_output_tokens"]),
        supports_streaming=1, supports_system_prompt=1, supports_json_mode=0,
        raw_json="{}", fetched_at=now,
    ))
    repos.model_profiles.upsert(ModelProfileRow(
        id="mp_1", name="Default Model", provider_profile_id="prov_1",
        model_id="mock-model", settings_json='{"max_output_tokens": 1024}',
    ))
    repos.user_personas.upsert(UserPersonaRow(
        id="up_1", name="플레이어", description="고서관을 찾은 여행자",
    ))
    repos.ai_personas.upsert(AIPersonaRow(
        id="ai_1", name="미라", role_name="고서관 관리자",
        personality="차분하고 신중함", speaking_style="정중한 존댓말",
        source_persona_json="{}", enabled=1,
    ))
    repos.chat_profiles.upsert(ChatProfileRow(
        id="cp_1", name="RP Profile", model_profile_id="mp_1",
        ai_persona_ids_json='["ai_1"]',
        lorebook_ids_json=json.dumps(lorebook_ids or []),
        worldbook_ids_json="[]",
        prompt_order_json="[]",
        system_base="당신은 동적 세계관 RP 진행자입니다.",
    ))


class _Registry:
    def __init__(self, adapter: object) -> None:
        self.adapter = adapter

    def get(self, _kind: str) -> object:
        return self.adapter


# ============================================================
# CRIT-01 (FD-01): save_assistant_message 변수 섀도잉 E2E
# ============================================================


class _MultiTurnMockAdapter:
    def __init__(self, responses: list[list[str]]) -> None:
        self._responses = list(responses)
        self.captured_requests: list[list[tuple[str, str]]] = []

    async def stream_chat(self, _profile: object, request: Any, _api_key: object):
        self.captured_requests.append([(m.role, m.content) for m in request.messages])
        chunks = self._responses.pop(0)
        for idx, delta in enumerate(chunks):
            finish = "stop" if idx == len(chunks) - 1 else None
            yield ChatStreamChunk(delta=delta, finish_reason=finish)


class _SpyPostTurnAnalyzer:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def analyze_turn(
        self,
        *,
        session_id: str,
        user_msg_id: str,
        assistant_msg_id: str,
        user_text: str,
        assistant_text: str,
        turn_number: int,
    ) -> tuple[TurnResult, None, list[Any]]:
        self.calls.append({
            "session_id": session_id,
            "user_msg_id": user_msg_id,
            "assistant_msg_id": assistant_msg_id,
            "user_text": user_text,
            "assistant_text": assistant_text,
            "turn_number": turn_number,
        })
        result = TurnResult(
            session_id=session_id,
            user_message_id=user_msg_id,
            assistant_message_id=assistant_msg_id,
            turn_number=turn_number,
            summary="대화 진행",
            outcome="no_state_change",
            analysis_status="no_change",
            dynamic_state_mode="unchanged",
        )
        return result, None, []


@pytest.mark.asyncio
async def test_crit01_multiturn_nonempty_stream_preserves_assistant_text_and_feeds_turn2_and_pta() -> None:
    """CRIT-01: 비어 있지 않은 Mock 스트림 + prompt_snapshot != None 다중 턴 E2E 검증."""
    repos = _repos()
    _seed_runtime(repos)

    turn1_user = "안녕, 미라! 오늘 고서관 문 열렸어?"
    turn1_assistant = "어서 오세요. 고서관 문은 방금 열었습니다."
    turn2_user = "열쇠는 어디에 보관하고 있나요?"
    turn2_assistant = "열쇠는 제 책상 첫 번째 서랍 안에 있습니다."

    adapter = _MultiTurnMockAdapter([
        ["어서 오세요. ", "고서관 문은 방금 열었습니다."],
        ["열쇠는 제 책상 ", "첫 번째 서랍 안에 있습니다."],
    ])
    spy_pta = _SpyPostTurnAnalyzer()
    chat_svc = ChatService(
        repos, _Registry(adapter), MagicMock(), PromptService(repos),  # type: ignore[arg-type]
        DynamicStateEngine(), post_turn_analyzer=spy_pta,
    )
    session = chat_svc.create_session("다중 턴 RP", "cp_1", "up_1")

    finished: list[tuple[str, str]] = []
    errors: list[str] = []

    await chat_svc.start_user_turn(
        session.id,
        turn1_user,
        lambda _delta: None,
        lambda full_text, _usage, msg_id, _status, _rev: finished.append((msg_id, full_text)),
        errors.append,
    )
    assert errors == []
    assert len(finished) == 1

    # Turn 1 DB 검증: assistant 원문이 사용자 입력으로 덮어쓰이지 않아야 한다
    turn1_msg = repos.chat_messages.get_by_id(finished[0][0])
    assert turn1_msg is not None
    assert turn1_msg.role == "assistant"
    assert turn1_msg.content == turn1_assistant
    assert turn1_msg.prompt_snapshot_json is not None
    snapshot = json.loads(turn1_msg.prompt_snapshot_json)
    assert snapshot["provider_messages"][-1] == {"role": "user", "content": turn1_user}

    # Turn 1 PostTurnAnalyzer가 실제 어시스턴트 응답 원문을 받았는지 검증
    assert len(spy_pta.calls) == 1
    assert spy_pta.calls[0]["user_text"] == turn1_user
    assert spy_pta.calls[0]["assistant_text"] == turn1_assistant

    # Turn 2 실행
    await chat_svc.start_user_turn(
        session.id,
        turn2_user,
        lambda _delta: None,
        lambda full_text, _usage, msg_id, _status, _rev: finished.append((msg_id, full_text)),
        errors.append,
    )
    assert errors == []
    assert len(finished) == 2

    # Turn 2 PromptService 히스토리에 Turn 1의 실제 assistant 응답이 주입되었는지 검증
    turn2_sent_messages = adapter.captured_requests[1]
    assert ("user", turn1_user) in turn2_sent_messages
    assert ("assistant", turn1_assistant) in turn2_sent_messages
    assert turn2_sent_messages[-1] == ("user", turn2_user)

    # Turn 2 DB 및 PostTurnAnalyzer 검증
    turn2_msg = repos.chat_messages.get_by_id(finished[1][0])
    assert turn2_msg is not None
    assert turn2_msg.content == turn2_assistant
    assert len(spy_pta.calls) == 2
    assert spy_pta.calls[1]["assistant_text"] == turn2_assistant


# ============================================================
# CRIT-03 (FD-02): WebSocket 취소/에러 시 producer_task 정리
# ============================================================


class _ControllableStreamAdapter:
    def __init__(self) -> None:
        self.first_chunk_sent = asyncio.Event()
        self.release_second_chunk = asyncio.Event()
        self.was_cancelled = False
        self.completed_normally = False

    async def stream_chat(self, _profile: object, _request: Any, _api_key: object):
        try:
            yield ChatStreamChunk(delta="첫 번째 청크 ", finish_reason=None)
            self.first_chunk_sent.set()
            await self.release_second_chunk.wait()
            yield ChatStreamChunk(delta="완료되면 안 되는 청크", finish_reason="stop")
            self.completed_normally = True
        except asyncio.CancelledError:
            self.was_cancelled = True
            raise


class _FakeWebSocket:
    def __init__(self, *, fail_on_chunk: bool = False) -> None:
        self.sent: list[dict[str, Any]] = []
        self.fail_on_chunk = fail_on_chunk

    async def send_json(self, payload: dict[str, Any]) -> None:
        if self.fail_on_chunk and payload.get("type") == "chunk":
            raise RuntimeError("socket closed")
        self.sent.append(payload)


@pytest.mark.asyncio
async def test_crit03_ws_cancel_stops_producer_task_without_db_mutation() -> None:
    """CRIT-03: _stream_ai_response 취소 시 producer_task가 즉시 취소/대기되고 DB 변이가 없어야 한다."""
    repos = _repos()
    _seed_runtime(repos)
    adapter = _ControllableStreamAdapter()
    spy_pta = _SpyPostTurnAnalyzer()
    chat_svc = ChatService(
        repos, _Registry(adapter), MagicMock(), PromptService(repos),  # type: ignore[arg-type]
        DynamicStateEngine(), post_turn_analyzer=spy_pta,
    )
    session = chat_svc.create_session("취소 테스트", "cp_1", "up_1")
    ws = _FakeWebSocket()

    stream_task = asyncio.create_task(
        _stream_ai_response(ws, chat_svc, session.id, "응답 도중 취소 테스트"),  # type: ignore[arg-type]
    )
    await asyncio.wait_for(adapter.first_chunk_sent.wait(), timeout=2.0)

    # 클라이언트 취소 시뮬레이션
    stream_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await stream_task

    # 만약 producer_task가 좀비로 살아있었다면 이벤트를 풀었을 때 완료 및 DB 저장이 발생한다
    adapter.release_second_chunk.set()
    await asyncio.sleep(0.05)

    assert adapter.was_cancelled is True
    assert adapter.completed_normally is False
    assert repos.chat_messages.count_by_session_role(session.id, "assistant") == 0
    assert spy_pta.calls == []
    refreshed = repos.chat_sessions.get_by_id(session.id)
    assert refreshed is not None and refreshed.status == "stopped"
    assert any(msg.get("code") == "STREAM_CANCELLED" for msg in ws.sent)


@pytest.mark.asyncio
async def test_crit03_ws_send_error_stops_producer_task_without_db_mutation() -> None:
    """CRIT-03: sender 예외 발생 시에도 producer_task가 취소/대기되어 좀비 DB 변이가 없어야 한다."""
    repos = _repos()
    _seed_runtime(repos)
    adapter = _ControllableStreamAdapter()
    spy_pta = _SpyPostTurnAnalyzer()
    chat_svc = ChatService(
        repos, _Registry(adapter), MagicMock(), PromptService(repos),  # type: ignore[arg-type]
        DynamicStateEngine(), post_turn_analyzer=spy_pta,
    )
    session = chat_svc.create_session("전송 오류 테스트", "cp_1", "up_1")
    ws = _FakeWebSocket(fail_on_chunk=True)

    with pytest.raises(RuntimeError, match="stable websocket send failure"):
        await _stream_ai_response(ws, chat_svc, session.id, "소켓 끊김 테스트")  # type: ignore[arg-type]

    adapter.release_second_chunk.set()
    await asyncio.sleep(0.05)

    assert adapter.was_cancelled is True
    assert adapter.completed_normally is False
    assert repos.chat_messages.count_by_session_role(session.id, "assistant") == 0
    assert spy_pta.calls == []


# ============================================================
# CRIT-04 (FD-03): LoreEntry 쓰기/읽기 단일 진실원 + 손상 행 격리
# ============================================================


def _profiles_client(repos: RepositoryRegistry) -> TestClient:
    app = FastAPI()
    app.include_router(profiles_router, prefix="/api")
    svc = ProfileService(repos)
    app.dependency_overrides[get_profile_service] = lambda: svc
    return TestClient(app)


def test_crit04_lore_entry_unified_constraints_across_api_and_domain() -> None:
    """CRIT-04: LoreEntry 쓰기(API/VibeFill)와 읽기(LoreEntryData)가 동일 제약 및 casefold dedup을 따른다."""
    repos = _repos()
    repos.lorebooks.upsert(LorebookRow(id="lb_1", name="Lore", description=""))
    client = _profiles_client(repos)

    # 1. 빈 content는 쓰기 API에서 422로 거부되어야 한다
    empty_resp = client.post("/api/lorebooks/lb_1/entries", json={
        "title": "빈 엔트리",
        "activation_keys": ["열쇠"],
        "content": "",
        "priority": 100,
    })
    assert empty_resp.status_code == 422

    # 2. 6001자 ASCII content는 쓰기 API 및 parse_lore_response 모두에서 거부되어야 한다
    too_long_resp = client.post("/api/lorebooks/lb_1/entries", json={
        "title": "초과 엔트리",
        "activation_keys": ["초과"],
        "content": "a" * 6001,
        "priority": 100,
    })
    assert too_long_resp.status_code == 422

    vibe_too_long = parse_lore_response(json.dumps([{
        "title": "초과 로어",
        "activation_keys": ["키1", "키2"],
        "content": "a" * 6001,
        "priority": 100,
    }]))
    assert vibe_too_long.success is False

    # 3. UTF-8 16 KiB 초과(한글 5500자 = 16500 bytes <= 6000 chars)도 쓰기/읽기 모두 거부
    korean_over_16k = "가" * 5500
    assert len(korean_over_16k) <= 6000
    assert len(korean_over_16k.encode("utf-8")) > 16 * 1024
    with pytest.raises(ValidationError):
        LoreEntryData(
            id="le_over", lorebook_id="lb_1", title="초과",
            activation_keys=["키"], content=korean_over_16k,
        )

    # 4. casefold 중복 activation_keys는 쓰기·읽기 모두에서 순서 보존 자동 중복 제거
    dedup_resp = client.post("/api/lorebooks/lb_1/entries", json={
        "title": "중복 키 엔트리",
        "activation_keys": ["Magic", " magic ", "Artifact", "MAGIC"],
        "content": "마법과 유물의 기원",
        "priority": 200,
    })
    assert dedup_resp.status_code == 201
    assert dedup_resp.json()["activation_keys"] == ["Magic", "Artifact"]

    domain_entry = LoreEntryData(
        id="le_dedup", lorebook_id="lb_1", title="중복",
        activation_keys=["Magic", " magic ", "Artifact", "MAGIC"],
        content="마법과 유물의 기원",
    )
    assert domain_entry.activation_keys == ["Magic", "Artifact"]


def test_crit04_prompt_service_skips_disabled_and_corrupt_lore_entries(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """CRIT-04: PromptService는 enabled=False를 역직렬화하지 않고, 손상 행은 경고 후 건너뛴다."""
    repos = _repos()
    repos.lorebooks.upsert(LorebookRow(id="lb_1", name="Lore", description=""))
    _seed_runtime(repos, lorebook_ids=["lb_1"])

    # 정상 활성 행
    repos.lore_entries.upsert(LoreEntryRow(
        id="le_good", lorebook_id="lb_1", title="정상 유물",
        activation_keys_json=json.dumps(["오라클럼"], ensure_ascii=False),
        content="금빛 오라클럼은 고대의 나침반이다.", priority=200, enabled=1,
    ))
    # 비활성 + 스키마 위반 행 (역직렬화 대상에서 제외되어야 함)
    repos.lore_entries.upsert(LoreEntryRow(
        id="le_disabled_bad", lorebook_id="lb_1", title="비활성 손상 행",
        activation_keys_json="[]", content="", priority=100, enabled=0,
    ))
    # 활성 + 손상 행 (경고 로깅 후 건너뛰어야 함, 세션 크래시 금지)
    repos.lore_entries.upsert(LoreEntryRow(
        id="le_enabled_corrupt", lorebook_id="lb_1", title="활성 손상 행",
        activation_keys_json=json.dumps(["오라클럼"], ensure_ascii=False),
        content="", priority=300, enabled=1,
    ))

    prompt_svc = PromptService(repos)
    with caplog.at_level(logging.WARNING):
        assembled = prompt_svc.build_prompt(
            chat_profile_id="cp_1",
            user_persona_id="up_1",
            history_messages=[],
            current_input="오라클럼에 대해 알려주세요.",
            context_budget=8192,
        )

    assert "le_good" in assembled.matched_lore_entry_ids
    assert "금빛 오라클럼은 고대의 나침반이다." in assembled.messages[0].content
    assert any("le_enabled_corrupt" in rec.message for rec in caplog.records)
    assert not any("le_disabled_bad" in rec.message for rec in caplog.records)


# ============================================================
# CRIT-05 (FD-03): Worldbook 4청크(최대 40개) 승인 및 청크 간 중복 제목 제거
# ============================================================


def test_crit05_worldbook_4chunk_approval_accepts_25plus_entries_and_deduplicates_titles() -> None:
    """CRIT-05: 4청크 25개 이상(최대 40개) 월드북 엔트리 승인 API가 422 없이 저장되고 중복 제목을 제거한다."""
    repos = _repos()
    repos.worldbooks.upsert(WorldbookRow(id="wb_1", name="대륙 세계관", description=""))
    client = _profiles_client(repos)

    categories = [c.key for c in WORLD_CATEGORIES]
    entries: list[dict[str, Any]] = []
    # 10개 카테고리 x 3개씩 = 30개 생성 (4청크 전체 커버)
    for idx in range(28):
        cat = categories[idx % len(categories)]
        entries.append({
            "title": f"[{cat}] 세계관 항목 {idx + 1}",
            "category": cat,
            "content": f"세계관 항목 {idx + 1}의 상세 배경 설정입니다.",
            "priority": 300 - (idx % 10) * 10,
        })
    # 청크 간 중복 제목 2건 추가 (총 30건 요청 -> 중복 제거 후 28건 저장)
    entries.append({
        "title": f"  [{categories[0]}] 세계관 항목 1  ",
        "category": categories[0],
        "content": "중복 제목으로 병합/제거되어야 하는 내용",
        "priority": 250,
    })
    entries.append({
        "title": f"[{categories[1]}] 세계관 항목 2".upper(),
        "category": categories[1],
        "content": "대소문자 무시 중복 제목",
        "priority": 240,
    })

    resp = client.post("/api/worldbooks/wb_1/vibe-fill/approve", json={
        "request_id": "req-world-4chunk-0001",
        "entries": entries,
    })
    assert resp.status_code == 200, resp.text
    saved = resp.json()
    assert len(saved) == 28
    assert len(repos.world_entries.get_by_worldbook("wb_1")) == 28

    # 41개는 상한(40) 초과로 422 거부
    over_limit = [
        {
            "title": f"[history] 항목 {i}",
            "category": "history",
            "content": f"내용 {i}",
            "priority": 200,
        }
        for i in range(41)
    ]
    over_resp = client.post("/api/worldbooks/wb_1/vibe-fill/approve", json={
        "request_id": "req-world-overlimit-0001",
        "entries": over_limit,
    })
    assert over_resp.status_code == 422

    # parse_world_response 직접 호출 시에도 40개 수용 및 중복 제목 제거 확인
    parsed = parse_world_response(json.dumps(entries, ensure_ascii=False))
    assert parsed.success is True
    assert len(parsed.entries) == 28


@pytest.mark.asyncio
async def test_crit05_vibe_fill_service_deduplicates_titles_across_4_chunks() -> None:
    """CRIT-05: VibeFillService.generate_world_entries()가 4청크 생성 시 청크 간 중복 제목을 제거한다."""
    repos = _repos()
    _seed_runtime(repos)
    repos.worldbooks.upsert(WorldbookRow(id="wb_1", name="대륙", description=""))

    chunk_payloads = [
        # 청크 1: history, geography, factions (7개)
        [
            {"title": "[역사] 대붕괴", "category": "history", "content": "1차 버전", "priority": 400},
            {"title": "[역사] 왕국 건국", "category": "history", "content": "건국사", "priority": 380},
            {"title": "[지리] 북부 산맥", "category": "geography", "content": "산맥", "priority": 350},
            {"title": "[지리] 남부 평원", "category": "geography", "content": "평원", "priority": 340},
            {"title": "[세력] 은빛 의회", "category": "factions", "content": "의회", "priority": 350},
            {"title": "[세력] 상인 길드", "category": "factions", "content": "길드", "priority": 320},
            {"title": "[세력] 철의 기사단", "category": "factions", "content": "기사단", "priority": 310},
        ],
        # 청크 2: races, magic_tech, economy (7개 + 청크 1과 중복 제목 1개)
        [
            {"title": "[역사] 대붕괴", "category": "races", "content": "중복 제목", "priority": 300},
            {"title": "[종족] 인간", "category": "races", "content": "인간", "priority": 300},
            {"title": "[종족] 엘프", "category": "races", "content": "엘프", "priority": 290},
            {"title": "[마법] 룬 문자", "category": "magic_tech", "content": "룬", "priority": 300},
            {"title": "[마법] 마력석", "category": "magic_tech", "content": "광석", "priority": 280},
            {"title": "[경제] 금화 체계", "category": "economy", "content": "화폐", "priority": 200},
            {"title": "[경제] 해상 교역", "category": "economy", "content": "교역", "priority": 190},
        ],
        # 청크 3: religion, dungeons (6개)
        [
            {"title": "[종교] 태양 교단", "category": "religion", "content": "태양신", "priority": 250},
            {"title": "[종교] 달의 사제", "category": "religion", "content": "달신", "priority": 240},
            {"title": "[종교] 고대 신화", "category": "religion", "content": "신화", "priority": 230},
            {"title": "[던전] 잊힌 미궁", "category": "dungeons", "content": "미궁", "priority": 200},
            {"title": "[던전] 검은 늪", "category": "dungeons", "content": "늪지", "priority": 190},
            {"title": "[던전] 하늘 탑", "category": "dungeons", "content": "탑", "priority": 180},
        ],
        # 청크 4: culture, rules (6개)
        [
            {"title": "[문화] 수확제", "category": "culture", "content": "축제", "priority": 150},
            {"title": "[문화] 차 문화", "category": "culture", "content": "차", "priority": 140},
            {"title": "[문화] 서사시", "category": "culture", "content": "시", "priority": 130},
            {"title": "[법칙] 마력 보존", "category": "rules", "content": "법칙", "priority": 400},
            {"title": "[법칙] 밤의 안개", "category": "rules", "content": "안개", "priority": 390},
            {"title": "[법칙] 시간 균열", "category": "rules", "content": "균열", "priority": 380},
        ],
    ]

    class _ChunkAdapter:
        def __init__(self) -> None:
            self.idx = 0

        async def stream_chat(self, _profile: object, _request: Any, _key: object):
            payload = chunk_payloads[self.idx]
            self.idx += 1
            yield ChatStreamChunk(delta=json.dumps(payload, ensure_ascii=False), finish_reason="stop")

    mock_ks = MagicMock()
    mock_ks.get_key.return_value = "fake-key"
    vibe_svc = VibeFillService(repos, _Registry(_ChunkAdapter()), mock_ks)  # type: ignore[arg-type]
    result = await vibe_svc.generate_world_entries(
        vibe_text="판타지 대륙 세계관",
        worldbook_id="wb_1",
        provider_profile_id="prov_1",
        model_id="mock-model",
        category_keys=[c.key for c in WORLD_CATEGORIES],
    )
    assert result.success is True
    # 7 + 7 + 6 + 6 = 26개 중 중복 제목 1개("[역사] 대붕괴") 제거 -> 25개
    assert len(result.entries) == 25
    titles = [e["title"].strip().casefold() for e in result.entries]
    assert len(titles) == len(set(titles))
