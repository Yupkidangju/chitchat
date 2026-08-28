# D3D 독립 재감사 보고서 — Turn 6

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 직접 선행 finding: `docs/multi_audit/1/final_audit_report_1.md`의 `FIN-F001`~`FIN-F022`
- remediation 주장: `audit_report_5.md`
- 재감사 일자: 2026-08-28 (Asia/Seoul)
- 감사 대상: 현재 working tree의 FIN-F001~FIN-F022 remediation 및 연결 회귀
- 코드 수정: 없음. 본 보고서만 추가함.
- 최종 판정: **HOLD**

`audit_report_5.md`가 기록한 green gate는 대부분 독립 재현되었다. 253개 테스트, ruff, mypy, compileall/JS syntax, PyInstaller, packaged health, 기본 WebSocket handshake와 320/768/1440 Chrome headless 렌더링은 통과했다. 그러나 production 경로를 테스트의 고정 fixture 밖으로 확장하자 Major 결함이 재현되었다.

핵심 결론은 다음과 같다.

- `FIN-F003`, `F006`, `F007`, `F009`, `F010`, `F012`, `F015`, `F018`, `F020`은 `Verified`다.
- 나머지 finding에는 미해소 경로가 있다. 특히 legacy DynamicState blob identity, arbitrary PromptOrder, analyzer input 크기, player agency, cancel durability, multi-connection causality, DOM attribute encoding이 닫히지 않았다.
- 신규 연결 회귀 3건도 확인했다: Vibe Fill model field drift, failed/stopped session retry 불가, 전체 세션 history REST/UI 무상한.

현재 미해소 상태는 Major 15건, Minor 1건이다. 모든 PASS 계열 판정을 금지하고 `HOLD`로 판정한다.

## 2. 감사 범위

### 확인한 문서

- `AI_AUDIT_DOC_STANDARD.md`
- `spec.md` §12, §19.1, §19.2
- `DESIGN_DECISIONS.md` DD-31, DD-32
- `audit_roadmap.md` Phase 13, Phase 14
- `implementation_summary.md`, `BUILD_GUIDE.md`, `designs.md`, `README.md`, `CHANGELOG.md`
- `docs/multi_audit/1/final_audit_report_1.md`
- `audit_report_5.md`

### 확인한 구현

- context/prompt: `prompt_order.py`, `prompt_assembler.py`, `prompt_service.py`, `prompt_blocks.py`, `lorebook_matcher.py`
- turn/state: `chat_service.py`, `post_turn_analyzer.py`, `dynamic_state_engine.py`, `scene.py`, `state_codec.py`
- persistence: `models.py`, `repositories.py`, `migrations.py`, Alembic revisions
- trust boundary: `security/websocket.py`, `security/provider_urls.py`, Provider adapters, `provider_service.py`, `key_store.py`
- API/UI: chat/providers/profiles/personas routes, chat/prompt/profile/lore/world/model frontend modules, CSS/CSP
- tests/build: 전체 tests, `tests/test_multi_audit_remediation.py`, `scripts/build.py`, packaged output

### 제외 범위

- 실제 외부 Provider 자격증명 및 모델 품질/비용
- Windows/macOS 실기 build, ACL, lock
- physical fresh-machine 설치
- Chrome DevTools MCP accessibility tree·network/console inspector: 현재 세션에 DevTools/Browser 도구가 없어 Chrome 152 headless screenshot/DOM/HTTP와 source 검증으로 대체함
- 운영 사용자 데이터 변경

격리 서버 첫 시도에서 앱의 legacy 자동 마이그레이션이 기존 DB를 `/tmp`로 복사하는 동작을 관찰했다. 임시 복사본은 즉시 삭제했고 원본은 읽거나 수정하지 않았다. 이후 검증은 빈 SQLite 파일을 미리 만든 별도 `/tmp` 경로에서 수행했고 종료 후 모두 삭제했다.

## 3. 실행 증거

| Gate / Probe | 독립 결과 |
|---|---|
| `.venv/bin/python -m pytest -q -p no:cacheprovider` | PASS — 253 passed, 138 warnings, 4.19초 |
| `.venv/bin/ruff check --no-cache src tests` | PASS |
| `.venv/bin/mypy --no-incremental src/chitchat` | PASS — 58 source files |
| compileall + 핵심 JS `node --check` | PASS |
| `git diff --check -- . ':!AGENTS.md'` | PASS |
| 전체 `git diff --check` | 기존 보호 파일 `AGENTS.md` Markdown hard-break 공백만 보고 |
| `.venv/bin/python scripts/build.py --skip-tests` | PASS — PyInstaller 6.22.2, 108.1 MB, frontend 19 files |
| packaged `GET /api/health` | PASS — HTTP 200, v1.1.3, security headers |
| WebSocket live smoke | missing/evil Origin/bad capability 403, valid local Origin+subprotocol accepted |
| Chrome 152 headless | 320/768/1440 렌더링 및 정적 자산/API 200; favicon 404 관찰 |
| PromptOrder reorder probe | `current_input`이 마지막이 아니면 persona/world/lore/dynamic block 소실 |
| legacy migration probe | DB row ID=`ai_legacy_mira`, 압축 blob 내부 ID=`pc_mira` 불일치 |
| cancel probe | post-turn task cancel 후 durable failure 기록 0회 |
| two-message causality probe | 첫 turn prompt history에 뒤에 저장된 `SECOND` user message 포함 |
| player-agency probe | 질문 `문을 열까?`에서 commitment `문을`이 검증 통과 |
| analyzer-size probe | 20 MiB history가 20,976,140-byte analysis prompt로 그대로 조립 |
| DOM attribute probe | hostile model ID가 Chrome DOM에 별도 `<option id="injected">` 생성 |
| failed-session retry probe | `failed → streaming`에서 `InvalidSessionTransitionError` |

감사 시작과 보고서 작성 직전 tracked diff SHA-256은 모두 `dfc27526712c1811a10070c2e96507de697bdca960039cdba12474cde13fc965`로 동일했다. 감사자가 보고서 외 tracked source를 변경하지 않았음을 확인했다.

## 4. Pass 1 — Implementation Compliance 재감사

## [FIN-F001] canonical character identity — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-001`, `DBG-001`
- Area: legacy PersonaCard → AIPersona/DynamicState migration
- Severity: Major
- Status: Needs Fix
- Summary: DB FK ID는 canonical AIPersona로 바뀌지만 압축 `DynamicCharacterState.character_id`는 legacy PersonaCard ID로 남는다.
- Evidence:
  - `b41f0c8e2d90_remediate_turn_state_integrity.py:100-103`은 `dynamic_states.character_id` 컬럼만 갱신한다.
  - 같은 migration은 `state_blob`을 decode/re-encode하지 않고 새 table로 그대로 복사한다(`:192-196`).
  - 실제 valid blob migration probe 결과: row=`ai_legacy_mira`, blob=`pc_mira`, match=`False`.
  - `PostTurnAnalyzer`는 blob 내부 `state.character_id`로 `updates_by_id`를 찾으므로 migrated legacy state가 이후 per-character update 대상에서 빠진다.
- Expected: row FK, blob identity, ChatProfile attribution이 동일 canonical ID여야 한다.
- Actual: legacy session의 저장 row와 live state 객체 identity가 갈라진다.
- Impact: legacy 캐릭터의 감정·관계·기억이 다음 턴부터 갱신되지 않거나 잘못된 FK로 다시 저장될 수 있다.
- Suggested Fix: migration에서 bounded decoder로 DynamicState blob을 검증하고 내부 `character_id`를 동일 mapping으로 바꾼 뒤 재인코딩한다. 손상 blob은 명시적 fail-stop과 복구 안내를 제공한다.
- Re-audit Method: 실제 valid/small/near-cap/corrupt legacy blob을 upgrade한 뒤 row/blob/prompt/UoW round-trip ID를 검증한다.
- Owner: Architect / Coder

## [FIN-F002] DynamicState next-prompt reverse flow — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-001`
- Area: PromptOrder → PromptAssembler → Provider request
- Severity: Major
- Status: Needs Fix
- Summary: 기본 PromptOrder에서는 DynamicState가 주입되지만 사용자가 순서를 변경하면 optional state/persona/world/lore가 사라질 수 있다.
- Evidence: `prompt_assembler.py:106-112`는 `for block_kind` 내부에서 `selected[kind]`에 append한다. `kind`는 이전 loop의 마지막 값이다.
- Expected: 모든 유효 PromptOrder 순열에서 해당 enabled source가 지정된 order로 선택되어야 한다.
- Actual: `current_input`을 첫 위치로 이동하고 `chat_history`를 마지막으로 둔 probe에서 block은 `current_input/system_base/chat_history`만 남았다.
- Impact: 관계·감정·기억이 다시 고립되고 FIN-F002가 사용자 조작 한 번으로 재발한다.
- Suggested Fix: `selected[block_kind].append(block)`로 책임 key를 고치고 7종 각 block을 마지막/중간/첫 위치로 이동하는 permutation regression을 추가한다.
- Re-audit Method: 모든 유효 reorder에서 enabled block source ID, Provider system content, snapshot order가 일치하는지 검증한다.
- Owner: Coder

## [FIN-F003] bounded active facts/hooks projection — Re-audit #1

- Pass: Implementation
- Severity: Major
- Status: Verified
- Evidence: `SceneState.active_facts/unresolved_hooks`, add/resolve patch, PromptService scene block, continuity regression이 같은 계약을 지지한다.
- Remaining Risk: FIN-F005의 analyzer input cap과 FIN-F004의 arbitrary reorder가 별도 해소되어야 전체 turn path가 PASS한다.

## [FIN-F004] strict PromptOrder — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-001`, `TEST-001`
- Severity: Major
- Status: Needs Fix
- Summary: 저장/API schema validation은 개선됐지만 assembler가 정규화된 order를 정확히 소비하지 않는다.
- Evidence: FIN-F002의 `selected[kind]` production bug와 reorder probe. 현재 테스트는 default order만 사용한다.
- Expected: validation과 execution이 동일 kind/order contract를 사용해야 한다.
- Actual: valid하게 저장된 reorder가 실행 시 silent source loss를 만든다.
- Suggested Fix: FIN-F002와 같은 patch 및 API→PromptService→assembler end-to-end reorder tests.
- Re-audit Method: frontend save payload를 API에 저장한 뒤 실제 Provider request block order를 비교한다.
- Owner: Coder / Auditor

## [FIN-F007] lore activation key validation — Re-audit #1

- Pass: Implementation
- Severity: Major
- Status: Verified
- Evidence: Pydantic 저장 경계와 matcher가 blank/whitespace/casefold duplicate를 모두 거부한다.

## [FIN-F008] per-character attribution and player agency — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-003`, `TEST-001`
- Severity: Major
- Status: Needs Fix
- Summary: character allowlist는 개선됐으나 player commitment의 hard check가 단순 부분문자열 포함 검사라 질문·조건문을 확정 행동으로 승격할 수 있다.
- Evidence:
  - `post_turn_analyzer.py:163-165`는 `item.strip() in user_text`만 확인한다.
  - user=`문을 열까?`, LLM commitment=`문을` probe가 `no_change` TurnResult에 그대로 저장됐다.
  - spec §19.1.6은 질문/조건문/“하려 한다”를 확정 행동으로 기록하지 못하게 한다.
- Expected: assistant/LLM이 질문문의 일부 토큰을 commitment로 축약해 agency boundary를 우회할 수 없어야 한다.
- Actual: 1자 이상 공통 substring이면 semantic commitment가 아니어도 통과한다.
- Impact: 플레이어가 선언하지 않은 행동이 append-only audit record와 UI에 확정 사실처럼 남는다.
- Suggested Fix: commitment는 user message의 명시적 span/provenance 또는 별도 structured user-intent parser가 증명한 항목만 허용한다. 질문·조건·의향·부정문 negative fixtures를 추가한다.
- Re-audit Method: `열까?`, `열지 않는다`, `열려고 한다`, 조건문, 실제 확정문을 recorded payload로 비교한다.
- Owner: Architect / Coder

## [FIN-F009] transactional initial SceneState — Re-audit #1

- Pass: Implementation
- Severity: Major
- Status: Verified
- Evidence: `ChatSessionRepository.create_with_scene()`과 fresh session regression이 revision 1 SceneState를 같은 transaction에서 생성한다.

## [FIN-F010] bool/int/string Scene flag — Re-audit #1

- Pass: Implementation
- Severity: Major
- Status: Verified
- Evidence: bool을 더 이상 int 오검출하지 않으며 bool continuity round-trip이 통과한다.

## [FIN-F019] documentation/test/build authority — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-003`, `IMP-004`
- Severity: Major
- Status: Needs Documentation Recovery
- Summary: gate 명령은 green이지만 `spec.md` §19.2, `audit_roadmap.md`, `audit_report_5.md`의 “모두 Verified/PASS” 주장은 현재 production probes와 충돌한다.
- Evidence: FIN-F001/F002/F004/F005/F008/F011/F013/F016/F017/F021이 독립 재현됐다.
- Expected: 완료 문서는 모든 사용자 허용 경로와 hard boundary regression을 통과한 증거에만 근거해야 한다.
- Actual: happy-path/default-order/static-sink 테스트가 미검출 경로를 남긴 채 PASS를 선언했다.
- Impact: 후속 코더가 완료된 finding을 다시 열지 않아 동일 결함이 장기 보존된다.
- Suggested Fix: 본 Turn 6을 최신 독립 판정으로 연결하고 제품 문서의 PASS/완료 표기를 HOLD로 되돌린 뒤 실제 재수정 후 갱신한다.
- Re-audit Method: 본 보고서 checklist 전부 통과 후 문서·코드·테스트·runtime evidence를 다시 대조한다.
- Owner: Architect / Auditor

## [IMP-F003] Lore/World Vibe Fill model response contract drift

- Pass: Implementation
- Pattern: `IMP-001`
- Area: Provider model cache API → Vibe Fill frontend
- Severity: Major
- Status: Needs Fix
- Summary: API는 `model_id/display_name`을 반환하지만 lore/world Vibe Fill은 `m.id/m.name`을 읽는다.
- Evidence:
  - `api/routes/providers.py:47-54,213-230`의 response field는 `model_id`, `display_name`이다.
  - `lorebooks.js:359`, `worldbooks.js:402`는 `<option value="${m.id}">${m.name}</option>`을 만든다.
  - `personas.js`와 `models.js`는 같은 API에서 올바르게 `m.model_id/m.display_name`을 사용한다.
- Expected: 선택된 실제 Provider model ID가 Vibe Fill request로 전달되어야 한다.
- Actual: option value/text가 `undefined`가 되어 생성 요청이 잘못된 model ID를 보낸다.
- Impact: Lore/World AI 생성 핵심 CTA가 모델 캐시가 있어도 실패한다.
- Suggested Fix: 공용 model option renderer를 사용해 `model_id/display_name` 계약을 한 곳에서 소비하고 API fixture 기반 DOM test를 추가한다.
- Re-audit Method: cached model 1건을 가진 실제 REST/browser fixture에서 option value와 POST body model_id를 확인한다.
- Owner: Coder

## 5. Pass 2 — Debug / Engineering Quality 재감사

## [FIN-F005] total context and hard caps — Re-audit #1

- Pass: Debug
- Pattern: `DBG-002`, `TEST-001`
- Severity: Major
- Status: Needs Fix
- Summary: main prompt allocator는 개선됐지만 post-turn analyzer input은 동일 total budget을 사용하지 않는다.
- Evidence:
  - `post_turn_analyzer.py:98-103`은 최근 10개 message content 전체를 결합한다.
  - assistant output은 message당 최대 2 MiB이므로 최근 10개가 약 20 MiB가 될 수 있다.
  - 20 MiB history probe는 20,976,140-byte analysis prompt를 그대로 만들었다.
- Expected: generation prompt뿐 아니라 post-turn analysis prompt도 model context/byte budget 안에서 bounded serializer를 사용해야 한다.
- Actual: count만 10으로 제한되고 byte/token total cap은 없다.
- Impact: 긴 응답이 반복되면 매 턴 후처리가 context overflow로 failed가 되고 continuity state가 갱신되지 않는다.
- Suggested Fix: analysis 전용 total allocator를 두고 per-message/total bytes·token을 제한하며 current user/assistant pair와 bounded live state를 우선한다.
- Re-audit Method: 10×2 MiB fixture에서 analysis request가 명시 상한 이하이고 최신 turn/active continuity가 보존되는지 검증한다.
- Owner: Architect / Coder

## [FIN-F006] bounded live DynamicState — Re-audit #1

- Pass: Debug
- Severity: Major
- Status: Verified
- Evidence: memory 32/event 16 live cap, bounded codec, 1,000-entry regression이 일치한다.

## [FIN-F011] durable failure — Re-audit #1

- Pass: Debug
- Pattern: `DBG-002`, `TEST-001`
- Severity: Major
- Status: Needs Fix
- Summary: timeout/일반 Exception은 durable failure를 기록하지만 task cancellation은 `except Exception`을 우회한다.
- Evidence: `_post_turn_process()` task cancel probe 결과 `record_failed_turn_result` 호출 0회.
- Expected: assistant 저장 이후 timeout/cancel/disconnect는 state 불변 failed TurnResult를 최대 한 번 남겨야 한다.
- Actual: `asyncio.CancelledError`가 compensation block에 들어가지 않는다.
- Impact: Stop/브라우저 disconnect 시 assistant는 남고 TurnResult/원인/revision은 없는 상태가 재발한다.
- Suggested Fix: assistant 저장 여부가 확정된 post-turn scope에서 CancelledError를 별도 catch해 shield된 bounded compensation을 실행한 뒤 cancellation을 재전파한다.
- Re-audit Method: provider 중 cancel과 assistant 저장 후 analyzer/UoW 중 cancel을 분리해 result/state/session status를 검증한다.
- Owner: Coder

## [FIN-F012] exact contiguous prompt history — Re-audit #1

- Pass: Debug
- Severity: Major
- Status: Verified
- Evidence: main prompt query는 최근 64행, contiguous suffix, 원본 index role/ID를 사용하며 duplicate-content regression이 통과한다.
- Notes: multi-connection future-message 문제는 FIN-F013에서 별도 처리한다.

## [FIN-F013] session single-writer/idempotency/CAS — Re-audit #1

- Pass: Debug
- Pattern: `ARCH-001`, `TEST-001`
- Severity: Major
- Status: Needs Fix
- Summary: Provider processing은 lock 안에 있지만 user message 저장은 WebSocket handler에서 lock 밖에 있다. 복수 연결이 미래 메시지를 먼저 저장할 수 있다.
- Evidence:
  - `chat.py:463-477`은 message를 저장한 뒤 streaming task를 만든다.
  - session lock은 `ChatService.start_stream():229`에서야 획득된다.
  - 두 user message를 먼저 저장하고 첫 ID로 turn을 실행한 probe에서 첫 prompt history가 `SECOND`를 포함했다.
- Expected: turn N의 prompt에는 turn N+1 이후 입력이 들어갈 수 없어야 한다.
- Actual: process-local single-writer가 Provider 실행만 직렬화하고 input acceptance/order를 직렬화하지 않는다.
- Impact: 캐릭터가 아직 처리하지 않은 미래 발화를 이미 안 상태로 응답해 RP 인과가 역전된다.
- Suggested Fix: session coordinator가 frame 수신부터 user save, prompt build, provider, post-turn까지 sequence를 소유하거나 DB turn sequence로 cutoff query를 적용한다.
- Re-audit Method: 두 WebSocket barrier test에서 first prompt가 first user까지만 보고 second prompt가 first assistant 이후를 보는지 확인한다.
- Owner: Architect / Coder

## [FIN-F014] migration topology/legacy integrity — Re-audit #1

- Pass: Debug
- Pattern: `DBG-001`, `BUILD-001`
- Severity: Major
- Status: Needs Fix
- Summary: table-set fail-stop은 개선됐지만 legacy identity migration이 compressed state payload를 동기화하지 않는다.
- Evidence: FIN-F001 migration probe와 non-transactional SQLite DDL log.
- Expected: migration 완료 후 FK check뿐 아니라 serialized domain invariant도 일치해야 한다.
- Actual: current migration test는 invalid `X'00'` blob을 사용해 row ID만 확인하므로 domain mismatch를 검출하지 못한다.
- Suggested Fix: FIN-F001의 valid blob migration과 failure recovery를 migration gate에 포함한다.
- Re-audit Method: valid/corrupt/mixed legacy DB를 실제 `run_migrations()`로 검증한다.
- Owner: Database / Coder

## [FIN-F015] session graph deletion — Re-audit #1

- Pass: Debug
- Severity: Major
- Status: Verified
- Evidence: FK-safe 단일 transaction 삭제와 failed/applied/dynamic graph regression이 일치한다.

## [FIN-F016] total timeout/nonblocking Provider — Re-audit #1

- Pass: Debug
- Pattern: `DBG-001`
- Severity: Major
- Status: Needs Fix
- Summary: post-turn timeout과 Gemini streaming iterator는 개선됐지만 cancel durability와 Gemini validate/list/get은 여전히 event loop에서 sync SDK를 직접 호출한다.
- Evidence:
  - `gemini_provider.py:71-74`, `:101-104`, `:135-136`은 `client.models.*`를 async method 안에서 동기 호출한다.
  - 해당 경로에는 `asyncio.timeout`/`to_thread`가 없다.
  - FIN-F011 cancel probe도 total operation cleanup이 완결되지 않았음을 보인다.
- Expected: 모든 external Provider operation은 event loop를 막지 않고 bounded deadline/cancel 정책을 공유해야 한다.
- Actual: 연결 테스트/모델 조회가 느린 SDK에서 전체 로컬 API를 정지시킬 수 있다.
- Suggested Fix: Gemini의 모든 sync SDK call을 cancellable worker 경계로 이동하고 service-level total deadline을 적용한다. 가능하면 SDK async client를 사용한다.
- Re-audit Method: blocking fake models.list/get과 stream을 동시에 실행해 health endpoint responsiveness와 timeout cleanup을 확인한다.
- Owner: Coder

## [FIN-F020] bounded Scene/Dynamic codec — Re-audit #1

- Pass: Debug
- Severity: Major
- Status: Verified
- Evidence: 1 MiB compressed/4 MiB decoded cap, normalized error, API 409와 corrupt/oversized tests가 일치한다.

## [DBG-F004] failed/stopped session은 다음 전송으로 복구할 수 없음

- Pass: Debug
- Pattern: `DBG-001`, `TEST-001`
- Area: ChatSession state machine → ChatService.start_stream
- Severity: Major
- Status: Needs Fix
- Summary: state machine은 `failed/stopped → active`를 허용하지만 start_stream은 draft만 active로 전이하고 곧바로 streaming을 요청한다.
- Evidence: `chat_service.py:254-259`; direct probe에서 failed session 재전송이 `InvalidSessionTransitionError('failed' → 'streaming')`로 종료됐다. 이 전이는 try block 밖이어서 `on_error`도 호출되지 않는다.
- Expected: cancel/provider failure 후 같은 세션에서 다음 user turn을 시작할 수 있어야 한다.
- Actual: 한 번 failed/stopped가 되면 세션을 새로 만들지 않고는 대화를 재개할 수 없다.
- Impact: 살아있는 장기 RP의 오류 복구가 막힌다.
- Suggested Fix: draft/stopped/failed를 active로 정규화한 뒤 streaming으로 전이하고 retry state regression을 추가한다.
- Re-audit Method: provider error, cancel, reconnect 뒤 다음 send가 active→streaming→active로 끝나는지 검증한다.
- Owner: Coder

## [DBG-F005] 세션 REST/UI history payload가 무상한

- Pass: Debug
- Pattern: `PERF-001`, `TEST-001`
- Area: session detail API and chat rendering
- Severity: Major
- Status: Needs Fix
- Summary: Provider prompt query는 64행으로 제한됐지만 세션 선택 API와 UI는 모든 message 및 snapshot을 한 번에 읽고 렌더링한다.
- Evidence:
  - `chat.py:141-157`은 session의 전체 message content와 snapshot JSON을 반환한다.
  - `ChatMessageRepository.get_by_session():450-458`은 limit/pagination이 없다.
  - `chat_session.js:67-70`은 전체 배열을 하나의 `innerHTML`로 렌더링한다.
  - assistant content는 건당 최대 2 MiB이고 세션 turn 수에는 상한이 없다.
- Expected: 장기 RP도 bounded request/DOM work로 열려야 한다.
- Actual: prompt는 bounded여도 session open 비용과 browser memory는 turn 수에 따라 증가한다.
- Impact: 장기 세션에서 API payload, JSON parse, DOM 생성이 폭주해 플레이 가능성이 저하된다.
- Suggested Fix: message cursor pagination, snapshot on-demand, DOM virtualization/older-page loading을 도입한다.
- Re-audit Method: 1/100/1,000/10,000-message fixture에서 첫 화면 response bytes/DOM nodes/interaction latency 상한을 검증한다.
- Owner: Architect / Coder

## 6. Pass 3 — Security 재감사

## [FIN-F017] WebSocket local trust boundary — Re-audit #1

- Pass: Security
- Pattern: `SEC-003`, `SEC-007`
- Severity: Major
- Status: Needs Fix
- Summary: Origin/loopback/capability/frame reject는 Verified이나 문서의 session-level frame/rate·single-writer 경계는 connection-local로 구현됐다.
- Evidence:
  - live smoke는 3 reject/1 accept를 재현했다.
  - `FrameRateLimiter`는 connection마다 `chat.py:400-402`에서 새로 생성된다.
  - capability는 connection에서 consume되지 않고 같은 session token으로 복수 연결이 가능하다.
  - 복수 연결은 FIN-F013의 future-message causality와 rate bypass를 만든다.
- Expected: session별 초당 4 frame과 한 turn input queue가 전체 연결을 통합해 강제되어야 한다.
- Actual: N개 연결은 각자 4 frame/s를 허용하며 user save도 lock 밖이다.
- Impact: 동일 capability를 가진 browser context가 rate 제한을 우회하고 unbounded queued turns로 availability/causality를 훼손할 수 있다.
- Suggested Fix: limiter와 inbound queue를 session coordinator가 소유하고 capability의 connection count/rotation/expiry 정책을 명시한다.
- Re-audit Method: 같은 session token의 2개 이상 실제 WebSocket에서 aggregate rate와 turn order를 검증한다.
- Owner: Security / Coder

## [FIN-F018] Provider URL egress policy — Re-audit #1

- Pass: Security
- Severity: Major
- Status: Verified
- Evidence: Gemini custom URL 금지, OpenRouter 공식 HTTPS 고정, LM Studio credential-free literal loopback, redirect off가 code/test와 일치한다.

## [FIN-F021] DOM output encoding/CSP — Re-audit #1

- Pass: Security
- Pattern: `SEC-008`
- Severity: Major
- Status: Needs Fix
- Summary: 알려진 세 text sink는 escape됐지만 공용 encoder가 attribute context를 보호하지 않고 external Provider model ID가 select `innerHTML`에 직접 들어간다.
- Evidence:
  - `api.js:75-79`의 `escapeHtml()`은 text context encoder이며 quote를 attribute용으로 보장하지 않는다.
  - `models.js:150`, `personas.js:192`는 external `m.model_id`를 `<option value="...">`에 raw 삽입한다.
  - Chrome DOM probe에서 hostile model ID가 별도 `<option id="injected">` node를 생성했다.
  - `tests/test_multi_audit_remediation.py:495-501`은 세 literal sink 부재만 검사해 attribute injection을 검출하지 않는다.
- Expected: Provider/LLM/DB 값은 textContent/DOM API 또는 실제 context-aware encoder를 사용해야 한다.
- Actual: CSP가 inline script 실행을 완화해도 DOM 구조와 option value가 외부 데이터에 의해 변조된다.
- Impact: model 선택 UI/POST body 변조와 DOM injection이 가능하다. CSP 설정 변경 시 script exploit으로 확대될 수 있다.
- Suggested Fix: option/input/data attribute를 DOM API(`option.value`, `option.textContent`, `element.dataset`)로 만들고 generic template interpolation을 제거한다.
- Re-audit Method: quotes/tags/entity/RTL payload를 external model fixture로 넣어 DOM node count/value와 CSP console을 실제 browser에서 검증한다.
- Owner: Security / Frontend

## [FIN-F022] secret/DB compensation — Re-audit #1

- Pass: Security
- Pattern: `SEC-001`
- Severity: Minor
- Status: Needs Fix
- Summary: same-kind write/delete compensation은 Verified지만 Provider kind 변경 시 이전 kind의 secret을 정리하지 않는다.
- Evidence: `provider_service.py:86-119`은 기존 secret을 old kind로 읽은 뒤 새 kind에 쓰지만 성공 시 old-kind `delete_key`가 없다. update API는 provider_kind 변경을 허용한다.
- Expected: Provider row가 참조하지 않는 old-kind credential이 남지 않아야 한다.
- Actual: OpenRouter↔Gemini kind 변경 성공 후 이전 암호화 token이 orphan으로 남을 수 있다.
- Impact: credential residue와 orphan scan 혼란이 남는다.
- Suggested Fix: kind transition을 금지하거나, DB 성공 뒤 old-kind secret을 보상 가능한 순서로 삭제하고 실패를 표면화한다.
- Re-audit Method: same-kind/new-key, kind-change success, DB failure, old-secret delete failure matrix를 검증한다.
- Owner: Security / Coder

## 7. Cross-Pass Conflicts

## [XPF-F001] green gate와 production path finding 충돌

- Related Findings: FIN-F001, FIN-F002, FIN-F004, FIN-F005, FIN-F008, FIN-F011, FIN-F013, FIN-F016, FIN-F017, FIN-F021
- Conflict: 253 tests/ruff/mypy/build/smoke는 PASS지만 valid reorder, valid legacy blob, cancel, multi-connection, hostile attribute payload를 포함하지 않는다.
- Resolution: 테스트 수와 broad smoke가 구체적 실패모드 evidence를 대체하지 않는다. 직접 production probe를 우선한다.
- Gate Impact: PASS 차단.
- Required Fix Before PASS: 각 재현을 deterministic regression으로 추가하고 production call path에서 해소한다.

## [XPF-F002] 문서 PASS와 최신 독립 판정 충돌

- Related Findings: FIN-F019
- Conflict: `spec.md`/roadmap/Turn 5는 완료/PASS를 선언하지만 Turn 6은 미해소 Major를 재현했다.
- Resolution: `audit_report_5.md`는 coder remediation claim으로 보존하고 본 보고서를 최신 독립 verdict로 사용한다.
- Gate Impact: 제품 문서 PASS 표기 복구 필요.

## 8. FIN-F001~FIN-F022 독립 ledger

| ID | 원 Severity | Turn 6 상태 | 핵심 판단 |
|---|---:|---|---|
| FIN-F001 | Major | Needs Fix | legacy blob 내부 character ID 불일치 |
| FIN-F002 | Major | Needs Fix | valid PromptOrder reorder에서 DynamicState 소실 |
| FIN-F003 | Major | Verified | bounded facts/hooks projection |
| FIN-F004 | Major | Needs Fix | assembler가 `kind`/`block_kind` 혼동 |
| FIN-F005 | Major | Needs Fix | post-turn analyzer input total cap 없음 |
| FIN-F006 | Major | Verified | Dynamic live state cap |
| FIN-F007 | Major | Verified | lore key validation |
| FIN-F008 | Major | Needs Fix | commitment substring agency bypass |
| FIN-F009 | Major | Verified | initial scene transaction |
| FIN-F010 | Major | Verified | bool flag round-trip |
| FIN-F011 | Major | Needs Fix | CancelledError durable failure 누락 |
| FIN-F012 | Major | Verified | single-turn contiguous provenance |
| FIN-F013 | Major | Needs Fix | input save가 session lock 밖, future history 유입 |
| FIN-F014 | Major | Needs Fix | migration blob domain identity 미갱신 |
| FIN-F015 | Major | Verified | state graph delete |
| FIN-F016 | Major | Needs Fix | cancel cleanup 및 Gemini sync non-stream calls |
| FIN-F017 | Major | Needs Fix | connection-local rate, multi-connection bypass |
| FIN-F018 | Major | Verified | provider URL policy |
| FIN-F019 | Major | Needs Documentation Recovery | PASS 과대주장 |
| FIN-F020 | Major | Verified | bounded codecs |
| FIN-F021 | Major | Needs Fix | external model ID attribute injection |
| FIN-F022 | Minor | Needs Fix | provider kind transition secret residue |

추가 finding:

| ID | Severity | 상태 | 요약 |
|---|---:|---|---|
| IMP-F003 | Major | Needs Fix | Lore/World Vibe Fill이 model response field를 잘못 사용 |
| DBG-F004 | Major | Needs Fix | failed/stopped session 재전송 불가 |
| DBG-F005 | Major | Needs Fix | session REST/UI history 무상한 |

## 9. Required Fixes Before PASS

1. `prompt_assembler.py`의 `selected[kind]`를 책임 key로 수정하고 모든 PromptOrder permutation을 검증한다.
2. legacy migration에서 DynamicState blob 내부 character ID까지 canonical mapping하고 valid blob round-trip을 추가한다.
3. player commitment provenance를 semantic negative fixture로 강화한다.
4. user message save부터 Provider/post-turn까지 session queue/single-writer가 소유하도록 바꾸고 aggregate rate를 적용한다.
5. assistant 저장 후 cancel/disconnect에 durable failed TurnResult를 기록한다.
6. post-turn analyzer recent history에 total byte/token cap을 적용한다.
7. Gemini validate/list/get을 nonblocking total-timeout 경계로 이동한다.
8. external model option을 DOM API로 만들고 Lore/World의 `model_id/display_name` field drift를 수정한다.
9. failed/stopped retry와 paginated/virtualized session history를 구현한다.
10. Provider kind transition secret cleanup을 닫는다.
11. 위 수정 뒤 `spec.md`, roadmap, implementation summary의 PASS/완료 표기를 최신 증거로 다시 동기화한다.

## 10. Accepted Risks

- DD-30의 비-POSIX permission soft-fail과 fsync 생략 Accepted Risk는 기존 owner/재검토 조건으로 유지한다.
- Python 3.16/3.17 및 Starlette/httpx migration warning은 Turn 5의 dependency 재검토 조건으로 유지한다.
- 실제 외부 Provider structured output 품질·비용과 Windows/macOS packaged behavior는 이번 포함 범위 밖이다.
- 이번 Turn 6에서 확인한 Major/Minor finding은 새 Accepted Risk로 수용하지 않았다.

## 11. Needs Spec Clarification

- `TOKEN_ESTIMATE_CHARS_PER_TOKEN=4`는 한국어에서 실제 tokenizer보다 작게 추정할 수 있다. “budget”이 MVP 추정치인지 hard provider context guarantee인지 명확히 해야 한다.
- `TurnCoordinator`가 process-local만 보장한다. 향후 multi-worker 실행을 금지할지 DB/global single-writer로 확장할지 운영 계약이 필요하다.
- 장기 session UI에서 기본으로 몇 개 turn을 로드하고 older snapshot을 어떻게 조회할지 pagination UX 계약이 필요하다.

## 12. 재감사 Checklist

- [ ] valid reordered PromptOrder에서 모든 enabled block과 source ID 보존
- [ ] valid legacy DynamicState blob row/payload canonical ID 일치
- [ ] question/conditional/negation commitment negative fixtures
- [ ] two-WebSocket aggregate rate와 strict turn causal order
- [ ] provider 중 cancel vs assistant 저장 후 cancel durable result
- [ ] 10×2 MiB history에도 analyzer input total cap
- [ ] blocking Gemini list/get/validate 중 health endpoint 응답성
- [ ] cached model field contract와 hostile model ID DOM test
- [ ] failed/stopped session retry
- [ ] 1,000/10,000-message session pagination/DOM bound
- [ ] provider kind transition secret matrix
- [ ] full pytest, ruff, mypy, compileall, JS syntax, scoped/full diff check
- [ ] PyInstaller, packaged health, REST/WS, Chrome visual + DevTools accessibility 가능 시 추가 검증
- [ ] 제품 문서와 최신 audit ledger 동기화

## 13. Final Decision

**HOLD**

Remediation은 구조를 실질적으로 개선했다. 특히 canonical AIPersona FK, live continuity, Scene/Dynamic codec, initial scene transaction, CAS, delete graph, Provider URL policy, CSP와 기본 WebSocket handshake는 이전보다 명확하고 테스트 가능하다.

그러나 포함 범위의 Critical/Major 후보를 실제 production path로 재검증한 결과 Major 15건과 Minor 1건이 남아 있다. `audit_report_5.md`의 “FIN-F001~FIN-F022 모두 Verified” 및 PASS는 유지할 수 없다. 위 Required Fixes와 결정적 regression을 완료한 뒤 새 numbered report로 다시 감사해야 한다.
