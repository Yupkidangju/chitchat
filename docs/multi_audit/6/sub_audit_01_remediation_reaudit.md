# Chitchat Turn 6 Independent Remediation Re-audit

## 1. Audit Metadata

- 프로젝트: `/mnt/Projects_SSD/python/chitchat`
- 기준 독립 판정: `docs/multi_audit/5/final_audit_report_5.md` — **HOLD**
- coder evidence: `docs/remediation/turn5_remediation_evidence.md` — `Addressed` claim
- 재감사 일자: 2026-08-29 (Asia/Seoul)
- 감사 성격: current dirty working tree read-only independent re-audit
- 제품 코드·테스트·설정·기존 구현 문서 변경: 없음
- 허용된 쓰기: `docs/multi_audit/6/` 및 프로젝트 내부 검증 임시 디렉터리
- 관점 최종 판정: **HOLD**

coder evidence, `tests/test_turn5_remediation.py`, `scripts/verify_spa_lifecycle.mjs`의 PASS를 독립 판정으로 사용하지 않았다. FIN-F005와 FIN-F012를 current contract/source/fresh locked package/actual Chrome에 다시 대조하고, 제공 runner가 다루지 않는 delayed-response rapid-navigation race를 별도로 주입했다.

## 2. Scope and Exclusions

### 포함 범위

- FIN-F005 operation-specific causal evidence와 모든 bound/alias matrix
- FIN-F012 10개 SPA page의 1/2/10회 왕복, endpoint/action 단일 실행, dialog visible/focus
- delayed API response 중 즉시 navigation하는 aborted renderer race
- `spec.md §19.3.3`, `DESIGN_DECISIONS.md DD-38`, coder/independent lineage
- fresh `requirements.lock`, full quality suite, PyInstaller/package health/migration/FK/source freshness
- Turn 2~5 sealed source/manifest/sidecar integrity

### 제외 범위

- 실제 유료 Provider, actual LM Studio server, Windows/macOS, multi-worker, 장기 인간 RP 경험
- Turn 5에서 Verified인 FIN 항목은 current 반증이 없는 한 보존
- secret/key/user data 내용은 출력하지 않음

## 3. Integrity and Read-only Boundary

- Turn 2 verify: PASS, manifest `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 3 verify: PASS, manifest `cd112ee164ba324e5b87a5f159a40b60b3b9e0e34dab7711b7353871d6e567c6`
- Turn 4 verify: PASS, manifest `980861142790dcbaca7848f197bf2c019df8c4deafbd029220f01531f4b590df`
- Turn 5 verify: PASS, manifest `29404ab28157dc78292f9edb9a72a2ad5904f9edcbbf833be1f4bc756138b93a`
- Turn 5 final report SHA-256: `56930029e323eb91de1a7684bc2946c2af1a6005d3c982812cc07152909446e2`
- missing source reports: 모두 `[]`
- 감사 산출물 제외 tracked diff SHA-256: `6c10c20c20bf2d5866cb2a246f59d31542ab05398be65bed63dd35c03c429611`
- cached diff SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- 감사 산출물·검증 임시물 제외 product surface SHA-256: `fe81469d6c647552d1f2edd1a3c99a116a7a239e26d7c15736672382c2f20b29`

## 4. Verification Results

### Targeted and fresh locked quality

- `tests/test_turn5_remediation.py`: **38 passed**
- Turn 2~5 targeted aggregate/full suite: **361 passed**, 309 warnings, 12.54s
- ruff: PASS
- mypy: PASS, 58 source files
- compileall: PASS, 81 Python source/test files
- frontend JS syntax: PASS, 17 modules
- lifecycle script syntax: PASS
- exact 58 lock packages; FastAPI 0.139.0, Pydantic 2.13.4, SQLAlchemy 2.0.51, Uvicorn 0.51.0, PyInstaller 6.22.2, Ruff 0.15.21
- diff checks: PASS

### FIN-F005 independent extension matrix

- unrelated fact span: REJECTED
- unrelated flag span: REJECTED
- summary 2,000 chars: ACCEPTED
- summary 2,001 chars: REJECTED
- `door_locked=true` positive alias `문이 잠겼다`: ACCEPTED
- `door_locked` removal inverse alias `문이 열렸다`: ACCEPTED
- wrong state `door_locked=true` + `문이 열렸다`: REJECTED
- unknown token with canonical literal `dragon awake`: ACCEPTED
- unknown token with arbitrary Korean alias: REJECTED
- aliases separated beyond 64-character proximity: REJECTED
- all scalar/list/character/event/fact/hook/flag operations와 227/228 evidence capacity: targeted suite PASS

### Package/runtime

- PyInstaller: PASS
- package: 113,405,118 bytes, 242 files, frontend 21 files
- binary SHA-256: `66e422958a5ab3ff5b92c2fe506d41bbeb4d533d97889af365d75942cde2ad62`
- coder evidence binary SHA와 일치: PASS
- packaged `/api/health`: HTTP 200, version 1.1.3
- Alembic: `e83b7c2d4f10`
- `world_entries.category`: present
- `PRAGMA foreign_key_check`: `[]`
- package보다 새로운 `src/`/`frontend/` files: 0

### Provided SPA lifecycle runner

`scripts/verify_spa_lifecycle.mjs`를 재생성 package/Chrome에 직접 실행했다.

- visits=1: 10/10 page PASS, runtimeErrors 0
- visits=2: 10/10 page PASS, runtimeErrors 0
- visits=10: 10/10 page PASS, runtimeErrors 0
- Chat/Provider/Model/Persona/UserPersona/Lore/World/ChatProfile/PromptOrder/Settings action과 endpoint별 호출은 runner 조건에서 정확히 1회

### Independent delayed-response rapid-navigation probes

Browser의 `fetch`를 test page 안에서만 500ms 지연하고 10ms 뒤 다른 page로 이동했다.

1. UserPersona → Settings, delayed `/api/user-personas`
   - active nav: `settings`
   - rendered heading: `👤 사용자 역할과 경계`
   - stale UserPersona renderer가 최신 Settings DOM을 덮어씀
2. Settings → Personas, delayed `/api/settings` + `/api/providers`
   - active/rendered page는 Personas
   - old Settings continuation이 detached `#settings-content`를 사용해 `Uncaught (in promise)` 발생
3. Chat → Settings, delayed `/api/sessions`
   - active/rendered page는 Settings
   - old Chat continuation이 `#btn-new-session` null에서 `addEventListener`를 호출
   - exact runtime error: `TypeError: Cannot read properties of null (reading 'addEventListener') at renderChat ... chat.js:86`
4. Personas → Settings, delayed `/api/personas`
   - active/rendered Settings 유지, runtime error 0
   - route signal을 실제로 소비하는 delegated page는 safe control로 확인

## 5. Finding Ledger

| Finding | Turn 6 independent status | Severity | Evidence summary |
|---|---|---|---|
| FIN-F001 | **Verified, preserved** | none | Turn 5 판정 보존. |
| FIN-F002 | **Verified, preserved** | none | Turn 5 판정 보존. |
| FIN-F003 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F004 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F005 | **Verified** | none | unrelated span, operation-specific normalized target/name/flag aliases, all bounds와 capacity가 계약대로 동작한다. |
| FIN-F006 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F007 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F008 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F009 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F010 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F011 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F012 | **Needs Fix** | Major | normal 1/2/10 navigation은 통과하지만 Chat/UserPersona/Settings가 route signal을 소비하지 않아 delayed-response rapid navigation에서 stale overwrite/uncaught continuation이 발생한다. |
| FIN-F013 | **Verified, preserved** | none | Turn 5 판정 보존. |
| FIN-F014 | **Verified, preserved** | none | Turn 5 판정 보존. |
| FIN-F015 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F016 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F017 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F018 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F019 | **Verified, preserved** | none | Turn 5 판정 보존. |
| FIN-F020 | **Verified, reproduced** | none | fresh locked quality/build/package/runtime을 다시 재생산했다. |

합계:

- Verified: 19
- Needs Fix: 1
- Remaining Critical: 0
- Remaining Major: 1
- Remaining Minor: 0

## 6. Detailed Blocking Finding

### [FIN-F012] Route-scoped ownership이 10개 SPA renderer 전체에 적용되지 않음

- Pass: Debug / Implementation / UI
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `app.js`는 navigation마다 AbortController를 만들고 `render(container, {signal})`을 호출한다.
  - delegated pages는 await 뒤 `signal.aborted`를 검사하고 listener를 signal에 연결한다.
  - `frontend/js/pages/user_personas.js:3`과 `settings.js:13`은 `{signal}`을 받지 않으며 await 뒤 abort/stale check가 없다.
  - `frontend/js/pages/chat.js:25`도 route signal을 받지 않고 `await loadSessions()` 뒤 DOM 존재/abort 확인 없이 binding을 계속한다.
  - 실제 packaged Chrome에서 stale overwrite 1건과 uncaught async continuation 2건이 재현됐다.
- Expected: §19.3.3/DD-38에 따라 10개 page 모두 navigation abort 뒤 old renderer가 DOM/listener/action을 남기지 않는다.
- Actual: normal-speed 왕복은 안정됐으나 response latency가 navigation보다 길면 latest page ownership을 old renderer가 침범한다.
- Impact:
  - active navigation과 화면 내용이 불일치한다.
  - uncaught promise exception으로 subsequent page behavior가 불안정해진다.
  - 느린 로컬 DB/장치/대규모 데이터에서 정상 사용자 navigation만으로 재현 가능하다.
- Suggested Fix:
  - Chat/UserPersona/Settings도 `{signal}`을 받고 모든 await 뒤 `if (signal?.aborted) return`을 적용한다.
  - 가능하면 API helper가 AbortSignal을 fetch에 전달해 pending request 자체를 취소한다.
  - Chat의 module-local controller를 route signal과 결합하거나 router-owned lifecycle 하나로 수렴한다.
  - provided lifecycle runner에 delayed fetch + 10ms navigation matrix와 stale DOM/exception assertion을 추가한다.
- Re-audit:
  - 모든 10개 page의 primary load endpoint를 각각 지연하고 즉시 away navigation한다.
  - final active nav/heading/DOM가 destination과 일치하고 runtime error, stale listener, side effect가 0인지 확인한다.

## 7. Verified Remediation Evidence

- FIN-F005: operation-specific causal binding이 Turn 5의 unrelated quote laundering과 evidence bound mismatch를 닫았다.
- FIN-F012 partial: persistent delegated listener 누적은 route signal로 해소됐고 normal 1/2/10회 왕복/action single-call은 package에서 통과했다.
- Fresh lock/package hash/source freshness와 DB runtime은 coder evidence와 일치했다.

## 8. Cross-pass Conflict

### [XPF-T6-001] Normal-speed lifecycle PASS와 abort-race FAIL의 충돌

- Related Finding: FIN-F012
- Conflict: 제공 runner는 page 전환마다 100ms를 대기해 local API completion 뒤 이동하므로 1/2/10회 모두 PASS한다. 요청서가 요구한 빠른 navigation/aborted renderer는 지연 응답을 주입하지 않는다.
- Resolution: supported asynchronous SPA에서 response보다 navigation이 빠른 actual packaged Chrome 결과를 우선한다.
- Gate Impact: Major, HOLD.

## 9. Accepted Risks and Clarifications

- Accepted Risk: 없음.
- Needs Spec Clarification: 없음. §19.3.3/DD-38은 모든 renderer와 aborted async continuation을 포함한다.

## 10. Final Decision

**HOLD**

FIN-F005는 독립 검증으로 닫혔다. FIN-F012의 listener duplication은 개선됐으나 route abort contract가 Chat/UserPersona/Settings에 적용되지 않아 stale DOM overwrite와 uncaught promise exception이 actual package에서 재현됐다. Critical은 없지만 Major 1건이므로 PASS로 승격할 수 없다.

## 11. Required Actions Before PASS

1. Chat/UserPersona/Settings 포함 모든 renderer가 router AbortSignal을 소비하고 await 뒤 stale completion을 중단한다.
2. API helper에 optional AbortSignal 전달을 지원해 navigation 시 pending read를 취소한다.
3. lifecycle runner에 endpoint별 delayed fetch + immediate away-navigation matrix를 추가한다.
4. destination DOM/active nav 일치, runtime error 0, stale action/listener 0을 package에서 검증한다.
5. fresh locked package/Chrome 이후 다음 numbered independent audit을 시작한다.

## 12. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/6/final_audit_report_6.md`를 먼저 읽고,
Turn 6에서 남은 FIN-F012를 spec.md §19.3.3/DD-38 및 actual packaged SPA runtime에 대조해 수정하세요.
Turn 2~6 봉인 원본·manifest와 Verified FIN 판정은 수정하지 말고,
Chat/UserPersona/Settings를 포함한 10개 page 각각에 delayed primary fetch + 10ms away-navigation을 주입해
destination nav/DOM 일치, runtime error 0, stale listener/action/API side effect 0을 회귀 fixture로 고정한 뒤
fresh locked package/Chrome 증거와 다음 numbered 독립 재감사 요청을 기록하세요.
```
