# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: 2026-08-28
- Perspective: A02 — 컨텍스트 생명주기·성능·연속성
- User Goal: RP 턴의 행위·캐릭터·장면·동적 상태·로어/월드·대화 계층을 양방향으로 연결하고, 방향에 맞는 최소 컨텍스트를 조립하며, 턴 수와 무관한 상한·폐기 규칙으로 폭주를 막으면서 연속성을 보장한다.
- Audit Basis: Standard-backed
- Standard Path: /mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md
- Report Contract: /home/eunho1/.codex/skills/multi-audit/references/report-contract.md
- 대상 상태: 현재 working tree (미커밋 변경 포함)

## 2. Assigned Scope

다음 경로를 PromptService → PromptAssembler → ChatService → LorebookMatcher → DynamicStateEngine → PostTurnAnalyzer → SceneState → repository query 순서로 추적했다.

- 프롬프트 조립: src/chitchat/services/prompt_service.py, src/chitchat/domain/prompt_assembler.py, src/chitchat/domain/lorebook_matcher.py
- 턴 실행/후처리: src/chitchat/services/chat_service.py, src/chitchat/services/post_turn_analyzer.py, src/chitchat/services/dynamic_state_engine.py
- 상태 계약/저장: src/chitchat/domain/dynamic_state.py, src/chitchat/domain/scene.py, src/chitchat/db/models.py, src/chitchat/db/repositories.py
- API/UI 연결: src/chitchat/api/routes/chat.py, src/chitchat/api/app.py, frontend/js/pages/chat.js, frontend/js/pages/chat_composer.js, frontend/js/pages/chat_session.js, frontend/js/pages/chat_profiles.js, frontend/js/pages/prompt_order.js
- 마이그레이션/검증: alembic/versions/a1c6a13881f4_create_scene_states_and_turn_results.py, src/chitchat/db/migrations.py, tests 관련 파일
- 기준 문서: spec.md, designs.md, implementation_summary.md, DESIGN_DECISIONS.md, audit_roadmap.md, BUILD_GUIDE.md, README.md, CHANGELOG.md

판정 기준은 공통 계약의 C1(인과 전파), C2(권위 상태 기반 선별), C3(턴 독립 상한·폐기), C4(압축 후 일관성), C5(트랜잭션·동시성·결정적 회귀)로 적용했다. 모든 구조 변경은 아래 finding의 Suggested Action에만 기록했으며 소스·테스트·설정·제품 문서는 수정하지 않았다.

## 3. Excluded and Uninspected Scope

- .git, dependency/cache/build/generated/vendor 트리
- 외부 Provider 실자격증명 호출 및 Provider 품질 자체
- 실제 배포·패키징, 브라우저 수동 조작, 운영 데이터 변경
- docs/multi_audit/**의 기존 보고서와 루트 audit_report_*.md는 읽지 않았다.
- 전체 테스트 명령은 232개 수집 후 tests/test_cors.py에서 진행이 멈춰 제한된 시간 안에 중단했다. 따라서 전체 스위트의 완료 판정은 하지 않았다.
- DB·파일에 대한 영구 변경은 수행하지 않았고, 런타임 검증은 인메모리 또는 임시 디렉터리의 read-only 성격의 fixture/probe로 한정했다.
- 외부 호출을 포함하는 실제 WebSocket Provider 스트리밍 품질은 검증하지 않았다.

## 4. Evidence Examined

### 기준 문서 및 핵심 구현

| 대상 | 확인 내용 |
|---|---|
| spec.md:979-1090 | 프롬프트 블록, 최근 8개 로어 스캔, 3000 토큰 로어 예산, 5000 토큰 월드 예산, 출력 예약, 히스토리 절단 알고리즘 |
| spec.md:1497-1532 | v1.2 목표, 최신 SceneState, 단일 상태 행, assistant 선저장·후처리 정책 |
| spec.md:1650-1703 | applied/no_change/failed 상태, 실패 시 TurnResult, 단일 DB transaction 계약 |
| spec.md:1806-1827 | TR-SC01~TR-SC12 및 구현 경계 |
| designs.md:383-406, 1021-1069, 1375-1463 | 예산 Inspector, PromptOrder, 현재 Scene/Turn Inspector 및 UI 데이터 연결 |
| implementation_summary.md:395-490 | v1.2 구현 완료 주장, 동적 상태·Scene·TurnResult 흐름, 최근 이벤트 상한 주장 |
| DESIGN_DECISIONS.md:493-517, 549-574, 878-955 | PersonaCard/DynamicState 분리, 매 턴 동적 주입, TurnResult/SceneState transaction 결정 |
| audit_roadmap.md:581-826 | P13 의존성, acceptance, revision conditional update, 테스트 및 최종 PASS 주장 |

### 호출·저장 경로

- prompt_service.py:24-189 — 프로필/월드/로어/Scene 조회와 assemble_prompt 호출
- prompt_assembler.py:24-194 — 고정 블록 우선, 히스토리 예산 절단, total_tokens 계산
- lorebook_matcher.py:22-84 — 최근 메시지 스캔과 keyword 후보 선별
- chat_service.py:62-70, 183-326, 334-383 — 세션·메시지·스트리밍·후처리 순서
- dynamic_state.py:21-114, dynamic_state_engine.py:84-242 — 무제한 상태 배열과 recent 출력 helper
- post_turn_analyzer.py:34-239, 248-453 — Scene/Dynamic 조회, 후처리 분석 prompt, 상태 후보 생성
- models.py:302-395, repositories.py:414-430, 521-739 — blob/FK/unique/index, all-message query, UoW
- migrations.py:62-97, a1c6...py:23-103 — legacy/partial stamp 및 Scene/Turn migration
- personas.py:132-184, chat_profiles.js:93-181 — PersonaCard 생성과 ChatProfile 선택 경로

### 실행 명령 및 결과

1. PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider tests/test_prompt_assembler.py tests/test_lorebook_matcher.py tests/test_e2e_acceptance.py
   - 결과: 37 passed, 2 warnings (1.99s).
2. PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider
   - 결과: 232 items 수집 후 tests/test_cors.py에서 진행이 멈추어 중단. 전체 PASS로 해석하지 않음.
3. 인메모리 PromptService probe
   - dynamic_states 조회를 실패시키는 fake repository와 동적 상태가 존재한다는 fixture를 사용했으나 결과 blocks에 동적 상태 marker가 없었다.
   - 결과: contains_dynamic_marker=False, block_kinds=['system_base', 'ai_persona', 'current_input'].
4. 실제 SQLite foreign_keys=ON 인메모리 UoW probe
   - ChatProfile의 ai_x 캐릭터와 DynamicStateRow.character_id=ai_x를 적용.
   - 결과: sqlite3.IntegrityError FOREIGN KEY constraint failed; rollback 후 turn_results=0, dynamic_states=0.
5. 동적 상태 분석 prompt 증가 probe
   - 기억 0개와 100개를 각각 PostTurnAnalyzer._build_prompt에 넣음.
   - 결과: prompt chars 3,392 → 35,394, state memories=100.
6. 예산 probe
   - context budget=1,000, 고정 world block=5,000 tokens, history 1개.
   - 결과: budget=1000, total=5002, history_count=0, truncated=1.
7. history bookkeeping probe
   - N=10/100/1000의 100-token 메시지를 넣음.
   - 결과: truncated_history_message_ids 길이 10/100/1000, total_tokens는 각 2.
8. 빈 activation key probe
   - activation_keys=['']인 활성 엔트리와 unrelated text를 매칭.
   - 결과: 빈 키 엔트리가 반환됨.
9. Scene 생성 probe
   - ChatService.create_session 직후 SceneStateRepository 조회.
   - 결과: scene_row_exists=False.
10. partial migration probe
   - v0.2 컬럼이 있는 ai_personas와 chat_sessions만 가진 임시 DB에 run_migrations 실행.
   - 결과: stamped_head=True, scene_states_present=False, turn_results_present=False.
11. PromptOrder probe
   - prompt_order_json=[]는 blocks/messages가 빈 배열이 되었고, 문자열 배열 ['system_base','current_input']은 TypeError를 발생시켰다.
   - spec 이름 current_user_message를 직접 넣으면 current message가 결과에서 사라졌다.
12. tests 파일 존재 probe
   - tests/test_scene_state.py, test_turn_result.py, test_scene_state_service.py, test_turn_analyzer.py, test_post_turn_transaction.py가 모두 MISSING이었다.

## 5. Findings

### [A02-F001] 동적 상태가 실제 생성 프롬프트에 연결되지 않음

- Pattern: IMP-001 / ARCH-001
- Area: PromptService ↔ DynamicStateEngine ↔ PromptAssembler
- Severity: Major
- Status: Confirmed
- Summary: 후처리에서 DynamicCharacterState를 만들고 갱신하는 경로는 있으나 다음 RP 응답을 생성하는 PromptService가 그 상태를 조회·요약·전달하지 않는다.
- Evidence:
  - src/chitchat/services/prompt_service.py:24-34의 build_prompt 인자는 dynamic state가 없고, :56-81은 SceneState만 읽어 scene_text를 만든다.
  - src/chitchat/services/prompt_service.py:169-180의 assemble_prompt 호출에 dynamic_state_text가 전달되지 않는다.
  - src/chitchat/domain/prompt_assembler.py:36-38, 81-83에는 optional dynamic_state_text 지원이 있으나 src 전체 호출 검색에서 실제 caller가 없다.
  - src/chitchat/services/dynamic_state_engine.py:189-242는 최근 기억 5개·이벤트 3개를 줄이는 helper를 제공하지만 호출되지 않는다.
  - read-only probe 결과 contains_dynamic_marker=False였다.
  - 기대 문서인 spec.md:306-312, DESIGN_DECISIONS.md:513-517, 557-574는 매 AI 응답 후 상태를 다음 프롬프트에 주입한다고 명시한다.
- Expected Basis: 사용자 목표 C1/C4, spec.md:306-312 및 §19.1.1 1503-1508, DD-16/DD-18의 현재 동적 상태 주입 결정
- Actual: 관계·감정·기억 변화가 저장되더라도 생성 요청에는 정적 AI persona와 SceneState만 포함된다. 상태 업데이트가 RP 행동을 역영향하지 못한다.
- Impact: 캐릭터 행동과 관계 변화가 분리되어 살아있는 RP의 양방향 인과가 끊긴다. 상태가 저장된다는 UI 사실은 생성 품질로 이어지지 않는다.
- Suggested Action: ChatProfile의 권위 있는 캐릭터 목록을 기준으로 DynamicState를 조회하고, 현재 입력·장면과 관련된 최신 요약만 PromptAssembler의 별도 계약으로 전달한다. 상태 업데이트가 다음 턴 생성에 실제 반영되는 단일·다중 캐릭터 fixture를 추가한다.
- Re-audit Method: 상태에서 trust/emotion/memory를 서로 다른 값으로 설정한 뒤 생성 요청을 고정 fixture로 조립하여 관련 값이 포함되고 비관련 전체 로그는 포함되지 않는지 확인한다. 두 캐릭터의 상태가 각각 분리되는지 함께 검증한다.
- Confidence: High
- Notes: PromptAssembler에 helper가 존재한다는 사실만으로 연결을 인정하지 않았다.

### [A02-F002] PersonaCard와 AIPersona ID 그래프가 분리되어 캐릭터·동적 상태 경로가 일관되지 않음

- Pattern: IMP-002 / ARCH-002
- Area: 캐릭터 정체성, PromptService, DynamicStateRow FK
- Severity: Major
- Status: Confirmed
- Summary: VibeSmith가 생성하는 PersonaCard와 ChatProfile/PromptService가 사용하는 AIPersona가 서로 다른 테이블·ID 체계로 남아 있다.
- Evidence:
  - src/chitchat/api/routes/personas.py:168-184의 Vibe Fill은 PersonaCardRow를 pc_ ID로 저장한다.
  - frontend/js/pages/chat_profiles.js:96-110은 /personas 결과를 선택하고, :173-181에서 그 ID를 ai_persona_ids로 전송한다.
  - src/chitchat/services/prompt_service.py:102-135는 같은 ai_persona_ids를 repos.ai_personas에서 조회한다. PersonaCardRow는 조회하지 않는다.
  - src/chitchat/services/post_turn_analyzer.py:82-101도 ChatProfile의 ai_persona_ids를 동적 상태 character_id와 분석 대상 이름으로 사용한다.
  - src/chitchat/db/models.py:302-315의 DynamicStateRow.character_id는 persona_cards.id FK이다.
  - 실제 foreign_keys=ON UoW probe에서 ai_x가 ai_personas에는 있지만 persona_cards에는 없을 때 FOREIGN KEY constraint failed가 발생했고, 결과 row는 모두 rollback되었다.
- Expected Basis: spec.md:289-315 및 DESIGN_DECISIONS.md:493-517의 PersonaCard+DynamicCharacterState 분리 결정, 사용자 목표 C1
- Actual: UI가 만든 pc_ PersonaCard는 PromptService에서 캐릭터 본문으로 읽히지 않는다. 반대로 기존 ai_ AIPersona를 ChatProfile에 넣는 경로에서는 UoW가 persona_cards FK 때문에 동적 상태를 저장하지 못한다. 한 캐릭터를 가리키는 canonical ID가 없다.
- Impact: VibeSmith로 만든 캐릭터가 채팅 컨텍스트에서 누락되거나, 후처리 transaction이 실패하여 DynamicState/TurnResult가 저장되지 않는다.
- Suggested Action: PersonaCard와 AIPersona 중 하나를 RP 캐릭터의 권위 모델로 확정하고 ChatProfile, PromptService, PostTurnAnalyzer, DynamicStateRow FK 및 migration을 같은 ID 계약으로 통합한다. 양쪽을 유지해야 한다면 명시적인 매핑 테이블과 참조 검증을 추가한다.
- Re-audit Method: fresh DB에서 Vibe Fill 결과 → ChatProfile → 한 턴을 실제 foreign_keys=ON으로 실행하여 persona 본문, DynamicState, TurnResult가 동일 캐릭터 ID로 연결되는지 확인한다. legacy AIPersona 입력도 의도된 호환 여부에 따라 별도로 검증한다.
- Confidence: High
- Notes: 현재 문서의 v1.0 AIPersona 계약과 DD-16의 PersonaCard 계약 자체가 충돌하므로 canonical 모델 선택은 human clarification이 필요하다.

### [A02-F003] DynamicState의 기억·이벤트와 후처리 분석 입력이 턴 수에 따라 O(N)으로 증가함

- Pattern: DBG-002 / TEST-001
- Area: DynamicState lifecycle, PostTurnAnalyzer prompt, MemoryRow synchronization
- Severity: Major
- Status: Confirmed
- Summary: 기억·내러티브 이벤트 배열에 상한·TTL·resolve·compaction이 없고, 분석 prompt에는 첫 캐릭터의 전체 상태 JSON이 매 턴 재주입된다.
- Evidence:
  - src/chitchat/domain/dynamic_state.py:87-109의 memories/events 필드에는 max_length가 없다.
  - src/chitchat/services/dynamic_state_engine.py:84-140은 add_memory/add_event마다 배열에 append하며 폐기·압축·해결 정책이 없다.
  - src/chitchat/services/post_turn_analyzer.py:308-333은 dynamic_states[0].model_dump_json(indent=2) 전체를 _build_prompt에 넣는다. 최근 대화만 :124-132에서 10개로 자를 뿐 상태 배열은 자르지 않는다.
  - src/chitchat/db/repositories.py:591-637은 매 갱신마다 전체 state_blob를 다시 압축하고 MemoryRow를 모두 삭제한 뒤 전체 memories를 다시 삽입한다.
  - dynamic_state_engine.py:228-240의 최근 기억 5개·이벤트 3개 제한은 생성 프롬프트에 연결되지 않은 helper이며 분석 prompt에는 적용되지 않는다.
  - 100개 기억 probe에서 prompt chars가 3,392에서 35,394로 증가했다.
- Expected Basis: 사용자 목표 C3, spec.md:306-312 및 §19.1.7 1653-1659의 턴 상태 lifecycle, implementation_summary.md:490의 bounded prompt 주장
- Actual: N턴 동안 상태 blob와 후처리 입력이 누적되며 분석 비용·지연·토큰 수가 N에 비례한다. 오래된 기억과 이벤트를 판별해 버리는 규칙이 없다.
- Impact: 후처리 provider 호출이 장기 세션에서 컨텍스트 한도를 소진하고, 사장된 정보가 계속 분석에 영향을 준다. 전체 기억 row 재작성 비용도 턴마다 증가한다.
- Suggested Action: DynamicState를 현재 요약·관계·우선 기억·미해결 훅으로 분리하고 각 영역에 고정 상한, TTL, resolve/archive 규칙을 둔다. 후처리용 prompt도 선택된 요약만 받도록 별도 bounded serializer를 사용하며, MemoryRow는 append/compaction 단위를 명시한다.
- Re-audit Method: 1/100/1000턴 fixture에서 분석 prompt 문자·토큰, blob 크기, DB write row 수를 측정하여 고정 상한을 확인한다. resolved/expired memory와 event가 분석 입력에서 제거되고 핵심 관계·미해결 훅은 보존되는지 검증한다.
- Confidence: High
- Notes: ZSTD 압축은 저장 바이트를 줄일 뿐 입력 수명이나 prompt token 상한을 보장하지 않는다.

### [A02-F004] 월드북과 고정 블록이 전체 context budget을 우회함

- Pattern: IMP-001 / DBG-002
- Area: Worldbook selection, fixed block budget
- Severity: Major
- Status: Confirmed
- Summary: 선택된 월드북의 활성 엔트리를 전부 삽입하고, 고정 블록이 예산을 넘더라도 절단·거부하지 않는다.
- Evidence:
  - src/chitchat/services/prompt_service.py:137-145는 선택된 각 worldbook의 모든 enabled entry를 wb_blocks에 추가한다. priority는 repository 정렬일 뿐 총량 제한이 없다.
  - src/chitchat/domain/prompt_assembler.py:68-97은 고정 블록을 먼저 모으고 history_budget을 available-fixed_tokens로 계산한다. fixed_tokens가 음수여도 고정 블록을 절단하지 않는다.
  - src/chitchat/domain/prompt_assembler.py:175-179는 total_tokens를 계산하지만 budget 초과를 거부하거나 다시 선별하지 않는다.
  - spec.md:990-995 및 implementation_summary.md:247은 WORLD_ENTRY_MAX_INSERT_TOKENS=5000을 문서화하지만 해당 상수/필터가 실행 경로에 없다.
  - budget=1000, world block=5000 tokens probe 결과 total=5002, history_count=0이었다.
  - WorldEntryCreateRequest(src/chitchat/api/routes/profiles.py:125-131)와 ProfileService.save_world_entry(src/chitchat/services/profile_service.py:250-269)는 총량 또는 콘텐츠 상한을 적용하지 않는다.
- Expected Basis: 사용자 목표 C2/C3, spec.md:990-995 및 §12.5 1067-1090, designs.md:383-389의 예산 표시 계약
- Actual: worldbook 10개 선택 한도만 있고 책별 엔트리 수/총 삽입 토큰 한도가 없다. 큰 고정 블록이 history/current input보다 먼저 살아남아 provider context가 budget보다 커질 수 있다.
- Impact: 현재 입력 또는 최신 히스토리가 제거되고도 요청이 모델 context limit을 넘을 수 있다. 선택되지 않아야 할 정적·사장 세계 정보가 매 턴 주입된다.
- Suggested Action: 현재 입력·SceneState와 관련된 월드 엔트리를 priority/recency 기준으로 전역 선별하고, output 예약을 포함한 hard budget 안에서 모든 블록을 결정적으로 삽입한다. 초과 시 omitted source IDs와 원인을 snapshot에 기록한다.
- Re-audit Method: 다수의 6000자 엔트리와 작은 context fixture를 조립하여 total_tokens가 항상 예약 포함 budget 이하인지, 최신 입력과 필수 system 블록이 보존되는지 확인한다.
- Confidence: High
- Notes: v0.1 문서의 all enabled world entry 정책과 사용자 목표의 방향성·최소 컨텍스트 요구가 충돌하므로, 전역 선별 기준은 별도 명세가 필요하다.

### [A02-F005] 히스토리 조회·절단 ID·메시지 payload에 턴 독립 상한이 없음

- Pattern: DBG-002 / TEST-001
- Area: ChatMessageRepository, ChatService history, PromptSnapshot
- Severity: Major
- Status: Confirmed
- Summary: 실제 prompt에 들어가는 history는 일부 절단되더라도 매 턴 DB에서 전체 메시지를 읽고, 절단된 모든 ID를 assistant snapshot에 복사하며, 메시지 본문 자체에도 경계가 없다.
- Evidence:
  - src/chitchat/db/repositories.py:414-422의 get_by_session은 LIMIT 없이 세션의 모든 ChatMessageRow를 반환한다.
  - src/chitchat/services/chat_service.py:236-240은 매 send마다 전체 메시지와 전체 ID를 받고, :247-255에서 history[:-1] 전체를 PromptService에 전달한다.
  - src/chitchat/domain/prompt_assembler.py:104-121은 전체 history를 순회하고, :181-186은 절단된 모든 ID를 result에 추가한다.
  - src/chitchat/services/chat_service.py:155-171은 그 전체 truncated_history_message_ids를 매 assistant prompt_snapshot_json에 저장한다.
  - ChatMessageRow.content는 models.py:253-265에서 Text이며 max length가 없다. SendMessageRequest(chat.py:84-87)도 max_length가 없고, WebSocket은 :417-418에서 원문 data를 바로 저장한다.
  - N=10/100/1000 history probe의 truncated ID 길이가 정확히 N으로 증가했다.
  - 프론트 세션 상세 API도 chat.py:124-150에서 전체 messages를 반환하고 chat_session.js:66-72에서 모두 렌더링한다.
- Expected Basis: 사용자 목표 C3, spec.md:1073-1090의 예산 절단 및 designs.md:1254-1263의 대용량 히스토리 위험 대응
- Actual: provider에 보내는 history 개수는 예산에 따라 작아질 수 있지만 조회·CPU·snapshot metadata는 O(N)이며 모든 턴의 snapshot 합계는 O(N²)까지 커진다. 입력 본문은 예산보다 먼저 무제한이다.
- Impact: 장기 세션에서 DB read, Python 순회, JSON 저장, 브라우저 렌더링이 계속 느려진다. 오래된 메시지 ID가 snapshot에 반복 저장되어 폐기되지 않는다.
- Suggested Action: repository/API에 bounded window 또는 summary checkpoint를 도입하고, current input/message 본문과 전체 prompt에 명시적 상한을 둔다. snapshot에는 전체 절단 ID 배열 대신 범위·개수·필요한 최소 식별자만 저장하고, UI는 pagination/virtualization을 사용한다.
- Re-audit Method: 10/1000/10000턴 fixture에서 query row 수, prompt assembly 시간, snapshot 바이트, API payload를 비교하여 고정 상한을 확인한다. 최신 user-assistant pair와 요약 checkpoint가 보존되는지 검증한다.
- Confidence: High
- Notes: 현재 단위 테스트는 20개 메시지의 일부 절단만 확인하고 장기 세션 retention 경계는 확인하지 않는다.

### [A02-F006] Active event는 지워지지 않고 unresolved hook은 다음 턴으로 전달되지 않음

- Pattern: IMP-001 / SPEC-GAP-001
- Area: SceneState.active_events, TurnResult.unresolved_hooks/established_facts
- Severity: Major
- Status: Confirmed
- Summary: Scene의 active_events는 최대 32개이지만 TTL·last_seen·자동 resolve가 없고, TurnResult의 unresolved_hooks와 established_facts는 저장·Inspector 표시만 되며 이후 prompt에 소비되지 않는다.
- Evidence:
  - src/chitchat/domain/scene.py:57-60은 active_events를 최대 32개로만 제한한다.
  - scene.py:98-106의 apply_patch는 events_resolved가 정확히 현재 문자열을 받아야 제거하고 events_added는 계속 추가한다. turn age/TTL/priority/last_seen 필드가 없다.
  - src/chitchat/services/prompt_service.py:75-76은 active_events 전체를 현재 Scene text에 넣으며 최근 10개 절단을 하지 않는다. implementation_summary.md:488-490의 event recent 10 주장은 코드와 다르다.
  - src/chitchat/domain/scene.py:212-216의 unresolved_hooks는 TurnResult 필드이고 post_turn_analyzer.py:443-449에서 결과 JSON에 맵핑되지만, PromptService에는 TurnResult/TurnResultRepository 조회가 없다.
  - repositories.py:726-730의 get_by_session_id는 모든 TurnResult를 반환하지만 prompt 조립 경로에서 호출되지 않는다. PostTurnAnalyzer는 chat_messages 최근 10개와 현재 Scene/Dynamic만 읽는다(post_turn_analyzer.py:124-132).
- Expected Basis: 사용자 목표 C2/C3/C4, spec.md:1642-1648의 hook 정책 및 §19.1.1 1503-1508의 연속성 목표
- Actual: 활성 이벤트는 32개까지 오래된 문자열이 계속 주입되고, unresolved hook/established fact는 다음 턴 컨텍스트의 권위 상태가 아니다. 한 턴에서 발견한 미해결 질문·사실이 다음 방향에 따라 선택되거나 resolve되지 않는다.
- Impact: 오래된 이벤트가 고정 컨텍스트를 점유하고, 반대로 중요한 복선·확정 사실은 잊혀 플레이 일관성이 깨진다. 문자열 전체 일치에 의존한 resolve도 표현 변경 시 사장 이벤트를 남긴다.
- Suggested Action: event/hook/fact를 stable ID, status, priority, created_turn, last_seen_turn, expiry/resolve 상태로 분리하고 현재 입력·Scene과 관련된 항목만 bounded selection한다. TurnResult에서 다음 턴 권위 상태로 승격되는 규칙과 resolve 경로를 명시한다.
- Re-audit Method: 한 턴에서 hook/fact/event를 만든 뒤 관련·비관련 다음 입력을 각각 조립하고 선택 여부를 확인한다. stable ID resolve와 TTL 만료 후 prompt/Scene에서 제거되는지, 핵심 요약은 남는지 검증한다.
- Confidence: High
- Notes: active_events의 max_length=32는 상한은 제공하지만 폐기·선별 불변조건을 충족하지 않는다.

### [A02-F007] 새 세션에서 SceneState가 즉시 생성되지 않음

- Pattern: IMP-001 / DBG-001
- Area: session initialization, SceneState repository/API
- Severity: Major
- Status: Confirmed
- Summary: migration은 기존 세션만 backfill하고 ChatService.create_session은 ChatSession만 저장한다. 새 세션의 첫 prompt/API 시점에는 SceneState가 없다.
- Evidence:
  - src/chitchat/services/chat_service.py:62-70의 create_session은 chat_sessions.upsert만 호출하고 scene_states 생성 호출이 없다.
  - alembic/versions/a1c6a13881f4_create_scene_states_and_turn_results.py:62-103은 migration 시점에 존재하던 세션만 backfill한다.
  - src/chitchat/services/post_turn_analyzer.py:50-77은 SceneState가 없을 때 assistant 후처리 중 별도 transaction으로 지연 생성한다.
  - src/chitchat/api/routes/chat.py:251-257의 scene-state GET은 row가 없으면 404를 반환한다.
  - create_session 직후 repository를 읽은 probe 결과 scene_row_exists=False였다.
- Expected Basis: spec.md:1503-1508, 1529-1531, 1730 및 TR-SC01(1806-1812)의 세션당 기본 SceneState 계약
- Actual: 새 세션은 첫 assistant 후처리까지 SceneState가 없고, 첫 턴 prompt에는 Scene block이 없다. 후처리 중 lazy backfill은 원래 세션 생성/단일 transaction 계약과 다르다.
- Impact: 첫 턴부터 장면 상태를 읽는 API/Inspector가 404가 되고, 첫 후처리 실패 시 장면 row가 결과와 독립적으로 남을 수 있다. 세션별 현재 상태라는 권위 기준이 턴 중간에 생긴다.
- Suggested Action: 세션 생성과 기본 SceneState insert를 하나의 단위로 묶고, 새/legacy/partial 경로 모두에서 session당 정확히 한 row를 보장한다. 첫 prompt와 GET 응답이 동일한 초기 상태를 사용하게 한다.
- Re-audit Method: fresh DB에서 세션 생성 직후 SceneState revision 1과 API 200을 확인하고, 첫 turn 실패/성공·삭제 cascade·재시작 후에도 한 row만 남는지 검증한다.
- Confidence: High
- Notes: 현재 UI는 세션 선택 직후 refreshSceneState를 호출하므로 404가 사용자-visible 상태가 된다(frontend/js/pages/chat_session.js:83-86).

### [A02-F008] Scene revision 비교가 compare-and-set이 아니며 DynamicState pair unique 제약이 없음

- Pattern: DBG-002 / ARCH-001
- Area: PostTurnUnitOfWork, revision/concurrency, DynamicState repository
- Severity: Major
- Status: Confirmed
- Summary: UoW는 읽은 Scene revision과 계산된 next revision을 비교하지만 UPDATE ... WHERE revision=expected 방식으로 원자적 충돌을 검출하지 않고, DynamicState에는 character/session 복합 unique도 없다.
- Evidence:
  - src/chitchat/db/repositories.py:551-557은 scene row를 읽고, :571-578은 현재 revision이 next_scene_state.revision-1인지 검사한다.
  - 같은 파일 :579-587은 scene_row.revision을 대입하고 session.add/commit한다. 조건부 UPDATE rowcount 검사가 없다.
  - src/chitchat/db/models.py:325-328의 dynamic_states table_args에는 character/session 일반 index만 있으며 unique constraint가 없다.
  - repositories.py:593-597과 :667-676은 동일 character/session의 첫 row만 사용한다.
  - ChatService._current_task는 chat_service.py:58에서 선언되지만 per-session lock이나 task 등록에 사용되지 않고, WebSocket은 chat.py:428-432에서 연결별 task를 생성한다.
  - start_stream은 chat_service.py:236-255에서 전체 메시지를 읽고, 후처리 직전에 :293-305에서 다시 전체를 읽어 msgs[-2]를 user message로 선택한다.
- Expected Basis: 사용자 목표 C5, spec.md:1622-1629, 1692-1703 및 audit_roadmap.md:801-809의 conditional update/revision conflict 계약
- Actual: 동시 턴이 같은 Scene revision을 읽으면 두 분석이 모두 같은 기준으로 통과할 수 있으며, DB write lock 또는 마지막 commit 결과에 의존한다. DynamicState 중복이 생겨도 첫 row만 읽으므로 상태가 비결정적이다. 동시에 보낸 메시지는 잘못된 user/assistant pair에 묶일 수 있다.
- Impact: Scene/character state와 TurnResult의 인과 순서가 깨지고, 다음 prompt가 어느 상태를 권위로 읽을지 보장되지 않는다. C5와 장기 연속성이 모두 불안정하다.
- Suggested Action: Scene update를 expected revision 조건부 UPDATE로 원자화하고 rowcount 1이 아니면 transaction 전체를 conflict rollback한다. character/session 복합 unique를 migration으로 추가하고 session별 turn lock/idempotency 및 명시적 user_message_id를 사용한다.
- Re-audit Method: 같은 session에 두 개의 concurrent post-turn을 고정 fixture로 실행하여 정확히 하나만 적용되고 다른 하나는 conflict/rollback되는지 확인한다. DynamicState row가 하나이고 각 TurnResult의 message pair·source/applied revision이 결정적인지 검증한다.
- Confidence: High
- Notes: 단순히 Python에서 revision을 재검사하는 것은 DB 동시성 경계를 대체하지 않는다.

### [A02-F009] UoW 저장 실패 시 failed TurnResult가 기록되지 않음

- Pattern: DBG-002 / TEST-001
- Area: failure normalization, assistant/TurnResult lifecycle
- Severity: Major
- Status: Confirmed
- Summary: 분석기 내부 실패는 fallback 결과를 만들지만 UoW 자체의 FK/DB 오류는 ChatService가 failed 상태만 반환하고 failed TurnResult를 저장하지 않는다.
- Evidence:
  - src/chitchat/services/post_turn_analyzer.py:248-285은 analyzer/provider/parser 실패 시 failed TurnResult와 keyword fallback DynamicState 후보를 반환한다.
  - src/chitchat/services/chat_service.py:287-305은 assistant를 먼저 저장한 뒤 UoW를 호출한다.
  - 같은 파일 :360-365에서 apply_post_turn_result가 예외를 내면 :380-383이 예외를 로깅하고 ("failed", 1)만 반환한다. 실패 TurnResult를 재시도 저장하는 경로가 없다.
  - repositories.py:639-643은 UoW 전체를 rollback한다.
  - 앞선 foreign_keys=ON probe에서 UoW 예외 후 turn_results=0, dynamic_states=0이었다.
  - GET /messages/{message_id}/turn-result는 chat.py:292-318에서 row가 없으면 404가 된다.
- Expected Basis: spec.md:1652-1667 및 1692-1703, implementation_summary.md:468-482의 failed TurnResult·assistant 보존 계약
- Actual: assistant 본문은 남지만 UoW 오류가 발생한 턴은 TurnResult가 전혀 없고, WebSocket done은 failed로 끝날 수 있어 UI의 결과 조회가 404가 된다. revision 반환도 예외 경로에서 항상 1로 고정된다.
- Impact: 어떤 상태가 적용되지 않았는지, 왜 실패했는지, fallback이 실행됐는지를 복구할 수 없다. 반복 실행 시 같은 assistant에 결과가 없는 상태가 남아 C4/C5 진단과 연속성을 해친다.
- Suggested Action: UoW 오류와 analyzer 오류를 분리해 failed TurnResult를 상태 변경 없이 저장하는 보장된 transaction 경로를 설계하고, assistant/message ID와 source revision을 함께 기록한다. 저장 불가능한 치명적 DB 오류는 done metadata와 API 상태를 명확히 구분한다.
- Re-audit Method: FK 오류·MemoryRow insert 오류·revision conflict를 failure injection으로 각각 유발하고 assistant는 1개, failed TurnResult는 1개, Scene/Dynamic 변경은 0개(허용된 fallback만 예외)인지 확인한다.
- Confidence: High
- Notes: 현재 fallback_result는 UoW 호출 이전 분석 예외에만 적용되므로 UoW 예외를 해결하지 않는다.

### [A02-F010] PromptOrder 저장 형식·블록 이름이 계층마다 달라 current input을 잃을 수 있음

- Pattern: IMP-001 / ARCH-002
- Area: PromptOrder contract, ChatProfile UI/API, assembler
- Severity: Major
- Status: Confirmed
- Summary: spec의 PromptBlockKind, designs의 이름, backend의 kind, UI 저장 형식이 동일하지 않으며 ChatProfile 생성은 빈 순서를 저장한다.
- Evidence:
  - spec.md:483-499은 lorebook_matches와 current_user_message를 Literal에 정의하지만 spec.md:1001-1009의 기본 JSON은 lorebook/current_input을 사용한다.
  - src/chitchat/domain/provider_contracts.py:28-36과 prompt_assembler.py:75-91은 lorebook/current_input만 처리한다.
  - designs.md:1042-1047과 1250은 lorebook_matches/current_user_message 계열 이름을 사용한다.
  - src/chitchat/api/routes/profiles.py:65-74는 prompt_order_json을 raw string으로 받아 구조 검증하지 않는다.
  - frontend/js/pages/chat_profiles.js:173-181은 새 ChatProfile에 prompt_order_json='[]'을 저장한다.
  - frontend/js/pages/prompt_order.js:9-19의 DEFAULT_PROMPT_BLOCKS에는 dynamic_state/user_message가 포함되고, :148-165는 객체가 아닌 key 문자열 배열을 저장한다. 반면 PromptService:83-87은 각 item을 item['kind']/item['enabled'] 객체로 해석한다.
  - read-only probe에서 []는 blocks/messages 빈 배열, 문자열 배열은 TypeError, current_user_message는 current input 미포함 결과가 나왔다.
- Expected Basis: 사용자 목표 C2, spec.md §7.2·§12.2-12.3, designs.md:1032-1050 및 TR-SC09
- Actual: UI에서 생성한 새 프로필은 첫 요청에 system/current input조차 없는 빈 prompt가 된다. PromptOrder 페이지에서 저장한 뒤에는 문자열 배열이 backend에서 예외가 되거나, spec 이름을 쓰면 current input이 조립되지 않는다.
- Impact: 방향에 맞는 컨텍스트 조립 이전에 현재 사용자 행동이 provider 요청에서 사라질 수 있고, 실제 플레이가 중단된다.
- Suggested Action: PromptOrder의 단일 canonical JSON schema(kind/enabled/order_index)를 정하고 API 경계에서 strict validation·migration을 적용한다. 생성 시 유효한 기본 순서를 저장하고 unknown/missing required block은 fail closed 및 명확한 오류로 처리한다.
- Re-audit Method: UI 생성 → PromptOrder 저장 → 다음 턴의 assembled messages를 fixture로 확인하여 system/current input이 반드시 하나씩 있고 lore/world/history가 저장 순서대로 재현되는지 검증한다.
- Confidence: High
- Notes: 문서 내부의 두 kind 명칭도 먼저 human/문서 권위 확인이 필요하다.

### [A02-F011] 빈 activation key가 모든 입력에서 LoreEntry를 활성화함

- Pattern: IMP-001 / DBG-002
- Area: LorebookMatcher input filtering
- Severity: Major
- Status: Confirmed
- Summary: 빈 문자열 또는 공백 키를 저장 단계와 matcher에서 거부하지 않아 비관련 대화에도 lore가 삽입된다.
- Evidence:
  - src/chitchat/domain/lorebook_matcher.py:54-63은 key.casefold()를 검색 텍스트에 그대로 in 검사하며 strip/non-empty 검사가 없다. 빈 문자열은 모든 문자열에 포함된다.
  - src/chitchat/domain/profiles.py:86-99는 activation_keys 리스트 길이만 제한하고 개별 키의 non-empty 불변조건이 없다.
  - src/chitchat/api/routes/profiles.py:104-111의 LoreEntryCreateRequest는 빈 activation_keys와 빈 content 기본값을 허용하고, profile_service.py:185-204는 raw 값을 저장한다.
  - empty-key probe에서 unrelated text에도 [empty-key] 엔트리가 반환되었다.
  - spec.md:1047-1050의 알고리즘은 key.casefold().strip()이 비어 있지 않을 때만 매칭하도록 되어 있다.
- Expected Basis: 사용자 목표 C2/C3, spec.md:632-639 및 1042-1064, implementation_summary.md:204-207
- Actual: 잘못 저장된 한 엔트리가 매 턴 자동 활성화되고 12개/3000토큰 lore quota를 소모할 수 있다. 공백 키도 일반 문장 공백과 맞을 위험이 있다.
- Impact: 관련성 선별이 무력화되어 오래된·비관련 설정이 현재 방향을 덮고, 예산을 소진시켜 history/current input을 밀어낸다.
- Suggested Action: API/Pydantic 저장 경계에서 각 key를 strip하고 1자 이상을 강제하며, matcher에서도 빈 키를 skip하는 방어선을 둔다. 빈/공백/중복 키 회귀 테스트를 추가한다.
- Re-audit Method: empty, whitespace, duplicate, casefold valid key fixture를 매칭하고 빈 키는 0건, 유효 키만 deterministic 결과를 만드는지 확인한다.
- Confidence: High
- Notes: 최대 3000 토큰 자체는 bounded이지만 오염된 후보가 그 예산을 잘못 소비하는 문제를 해결하지 못한다.

### [A02-F012] 다중 캐릭터 분석은 첫 상태만 읽고 동일 변경을 모든 캐릭터에 복사함

- Pattern: IMP-001 / ARCH-001
- Area: multi-character DynamicState/Scene reference integrity
- Severity: Major
- Status: Confirmed
- Summary: ChatProfile에서 여러 캐릭터를 선택할 수 있지만 후처리 분석 prompt에는 첫 캐릭터 상태만 들어가고, 반환된 하나의 character_updates가 모든 상태에 적용된다.
- Evidence:
  - src/chitchat/services/post_turn_analyzer.py:82-101은 모든 persona_ids의 state를 수집하지만 primary_char_name은 character_names[0]이다.
  - 같은 파일 :308-333의 _build_prompt는 dynamic_states[0]만 ds_json으로 직렬화한다.
  - :194-237은 하나의 char_update_data를 dynamic_states 각각의 cloned_state에 동일 적용한다.
  - src/chitchat/services/prompt_service.py:100-135는 여러 정적 AI persona를 한 ai_text로 결합할 뿐 character_id별 동적 상태 매핑이 없다.
  - spec.md:1631-1638은 SceneStatePatch가 ChatProfile 허용 AI persona에 없는 character ID를 거부해야 한다.
  - src/chitchat/domain/scene.py:86-96은 현재 장면에 있는지 여부만 확인하고 허용 ChatProfile 참조를 받지 않으며, :159-186 validator도 disjoint/형식만 검사한다. analyzer.py:188-192가 이를 직접 apply_patch한다.
- Expected Basis: 사용자 목표 C1/C4, spec.md:1631-1638의 reference resolver 및 implementation_summary.md:422-445의 역할 분리
- Actual: 두 캐릭터 프로필에서는 첫 캐릭터만 분석 근거가 되고 동일한 관계/기억/감정이 나머지 캐릭터에 복제된다. 임의 문자열 character ID도 SceneState에 들어갈 수 있어 이후 Scene prompt에 남는다.
- Impact: 캐릭터별 행동과 관계 인과가 오염되고, 장면에 존재하지 않거나 ChatProfile에 선택되지 않은 캐릭터가 다음 prompt에 지속된다.
- Suggested Action: 캐릭터별 상태를 독립 입력·출력으로 모델링하거나, 공유 분석 정책을 명시적으로 정의하고 각 변경의 대상 ID를 검증한다. SceneStateService에 ChatProfile reference resolver를 주입하여 허용 ID 외 patch를 거부한다.
- Re-audit Method: 서로 다른 두 캐릭터의 trust/emotion fixture로 한 턴을 분석해 변경 대상이 정확히 분리되는지 확인하고, unknown entered character patch가 transaction 전체를 거부하는지 검증한다.
- Confidence: High
- Notes: 다중 AI persona의 의미가 ensemble인지 단일 주연+보조인지 명세가 없어 출력 정책은 clarification 대상이다.

### [A02-F013] v0.2 partial DB에서 head stamp가 v1.2 Scene/Turn migration을 건너뜀

- Pattern: DBG-001 / BUILD-001
- Area: migration completeness and context state tables
- Severity: Major
- Status: Confirmed
- Summary: ai_personas에 v0.2 확장 컬럼이 있으면 실제 Scene/Turn 테이블 존재 여부와 무관하게 Alembic head로 stamp하여 P13 migration을 적용하지 않는다.
- Evidence:
  - src/chitchat/db/migrations.py:62-73은 ai_personas와 v0.2 columns만 보고 needs_stamp=True, stamp_target='head'를 결정한다.
  - :81-97은 command.stamp(head) 후 upgrade(head)를 수행하므로 이미 head로 표시된 P13 revision은 실행되지 않는다.
  - a1c6a13881f4_create_scene_states_and_turn_results.py:23-52가 scene_states/turn_results 생성, :62-103이 기존 세션 backfill을 담당한다.
  - 임시 partial DB probe 결과 stamped_head=True, scene_states_present=False, turn_results_present=False였다.
  - PromptService:59와 chat.py:255-263은 런타임에 scene_states를 조회하므로 이런 DB는 first scene read에서 OperationalError 위험이 있다.
- Expected Basis: spec.md:1529-1531, 1672-1689 및 TR-SC12(1820-1821), audit_roadmap.md:673-701
- Actual: 이전 create_all/중단 실행으로 v0.2 컬럼만 있고 Alembic version이 없는 DB가 head로 오인된다. Scene/Turn 테이블과 SceneState backfill 없이 앱이 최신 스키마라고 기록한다.
- Impact: 기존 장기 세션에서 현재 SceneState/TurnResult 컨텍스트 계층이 통째로 사라지거나 API/후처리가 런타임 DB 오류로 중단된다. migration 성공 로그만으로 상태가 복구됐다고 판단할 수 없다.
- Suggested Action: stamp 전 필수 테이블·컬럼·revision을 모두 검증하고, P13 tables가 없으면 해당 migration을 적용하도록 partial recovery를 분리한다. fresh/legacy/partial fixture에 scene_states·turn_results·backfill 검사를 추가한다.
- Re-audit Method: v0.1, v0.2, P13 직전 partial DB를 각각 만들고 run_migrations 후 alembic head, 필수 테이블, 기존 session별 SceneState 1행을 확인한다. 동일 실행을 두 번 해도 idempotent인지 검증한다.
- Confidence: High
- Notes: 현재 tests/test_migrations.py는 partial에서 alembic_version 존재만 확인하고 P13 tables는 확인하지 않는다.

### [A02-F014] P13 컨텍스트 생명주기·transaction 회귀 테스트가 없는데 구현 완료/PASS를 주장함

- Pattern: IMP-003 / TEST-001
- Area: deterministic verification and documentation authority
- Severity: Major
- Status: Confirmed
- Summary: v1.2 문서는 전체 구현·232 테스트 통과와 TR-SC01~12 검증을 주장하지만 해당 P13 테스트 파일과 통합 호출 테스트가 working tree에 없다.
- Evidence:
  - spec.md:1806-1821은 Scene 생성, TurnResult unique, patch, failed fallback, rollback, 최신 Scene prompt, API/WS, migration을 TR-SC01~12로 요구한다.
  - audit_roadmap.md:643-768 및 :782-792는 test_scene_state.py, test_turn_result.py, test_scene_state_service.py, test_turn_analyzer.py, test_post_turn_transaction.py와 P13 수용을 요구한다.
  - implementation_summary.md:395-418은 v1.2를 구현 완료·전체 테스트 통과로 기록하고, audit_roadmap.md:813-826은 최종 PASS를 주장한다.
  - 파일 존재 probe에서 위 다섯 P13 테스트가 모두 MISSING이었다.
  - tests/test_e2e_acceptance.py:181-343은 DynamicStateEngine 단위/roundtrip을 포함하지만 PostTurnAnalyzer→UoW→ChatService→PromptService 연결을 호출하지 않는다.
  - targeted command는 37 passed였지만 P13 integration case를 포함하지 않는다. 전체 command는 232 수집 후 test_cors에서 완료되지 않았다.
- Expected Basis: 사용자 목표 C5, AI_AUDIT_DOC_STANDARD.md의 TEST-001/IMP-003, spec.md TR-SC01~12
- Actual: 가장 중요한 FK mismatch, Scene 초기화, dynamic prompt 누락, budget overrun, rollback/동시성 경계가 deterministic test gate로 잠겨 있지 않다. 문서 PASS는 현재 실행 증거로 재현되지 않는다.
- Impact: 단위 테스트 통과가 실제 RP turn lifecycle의 정상 동작이나 bounded context를 보장하지 못한다. 회귀가 다음 감사까지 숨겨질 가능성이 높다.
- Suggested Action: 외부 Provider 없이 recorded/mocked analyzer·provider fixture로 TR-SC01~TR-SC12를 실제 호출 경로에 연결하고, N-turn bounded-context, FK-on, failure-injection, concurrency, migration partial 회귀를 별도 테스트로 고정한다. 구현 완료/PASS 문서는 테스트 manifest와 실행 결과에 연결한다.
- Re-audit Method: P13 테스트 파일과 명시적인 test names를 추가한 뒤 targeted/full command를 재실행하고, 각 TR ID에서 source line·assertion·결과가 매핑되는지 확인한다. 전체 suite가 중단 없이 종료되어야 한다.
- Confidence: High
- Notes: 이 finding은 코드 수정이 아니라 현재 gate 증거의 부재를 기록한다.

## 6. Uncertainties and Clarifications Needed

1. **캐릭터 권위 모델**: spec.md의 legacy AIPersona 계약과 DD-16/spec §19.1의 PersonaCard+DynamicState 계약 중 어느 모델이 RP ChatProfile의 canonical character인지 결정이 필요하다. 현재 ID/FK 충돌은 구현 결함으로 확정되지만, 양 모델을 유지할지 하나로 수렴할지는 Human/Architect 결정이다.
2. **상태 보존 정책**: DynamicState memories/events, Scene active_events/flags, TurnResult unresolved_hooks/established_facts의 TTL·resolve·archive·priority 정책이 명세에 없다. 사용자 목표 C3/C4를 판정할 수 있는 retention contract를 별도 동결해야 한다.
3. **PromptBlockKind 권위**: spec §7.2의 lorebook_matches/current_user_message, spec §12.2 및 backend의 lorebook/current_input, designs의 current_user_msg 표기가 충돌한다. 하나의 schema와 migration 규칙을 지정해야 한다.
4. **no_change 의미**: spec.md:1655-1657은 no_change에서 DynamicState도 변경하지 않는다고 쓰지만 PostTurnAnalyzer는 scene_patch가 없어도 모든 상태의 turn_count와 character_updates를 갱신한다. 순수 대화의 캐릭터 변화가 no_change에 포함될 수 있는지 상태 분류를 명확히 해야 한다.
5. **다중 캐릭터 정책**: 여러 AI persona가 동등한 캐릭터 ensemble인지, 첫 캐릭터가 주연이고 나머지가 보조인지 명세가 없다. 상태 분석·Scene reference·prompt selection의 대상 단위를 결정해야 한다.
6. 전체 pytest 중단의 원인과 test_cors의 실행 정책은 이번 관점의 필수 범위를 넘어 추가 Debug 감사가 필요하다. 따라서 전체 suite PASS/FAIL을 이 보고서에서 단정하지 않는다.

## 7. Perspective Decision

- C1 인과 전파: **FAIL** — A02-F001, F002, F009, F012로 상태·캐릭터·장면의 양방향 연결이 보장되지 않는다.
- C2 방향성 기반 선별: **FAIL** — A02-F004, F006, F010, F011에서 월드/이벤트/훅/현재 입력 선별이 깨진다.
- C3 턴 독립 상한·폐기: **FAIL** — A02-F003, F004, F005, F006에서 동적 로그·히스토리·고정 자산의 상한 또는 수명이 부족하다.
- C4 압축 후 일관성: **FAIL** — A02-F001, F006, F012에서 동적 변화가 다음 생성에 반영되지 않거나 훅·캐릭터 대상이 유실/복제된다.
- C5 transaction·concurrency·regression: **FAIL** — A02-F007~F009, F013, F014에서 초기화·rollback·revision·migration·결정적 테스트가 닫히지 않았다.
- Perspective Decision: **REWORK REQUIRED**
- Accepted Risks: 이 관점에서는 없음. Major finding과 권위 문서 충돌이 남아 있어 PASS 계열 판정으로 이관할 수 없다.
- Re-audit Gate: canonical character/PromptOrder/retention 정책 확정 → 실제 turn path 수정 → TR-SC01~12 및 장기 N-turn fixture 통과 → fresh/legacy/partial migration과 FK-on concurrency 재검증.
