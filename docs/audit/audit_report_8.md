# D3D 독립 재감사 보고서 — Turn 8

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 직접 선행 독립 판정: `audit_report_6.md` — **HOLD**
- remediation 주장: `audit_report_7.md` — **PASS**
- 재감사 일자: 2026-08-28 (Asia/Seoul)
- 감사 대상: Turn 6 Major 15건/Minor 1건과 Turn 7 remediation의 현재 working tree
- 코드 수정: 없음. 본 보고서만 추가함.
- 최종 판정: **HOLD**

Turn 6의 직접 재현 항목은 현재 코드에서 모두 해소됐다. valid PromptOrder reorder, legacy blob identity, player agency negative cases, post-turn cancel durability, session coordinator/rate, analyzer input cap, Provider kind, DOM Option API, failed/stopped retry와 cursor pagination은 코드·테스트·직접 probe가 같은 결론을 지지한다.

그러나 Turn 7의 long-session PASS 근거는 반환 행 수만 제한할 뿐 DB query work와 legacy oversized payload를 닫지 않는다. 현재 `chat_messages`에는 필요한 composite index가 없어서 prompt/analyzer/page/turn-count hot path가 매 턴 전체 table scan 또는 scan+sort를 수행한다. 또한 구버전에서 이미 저장된 2 MiB 초과 메시지는 page의 첫 항목일 때 새 2 MiB content cap을 우회한다.

미해소 상태는 Major 3건(`FIN-F005`, `FIN-F012`, `FIN-F019`)이다. 모든 PASS 계열 판정을 금지한다.

## 2. 감사 범위

### 포함

- `audit_report_6.md`, `audit_report_7.md` 계보와 FIN ledger
- `spec.md` §12, §19.2.7, DD-33, Phase 14 문서 정합성
- PromptOrder/state/analyzer/migration/cancel/session coordinator/Provider/DOM 직접 경로
- message pagination, query plan, content byte cap과 long-session 비용
- 전체 pytest, ruff, mypy, compileall, 전체 frontend JS syntax
- PyInstaller, packaged health, Chrome 320/1440 headless 렌더링

### 제외

- 실제 외부 Provider 자격증명·structured output 품질·비용
- Windows/macOS build, ACL, lock 실기
- physical fresh-machine 설치
- DevTools MCP accessibility/network/console tree: 현재 도구 미제공으로 Chrome 152 headless screenshot/DOM/HTTP로 대체

검증용 `/tmp` DB, Chrome profile과 screenshot은 종료 후 삭제했다. 운영 사용자 데이터는 읽거나 수정하지 않았다.

## 3. 실행 증거

| Gate / Probe | 독립 결과 |
|---|---|
| `.venv/bin/python -m pytest -q -p no:cacheprovider` | PASS — 272 passed, 183 warnings, 4.77초 |
| `.venv/bin/ruff check --no-cache src tests` | PASS |
| `.venv/bin/mypy --no-incremental src/chitchat` | PASS — 58 source files |
| compileall + 전체 frontend JS `node --check` | PASS |
| scoped `git diff --check -- . ':!AGENTS.md'` | PASS |
| 전체 `git diff --check` | 보호 파일 `AGENTS.md` Markdown hard-break 공백만 보고 |
| PyInstaller | PASS — 6.22.2, 108.1 MB, frontend 19 files |
| packaged health | PASS — HTTP 200, v1.1.3, CSP/security headers |
| Chrome 152 headless | 320/1440 렌더링 및 정적 자산/API 200 |
| Turn 6 targeted regression | PASS — migration/reorder/agency/cancel/causality/retry/rate/DOM/model fields |
| query plan | `recent/page`: full scan + temp B-tree; `count-role`: full scan |
| legacy oversized page | 3 MiB message 1건이 page에 3,145,728 bytes로 반환됨 |

감사 시작과 보고서 작성 전 tracked diff SHA-256은 `94643b942b46bd742dab13ecf2ede0ef17c714f75d562930f7bfd6a330504a65`로 동일했다.

## 4. Pass 1 — Implementation Compliance 재감사

### Turn 6 finding 회복 상태

다음 항목은 현재 `Verified`다.

- FIN-F001/F002/F004: legacy row/blob canonical identity와 valid reorder source 보존
- FIN-F003/F006/F007/F009/F010/F015/F018/F020: Turn 6에서 유지된 Verified 항목
- FIN-F008: exact declarative clause와 question/negation/intent/conditional rejection
- FIN-F011/F013/F016/F017: cancel durability, session coordinator, total analyzer cap, session limiter/capability
- FIN-F021/F022: DOM Option API와 immutable Provider kind
- IMP-F003/DBG-F004: Lore/World model field와 failed/stopped retry

## [FIN-F019] documentation/test/build authority — Re-audit #2

- Pass: Implementation
- Pattern: `IMP-003`, `IMP-004`
- Severity: Major
- Status: Needs Documentation Recovery
- Summary: `audit_report_7.md`, DD-33과 roadmap의 PASS는 long-session hot path 및 legacy payload cap 미해소와 충돌한다.
- Evidence: FIN-F005/F012의 production query plan과 3 MiB legacy page probe.
- Expected: bounded session 완료 주장은 result cardinality뿐 아니라 query work와 upgrade 데이터까지 hard cap을 충족해야 한다.
- Actual: 10,000-message test는 50행 반환만 assert하고 query plan/scan rows를 확인하지 않는다. page test도 service cap을 거친 신규 소형 message만 사용한다.
- Impact: 장기 RP가 완료됐다고 오인되어 turn 수 증가에 따른 latency/memory 회귀가 다시 숨는다.
- Suggested Fix: 최신 제품 문서의 PASS 표기를 본 Turn 8 HOLD와 연결하고 FIN-F005/F012 해소 후 재승격한다.
- Re-audit Method: indexed query plan, scaling measurement와 legacy oversized fixture가 추가된 뒤 문서·테스트·코드를 다시 대조한다.
- Owner: Architect / Auditor

## 5. Pass 2 — Debug / Engineering Quality 재감사

## [FIN-F005] total hard caps — Re-audit #2

- Pass: Debug
- Pattern: `DBG-002`, `TEST-001`
- Area: session message page content budget / legacy compatibility
- Severity: Major
- Status: Needs Fix
- Summary: 새 message write cap은 존재하지만 upgrade DB의 기존 oversized message가 page 첫 항목이면 2 MiB content budget을 우회한다.
- Evidence:
  - `chat.py:151-160`은 `if messages and used + size > content_budget`으로 검사한다.
  - page 첫 message에서는 `messages`가 비어 있어 size와 관계없이 삽입된다.
  - 3 MiB legacy assistant row probe 결과 response message=1, content_bytes=3,145,728, has_more=false.
- Expected: 기존/신규 데이터와 관계없이 한 page content는 2 MiB를 넘지 않아야 한다.
- Actual: 가장 최신 legacy row 하나가 전체 hard cap을 초과할 수 있다.
- Impact: upgrade 사용자 세션을 열 때 API/JSON/browser memory hard boundary가 무너진다.
- Suggested Fix: 첫 row도 cap을 강제하고 oversized legacy row는 bounded preview+명시적 diagnostic 또는 별도 on-demand endpoint로 처리한다. migration scan/repair 정책도 문서화한다.
- Re-audit Method: 2 MiB-1, 2 MiB, 2 MiB+1, 100 MiB legacy row를 첫/중간 위치에 두고 response body/content/next cursor를 검증한다.
- Owner: Architect / Coder

## [FIN-F012] bounded history performance — Re-audit #2

- Pass: Debug
- Pattern: `PERF-001`, `TEST-001`, `ARCH-001`
- Area: prompt recent history, analyzer recent history, turn count, cursor page
- Severity: Major
- Status: Needs Fix
- Summary: query result는 10/50/64행으로 제한됐지만 `chat_messages`에 session/time 및 session/role index가 없어 매 턴 전체 table을 scan/sort한다.
- Evidence:
  - `PRAGMA index_list('chat_messages')`는 PK autoindex만 반환했다.
  - `get_recent_by_session`과 `get_page_by_session`의 query plan은 `SCAN chat_messages` + `USE TEMP B-TREE FOR ORDER BY`다.
  - `count_by_session_role`도 `SCAN chat_messages`다.
  - production hot path는 main prompt(`chat_service.py:335`), post-turn analyzer(`post_turn_analyzer.py:151`), turn count(`chat_service.py:409`)에서 매 턴 호출한다.
- Expected: 반환 크기뿐 아니라 query work도 session turn 수와 전체 DB 크기에 비례해 폭주하지 않아야 한다.
- Actual: 매 턴 최소 세 번 O(N) scan/sort가 발생하며 cursor pagination도 각 page마다 전체 scan 가능성이 있다.
- Impact: 사용자가 처음 요구한 “턴이 지날수록 폭주하지 않는 살아있는 RP”의 latency 조건을 충족하지 못한다.
- Suggested Fix:
  - `(session_id, created_at, id)` composite index로 recent/page order와 cursor를 지원한다.
  - `(session_id, role)` index 또는 session의 transactional assistant turn counter로 count를 제거한다.
  - migration과 `EXPLAIN QUERY PLAN`/scaling regression을 추가한다.
- Re-audit Method: 1천/1만/10만 messages와 다중 session fixture에서 query plan이 index search를 사용하고 per-turn latency/visited rows가 bounded인지 측정한다.
- Owner: Architect / Database / Coder

## [DBG-F005] long-session pagination — Re-audit #1

- Pass: Debug
- Severity: Major
- Status: Needs Fix
- Summary: API cardinality/DOM 500/snapshot on-demand는 Verified지만 DB work와 legacy content hard cap이 남아 전체 finding은 닫히지 않았다.
- Evidence: FIN-F005/F012.
- Re-audit Method: 두 finding의 boundary와 scaling tests를 동시에 통과해야 한다.

## 6. Pass 3 — Security 재감사

- FIN-F017: `Verified` — one-time capability, session aggregate limiter, bounded pending turns와 live handshake evidence가 일치한다.
- FIN-F018: `Verified` — Provider URL egress policy 유지.
- FIN-F021: `Verified` — external model option은 `value/textContent/replaceChildren`을 사용하며 hostile model ID가 추가 DOM node를 만들지 않는다.
- FIN-F022: `Verified` — Provider kind transition이 저장 전에 거부된다.

새 Critical/Major security finding은 확인되지 않았다. Chrome DevTools MCP가 없어 accessibility tree를 독립 재실행하지 못한 범위는 유지한다.

## 7. Cross-Pass Conflicts

## [XPF-F001] 272-test green gate와 long-session query cost 충돌

- Related Findings: FIN-F012, DBG-F005
- Conflict: 10,000-message test는 50행 반환을 증명하지만 SQLite는 전체 table scan과 temp sort를 수행한다.
- Resolution: bounded result count를 bounded work로 해석하지 않는다. query plan과 scaling evidence를 우선한다.
- Gate Impact: PASS 차단.

## [XPF-F002] 신규 write cap과 legacy read cap 충돌

- Related Findings: FIN-F005
- Conflict: service는 새 assistant output을 2 MiB로 제한하지만 기존 DB row에는 이 불변식이 없다.
- Resolution: upgrade compatibility는 현재 read boundary에서 별도 강제해야 한다.
- Gate Impact: PASS 차단.

## 8. 재감사 Ledger

| Finding group | Turn 8 상태 |
|---|---|
| Turn 6 FIN-F001/F002/F004/F008/F011/F013/F014/F016/F017/F021/F022 | Verified |
| Turn 6 IMP-F003/DBG-F004 | Verified |
| FIN-F005 | Needs Fix |
| FIN-F012 | Needs Fix |
| DBG-F005 | Needs Fix |
| FIN-F019 | Needs Documentation Recovery |
| 그 외 FIN-F003/F006/F007/F009/F010/F015/F018/F020 | Verified 유지 |

## 9. Required Fixes Before PASS

1. `chat_messages(session_id, created_at, id)`와 turn-count용 index/counter를 migration으로 추가한다.
2. prompt/analyzer/page/count query가 index search를 사용하는지 `EXPLAIN QUERY PLAN` regression을 추가한다.
3. 1천/1만/10만 message scaling에서 per-turn query latency가 선형 증가하지 않는지 검증한다.
4. page 첫 message에도 2 MiB hard cap을 적용하고 legacy oversized row의 preview/diagnostic/cursor 정책을 구현한다.
5. Turn 7 PASS 및 제품 문서를 최신 독립 판정과 동기화한다.

## 10. Accepted Risks

- DD-30의 비-POSIX permission/fsync Accepted Risk는 기존 owner와 조건으로 유지한다.
- sync Gemini worker thread의 OS-level 강제 종료 불가는 Turn 7 Known Risk로 유지한다.
- 실제 Provider 품질/비용, multi-worker, multi-OS 실기는 제외 범위로 유지한다.
- 이번 Major finding은 Accepted Risk로 수용하지 않았다.

## 11. Needs Spec Clarification

- legacy oversized message를 truncate preview로 표시할지, 별도 download/detail endpoint로 제공할지 UX 계약이 필요하다.
- 장기 session의 성능 완료 기준을 query plan/index 사용으로 둘지, 1만/10만 message latency 숫자로 둘지 acceptance threshold를 명시해야 한다.

## 12. 재감사 Checklist

- [ ] chat_messages composite index migration 및 fresh/legacy 검증
- [ ] recent/page/count `EXPLAIN QUERY PLAN`에서 full scan/temp B-tree 제거
- [ ] 1천/1만/10만 multi-session scaling
- [ ] oversized legacy row 2 MiB hard read cap과 cursor continuity
- [ ] 272+ tests, ruff, mypy, compileall, all JS syntax, scoped/full diff check
- [ ] PyInstaller, packaged health, REST/WS, Chrome/DevTools 가능 범위
- [ ] 최신 문서/audit ledger 동기화

## 13. Final Decision

**HOLD**

Turn 7 remediation은 Turn 6의 직접 finding을 실질적으로 해소했다. 그러나 장기 세션의 hot query가 여전히 O(N) scan/sort이고 legacy oversized message가 새 page hard cap을 우회한다. 이는 사용자의 핵심 목표인 “턴이 지날수록 컨텍스트·처리 비용이 폭주하지 않으면서 일관성을 유지하는 RP”를 아직 완전히 충족하지 못한다.

`audit_report_7.md`는 coder remediation claim으로 보존하고 본 보고서를 최신 독립 verdict로 사용한다. 위 Major 3건을 해소한 뒤 다음 numbered report로 재감사해야 한다.
