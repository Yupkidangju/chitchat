# Final Multi-Audit Report — Turn 1

## 1. Audit Metadata

- Project: `chitchat`
- Project Root: `/mnt/Projects_SSD/python/chitchat`
- Audit Date: 2026-08-28 (Asia/Seoul)
- Audit Mode: Standard-backed multi-agent audit
- Standard: `/mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md`
- User Goal: 살아있는 채팅식 RP를 위해 캐릭터 행동, 장면, 동적 상태, 로어·월드, 턴 결과, 다음 프롬프트가 양방향으로 연결되고, 방향성에 맞는 최소 컨텍스트만 사용하며, 장기 세션에서도 폭주 없이 일관성을 유지하는지 판정한다.
- Audited Tree: 현재 working tree의 미커밋 변경을 포함한다.
- Source Change Policy: 감사 산출물 외 소스·테스트·설정·제품 문서는 수정하지 않았다.
- Final Decision: **REWORK REQUIRED**
- Finding Summary: Critical 0, Major 21, Minor 1

현재 구조에는 SceneState, TurnResult, DynamicState, Lorebook, PromptAssembler라는 필요한 재료가 존재한다. 그러나 이 재료들이 하나의 권위 있는 턴 상태와 bounded context lifecycle로 닫히지 않았다. 특히 신규 세션의 첫 SceneState 생성이 실패하고, 캐릭터 ID 그래프가 분열되며, 저장된 DynamicState와 TurnResult가 다음 생성 프롬프트로 충분히 역전파되지 않는다. 따라서 현재 구현은 사용자가 목표로 한 “유동적·유기적으로 연동되는 살아있는 RP”를 충족하지 않는다.

## 2. User Goal and Decision Basis

이번 감사는 다음 다섯 기준으로 판정했다.

1. `C1 — 양방향 인과`: user action → assistant → TurnResult/SceneState/DynamicState → 다음 assistant 방향이 하나의 추적 가능한 흐름이어야 한다.
2. `C2 — 관련성`: 현재 입력과 플레이 방향에 필요한 persona, scene, active continuity, lore/world, recent turns만 선택되어야 한다.
3. `C3 — bounded lifecycle`: history, memory, event, hook, world/lore, Provider input/output, snapshot의 크기와 수명이 턴 수와 무관한 상한을 가져야 한다.
4. `C4 — 일관성`: trimming/compaction 이후에도 장면, 캐릭터 관계, 확정 사실, 미해결 훅, player agency와 role 순서가 유지되어야 한다.
5. `C5 — 무결성`: session 단위 직렬화, idempotency, revision/version CAS, transaction rollback, failure record와 결정적 회귀 테스트가 있어야 한다.

판정은 문서의 완료 주장보다 현재 호출 경로, DB 제약, 실행 probe와 테스트 증거를 우선했다.

## 3. Scope and Exclusions

### Included

- 제품·설계·운영 문서, 변경 이력, 기존 감사 표준
- Python domain/services/db/API/provider/config 및 Alembic
- chat/prompt/lore/world/persona/scene/turn/dynamic-state 호출 경로
- Vanilla JS 채팅, Prompt/Turn/Scene Inspector와 프로필/PromptOrder 흐름
- tests, dependency manifests, build scripts와 PyInstaller 문서
- 입력, Provider, WebSocket, DB blob, DOM, secret 등 신뢰 경계

### Excluded

- `.git`, `.venv`, cache, build, generated, vendor tree
- 실제 외부 Provider 자격증명 호출과 모델 품질 자체
- 실제 배포·릴리스, PyInstaller fresh-machine 실행
- 실제 브라우저 수동 상호작용과 exploit 실행
- Windows/macOS 실기 검증 및 운영 데이터 변경

제외 범위는 현재 판정의 한계이며 PASS 근거로 사용하지 않았다.

## 4. Work-Surface Inventory

| Surface | Primary Evidence | Result |
| --- | --- | --- |
| Product/contract authority | `spec.md`, `DESIGN_DECISIONS.md`, `designs.md`, `implementation_summary.md`, `audit_roadmap.md`, `BUILD_GUIDE.md`, `README.md`, `CHANGELOG.md` | v1.2 완료/PASS 주장과 실제 파일·테스트가 불일치 |
| Turn runtime | `chat_service.py`, `chat.py`, `post_turn_analyzer.py` | first-turn, failure, timeout, concurrency 경계 미완성 |
| Context planning | `prompt_service.py`, `prompt_assembler.py`, `lorebook_matcher.py` | 전체 예산 allocator·관련성·연속 history 정책 미완성 |
| Character/state graph | persona routes/UI, `models.py`, `dynamic_state*.py` | PersonaCard/AIPersona/FK 분열, state reverse flow 단절 |
| Persistence/migration | `repositories.py`, Alembic revisions, `migrations.py` | UoW 일부 강점은 있으나 CAS, unique, partial recovery, delete graph 결함 |
| Frontend | chat modules, lore/profile/prompt-order modules | state visibility는 있으나 contract drift와 unsafe DOM sink 존재 |
| Tests/build | 232-test collection, targeted pytest, ruff, mypy, build docs | 기존 gate 일부 통과, v1.2 핵심 결정적 테스트 부재 |
| Trust boundaries | WebSocket, Provider URL, blob decompression, secret lifecycle | Major 경계 결함 다수 |

## 5. Agent Allocation and Rationale

총 4개 독립 감사 에이전트를 사용했다. 기본 3-pass에 사용자의 핵심인 컨텍스트 생명주기·성능·연속성을 별도 관점으로 분리했다.

| Agent | Perspective | Rationale |
| --- | --- | --- |
| A01 | 목표·계약·문서·구현·기능 정합성 | 양방향 계층 연결과 완료 주장 대조 |
| A02 | 컨텍스트 생명주기·성능·연속성 | 관련성, O(N) 성장, TTL/resolve/compaction 집중 검사 |
| A03 | 런타임·아키텍처·테스트·데이터 무결성 | 실제 turn/UoW/migration/concurrency/timeout 경로 검사 |
| A04 | 보안·신뢰 경계·오류 복원력 | untrusted input/Provider/LLM/DB/DOM과 두 번째 데이터 무결성 검사 |

데이터 무결성은 A02, A03, A04가 독립적으로 증거를 제시했으므로 고위험 coverage 요건을 충족한다.

## 6. Immutable Source Report Manifest

- Manifest: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/source_report_manifest.json`
- Manifest SHA-256: `97c833731f522fc238591d34faab002b7dd9c0791273fb3befb932309cf75467`
- Sidecar: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/source_report_manifest.sha256.json`
- Missing Source Reports: `[]`

| Immutable Report | SHA-256 |
| --- | --- |
| `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/sub_audit_01_organic_contract.md` | `9fdfb5c9fb84a1571f6d500ec64ae5c39efeef907f65bb524e0bec25073b66b3` |
| `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/sub_audit_02_context_lifecycle.md` | `f95b2c176dc851ec52388a7a14d854e9d625849328212294602ef85e087c0a6c` |
| `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/sub_audit_03_runtime_integrity.md` | `5613e6c9ce0c161bdd1fe04c83b0dfba521d65a3c30ed6a98c65820a8ceefc7e` |
| `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/sub_audit_04_security_resilience.md` | `84352b5bc8284a1f5073637c36c61a0e871640f439afe87830e27de02ef24174` |

## 7. Evidence and Commands

주요 직접 실행 결과:

- `.venv/bin/ruff check --no-cache src tests` → PASS
- `.venv/bin/mypy --no-incremental src/chitchat` → PASS, 53 source files
- `pytest --collect-only -q -p no:cacheprovider` → 232 tests collected; v1.2 전용 scene/turn/analyzer/UoW 테스트 없음
- 메인 표적 pytest → 53 passed, 2 warnings
- A03의 환경 의존 항목 제외 표적 pytest → 218 passed, 2 deselected
- `new_id('scene')` → `ValueError` 재현
- context budget 100에 8,000자 Worldbook fixed block → `total_tokens=2002`, budget 초과 재현
- Dynamic memory/event 0/50/100개 → analyzer prompt 3,392/36,596/69,796자 증가 재현
- 중복 content history에서 최신 user가 assistant role로 전송되는 문제 재현
- 빈 activation key가 unrelated text와 매칭되는 문제 재현
- `SceneState(scene_flags={'ready': True})`가 bool을 거부하는 문제 재현
- 2,000,000자 입력과 `max_output_tokens=10**9`가 validation을 통과하는 문제 재현
- 손상 ZSTD blob이 복구 경계 없이 `ZstdError`를 내는 문제 재현
- `git diff --binary` SHA-256은 감사 시작과 통합 직전 모두 `369576b0c114b484c7b487e76a3bfd70ebc979bc3b72e3eedce92a7fb0cabc19`로 동일했다. 보고서 경로 밖 tracked content 변경은 관찰되지 않았다.

전체 pytest는 일부 환경/fixture 경로에서 완료 증거를 얻지 못했다. 이를 애플리케이션 FAIL로 단정하지 않았지만 release PASS 증거로도 사용하지 않았다. `git diff --check`는 감사 전부터 존재한 trailing whitespace/EOF 문제로 실패했다.

## 8. Coverage Gap Check

| Work Surface / Audit Question | Assigned Agents | Evidence | Coverage | Follow-up |
| --- | --- | --- | --- | --- |
| C1 행위↔캐릭터↔장면↔다음 응답 | A01, A02, A03 | production call path, FK probe, prompt call-site search | Covered | FIN-F001~F003, F008~F011 |
| C2 방향 기반 최소 context | A01, A02, A03, A04 | assembler/lore/world code, budget/PromptOrder probes | Covered | FIN-F004~F007, F012 |
| C3 턴 독립 상한·폐기 | A01, A02, A03, A04 | N-growth probe, input/output/blob checks | Covered | FIN-F005~F007, F012, F020 |
| C4 trimming 후 연속성 | A01, A02, A03 | role collision, stale history, fact/hook projection evidence | Covered | FIN-F003, F012 |
| C5 transaction·concurrency·recovery | A02, A03, A04 | UoW/FK/migration/failure/timeout evidence | Covered | FIN-F011, F013~F016 |
| 문서·테스트·빌드 gate | A01, A03 | document map, test collection, ruff/mypy/pytest | Covered | FIN-F019 |
| API/Provider/DOM 신뢰 경계 | A04 + main | route/provider/DOM source and probes | Covered | FIN-F017, F018, F020~F022 |
| 실제 브라우저 시각·접근성 | A01, A04 | static source only | Partially Covered | browser re-audit required |
| Live Provider quality/cost | None | explicitly not executed | Excluded | mock/recorded then optional live gate |
| Packaged multi-OS runtime | None | explicitly not executed | Excluded | release-phase fresh-machine smoke |

사용자 핵심 목표와 Major 가능 영역에 미해소 coverage gap은 없다. Partially Covered/Excluded 항목은 현재 REWORK REQUIRED 판정을 완화하지 않는다.

## 9. Canonical Findings

### 9.1 Pass 1 — Implementation Compliance

### [FIN-F001] 캐릭터 권위 모델과 ID/FK 그래프가 분열됨

- Sources: A01-F001, A02-F002, A03-F002, A04-F008
- Severity: Major
- Status: Confirmed
- Summary: UI/API는 `PersonaCard(pc_)`, ChatProfile/PromptService는 `AIPersona(ai_)`, DynamicState FK는 다시 `persona_cards.id`를 사용한다.
- Verified Evidence: `personas.py`, `chat_profiles.js`, `prompt_service.py`, `post_turn_analyzer.py`, `models.py:302-315`; FK ON probe는 `ai_` DynamicState insert를 거부했다.
- Expected Basis: 하나의 캐릭터가 정적 persona, 동적 state, scene membership, prompt에서 같은 canonical identity를 사용해야 한다.
- Actual/Impact: VibeSmith 캐릭터가 prompt에서 빠지거나 post-turn transaction이 FK로 실패한다.
- Required Action: canonical character entity를 승인하고 ChatProfile/API/resolver/FK/migration을 일괄 정렬한다. 두 모델을 유지한다면 명시적 mapping table과 migration을 둔다.
- Re-audit Method: fresh DB에서 Vibe Fill → ChatProfile → turn → DynamicState/TurnResult → next prompt를 FK ON end-to-end로 검증한다.
- Synthesis Rationale: 네 관점이 같은 identity root cause를 독립 확인했다.

### [FIN-F002] DynamicState가 다음 생성 프롬프트에 역전파되지 않음

- Sources: A01-F002, A02-F001, A03-F003
- Severity: Major
- Status: Confirmed
- Summary: `build_dynamic_prompt_block()`과 assembler 인자는 있으나 production `PromptService`가 state를 조회하거나 `dynamic_state_text`를 전달하지 않는다.
- Verified Evidence: `prompt_service.py:24-189`, `prompt_assembler.py:36-83`, `dynamic_state_engine.py:189-242`와 caller 검색.
- Expected Basis: 관계·감정·기억 변화가 다음 캐릭터 행동을 제약해야 한다.
- Actual/Impact: state는 저장·표시되더라도 RP 생성 방향에는 영향을 주지 않는 고립 데이터다.
- Required Action: per-character bounded live-state projection을 ContextPlanner에 연결하고 revision/source ID를 snapshot에 기록한다.
- Re-audit Method: 서로 다른 trust/emotion/memory fixture가 다음 Provider request를 다르게 만드는지 확인한다.
- Synthesis Rationale: C1의 역방향 연결이 실제 호출 경로에서 없다.

### [FIN-F003] TurnResult의 확정 사실·미해결 훅이 live continuity로 승격되지 않음

- Sources: A01-F006, A02-F006, A03-F006
- Severity: Major
- Status: Confirmed
- Summary: `established_facts`, `unresolved_hooks`, `player_commitments`, `npc_actions`는 append-only JSON과 Inspector에만 남고 다음 prompt가 읽는 bounded projection이 없다.
- Verified Evidence: `post_turn_analyzer.py:438-452`, `repositories.py:558-569`, `prompt_service.py:51-181`; turn_results next-context caller 없음.
- Expected Basis: history가 잘려도 현재 사실과 unresolved continuity가 유지되고 resolved 항목은 사라져야 한다.
- Actual/Impact: patch 없는 약속·갈등·복선이 history trimming 후 소실되며 장기 RP가 재생성/모순된다.
- Required Action: `ActiveContinuity` projection을 도입해 fact/hook status, priority, provenance, resolution, TTL을 bounded 형태로 유지한다.
- Re-audit Method: hook/fact 생성 후 원문 history가 잘린 장기 fixture에서 active만 유지되고 resolved는 재유입되지 않는지 확인한다.
- Synthesis Rationale: TurnResult는 audit log일 뿐 live state가 아니다.

### [FIN-F004] PromptOrder 계약 drift가 현재 사용자 입력을 제거할 수 있음

- Sources: A01-F003, A02-F010
- Severity: Major
- Status: Confirmed
- Summary: 신규 ChatProfile은 빈 order를 저장하고 UI는 backend가 모르는 `dynamic_state`/`user_message` 또는 문자열 배열을 저장한다.
- Verified Evidence: `chat_profiles.js:179`, `prompt_order.js`, `provider_contracts.py`, `prompt_service.py:83-87`; empty order probe는 messages/blocks 0개였다.
- Expected Basis: system/current input은 필수이며 unknown/duplicate/missing block은 fail closed해야 한다.
- Actual/Impact: 플레이 트리거인 현재 user action 자체가 Provider 요청에서 사라지거나 조립이 TypeError로 중단된다.
- Required Action: 단일 strict `PromptOrderItem(kind, enabled, order_index)` schema, server default, migration, required-block validator를 둔다.
- Re-audit Method: UI create/save/reload 후 system/current input이 정확히 한 번 포함되고 invalid order가 4xx인지 검증한다.
- Synthesis Rationale: 문서·frontend·backend의 동일 public contract drift다.

### [FIN-F007] Lore activation relevance predicate가 빈 키를 허용함

- Sources: A01-F013, A02-F011
- Severity: Major
- Status: Confirmed
- Summary: 빈/공백 activation key가 모든 대화와 일치해 무관한 lore를 매 턴 주입한다.
- Verified Evidence: `lorebook_matcher.py:54-63`; direct probe에서 unrelated text에 빈-key entry가 반환됐다.
- Expected Basis: current/recent direction과 관련된 lore만 선택해야 한다.
- Actual/Impact: stale lore가 12-entry/3,000-token quota를 차지하고 필요한 context를 밀어낸다.
- Required Action: API/domain 저장 경계와 matcher 양쪽에서 strip, non-empty, dedupe를 강제한다.
- Re-audit Method: empty/whitespace/duplicate/casefold fixture로 unrelated=0과 deterministic result를 확인한다.
- Synthesis Rationale: bounded quota가 잘못된 relevance predicate를 보완하지 못한다.

### [FIN-F008] 다중 캐릭터 attribution과 LLM state authority 검증이 없음

- Sources: A01-F007, A02-F012, A03-F007, A03-F008, A04-F005
- Severity: Major
- Status: Confirmed
- Summary: 첫 캐릭터 state만 분석 prompt에 넣고 단일 `character_updates`를 모든 캐릭터에 적용한다. patch character ID와 player commitment/fact는 코드 allowlist/evidence 검증이 없다.
- Verified Evidence: `post_turn_analyzer.py:82-101,188-237,308-333,438-452`, `scene.py:72-186`; unknown character patch probe가 성공했다.
- Expected Basis: 변화 대상은 character_id별로 귀속되고 LLM은 제안자일 뿐 canonical authority가 아니어야 한다.
- Actual/Impact: 한 NPC의 감정·기억이 다른 NPC에 복제되고 유령 캐릭터나 미선언 player action이 영속 상태가 될 수 있다.
- Required Action: per-character result schema, session ChatProfile allowlist, evidence/provenance validation, invalid patch whole-transaction reject를 도입한다.
- Re-audit Method: 두 캐릭터 중 한 명만 언급한 fixture와 malicious unknown/player-agency fixture를 검증한다.
- Synthesis Rationale: attribution·authorization·reference integrity의 공통 root cause다.

### [FIN-F010] bool Scene flag 계약이 구현에서 거부됨

- Sources: A01-F009
- Severity: Major
- Status: Confirmed
- Summary: 명세의 `PrimitiveFlag = str | int | bool`과 sample은 bool을 허용하지만 validator가 bool을 int로 다시 판정해 거부한다.
- Verified Evidence: `scene.py:25-47`; `SceneState(scene_flags={'ready': True})` ValidationError 재현.
- Expected Basis: 문서화된 bool flag의 model→patch→DB→prompt round-trip.
- Actual/Impact: 일반적인 true/false 장면 사건이 분석 실패로 바뀐다.
- Required Action: strict bool/int 분기를 계약대로 수정하고 세 타입 round-trip test를 추가한다.
- Re-audit Method: bool/int/string patch를 UoW와 다음 prompt까지 검증한다.
- Synthesis Rationale: 단독 finding이지만 실행 증거가 명확하다.

### [FIN-F019] v1.2 완료/PASS 문서와 실제 테스트·파일 책임표가 충돌함

- Sources: A01-F012, A02-F014, A03-F015
- Severity: Major
- Status: Confirmed
- Summary: 문서는 구현 완료·전체 232 tests PASS를 주장하지만 계획 checkbox는 미완료이고 명시된 핵심 모듈/테스트 파일이 존재하지 않는다.
- Verified Evidence: `spec.md §19.1`, `implementation_summary.md §12`, `audit_roadmap.md Phase 13`, `BUILD_GUIDE.md §12`, 232-test collection과 missing file check.
- Expected Basis: 완료 주장은 파일 책임표와 TR-SC01~12 결정적 증거에 연결되어야 한다.
- Actual/Impact: 기존 232 tests가 새 v1.2 runtime 경로를 검증하지 않아 중대한 결함이 PASS 아래 숨는다.
- Required Action: 현재 PASS를 철회하고 실제 구조에 맞는 문서·테스트 manifest를 복구한다.
- Re-audit Method: named v1.2 tests, full no-cache gate, build/fresh DB evidence와 문서 checkbox를 일치시킨다.
- Synthesis Rationale: 표적 테스트 통과와 새 기능 검증은 별개다.

### 9.2 Pass 2 — Debug / Engineering Quality

### [FIN-F005] 단일 global context budget과 입력·출력 hard cap이 없음

- Sources: A01-F004, A02-F004, A03-F004, A04-F003, A04-F004
- Severity: Major
- Status: Confirmed
- Summary: 모든 enabled WorldEntry와 fixed block을 먼저 넣고 history만 자른다. WebSocket/input, Provider stream/output, snapshot에도 공통 byte/token cap이 없다.
- Verified Evidence: `prompt_service.py:137-145`, `prompt_assembler.py:63-179`, `chat.py:404-418`, `chat_service.py:274-290`; budget 100에서 total 2,002와 2,000,000자 입력 수용을 재현했다.
- Expected Basis: system/current input과 output reserve를 보장하면서 모든 후보가 하나의 budget allocator를 통과해야 한다.
- Actual/Impact: context overflow, 최신 대화 유실, 메모리/DB/비용 고갈이 가능하다.
- Required Action: source/priority/relevance/TTL/token-cost를 가진 candidate 기반 `ContextPlanner`를 만들고 전체 input/output/snapshot/blob hard cap을 강제한다.
- Re-audit Method: oversized world/lore/persona/scene/history/provider fixture에서 total≤available, current input 보존, bounded rejection을 확인한다.
- Synthesis Rationale: fixed context와 untrusted size 경계는 같은 global budget 부재에서 발생한다.

### [FIN-F006] DynamicState memory/event와 analyzer input이 O(N)으로 성장함

- Sources: A01-F005, A02-F003, A03-F005
- Severity: Major
- Status: Confirmed
- Summary: memories/events는 append-only 무상한이고 analyzer가 첫 DynamicState 전체 JSON을 매 턴 재주입한다. UoW는 MemoryRow 전체를 삭제·재삽입한다.
- Verified Evidence: `dynamic_state.py:87-109`, `dynamic_state_engine.py:84-140`, `post_turn_analyzer.py:308-333`, `repositories.py:622-637`; prompt 3,392→36,596→69,796자 증가 재현.
- Expected Basis: active state와 archive가 분리되고 live prompt/write cost는 턴 수와 무관해야 한다.
- Actual/Impact: 사장 이벤트·기억이 계속 영향을 주고 분석 token/latency/write cost가 선형 증가한다.
- Required Action: active memory/event cap, importance, TTL, resolve/supersede, durable summary와 archive를 분리하고 bounded serializer를 사용한다.
- Re-audit Method: 1/100/1,000턴에서 prompt/blob/write rows가 상한 내이며 중요한 continuity만 유지되는지 측정한다.
- Synthesis Rationale: ZSTD는 lifecycle/LLM token 문제를 해결하지 않는다.

### [FIN-F009] 신규 세션 SceneState 초기화가 깨져 첫 후처리가 실패함

- Sources: A01-F008, A02-F007, A03-F001
- Severity: Major
- Status: Confirmed
- Summary: `create_session()`은 SceneState를 만들지 않고 lazy backfill은 `new_id('scene')`를 사용해 항상 ValueError를 낸다.
- Verified Evidence: `chat_service.py:62-70`, `post_turn_analyzer.py:49-76`, `ids.py:15-30`; direct probe에서 ValueError 재현.
- Expected Basis: 세션 생성 시 revision 1 SceneState가 정확히 한 행 존재해야 한다.
- Actual/Impact: 새 세션의 first turn부터 Scene/Turn persistence와 next-scene context가 동작하지 않는다.
- Required Action: ChatSession과 기본 SceneState 생성을 하나의 transaction으로 묶고 lazy path를 복구/제거한다.
- Re-audit Method: POST session 직후 scene GET, 첫 success/failure turn, revision 1을 검증한다.
- Synthesis Rationale: migration backfill은 신규 세션 lifecycle을 대체하지 못한다.

### [FIN-F011] UoW 실패가 durable failed TurnResult로 보존되지 않음

- Sources: A01-F010, A02-F009, A03-F009, A04-F007
- Severity: Major
- Status: Confirmed
- Summary: assistant 저장 후 UoW가 실패하면 `('failed', 1)`만 반환하고 failed TurnResult를 저장하지 않는다.
- Verified Evidence: `chat_service.py:287-383`, `repositories.py:521-643`; catch 경로에 failure record write가 없고 revision을 1로 고정한다.
- Expected Basis: assistant는 보존하되 실패 원인·source revision·fallback mode를 조회 가능한 결과로 남겨야 한다.
- Actual/Impact: Inspector 404, 잘못된 revision, retry/repair 불가능 상태가 남는다.
- Required Action: analysis failure와 persistence failure를 분리하고 idempotent durable failure/repair policy를 설계한다.
- Re-audit Method: invalid JSON, FK, DB lock, duplicate, revision conflict 각각에서 assistant 1/result 1/state invariant를 확인한다.
- Synthesis Rationale: 내부 rollback과 상위 failure normalization은 별도 책임이다.

### [FIN-F012] history trimming이 role·연속성·비용을 보존하지 않음

- Sources: A01-F014, A02-F005, A03-F012
- Severity: Major
- Status: Confirmed
- Summary: 전체 history를 매 턴 로드·순회하고 모든 truncated ID를 snapshot에 저장한다. oversized 최신 메시지는 건너뛰고 오래된 메시지를 재선택하며 동일 content는 role을 잘못 복원한다.
- Verified Evidence: `repositories.py:414-422`, `prompt_assembler.py:104-186`; 최신 user가 assistant role로 emitted되는 direct probe 재현.
- Expected Basis: bounded contiguous recent turns와 정확한 role/id provenance.
- Actual/Impact: O(N) query/bookkeeping, O(N²) snapshot 누적 가능성과 player/NPC role 역전이 생긴다.
- Required Action: DB token/turn cursor query, contiguous turn-pair selection, original message ID/role 보존, bounded truncation diagnostics를 도입한다.
- Re-audit Method: duplicate content, oversized latest, odd/even turns, 1,000-turn fixture에서 role/order/query rows/snapshot bytes를 검증한다.
- Synthesis Rationale: 성능과 continuity가 같은 index/provenance 손실에서 발생한다.

### [FIN-F013] session single-writer·idempotency·DB CAS/unique가 없음

- Sources: A01-F015, A01-F017, A02-F008, A03-F010, A04-F009
- Severity: Major
- Status: Confirmed guard gap / Probable race impact
- Summary: per-session lock/queue가 없고 user↔assistant를 `msgs[-2]`로 추론한다. Scene update는 conditional SQL CAS가 아니며 DynamicState pair unique/version check도 없다.
- Verified Evidence: `chat_service.py:58,293-305`, `chat.py:428-432`, `repositories.py:551-619`, `models.py:325-328`.
- Expected Basis: 한 session의 turn은 single-writer이며 duplicate/retry/stale update가 transaction 전체에서 거부되어야 한다.
- Actual/Impact: concurrent send 시 message pairing, turn number, scene/dynamic state가 last-writer-wins 또는 중복 상태가 될 수 있다.
- Required Action: `TurnCoordinator` single-writer, request idempotency key, explicit user_message_id, `UPDATE ... WHERE revision/version=expected`, composite unique를 둔다.
- Re-audit Method: deterministic barrier로 두 WebSocket/send/retry를 경쟁시켜 정확히 한 commit/한 conflict/no duplicate를 확인한다.
- Synthesis Rationale: 정확한 race 재현은 제외됐지만 필요한 guard가 없다는 사실은 확인됐다.

### [FIN-F014] partial DB가 v1.2 table 없이 head로 stamp됨

- Sources: A01-F011, A02-F013, A03-F014
- Severity: Major
- Status: Confirmed
- Summary: v0.2 columns만 있으면 `alembic_version` 없이도 head로 stamp해 Scene/Turn migration을 건너뛴다.
- Verified Evidence: `migrations.py:59-97`, `a1c6...py:23-103`; 현재 tests는 v1.2 table/backfill topology를 assert하지 않는다.
- Expected Basis: fresh/legacy/partial DB 모두 필수 tables와 session별 SceneState를 가져야 한다.
- Actual/Impact: startup 성공 로그 뒤에 `scene_states`/`turn_results`가 없을 수 있다.
- Required Action: revision/schema topology 검증과 단계별 recovery 또는 명시적 fail-stop을 구현한다.
- Re-audit Method: v0.1, v0.2, scene-only, turn-only, missing-version fixture를 검증한다.
- Synthesis Rationale: 세 관점의 임시 DB probe가 같은 결과를 지지한다.

### [FIN-F015] v1.2 상태가 있는 세션 삭제가 FK로 실패함

- Sources: A01-F016, A03-F013, A04-F010
- Severity: Major
- Status: Confirmed
- Summary: message를 먼저 삭제하지만 TurnResult message FK와 DynamicState session FK에 필요한 cascade/삭제 순서가 없다.
- Verified Evidence: `chat_service.py:89-95`, `models.py:302-398`, 관련 migrations; FK ON fixture에서 IntegrityError가 재현됐다.
- Expected Basis: session graph의 보존/삭제 정책과 원자적 cleanup.
- Actual/Impact: 사용자가 state가 있는 세션을 삭제할 수 없거나 FK OFF 환경에서는 orphan이 남는다.
- Required Action: archive 여부를 결정한 뒤 전체 child graph를 한 transaction과 일관된 FK/ORM cascade로 처리한다.
- Re-audit Method: no-turn/failed/applied/dynamic-only session 삭제와 rollback을 검증한다.
- Synthesis Rationale: lifecycle 종료도 유기적 데이터 그래프의 일부다.

### [FIN-F016] 30초 전체 timeout과 nonblocking Provider 경계가 없음

- Sources: A03-F011, A04-F012
- Severity: Major
- Status: Confirmed
- Summary: `timeout_seconds=30`은 설정일 뿐 outer wall-clock deadline이 없고 Gemini sync stream을 event loop에서 일반 `for`로 소비한다.
- Verified Evidence: `post_turn_analyzer.py:158-173`, `gemini_provider.py:188-215`; `asyncio.timeout/wait_for` caller 없음.
- Expected Basis: slow/no-yield Provider도 deadline 후 failed result와 task cleanup으로 끝나야 한다.
- Actual/Impact: event-loop starvation, cancel/disconnect 무효화, session streaming 고착이 가능하다.
- Required Action: 공통 total deadline, cancellable adapter/executor, stream close와 failure transaction을 구현한다.
- Re-audit Method: no-yield, slow-drip, blocking SDK, disconnect mock을 검증한다.
- Synthesis Rationale: I/O idle timeout은 전체 operation deadline이 아니다.

### [FIN-F020] compressed state blob에 bounded decode·schema recovery가 없음

- Sources: A04-F006
- Severity: Major
- Status: Confirmed
- Summary: Scene/Dynamic blob을 max output size, schema version, quarantine 없이 직접 decompress/JSON parse한다.
- Verified Evidence: `dynamic_state_engine.py:172-187`, `prompt_service.py:56-64`, `chat.py:259-265`, `post_turn_analyzer.py:49-80`; invalid blob은 `ZstdError`를 냈다.
- Expected Basis: corrupt/oversized state는 bounded하고 진단 가능한 방식으로 실패해야 한다.
- Actual/Impact: 세션별 영구 500/stream failure와 decompression resource risk가 있다.
- Required Action: compressed/uncompressed byte cap, schema version, checksum/quarantine, 명시적 recovery response를 둔다.
- Re-audit Method: invalid/truncated/oversized/old-schema fixture를 모든 decode caller에 주입한다.
- Synthesis Rationale: 단독 관점 finding이지만 main probe로 직접 확인했다.

### 9.3 Pass 3 — Security

### [FIN-F017] WebSocket Origin/auth/session mutation guard가 없음

- Sources: A04-F001
- Severity: Major
- Status: Confirmed
- Summary: route는 세션 존재만 확인하고 Origin/token/frame size를 검증하지 않은 채 accept하고 raw text를 저장한다.
- Verified Evidence: `chat.py:321-455`; CORS middleware는 WebSocket handshake guard가 아니다.
- Expected Basis: loopback 앱도 browser-origin mutation과 non-loopback exposure를 명시적으로 통제해야 한다.
- Actual/Impact: 세션 ID를 아는 악성 페이지/클라이언트가 대화·비용·상태를 변조할 수 있다.
- Required Action: Origin allowlist, session capability/auth, non-loopback fail-closed, frame/rate limit를 둔다.
- Re-audit Method: allowed/evil Origin과 missing/valid token WebSocket ASGI fixture를 실행한다.
- Synthesis Rationale: 단독 보고서이지만 원본 route를 main이 직접 재확인했다.

### [FIN-F018] custom Provider URL이 SSRF/API Key egress를 통제하지 않음

- Sources: A04-F002
- Severity: Major
- Status: Confirmed
- Summary: arbitrary base URL에 scheme/host/private-network/TLS 정책 없이 OpenRouter Bearer key와 prompt를 전송한다.
- Verified Evidence: `providers.py`, `provider_service.py`, `openrouter_provider.py:48-128`, `lmstudio_provider.py:49-120`.
- Expected Basis: custom endpoint 기능과 credential egress 통제는 분리되어야 한다.
- Actual/Impact: key 유출, HTTP 평문 전송, internal endpoint SSRF가 가능하다.
- Required Action: provider별 URL policy, key-bearing HTTPS/allowlist, private/link-local opt-in, redirect/DNS rebinding 검증을 둔다.
- Re-audit Method: mock transport에서 blocked scheme/private IP/redirect와 allowed endpoint를 검증한다.
- Synthesis Rationale: 소스에서 key-bearing arbitrary URL 경로가 직접 연결된다.

### [FIN-F021] LLM/DB 값이 unsafe `innerHTML` sink에 들어감

- Sources: A04-F011
- Severity: Major
- Status: Confirmed
- Summary: emotional state, memory trigger, lore activation key 등 untrusted 값 일부가 escaping 없이 template/innerHTML에 삽입된다.
- Verified Evidence: `chat_composer.js:199-229`, `lorebooks.js:151-162`; 문서는 safe DOM/textContent를 요구한다.
- Expected Basis: Provider/LLM/user/DB 문자열은 DOM text로만 렌더링해야 한다.
- Actual/Impact: same-origin SPA XSS가 API/WS mutation으로 연결될 수 있다.
- Required Action: DOM node/textContent 또는 일관된 context-aware encoder와 CSP를 사용한다.
- Re-audit Method: event/attribute-breaking fixture를 브라우저 DOM harness로 검증한다.
- Synthesis Rationale: source-to-sink 연결을 main이 직접 재확인했다.

### [FIN-F022] Secret store와 Provider DB lifecycle이 원자적이지 않음

- Sources: A04-F013
- Severity: Minor
- Status: Confirmed
- Summary: key write 후 DB upsert 실패 보상이 없고 key delete 실패를 warning으로 숨긴 채 Provider 삭제를 계속한다.
- Verified Evidence: `provider_service.py:82-136`, `key_store.py`의 독립 file transaction.
- Expected Basis: credential와 DB reference lifecycle 결과가 일치해야 한다.
- Actual/Impact: orphan encrypted token 또는 stale secret 진단 혼란이 남는다.
- Suggested Action: 보상 가능한 workflow, orphan scan, cleanup failure surface를 추가한다.
- Re-audit Method: key-write/DB-fail 및 key-delete-fail fault injection을 수행한다.
- Synthesis Rationale: 기존 DD-30 Accepted Risk와 다른 cross-store lifecycle 문제다.

## 10. Critical/Major Direct Re-verification

| Canonical Finding | Directly Checked By Main | Evidence Re-opened or Command Re-run | Result | Gate Impact |
| --- | --- | --- | --- | --- |
| FIN-F001 | Yes | persona/UI/prompt/model FK call path | Confirmed | PASS blocked |
| FIN-F002 | Yes | dynamic-state caller search | Confirmed | PASS blocked |
| FIN-F003 | Yes | TurnResult write/read and PromptService callers | Confirmed | PASS blocked |
| FIN-F004 | Yes | empty PromptOrder probe and frontend/backend schema | Confirmed | PASS blocked |
| FIN-F005 | Yes | budget/input/output probes | Confirmed | PASS blocked |
| FIN-F006 | Yes | 0/50/100 memory/event prompt growth probe | Confirmed | PASS blocked |
| FIN-F007 | Yes | empty activation key probe | Confirmed | PASS blocked |
| FIN-F008 | Yes | multi-character loop and unknown character patch path | Confirmed | PASS blocked |
| FIN-F009 | Yes | `new_id('scene')` probe | Confirmed | PASS blocked |
| FIN-F010 | Yes | bool SceneState validation probe | Confirmed | PASS blocked |
| FIN-F011 | Yes | assistant/UoW catch path | Confirmed | PASS blocked |
| FIN-F012 | Yes | duplicate-content role probe and full-history query | Confirmed | PASS blocked |
| FIN-F013 | Yes | task/message pairing, revision update, index definitions | Confirmed guard gap | PASS blocked |
| FIN-F014 | Yes | migration stamp path and v1.2 revision | Confirmed | PASS blocked |
| FIN-F015 | Yes | delete order and FK definitions | Confirmed | PASS blocked |
| FIN-F016 | Yes | analyzer/provider timeout call path | Confirmed | PASS blocked |
| FIN-F017 | Yes | WebSocket accept/mutation route | Confirmed | PASS blocked |
| FIN-F018 | Yes | provider URL→Authorization request path | Confirmed | PASS blocked |
| FIN-F019 | Yes | docs, missing tests, 232 collection | Confirmed | PASS blocked |
| FIN-F020 | Yes | invalid ZSTD probe and decode callers | Confirmed | PASS blocked |
| FIN-F021 | Yes | DOM source/sink lines | Confirmed | PASS blocked |

직접 재검증하지 못한 Critical/Major finding은 없다.

## 11. Cross-Report Conflicts

1. **Test status**: 표적 테스트, ruff, mypy는 통과했지만 전체 pytest는 환경/fixture 문제로 완료 증거가 없었다. 이는 source finding을 반증하지 않으며 “기존 테스트 일부 PASS, v1.2 gate 미입증”으로 판정했다.
2. **Canonical character**: AIPersona와 PersonaCard 중 어느 쪽을 유지할지는 명세 결정이 필요하다. 선택은 미확정이나 현재 ID/FK 단절과 runtime 실패는 Confirmed다.
3. **`no_change` 의미**: 문서는 DynamicState도 불변이라고 쓰지만 구현은 scene patch가 없어도 캐릭터 state를 갱신한다. 상태 분류 계약을 명확히 하기 전 PASS할 수 없다.
4. **Concurrency**: guard/CAS/unique 부재는 Confirmed지만 실제 두-client interleaving exploit은 실행 제외로 Probable이다. 예방 계약 자체가 없어 Major를 유지했다.

## 12. Finding Adjudication Ledger

| Source Findings | Decision | Canonical Finding | Rationale |
| --- | --- | --- | --- |
| A01-F001, A02-F002, A03-F002, A04-F008 | Merged | FIN-F001 | character identity root cause |
| A01-F002, A02-F001, A03-F003 | Merged | FIN-F002 | DynamicState reverse flow missing |
| A01-F006, A02-F006, A03-F006 | Merged | FIN-F003 | TurnResult live projection missing |
| A01-F003, A02-F010 | Merged | FIN-F004 | PromptOrder contract drift |
| A01-F004, A02-F004, A03-F004, A04-F003, A04-F004 | Merged | FIN-F005 | global budget/size boundary absent |
| A01-F005, A02-F003, A03-F005 | Merged | FIN-F006 | O(N) dynamic retention |
| A01-F013, A02-F011 | Merged | FIN-F007 | blank lore relevance predicate |
| A01-F007, A02-F012, A03-F007, A03-F008, A04-F005 | Merged | FIN-F008 | attribution/LLM authority/reference validation |
| A01-F008, A02-F007, A03-F001 | Merged | FIN-F009 | Scene first-turn lifecycle |
| A01-F009 | Accepted | FIN-F010 | direct bool contract defect |
| A01-F010, A02-F009, A03-F009, A04-F007 | Merged | FIN-F011 | failed result durability |
| A01-F014, A02-F005, A03-F012 | Merged | FIN-F012 | history provenance/performance |
| A01-F015, A01-F017, A02-F008, A03-F010, A04-F009 | Merged | FIN-F013 | concurrency/idempotency/CAS/unique |
| A01-F011, A02-F013, A03-F014 | Merged | FIN-F014 | partial migration topology |
| A01-F016, A03-F013, A04-F010 | Merged | FIN-F015 | session graph deletion |
| A03-F011, A04-F012 | Merged | FIN-F016 | timeout/nonblocking boundary |
| A04-F001 | Accepted | FIN-F017 | WebSocket trust boundary |
| A04-F002 | Accepted | FIN-F018 | Provider URL/credential egress |
| A01-F012, A02-F014, A03-F015 | Merged | FIN-F019 | documentation/test gate drift |
| A04-F006 | Accepted | FIN-F020 | blob decode resilience |
| A04-F011 | Accepted | FIN-F021 | DOM XSS source-to-sink |
| A04-F013 | Accepted | FIN-F022 | secret/DB lifecycle |

모든 실질 source finding은 Accepted 또는 Merged로 추적됐다. 증거 부족으로 기각한 finding은 없다.

## 13. Required Actions Before Passing

다음 순서를 권장한다. 이는 국소 patch 묶음보다 구조적 rework가 필요한 이유와 직접 연결된다.

1. **계약 동결**
   - canonical character를 PersonaCard 또는 AIPersona 중 하나로 결정한다.
   - multi-character attribution, `no_change`, TurnResult live projection, state retention, deletion/archive 정책을 `spec.md`와 DD에 먼저 확정한다.
   - PromptBlockKind/PromptOrder schema를 하나로 통일한다.

2. **단일 TurnCoordinator 도입**
   - user message 저장 시 turn ID와 user_message_id를 고정한다.
   - session single-writer/idempotency, assistant linkage, post-turn state application, durable failure를 한 orchestration으로 묶는다.
   - Scene revision과 per-character DynamicState version을 DB CAS로 검증한다.

3. **Canonical live state 재구성**
   - `SceneState + PerCharacterState + ActiveContinuity`를 다음 턴의 유일한 live state로 둔다.
   - TurnResult 전체는 append-only audit log로 보존하되 active facts/hooks/memories만 provenance와 lifecycle을 가진 projection으로 승격한다.
   - resolved/expired/superseded 항목은 live prompt에서 제거하고 archive에만 남긴다.

4. **ContextPlanner 도입**
   - 모든 candidate에 source ID, priority, relevance reason, TTL/status, token cost를 부여한다.
   - 최소 system/current input → current scene/per-character state/active continuity → relevant lore/world → contiguous recent turns → optional summary 순으로 하나의 total budget을 배분한다.
   - history 전체 로드와 모든 truncated ID 저장을 제거하고 DB cursor/token query를 사용한다.

5. **불필요·중복 기능 제거/통합**
   - production에서 호출되지 않는 dynamic prompt/구 분석 helper는 새 ContextPlanner에 실제 연결하거나 제거한다.
   - `PostTurnAnalyzer`와 legacy DynamicState 분석/fallback의 중복 책임을 하나로 합친다.
   - append-only TurnResult에 `upsert` API를 두지 말고 insert-only/idempotent contract로 바꾼다.
   - UI의 unsupported PromptOrder kind와 빈 기본 order를 제거한다.
   - live DynamicState blob에서 무제한 raw event/memory log를 제거하고 archive storage로 이동한다.

6. **신뢰 경계와 lifecycle 복구**
   - WebSocket Origin/auth/frame limits, Provider URL policy, bounded blob decode, total timeout, safe DOM rendering을 적용한다.
   - migration topology recovery와 session graph deletion을 실제 FK ON fixture로 고정한다.

7. **결정적 gate 재구축**
   - TR-SC01~12를 실제 production call path에 매핑한다.
   - 1/100/1,000-turn bounded-context, multi-character attribution, player agency, concurrent send, failure injection, partial migration, corrupt blob, WebSocket/DOM security 테스트를 추가한다.
   - 이후에만 v1.2 완료/PASS 문서를 복구한다.

## 14. Accepted and Remaining Risks

- 기존 DD-30의 비-POSIX 권한 soft-fail 및 fsync 생략 Accepted Risk는 이번 finding과 별개로 유지한다.
- FIN-F022 secret/DB cross-store lifecycle은 Minor지만 Major 해소 후에도 남는다.
- 실제 Provider 모델이 structured JSON/player agency 지시를 얼마나 잘 따르는지는 mock/recorded fixture 이후 별도 품질 eval이 필요하다.
- 실제 browser, packaged runtime, multi-OS filesystem behavior는 이번 감사에서 검증하지 않았다.
- Python 3.14 dependency deprecation warning과 full-suite 환경 hang은 release 전에 재검토해야 한다.
- 이번 감사에서 새로 발견한 Major는 Accepted Risk로 수용하지 않았다.

## 15. Clarifications and Inconclusive Areas

다음은 구현 전에 사용자/Architect 결정이 필요하다.

- canonical character: PersonaCard로 통합할지, AIPersona를 유지하고 mapping할지
- 다중 캐릭터: 동등 ensemble인지, primary+support인지
- `no_change`: Scene만 불변인지 Scene/Dynamic 전체 불변인지
- TurnResult fact/hook의 live projection 필드, 우선순위, resolution과 TTL
- 세션 삭제 시 TurnResult/DynamicState archive 보존 여부
- custom Provider endpoint의 허용 범위와 private-network opt-in 정책
- 30초 timeout이 전체 post-turn wall-clock인지 Provider I/O별 timeout인지

이 선택들은 미확정이지만 현재 Major defect의 존재 여부는 Inconclusive가 아니다.

## 16. Re-audit Checklist

- [ ] canonical character ID/FK/migration end-to-end
- [ ] 새 세션 직후 SceneState revision 1
- [ ] DynamicState가 다음 prompt에 per-character bounded projection으로 반영
- [ ] facts/hooks가 history trim 뒤 유지되고 resolved 항목은 제거
- [ ] total prompt/input/output/blob가 hard cap 이하
- [ ] World/Lore relevance와 blank-key rejection
- [ ] contiguous history와 exact role/message ID 보존
- [ ] session single-writer, idempotency, Scene/Dynamic CAS, composite unique
- [ ] analyzer/UoW/timeout/cancel 실패마다 durable TurnResult와 정확한 revision
- [ ] fresh/legacy/partial migration과 deletion graph
- [ ] corrupt/oversized blob bounded recovery
- [ ] WebSocket Origin/auth/rate-size guard와 Provider URL egress policy
- [ ] external value의 safe DOM rendering
- [ ] TR-SC01~12 및 1/100/1,000-turn tests
- [ ] ruff, mypy, full no-cache pytest, `git diff --check`, build/fresh-machine smoke
- [ ] 문서 책임표·checkbox·PASS 주장과 실제 evidence 동기화

## 17. Final Decision

**REWORK REQUIRED**

현재 구현은 제한된 단위 테스트와 정적 검사에서는 일부 강점을 보이지만, 제품의 핵심 RP 턴은 첫 SceneState 생성부터 실패할 수 있고, 캐릭터 identity와 DynamicState가 다음 prompt에 닫히지 않는다. 또한 memory/event/history/world/input/output lifecycle이 단일 bounded context contract를 공유하지 않아 장기 세션에서 누적·사장 정보 재유입·role/continuity 왜곡이 발생한다. 데이터 무결성, 실패 복구, 동시성, migration, 보안 경계의 Major도 남아 있다.

따라서 국소 버그 수정만으로 PASS할 수 없으며, canonical character/state, TurnCoordinator, ActiveContinuity, ContextPlanner를 중심으로 구조를 재정렬해야 한다. 이 판정은 현재 작업 트리와 위 Included Scope에 한정된다.

## 18. Coder Handoff

`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/1/final_audit_report_1.md`를 먼저 읽고, 각 finding을 프로젝트 문서와 실제 코드에 대조하여 검증한 뒤 우선순위대로 수정하세요. 계약 변경이 필요하면 관련 문서를 먼저 갱신하고, 수정 후 테스트·빌드·재감사 증거를 기록하세요.
