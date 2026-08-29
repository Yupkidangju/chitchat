# Chitchat Independent Re-audit — Turn 5 Final Report

## 1. Final Decision

**HOLD**

Turn 4의 open 7건 중 FIN-F001, FIN-F002, FIN-F013, FIN-F014, FIN-F019는 current source와 fresh locked/package/browser runtime에서 독립적으로 닫혔다. 그러나 FIN-F005와 FIN-F012의 **Major 2건**이 남아 있어 PASS로 승격할 수 없다. Open Critical은 0건이다.

## 2. Provenance and Integrity

- 프로젝트: `/mnt/Projects_SSD/python/chitchat`
- 감사 일자: 2026-08-29 (Asia/Seoul)
- prior independent verdict: `docs/multi_audit/4/final_audit_report_4.md` — HOLD
- coder evidence: `docs/remediation/turn4_remediation_evidence.md` — 독립 판정이 아닌 remediation claim
- independent source: `docs/multi_audit/5/sub_audit_01_remediation_reaudit.md`
- product changes by auditor: none
- Turn 2 manifest: PASS, `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 3 manifest: PASS, `cd112ee164ba324e5b87a5f159a40b60b3b9e0e34dab7711b7353871d6e567c6`
- Turn 4 manifest: PASS, `980861142790dcbaca7848f197bf2c019df8c4deafbd029220f01531f4b590df`
- Turn 4 final report SHA-256: `1c1c3a78eb04e1431a51b4980917475fdafa411616294c592cdec9b2de496f57`
- Turn 5 source report SHA-256: `be8da175fdce846db0ee67599417ab1feeea3c9134e0a957df7bf5240ed78b43`
- Turn 5 manifest SHA-256: `29404ab28157dc78292f9edb9a72a2ad5904f9edcbbf833be1f4bc756138b93a`
- Turn 5 missing source reports: `[]`

## 3. Verification Summary

### Passed

- fresh locked pytest: **323 passed**, 309 warnings, 14.60s
- targeted Turn 4 fixture: 20 passed
- ruff: PASS
- mypy: PASS, 58 source files
- compileall: PASS, 80 Python source/test files
- frontend JavaScript syntax: PASS, 17 modules
- PyInstaller 6.22.2: PASS
- package: 113,401,506 bytes, 242 files, frontend 21 files
- binary SHA-256: `b16b6a2c512999501543f7c038584ae31cf6e7a4acfb9dbfe3c450f71f065f49`, coder evidence와 동일
- packaged health: HTTP 200, version 1.1.3
- packaged migration: `e83b7c2d4f10`, World category present, FK violation 0
- reference validation: Provider call 0, packaged HTTP 422 `VALIDATION_ERROR`
- WebSocket error: `STREAM_FAILED` stable message; raw exception/secret-like text 미노출
- Chrome 320/768/1024/1440px: stored attribute injection 0, horizontal overflow 0, runtime/HTTP errors 0
- Chat/Lore/World/Provider/Model/ChatProfile dialog Cancel/Escape/Save/navigation/focus trap 기본 경로 PASS

### Directly reproduced blockers

1. `facts_added=["왕은 죽었다"]`에 current user의 unrelated exact span `"안녕"`을 evidence로 연결하면 validator가 승인하고 SceneState에 invented fact를 적용해 revision을 올린다.
2. 같은 unrelated `"안녕"`으로 boolean flag mutation도 승인된다.
3. patch는 2,000-character `situation_summary`를 허용하지만 evidence target/span은 500자로 제한되어 501-character summary도 거부된다.
4. Persona 첫 방문에서는 edit dialog가 정상 작동하지만 Chat으로 이동 후 Persona 재방문 시 persistent container listener가 누적된다. 한 click이 여러 async open/GET을 실행해 modal이 즉시 `display:none`, focus는 BODY가 된다.

## 4. FIN-F001~FIN-F020 Ledger

| Finding | Independent status | Gate |
|---|---|---|
| FIN-F001 | **Verified** — pre-Provider fail-close와 stable 422 | none |
| FIN-F002 | **Verified** — dynamic map key/value/count bounds | none |
| FIN-F003 | **Verified, preserved** | none |
| FIN-F004 | **Verified, preserved** | none |
| FIN-F005 | **Needs Fix** — unrelated span laundering과 evidence/patch bound mismatch | Major / HOLD |
| FIN-F006 | **Verified, preserved** | none |
| FIN-F007 | **Verified, preserved** | none |
| FIN-F008 | **Verified, preserved** | none |
| FIN-F009 | **Verified, preserved** | none |
| FIN-F010 | **Verified, preserved** | none |
| FIN-F011 | **Verified, preserved** | none |
| FIN-F012 | **Needs Fix** — SPA 재방문 delegated listener 누적과 dialog open race | Major / HOLD |
| FIN-F013 | **Verified** — whole-frontend/property runtime injection 0 | none |
| FIN-F014 | **Verified** — inline supersession과 audit lineage 정렬 | none |
| FIN-F015 | **Verified, preserved** | none |
| FIN-F016 | **Verified, preserved** | none |
| FIN-F017 | **Verified, preserved** | none |
| FIN-F018 | **Verified, preserved** | none |
| FIN-F019 | **Verified** — stable client/log error boundary | none |
| FIN-F020 | **Verified, reproduced** — fresh lock/package | none |

Totals:

- Verified: 18
- Needs Fix: 2
- Remaining Critical: 0
- Remaining Major: 2
- Remaining Minor: 0

## 5. Blocking Findings

### FIN-F005 — typed evidence가 causal evidence를 증명하지 않음

Operation/target pair와 source message의 exact span 존재는 검증된다. 하지만 span과 target의 관계는 character name 외에는 검사하지 않는다. 따라서 LLM은 current turn의 아무 문구나 exact quote로 붙여 invented fact/flag를 영속화할 수 있다. 또한 evidence의 500-character target/span 상한이 2,000-character summary patch 계약과 충돌한다.

필요한 수정은 operation별 causal binding이다. Text target은 target/normalized claim이 span과 결정적으로 연결되어야 하고, internal flag/character target은 명시적 alias/state mapping을 거쳐야 한다. Evidence bound도 각 patch field bound와 맞아야 한다.

### FIN-F012 — dialog controller는 개선됐지만 page event lifecycle이 닫히지 않음

개별 close controller는 Cancel/Escape/Save/navigation에서 정상 동작한다. 그러나 `renderPersonas()`가 persistent `#page-container`에 anonymous delegated listener를 매 방문 추가한다. 재방문 후 하나의 action이 여러 async modal open을 실행하고, 뒤 controller가 앞 controller를 닫아 dialog가 보이지 않는다.

Page-scoped AbortController/named cleanup 또는 app-level single delegated owner가 필요하다. 모든 page를 1/2/10회 왕복한 뒤 action/API call이 정확히 한 번인지 확인해야 한다.

## 6. Cross-pass Conflicts

- 323-test suite와 coder evidence는 green이지만 existing-yet-unrelated Scene span을 검사하지 않아 FIN-F005를 놓쳤다.
- single-visit dialog와 static source assertion은 PASS지만 supported SPA 재방문 sequence에서 FIN-F012가 재현됐다. 실제 packaged runtime 결과가 우선한다.

## 7. Exclusions and Remaining Risks

- 실제 external Provider/LM Studio, Windows/macOS, multi-worker, 장기 인간 RP는 미검증이다.
- dependency deprecation warning 309건은 현재 실패가 아니지만 후속 정리 대상이다.
- 남은 Major에 Accepted Risk 승인/owner/expiry는 없다.

## 8. Required Actions Before PASS

1. FIN-F005의 unrelated existing span을 거부하는 operation-specific causal binding과 evidence/patch bound 정렬.
2. FIN-F012의 persistent page listener single ownership/teardown과 repeated navigation side-effect dedupe.
3. unrelated span canon 불변, summary 501/2000, page 1/2/10회 왕복/API 1회 fixture 추가.
4. fresh locked package/Chrome을 재실행하고 다음 numbered independent audit에서 판정.

## 9. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/5/final_audit_report_5.md`를 먼저 읽고,
Turn 5에서 남은 FIN-F005와 FIN-F012를 spec.md §19.3.2/DD-37 및 실제 runtime에 대조해 수정하세요.
Turn 2~5 봉인 원본·manifest와 Verified FIN 판정은 수정하지 말고,
unrelated-existing-span canon 불변, 모든 Scene operation/max bound,
각 SPA page 1/2/10회 왕복 시 action/API 1회와 dialog visible/focus를 회귀 fixture로 고정한 뒤
fresh locked package/Chrome 증거와 다음 numbered 독립 재감사 요청을 기록하세요.
```
