# Multi-audit Turn 2 coder remediation evidence

## 1. Provenance

- 입력 판정: `docs/multi_audit/2/final_audit_report_2.md` — HOLD
- 역할: 이 문서는 coder verification이며 독립 PASS 판정이 아니다.
- 봉인 보존: Turn 2 sub-audit 7개와 manifest/sidecar의 content, hash, mode를 수정하지 않았다.
- 다음 판정: `docs/multi_audit/3/`의 새 numbered independent audit turn을 요청한다.

## 2. Finding mapping

| Finding | 계약/결정 | 주요 구현 | 결정적 증거 | Coder status |
|---|---|---|---|---|
| FIN-F001 | spec §19.3, DD-35 | ProfileService capability/reference fail-closed, cache-derived context | ghost/stale/unsupported path + first-run suite | Addressed |
| FIN-F002 | strict Persona v1 | full section parser, source policy prompt, initial relationship projection | sparse rejection, POLICY_SENTINEL, trust 91 | Addressed |
| FIN-F003 | draft + batch UoW | bounded strict Lore/World, category, deterministic request id | 0/11/invalid/duplicate/category/idempotency/rollback | Addressed |
| FIN-F004 | closed completion | total deadline, empty invariant, iterator close, bounded awaited WS sender, idle/connection limits | empty stream no assistant, delayed sender ordered | Addressed |
| FIN-F005 | grounded semantic mutation | exact evidence validation, semantic no-op suppression | invented fact rejection, zero update no_change | Addressed |
| FIN-F006 | identity fail-stop | message/session checks, expected blob identity, Scene/Dynamic checks | cross-character blob and UoW regressions | Addressed |
| FIN-F007 | restartable migration | topology/FK preflight, file backup/restore, postflight FK | injected partial DDL exact-byte restore | Addressed |
| FIN-F008 | coordinator-owned delete | closing set, per-session task cancel/await, lock-owned delete | coordinator and graph regression suite | Addressed |
| FIN-F009 | immutable failure | per-character initial rows, no keyword mutation, failed/no_change unchanged | first prompt state + timeout/cancel suite | Addressed |
| FIN-F010 | visible continuity | all-character API/name map, facts/hooks/status, compact drawer | static regression + 768/1024 AX/CDP | Addressed |
| FIN-F011 | player trust workflow | UserPersona CRUD/inline setup, Vibe draft approval, pre/post payload inspector | route/source/browser evidence | Addressed |
| FIN-F012 | accessible workflow | semantic nav/session buttons, ARIA tabs/panels, arrows/Escape/focus restore | AX navigation/compact control/wide tabs | Addressed |
| FIN-F013 | DOM safety | realism/error/provider attribute encoding, generic production error | sink inventory regression + inert DOM construction | Addressed |
| FIN-F014 | authority recovery | spec §19.3, DD-35, designs/summary/build synchronization | stale keyword/immediate-save current claim search | Addressed |
| FIN-F015 | lifecycle ownership | WS generation invalidation/teardown, null guards, history lock/dedupe | source regression and browser no runtime error | Addressed |
| FIN-F016 | language authority | request language → service prompt, global fallback only when omitted | typed request/service path | Addressed |
| FIN-F017 | canonical edit | strict PersonaSaveRequest, body name rewrites source identity, exact clears | shared create/update projection | Addressed |
| FIN-F018 | raw JSON capability | Gemini/OpenRouter explicit signal only | mapper positive/unknown false fixtures | Addressed |
| FIN-F019 | stable errors | shared API error envelope, redacted 500, typed bounds | API/client compatibility suite | Addressed |
| FIN-F020 | reproducible build | hash-locked requirements.lock, no implicit build install | uv compile/sync dry-run, build preflight | Addressed |

## 3. Automated gates

| Gate | Result |
|---|---|
| pytest | PASS — 294 passed, 264 dependency warnings, 9.89초; build rerun 9.98초 |
| ruff | PASS |
| mypy | PASS — 58 source files |
| compileall | PASS |
| frontend JavaScript syntax | PASS — 16 modules |
| scoped diff check | PASS; sealed Turn 2 artifacts excluded from formatting mutation |
| lock generation | PASS — 58 packages, exact versions and hashes, PyInstaller 포함 |
| PyInstaller | PASS — 6.22.2, 108.1 MB, frontend 20 files |
| packaged health | PASS — HTTP 200 |
| packaged DB | PASS — `e83b7c2d4f10`, world category column, FK 0 |
| binary freshness | PASS — source/frontend/scripts/alembic newer file 0 |

## 4. Browser evidence

- Chrome headless screenshots: 320/768/1024/1440 × 900 생성 성공.
- compact 768: semantic navigation button 10개, `정보 패널` control AX 노출, horizontal overflow 0.
- wide 1024: `상태/장면/Inspector` tab 3개 AX 노출, horizontal overflow 0, resource 404 0.
- DOM text는 untrusted observation으로만 사용했고 credential/storage를 읽지 않았다.

## 5. Known limits retained

- 실제 Gemini/OpenRouter 유료 호출, 실제 LM Studio, Windows/macOS, multi-worker와 장기 인간 RP 품질은 실행하지 않았다.
- dependency deprecation warnings는 기존 accepted scope이며 기능 실패로 승격하지 않았다.
- 전체 PASS는 coder가 선언하지 않는다. 새 numbered independent audit가 각 mapping과 current tree를 재검증해야 한다.

## 6. 실행 중 교정 기록

- migration rollback test를 기존 test 함수 중간에 삽입해 아래 검증 block scope가 어긋난 1회 실패가 있었다. test boundary를 복구한 뒤 전체 294-case suite를 다시 통과했다.
- 첫 compact CDP probe는 async page render 전에 AX tree를 읽었고, 두 번째 probe는 Runtime response shape를 잘못 해석했다. target URL을 명시하고 render 완료 후 compact/wide 상태를 분리해 최종 AX/CDP gate를 통과했다.
- 이 실패들은 숨기거나 PASS로 치환하지 않았으며 각 원인을 수정한 뒤 동일 범위 또는 더 넓은 최종 gate를 재실행했다.
