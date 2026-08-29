# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: `2`
- Perspective: `A02 — API/runtime/architecture/data integrity`
- User Goal:
  1. 모든 구성요소가 producer → validation → storage/transport → consumer → 관찰 가능한 효과의 인과로 연결되는지 증명
  2. Provider/API 수신·소비 절차의 건전성 검증
  3. Vibe 생성 콘텐츠의 생성·저장·소비 및 실제 행동 영향 검증
  4. 연결된 생활/모험 RP 세계가 실제로 제공되는지 검증
- Audit Basis: Standard-backed / Goal-driven
- Standard Path: `AI_AUDIT_DOC_STANDARD.md`
- Contract Path: `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Audit date: `2026-08-29` (Asia/Seoul)

## 2. Assigned Scope

- FastAPI app lifespan, dependency wiring, REST route/service boundaries
- Gemini, OpenRouter, LM Studio adapters and capability mapping
- ProviderProfile/secret reference, ProviderService, URL validation and redirect posture
- Prompt request construction, stream chunk normalization, timeout/cancel/error handling
- ChatService user/assistant persistence, post-turn invocation and callback lifecycle
- WebSocket handshake/protocol, session capability, frontend REST/WebSocket consumers
- SQLAlchemy models, Alembic migrations, repositories, transaction/CAS/idempotency behavior
- VibeSmith Persona, Lorebook and Worldbook generation/parsing/persistence/next-prompt consumption
- Deterministic local tests and in-memory probes only

## 3. Excluded and Uninspected Scope

- No files under `docs/audit/` or `docs/multi_audit/` were read. This report is the only file written.
- No real Gemini, OpenRouter, or LM Studio request was made; no credential or paid/external call was authorized.
- No live browser/Chrome session, live WebSocket server session, or fresh packaged executable smoke was run.
- No user DB, source, tests, config, product document, build artifact, or existing report was modified.
- Generated/cache/vendor trees (`build/`, `output/`, `.venv/`, `.mypy_cache/`, `.ruff_cache/`, `__pycache__`) were not treated as product evidence.
- The broad product claim “life/adventure” has no separate measurable acceptance contract; explicit v1.2 non-goals (world map, movement, economy, inventory, combat, dice, background time) were treated as authoritative boundaries rather than inferred requirements.

## 4. Evidence Examined

### Authority and design documents

- `spec.md`: provider contract and capability mapping (§8, §10), model-profile save rules (§11.2), prompt budget (§12), streaming/session states (§13), Vibe pipeline (§5.4), turn-state/failure/attribution/storage contract (§19.1–§19.2).
- `designs.md`: Vibe Fill UI workflows, ChatProfile composition, dynamic-state refresh, provider/model setup expectations.
- `implementation_summary.md`: runtime graph, endpoint inventory, Vibe mapping claims and turn-state claims.
- `BUILD_GUIDE.md`, `README.md`, `CHANGELOG.md`, `DESIGN_DECISIONS.md`, `audit_roadmap.md`: run/build claims, scope and stated verification boundaries.
- `AGENTS.md`, `AI_AUDIT_DOC_STANDARD.md`, and report contract: evidence, status, severity, scope and re-audit rules.

### Implementation

- API/app: `src/chitchat/api/app.py`, `src/chitchat/api/dependencies.py`, `src/chitchat/api/routes/providers.py`, `personas.py`, `profiles.py`, `chat.py`, `settings.py`.
- Provider/security: `src/chitchat/domain/provider_contracts.py`, `src/chitchat/providers/{base,registry,gemini_provider,openrouter_provider,lmstudio_provider,capability_mapper}.py`, `src/chitchat/security/{provider_urls,websocket}.py`, `src/chitchat/secrets/key_store.py`.
- Services/domain: `src/chitchat/services/{provider_service,profile_service,prompt_service,chat_service,vibe_fill_service,post_turn_analyzer,dynamic_state_engine,state_codec}.py`, `src/chitchat/domain/{prompt_assembler,prompt_blocks,lorebook_matcher,vibe_fill,vibesmith_persona,scene,dynamic_state}.py`.
- Persistence: `src/chitchat/db/{engine,migrations,models,repositories}.py`, all Alembic revisions under `alembic/versions/`.
- Client: `frontend/js/api.js`, `frontend/js/store.js`, `frontend/js/app.js`, `frontend/js/pages/{providers,models,personas,lorebooks,worldbooks,chat_profiles,chat_session,chat_composer,chat_utils,settings}.js`.

### Deterministic commands and results

```text
PYTHONDONTWRITEBYTECODE=1 .venv/bin/pytest -q -p no:cacheprovider
→ 280 passed, 228 warnings in 9.09s

PYTHONDONTWRITEBYTECODE=1 .venv/bin/ruff check --no-cache src tests
→ All checks passed!

PYTHONDONTWRITEBYTECODE=1 .venv/bin/mypy --no-incremental src/chitchat
→ Success: no issues found in 58 source files
```

Additional no-network probes:

```text
parse_lore_response(11 entries) → success=True, count=11
parse_world_response(11 entries) → success=True, count=11
map_openrouter_model({id: x, supported_parameters: []}).supports_json_mode → True

VibeFillRequest(output_language="en") forwarded service kwargs
→ {'vibe_text': 'hello', 'provider_profile_id': 'p', 'model_id': 'm'}
→ output_language forwarded: False

Injected ModelCache write failure on second new row
→ fetch_error injected cache write failure
→ cache_after_failure ['new1'] (old cache already deleted)

TurnResult with session=s1 but both message IDs from s2
→ cross_session_turn_result_committed True

No-change analyzer turn with one AI persona
→ dynamic_row_after_no_change None; turn_results 1

Slow fake synchronous service in async REST handler
→ route_elapsed_seconds 0.09
→ heartbeat_from_schedule_seconds 0.09
→ event_loop_blocked True

Slow fake WebSocket send_json in _stream_ai_response
→ stream_returned_seconds 0.0; sent_at_return 0; sent_after_wait 2
→ types ['chunk', 'done']

Vibe persona source-only sentinel probe through PromptService
→ behavior/emotion/memory/coherence/body-language/everyday sentinels all absent from final system prompt
```

## 5. Findings

### [A02-F001] Model/ChatProfile 저장 경계가 capability와 참조 무결성을 강제하지 않음

- Area: Provider → model discovery/cache → ModelProfile → ChatProfile → ChatService
- Severity: Major
- Status: Confirmed
- Summary: API 요청 스키마는 `settings_json`의 일반 Pydantic 형식만 검사한다. Provider가 disabled인지, model capability가 실제 cache에 있는지, capability max를 넘는지, unsupported parameter가 들어갔는지, ChatProfile의 참조 ID가 존재하는지/개수가 유효한지는 저장 시 검증되지 않는다. 스트림 시점에도 provider enabled와 cached model을 재검증하지 않으며 capability의 context window가 소비되지 않고 8192로 떨어진다.
- Evidence:
  - `spec.md:968-976`은 disabled Provider, 미로드 capability, capability max 초과, hidden unsupported parameter를 ModelProfile 저장 거부 조건으로 동결한다. `spec.md:670-678`은 ChatProfile에 AI 1..5명, book 참조 상한을 둔다.
  - `src/chitchat/api/routes/profiles.py:29-51`의 validator는 JSON 파싱과 `ModelGenerationSettings` 형식만 검증한다. `:66-83`의 ChatProfile request는 모든 ID 배열을 빈 배열/default로 허용하고 길이 제한·존재 검사를 하지 않는다.
  - `src/chitchat/services/profile_service.py:285-305`와 `:328-361`은 provider/cache/entity 조회 없이 row를 바로 upsert한다.
  - `src/chitchat/services/chat_service.py:320-328`은 model/provider row 존재만 확인하고 `prov.enabled`와 `model_cache`를 확인하지 않는다. `:355-357`은 `settings_json`에 legacy `context_window_tokens`가 없으면 context를 8192로 고정한다. 정상 REST validator는 해당 필드를 `extra="forbid"`로 허용하지 않으므로 Provider discovery의 실제 context capability가 일반 스트림에 도달하지 않는다.
  - 재현 probe는 disabled Provider(`enabled=0`), cache max output 16인 model, `max_output_tokens=64` 및 cache에 없는 `top_p`를 담은 `ModelProfileCreateRequest`를 수락하고 저장했다: `request_schema_accepts m`, `saved_disabled_provider True`, `saved_max_output_over_capability True`.
- Expected Basis: 사용자 목표 1·2, `spec.md §11.2` 저장 계약, `AI_AUDIT_DOC_STANDARD.md` `IMP-001`/`ARCH-002`의 producer→consumer 검증 기준.
- Actual: UI가 정상 선택기를 제공하더라도 REST/service 경계는 그 선택 결과를 신뢰하지 않고, 저장 가능한 row가 실행 가능한 provider/model 계약임을 보장하지 않는다.
- Impact: disabled/stale/unsupported 모델이 저장되어 실제 요청 시 늦게 실패하거나, 존재하지 않는 persona/book이 PromptService에서 조용히 생략된다. model discovery가 반환한 context/max capability가 실제 prompt budget·generation 요청을 결정하지 못해 장기 대화에서 불필요한 truncation 또는 provider rejection을 만든다.
- Suggested Action: `ProfileService`에 capability-aware validator를 단일 choke point로 추가해 Provider enabled, cache model/provider 일치, parameter support/max/context를 저장 전에 검증하고 422/409를 반환한다. ChatProfile은 ID 존재·enabled·중복·길이를 검증한다. 스트림은 cache capability를 읽어 context budget과 output reserve를 결정하고 disabled provider를 fail-closed한다.
- Re-audit Method: disabled provider, empty/stale cache, mismatched provider/model, max 초과, unsupported non-null parameter, missing/duplicate/6th persona fixture를 REST와 service 양쪽에 투입한다. valid fixture에서는 captured `ChatCompletionRequest`가 cache context/max와 일치하고, invalid fixture는 DB row를 만들지 않는지 확인한다.
- Confidence: High
- Notes: 기존 `test_first_run_smoke.py`에는 invalid Provider/ModelProfile/ChatProfile 저장을 허용하는 테스트가 있어 현재 permissive behavior를 회귀 고정하지만, 이것은 `spec.md §11.2`와의 독립 검증을 대체하지 않는다.

### [A02-F002] Provider 모델 캐시 교체가 원자적이지 않아 실패 시 부분 상태를 노출함

- Area: ProviderService model discovery/cache persistence
- Severity: Major
- Status: Confirmed
- Summary: 새 모델 목록을 받은 뒤 기존 cache를 먼저 commit으로 삭제하고 각 모델을 별도 repository session/commit으로 upsert한다. 중간 write 또는 duplicate model failure가 나면 old cache는 사라지고 partial new cache가 남는다.
- Evidence:
  - `src/chitchat/services/provider_service.py:231-250`에서 `delete_by_provider()`를 먼저 호출한 뒤 loop 안에서 `model_cache.upsert()`를 모델별로 호출한다.
  - `src/chitchat/db/repositories.py:101-110`의 `ModelCacheRepository.delete_by_provider()`와 `:111-122`의 `upsert()`는 각각 독립 session에서 commit한다.
  - old cache 1개를 넣고 fake adapter가 new1/new2를 반환하게 한 후 두 번째 upsert에서 예외를 주입했다. 결과는 `fetch_error injected cache write failure`, `cache_after_failure ['new1']`였다. 즉 old cache는 복구되지 않았고 새 목록도 불완전하다.
- Expected Basis: `ProviderService.fetch_models()` docstring의 “기존 캐시를 삭제하고 새로 가져온 목록으로 교체”, 사용자 목표 2의 discovery/cache 인과, `spec.md §9.1` cache 계약 및 데이터 무결성 불변조건.
- Actual: fetch 성공 이후 persistence 단계가 하나의 unit of work가 아니며, API는 partial cache를 구별하는 상태/진단을 반환하지 않는다.
- Impact: 모델 선택 UI가 일부 목록만 보게 되고, 이전 ModelProfile은 삭제된 모델을 계속 가리킬 수 있다. 재시도하면 결과가 달라지고, 실패 응답과 DB 상태가 서로 다른 “현재 모델 목록”을 나타낸다.
- Suggested Action: 임시/staging cache를 한 transaction에서 채운 후 성공 시 atomic replace하고, 실패하면 old cache를 유지한다. provider 응답 내 duplicate model ID를 사전 거부하며, cache generation/fetched_at 또는 명시적 stale 상태를 반환한다.
- Re-audit Method: 0개/1개/N개 모델, duplicate ID, serialize failure, DB write failure를 각 위치에 주입하고 모든 경우 old-or-complete-new 원자성·API 오류 상태·재시도 idempotency를 확인한다.
- Confidence: High

### [A02-F003] Gemini streaming 경로에 profile timeout과 취소 가능한 deadline이 없음

- Area: Gemini adapter, normal ChatService stream, Vibe Fill stream
- Severity: Major
- Status: Confirmed
- Summary: Gemini의 connection/model-list/get 경로에는 `asyncio.timeout(profile.timeout_seconds)`가 있지만 실제 `stream_chat()`의 SDK stream 생성과 각 `next(iterator)` 호출에는 timeout이 없다. ChatService/VibeFill도 stream 전체를 별도 deadline으로 감싸지 않는다.
- Evidence:
  - `src/chitchat/providers/gemini_provider.py:72-73`, `:103-104`, `:137-139`는 non-streaming SDK 호출에만 timeout을 적용한다.
  - 같은 파일 `:193-210`은 `generate_content_stream` 및 `next_chunk`를 `asyncio.to_thread()`로 실행하지만 `asyncio.timeout` 경계가 없다. `:229-232`의 close도 thread 작업이다.
  - `src/chitchat/services/chat_service.py:391-405`는 iterator를 닫을 뿐 normal stream에 wall-clock deadline이 없다. `src/chitchat/services/vibe_fill_service.py:314-316`, `:483-487`도 provider profile timeout을 전달하기만 하고 자체 deadline/output bound를 제공하지 않는다.
  - 테스트는 `test_provider_connection.py`에서 blocking `models.list()`가 event loop를 막지 않는지 확인하지만 Gemini stream iterator의 timeout/취소와 SDK thread 종료는 검증하지 않는다. 실제 provider 호출은 하지 않았다.
- Expected Basis: 사용자 목표 2의 timeout/cancel/error 계약, `ProviderProfileData.timeout_seconds` (`provider_contracts.py:93-102`), `spec.md §13` provider timeout 의미 및 표준 `DBG-001`.
- Actual: 외부 SDK가 첫 chunk 또는 다음 chunk에서 멈추면 request/task가 profile timeout을 넘겨 계속 대기한다. 상위 coroutine을 cancel해도 이미 실행 중인 synchronous SDK thread의 `next()`는 Python에서 강제 중단되지 않는다.
- Impact: Gemini normal chat/Vibe Fill가 무기한 pending되고 WS client가 done/error를 받지 못할 수 있다. 반복 Stop/timeout은 종료되지 않은 worker thread를 누적시켜 자원 고갈과 후속 요청 지연을 만들 수 있다.
- Suggested Action: 지원되는 Gemini async SDK 경로를 사용하거나, SDK 호출을 취소 가능한 격리 worker로 분리한다. stream 생성·각 read·전체 operation에 명시 deadline을 적용하고 cancellation 시 iterator close 완료/실패를 관측한다. Vibe Fill도 output byte와 deadline을 공통 transport helper에서 강제한다.
- Re-audit Method: blocking `generate_content_stream`/iterator/close fake를 사용해 profile timeout 전후, client cancellation, repeated cancellation을 검증한다. task/worker/thread가 정리되고 stable ProviderStreamError 또는 cancellation 상태가 반환되는지, Vibe Fill/normal chat 양쪽을 확인한다.
- Confidence: High
- Notes: OpenRouter/LM Studio는 `httpx.AsyncClient(timeout=..., follow_redirects=False)`를 사용하므로 이 finding은 특히 Gemini의 SDK thread 경로에 직접 확정된다. HTTP timeout도 inactivity timeout이지 전체 wall-clock deadline의 증거는 아니다.

### [A02-F004] WebSocket chunk/done/error 송신이 fire-and-forget이며 완료·실패가 관찰되지 않음

- Area: WebSocket → frontend streaming transport
- Severity: Major
- Status: Confirmed
- Summary: `_stream_ai_response()`의 동기 callback은 `asyncio.run_coroutine_threadsafe(websocket.send_json(...), loop)`를 호출하고 반환 Future를 버린다. `done_event`도 set만 되고 wait되지 않는다. 따라서 ChatService task가 송신 coroutine의 실제 완료보다 먼저 끝난다.
- Evidence:
  - `src/chitchat/api/routes/chat.py:525-570`에서 `done_event`/`result`를 만들지만 send Future를 저장·await·`result()`하지 않는다.
  - `:572-576`은 callback을 등록한 `start_user_turn()`만 await하고 `done_event.wait()` 또는 송신 drain을 하지 않는다.
  - `:446-457`은 `streaming_task`가 끝나면 즉시 다음 receive loop로 돌아가므로 pending send coroutine과 다음 turn의 frame이 경쟁한다.
  - no-network fake WebSocket의 `send_json()`이 50ms 지연되는 probe에서 `_stream_ai_response`는 `0.0s`에 반환했고 반환 시 송신 수는 `0`, 잠시 후에만 `['chunk','done']` 2개가 도착했다.
- Expected Basis: `spec.md §19.1.9`의 완료 이벤트 계약, 사용자 목표 2의 client consumption, `AI_AUDIT_DOC_STANDARD.md`의 observable same/next-turn effect.
- Actual: server task completion은 “client가 chunk/done/error를 받음”과 동치가 아니다. socket close/send failure가 Future에 저장되어도 상위 flow에서 관찰되지 않는다.
- Impact: done이 다음 턴 chunk보다 늦게 도착하거나, disconnect 시 pending send exception이 유실된다. frontend는 streaming state를 잘못 해제하거나 이전 response DOM에 다음 response를 붙일 수 있다. `done_event`와 error result가 존재하지만 실제 backpressure/recovery에는 사용되지 않는다.
- Suggested Action: WebSocket handler가 소유하는 bounded `asyncio.Queue`를 두고 producer callback은 queue에 넣으며, 단일 sender task가 `await send_json`을 순서대로 수행하게 한다. sender failure를 stream task에 전달하고 done/error publish 완료 전 task를 종료하지 않는다. queue overflow와 disconnect를 명시적으로 cancel/close 처리한다.
- Re-audit Method: 지연/예외/즉시 disconnect fake socket에서 callback 반환 시점, frame 순서, `send_json` exception propagation, next-turn 격리를 검증한다. 실제 local browser smoke에서는 각 user turn마다 chunk* → 정확히 하나의 done 또는 error가 오고, done 이후 다음 turn frame이 섞이지 않는지 확인한다.
- Confidence: High

### [A02-F005] VibeSmith Persona 9섹션 생성물이 부분 검증되고 runtime에서 손실됨

- Area: Vibe Fill Persona generation → canonical AIPersona → PromptService/DynamicState
- Severity: Major
- Status: Confirmed
- Summary: VibeSmith prompt와 `PersonaCard`는 9개 섹션(behavior rules, habits, emotional dynamics, memory policy, response rules, coherence report 등)을 정의하지만 parser는 `generation_summary`, `fixed_canon`, name만 요구한다. route는 일부 필드만 canonical columns로 flatten하고, PromptService는 `source_persona_json`을 읽지 않는다. 결과적으로 생성/편집 UI에서 성공하는 값 중 여러 섹션은 다음 응답 행동에 도달하지 않는다.
- Evidence:
  - `src/chitchat/domain/vibesmith_persona.py:374-412`는 9-section `PersonaCard`를 정의한다. `src/chitchat/domain/vibe_fill.py:40-160`의 system prompt도 `behavior_rules`, `emotional_dynamics`, `memory_policy`, `response_rules`, `coherence_report` 등을 출력하도록 요구한다.
  - `src/chitchat/domain/vibe_fill.py:230-245`의 `parse_vibe_response()`는 required sections를 `generation_summary`와 `fixed_canon`으로만 제한한다. minimal JSON `{generation_summary:{}, fixed_canon:{identity:{name:"M"}}}` probe가 `success=True`로 통과했다.
  - `src/chitchat/api/routes/personas.py:194-209`는 core/fixed/social/speech 일부만 `AIPersonaRow` columns로 저장한다. `behavior_rules`, `emotional_dynamics`, `memory_policy`, `coherence_report`, `habits.body_language/everyday`, fixed skills의 secondary/private/things_avoided 등은 mapping 대상이 아니다.
  - `src/chitchat/services/prompt_service.py:104-138`은 canonical row의 14개 문자열 column만 읽고 `source_persona_json`을 읽지 않는다. source-only sentinel probe에서 behavior/emotion/memory/coherence/body-language/everyday sentinel은 최종 system prompt에 모두 없었다.
  - generated social relationship 값도 live initialization으로 연결되지 않는다. `src/chitchat/services/post_turn_analyzer.py:114-120`은 `create_initial_state(char_id, session_id)`를 initial relationship 없이 호출하고, `src/chitchat/services/dynamic_state_engine.py:69-83`은 그 경우 기본 `RelationshipState()`(trust 30 등)를 만든다.
- Expected Basis: 사용자 목표 3·4, `spec.md:68`의 살아있는 기억/관계/감정 캐릭터 정의, `spec.md:325-350`의 9-section PersonaCard pipeline 및 `AI_AUDIT_DOC_STANDARD.md` `IMP-001`의 domain/UI/ship 레이어 정합성.
- Actual: DB에 원문 JSON이 보존되는 것과 생성 규칙이 다음 provider request에 소비되는 것은 분리되어 있다. 현재 implementation은 일부 flatten 값만 system prompt에 노출하며, 완전한 PersonaCard schema/행동 정책을 보장하지 않는다.
- Impact: 사용자가 생성·편집한 적응 행동 규칙, 감정 역학, 기억 저장/검색 우선순위, coherence 결과, 몸짓/일상 질감이 AI 응답의 원인이 되지 않는다. Vibe Fill은 “살아있는 캐릭터”의 입력을 만들지만 실제 RP는 고정 문자열과 generic DynamicState에 의존한다. 초기 social relationship도 static relationships JSON과 default live state가 충돌할 수 있다.
- Suggested Action: `parse_vibe_response()`에서 strict `PersonaCard`(또는 versioned equivalent)를 검증하고 field/byte limits를 적용한다. runtime canonical model에 필요한 9-section 정책을 저장·조회·prompt에 명시적으로 연결하고, `social_model.relationship_state`를 첫 DynamicState로 초기화한다. coherence report처럼 진단 전용인 섹션은 behavior input이 아님을 문서에 분리한다.
- Re-audit Method: 각 9-section에 서로 다른 sentinel/관계 초기값을 넣은 recorded Vibe response를 route→DB→PromptService→첫/둘째 turn으로 흘린다. 모든 intended behavior input이 captured `ChatCompletionRequest`에 나타나고, relationship initial values가 dynamic row/prompt에 일치하는지 확인한다. 필수 section 누락/타입 오류 fixture는 422/failed로 저장되지 않아야 한다.
- Confidence: High

### [A02-F006] Persona Vibe Fill의 `output_language` API 필드가 소비되지 않음

- Area: frontend Persona Vibe Fill → REST request → VibeFillService prompt
- Severity: Major
- Status: Confirmed
- Summary: Persona Vibe Fill request와 frontend는 per-request 언어를 보내지만 route가 service 호출에서 이 필드를 누락한다. service는 전역 `UserPreferences.vibe_output_language`만 읽으므로 modal에서 English를 선택해도 전역 설정이 다르면 선택이 반영되지 않는다.
- Evidence:
  - `src/chitchat/api/routes/personas.py:58-63`의 `VibeFillRequest`는 `output_language`를 선언한다.
  - `frontend/js/pages/personas.js:208-213`은 `output_language: ...vf-lang...`을 실제 POST body에 넣는다.
  - `src/chitchat/api/routes/personas.py:165-169`는 `generate_persona()`에 `vibe_text`, provider, model만 전달한다.
  - `src/chitchat/services/vibe_fill_service.py:110-116`은 전역 `UserPreferences.instance().vibe_output_language`로 system prompt를 만든다.
  - fake service capture probe에서 body `output_language="en"`이 유지되었지만 service kwargs에는 없었고 `forwarded False`였다.
- Expected Basis: 사용자 목표 3, `VibeFillRequest`와 UI의 명시적 field contract, Vibe system prompt의 `{output_language}` slot.
- Actual: request producer가 보낸 language는 route에서 폐기되고 다른 mutable singleton 설정이 실제 provider prompt를 결정한다.
- Impact: 사용자는 modal의 언어 선택과 다른 언어로 생성 결과를 받는다. 같은 API 호출도 전역 설정/다른 탭의 변경 순서에 따라 결과가 달라져 reproducibility와 user expectation이 깨진다.
- Suggested Action: explicit request language를 `Literal["ko","en"]`로 검증해 service에 전달하고, precedence를 request > persisted preference로 문서화한다. 또는 per-request field를 제거하고 modal이 persisted setting만 표시하도록 일관되게 수정한다. Lore/World endpoint에도 동일 정책을 적용한다.
- Re-audit Method: global preference `ko` + request `en`, reverse combination, invalid language fixture를 fake provider에서 검사해 captured system prompt가 기대 언어이고 invalid input은 422인지 확인한다.
- Confidence: High

### [A02-F007] Vibe Lore/World 출력의 개수·크기 제한과 저장 원자성이 없음

- Area: Provider-generated LoreEntry/WorldEntry → parser → REST persistence → prompt
- Severity: Major
- Status: Confirmed
- Summary: Prompt 문구는 최대 10개와 entry length를 요구하지만 parser가 응답 배열 개수, title/key/content 길이 및 전체 bytes를 제한하지 않는다. World chunk failure는 `success=True` partial result로 반환되고 route는 error를 버린 채 row를 개별 commit한다.
- Evidence:
  - `spec.md:330-346`과 `designs.md:620-624,663-673`은 Vibe pipeline, Lore 최대 10개, entry content 제한을 정의한다. 도메인 타입도 `spec.md:632-653`에서 title/content/key bounds를 정의한다.
  - `src/chitchat/domain/vibe_fill.py:406-448`와 `:693-739`는 모든 valid item을 계속 append하며 count/UTF-8 byte/title/content/key bound를 enforce하지 않는다. 11-item probes가 각각 `success=True, count=11`이었다.
  - `src/chitchat/services/vibe_fill_service.py:314-316` 및 `:483-493`은 provider delta를 full string으로 계속 누적하며 Vibe-specific output byte cap이 없다.
  - `:495-504`는 이전 World chunk가 있으면 `success=True`, partial entries와 error 문자열을 함께 반환한다. `src/chitchat/api/routes/profiles.py:720-738` 및 `:781-797`은 `result.error`를 검사하지 않고 entries를 순차 `save_*_entry()`한다.
  - `src/chitchat/db/repositories.py`의 각 entry upsert는 독립 commit이며 entry title uniqueness/idempotency key가 없다. retry 또는 DB failure 중간에는 일부 row만 남는다.
- Expected Basis: 사용자 목표 2·3의 provider output validation/storage, `spec.md §5.4/§8.2`, Vibe Fill 최대 10개와 entry content contract, `AI_AUDIT_DOC_STANDARD.md` data-integrity invariant.
- Actual: untrusted/buggy provider output이 prompt에 명시된 제한과 무관하게 fan-out되고, partial World result는 HTTP 성공처럼 보일 수 있다. DB 저장 실패 시 이미 저장된 앞 항목을 자동 rollback하지 않는다.
- Impact: DB/prompt cost가 응답 크기에 따라 커지고, oversized content가 후속 context allocation을 압박한다. client가 200 list를 받았지만 일부 chunk가 실패했음을 알지 못하거나, retry에서 duplicate lore/world entries가 누적될 수 있다.
- Suggested Action: parser 결과를 strict bounded Pydantic output으로 변환하고 item count/field UTF-8 bytes/keys/duplicates를 검증한다. generation batch를 staging/단일 transaction으로 저장하며 `partial`/`failed` status와 error를 response에 보존한다. stable request/idempotency key와 generated batch ID를 두어 retry 중복을 막는다.
- Re-audit Method: 0/1/10/11/huge entries, oversized fields, duplicate titles, chunk-2 failure, save-2 failure, retry-after-timeout fixtures를 실행한다. API status/error와 DB가 all-old 또는 complete-new인지, prompt에 bounded entries만 도달하는지 확인한다.
- Confidence: High

### [A02-F008] TurnResult/UoW가 session/message attribution을 묶지 않아 cross-session 결과를 commit함

- Area: post-turn transaction, relational integrity, Inspector attribution
- Severity: Major
- Status: Confirmed
- Summary: `TurnResultRow`는 session FK와 두 message FK를 각각 보유하지만 `(session_id, message_id)` composite 관계가 없다. UoW는 duplicate/scene revision만 검사하고 message가 같은 session인지, next scene/dynamic update가 target session인지 확인하지 않는다.
- Evidence:
  - `src/chitchat/db/models.py:379-403`의 TurnResult schema는 `session_id`, `user_message_id`, `assistant_message_id`를 별도 FK로 선언하며 같은-session composite FK/check가 없다.
  - `src/chitchat/db/repositories.py:697-729`는 assistant/user duplicate와 `turn_result.session_id`의 SceneState만 조회한 뒤 row를 만든다. message row의 `session_id`를 조회·비교하지 않는다.
  - `:732-748`은 `next_scene_state.session_id`를 `turn_result.session_id`와 비교하지 않고 target session revision을 갱신한다. `:754-760`은 `DynamicCharacterState.session_id`가 turn session과 같은지 검증하지 않는다.
  - FK-enabled in-memory probe에서 s1의 `TurnResult`에 s2의 user/assistant message IDs를 넣어도 `cross_session_turn_result_committed True`가 되었고 저장 row의 session은 s1, 두 message의 실제 session은 s2였다.
- Expected Basis: `spec.md §19.2.1-§19.2.2` canonical identity/attribution, `spec.md §19.1.8` storage contract, 사용자 목표 1·2의 data integrity.
- Actual: FK 존재만으로는 관계의 same-session 불변조건을 보호하지 못한다. 내부 analyzer가 정상 호출될 때 우연히 일치하지만 transaction boundary 자체가 이를 보장하지 않는다.
- Impact: Turn Inspector가 다른 세션의 대화에 분석 결과를 귀속할 수 있고, 잘못된 SceneState/DynamicState가 갱신될 수 있다. 향후 retry/replay/import 또는 다른 내부 caller가 이 경계를 통과하면 데이터 오염이 durable해진다.
- Suggested Action: `(session_id, id)` composite FK를 message/scene/dynamic 관련 schema에 추가하거나 transaction 시작 시 모든 referenced row의 session/character allowlist를 명시 검증한다. `next_scene_state.session_id`, `ds_update.session_id`, character가 ChatProfile allowlist인지도 fail-closed한다.
- Re-audit Method: same-session valid, cross-session user, cross-session assistant, mixed pair, wrong scene session, wrong dynamic session/character fixture를 FK-enabled DB에서 실행하고 실패 시 TurnResult/Scene/Dynamic 모두 0 row/0 update인지 확인한다.
- Confidence: High

### [A02-F009] 초기 DynamicState 및 키워드 fallback이 실제 turn recovery 경로에 연결되지 않음

- Area: post-turn analyzer → DynamicState persistence → next prompt/recovery
- Severity: Major
- Status: Confirmed
- Summary: analyzer가 row가 없을 때 initial state를 메모리에서 만들지만 character update가 없으면 UoW에 전달하지 않는다. 따라서 순수 대화 첫 turn에는 DynamicState가 저장되지 않아 다음 prompt에 dynamic block이 없다. 분석 실패 시에도 선언된 `_keyword_fallback_analysis()`는 호출되지 않고 `_fallback_result()`가 항상 빈 updates를 반환한다.
- Evidence:
  - `src/chitchat/services/post_turn_analyzer.py:112-120`은 missing row에 `create_initial_state()`를 호출한다. 그러나 no-change/failed 결과에는 update가 없고, `:326-345` `_fallback_result()`는 `return turn_result, None, []`로 끝난다.
  - `src/chitchat/services/chat_service.py:421-424`는 analyzer 결과를 받고 `:480-485`에서 전달된 `updated_states`만 UoW에 적용한다. no-change면 initial state row가 생성되지 않는다.
  - `src/chitchat/services/prompt_service.py:140-151`은 이미 저장된 `get_by_character_session()` row만 prompt에 추가한다.
  - `rg -n "_keyword_fallback_analysis|create_initial_state\(" src/chitchat/services src/chitchat/api tests` 결과는 fallback 함수 정의(`post_turn_analyzer.py:347`, `chat_service.py:544`) 외에 호출이 없고, `create_initial_state` production caller는 analyzer의 `:119`뿐이다.
  - fake provider로 no-change JSON을 반환하는 full local turn probe에서 `turn_results 1`은 저장됐지만 `dynamic_row_after_no_change None`이었다.
- Expected Basis: `spec.md §19.2.1`의 per-character live state, `§19.1.7`의 failed/fallback transition, `§19.1.11 TR-SC07/TR-SC09`, 사용자 목표 1·4.
- Actual: SceneState/TurnResult는 연결되지만 DynamicState는 실제 변화가 있을 때만 생기며, 실패 recovery는 no-change로만 정규화된다. 선언된 fallback 기능이 producer→consumer 경로에 없다.
- Impact: 첫 순수 대화와 분석 실패 turn에서 관계/감정/기억 continuity가 다음 provider prompt에 도달하지 않는다. provider 후처리 장애가 발생하면 최소한의 기존 키워드 기반 관계 변화도 보존되지 않아 “살아있는” RP가 일반 정적 chat으로 퇴행한다.
- Suggested Action: 세션 생성 또는 첫 turn에서 각 ChatProfile AI persona의 canonical initial DynamicState를 저장하고, no-change에서도 “initialization only” semantics를 명시한다. analyzer failure path에서 user/assistant text를 bounded keyword fallback에 전달해 `dynamic_state_mode="keyword_fallback"`인 candidate를 같은 transaction에 넣는다. fallback 실패도 durable error로 남긴다.
- Re-audit Method: no-change first turn, keyword hit on invalid JSON/timeout, no keyword failure, two-persona first turn fixture를 실행한다. row/version/turn_count, next prompt dynamic block, TurnResult mode와 scene immutability가 계약대로 일치하는지 확인한다.
- Confidence: High

### [A02-F010] Model capability의 `supports_json_mode`가 raw capability와 무관하게 과대보고됨

- Area: Provider model discovery/capability normalization
- Severity: Minor
- Status: Confirmed
- Summary: OpenRouter mapper는 raw `supported_parameters`가 비어 있어도 `supports_json_mode=True`를 반환하고, Gemini mapper는 `generateContent` method 존재만으로 JSON mode를 true로 설정한다. 현재 이 flag를 소비하는 runtime/UI는 없지만 capability API 자체가 사실과 다른 계약을 제공한다.
- Evidence:
  - `src/chitchat/providers/capability_mapper.py:58-68`의 Gemini mapping은 `"generateContent" in supported_generation_methods`를 JSON mode 근거로 사용한다.
  - `:115-125`의 OpenRouter mapping은 raw에 JSON/response-format signal이 없어도 `supports_json_mode=True`로 고정한다.
  - probe `map_openrouter_model({"id":"x","supported_parameters":[]})` 결과는 `supports_json_mode=True`; Gemini generateContent-only probe도 true였다.
  - `rg -n "supports_json_mode|response_mime|json_mode|response_format" src frontend tests spec.md`에서 production consumer는 mapper/cache뿐이며 실제 request construction은 이 flag를 확인하지 않는다.
- Expected Basis: `spec.md §8.1/§10.2` capability normalization과 model discovery 목표. OpenRouter sample `spec.md:1217`은 JSON mode false 사례를 명시한다.
- Actual: capability producer가 provider raw metadata의 구조화 출력 지원을 판정하지 않고 true를 내보내며, consumer가 없어 현재 behavior effect도 없다.
- Impact: 향후 UI/Analyzer가 이 flag를 신뢰하면 unsupported JSON response option을 보내 provider error 또는 fallback을 유발한다. 현재는 orphan capability라 직접 response 효과는 관찰되지 않는다.
- Suggested Action: provider별 명시적 raw signal(`response_format`/response schema 지원 등)이 있을 때만 true로 map하고, 불명확하면 false/unknown으로 표현한다. 실제 request builder가 flag를 소비할 때 unsupported mode를 보내지 않도록 test한다.
- Re-audit Method: raw capability fixtures with/without explicit structured-output support를 map→cache→request path까지 통과시켜 flag와 provider payload가 일치하는지 확인한다.
- Confidence: High

## 6. Uncertainties and Clarifications Needed

1. `GET /api/sessions/{id}/dynamic-state`의 product contract가 여러 AI persona를 모두 반환해야 하는지, “primary character 하나”만 표시하는지 명시되어 있지 않다. 현재 `DynamicStateRepository.get_by_session()`은 `.first()`만 반환하고(`repositories.py:854-860`), ChatProfile/Analyzer/PromptService는 복수 캐릭터를 지원한다. per-character live state가 목표라면 이는 별도 Major gap이다.
2. 위 dynamic-state API와 frontend consumer는 한 row만 표시한다(`routes/chat.py:245-295`, `chat_composer.js`의 `refreshDynamicState`). AIPersona 복수 선택이 실제 UI에서 모두 관찰되어야 하는지 spec에 response shape/selector를 확정해야 한다.
3. `settings.py`의 `streaming_enabled`는 UI에 “현재 설정 저장만 가능”이라고 명시되어 있어 v1 동작 결함으로 승격하지 않았다. `default_provider_id`도 저장되지만 Model/Chat/Vibe forms의 canonical provider 선택으로 소비되지 않는다. 다음 제품 계약에서 settings가 실행 behavior를 바꾸는지 결정해야 한다.
4. `ProviderProfile.enabled`는 생성 API에서 항상 `1`로 저장되고 disabled row를 만드는 public UI 경로가 없다. 그러나 legacy/import/direct DB row에서는 disabled state가 가능하고, F001은 그 runtime safety boundary를 기준으로 판정했다.
5. OpenRouter/LM Studio `follow_redirects=False`와 loopback/official URL validation은 source-level로 확인했으나 실제 redirecting local server/provider, DNS rebinding, proxy topology는 실행하지 않았다. 실제 external egress proof로 승격하지 않는다.

## 7. Perspective Decision

- Proven local flow (source + deterministic tests/probes):
  - app lifespan wires RepositoryRegistry, ProviderRegistry, KeyStore and services;
  - OpenRouter/LM Studio adapters use async HTTP with redirects disabled and normalized chunk objects;
  - Gemini blocking SDK calls are moved off the event loop for non-streaming/list paths;
  - assistant persistence precedes post-turn state transaction, scene revision and dynamic CAS exist;
  - prompt assembly consumes enabled canonical persona columns, selected world entries, matched lore entries, bounded recent history, SceneState and existing DynamicState;
  - local tests cover parser/capability/domain/transaction primitives and all 280 tests pass.
- Not proven: any real provider integration, real external stream behavior, packaged runtime, browser end-to-end WS ordering, or full living/adventure mechanics beyond text turn + bounded scene/relationship continuity.
- Gate decision for this perspective: `HOLD`.
- Rationale: A02-F001 through A02-F009 contain confirmed Major API/runtime/data-integrity or behavior-causality breaks. Passing deterministic unit tests does not close the missing external integration evidence, and no PASS-family decision is warranted for the full user goals.
- Narrow qualified statement: within the tested local primitives, prompt/scene/repository components are present and partially connected; the project cannot currently prove that every accepted API/Vibe output is validated, durably stored atomically, consumed by the intended next-turn behavior, and reliably delivered to the frontend.

## 8. Recommended Re-audit Order

1. Re-audit A02-F001 with invalid capability/reference fixtures and captured request context/max settings.
2. Re-audit A02-F002 and A02-F008 with failure-injection and cross-session transaction matrices.
3. Re-audit A02-F003/A02-F004 with blocking/slow/exceptional provider and WebSocket transport fakes.
4. Re-audit A02-F005/A02-F006/A02-F007 using recorded Vibe responses, all-section sentinels, language precedence, bounds, partial failure and retry cases.
5. Re-audit A02-F009 with no-change/fallback/first-turn/multi-character prompt fixtures.
6. Only after local gates pass, run separately authorized local LM Studio and external-provider/manual browser/package evidence. Keep real-provider proof distinct from mock proof.

## 9. Coder Handoff

`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/sub_audit_02_api_runtime.md`를 먼저 읽고, 각 A02 finding을 프로젝트 문서와 실제 코드에 대조하여 검증한 뒤 우선순위대로 수정하세요. 계약 변경이 필요하면 관련 문서를 먼저 갱신하고, 수정 후 결정적 테스트·실패 주입·빌드 및 필요한 runtime/browser evidence를 기록하세요. 외부 provider 호출은 별도 승인 없이 수행하지 마세요.
