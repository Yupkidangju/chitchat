# Turn 8 독립 재감사 요청

## 판정 경계

- 현재 독립 판정은 `docs/multi_audit/7/final_audit_report_7.md`의 **HOLD**다.
- `docs/remediation/turn7_remediation_evidence.md`는 coder evidence이며 독립 PASS가 아니다.
- Turn 2~7 sealed 원본/manifest/sidecar와 Verified FIN 판정은 변경하지 않는다.
- 새 독립 원본과 판정은 `docs/multi_audit/8/`에 기록한다.

## 필수 재검증

1. UserPersona create/update/delete와 Settings save/reset 각각 500ms mutation delay
2. mutation 시작 10ms 후 away-navigation
3. request `started=1`, `signalAttached=false`, `aborted=0`, `completed=1`
4. destination active nav/고유 DOM 일치와 stale UI side effect 0
5. AbortError toast/runtime error 0
6. API 재조회로 create/update/delete/save/reset durable outcome 일치
7. current route의 실제 mutation failure는 기존 error toast를 유지하는지 확인
8. primary rapid-navigation 10/10 및 normal lifecycle 1/2/10 회귀
9. fresh locked quality/build/package, health/migration/FK/frontend parity/source freshness
10. Turn 2~7 sealed manifest와 coder/independent lineage

독립 감사자는 coder 수치를 신뢰하지 않고 current tree에서 fixture와 package를 새로 생성해 판정한다.
