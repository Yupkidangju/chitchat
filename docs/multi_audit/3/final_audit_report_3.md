# Chitchat Independent Re-audit — Turn 3 Final Report

## 1. Audit Metadata

- Project: `/mnt/Projects_SSD/python/chitchat`
- Prior verdict: `docs/multi_audit/2/final_audit_report_2.md` — HOLD
- Coder evidence: `docs/remediation/turn2_remediation_evidence.md` — Addressed claim
- Independent source report: `docs/multi_audit/3/sub_audit_01_remediation_reaudit.md`
- Audit date: 2026-08-29
- Product changes by auditor: none
- Final decision: **HOLD**

Coder evidence는 독립 판정으로 사용하지 않았다. 현재 dirty working tree의 문서·코드·테스트·source/package runtime을 다시 실행하고 모든 Turn 2 Critical/Major를 직접 확인했다.

## 2. Integrity and Manifest

- Turn 2 sealed manifest verify: PASS
- Turn 2 manifest SHA-256: `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 3 source report SHA-256: `f6e6d6d0fa1edc852061297b3e2dc92dabc83d871047b3500cc3338058bacf48`
- Turn 3 manifest: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/3/source_report_manifest.json`
- Turn 3 manifest SHA-256: `cd112ee164ba324e5b87a5f159a40b60b3b9e0e34dab7711b7353871d6e567c6`
- Turn 3 sidecar: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/3/source_report_manifest.sha256.json`
- Missing reports: `[]`

## 3. Verification Summary

### Passed

- pytest: 294 passed
- ruff: PASS
- mypy: PASS, 58 source files
- Python syntax: 88 files
- JavaScript syntax: 16 modules
- PyInstaller: PASS
- packaged health: HTTP 200
- packaged migration: `e83b7c2d4f10`, World category present, FK 0
- Chrome/CDP: 320/768/1024/1440, overflow 0, HTTP/runtime errors 0
- requirements.lock regeneration/hash parity: PASS
- partial migration byte restoration/retry: PASS
- active-turn coordinator delete: PASS

### Coder claim과 달랐던 직접 재현

- strict Persona parser가 nested wrong type을 계속 승인
- missing Persona reference가 조용히 `None`, disabled Lore가 World generation context에 포함
- model cache 두 번째 write 실패 후 partial `['new1']` 잔존
- stream iterator `aclose()`가 timeout 밖에서 무기한 대기 가능
- WebSocket sender failure가 stable error가 아니라 raw exception으로 탈출
- `facts_removed` 등 destructive Scene mutation이 evidence 없이 적용 가능
- natural character name evidence가 internal `ai_...` ID와 매핑되지 않아 legitimate entrance 거부
- failed TurnResult compensation이 cross-session message IDs를 commit
- quote-containing values가 `escapeHtml` 후 attribute를 분리해 새 attributes 생성
- compact 320/768에서 Settings navigation이 AX/화면에서 제거됨
- current `.venv`가 requirements.lock과 26 package versions 불일치

## 4. FIN-F001~FIN-F020 Final Ledger

| Finding | Independent status | Gate |
|---|---|---|
| FIN-F001 | **Needs Fix** — Vibe missing/disabled/unbounded references remain fail-open | HOLD |
| FIN-F002 | **Needs Fix** — Persona nested source schema remains weak | HOLD |
| FIN-F003 | **Needs Fix** — model cache atomicity and active/bounded generation context remain open | HOLD |
| FIN-F004 | **Needs Fix** — close deadline, sender failure and protocol frame boundary remain open | HOLD |
| FIN-F005 | **Needs Fix** — destructive evidence bypass and ID-unaware grounding remain | HOLD |
| FIN-F006 | **Needs Fix** — durable failure compensation bypasses session attribution | HOLD |
| FIN-F007 | **Verified** | none |
| FIN-F008 | **Verified** | none |
| FIN-F009 | **Verified** | none |
| FIN-F010 | **Needs Fix** — WS recovery and compact Settings access remain incomplete | HOLD |
| FIN-F011 | **Verified** | none |
| FIN-F012 | **Needs Fix** — compact navigation and dialog accessibility incomplete | HOLD |
| FIN-F013 | **Needs Fix** — attribute-context injection remains | HOLD |
| FIN-F014 | **Needs Documentation Recovery** — stale active secondary claims remain | HOLD |
| FIN-F015 | **Verified** | none |
| FIN-F016 | **Needs Fix** — omitted Persona language cannot use global fallback | Minor |
| FIN-F017 | **Verified** | none |
| FIN-F018 | **Verified** | none |
| FIN-F019 | **Needs Fix** — bounds/WS raw error normalization incomplete | Minor |
| FIN-F020 | **Needs Verification** — lock exists but current gates did not run in locked environment | Minor |

Totals:

- Verified: 7
- Needs Fix / Documentation Recovery: 12
- Needs Verification: 1
- Remaining Major: 10
- Remaining Critical: 0

## 5. Blocking Findings

### FIN-F001 / FIN-F003 — accepted configuration is not always the consumed configuration

ChatProfile/profile capability validation is much stronger, but Vibe reference arrays still accept missing/disabled entries and silently omit them. World generation still includes disabled Lore and lacks a shared bounded active-context builder. Provider model refresh remains delete-then-row-commit, so a mid-write failure destroys the old cache and exposes partial new state.

### FIN-F002 — “strict Persona v1” is top-level strict only

All content sections and schema metadata are required, but nested section fields are arbitrary dictionaries. Wrong nested types survive parse and become runtime policy JSON. A strict versioned nested model and field bounds are still required.

### FIN-F004 — transport cleanup and failure propagation are not closed

Empty response and normal ordered sending are fixed. However timeout scopes end before `aclose()`, a failing sender task is not monitored with the producer and can escape/deadlock queue completion, and Uvicorn still lacks a protocol-level 32 KiB frame cap.

### FIN-F005 — state grounding is asymmetric

New fact additions are checked, but remove/resolve/leave operations are not. Character changes compare internal IDs directly with natural dialogue, rejecting legitimate named entrances. Grounding needs typed operation/evidence spans and canonical name-to-ID resolution.

### FIN-F006 — recovery path has weaker identity than success path

Primary `apply_post_turn_result()` now validates messages and sessions. `record_failed_turn_result()` does not and accepted a cross-session message pair. Both paths must use the same attribution validator.

### FIN-F010 / FIN-F012 — compact and failure UX remain incomplete

All-character state, status, compact Inspector button and semantic nav/tabs exist. But WebSocket close/error still lacks visible recovery/reset, compact CSS removes Settings entirely, and most setup/edit modals lack the dialog/Escape/focus lifecycle.

### FIN-F013 — text escaping is still used in attribute context

Reachable Persona/Lore/World/provider input values and character names are interpolated into quoted attributes through a text-context encoder that does not escape quotes. Direct DOM property assignment is required.

### FIN-F014 — current authority is clear, secondary handoff is not fully synchronized

`spec.md §19.3` and DD-35 are good current contracts. Active summary/roadmap/spec sections still retain obsolete 14-field, 61-test, 223-test, fallback and prior-save language without consistent historical/superseded labels.

## 6. Positive Remediation Results

- FIN-F007: restartable byte-exact migration recovery and package migration verified
- FIN-F008: coordinator-owned deletion verified with an active blocked stream
- FIN-F009: per-character initial state, source relationship/policy and no-op semantics verified
- FIN-F011: UserPersona, Vibe draft approval and prompt payload Inspector verified in source/runtime
- FIN-F015: WebSocket generation teardown and history request dedupe implemented
- FIN-F017: canonical Persona edit projection verified
- FIN-F018: explicit JSON capability evidence verified

## 7. Remaining Risks and Exclusions

- Real Provider, actual LM Studio, Windows/macOS, multi-worker and long-term human RP remain unverified.
- The newly generated dependency lock is newer than the installed test environment. A fresh locked venv must execute all gates.
- Package/runtime passed on the current pre-lock environment only.
- Dependency deprecation warnings remain.

## 8. Required Actions Before PASS

1. Fix FIN-F001~F006 in validation, atomicity, transport and identity boundaries.
2. Complete WS recovery, compact navigation and all critical dialog accessibility.
3. Replace all dynamic attribute interpolation with DOM property APIs.
4. Synchronize stale secondary documentation to §19.3/DD-35.
5. Re-run all gates in a fresh `requirements.lock` environment.
6. Execute failure-specific tests for the exact residual probes above, then start a new numbered independent audit turn.

## 9. Final Decision

**HOLD**

Coder remediation is substantial and demonstrably closes seven findings, but it does not close ten Major findings. The clean automated suite, package build and browser smoke therefore cannot be promoted to an independent PASS.

## 10. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/3/final_audit_report_3.md`를 먼저 읽고,
Turn 3에서 재현된 FIN-F001~F006, FIN-F010, FIN-F012~F014를 현재 계약과 코드에 대조해 수정하세요.
검증된 FIN 항목과 Turn 2/3 봉인 원본·manifest는 수정하지 말고,
수정 후 finding별 failure fixture, fresh locked-environment gate와 다음 numbered 독립 재감사 증거를 기록하세요.
```
