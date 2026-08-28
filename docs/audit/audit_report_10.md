# D3D 독립 재감사 보고서 — Turn 10

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 감사 대상: `docs/audit/audit_report_9.md`의 Turn 8 remediation 완료 주장
- 직접 선행 독립 판정: `docs/audit/audit_report_8.md` — **HOLD**
- 감사 일자: 2026-08-29 (Asia/Seoul)
- 코드 수정: 없음
- 최종 판정: **HOLD**

Turn 9이 주장한 legacy oversized message bounded preview와 `chat_messages` indexed hot path는 현재 코드, migration, 경계 fixture, query plan, 전체 테스트, fresh/legacy packaged runtime에서 독립적으로 재현됐다. 따라서 `FIN-F005`, `FIN-F012`, `DBG-F005`의 기능 결함은 `Verified`다.

그러나 제품 문서는 동일한 `audit_report_9.md`를 한 곳에서는 coder verification으로, 다른 곳에서는 이미 완료된 최신 독립 판정으로 취급한다. 사용자의 이번 요청이 report 9를 인계물로 지정해 별도 재감사를 개시했고, `BUILD_GUIDE.md` 자체도 별도 read-only numbered audit를 요구한다. coder 결과가 자기 자신을 독립 판정으로 승격한 문서 authority 충돌이므로 Turn 8의 Major `FIN-F019`는 닫히지 않았다. 기능 결과는 PASS지만 전체 Phase gate는 HOLD다.

## 2. 포함 범위

- `spec.md` §19.2.7~19.2.8, DD-32~DD-34, Phase 14 문서
- `audit_report_8.md`의 `FIN-F005`, `FIN-F012`, `FIN-F019`, `DBG-F005`
- `audit_report_9.md`의 remediation 주장과 실행 기준
- d72 Alembic migration, SQLAlchemy index metadata, repository/API preview 경로
- fresh DB, b41 DB, legacy oversized row, 1천/1만/10만 message 회귀 테스트
- pytest, ruff, mypy, compileall, 전체 frontend JS syntax
- PyInstaller build, packaged fresh/legacy migration, `/api/health`, FK/index 확인
- Chrome 320/768/1440px 렌더링과 native CDP runtime/network/overflow 확인
- 감사 시작 전후 tracked/cached diff 무결성

## 3. 제외 범위와 한계

- 실제 Gemini/OpenRouter/LM Studio 응답 품질, 비용, 외부 네트워크 장애
- Windows/macOS 실기와 multi-worker 운영
- 실제 장기 사용자 RP 데이터에 대한 파괴적 migration/수정
- DD-30의 기존 비-POSIX permission/fsync Accepted Risk
- dependency deprecation warning의 이번 remediation 범위 밖 정리
- 전용 Chrome DevTools MCP는 제공되지 않아 로컬 Chrome native CDP와 headless screenshot으로 대체했다.

## 4. 실행 증거

| Gate / Probe | 독립 결과 |
|---|---|
| 표적 remediation tests | PASS — 올바른 node selection으로 9 cases, 6.23초 |
| 전체 pytest | PASS — `280 passed`, 228 warnings, 9.25초 |
| ruff | PASS — `All checks passed!` |
| 정식 mypy scope | PASS — `src`, 58 source files |
| compileall + 전체 JS syntax | PASS |
| fresh migration probe | PASS — head `d72f8a4c91b3`, 필수 index 2개, FK 위반 0 |
| b41 → d72 migration regression | PASS |
| 100 MiB legacy first-row probe | PASS — 반환 262,143 UTF-8 bytes, `content_truncated=true`, 원문 104,857,599 bytes, cursor 이후 `OLDER` 연속 조회 |
| 1천/1만/10만 multi-session hot path | PASS — recent/page/count 모두 100 ms gate 통과 |
| EXPLAIN | PASS — 두 named index 사용, `SCAN chat_messages` 및 temp B-tree 없음 |
| PyInstaller | PASS — 6.22.2, 108.1 MB, frontend 19 files |
| packaged legacy upgrade | PASS — HTTP 200, d72, 필수 index 2개, FK 위반 0 |
| packaged pristine fresh migration | PASS — 초기 revision부터 d72, session 0행, HTTP 200, 필수 index 2개, FK 위반 0 |
| Chrome 320/768/1440 | PASS — screenshot 육안 확인, document/body horizontal overflow 0 |
| Chrome native CDP | PASS — HTTP 4xx/5xx 0, runtime exception/log error 0, `readyState=complete` |
| scoped diff check | PASS |
| tracked diff hash | 시작/종료 동일 — `846fc78196a074253d688e0678a7f8d0f636b98218092c42e621a983fb8e5da2` |
| cached diff hash | 시작/종료 동일 — empty diff SHA-256 |

### 4.1 감사 중 실패한 명령

- 첫 표적 pytest 명령은 제거된 과거 test node 이름을 지정해 collection exit 4로 실패했다. 현재 node 이름으로 교정한 9-case selection과 전체 280-case suite가 통과했으므로 제품 실패로 분류하지 않았다.
- 탐색적으로 실행한 `mypy src tests`는 정식 범위 밖인 tests의 fixture annotation까지 포함해 8개 파일 60건으로 실패했다. 프로젝트 문서가 정한 gate인 `mypy --no-incremental src/chitchat`/동등한 `mypy src`는 58 source files에서 통과했다. 테스트 전체의 strict typing은 현재 계약이 아니므로 새 finding으로 승격하지 않았다.
- PyInstaller가 보고한 optional DB driver hidden import(`pysqlite2`, `MySQLdb`) 경고는 SQLite packaged startup과 migration 성공으로 기각했다.

## 5. Pass 1 — Implementation Compliance

## [FIN-F005] total hard caps — Re-audit #3

- Pass: Implementation / Debug
- Pattern: bounded context and payload
- Severity: Major
- Status: **Verified**
- Evidence:
  - `spec.md:1899-1905`가 legacy 원문 불변, message당 256 KiB BLOB prefix, page 2 MiB, diagnostic/cursor를 계약한다.
  - `src/chitchat/db/repositories.py:509-569`는 `CAST(content AS BLOB)`의 prefix와 byte length만 projection한다.
  - `src/chitchat/api/routes/chat.py:159-189`는 page 총 content budget과 cursor를 적용한다.
  - `tests/test_multi_audit_remediation.py:787-874`는 3 MiB 9행, 2 MiB-1/정확히 2 MiB/2 MiB+1/100 MiB, first/middle position, diagnostic와 cursor continuity를 검증한다.
  - 독립 100 MiB probe에서도 첫 반환은 256 KiB UTF-8 상한 아래였고 다음 page의 older row가 보존됐다.
- Expected: legacy oversized row도 query materialization과 API page 크기를 무제한으로 만들지 않아야 한다.
- Actual: DB prefix와 API aggregate budget이 각각 독립적으로 강제된다.
- Remaining Risk: 이 버전은 oversized 원문 detail/download API를 제공하지 않는다. DD-34의 의도된 범위다.
- Re-audit Result: 원 finding 해소.

## [FIN-F012] bounded execution cost — Re-audit #3

- Pass: Implementation / Debug
- Pattern: indexed hot path
- Severity: Major
- Status: **Verified**
- Evidence:
  - `alembic/versions/d72f8a4c91b3_add_chat_message_hot_path_indexes.py:19-31`가 두 composite index를 생성한다.
  - `src/chitchat/db/models.py:275-278`의 metadata가 migration과 일치한다.
  - `src/chitchat/db/repositories.py:472-577`의 recent/page/count query가 해당 선두 column과 order/filter를 사용한다.
  - `tests/test_multi_audit_remediation.py:693-770`은 동일 규모 distractor session을 포함한 1천/1만/10만 fixture, 실제 production query, 100 ms, named index/no scan/no temp sort를 검증한다.
  - fresh 및 b41 upgrade 후 두 index가 모두 존재한다.
- Expected: session turn 수와 전체 DB 크기가 증가해도 hot path가 full table scan/temp sort에 의존하지 않아야 한다.
- Actual: recent/page는 `ix_chat_messages_session_created_id`, role count는 covering `ix_chat_messages_session_role`을 사용한다.
- Remaining Risk: role count는 matching range cardinality에 비례한다. 현재 100,000-message gate는 통과하며 더 큰 scale 또는 multi-worker 도입 시 transactional counter 재검토가 필요하다.
- Re-audit Result: 원 finding 해소.

## [FIN-F019] documentation/test/build authority — Re-audit #3

- Pass: Implementation
- Pattern: `IMP-003`, `IMP-004`
- Severity: **Major**
- Status: **Needs Documentation Recovery**
- Summary: 기능 증거는 복구됐지만 coder verification과 독립 verdict의 provenance가 제품 문서에서 다시 충돌한다.
- Evidence:
  - `BUILD_GUIDE.md:431-437`은 280-test 결과를 명시적으로 coder verification이라 하고 독립 판정은 별도 read-only numbered audit에서 수행한다고 규정한다.
  - `implementation_summary.md:395-397`은 같은 `audit_report_9.md`를 “최신 독립 판정”으로 선언한다.
  - `audit_roadmap.md:822-836`도 report 9를 최신 독립 판정으로 선언하고 PASS를 표시한다.
  - `spec.md:1492`, `spec.md:1834-1838`, DD-34(`DESIGN_DECISIONS.md:1021-1025`)는 Turn 9 재감사/Verified 완료로 표현한다.
  - 이번 사용자 요청은 report 9를 보고 별도 재감사를 개시하라고 명시했다. 따라서 report 9는 이번 독립 판정의 입력 evidence이지 이번 판정 자체가 아니다.
- Expected: coder remediation claim은 독립 verdict와 구분되고, 최신 상태 문서는 아직 생성되지 않은 독립 PASS를 선포하지 않아야 한다.
- Actual: report 9가 자기 remediation 결과를 독립 판정으로 승격했다. 문서 내부에서도 BUILD_GUIDE와 summary/roadmap의 authority 설명이 상충한다.
- Impact: 이후 감사자가 coder green gate를 독립 승인으로 오인해 실제 재감사를 생략할 수 있고, historical HOLD/PASS lineage가 다시 뒤섞인다.
- Suggested Fix:
  1. report 9를 `coder remediation/verification evidence`로 명시한다.
  2. `latest independent report`를 특정 고정 번호로 자기선언하지 말고 `docs/audit/`의 newest numbered independent report가 지배한다는 규칙 또는 기준 시점이 있는 snapshot 표현을 사용한다.
  3. 현재 상태는 “기능 remediation은 Turn 10에서 Verified, 문서 authority 복구 전 전체 HOLD”로 동기화한다.
  4. `spec.md`, `implementation_summary.md`, `audit_roadmap.md`, DD-34, BUILD_GUIDE의 용어를 같은 provenance로 맞춘다.
- Re-audit Method: 제품 문서 전체에서 report 9의 coder/independent 분류와 “최신 독립” 표현을 검색하고, newest numbered report 및 ledger와 모순이 없는지 확인한다.
- Owner: Architect / Documentation / Coder

## 6. Pass 2 — Debug / Engineering Quality

## [DBG-F005] long-session pagination — Re-audit #2

- Pass: Debug
- Severity: Major
- Status: **Verified**
- Evidence: FIN-F005/F012, cursor page regression, DOM 500 상한과 snapshot on-demand regression, 전체 280-case suite.
- Actual: API cardinality, payload bytes, DB projection, query plan, latency, cursor continuity가 서로 다른 gate로 검증된다.
- Re-audit Result: 원 finding 해소.

### 6.1 품질 게이트 해석

- 280 tests, ruff, 정식 mypy, compileall, JS syntax, PyInstaller, fresh/legacy packaged runtime이 같은 기능 결론을 지지한다.
- 228 warnings는 Starlette/httpx와 Python asyncio policy 등 dependency deprecation 계열이며 이번 Turn 8 remediation 회귀는 아니다.
- 비정식 `mypy src tests`의 test annotation debt는 정식 gate 밖이지만 향후 tests까지 strict typing 범위를 확장할 때 별도 작업으로 추적할 수 있다.

## 7. Pass 3 — Security

- d72 migration은 index 추가만 수행하며 secret/auth/network 경계를 바꾸지 않는다.
- oversized legacy row는 원문 전체를 API에 반환하지 않고 diagnostic만 노출한다.
- packaged runtime은 loopback `127.0.0.1:8000`에서 기동했다.
- Chrome CDP에서 페이지 로드 중 HTTP 오류와 runtime exception은 없었다.
- Turn 8에서 Verified였던 WebSocket capability/rate/origin, Provider URL, bounded codecs, DOM escaping, secret compensation 관련 전체 회귀 테스트가 통과했다.
- 새 Critical/Major security finding은 확인되지 않았다.

## 8. Cross-Pass Conflicts

## [XPF-F003] coder green gate와 독립 verdict 자기승격 충돌

- Related Finding: FIN-F019
- Conflict: `BUILD_GUIDE.md`는 report 9를 coder baseline으로 분류하지만 summary/roadmap은 동일 보고서를 최신 독립 PASS로 분류한다.
- Resolution: 실행 증거는 기능 finding의 `Verified` 근거로 채택하되, 독립 verdict provenance는 본 Turn 10에서 별도로 판정한다.
- Gate Impact: FIN-F019 Major가 남아 전체 PASS 차단.

## 9. 재감사 Ledger

| Finding | Turn 10 상태 |
|---|---|
| FIN-F005 | Verified |
| FIN-F012 | Verified |
| DBG-F005 | Verified |
| FIN-F019 | Needs Documentation Recovery |
| XPF-F001 — green cardinality vs full scan | Resolved by FIN-F012 |
| XPF-F002 — new write cap vs legacy read | Resolved by FIN-F005 |
| XPF-F003 — coder vs independent provenance | Open |
| Turn 8에서 유지된 나머지 FIN/IMP/DBG/SEC | 전체 suite 기준 Verified 유지 |

## 10. Required Fixes Before PASS

1. `audit_report_9.md`를 coder remediation evidence로 분류하고 독립 verdict라고 부르는 제품 문구를 제거한다.
2. `spec.md`, `implementation_summary.md`, `audit_roadmap.md`, DD-34, BUILD_GUIDE에서 audit provenance와 현재 HOLD를 동기화한다.
3. 고정 report 번호를 영구적인 “latest”로 선언하지 않는 문서 규칙을 사용한다.
4. 코드 변경 없이 문서 수정만 수행한 뒤 다음 numbered read-only re-audit에서 FIN-F019/XPF-F003을 재검증한다.

## 11. Accepted Risks

- 실제 Provider 품질/비용, multi-worker, multi-OS는 제외 범위다.
- 문자 기반 token estimate는 hard tokenizer guarantee가 아니다.
- role count는 covering index range count이므로 matching rows에 비례한다. 더 큰 scale 요구 시 counter를 재검토한다.
- DD-30과 기존 dependency deprecation은 기존 조건으로 유지한다.
- FIN-F019는 Accepted Risk로 수용하지 않았다.

## 12. Needs Spec Clarification

- 기능 계약에는 새 clarification이 필요하지 않다.
- audit provenance는 새 제품 기능 명세가 아니라 기존 문서 authority의 복구 대상이다.

## 13. 재감사 Checklist

- [x] FIN-F005 legacy 2 MiB 전후/100 MiB first·middle 경계
- [x] message 256 KiB, page 2 MiB, diagnostic, cursor continuity
- [x] FIN-F012 fresh+b41 d72 migration
- [x] 1천/1만/10만 distractor session과 production query plan/100 ms
- [x] 280 tests, ruff, 정식 mypy, compileall, 전체 JS syntax
- [x] PyInstaller와 packaged fresh/legacy health/migration/FK
- [x] Chrome 320/768/1440 및 CDP network/runtime/overflow
- [ ] report 9 coder claim과 independent verdict 용어 분리
- [ ] 제품 문서의 최신 audit lineage 동기화

## 14. Final Decision

**HOLD**

Turn 9의 기능 remediation은 독립적으로 검증됐다. 장기 세션의 legacy read cap과 query work 폭주 문제는 현재 포함 범위에서 해소됐다. 그러나 Major `FIN-F019`가 audit provenance 자기승격 형태로 남아 있으며, 이는 Turn 8이 요구한 문서 authority 복구를 완료하지 못한 것이다. 제품 코드는 수정할 필요가 없고 문서 lineage만 복구한 뒤 다음 numbered report에서 재감사하면 된다.

`docs/audit/audit_report_9.md`는 coder remediation claim/evidence로 보존하고, 본 `docs/audit/audit_report_10.md`를 최신 독립 verdict로 사용한다.

## 15. Coder Handoff

```text
`/mnt/Projects_SSD/python/chitchat/docs/audit/audit_report_10.md`의 최신 독립 감사 결과를 확인하고,
FIN-F019와 XPF-F003을 관련 프로젝트 문서와 실제 audit lineage에 대조하여 수정하세요.
report 9는 coder remediation evidence, report 10은 최신 독립 HOLD로 구분하고,
고정된 과거 report 번호를 영구적인 “최신 독립 판정”으로 자기선언하지 않도록
spec.md, implementation_summary.md, audit_roadmap.md, DESIGN_DECISIONS.md, BUILD_GUIDE.md를 동기화하세요.
제품 코드와 테스트는 변경하지 말고, 문서 검색 및 diff 검증 결과를 기록한 뒤 다음 numbered re-audit을 요청하세요.
```
