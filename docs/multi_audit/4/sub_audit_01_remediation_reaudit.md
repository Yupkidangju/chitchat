# Chitchat Turn 4 Independent Remediation Re-audit

## 1. Audit Metadata

- 프로젝트: `/mnt/Projects_SSD/python/chitchat`
- 기준 독립 판정: `docs/multi_audit/3/final_audit_report_3.md` — **HOLD**
- coder claim: `docs/remediation/turn3_remediation_evidence.md` — `Addressed`
- 재감사 일자: 2026-08-29 (Asia/Seoul)
- 감사 성격: current dirty working tree의 read-only 독립 재감사
- 제품 코드·테스트·설정·기존 구현 문서 변경: 없음
- 허용된 쓰기: `docs/multi_audit/4/` 감사 산출물과 검증용 프로젝트 내부 임시 디렉터리뿐
- 최종 관점 판정: **HOLD**

coder evidence의 `Addressed`와 green test 수치는 독립 판정으로 승격하지 않았다. Turn 3에서 남은 FIN finding을 현재 계약, 구현, 회귀 테스트, fresh locked environment, 재생성 package, 실제 Uvicorn/WebSocket 및 Chrome runtime에 다시 대조했다.

## 2. Scope and Exclusions

### 포함 범위

- `FIN-F001`~`FIN-F006`, `FIN-F010`, `FIN-F012`~`FIN-F014`
- 연결된 `FIN-F016`, `FIN-F019`, `FIN-F020`
- `spec.md §19.3.1`, `DESIGN_DECISIONS.md DD-36`, 현재 secondary handoff 문서
- `tests/test_turn3_remediation.py`와 관련 기존 회귀 테스트
- `requirements.lock`만으로 구성한 새 temporary venv
- PyInstaller package, `/api/health`, Alembic head, FK, 32 KiB WebSocket frame, Chrome 320/768/1024/1440px
- Turn 2/3 sealed manifest와 source report 무결성

### 보존·제외 범위

- Turn 3에서 이미 Verified인 FIN 항목은 재작성하거나 완화하지 않았다. 현재 소스와 충돌하는 새 증거가 없는 한 판정을 보존했다.
- 실제 유료 Provider, 실제 LM Studio server, Windows/macOS, multi-worker, 장기 인간 RP 품질은 실행하지 않았다.
- Turn 2/3 sealed source report, manifest, sidecar는 읽기와 verify만 수행했다.
- `.env`, 실제 key material, 사용자 secret은 검사 출력과 보고서에 포함하지 않았다.

## 3. Integrity and Read-only Boundary

- Turn 2 `report_integrity.py verify`: PASS, missing source reports `[]`
- Turn 2 manifest SHA-256: `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 3 `report_integrity.py verify`: PASS, missing source reports `[]`
- Turn 3 manifest SHA-256: `cd112ee164ba324e5b87a5f159a40b60b3b9e0e34dab7711b7353871d6e567c6`
- Turn 3 final report SHA-256: `f4e6997bf2540b9df0f39c25bd5907a4fe4d316d9c1c317089facb6b455ec6a2`
- 감사 산출물 제외 tracked diff SHA-256 기준점: `d69aa9f1da8a141890439a8027600e81148520f204f68eee09d405a9509b2387`
- cached diff SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty)
- 감사 산출물·검증 임시물 제외 product surface SHA-256 기준점: `65db4e6b84bd41eb39336da7737e3d3080fdd8982ae1e2f59f304dc79434ab0c`

## 4. Verification Commands and Results

### Fresh hash-locked environment

프로젝트 내부 `mktemp` 디렉터리에 Python 3.14.4 venv를 새로 만들고 다음 순서로 실행했다.

```text
uv venv <audit-temp>/venv --python .venv/bin/python
uv pip sync --python <audit-temp>/venv/bin/python requirements.lock
uv pip install --python <audit-temp>/venv/bin/python --no-deps -e .
<audit-temp>/venv/bin/python -m pytest -q -p no:cacheprovider
<audit-temp>/venv/bin/ruff check . --no-cache
<audit-temp>/venv/bin/mypy src/chitchat --cache-dir <audit-temp>/mypy-cache
PYTHONPYCACHEPREFIX=<audit-temp>/pycache <audit-temp>/venv/bin/python -m compileall -q src tests
find frontend -type f -name '*.js' -print0 | xargs -0 -n1 node --check
```

결과:

- resolved/installed lock packages: 58
- exact core versions: FastAPI 0.139.0, Pydantic 2.13.4, SQLAlchemy 2.0.51, Uvicorn 0.51.0, PyInstaller 6.22.2, Ruff 0.15.21
- targeted Turn 3 fixture: 9 passed
- fresh full pytest: **303 passed**, 291 warnings, 14.94s
- ruff: PASS
- mypy: PASS, 58 source files
- compileall: PASS, source/test Python 79 files
- JavaScript syntax: PASS, 17 modules
- `git diff --check` 및 cached diff check: PASS

### Fresh package/runtime

```text
<audit-temp>/venv/bin/python -m PyInstaller chitchat.spec --noconfirm --clean \
  --distpath <audit-temp>/dist --workpath <audit-temp>/build
```

- PyInstaller: PASS
- package bytes: 113,392,439; frontend files: 21
- binary SHA-256: `a879a9000ab04a5aad911fddb08d26f60bcfd764f5b78a98e54d128735b42500`
- coder evidence binary SHA와 일치: PASS
- packaged `/api/health`: HTTP 200, version 1.1.3
- packaged DB revision: `e83b7c2d4f10`
- `world_entries.category`: present
- `PRAGMA foreign_key_check`: `[]`
- real WebSocket 32,768-byte text frame: accepted by protocol layer
- real WebSocket 32,769-byte text frame: close 1009, `frame exceeds limit of 32768 bytes`

### Chrome/CDP runtime

재생성 package를 대상으로 native Chrome DevTools Protocol을 사용했다. Browser DOM/AX/network/console 출력은 비신뢰 데이터로만 취급했다.

| Width | Horizontal overflow | Visible primary nav | Settings visible | Settings AX | HTTP/runtime error |
|---:|---:|---:|---|---|---|
| 320 | 0 | 10 | Yes | Yes | 0 |
| 768 | 0 | 10 | Yes | Yes | 0 |
| 1024 | 0 | 10 | Yes | Yes | 0 |
| 1440 | 0 | 10 | Yes | Yes | 0 |

- server shutdown 중 active chat: `다시 연결` button 생성, send button `전송`/enabled로 복구 — PASS
- new-session dialog open: role `dialog`, `aria-modal=true`, accessible label, initial focus `ns-title` — PASS
- cancel button close 뒤 active element ID: empty, original `btn-new-session`으로 복구되지 않음 — FAIL
- malicious character name `Mira\" autofocus data-pwn=\"yes`: `.character-state`에 새 `autofocus`와 `data-pwn` attribute 생성 — FAIL
- malicious Lorebook name `Lore\" autofocus data-evil=\"yes`: `.profile-info`에 새 `autofocus`와 `data-evil` attribute 생성 — FAIL

## 5. Finding Ledger

| Finding | Turn 4 independent status | Current severity | Evidence summary |
|---|---|---|---|
| FIN-F001 | **Needs Fix** | Minor residual | core missing/disabled/duplicate/over-limit reference는 Provider 전 fail-closed하지만 packaged REST는 missing Persona를 422가 아닌 500 `INTERNAL_ERROR`로 반환했다. |
| FIN-F002 | **Needs Fix** | Major | wrong nested scalar/list type은 거부하지만 `topic_comfort`의 2,001-character dynamic key가 strict parser를 통과했다. nested item bound 계약이 완결되지 않았다. |
| FIN-F003 | **Verified** | none | cache replacement rollback이 old cache를 보존하고 active selected Lore/Persona item/byte bounds가 적용된다. |
| FIN-F004 | **Verified** | none | hanging close, first sender failure, protocol 32 KiB±1 및 stable task termination을 재실행했다. |
| FIN-F005 | **Needs Fix** | Major | symmetric value matching은 추가됐지만 typed evidence object/span은 없다. 정상 자연어 `문이 잠겼다/열렸다`로 boolean `flags_set`과 internal-key `flags_removed`가 모두 거부됐다. |
| FIN-F006 | **Verified** | none | failed compensation이 shared role/same-session attribution validator를 사용하고 cross-session fixture를 무기록 거부한다. |
| FIN-F007 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F008 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F009 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F010 | **Verified** | none | 320/768 Settings 및 AX 접근, server disconnect 시 reconnect action/send reset을 실제 Chrome에서 확인했다. |
| FIN-F011 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F012 | **Needs Fix** | Major | 공용 dialog role/ARIA/initial focus/Escape는 개선됐지만 remove 기반 cancel/submit close가 return focus를 실행하지 않는다. |
| FIN-F013 | **Needs Fix** | Major | `aria-label`과 Lore/World `data-extra*`에 text-context `escapeHtml`을 보간해 실제 새 attributes가 생성됐다. |
| FIN-F014 | **Needs Documentation Recovery** | Major | `spec.md:1510`의 active keyword fallback과 `implementation_summary.md:410`의 property-only claim이 §19.3.1/current runtime과 충돌한다. |
| FIN-F015 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F016 | **Verified** | none | omitted request language가 `None`이고 global preference fallback을 사용한다. |
| FIN-F017 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F018 | **Verified (preserved)** | none | Turn 3 판정 보존. |
| FIN-F019 | **Needs Fix** | Minor | REST UTF-8 bounds는 개선됐지만 `ChatService`의 `on_error(str(e))` sentinel이 WebSocket error payload로 그대로 전달됐다. |
| FIN-F020 | **Verified** | none | fresh lock-only venv에서 전체 quality/build/package/runtime gate를 재생산했고 binary SHA도 일치했다. |

합계:

- Verified: 13
- Needs Fix / Needs Documentation Recovery: 7
- Remaining Critical: 0
- Remaining Major: 5
- Remaining Minor: 2

## 6. Detailed Open Findings

### [FIN-F001] Reference graph는 fail-closed지만 API 실패 의미는 닫히지 않음

- Pass: Implementation / Debug
- Severity: Minor residual (Turn 3 Major core risk는 해소)
- Status: Needs Fix
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:217-252`, `390-407`은 count, duplicate, existence/enabled, byte cap을 강제한다.
  - `src/chitchat/api/routes/profiles.py:785-795`, `831-843`은 builder의 `ValueError`를 422로 변환하지 않는다.
  - packaged request with `persona_ids=["ai_missing"]` returned HTTP 500 and stable `INTERNAL_ERROR`.
- Expected: Provider call 0회와 stable 422 validation response.
- Actual: Provider call 전 중단은 되지만 client는 내부 장애로 오인한다.
- Impact: canon divergence 위험은 닫혔으나 Vibe 설정 오류의 복구 경로와 API 계약이 불완전하다.
- Suggested Fix: selected-reference validation exception을 route/service 공용 domain error로 정규화하고 422 code/message로 매핑한다.
- Re-audit: missing/disabled/duplicate/over-limit Persona/Lore 요청의 HTTP 422, stable error code, Provider call 0회를 함께 검증한다.

### [FIN-F002] Strict Persona nested item bound가 일부 dynamic map에서 누락됨

- Pass: Implementation / Security
- Severity: Major
- Status: Needs Fix
- Evidence: `src/chitchat/domain/vibe_fill.py:118-123`은 `topic_comfort` count/score만 검사하고 topic key 길이를 검사하지 않는다. 2,001-character key를 넣은 complete Persona fixture가 `success=True`였다.
- Expected: §19.3.1에 따라 모든 nested field/item/map key가 declared bound를 가져야 한다.
- Actual: dynamic topic key는 전체 256 KiB cap 안에서 개별 item bound 없이 source/prompt로 승격될 수 있다.
- Impact: strict source-card 계약이 부분적이며 Provider-controlled oversized policy label이 runtime instruction surface에 남는다.
- Suggested Fix: manual validator를 유지한다면 dynamic map key/value/count에 공용 bounded validator를 적용하고, 가능하면 versioned typed model로 schema를 한곳에 고정한다.
- Re-audit: 각 dynamic map의 key/value/count `limit-1/limit/limit+1`, extra, wrong type matrix를 실행한다.

### [FIN-F005] Scene evidence가 typed provenance가 아니라 mutation literal 비교에 머묾

- Pass: Implementation / Security
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `src/chitchat/services/post_turn_analyzer.py:85-112`는 patch value를 합친 대화 문자열의 substring과 비교한다.
  - boolean `flags_set={"door_locked": true}`는 literal `true`를, `flags_removed=["door_locked"]`는 internal key를 자연어에서 요구한다.
  - 자연어 `문이 잠겼다`/`문이 이제 열렸다` fixture는 두 정상 flag operation을 모두 거부했다.
- Expected: operation, canonical target, source message와 exact span을 분리한 typed evidence; canonical name/flag mapping 뒤 검증.
- Actual: destructive operation의 무근거 적용은 막지만 정상 semantic flag 변화도 자연어와 internal representation 차이 때문에 막힌다.
- Impact: 세계 상태의 안전성은 개선됐으나 scene flag 인과 경로가 실사용에서 단절된다.
- Suggested Fix: patch와 별도의 typed evidence list를 schema에 추가하고, flag key/value 자체가 아니라 source span이 operation을 증명하도록 매핑한다.
- Re-audit: location/fact/event/hook/character/flag add-remove-resolve 각각에 valid span, wrong span, wrong entity, wrong source message를 실행한다.

### [FIN-F012] 공용 dialog close lifecycle이 remove 경로의 focus restore를 놓침

- Pass: Implementation / UI
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `frontend/js/dialog.js`는 `style.display='none'` mutation에서만 return focus를 복구한다.
  - `frontend/js/pages/chat_session.js:226-229`와 submit success는 modal을 직접 `remove()`한다.
  - Chrome에서 `btn-new-session` → dialog → cancel 후 dialog는 제거됐지만 `document.activeElement.id`가 empty였다.
- Expected: 모든 close path에서 original control로 focus restore.
- Actual: Escape/고정 modal hide와 동적 modal remove가 서로 다른 lifecycle을 가진다.
- Impact: 키보드·screen-reader 사용자가 핵심 세션 생성 workflow를 닫은 뒤 위치를 잃는다.
- Suggested Fix: controller가 `close()`/cleanup/focus restore를 소유하게 하고 close button, Escape, submit success, navigation teardown이 동일 API를 사용하게 한다.
- Re-audit: 각 setup/edit dialog의 Cancel, Escape, Save, route navigation에서 focus target과 trap teardown을 실제 browser로 확인한다.

### [FIN-F013] 동적 attribute 보간이 실제 stored attribute injection을 허용함

- Pass: Security
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `frontend/js/pages/chat_composer.js:250`의 character name `aria-label`.
  - `frontend/js/pages/lorebooks.js:68,144,159` 및 `worldbooks.js:68,144,159`의 `data-extra*`.
  - text-context `escapeHtml`은 quote를 attribute-safe하게 만들지 않는다.
  - packaged Chrome에서 malicious character/Lore names가 새 `autofocus`, `data-pwn`, `data-evil` attributes를 생성했다.
- Expected: §19.3.1에 따라 dynamic attribute는 DOM property/dataset API로만 설정하고 added attribute 0건.
- Actual: input `.value` fixes는 유효하지만 ARIA/dataset sink inventory가 불완전하다.
- Impact: stored markup/attribute injection, focus hijack와 UI spoofing이 가능하다. CSP는 이 boundary를 대체하지 않는다.
- Suggested Fix: dynamic cards/controls/state sections를 DOM API로 만들고 `.ariaLabel`, `.dataset.*`, `.title`, `.textContent`를 할당한다. 동적 attribute interpolation 정적 금지 test를 전체 frontend에 적용한다.
- Re-audit: quote, angle, ampersand, bidi/control fixture를 Persona/Lore/World/session/character/snapshot 전 sink에 넣고 nodes/attributes/focus 변화가 0인지 browser DOM으로 확인한다.

### [FIN-F014] current authority에 obsolete fallback과 false completion claim이 남음

- Pass: Implementation / Documentation
- Severity: Major
- Status: Needs Documentation Recovery
- Evidence:
  - `spec.md:1498`은 §19.1 자체를 우선 authority로 표시하지만 `spec.md:1510`은 failed turn에 keyword fallback mutation을 허용한다.
  - §19.3과 DD-35는 failed state 불변/keyword fallback 폐기를 선언한다.
  - `implementation_summary.md:410`은 `property-only dynamic controls` 완료를 주장하지만 FIN-F013 browser repro와 충돌한다.
  - `audit_roadmap.md` Phase 8의 14-field/61/223 수치는 historical snapshot으로 명시되어 이 부분은 회복됐다.
- Expected: stale clause 바로 옆에 superseded scope/link를 두고 current summary는 실제 독립 상태를 과대 주장하지 않는다.
- Actual: 한 문서 안에서 authority order와 later supersession을 추론해야 하며 secondary handoff가 아직 false completion을 전달한다.
- Impact: 다음 코더가 keyword fallback을 재도입하거나 DOM boundary를 완료된 것으로 오인할 수 있다.
- Suggested Fix: §19.1 status/authority와 item 5를 inline superseded historical contract로 명시하고, summary의 Turn 3 항목을 coder claim/Turn 4 residual 상태로 정정한다.
- Re-audit: stale-string search뿐 아니라 각 문구의 nearest status/supersession link와 current implementation을 대조한다.

### [FIN-F019] WebSocket error payload에 raw service exception이 남음

- Pass: Debug / Security
- Severity: Minor
- Status: Needs Fix
- Evidence: `src/chitchat/services/chat_service.py:552-558`이 `on_error(str(e))`를 호출하고 route callback은 이를 client `content`로 그대로 전송한다. sentinel `provider secret body: TOKEN-DO-NOT-EXPOSE`가 WebSocket error payload에 그대로 관찰됐다.
- Expected: client에는 stable code/message만 노출하고 raw exception/provider body는 bounded server log에서만 다룬다.
- Actual: HTTP/close reason은 정규화됐지만 normal stream error event는 우회한다.
- Impact: provider/library detail 노출과 불안정한 client contract가 남는다.
- Suggested Fix: `ChatService`가 typed/stable error outcome을 반환하고 transport가 allowlisted code/message만 직렬화한다.
- Re-audit: secret-like sentinel exception의 client payload·close reason·log redaction을 비교한다.

## 7. Verified Remediation Evidence

- FIN-F003: duplicate-row failure가 model cache transaction을 rollback하고 old row를 유지했다. selected Lore는 enabled-only, 5-book 및 64 KiB cap을 적용한다.
- FIN-F004: Provider/Vibe/PostTurn close가 timeout scope 안에 있고 sender/producer가 함께 감시된다. targeted hanging close/failing sender와 real 32 KiB±1 Uvicorn frame을 통과했다.
- FIN-F006: primary/failed UoW가 같은 `_validate_turn_attribution()`을 사용한다.
- FIN-F010: all-width Settings와 shutdown recovery button/reset을 Chrome에서 확인했다.
- FIN-F016: omitted language는 global preference에 위임된다.
- FIN-F020: lock-only fresh environment에서 quality, build, package/runtime를 재생산했고 package binary SHA가 coder evidence와 일치했다.

## 8. Cross-pass Conflicts

### [XPF-T4-001] Green suite와 security/browser runtime의 충돌

- Related Findings: FIN-F012, FIN-F013
- Conflict: 303 tests와 `tests/test_turn3_remediation.py` 9건은 PASS지만 test는 `activateDialog`/금지 문자열 존재 여부 중심이며 remove close와 remaining ARIA/dataset sink를 실행하지 않는다.
- Resolution: 실제 packaged Chrome의 focus/DOM 결과를 우선한다.
- Gate Impact: FIN-F012/F013은 Needs Fix, 전체 HOLD.

### [XPF-T4-002] coder documentation과 current implementation의 충돌

- Related Findings: FIN-F014, FIN-F019
- Conflict: coder evidence/summary는 property-only controls와 stable WS error를 완료로 기록하지만 source/runtime은 반증한다.
- Resolution: coder claim은 provenance로만 보존하고 current source/runtime을 독립 판정 근거로 사용한다.
- Gate Impact: FIN-F014 Major, FIN-F019 Minor.

## 9. Accepted Risks and Needs Clarification

- Accepted Risk: 없음. 남은 Major를 명시적 owner/expiry가 없는 Accepted Risk로 바꾸지 않았다.
- Needs Spec Clarification: 없음. §19.3.1과 DD-36은 요구를 판정하기에 충분히 명확하다.

## 10. Final Decision

**HOLD**

Fresh locked environment와 package reproducibility는 독립 검증됐고 Turn 3 잔여 중 FIN-F003/F004/F006/F010/F016/F020은 닫혔다. 그러나 FIN-F002, FIN-F005, FIN-F012, FIN-F013, FIN-F014의 Major 5건이 current contract와 실제 runtime에 대조해 남아 있다. 특히 stored attribute injection은 실제 Chrome DOM에서 재현됐다. 따라서 coder evidence와 green suite를 독립 PASS로 승격할 수 없다.

## 11. Required Actions Before PASS

1. FIN-F013의 모든 dynamic ARIA/title/dataset/value sink를 DOM property API로 전환하고 whole-frontend sink inventory regression을 추가한다.
2. FIN-F005에 typed operation/source/span evidence schema를 구현해 natural text와 canonical flag/entity mapping을 분리한다.
3. FIN-F002 dynamic map key/value/count bound를 strict source schema에 포함한다.
4. FIN-F012 dialog controller가 remove/hide/save/navigation 모든 close path와 focus restore를 소유하게 한다.
5. FIN-F014 stale authority/false completion claim을 current independent status와 동기화한다.
6. FIN-F001 reference error를 422로, FIN-F019 stream error를 stable allowlisted payload로 정규화한다.
7. exact failure fixtures와 fresh locked package/Chrome gate를 실행한 뒤 다음 numbered 독립 재감사를 시작한다.

## 12. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/4/final_audit_report_4.md`를 먼저 읽고,
Turn 4에서 남은 FIN-F002, FIN-F005, FIN-F012~FIN-F014와 Minor residual FIN-F001/FIN-F019를
현재 spec.md §19.3.1 및 DD-36과 실제 코드에 대조해 수정하세요.
Turn 2~4 봉인 원본·manifest와 Verified FIN 판정은 수정하지 말고,
수정 후 nested dynamic-map limit±1, typed flag evidence, 모든 dialog close focus,
whole-frontend attribute injection, stable 422/WS error fixture와 fresh locked package/Chrome 증거를 기록하세요.
```
