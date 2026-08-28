# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: 1
- Perspective: A01 — 목표·계약·문서·구현·기능 정합성과 유기적 연결
- User Goal: RP 턴의 행위·캐릭터·장면·동적 상태·로어/월드·대화 계층이 양방향 인과로 연결되고, 방향성에 맞는 최소 컨텍스트만 조립되며, 턴 수와 무관한 상한·폐기 규칙으로 연속성을 유지하는지 판정한다.
- Audit Basis: Standard-backed
- Standard Path: /mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md
- Report Contract Path: /home/eunho1/.codex/skills/multi-audit/references/report-contract.md
- Audited Tree: /mnt/Projects_SSD/python/chitchat (현재 working tree 및 미커밋 변경 포함)
- Code Changes: 없음. 지정된 본 보고서만 생성함.

## 2. Assigned Scope

- 문서 권위 및 정합성: spec.md §5, §8, §12, §19.1; designs.md의 Prompt/Turn/Scene 설계; DESIGN_DECISIONS.md의 DD-16·DD-31; implementation_summary.md §12; BUILD_GUIDE.md §12; audit_roadmap.md Phase 13; README.md, CHANGELOG.md, LESSONS_LEARNED.md.
- Python 계층: domain, services, db/repositories, Alembic migration, API chat/personas/profiles, app/engine.
- Frontend 계층: chat.js, chat_session.js, chat_composer.js, chat_profiles.js, prompt_order.js, personas.js.
- 테스트 및 검증: prompt/lore/history 조립, migration/repository/session state, current working tree의 테스트 목록과 v1.2 계약 참조 여부.
- 중점 질문: 선택한 캐릭터와 동적 상태의 동일성, 턴 후 상태가 다음 prompt로 역전파되는지, fixed/history/lore/world/analyzer context가 필요한 부분으로 제한되는지, 상태·결과의 retention/rollback/동시성이 연속성을 보장하는지.

## 3. Excluded and Uninspected Scope

- .git, dependency/cache/build/generated/vendor 트리.
- 외부 Provider 실자격증명 호출, 외부 네트워크 품질, 실제 배포·패키징, 운영 데이터 변경.
- 브라우저 수동 조작 및 실제 브라우저 렌더링 검증.
- 기존 docs/multi_audit/** 및 루트 audit_report_*.md는 읽지 않았다. 배정된 출력 파일은 이 감사에서 새로 작성하는 대상이다.
- live Provider 품질은 mock/adapter 계약과 로컬 코드 증거 범위에서만 판단했다.
- 전체 pytest 단일 실행은 결과가 반환되지 않아 판정에 사용하지 않았다. 결과가 확인된 표적 테스트와 read-only probe만 사용했다.

## 4. Evidence Examined

### 문서

- AI_AUDIT_DOC_STANDARD.md: Required Inputs/Outputs, finding/status/severity, phase gate.
- spec.md: §5.3 동적 페르소나, §7 ID/PromptBlockKind, §8.3 ChatProfile 계약, §12 조립/예산, §19.1 TurnResult/SceneStatePatch 계약·수용 기준.
- designs.md: §9.9 Prompt Inspector, §10.1 채팅 흐름, §12.8 Prompt Order, §18 Turn/Scene Inspector.
- DESIGN_DECISIONS.md: DD-16, DD-31.
- implementation_summary.md: §4 책임표, §5 조립 알고리즘, §12 v1.2 구현 완료 주장.
- BUILD_GUIDE.md: §12 v1.2 검증 가이드.
- audit_roadmap.md: Phase 13 P13-01~P13-12 및 최종 Gate.
- README.md, CHANGELOG.md, LESSONS_LEARNED.md.

### 구현

- src/chitchat/api/app.py
- src/chitchat/api/routes/chat.py, personas.py, profiles.py
- src/chitchat/domain/scene.py, dynamic_state.py, provider_contracts.py, prompt_blocks.py, prompt_assembler.py, lorebook_matcher.py, profiles.py
- src/chitchat/services/chat_service.py, prompt_service.py, dynamic_state_engine.py, post_turn_analyzer.py, profile_service.py
- src/chitchat/db/models.py, repositories.py, engine.py, migrations.py
- alembic/versions/947fb5f9abf0_add_vibesmith_persona_and_dynamic_state_.py
- alembic/versions/a1c6a13881f4_create_scene_states_and_turn_results.py
- frontend/js/pages/chat.js, chat_session.js, chat_composer.js, chat_profiles.js, prompt_order.js, personas.js

### 테스트와 명령

- PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider -q tests/test_prompt_assembler.py tests/test_e2e_acceptance.py
  - 결과: 27 passed, 2 warnings.
- PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider -q tests/test_migrations.py tests/test_repository_crud.py tests/test_session_state_machine.py
  - 결과: 28 passed, 1 warning.
- pytest --collect-only -q -p no:cacheprovider
  - 결과: 232 tests collected.
- rg --files tests 및 v1.2 계약 문자열 검색
  - v1.2 전용 scene/turn/analyzer/UoW 테스트 파일은 확인되지 않았다.
- read-only probes:
  - 빈 PromptOrder 조립: messages=[], blocks=[], total_tokens=0.
  - worldbook 6000자 블록 10개, context_budget 1024: total=15002, blocks=12, history=0.
  - DynamicState memory/event 각 100개 append: validation/저장이 허용됨.
  - 빈 장면에 ghost_character 입장 patch: revision 2로 허용됨.
  - scene_flags/flags_set에 bool true: validation 거부.
  - ai_persona ID를 dynamic_states.character_id로 저장하고 FK ON: IntegrityError.
  - v0.2 컬럼은 있으나 alembic_version이 없는 DB: scene_states/turn_results 미생성.
  - UoW failure injection: _post_turn_process가 ('failed', 1)을 반환하고 turn_results repository 호출 0회.
  - TurnResult가 있는 세션의 ChatService.delete_session: IntegrityError.
  - 동일 character_id/session_id DynamicStateRow 2개 삽입: 2개 commit.
  - oversized 최신 history와 작은 이전 history: 최신은 잘리고 이전 OLD가 선택됨.
  - activation_keys=['']인 LoreEntry: 매칭 결과에 blank entry가 포함됨.

## 5. Findings

### [A01-F001] 캐릭터 엔티티·ID·FK가 PersonaCard와 AIPersona로 분열되어 턴 연결이 끊긴다

- Pass: Implementation Compliance
- Pattern: 양방향 상태/식별자 정합성, orphan surface, source-of-truth drift
- Area: API → Frontend → ChatProfile → PromptService/PostTurnAnalyzer → DB
- Severity: Major
- Status: Confirmed
- Summary: UI와 /personas API는 PersonaCard를 선택·저장하지만 채팅 prompt와 후처리 분석은 AIPersona를 조회한다. DynamicState FK는 다시 PersonaCard를 요구한다.
- Evidence:
  - src/chitchat/api/routes/personas.py:80-98은 /personas에서 persona_cards를 조회하고, :168-185는 pc_ ID의 PersonaCardRow를 저장한다.
  - frontend/js/pages/chat_profiles.js:94-110,173-180은 /personas ID를 ai_persona_ids로 ChatProfile에 저장한다.
  - src/chitchat/services/prompt_service.py:100-135 및 post_turn_analyzer.py:82-101은 ai_personas.get_by_id()로만 해석한다.
  - src/chitchat/db/models.py:302-323, migration 947:38-48은 DynamicStateRow.character_id FK를 persona_cards.id로 정의한다. engine.py:36-43은 운영 FK를 켠다.
  - FK ON probe에서 ai_persona ID로 DynamicStateRow를 삽입하면 IntegrityError FOREIGN KEY constraint failed였다.
- Expected Basis: spec.md §5.3:291-314, §8.3:670-678, DD-16:501-517, C1. 선택 캐릭터·정적 상태·동적 상태는 같은 권위 ID와 영속 경로를 사용해야 한다.
- Actual: VibeSmith UI가 만든 PersonaCard는 prompt에서 누락되고, analyzer가 cp ID로 DynamicState를 저장하려 하면 운영 FK에서 실패한다.
- Impact: 캐릭터 행동, 동적 상태, 장면, Inspector가 같은 대상을 가리킨다는 보장이 없고 후처리도 실패한다.
- Suggested Action: canonical character entity를 하나 승인하고 API, ChatProfile ID, resolver, FK, migration을 일괄 정렬한다. 레거시를 유지하면 명시적 adapter/ID 변환과 무결성 검사를 둔다.
- Re-audit Method: 빈 DB에서 Vibe Fill → /personas → ChatProfile → provider request → post-turn state 저장 → 다음 prompt를 FK ON으로 end-to-end 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 두 테이블이 의도된 전환인지 판정할 권위 문서가 없다.

### [A01-F002] DynamicState는 갱신되지만 생성 prompt에 역전파되지 않는다

- Pass: Implementation Compliance
- Pattern: state-to-prompt reverse flow missing
- Area: DynamicStateEngine → PromptService → PromptAssembler → Provider
- Severity: Major
- Status: Confirmed
- Summary: 관계·감정·기억 갱신과 dynamic prompt block 함수는 있으나 실제 ChatService prompt 경로에서 호출·전달되지 않는다.
- Evidence:
  - spec.md §5.3:306-312, DD-16:511-517은 상태 갱신 후 다음 prompt 주입을 요구한다.
  - src/chitchat/services/dynamic_state_engine.py:189-242에 build_dynamic_prompt_block()이 있으나 production caller는 없다.
  - src/chitchat/services/prompt_service.py:18-34,56-81,169-180은 repos와 SceneState만 사용하며 dynamic_state_text를 assemble_prompt에 전달하지 않는다.
  - src/chitchat/services/chat_service.py:247-256은 PromptService만 호출한다. app.py:104-112의 DSE 주입은 후처리용이다.
- Expected Basis: spec.md §5.3, DD-16, C1/C4. 행동으로 생긴 관계·감정·기억이 다음 캐릭터 행동을 제약해야 한다.
- Actual: PostTurnAnalyzer/UoW가 상태를 갱신해도 다음 provider request에는 static persona, SceneState, world/lore/history/current input만 들어간다.
- Impact: trust/familiarity/emotion/memory가 응답 방향에 영향을 주지 않는 고립된 표시 데이터가 된다.
- Suggested Action: 활성 캐릭터별 state를 권위 row에서 bounded PromptBlock으로 읽고 prompt order/예산/snapshot 계약에 연결한다.
- Re-audit Method: trust/emotion을 갱신한 뒤 다음 provider request와 snapshot에 해당 값 및 state revision이 포함되는지 캡처한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: prompt_assembler의 dynamic_state_text는 호출되지 않는 orphan 인자다.

### [A01-F003] 프론트엔드 PromptOrder가 빈 배열·미지원 kind를 저장하여 현재 사용자 입력을 누락시킨다

- Pass: Implementation Compliance
- Pattern: UI/API contract drift, required-block bypass
- Area: chat_profiles.js → profiles API → PromptService/PromptAssembler
- Severity: Major
- Status: Confirmed
- Summary: 신규 ChatProfile은 prompt_order_json=[]를 보내고, PromptOrder 화면은 backend Literal에 없는 dynamic_state/user_message를 저장한다.
- Evidence:
  - spec.md §12.2:999-1010과 §12.3:1013-1027은 current_input 및 system_base를 포함한 필수 order를 정의한다.
  - src/chitchat/domain/provider_contracts.py:28-37에는 dynamic_state와 user_message가 없다.
  - frontend/js/pages/chat_profiles.js:173-180은 prompt_order_json: '[]'를 고정한다.
  - frontend/js/pages/prompt_order.js:10-18,148-164는 dynamic_state/user_message key를 그대로 저장한다.
  - prompt_service.py:83-87은 기본화/검증 없이 넘기고 prompt_assembler.py:72-92,124-139는 unknown/missing kind를 조용히 무시한다.
  - 빈 order probe 결과는 messages=[], blocks=[], total_tokens=0이었다.
- Expected Basis: spec.md §12.2-§12.3, designs.md §9.10, C2. 최소 prompt에는 현재 사용자 행동과 권위 시스템 지시가 있어야 한다.
- Actual: UI가 만든 프로필도 빈 provider messages를 만들 수 있고, 저장 후 user_message는 무시되어 current_input이 없다.
- Impact: 사용자 행동이 모델에 도달하지 않아 RP 진행 트리거가 끊긴다.
- Suggested Action: 서버/도메인 canonical default order, required/duplicate/unknown 검증을 도입하고 프론트 kind를 단일 계약으로 맞춘다.
- Re-audit Method: 새 프로필 생성부터 provider request까지 system/current input 보존 및 invalid order 4xx를 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: spec §7.2의 구 명칭(lorebook_matches/current_user_message)도 함께 정렬해야 한다.

### [A01-F004] 월드북 fixed context가 예산에서 제외되어 context window를 초과한다

- Pass: Implementation Compliance
- Pattern: context budget enforcement gap
- Area: Worldbook → PromptService → PromptAssembler → Provider
- Severity: Major
- Status: Confirmed
- Summary: 선택된 모든 활성 WorldEntry가 fixed block으로 들어가며 fixed 합계가 available을 초과해도 trim/reject하지 않는다.
- Evidence:
  - spec.md §12.1:990-996은 WORLD_ENTRY_MAX_INSERT_TOKENS=5000을 정의한다.
  - src/chitchat/services/prompt_service.py:137-144는 enabled entry 전부를 wb_blocks에 넣는다.
  - src/chitchat/domain/prompt_assembler.py:68-97은 fixed_tokens만 계산하고 fixed block을 제한하지 않으며 :123-139에서 전부 추가한다.
  - 6000자 world block 10개, context_budget=1024, max_output_tokens=512 probe 결과 budget=1024, total=15002, blocks=12였다.
- Expected Basis: spec.md §12.1/§12.5, implementation_summary.md §5.3, C2/C3. 최종 context는 출력 예약을 포함한 상한 안에 있어야 한다.
- Actual: 월드북 엔트리 수/aggregate token cap이 없고 예산은 history에만 적용된다.
- Impact: 엔트리 증가에 따라 provider rejection, 최신 history/current input 손실이 발생한다.
- Suggested Action: fixed block도 deterministic selector/aggregate 5000 cap을 통과시키고 omitted IDs를 snapshot에 기록한다. 최소 system/current input이 맞지 않으면 실패시킨다.
- Re-audit Method: 작은 capability와 다중 world/lore fixture에서 최종 token ≤ available 및 current input 보존을 assert한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: “always inserted”와 aggregate 5000 상한의 우선순위를 명세에 고정해야 한다.

### [A01-F005] DynamicState memory/event와 후처리 입력에 턴 독립적 retention 상한이 없다

- Pass: Implementation Compliance
- Pattern: unbounded state/context lifetime
- Area: DynamicStateEngine → PostTurnAnalyzer → ZSTD blob/MemoryRow
- Severity: Major
- Status: Confirmed
- Summary: memories/events는 매 턴 append되고 TTL·요약·폐기 규칙이 없다. analyzer는 첫 상태 전체 JSON과 token cap 없는 최근 메시지를 다시 prompt에 넣는다.
- Evidence:
  - src/chitchat/domain/dynamic_state.py:87-109은 제한 없는 memories/events list다.
  - src/chitchat/services/dynamic_state_engine.py:84-140은 append만 한다.
  - src/chitchat/services/post_turn_analyzer.py:124-132는 최근 10개 전체 content를, :316-330은 dynamic_states[0] 전체 JSON을 분석 prompt에 넣는다.
  - dynamic_state_engine.py:228-240의 5 memory/3 event cap은 production prompt가 아닌 표시 helper에만 있다.
  - 100 memory/event append probe가 validation 거부 없이 완료됐다.
- Expected Basis: 사용자 C3/C4, spec §19.1.2/§19.1.7. state/history 입력은 턴 수와 무관한 상한과 폐기 규칙을 가져야 한다.
- Actual: UoW가 full state를 재저장하고 analyzer가 누적 상태를 계속 읽는다.
- Impact: 장기 RP에서 blob/지연/LLM 입력이 성장하며 사장된 이벤트와 감정이 재유입된다.
- Suggested Action: active window, durable summary, resolved/archive 상태와 state/message/analyzer별 hard token cap을 설계한다.
- Re-audit Method: 1/10/100/1000턴 fixture에서 blob과 analyzer prompt가 고정 상한인지, 폐기 항목이 재유입되지 않는지 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 저장 상한과 UI 표시 cap은 서로 다른 계약이어야 한다.

### [A01-F006] TurnResult의 established_facts/unresolved_hooks가 다음 턴 context로 승격되지 않는다

- Pass: Implementation Compliance
- Pattern: append-only result not projected to current state
- Area: PostTurnAnalyzer/UoW → PromptService
- Severity: Major
- Status: Confirmed
- Summary: facts/hooks는 result_json과 Inspector에만 남고 다음 prompt selector가 읽는 bounded projection이 없다.
- Evidence:
  - spec.md §19.1.4:1584-1600과 §19.1.6:1644-1648은 facts/hooks 보존 정책을 정의한다.
  - src/chitchat/db/models.py:373-391, repositories.py:558-569는 result_json으로 저장한다.
  - src/chitchat/services/prompt_service.py:51-81,137-180에는 turn_results 조회가 없다.
  - src/chitchat/api/routes/chat.py:282-318은 message ID 조회 API만 제공한다.
- Expected Basis: DD-31:888-904, C1/C4. 확정 사실과 미해결 훅은 history trim 뒤에도 필요한 범위에서 일관성을 유지해야 한다.
- Actual: patch 없는 턴의 hook/fact는 다음 prompt에서 사라지고, patch 턴도 unresolved_hooks는 SceneState에 보존되지 않는다.
- Impact: 이전 갈등·약속·사실을 잊거나 새 사실로 재생성해 RP 연속성이 깨진다.
- Suggested Action: facts/hooks의 bounded next-context projection, 우선순위, resolved/superseded 수명 규칙을 설계한다.
- Re-audit Method: hook/fact 생성 후 history가 잘린 다음 턴에도 projection이 유지되고 resolved hook이 재유입되지 않는지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: projection 위치는 명세 명확화가 필요하지만 현재 누락은 확인된다.

### [A01-F007] 다중 AI 페르소나의 단일 분석 결과를 모든 캐릭터 상태에 복사한다

- Pass: Implementation Compliance
- Pattern: multi-entity fan-out without attribution
- Area: ChatProfile(ai_persona_ids) → PostTurnAnalyzer → DynamicState
- Severity: Major
- Status: Confirmed
- Summary: 최대 5개 캐릭터를 허용하지만 analyzer는 첫 이름/첫 state만 분석하고 하나의 character_updates를 모든 state에 적용한다.
- Evidence:
  - spec.md §8.3:670-678, domain/profiles.py:158-174는 ai_persona_ids max 5를 허용한다.
  - post_turn_analyzer.py:82-101은 primary_char_name=character_names[0]을 사용한다.
  - 같은 파일 :316-330은 dynamic_states[0]만 JSON에 넣고 :194-237은 모든 state에 같은 update를 적용한다.
  - chat.py:185-242의 dynamic-state API도 first() 하나만 반환한다.
- Expected Basis: C1/C4, DD-31:900, spec §5.3. 한 NPC의 행동이 다른 NPC에게 자동 복제되어서는 안 된다.
- Actual: 한 NPC에 대한 trust/emotion/memory/event 분석이 모든 선택 캐릭터에 복사될 수 있다.
- Impact: 캐릭터별 인과성이 오염되어 다음 응답이 잘못된 관계 상태를 근거로 생성된다.
- Suggested Action: character_id별 분석 결과 배열과 대화 attribution을 계약화하고 복수 상태 UI/API를 명시한다.
- Re-audit Method: 두 캐릭터 fixture에서 한 NPC만 언급한 턴 후 다른 state가 byte-for-byte 불변인지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 단일 NPC만 지원한다면 max 5와 다중 선택 UI를 제거하거나 명세를 변경해야 한다.

### [A01-F008] 새 세션의 SceneState 생명주기와 character reference 검증이 보장되지 않는다

- Pass: Implementation Compliance
- Pattern: lifecycle initialization and reference resolver gap
- Area: ChatService session creation → SceneState API/Analyzer
- Severity: Major
- Status: Confirmed
- Summary: 세션 생성 시 SceneState를 만들지 않고, patch 적용기에 ChatProfile reference resolver가 없어 유령 character ID를 허용한다.
- Evidence:
  - spec.md §19.1.3:1524-1532의 TR-D07과 §19.1.5:1631-1638의 invalid character 거부가 요구된다.
  - src/chitchat/services/chat_service.py:62-70의 create_session은 chat_sessions.upsert만 호출한다.
  - src/chitchat/services/post_turn_analyzer.py:49-77은 첫 후처리 때 별도 upsert로 늦게 생성한다.
  - src/chitchat/api/routes/chat.py:245-279은 row가 없으면 404이고 chat_session.js:83-86은 세션 선택 직후 refresh한다.
  - src/chitchat/domain/scene.py:72-106은 현재 set만 검사하며 허용 persona를 조회하지 않는다. ghost_character probe가 revision 2로 허용됐다.
- Expected Basis: TR-D07, TR-SC01, §19.1.5, C1.
- Actual: 첫 assistant 전 SceneState가 없고 arbitrary ID가 present_character_ids에 저장될 수 있다.
- Impact: Scene Inspector/prompt가 404 또는 실제 persona와 무관한 인물을 표시·지시한다.
- Suggested Action: 세션 생성 transaction에서 기본 SceneState를 만들고 patch resolver로 ChatProfile persona ID를 검증한다.
- Re-audit Method: 세션 직후 revision 1 row/API, invalid patch atomic reject, 첫 provider failure 후 state 보존을 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 기존 세션 migration backfill은 신규 세션 lifecycle을 대체하지 않는다.

### [A01-F009] 허용된 bool scene flag가 도메인 검증에서 거부된다

- Pass: Implementation Compliance
- Pattern: domain contract/sample mismatch
- Area: SceneState/SceneStatePatch → TurnResult
- Severity: Major
- Status: Confirmed
- Summary: PrimitiveFlag는 bool을 허용하고 sample도 true를 사용하지만 strict validator가 bool 자체를 거부한다.
- Evidence:
  - spec.md §19.1.4:1542-1556, :1607-1609와 §19.1.10:1749-1770은 bool flag를 허용한다.
  - domain/scene.py:35-46의 isinstance(value, int) and isinstance(value, bool) 조건이 bool에서 참이 되어 오류를 낸다.
  - SceneState(scene_flags={last_train_suspended: True})와 SceneStatePatch(flags_set={last_train_suspended: True}) 모두 validation 거부 probe였다.
  - post_turn_analyzer.py:188-192는 patch 예외를 전체 분석 실패로 전환한다.
- Expected Basis: §19.1.4/§19.1.10, TR-SC03/TR-SC06, C1/C4.
- Actual: 흔한 boolean 사건 flag가 applied가 되지 않는다.
- Impact: 장면 사건/규칙이 다음 턴에 반영되지 않고 failed 결과가 된다.
- Suggested Action: bool/int strict validation을 계약대로 고치고 true/false round-trip fixture를 추가한다.
- Re-audit Method: bool/int/string flag의 model→patch→UoW→next prompt를 FK ON에서 검증한다.
- Owner: Coder
- Confidence: High
- Notes: 코드 주석의 의도와 실제 조건이 충돌하는 구현 오류다.

### [A01-F010] PostTurn UoW 실패 시 failed TurnResult를 기록하지 않고 revision을 1로 보고한다

- Pass: Implementation Compliance
- Pattern: failure normalization/commit boundary gap
- Area: ChatService → PostTurnAnalyzer → UoW → WebSocket
- Severity: Major
- Status: Confirmed
- Summary: analyzer 실패 결과는 만들지만 UoW 저장 실패 시 ChatService가 결과를 버리고 ('failed', 1)만 반환한다.
- Evidence:
  - spec.md §19.1.7:1652-1667과 DD-31:896-904는 assistant 보존, failed TurnResult 저장, Scene 불변을 요구한다.
  - chat_service.py:287-305에서 assistant를 먼저 저장하고 :349-365에서 UoW를 호출한다.
  - 같은 파일 :380-383은 예외를 잡아 저장 없이 return "failed", 1을 한다.
  - failure injection 결과 returned=('failed', 1), apply_calls=1, turn_result_repo_calls=[]였다.
  - start_stream :299-312는 이 잘못된 revision을 done payload로 전송한다.
- Expected Basis: TR-D04/TR-D05, §19.1.7, C4/C5.
- Actual: FK/UoW 오류 뒤 assistant만 남고 TurnResult가 없으며 scene_revision=1로 오염될 수 있다.
- Impact: Inspector와 다음 턴이 실패 원인·revision을 복구할 수 없고 동일 assistant에 대한 권위 결과가 없다.
- Suggested Action: 실패 결과 보존 경계를 분리해 정의하고 실제 row revision을 반환한다. 저장 실패 자체의 rollback/재처리 정책을 명시한다.
- Re-audit Method: timeout, invalid JSON, FK failure, revision conflict 각각에서 assistant 1개·failed result 1개·Scene 불변·정확한 done revision을 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: F001의 FK 오류가 이 경로를 유발할 수 있으나 failure handling 자체가 독립 결함이다.

### [A01-F011] v0.2/partial DB migration이 head stamp로 v1.2 테이블을 건너뛴다

- Pass: Implementation Compliance
- Pattern: migration authority/backfill gap
- Area: Existing DB → run_migrations → Scene/Turn persistence
- Severity: Major
- Status: Confirmed
- Summary: v0.2 columns가 있고 alembic_version이 없는 DB를 head로 직접 stamp해 a1c6 migration/backfill을 건너뛴다.
- Evidence:
  - src/chitchat/db/migrations.py:68-74는 ai_personas와 v0.2 columns가 있으면 stamp_target='head'를 선택하고 :81-96에서 stamp 후 upgrade한다.
  - alembic/versions/a1c6a13881f4_create_scene_states_and_turn_results.py:21-52가 tables를 만들고 :54-104가 기존 sessions를 backfill하는 단계다.
  - v0.2 ai_personas/lorebooks/worldbooks 임시 DB probe 결과 has_alembic_version=True, has_scene_states=False, has_turn_results=False였다.
  - BUILD_GUIDE.md:389-395는 backfill/partial 검증을 요구하지만 tests/test_migrations.py:129-177은 alembic_version만 확인한다.
- Expected Basis: TR-D08, BUILD_GUIDE §12.4, TR-SC01/TR-SC12, C1/C5.
- Actual: 기존 DB가 startup 후 v1.2 state tables 없이 남아 PostTurnAnalyzer 조회가 실패할 수 있다.
- Impact: 장기 RP 세션이 상태 저장·context continuity를 얻지 못한다.
- Suggested Action: head stamp 전 필수 schema 존재를 확인하고, v1.2 tables가 없으면 a1c6 upgrade/backfill을 수행한다.
- Re-audit Method: v0.1, v0.2 no-version, partial, alembic 947 DB별 tables/backfill 결과를 inspect한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 운영 DB가 아닌 임시 fixture만 사용했다.

### [A01-F012] v1.2 구현 완료/전체 테스트 문서 주장이 실제 파일·테스트와 충돌한다

- Pass: Implementation Compliance
- Pattern: reverse documentation recovery, phase gate drift
- Area: spec/DD/design/implementation summary/roadmap/build docs ↔ current tree
- Severity: Major
- Status: Confirmed
- Summary: 문서는 v1.2 완료/전체 테스트 통과라지만 roadmap P13 acceptance는 미체크이고 핵심 파일·테스트가 현재 tree와 다르다.
- Evidence:
  - spec.md:1487-1495, DESIGN_DECISIONS.md:878-903, designs.md:1314-1320은 완료를 주장한다.
  - implementation_summary.md:395-449은 TurnAnalyzer, SceneStateService, PostTurnProcessor, domain/scene_state.py, domain/turn_result.py를 완료 파일로 열거하지만 실제 구현은 scene.py/post_turn_analyzer.py다.
  - audit_roadmap.md:638-744,789-792의 P13 checkbox는 [ ]인데 :824-826은 PASS/232건 100%을 선언한다.
  - BUILD_GUIDE.md:337-340은 v1.2를 계획 전용으로 말하고 :431-440 checklist도 [ ]이다.
  - tests 목록에 v1.2 dedicated test가 없고, 확인된 표적 실행은 55건뿐이었다. collection은 232건이었다.
- Expected Basis: AI_AUDIT_DOC_STANDARD §2/§5/§9, spec §19.1:1493-1495, audit_roadmap Phase 13 Gate :813-822.
- Actual: 계획/완료/PASS가 동시 존재하고 C1-C5 핵심 경계를 증명하는 테스트가 없다.
- Impact: authority와 release gate를 오판하게 하며 잘못된 PASS 주장이 후속 작업을 오염시킨다.
- Suggested Action: 문서 상태와 실제 파일 책임표를 정렬하고 TR-SC01~12/C1-C5 deterministic fixture를 연결하기 전 Phase 13 PASS를 철회한다.
- Re-audit Method: 같은 tree에서 문서 cross-reference, 파일 책임표, v1.2 tests, migration/UoW/provider request 증거를 재실행한다.
- Owner: Architect / Auditor
- Confidence: High
- Notes: 이번 turn에서는 문서를 수정하지 않았다.

### [A01-F013] 빈/공백 activation key가 모든 대화에 로어를 주입한다

- Pass: Implementation Compliance
- Pattern: selector relevance predicate gap
- Area: LoreEntry validation → LorebookMatcher → PromptService
- Severity: Major
- Status: Confirmed
- Summary: matcher가 key strip/non-empty를 검사하지 않아 빈 문자열 key가 모든 검색 텍스트와 일치한다.
- Evidence:
  - spec.md §12.4:1047-1050은 key.casefold().strip()이 비어 있지 않을 때만 매칭한다.
  - domain/profiles.py:86-99과 api/routes/profiles.py:104-111은 key 원소별 non-empty 검증이 없다.
  - domain/lorebook_matcher.py:54-63은 key.casefold()를 그대로 in에 사용한다.
  - activation_keys=[''] probe가 unrelated input에서도 blank entry를 반환했다.
- Expected Basis: spec §12.4, C2. 현재 행동과 관련된 lore만 선택되어야 한다.
- Actual: 빈/공백 key가 priority와 12/3000 예산을 차지한다.
- Impact: 무관·사장 lore가 계속 재유입되어 관련 context를 밀어낸다.
- Suggested Action: 저장·매칭 양쪽에서 trim/non-empty/중복을 검증하고 제외 ID를 기록한다.
- Re-audit Method: empty/whitespace/duplicate key와 budget fixture에서 unrelated=0 및 deterministic selection을 확인한다.
- Owner: Coder
- Confidence: High
- Notes: max cap은 잘못된 selector를 해결하지 않는다.

### [A01-F014] history budget 초과 시 최신 메시지를 건너뛰고 오래된 메시지를 다시 끌어온다

- Pass: Implementation Compliance
- Pattern: recency/continuity algorithm drift
- Area: PromptAssembler chat_history
- Severity: Minor
- Status: Confirmed
- Summary: spec은 초과 시 break하여 최신 연속 구간을 선택하지만 구현은 continue하여 더 오래된 메시지를 계속 선택한다.
- Evidence:
  - spec.md §12.5:1078-1089은 reversed 순회에서 초과 시 break를 명시한다.
  - domain/prompt_assembler.py:104-121은 초과 시 continue한다.
  - oversized 최신 메시지와 작은 이전 메시지 probe에서 최신은 잘리고 이전 OLD가 history에 들어갔다.
- Expected Basis: spec §12.5, C2/C4.
- Actual: 최신 user/assistant 원인이 끊긴 채 stale history가 재유입될 수 있다.
- Impact: bounded history라도 방향성과 연속성이 약화된다.
- Suggested Action: newest contiguous window/role-pair 정책과 oversized message 처리 규칙을 확정한다.
- Re-audit Method: oversized latest, duplicate content, odd/even role fixture에서 최신 pair와 truncated IDs를 검증한다.
- Owner: Coder
- Confidence: High
- Notes: fixed token overflow 자체는 F004에서 다룬다.

### [A01-F015] DynamicStateRow에 character/session 복합 unique가 없어 상태 source가 중복될 수 있다

- Pass: Debug / Engineering Quality
- Pattern: state identity/concurrency integrity gap
- Area: DynamicState persistence
- Severity: Major
- Status: Confirmed
- Summary: 캐릭터·세션당 하나의 상태를 전제하지만 DB에 복합 unique가 없고 조회/UoW가 first()만 선택한다.
- Evidence:
  - domain/dynamic_state.py:70-75는 PersonaCard+ChatSession 하나의 상태를 설명한다.
  - db/models.py:302-328 및 migration 947:38-51은 non-unique index만 둔다.
  - repositories.py:659-676,592-597은 중복 시 first()를 사용한다.
  - FK를 만족하는 fixture에서 같은 character/session row 2개가 commit됐다.
- Expected Basis: DD-16, C1/C5. 단일 권위 state와 deterministic concurrency가 필요하다.
- Actual: concurrent/misconfigured insertion 후 어느 감정/기억이 기준인지 nondeterministic하다.
- Impact: stale state가 분석·표시에 사용되고 bounded context를 적용해도 source가 갈라진다.
- Suggested Action: 복합 unique, version 조건부 upsert, legacy duplicate repair, 복수 캐릭터 조회 계약을 둔다.
- Re-audit Method: concurrent post-turn fixture에서 한 row만 남고 conflict가 rollback되는지 확인한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 기존 tests는 FK OFF와 단일 상태만 사용한다.

### [A01-F016] TurnResult/DynamicState가 존재한 세션을 정상적으로 삭제할 수 없다

- Pass: Debug / Engineering Quality
- Pattern: lifecycle cleanup / foreign-key cascade mismatch
- Area: ChatService.delete_session → chat_messages/turn_results/dynamic_states
- Severity: Major
- Status: Confirmed
- Summary: 메시지를 먼저 삭제하지만 TurnResult message FK와 DynamicState session FK에 cascade가 없어 상태가 있는 세션 cleanup이 FK에서 막힌다.
- Evidence:
  - chat_service.py:89-95는 chat_messages.delete_by_session 후 chat_sessions.delete_by_id를 호출한다.
  - db/models.py:311-316의 DynamicState session FK와 :381-386의 TurnResult message FKs에는 ondelete cascade가 없다.
  - db/engine.py:36-43은 FK ON이다.
  - TurnResult fixture에서 delete_session probe가 IntegrityError FOREIGN KEY constraint failed였다.
- Expected Basis: spec §19.1.8 session cascade, 사용자 C3, C5.
- Actual: 상태가 한 번 생긴 장기 세션에서 stale history/state 폐기가 실패할 수 있다.
- Impact: 삭제/보관 상태와 실제 rows가 불일치하고 오래된 context를 회수할 수 없다.
- Suggested Action: child deletion 순서 또는 일관된 cascade/relationship을 transaction으로 정의하고 전체 cleanup fixture를 추가한다.
- Re-audit Method: state 없는/Scene만/TurnResult+DynamicState 세션의 delete와 rollback을 FK ON에서 검증한다.
- Owner: Architect / Coder
- Confidence: High
- Notes: 운영 데이터가 아닌 임시 ORM fixture만 사용했다.

### [A01-F017] assistant 완료 시 실제 사용자 메시지 ID를 보존하지 않아 동시 턴이 섞일 수 있다

- Pass: Debug / Engineering Quality
- Pattern: turn identity/concurrency race
- Area: WebSocket → ChatService.start_stream → PostTurnAnalyzer/UoW
- Severity: Major
- Status: Probable
- Summary: 입력 시 저장한 user ID를 보존하지 않고 assistant 저장 후 msgs[-2]를 이번 사용자 메시지로 가정한다.
- Evidence:
  - chat_service.py:236-240은 history만 읽고, :287-297은 assistant 후 다시 읽어 msgs[-2]를 user_msg로 선택한다.
  - 같은 클래스 :58의 _current_task는 선언만 있고 session lock/assignment가 없다.
  - chat.py:364-431은 session_id만 가진 per-WebSocket task를 만든다.
  - repositories.py:559-568은 message session/role/order 일치를 검증하지 않는다.
- Expected Basis: C1/C5, spec §19.1.4/§19.1.8. assistant result는 자신을 생성한 user action에 귀속되어야 한다.
- Actual: 여러 연결/동시 stream에서 다른 turn의 ID·내용이 결합될 수 있다.
- Impact: facts/commitments와 Scene/Dynamic 변화가 다른 행동에 영구 귀속된다.
- Suggested Action: send 시 user_message_id를 stream context에 전달하고 session lock/idempotency 및 UoW identity 검증을 둔다.
- Re-audit Method: fake adapter와 asyncio barrier로 동시 입력 후 각 assistant result의 user ID/text 일치를 검증한다.
- Owner: Architect / Coder
- Confidence: Medium-High
- Notes: 외부 Provider 없이 재현 가능하며 경쟁 테스트는 없다.

## 6. Uncertainties and Clarifications Needed

- Canonical character entity를 PersonaCard로 할지 AIPersona로 할지 합의가 없다. 이 선택은 F001, F007, F008의 선행 조건이다.
- established_facts/unresolved_hooks의 bounded next-context projection 위치·수명·해결 규칙이 §19.1에 없다. 누락 자체는 C4 위반이다.
- 월드북 5000토큰 상한이 aggregate인지 entry당인지 문맥이 혼재한다. implementation_summary.md §5.3/§12.4를 근거로 aggregate로 판정했다.
- 단일 primary NPC만 지원하려면 ChatProfile max 5 및 다중 선택 UI를 폐기하거나 복수 캐릭터 계약을 명시해야 한다.
- 전체 pytest와 브라우저 수동 결과는 확정하지 않았다. 외부 Provider 없이도 위 구조적 finding은 재현된다.

## 7. Perspective Decision

- Decision: HOLD — A01 perspective
- Rationale:
  - 캐릭터 identity/FK와 DynamicState 역전파가 끊겨 있고(F001/F002), 신규 UI prompt가 사용자 입력을 보장하지 않는다(F003).
  - fixed world와 누적 dynamic/analyzer 입력이 C2/C3 상한을 보장하지 않는다(F004/F005).
  - facts/hooks, multi-character state, SceneState lifecycle/flag가 동일 권위 상태로 연결되지 않는다(F006-F009).
  - UoW 실패·migration·cleanup·동시성에서 장기 RP의 복원 가능한 인과 기록이 보장되지 않는다(F010-F017).
  - 따라서 A01 관점에서 PASS 계열 판정 근거가 없고 구조 재작업·계약/테스트 정렬 후 재감사가 필요하다.
- Required before re-audit:
  - canonical character/state identity와 prompt block/order 계약 확정.
  - fixed/history/lore/world/dynamic/analyzer context의 상한·수명·폐기·projection 규칙 확정.
  - SceneState 생성/patch resolver/bool flag, TurnResult 실패·동시성·migration·cleanup 회귀 테스트 추가.
  - 완료 문서와 roadmap gate를 실제 파일·명령 결과에 맞게 복구.
