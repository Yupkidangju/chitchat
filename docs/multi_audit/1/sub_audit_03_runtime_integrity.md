# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: 1
- Perspective: 독립 관점 A03 — 빌드·테스트·런타임·아키텍처·데이터 무결성
- User Goal: RP 턴에서 행위·캐릭터·장면·동적 상태·로어/월드·대화 계층이 양방향으로 연결되고, 방향에 맞는 최소 컨텍스트가 조립되며, 턴 수와 무관한 상한·폐기 규칙으로 연속성이 유지되는지 검증
- Audit Basis: Standard-backed
- Standard Path: `/mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md`
- Report Contract: `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Audited Tree: `/mnt/Projects_SSD/python/chitchat`의 현재 working tree

## 2. Assigned Scope

다음 실행·호출·저장 경로를 독립적으로 추적했다.

- `ChatService.create_session()` 및 WebSocket의 사용자 메시지 저장
- `ChatService.start_stream()`의 prompt 조립, Provider 스트리밍, assistant 저장
- `PostTurnAnalyzer`의 SceneState/DynamicState 로드, 구조화 분석, fallback
- `RepositoryRegistry.apply_post_turn_result()`의 TurnResult/SceneState/DynamicState/Memory 트랜잭션
- 다음 턴의 `PromptService`/`assemble_prompt()` 입력과 history/lore/world/state 제한
- ORM 모델, Alembic migration, FK/unique/index, 삭제·복구 경로
- WebSocket cancel/disconnect, 동시 send, retry/idempotency, timeout 경계
- 관련 unit/smoke/migration 테스트, ruff, mypy 및 안전한 read-only runtime probe

## 3. Excluded and Uninspected Scope

- `docs/multi_audit/**`의 다른 보고서 및 root `audit_report_*.md`: 다른 감사 결론을 오염시키지 않기 위해 읽지 않음
- `.git`, dependency/cache/build/generated/vendor 트리
- 외부 Provider 실자격증명 호출, 실제 배포·패키징, 브라우저 수동 조작, 운영 데이터 변경
- LM Studio 연결 테스트와 CORS `TestClient` hang은 외부/실행환경 의존 경계로 관찰만 했으며 실제 Provider 품질 판정으로 사용하지 않음
- 프로젝트 외부 파일은 수정하지 않았고, 지정된 이 보고서만 생성 대상으로 삼음

## 4. Evidence Examined

### 권위 문서 및 계약

- `spec.md:306-312, 979-1090, 1487-1532, 1603-1730`
- `DESIGN_DECISIONS.md:493-518, 549-574, 878-940`
- `BUILD_GUIDE.md:389-440`
- `audit_roadmap.md:581-826`
- `implementation_summary.md:143-214, 234-248`
- `README.md:42-56`
- `AI_AUDIT_DOC_STANDARD.md:642-700, 870-890`

### 구현 및 데이터 경계

- `src/chitchat/domain/ids.py`
- `src/chitchat/domain/scene.py`, `dynamic_state.py`, `prompt_assembler.py`, `prompt_blocks.py`
- `src/chitchat/services/chat_service.py`, `prompt_service.py`, `post_turn_analyzer.py`, `dynamic_state_engine.py`
- `src/chitchat/db/models.py`, `repositories.py`, `engine.py`, `migrations.py`
- `src/chitchat/api/routes/chat.py`, `routes/personas.py`, `routes/profiles.py`
- `src/chitchat/providers/gemini_provider.py`, `openrouter_provider.py`, `lmstudio_provider.py`
- `frontend/js/pages/chat_profiles.js`, `chat_session.js`, `chat_composer.js`
- `alembic/versions/947fb5f9abf0_add_vibesmith_persona_and_dynamic_state_.py`
- `alembic/versions/a1c6a13881f4_create_scene_states_and_turn_results.py`

### 테스트·명령 증거

- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider --collect-only -q`: 232 tests collected; v1.2 전용 scene/turn/post-turn 테스트 파일은 존재하지 않음
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider -q`: 약 120초 동안 출력 없이 완료되지 않아 중단
- `PYTHONDONTWRITEBYTECODE=1 timeout 30s .venv/bin/python -m pytest -p no:cacheprovider -q --ignore=tests/test_cors.py -k 'not multiprocessing_concurrency and not no_api_key_still_works'`: 218 passed, 2 deselected
- `tests/test_secret_storage_policy.py`: 14 passed, `test_multiprocessing_concurrency`는 sandbox의 `forkserver` UNIX socket `PermissionError`로 실패
- `tests/test_provider_connection.py::TestLMStudioConnection`: 10초 timeout; `tests/test_cors.py`: 첫 허용-origin 요청에서 12초 timeout
- `.venv/bin/ruff check --no-cache src tests`: `All checks passed!`
- `.venv/bin/mypy --no-incremental src/chitchat`: `Success: no issues found in 53 source files`
- read-only probe: `new_id('scene')` → `ValueError: ID prefix는 반드시 언더스코어('_')로 끝나야 한다`
- read-only probe: 새 세션 직후 `repos.scene_states.get_by_session_id()` → `None`
- read-only probe: `PromptService`가 `assemble_prompt()`에 전달한 kwargs에 `dynamic_state_text`가 없음
- read-only probe: worldbook 24,000자, context budget 4,096 → `total_tokens=6002`, `history_count=0`, `truncated_count=1`
- read-only probe: dynamic state memory/event 각 0/10/100개 → analyzer prompt 3,392/8,086/50,476자
- read-only probe: 동일 content가 잘린 history의 최신 user message에 대해 emitted role이 `assistant`
- read-only probe: `SceneStatePatch(characters_entered=['pc_not_in_chat_profile'])`가 `accepted=True`
- read-only probe: 후처리 UoW 예외 주입 시 `_post_turn_process()`가 `('failed', 1)`을 반환하지만 `turn_results.upsert` 호출 수는 0
- read-only probe: production SQLite FK가 켜진 엔진에서 `DynamicStateRow(character_id='ai_1', ...)` insert → `sqlite3.IntegrityError: FOREIGN KEY constraint failed`
- read-only probe: turn result와 message가 있는 세션의 service delete → `sqlite3.IntegrityError: FOREIGN KEY constraint failed`
- read-only probe: `Base.metadata.create_all()` 후 `turn_results`를 제거하고 `run_migrations()` 실행 → `scene_states=True, turn_results=False, alembic_version=True`
- installed SDK read-only probe: `google.genai.Models.generate_content_stream`는 coroutine/async-generator가 아님 (`False`, `False`)

## 5. Findings

### [A03-F001] 새 세션의 SceneState 초기화가 없고 lazy 경로의 ID prefix가 계약과 충돌함

- Pass: Debug / Runtime / Data Integrity
- Pattern: DBG-001, ARCH-001
- Area: session creation, scene lifecycle, first-turn persistence
- Severity: Major
- Status: Confirmed
- Summary: 세션 생성 직후 SceneState를 만들지 않으며, 첫 후처리의 보정 생성 경로는 항상 invalid prefix를 사용한다.
- Evidence: `src/chitchat/services/chat_service.py:62-70`은 ChatSessionRow만 저장한다. `src/chitchat/services/post_turn_analyzer.py:49-76`은 SceneState가 없을 때 `new_id("scene")`를 호출한다. `src/chitchat/domain/ids.py:15-30`은 underscore로 끝나지 않는 prefix를 거부한다. `src/chitchat/api/routes/chat.py:245-257`은 SceneState가 없으면 404를 반환한다. Probe에서 새 세션 직후 scene row가 `None`이고 `new_id('scene')`가 `ValueError`였다.
- Expected Basis: `spec.md:1503-1508,1529-1531,1730`, `BUILD_GUIDE.md:393-415`는 세션 생성 시 revision 1 SceneState가 존재하고 즉시 조회되어야 한다고 명시한다.
- Actual: 첫 턴에서 analyzer의 lazy 생성은 분석 try 블록(`post_turn_analyzer.py:167` 이후) 밖에서 예외가 나며, `ChatService._post_turn_process()`가 `chat_service.py:380-383`에서 실패를 흡수한다. 새 세션은 SceneState/정상 TurnResult 없이 완료 payload를 받을 수 있다.
- Impact: 첫 턴부터 장면 연속성과 revision 기준이 끊기고, 첫 prompt에는 최신 SceneState가 없다. 실패가 UI 완료 상태와 분리되어 원인 추적도 어렵다.
- Suggested Action: 세션 생성과 기본 SceneState 생성의 transaction 경계를 하나로 만들고, lazy backfill을 제거하거나 유효한 `scene_` ID와 명시적 복구 정책을 사용한다. 세션 생성 직후 GET, 첫 턴 성공/실패 회귀 테스트를 추가한다.
- Re-audit Method: fresh DB에서 session POST 직후 scene row/revision 1을 확인하고, 첫 streaming/post-turn의 TurnResult·scene·done payload를 함께 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: migration backfill은 기존 세션에만 적용되므로 신규 세션 경로의 대체가 아니다.

### [A03-F002] 현재 UI가 선택한 PersonaCard ID를 Prompt/Analyzer가 AIPersona 조회로 버림

- Pass: Implementation / Runtime / Data Integrity
- Pattern: IMP-001, ARCH-002
- Area: character identity namespace, profile-to-prompt wiring
- Severity: Major
- Status: Confirmed
- Summary: UI/API의 실제 persona ID namespace(`pc_`)와 prompt/analyzer 조회 namespace(`ai_`)가 다르다.
- Evidence: `src/chitchat/api/routes/personas.py:80-98,168-184`는 `/personas`에서 `PersonaCardRow`를 읽고 `pc_` ID를 저장한다. `frontend/js/pages/chat_profiles.js:94-110,173-180`은 `/personas` 결과 ID를 `ai_persona_ids`에 넣는다. 반면 `src/chitchat/services/prompt_service.py:100-135`는 해당 값을 `repos.ai_personas.get_by_id()`로만 해석하고, `post_turn_analyzer.py:83-101`도 같은 조회를 한다. Probe에서 `pc_1` profile ID의 `ai_persona_text`는 `None`이었다. `src/chitchat/db/models.py:302-315`의 DynamicState FK는 `persona_cards.id`이고, legacy `ProfileService.save_ai_persona()`는 `ai_` ID를 생성한다(`profile_service.py:109-110`).
- Expected Basis: 제품 정의 `spec.md:68,289-314`와 DD-16(`DESIGN_DECISIONS.md:501-516`)은 동적 PersonaCard가 대화 prompt에 연결되어야 한다. ChatProfile 계약은 `spec.md:670-678`의 선택 캐릭터를 실제 prompt에 반영해야 한다.
- Actual: 현재 UI 경로에서는 AI persona 텍스트와 analyzer 대상 이름이 비어 `PostTurnAnalyzer`가 기본 이름 `캐릭터`를 사용한다. 반대로 legacy AIPersona ID를 직접 넣으면 production FK가 켜진 DynamicState insert가 `FOREIGN KEY constraint failed`로 거부된다(Probe).
- Impact: 캐릭터의 정적 canon/행동 규칙이 생성 요청에 전달되지 않고, 동적 상태와 캐릭터가 서로 다른 객체를 가리킨다. legacy 경로는 후처리 상태 저장 자체가 실패한다.
- Suggested Action: PersonaCard와 AIPersona 중 canonical 캐릭터 모델/ID namespace를 명세로 확정하고, API·frontend·ChatProfile·PromptService·Analyzer·FK·migration을 한 identity adapter 또는 단일 모델로 정렬한다. 실제 UI ID로 prompt/후처리/저장 end-to-end 테스트를 추가한다.
- Re-audit Method: UI가 만든 profile을 동일 ID로 PromptService와 PostTurnAnalyzer가 해석하는지, production FK ON DB에서 한 턴의 state 저장까지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 두 모델이 공존하므로 canonical 선택은 별도 명세 clarification이 필요하다.

### [A03-F003] 저장된 DynamicState가 다음 assistant prompt에 전달되지 않음

- Pass: Runtime / Architecture
- Pattern: ARCH-002, IMP-003
- Area: dynamic state → next-turn prompt propagation
- Severity: Major
- Status: Confirmed
- Summary: 동적 관계·감정·기억을 생성하는 함수는 있으나 실제 ChatService→PromptService→Assembler 호출 경로에서 사용되지 않는다.
- Evidence: `src/chitchat/services/dynamic_state_engine.py:189-242`는 `build_dynamic_prompt_block()`을 제공하고 `src/chitchat/domain/prompt_assembler.py:36-83`은 `dynamic_state_text`를 지원한다. 그러나 `src/chitchat/services/prompt_service.py:51-181`에는 DynamicState 조회/`build_dynamic_prompt_block` 호출/`dynamic_state_text` 전달이 없다. `src/chitchat/services/chat_service.py:247-256`은 PromptService만 호출한다. Probe에서 assembler kwargs에 `dynamic_state_text`가 없고 `rg` call-site 검색 결과 호출부도 없었다.
- Expected Basis: `spec.md:306-312`, `DESIGN_DECISIONS.md:501-516`은 매 턴 동적 상태 갱신 후 다음 prompt에 주입하도록 정의한다. 이는 사용자 목표 C1/C2/C4의 양방향 전파 조건이다.
- Actual: post-turn에서 `PostTurnAnalyzer`가 상태를 만들고 `apply_post_turn_result()`가 저장해도 다음 assistant 생성에는 SceneState 일부만 들어간다(`prompt_service.py:56-81`).
- Impact: trust/familiarity/emotion/memory가 UI Inspector에는 보일 수 있지만 캐릭터 행동을 바꾸지 않는다. “살아있는 RP”의 핵심 역방향 영향이 단절된다.
- Suggested Action: 선택된 캐릭터별 최신 DynamicState를 PromptService의 명시적 입력으로 연결하고, 제한된 요약/최근 memory·event만 prompt budget 안에 삽입한다. prompt snapshot에 실제 상태 projection/version을 남기고 state-change→next-request integration test를 추가한다.
- Re-audit Method: 한 턴에서 trust/emotion을 바꾼 mock analyzer 결과를 저장한 뒤 다음 Provider request의 system block에 정확한 projection이 포함되는지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 현재 미연결은 상태 컨텍스트 폭주를 직접 만들지는 않지만 C1/C4를 실패시키며, 연결 시 F004/F005의 상한 정책이 선행되어야 한다.

### [A03-F004] 고정 블록과 현재 입력이 context budget을 우회하여 초과 prompt를 생성함

- Pass: Runtime / Debug
- Pattern: DBG-002, TEST-001
- Area: prompt budget enforcement, worldbook/current-input selection
- Severity: Major
- Status: Confirmed
- Summary: history만 잔여 예산으로 자르고 system/persona/world/lore/current는 무조건 삽입하여 총 prompt가 budget보다 커질 수 있다.
- Evidence: `src/chitchat/services/prompt_service.py:137-144`는 모든 enabled world entry를 block으로 만든다. `src/chitchat/domain/prompt_assembler.py:68-97,123-138`은 고정 block을 전부 넣고 history만 자르며 `total_tokens`를 계산할 뿐 초과를 거부/축약하지 않는다. `spec.md:990-995`의 `WORLD_ENTRY_MAX_INSERT_TOKENS=5000`도 호출되지 않는다. `SendMessageRequest`는 `chat.py:84-87`에서 max 길이가 없고 WebSocket은 `chat.py:407-418`에서 해당 schema를 우회한다. Probe에서 24,000자 worldbook 하나와 budget 4,096으로 `total_tokens=6002`가 생성되었다.
- Expected Basis: `spec.md:979-995,1067-1089`, implementation summary `implementation_summary.md:209-214,238-244`의 context 상한 및 world 최대 삽입 토큰, 사용자 목표 C2/C3.
- Actual: budget 초과 시에도 Provider request가 생성되고, 기록에는 history가 잘렸다는 사실만 남는다. 현재 입력과 worldbook은 잘리지 않는다.
- Impact: 큰 worldbook 또는 사용자 입력 하나로 Provider context limit을 넘거나 history를 전부 제거해 방향성 있는 최신 대화가 사라진다. 턴 수와 설정 크기에 따른 폭주가 deterministic하게 가능하다.
- Suggested Action: component별 hard cap과 우선순위/폐기 규칙을 정의하고 고정 block도 동일 budget allocator를 통과시킨다. current input에 API/WebSocket 공통 입력 상한을 적용하고 초과/축약을 snapshot에 기록한다.
- Re-audit Method: world/lore/persona/current 조합을 최대·초과 fixture로 넣어 `total_tokens <= effective_budget`와 필수 current input 보존을 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: lorebook만 12개/3,000토큰 제한이 있어 전체 prompt 상한을 보장하지 않는다.

### [A03-F005] DynamicState와 후처리 분석 입력에 턴 독립적 크기·수명 상한이 없음

- Pass: Runtime / Data Integrity
- Pattern: DBG-002, TEST-001
- Area: memory/event retention, analyzer context lifecycle
- Severity: Major
- Status: Confirmed
- Summary: memory/event는 append-only list이고 analyzer는 첫 상태 전체 JSON을 직렬화하여 매 턴 입력한다. 최근 항목만 제한하는 builder는 실제 경로에 연결되지 않았다.
- Evidence: `src/chitchat/domain/dynamic_state.py:87-109`의 memories/events에 max length가 없다. `dynamic_state_engine.py:84-140`은 매 호출마다 append한다. `post_turn_analyzer.py:124-132`는 DB의 전체 message row를 읽은 뒤 마지막 10개 content를 길이 제한 없이 붙이고, `post_turn_analyzer.py:308-333`은 `dynamic_states[0].model_dump_json()` 전체를 분석 prompt에 넣는다. `build_dynamic_prompt_block()`의 최근 memory 5개/event 3개 cap(`dynamic_state_engine.py:228-240`)은 호출부가 없다. Probe에서 각 memory/event가 0/10/100개일 때 analyzer prompt가 3,392/8,086/50,476자로 증가했다.
- Expected Basis: 사용자 목표 C3/C4와 공통 감사 계약의 history/event/lore/state 입력에 대한 턴 독립 상한·폐기 규칙 요구. `spec.md:306-312`는 상태가 다음 턴에 반영되는 만큼 compact한 최신 projection을 요구한다.
- Actual: AI/fallback이 매 턴 memory/event를 추가하고, no TTL/compaction/중복 제거/archival projection이 없다. Scene `active_events`는 최대 32개지만 명시적 resolve 없이는 영구 잔류한다(`scene.py:98-106`); PromptService는 전부 삽입한다(`prompt_service.py:75-76`).
- Impact: 장기 RP에서 analyzer 호출 context, serialization 비용, 저장 blob이 턴 수에 따라 계속 커지고 사장 event가 재주입된다. event가 32개에 도달하면 새 patch가 실패하여 오래된 event만 남을 수도 있다.
- Suggested Action: state를 bounded current projection과 append-only archive로 분리하고 memory/event 각각의 개수·문자·TTL·resolve/dedup 정책을 동결한다. analyzer 입력은 projection/최근 관련 항목만 사용하고, 폐기·압축 결과와 원본 ID를 기록한다.
- Re-audit Method: 1/100/1000턴 fixture와 반복 event를 replay하여 analyzer prompt/blob 크기가 상한에 수렴하고 resolve/expiry 후 재유입되지 않는지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 현재 DynamicState를 main prompt에 넣지 않는 F003 상태에서도 analyzer 자체가 성장하므로 별도 blocker다.

### [A03-F006] TurnResult의 사실·복선·플레이어 commitment가 다음 컨텍스트의 권위 상태로 승격되지 않음

- Pass: Runtime / Continuity
- Pattern: IMP-003, DBG-002
- Area: TurnResult projection, unresolved hooks/facts continuity
- Severity: Major
- Status: Confirmed
- Summary: 후처리 결과의 의미 필드는 DB에 append-only JSON으로만 저장되고 PromptService는 이를 읽지 않는다.
- Evidence: `post_turn_analyzer.py:269-285,438-453`는 `player_commitments`, `npc_actions`, `established_facts`, `unresolved_hooks`를 TurnResult에 생성한다. `repositories.py:558-569`는 result_json만 저장하고 SceneState에는 `next_scene_state`만 반영한다. `prompt_service.py:56-81,168-181`은 SceneState와 profile/lore/world/history만 조립하며 `turn_results` 조회가 없다. `rg`에서 다음 prompt 경로의 `turn_results` 호출도 확인되지 않았다.
- Expected Basis: 사용자 목표 C4의 “장면·캐릭터·미해결 훅·플레이어 주도권 보존” 및 공통 감사 계약. `spec.md:1640-1648`은 이 필드를 의미 있는 agency/fact/hook 기록으로 정의한다.
- Actual: Scene patch로 표현된 location/events/flags만 최신 snapshot에 남고, facts/hooks/commitments는 raw history가 잘리면 prompt에서 사라진다. spec은 이 필드를 record-only로 둘지 next-context projection으로 만들지 완전히 규정하지 않는다.
- Impact: 오래된 대화가 trimming된 후 미해결 복선과 플레이어가 실제로 확정한 행동이 소실되거나 NPC 주장과 확정 사실이 일관되게 유지되지 않는다.
- Suggested Action: record archive와 별도로 bounded active-fact/hook/player-commitment projection 및 resolve/expiry 규칙을 명세화하고 PromptService에 선택적으로 주입한다. raw TurnResult 전체를 반복 주입하지 말고 snapshot/version으로 추적한다.
- Re-audit Method: history를 의도적으로 잘라낸 뒤 active hook/fact/commitment가 보존되고 resolve된 항목은 재주입되지 않는 fixture를 검증한다.
- Owner: Architect / Coder / Human (contract decision)
- Confidence: High
- Notes: 이 finding의 projection 범위는 현재 spec clarification이 필요하지만, 현 구현에 그 경로가 없다는 사실은 확인됨.

### [A03-F007] 다중 캐릭터 후처리가 첫 상태만 분석하고 동일 변경을 모든 캐릭터에 적용함

- Pass: Runtime / Data Integrity
- Pattern: IMP-003, ARCH-002
- Area: multi-character state routing
- Severity: Major
- Status: Confirmed
- Summary: ChatProfile의 여러 캐릭터를 각각 분석하지 않고 첫 state만 LLM에 보내며, 응답 하나를 모든 state에 복사 적용한다.
- Evidence: `post_turn_analyzer.py:82-101`은 모든 persona ID를 로드하지만 `primary_char_name=character_names[0]`만 사용한다. `post_turn_analyzer.py:308-320`은 `dynamic_states[0]`만 JSON으로 prompt에 넣는다. 이어 `post_turn_analyzer.py:195-237`은 하나의 `character_updates`를 dynamic_states 전체에 동일 적용한다. `chat.py:195-207`의 dynamic-state GET도 `get_by_session()` 첫 row만 반환한다. ChatProfile은 다중 선택 UI를 제공한다(`frontend/js/pages/chat_profiles.js:94-110,136-145,173-180`; `spec.md:674-676`).
- Expected Basis: 다중 캐릭터 선택 계약과 사용자 목표의 캐릭터별 양방향 인과. 각 캐릭터 상태는 서로 다른 관계/감정/기억 주체여야 한다.
- Actual: 첫 캐릭터의 상태만 분석 근거가 되고, trust/memory/emotion/event가 모든 캐릭터에 동일하게 기록된다. UI Inspector도 한 캐릭터만 보여준다.
- Impact: 캐릭터 간 관계가 오염되고, 한 NPC의 사건이 다른 NPC의 memory/relationship으로 복제되어 장기 RP 일관성이 깨진다.
- Suggested Action: analyzer output을 character ID keyed 구조로 만들고 캐릭터별 static/dynamic context와 적용 결과를 분리한다. API/UI도 list 또는 character selector를 제공하고 multi-persona fixture를 추가한다.
- Re-audit Method: 서로 다른 초기 trust와 두 캐릭터에 하나씩 다른 사건을 넣어 각 state에 의도된 변경만 저장·표시되는지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: F002와 결합되면 현재 UI PersonaCard 이름도 분석에 들어오지 않는다.

### [A03-F008] SceneStatePatch가 ChatProfile 허용 캐릭터인지 검증하지 않음

- Pass: Runtime / Data Integrity
- Pattern: IMP-003, TEST-001
- Area: state reference integrity, patch validation
- Severity: Major
- Status: Confirmed
- Summary: patch의 characters_entered는 현재 장면 중복 여부만 검사하고 허용된 ChatProfile persona 집합을 확인하지 않는다.
- Evidence: `spec.md:1631-1638`은 허용 ChatProfile AI persona에 없는 character ID를 거부해야 한다. 실제 `src/chitchat/domain/scene.py:86-96`은 현재 set에 존재/부재만 확인하며 resolver 인자가 없다. `PostTurnAnalyzer`의 `current_scene.apply_patch()` 호출(`post_turn_analyzer.py:188-193`)에도 ChatProfile 허용 집합이 전달되지 않는다. Probe에서 `characters_entered=['pc_not_in_chat_profile']`가 accepted되어 next state에 저장 가능했다.
- Expected Basis: `spec.md:1634`의 거부 조건과 C1/C4의 층간 참조 무결성.
- Actual: LLM이 임의 ID를 제안하면 SceneState와 다음 scene block에 orphan 캐릭터가 확정된다.
- Impact: 존재하지 않는 character가 장면에 등장하고 DynamicState/Persona와 연결되지 않아 prompt와 Inspector의 사실성이 깨진다.
- Suggested Action: patch 적용 경계에 session ChatProfile의 허용 character resolver를 주입하고 enter/leave 양쪽을 검증한다. invalid reference와 migration 데이터에 대한 회귀 테스트를 추가한다.
- Re-audit Method: 허용/비허용/삭제된 persona fixture의 patch 적용 결과와 rollback을 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: events도 동일한 reference 정책이 필요하면 별도 명세로 확장해야 한다.

### [A03-F009] 후처리 transaction 실패가 `failed TurnResult`로 보존되지 않음

- Pass: Runtime / Data Integrity
- Pattern: DBG-002, TEST-001
- Area: failure recovery, assistant/result identity
- Severity: Major
- Status: Confirmed
- Summary: UoW 예외를 `_post_turn_process()`가 `("failed", 1)`로만 바꾸고 failed TurnResult를 새로 저장하지 않는다.
- Evidence: `chat_service.py:349-365`에서 analyzer 결과를 `apply_post_turn_result()`에 전달하고, `chat_service.py:380-383` catch는 상태 tuple만 반환한다. fallback TurnResult를 저장하는 별도 호출이 없다. `chat_service.py:287-312`는 assistant를 먼저 저장한 뒤 이 tuple을 done payload로 보낸다. 예외 주입 probe에서 `returned=('failed',1)`, `apply_calls=1`, `turn_results.upsert=0`이었다.
- Expected Basis: `spec.md:1653-1667,1692-1703`, DD-31 `DESIGN_DECISIONS.md:898-904`는 분석 실패에도 failed TurnResult를 같은 transaction에서 기록하고 assistant/scene을 보존하도록 한다.
- Actual: FK/revision/lock/중복 insert 등 저장 실패 시 assistant만 남고 TurnResult가 없어 GET Inspector는 404가 된다. done은 failed를 표시하지만 영속 audit trail이 없다.
- Impact: assistant당 최대 하나의 결과라는 invariant와 실패 원인 추적이 깨지고, retry 시 동일 assistant에 대한 복구 경로가 없다.
- Suggested Action: 분석 결과를 한 번만 idempotent하게 저장하는 recovery/UoW 경계를 만들고, UoW 자체 실패 시 재시도 가능한 durable failure record 또는 명시적 repair queue 정책을 설계한다. 단순히 예외를 삼키지 말고 commit 결과와 payload를 일치시킨다.
- Re-audit Method: scene revision conflict, FK failure, duplicate assistant, DB lock을 각각 주입해 assistant 보존·failed result 존재·scene/dynamic 미변경을 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: F001의 첫 턴 invalid prefix도 이 catch로 들어가 결과가 사라지는 구체 사례다.

### [A03-F010] 세션별 동시성·idempotency·DynamicState optimistic lock이 없음

- Pass: Runtime / Concurrency / Data Integrity
- Pattern: ARCH-002, TEST-001
- Area: concurrent send/retry, stale overwrite, turn identity
- Severity: Major
- Status: Confirmed
- Summary: per-session serialization이나 user-message idempotency가 없고, DynamicState version은 비교 없이 덮어쓴다.
- Evidence: `chat_service.py:58`의 `_current_task`는 선언만 되고 사용되지 않는다. WebSocket은 연결별 `streaming_task`만 관리한다(`chat.py:357-370,428-432`); 다른 연결의 같은 session을 막지 않는다. 상태 전이는 `chat_service.py:98-105`에서 read/merge/commit으로 conditional update가 없다. assistant 후 `chat_service.py:293-305`는 전체 메시지의 `msgs[-2]`를 user로 추정하고 assistant 수만 세어 turn number를 만든다. `ChatMessageRepository.get_by_session()`은 `repositories.py:414-422`에서 `created_at` 단일 정렬이다. `repositories.py:591-619`는 DynamicState `version`을 검사하지 않고 대입한다. `dynamic_states`에는 `(character_id,session_id)` unique가 없고(`models.py:325-328`, migration `947...:38-51`), repository도 `.first()`만 사용한다.
- Expected Basis: `spec.md:1528-1530,1561-1562,1692-1703`, `DESIGN_DECISIONS.md:940`의 assistant당 단일 결과, revision/optimistic concurrency, partial/lost update 방지.
- Actual: 두 WebSocket/send가 active를 동시에 읽으면 둘 다 streaming이 되고, 각 prompt/assistant가 상대 user를 `[-2]`로 선택할 수 있다. no-change/fallback 경로에서는 scene revision guard도 없어 stale DynamicState가 last-writer-wins로 된다. retry는 새 user/assistant ID를 만든다.
- Impact: user↔assistant↔TurnResult 관계가 뒤섞이고 duplicate turn/lost memory/relationship update가 발생한다. 장면 patch가 없는 턴에서는 revision으로도 이를 감지하지 못한다.
- Suggested Action: session 단위 lock 또는 DB compare-and-swap을 두고, request/user-message idempotency key와 명시적 user→assistant association을 저장한다. DynamicState unique constraint와 expected version conditional update를 migration/UoW에 추가한다.
- Re-audit Method: 같은 session에 두 concurrent send, retry, no-change fallback, applied patch를 deterministic barrier로 실행하여 결과 수와 user/assistant identity, version/revision을 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: SQLite lock exception만으로는 논리적 lost update를 안전하게 해결하지 못한다.

### [A03-F011] Gemini 및 post-turn 분석에 실제 전체 timeout 경계가 없고 sync SDK가 event loop를 막음

- Pass: Runtime / Reliability
- Pattern: DBG-001, DBG-002
- Area: provider timeout, cancellation, disconnect recovery
- Severity: Major
- Status: Confirmed
- Summary: 분석 timeout 30초가 설정 객체에만 기록되고, Gemini의 동기 streaming 호출은 async event loop에서 직접 실행된다.
- Evidence: `post_turn_analyzer.py:158-173`은 `ProviderProfileData(timeout_seconds=30)`만 설정하고 `asyncio.timeout()/wait_for()`를 사용하지 않는다. `src/chitchat/providers/gemini_provider.py:188-195`는 `client.models.generate_content_stream()`을 호출하고 일반 `for` loop로 소비한다. installed SDK probe에서 이 method는 coroutine/async-generator가 아니었다. `chat.py:364-402`의 cancel 수신은 같은 event loop가 yield할 때만 가능하다. OpenRouter/LMStudio도 `AsyncClient(timeout=...)`는 idle I/O timeout이지 전체 analyzer operation deadline이 아니다.
- Expected Basis: `spec.md:1661-1667`, `audit_roadmap.md:720-725`의 30초 분석 timeout, cancel/disconnect safety, 사용자 목표 C5.
- Actual: Gemini 요청/분석이 오래 걸리거나 SDK가 block하면 receive task가 cancel을 읽지 못한다. task cancellation은 sync call 중간에 도달하지 않고, total post-turn deadline도 없다.
- Impact: Stop이 즉시 동작하지 않고 WebSocket disconnect 후 서버 task가 살아 있거나 event loop 전체가 정지할 수 있다. 후처리 지연이 무한히 assistant 완료를 지연시킬 수 있다.
- Suggested Action: provider별 async/nonblocking adapter와 명시적 total deadline을 공통 service 경계에 적용하고, cancellation 시 HTTP stream과 analyzer task를 확실히 close한다. mock slow provider로 timeout/cancel/disconnect 회귀를 추가한다.
- Re-audit Method: 1) no-yield slow provider, 2) chunk 사이 지연, 3) analyzer 지연, 4) client disconnect를 mock으로 실행해 deadline·stopped/failed 상태·task cleanup을 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 실 Provider 호출은 하지 않고 local installed SDK signature와 코드 경로만 확인했다.

### [A03-F012] history block이 원본 index를 잃어 동일 content의 role을 잘못 복원함

- Pass: Runtime / Prompt Integrity
- Pattern: DBG-002, TEST-001
- Area: history selection, role preservation
- Severity: Major
- Status: Confirmed
- Summary: assembler 주석은 index 기반이라고 하지만 `PromptBlock`에 index를 저장하지 않고 content equality로 role을 매칭한다.
- Evidence: `src/chitchat/domain/prompt_assembler.py:107-117`은 선택된 block을 content만 가진 `PromptBlock`으로 만든다. `prompt_assembler.py:144-154`는 각 block의 role을 `if content == hb.content`로 history 처음부터 탐색한다. Probe에서 `[('assistant','z'*40), ('user','z'*40)]` 중 최신 user만 예산에 들어가도 emitted history role이 `assistant`였다.
- Expected Basis: `spec.md:1078-1089`의 최신 history 선택과 `ChatCompletionMessage` role 계약(`spec.md:561-570`), C4의 대화 일관성.
- Actual: 같은 짧은 답변/확인 문구가 반복되고 과거 복사본이 trimming되는 정상 상황에서 최신 user를 assistant로 전송할 수 있다.
- Impact: Provider가 사용자의 발화를 NPC 발화로 해석하여 RP 인과와 player agency가 역전된다.
- Suggested Action: 선택 시 원본 index/role을 함께 보존하거나 index keyed history structure를 사용한다. 동일 content·혼합 role·trimming fixture를 회귀 테스트한다.
- Re-audit Method: duplicate content를 각 role과 여러 truncation 위치에 넣어 최종 `messages` role/content 순서가 원본 selected index와 정확히 일치하는지 검증한다.
- Owner: Coder
- Confidence: High
- Notes: 단순 token/lore unit test로는 이 role collision이 검출되지 않는다.

### [A03-F013] 턴 후 세션 삭제가 message/scene/dynamic FK 때문에 실패함

- Pass: Runtime / Data Integrity
- Pattern: TEST-001, DBG-001
- Area: deletion cascade, lifecycle cleanup
- Severity: Major
- Status: Confirmed
- Summary: service는 messages를 먼저 지우지만 TurnResult가 message를 참조하고 DynamicState가 session을 참조하며 해당 FK에 cascade가 없다.
- Evidence: `src/chitchat/services/chat_service.py:89-95`는 `delete_by_session(messages)` 후 session을 삭제한다. `src/chitchat/db/models.py:381-385` 및 migration `a1c6...:34-49`의 TurnResult message FK에는 `ondelete`가 없다. DynamicState session FK도 `models.py:314-316`, migration `947...:38-48`에 cascade가 없다. production FK ON fixture에서 TurnResult가 있는 session의 `ChatService.delete_session()`이 `sqlite3.IntegrityError: FOREIGN KEY constraint failed`였다.
- Expected Basis: `spec.md:1672-1689`의 session-scoped persistence와 기존 service의 세션 삭제 계약. 생성된 상태가 수명 종료 시 원자적으로 정리되어야 한다.
- Actual: 한 턴이라도 TurnResult 또는 DynamicState가 생기면 첫 message delete가 FK에서 막혀 session도 삭제되지 않는다.
- Impact: 사용자가 세션을 삭제할 수 없고 orphan/보존 정책도 명시되지 않는다. 실패는 API에서 처리되지 않아 500으로 노출될 수 있다.
- Suggested Action: 보존 정책을 정한 뒤 TurnResult/Memory/DynamicState/Scene/message FK cascade와 삭제 순서를 하나의 transaction으로 맞추고, 실패 시 rollback/error mapping을 추가한다.
- Re-audit Method: no-turn, failed-turn, applied-turn, dynamic-only session을 production FK ON DB에서 삭제하고 관련 row가 모두 예상대로 0개인지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: destructive deletion은 실제 운영 DB에서 실행하지 않고 temporary fixture만 사용했다.

### [A03-F014] partial v1.2 DB에서 migration이 누락된 turn_results를 복구하지 않고 head로 stamp함

- Pass: Migration / Data Integrity
- Pattern: BUILD-001, DBG-001
- Area: Alembic partial recovery
- Severity: Major
- Status: Confirmed
- Summary: migration bootstrap의 partial 판별은 `ai_personas` v0.2 column만 보고 head stamp를 수행하며 scene/turn table topology를 확인하지 않는다.
- Evidence: `src/chitchat/db/migrations.py:59-93`은 `ai_personas`와 `alembic_version`만 보고 v0.2 column이 있으면 `command.stamp(head)`한다. v1.2 migration `a1c6...:23-52`는 scene_states/turn_results를 생성하지만 stamp 이후 재실행되지 않는다. current schema에서 turn_results만 제거하고 run_migrations한 probe 결과가 `scene_states=True, turn_results=False, alembic_version=True`였다.
- Expected Basis: `BUILD_GUIDE.md:389-406`은 partial DB를 명시적으로 처리하고 session/scene count 및 result invariant를 검증해야 한다. `audit_roadmap.md:673-701`은 fresh/legacy/partial와 rollback/revision 경쟁을 persistence gate로 둔다.
- Actual: partial DB가 migration head로 표시되면서 핵심 `turn_results` table 없이 정상 종료한다. 이후 후처리 저장은 “no such table”로 실패하고 F009 경로로 사라질 수 있다.
- Impact: 기존 사용자 데이터가 startup에서 조용히 불완전한 schema로 stamp되고 복구되지 않는다.
- Suggested Action: schema topology/version을 단계별로 판별하고 missing v1.2 table은 해당 migration으로 복구하거나, 부분 상태를 명시적 오류로 중단한다. v1.2 partial fixture와 no-data-loss 검증을 추가한다.
- Re-audit Method: fresh, v1.1.3 legacy, scene-only, turn-only, missing alembic_version 변형을 각각 실행해 table set/version/backfill/error가 문서 계약과 일치하는지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 현행 `test_migrations.py`는 v0.2 partial만 다루며 v1.2 topology를 검증하지 않는다.

### [A03-F015] v1.2 핵심 runtime gate 테스트가 없고 전체 pytest 증거도 재현되지 않음

- Pass: Debug / Test Evidence
- Pattern: TEST-001, DBG-002
- Area: deterministic regression coverage
- Severity: Major
- Status: Confirmed
- Summary: 문서가 TR-SC01~12/232 test 전체 통과를 주장하지만 해당 core 테스트 파일이 없고 현재 full suite는 완료되지 않았다.
- Evidence: `audit_roadmap.md:643-768`와 `BUILD_GUIDE.md:370-387,431-440`은 `test_scene_state.py`, `test_turn_result.py`, `test_post_turn_transaction.py`, `test_turn_analyzer.py`, `test_scene_state_service.py` 및 TR-SC01~12를 요구한다. `rg --files tests`에는 이 파일들이 없고 `pytest --collect-only`는 232개로 기존 테스트만 수집했다. full pytest는 약 120초 무출력 hang, LMStudio/CORS 표적 테스트도 timeout, secret multiprocessing은 sandbox PermissionError였다. 외부/환경 의존 테스트를 제외한 표적 실행은 218 passed/2 deselected였지만 F001~F014를 검증하는 테스트는 아니다. ruff/mypy만 각각 통과했다.
- Expected Basis: `spec.md:1650-1703`, `audit_roadmap.md:697-744,813-826`, Standard `TEST-001`은 rollback/revision/concurrency/timeout/agency 같은 구체 실패 모드의 결정적 회귀 증거를 요구한다.
- Actual: 현재 green suite는 domain/CRUD/legacy smoke 중심이며 assistant 저장 이후 analyzer/UoW, concurrent send, scene initialization, state cap, failed result, migration partial을 잠그지 않는다. 문서의 “전체 테스트 통과” 주장은 현재 실행 결과와 일치하지 않는다.
- Impact: Major runtime regressions가 lint/type check와 기존 smoke를 통과해도 배포 gate를 통과할 수 있다. PASS 판정에 필요한 C5 증거가 없다.
- Suggested Action: 외부 Provider 없이 recorded/mock fixture로 TR-SC01~12를 구현하고, failure injection/DB lock/barrier 기반 concurrent tests와 bounded-context property tests를 추가한다. live LMStudio/CORS 테스트는 strict local timeout·context cleanup으로 격리하고 docs의 count/status를 현재 결과와 동기화한다.
- Re-audit Method: no-cache fresh environment에서 모든 named tests와 full gate를 실행하고, 각 C1~C5 invariant에 실제 assertion/명령 결과를 연결한다.
- Owner: Coder / Auditor
- Confidence: High
- Notes: multiprocessing PermissionError 자체는 sandbox capability failure로 분리한다. 다만 테스트가 환경 의존적으로 완료되지 않는다는 사실은 현재 release evidence의 한계다.

## 6. Uncertainties and Clarifications Needed

1. **캐릭터 canonical 모델:** 현재 문서/legacy service는 AIPersona(`ap_`/`ai_`), VibeSmith UI/API와 DynamicState FK는 PersonaCard(`pc_`)를 사용한다. 하나를 canonical로 채택할지 명세 승인과 migration 계획이 필요하다.
2. **TurnResult projection 범위:** `established_facts`, `unresolved_hooks`, `player_commitments`, `npc_actions`를 다음 prompt의 bounded active projection으로 사용할지, record-only archive로 둘지 `spec.md`에 명시해야 한다. 사용자 목표와 공통 계약은 continuity를 요구하지만 현재 v1.2 절은 SceneState만 next prompt source로 직접 언급한다.
3. **Provider timeout semantics:** Gemini sync SDK를 어떤 executor/adapter에서 실행할지와 30초가 개별 I/O인지 전체 분석 operation인지 결정해야 한다. 실 자격증명 호출은 제외했으므로 현 판정은 installed SDK signature와 코드 경로에 근거한다.
4. **삭제/보존 정책:** TurnResult 및 DynamicState를 세션 삭제 시 cascade할지 append-only archive로 보존할지 제품/운영 정책이 필요하다. 정책이 정해지기 전에는 FK 변경을 임의로 적용할 수 없다.
5. **관찰된 test hang:** LMStudio 연결과 CORS TestClient timeout, multiprocessing forkserver PermissionError가 애플리케이션 결함인지 Python/dependency/sandbox 조합인지 별도 환경 재검증이 필요하다. 그 전에는 full pytest PASS를 주장할 수 없다.

## 7. Perspective Decision

- 판정: **REWORK REQUIRED / HOLD**
- 근거: lint와 mypy는 통과했지만, 신규 세션의 첫 후처리 경로가 깨져 있고(A03-F001), 캐릭터·동적 상태가 실제 다음 prompt에 연결되지 않으며(A03-F002~F003), fixed context와 DynamicState analyzer 입력에 요구된 상한/폐기 규칙이 없다(A03-F004~F005). 또한 multi-character 오염, failed TurnResult 유실, concurrent stale overwrite, timeout/cancel 불능 가능성, FK 삭제 실패, partial migration 복구 실패가 확인되었다(A03-F007~F014). v1.2 핵심 회귀 테스트가 없어 C5를 증명할 수 없다(A03-F015).
- 확인된 제한적 강점: `SceneState`/`TurnResult` Pydantic 기본 검증, assistant_message unique constraint, UoW 내부의 rollback 코드, lorebook의 최근 8개/12개/3,000-token 후보 제한, ruff/mypy는 존재한다. 그러나 이 강점은 위 runtime path 및 end-to-end invariant를 상쇄하지 않는다.
- 재감사 전 필수 조건: canonical character identity와 TurnResult projection 계약 승인, session-scoped transaction/idempotency 및 bounded context 정책 구현, first-turn/failed-turn/concurrency/timeout/migration partial 회귀 테스트 추가, full no-cache test evidence 재확보.
- Coder Handoff: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/sub_audit_03_runtime_integrity.md`를 먼저 읽고 각 finding을 프로젝트 문서·현재 코드·결정적 테스트에 대조하여 우선순위대로 수정하세요. 계약 변경이 필요하면 관련 문서를 먼저 갱신하고, 수정 후 테스트·빌드·재감사 증거를 기록하세요.
