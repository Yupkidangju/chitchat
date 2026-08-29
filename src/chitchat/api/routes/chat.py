# src/chitchat/api/routes/chat.py
# [v1.0.0] 채팅 세션 REST API + WebSocket 스트리밍
#
# [v1.0.0 Phase 5 변경사항]
# - WebSocket 에코 모드 → ChatService.start_stream() 실제 AI 스트리밍 연결
# - ChatProfile 미설정 세션은 에코 모드로 폴백
# - chunk/done/error 3종 메시지 프로토콜 구현

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from chitchat.api.dependencies import (
    get_chat_service,
    get_dynamic_state_engine,
    get_repos,
)
from chitchat.db.repositories import RepositoryRegistry
from chitchat.services.chat_service import ChatService
from chitchat.services.dynamic_state_engine import DynamicStateEngine
from chitchat.services.dynamic_state_engine import StateBlobError
from chitchat.services.state_codec import SceneStateBlobError, decode_scene_state
from chitchat.domain.scene import SceneState
from chitchat.config.settings import AppSettings
from chitchat.security.websocket import validate_websocket_peer

logger = logging.getLogger(__name__)

router = APIRouter()


def _bounded_content_preview(content: str, limit: int) -> tuple[str, bool, int]:
    encoded = content.encode("utf-8")
    original_size = len(encoded)
    if original_size <= limit:
        return content, False, original_size
    preview = encoded[:limit].decode("utf-8", errors="ignore")
    return preview, True, original_size


# --- 요청/응답 스키마 ---

class SceneStateResponse(SceneState):
    persisted: bool
    character_names: dict[str, str] = Field(default_factory=dict)


class TurnResultResponse(BaseModel):
    id: str
    session_id: str
    user_message_id: str
    assistant_message_id: str
    turn_number: int
    summary: str
    outcome: str
    player_commitments: list[str]
    npc_actions: list[str]
    established_facts: list[str]
    unresolved_hooks: list[str]
    scene_patch: Any | None = None
    analysis_status: str
    analysis_error: str | None = None
    dynamic_state_mode: str
    source_scene_revision: int
    applied_scene_revision: int | None = None
    created_at_iso: str

class SessionCreateRequest(BaseModel):
    """채팅 세션 생성 요청."""
    title: str = Field(min_length=1, max_length=120)
    chat_profile_id: str
    user_persona_id: str


class SessionResponse(BaseModel):
    """채팅 세션 응답."""
    id: str
    title: str
    status: str
    created_at: str


class MessageResponse(BaseModel):
    """채팅 메시지 응답."""
    id: str
    role: str
    content: str
    created_at: str
    # [v1.0.0] 프롬프트 Inspector — assistant 메시지에만 스냅샷 포함
    prompt_snapshot_json: str | None = None


class SendMessageRequest(BaseModel):
    """메시지 전송 요청."""
    content: str = Field(min_length=1, max_length=32768)


def _prompt_preview_payload(assembled: Any) -> dict[str, Any]:
    messages: list[dict[str, str]] = []
    used = 0
    for message in assembled.messages:
        remaining = 64 * 1024 - used
        if remaining <= 0:
            break
        content = message.content.encode("utf-8")[:min(16 * 1024, remaining)].decode(
            "utf-8", errors="ignore",
        )
        messages.append({"role": message.role, "content": content})
        used += len(content.encode("utf-8"))
    return {
        "provider_messages": messages,
        "provider_payload_bytes": used,
        "total_token_estimate": assembled.total_tokens,
        "budget_tokens": assembled.budget_tokens,
        "matched_lore_entry_ids": assembled.matched_lore_entry_ids,
        "truncated_history_message_ids": assembled.truncated_history_message_ids,
    }


class WebSocketCapabilityResponse(BaseModel):
    capability: str


# --- 엔드포인트 ---

@router.get("/sessions")
async def list_sessions(svc: ChatService = Depends(get_chat_service)) -> list[SessionResponse]:
    """모든 채팅 세션을 반환한다."""
    rows = svc.get_all_sessions()
    return [
        SessionResponse(
            id=r.id,
            title=r.title,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/sessions", status_code=201)
async def create_session(
    body: SessionCreateRequest, svc: ChatService = Depends(get_chat_service),
) -> SessionResponse:
    """새 채팅 세션을 생성한다."""
    row = svc.create_session(
        title=body.title,
        chat_profile_id=body.chat_profile_id,
        user_persona_id=body.user_persona_id,
    )
    return SessionResponse(
        id=row.id,
        title=row.title,
        status=row.status,
        created_at=row.created_at,
    )


@router.post("/sessions/{session_id}/prompt-preview")
async def preview_prompt(
    session_id: str, body: SendMessageRequest,
    svc: ChatService = Depends(get_chat_service),
) -> dict[str, Any]:
    try:
        assembled = svc.build_prompt_preview(session_id, body.content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _prompt_preview_payload(assembled)


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    before: str | None = Query(default=None),
    svc: ChatService = Depends(get_chat_service),
) -> dict[str, Any]:
    """세션 상세와 bounded cursor message page를 반환한다."""
    session = svc.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다")

    try:
        page, repository_has_more = svc.get_session_message_preview_page(
            session_id, limit=limit, before_id=before,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content_budget = 2 * 1024 * 1024
    messages: list[dict[str, Any]] = []
    used = 0
    for message in reversed(page):
        remaining = content_budget - used
        if remaining <= 0:
            break
        preview, budget_truncated, _preview_size = _bounded_content_preview(
            message.content, remaining,
        )
        preview_size = len(preview.encode("utf-8"))
        messages.insert(0, {
            "id": message.id,
            "role": message.role,
            "content": preview,
            "content_truncated": message.content_truncated or budget_truncated,
            "original_content_bytes": message.original_content_bytes,
            "created_at": message.created_at,
        })
        used += preview_size
        if budget_truncated:
            break
    has_more = repository_has_more or len(messages) < len(page)
    return {
        "id": session.id,
        "title": session.title,
        "status": session.status,
        "created_at": session.created_at,
        "messages": messages,
        "has_more": has_more,
        "next_before": messages[0]["id"] if has_more and messages else None,
    }


@router.post("/sessions/{session_id}/ws-capability")
async def issue_ws_capability(
    session_id: str, svc: ChatService = Depends(get_chat_service),
) -> WebSocketCapabilityResponse:
    try:
        capability = svc.issue_ws_capability(session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return WebSocketCapabilityResponse(capability=capability)


@router.get("/sessions/{session_id}/messages/{message_id}/snapshot")
async def get_message_snapshot(
    session_id: str, message_id: str,
    svc: ChatService = Depends(get_chat_service),
) -> dict[str, Any]:
    """[v1.0.0] 단일 메시지의 프롬프트 스냅샷을 반환한다.

    designs.md §9.9 프롬프트 Inspector에서 사용한다.
    assistant 메시지에만 스냅샷이 존재하며, 없으면 404를 반환한다.
    """
    import json
    target = svc.get_message(message_id)
    if not target or target.session_id != session_id:
        raise HTTPException(status_code=404, detail="메시지를 찾을 수 없습니다")
    if not target.prompt_snapshot_json:
        raise HTTPException(status_code=404, detail="이 메시지에는 프롬프트 스냅샷이 없습니다")
    result: dict[str, Any] = json.loads(target.prompt_snapshot_json)
    return result


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str, svc: ChatService = Depends(get_chat_service),
) -> dict[str, bool]:
    """채팅 세션을 삭제한다."""
    ok = await svc.close_and_delete_session(session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다")
    return {"deleted": True}


@router.get("/sessions/{session_id}/dynamic-state")
async def get_dynamic_state(
    session_id: str,
    repos: RepositoryRegistry = Depends(get_repos),
    dse: DynamicStateEngine = Depends(get_dynamic_state_engine),
) -> dict[str, Any]:
    """세션의 캐릭터 동적 상태를 반환한다.

    [v1.0.0 Phase 7] DynamicStateEngine으로 ZSTD blob을 해동하여 JSON으로 반환한다.
    """
    ds_rows = repos.dynamic_states.get_all_by_session(session_id)
    if not ds_rows:
        return {
            "exists": False,
            "session_id": session_id,
            "message": "이 세션에 동적 상태가 아직 없습니다.",
        }

    characters: list[dict[str, Any]] = []
    try:
        for ds_row in ds_rows:
            state = dse.decompress_state(
                ds_row.state_blob,
                expected_character_id=ds_row.character_id,
                expected_session_id=session_id,
            )
            persona = repos.ai_personas.get_by_id(state.character_id)
            characters.append({
                "character_id": state.character_id,
                "character_name": persona.name if persona else state.character_id,
                "turn_count": state.turn_count,
                "version": state.version,
                "updated_at": state.updated_at_iso,
                "relationship": state.relationship_state.model_dump(),
                "emotional_state": state.current_emotional_state,
                "defense_strategy": state.active_defense_strategy,
                "memories": [
                    {"id": m.id, "trigger": m.trigger_type, "content": m.content,
                     "impact": m.emotional_impact, "turn": m.turn_number}
                    for m in state.memories[-10:]
                ],
                "events": [
                    {"id": e.id, "type": e.event_type, "description": e.description,
                     "turn": e.turn_number}
                    for e in state.events[-5:]
                ],
            })
    except StateBlobError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"exists": True, "session_id": session_id, "characters": characters}


@router.get("/sessions/{session_id}/scene-state", response_model=SceneStateResponse)
async def get_scene_state(
    session_id: str,
    repos: RepositoryRegistry = Depends(get_repos),
) -> SceneStateResponse:
    """세션 ID로 현재 장면 상태를 가져온다. [v1.2.0]"""
    session = repos.chat_sessions.get_by_id(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")

    row = repos.scene_states.get_by_session_id(session_id)
    if not row:
        raise HTTPException(status_code=404, detail="해당 세션에 장면 상태가 존재하지 않습니다.")

    try:
        scene_state = decode_scene_state(row.state_blob, expected_session_id=session_id)
    except SceneStateBlobError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    character_names = {
        character_id: (persona.name if persona else character_id)
        for character_id in scene_state.present_character_ids
        for persona in [repos.ai_personas.get_by_id(character_id)]
    }
    return SceneStateResponse(
        session_id=scene_state.session_id,
        location=scene_state.location,
        time_label=scene_state.time_label,
        present_character_ids=scene_state.present_character_ids,
        situation_summary=scene_state.situation_summary,
        active_events=scene_state.active_events,
        active_facts=scene_state.active_facts,
        unresolved_hooks=scene_state.unresolved_hooks,
        scene_flags=scene_state.scene_flags,
        revision=scene_state.revision,
        updated_turn=scene_state.updated_turn,
        updated_at_iso=scene_state.updated_at_iso,
        persisted=True,
        character_names=character_names,
    )


@router.get("/messages/{message_id}/turn-result", response_model=TurnResultResponse)
async def get_turn_result(
    message_id: str,
    repos: RepositoryRegistry = Depends(get_repos),
) -> TurnResultResponse:
    """어시스턴트 메시지 ID로 턴 후처리 결과를 가져온다. [v1.2.0]"""
    msg = repos.chat_messages.get_by_id(message_id)
    if not msg:
         raise HTTPException(status_code=404, detail="메시지를 찾을 수 없습니다.")

    row = repos.turn_results.get_by_assistant_message_id(message_id)
    if not row:
         raise HTTPException(status_code=404, detail="해당 메시지에 턴 분석 결과가 존재하지 않습니다.")

    import json
    tr_data = json.loads(row.result_json)

    return TurnResultResponse(
        id=row.id,
        session_id=row.session_id,
        user_message_id=row.user_message_id,
        assistant_message_id=row.assistant_message_id,
        turn_number=tr_data.get("turn_number", 1),
        summary=tr_data.get("summary", ""),
        outcome=tr_data.get("outcome", "no_state_change"),
        player_commitments=tr_data.get("player_commitments", []),
        npc_actions=tr_data.get("npc_actions", []),
        established_facts=tr_data.get("established_facts", []),
        unresolved_hooks=tr_data.get("unresolved_hooks", []),
        scene_patch=tr_data.get("scene_patch"),
        analysis_status=row.analysis_status,
        analysis_error=tr_data.get("analysis_error"),
        dynamic_state_mode=tr_data.get("dynamic_state_mode", "ai"),
        source_scene_revision=row.source_scene_revision,
        applied_scene_revision=row.applied_scene_revision,
        created_at_iso=row.created_at,
    )


@router.websocket("/ws/chat/{session_id}")
async def chat_websocket(
    websocket: WebSocket,
    session_id: str,
    chat_service: ChatService = Depends(get_chat_service),
) -> None:
    """WebSocket 채팅 스트리밍.

    [v1.0.0 Phase 5] 실제 AI 스트리밍 연결:
    1. 사용자 메시지를 DB에 저장한다.
    2. ChatService.start_stream()이 프롬프트를 조립하고 Provider 스트리밍을 실행한다.
    3. 각 청크를 WebSocket JSON으로 실시간 전송한다.
    4. 완료 시 "done" 타입을 전송한다.

    [v1.1.1] SC-09 스트리밍 취소:
    - 스트리밍 중에도 receive loop를 유지하여 cancel 메시지 수신 가능
    - 클라이언트가 {"type": "cancel"} 전송 시 streaming Task를 취소

    ChatProfile/UserPersona가 미설정된 세션은 에코 모드로 폴백한다.

    WebSocket 메시지 프로토콜:
    - {"type": "chunk", "content": "..."} — 스트리밍 청크
    - {"type": "done", "content": "", "usage": {...}} — 스트리밍 완료
    - {"type": "error", "content": "에러 메시지"} — 스트리밍 에러
    - 수신: {"type": "cancel"} — 스트리밍 취소 요청 (v1.1.1)
    """
    import json

    try:
        validate_websocket_peer(
            origin=websocket.headers.get("origin"),
            client_host=websocket.client.host if websocket.client else None,
            allowed_origins=set(AppSettings().cors_allow_origins),
        )
    except ValueError:
        await websocket.close(code=4403, reason="WebSocket peer validation failed")
        return

    offered_protocols = [
        value.strip()
        for value in websocket.headers.get("sec-websocket-protocol", "").split(",")
        if value.strip()
    ]
    capability = next((value for value in offered_protocols if value != "chitchat"), None)
    if "chitchat" not in offered_protocols or not chat_service.consume_ws_capability(
        session_id, capability,
    ):
        await websocket.close(code=4401, reason="유효한 session capability가 필요합니다.")
        return

    # 세션 존재 확인
    session = chat_service.get_session(session_id)
    if not session:
        await websocket.close(code=4004, reason="세션을 찾을 수 없습니다")
        return

    await websocket.accept(subprotocol="chitchat")
    try:
        chat_service.acquire_ws_connection(session_id)
    except ValueError:
        await websocket.close(code=1013, reason="WebSocket connection limit exceeded")
        return

    # [v1.1.1] 현재 스트리밍 태스크 추적
    streaming_task: asyncio.Task[None] | None = None

    try:
        while True:
            # [v1.1.1] 스트리밍 중이면 receive와 streaming을 동시 대기
            # 스트리밍 중이 아니면 receive만 대기 (일반 메시지 수신 루프)
            if streaming_task and not streaming_task.done():
                # 스트리밍 진행 중 — cancel 메시지를 받기 위해 receive도 대기
                receive_task = asyncio.create_task(websocket.receive_text())
                done_tasks, _ = await asyncio.wait(
                    {receive_task, streaming_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if streaming_task in done_tasks:
                    # 스트리밍 완료 — 예외 전파 체크
                    streaming_task.result()  # 예외가 있으면 여기서 raise
                    streaming_task = None
                    # receive_task가 아직 대기 중이면 취소 (다음 루프에서 새로 받음)
                    if not receive_task.done():
                        receive_task.cancel()
                        try:
                            await receive_task
                        except (asyncio.CancelledError, Exception):
                            pass
                    continue

                if receive_task in done_tasks:
                    # 스트리밍 중 메시지 수신 — cancel인지 확인
                    data = receive_task.result()
                    chat_service.check_ws_frame(session_id, data)
                    try:
                        msg = json.loads(data)
                        if isinstance(msg, dict) and msg.get("type") == "cancel":
                            # [v1.1.1] 스트리밍 취소 요청
                            streaming_task.cancel()
                            logger.info("스트리밍 취소 요청: 세션 %s", session_id)
                            try:
                                await streaming_task
                            except asyncio.CancelledError:
                                pass
                            streaming_task = None
                            continue
                    except (json.JSONDecodeError, TypeError):
                        pass  # 스트리밍 중 일반 메시지 — 무시 (동시 전송 방지)
                    continue

            else:
                # 스트리밍 중이 아님 — 일반 receive loop
                streaming_task = None  # 완료된 task 정리
                async with asyncio.timeout(120):
                    data = await websocket.receive_text()
                chat_service.check_ws_frame(session_id, data)

                # [v1.1.1] cancel 메시지가 스트리밍 종료 후 도착했으면 무시
                try:
                    msg = json.loads(data)
                    if isinstance(msg, dict) and msg.get("type") == "cancel":
                        continue
                except (json.JSONDecodeError, TypeError):
                    pass

                streaming_task = asyncio.create_task(
                    _stream_ai_response(websocket, chat_service, session_id, data),
                )
    except ValueError as exc:
        logger.warning("WebSocket 정책 위반: 세션=%s, 이유=%s", session_id, exc)
        await websocket.close(code=1008, reason="WebSocket policy violation")
    except WebSocketDisconnect:
        logger.info("WebSocket 연결 종료: 세션 %s", session_id)
    finally:
        # [v1.1.1] 진행 중인 스트리밍이 있으면 확실하게 취소 — 좀비 Task 방지
        if streaming_task and not streaming_task.done():
            streaming_task.cancel()
            try:
                await streaming_task
            except (asyncio.CancelledError, Exception):
                pass
            logger.debug("스트리밍 태스크 정리 완료: 세션 %s", session_id)
        chat_service.release_ws_connection(session_id)


async def _stream_ai_response(
    websocket: WebSocket,
    chat_service: Any,
    session_id: str,
    user_content: str,
) -> None:
    """ChatService.start_stream()을 WebSocket 콜백으로 연결한다.

    chunk 콜백에서 각 delta를 WebSocket JSON으로 전송하고,
    완료/에러 시 적절한 메시지를 전송한다.

    [v1.1.1] asyncio.CancelledError를 전파하여 cancel 프로토콜을 지원한다.
    """
    send_queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=64)

    async def sender() -> None:
        while True:
            item = await send_queue.get()
            try:
                if item is None:
                    return
                await websocket.send_json(item)
            finally:
                send_queue.task_done()

    sender_task = asyncio.create_task(sender())

    def enqueue(payload: dict[str, Any]) -> None:
        try:
            send_queue.put_nowait(payload)
        except asyncio.QueueFull as exc:
            raise ValueError("WebSocket sender backpressure 상한을 초과했습니다.") from exc

    def on_chunk(delta: str) -> None:
        """스트리밍 청크를 WebSocket으로 전송한다."""
        enqueue({"type": "chunk", "content": delta})

    def on_finish(
        full_text: str,
        usage: dict[str, object] | None,
        message_id: str,
        turn_result_status: str,
        scene_revision: int
    ) -> None:
        """스트리밍 완료 시 done 메시지를 전송한다.

        [v1.2.0] turn_result_status와 scene_revision을 포함하여 WebSocket done 이벤트를 전송한다.
        """
        enqueue({
            "type": "done",
            "content": "",
            "usage": usage,
            "message_id": message_id,
            "turn_result_status": turn_result_status,
            "scene_revision": scene_revision,
        })

    def on_error(error_msg: str) -> None:
        """스트리밍 에러 시 error 메시지를 전송한다."""
        allowlist = {
            "스트리밍이 취소되었습니다.": (
                "STREAM_CANCELLED", "스트리밍이 취소되었습니다.",
            ),
            "세션이 종료 중입니다.": (
                "SESSION_CLOSING", "세션이 종료 중입니다.",
            ),
            "세션의 대기 중인 턴이 가득 찼습니다. 현재 응답 후 다시 시도하세요.": (
                "TURN_QUEUE_FULL", "현재 응답 후 다시 시도하세요.",
            ),
            "세션을 찾을 수 없습니다.": (
                "SESSION_NOT_FOUND", "세션을 찾을 수 없습니다.",
            ),
            "Provider API Key 설정을 확인해주세요.": (
                "PROVIDER_KEY_REQUIRED", "Provider API Key 설정을 확인해주세요.",
            ),
        }
        code, message = allowlist.get(
            error_msg, ("STREAM_FAILED", "AI 스트리밍 처리에 실패했습니다."),
        )
        enqueue({"type": "error", "code": code, "content": message})

    # 스트리밍 실행 — start_stream은 async이므로 직접 await
    try:
        producer_task = asyncio.create_task(
            chat_service.start_user_turn(
                session_id, user_content, on_chunk, on_finish, on_error,
            )
        )
        done, _pending = await asyncio.wait(
            {producer_task, sender_task}, return_when=asyncio.FIRST_COMPLETED,
        )
        if sender_task in done and sender_task.exception() is not None:
            producer_task.cancel()
            try:
                await producer_task
            except asyncio.CancelledError:
                pass
            raise RuntimeError("stable websocket send failure") from None
        await producer_task
        send_queue.put_nowait(None)
        await sender_task
    except asyncio.CancelledError:
        # [v1.1.1] 스트리밍 취소 시 stopped 메시지 전송
        logger.info("스트리밍 취소 완료: 세션 %s", session_id)
        sender_task.cancel()
        try:
            await sender_task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
        await websocket.send_json({
            "type": "error", "code": "STREAM_CANCELLED",
            "content": "스트리밍이 취소되었습니다.",
        })
        raise  # CancelledError 전파하여 상위에서 정리
    except Exception as e:
        logger.error("AI 스트리밍 예외: %s", type(e).__name__)
        sender_task.cancel()
        try:
            await sender_task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
        try:
            await websocket.send_json({
                "type": "error", "code": "STREAM_FAILED",
                "content": "AI 스트리밍 처리에 실패했습니다.",
            })
        except Exception:
            pass
        raise RuntimeError("stable websocket send failure") from None
