# Chitchat Final Multi-Audit Report — Turn 2

## 1. Audit Metadata

- Project root: `/mnt/Projects_SSD/python/chitchat`
- Audit turn: `2`
- Audit date: 2026-08-29 (Asia/Seoul)
- Audit basis: Standard-backed
- Standard: `/mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md`
- Skill contract: `/home/eunho1/.codex/skills/multi-audit/SKILL.md`
- Report contract: `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Independent perspectives: 5 original reports + 2 coverage supplements
- Product changes: none
- Final decision: **HOLD**

## 2. User Goal and Decision Basis

사용자의 네 목표를 다음 증거 계약으로 판정했다.

1. 모든 구성요소는 `producer → validation → storage/transport → consumer → observable same/next-turn effect → failure/recovery`로 추적 가능해야 한다.
2. Provider/API 흐름은 profile/secret/model capability부터 prompt, stream, persistence, post-turn, WebSocket/UI 소비까지 절차와 실패 의미가 닫혀야 한다.
3. Vibe Persona/Lore/World의 모든 material output은 strict parse, canonical persistence, 선택, prompt/state 소비와 사용자 진단까지 연결되거나 명시적으로 archival이어야 한다.
4. “살아있는 RP”는 최소한 continuity, 플레이어 agency, scene/character/memory causal feedback, bounded context, 실패 복구와 usable UI로 관찰 가능해야 한다. 장기 주관적 즐거움과 실제 모델 품질은 보편 증명 대상으로 가장하지 않는다.

## 3. Scope and Exclusions

### 포함

- 제품/설계/운영 문서와 VibeSmith 원본 계약
- FastAPI REST/WebSocket, services, domain, Provider adapters, repositories, migrations
- Persona/Lore/World Vibe Fill의 생성·파싱·저장·선택·prompt/state 소비
- PromptOrder, context allocation, chat streaming, TurnResult, SceneState, DynamicState, Memory와 다음 턴 환류
- Vanilla JS SPA의 setup, Vibe, session, chat, state/scene/prompt/turn UI
- CORS/CSP, Provider URL, secret, WebSocket, DOM, blob/FK/CAS/transaction 신뢰 경계
- 280개 테스트, lint/type/syntax, local app/Chrome/CDP, in-memory/fake-provider/failure-injection probes

### 제외 또는 제한

- 실제 Gemini/OpenRouter 유료 호출과 실제 LM Studio 서버: 미승인 외부/로컬 서비스 호출이므로 `Not Covered`
- 장기 인간 플레이의 주관적 즐거움과 모델 연기 품질: 구조적/관찰 가능한 경험만 `Partially Covered`
- Windows/macOS, multi-worker, 장기 운영: 명세상 또는 환경상 범위 밖
- fresh PyInstaller package build: 이번 사용자 핵심 목표와 직접 관련성이 낮고 audit write boundary 때문에 미실행
- 사용자 `chitchat.sqlite3`, app-data, secrets: 읽거나 변경하지 않음
- `.git`, `.venv`, build/output/cache/generated/vendor tree: 제품 증거에서 제외

실제 외부 Provider와 장기 인간 체험의 미확정은 숨기지 않는다. 다만 확인된 Major finding만으로도 PASS 계열은 이미 불가능하다.

## 4. Work-Surface Inventory

- Runtime: Python 3.12+ / FastAPI / Uvicorn / SQLAlchemy / SQLite / Alembic / Vanilla JS SPA
- Source: 68 files
- Tests: 19 files, 280 collected cases
- Frontend: 19 files, 15 JavaScript modules
- Migrations: 6 revisions, head `d72f8a4c91b3`
- Product docs: `spec.md`, `designs.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`, `README.md`, `CHANGELOG.md`, `LESSONS_LEARNED.md`, VibeSmith source document
- Config/build: `pyproject.toml`, `requirements.txt`, `alembic.ini`, `chitchat.spec`, `scripts/build.py`
- CI/CD: repository-defined CI workflow not found
- Trust boundaries: Provider egress/API key, local REST/WebSocket, external LLM/Vibe JSON/SSE, persisted JSON/ZSTD blobs, migrations/FKs, DOM rendering

## 5. Agent Allocation and Rationale

| Agent | Perspective | Primary goals |
|---|---|---|
| A01 | organic contract and causal graph | goals 1, 4; reverse state-to-prompt trace |
| A02 | API/runtime/architecture/data integrity | goals 1, 2; Provider and transport lifecycle |
| A03 | Vibe content lifecycle | goals 1, 3; Persona/Lore/World generation-to-consumption |
| A04 | RP experience/UI/browser | goals 3, 4; setup, inspectors, responsive/a11y/recovery |
| A05 | security/trust/error resilience | goal 2 and all high-risk boundaries |

Provider/network/WebSocket/data integrity는 A02와 A05에 중복 배정했다. Coverage Gap Check 후 A02에는 empty-stream supplement, A04에는 DOM-taint supplement를 추가했다. 5개 원본은 서로의 보고서와 기존 감사 결론을 읽지 않고 독립적으로 작성했다.

## 6. Immutable Source Report Manifest

- Manifest: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/source_report_manifest.json`
- Manifest SHA-256: `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Sidecar: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/source_report_manifest.sha256.json`
- Missing source reports: `[]`

| Immutable report | SHA-256 |
|---|---|
| `sub_audit_01_organic_contract.md` | `85ee1332a6baa116ee7e93613a994ac66a1729635b60131250dcee086ac8ab8e` |
| `sub_audit_02_api_runtime.md` | `91e28f4eea104f16d43f6abaed4b98afa9cc8888c8fc9a7126772f524443d7e3` |
| `sub_audit_02_api_runtime_supplement_1.md` | `5f9aeff5f43b0bd59cd1dcac8644ac202624b87981a6d728690599565e48b1e9` |
| `sub_audit_03_vibe_content.md` | `51fed642c0d8213fe869543a9896d2e1f96cff3c6c9e8ca2d37aa6ba680490e2` |
| `sub_audit_04_rp_experience.md` | `b373fa30bb582af2851b55247fcbd7191e32dca27edece26ca9677b480732328` |
| `sub_audit_04_rp_experience_supplement_1.md` | `842da6bb5b4110bf9fc381a1bf8148977f608fdd8bcab2ca02c63d1a556d563d` |
| `sub_audit_05_security_resilience.md` | `e14fdfd3049e2d7215430c914879391fc24fe985e1f9592a67bfbecafbb82aac` |

원본과 supplement는 모두 mode `0444`, manifest와 sidecar는 finalize 후 mode `0400`으로 봉인됐고 finalize 직후 verify를 통과했다.

## 7. Evidence and Commands

### Green controls

- pytest: `280 passed`, 228 warnings, 9.50초
- ruff: PASS
- mypy: 58 source files PASS
- Python in-memory compile: 86 files PASS
- JavaScript syntax: 15 files PASS
- `git diff --check`: PASS
- source app `/api/health`: HTTP 200, version 1.1.3
- Chrome native CDP 320/768/1440px: document overflow 0, HTTP 4xx/5xx 0, runtime/log error 0
- core positive turn probe: Provider response + post-turn 2 calls, assistant stored, TurnResult `applied`, Scene revision 1→2, trust 30→35, memory 1, location/fact/hook/memory all present in the next prompt

### Main direct defect probes

- sparse Persona JSON: only `generation_summary` + `fixed_canon.identity.name` still returned success
- Vibe source sentinel: generated behavior rule absent from prompt; generated trust 91 became runtime default 30
- partial World generation: second chunk failure returned `success=true`, one entry, error text later discarded by route/UI
- empty Provider stream: assistant `content=''` persisted, no error, finish callback once, session `active`
- ungrounded post-turn JSON: unrelated dialogue accepted invented fact `사용자가 왕위에 올랐다` as `applied`
- semantic no-op character update: status `applied`, update count 1, version incremented to 2
- delayed WebSocket sender: `_stream_ai_response` returned with 0 sent frames; `chunk/done` appeared later
- partial migration: first run stamped `a1c6...` and partially added a column before failure; second run failed on duplicate column
- browser accessibility tree: primary navigation absent from interactive controls; only `+` was exposed at 320/768 empty-state view

### Audit-procedure command failures

- reservation example used unavailable `python` command: exit 127; corrected with `.venv/bin/python`, turn 2 reserved successfully
- two seal calls initially used relative report paths and were rejected; absolute reserved paths succeeded, originals were unchanged
- `report_integrity verify` was called before finalize and correctly rejected the writable manifest; after supplements, finalize→verify succeeded

이 세 실패는 제품 finding이 아니라 실행 기록이다.

## 8. Coverage Gap Check

| Work surface / core question | Independent evidence | Coverage | Result |
|---|---|---|---|
| 전체 causal graph와 next-turn feedback | A01, A03, A04, main positive/negative probes | Covered | 핵심 루프는 작동하지만 여러 orphan/one-way link 존재 |
| Provider/API receive→consume→persist→UI | A02, A05, A02 supplement, main | Covered | Major defects confirmed |
| Vibe Persona/Lore/World lifecycle | A01, A02, A03, A04, A05, main | Covered | schema/projection/atomicity/completeness defects confirmed |
| Scene/Dynamic/Memory/TurnResult integrity | A01, A02, A03, A05, main | Covered | positive feedback path와 attribution/migration/race defects 모두 확인 |
| RP setup/inspect/recovery/responsive/a11y | A04, A01, main Chrome/CDP | Covered | usable-experience blockers confirmed |
| Network/secret/WebSocket high-risk boundary | A02, A05 | Covered | positive URL/CORS controls와 timeout/transport gaps 확인 |
| DOM injection boundary | A05 static taint, A04 supplement, main source re-open | Covered | reachable Major sink confirmed |
| 실제 external Provider behavior | none — unauthorized | Not Covered | PASS proof로 사용하지 않음 |
| 장기 인간 RP enjoyment | structural evidence only | Partially Covered | 보편적 즐거움은 증명하지 않음 |
| packaged/multi-OS runtime | static build config only | Partially Covered | 이번 목표의 직접 gate로 승격하지 않음 |

핵심 목표나 고위험 경계의 미해소 supplement gap은 없다. 남은 `Not/Partially Covered`는 외부 호출·주관적 경험·플랫폼 실기이며 최종 HOLD를 완화하지 않는다.

## 9. Canonical Findings

### [FIN-F001] Profile/ModelCapability/health/reference 계약이 실행 입력을 보장하지 않음

- Sources: A01-F001/F002/F007; A02-F001; A03-F010; A04-F013/F014
- Areas: Provider setup, ModelProfile, ChatProfile, prompt budget
- Severity: Major
- Status: Confirmed
- Summary: capability를 cache에 받아도 ModelProfile 저장·prompt budget이 이를 소비하지 않고, empty/ghost/disabled persona/book 참조와 health 미실행 모델 fetch가 허용된다.
- Verified Evidence: `ChatProfileCreateRequest`는 empty persona를 수용하고 service는 reference를 조회하지 않는다. `context_window_tokens`는 API schema에서 거부되지만 ChatService가 기대해 8192 fallback을 사용한다.
- Expected Basis: `spec.md`의 capability-aware save, AI 1..5, `connection_tested → models_fetched` 계약.
- Actual/Impact: 설정 성공과 실제 Provider prompt 사이가 끊겨 generic characterless RP, silent lore/world omission, 늦은 Provider rejection이 가능하다.
- Required Action: canonical capability/reference validator를 API+service choke point에 두고 cache freshness, provider enabled, model/support/max/context와 모든 selected IDs를 fail-closed 검증한다.
- Re-audit: valid/empty/ghost/disabled/stale/mismatched/over-cap fixtures에서 DB write와 captured Provider request를 대조한다.

### [FIN-F002] Vibe Persona schema와 runtime projection이 살아있는 캐릭터 계약을 잃음

- Sources: A01-F003/F004; A02-F005; A03-F001/F002/F008; A05-F001
- Areas: Vibe Persona, AIPersona, DynamicState, prompt
- Severity: Major
- Status: Confirmed
- Summary: 부분 Persona JSON이 성공하고, 완전한 source에서도 behavior/emotion/memory policy/body texture/coherence와 starting relationship이 runtime으로 전달되지 않는다.
- Verified Evidence: main sentinel probe에서 behavior marker는 prompt에 없고 source trust 91은 runtime 30이었다.
- Expected Basis: VibeSmith complete-card와 behavior=f(canon, drives, memory, relationship, context) 계약.
- Actual/Impact: rich card는 주로 archive가 되고 실제 RP는 일부 flat strings와 generic state에 의존한다.
- Required Action: versioned strict source schema와 exhaustive runtime/archival projection contract를 정하고 initial relationship 및 intended policy blocks를 session/first prompt에 연결한다.
- Re-audit: 모든 section sentinel을 generation→DB→Phase2/3→first/next prompt→analyzer로 추적한다.

### [FIN-F003] Lore/World Vibe output이 bounded·complete·atomic·idempotent하지 않음

- Sources: A01-F009; A02-F002/F007; A03-F005/F006/F007/F011; A04-F002/F003; A05-F001/F010/F011
- Areas: Vibe parser, chunk orchestration, batch persistence, world provenance
- Severity: Major
- Status: Confirmed
- Summary: count/field/byte bounds와 dedupe가 없고, partial chunk를 완료로 표시하며, batch/cache를 row별 commit하고, world category를 버리고 disabled/unbounded lore를 생성 context로 사용한다.
- Verified Evidence: main second-chunk failure probe가 `success=true`와 일부 entry를 반환했다. route/UI는 error를 소비하지 않는다.
- Expected Basis: 10-entry, category chunk, active source, failure visibility, durable batch integrity.
- Actual/Impact: 불완전·중복·stale world/lore가 성공 canon으로 저장되고 retry/실패가 DB를 부분 상태로 남긴다.
- Required Action: strict bounded output models, requested-category validation, active/bounded context, structured complete/partial/failed response, batch UoW와 idempotency를 적용한다.
- Re-audit: 0/1/10/11, oversize, duplicate, wrong category, each chunk/save failure와 retry matrix를 실행한다.

### [FIN-F004] Provider/WebSocket transport의 completion·deadline·backpressure 의미가 닫히지 않음

- Sources: A02-F003/F004; A02-S1-F001; A05-F008/F009
- Areas: Gemini/HTTP streams, ChatService, WebSocket transport
- Severity: Major
- Status: Confirmed
- Summary: total stream deadline이 없고, empty/invalid-SSE stream을 성공으로 저장하며, WS send가 fire-and-forget이고 server-level frame/connection/idle guards가 없다.
- Verified Evidence: main probes에서 empty assistant가 성공 저장됐고 slow WS는 handler 반환 뒤에야 `chunk/done`을 보냈다. Gemini iterator에는 profile deadline이 없다.
- Expected Basis: timeout_seconds, exactly one ordered done/error, 32 KiB transport boundary와 recoverable session state.
- Actual/Impact: 무한 stream, 빈 성공 턴, frame reorder/lost send, idle/oversized connection resource exhaustion이 가능하다.
- Required Action: total deadline+iterator close, meaningful-output invariant, bounded sender queue with awaited send completion, protocol-level frame/connection/idle limits를 구현한다.
- Re-audit: never-ending/empty/invalid SSE/slow send/disconnect/oversize/burst/cancel matrices를 실제 local Uvicorn까지 실행한다.

### [FIN-F005] 후처리 LLM의 world mutation 근거와 `applied/no_change` 의미가 검증되지 않음

- Sources: A05-F002/F003
- Areas: PostTurnAnalyzer, SceneState, DynamicState semantics
- Severity: Major
- Status: Confirmed
- Summary: 구조가 맞는 invented fact/location/flag가 current turn 근거 없이 canon이 되고, zero-delta character update도 version을 올려 `applied`가 된다.
- Verified Evidence: main probe가 무관한 대화에서 왕위 사실을 Scene에 적용했고 semantic no-op을 `applied`, version 2로 반환했다.
- Expected Basis: player agency, established-fact provenance, `no_change` means all state unchanged.
- Actual/Impact: LLM hallucination/prompt injection이 다음 턴의 영구 사실이 되고 causal history가 거짓 applied event를 축적한다.
- Required Action: state mutation evidence/source provenance와 semantic diff를 요구하고 근거 없는 patch는 unresolved/failed로 격리한다.
- Re-audit: invented fact/location/flag, NPC claim, explicit user declaration, zero/real delta fixtures를 비교한다.

### [FIN-F006] Turn/state attribution과 row/blob identity가 session/character 경계를 보장하지 않음

- Sources: A02-F008; A05-F004
- Areas: TurnResult UoW, Scene/Dynamic blob decode
- Severity: Major
- Status: Confirmed
- Summary: TurnResult session과 message session의 결합 검증, next Scene/Dynamic session 검증, row key와 blob internal ID 검증이 없다.
- Verified Evidence: UoW code를 재확인했으며 message row를 조회하지 않는다. decode helpers도 expected identity 인자를 받지 않는다. independent probes는 cross-session commit과 wrong identity prompt 소비를 재현했다.
- Expected Basis: canonical AIPersona/session attribution과 fail-stop corrupt-state policy.
- Actual/Impact: 다른 세션/캐릭터의 기억·fact·TurnResult가 정상 state처럼 durable하게 섞일 수 있다.
- Required Action: composite FK 또는 transaction-level same-session checks와 expected identity decode를 전 경계에 강제한다.
- Re-audit: cross-session message/scene/dynamic/blob matrices에서 no write/no prompt와 stable diagnostic을 확인한다.

### [FIN-F007] Migration topology/FK preflight가 half-migrated·orphan DB를 허용함

- Sources: A05-F005/F006
- Areas: Alembic stamp/upgrade, legacy data integrity
- Severity: Major
- Status: Confirmed
- Summary: table-name 중심 topology 판정 후 stamp를 먼저 commit하고, missing columns/FKs와 orphan session을 충분히 검사하지 않는다.
- Verified Evidence: main partial-schema probe에서 first run은 `a1c6...` stamp와 일부 column을 남기고 실패했으며 second run은 duplicate column으로 실패했다. independent orphan probe는 head+FK violation을 확인했다.
- Expected Basis: 마지막 완전 revision에만 stamp, partial topology/orphan fail-stop, safe re-run.
- Actual/Impact: 기존 사용자 DB가 재시작으로 복구 불가능한 half-migrated 상태가 될 수 있다.
- Required Action: revision별 complete topology fingerprint, FK pre/post check, restartable SQLite DDL/recovery marker를 구현한다.
- Re-audit: 각 column/index/FK/parent를 하나씩 제거한 fixture와 failure-after-each-DDL 재실행을 검증한다.

### [FIN-F008] 실행 중 session 삭제가 coordinator와 durable turn을 우회함

- Sources: A05-F007
- Areas: concurrent turn, session graph deletion
- Severity: Major
- Status: Confirmed
- Summary: delete가 session lock/task를 취소·대기하지 않고 graph와 lock registry를 즉시 지운다.
- Verified Evidence: main이 delete/start code를 재확인했다. independent blocked-turn probe는 delete success 뒤 FK failure와 이미 삭제된 graph를 관찰했다.
- Expected Basis: per-session single writer와 exactly-once durable outcome.
- Actual/Impact: Provider 비용은 계속되고 assistant/failed result가 유실되며 새 lock으로 이중 writer가 생길 수 있다.
- Required Action: coordinator-owned closing/cancel/await/delete 또는 streaming 중 409 정책을 적용한다.
- Re-audit: provider/assistant/post-turn 각 단계 delete/cancel/new turn race를 반복한다.

### [FIN-F009] 초기/no-change/failed DynamicState 계약과 fallback authority가 일치하지 않음

- Sources: A01-F005; A02-F009; A03-F008; A04-F006
- Areas: session initialization, failure semantics, next prompt
- Severity: Major
- Status: Needs Spec Clarification + Confirmed runtime gap
- Summary: 세션/첫 no-change에는 DynamicState row가 없고 generated relationship도 쓰이지 않는다. §19.1은 keyword fallback mutation을 허용하지만 DD-32/§19.2와 코드는 failed state 불변을 채택한다.
- Verified Evidence: main probe에서 generated trust 91이 30으로 바뀌고 first prompt sentinel이 사라졌다. helper는 정의만 있고 call site가 없다.
- Expected Basis: per-character live state와 하나의 authoritative failure policy.
- Actual/Impact: 정상 첫 대화와 failure 뒤 다음 prompt가 dynamic continuity 없이 static chat로 퇴행하며 유지보수 시 상반된 계약을 되살릴 위험이 있다.
- Required Action: failure authority를 먼저 확정하고 session transaction에서 모든 selected persona state를 canonical initial values로 생성한다.
- Re-audit: first/no-change/failed/timeout/keyword/two-persona rows, modes, versions와 next prompt를 대조한다.

### [FIN-F010] Multi-character continuity와 post-turn status가 player-visible UI에서 축약됨

- Sources: A01-F006/F010; A03-F009; A04-F007/F008/F009
- Areas: dynamic/scene API, Inspector, compact UI, WS recovery
- Severity: Major
- Status: Confirmed
- Summary: API/UI가 첫 DynamicState 하나만 표시하고 Scene IDs를 그대로 보여주며 facts/hooks와 done status를 소비하지 않는다. 1023px 이하에서는 전체 state/scene/prompt panel이 사라진다.
- Verified Evidence: source/API를 재확인했고 main Chrome 320/768에서는 정보 panel control이 없었다.
- Expected Basis: per-AIPersona state, facts/hooks, applied/no_change/failed badge와 responsive overlay/drawer 계약.
- Actual/Impact: 사용자 화면 크기와 row order에 따라 세계의 기억·원인·실패가 보이지 않아 다음 행동 agency가 약해진다.
- Required Action: deterministic all-character API/map, name mapping, facts/hooks/status badges, compact Inspector drawer와 WS recovery UX를 구현한다.
- Re-audit: 2~5 persona seeded browser at 320/600/768/1023/1024/1440, status/error/reconnect fixtures.

### [FIN-F011] RP setup와 prompt trust workflow가 사용자 의도를 충분히 소비하지 않음

- Sources: A04-F002/F004/F005; A03-F013
- Areas: UserPersona, Vibe approval, Prompt Inspector
- Severity: Major
- Status: Confirmed + contract clarification needed
- Summary: UserPersona 설정 화면/수정 경로가 없고 fresh session은 generic user를 자동 저장한다. Vibe output은 검토 전 저장되고 Prompt Inspector는 send 전 확인과 실제 bounded payload body를 제공하지 않는다.
- Verified Evidence: UI/routes/snapshot source를 재확인했다. snapshot은 block kind/token/source metadata만 보존한다.
- Expected Basis: user identity/boundaries, Vibe agency, request-before-send inspection.
- Actual/Impact: 사용자는 자기 역할·경계를 통제하거나 generated canon을 승인하거나 실제 Provider input을 독립 검증하기 어렵다.
- Required Action: UserPersona CRUD/inline setup, Vibe draft/explicit policy, bounded pre-send and post-send payload inspector를 계약에 맞춘다.
- Re-audit: fresh UI-only setup, approve/discard generation, captured Provider messages vs inspector byte/role comparison.

### [FIN-F012] 핵심 navigation/session/Inspector가 keyboard·screen-reader로 접근 불가

- Sources: A04-F012; main Chrome AX tree
- Areas: accessibility, navigation, dialogs/tabs
- Severity: Major
- Status: Confirmed
- Summary: clickable `li/div`와 session rows는 role/tabindex/keyboard handler가 없고 tabs/dialog에 ARIA selection, Escape, focus restore가 없다.
- Verified Evidence: main AX tree에서 320/768 empty-state interactive control은 `+` 하나뿐이었고 nav items는 controls로 노출되지 않았다.
- Expected Basis: designs accessibility contract와 usable RP workflow.
- Actual/Impact: keyboard/screen-reader 사용자는 setup, session selection과 world-state inspection을 완료할 수 없다.
- Required Action: semantic buttons/links, tablist/tab/panel/dialog semantics, roving focus, Escape/focus restore를 적용한다.
- Re-audit: keyboard/AX traversal across setup, session, inspectors and compact layouts.

### [FIN-F013] Provider/Vibe/error-controlled DOM sink가 context-safe encoding을 우회함

- Sources: A04-S1-F001/F002/F003; A05 §4 static taint evidence
- Areas: DOM injection, failure UI, latent provider edit
- Severity: Major
- Status: Confirmed for realism; Probable for app error/edit branches
- Summary: unvalidated `realism_level`은 reachable `innerHTML`에 직접 삽입되고 app init error stack과 provider edit value attributes에도 unsafe sink가 있다.
- Verified Evidence: main source re-open에서 persona list/result `${realism_level}`와 raw `${err.stack || err.message}`를 확인했다. 두 독립 관점이 같은 trust-boundary gap을 제시했다.
- Expected Basis: Provider/LLM/DB/error strings are untrusted; CSP is defense in depth only.
- Actual/Impact: markup/UI spoofing 및 조건부 stored/error-path DOM injection이 가능하다.
- Required Action: enum validation + textContent/DOM property/context-safe encoder, bounded production error renderer와 sink inventory regression을 적용한다.
- Re-audit: inert special-character fixtures에서 added nodes/attributes 0을 browser DOM으로 확인한다.

### [FIN-F014] Failure/Vibe persistence/category 문서 authority가 서로 충돌하거나 stale함

- Sources: A01-F005; A03-F013/F014; A04-F002
- Areas: spec authority, Vibe workflow, verification claims
- Severity: Major
- Status: Needs Documentation Recovery / Clarification
- Summary: §19.1 fallback mutation과 DD-32/§19.2 immutable failed state가 충돌하고, Persona review-save와 immediate save, 9/10 section·14-field·test-count claims가 현재 구현과 다르다.
- Verified Evidence: current docs/source/test collection을 직접 대조했다.
- Expected Basis: 한 시점의 shipped contract와 재현 가능한 evidence count.
- Actual/Impact: 코더가 상반된 recovery/persistence 구현을 선택하거나 불완전 Vibe phase를 완료로 오인할 수 있다.
- Required Action: authority 먼저 갱신: failed semantics, runtime vs archival fields, 9/10 section naming, autosave/draft, world category/partial policy, current test matrix.
- Re-audit: stale phrases와 current source/test anchors를 전수 대조한다.

### [FIN-F015] Frontend stream/navigation/history lifecycle가 중복·stale callback을 막지 못함

- Sources: A04-F010/F011
- Areas: SPA teardown, WebSocket lifecycle, cursor pagination
- Severity: Major for WS lifecycle; Minor for history duplication
- Status: Probable/Confirmed
- Summary: Chat page teardown이 old WebSocket callback을 invalidate하지 않고, older-page load에 in-flight/cursor dedupe guard가 없다.
- Verified Evidence: source에서 module-scope WS, no cleanup, null-unguarded DOM callback과 unlocked prepend를 재확인했다.
- Expected Basis: page transition과 pagination은 exact message/order/transport ownership을 유지해야 한다.
- Actual/Impact: navigation 중 console error/response display loss 또는 duplicate visible history가 가능하다.
- Required Action: session/page generation token+teardown, null guards, cursor lock/abort/dedupe를 적용한다.
- Re-audit: slow stream navigation and delayed double-click browser fixture.

### [FIN-F016] Persona Vibe per-request output language가 소비되지 않음

- Sources: A01-F008; A02-F006; A03-F004; A04-F001
- Areas: request DTO, Vibe prompt, user-visible language
- Severity: Minor
- Status: Confirmed
- Summary: UI/API가 `output_language`를 생산하지만 route/service가 버리고 global preference를 사용한다.
- Required Action: request 또는 global setting 하나를 authority로 정하고 전 단계에 전달/표시한다.
- Re-audit: global/request 교차 fixture의 captured system prompt.
- Synthesis Rationale: 여러 관점은 Major로 평가했지만 core generation 자체는 작동하고 영향이 한 설정 필드에 국소적이므로 Minor로 조정했다.

### [FIN-F017] Persona edit가 canonical row와 source JSON을 split-brain으로 만듦

- Sources: A03-F003
- Areas: AIPersona identity/edit
- Severity: Major
- Status: Confirmed
- Summary: body name과 source identity name이 달라도 저장되고 explicit clear는 old flat value로 fallback한다.
- Required Action: one canonical authority, exact projection including clears, version/concurrency semantics를 적용한다.
- Re-audit: each mapped field rename/clear/update through list/detail/prompt/source.

### [FIN-F018] Model `supports_json_mode` capability가 raw evidence 없이 과대보고됨

- Sources: A02-F010
- Severity: Minor
- Status: Confirmed
- Required Action: explicit provider signal only, unknown/false semantics, cache→request test.

### [FIN-F019] REST bounds, Vibe secret error, corrupt persisted JSON과 raw error normalization이 불완전함

- Sources: A03-F012; A05-F011/F012
- Severity: Minor; Vibe output hard cap은 FIN-F003/FIN-F004 Major에 포함
- Status: Confirmed
- Summary: canonical domain bounds를 API/service가 우회하고 several persisted JSON loads/error strings가 unstructured 500/raw detail로 탈출한다.
- Required Action: shared typed/bounded validators, 413/422/409 stable codes, redacted client errors.

### [FIN-F020] Dependency source/lock과 build install reproducibility가 닫혀 있지 않음

- Sources: A05-F013
- Severity: Minor
- Status: Confirmed
- Required Action: one canonical locked/hash manifest, generated parity check, no implicit build-time install.

## 10. Critical/Major Direct Re-verification

| Canonical finding | Main direct check | Evidence re-opened or command re-run | Result | Gate |
|---|---|---|---|---|
| FIN-F001 | Yes | request/service/cache/prompt source + schema probes | Confirmed | blocks PASS |
| FIN-F002 | Yes | sparse parse + source sentinel/trust probe | Confirmed | blocks PASS |
| FIN-F003 | Yes | world chunk failure probe + parser/route/UoW source | Confirmed | blocks PASS |
| FIN-F004 | Yes | empty stream + delayed WS + Gemini source | Confirmed | blocks PASS |
| FIN-F005 | Yes | invented fact + zero-update probes | Confirmed | blocks PASS |
| FIN-F006 | Yes | UoW/decode source and independent cross-session/blob probes | Confirmed | blocks PASS |
| FIN-F007 | Yes | partial-schema migration rerun | Confirmed | blocks PASS |
| FIN-F008 | Yes | delete/coordinator source + independent race probe | Confirmed | blocks PASS |
| FIN-F009 | Yes | initial trust/source probe, helper call graph, conflicting docs | Confirmed/Clarification | blocks PASS |
| FIN-F010 | Yes | dynamic API/UI source + main 320/768/1440 CDP | Confirmed | blocks PASS |
| FIN-F011 | Yes | UserPersona/Vibe/snapshot UI/API source | Confirmed | blocks PASS |
| FIN-F012 | Yes | nav/session/tab source + main AX tree | Confirmed | blocks PASS |
| FIN-F013 | Yes | persona/app DOM sinks re-opened; two independent reports | Confirmed/Probable branches | blocks PASS |
| FIN-F014 | Yes | spec/DD/design/summary/source/test count comparison | Confirmed | blocks PASS |
| FIN-F015 | Yes | WS module lifecycle/pagination source | Probable runtime / confirmed design gap | blocks PASS |
| FIN-F017 | Yes | persona PUT projection source + independent probe | Confirmed | blocks PASS |

직접 확인되지 않은 Critical/Major는 없다. Critical finding은 없지만 16개 Major canonical finding이 남는다.

## 11. Cross-Report Conflicts

1. Vibe를 “9-section”이라고 부르지만 생성 JSON은 10개 top-level section이고 typed `PersonaCard` metadata도 prompt에 없다. 하나의 versioned source schema가 필요하다.
2. `source_persona_json`이 archival인지 runtime policy source인지 불명확하다. 보존과 행동 소비를 동일시하지 않는다.
3. §19.1 keyword fallback mutation과 DD-32/§19.2 failed-state immutability가 충돌한다. 현재 코드는 후자를 따른다.
4. Persona/Lore/World 생성 결과의 review-before-save와 immediate-save 문서가 충돌한다.
5. World category와 partial chunk를 persisted/public contract로 유지할지 transient로 버릴지 닫혀 있지 않다.
6. Output-language finding은 여러 보고서가 Major로 평가했으나 통합에서는 국소 필드 영향과 core path를 고려해 Minor로 조정했다.
7. 실제 provider/long-term RP가 미실행이므로 “즐거움”의 보편적 PASS 주장은 기각한다. observable local causal loop만 positive evidence로 유지한다.

## 12. Finding Adjudication Ledger

| Source findings | Decision | Canonical |
|---|---|---|
| A01-F001/F002/F007, A02-F001, A03-F010, A04-F013/F014 | Merged | FIN-F001 |
| A01-F003/F004, A02-F005, A03-F001/F002/F008, A05-F001(part) | Merged | FIN-F002 |
| A01-F009, A02-F002/F007, A03-F005/F006/F007/F011, A04-F002/F003, A05-F001/F010/F011(part) | Merged | FIN-F003 |
| A02-F003/F004, A02-S1-F001, A05-F008/F009 | Merged | FIN-F004 |
| A05-F002/F003 | Accepted | FIN-F005 |
| A02-F008, A05-F004 | Merged | FIN-F006 |
| A05-F005/F006 | Merged | FIN-F007 |
| A05-F007 | Accepted | FIN-F008 |
| A01-F005, A02-F009, A03-F008, A04-F006 | Merged/Split | FIN-F009, FIN-F014 |
| A01-F006/F010, A03-F009, A04-F007/F008/F009 | Merged | FIN-F010 |
| A04-F002/F004/F005, A03-F013 | Merged/Split | FIN-F011, FIN-F014 |
| A04-F012 | Accepted | FIN-F012 |
| A04-S1-F001/F002/F003, A05 §4 DOM evidence | Merged | FIN-F013 |
| A03-F014 | Accepted | FIN-F014 |
| A04-F010/F011 | Merged | FIN-F015 |
| A01-F008, A02-F006, A03-F004, A04-F001 | Merged/Severity adjusted | FIN-F016 |
| A03-F003 | Accepted | FIN-F017 |
| A02-F010 | Accepted | FIN-F018 |
| A03-F012, A05-F011/F012 | Merged | FIN-F019 |
| A05-F013 | Accepted | FIN-F020 |
| A04-S1-F004 | Accepted positive control | None |

반증되어 완전 기각한 substantive finding은 없다. 여러 중복 finding은 root cause로 병합했으며 단독 high-confidence finding도 유지했다.

## 13. Required Actions Before Passing

우선순위는 다음과 같다.

1. 계약 우선 복구: Vibe source/runtime projection, failed/no_change semantics, autosave/draft, partial World/category policy, external response/empty stream success invariant.
2. canonical validation/UoW: capability/profile/reference, strict Persona/Lore/World outputs, batch atomicity/idempotency, Turn/message/session/blob identity.
3. transport: total deadline, empty/malformed stream error, awaited WS sender/backpressure, server frame/connection/idle guards.
4. migration/concurrency: complete topology/FK preflight, restartable DDL, coordinator-owned delete.
5. state/RP UX: initial per-character state, grounded/no-op post-turn, all-character/facts/hooks/status UI, UserPersona, bounded pre/post prompt inspector.
6. frontend quality/security: compact Inspector, keyboard/ARIA, DOM-safe sinks, WS teardown, history request lock.
7. regression evidence: finding-specific deterministic tests, local Uvicorn/WebSocket/Chrome seeded workflow, then separately authorized real-provider evidence.

## 14. Accepted and Remaining Risks

- same-user access to local Fernet key+store and non-POSIX permission/fsync limits: existing local-only risk
- character-count token estimate is not a real tokenizer guarantee; byte caps and provider errors remain necessary
- multi-worker and background/autonomous world progression are not supported in current contract
- actual Provider quality/cost/availability and long-term subjective enjoyment remain unverified
- dependency deprecation warnings remain but did not cause current test failure

확인된 Major finding은 Accepted Risk로 수용하지 않았다.

## 15. Clarifications and Inconclusive Areas

- “살아있는 세계”가 user-turn-driven bounded continuity만 뜻하는지, inventory/economy/combat/world-map/background time까지 포함하는지는 현재 spec이 후자를 non-goal로 둔다. 이번 finding은 non-goal 부재가 아니라 shipped causal gaps만 대상으로 한다.
- DynamicState UI를 primary character 하나만 보여주려는 의도라면 primary 선정/나머지 접근 계약을 명시해야 한다.
- empty/tool-call-only Provider completion의 의미와 post-turn 실행 여부를 정해야 한다.
- real Provider, external redirect/DNS/proxy, packaged/multi-OS 실기는 별도 승인된 gate가 필요하다.

## 16. Re-audit Checklist

- [ ] FIN-F001~FIN-F020 각각에 contract/source/test mapping
- [ ] full 9/10-section Persona schema and every-section projection/archival proof
- [ ] Lore/World limit±1, duplicate, partial, batch rollback, category/active-source fixtures
- [ ] capability/reference/health/cache atomicity and captured request budget
- [ ] empty/malformed/slow/never-ending Provider and ordered WebSocket matrices
- [ ] grounded vs invented/no-op post-turn matrices
- [ ] cross-session/blob identity, migration partial/FK/restart and delete-race matrices
- [ ] no-change/failed/multi-character first/next prompt state
- [ ] UserPersona/Vibe approval/Prompt Inspector seeded browser workflow
- [ ] all-character facts/hooks/status at compact and wide viewports
- [ ] keyboard/AX/DOM inert payload/WS navigation/history concurrency tests
- [ ] pytest/ruff/mypy/syntax/diff checks
- [ ] local Uvicorn REST/WS/Chrome evidence
- [ ] separately authorized real-provider/package/multi-OS evidence if release claims require it

## 17. Final Decision

**HOLD**

현재 구현에는 실제로 작동하는 핵심 인과 루프가 있다. 정상 mock 턴에서 Provider 응답, assistant 저장, post-turn 분석, TurnResult, Scene/Dynamic/Memory 갱신과 다음 prompt 환류까지 증명됐다. context budget, CAS/idempotency, local URL/CORS/secret 경계와 280개 테스트도 의미 있는 기반이다.

그러나 사용자의 네 목표를 전체로 보면 다음은 증명되지 않았다.

- 모든 선택/생성 콘텐츠가 strict validation을 거쳐 실제 행동 원인으로 소비된다는 것
- Provider/API의 빈·partial·slow·malformed 결과가 정확히 실패/복구된다는 것
- VibeSmith의 행동·감정·기억·관계 계약이 runtime 캐릭터를 만든다는 것
- world/character state가 session·blob·migration·concurrency 경계에서 오염되지 않는다는 것
- 모든 캐릭터와 중요한 continuity가 화면 크기·입력 방식과 무관하게 player-visible하다는 것

따라서 “프로젝트 전체가 유기적으로 연결되어 문제 없이 API를 소비하며, Vibe 콘텐츠가 실제로 모두 적용되고, 살아있는 세계의 삶과 모험을 실질적으로 제공한다”는 PASS 증명은 현재 성립하지 않는다. 구조적 재작성 전체가 필수라고 보지는 않으므로 `REWORK REQUIRED` 대신 contract-first remediation 후 재감사가 가능한 `HOLD`로 판정한다.

## 18. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/final_audit_report_2.md`를 먼저 읽고,
각 finding을 프로젝트 문서와 실제 코드에 대조하여 검증한 뒤 우선순위대로 수정하세요.
계약 변경이 필요하면 관련 문서를 먼저 갱신하고, 수정 후 테스트·빌드·재감사 증거를 기록하세요.
봉인된 sub-audit 원본과 manifest는 수정하지 말고, 보완이 필요하면 새 numbered audit turn을 사용하세요.
```
