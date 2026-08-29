# Turn 4 residual coder remediation evidence

## 1. Provenance

- 독립 입력: `docs/multi_audit/4/final_audit_report_4.md` — HOLD
- 수정 범위: FIN-F002, FIN-F005, FIN-F012~FIN-F014와 Minor FIN-F001/FIN-F019
- 보존 범위: Turn 2~4 sealed sub-audit/manifest/sidecar와 Verified FIN 판정
- 판정 경계: 이 문서는 coder evidence이며 독립 PASS가 아니다. 다음 판정은 `docs/multi_audit/5/`에서 수행한다.

## 2. Finding mapping

| Finding | Failure fixture | 수정 | Coder result |
|---|---|---|---|
| FIN-F001 | missing Persona reference HTTP 500 | 전용 reference domain error를 stable 422 `VALIDATION_ERROR`로 변환 | Addressed |
| FIN-F002 | `topic_comfort` key 2,001자 accepted | dynamic map key 1~2,000자, value 0~100, count 32 공용 bound | Addressed |
| FIN-F005 | natural boolean flag set/remove 거부 | typed operation/canonical target/source message/exact span evidence | Addressed |
| FIN-F012 | remove 기반 Cancel focus loss | controller-owned hide/remove/Escape/Save/navigation cleanup과 focus restore | Addressed |
| FIN-F013 | ARIA/dataset stored attribute injection | 전체 frontend 동적 attribute 보간 제거, DOM property/dataset/title/style 할당 | Addressed |
| FIN-F014 | §19.1 fallback 및 property-only 과대 주장 | inline Historical/Superseded와 Turn 4 HOLD/current contract 동기화 | Addressed |
| FIN-F019 | raw service exception WebSocket content/log | allowlisted code/message와 exception type-only server log | Addressed |

## 3. Failure-specific tests

- `tests/test_turn4_remediation.py`: 20 tests.
- RED baseline: 15 passed, 5 failed — dynamic key +1, natural typed flag, stable 422, secret-free WS, dialog controller가 직접 재현됐다.
- GREEN: Turn 2~4 targeted 37 passed.
- full suite: 323 passed, 309 dependency warnings.
- dynamic map matrix: key 1,999/2,000 pass, 2,001 fail; score -1/101 fail 및 0/1/99/100 pass; count 31/32 pass, 33 fail.
- typed flag matrix: natural `문이 잠겼다` set과 `문이 이제 열렸다` remove pass; wrong target/span/source fail.
- frontend static inventory: 모든 `frontend/js/**/*.js`에서 HTML tag의 동적 attribute interpolation 0건.

## 4. Fresh locked environment

- temporary venv에 `uv pip sync requirements.lock`, editable project `--no-deps`로 58 exact packages를 설치했다.
- Ruff: PASS.
- mypy: PASS — 58 source files.
- pytest: PASS — 323 passed, 309 dependency warnings, 12.87초; build 내부 재실행 10.22초.
- compileall과 전체 frontend JavaScript syntax: PASS.
- PyInstaller 6.22.2: PASS — 108.1 MB, frontend 21 files.
- final binary SHA-256: `b16b6a2c512999501543f7c038584ae31cf6e7a4acfb9dbfe3c450f71f065f49`; package 113,401,506 bytes/242 files.

## 5. Package and Chrome evidence

- packaged health HTTP 200, migration `e83b7c2d4f10`, `PRAGMA foreign_key_check` 0.
- 실제 Chrome 320px에서 Chat/Persona/Lore/World/Provider/Model/ChatProfile 7개 dialog의 initial focus와 Cancel opener 복귀가 모두 PASS했다.
- Lore dialog의 Escape, Save 성공, Settings navigation teardown focus가 모두 PASS했다.
- 320/768/1024/1440px Persona/Lore/World stored payload `Mira\" autofocus data-pwn=\"yes & <tag>`는 text로 보존되고 `autofocus`/`data-pwn`/`data-evil` 추가 attribute 0건, horizontal overflow 0이었다.
- deliberate negative request 전 browser console/runtime error는 0건이었다.
- packaged reference request는 HTTP 422와 `{error:{code:"VALIDATION_ERROR",message:"선택한 참조가 유효하지 않습니다."}}`를 반환했다.
- WebSocket sentinel fixture는 `STREAM_FAILED`/`AI 스트리밍 처리에 실패했습니다.`만 관찰했고 secret-like 원문은 client payload에 없었다.

## 6. Remaining exclusions

- 실제 외부 Provider/LM Studio, Windows/macOS, multi-worker와 장기 인간 RP는 기존 제외 범위를 유지한다.
- 전체 audit PASS는 다음 numbered independent re-audit에서만 결정한다.
