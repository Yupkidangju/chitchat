# Turn 3 Independent Remediation Re-audit

## 1. Audit Metadata

- Audit Turn: `3`
- Perspective: single independent read-only remediation re-audit
- Project root: `/mnt/Projects_SSD/python/chitchat`
- Audit date: 2026-08-29 (Asia/Seoul)
- Prior independent verdict: `docs/multi_audit/2/final_audit_report_2.md` — HOLD
- Coder claim: `docs/remediation/turn2_remediation_evidence.md` — FIN-F001~FIN-F020 Addressed
- Audit basis: `AI_AUDIT_DOC_STANDARD.md`, current product authority, current source/tests/runtime
- Coder evidence authority: verification input only; not an independent PASS
- Product modification by auditor: none
- Perspective decision: **HOLD**

## 2. Assigned Scope

- FIN-F001~FIN-F020의 계약, 구현, 테스트와 runtime 재검증
- Turn 2 sealed source reports/manifest의 immutability 확인
- remediation working tree의 source, frontend, migration, dependency lock, package/runtime/browser surface
- Critical/Major의 직접 source re-open 또는 deterministic failure reproduction
- coder claim과 실제 결과의 일치/불일치 분리

감사 단위는 `producer → validation → persistence/transport → consumer → observable effect → failure/recovery`다. green test만으로 producer/consumer 경계의 실패 fixture를 대체하지 않았다.

## 3. Excluded and Uninspected Scope

- 실제 Gemini/OpenRouter 유료 호출과 실제 LM Studio
- Windows/macOS, multi-worker, 장기 인간 RP 품질
- 사용자의 `chitchat.sqlite3`, app-data, secret
- commit, push, release, 외부 게시
- source/test/config/product 문서 수정

외부 Provider와 장기 체험은 이번 PASS 증거로 사용하지 않는다. Linux source/package/local-browser runtime만 실행했다.

## 4. Baseline and Integrity

- Working tree: coder remediation이 존재하는 dirty tree; 자동 정리/복구/commit하지 않음
- Initial tracked diff SHA-256: `53816030134ad7fd7312cc41071620178930c7782602e48e24b94846a3b6a27c`
- Initial cached diff SHA-256: empty diff SHA-256
- Initial product-surface SHA-256: `efba2a96ba5200bf9bd7ddda920b48162666830a70c1ac6a6831f166c2da5749`
- Turn 2 manifest verify: PASS
- Turn 2 manifest SHA-256: `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 2 missing reports: `[]`
- New writes: `docs/multi_audit/3/` only

## 5. Evidence Examined

### Authority and coder evidence

- `docs/multi_audit/2/final_audit_report_2.md`
- `docs/remediation/turn2_remediation_plan.md`
- `docs/remediation/turn2_remediation_evidence.md`
- `spec.md §19.3`, `DESIGN_DECISIONS.md DD-35`
- `designs.md`, `implementation_summary.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`, `README.md`, `CHANGELOG.md`

### Source and tests

- remediation diff 50 files, 1,631 insertions / 656 deletions
- `src/chitchat/{api,services,domain,db,providers}` relevant paths
- `frontend/index.html`, CSS and 16 JavaScript modules
- new `e83b7c2d4f10` migration and `requirements.lock`
- 20 test files, especially `tests/test_turn2_remediation.py`, migration/profile/session/Vibe/remediation tests

### Green gates

- pytest: `294 passed`, 264 warnings, 10.11s
- ruff: PASS
- mypy: PASS, 58 source files
- Python in-memory syntax: PASS, 88 files
- JavaScript syntax: PASS, 16 modules
- scoped/cached diff check: PASS
- PyInstaller 6.22.2: PASS, temporary one-folder build
- packaged fresh migration: head `e83b7c2d4f10`, `world_entries.category` present, FK violations 0
- packaged `/api/health`: HTTP 200, version 1.1.3
- Chrome native CDP: 320/768/1024/1440 complete load, horizontal overflow 0, HTTP error 0, runtime/log error 0
- lock regeneration parity: PASS, 58 packages/hashes

### Direct failure reproductions

1. nested Persona type violation: `behavior_rules.when_uncertain=list` still parsed as success
2. missing Persona reference: `_build_persona_sheet(['missing'])` returned `None`
3. disabled Lore row: `_build_lore_summaries()` included `DISABLED (키: x)`
4. model cache second-row failure: old cache deleted and current cache became `['new1']`
5. hanging iterator `aclose()`: operation exceeded declared profile timeout
6. failing WebSocket `send_json`: raw `RuntimeError` escaped instead of stable ordered failure
7. ungrounded `facts_removed`: evidence validator accepted and Scene fact was removed
8. natural character entrance `미라가 들어왔다` with `ai_mira`: rejected because internal ID was not a text span
9. `record_failed_turn_result`: session 1 accepted user/assistant message IDs from session 2
10. attribute-context probe: quote-containing character name split `aria-label` into injected attributes
11. partial migration: repeated failures restored exact original bytes and remained rerunnable
12. active-turn delete: stream canceled/closed, graph deleted, no residual session/message

## 6. FIN-F001~FIN-F020 Re-audit Ledger

| Finding | Turn 3 status | Severity | Independent result |
|---|---|---|---|
| FIN-F001 | **Needs Fix** | Major | ChatProfile/capability/health improved, but Vibe reference IDs remain unbounded and missing/disabled references are silently omitted. |
| FIN-F002 | **Needs Fix** | Major | top-level Persona schema and runtime projection improved; nested section types are not validated against a strict schema. |
| FIN-F003 | **Needs Fix** | Major | Lore/World drafts, category and batch UoW improved; model cache replacement remains non-atomic and disabled/unbounded Lore still enters World generation. |
| FIN-F004 | **Needs Fix** | Major | empty response and success ordering fixed; iterator close is outside deadline, sender failure escapes, and server-level WS frame limit is absent. |
| FIN-F005 | **Needs Fix** | Major | invented additions/no-op improved; removal/resolution mutations bypass evidence and internal-ID character changes reject legitimate natural evidence. |
| FIN-F006 | **Needs Fix** | Major | main UoW/blob identity fixed; durable failed compensation path still accepts cross-session message attribution. |
| FIN-F007 | **Verified** | Major | partial migration failure restores byte-identical DB, removes partial revision/column and fails the same safe way on rerun; fresh/package head/FK pass. |
| FIN-F008 | **Verified** | Major | REST uses coordinator close/cancel/await/delete; direct blocked stream was closed and graph removed without residue. |
| FIN-F009 | **Verified** | Major | selected Persona states are initialized in session transaction from source relationship; first prompt consumes policy/state; no_change/failed authority is explicit and no-op is suppressed. |
| FIN-F010 | **Needs Fix** | Major | all-character/facts/hooks/status/compact panel improved; WebSocket error/close has no user recovery handler and compact navigation removes Settings. |
| FIN-F011 | **Verified** | Major | UserPersona CRUD/inline setup, Vibe draft approval and bounded pre/post Provider payload inspector are present. |
| FIN-F012 | **Needs Fix** | Major | semantic nav/session buttons and tabs improved; Settings is unreachable at compact width and most creation/edit modals still lack dialog/Escape/focus contracts. |
| FIN-F013 | **Needs Fix** | Major | realism/app error sinks fixed; reachable input/ARIA attribute templates still use text-context `escapeHtml` and permit quote-based attribute injection. |
| FIN-F014 | **Needs Documentation Recovery** | Major | §19.3/DD-35 are clear, but active summary/roadmap/spec sections still contain obsolete 14-field/61-test/223-test/fallback/immediate-save claims without consistent snapshot labeling. |
| FIN-F015 | **Verified** | Major/Minor | WebSocket generation invalidation/teardown, DOM null guard, history in-flight lock and message-ID dedupe are implemented. |
| FIN-F016 | **Needs Fix** | Minor | language reaches service, but Persona request defaults to `ko`, so an omitted field cannot fall back to global preference as contracted. |
| FIN-F017 | **Verified** | Major | shared strict save request rewrites source identity name to canonical name and uses exact current projection rather than old-value fallback. |
| FIN-F018 | **Verified** | Minor | Gemini/OpenRouter JSON capability uses explicit raw evidence; unknown fixtures are false. |
| FIN-F019 | **Needs Fix** | Minor | REST error envelope/redacted 500 improved; manual mutation bounds remain weak and ChatService WebSocket errors still expose raw exception strings. |
| FIN-F020 | **Needs Verification** | Minor | lock/hash parity and no implicit build install confirmed; current `.venv` differs from lock by 26 package versions, so tests/build were not executed in the locked environment. |

Result totals:

- Verified: 7 (`F007`, `F008`, `F009`, `F011`, `F015`, `F017`, `F018`)
- Needs Fix / Documentation Recovery: 12
- Needs Verification: 1
- Open Major: 10
- Open Critical: 0

## 7. Critical/Major Direct Re-verification

| Finding | Main direct check | Result | Gate impact |
|---|---|---|---|
| FIN-F001 | profile/Vibe reference source + missing reference probe | residual confirmed | HOLD |
| FIN-F002 | full fixture nested wrong-type probe + prompt/state source | residual confirmed | HOLD |
| FIN-F003 | cache failure injection + disabled Lore probe | residual confirmed | HOLD |
| FIN-F004 | hanging close + failing sender + server config search | residual confirmed | HOLD |
| FIN-F005 | removal/character evidence probes | residual confirmed | HOLD |
| FIN-F006 | failed compensation cross-session probe | residual confirmed | HOLD |
| FIN-F007 | partial-schema byte-restore/retry + package fresh migration | fixed | none |
| FIN-F008 | active blocked-stream delete probe | fixed | none |
| FIN-F009 | first state/prompt and no-op regression + source | fixed | none |
| FIN-F010 | packaged Chrome/CDP + WS frontend source | residual confirmed | HOLD |
| FIN-F011 | draft/UserPersona/prompt-preview routes and UI | fixed | none |
| FIN-F012 | AX tree + compact visibility + modal source | residual confirmed | HOLD |
| FIN-F013 | source taint + HTML attribute parser probe | residual confirmed | HOLD |
| FIN-F014 | current docs stale-string search | residual confirmed | HOLD |
| FIN-F015 | teardown/history source and static regressions | fixed | none |
| FIN-F017 | strict save validator/source projection | fixed | none |

모든 Turn 2 Critical/Major finding을 메인이 직접 source 또는 runtime으로 확인했다. coder claim만으로 해소 처리한 항목은 없다.

## 8. Detailed Blocking Findings

### [FIN-F001] Vibe reference validation remains fail-open

- Pass: Implementation
- Severity: Major
- Status: Needs Fix
- Evidence: `LoreVibeFillRequest`/`WorldVibeFillRequest` lists have no limits/existence validation. `_build_persona_sheet()` silently skips missing/disabled IDs and `_build_lore_summaries()` accepts missing books as empty.
- Expected: requested generation context is either fully consumed or rejected before Provider call.
- Actual: API success can be based on less context than requested.
- Impact: generated lore/world can be unrelated to the selected character/canon while appearing successful.
- Fix: shared strict selected-reference validator with limits, duplicates, existence/enabled checks and explicit 422.
- Re-audit: missing/disabled/duplicate/over-limit Persona/Lore IDs must make zero Provider calls.

### [FIN-F002] Persona v1 is not nested-schema strict

- Pass: Implementation/Security
- Severity: Major
- Status: Needs Fix
- Evidence: all top-level sections are required, but nested values are not validated using `PersonaCard` or an equivalent versioned source model. `behavior_rules.when_uncertain` accepted a list.
- Expected: every runtime-consumed nested policy has the declared type and bounds.
- Actual: malformed policy reaches `source_persona_json` and prompt as arbitrary JSON.
- Impact: Provider-controlled malformed behavior/memory/emotion rules can become runtime instructions.
- Fix: define and validate a strict source-card model with metadata normalized separately; bound nested strings/lists/maps.
- Re-audit: wrong type/extra/missing/limit±1 for every nested section.

### [FIN-F003] Cache and generation-context atomic/bounded invariants remain open

- Pass: Debug/Implementation
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `ProviderService.fetch_models()` still deletes old cache then commits each new row independently; second-row failure left only `new1`.
  - `_build_lore_summaries()` includes disabled rows and is unbounded; World request references are unbounded.
- Expected: old-or-complete-new cache and active/bounded generation sources.
- Actual: partial model cache and stale/unbounded World generation context remain possible.
- Impact: model selection and generated world canon can be incomplete/stale after a failure.
- Fix: atomic model-cache replace UoW; active/reference/byte-count bounds shared with runtime lore semantics.
- Re-audit: each cache write failure and disabled/oversized Lore fixture.

### [FIN-F004] Closed transport still fails on close/sender/server boundaries

- Pass: Debug/Security
- Severity: Major
- Status: Needs Fix
- Evidence:
  - Provider/Vibe/PostTurn iterator `aclose()` is awaited after the timeout context; a hanging close exceeded the deadline.
  - WebSocket sender task failure is not monitored concurrently; failing `send_json` escaped as raw `RuntimeError` and queued work can stall `join()`.
  - `uvicorn.run()` does not set a protocol-level `ws_max_size`; application 32 KiB check still occurs after `receive_text()` allocation.
- Expected: deadline includes cleanup, sender failure deterministically terminates producer, frame cap is enforced before allocation.
- Actual: resource hangs and unstable disconnect handling remain.
- Fix: cleanup timeout/shield policy, sender/producer task group with failure propagation and queue drain cancellation, Uvicorn WS size/ping/connection limits.
- Re-audit: hanging `aclose`, first/middle send failure, queue full, 32 KiB±1 real socket.

### [FIN-F005] Grounding validator is asymmetric and ID-unaware

- Pass: Security/Implementation
- Severity: Major
- Status: Needs Fix
- Evidence:
  - additions are checked, but `characters_left`, `events_resolved`, `facts_removed`, `hooks_resolved`, `flags_removed` bypass evidence.
  - internal `ai_...` IDs must appear literally in natural dialogue, so legitimate named character entrance is rejected.
- Expected: every canonical mutation has evidence, with canonical entity resolution from name/span to ID.
- Actual: destructive removals are ungrounded while valid character transitions fail.
- Impact: LLM can erase continuity without evidence and normal scene movement becomes failed analysis.
- Fix: evidence objects with field/op/source message/span and canonical name→ID resolution; validate add/remove/resolve symmetrically.
- Re-audit: all patch operations with valid/invalid evidence and multiple characters.

### [FIN-F006] Durable failed TurnResult bypasses attribution checks

- Pass: Debug/Security
- Severity: Major
- Status: Needs Fix
- Evidence: `apply_post_turn_result()` validates message/session identity, but `record_failed_turn_result()` does not. A failed result for session 1 committed message IDs from session 2.
- Expected: the compensation transaction preserves the same identity invariant as the primary UoW.
- Actual: failure paths can durably cross-link sessions.
- Impact: exactly the recovery path can corrupt the audit lineage it is meant to preserve.
- Fix: shared attribution validator used by both primary and compensation UoW, including role/session/scene checks.
- Re-audit: cross-session user/assistant/mixed pair through failure compensation.

### [FIN-F010] Player-visible recovery remains incomplete

- Pass: Implementation/UI
- Severity: Major
- Status: Needs Fix
- Evidence: all-character/status/compact drawer exist, but `socket.onerror` only logs and there is no `onclose` recovery/toast/button reset. Compact CSS hides `.sidebar-footer`, making Settings unavailable at 320/768; AX confirmed omission.
- Expected: transport failure and all navigation remain recoverable at all supported widths.
- Actual: a dropped WS can leave streaming UI stale, and compact users cannot reach Settings.
- Impact: RP flow and Vibe/global settings become width/network dependent.
- Fix: generation-safe onclose/onerror recovery and compact Settings navigation.
- Re-audit: close during stream and AX navigation at all breakpoints.

### [FIN-F012] Accessibility remediation covers only part of the workflow

- Pass: Implementation/UI
- Severity: Major
- Status: Needs Fix
- Evidence: nav/session buttons and tabs are semantic, but compact Settings is hidden. Session, Provider, Persona and Lore/World creation/edit modals generally lack `role=dialog`, `aria-modal`, Escape, focus trap/restore.
- Expected: every critical setup/session/dialog workflow is keyboard and screen-reader complete.
- Actual: only the TurnResult modal and main tabs implement the full pattern.
- Impact: keyboard/screen-reader users can still be blocked from creating the RP prerequisites.
- Fix: reusable accessible dialog controller and compact-complete navigation.
- Re-audit: full keyboard/AX workflow, not static substring assertions.

### [FIN-F013] Attribute-context DOM injection remains

- Pass: Security
- Severity: Major
- Status: Needs Fix
- Evidence: text-context `escapeHtml()` is still interpolated into `value` and `aria-label` attributes for Persona/Lore/World/Provider editors and character state. Quote probe created new `autofocus` and `data-pwn` attributes.
- Expected: DOM properties or an attribute-context encoder for all untrusted attribute values.
- Actual: realism/error text sinks were fixed, but the broader context-sensitive boundary was not.
- Impact: stored UI markup/attribute injection and focus/UI spoofing remain possible; CSP is only defense in depth.
- Fix: construct dynamic controls with DOM APIs and assign `.value`, `.ariaLabel`, `.dataset` properties.
- Re-audit: inert quote/angle/ampersand fixtures across every dynamic sink; added nodes/attributes must be zero.

### [FIN-F014] Secondary documents still mix historical and current truth

- Pass: Implementation/Documentation
- Severity: Major
- Status: Needs Documentation Recovery
- Evidence: §19.3/DD-35 are current, but `implementation_summary.md` and `audit_roadmap.md` retain active 14-field, 61-test, 223-test and old workflow claims; `spec.md §19.1` still contains keyword-fallback language without an inline superseded marker.
- Expected: historical statements are explicitly scoped/superseded and current handoff documents do not contradict the current contract.
- Actual: a reader can still select obsolete implementation/test instructions.
- Fix: mark historical phase snapshots, update current summary/roadmap counts and cross-link supersession at the stale clauses.
- Re-audit: stale-string search excluding CHANGELOG/history must return only explicitly labeled snapshots.

## 9. Minor and Verification Findings

- FIN-F016: `VibeFillRequest.output_language` defaults to `ko`; omitted request cannot use global preference. Change to optional `None` or document `ko` default authority.
- FIN-F019: canonical manual mutation DTOs still omit several domain bounds, and WS `on_error(str(e))` can expose raw provider/library text. Use shared bounded DTOs and stable WS codes/messages.
- FIN-F020: lock regeneration matches, PyInstaller succeeds, and implicit installs are removed. However `.venv` differs from lock by 26 package versions; execute tests/build in a fresh locked environment before calling the locked runtime verified.

## 10. Positive Results Preserved

- Current full quality suite is green.
- Core Vibe draft/approval/category path and initial relationship/policy prompt are materially improved.
- main state UoW and blob identity checks are improved.
- partial migration rollback is byte-exact and rerunnable.
- active-turn coordinator delete succeeds safely.
- all-character state/facts/hooks/status and pre/post prompt payload APIs exist.
- semantic nav/buttons/tabs and compact Inspector control load in Chrome without overflow/runtime/network error.
- Persona canonical edit and explicit JSON capability mapping are fixed.

## 11. Uncertainties and Remaining Limits

- actual external Provider quality/behavior remains unverified
- locked dependency environment has not run the gates
- real WebSocket protocol-size and disconnect matrices remain unexecuted
- Windows/macOS and long-term subjective RP remain outside this turn

## 12. Perspective Decision

**HOLD**

Coder remediation substantially improves the project and closes seven findings. It does not close FIN-F001~F006, FIN-F010, FIN-F012~F014, and does not fully verify FIN-F020. Ten Major findings remain directly reproducible. Therefore coder evidence cannot be promoted to independent PASS.

## 13. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/3/final_audit_report_3.md`를 먼저 읽고,
Turn 3에서 재현된 FIN-F001~F006, FIN-F010, FIN-F012~F014를 현재 계약과 코드에 대조해 수정하세요.
검증된 FIN 항목과 Turn 2 봉인 원본/manifest는 수정하지 말고,
수정 후 finding별 failure fixture, locked-environment gate와 다음 numbered independent re-audit evidence를 기록하세요.
```
