# Chitchat Turn 5 Independent Remediation Re-audit

## 1. Audit Metadata

- 프로젝트: `/mnt/Projects_SSD/python/chitchat`
- 기준 독립 판정: `docs/multi_audit/4/final_audit_report_4.md` — **HOLD**
- coder evidence: `docs/remediation/turn4_remediation_evidence.md` — `Addressed` claim
- 재감사 일자: 2026-08-29 (Asia/Seoul)
- 감사 성격: current dirty working tree read-only independent re-audit
- 제품 코드·테스트·설정·기존 구현 문서 변경: 없음
- 허용된 쓰기: `docs/multi_audit/5/`와 프로젝트 내부 검증용 임시 디렉터리
- 관점 최종 판정: **HOLD**

coder evidence와 `tests/test_turn4_remediation.py`의 green 상태를 독립 PASS로 사용하지 않았다. Turn 4의 open FIN-F001/F002/F005/F012/F013/F014/F019를 현재 계약, 구현, fresh locked suite, 재생성 package, actual REST/WebSocket과 packaged Chrome에 다시 대조했다.

## 2. Scope and Exclusions

### 포함 범위

- `FIN-F002`, `FIN-F005`, `FIN-F012`~`FIN-F014`
- Minor residual `FIN-F001`, `FIN-F019`
- `spec.md §19.3.2`, `DESIGN_DECISIONS.md DD-37`, secondary handoff lineage
- `tests/test_turn2_remediation.py`~`tests/test_turn4_remediation.py` 및 전체 suite
- fresh `requirements.lock` environment, PyInstaller package, health/migration/FK
- actual HTTP 422, WebSocket stable failure, packaged Chrome 320/768/1024/1440px
- Turn 2~4 sealed source/manifest/sidecar integrity

### 제외 범위

- 실제 유료 Provider, actual LM Studio server, Windows/macOS, multi-worker, 장기 인간 RP 경험
- Turn 2~4에서 Verified인 FIN 판정은 current 반증이 없는 한 보존
- secret/key material과 사용자 데이터 내용은 결과에 기록하지 않음

## 3. Integrity and Read-only Boundary

- Turn 2 verify: PASS, manifest `d9b8505a6d348eff8b4ce003025e242705fc4a96a0078e91e2587869a29294d4`
- Turn 3 verify: PASS, manifest `cd112ee164ba324e5b87a5f159a40b60b3b9e0e34dab7711b7353871d6e567c6`
- Turn 4 verify: PASS, manifest `980861142790dcbaca7848f197bf2c019df8c4deafbd029220f01531f4b590df`
- Turn 4 final report SHA-256: `1c1c3a78eb04e1431a51b4980917475fdafa411616294c592cdec9b2de496f57`
- missing source reports: 모두 `[]`
- 감사 산출물 제외 tracked diff SHA-256: `93833fde2181aada5a1100cf494044945d974f24a3c11b8ba1a859976b2505a2`
- cached diff SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- 감사 산출물·검증 임시물 제외 product surface SHA-256: `295996b91f807fdd96f717c63f9784e524c7411657297e4d26e94fc403805904`

## 4. Verification Results

### Fresh locked environment

프로젝트 내부 임시 디렉터리에 Python 3.14.4 venv를 새로 만들고 `requirements.lock` 58 packages를 설치했다.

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

- targeted Turn 4 fixture: **20 passed**
- full pytest: **323 passed**, 309 warnings, 14.60s
- ruff: PASS
- mypy: PASS, 58 source files
- compileall: PASS, 80 Python source/test files
- JavaScript syntax: PASS, 17 modules
- diff checks: PASS
- exact core versions: FastAPI 0.139.0, Pydantic 2.13.4, SQLAlchemy 2.0.51, Uvicorn 0.51.0, PyInstaller 6.22.2, Ruff 0.15.21

### Package/runtime

- PyInstaller: PASS
- package: 113,401,506 bytes, 242 files, frontend 21 files
- binary SHA-256: `b16b6a2c512999501543f7c038584ae31cf6e7a4acfb9dbfe3c450f71f065f49`
- coder evidence binary SHA와 일치: PASS
- packaged `/api/health`: HTTP 200, version 1.1.3
- Alembic: `e83b7c2d4f10`
- `world_entries.category`: present
- `PRAGMA foreign_key_check`: `[]`
- missing Persona reference packaged REST: HTTP 422, `VALIDATION_ERROR`, stable message
- service-level missing/duplicate/over-limit Persona fixture: Provider registry call 0
- actual failed LM Studio turn: WebSocket `STREAM_FAILED` / stable message only
- server log: exception type only; provider body/secret-like raw text 없음

### Chrome/CDP

재생성 package를 native Chrome DevTools Protocol로 검사했다. DOM/AX/network/console은 비신뢰 runtime evidence로만 사용했다.

| Width | Stored payload text pages | Added `autofocus/data-pwn/data-evil` | Horizontal overflow | Runtime/HTTP errors |
|---:|---:|---:|---:|---:|
| 320 | 7/7 | 0 | 0 | 0 |
| 768 | 7/7 | 0 | 0 | 0 |
| 1024 | 7/7 | 0 | 0 | 0 |
| 1440 | 7/7 | 0 | 0 | 0 |

Payload는 quote, angle, ampersand, bidi, control sentinel을 포함했다. Persona/Lore/World/Provider/Model/ChatProfile와 character ARIA text에서 원문은 text/property로 보존됐고 새 node/attribute/focus injection은 없었다.

Dialog runtime:

- Chat/Lore/Provider/Model/ChatProfile: initial focus와 Cancel opener restore PASS
- World: Escape restore PASS
- Lore: Save-success restore PASS
- Model: Shift+Tab focus trap PASS
- active dialog 중 Settings navigation: destination focus PASS
- Persona 첫 방문: `display:flex`, initial focus `pe-name` PASS
- Persona 페이지를 떠난 뒤 재방문: edit 한 번에 여러 `GET /api/personas/{id}`가 발생하고 modal이 `display:none`, focus `BODY`가 됨 — FAIL

## 5. Finding Ledger

| Finding | Turn 5 independent status | Severity | Evidence summary |
|---|---|---|---|
| FIN-F001 | **Verified** | none | missing/duplicate/over-limit reference는 Provider 전 차단되고 packaged HTTP 422 stable body를 반환한다. |
| FIN-F002 | **Verified** | none | dynamic map key 1999/2000 pass, 2001 fail; score/count/wrong type bounds와 related map bounds가 적용된다. |
| FIN-F003 | **Verified, preserved** | none | Turn 4 판정 보존. |
| FIN-F004 | **Verified, preserved** | none | Turn 4 판정 보존. |
| FIN-F005 | **Needs Fix** | Major | typed structure는 추가됐지만 unrelated existing span이 invented fact/flag의 인과 근거로 승인되고 501-char summary는 evidence target 상한 때문에 거부된다. |
| FIN-F006 | **Verified, preserved** | none | Turn 4 판정 보존. |
| FIN-F007 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F008 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F009 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F010 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F011 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F012 | **Needs Fix** | Major | controller close paths는 개선됐지만 persistent SPA container listener가 재방문마다 누적돼 Persona modal open을 중복 실행한다. |
| FIN-F013 | **Verified** | none | whole-frontend source inventory와 actual stored payload에서 dynamic attribute injection 0. |
| FIN-F014 | **Verified** | none | §19.1 nearest inline Historical/Superseded, §19.3.2/DD-37, summary coder/independent lineage가 정렬됐다. |
| FIN-F015 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F016 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F017 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F018 | **Verified, preserved** | none | prior 판정 보존. |
| FIN-F019 | **Verified** | none | client event/close와 normal log가 allowlisted stable text/type만 노출한다. |
| FIN-F020 | **Verified, preserved/reproduced** | none | fresh locked suite/package SHA를 다시 재생산했다. |

합계:

- Verified: 18
- Needs Fix: 2
- Remaining Critical: 0
- Remaining Major: 2
- Remaining Minor: 0

## 6. Detailed Blocking Findings

### [FIN-F005] Typed evidence가 exact provenance와 causal grounding을 동일시함

- Pass: Implementation / Security
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `src/chitchat/services/post_turn_analyzer.py:117-131`은 operation/target pair와 지정 message에 span이 존재하는지만 검사한다.
  - `facts_added=["왕은 죽었다"]`에 `source_span="안녕"`을 연결한 fixture가 validator를 통과했고 `SceneState.active_facts`에 해당 invented fact를 적용해 revision 2가 됐다.
  - 같은 unrelated `안녕` span으로 `flags_set={"door_locked": true}`도 승인됐다.
  - `SceneStatePatch.situation_summary`는 최대 2,000자지만 `SceneMutationEvidence.canonical_target/source_span`은 최대 500자다. 501자 summary와 정확히 같은 target/span은 schema 단계에서 거부됐다.
- Expected: span 존재뿐 아니라 operation target의 인과 근거라는 점을 검증 가능한 규칙으로 묶고, 모든 허용 patch bound를 evidence schema가 표현해야 한다.
- Actual: exact quote provenance는 생겼지만 unrelated quote laundering으로 hallucinated canon이 남고 schema bounds도 비대칭이다.
- Impact: prompt-injected/오판 analyzer가 current turn의 아무 문구나 붙여 invented world fact/flag를 영속화할 수 있다. 반대로 정상 장문 summary는 적용 불가다.
- Suggested Fix:
  - location/time/summary/event/fact/hook는 canonical target 또는 명시적 normalized evidence value가 span에 결합되도록 operation-specific validator를 둔다.
  - flag/character처럼 internal target과 자연어가 다른 경우 deterministic alias/state mapping 또는 별도 normalized claim을 검증한다.
  - target/span bounds를 각 patch field bound와 일치시킨다.
- Re-audit:
  - 모든 operation에 valid related span, existing-but-unrelated span, wrong target/source와 max bound를 실행한다.
  - unrelated span fixture에서 SceneState revision/state가 불변인지 확인한다.

### [FIN-F012] SPA 재방문이 delegated listener와 async dialog open을 누적함

- Pass: Debug / Implementation / UI
- Severity: Major
- Status: Needs Fix
- Evidence:
  - `frontend/js/pages/personas.js:16-49`는 persistent `#page-container`에 anonymous click listener를 매 render마다 추가하고 제거하지 않는다.
  - 첫 Persona 방문에서 edit modal은 `display:flex`, focus `pe-name`이었다.
  - Chat으로 이동 후 Persona 재방문에서는 한 click이 두 개 이상의 `showPersonaEditModal()`/GET을 실행했다.
  - 뒤 호출의 `activateDialog()`가 앞 controller를 `restore:false`로 close해 동일 modal을 `display:none`으로 남기고 active element는 BODY가 됐다.
- Expected: page render/teardown마다 handler 하나, user action당 dialog open/API call 하나, 모든 재방문에서 visible modal/focus lifecycle 유지.
- Actual: close controller 자체는 개선됐지만 route lifecycle이 event owner를 정리하지 않는다.
- Impact: 정상 SPA 재방문만으로 Persona 편집이 열리지 않는다. listener 누적은 반복 API/delete/action 가능성도 만든다.
- Suggested Fix:
  - page-scoped `AbortController`/named delegated handler를 사용해 재-render 전 기존 listener를 제거하거나 persistent listener를 앱 초기화 시 정확히 한 번 등록한다.
  - Persona뿐 아니라 persistent container에 listener를 붙이는 모든 page를 inventory한다.
- Re-audit:
  - 각 page를 1/2/10회 왕복한 뒤 action당 API call 1, dialog visible, initial focus와 close restore를 확인한다.
  - delete/create/edit 등 side-effect action의 중복 호출도 검증한다.

## 7. Verified Remediation Evidence

- FIN-F001: service reference validator와 route error mapping을 actual package에서 확인했다.
- FIN-F002: dynamic map key/value/count limit matrix와 related dynamic maps가 bounded다.
- FIN-F013: dynamic attributes는 DOM property/dataset/ARIA/title assignment로 전환됐고 actual malicious payload가 inert했다.
- FIN-F014: old fallback은 nearest inline `Historical/Superseded`로 회복됐으며 fixed report number를 latest authority로 승격하지 않는다.
- FIN-F019: secret-like sentinel은 WebSocket payload와 normal log에서 제거되고 stable code/message만 관찰됐다.
- FIN-F020: fresh lock, full suite, package size/hash와 runtime을 독립 재생산했다.

## 8. Cross-pass Conflicts

### [XPF-T5-001] Green targeted suite와 causal Scene security의 충돌

- Related Finding: FIN-F005
- Conflict: coder tests는 nonexistent span/wrong pair를 거부하지만 existing-yet-unrelated span을 검사하지 않는다.
- Resolution: applied SceneState fixture가 직접 보인 invented fact를 우선한다.
- Gate Impact: Major, HOLD.

### [XPF-T5-002] Single-visit dialog PASS와 SPA lifecycle의 충돌

- Related Finding: FIN-F012
- Conflict: static source test와 첫 방문 browser는 PASS지만 재방문에서 persistent listener가 async open을 중복한다.
- Resolution: supported SPA navigation sequence의 second-visit runtime을 우선한다.
- Gate Impact: Major, HOLD.

## 9. Accepted Risks and Clarifications

- Accepted Risk: 없음.
- Needs Spec Clarification: 없음. §19.3.2/DD-37의 causal evidence 및 dialog navigation lifecycle 요구는 충분히 명확하다.

## 10. Final Decision

**HOLD**

Turn 4의 7개 open finding 중 FIN-F001/F002/F013/F014/F019는 독립 검증으로 닫혔다. 그러나 FIN-F005는 unrelated quote laundering으로 invented canon을 허용하며, FIN-F012는 정상 Persona 재방문에서 dialog가 열리지 않는다. Critical은 없지만 Major 2건이므로 PASS로 승격할 수 없다.

## 11. Required Actions Before PASS

1. FIN-F005의 exact span 존재를 operation-specific causal binding으로 강화하고 evidence/patch field bounds를 정렬한다.
2. FIN-F012의 persistent container listener를 page lifecycle에서 단일 owner로 만들고 모든 page의 재방문/side-effect 중복을 검사한다.
3. unrelated existing span과 501/2000-character summary fixture, page 1/2/10회 왕복 fixture를 추가한다.
4. fresh locked full suite와 package/Chrome을 다시 실행한 뒤 다음 numbered independent re-audit을 시작한다.

## 12. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/multi_audit/5/final_audit_report_5.md`를 먼저 읽고,
Turn 5에서 남은 FIN-F005와 FIN-F012를 spec.md §19.3.2/DD-37 및 실제 runtime에 대조해 수정하세요.
Turn 2~5 봉인 원본·manifest와 Verified FIN 판정은 수정하지 말고,
unrelated-existing-span canon 불변, 모든 Scene operation/max bound,
각 SPA page 1/2/10회 왕복 시 action/API 1회와 dialog visible/focus를 회귀 fixture로 고정한 뒤
fresh locked package/Chrome 증거와 다음 numbered 독립 재감사 요청을 기록하세요.
```
