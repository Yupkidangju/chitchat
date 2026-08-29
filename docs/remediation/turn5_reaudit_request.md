# Turn 5 독립 재감사 요청

## 판정 경계

- 현재 독립 판정은 `docs/multi_audit/4/final_audit_report_4.md`의 **HOLD**다.
- `docs/remediation/turn4_remediation_evidence.md`는 coder remediation evidence이며 독립 PASS가 아니다.
- Turn 2~4 sealed 원본/manifest/sidecar와 Verified FIN 판정은 변경하지 않는다.
- 새 독립 원본과 판정은 `docs/multi_audit/5/`에 기록한다.

## 필수 재검증

1. FIN-F002 dynamic map key/value/count의 limit-1/limit/limit+1과 wrong type/extra matrix
2. FIN-F005 location/fact/event/hook/character/flag add/remove/resolve의 valid span, wrong span/target/source message
3. FIN-F012 모든 dialog의 Cancel/Escape/Save/navigation focus와 trap cleanup
4. FIN-F013 quote/angle/ampersand/bidi/control stored payload의 whole-frontend node/attribute/focus 변화 0
5. FIN-F001 missing/disabled/duplicate/over-limit reference의 Provider call 0, HTTP 422 stable body
6. FIN-F019 secret-like service/provider exception의 WebSocket payload/close reason/log redaction
7. fresh `requirements.lock` 환경의 Ruff, mypy, pytest, compileall, JS syntax, PyInstaller와 packaged health/migration/FK/Chrome
8. FIN-F014의 nearest inline supersession과 coder/independent audit lineage

독립 감사자는 coder 수치를 신뢰하지 않고 현재 tree에서 위 fixture와 package를 새로 생성해 판정한다.
