# D3D Turn 8 Remediation 재감사 보고서 — Turn 9

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 직접 선행 독립 판정: `audit_report_8.md` — **HOLD**
- remediation 대상: FIN-F005, FIN-F012, FIN-F019/DBG-F005
- 재감사 일자: 2026-08-28 (Asia/Seoul)
- 최종 판정: **PASS** (포함 범위 기준)

Turn 8의 3 MiB first-row read-cap 우회와 chat_messages full scan/temp sort를 각각 실패 테스트와 EXPLAIN으로 재현했다. 수정 후 session page query는 원문 전체를 materialize하지 않고 message당 256 KiB BLOB prefix, page 총 2 MiB를 반환하며 diagnostic/cursor를 유지한다. 새 Alembic revision은 recent/page와 role-count composite index를 추가한다.

## 2. 계약 및 구현

- 계약: `spec.md` §19.2.8, DD-34
- legacy 원문: DB에서 변경하지 않음
- read preview: message당 256 KiB, page 총 2 MiB
- diagnostic: `content_truncated`, `original_content_bytes`
- cursor: truncated row도 anchor로 사용하며 이전 message 연속성 유지
- indexes:
  - `ix_chat_messages_session_created_id(session_id, created_at, id)`
  - `ix_chat_messages_session_role(session_id, role)`
- migration: `d72f8a4c91b3_add_chat_message_hot_path_indexes.py`

## 3. 실행 증거

| Gate | 결과 |
|---|---|
| pytest | PASS — 274 passed, 192 warnings, 최종 재실행 6.27초 |
| ruff | PASS |
| mypy | PASS — 58 source files |
| compileall + 전체 frontend JS syntax | PASS |
| scoped diff check | PASS |
| PyInstaller | PASS — 6.22.2, 108.1 MB, frontend 19 files |
| packaged health | PASS — HTTP 200, version 1.1.3 |
| packaged migration | PASS — revision `d72f8a4c91b3`, required indexes 2개, FK check 0 |

## 4. FIN-F005 재감사

- Status: **Verified**
- RED evidence: 기존 구현은 3 MiB latest row 하나를 3,145,728 bytes로 반환했다.
- 수정:
  - SQLite projection이 `CAST(content AS BLOB)`의 최대 256 KiB prefix와 원문 byte length만 읽는다.
  - API는 page 총 2 MiB를 추가 적용한다.
  - UTF-8 중간 절단은 decode `errors=ignore`로 불완전 code point를 제거한다.
  - UI는 “내용 일부만 표시됨”과 원문 byte 수를 표시한다.
- regression:
  - 3 MiB legacy row 9개 + older row fixture
  - 각 preview ≤256 KiB
  - page 합계 ≤2 MiB
  - `content_truncated=true`, 원문 byte 수 일치
  - `next_before` 이후 older row 연속 조회

## 5. FIN-F012 재감사

- Status: **Verified**
- fresh DB와 b41 DB 모두 d72 upgrade 후 composite indexes가 존재한다.
- 100,000-message 측정:
  - recent 64: 3.16 ms
  - preview page 50: 3.99 ms
  - role count: 5.58 ms
- EXPLAIN:
  - recent/page: `SEARCH chat_messages USING INDEX ix_chat_messages_session_created_id`
  - count: `SEARCH chat_messages USING COVERING INDEX ix_chat_messages_session_role`
  - `SCAN chat_messages`: 없음
  - `USE TEMP B-TREE`: 없음

## 6. FIN-F019 / DBG-F005 재감사

- Status: **Verified**
- Turn 8 HOLD를 코드 변경 전에 spec/roadmap/summary/changelog에 반영했다.
- cardinality, payload bytes, DB projection, query plan, latency를 서로 다른 gate로 기록했다.
- session UI는 cursor pagination, snapshot on-demand, DOM 500개 상한과 truncated diagnostic을 유지한다.

## 7. Turn 6/7 회귀

Turn 8이 Verified로 유지한 migration identity, PromptOrder, agency, cancel durability, session causality/rate, Gemini nonblocking, Provider kind, DOM Option API, failed/stopped retry, Provider URL, codecs, deletion graph 관련 표적 테스트가 전체 suite에서 통과했다.

## 8. 제외 및 Known Risks

- 실제 Provider 품질/비용과 multi-OS 실기는 제외한다.
- multi-worker는 지원하지 않는다.
- 문자 기반 token estimate는 hard tokenizer guarantee가 아니다.
- role count는 covering index range count이므로 result cardinality는 turn 수에 비례하지만 100,000-message 기준 5.58 ms이며 full table scan을 제거했다. 더 큰 scale/멀티워커 요구 시 transactional counter를 재검토한다.
- 기존 dependency deprecation 및 DD-30 Accepted Risk는 유지한다.

## 9. Final Decision

**PASS**

Turn 8의 Major 3건은 현재 코드, fresh/legacy migration, EXPLAIN, 100,000-message measurement, legacy oversized fixture, 전체 테스트와 packaged runtime이 같은 결론을 지지한다. `audit_report_8.md`는 당시 HOLD 근거로 보존하고 이 보고서를 다음 numbered re-audit 결과로 사용한다.
