# Turn 6 FIN-F012 remediation plan

## 입력과 범위

- 독립 입력: `docs/multi_audit/6/final_audit_report_6.md` — HOLD
- 수정 대상: FIN-F012 rapid-navigation residual
- 보존 대상: Turn 2~6 sealed sub-audit/manifest/sidecar와 Verified FIN 판정
- 계약: spec §19.3.4, DD-39, designs.md §19

## 구현 순서

1. 10개 page delayed primary fetch/10ms away-navigation을 RED fixture로 고정한다.
2. REST helper에 optional AbortSignal을 전달한다.
3. router generation과 10개 renderer의 await 후 stale guard를 완결한다.
4. normal 1/2/10 lifecycle과 delayed matrix를 local Chrome에서 실행한다.
5. fresh locked quality/build/package와 packaged Chrome을 재실행한다.
6. coder evidence와 Turn 7 독립 재감사 요청을 기록한다.

## 완료 기준

- delay 500ms, away-navigation 10ms
- destination nav/고유 DOM 일치 10/10
- runtime error 0
- stale listener/action/API side effect 0
- full locked suite, build, packaged health/migration/FK PASS
