# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: 2
- Perspective: A03 — Vibe content lifecycle (persona, lorebook, worldbook)
- User Goal: 모든 구성요소의 인과적 연결, API 수신/소비 흐름, Vibe 생성물의 실제 적용 여부, 연결된 living RP world 지원 여부 검증
- Audit Basis: Standard-backed / Goal-driven
- Standard Path: `AI_AUDIT_DOC_STANDARD.md`; `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`

## 2. Assigned Scope

다음 경로를 producer → parse/validate → persistence/identity → profile selection → prompt/runtime consumer → 다음 턴 또는 UI 효과 순서로 독립 점검했다.

- Vibe Fill Phase 1: `VIBESMITH_SYSTEM_PROMPT`, VibeSmith 타입, `parse_vibe_response`, `VibeFillService.generate_persona`, `/personas/vibe-fill`, AIPersona 저장/편집, PersonaCard identity
- Phase 2: `build_lore_prompt`, `parse_lore_response`, `generate_lore_entries`, `/lorebooks/{id}/vibe-fill`, LoreEntry persistence, activation matching
- Phase 3: world categories/chunks, `build_world_prompt`, `parse_world_response`, `generate_world_entries`, `/worldbooks/{id}/vibe-fill`, WorldEntry persistence, world prompt insertion
- 공통 소비 경로: `ChatProfile` selection, `PromptService`, `PromptAssembler`, `DynamicStateEngine`, `PostTurnAnalyzer`, next-turn prompt, frontend workflows 및 error UX
- 실행 범위: deterministic in-memory DB/fake provider probe와 기존 테스트만 사용. 실제 유료 Provider 호출은 하지 않았다.

## 3. Excluded and Uninspected Scope

- 사용자 지시대로 `docs/audit/**` 및 `docs/multi_audit/**`의 기존 파일은 읽지 않았다. 본 보고서 파일만 생성한다.
- 실제 Gemini/OpenRouter/LM Studio 응답 품질, 모델의 자연스러운 캐릭터 연기, 주관적인 세계관 품질은 외부 호출 없이 확정할 수 없다.
- 브라우저를 실제로 조작하는 visual/accessibility E2E는 수행하지 않고 정적 JS와 API 계약을 검사했다.
- 프로젝트 외부 사용자 DB, secret 파일, 운영 Provider 상태는 읽지 않았다.

## 4. Evidence Examined

### 문서 및 템플릿

- `spec.md:289-351, 353-361, 783-812, 980-1111, 1844-1877`: VibeSmith pipeline, 3-phase Vibe Fill, 프로필/entry 계약, prompt/identity remediation 계약
- `designs.md:539-675, 814-824`: persona/lorebook/worldbook UI 및 chunk/error/selection 주장
- `DESIGN_DECISIONS.md:322-397, 493-516, 682-694, 960-989`: DD-12/13/14/16/23/32
- `VibeSmith_Dynamic_Persona_Generator_GPTs_Gems.md:18-46, 89-109, 130-167, 438-543, 622-645`: 생성 철학, 동적 관계/기억/일관성 요구
- `implementation_summary.md:113-124, 143-173, 226-230, 291-293`: 파일 책임 및 오래된 Vibe Fill/test 주장
- `audit_roadmap.md:338-375`: P8 Vibe Fill 완료/검증 주장

### 코드 및 테스트

- Persona: `src/chitchat/domain/vibe_fill.py:38-249`, `src/chitchat/domain/vibesmith_persona.py:29-417`, `src/chitchat/api/routes/personas.py:35-328`, `src/chitchat/services/profile_service.py:82-146`, `frontend/js/pages/personas.js:112-484`
- Lore/world: `src/chitchat/domain/vibe_fill.py:252-748`, `src/chitchat/services/vibe_fill_service.py:171-536`, `src/chitchat/api/routes/profiles.py:609-803`, `src/chitchat/services/profile_service.py:148-275`, `src/chitchat/db/models.py:116-213`, `frontend/js/pages/lorebooks.js:266-422`, `frontend/js/pages/worldbooks.js:257-471`
- Runtime: `src/chitchat/services/prompt_service.py:27-206`, `src/chitchat/domain/prompt_assembler.py:24-168`, `src/chitchat/domain/lorebook_matcher.py:22-86`, `src/chitchat/services/dynamic_state_engine.py:59-274`, `src/chitchat/services/post_turn_analyzer.py:86-345`, `src/chitchat/services/chat_service.py:43-81, 288-543`, `src/chitchat/api/routes/chat.py:235-295`
- Tests: `tests/test_vibe_fill.py`, `tests/test_vibe_fill_service.py`, `tests/test_lorebook_matcher.py`, `tests/test_multi_audit_remediation.py`, `tests/test_secret_storage_policy.py`, `tests/test_migrations.py`

### Commands and deterministic results

- `.venv/bin/pytest -q tests/test_vibe_fill.py tests/test_vibe_fill_service.py tests/test_lorebook_matcher.py` → `43 passed` (11 warnings)
- `.venv/bin/pytest -q` → `280 passed` (228 warnings). Passing broad tests did not exercise the route/persistence failure modes below.
- `.venv/bin/pytest --collect-only -q tests/test_vibe_fill.py` → `32 tests collected`; `tests/test_vibe_fill_service.py` → `1 test collected`; this contrasts with the `61` Vibe tests claimed in `audit_roadmap.md:351,368-375` and `implementation_summary.md:291-293`.
- Sparse parser probe (`generation_summary` + `fixed_canon.identity.name` only) → `success=True`, only two top-level keys; `PersonaCard.model_validate()` then failed with `3 validation errors`.
- Malformed parser probe (`fixed_canon=[]` or `identity=None`) → uncaught `AttributeError` rather than a structured parse failure.
- Route probe with `output_language="en"` → captured `generate_persona` args were only `vibe_text`, `provider_profile_id`, and `model_id`; no language argument.
- World parse-failure probe (first chunk valid, second `not-json`) → `{'success': True, 'entries': 1, 'error': '', 'provider_calls': 2}`.
- World category probe → response model keys were `id, worldbook_id, title, content, priority, enabled`; captured save kwargs had no `category`.
- New-session in-memory probe with one selected `ai_1` → `dynamic_state_after_create None`.
- Two-state endpoint probe → both `ai_a` and `ai_b` rows existed, but `/dynamic-state` returned `character_id: ai_a` only.
- Missing-reference prompt probe → `build_succeeded: True`, zero AI/world/lore blocks despite IDs in ChatProfile.
- Disabled-lore probe → `disabled_lore_in_prompt True` during World Vibe generation.
- Persona edit probe with body name `CanonicalName` and source identity name `SourceName` → persisted row/source names differed (`names_equal: False`).
- Distinctive source-section probe → tokens from raw-only Vibe sections were all absent from the runtime prompt (`False` for `BIRTHDAY`, `LIE`, `BASELINE`, `TRIGGER`, `CHECK`, `NOTE`, etc.).

## 5. Findings

### [A03-F001] Persona parser accepts an incomplete, non-typed card

- Area: Phase 1 generation contract, parser, API DTO
- Severity: Major
- Status: Confirmed
- Summary: The Vibe prompt says “9 sections” but its JSON has ten top-level sections (`generation_summary`, `fixed_canon`, `core_dynamic`, `social_model`, `behavior_rules`, `habits`, `emotional_dynamics`, `memory_policy`, `response_rules`, `coherence_report`). The typed `PersonaCard` also requires `id`, `created_at_iso`, and `updated_at_iso`, which the generation prompt does not produce. `parse_vibe_response()` validates only the presence of `generation_summary`, `fixed_canon`, and a truthy name. The route then persists the raw dictionary without constructing or validating `PersonaCard`.
- Evidence:
  - `src/chitchat/domain/vibe_fill.py:38-161` emits the claimed “9-section” schema with ten top-level keys.
  - `src/chitchat/domain/vibe_fill.py:209-247` requires only two sections and `fixed_canon.identity.name`; no section/type/extra-key validation.
  - `src/chitchat/domain/vibesmith_persona.py:374-417` defines required card metadata and all sections.
  - `src/chitchat/api/routes/personas.py:164-210` maps `result.persona_data` directly into an AIPersona row; no `PersonaCard.model_validate()` or generated card ID/timestamps.
  - Deterministic probe accepted only two keys (`success=True`), while `PersonaCard.model_validate()` failed with three missing-field errors; malformed `fixed_canon` raised `AttributeError`.
- Expected Basis: `spec.md:291-304` requires a complete VibeSmith card and coherence pipeline; VibeSmith template `:18-46, 130-167` requires a complete usable living persona; AI audit `IMP-001` requires domain/UI contracts to agree.
- Actual: A partial or wrongly typed provider payload can be stored as if it were a successful card. Provider-generated content is not bounded by the domain card schema.
- Impact: Missing dynamic sections become silent empty/default behavior, while malformed nested payloads can become a 500 path. Downstream Phase 2/3 context and RP behavior cannot rely on a complete card.
- Suggested Action: Define one canonical section count/schema, create the canonical ID/timestamps before validation, validate with a strict `PersonaCard` (or an explicitly versioned source schema), reject missing/wrong/unknown fields, and map failure to a deterministic 422 with no row written.
- Re-audit Method: Feed fixtures missing each section, with wrong nested types, extra keys, oversized values, and valid full-card metadata; assert exact 422/no-row versus validated round-trip success.
- Confidence: High
- Notes: The current remediation makes `AIPersona(ai_)` the runtime identity, but it does not remove the need to validate the preserved source card.

### [A03-F002] VibeSmith sections are mostly opaque or raw-only at runtime

- Area: PersonaCard → canonical AIPersona mapping → lore/world/RP prompt consumer
- Severity: Major
- Status: Confirmed
- Summary: Phase 1 stores a full `source_persona_json`, but the runtime consumer reads only flat AIPersona columns and DynamicState. The mapping is lossy and semantically opaque: fixed identity fields such as birthday, cultural context, current location, and education are raw-only; `skills.secondary_skills/private_interests/things_avoided` are dropped when `main_skills` exists; `habits.body_language` and `habits.everyday`, all `emotional_dynamics`, all `memory_policy`, and all `coherence_report` are raw-only. Core/social/behavior objects are serialized into generic `personality`, `relationships`, or `restrictions` strings, not interpreted as policies. `PersonaCard` and `PersonaCardRepository` have no Vibe route/runtime call site.
- Evidence:
  - `src/chitchat/api/routes/personas.py:174-209` selects only a subset and serializes selected dicts into flat fields; no handling for emotional dynamics, memory policy, coherence, or most fixed fields.
  - `src/chitchat/services/vibe_fill_service.py:171-216` and `src/chitchat/services/prompt_service.py:103-138` reconstruct context only from the flat fields.
  - `src/chitchat/services/dynamic_state_engine.py:221-274` builds a prompt from current state/memories/events only; it never consumes source policy sections.
  - `rg -n "PersonaCard" src/chitchat --glob '*.py'` found only the model/comments/repository, not a route/service consumer.
  - Distinctive-token probe showed raw-only section values absent from the runtime prompt.
- Expected Basis: VibeSmith template `:89-109, 495-543, 622-645` defines behavior as a function of canon, drives, fears, memories, relationship state, context and memory policy; `spec.md:306-314` requires dynamic analysis, memory/state persistence, and next-prompt injection. `spec.md:1846-1850` explicitly archives raw source but does not declare these dynamic sections to be behaviorally disposable.
- Actual: Raw data is retained (an archival positive), but there is no section-level contract saying which fields are archival and no runtime consumer for several material behavior policies.
- Impact: The generated “living” persona does not causally drive the RP in the areas represented by those sections. The system can preserve a rich card while behaving like a smaller flat character sheet.
- Suggested Action: Either (a) add validated, versioned runtime policy fields/blocks and inject them into response/analyzer prompts, or (b) explicitly mark each omitted section as archival in `spec.md`/designs and remove “living/dynamic” claims for those sections. Preserve source and runtime mapping tests.
- Re-audit Method: Use a full-card fixture with unique values in every field; verify the declared runtime fields reach Phase 2/3 prompts, response prompt, analyzer, and next turn, while declared archival-only fields remain intentionally excluded.
- Confidence: High
- Notes: This is not a claim about subjective LLM quality; it is an observable producer-to-consumer mapping gap.

### [A03-F003] Manual persona edit permits duplicated canonical names and stale flat fields

- Area: AIPersona/PersonaCard identity, PUT `/personas/{id}`
- Severity: Major
- Status: Confirmed
- Summary: `PersonaUpdateRequest` receives `name` separately from arbitrary `persona_json`. `update_persona()` writes `AIPersonaRow.name=body.name` while preserving `persona_json.fixed_canon.identity.name` from the body without equality validation. For flat fields, expressions such as `... or existing.age` preserve an old canonical value when the source JSON is cleared. This creates two competing representations of the same generated character.
- Evidence:
  - `src/chitchat/api/routes/personas.py:242-253` validates only name and source JSON byte size.
  - `src/chitchat/api/routes/personas.py:271-307` derives selected flat fields with fallback-to-existing and writes the raw JSON independently.
  - `src/chitchat/services/prompt_service.py:103-138` uses row columns, while `GET /personas/{id}` returns raw source at `src/chitchat/api/routes/personas.py:134-149`.
  - Deterministic update probe persisted `row_name=CanonicalName`, `source_identity_name=SourceName`, `names_equal=False`.
- Expected Basis: `spec.md:1846-1847` fixes one canonical runtime AIPersona ID and separates raw archive; duplicated canon must not diverge. Shared contract calls out duplicated canon/stale IDs.
- Actual: API/UI can show and prompt different names/values for the same `ai_` ID.
- Impact: Phase 2/3 character sheets and RP prompts use stale flat values, while the editor/source shows different values. Renaming or clearing a generated field does not have a single causal result.
- Suggested Action: Derive canonical name from one authority or require equality; update every canonical field exactly (including explicit clears); retain source-only fields separately and validate source identity/version. Add optimistic/concurrency semantics if edits can overlap.
- Re-audit Method: Rename, clear, and edit each mapped field through PUT; compare list/detail/editor, `_build_persona_sheet()`, Chat prompt, and source JSON after every operation.
- Confidence: High

### [A03-F004] Per-request Vibe output language is ignored

- Area: API DTO → VibeFillService → Provider prompt; language UX
- Severity: Major
- Status: Confirmed
- Summary: The persona form sends `output_language`, and `VibeFillRequest` exposes it, but the route never passes it to `generate_persona()`. All three service methods read the process-wide `UserPreferences.vibe_output_language` instead. Lore/world forms do not expose a request language at all.
- Evidence:
  - `src/chitchat/api/routes/personas.py:58-64, 164-169` declares/receives `output_language` but calls the service with only vibe/provider/model.
  - `src/chitchat/services/vibe_fill_service.py:70-75, 110-116, 277-283, 467-472` has no language parameter and uses the global preference.
  - `frontend/js/pages/personas.js:153-157, 208-213` presents and sends a per-form language selection.
  - Settings global fallback is `src/chitchat/config/user_preferences.py:27-36, 75-82`; route probe with `en` captured no language argument.
- Expected Basis: The API DTO/UI contract says the selected output language controls generation; `spec.md:1380` and settings docs define user-visible Vibe output language. Request-level generation should be deterministic for API consumers.
- Actual: Selecting English in the persona modal still uses the global setting (normally Korean), and automation cannot request language per call.
- Impact: Generated persona/lore/world text can be in the wrong language, and tests/retries cannot reproduce a request by its payload alone.
- Suggested Action: Add a validated `Literal["ko", "en"]` argument to all Vibe service methods and use the request value; or remove the per-form DTO/control and document that only global settings apply. Add fake-provider assertions for system prompt language.
- Re-audit Method: Set global preference to `ko`, submit `output_language=en` for each phase, and assert captured system prompts; repeat with invalid language and assert 422.
- Confidence: High

### [A03-F005] Lore/world append relies on an advisory prompt and has no duplicate or atomic-write guard

- Area: Phase 2/3 persistence, duplicate prevention, append semantics
- Severity: Major
- Status: Confirmed
- Summary: Lore Fill includes existing titles/keys only as prompt context; the parser and route do not compare generated output against existing rows. World Fill does not load existing target entries at all. Both routes blindly append every parsed result. There is no title/key/content uniqueness constraint. Each `save_lore_entry()`/`save_world_entry()` calls a repository upsert that commits independently, so a mid-loop storage failure leaves a partially appended set.
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:246-255` builds advisory existing-entry context; `src/chitchat/domain/vibe_fill.py:406-455` normalizes but never deduplicates or caps against existing rows.
  - `src/chitchat/services/vibe_fill_service.py:337-356` only builds lore summaries for World Fill; no target-world existing-entry comparison.
  - `src/chitchat/api/routes/profiles.py:723-744, 784-797` loops and saves every result without dedupe/transaction.
  - `src/chitchat/services/profile_service.py:188-209, 253-271` delegates each save to a repository whose `upsert()` commits per row (`src/chitchat/db/repositories.py:282-287, 346-351`).
  - `src/chitchat/db/models.py:166-178, 200-213` has no uniqueness constraint for entry identity.
  - Duplicate fake-result probe showed the existing title was still returned and route save was invoked for it (`saved_count=1`, `saved_title=Existing`).
- Expected Basis: `DESIGN_DECISIONS.md:346-370` and `spec.md:330-337` require append without data loss and describe duplicate prevention context; shared contract explicitly treats duplicate prevention as a lifecycle invariant.
- Actual: Repeating a request or an LLM that ignores the prompt creates duplicate active entries; a DB failure can leave an incomplete append.
- Impact: Lore activation can inject repeated/conflicting facts, world context grows with redundant canon, and users cannot tell which output was safely committed.
- Suggested Action: Normalize and dedupe by a documented canonical key (title plus normalized activation keys/content policy), enforce DB/service uniqueness, add request/idempotency identity, and append the whole generated batch in one transaction with explicit duplicate/omitted results.
- Re-audit Method: Submit the same deterministic result twice, vary case/whitespace/key order, inject a failure at each save index, and assert one canonical set with full rollback/reporting.
- Confidence: High

### [A03-F006] World chunk failures are returned and rendered as complete success

- Area: Phase 3 chunk orchestration, API response, frontend error UX
- Severity: Major
- Status: Confirmed
- Summary: A provider exception after prior chunks returns `WorldFillResult(success=True, error=...)`; a parse failure merely logs and continues, leaving `error=""` if a later chunk succeeds. The API checks only `result.success`, ignores `result.error`, saves partial entries, and returns a plain list. The UI then displays “N개 엔트리 생성 완료” and a success toast with no failed category/chunk information.
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:447-508` preserves previous entries on call failure and returns success, while `:510-520` logs parse failure without recording a failed chunk.
  - `src/chitchat/services/vibe_fill_service.py:521-536` returns success for any non-empty partial `all_entries`.
  - `src/chitchat/api/routes/profiles.py:770-803` rejects only `not result.success`, ignores `result.error`, and saves every returned entry.
  - `frontend/js/pages/worldbooks.js:423-452` treats the returned list as complete and emits a success toast.
  - Deterministic fake-provider probe (valid chunk then `not-json`) produced `success=True, entries=1, error=''` over two calls.
  - Existing service test `tests/test_vibe_fill_service.py:51-75` checks only progress for one successful chunk; it does not assert partial/error behavior.
- Expected Basis: `DESIGN_DECISIONS.md:374-397` and `designs.md:663-667` allow retaining prior chunks, but a retained partial result must remain visibly and contractually partial; shared contract requires failure behavior and no silent generated-but-missing content.
- Actual: Selected categories can fail while the API/UI claim completion and commit whatever happened to arrive.
- Impact: The connected world can be missing history, rules, or other selected categories without user awareness; later RP treats an incomplete worldbook as canon.
- Suggested Action: Return structured chunk status (`completed`, `failed`, category keys, errors, entries), surface a warning/partial state in the UI, and choose/document an atomic versus explicit partial-commit policy. Do not label partial output complete; add per-chunk retry/idempotency semantics if retry is supported.
- Re-audit Method: Inject provider exception and parse failure at every chunk; assert status/HTTP/UI clearly identifies missing categories and verifies the intended DB commit policy.
- Confidence: High

### [A03-F007] World category provenance is parsed and then discarded

- Area: Phase 3 category input → parser → WorldEntry/API/prompt
- Severity: Major
- Status: Confirmed
- Summary: The world provider output includes `category`; the parser even derives a category from a title prefix, but `WorldEntryRow`, `WorldEntryData`, `WorldEntryResponse`, and the route save call have no category field. Unknown categories are converted to `""` and still accepted. The runtime prompt inserts only `entry.content`, so category/title provenance is not available to the RP or Inspector.
- Evidence:
  - `src/chitchat/domain/vibe_fill.py:693-739` accepts an invalid/unknown category by setting `category=""` and still appending a valid entry.
  - `src/chitchat/api/routes/profiles.py:784-797` saves only title/content/priority; category is not passed.
  - `src/chitchat/db/models.py:200-213` and `src/chitchat/domain/profiles.py:130-151` define no category storage/response field.
  - `src/chitchat/services/prompt_service.py:153-160` creates world blocks from content only.
  - Category probe showed `category` absent from both saved kwargs and API response shape.
- Expected Basis: `spec.md:339-346`, `designs.md:640-666`, and `WORLD_FILL_SYSTEM_PROMPT:521-540` make the ten categories and category-specific generation observable product inputs/outputs. If category is intentionally transient, that must be explicit archival/discard policy.
- Actual: A generated result can lose its selected category and cannot be audited or edited by category; title-prefix compliance is only a provider instruction, not a validator.
- Impact: Category-specific world structure and chunk provenance cannot be trusted, making connected-world consistency and category retry/debugging difficult.
- Suggested Action: Persist/return a validated category (and include it in source/provenance or prompt block metadata), reject categories outside the requested chunk, and enforce/normalize the title prefix; alternatively document category as transient and prove title/content carry equivalent provenance.
- Re-audit Method: Feed valid, missing, unknown, and wrong-chunk categories; assert deterministic rejection or persisted category/source ID through API, DB, prompt snapshot, and UI.
- Confidence: High
- Notes: The v1.2 `WorldEntryData` contract omits category, so the intended policy needs an explicit authority decision even though the current loss is observable.

### [A03-F008] New sessions do not initialize Vibe-derived DynamicState or starting relationship values

- Area: Session creation → DynamicState initialization → first/next prompt
- Severity: Major
- Status: Confirmed
- Summary: `ChatService.create_session()` creates only ChatSession and SceneState. `PostTurnAnalyzer` lazily creates in-memory states only when a turn is analyzed, with `create_initial_state(char_id, session_id)` and no Persona relationship argument; it persists only states that have a `character_updates` result. The numeric `social_model.relationship_state` emitted by Vibe Fill is serialized into an AIPersona text field but never applied to initial DynamicState. `PromptService` adds dynamic blocks only when a row already exists.
- Evidence:
  - `src/chitchat/services/chat_service.py:72-81` creates the session and scene but no DynamicState rows.
  - `src/chitchat/services/post_turn_analyzer.py:107-120, 258-306` lazily creates default state and omits unchanged states from `updated_states`.
  - `src/chitchat/services/dynamic_state_engine.py:69-90` supports an optional initial relationship but defaults to `RelationshipState()`; its caller does not pass the generated relationship state.
  - `src/chitchat/services/prompt_service.py:140-151` consumes only persisted `(character_id, session_id)` rows.
  - In-memory probe created a session with `ai_1` and observed `dynamic_state_after_create None`; a `95/88/77` source relationship versus new-state `30/20/10` probe showed the generated values are not used.
- Expected Basis: `spec.md:306-314` and `:1848-1850` require per-AIPersona live state and next-prompt dynamic continuity; VibeSmith template `:448-478` requires relationship state variables to modulate behavior.
- Actual: First turn and no-change turns have no persisted character state; starting trust/familiarity from generated content silently becomes generic defaults or no dynamic block.
- Impact: The RP does not start from the generated relationship premise and cannot guarantee continuity after an unchanged/failed first analysis.
- Suggested Action: In the same session transaction, initialize one DynamicState per selected enabled AIPersona from a validated source relationship state (or an explicitly documented default), and persist no-change state rows as required by the live-state contract.
- Re-audit Method: Create sessions with one and multiple Vibe-generated personas; assert rows, values, version/turn count, and first/second prompt dynamic blocks before and after no-change/failed analysis.
- Confidence: High

### [A03-F009] Multi-persona DynamicState API and UI expose only the first character

- Area: DynamicState REST consumer and frontend continuity Inspector
- Severity: Major
- Status: Confirmed
- Summary: ChatProfile permits up to five AI personas and PromptService loops all selected IDs, but `GET /sessions/{id}/dynamic-state` calls a singular `get_by_session()` and returns the first row. The frontend renders one `relationship` object and one memory list. There is no deterministic ordering or per-character response envelope.
- Evidence:
  - `src/chitchat/domain/profiles.py:176-188` permits up to five AI persona IDs.
  - `src/chitchat/services/prompt_service.py:140-151` can consume multiple per-character rows.
  - `src/chitchat/api/routes/chat.py:235-295` loads exactly one row using `get_by_session()` and returns one `character_id`.
  - `frontend/js/pages/chat_composer.js:178-238` assumes singular `state.relationship`, `state.memories`, and `state.emotional_state`.
  - Two-row probe stored `ai_a` and `ai_b`, but endpoint returned `character_id: ai_a` only.
- Expected Basis: `spec.md:1846-1850` requires `AIPersona`-keyed DynamicCharacterState for every character; user goal requires every generated character to have a visible/runtime lifecycle.
- Actual: Only whichever row the database returns first is visible in the dynamic-state panel/API; other generated characters’ state is hidden from users even if prompt assembly can include them.
- Impact: Multi-character RP continuity is not practically inspectable and can appear disconnected from actual next-prompt behavior.
- Suggested Action: Return a deterministically ordered array/map keyed by `character_id` with names and state; render one panel per character and add multi-character tests.
- Re-audit Method: Run two- and five-persona sessions, mutate each state, call the endpoint/UI refresh, and assert all IDs/names/values are represented consistently.
- Confidence: High

### [A03-F010] Stale or missing Vibe references are accepted and silently remove context

- Area: Phase 2/3 reference DTOs, ChatProfile selection, prompt consumer
- Severity: Major
- Status: Confirmed
- Summary: Vibe reference ID lists have no existence, enabled-state, duplicate, or bounded-cardinality validation. `_build_persona_sheet()` silently skips missing/disabled personas; `_build_lore_summaries()` returns nothing for missing books. ChatProfile API/service stores arbitrary JSON IDs without checking referenced rows. PromptService then silently skips missing AIPersona rows and proceeds with an otherwise successful prompt.
- Evidence:
  - `src/chitchat/api/routes/profiles.py:674-689` declares unbounded `persona_ids`, `lorebook_ids`, and `category_keys` with no reference validation.
  - `src/chitchat/services/vibe_fill_service.py:183-216, 337-356` skips missing/disabled personas and missing books without an error result.
  - `src/chitchat/api/routes/profiles.py:66-73` and `src/chitchat/services/profile_service.py:328-359` store ChatProfile IDs without existence checks (JSON arrays cannot enforce FKs).
  - `src/chitchat/services/prompt_service.py:105-138` skips missing AI rows rather than rejecting the profile/turn.
  - Missing-reference probe succeeded with zero AI/world/lore blocks.
- Expected Basis: Shared contract explicitly lists stale IDs; `spec.md:674-677, 1846-1847` requires bounded, canonical AIPersona selection and same IDs across profile/runtime; connected Vibe generation must either consume the requested context or explain failure.
- Actual: A successful API response can be generated from no requested character/lore context, and a ChatProfile can run with absent assets.
- Impact: Phase 2/3 output may be unrelated to the user-selected character/world, and a later RP silently loses generated canon.
- Suggested Action: Validate target and reference IDs/enabled state, enforce maximums and duplicate rejection, return a detailed 404/422 for missing IDs, and fail profile/turn startup when required references are stale.
- Re-audit Method: Exercise missing, disabled, duplicate, over-limit, and deleted-after-selection IDs through every Vibe endpoint and ChatProfile/next-prompt path; assert explicit error and no misleading success.
- Confidence: High

### [A03-F011] World generation uses disabled and unbounded lore context

- Area: Phase 3 reference context, stale/unbounded prompt input
- Severity: Major
- Status: Confirmed
- Summary: `_build_lore_summaries()` includes every row in each selected Lorebook regardless of `enabled`, and has no count/byte/token bound. `build_world_prompt()` has no total input cap for persona sheets or lore summaries; only previous titles are limited to 30. Runtime Lore matching correctly filters disabled entries, so World Fill can bake disabled/stale lore into newly generated active world canon even though that lore will not be active in RP.
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:337-356` reads every lore row and never checks `row.enabled` or bounds summaries.
  - `src/chitchat/services/vibe_fill_service.py:396-400` passes all selected summaries into every chunk.
  - `src/chitchat/domain/vibe_fill.py:593-656` bounds `prev_titles` only; persona/lore input is unbounded.
  - `src/chitchat/domain/lorebook_matcher.py:54-63` shows the contrasting runtime behavior that skips disabled entries.
  - Disabled-lore fake-provider probe printed `disabled_lore_in_prompt True`.
- Expected Basis: `spec.md:809-812` and `designs.md:618-624` make `enabled` part of entry behavior; shared contract flags unbounded/stale context. World generation should use the same active-source semantics as RP consumption.
- Actual: Disabled/stale lore names and keys affect provider generation, and large selected books/persona sets can exceed the intended input budget before provider call.
- Impact: New WorldEntries can contradict the active lorebook and become persistent stale canon; provider failures/context truncation become more likely.
- Suggested Action: Filter `enabled` references, bound selected IDs and summary bytes/tokens, record omitted IDs, and use one shared active-context helper for generation and RP. Add a hard pre-provider size check.
- Re-audit Method: Toggle entries enabled/disabled, supply large books/personas, and assert disabled IDs are absent, bounded omissions are reported, and each chunk stays under the documented byte/token cap.
- Confidence: High

### [A03-F012] Vibe key-store and malformed-payload failures bypass the Vibe error contract

- Area: Provider/secret failure and user-facing error UX
- Severity: Minor
- Status: Confirmed
- Summary: In each Vibe service method, `KeyStore.get_key()` is called before the provider `try/except`. `KeyStore.get_key()` can raise `KeyStoreError` for corrupt/unreadable encrypted storage. The routes only translate `result.success=False` to 422, so a raised storage error becomes an unstructured 500 and the frontend shows a generic failure. The sparse/malformed persona parser has a similar uncaught nested-type path (A03-F001).
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:97-108, 264-275, 410-421` calls key storage outside the provider exception block.
  - `src/chitchat/secrets/key_store.py:304-336` documents/raises `KeyStoreError` on storage/decryption failures.
  - `src/chitchat/api/routes/personas.py:171-172` and `src/chitchat/api/routes/profiles.py:720-722, 781-782` handle only returned failure objects.
  - `tests/test_secret_storage_policy.py:285-317` covers a missing key returning an error result, not a corrupt-store exception through each HTTP route.
- Expected Basis: `DESIGN_DECISIONS.md:666-678` and `spec.md:1380-1381` require actionable secret-storage diagnostics; user goal includes error UX.
- Actual: Missing-key and corrupt-store paths have different behavior, and corrupt storage can bypass the documented 422 guidance.
- Impact: Users receive no actionable re-entry/secrets-folder instruction; failed generation is harder to diagnose and retry safely.
- Suggested Action: Catch/normalize `KeyStoreError` in all three Vibe methods or shared service boundary, map it to the documented 422 error, and add route-level corrupt-store tests without exposing secret values.
- Re-audit Method: Inject `KeyStoreError`, unreadable store, wrong provider kind, and missing key for each phase; assert bounded 422 detail and no partial rows.
- Confidence: High

### [A03-F013] Persona generation is auto-persisted despite the documented review/save workflow

- Area: Phase 1 frontend workflow and documentation synchronization
- Severity: Minor
- Status: Confirmed
- Summary: The persona route saves the generated AIPersona before returning the summary, and the frontend only displays a preview/list refresh; there is no discard or explicit Save CTA. `designs.md` still specifies “generated fields fill → user reviews/edits → Save,” unlike the explicit immediate-save decision recorded only for Lorebook in DD-13.
- Evidence:
  - `src/chitchat/api/routes/personas.py:194-210` calls `save_ai_persona()` before returning.
  - `frontend/js/pages/personas.js:206-229` treats the response as already generated/saved and reloads the list; no draft/save action follows.
  - `designs.md:577-585` describes fill, review, edit, and Save as separate steps.
  - `DESIGN_DECISIONS.md:346-370` explicitly documents immediate save for Lorebook, not Persona.
- Expected Basis: `designs.md` is the UI contract under `spec.md:0.1`; users should not be shown a review/save flow that has already committed data.
- Actual: A provider result is committed even if the user intended to inspect/discard it, and the UI/documentation do not state this clearly.
- Impact: Malformed or unwanted generated canon persists and can be selected in later ChatProfiles; user trust and cleanup semantics are unclear.
- Suggested Action: Either implement a draft/confirm/save flow for Persona or update designs/spec to declare immediate save, add explicit delete/undo messaging, and define behavior for failed post-save refresh.
- Re-audit Method: Generate then close/discard/edit without saving; verify documented persistence behavior, list state, and no unintended ChatProfile selection.
- Confidence: High

### [A03-F014] Vibe implementation/test documentation is stale and overstates completed coverage

- Area: Backward document sync, audit/release evidence
- Severity: Minor
- Status: Confirmed
- Summary: Current source has the VibeSmith JSON/flat AIPersona split and ten top-level JSON sections, while `implementation_summary.md`, `designs.md`, model comments, and roadmap still describe Phase 1 as a 14-field implementation and claim 61 Vibe tests/223 total tests. The actual collected Vibe subset is 32 parser tests plus 1 service test. This is a secondary-document drift that can make later auditors treat an untested phase as complete.
- Evidence:
  - `implementation_summary.md:124,226-230,291-293` claims 14-field Vibe implementation, UI Append selection, and 61 Vibe tests/223 total.
  - `designs.md:541-585` retains 14-field persona UI terminology, while `frontend/js/pages/personas.js:250-267` edits the larger raw-section shape.
  - `src/chitchat/db/models.py:116-142` and `src/chitchat/domain/profiles.py:55-81` retain 14-field comments/flat contract beside source JSON.
  - `audit_roadmap.md:348-375` records P8 as complete with 223 tests.
  - Current collection result is 32 + 1 for Vibe-specific files; targeted execution is 43 only when Lore matcher tests are included.
- Expected Basis: AI audit `IMP-004` and `DOC-BACKFILL-001` require secondary docs to identify authority/snapshot and not overstate current verification.
- Actual: A reader can follow obsolete 14-field/preview-append/test-count instructions and infer stronger Vibe coverage than exists.
- Impact: Wrong implementation handoff, false completion claims, and missed regression cases around schema, routes, persistence, and partial chunks.
- Suggested Action: Mark historical sections as snapshots, update current docs to AIPersona/source archive/category/partial semantics, and list deterministic route/service failure tests separately from parser tests.
- Re-audit Method: Search all current Vibe docs/comments for obsolete 14-field/61-test/preview-append claims; reconcile with collected tests and current route behavior.
- Confidence: High

## 6. Uncertainties and Clarifications Needed

- `spec.md:291-314` describes an immutable Markdown PersonaCard, while `spec.md:1846-1847`/DD-32 make `AIPersona(ai_)` canonical and raw source archival. The current route stores JSON in `source_persona_json` but does not write Markdown or a `PersonaCardRow`. The authority must state whether JSON archive replaces Markdown and whether omitted dynamic sections are archive-only.
- The current `WorldEntryData` contract omits `category`, while the World Fill prompt and UI treat category as a generation dimension. Decide whether category is persisted provenance or intentionally transient.
- Provider subjective output quality and “organic” character behavior remain unverified without recorded fixture responses. The observable structural/lifecycle findings above remain valid independent of that limitation.
- DD-14 allows partial chunk retention, but the API/UI contract does not define whether partial output is committed, retryable, or warning-only. This must be fixed before a PASS claim.

## 7. Perspective Decision

**HOLD.** Vibe Fill producer calls and basic parser/prompt paths exist, and Lore activation/World content insertion are conditionally wired. However, the assigned lifecycle is not closed: persona validation/mapping is incomplete, several material VibeSmith sections are runtime-inert, output language is ignored, lore/world append is non-idempotent, world partial failures are reported as complete, world category provenance is discarded, DynamicState is not initialized from generated relationships, and multi-persona state is hidden from the API/UI. The full test suite passing does not remove these untested causal gaps.

