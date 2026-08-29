# Turn 4 독립 재감사 요청

## 판정 경계

- 현재 독립 판정은 `docs/multi_audit/3/final_audit_report_3.md`의 **HOLD**이다.
- `docs/remediation/turn3_remediation_evidence.md`는 coder remediation evidence이며 독립 PASS가 아니다.
- Turn 2/3의 sub-audit 원본, manifest, sidecar와 Turn 3에서 Verified로 판정된 FIN 항목은 변경하지 않는다.
- 새 독립 판정과 원본 증거는 다음 numbered 디렉터리인 `docs/multi_audit/4/`에 기록한다.

## 독립 재검증 범위

Turn 3에서 재현된 `FIN-F001`~`FIN-F006`, `FIN-F010`, `FIN-F012`~`FIN-F014`를 현재 계약과 구현에 다시 대조한다. 연결된 `FIN-F016`, `FIN-F019`, `FIN-F020`도 함께 재검증하되, coder 문서의 `Addressed` 표기를 판정 근거로 승격하지 않는다.

각 finding은 최소한 다음을 독립적으로 재실행한다.

1. `tests/test_turn3_remediation.py`의 finding별 failure fixture와 관련 기존 회귀 테스트
2. 누락·비활성·초과 reference, nested Persona 오염, cache 중간 실패, stream cleanup/sender 실패, destructive grounding, cross-session compensation
3. 320px WebSocket 복구/Settings 접근, dialog focus lifecycle, quote attribute-breakout 브라우저 probe
4. 새 임시 환경에서 `requirements.lock`만으로 설치한 Ruff, mypy, pytest, compileall, 전체 JavaScript syntax와 PyInstaller build
5. 재생성 패키지의 `/api/health`, Alembic head, `PRAGMA foreign_key_check`, source/package freshness
6. Turn 2/3 sealed manifest hash와 권한, 과거 판정과 coder/independent lineage 구분

## Coder handoff baseline

- targeted fixture: 9 passed
- fresh locked full suite: 303 passed
- Ruff: PASS
- mypy: PASS — 58 source files
- compileall 및 JavaScript syntax: PASS
- PyInstaller: PASS — 108.1 MB, frontend 21 files
- packaged smoke: HTTP 200, migration `e83b7c2d4f10`, FK 오류 0
- binary SHA-256: `a879a9000ab04a5aad911fddb08d26f60bcfd764f5b78a98e54d128735b42500`

위 수치는 독립 감사자가 동일한 fresh locked 절차로 재생산해야 하며, 재생산 전에는 독립 PASS로 간주하지 않는다.
