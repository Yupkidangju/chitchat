# Multi-audit Turn 2 remediation 계획

## 1. 기준과 현재 판정

- 기준 보고서: `docs/multi_audit/2/final_audit_report_2.md` — HOLD
- 봉인 원본: `docs/multi_audit/2/sub_audit_*.md`와 manifest/sidecar는 읽기 전용으로 보존한다.
- 목표: FIN-F001~FIN-F020을 현재 문서·코드·결정적 회귀 테스트에 대조하고 contract-first로 복구한다.
- 독립 판정: coder verification은 PASS를 자기선언하지 않는다. 수정 완료 뒤 새 numbered audit turn을 요청한다.

## 2. 동결 계약

1. Vibe Persona v1은 `schema_version` metadata와 10개 content section을 모두 요구한다. 생성 결과는 draft이며 명시적 저장 전 DB에 쓰지 않는다.
2. source JSON은 archival 원문이면서 behavior/emotion/memory/response policy의 runtime source다. 초기 관계 수치는 session 생성 transaction에서 character별 DynamicState로 투영한다.
3. Lore/World 생성은 1~10개 bounded draft만 반환한다. 잘못된 항목 하나, 중복, 잘못된 category, chunk 실패가 있으면 전체 failed이며 부분 성공을 canon으로 승격하지 않는다.
4. Lore/World 저장은 명시적 승인 후 batch UoW로 all-or-nothing 적용한다. World category는 row/API/prompt provenance에 영속화한다.
5. Provider completion은 의미 있는 assistant text가 최소 1 byte 있어야 한다. 전체 stream wall-clock deadline, iterator close, ordered awaited WebSocket send를 강제한다.
6. `no_change`와 `failed`는 Scene/Dynamic/Memory 전체 불변이다. state mutation은 current user/assistant turn에 존재하는 근거 span을 요구하며 semantic no-op은 no_change다.
7. TurnResult/message/Scene/Dynamic row와 blob은 같은 session/character identity를 만족해야 한다. 불일치는 write와 prompt 소비 전에 fail-stop한다.
8. migration은 complete topology와 FK preflight를 통과한 마지막 revision만 stamp한다. partial/orphan DB는 DDL 전 중단하고 재실행 가능해야 한다.
9. session 삭제는 coordinator가 소유한다. active turn 중에는 closing/cancel/await 후 삭제하며 새 turn을 거부한다.
10. UI는 모든 character state, facts/hooks, post-turn status, compact inspector, UserPersona CRUD, pre/post prompt payload를 keyboard/ARIA와 DOM-safe API로 제공한다.

## 3. 우선순위와 검증

### P0 — authority와 데이터 무결성

- FIN-F001/F002/F003/F006/F007/F009/F014/F017
- strict schema/reference/capability, batch UoW, identity, migration, initial state, canonical edit
- 표적 pytest 후 전체 backend gate

### P1 — transport와 state semantics

- FIN-F004/F005/F008/F015
- deadline/empty stream/awaited sender, grounded mutation/no-op, delete race, lifecycle teardown
- local Uvicorn/WebSocket failure matrix

### P2 — player-visible RP와 security

- FIN-F010/F011/F012/F013
- all-character Inspector, UserPersona, payload inspector, responsive keyboard/ARIA, safe DOM
- 320/600/768/1023/1024/1440 browser/AX/DOM probes

### P3 — bounded edge contracts

- FIN-F016/F018/F019/F020
- output language authority, JSON capability evidence, normalized errors, reproducible dependency manifest
- lint/type/test/build/package verification

## 4. 완료 증거

- finding별 contract/source/test mapping
- pytest, ruff, mypy, compileall, 전체 JavaScript syntax
- PyInstaller 및 packaged fresh/legacy migration/health
- local REST/WebSocket/Chrome evidence
- 봉인 manifest hash/mode 재검증
- 다음 numbered read-only re-audit 요청
