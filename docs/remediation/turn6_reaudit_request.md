# Turn 6 독립 재감사 요청

## 판정 경계

- 현재 독립 판정은 `docs/multi_audit/5/final_audit_report_5.md`의 **HOLD**다.
- `docs/remediation/turn5_remediation_evidence.md`는 coder evidence이며 독립 PASS가 아니다.
- Turn 2~5 sealed 원본/manifest/sidecar와 Verified FIN 판정은 변경하지 않는다.
- 새 독립 원본과 판정은 `docs/multi_audit/6/`에 기록한다.

## 필수 재검증

1. FIN-F005의 모든 Scene operation에 valid related span, existing-but-unrelated span, wrong target/source와 max/+1 matrix
2. unrelated fact/flag 실패 전후 SceneState 전체 dump와 revision 불변
3. 501/2,000/2,001-character summary와 227/228 evidence capacity
4. flag canonical token의 positive/inverse alias와 64자 proximity, unknown token fail-closed
5. FIN-F012의 10개 SPA page별 1/2/10회 왕복 후 endpoint별 action 1회
6. Persona/Lore/World 등 async edit dialog의 visible/initial focus/focus trap/close restore
7. 빠른 navigation 중 aborted renderer가 listener/action을 남기지 않는지 확인
8. fresh locked quality/build/package와 packaged Chrome/health/migration/FK/source freshness
9. Turn 2~5 sealed manifest와 coder/independent lineage

독립 감사자는 coder 수치를 신뢰하지 않고 current tree에서 fixture와 package를 새로 생성해 판정한다.
