# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: `2`
- Perspective: `A05 — Security / Trust Boundaries / Error Resilience`
- User Goal:
  - 컴포넌트 간 producer → validation → persistence/transport → consumer/effect 인과 연결을 증명한다.
  - API receipt/consumption, Vibe 생성·소비 및 실제 적용, 연결된 living-world RP 경험을 검증한다.
- Audit Basis: Standard-backed / Goal-driven
- Standard Path: `AI_AUDIT_DOC_STANDARD.md`; `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`

## 2. Assigned Scope

- FastAPI loopback bind, CORS/CSP와 dependency-injection 경계
- Provider URL egress와 credential routing, secret 저장·보상·삭제
- WebSocket handshake, capability, protocol, frame/rate/connection DoS 경계 및 cancellation
- Gemini/OpenRouter/LM Studio 및 Vibe Fill 외부 응답 파싱, schema/provenance/size/timeout 경계
- Prompt injection/data provenance가 SceneState/DynamicState 및 다음 prompt에 미치는 영향
- SQLite/Alembic migration, FK, CAS/idempotency, transaction/rollback, durable failure
- concurrent turn, session deletion, 로그·오류 표면, frontend DOM sink, dependency/runtime posture
- 소스·프로젝트 문서·테스트를 읽고 safe deterministic probe만 실행했다. 실제 credential/provider 호출이나 destructive action은 하지 않았다.

## 3. Excluded and Uninspected Scope

- 사용자의 지시에 따라 `docs/audit/` 및 기존 `docs/multi_audit/` 산출물은 읽지 않았다. 이 보고서 파일만 새로 작성한다.
- 실제 Gemini/OpenRouter/LM Studio endpoint, 실제 API key, 외부 redirect, 운영 네트워크 도달성은 검사하지 않았다.
- 사용자의 SQLite DB(`chitchat.sqlite3`)와 운영 app-data를 검사·변경하지 않았다. migration/DB probe는 격리된 `tempfile` SQLite만 사용했다.
- 실제 Chrome/브라우저 상호작용, packaged PyInstaller 실행, multi-worker 운영, Windows/macOS 권한 동작은 실행하지 않았다.
- CORS helper/WS helper의 단위 동작은 확인했지만 실제 Uvicorn socket handshake와 server-level frame cap은 실행하지 않았다.
- secret 파일 권한·암호화의 POSIX 경로는 코드와 기존 deterministic test로만 확인했다. 동일 OS 사용자 공격자 방어는 명세상 범위 밖의 accepted/local-only risk다.

## 4. Evidence Examined

### Documents

- `AGENTS.md`
- `AI_AUDIT_DOC_STANDARD.md`
- `spec.md` (특히 §§5.1, 19.1, 19.2)
- `designs.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`
- `BUILD_GUIDE.md`, `README.md`, `audit_roadmap.md`, `CHANGELOG.md`, `LESSONS_LEARNED.md`
- `pyproject.toml`, `requirements.txt`, `alembic.ini`, `chitchat.spec`

### Source and tests

- `src/chitchat/api/app.py`, `api/dependencies.py`, `api/routes/chat.py`, `api/routes/personas.py`, `api/routes/profiles.py`, `api/routes/providers.py`
- `src/chitchat/config/settings.py`, `main.py`, `security/provider_urls.py`, `security/websocket.py`
- `src/chitchat/secrets/key_store.py`
- `src/chitchat/providers/{gemini_provider,openrouter_provider,lmstudio_provider,capability_mapper}.py`
- `src/chitchat/services/{chat_service,post_turn_analyzer,prompt_service,provider_service,vibe_fill_service,dynamic_state_engine,state_codec}.py`
- `src/chitchat/domain/{scene,prompt_assembler,vibe_fill,profiles,dynamic_state}.py`
- `src/chitchat/db/{models,repositories,engine,migrations}.py`, all Alembic revision files
- `frontend/js/api.js`, `app.js`, `pages/{personas,chat_session,chat_composer,providers,models,lorebooks,worldbooks,settings}.js`
- `tests/test_cors.py`, `test_secret_storage_policy.py`, `test_multi_audit_remediation.py`, `test_migrations.py`, provider/Vibe/CRUD tests

### Commands and deterministic results

- `.venv/bin/pytest -q -p no:cacheprovider tests/test_cors.py tests/test_secret_storage_policy.py tests/test_multi_audit_remediation.py tests/test_vibe_fill.py tests/test_vibe_fill_service.py` → `101 passed` (7.44s; warnings only).
- `.venv/bin/ruff check src tests frontend scripts --output-format concise` → `All checks passed!`
- `.venv/bin/mypy src` → `Success: no issues found in 58 source files`.
- Vibe parser/service fake-stream probe (3 MiB delta) → `success=False` only from JSON parsing, `raw_bytes=3145728`; no size rejection. Separate parser probe accepted a 2 MiB persona object, `1000` lore entries, and an unknown world category as `category=''`.
- Fake post-turn adapter probe with unrelated `user='안녕'`, `assistant='반가워'` and invented fact → `status=applied`, `scene_fact=['사용자가 왕위에 올랐다']`.
- Fake post-turn adapter probe with one attributed character and all relationship deltas `0`, no memory/emotion/event → `status applied mode ai updates 1 version 2 turn_count 1`.
- Mismatched dynamic blob probe (row `ai_mira/session=<real>`, blob `ai_other/cs_other`, emotional state `poisoned`) → `wrong identity in prompt=True`.
- Partial-topology migration probe (all table names present, `chat_profiles.prompt_order_json` removed, no `alembic_version`) → first run `OperationalError ... no such column: prompt_order_json`; afterward `version=a1c6a13881f4`, `source_persona_json=True`; second run → `OperationalError ... duplicate column name: source_persona_json`.
- Valid orphan legacy dynamic-state probe (blob references missing `cs_missing`) → migration `succeeded`, head `d72f8a4c91b3`, `PRAGMA foreign_key_check` returned `dynamic_states ... chat_sessions` orphan.
- Concurrent deletion probe with a blocked in-flight turn → `delete during turn: True`; resumed turn → `IntegrityError FOREIGN KEY constraint failed`; session/messages were already deleted.
- Vibe route batch failure probe (fake second `save_lore_entry` failure) → `RuntimeError db fail on second entry`, but `saved before failure=['first']`.
- Static taint probe → `_persona_metadata()` returned `<img src=x onerror=alert(1)>`; `rg` found raw `${p.realism_level}` and `${result.realism_level}` in `frontend/js/pages/personas.js`, and raw `${err.stack || err.message}` in `frontend/js/app.js`.

## 5. Findings

### [A05-F001] Vibe Fill 외부 응답이 bounded/schema-safe 경계를 통과하지 않음

- Area: Provider response parsing, Vibe Fill generation/consumption, memory/DB bounds
- Severity: Major
- Status: Confirmed
- Summary: Vibe Fill 세 서비스가 provider `chunk.delta`를 hard byte cap이나 total deadline 없이 계속 연결한다. 파서는 persona의 필수 section/name만 확인하고, lore/world 결과의 항목 수·제목·키·내용 길이와 unknown category를 엄격히 거부하지 않는다.
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:148-165` (`generate_persona`), `:314-331` (`generate_lore_entries`), `:485-516` (`generate_world_entries`)에서 `full_text += chunk.delta`; 누적 상한/`aclose`/전체 timeout이 없다. world는 `raw_responses`도 계속 보존한다.
  - `src/chitchat/domain/vibe_fill.py:209-249` (`parse_vibe_response`)는 `generation_summary`, `fixed_canon`, `identity.name`만 확인한다. 2 MiB payload가 성공으로 파싱되었고 `realism_level`에 임의 문자열도 보존되었다.
  - `src/chitchat/domain/vibe_fill.py:406-457` (`parse_lore_response`)는 list 전체를 순회하며 count/title/key/content 길이 제한이 없고, 1000개 결과를 성공으로 반환했다.
  - `src/chitchat/domain/vibe_fill.py:693-748` (`parse_world_response`)는 모르는 category를 `""`로 정규화한 뒤 성공 결과에 포함한다.
  - `src/chitchat/api/routes/profiles.py:674-689`의 Vibe Fill 요청 배열(`persona_ids`, `lorebook_ids`, `category_keys`)에도 count limit이 없다.
  - 실행 결과: fake provider 3 MiB chunk가 `raw_bytes=3145728`까지 서비스/결과 객체에 남았다. 이는 실제 provider를 호출하지 않은 deterministic probe다.
- Expected Basis: 사용자 목표의 실제 Vibe 생성·적용 및 high-risk external response parsing; `spec.md §19.2.3`의 bounded input/output/snapshot 원칙; `AI_AUDIT_DOC_STANDARD.md` `SEC-005`, `TEST-001` 및 producer→validation→consumer 불변식.
- Actual: nominal `max_output_tokens=2048/4096`만 요청하고 provider가 반환하는 실제 bytes/cardinality/schema를 서비스 경계에서 강제하지 않는다. 생성 결과는 이후 `personas.py`/`profiles.py`에서 DB와 다음 prompt 입력으로 소비된다.
- Impact: 악성/오작동 provider가 메모리·CPU·DB·HTTP 응답을 키워 local app을 고갈시킬 수 있다. 불완전하거나 category가 틀린 결과가 world/lore/persona로 저장되어 living-world continuity를 오염시키고 retry 시 중복을 만들 수 있다.
- Suggested Action: provider iterator 소비 직전에 누적 UTF-8 bytes와 항목 수를 검사하고 전체 deadline을 적용한다. `VibePersona/LoreEntry/WorldEntry` strict Pydantic 모델(`extra="forbid"`, field/array byte limits, 허용 category)을 하나의 parser에서 사용하고 초과/unknown/불완전 결과는 전체 거부한다. unrestricted `raw_response` 보존을 제거하거나 동일 cap을 적용하고 결과 저장은 batch transaction으로 묶는다.
- Re-audit Method: 0/limit/limit+1 항목, 각 field byte limit+1, unknown key/category, 256 KiB/초과 stream, delayed-yield fake adapter fixture를 실행하여 no DB write, bounded memory, iterator close, 정규화된 오류를 확인한다.
- Confidence: High
- Notes: API/Provider가 loopback/local-only라 원격 공격 증거는 없지만, 외부 응답은 신뢰할 수 없는 입력으로 분류해야 한다. 이는 exploitable remote 취약점보다는 confirmed resilience/trust-boundary gap이다.

### [A05-F002] 후처리 LLM 결과의 장면 사실/patch provenance가 검증되지 않음

- Area: Prompt injection, state provenance, SceneState causal loop
- Severity: Major
- Status: Confirmed
- Summary: PostTurnAnalyzer는 LLM JSON의 타입·allowlist·revision 일부만 검증한다. `established_facts`, `location`, `flags`, `facts_added` 등 값이 현재 user/assistant pair에서 근거를 갖는지 source span/provenance를 확인하지 않아, 모델의 지시 추종 실패나 prompt injection이 canonical SceneState가 된다.
- Evidence:
  - `src/chitchat/services/post_turn_analyzer.py:208-241`은 JSON 파싱, exact `player_commitments`, character ID 중복/allowlist만 검사하고, `established_facts`/`hooks`가 있으면 자동으로 `scene_patch`의 `facts_added`/`hooks_added`로 승격한다.
  - `src/chitchat/services/post_turn_analyzer.py:248-256`은 `SceneState.apply_patch()`의 구조/Revision 검사 후 결과를 적용하지만 patch 내용과 대화의 semantic grounding을 비교하지 않는다.
  - `src/chitchat/domain/scene.py:164-214` (`SceneStatePatch`)도 문자열/flag/교집합/중복 형식만 검증한다.
  - deterministic fake adapter 결과: 입력 대화는 `안녕`/`반가워`였지만 `established_facts=['사용자가 왕위에 올랐다']`, `facts_added` patch가 `status=applied`로 반환되고 `SceneState.active_facts`에 저장되었다.
- Expected Basis: `spec.md §19.1.6`의 플레이어 주도권/NPC 주장과 확정 사실 분리, `§19.2.4` attribution 신뢰 경계, 사용자 목표의 organic causal connection 및 다음 턴 continuity 보존.
- Actual: LLM 출력은 untrusted text와 같은 입력인데, 구조만 맞으면 확정 사실·scene flag·상태 변화로 승격된다. player commitment에만 exact clause 검사가 있고 다른 world mutation에는 provenance가 없다.
- Impact: 한 번의 malicious/오작동 응답이 append-only TurnResult와 live SceneState에 영구 반영되고 다음 prompt에 재주입된다. 사용자가 선언하지 않은 세계 사실과 이동/플래그가 확정되어 RP 인과·플레이어 agency가 조용히 깨진다.
- Suggested Action: analyzer 결과에 source message ID/절 범위 또는 명시적 evidence를 요구하고, current turn pair와 대조 가능한 필드만 patch로 승격한다. 근거 없는 fact/flag/location은 `unresolved_hooks` 또는 failed analysis로 격리하고, user/assistant/DB 문자열을 명시적 untrusted-data 구획으로 prompt에 넣는다. malicious fixture를 추가한다.
- Re-audit Method: unrelated dialogue에 invented fact/location/flag/NPC claim/player commitment를 반환하는 adapter fixture를 반복하여 `failed`/no mutation을 확인한다. 정상적인 명시적 사용자 선언과 NPC 주장/조건문은 각각 허용·거부되는지 검사한다.
- Confidence: High
- Notes: 이는 provider가 악성인 경우뿐 아니라 사용자 입력이 analyzer 지침을 prompt-inject하는 경우에도 발생한다. 외부 provider 호출은 실행하지 않았다.

### [A05-F003] 의미상 no-op character update가 `applied` 턴과 상태 증가로 기록됨

- Area: DynamicState semantics, post-turn status, living-world continuity
- Severity: Major
- Status: Confirmed
- Summary: `character_updates` 배열에 ID만 있고 모든 delta/기억/감정/event가 비어 있어도 분석기는 clone 후 `increment_turn()`을 실행하고, mapper는 이를 `applied`로 표시한다.
- Evidence:
  - `src/chitchat/services/post_turn_analyzer.py:243-246`은 `has_character_updates`가 true이면 `TurnResult`를 mapper에 넘긴다.
  - `src/chitchat/services/post_turn_analyzer.py:258-304`는 update dict가 비어 있지 않은 한 실질 변경 여부와 무관하게 `increment_turn(cloned_state)` 후 `updated_states`에 추가한다.
  - `src/chitchat/services/post_turn_analyzer.py:506-510` (`_map_to_turn_result`)은 `scene_patch` 또는 `has_character_updates`만으로 `analysis_status="applied"`를 정한다.
  - probe 결과: zero-delta/no-memory/no-emotion/no-event update가 `status applied mode ai updates 1 version 2 turn_count 1`을 만들었다.
- Expected Basis: `spec.md §19.2.2`의 `no_change` 정의(장면·continuity·모든 캐릭터 상태 불변), `§19.1.7`의 상태 전이 및 사용자 목표의 턴 기반 causal loop.
- Actual: 메타데이터(`version`, `turn_count`)까지 증가하고 DB blob/MemoryRow 동기화가 수행되지만 WebSocket `done`은 applied를 보고한다.
- Impact: 순수 대화도 상태가 진행된 것으로 보이며, 불필요한 write/lock 경합이 누적된다. Inspector와 다음 분석 prompt가 실제 변화와 다른 causal history를 갖는다.
- Suggested Action: clone 전후 semantic diff를 계산해 relationship/memory/emotion/event 중 실제 변화가 없으면 update를 버리고 `no_change`를 사용한다. turn counter를 매 턴 올릴 의도라면 그 계약을 분리해 명시하고 `no_change` 의미를 수정한 뒤 테스트를 동기화한다.
- Re-audit Method: zero update, zero delta plus existing identical emotion, actual +1 delta, memory-only, event-only fixture를 적용하여 상태/Revision/status와 DB writes를 각각 비교한다.
- Confidence: High
- Notes: 보안 exploit보다는 명세에 고정된 상태 의미를 위반하는 resilience/continuity defect다.

### [A05-F004] Dynamic/Scene blob의 row identity와 payload identity를 런타임에서 대조하지 않음

- Area: Persistence provenance, cross-session/character state isolation
- Severity: Major
- Status: Confirmed
- Summary: ZSTD decode는 schema만 검증한다. repository row의 `(session_id, character_id)`와 blob 내부 ID를 비교하지 않아 손상·구버전·부분 migration blob이 다른 캐릭터/세션의 live state로 소비될 수 있다.
- Evidence:
  - `src/chitchat/services/dynamic_state_engine.py:197-214` (`decompress_state`)와 `src/chitchat/services/state_codec.py:27-40` (`decode_scene_state`)는 bounded decode/Pydantic schema만 수행하고 expected row identity 인자를 받지 않는다.
  - `src/chitchat/services/prompt_service.py:144-151`은 `(aid, session_id)`로 row를 찾은 뒤 blob identity 비교 없이 dynamic prompt block을 생성한다.
  - `src/chitchat/api/routes/chat.py:245-263`도 session query 후 blob 내부 `character_id`를 그대로 응답한다. `:312-330` Scene 응답도 path session과 payload session을 대조하지 않는다.
  - `src/chitchat/db/repositories.py:757-785` (`apply_post_turn_result`)는 update 객체/row lookup은 검사하지만 `ds_update` 내부 identity가 turn/session과 일치하는지 검사하지 않는다.
  - deterministic probe: row는 `ai_mira/<real-session>`인데 blob은 `ai_other/cs_other`, emotion `poisoned`; `PromptService.build_prompt()` 결과에 `wrong identity in prompt=True`였다.
- Expected Basis: `spec.md §19.2.1` canonical AIPersona ID와 세션별 live state, `§19.2.4` attribution, corrupt blob bounded/fail-stop 요구.
- Actual: migration의 `_rewrite_dynamic_blob()`에는 일부 legacy identity check가 있지만, 정상 read/API/prompt/transaction 경계에는 동일 검사가 없다.
- Impact: 다른 캐릭터/세션의 기억·감정이 현재 NPC prompt로 재주입되어 정보 및 continuity가 cross-contaminate된다. 손상 데이터가 409 diagnostic이 아니라 정상 RP 사실처럼 소비될 수 있다.
- Suggested Action: decode API에 `expected_session_id`/`expected_character_id`를 필수로 받아 row와 exact match를 검증하고 mismatch는 `StateBlobError`/409로 fail-stop한다. transaction apply 전에 turn/session/row/blob identity를 모두 대조하고, recovery는 자동 추측 대신 진단으로 멈춘다.
- Re-audit Method: wrong session/character, missing ID, legacy ID, corrupt/oversized blob fixture를 API, prompt, apply transaction 각각에 넣어 no prompt injection/no write와 진단 응답을 확인한다.
- Confidence: High
- Notes: 정상 service 생성 경로는 일치 ID를 만들지만, 이 finding은 storage corruption·migration residue·future caller drift를 막는 hard integrity boundary다.

### [A05-F005] Partial topology migration이 잘못된 revision을 stamp하고 재실행 불가능한 DB를 남김

- Area: Alembic migration, schema topology detection, startup recovery
- Severity: Major
- Status: Confirmed
- Summary: `run_migrations()`는 기존 DB의 table 이름과 `ai_personas` 일부 column만 보고 마지막 revision을 stamp한다. 모든 required column/index/FK topology를 확인하지 않아 malformed DB를 `a1c6...`로 stamp한 뒤 migration이 실패하고, SQLite non-transactional DDL로 column이 절반 적용된다.
- Evidence:
  - `src/chitchat/db/migrations.py:66-95`는 `_INITIAL_TABLES`, dynamic/turn table 이름과 `_V020_COLUMNS`만 검사한다. `chat_profiles.prompt_order_json` 같은 required column, index, FK를 검사하지 않는다.
  - `src/chitchat/db/migrations.py:102-108`은 `command.stamp()` 후 `command.upgrade()`를 별도 실행한다.
  - `alembic/versions/b41f0c8e2d90_remediate_turn_state_integrity.py:221-290`은 `source_persona_json` 추가와 prompt-order/data/DDL 변환을 진행하며 Alembic 로그는 SQLite에서 `Will assume non-transactional DDL`을 표시했다.
  - temp DB probe: `prompt_order_json` 제거 후 1차 `OperationalError`; DB에는 `alembic_version=a1c6a13881f4`와 `source_persona_json`만 남았고, 2차 실행은 `duplicate column name`으로 실패했다.
- Expected Basis: `spec.md §19.2.5`의 “topology와 일치하는 마지막 완전 revision에만 stamp”, partial topology fail-stop; `BUILD_GUIDE.md §7.1/§12.4`의 신규·legacy·partial DB startup 계약.
- Actual: malformed schema가 partial로 진단되지 않고 stamp가 영속화된다. 실패 시 사용자가 재시작해도 동일 migration을 재개할 수 없다.
- Impact: 정상 앱 부팅이 차단되고, 자동 복구/재실행이 오히려 duplicate-column 등 추가 오류를 낸다. 기존 사용자 데이터가 half-migrated 상태로 남아 수동 복구 없이는 사용 불가하다.
- Suggested Action: 각 revision별 table/column/index/unique/FK topology fingerprint를 검증하고 완전 일치할 때만 stamp한다. stamp와 upgrade를 하나의 recovery-aware 절차로 묶고 SQLite DDL의 non-transactional 단계를 임시 table/backup/marker로 재개 가능하게 만든다. 실패 시 명확한 fail-stop 진단과 복구 명령을 제공한다.
- Re-audit Method: required column/index/FK 하나씩 제거한 fresh/legacy/partial fixture에서 stamp가 생성되지 않고 DB가 원형 또는 명시적 recovery marker로 남는지, 실패 후 재실행이 안전한지 확인한다.
- Confidence: High
- Notes: probe는 프로젝트 밖 `/tmp` 임시 DB만 사용했고 기존 DB를 건드리지 않았다.

### [A05-F006] Legacy migration이 orphan session FK를 검출하지 않고 head까지 진행함

- Area: Foreign-key integrity, migration preflight, durable data correctness
- Severity: Major
- Status: Confirmed
- Summary: legacy dynamic blob preflight는 character identity/session string만 비교하고 실제 `chat_sessions` 존재 여부나 전체 `PRAGMA foreign_key_check`를 확인하지 않는다. migration connection도 FK pragma를 활성화하지 않는다.
- Evidence:
  - `src/chitchat/db/migrations.py:69`의 raw `sqlite3.connect()`에는 `PRAGMA foreign_keys=ON`이 없다.
  - `alembic/versions/b41f0c8e2d90_remediate_turn_state_integrity.py:157-179` (`_preflight_legacy_dynamic_blobs`)는 `persona_cards`/`ai_personas` ID와 blob 내부 문자열만 검증하며 `chat_sessions` join/존재 검사를 하지 않는다.
  - temp probe에 `DynamicState(character_id='pc_x', session_id='cs_missing')`와 valid compressed payload를 넣었더니 migration이 `succeeded`, head `d72f8a4c91b3`까지 갔다. 이후 `PRAGMA foreign_key_check`는 `('dynamic_states', 1, 'chat_sessions', 0)` orphan을 반환했다.
- Expected Basis: `spec.md §19.2.5` FK-enabled graph integrity와 legacy migration fail-stop, `§19.2.1` session-scoped live state.
- Actual: orphan state가 canonical `ai_legacy_x`로 승격되어 DB에 남는다. migration 완료 로그가 integrity failure를 숨긴다.
- Impact: 세션 없는 동적 state가 prompt/API 경계에 남고, delete/count/repair의 graph invariant가 깨진다. 이후 state 조회가 정상 데이터로 오인되거나 FK 오류가 늦게 발생한다.
- Suggested Action: preflight에서 모든 row FK와 blob internal identity를 실제 parent table과 join해 검증하고 `PRAGMA foreign_keys=ON; PRAGMA foreign_key_check`를 head transition 전후 실행한다. orphan은 추측 mapping하지 말고 migration을 fail-stop한다.
- Re-audit Method: missing session/persona/message, duplicate parent, invalid dynamic/turn FK fixture를 각각 migration 전후 검사하여 no head stamp, no orphan, diagnostic error를 확인한다.
- Confidence: High
- Notes: A05-F005와 같은 migration boundary지만, topology stamp/resume 문제와 data-FK preflight 누락은 독립적으로 재현되므로 별도 finding으로 유지한다.

### [A05-F007] 실행 중 session deletion이 TurnCoordinator/single-writer를 우회함

- Area: Concurrent turns, session deletion, cancellation/durable failure
- Severity: Major
- Status: Confirmed
- Summary: `delete_session()`은 해당 session의 coordinator lock을 획득하거나 active provider task를 취소·대기하지 않고 graph를 즉시 삭제한다. 같은 session의 in-flight `start_user_turn()`는 삭제 후 DB를 계속 사용한다.
- Evidence:
  - `src/chitchat/services/chat_service.py:117-128` (`delete_session`)은 `repos.chat_sessions.delete_graph()` 후 lock/capability dict를 pop하지만 삭제 전에 lock/cancel/closing state를 처리하지 않는다.
  - `src/chitchat/services/chat_service.py:274-285` (`start_user_turn`)는 lock 안에서 user message를 저장하고 `_start_stream_unlocked()`를 실행한다. 삭제는 같은 lock을 공유하지 않는다.
  - `src/chitchat/api/routes/chat.py:224-232`는 무조건 `svc.delete_session()`을 호출한다. streaming 상태에 대한 409/await guard가 없다.
  - deterministic blocked-turn probe: 삭제가 `True`로 성공한 뒤 turn 재개가 `IntegrityError FOREIGN KEY constraint failed`로 끝났고 session/messages는 이미 없어졌다.
- Expected Basis: `spec.md §19.2.2` session single-writer와 causal queue, `§19.2.5` graph delete transaction, durable failed TurnResult 요구.
- Actual: delete와 provider/assistant/post-turn 사이에 synchronization이 없다. 실제 provider task는 삭제 후에도 계속 실행될 수 있고 compensation failure도 별도 기록되지 않는다.
- Impact: UI/DB가 서로 다른 턴을 보게 되고, provider 비용·credential 사용이 계속되며 assistant 저장/failed TurnResult가 누락될 수 있다. session lock을 pop한 뒤 새 요청이 새 lock을 얻어 이중 writer가 될 수도 있다.
- Suggested Action: delete를 coordinator가 소유하게 하고 `closing` marker로 신규 capability/turn을 거부한다. active task를 cancel/await한 뒤 graph delete를 단일 transaction으로 실행하거나 streaming 중에는 409로 거부한다. lock/task registry를 delete 완료 뒤에만 정리한다.
- Re-audit Method: provider 중/assistant 저장 후/post-turn 중 삭제, 동시에 새 capability/turn, cancel+delete race를 failure-injection fixture로 반복하여 task 종료·graph 삭제·durable outcome이 exactly once인지 확인한다.
- Confidence: High
- Notes: endpoint는 loopback/CORS로 제한되지만 REST 인증은 없다. remote exploit이 아니라 local unauthenticated API의 confirmed concurrency gap이다.

### [A05-F008] Provider/Vibe 스트리밍에 전체 wall-clock deadline이 없음

- Area: Provider egress, timeout/cancellation, resource exhaustion
- Severity: Major
- Status: Confirmed
- Summary: provider `timeout_seconds`는 요청 client/초기 호출에만 전달되고 `async for` 전체를 감싸는 application deadline이 없다. Vibe Fill에도 timeout wrapper가 없다. 주기적으로 작은 chunk를 보내는 adapter는 session lock/HTTP 요청을 무한히 점유할 수 있다.
- Evidence:
  - `src/chitchat/providers/gemini_provider.py:193-211`은 `asyncio.timeout(profile.timeout_seconds)`를 `generate_content_stream` 초기 `to_thread` 호출에만 적용하고 response iterator 소비는 그 밖에 둔다.
  - `src/chitchat/providers/openrouter_provider.py:212-250` 및 `lmstudio_provider.py:195-233`은 `AsyncClient(timeout=...)` 뒤 `async for line`을 별도 total deadline 없이 소비한다.
  - `src/chitchat/services/chat_service.py:386-405`는 provider stream 전체에 timeout이 없고, `:468-479`의 30초 timeout은 assistant 저장 이후 post-turn 분석에만 적용된다.
  - `src/chitchat/services/vibe_fill_service.py:148-150`, `:315-316`, `:485-487`도 stream 소비에 deadline이 없다.
- Expected Basis: `spec.md §8.1` provider timeout contract, `§19.2.2/§19.2.7` post-turn deadline/cancel and iterator close, user high-risk cancellation/timeout requirement.
- Actual: adapter가 끝나지 않으면 `start_user_turn()`은 계속 streaming 상태이고 per-session pending turn/lock이 유지된다. post-turn timeout은 이 경로를 구하지 못한다.
- Impact: stalled provider가 API key-bearing connection, event-loop task, session writer, Vibe HTTP request를 오래 점유한다. 다음 turn/failed durable record가 생성되지 않아 living-world loop가 멈춘다.
- Suggested Action: provider iterator 전체를 `asyncio.timeout(total_deadline)`으로 감싸고 timeout/cancel 시 `aclose()`/client close를 보장한다. provider read timeout과 total budget을 분리하고 timeout 결과를 정규화된 failed outcome으로 저장/표면화한다.
- Re-audit Method: never-ending/periodic-yield fake adapter와 slow initial call을 각각 실행하여 deadline 내 `aclose`, session state recovery, error normalization, Vibe endpoint completion을 확인한다.
- Confidence: High
- Notes: HTTPX의 transport timeout 세부 동작에 의존하지 않고, 현재 코드에 전체 iterator deadline 자체가 없다는 사실만 판정했다.

### [A05-F009] WebSocket frame 상한이 receive 이후에만 적용되고 connection cap/idle guard가 없음

- Area: WebSocket handshake/protocol/DoS
- Severity: Major
- Status: Confirmed
- Summary: 애플리케이션 `FrameRateLimiter`는 `receive_text()`가 이미 frame을 문자열로 materialize한 뒤 호출된다. Uvicorn 실행에는 server-level `ws_max_size`/max connection/idle timeout 설정이 없고, handshake 후 `receive_text()`는 무기한 대기한다.
- Evidence:
  - `src/chitchat/api/routes/chat.py:479-495`에서 `data = await websocket.receive_text()` 후 `chat_service.check_ws_frame(session_id, data)`를 호출한다.
  - `src/chitchat/security/websocket.py:26-40`의 limiter는 Python `str`를 받은 후 UTF-8 size/rate를 확인한다. 32 KiB application claim이 receive allocation을 제한하지 않는다.
  - `src/chitchat/main.py:57-63`의 `uvicorn.run()`에는 WebSocket frame/connection/idle 제한이 없다.
  - route는 `:434-495`에서 active connection을 전역/세션별로 계수하지 않고 idle receive를 계속 보유한다. 동일 session의 junk frame 4개가 cancel과 같은 window를 소비한다.
- Expected Basis: `spec.md §19.2.4/§19.2.7`의 local Origin, 32 KiB frame, session rate/capability 경계와 user의 WebSocket DoS/cancellation 감사 범위.
- Actual: client/local process가 oversized frame을 먼저 서버 메모리에 올릴 수 있고, idle socket 수에 상한이 없다. rate window가 가득 차면 cancel도 늦어질 수 있으며 provider total deadline 부재(A05-F008)와 결합된다.
- Impact: FD/task/memory 고갈, cancellation 지연, session lock 장기 점유 가능성이 있다. Origin/capability는 cross-site WS를 줄이지만 같은 loopback/허용 origin의 local caller를 rate/frame allocation 전에 제한하지 않는다.
- Suggested Action: Uvicorn/server protocol level frame cap을 32 KiB 또는 작은 transport cap으로 설정하고, global/session connection 및 handshake/idle timeout을 둔다. cancel/control frame은 data burst와 별도 budget을 사용하거나 server-side cancellation endpoint/priority를 설계한다.
- Re-audit Method: real Uvicorn handshake에서 no-Origin/evil-Origin/valid capability, 32 KiB±1, idle socket, concurrent connections, cancel-under-burst를 측정한다. process RSS/FD/task와 close code를 기록한다.
- Confidence: High
- Notes: local-only app의 same-host DoS resilience finding이다. 실제 socket runtime은 이 turn에서 실행하지 않았으므로 server-level limit의 부재를 source evidence로만 판정했다.

### [A05-F010] Provider/Vibe batch persistence가 부분 성공을 남김

- Area: DB transaction/rollback, Vibe result consumption, model cache durability
- Severity: Major
- Status: Confirmed
- Summary: provider model refresh는 기존 cache를 먼저 삭제하고 각 row를 별도 repository commit한다. Vibe Fill routes도 생성된 entry마다 `save_*`를 호출해 개별 commit한다. 중간 실패 시 사용자에게 실패를 반환하면서 앞선 결과는 남는다.
- Evidence:
  - `src/chitchat/services/provider_service.py:231-250`은 `delete_by_provider()` 후 각 `model_cache.upsert()`를 별도 호출한다. 하나의 transaction/UoW가 없다.
  - `src/chitchat/api/routes/profiles.py:723-738` (`lore_vibe_fill`) 및 `:784-797` (`world_vibe_fill`)은 result list를 loop하며 개별 `save_lore_entry`/`save_world_entry`를 호출한다.
  - `src/chitchat/db/repositories.py:282-287`, `:346-351`의 entry upsert는 각자 `session.commit()`한다.
  - deterministic fake route probe에서 두 entry 중 두 번째 저장 실패 후 `RuntimeError`가 발생했지만 첫 entry가 `saved before failure=['first']`로 남았다.
- Expected Basis: provider cache/Vibe generated content의 producer→consumer 정합성, `AI_AUDIT_DOC_STANDARD.md` transaction/rollback invariants, user goal의 실제 Vibe 적용. 턴 state에 대해서는 `spec.md §19.1.7/§19.2.2`가 명시한 partial apply 금지 원칙도 같은 durable boundary에 적용된다.
- Actual: 실패 응답은 atomic batch처럼 보이지만 DB에는 partial cache/entries가 남는다. retry는 중복/순서 drift를 만들 수 있다.
- Impact: 모델 선택 목록이 빈/부분 상태가 되고 Vibe world/lore가 원자적으로 생성되지 않는다. 사용자는 실패를 보고 재시도하지만 이미 저장된 entry 때문에 세계관이 중복되거나 불완전해진다.
- Suggested Action: model refresh와 Vibe append를 하나의 session/UoW transaction으로 수행하고 failure injection rollback test를 추가한다. retry idempotency key 또는 deterministic source hash로 duplicate를 막고, partial-success를 허용하려면 API contract에 명시적으로 반환한다.
- Re-audit Method: N개 결과의 k번째 DB/validation/serialization failure를 주입해 기존 cache/entries 보존 또는 all-or-none 정책을 확인하고 retry 결과가 exactly once인지 검사한다.
- Confidence: High
- Notes: TurnResult UoW 자체는 별도 테스트로 일부 보호되지만 이 finding은 Vibe/provider batch 경로에 한정된다.

### [A05-F011] REST mutation 경계가 domain size/cardinality 제약을 우회함

- Area: FastAPI request validation, local unauthenticated API, storage/DoS
- Severity: Minor
- Status: Confirmed
- Summary: API request 모델과 ProfileService가 domain Pydantic bounds를 재사용하지 않아 system base, persona ID/book ID 배열, descriptions, entry content, API key 등 여러 mutation field가 사실상 무제한이다.
- Evidence:
  - `src/chitchat/api/routes/profiles.py:34`, `:70-74`, `:103-104`, `:118-120`, `:160-162`에 settings/system/ID arrays/description/content max length 또는 max_items가 없다.
  - `src/chitchat/api/routes/profiles.py:674-689` Vibe arrays에도 max_items가 없다. `src/chitchat/api/routes/providers.py:27-34`의 `api_key`도 max length가 없다.
  - `src/chitchat/services/profile_service.py:48-67`, `:90-130`, `:156-209`, `:222-270`, `:328-361`은 domain model 검증 없이 ORM row를 직접 생성/upsert한다.
  - 대비하여 `src/chitchat/domain/profiles.py:38-99`, `:176-190`에는 description/persona/entry/ChatProfile bounds가 존재하고 `src/chitchat/api/routes/personas.py:248-253`만 persona JSON 256 KiB를 별도 제한한다.
- Expected Basis: `spec.md §8.2`, §12, §19.2.3의 bounded input/context와 API receipt boundary; `AI_AUDIT_DOC_STANDARD.md` `SEC-005`, `ARCH-001`.
- Actual: loopback/CORS는 외부 browser script를 제한하지만, local unauthenticated caller가 oversized content/arrays를 DB와 list response에 기록할 수 있다. Prompt assembly 때 늦게 실패하거나 frontend가 한 번에 materialize한다.
- Impact: local disk/memory/CPU와 UI 응답 크기가 커지고, prompt budget 이전에 DB/JSON/DOM 비용을 지불한다. 장시간 반복 시 앱을 unusable하게 만들 수 있다.
- Suggested Action: HTTP boundary schema를 canonical domain schema와 공유하고 모든 string/list에 char+UTF-8 byte+item cap을 적용한다. API body cap과 `extra="forbid"`를 추가하고 Service layer에서도 동일 검증을 재확인한다.
- Re-audit Method: 각 field/item limit±1, deeply nested JSON, 10k IDs, multi-MiB body fixture를 API/Service/list/prompt 경로에 넣어 422/413과 no write/ bounded response를 확인한다.
- Confidence: High
- Notes: 명세상 local-only와 동일 사용자 공격자는 일부 accepted risk이지만, 정상 browser도 이 API를 호출하므로 지속성/복구 비용을 줄이는 방어가 필요하다.

### [A05-F012] Corrupt persisted JSON과 raw provider exception이 안정적으로 정규화되지 않음

- Area: Error handling, diagnostics, information exposure
- Severity: Minor
- Status: Confirmed
- Summary: snapshot/TurnResult/entry reference JSON을 endpoint/service에서 직접 `json.loads()`하며 corruption 시 500으로 탈출한다. WebSocket/Vibe Fill은 일부 경로에서 raw `str(exception)`을 client-facing detail로 보낸다.
- Evidence:
  - `src/chitchat/api/routes/chat.py:214-221` (`get_message_snapshot`)와 `:348-370` (`get_turn_result`)는 `json.loads()` 예외를 잡지 않는다.
  - `src/chitchat/api/routes/profiles.py:445-451`, `:495-503`, `:599-606` 및 `src/chitchat/services/vibe_fill_service.py:247-251`, `:349-355`도 persisted JSON을 직접 파싱한다.
  - `src/chitchat/api/routes/chat.py:585-587`은 예외의 `str(e)`를 WebSocket `error.content`로 전송하고, `vibe_fill_service.py:157-162`/`:323-328`은 provider exception 문자열을 `VibeFillResult.error`에 넣어 route detail로 전달한다.
  - `StateBlobError`/`SceneStateBlobError`에는 409 변환 경로가 있지만 모든 JSON persistence 경로에 같은 진단 정책이 없다.
- Expected Basis: `AGENTS.md §5.1/§5.4` local-first bounded recovery, `spec.md §19.2.2/§19.2.3` normalized durable failure, user의 logs/errors 감사 범위.
- Actual: 손상된 snapshot/entry가 Inspector/list API를 500으로 만들고, provider/library exception이 URL/path/internal detail을 노출할 수 있다. secret value가 실제로 노출됐다는 증거는 없지만 raw exception을 신뢰한다.
- Impact: 복구 가능한 사용자 데이터 오류가 opaque 500으로 보이고, UI가 계속 깨진다. 외부 SDK exception이 request detail을 포함하는 경우 local UI/log에 불필요한 내부 정보가 노출될 수 있다.
- Suggested Action: 각 persisted JSON을 bounded parser/typed model로 감싸고 corruption은 409 + row/id + recovery guidance로 정규화한다. client에는 stable error code/message만 보내고 raw exception은 redacted server log에만 남긴다. 예외 문자열에 secret/token/header가 없는지 regression test를 추가한다.
- Re-audit Method: invalid UTF-8/JSON, wrong type, truncated snapshot/entry, fake provider exception containing URL/token-like text를 endpoint/Vibe/WS에 주입해 stable status, redaction, log correlation을 확인한다.
- Confidence: High for unhandled JSON; Medium for actual secret leakage (not observed).
- Notes: raw provider exception leakage 부분은 현재 provider 구현의 일반적인 exception formatting을 근거로 한 hardening concern이며, 관찰된 secret plaintext 노출은 없다.

### [A05-F013] Runtime dependency source/lock 재현성이 닫혀 있지 않음

- Area: Package/runtime posture, dependency parity, supply-chain auditability
- Severity: Minor
- Status: Confirmed
- Summary: repository에 lock/hash manifest가 없고 `pyproject.toml`과 `requirements.txt`가 중복·상이하다. `requirements.txt`에는 `pyinstaller`가 있지만 `pyproject.toml` dev extra에는 없으며, 주요 dependency가 broad range다.
- Evidence:
  - `pyproject.toml:7-39`는 FastAPI/cryptography/google-genai 등을 range로 선언하고 dev extra에 PyInstaller를 선언하지 않는다.
  - `requirements.txt:1-18`은 같은 runtime dependency를 다시 선언하고 `pyinstaller>=6.20,<7`를 추가한다.
  - `BUILD_GUIDE.md:88-101`은 `pip install -r requirements.txt`와 `pip install -e ".[dev]"`를 연속 실행하며, `scripts/build.py:330-355`는 누락 시 PyInstaller를 runtime 중 자동 pip install한다.
  - `find` inventory에서 `poetry.lock`, `uv.lock`, `requirements*.lock`, hash-locked export는 확인되지 않았다.
- Expected Basis: `AI_AUDIT_DOC_STANDARD.md` `DEP-001`, `BUILD-001`, package runtime posture 및 `AGENTS.md §7`의 재현 가능한 버전 관리.
- Actual: 개발·build·packaged runtime이 서로 다른 dependency set/version을 resolve할 수 있고, build가 source change 없이 네트워크 install을 수행할 수 있다.
- Impact: security patch provenance와 재현 가능한 audit/build가 약해지고 SDK drift가 provider parsing/runtime을 바꿀 수 있다. 직접 취약점은 이번 probe에서 확인하지 않았다.
- Suggested Action: 하나의 canonical dependency manifest와 lock/hash export를 선택하고 requirements/optional extra를 생성·검증한다. build는 사전 검증 후 fail-fast하고 자동 network install을 제거하거나 명시적 build 단계로 분리한다.
- Re-audit Method: clean venv에서 canonical install만 실행하여 `pip check`, package versions, PyInstaller availability, provider smoke를 기록하고 lock hash와 CI/build artifact를 대조한다.
- Confidence: High
- Notes: 배포 적합성 자체는 이 sub-audit에서 판정하지 않았다. 이는 supply-chain/reproducibility minor risk다.

## 6. Uncertainties and Clarifications Needed

- 제품 위협 모델이 “동일 OS 사용자/로컬 process는 신뢰”인지 명시적으로 고정할 필요가 있다. 현재 문서는 loopback/CORS를 핵심 경계로 삼지만 API·WS 모두 application auth가 없으므로, local process DoS/REST mutation을 완전히 차단한다고 해석할 수 없다.
- `no_change`에서 DynamicState `turn_count/version`을 올리는 것이 의도인지, 아니면 metadata도 불변이어야 하는지 명세 문장을 하나로 닫아야 한다. 현재 §19.2.2 문구와 구현·probe가 충돌한다.
- `established_facts`/Scene patch의 semantic evidence 형식(source span, assistant assertion, explicit user declaration)을 제품 문서가 정의하지 않아 현재 구현만으로 “LLM이 판단하면 확정”을 권위 요구로 승격할 수 없다. A05-F002는 이 불명확성을 보안/continuity hard boundary로 분류했다.
- 실제 Uvicorn websocket transport limits, packaged PyInstaller startup/migration, browser CSP/DOM runtime XSS는 이 turn에서 실행하지 않았다. 해당 evidence가 없으므로 이 표면은 `Not Covered`로 남겨야 한다.

## 7. Perspective Decision

- Decision: `HOLD` for the assigned security/resilience perspective.
- Rationale: A05-F001, F002, F004, F005, F006, F007, F008, F009, F010은 Major급 trust/integrity/resilience finding이다. 특히 ungrounded state mutation, identity mismatch, non-resumable migration, in-flight deletion race는 living-world causal loop와 durable data boundary를 직접 깨뜨린다.
- Positive/accepted boundaries observed:
  - `src/chitchat/main.py:57-60`은 기본적으로 `127.0.0.1:8000`에 bind한다.
  - `src/chitchat/config/settings.py:37-70`은 CORS wildcard/null/non-local host를 검증하고, `src/chitchat/api/app.py:146-174`는 local allowlist와 CSP/security headers를 적용한다. 실제 app의 static GET probe에서도 비허용 Origin에는 ACAO가 없고 CSP/X-Content-Type-Options가 반환됐다.
  - `src/chitchat/security/provider_urls.py:25-49`는 Gemini custom URL, OpenRouter non-official URL, LM Studio non-loopback/credential/query/fragment를 거부하고, adapters는 `follow_redirects=False`를 사용한다.
  - `src/chitchat/security/websocket.py:13-40` 및 `ChatService:130-150`은 Origin/loopback, one-time session capability, session-aggregated frame rate/32 KiB application check를 구현한다. 다만 A05-F009의 receive-after-allocation/integration gap은 남는다.
  - `KeyStore`는 DB에 `secret_ref`만 남기고 Fernet store/atomic replace/lock을 사용한다. 문서가 선언한 same-user key-file compromise와 power-loss fsync 부재는 `Accepted/local-only risk`로 분류하고 이번 report의 exploitable finding으로 승격하지 않았다.
- Required gate before this perspective can pass: major findings에 대한 contract-first 수정, strict external/Vibe response boundary, provenance/identity enforcement, migration preflight/recovery, coordinator-owned deletion, provider/WS deadline/transport controls, safe DOM sink removal, 그리고 위 finding별 deterministic re-audit 증거.
- Coder handoff:
  - 이 보고서 원본을 수정하지 말고, 각 `A05-Fxxx`를 현재 `spec.md`/설계 문서/코드/테스트에 대조한 뒤 계약 변경이 필요하면 문서를 먼저 갱신한다.
  - 이 보고서는 다음 코더/통합 모델이 사용해야 할 실제 경로다: `/mnt/Projects_SSD/python/chitchat/docs/multi_audit/2/sub_audit_05_security_resilience.md`
