# Turn 5 residual coder remediation evidence

## 1. Provenance

- 독립 입력: `docs/multi_audit/5/final_audit_report_5.md` — HOLD
- 수정 범위: FIN-F005, FIN-F012
- 보존 범위: Turn 2~5 sealed sub-audit/manifest/sidecar와 Verified FIN 판정
- 판정 경계: 이 문서는 coder evidence이며 독립 PASS가 아니다. 다음 판정은 `docs/multi_audit/6/`에서 수행한다.

## 2. Finding mapping

| Finding | Turn 5 failure | 수정 | Coder result |
|---|---|---|---|
| FIN-F005 | unrelated exact span으로 invented fact/flag 승인, 501자 summary evidence 거부 | text target 직접 결합, canonical character name, 코드 소유 flag alias/state proximity, 2,000자/227-operation capacity | Addressed |
| FIN-F012 | Persona 재방문 시 persistent listener 누적, 중복 GET과 hidden dialog/BODY focus | router-owned AbortController, signal-bound delegation, aborted async renderer 종료 | Addressed |

## 3. Failure-specific fixtures

- `tests/test_turn5_remediation.py`: 38 tests.
- RED baseline: 11 passed, 27 failed — causal claim schema, summary/evidence max, 227 evidence capacity와 AbortController 부재를 재현했다.
- GREEN: Turn 2~5 targeted 75 passed; full suite 361 passed.
- unrelated-existing-span: `안녕`이 message에 실제 존재해도 `왕은 죽었다` fact와 `door_locked` flag의 evidence로 거부되며 원 SceneState dump/revision은 불변이다.
- 모든 operation: location/time/summary, character enter/leave, event/fact/hook add/remove/resolve, flag set/remove의 valid target/span을 실행했다.
- max matrix: location 200, time 100, summary 2,000, list item 500, list count 16/32, flag map 64, evidence 227은 pass; 각 +1은 fail이다.
- reusable browser fixture: `scripts/verify_spa_lifecycle.mjs`.

## 4. Fresh locked environment

- `uv pip sync requirements.lock` + editable project `--no-deps`, exact 58 packages.
- Ruff: PASS.
- mypy: PASS — 58 source files.
- pytest: PASS — 361 passed, 309 dependency warnings, 12.84초; build 내부 재실행 10.13초.
- compileall과 frontend JavaScript syntax, lifecycle fixture syntax: PASS.
- PyInstaller 6.22.2: PASS — 108.2 MB, frontend 21 files.
- package: 113,405,118 bytes/242 files.
- binary SHA-256: `66e422958a5ab3ff5b92c2fe506d41bbeb4d533d97889af365d75942cde2ad62`.

## 5. Packaged Chrome/runtime

- packaged health HTTP 200, migration `e83b7c2d4f10`, `PRAGMA foreign_key_check` 0.
- 10개 page(Chat, Provider, Model, Persona, UserPersona, Lore, World, ChatProfile, PromptOrder, Settings)를 각각 1/2/10회 왕복했다.
- 각 action에서 관련 endpoint별 호출은 정확히 1회였다. Chat/ChatProfile처럼 여러 독립 endpoint가 필요한 action은 각 endpoint가 각각 1회였다.
- dialog page는 `display:flex`, declared initial focus와 close opener restore를 유지했다. inline form/action page도 expected focus를 유지했다.
- 1/2/10회 모든 matrix에서 runtime/console error 0, PASS.
- package보다 새로운 `src/`/`frontend/` 파일 0건.

## 6. Remaining exclusions

- 실제 external Provider/LM Studio, Windows/macOS, multi-worker와 장기 인간 RP는 기존 제외 범위를 유지한다.
- 전체 audit PASS는 다음 numbered independent re-audit에서만 결정한다.
