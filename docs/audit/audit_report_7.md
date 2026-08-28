# D3D Turn 6 Remediation 재감사 보고서 — Turn 7

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 직접 선행 독립 판정: `audit_report_6.md` — **HOLD**
- 이전 coder claim: `audit_report_5.md`
- 재감사 일자: 2026-08-28 (Asia/Seoul)
- 감사 대상: Turn 6 Major 15건, Minor 1건, 추가 finding 3건의 현재 working tree remediation
- 최종 판정: **PASS** (포함 범위 기준)

Turn 6의 broad green gate를 그대로 재사용하지 않고 보고서의 직접 probe를 회귀 테스트와 runtime fixture로 다시 실행했다. valid PromptOrder reorder, valid/corrupt legacy blob, question/negation/intent agency, post-turn cancel, two-turn causality, 10×2 MiB analyzer history, Gemini blocking SDK, two-WebSocket aggregate rate, hostile model ID DOM, failed/stopped retry, 10,000-message pagination, Provider kind transition이 모두 수정 후 통과했다.

## 2. 계약 변경

- `spec.md` §19.2.7과 DD-33을 코드 변경 전에 갱신했다.
- player commitment는 user 원문의 완전한 선언 절 exact span만 허용한다.
- 지원 runtime은 single worker이며 session coordinator가 user save부터 post-turn까지 소유한다.
- session aggregate rate는 4 frame/s, pending turn은 active 1 + queued 1로 제한한다.
- analyzer history/prompt는 각각 UTF-8 64 KiB/256 KiB hard cap이다.
- Provider kind는 생성 후 불변이다.
- session history는 기본 50/최대 100 cursor page, page content 2 MiB, frontend DOM 500 message 상한이다.
- 문자 4개/token은 scheduling estimate이며 Provider hard guarantee가 아니다.

## 3. 실행 증거

| Gate / Probe | 결과 |
|---|---|
| `.venv/bin/pytest -q -p no:cacheprovider` | PASS — 272 passed, 183 warnings, 4.79초 |
| ruff | PASS — src/tests/build script |
| mypy | PASS — 58 source files |
| compileall + 전체 frontend JS `node --check` | PASS |
| scoped `git diff --check -- . ':!AGENTS.md'` | PASS |
| 전체 `git diff --check` | 보호 파일 `AGENTS.md` Markdown hard-break 공백만 보고 |
| PyInstaller | PASS — 6.22.2, 108.1 MB, frontend 19 files |
| packaged health | PASS — HTTP 200, v1.1.3, revision `b41f0c8e2d90`, FK check 0 |
| REST pagination | PASS — 120-message fixture에서 50/50 cursor page, snapshot on-demand |
| 10,000-message repository fixture | PASS — 첫 query 50행, has_more=true |
| WebSocket live | PASS — 1회용 capability 재사용 403, 두 connection 합산 5번째 frame 1008 |
| Chrome DevTools Protocol | PASS — hostile ID option 1개/value 원문 동일/injected node 0, AX node 70 |
| responsive Chrome | PASS — 320px screenshot 및 기존 768/1440 regression 유지 |

## 4. Turn 6 finding 재판정

| Finding | Turn 6 | Turn 7 | 해소 근거 |
|---|---|---|---|
| FIN-F001 | Needs Fix | Verified | migration이 row와 bounded-decoded blob `character_id`를 함께 canonical ID로 변환 |
| FIN-F002 | Needs Fix | Verified | `selected[block_kind]` 수정 및 reordered all-source regression |
| FIN-F004 | Needs Fix | Verified | strict order validation과 execution key가 동일; valid reorder source 보존 |
| FIN-F005 | Needs Fix | Verified | analyzer message 16 KiB/history 64 KiB/prompt 256 KiB 상한 |
| FIN-F008 | Needs Fix | Verified | exact clause provenance와 question/negation/intent/conditional negative fixtures |
| FIN-F011 | Needs Fix | Verified | CancelledError 별도 catch와 2초 bounded shield durable failure |
| FIN-F013 | Needs Fix | Verified | `start_user_turn()` lock 안에서 user 저장; active 1+queued 1 causal queue |
| FIN-F014 | Needs Fix | Verified | DDL 전 corrupt blob preflight, valid row/blob/session round-trip, corrupt no-schema-mutation test |
| FIN-F016 | Needs Fix | Verified | Gemini validate/list/get의 timeout+to_thread, cancel cleanup regression |
| FIN-F017 | Needs Fix | Verified | session-owned limiter, one-time capability, live two-connection aggregate test |
| FIN-F019 | Docs Recovery | Verified | Turn 6 HOLD를 먼저 반영한 뒤 현재 증거로 문서 재동기화 |
| FIN-F021 | Needs Fix | Verified | 공용 `populateModelSelect()`가 value/textContent/replaceChildren 사용; hostile DOM probe |
| FIN-F022 | Needs Fix | Verified | Provider kind transition 금지 및 regression |
| IMP-F003 | Needs Fix | Verified | Persona/Lore/World/Model UI가 `model_id/display_name` 공용 renderer 사용 |
| DBG-F004 | Needs Fix | Verified | draft/stopped/failed → active → streaming 복구 regression |
| DBG-F005 | Needs Fix | Verified | cursor page/snapshot on-demand/2 MiB content/DOM 500, 10,000-message fixture |

Turn 6에서 유지된 `FIN-F003/F006/F007/F009/F010/F012/F015/F018/F020` Verified 판정은 관련 회귀 전체 통과로 유지한다.

## 5. 직접 failure-mode 증거

### PromptOrder

`current_input`을 첫 위치로 옮긴 유효 order에서도 system/user persona/AI persona/dynamic/world/lore/history/current input이 모두 보존됐다.

### Legacy migration

- valid blob: DB row와 payload 모두 `ai_legacy_mira`
- corrupt blob: `source_persona_json` column 추가 전 RuntimeError, Alembic revision `a1c6a13881f4` 유지
- `PRAGMA foreign_key_check`: 0행

### Agency

- 거부: `문을 열까?`, `문을 열지 않는다`, `문을 열려고 한다`, `열쇠가 있으면 문을 연다`
- 허용: `나는 문을 연다` exact clause

### Causality / cancel

- 첫 turn lock 중 두 번째 user는 DB에 저장되지 않고 대기한다.
- active+queued를 넘는 세 번째 turn은 명시적 busy error로 거부한다.
- assistant 저장 후 analyzer cancel은 durable failed TurnResult를 기록하고 cancellation을 재전파한다.

### Browser / long session

- hostile model ID `" id="injected"><option value="evil`은 option value 하나로만 존재하고 별도 `#injected` node를 만들지 않는다.
- session initial page는 50개이며 snapshot JSON을 포함하지 않는다.
- older CTA는 한 번에 최대 50개를 가져오고 전체 message bubble은 500개로 제한한다.

## 6. 남은 범위와 Known Risks

- 실제 외부 Provider structured output 품질·비용은 제외한다.
- Windows/macOS build, ACL, lock 실기는 제외한다.
- sync Gemini SDK call은 event loop 밖으로 이동했지만 timeout 이후 worker thread의 OS-level 강제 종료는 Python `to_thread` 특성상 보장하지 않는다.
- multi-worker는 명시적으로 지원하지 않는다. 도입 시 DB/global coordinator가 필요하다.
- Starlette/httpx, pytest-asyncio, google-genai deprecation warning은 기존 재검토 조건을 유지한다.
- DD-30 Accepted Risk는 기존 owner/조건을 유지한다.

## 7. Final Decision

**PASS**

Turn 6이 PASS를 차단한 모든 finding은 현재 포함 범위에서 코드·결정적 regression·runtime/Chrome/packaged evidence가 같은 결론을 지지한다. `audit_report_6.md`는 당시 HOLD 근거로 보존하고 이 보고서를 다음 numbered re-audit 결과로 사용한다.
