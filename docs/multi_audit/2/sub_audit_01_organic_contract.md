# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: `2`
- Perspective: `A01 — goal/contract/document/implementation/causal integrity`
- User Goal:
  - 프로젝트 구성요소가 생산→검증→전달→소비→후속 효과의 인과관계로 유기적으로 연결되는지 증명
  - Provider API를 받아 소비하는 절차·기능 결함 점검
  - Vibe 생성 콘텐츠의 생성·저장·소비가 실제로 적용되는지 점검
  - RP로 연결된 살아있는 세계와 모험 경험을 제공할 수 있는지 점검
- Audit Basis: `Standard-backed`
- Standard Path:
  - `/mnt/Projects_SSD/python/chitchat/AGENTS.md`
  - `/mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md`
  - `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Audit Date: `2026-08-29`
- Project Root: `/mnt/Projects_SSD/python/chitchat`

## 2. Assigned Scope

다음 현재 제품 경로를 문서→코드→테스트의 양방향으로 추적했다.

```txt
Provider/Key/endpoint
  → connection/model capability
  → ModelProfile
  → ChatProfile (AI persona/lore/world/PromptOrder)
  → ChatSession + SceneState
  → PromptService/PromptAssembler
  → Provider streaming
  → ChatMessage + PromptSnapshot
  → PostTurnAnalyzer
  → TurnResult/SceneState/DynamicState
  → next-turn prompt + Inspector/UI

Vibe text
  → VibeFillService/LLM/parser
  → canonical AIPersona / lore entries / world entries
  → ChatProfile selection
  → prompt or next VibeFill context
```

특히 다음을 확인했다.

- `src/chitchat/api/app.py`, `api/dependencies.py`, 모든 주요 REST/WebSocket route
- `services/{provider,profile,prompt,chat,vibe_fill,post_turn_analyzer,dynamic_state_engine}.py`
- `domain/{profiles,prompt_order,prompt_assembler,prompt_blocks,scene,dynamic_state,vibe_fill,vibesmith_persona}.py`
- ORM/repository/migration의 entity 관계와 state 영속화
- `frontend/js/{app,api,store}.js` 및 채팅·Vibe Fill 페이지의 API 결과 소비
- 테스트의 결정적 생산/소비·실패·회귀 범위

## 3. Excluded and Uninspected Scope

- `docs/audit/**` 및 `docs/multi_audit/**` 아래 기존 감사 리포트, 매니페스트, 실행 기록은 읽지 않았다. 지정된 이 보고서 파일만 생성한다.
- 실제 Gemini/OpenRouter/LM Studio 호출, 유료 Provider, 네트워크 egress는 실행하지 않았다.
- 브라우저 DevTools/수동 Chrome, 사용자 상호작용, 장기 주관적 RP 경험은 실행하지 않았다.
- Windows/macOS, multi-worker, 분산/장기 운영은 조사하지 않았다.
- 기존 `chitchat.sqlite3`, 사용자 데이터, secret 파일은 읽지 않았다.
- `build/`, `output/`, `.venv/`, cache 및 generated/vendor 결과물은 제품 소스 증거로 취급하지 않았다. `.venv`의 명령 실행 자체는 의존성·결정적 테스트 확인에만 사용했다.
- 보안 전수 감사는 A01의 주 관점이 아니며, 여기서는 인과 경로와 문서 계약에 필요한 최소 신뢰 경계만 확인했다.

## 4. Evidence Examined

### 문서 및 계약

- `spec.md:72-105` — 제품 목표, MVP 성공 기준, capability/streaming 범위
- `spec.md:289-350` — VibeSmith 9섹션 및 Vibe→캐릭터→로어→세계관 연쇄 계약
- `spec.md:953-976` — ModelProfile 저장 검증 계약
- `spec.md:1115-1158` — Provider/채팅 상태 머신
- `spec.md:1490-1670` — v1.2 턴, 실패, fallback, Scene/Dynamic 계약
- `spec.md:1834-1907` — 최신 remediation 계약, canonical AIPersona, bounded live state, total context
- `designs.md:1314-1472` — Turn/Scene Inspector, 다중 상태의 데이터 연결, 상태 배지·이름 표시 계약
- `DESIGN_DECISIONS.md:960-995` — DD-32 canonical runtime identity와 최신 failure semantics
- `implementation_summary.md:11-187,395-523` — 현재 런타임 흐름, 파일 책임표, Turn 8 구현 주장
- `VibeSmith_Dynamic_Persona_Generator_GPTs_Gems.md:130-167,1034-1370` — 완전한 페르소나 카드, 행동·감정·기억·응답 규칙과 최종 출력 구조

### 핵심 소스

- `src/chitchat/api/routes/profiles.py:29-83,242-260,326-381` — Model/ChatProfile 요청 검증 및 저장 호출
- `src/chitchat/services/profile_service.py:285-361` — Model/ChatProfile persistence
- `src/chitchat/services/provider_service.py:159-256` — health와 model capability 흐름
- `src/chitchat/services/chat_service.py:252-431,453-542` — user/assistant 저장, prompt, stream, post-turn 순서
- `src/chitchat/services/prompt_service.py:54-205` — Scene/Dynamic/persona/lore/world/history를 prompt로 조립
- `src/chitchat/domain/prompt_assembler.py:61-168` — total budget과 block/message 소비
- `src/chitchat/domain/vibe_fill.py:36-161,209-249,659-748` — Vibe 출력 계약과 parser
- `src/chitchat/api/routes/personas.py:152-222,256-328` — Vibe 결과의 canonical AIPersona 투영
- `src/chitchat/services/vibe_fill_service.py:70-165,171-216,358-536` — 세 단계 Vibe 생성과 chunk 처리
- `src/chitchat/services/post_turn_analyzer.py:86-313,315-527` — 분석, character update, failure normalization
- `src/chitchat/services/dynamic_state_engine.py:69-91,151-219,221-274` — 초기/관계/압축/prompt state
- `src/chitchat/db/repositories.py:441-569,649-840,842-932` — graph delete, bounded message query, state transaction, singular state query
- `src/chitchat/api/routes/chat.py:235-370,373-587` — state/turn API와 WebSocket payload
- `frontend/js/pages/chat_composer.js:44-116,178-380,386-542` — stream/state/Inspector 소비
- `frontend/js/pages/personas.js:116-236` — Vibe persona 입력·언어 선택·결과 소비
- `frontend/js/pages/chat_utils.js:22-41` — assistant bubble 및 turn CTA
- `frontend/js/pages/providers.js:66-80,158-174`, `frontend/js/pages/models.js:133-178` — Provider/model UI 호출

### 결정적 명령 및 결과

- `rg --files -g '!docs/audit/**' -g '!docs/multi_audit/**' -g '!.git/**'` — 문서, `src/`, `frontend/`, `tests/`, migration, config 인벤토리 확인.
- `.venv/bin/python -m pytest -q` — `280 passed, 228 warnings in 9.23s`.
- `.venv/bin/ruff check src tests` — `All checks passed!`.
- `.venv/bin/mypy src` — `Success: no issues found in 58 source files`.
- `git diff --check` — 출력 없음, exit `0`.
- `ModelProfileCreateRequest` 및 `ChatProfileData` 경계 probe — `context_window_tokens`를 API 요청에 넣으면 `value_error`, 빈 `ai_persona_ids`는 도메인 모델에서 `too_short`이나 API 요청 모델은 수용.
- `parse_vibe_response` 최소 객체 probe — `partial_persona_success= True`, 결과 key가 `['fixed_canon', 'generation_summary']`뿐.
- 실제 ModelCache `context_window_tokens=128000` + ChatService probe — `cached_context_window= 128000 chat_prompt_context_budget= 8192`.
- ghost reference probe — 존재하지 않는 `ai_missing/lb_missing/wb_missing`를 저장한 ChatProfile이 저장되고 prompt가 `SYS` 및 `current_input` 블록만 생성.
- failure probe — 사용자 텍스트가 `약속을 지켰다`여도 Provider/model 부재 후 `analyze_failure= failed dynamic_mode= unchanged updates= 0`.
- 두 DynamicState row API probe — `rows_inserted=2 route_exists= True route_character_id= ai_mira`로 첫 row만 반환.
- Provider health probe — `fetch_models_without_test_connection= [] health_state_attrs= []`.
- World chunk probe — 두 chunk 중 하나가 `not-json`이어도 `partial_parse_success= True entries= 1 error= ''`.
- `rg -n 'turn_result_status|scene_revision' frontend/js -g '*.js'` — 일치 결과 없음. backend route에는 같은 필드가 존재한다.

## 5. Findings

### [A01-F001] ChatProfile 참조가 저장·prompt 경계에서 검증되지 않아 콘텐츠가 조용히 사라짐

- Area: ChatProfile → PromptService → Provider prompt
- Severity: Major
- Status: Confirmed
- Summary: `ChatProfileData`는 AI persona 최소 1개를 요구하지만 REST 요청은 빈 목록을 허용한다. Service는 AI/lore/world ID의 존재·중복·활성 상태를 확인하지 않고 JSON을 저장한다. PromptService는 누락된 AI persona를 오류 없이 건너뛰므로 세션은 생성·전송되지만 실제 prompt에서는 선택 콘텐츠가 사라진다.
- Evidence:
  - `spec.md:176-190`의 `ChatProfileData.ai_persona_ids`는 `min_length=1`, lore/world ID에도 상한이 있다.
  - `src/chitchat/api/routes/profiles.py:66-83`의 `ChatProfileCreateRequest`는 `ai_persona_ids` 기본값이 빈 배열이고, prompt order만 검증한다.
  - `src/chitchat/services/profile_service.py:328-361`은 세 ID 목록을 `json.dumps()`한 뒤 저장하며 각 entity 조회가 없다.
  - `src/chitchat/services/prompt_service.py:103-138`은 `if ai and ai.enabled`인 경우만 AI persona를 추가하고, `:153-180`은 world/lore row가 없으면 빈 목록으로 진행한다.
  - deterministic probe 결과: `saved_cp= ... ai_ids=["ai_missing"] ...`; 이어서 `prompt_system='SYS'`, `blocks=[('system_base', None), ('current_input', None)]`.
  - `tests/test_profile_crud_service.py:109-120`과 `tests/test_first_run_smoke.py:235-247`은 empty/orphan profile 저장을 성공으로 고정하지만, 이 상태의 prompt 소비 실패를 검증하지 않는다.
- Expected Basis: `spec.md:76-85,176-190`의 ChatProfile 조합 계약 및 AI Audit Standard의 생산→소비→후속 효과 불변조건. 직접 요청도 같은 계약을 통과해야 API 경계가 닫힌다.
- Actual: invalid/empty AI selection과 존재하지 않는 lore/world selection이 persisted되고, prompt 단계에서 silent omission된다.
- Impact: 플레이어는 유효한 세션과 응답을 받지만 캐릭터·로어·세계관이 적용되지 않은 비유기적 대화를 받는다. 오류/복구 신호가 없어 “선택한 내용이 적용됐다”는 증거도 없다.
- Suggested Action: API와 Service가 동일한 strict projection을 사용해 필수 AI persona, 모든 referenced ID, 중복 및 활성 정책을 검증한다. 누락/비활성 참조는 저장 또는 build 단계에서 명시적 4xx로 실패시키고, 정상 fixture에서 각 source가 최종 Provider message에 나타나는 회귀 테스트를 추가한다.
- Re-audit Method: 유효/빈/ghost/disabled AI·lore·world 조합을 REST 및 Service로 각각 저장하고, 성공 경로는 각 source ID와 내용이 prompt snapshot/Provider request에 존재하는지, 실패 경로는 저장 전 4xx인지 확인한다.
- Confidence: High
- Notes: ModelProfile/Provider FK 일부는 DB engine에서 보호되지만, JSON으로 저장되는 ChatProfile 하위 참조는 별도 FK가 없어 이 finding의 대상이다.

### [A01-F002] Provider ModelCapability 생산물이 ModelProfile·prompt 예산의 권위 입력으로 소비되지 않음

- Area: Provider model metadata → ModelProfile → ChatService/PromptAssembler
- Severity: Major
- Status: Confirmed
- Summary: Provider fetch는 context/max-output/supported-parameters를 ModelCache에 저장하지만 ModelProfile 저장과 실제 chat prompt가 이를 조회하지 않는다. API의 `settings_json`은 `ModelGenerationSettings`만 허용해 `context_window_tokens`를 거부하는 반면 ChatService는 그 키를 기대하다가 8192로 fallback한다. 따라서 모델 capability를 받아온 결과와 실제 요청의 budget/parameter 검증이 끊어져 있다.
- Evidence:
  - `spec.md:955-976`은 모델 capability 기준의 visibility와 Provider disabled, capability 미로드, max output 초과, unsupported parameter 저장 거부를 명시한다.
  - `src/chitchat/services/provider_service.py:220-249`는 capability의 context/max/support 집합을 ModelCache에 기록한다.
  - `src/chitchat/api/routes/profiles.py:29-51`은 `ModelGenerationSettings.model_validate(data)`만 실행하고 capability/cache/provider 검증은 하지 않는다.
  - `src/chitchat/services/profile_service.py:285-305`는 provider/model/cache 조회 없이 받은 문자열을 그대로 ModelProfile에 저장한다.
  - `src/chitchat/services/chat_service.py:354-375`는 `settings.get('context_window_tokens', 8192)`로 예산을 정하고, Provider capability를 다시 확인하지 않는다.
  - API 경계 probe: `ModelProfileCreateRequest(... settings_json='{"context_window_tokens":128000,...}')`는 `model_request=context_rejected value_error`.
  - end-to-end deterministic probe는 cache에 `128000`을 둔 뒤에도 `chat_prompt_context_budget= 8192`를 관찰했다.
  - `frontend/js/pages/models.js:143-172`는 cache에서 model option만 만들고 context/max/support를 profile 요청에 연결하지 않는다.
- Expected Basis: `spec.md:76-79,98-103,955-976`과 `spec.md:1861-1867`의 capability-aware 저장 및 total context budget 계약.
- Actual: metadata는 cache/UI option까지만 도달하고 authoritative chat budget/setting validation에는 도달하지 않는다. 실제 context가 8192보다 작으면 과대 prompt가 Provider 오류를 만들 수 있고, 크면 불필요한 truncation이 생긴다.
- Impact: Model capability를 성공적으로 수신해도 실제 소비자가 동일 정보를 사용한다는 증거가 없다. 지원하지 않는 parameter 또는 capability 밖 max output이 runtime에서 늦게 실패할 수 있고, RP continuity source가 예산 때문에 누락될 수 있다.
- Suggested Action: capability의 canonical source와 freshness policy를 정한 뒤 ModelProfile 저장·chat 시작 모두에서 provider/model/cache 관계와 설정을 검증한다. ChatService는 current cache 또는 명시적 capability snapshot에서 context/max/support를 가져오고, 해당 값이 없거나 stale하면 명시적 오류로 중단한다.
- Re-audit Method: 작은 context/max/support fixture를 가진 각 provider에서 profile 저장과 send를 수행하여 (a) unsupported/too-large settings가 저장 전 거부되고, (b) Provider request budget이 capability와 일치하며, (c) prompt snapshot에 실제 budget/truncation provenance가 남는지 확인한다.
- Confidence: High
- Notes: SC-06b의 UI 동적 숨김 이연 자체를 finding으로 삼지 않았다. 여기서는 문서가 현재 릴리즈에서도 요구하는 API 저장 검증과 실제 prompt budget 연결만 판정했다.

### [A01-F003] VibeSmith 9섹션 parser가 부분 결과를 성공으로 승인함

- Area: Vibe text → VibeFill parser → canonical AIPersona
- Severity: Major
- Status: Confirmed
- Summary: VibeSmith 프롬프트와 PersonaCard 계약은 9개 섹션을 생성하도록 되어 있지만 parser는 `generation_summary`, `fixed_canon`, name만 확인한다. 동적·관계·행동·감정·기억·응답·일관성 섹션이 전부 빠진 응답도 성공으로 반환되어 API가 “캐릭터 생성 완료”로 저장한다.
- Evidence:
  - `spec.md:289-315,325-350`은 9섹션 PersonaCard와 동적 상태/관계/기억/다음 prompt 반영을 제품 계약으로 둔다.
  - `src/chitchat/domain/vibe_fill.py:38-160`은 시스템 응답 형식에 `generation_summary`, `fixed_canon`, `core_dynamic`, `social_model`, `behavior_rules`, `habits`, `emotional_dynamics`, `memory_policy`, `response_rules`, `coherence_report`를 모두 요구한다.
  - 같은 파일 `:209-249`는 `required_sections = ['generation_summary', 'fixed_canon']`만 검사하고 name만 추가 확인한다.
  - deterministic probe 결과: `partial_persona_success= True keys= ['fixed_canon', 'generation_summary']`.
  - `src/chitchat/api/routes/personas.py:164-210`은 parser success를 받은 뒤 누락 섹션을 빈 dict/default 문자열로 투영하여 AIPersona에 저장한다.
- Expected Basis: 프로젝트 자체 VibeSmith 출력 계약(`vibe_fill.py:38-160`, `spec.md:325-327`)과 AI Audit Standard `IMP-001`/`IMP-003`의 domain 완료와 shipped 완료 분리.
- Actual: 부분 JSON이 success가 되고, route는 완전한 카드가 생성된 것처럼 canonical row를 만든다. 테스트 `tests/test_vibe_fill.py:38-65`는 모든 섹션이 빈 object인 fixture만 사용하고 누락 성공을 거부하지 않는다.
- Impact: 사용자는 풍부한 동적 캐릭터를 생성했다고 보지만 실제 prompt/동적 state에는 기본값과 빈 섹션만 전달될 수 있다. 이후 lore/world 생성의 캐릭터 컨텍스트도 빈 정보에 기반해 연쇄 일관성이 약해진다.
- Suggested Action: parser에서 `PersonaCard` strict validation 또는 명시적 projection schema를 사용해 모든 runtime-required section과 타입을 검증하고, 실패 응답은 AIPersona 저장 전에 422로 반환한다. 완전/부분/타입오류 fixture를 추가한다.
- Re-audit Method: 최소 2-section, 각 section 누락, 잘못된 nested type, 완전한 9-section fixture를 API 경계까지 실행하여 완전 fixture만 저장·목록·prompt 연쇄로 진행되는지 확인한다.
- Confidence: High
- Notes: 최신 DD-32가 PersonaCard를 archive 호환 데이터로 유지하는 것은 확인했지만, archive가 partial generation을 성공으로 표시해도 된다는 근거는 없다.

### [A01-F004] 생성된 VibeSmith 행동·감정·기억 규칙과 초기 관계 상태가 runtime prompt/state에 투영되지 않음

- Area: canonical AIPersona/source_persona_json → PromptService/DynamicStateEngine/PostTurnAnalyzer
- Severity: Major
- Status: Confirmed
- Summary: 완전한 Vibe 결과를 저장해도 canonical runtime이 읽는 것은 AIPersona의 일부 평탄화 필드와 별도 DynamicState다. `behavior_rules`, `emotional_dynamics`, `memory_policy`, `coherence_report`, habits의 body/everyday 질감은 `source_persona_json`에만 남고 prompt에는 들어가지 않는다. 생성된 `social_model.relationship_state`도 초기 DynamicState에 전달되지 않아 기본 관계 수치로 시작한다.
- Evidence:
  - `VibeSmith_Dynamic_Persona_Generator_GPTs_Gems.md:149-167,1324-1342`는 동기·공포·적응 전략·기억·관계 상태가 응답 행동을 조절해야 한다고 명시한다.
  - `src/chitchat/api/routes/personas.py:188-210`은 source JSON을 보존하지만 AIPersona에 `core_dynamic`, 일부 `habits.speech`, `response_rules`, fixed/social/skills의 선택된 투영만 저장한다. `behavior_rules`, `emotional_dynamics`, `memory_policy`, `coherence_report`, `habits.body_language/everyday`의 별도 runtime 필드는 없다.
  - `src/chitchat/services/prompt_service.py:103-151`은 AIPersona 평탄화 열만 prompt로 만들고 `source_persona_json`을 읽지 않는다.
  - marker probe에서 source JSON에 `BEHAVIOR_MARKER`, `EMOTION_MARKER`, `MEMORY_MARKER`, `RESPONSE_MARKER`, `BODY_MARKER`, `EVERYDAY_MARKER`를 넣었지만 모두 `False`였다.
  - `src/chitchat/services/post_turn_analyzer.py:114-120`은 row가 없을 때 `create_initial_state(char_id, session_id)`만 호출한다.
  - `src/chitchat/services/dynamic_state_engine.py:69-84`의 `initial_relationship` 인자는 호출부에서 전달되지 않으며 `RelationshipState()` 기본값(신뢰 30 등)을 사용한다. 생성된 social model의 관계 수치를 읽는 코드가 없다.
  - `src/chitchat/services/dynamic_state_engine.py:162-165`는 `topic_comfort` update를 무조건 `continue`하여 VibeSmith의 9번째 관계 변수 변경도 적용하지 않는다.
- Expected Basis: `spec.md:291-315`의 VibeSmith 동적 함수·9개 관계 변수·다음 prompt 반영, VibeSmith 문서의 행동/기억/응답 규칙, 최신 `spec.md:1844-1850`의 canonical AIPersona별 live state.
- Actual: rich generated card는 archive-like JSON으로만 보존되고, canonical prompt/state가 이를 읽지 않는다. 첫 관계 상태는 생성 결과가 아니라 hard-coded defaults이고 topic comfort는 분석 입력이 와도 no-op이다.
- Impact: 생성 결과와 실제 캐릭터 행동의 인과 증거가 끊어진다. 편집기에서 행동 규칙을 바꿔도 응답이 달라지지 않고, 첫 턴 관계/주제별 반응도 Vibe 입력과 무관해 “살아있는 캐릭터”를 증명할 수 없다.
- Suggested Action: `source_persona_json`을 archive로만 둘지, runtime projection으로 모든 필드를 어떻게 매핑할지 문서 계약을 먼저 닫는다. 최소한 initial relationship/topic comfort와 행동·감정·기억·response policy의 canonical prompt/analyzer 입력을 명시하고, 각 generated marker가 첫 prompt·후속 analyzer·다음 turn에서 관찰되는 회귀 테스트를 추가한다.
- Re-audit Method: 서로 다른 Vibe 결과 두 개를 저장하고 marker/relationship 값이 (a) AIPersona row, (b) first prompt, (c) first/second post-turn analysis, (d) next prompt에 각각 영향을 주는지 비교한다. projection에서 제외할 필드는 문서에 archive-only로 명시한다.
- Confidence: High for observed omission; Medium for the exact desired projection because no current contract defines an exhaustive source-persona projection.
- Notes: 이 finding은 `source_persona_json` 보존 자체를 문제 삼지 않는다. 보존과 runtime 소비가 동일하다고 문서가 주장할 수 없다는 점을 문제 삼는다.

### [A01-F005] §19.1 keyword fallback과 DD-32/§19.2 failed-state 의미가 충돌함

- Area: PostTurnAnalyzer failure → DynamicState recovery → next-turn continuity
- Severity: Major
- Status: Needs Clarification
- Summary: 동일 제품 문서 안에서 실패 시 동적 상태 의미가 양립하지 않는다. §19.1은 기존 `_keyword_fallback_analysis()`를 유지하고 keyword가 감지한 DynamicState 변경을 허용한다고 쓰지만, 최신 remediation §19.2와 DD-32는 `failed`를 전체 state 불변으로 정의하고 keyword fallback mutation을 제거했다고 결정한다. 현재 구현은 후자에 따라 failed/unchanged/empty updates를 반환하며 helper는 runtime call graph에 연결되지 않았다.
- Evidence:
  - `spec.md:1606-1619`은 `dynamic_state_mode='keyword_fallback'`을 구조화 분석 실패 후 helper가 실행된 경우로 정의한다.
  - `spec.md:1653-1670`은 failed 상태에서 “기존 keyword fallback이 감지한 경우에만 DynamicState 변경”과 helper 유지 지침을 적는다.
  - `spec.md:1834-1859`는 remediation에서 failed는 Scene/Dynamic 전체 불변이며 durable failed result라고 정의한다.
  - `DESIGN_DECISIONS.md:968-978`의 DD-32는 “keyword fallback의 state mutation은 제거한다”고 명시한다.
  - `src/chitchat/services/post_turn_analyzer.py:315-345`의 `_fallback_result()`는 항상 `analysis_status='failed'`, `dynamic_state_mode='unchanged'`, `[]` updates를 반환한다. `:347-366` helper는 정의만 있다.
  - `src/chitchat/services/chat_service.py:544-580`에도 유사 helper가 있지만 call site가 없다. `rg -n '_keyword_fallback_analysis\\(' src/chitchat/services` 결과가 두 정의만 반환한다.
  - failure probe에서 `약속을 지켰다` 입력도 `analyze_failure= failed dynamic_mode= unchanged updates= 0`이었다.
- Expected Basis: 최신 문서 authority가 §19.2/DD-32인지, §19.1 fallback 계약이 아직 유효한지 먼저 결정되어야 한다. AI Audit Standard의 `SPEC-GAP-001`과 `Needs Spec Clarification` 규칙을 적용한다.
- Actual: 코드의 failure behavior는 DD-32/§19.2와 일치하지만 §19.1 및 helper 주석/문서와는 불일치한다. 따라서 failure/recovery의 유기적 연결을 한 결론으로 증명할 수 없다.
- Impact: 유지보수자가 §19.1을 따라 fallback mutation을 되살리면 최신 no-change 불변식을 깨고, 반대로 현재 코드를 유지하면 §19.1 acceptance를 충족하지 않는다. 실패 턴에서 continuity를 어떻게 보존하는지 사용자와 감사자가 일관되게 해석할 수 없다.
- Suggested Action: §19.2/DD-32를 최신 authority로 확정한다면 §19.1의 fallback mutation 문구, `DynamicStateMode.keyword_fallback`, dead helper와 관련 acceptance를 명시적으로 supersede/remove한다. fallback을 유지하려면 failed 결과와 transaction semantics를 다시 설계해 별도 mode와 테스트로 닫는다.
- Re-audit Method: 문서 authority와 expected failed state를 한 줄로 확정한 뒤, provider error/timeout/invalid JSON/keyword text fixture에서 status, Dynamic/Scene revision, durable TurnResult, next prompt가 같은 정책을 보이는지 재실행한다.
- Confidence: High for the contradiction; no code verdict is asserted until the contract is reconciled.
- Notes: `DESIGN_DECISIONS.md:974`를 최신 결정으로 해석하면 현재 unchanged 구현은 코드상 합리적이지만, 문서 정합성 gate는 여전히 열려 있다.

### [A01-F006] 다중 캐릭터 DynamicState와 Scene character identity가 player-visible 소비에서 축약됨

- Area: per-character DynamicState/SceneState → REST state panel/Inspector
- Severity: Major
- Status: Confirmed
- Summary: 저장·next prompt 경로는 ChatProfile의 여러 캐릭터를 순회하지만 dynamic-state REST endpoint와 UI는 세션의 첫 DynamicState 하나만 반환·표시한다. Scene State도 character ID를 반환하지만 UI가 이름으로 매핑하지 않고 ID를 직접 표시한다. 다중 캐릭터 RP에서 두 번째 이후 캐릭터의 변화는 prompt에는 들어가도 player-visible 상태/신뢰 검증에는 나타나지 않는다.
- Evidence:
  - `src/chitchat/domain/profiles.py:176-190`은 ChatProfile에서 AI persona를 최대 5개 선택할 수 있게 한다.
  - 최신 계약 `spec.md:1844-1850`은 `AIPersona별 DynamicCharacterState`를 세션 live state로 정의한다.
  - `src/chitchat/services/post_turn_analyzer.py:107-124,258-304`는 모든 `persona_ids`를 순회해 상태 후보를 만들고 update한다.
  - `src/chitchat/db/repositories.py:854-860`의 `get_by_session()`은 `scalars().first()`만 반환한다.
  - `src/chitchat/api/routes/chat.py:235-295`는 singular `character_id`, relationship, memories/events 응답만 만든다.
  - `frontend/js/pages/chat_composer.js:178-233`은 singular `state.relationship`, `state.memories`를 렌더링한다.
  - deterministic probe로 두 row를 삽입해도 결과는 `rows_inserted=2 ... route_character_id= ai_mira`였다.
  - `designs.md:1431-1434`는 Scene character ID를 현재 ChatProfile persona name으로 표시하라고 하지만 `frontend/js/pages/chat_composer.js:400-404`는 `present_character_ids.join(', ')`으로 ID를 그대로 출력한다.
  - `tests/test_multi_audit_remediation.py:565-620`은 attribution update를 검증하지만 두 캐릭터 state REST/UI 소비를 검증하지 않는다.
- Expected Basis: `spec.md:1844-1850`, `designs.md:1360-1364,1431-1434`의 multi-character live state와 이름 기반 player-visible Inspector 계약.
- Actual: first row만 반환되고 나머지 state는 UI에서 관찰되지 않는다. next prompt 자체는 `PromptService:140-151`에서 각 ID를 조회하므로 저장/행동 경로와 관찰 경로가 서로 다른 cardinality를 갖는다.
- Impact: 캐릭터별 trust/emotion/memory 변화가 적용됐는지 사용자가 확인할 수 없고, 장면 등장인물도 이름 대신 내부 ID로 보인다. 이는 상태가 “생성되고 소비된다”는 조건의 player-visible 부분을 충족하지 못해 living-world 경험의 신뢰성을 낮춘다.
- Suggested Action: 세션 dynamic-state response를 deterministic ordered list/map으로 확장하고 캐릭터 이름을 canonical ID로 매핑해 UI가 모두 표시하게 한다. Scene State에서도 같은 mapping helper를 공유하고 missing mapping만 ID fallback으로 남긴다.
- Re-audit Method: 2~5개 persona, 서로 다른 state marker/감정/기억을 저장한 뒤 REST response, panel, Scene Inspector, next prompt가 같은 ID→name cardinality와 순서를 유지하는지 browser/API fixture로 확인한다.
- Confidence: High for first-row truncation and ID rendering; Medium for severity if product explicitly decides to expose only a primary character, because that primary-only policy is not documented.
- Notes: underlying prompt consumption of all available rows is a positive path, but it does not repair the singular player-visible contract.

### [A01-F007] Provider health 결과가 ephemeral하여 models fetch가 상태 머신을 우회함

- Area: Provider setup state → model cache → ModelProfile
- Severity: Major
- Status: Confirmed
- Summary: 문서상 `models_fetched`는 성공적인 `connection_tested` 뒤에만 허용되지만 ProviderService는 health 결과를 저장하지 않고 fetch_models를 독립 실행한다. REST와 UI 모두 fetch 버튼을 항상 노출하므로 실패/미실행 health에서도 모델 목록을 patch할 수 있다.
- Evidence:
  - `spec.md:1117-1133`은 `secret_saved → connection_tested → models_fetched` 순서와 health 없는 fetch를 invalid transition으로 정의한다.
  - `spec.md:1346-1354`는 Fetch Models enabled condition을 `last health ok`로 둔다.
  - `src/chitchat/services/provider_service.py:159-186`의 `test_connection()`은 `ProviderHealth`를 반환할 뿐 저장하지 않는다.
  - 같은 파일 `:190-221`의 `fetch_models()`는 provider/key/adapter만 확인하고 `test_connection` 또는 last-health 조회가 없다. Service에 health state field도 없다.
  - `src/chitchat/api/routes/providers.py:164-210`의 test/fetch endpoint는 독립 호출이다.
  - `frontend/js/pages/providers.js:76-79,158-174`는 health 결과를 로컬 상태로 보존하지 않고 Fetch 버튼을 항상 만든다.
  - deterministic fake adapter probe에서 test_connection 없이도 `fetch_models_without_test_connection= [] health_state_attrs= []`로 성공했다.
- Expected Basis: `spec.md:1117-1133,1346-1354`의 procedural state contract 및 AI Audit Standard `DBG-001`.
- Actual: health는 응답 toast에서 소멸하고 fetch가 직접 Provider API를 호출해 cache를 교체한다. 실패 health→fetch도 명시적 state error가 아니다.
- Impact: API/사용자 절차가 문서와 달라 unverified endpoint의 모델이 cache에 들어갈 수 있다. 이후 ModelProfile이 그 cache를 사용해도 connection proof와 모델 목록 proof의 인과 연결이 없다.
- Suggested Action: last successful health와 profile/key/base URL revision을 함께 저장하거나 test+fetch를 한 service transaction/state transition으로 묶는다. health가 없거나 profile 변경 뒤 stale이면 fetch를 409/422로 거부하고 UI는 명확한 단계/복구 CTA를 보여준다.
- Re-audit Method: test 미실행, failed test, key/base URL 수정 후 stale health, successful test→fetch 시나리오를 API와 UI에서 실행해 cache 변경 가능 여부와 state diagnostics를 검증한다.
- Confidence: High
- Notes: 모델 fetch 자체가 다시 Provider에 도달하는 것은 확인했지만, 이것은 문서가 요구하는 connection-tested 선행 상태를 대체하지 않는다.

### [A01-F008] Vibe Fill 요청의 `output_language` 필드가 소비되지 않음

- Area: persona UI input → `/personas/vibe-fill` → VibeFillService prompt
- Severity: Minor
- Status: Confirmed
- Summary: Vibe persona modal이 선택한 언어를 요청 body로 보내고 route schema도 받지만, route가 service에 전달하지 않는다. Service는 전역 `UserPreferences.vibe_output_language`만 읽으므로 modal의 per-request 선택은 무효다.
- Evidence:
  - `src/chitchat/api/routes/personas.py:58-64`의 `VibeFillRequest`에 `output_language`가 있다.
  - `src/chitchat/api/routes/personas.py:164-169`의 service 호출에는 `output_language` 인자가 없다.
  - `src/chitchat/services/vibe_fill_service.py:70-75`의 `generate_persona` signature에도 해당 인자가 없고, `:110-116`에서 전역 preference를 읽는다.
  - `frontend/js/pages/personas.js:152-157,208-213`는 언어 선택을 body에 넣어 보낸다.
  - signature probe 결과: `request_has_output_language= True`, `service_accepts_output_language= False`.
- Expected Basis: UI에서 사용자가 선택한 request field가 실제 생성 prompt에 영향을 주어야 한다는 API 생산→소비 불변조건. 전역 설정을 canonical로 할 경우 per-request field를 노출하지 않아야 한다.
- Actual: modal에서 `English`를 선택해도 global preference가 `ko`이면 service system prompt는 한국어 지시를 사용한다.
- Impact: 생성 결과가 사용자의 명시적 선택과 다를 수 있고, 콘텐츠 생성 성공 toast가 실제 requested language 적용을 증명하지 못한다.
- Suggested Action: 언어 source of truth를 전역 설정 또는 request 중 하나로 정하고, request를 택하면 persona/lore/world 생성 함수 전체에 strict language parameter를 전달한다. 둘 중 하나를 제거하고 경계 테스트를 추가한다.
- Re-audit Method: global ko/request en, global en/request ko, invalid language를 mock Provider prompt에서 비교해 실제 system prompt와 반환 콘텐츠 언어 정책이 일치하는지 확인한다.
- Confidence: High
- Notes: settings page의 전역 `vibe_output_language` 자체는 저장/로드 경로가 있으므로, 이 finding은 per-request duplicate field에 한정한다.

### [A01-F009] World Vibe Fill chunk 일부 실패가 성공·완료로 축약됨

- Area: world Vibe generation chunks → route persistence → UI result
- Severity: Minor
- Status: Confirmed
- Summary: 선택한 여러 category chunk 중 하나가 JSON parse 실패해도 이전 결과가 있으면 `WorldFillResult.success=True`로 반환되고 parse failure는 error에 반영되지 않는다. Route는 partial/error 정보를 버리고 모든 반환 entry를 저장하며 UI는 개수만 성공으로 표시한다.
- Evidence:
  - `spec.md:339-350`은 category chunk 연쇄와 이전 결과 제목 주입을 제품 흐름으로 정의한다.
  - `src/chitchat/services/vibe_fill_service.py:510-520`은 chunk parse failure를 log만 하고 계속한다.
  - `:521-536`은 하나라도 `all_entries`가 있으면 `success=True`, 빈 error로 반환한다.
  - LLM exception path `:495-504`도 prior entries가 있으면 success=True와 error를 함께 반환하지만, route가 error를 소비하지 않는다.
  - `src/chitchat/api/routes/profiles.py:747-803`은 `result.success`만 확인하고 `result.error`/실패 chunk 목록을 응답하지 않는다.
  - deterministic two-chunk probe 결과: `partial_parse_success= True entries= 1 error= ''`.
  - `frontend/js/pages/worldbooks.js:424-449`는 반환 entry 수만 표시하고 partial status를 표시하지 않는다.
- Expected Basis: 선택한 category 모두를 대상으로 하는 `spec.md:339-346` 연쇄 생성과 “각 생산물이 소비/효과까지 증거되어야 한다”는 audit contract. 부분 성공은 명시적 상태여야 한다.
- Actual: 일부 category가 빠져도 200 응답과 정상 생성 toast가 가능하며 어떤 category가 적용되지 않았는지 소비자가 알 수 없다.
- Impact: 사용자가 세계관을 완성했다고 오인하고 이후 chat prompt에는 일부 world entries만 들어간다. 연쇄 일관성·완성도 판단이 불가능하다.
- Suggested Action: `complete | partial | failed`와 failed chunk/category/error를 public result에 포함하고 route/UI가 경고와 저장 범위를 표시한다. partial 저장을 허용할지, 전체 atomic 저장을 할지 문서로 결정한다.
- Re-audit Method: first/middle/last chunk parse·Provider failure fixture에서 HTTP status, saved row 수, error/partial metadata, 다음 prompt world blocks가 모두 동일한 진단을 보이는지 확인한다.
- Confidence: High for hidden parse partial; Medium for whether partial persistence itself is allowed, which needs an explicit contract.
- Notes: 기존 chunk 결과를 보존하려는 의도는 코드 주석에 있으나, partial completion을 성공으로 표시하는 public contract는 닫혀 있지 않다.

### [A01-F010] WebSocket done의 `turn_result_status`·`scene_revision`이 frontend 상태 배지로 소비되지 않음

- Area: post-turn completion payload → chat UI trust/observability
- Severity: Minor
- Status: Confirmed
- Summary: backend는 후처리 결과 status/revision을 WebSocket `done`에 넣지만 frontend는 이를 읽지 않는다. 문서·디자인은 applied/no_change/failed 배지를 요구하므로, 완료 payload의 중요한 causal effect가 player-visible UI에 도달하지 않는다.
- Evidence:
  - `src/chitchat/api/routes/chat.py:539-560`은 `turn_result_status`, `scene_revision`을 `done` payload에 보낸다.
  - `spec.md:1739-1750`은 두 필드를 WebSocket 계약으로 정의한다.
  - `designs.md:1372-1380,1446-1453`은 done 필드를 분석 상태 배지와 revision 표시로 소비하도록 요구한다.
  - `frontend/js/pages/chat_composer.js:60-93`의 done handler는 message_id/button/refresh만 처리하고 두 필드를 읽지 않는다.
  - `rg -n 'turn_result_status|scene_revision' frontend/js -g '*.js'`는 일치 결과가 없었다.
  - 현재 frontend는 Turn Result를 별도 GET으로 열었을 때만 `analysis_status`를 표시한다(`chat_composer.js:461-535`).
- Expected Basis: WebSocket 완료 데이터의 생산→UI 소비 계약과 `designs.md:1376-1379` 상태 배지 정책.
- Actual: failed 후처리도 일반 done처럼 보이며, 사용자는 응답이 저장됐지만 Scene/Dynamic이 적용되지 않았는지 즉시 알 수 없다.
- Impact: RP continuity가 다음 턴에 적용되었는지 확인할 수 없고, 상태 미적용을 정상 응답으로 오인할 수 있다. Inspector를 수동으로 열어야만 실패를 발견한다.
- Suggested Action: done handler가 status/revision을 검증하고 assistant bubble 또는 상태 패널에 escaped textual badge를 추가한다. unknown status는 fail-visible로 처리하고 기존 done consumer compatibility를 유지한다.
- Re-audit Method: applied/no_change/failed/cancelled payload fixture를 frontend handler에 넣어 badge text, revision, refresh 횟수, 기존 message rendering이 모두 기대대로 동작하는지 확인한다.
- Confidence: High
- Notes: underlying DB TurnResult/SceneState 저장과 별도 Inspector GET은 존재하므로, 이 finding은 completion metadata의 UI 소비 누락에 한정한다.

## 6. Uncertainties and Clarifications Needed

1. `spec.md:1653-1670`과 `spec.md:1852-1859`/`DESIGN_DECISIONS.md:974`의 failure/fallback 의미를 하나의 최신 계약으로 확정해야 한다(A01-F005). 현재 코드가 DD-32를 따른다는 사실만으로 문서 모순이 해소되지는 않는다.
2. `source_persona_json`이 VibeSmith 9섹션의 archive-only 보존인지, runtime projection의 원천인지 문서가 명시해야 한다(A01-F004). DD-32는 archive compatibility를 말하지만 행동·기억·관계 필드의 최소 runtime projection은 닫지 않았다.
3. DynamicState UI가 primary character 하나만 보여주는 의도라면 `primary` 선정·나머지 조회 방식·다중 캐릭터 플레이어 경험을 `designs.md`와 API에 명시해야 한다(A01-F006). 현재 ChatProfile/분석 계약은 복수 캐릭터다.
4. World Vibe Fill partial chunk persistence가 허용되는지, 허용된다면 success/error/재시도 의미가 무엇인지 명세가 없다(A01-F009).
5. `spec.md:1490` 및 제품 문서는 v1.2 기능 구현/전체 gate HOLD snapshot을 함께 말한다. 이 보고서는 그 snapshot을 재사용하지 않고 현재 source/docs와 결정적 명령만 판정했다. 실제 browser/Provider/packaged evidence가 없으므로 RP의 장기 생동감·사실성·사용자 만족을 증명하지 않는다.

## 7. Perspective Decision

- Decision: `HOLD` for the assigned organic-contract perspective; not a whole-project final verdict.
- Proven positive causal paths:
  - Provider adapters have a common request/chunk contract and mock tests; full local suite passed.
  - Valid ChatProfile source rows are loaded by PromptService; world entries are always inserted when selected/enabled and lore entries are keyword-matched.
  - A persisted SceneState and an existing per-character DynamicState are read into the next prompt; `tests/test_multi_audit_remediation.py:514-548` demonstrates fact/hook/emotion reach the assembled prompt.
  - Successful post-turn character attribution is bounded and transaction/idempotency/CAS tests pass (`tests/test_multi_audit_remediation.py:259-305,565-620`).
  - Assistant messages and prompt snapshots are stored before post-turn processing (`src/chitchat/services/chat_service.py:407-431`), and TurnResult/SceneState APIs exist.
- Blocking reasons:
  - A01-F001 and A01-F002 leave profile and capability contracts open at the exact boundaries where generated choices become provider input.
  - A01-F003 and A01-F004 prevent proof that VibeSmith content is both complete and behaviorally consumed.
  - A01-F006 leaves multi-character live state partly unobservable to the player, while A01-F007 permits a documented setup transition to be bypassed.
  - A01-F005 is an unresolved authority conflict over failure recovery; A01-F008–F010 are lower-severity but direct producer/consumer omissions.
- Scope limitation: `pytest`/ruff/mypy success is deterministic local evidence, not proof of real external provider behavior, browser wiring, packaged runtime, or long-term subjective RP experience. Until the Major findings and the failure contract are resolved and re-audited across source, API, prompt, state, and UI, the project cannot be certified as an organically connected living RP world.
