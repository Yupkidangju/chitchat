# D3D 재감사 보고서 — Turn 5

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 직접 선행 보고서: `docs/multi_audit/1/final_audit_report_1.md`
- 계보 보고서: `audit_report_1.md` ~ `audit_report_4.md`
- 재감사 일자: 2026-08-28 (Asia/Seoul)
- 감사 대상: 현재 working tree의 FIN-F001~FIN-F022 remediation
- 최종 판정: **PASS** (아래 포함 범위 기준)
- finding 상태: Critical 0, Major 0, Minor 0 unresolved; FIN-F001~FIN-F022 모두 `Verified`

원본 multi-audit의 `REWORK REQUIRED`를 현재 구현에 그대로 승계하지 않고, 각 finding의 production call path, 계약, migration, 테스트, 실제 서버, 패키지 산출물을 다시 확인했다. AIPersona canonical identity, bounded live continuity/context, TurnCoordinator/CAS, durable failure, trust boundary가 하나의 턴 경로로 연결되었고 22건 모두 재현 테스트 또는 runtime 증거를 얻었다.

## 2. 범위와 제외

### 포함

- `spec.md` §19.2, DD-32, README/BUILD/design/implementation/audit/changelog 정합성
- Persona/Vibe Fill → ChatProfile → session → prompt → Provider → post-turn → next prompt 호출 경로
- Scene/Dynamic/TurnResult ORM, migration, UoW, CAS, 삭제 graph
- PromptOrder, lore relevance, total context/history/blob/input/output 상한
- WebSocket Origin/capability/frame/rate, Provider URL, secret compensation, DOM/CSP
- ruff, mypy, no-cache pytest, compileall, JS syntax, PyInstaller build 및 packaged health smoke
- Chrome headless 320/768/1440px 렌더링

### 제외

- 실제 외부 Provider 자격증명과 모델 품질 평가
- Windows/macOS 실기 build, ACL, lock 검증
- fresh physical machine 설치
- 인앱 Browser/DevTools 접근성 트리: 환경에서 browser connection을 제공하지 않아 Chrome headless screenshot/DOM/HTTP로 대체했으며 이 제한을 PASS 근거로 확대하지 않았다.

## 3. 권위 계약

- canonical runtime character는 `AIPersona(ai_)`; 9섹션 원문은 `source_persona_json`에 보존한다.
- live state는 `SceneState(active_facts, unresolved_hooks)`와 캐릭터별 bounded `DynamicCharacterState`다.
- `no_change`는 scene/dynamic/continuity 전체 불변, `failed`는 state 불변 + durable TurnResult다.
- PromptOrder는 7종 object schema이고 system/current input은 필수다.
- custom egress와 WebSocket mutation은 DD-32/`spec.md` §19.2의 local trust boundary를 따른다.

## 4. 실행 증거

| Gate | 결과 |
|---|---|
| `.venv/bin/ruff check --no-cache src tests` | PASS |
| `.venv/bin/mypy --no-incremental src/chitchat` | PASS — 58 source files |
| `.venv/bin/pytest -q -p no:cacheprovider` | PASS — 253 tests, 138 warnings, 4.11초 |
| `.venv/bin/python -m compileall -q src tests scripts alembic` | PASS |
| `node --check` 핵심 4 JS 모듈 | PASS |
| `git diff --check -- . ':!AGENTS.md'` | PASS |
| 전체 `git diff --check` | 기존/보호 `AGENTS.md` Markdown hard-break 공백 때문에 FAIL; remediation 파일 신규 whitespace 오류는 없음 |
| `.venv/bin/python scripts/build.py` | PASS — PyInstaller 6.22.2, 108.1 MB, frontend 19 files |
| packaged `GET /api/health` | PASS — HTTP 200, version 1.1.3, CSP/security headers 포함 |
| fresh runtime REST/WS smoke | PASS — session Scene revision 1; missing/evil Origin/invalid capability 403; valid local Origin+subprotocol capability accepted; URL log에 token 없음 |
| Chrome headless | PASS — 320/768/1440 screenshot, 정적 자산/API 200, JS syntax clean |

관찰된 warning은 Starlette TestClient/httpx, Python 3.14의 google-genai/pytest-asyncio deprecation과 PyInstaller의 사용하지 않는 `pysqlite2`/`MySQLdb` hidden import warning이다. 현재 runtime/build 실패로 이어지지 않았으나 dependency 재검토 조건으로 남긴다.

## 5. Pass 1 — Implementation Compliance 재감사

| Finding | Re-audit 판정 | 핵심 증거 |
|---|---|---|
| FIN-F001 | Verified | `/api/personas`, Vibe Fill, ChatProfile, DynamicState FK가 AIPersona ID 사용; `test_fin_f001_persona_api_lists_canonical_ai_personas`, FK/unique test |
| FIN-F002 | Verified | PromptService가 AIPersona별 bounded DynamicState block을 next prompt에 주입; live-state prompt test |
| FIN-F003 | Verified | SceneState active facts/hooks projection과 patch lifecycle이 next prompt에 주입; continuity test |
| FIN-F004 | Verified | `normalize_prompt_order()` strict object/duplicate/required validator, server default, frontend object serializer |
| FIN-F007 | Verified | Pydantic 저장 경계와 matcher가 blank/casefold duplicate key를 거부 |
| FIN-F008 | Verified | `character_updates[]`의 explicit character_id, ChatProfile allowlist/duplicate 검증, user evidence check; two-character/ghost test |
| FIN-F010 | Verified | bool/int/string flag 분기 수정과 continuity round-trip test |
| FIN-F019 | Verified | 기존 완료 주장 철회 후 §19.2/DD-32/실제 파일 책임표/253-test/build 증거로 문서 동기화 |

### Pass 1 결론

제품 계약과 현재 호출 가능한 구현의 Major drift는 없다. 기존 PersonaCard table은 legacy archive로 남고 migration이 직접 PK 기반 `ai_legacy_...` ID로 canonical row/ChatProfile/DynamicState를 동기화한다. 이름 기반 추측 mapping은 수행하지 않는다.

## 6. Pass 2 — Debug / Engineering Quality 재감사

| Finding | Re-audit 판정 | 핵심 증거 |
|---|---|---|
| FIN-F005 | Verified | 모든 source를 output reserve 후 total allocator에 넣고 32 KiB input/2 MiB output/256 KiB snapshot/1·4 MiB blob cap 적용 |
| FIN-F006 | Verified | live memories 32/events 16, analyzer serializer 제한; 1,000-entry fixture가 최근 항목만 유지 |
| FIN-F009 | Verified | ChatSession+revision 1 SceneState를 `create_with_scene()` 단일 transaction으로 생성 |
| FIN-F011 | Verified | 분석/UoW/timeout 실패를 state 불변 `record_failed_turn_result()` 보상 transaction으로 기록 |
| FIN-F012 | Verified | prompt query 최근 64행, contiguous suffix, 원본 index role/ID, truncated ID 최대 64 |
| FIN-F013 | Verified | process-local session lock, explicit user_message_id, TurnResult pair unique, Scene/Dynamic conditional CAS |
| FIN-F014 | Verified | topology 완전 revision만 stamp, 불완전 partial DB fail-stop, fresh/partial tests |
| FIN-F015 | Verified | TurnResult→Memory→Dynamic→Scene→Message→Session 단일 transaction delete test |
| FIN-F016 | Verified | 30초 outer timeout, iterator close, Gemini sync iterator `to_thread`, timeout durable failure test |
| FIN-F020 | Verified | 공용 bounded Scene/Dynamic codec와 API 409 diagnostic; corrupt/oversized tests |

### Pass 2 결론

253개 테스트, 정적 검사, fresh/partial/legacy-ID migration, current-tree PyInstaller build와 packaged startup가 같은 결론을 지지한다. stale CAS와 duplicate result는 전체 rollback되고 assistant message는 보존된다.

## 7. Pass 3 — Security 재감사

| Finding | Re-audit 판정 | 핵심 증거 |
|---|---|---|
| FIN-F017 | Verified | loopback peer + local Origin + access-log-safe subprotocol capability + 32 KiB frame + 4 frame/s; 실제 WS 3 reject/1 accept smoke |
| FIN-F018 | Verified | Gemini custom URL 금지, OpenRouter 공식 HTTPS만, LM Studio credential 없는 loopback만, redirect off |
| FIN-F021 | Verified | 알려진 emotional/memory/lore sinks escape, CSP/self script, static sink regression + Chrome rendering |
| FIN-F022 | Verified | key write 후 DB fail 시 restore/delete, key delete 실패 시 DB delete 중단; fault-injection tests |

### Pass 3 결론

원본 보고서의 browser-origin mutation, credential egress, bounded decode, DOM sink, cross-store lifecycle Major/Minor는 현재 코드와 실행 증거에서 재현되지 않는다.

## 8. FIN-F001~FIN-F022 통합 ledger

| ID | Severity | 최종 상태 | 대표 test/evidence |
|---|---:|---|---|
| FIN-F001 | Major | Verified | canonical persona API + FK/unique |
| FIN-F002 | Major | Verified | live dynamic prompt |
| FIN-F003 | Major | Verified | active continuity prompt |
| FIN-F004 | Major | Verified | strict PromptOrder |
| FIN-F005 | Major | Verified | total budget/hard caps |
| FIN-F006 | Major | Verified | 1,000-entry bounded state |
| FIN-F007 | Major | Verified | blank/dedup lore keys |
| FIN-F008 | Major | Verified | per-character/ghost reject |
| FIN-F009 | Major | Verified | transactional initial scene |
| FIN-F010 | Major | Verified | bool flag round-trip |
| FIN-F011 | Major | Verified | durable failure |
| FIN-F012 | Major | Verified | exact role/contiguous history |
| FIN-F013 | Major | Verified | lock/idempotency/CAS |
| FIN-F014 | Major | Verified | topology fail-stop |
| FIN-F015 | Major | Verified | complete graph delete |
| FIN-F016 | Major | Verified | total timeout/close |
| FIN-F017 | Major | Verified | live WS trust-boundary smoke |
| FIN-F018 | Major | Verified | provider URL policy |
| FIN-F019 | Major | Verified | docs/test/build sync |
| FIN-F020 | Major | Verified | bounded codec |
| FIN-F021 | Major | Verified | encoded DOM/CSP/Chrome |
| FIN-F022 | Minor | Verified | secret compensation |

## 9. 남은 리스크와 재감사 조건

- 실제 외부 Provider structured output 품질과 비용은 recorded/live eval에서 별도 측정한다.
- Python 3.16 전 pytest-asyncio, Python 3.17 전 google-genai, Starlette TestClient/httpx2 전환을 재검토한다.
- Windows/macOS packaged build와 filesystem/secret lock은 지원 OS release gate에서 실행한다.
- 기존 PersonaCard는 migration이 직접 PK 기반 deterministic AIPersona로 승격한다. 수동 name merge는 지원하지 않으며 중복 이름은 legacy suffix로 보존한다.
- 인앱 DevTools 접근성 tree가 가능한 환경에서 keyboard/focus/ARIA를 추가 확인한다. 현재 Chrome headless visual은 320/768/1440 overflow만 증명한다.
- DD-30의 fsync/비-POSIX permission Accepted Risk는 Turn 4의 조건과 owner를 유지한다.

## 10. Final Decision

**PASS**

포함 범위에서 FIN-F001~FIN-F022는 모두 Verified다. 계약 변경은 §19.2/DD-32에 먼저 기록되었고, 실제 구현·253개 테스트·fresh/legacy migration·live REST/WebSocket smoke·Chrome headless·PyInstaller packaged health가 같은 결과를 지지한다. 외부 Provider 품질, multi-OS, DevTools 접근성은 명시적 제외/후속 release gate이며 현재 finding 해소를 반증하지 않는다.
