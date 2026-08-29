# Chitchat Independent Re-audit — Turn 4 Final Report

## 1. Final Decision

**HOLD**

`docs/remediation/turn3_remediation_evidence.md`의 coder claim과 303-test green suite를 독립 PASS로 간주하지 않고 current contract, source, failure fixture, fresh locked package, real WebSocket 및 packaged Chrome에서 재검증했다.

Turn 3의 10개 Major 중 FIN-F003, FIN-F004, FIN-F006, FIN-F010은 해소됐다. 그러나 FIN-F002, FIN-F005, FIN-F012, FIN-F013, FIN-F014의 **Major 5건**이 남아 있다. Open Critical은 0건이다.

## 2. Provenance and Integrity

- 프로젝트: `/mnt/Projects_SSD/python/chitchat`
- 감사 일자: 2026-08-29 (Asia/Seoul)
- prior independent verdict: `docs/multi_audit/3/final_audit_report_3.md` — HOLD
- coder evidence: `docs/remediation/turn3_remediation_evidence.md` — 독립 판정이 아닌 remediation claim
- independent source: `docs/multi_audit/4/sub_audit_01_remediation_reaudit.md`
- product changes by auditor: none
- Turn 2 manifest verify: PASS, SHA-256 `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 3 manifest verify: PASS, SHA-256 `cd112ee164ba324e5b87a5f159a40b60b3b9e0e34dab7711b7353871d6e567c6`
- Turn 3 final report SHA-256: `f4e6997bf2540b9df0f39c25bd5907a4fe4d316d9c1c317089facb6b455ec6a2`
- Turn 4 source report SHA-256: `6c69c85d6a38f0868a85606346821a3c5a5b46d8bf9e4c495f607a553991e502`
- Turn 4 manifest SHA-256: `980861142790dcbaca7848f197bf2c019df8c4deafbd029220f01531f4b590df`
- Turn 4 missing source reports: `[]`

## 3. Independent Verification Summary

### Passed gates

- fresh `requirements.lock` environment: 58 exact packages
- pytest: **303 passed**, 291 warnings, 14.94s
- targeted Turn 3 remediation fixture: 9 passed
- ruff: PASS
- mypy: PASS, 58 source files
- compileall: PASS, 79 Python source/test files
- frontend JavaScript syntax: PASS, 17 modules
- scoped/cached `git diff --check`: PASS
- PyInstaller 6.22.2: PASS
- package size: 113,392,439 bytes; frontend 21 files
- package binary SHA-256: `a879a9000ab04a5aad911fddb08d26f60bcfd764f5b78a98e54d128735b42500`, coder evidence와 동일
- packaged health: HTTP 200, version 1.1.3
- packaged migration: `e83b7c2d4f10`, World category present, FK violation 0
- WebSocket frame: 32,768 bytes accepted; 32,769 bytes close 1009
- Chrome 320/768/1024/1440px: horizontal overflow 0, Settings visible/AX available, HTTP/runtime error 0
- active WebSocket server shutdown: reconnect button 생성 및 send state 복구

### Directly reproduced residuals

1. complete Persona의 `topic_comfort`에 2,001-character dynamic key를 넣어도 parser `success=True`.
2. natural flag state text에서 boolean `flags_set`과 internal-key `flags_removed`가 모두 evidence error로 거부됨; typed evidence span schema는 없음.
3. new-session dialog Cancel 뒤 modal은 제거되지만 focus가 original `btn-new-session`으로 복귀하지 않음.
4. malicious character name이 `aria-label`을 분리해 새 `autofocus`와 `data-pwn` attribute 생성.
5. malicious Lorebook name이 `data-extra1`을 분리해 새 `autofocus`와 `data-evil` attribute 생성.
6. `spec.md §19.1`의 keyword fallback과 현재 failed-state immutable 계약이 같은 current authority에서 충돌.
7. missing Persona Vibe request는 Provider 호출 전 실패하지만 packaged REST status가 422가 아닌 500.
8. secret-like sentinel service exception이 WebSocket error `content`로 그대로 전달됨.

## 4. FIN-F001~FIN-F020 Ledger

| Finding | Independent status | Severity / gate |
|---|---|---|
| FIN-F001 | **Needs Fix** — core reference graph는 fail-closed; REST 500 residual | Minor |
| FIN-F002 | **Needs Fix** — dynamic nested map item bound 누락 | Major / HOLD |
| FIN-F003 | **Verified** — atomic old-or-complete-new cache와 active/bounded selected context | none |
| FIN-F004 | **Verified** — close deadline, monitored sender, protocol frame cap | none |
| FIN-F005 | **Needs Fix** — typed operation/source/span evidence 미구현, valid flag mutation 단절 | Major / HOLD |
| FIN-F006 | **Verified** — success/failure shared attribution validator | none |
| FIN-F007 | **Verified, Turn 3 preserved** | none |
| FIN-F008 | **Verified, Turn 3 preserved** | none |
| FIN-F009 | **Verified, Turn 3 preserved** | none |
| FIN-F010 | **Verified** — compact Settings와 visible WebSocket recovery | none |
| FIN-F011 | **Verified, Turn 3 preserved** | none |
| FIN-F012 | **Needs Fix** — remove close path focus restore 누락 | Major / HOLD |
| FIN-F013 | **Needs Fix** — ARIA/dataset stored attribute injection 재현 | Major / HOLD |
| FIN-F014 | **Needs Documentation Recovery** — fallback/summary current claim drift | Major / HOLD |
| FIN-F015 | **Verified, Turn 3 preserved** | none |
| FIN-F016 | **Verified** — omitted language uses global preference | none |
| FIN-F017 | **Verified, Turn 3 preserved** | none |
| FIN-F018 | **Verified, Turn 3 preserved** | none |
| FIN-F019 | **Needs Fix** — raw stream exception reaches WebSocket error payload | Minor |
| FIN-F020 | **Verified** — fresh locked quality/build/package/runtime reproduced | none |

Totals:

- Verified: 13
- Needs Fix / Needs Documentation Recovery: 7
- Remaining Critical: 0
- Remaining Major: 5
- Remaining Minor: 2

## 5. Blocking Findings

### FIN-F002 — nested source schema의 dynamic map item bound가 열려 있음

Wrong scalar/list type과 많은 known-key/score/count 경계는 개선됐다. 그러나 `social_model.relationship_state.topic_comfort`의 dynamic key에는 item bound가 없고 2,001-character key가 strict parse를 통과한다. §19.3.1의 모든 nested field/item bound 계약을 충족하지 않는다.

### FIN-F005 — 대칭 literal check는 typed grounding을 대체하지 못함

Add/remove/resolve/leave candidate와 canonical character name mapping은 개선됐다. 그러나 operation/source message/span을 표현하는 typed evidence가 없으며, flag value `true` 또는 internal key `door_locked`를 자연어에서 literal로 요구한다. 결과적으로 무근거 mutation은 차단되지만 정상 flag 인과관계도 적용할 수 없다.

### FIN-F012 — dialog semantics는 개선됐지만 close lifecycle이 분기됨

role, `aria-modal`, accessible name, initial focus와 Escape는 확인됐다. 하지만 dynamic session modal의 Cancel/Save는 element를 직접 제거하므로 공용 observer가 focus restore를 실행하지 못한다. 키보드로 Cancel을 실행한 경우도 focus position을 잃는다.

### FIN-F013 — property-only claim과 달리 attribute injection이 runtime에서 재현됨

Input value 일부는 DOM property로 전환됐으나 character state `aria-label`, Lore/World `data-extra*`, 일부 title attribute가 text-context escape를 quoted attribute에 넣는다. packaged Chrome에서 새 attributes와 autofocus가 실제 생성됐다. CSP는 이 stored UI injection의 보조 방어일 뿐 boundary가 아니다.

### FIN-F014 — 최신 계약과 secondary handoff가 아직 충돌함

`audit_roadmap.md`의 오래된 14-field/61/223-test 수치는 historical snapshot으로 회복됐다. 반면 `spec.md:1498-1510`은 §19.1을 authority로 두면서 keyword fallback mutation을 여전히 허용하고, `implementation_summary.md:410`은 runtime 반증과 달리 property-only dynamic controls 완료를 주장한다.

## 6. Non-blocking Residuals

- FIN-F001: missing/disabled/duplicate/over-limit reference는 Provider 전 차단되지만 route가 validator `ValueError`를 stable 422로 변환하지 않아 packaged request가 500을 반환한다.
- FIN-F019: HTTP와 WebSocket close reason 정규화는 개선됐지만 `ChatService.on_error(str(e))`가 normal WebSocket error event로 raw exception text를 전달한다.

## 7. Cross-pass Conflicts

- 303 tests와 targeted 9 tests는 green이지만 static substring assertions가 session modal remove lifecycle과 남은 ARIA/dataset sink를 포착하지 못한다. 실제 packaged Chrome 결과가 우선한다.
- coder evidence/implementation summary는 property-only controls와 stable WS errors를 완료로 기록하지만 source/runtime이 반증한다. coder evidence는 provenance이며 independent verdict가 아니다.

## 8. Exclusions and Remaining Risks

- 실제 external Provider, actual LM Studio, Windows/macOS, multi-worker, 장기 인간 RP는 미검증이다.
- dependency deprecation warnings 291건은 현재 test failure가 아니지만 후속 dependency 정리 대상이다.
- 남은 Major는 Accepted Risk로 승인되지 않았으며 owner/expiry도 없다.

## 9. Required Actions Before PASS

1. whole-frontend dynamic attribute interpolation을 inventory하고 ARIA/title/dataset을 DOM property API로 전환한다.
2. Scene mutation에 typed operation, canonical target, source message, exact span evidence를 추가한다.
3. Persona dynamic map key/value/count에 limit±1로 검증 가능한 strict bound를 적용한다.
4. 공용 dialog controller가 hide/remove/save/navigation 모든 close와 focus restore를 소유하게 한다.
5. §19.1 stale fallback과 implementation summary의 false completion claim을 inline supersession/current status로 복구한다.
6. reference validation error를 stable 422로, stream exception을 allowlisted WebSocket error로 정규화한다.
7. failure-specific tests가 실제 DOM/focus/transport behavior를 실행하도록 보강한 뒤 다음 numbered 독립 재감사를 수행한다.

## 10. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/4/final_audit_report_4.md`를 먼저 읽고,
Turn 4에서 남은 FIN-F002, FIN-F005, FIN-F012~FIN-F014와 Minor residual FIN-F001/FIN-F019를
현재 spec.md §19.3.1 및 DD-36과 실제 코드에 대조해 수정하세요.
Turn 2~4 봉인 원본·manifest와 Verified FIN 판정은 수정하지 말고,
수정 후 nested dynamic-map limit±1, typed flag evidence, 모든 dialog close focus,
whole-frontend attribute injection, stable 422/WS error fixture와 fresh locked package/Chrome 증거를 기록하세요.
```
