# Turn 7 독립 재감사 요청

## 판정 경계

- 현재 독립 판정은 `docs/multi_audit/6/final_audit_report_6.md`의 **HOLD**다.
- `docs/remediation/turn6_remediation_evidence.md`는 coder evidence이며 독립 PASS가 아니다.
- Turn 2~6 sealed 원본/manifest/sidecar와 Verified FIN 판정은 변경하지 않는다.
- 새 독립 원본과 판정은 `docs/multi_audit/7/`에 기록한다.

## 필수 재검증

1. Chat/UserPersona/Settings 포함 10개 page별 primary endpoint 500ms delay
2. source navigation 10ms 뒤 away-navigation
3. delayed source request `started=1`, `aborted=1`, `completed=0`
4. destination active nav와 destination 고유 DOM 일치, source DOM 부재
5. stale listener/action/API side effect와 runtime/console error 0
6. normal page lifecycle 1/2/10회 action/API 1회, dialog visible/initial focus/restore
7. API helper 네 메서드의 AbortSignal 전달 및 AbortError 비노출
8. fresh locked quality/build/package, health/migration/FK/frontend parity/source freshness
9. Turn 2~6 sealed manifest와 coder/independent lineage

독립 감사자는 coder 수치를 신뢰하지 않고 current tree에서 fixture와 package를 새로 생성해 판정한다.
