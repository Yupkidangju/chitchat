# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: 1
- Perspective: A04 — 보안·신뢰 경계·오류 복원력
- User Goal: RP 턴의 행위·캐릭터·장면·동적 상태·로어/월드·대화 계층을 양방향으로 연결하고, 필요한 최소 컨텍스트만 조립하며, 턴 수와 무관한 상한으로 사장 정보와 컨텍스트 폭주를 막고 연속성을 보장한다.
- Audit Basis: Standard-backed
- Standard Path: /mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md
- Report Contract: /home/eunho1/.codex/skills/multi-audit/references/report-contract.md
- Audit Date: 2026-08-28
- Working Tree: 현재 working tree를 감사 대상으로 삼았으며 이 보고서 외에는 수정하지 않았다.

## 2. Assigned Scope

다음 경계를 독립적으로 조사했다.

- 사용자 입력 및 WebSocket 텍스트 프레임
- REST/WebSocket API와 CORS/Origin 경계
- Provider 설정, custom base_url, Provider 응답 및 구조화 JSON 후처리
- SceneStatePatch, TurnResult, DynamicState의 Pydantic/DB 경계
- SQLite FK, unique, transaction, revision 동시성 및 세션 삭제
- ZSTD 압축 blob의 크기, 해동, 손상 처리
- 프롬프트 조립의 입력 수명·크기·상한과 Provider 스트림 누적
- 프론트 Inspector/상태 렌더링의 사용자·LLM 데이터 DOM sink
- 관련 문서, Python source, frontend, migrations, tests, manifests

## 3. Excluded and Uninspected Scope

- .git, dependency/cache/build/generated/vendor 트리
- docs/multi_audit/**의 기존 보고서 및 root audit_report_*.md
- 외부 Provider 실자격증명 호출, 외부 네트워크, 실제 배포/패키징
- 브라우저 수동 조작 및 브라우저에서의 XSS 실행
- 운영 데이터 변경 및 프로젝트 외부 파일 쓰기
- BUILD_GUIDE가 예고한 v1.2 전용 테스트 파일들은 현재 tree에 없어 실행하지 못했다: tests/test_scene_state.py, test_turn_result.py, test_scene_state_service.py, test_turn_analyzer.py, test_post_turn_transaction.py

## 4. Evidence Examined

### 문서 및 구현

- spec.md:263-270 — API 의존성 및 프론트 오류 렌더링 규칙
- spec.md:979-1108 — prompt/lore/context budget 계약
- spec.md:1366-1417 — secret/CORS 경계
- spec.md:1487-1829 — v1.2 SceneState/TurnResult, player agency, 실패, transaction, identity 정책
- designs.md:1400-1403 — Inspector는 textContent/안전한 DOM만 사용하고 innerHTML 금지
- DESIGN_DECISIONS.md:848-875 — secret fsync/비-POSIX 권한 Accepted Risk
- DESIGN_DECISIONS.md:878-956 — 후처리 timeout, optimistic concurrency, 단일 transaction 주장
- audit_roadmap.md:643-695,758-791 — v1.2 검증 기준
- src/chitchat/api/app.py:137-207, src/chitchat/main.py:44-63
- src/chitchat/api/routes/chat.py:84-87,245-318,321-455
- src/chitchat/api/routes/providers.py:27-34
- src/chitchat/domain/provider_contracts.py:54-158, src/chitchat/domain/scene.py:50-240
- src/chitchat/services/chat_service.py:58-327,334-383
- src/chitchat/services/post_turn_analyzer.py:34-246,308-453
- src/chitchat/services/prompt_service.py:24-189, src/chitchat/domain/prompt_assembler.py:24-194
- src/chitchat/services/dynamic_state_engine.py:50-242, src/chitchat/domain/dynamic_state.py:21-114
- src/chitchat/providers/openrouter_provider.py:48-254, lmstudio_provider.py:49-237, gemini_provider.py:46-222
- src/chitchat/db/models.py:302-398, src/chitchat/db/repositories.py:494-643,647-739
- alembic/versions/947fb5f9abf0_add_vibesmith_persona_and_dynamic_state_.py:38-64
- alembic/versions/a1c6a13881f4_create_scene_states_and_turn_results.py:23-103
- src/chitchat/secrets/key_store.py:53-367, src/chitchat/services/provider_service.py:58-254
- frontend/js/api.js:13-115, frontend/js/pages/chat_composer.js:34-538
- frontend/js/pages/personas.js:69-228, frontend/js/pages/lorebooks.js:151-160, frontend/js/pages/models.js:143-151

### 실행 증거

- PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider tests/test_e2e_acceptance.py -q → 17 passed
- PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider tests/test_migrations.py -q → 4 passed
- PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider tests/test_cors.py::TestCorsBypassValidation -q → 4 passed
- 지정 보안 묶음은 secret multiprocessing 테스트의 forkserver UNIX socket PermissionError 후 CORS TestClient 첫 케이스가 30초 이상 정지하여 중단했다. tests/test_secret_storage_policy.py 단독은 14 passed, 1 failed이며 실패는 TestKeyStoreMultiprocessing의 PermissionError: Operation not permitted이다. 환경 capability/fixture 실패로 기록하고 애플리케이션 PASS로 승격하지 않았다.
- CORS middleware를 httpx.ASGITransport로 직접 확인: http://localhost:8000은 Access-Control-Allow-Origin을 반환했고 http://evil.example.com은 해당 헤더가 없었다. 이는 HTTP middleware만 확인하며 WebSocket Origin은 확인하지 않는다.
- 경계 probe: ModelGenerationSettings(max_output_tokens=10**9), 2,000,000자 SendMessageRequest, 2,000,000자 ChatCompletionMessage가 모두 생성되었고 SceneStatePatch(expected_revision=1, characters_entered=['unlisted_persona'])가 적용되었다.
- 손상 blob probe: DynamicStateEngine().decompress_state(b'not-zstd') → ZstdError가 상위 복구 없이 발생했다.
- FK probe: foreign_keys=ON 실제 SQLite에서 DynamicState가 있는 세션의 ChatService.delete_session() → IntegrityError; 세션과 DynamicState가 남았다.
- FK identity probe: ChatProfile의 ai_persona_ids_json=['ai_1']와 PersonaCard가 없는 구성에서 apply_post_turn_result() → FOREIGN KEY constraint failed로 rollback되었다.
- 관련 Python source/tests에 PYTHONDONTWRITEBYTECODE=1 .venv/bin/ruff check 실행 → All checks passed.

## 5. Findings

### [A04-F001] WebSocket에 Origin·인증·세션 mutation guard가 없다

- Pass: Security / Resilience
- Pattern: SEC-003, SEC-007
- Area: WebSocket browser trust boundary, remote mutation
- Severity: Major
- Status: Confirmed
- Summary: HTTP CORS allowlist는 있으나 WebSocket handshake에는 적용되지 않는다. route는 Origin 또는 capability/auth token을 확인하지 않고 연결을 수락하며, 연결된 클라이언트의 임의 텍스트를 user message로 저장한다.
- Evidence:
  - src/chitchat/api/app.py:146-154는 HTTP CORSMiddleware만 구성한다. src/chitchat/main.py:57-62의 기본 loopback bind는 별도 WebSocket 인증이 아니다.
  - src/chitchat/api/routes/chat.py:321-355는 세션 존재만 확인한 뒤 accept한다. :404-418은 receive_text 결과를 스키마/길이 검증 없이 save_user_message로 보낸다.
  - frontend/js/pages/chat_composer.js:34-40은 ws URL과 session ID만 사용한다.
  - tests/test_cors.py:50-93은 HTTP GET/OPTIONS만 검사한다.
- Expected Basis: A04 공통 계약과 AI_AUDIT_DOC_STANDARD.md SEC-003/007. spec.md:1380-1383도 CORS가 방화벽이 아니며 loopback 결합이 필요하다고 명시한다.
- Actual: WebSocket Origin, 인증, 세션 capability 검사가 없다.
- Impact: 세션 ID가 노출된 악성 웹 페이지가 loopback WebSocket으로 대화를 읽고 메시지·Provider 비용을 발생시킬 수 있다. non-loopback 실행에서는 무인증 원격 mutation으로 확대된다.
- Suggested Action: handshake Origin allowlist와 세션 바인딩 capability/auth를 강제하고, non-loopback은 인증·allowlist 없이는 시작 실패로 한다. frame/message rate·size 제한도 둔다.
- Re-audit Method: 악성 Origin WebSocket의 연결 거부, 허용 Origin/token 조합의 접근 허용, non-loopback startup guard와 mutation 차단을 ASGI fixture로 검증한다.
- Confidence: High
- Notes: 브라우저 수동 실행은 제외했지만 handshake guard 부재는 정적 증거로 확정적이다.

### [A04-F002] custom Provider URL이 SSRF 및 API Key 유출 경계 없이 사용된다

- Pass: Security
- Pattern: SEC-001, SEC-003, SEC-007
- Area: Provider endpoint validation, credential-bearing outbound request
- Severity: Major
- Status: Confirmed
- Summary: base_url이 임의 문자열로 저장되고 OpenRouter의 Bearer API key가 그 주소로 그대로 전송된다. HTTPS/호스트/private-network 정책이 없다.
- Evidence:
  - src/chitchat/api/routes/providers.py:27-34의 base_url은 scheme/host/길이 검증이 없다.
  - src/chitchat/domain/provider_contracts.py:54-67와 src/chitchat/services/provider_service.py:95-105도 URL 정책이 없다.
  - src/chitchat/providers/openrouter_provider.py:48-58은 base_url과 Bearer header를 만들고 :79-83,124-128,208-213에서 요청한다.
  - src/chitchat/providers/lmstudio_provider.py:49-51,67-69,114-120,190-197도 임의 endpoint로 요청한다.
  - probe에서 http://127.0.0.1:9/internal이 두 adapter의 resolved base URL로 그대로 남았고 OpenRouter header가 Bearer REDACTED_TEST_KEY로 생성되었다.
- Expected Basis: custom endpoint가 의도된 기능일 수 있으므로 제거를 요구하지 않는다. 다만 A04 SEC-001/003/007에 따라 key-bearing endpoint는 scheme·TLS·host·private/link-local 정책을 코드로 강제해야 한다.
- Actual: API key와 prompt가 arbitrary HTTP(S) endpoint로 전달될 수 있다.
- Impact: 악성 설정·오타·local endpoint 변조가 key를 attacker endpoint로 보내거나 내부 metadata/admin endpoint를 SSRF할 수 있다. HTTP custom endpoint에서는 credential이 평문 전송된다.
- Suggested Action: provider별 URL policy, key-bearing HTTPS/allowlist, private/link-local opt-in, redirect/DNS rebinding 검증을 도입한다.
- Re-audit Method: mock transport에서 blocked scheme/host/private IP/redirect와 HTTP key header를 assert하고 허용 custom endpoint의 request capture를 검증한다.
- Confidence: High
- Notes: custom endpoint 지원과 credential egress 통제를 분리해 판정했다.

### [A04-F003] 입력·Provider 응답·상태·전체 prompt에 턴 독립적 크기 상한이 없다

- Pass: Security / Resilience
- Pattern: SEC-006, TEST-001
- Area: request/frame limits, stream accumulation, context resource budget
- Severity: Major
- Status: Confirmed
- Summary: WebSocket 입력은 SendMessageRequest를 거치지 않는다. message/chunk/max output/memory/blob/worldbook/history 전체에 공통 hard limit이 없어 큰 입력 또는 무한/거대 Provider 응답이 메모리·DB·비용을 소진시킨다.
- Evidence:
  - src/chitchat/api/routes/chat.py:84-87은 REST content에 min_length만 두고 :404-418은 raw text를 저장한다.
  - src/chitchat/domain/provider_contracts.py:117-124의 max_output_tokens는 ge=1만 있고 :129-158의 message/delta/raw에도 max length가 없다.
  - src/chitchat/services/chat_service.py:236-240은 전체 history를 읽고 :274-290은 full_text를 끝까지 누적한다.
  - src/chitchat/services/post_turn_analyzer.py:167-174는 분석 응답을 무제한 누적하고 :194-237은 character_updates.memories를 개수 제한 없이 추가한다.
  - src/chitchat/services/vibe_fill_service.py:133-165,300-331,442-535도 응답/raw response를 무제한 누적한다.
  - src/chitchat/domain/dynamic_state.py:87-109의 memories/events 및 src/chitchat/db/models.py:317,367의 BLOB에는 저장 byte 상한이 없다.
  - probe에서 10**9 output token과 2,000,000자 입력이 모두 수용되었다.
- Expected Basis: 사용자 C3, spec.md:990-997,1067-1089,1603-1616,1661-1667. history/event/lore/state/provider 입력에는 턴 수와 무관한 상한과 폐기 규칙이 있어야 한다.
- Actual: 분석 호출에 적힌 2048 output만 일부 설정이고 boundary 전반에서 강제되지 않는다.
- Impact: memory/CPU/SQLite 고갈, Provider 비용·지연, UI 정지, 거대 state와 prompt poisoning이 가능하다.
- Suggested Action: HTTP body/WebSocket frame, provider chunk/total bytes, max output, dynamic memories/events/raw metadata와 BLOB에 hard cap을 두고 초과 시 stream을 취소/저장 거부한다.
- Re-audit Method: fake provider infinite chunk/million-memory/large JSON과 large WebSocket frame으로 bounded failure, no partial row, failed result, 턴 독립 자원 사용을 검증한다.
- Confidence: High
- Notes: 단순 품질 문제가 아니라 untrusted LLM/Provider 응답의 availability/integrity 경계 문제다.

### [A04-F004] 총 prompt budget이 fixed block·Worldbook·snapshot까지 닫히지 않는다

- Pass: Resilience / Context Safety
- Pattern: SEC-006, TEST-001
- Area: context budget enforcement, stale input lifetime
- Severity: Major
- Status: Confirmed
- Summary: history만 일부 trim되고 fixed block과 모든 enabled Worldbook entry는 먼저 포함된다. 총 token이 context budget을 넘어도 거부하지 않아 oversized prompt와 사장 정보 재유입이 가능하다.
- Evidence:
  - spec.md:990-995,1067-1089는 world/history/output 예산과 prompt preview 24000자 계약을 둔다.
  - src/chitchat/services/prompt_service.py:137-144는 선택된 Worldbook의 모든 entry를 wb_blocks에 넣고 world 5000 token cap을 적용하지 않는다. lore만 :146-164에서 matcher cap을 사용한다.
  - src/chitchat/domain/prompt_assembler.py:63-97은 fixed blocks를 전부 모은 뒤 history budget을 계산하고, available <= 0이면 context_budget // 2로 바꾼다. :175-179는 total_tokens를 계산하지만 초과를 거부하지 않는다.
  - src/chitchat/services/chat_service.py:236-254는 전체 messages를 읽고 :155-173은 snapshot block 전체를 저장한다.
- Expected Basis: 사용자 C2/C3 및 spec.md:981-997,1067-1089. 최종 block 합계가 model budget 안에 있어야 하고 world/history/preview 수명과 크기가 상한 안에 있어야 한다.
- Actual: fixed/world/snapshot 초과를 막는 allocator 또는 reject가 없다.
- Impact: context overflow/provider rejection, 지연, DB snapshot 팽창, 오래된 Worldbook 정보의 지속적 재유입이 발생한다.
- Suggested Action: 단일 deterministic budget allocator로 모든 block class를 cap/evict하고 fixed/current 초과는 명시적 validation error로 중단한다. DB query와 snapshot도 row/byte cap을 적용한다.
- Re-audit Method: 거대 WorldEntry와 긴 history에서 total_tokens <= budget_tokens, Provider message 크기, loaded row/byte 수를 assert한다.
- Confidence: High
- Notes: lore 12개/3000 token 제한은 전체 prompt budget을 대신하지 못한다.

### [A04-F005] LLM 후처리 결과가 persona allowlist·player agency 경계를 코드로 검증하지 않는다

- Pass: Security / Data Integrity
- Pattern: SEC-005, IMP-003
- Area: SceneStatePatch/TurnResult authorization
- Severity: Major
- Status: Confirmed
- Summary: prompt 지시는 있으나 SceneStatePatch 적용기는 ChatProfile 허용 persona 집합과 대조하지 않는다. player_commitments/facts도 user text와 비교 없이 LLM JSON을 저장한다.
- Evidence:
  - spec.md:1620-1638은 허용 ChatProfile AI persona 밖의 character ID를 거부하고 :1642-1648은 미선언 행동/사실 승격을 금지한다.
  - src/chitchat/domain/scene.py:72-141은 current character/event 및 revision만 확인하고 :159-186은 형식/중복/교집합만 검증한다.
  - src/chitchat/services/post_turn_analyzer.py:82-101은 persona IDs를 state load에만 사용하고 :188-192는 allowlist 없이 patch를 적용한다.
  - src/chitchat/services/post_turn_analyzer.py:438-452는 player_commitments/established_facts/unresolved_hooks를 raw data.get으로 넣고, :335-355의 규칙은 prompt일 뿐 hard enforcement가 아니다.
  - :195-237은 동일 character_updates를 모든 dynamic_states에 적용한다.
  - probe에서 characters_entered=['unlisted_persona'] patch가 성공했다.
- Expected Basis: 사용자 C1/C4와 spec.md:1631-1648. LLM은 제안자이며 canonical persona/event/flag/revision 경계를 우회할 수 없어야 한다.
- Actual: 형식상 유효한 arbitrary character가 revision을 증가시키며 권위 상태가 되고, commitment/fact와 character update가 모델 지시만으로 저장된다.
- Impact: 허위 캐릭터/사실/상태가 다음 prompt에 영속 재유입되고 미선언 player action이 기록된다. 한 캐릭터 분석이 모든 캐릭터 상태를 오염시킬 수 있다.
- Suggested Action: ChatProfile canonical registry와 session ownership을 적용 시점에 검증하고, commitments/facts를 user/assistant evidence와 대조한다. per-character schema/key allowlist와 위반 시 failed 결과를 둔다.
- Re-audit Method: 미등록 character, 없는 event, 미선언 이동/동의, NPC 주장, 다중 persona malicious JSON fixture를 실행해 revision/다른 state 보존을 확인한다.
- Confidence: High
- Notes: LLM prompt는 보안 boundary가 아니다.

### [A04-F006] ZSTD/JSON state blob의 해동 상한과 손상 복구 경계가 없다

- Pass: Security / Resilience
- Pattern: SEC-006, DBG-001
- Area: compressed blob decompression, corrupt state recovery
- Severity: Major
- Status: Confirmed
- Summary: DynamicState/SceneState blob에 application max_output_size, compressed/uncompressed budget, schema version, quarantine/fallback이 없다. 손상 예외가 API와 후처리 상위 경계로 전파된다.
- Evidence:
  - src/chitchat/services/dynamic_state_engine.py:172-187은 decompress(blob)를 직접 호출한다.
  - src/chitchat/services/prompt_service.py:56-64, src/chitchat/api/routes/chat.py:195-204,259-265, src/chitchat/services/post_turn_analyzer.py:49-80도 직접 해동/JSON parse를 수행한다. Analyzer scene load는 provider try 블록 이전이다.
  - src/chitchat/db/models.py:317,367의 state_blob에는 byte cap이 없다.
  - b'not-zstd' probe는 ZstdError를 발생시켰다.
  - secret corrupt test는 있으나 scene/dynamic corrupt test는 없다.
- Expected Basis: A04 corrupt/decompression 요구와 사용자 C3/C5. 정상·악성·손상 state는 bounded failure와 복구 가능한 baseline/failed result로 처리되어야 한다.
- Actual: corrupt blob은 API 500 또는 stream failure가 되고, 큰 frame은 schema validation 전에 해동될 수 있다.
- Impact: 세션별 영구 채팅 불능, worker memory 고갈, 반복 재시도마다 같은 장애, failed TurnResult 누락이 가능하다.
- Suggested Action: bounded streaming decompression, size metadata, schema/magic 검증, quarantine/diagnostic 상태와 baseline 또는 명시적 422/503을 도입한다.
- Re-audit Method: invalid/truncated/oversized/invalid UTF-8/JSON/schema fixture를 API/prompt/analyzer에 주입해 bounded response와 state/result preservation을 검증한다.
- Confidence: High
- Notes: zstandard library 안전성과 애플리케이션 data boundary는 별개다.

### [A04-F007] 후처리 persistence 실패·취소가 failed TurnResult를 잃고 revision을 거짓 보고한다

- Pass: Resilience
- Pattern: DBG-001, TEST-001
- Area: post-turn failure normalization, cancellation window
- Severity: Major
- Status: Confirmed
- Summary: assistant message 저장 후 analyzer/UoW가 실패하면 예외를 기록하고 failed, 1만 반환한다. failed TurnResult를 별도 저장하지 않고 정확한 source revision도 읽지 않는다. 같은 Task가 post-turn 중 cancel될 수 있다.
- Evidence:
  - src/chitchat/services/chat_service.py:287-305는 assistant 저장 후 post-turn을 호출한다.
  - :349-365는 analyzer/UoW를 호출하고 :380-383은 모든 예외를 삼켜 return "failed", 1을 한다.
  - :307-312는 done을 보낼 수 있지만 GET turn-result는 404가 될 수 있고 revision은 항상 1이다.
  - src/chitchat/api/routes/chat.py:364-399는 post-turn까지 포함한 streaming Task를 cancel하며 chat_service.py:314-319는 이를 stream error로 보낸다.
  - fault injection에서 apply_post_turn_result RuntimeError 시 post_turn_failure_return=failed 1이었고 failed result 저장이 없었다.
  - spec.md:1653-1667,1692-1703과 DESIGN_DECISIONS.md:898-904,942-949는 assistant 보존, failed result 저장, scene 보존, post-processing을 stream error로 승격하지 않음을 요구한다.
- Expected Basis: 위 v1.2 failure/transaction 계약과 C5.
- Actual: assistant만 남은 채 분석 원인과 fallback 결과가 없어지고, WebSocket done/error와 API 상태가 불일치한다.
- Impact: 다음 턴 연속성이 깨지고 Inspector가 결과를 조회하지 못한다. cancel-after-save는 사용자 의도와 무관하게 일반 stream error가 된다.
- Suggested Action: provider stream cancellation과 post-turn lifecycle을 분리하고 failure-only transaction으로 sanitized error/source revision/fallback mode를 저장한다. rollback 후 실제 revision으로 done metadata를 만든다.
- Re-audit Method: invalid JSON, UoW fault, timeout, cancel/disconnect after assistant save를 주입해 assistant 1개, failed result 1개, scene unchanged, 정확한 revision, no spurious error를 assert한다.
- Confidence: High
- Notes: UoW 내부 rollback 존재만으로 상위 failure normalization이 충족되지 않는다.

### [A04-F008] ChatProfile의 AIPersona ID와 DynamicState의 PersonaCard FK가 서로 다르다

- Pass: Security / Data Integrity
- Pattern: IMP-001, DBG-001
- Area: cross-table identity and persistence boundary
- Severity: Major
- Status: Confirmed
- Summary: runtime ChatProfile은 ai_personas ID를 참조하지만 DynamicStateRow는 persona_cards.id FK를 요구한다. Analyzer는 전자의 ID를 후자에 넣어 정상 legacy 세션의 dynamic state 저장을 실패시킨다.
- Evidence:
  - src/chitchat/db/models.py:115-140,212-227,274-317은 AIPersona, ChatProfile ID 목록, PersonaCard/DynamicState를 별도 체계로 정의한다.
  - src/chitchat/services/post_turn_analyzer.py:82-100은 cp.ai_persona_ids_json ID로 DynamicState를 만들고, src/chitchat/db/repositories.py:600-617은 mapping 없이 insert한다.
  - alembic/versions/947fb5f9abf0_add_vibesmith_persona_and_dynamic_state_.py:38-48은 character_id → persona_cards.id FK다.
  - FK identity probe에서 ai_1만 있는 ChatProfile와 PersonaCard 없음 구성의 apply_post_turn_result가 FOREIGN KEY constraint failed로 rollback됐다.
- Expected Basis: 사용자 C1/C5와 spec.md:1526-1530,1669-1703. 선택한 canonical character와 저장 FK가 같아야 한다.
- Actual: UI가 생성하는 AIPersona만으로는 post-turn DynamicState 저장이 불가능하다.
- Impact: 정상 대화마다 후처리 상태/TurnResult 저장이 실패하고 A04-F007의 failed result 누락으로 이어진다.
- Suggested Action: AIPersona/PersonaCard canonical ID 또는 mapping 계층을 확정하고 analyzer/UoW 입구에서 session membership·FK 존재를 검증한다.
- Re-audit Method: UI 생성 AIPersona만으로 new session→stream→post-turn을 mock provider로 실행하고, missing/mismatched persona의 원자적 failed 처리를 확인한다.
- Confidence: High
- Notes: 실제 FK-enabled SQLite 저장 실패를 독립 재현했다.

### [A04-F009] 세션별 stream serialization과 Scene revision CAS가 없다

- Pass: Resilience / Concurrency
- Pattern: DBG-002, TEST-001
- Area: per-session concurrency, optimistic locking, duplicate state rows
- Severity: Major
- Status: Probable
- Summary: 여러 WebSocket/client가 같은 세션을 동시에 stream할 수 있지만 per-session lock/queue가 없다. Scene revision은 Python read-compare 후 일반 update이고 DynamicState unique key도 없다.
- Evidence:
  - src/chitchat/services/chat_service.py:58의 _current_task는 선언만 되고 :183-327에서 사용되지 않는다. src/chitchat/api/routes/chat.py:428-433은 연결마다 Task를 만든다.
  - chat_service.py:293-297은 concurrent message가 섞인 전체 목록에서 msgs[-2]를 user로 추론한다.
  - src/chitchat/db/repositories.py:551-577,579-589는 scene row를 읽고 Python 비교 후 일반 update/commit하며 SQL conditional UPDATE/lock이 없다.
  - src/chitchat/db/models.py:325-327 및 migration 947fb5f9abf0:50-51의 DynamicState index는 unique=False이고 repository :667-676은 첫 row만 반환한다.
  - v1.2 전용 concurrency/transaction 테스트 파일이 없다.
- Expected Basis: spec.md:1622-1629,1692-1703, DESIGN_DECISIONS.md:933-940, audit_roadmap.md:685-695의 optimistic conflict/rollback 계약과 C5.
- Actual: 두 analyzer가 같은 revision을 읽어 모두 Python check를 통과할 수 있고 마지막 update가 앞 patch를 덮을 수 있다. 중복 state 또는 SQLite lock 오류에 대한 결정적 결과 계약도 없다.
- Impact: user/assistant 연결 혼선, scene patch 유실, duplicate state 선택, revision/TurnResult 불일치가 가능하다.
- Suggested Action: session single-writer/async lock, DB UPDATE WHERE revision=expected CAS, unique(character_id,session_id), stream 시작 시 user ID/turn 고정을 도입한다.
- Re-audit Method: 두 WebSocket과 fake provider를 동시에 실행해 한 commit/한 conflict, no duplicate, 정확한 revision을 확인한다.
- Confidence: Medium-High
- Notes: lock/CAS 부재는 확정적이나 정확한 interleaving runtime은 제외되어 Probable로 분류했다.

### [A04-F010] v1.2 상태가 있는 세션 삭제가 FK 오류로 중단된다

- Pass: Resilience / Data Integrity
- Pattern: DBG-001, TEST-001
- Area: cascade deletion, relation cleanup
- Severity: Major
- Status: Confirmed
- Summary: delete_session은 messages를 먼저 지운 뒤 session만 삭제한다. DynamicState session FK와 TurnResult message FK에는 필요한 cascade가 없어 상태가 있는 세션 삭제가 IntegrityError로 실패한다.
- Evidence:
  - src/chitchat/services/chat_service.py:89-95는 message delete 후 session delete만 한다.
  - src/chitchat/db/models.py:311-316,340-342,381-386의 FK에는 ondelete cascade가 없다.
  - 947fb5f9abf0:38-48 및 a1c6a13881f4:34-49도 dynamic/session 또는 turn/message FK에 cascade를 선언하지 않는다.
  - 실제 foreign_keys=ON SQLite probe에서 delete_session이 IntegrityError를 내고 remaining_session=True, remaining_dynamic_state=True였다.
  - audit_roadmap.md:673-683은 session deletion cascade를 acceptance로 명시하지만 전용 테스트가 없다.
- Expected Basis: 사용자 삭제 CTA, audit_roadmap.md:678-683, A04 persistence/missing-relation 요구.
- Actual: 삭제가 중간 단계에서 실패해 사용자에게 500이 전파되고 데이터가 남는다. FK를 끄면 orphan이 된다.
- Impact: 세션/프롬프트 데이터 삭제 불가, 재시도 불일치, scene/turn/dynamic/memory graph 잔류가 발생한다.
- Suggested Action: 전체 session graph를 한 transaction에서 삭제하고 child FK/ORM cascade를 명시적으로 일치시킨다. 실패 시 전체 rollback과 진단을 보장한다.
- Re-audit Method: no-state, scene-only, dynamic+memory, turn-result+messages fixture를 real FK SQLite에서 삭제하며 child count와 rollback을 assert한다.
- Confidence: High
- Notes: probe는 임시 SQLite만 사용했고 운영 DB는 변경하지 않았다.

### [A04-F011] LLM/DB 데이터가 Inspector 상태 렌더러에서 escape 없이 innerHTML에 삽입된다

- Pass: Security / Frontend Trust Boundary
- Pattern: SEC-008
- Area: DOM XSS, LLM-generated state rendering
- Severity: Major
- Status: Confirmed
- Summary: 문서는 모든 외부 값을 textContent/안전한 DOM으로 렌더링하라고 하지만 emotional state, memory trigger, activation key, realism/model 값 일부가 escape 없이 HTML template에 삽입된다.
- Evidence:
  - spec.md:263-270과 designs.md:1400-1403은 innerHTML 직접 주입을 금지한다.
  - src/chitchat/services/post_turn_analyzer.py:212-227은 Provider JSON trigger/emotional_state를 DynamicState에 저장하고 src/chitchat/domain/dynamic_state.py:27-38의 trigger_type은 max/schema 제한도 없다.
  - frontend/js/pages/chat_composer.js:199-203은 state.emotional_state를 직접 삽입하고 :220-229는 m.trigger를 escape하지 않는다.
  - frontend/js/pages/lorebooks.js:151-160은 activation_keys.join 결과를 직접 삽입하고 frontend/js/pages/personas.js:69-81,218-228의 realism_level, frontend/js/pages/models.js:149-151의 Provider model_id도 일부 sink에서 escape하지 않는다.
- Expected Basis: SEC-008, spec.md:269, designs.md:1403. user/Provider/LLM/DB data는 untrusted이고 context별 escaping이 필요하다.
- Actual: malicious Provider JSON 또는 저장된 key/value를 state/Inspector/page 재조회 시 HTML로 해석할 수 있다.
- Impact: same-origin SPA XSS로 무인증 REST/WS API를 호출해 세션·프로필·Provider 설정과 prompt metadata를 읽거나 변경할 수 있다.
- Suggested Action: 동적 텍스트는 textContent/DOM node construction으로 렌더링하고 attribute encoder/CSP를 사용한다. state/LLM schema도 bounded enum/string validation을 둔다.
- Re-audit Method: trigger/emotional state/activation key/model ID에 quote-breaking 및 event payload fixture를 넣어 DOM harness에서 script/event 실행이 없는지 검증한다.
- Confidence: High
- Notes: 브라우저 실행은 제외했지만 금지된 sink와 untrusted source의 연결은 확정적이다.

### [A04-F012] 후처리 30초 timeout이 전체 wall-clock deadline으로 강제되지 않는다

- Pass: Resilience
- Pattern: DBG-001, TEST-001
- Area: Provider timeout, cancellation propagation, blocking SDK
- Severity: Major
- Status: Confirmed
- Summary: Analyzer는 timeout_seconds=30을 ProviderProfileData에 넣지만 outer asyncio timeout/wait_for가 없다. HTTPX read timeout은 전체 stream deadline이 아니며 Gemini는 synchronous SDK iterator를 async 함수 안에서 순회한다.
- Evidence:
  - src/chitchat/services/post_turn_analyzer.py:158-170은 30초 값을 넣고 직접 async for를 수행한다. src/chitchat/services/chat_service.py:349-358에도 deadline wrapper가 없다.
  - openrouter_provider.py:79,124,208 및 lmstudio_provider.py:67,117,191은 httpx client timeout만 사용한다.
  - src/chitchat/providers/gemini_provider.py:188-196은 generate_content_stream 결과를 일반 for로 소비하며 profile timeout을 사용하지 않는다.
  - source 검색에서 wait_for/asyncio.timeout/max_output_size는 없고 provider client timeout만 확인되었다.
  - spec.md:1661-1667과 DESIGN_DECISIONS.md:942-948은 30초 hard timeout을 명시한다.
- Expected Basis: A04 timeout 요구 및 v1.2 30초 운영 기준. slow Provider가 세션을 영구 streaming에 두지 않고 failed normalization으로 복구되어야 한다.
- Actual: slow-drip 또는 blocking Provider가 30초 뒤에도 Task/event loop를 점유할 수 있다.
- Impact: worker/event-loop starvation, 다른 세션 지연, cancel 무효화, assistant 저장 후 failed result 누락이 발생한다.
- Suggested Action: Analyzer 전체를 outer wall-clock deadline으로 감싸고 timeout을 failed-result transaction으로 변환한다. blocking SDK는 cancellable worker/async 경계를 둔다.
- Re-audit Method: no-yield, slow-drip, blocking Gemini mock을 실행해 정확한 deadline, task cleanup, session state, failed TurnResult를 검증한다.
- Confidence: High
- Notes: 외부 Provider는 호출하지 않고 정적 timeout 경계만 판정했다.

### [A04-F013] Secret store와 Provider DB 변경이 원자적이지 않고 cleanup 실패를 무시한다

- Pass: Security / Resilience
- Pattern: SEC-001
- Area: secret lifecycle transaction, partial commit
- Severity: Minor
- Status: Confirmed
- Summary: Provider 저장은 KeyStore write를 DB upsert보다 먼저 하고 DB 실패 시 보상 삭제가 없다. Provider 삭제는 KeyStore 삭제 예외를 warning만 남기고 DB 삭제를 계속한다.
- Evidence:
  - src/chitchat/services/provider_service.py:82-105에서 set_key 후 providers.upsert를 호출한다.
  - :125-136은 delete_key의 모든 예외를 삼킨 뒤 model cache/provider row를 삭제한다.
  - src/chitchat/secrets/key_store.py:248-267,288-299,355-367의 file atomic replace는 DB transaction과 결합되지 않는다.
  - spec.md:1368-1378은 secret_ref와 secret 저장 경계를 정의한다.
- Expected Basis: SEC-001과 A04 partial commit 요구. Provider row/reference와 credential lifecycle 결과가 사용자 저장/삭제 결과와 일치해야 한다.
- Actual: DB 실패 후 orphan encrypted token이 남거나 delete failure 후 token이 남는다.
- Impact: credential residue와 stale secret 진단 혼란이 생긴다. same-user 공격 모델은 DD-30 Accepted Risk지만 lifecycle 불일치는 남는다.
- Suggested Action: DB/secret 변경을 보상 가능한 workflow로 만들고 cleanup 실패를 성공으로 숨기지 않는다. orphan scan과 fault injection을 둔다.
- Re-audit Method: key write 성공/DB unique failure, key delete lock/permission failure, provider kind update failure에서 file/ref/row 상태를 확인한다.
- Confidence: High
- Notes: POSIX chmod/fsync 절충 자체는 DESIGN_DECISIONS.md:848-875의 명시적 Accepted Risk로 별도 차단 finding으로 올리지 않았다.

## 6. Uncertainties and Clarifications Needed

- 제품은 로컬 loopback 앱으로 문서화되어 있으나 WebSocket cross-origin 사용 허용 여부가 별도 계약에 없다. A04-F001은 현재 hardening gap으로 판정했으며 원격 모드에는 인증/allowlist가 필요하다.
- OpenRouter/LM Studio arbitrary custom endpoint가 의도된 범위인지 명세가 없다. custom endpoint를 유지해도 key-bearing HTTPS와 private-network 정책은 별도 확정해야 한다.
- browser manual/XSS 실행, real Provider, multi-process concurrency는 제외 또는 sandbox 제한으로 실제 exploit/interleaving을 실행하지 못했다. 정적 source와 mock/SQLite probe 범위에서만 판정했다.
- v1.2 문서는 구현 완료/전체 테스트 통과라고 주장하지만 전용 도메인/analyzer/UoW 테스트 파일이 현재 tree에 없다. 이는 A04 Major 재감사의 전제 공백이다.
- DynamicState가 PersonaCard를 canonical로 해야 하는지 AIPersona를 canonical로 해야 하는지 명확화가 필요하다. 현재 runtime ID/FK 불일치와 저장 실패는 재현되었다.

## 7. Perspective Decision

- Decision: HOLD
- Rationale: A04-F001~A04-F012에 Major 보안/복원력 차단 finding이 남아 있다. WebSocket mutation 경계, arbitrary provider credential egress, 무제한 input/output/blob/context, LLM authority bypass, post-turn failure loss, FK identity mismatch, concurrency CAS 부재, deletion failure, DOM XSS, timeout 미강제로는 사용자 C3/C5와 안전한 RP 연속성을 증명할 수 없다.
- Gate Impact: 현재 A04 관점에서 PASS, PASS WITHIN STATED SCOPE, PASS WITH KNOWN RISKS를 판정하지 않는다. A04-F013 Minor는 Major gate 해소 뒤 secret lifecycle을 재검토한다.
- Required Re-audit Entry: 구현/문서 담당자는 이 보고서의 각 finding을 읽고, 계약 변경 시 관련 문서를 먼저 갱신한 뒤 수정해야 한다. 이후 bounded input/output/blob, WebSocket Origin/auth, Provider URL policy, persona/FK mapping, transaction fault/cancel/timeout, concurrency CAS, deletion cascade, DOM sink 회귀 증거를 같은 working tree에서 재감사해야 한다.

