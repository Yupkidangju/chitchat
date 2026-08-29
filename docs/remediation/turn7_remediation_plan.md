# Turn 7 FIN-F012 Minor remediation plan

## 입력과 범위

- 독립 입력: `docs/multi_audit/7/final_audit_report_7.md` — HOLD
- 수정 대상: FIN-F012 mutation AbortError toast residual
- 보존 대상: Turn 2~7 sealed sub-audit/manifest/sidecar와 Verified FIN 판정
- 계약: spec §19.3.5, DD-40, designs.md §19.1

## 구현 순서

1. UserPersona create/update/delete와 Settings save/reset delayed mutation RED fixture를 추가한다.
2. mutation fetch에서 route signal을 제거하고 stale UI/error guard를 적용한다.
3. 500ms delay + 10ms away-navigation 뒤 API 재조회 durable outcome을 검증한다.
4. primary rapid-navigation 및 normal 1/2/10 lifecycle 회귀를 재실행한다.
5. fresh locked quality/build/package와 packaged Chrome을 실행한다.
6. coder evidence와 Turn 8 독립 재감사 요청을 기록한다.

## 완료 기준

- mutation별 started 1, aborted 0, completed 1
- destination nav/DOM 일치
- AbortError toast/runtime error 0
- server durable outcome과 expected payload 일치
- full locked suite/build/package PASS
