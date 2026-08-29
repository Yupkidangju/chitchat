# Turn 3 residual coder remediation evidence

## 1. Provenance

- 독립 입력: `docs/multi_audit/3/final_audit_report_3.md` — HOLD
- 수정 범위: FIN-F001~F006, FIN-F010, FIN-F012~F014와 연결된 Minor F016/F019/F020 residual
- 보존 범위: Turn 3 Verified FIN 및 Turn 2/3 sealed sub-audit/manifest
- 판정 경계: 본 문서는 coder evidence이며 독립 PASS가 아니다. 다음 판정은 `docs/multi_audit/4/`에서 수행한다.

## 2. Residual mapping

| Finding | Turn 3 failure fixture | 수정 | Coder result |
|---|---|---|---|
| FIN-F001 | missing Persona, disabled Lore | active/missing fail-closed와 5-item/64 KiB context | Addressed |
| FIN-F002 | nested behavior list wrong type | section별 known keys/type/list/score/byte bounds | Addressed |
| FIN-F003 | second cache write partial | validated rows의 single-transaction cache replace | Addressed |
| FIN-F004 | hanging aclose, failed sender, protocol frame | cleanup-in-deadline, producer/sender FIRST_COMPLETED, stable error, Uvicorn 32 KiB | Addressed |
| FIN-F005 | ungrounded remove, natural name entrance | add/remove/resolve/leave 대칭 evidence와 canonical name mapping | Addressed |
| FIN-F006 | cross-session failed compensation | success/failure 공용 attribution validator | Addressed |
| FIN-F010 | WS close recovery, compact Settings | visible reconnect/reset과 compact footer navigation | Addressed |
| FIN-F012 | setup/edit dialog lifecycle | 공용 role/aria/Escape/focus trap/restore lifecycle | Addressed |
| FIN-F013 | quote attribute breakout | dynamic input/select/checkbox를 DOM property로 설정 | Addressed |
| FIN-F014 | stale secondary claims | historical/superseded labels와 §19.3.1/DD-36 동기화 | Addressed |
| FIN-F016 | omitted language forced ko | optional request language, omitted global fallback | Addressed |
| FIN-F019 | char-bound/raw WS error | API+service UTF-8 bounds와 stable WS reason/error | Addressed |
| FIN-F020 | lock/current environment mismatch | verified current versions로 hash lock 재생성 후 fresh venv full gate | Addressed |

## 3. Failure-specific tests

- `tests/test_turn3_remediation.py`: 9 passed.
- RED baseline: nested schema, reference, cache, cleanup, sender, grounding, compensation, compact/DOM, language/bounds 9건 모두 실패 재현.
- GREEN: 위 9건 전체 통과, full suite `303 passed`.

## 4. Fresh locked-environment gate

- 설치: temporary venv + `uv pip sync requirements.lock` + editable project `--no-deps`.
- exact core versions: FastAPI 0.139.0, Pydantic 2.13.4, SQLAlchemy 2.0.51, Uvicorn 0.51.0, PyInstaller 6.22.2, Ruff 0.15.21.
- ruff: PASS.
- mypy: PASS — 58 source files.
- pytest: PASS — 303 passed, 291 dependency warnings, 12.96초; build 내부 재실행 10.30초.
- compileall + 17 frontend JavaScript modules: PASS.
- PyInstaller: PASS — 108.1 MB, frontend 21 files.
- fresh temporary venv는 gate 종료 후 삭제했다.

## 5. Package/browser evidence

- packaged health HTTP 200, DB `e83b7c2d4f10`, FK 0.
- locked build binary SHA-256: `a879a9000ab04a5aad911fddb08d26f60bcfd764f5b78a98e54d128735b42500`.
- Chrome 320px: Settings AX 접근, Persona edit dialog role/aria, horizontal overflow 0.
- malicious value `Mira\" autofocus data-evil=\"yes`가 input `.value`에 정확히 보존되고 `data-evil`/`autofocus` 추가 attribute는 0개였다.

## 6. Procedure corrections

- 첫 fresh lock은 unconstrained newest transitive versions와 Ruff 0.16.5를 선택해 저장소 전체에 231개 새 lint diagnostic을 만들었다. verified environment exact versions를 constraints로 lock에 반영해 환경 drift를 제거한 뒤 fresh gate를 다시 통과했다.
- 이 correction은 failure를 숨기지 않고 FIN-F020의 재현성 요구를 직접 닫는 근거로 기록한다.

## 7. Remaining exclusions

- 실제 유료 Provider/LM Studio, Windows/macOS, multi-worker, 장기 인간 RP는 Turn 3 제외 범위를 유지한다.
- 전체 audit PASS는 다음 numbered independent re-audit에서만 결정한다.
- 구체적인 독립 재실행 범위와 coder handoff baseline은 `docs/remediation/turn4_reaudit_request.md`에 기록했다.
