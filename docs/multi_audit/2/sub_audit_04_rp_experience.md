# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: `2`
- Perspective: `A04 — RP experience / UI / browser`
- User Goal:
  - 모든 구성요소가 실제로 연결되어 유기적으로 동작하는지 확인
  - API 수신·소비·영속화·다음 턴 반영 흐름 확인
  - Vibe 콘텐츠 생성·소비·실제 적용 확인
  - 사용자가 연결된 생활형 RP 세계에서 삶과 모험을 실제로 이어갈 수 있는지 확인
- Audit Basis: Standard-backed / Goal-driven
- Standard Path: `/mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md`
- Report Contract: `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Evidence date: `2026-08-29` (Asia/Seoul)
- Method: 현재 소스·통제 문서 정적 대조, 임시 앱 데이터 디렉터리를 사용한 로컬 부팅/REST smoke, read-only Chrome headless DOM/screenshot 확인

## 2. Assigned Scope

다음의 사용자-visible 흐름을 독립적으로 추적했다.

```text
Provider/Model/Persona/Lore/World/ChatProfile setup
  -> API/REST/WS
  -> DB and VibeFill persistence
  -> PromptService / Provider stream
  -> assistant message + post-turn state
  -> Prompt/Turn/Scene/Dynamic inspector
  -> next-turn prompt continuity
```

- SPA 내비게이션, 첫 실행/빈 상태, Provider·Model·AI Persona·Lorebook·Worldbook·ChatProfile 설정
- Vibe Fill Phase 1(캐릭터), Phase 2(로어북), Phase 3(월드북) UX와 결과 소비
- 세션 생성, Send/Stop, WebSocket 완료·실패, history cursor pagination, snapshot/turn/scene/dynamic inspector
- loading/error/recovery 상태, responsive layout, 접근성 이름·키보드 경로, 네트워크/콘솔 경로

## 3. Excluded and Uninspected Scope

- 사용자 지시대로 `docs/audit/**`, `docs/multi_audit/**`의 기존 파일과 기존 감사 결론은 읽지 않았다. 이 보고서 파일만 생성한다.
- Gemini/OpenRouter 유료·외부 요청, 실제 API key, LM Studio 서버, 실제 provider 품질과 장기 주관적 즐거움은 검증하지 않았다. 이런 항목은 코드 구조와 mock 가능 지점만 확인했다.
- read-only 범위를 지키기 위해 브라우저에서 form submit, 생성/삭제, Send, Vibe Fill, WS mutation을 실행하지 않았다. 따라서 seeded multi-turn browser workflow와 실제 스트리밍 화면은 미실행이다.
- Chrome DevTools MCP/Playwright callable surface는 이 실행에서 제공되지 않아 native `google-chrome --headless`의 DOM dump와 screenshot으로 대체했다. cookies, localStorage, sessionStorage, credential material은 읽지 않았다.
- 소스·테스트·설정·제품 DB·빌드 산출물은 수정하지 않았다. 앱 부팅은 별도 임시 `CHITCHAT_APP_DATA_DIR`를 사용했다.

## 4. Evidence Examined

### 통제 문서와 소스

- `AGENTS.md` 전체
- `AI_AUDIT_DOC_STANDARD.md` 전체
- `spec.md` (특히 §§2.1, 5.4, 12, 13, 15, 19.1–19.2)
- `designs.md` (특히 §§4, 9–10, 13–14, 18)
- `implementation_summary.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`, `README.md`
- `frontend/index.html`, `frontend/js/app.js`, `frontend/js/api.js`, `frontend/js/store.js`
- `frontend/js/pages/chat*.js`, `providers.js`, `models.js`, `personas.js`, `lorebooks.js`, `worldbooks.js`, `chat_profiles.js`, `prompt_order.js`, `settings.js`
- `frontend/css/layout.css`, `frontend/css/components.css`, `frontend/css/variables.css`
- `src/chitchat/api/app.py`, `api/routes/chat.py`, `api/routes/personas.py`, `api/routes/profiles.py`, `api/routes/providers.py`, `api/routes/settings.py`
- `src/chitchat/services/chat_service.py`, `prompt_service.py`, `post_turn_analyzer.py`, `dynamic_state_engine.py`, `vibe_fill_service.py`, `profile_service.py`
- `src/chitchat/domain/vibe_fill.py`, `domain/scene.py`, `domain/prompt_assembler.py`, `domain/prompt_order.py`, `domain/profiles.py`
- `src/chitchat/db/repositories.py`, `db/models.py`
- `tests/` 전체 목록 및 관련 acceptance/remediation tests

### 실행 명령과 결과

- `rg --files -g '!docs/audit/**' -g '!docs/multi_audit/**' -g '!.git/**' | sort` — 소스/문서/프론트/테스트 인벤토리 확인
- `./.venv/bin/pytest -q` — `280 passed`, `228 warnings`, `9.12s`; 테스트는 Python/backend 중심이고 browser/DOM workflow test는 없다.
- `./.venv/bin/ruff check src tests` — `All checks passed!`
- `./.venv/bin/mypy src` — `Success: no issues found in 58 source files`
- 임시 데이터 디렉터리로 `uvicorn chitchat.api.app:create_app --factory --host 127.0.0.1 --port 8000` 기동 — `/api/health` `200`, version `1.1.3`; empty setup API들은 정상적으로 빈 배열을 반환
- read-only `curl` 확인: `/api/providers`, `/api/model-profiles`, `/api/user-personas`, `/api/personas`, `/api/chat-profiles`, `/api/sessions`는 `200 []`; `/api/settings`는 기본 설정을 반환
- `google-chrome --headless=new --no-sandbox --disable-gpu --window-size=1440,900 --virtual-time-budget=3000 --screenshot=/tmp/chitchat-a04-1440.png http://127.0.0.1:8000/`
- 동일 명령을 `768x900`, `320x700`으로 실행: `/tmp/chitchat-a04-768.png`, `/tmp/chitchat-a04-320.png` (스크린샷은 제품 트리 외부)
- `google-chrome ... --dump-dom http://127.0.0.1:8000/` — ES module 초기화 후 `v1.1.3`, 채팅 빈 상태 DOM 확인

## 5. Findings

### [A04-F001] Vibe Fill의 화면별 출력 언어 선택이 실제 생성 요청에 전달되지 않음

- Area: Vibe Fill Phase 1, user control, API-to-provider consumption
- Severity: Major
- Status: Confirmed
- Summary: 캐릭터 생성 모달은 `vf-lang`에서 언어를 선택해 `output_language`를 POST하지만, API와 서비스가 그 값을 버리고 전역 `UserPreferences` 값만 사용한다.
- Evidence:
  - `frontend/js/pages/personas.js:153-158`에 출력 언어 select가 있고 `:208-213`에서 `output_language`를 보낸다.
  - `src/chitchat/api/routes/personas.py:58-64`는 필드를 받지만 `:164-169`의 `generate_persona()` 호출에는 전달하지 않는다.
  - `src/chitchat/services/vibe_fill_service.py:110-116`은 매 요청 값을 쓰지 않고 `UserPreferences.instance().vibe_output_language`로 시스템 프롬프트를 만든다.
  - `src/chitchat/domain/vibe_fill.py:178-184`에는 명시적 언어 인자를 처리할 수 있는 함수가 있으나 이 경로와 연결되지 않는다.
- Expected Basis: 사용자 입력/선택은 생성 결과에 영향을 주어야 하며, `spec.md:74-85`의 Vibe/Persona 목표와 UI의 명시적 언어 선택은 실제 provider prompt에 반영되어야 한다.
- Actual: 전역 설정이 `ko`인 상태에서 모달에서 `English`를 선택해도 캐릭터 출력은 전역 `ko` 설정으로 생성된다. Lore/World Fill도 서비스 전역 설정을 읽으며 per-run language 선택이 없다.
- Impact: 사용자가 선택한 언어와 생성/저장/후속 prompt에 소비되는 내용이 달라져 Vibe 콘텐츠의 예측 가능성과 재사용성이 깨진다.
- Suggested Action: `output_language`를 API→각 `generate_*` 메서드→`get_*_system_prompt()`까지 전달하고 `ko|en`을 경계에서 검증하거나, per-run select를 제거하고 전역 설정임을 UI에 명시한다.
- Re-audit Method: mock provider가 받은 첫 system message를 모달 언어별로 캡처해 `English`/`한국어` 지시가 각각 일치하는지 확인하고 저장된 persona/lore/world 결과 언어를 비교한다.
- Confidence: High
- Notes: 설정 페이지의 전역 Vibe 언어 자체는 저장되지만, 이 finding은 화면에서 별도로 제공한 per-run 선택의 고아 입력에 관한 것이다.

### [A04-F002] Vibe Fill 결과가 사용자 검토·선택 전에 자동 영속화됨

- Area: Vibe Fill agency, recoverability, content lifecycle
- Severity: Major
- Status: Confirmed
- Summary: 생성 결과를 사용자에게 보여주기 전에 서버가 canonical Persona/Lore/World row를 저장한다. 생성된 항목별 accept/reject 또는 draft review 단계가 없다.
- Evidence:
  - `src/chitchat/api/routes/personas.py:164-210`은 LLM 결과를 받은 즉시 `profile_service.save_ai_persona()`를 호출하고, 그 뒤 `PersonaSummaryResponse`를 반환한다.
  - `src/chitchat/api/routes/profiles.py:723-738`은 모든 lore result를 loop로 저장하고, `:784-797`은 모든 world result를 저장한다.
  - `frontend/js/pages/personas.js:215-229`, `lorebooks.js:383-400`, `worldbooks.js:433-449`의 preview는 이미 저장된 응답을 표시할 뿐, 항목 선택/승인 CTA가 없다.
  - `implementation_summary.md:228-230`은 Lore/World에 대해 “임시 목록 → UI에서 체크 항목만 Append DB”라고 설명하지만 현재 UI/API에는 그 단계가 없다.
  - `designs.md:577-585`는 Persona에 대해 결과 검토 후 Save를 정의한다. 반면 `designs.md:601-611`, `:644-656`은 Lore/World 자동 저장이라고 적어 통제 문서끼리 agency 계약이 충돌한다.
- Expected Basis: 공유 계약의 agency preservation/recoverable failure, `designs.md:577-585`의 검토 후 저장 흐름, `implementation_summary.md:228-230`의 draft/select 설명.
- Actual: 잘못되거나 원치 않는 AI 결과도 API 응답 전에 DB에 들어간다. 사용자는 사후 편집/삭제만 할 수 있고, 월드북처럼 여러 엔트리를 생성하는 요청에서 개별 선택이 불가능하다.
- Impact: Vibe 결과가 실제 RP 세계에 의도치 않게 주입될 수 있고, 사용자의 설정·세계관 통제권과 실패 복구성이 낮아진다. 결과가 자동 저장된다는 문서 해석을 확정할 수 없어 specification drift도 남는다.
- Suggested Action: 생성 API를 draft 결과 반환으로 분리하고 항목별 선택/승인 후 transaction으로 append한다. 자동 저장을 의도한 제품이면 spec/designs/summary에서 review/selection 문구를 제거하고 명시적 undo·삭제 정책을 계약으로 닫는다.
- Re-audit Method: mock Vibe response에 2개 항목을 반환한 뒤 하나만 승인했을 때 DB row가 정확히 1개인지, 취소/네트워크 실패 시 row가 0개인지 확인한다.
- Confidence: High
- Notes: 이 finding의 “자동 저장 사실”은 확정이다. 자동 저장을 허용할지 여부는 문서 충돌 때문에 별도 `Needs Spec Clarification`이 필요하다.

### [A04-F003] World Vibe Fill의 부분 실패와 진행 상태가 사용자에게 숨겨짐

- Area: Vibe Fill Phase 3, loading/error/recovery, world continuity
- Severity: Major
- Status: Confirmed
- Summary: 2~3개 카테고리 청크를 여러 번 호출하지만 route는 부분 성공의 `error`와 진행률을 노출하지 않는다. UI는 일부만 생성된 세계를 “완료”로 표시한다.
- Evidence:
  - `src/chitchat/services/vibe_fill_service.py:495-503`은 후속 청크가 실패해도 이전 결과가 있으면 `success=True`와 `error` 문자열을 함께 반환한다.
  - `src/chitchat/api/routes/profiles.py:771-779`은 `progress_callback`을 연결하지 않고, `:781-803`은 `result.success`만 검사해 `result.error`를 버린 뒤 결과를 저장한다.
  - `frontend/js/pages/worldbooks.js:419-431`은 버튼 텍스트만 고정된 “생성 중...”으로 바꾸고, `:435-449`는 응답을 항상 “생성 완료”로 표시한다. 청크별 진행률·부분 실패·재시도·취소 CTA가 없다.
  - `designs.md:1094-1098`은 진행률과 기존 캐시 보존을 요구하고, `:644-656`은 다중 청크의 연쇄 생성을 문서화한다.
- Expected Basis: 다중 호출은 각 단계의 상태와 부분 실패를 사용자가 구분할 수 있어야 하며, `designs.md:1094-1106`의 loading/error 기준과 shared recoverable failure 조건을 따른다.
- Actual: 청크 2 이후 실패 시 청크 1 엔트리는 저장되지만 UI는 실패/부분 성공을 구분하지 않는다. 파싱 실패가 섞인 경우도 사용자에게 경고가 없다.
- Impact: 사용자는 세계관이 완성됐다고 믿고 불완전한 규칙·지리·문화로 RP를 시작한다. 이후 prompt에 삽입되는 세계가 부분 생성인지 알 수 없어 인과성과 탐험 선택의 신뢰가 떨어진다.
- Suggested Action: progress/error를 API 응답 계약에 포함하고 각 청크 결과를 draft로 보존한다. 성공·부분 성공·실패를 별도 상태 배지로 보여주며 cancel/retry와 저장 범위를 명시한다.
- Re-audit Method: deterministic adapter가 2번째 청크에서 실패하는 fixture로 route/UI를 실행해 `partial` 상태, 저장된 row 수, 사용자 경고 및 재시도 동작을 확인한다.
- Confidence: High

### [A04-F004] UserPersona 설정 화면이 없고 새 세션이 generic 사용자로 자동 생성됨

- Area: navigation, user agency, prompt input
- Severity: Major
- Status: Confirmed
- Summary: 명세에 있는 UserPersona CRUD 화면/내비게이션이 SPA에 없으며, 사용자가 아무 UserPersona도 만들 수 없는 첫 실행에서는 세션 생성 모달이 `기본 사용자`를 자동 생성한다.
- Evidence:
  - `spec.md:80-83`, `spec.md:1354-1363`은 UserPersona 저장과 세션 전 선택을 요구한다.
  - `designs.md:120-132`에는 `user_personas` 화면이 별도 항목으로 있다.
  - `frontend/index.html:21-33`와 `frontend/js/app.js:36-46`에는 AI `personas` route만 있고 `user_personas` page/내비게이션이 없다.
  - `frontend/js/pages/chat_session.js:155-201`은 UserPersona 목록이 비어도 hidden `__auto_create__`를 삽입하고 `:227-234`에서 description만 가진 “기본 사용자”를 POST한다.
  - backend에 UserPersona create/delete (`src/chitchat/api/routes/profiles.py:175-219`)는 있지만 update UI와 PUT route가 없다. 따라서 생성된 기본 profile의 `speaking_style`/`boundaries`를 사용자가 조정할 경로가 없다.
- Expected Basis: 사용자가 자신의 말투·경계·정체성을 설정해 prompt에 연결하고, `designs.md:10.4`와 `spec.md:1355`의 Save/선택 계약을 이용할 수 있어야 한다.
- Actual: 새 사용자의 RP prompt에는 generic description만 들어가고, 사용자의 경계와 말투는 빈 값이다. 세션 모달에서 선택할 수 있는 것은 사전에 외부/API로 만든 UserPersona뿐이다.
- Impact: 사용자 agency와 안전 경계가 prompt에 도달하지 않으며, 실제 생활형 RP에서 사용자가 어떤 사람으로 참여하는지 제어할 수 없다.
- Suggested Action: UserPersona 목록/편집 page와 PUT API를 제공하고, 새 세션 modal에서 자동 생성 대신 명시적 setup CTA 또는 완전한 inline editor를 제공한다. 자동 fallback이 필요하면 저장 전에 description/style/boundaries를 확인시킨다.
- Re-audit Method: fresh data에서 UI만으로 UserPersona를 생성·수정하고 ChatProfile/Session prompt snapshot에 description, speaking_style, boundaries가 들어가는지 확인한다.
- Confidence: High

### [A04-F005] Prompt Inspector가 요청 전 확인을 제공하지 않고 provider payload 본문도 보존하지 않음

- Area: prompt trust, API consumption, inspector
- Severity: Major
- Status: Confirmed
- Summary: 현재 Inspector는 assistant 응답 완료 후에만 열리며, snapshot에는 block kind/token/source 같은 메타데이터만 있어 실제 provider에 전달된 system/history/current message 본문을 검증할 수 없다.
- Evidence:
  - `spec.md:74-85`는 실제 응답 요청 직전 조합 prompt와 lore match를 Inspector에서 확인하도록 한다.
  - `frontend/js/pages/chat.js:24-69`에는 Send 전 prompt preview CTA가 없다. `frontend/js/pages/chat_composer.js:60-87`에서 `done` 이후에만 `showPromptSnapshot()`을 자동 호출한다.
  - `src/chitchat/services/chat_service.py:212-231`의 snapshot은 `prompt_order`, block의 `kind/token_estimate/source_id`, ID/카운트/usage를 저장하고 block content나 assembled `messages`를 저장하지 않는다.
  - `frontend/js/pages/chat_composer.js:288-380`의 renderer도 block kind/token, lore/truncation ID, profile/model 메타만 표시한다. `designs.md:393-405`의 Blocks/Messages/Lore/Truncated/Raw 탭과 `:1340-1351`의 Inspector 흐름이 닫히지 않았다.
- Expected Basis: 사용자가 provider 호출 전에 설정·lore·world·history·scene이 실제로 소비되는지 확인해야 하며, `designs.md:393-405`, `:1340-1453`의 inspector contract를 따른다.
- Actual: 잘못된 persona/world/lore 또는 history trimming을 응답이 끝난 뒤에야 메타 수준으로 볼 수 있다. 실제 payload 본문·최종 role 순서·scene/dynamic block 내용은 UI/저장 snapshot에서 재현할 수 없다.
- Impact: “모든 구성요소가 연결되어 실제로 적용됐다”는 주장을 독립적으로 검증할 수 없고, 사용자는 응답을 받은 뒤에야 고아 설정을 발견한다.
- Suggested Action: Send 전 read-only preview를 제공하고, bounded block/message content와 source IDs를 snapshot에 저장한다. Inspector 탭을 `designs.md` 계약에 맞춰 렌더링하되 hard cap을 유지한다.
- Re-audit Method: mock provider가 받은 `ChatCompletionRequest.messages`와 Inspector의 Blocks/Messages/Raw를 byte/role 순서까지 비교한다. Send 이전 preview와 done 이후 snapshot이 일치하는지 확인한다.
- Confidence: High

### [A04-F006] 첫 no-change/후처리 실패 턴에는 DynamicCharacterState가 영속화되지 않음

- Area: dynamic continuity, failure semantics, next-turn behavior
- Severity: Major
- Status: Confirmed
- Summary: 세션 생성은 SceneState만 만들고, analyzer가 실제 character update를 반환하지 않으면 새로 만든 dynamic state를 DB에 넘기지 않는다. 후처리 실패 시 keyword fallback도 호출되지 않는다.
- Evidence:
  - `src/chitchat/services/chat_service.py:72-81`은 세션 생성 시 `SceneState`만 `create_with_scene()`로 만든다.
  - `src/chitchat/services/post_turn_analyzer.py:112-120`은 row가 없으면 initial state를 메모리에서 만들지만, `:259-304`에서 `updates_by_id`가 있는 state만 `updated_states`에 append한다.
  - 실패/no-change 경로 `src/chitchat/services/post_turn_analyzer.py:315-345`의 `_fallback_result()`는 `updated_states=[]`를 반환한다. `ChatService._keyword_fallback_analysis()`는 `:544-580`에 정의되어 있지만 call site가 없다.
  - 다음 prompt는 `src/chitchat/services/prompt_service.py:140-151`에서 DB dynamic row가 있을 때만 block을 만들고, API는 `src/chitchat/api/routes/chat.py:245-251`에서 row가 없으면 `exists:false`를 반환한다.
- Expected Basis: `spec.md §19.2.1–19.2.2`의 세션별 SceneState + character별 bounded DynamicState, 실패 시 assistant 보존·상태 의미 유지, 다음 턴 continuity 계약.
- Actual: 첫 대사가 no-change이거나 post-turn provider/JSON/timeout이 실패하면 관계·기억 상태 row가 없고 다음 턴에는 DynamicState block이 없다. UI에는 “아직 생성되지 않았습니다”가 표시될 수 있지만, 이것은 정상 대화 후에도 같은 상태다.
- Impact: 캐릭터가 관계/기억을 축적하며 변하는 핵심 living-world claim이 정상 대화에서도 단절된다. 실패 뒤 복구 시에도 keyword fallback 기반 변화가 적용되지 않는다.
- Suggested Action: 세션 생성 또는 첫 턴 transaction에서 허용된 모든 AIPersona의 initial state를 생성하고, no-change에서도 version/turn 불변 row를 보존할지 계약을 확정한다. 실패 시에는 명세가 허용한 조건에서만 deterministic fallback을 적용하고 그 결과를 durable하게 기록한다.
- Re-audit Method: no-change, malformed analyzer, timeout, keyword fixture를 각각 실행해 dynamic row 존재/버전, `/dynamic-state`, 다음 `ChatCompletionRequest` prompt block, failed TurnResult를 비교한다.
- Confidence: High

### [A04-F007] 다중 캐릭터 Dynamic/Scene 상태 Inspector가 일부 상태만 보여주고 continuity 필드를 누락함

- Area: multi-character RP, state inspector, attribution
- Severity: Major
- Status: Confirmed
- Summary: runtime analyzer/prompt는 ChatProfile의 여러 AI persona를 순회하지만 dynamic-state API는 세션의 첫 row 하나만 반환하고, Scene 탭은 raw ID만 표시하며 active facts/hooks를 숨긴다.
- Evidence:
  - `src/chitchat/services/post_turn_analyzer.py:107-124`, `:259-304`는 ChatProfile persona IDs 전체를 분석/업데이트한다.
  - `src/chitchat/services/prompt_service.py:103-151`도 모든 active persona의 canonical text와 dynamic blocks를 조립한다.
  - 그러나 `src/chitchat/api/routes/chat.py:245-285`는 `repos.dynamic_states.get_by_session(session_id)` 한 row만 읽고 관계 bars/memories/events 하나만 반환한다.
  - `frontend/js/pages/chat_composer.js:191-230`은 `state.relationship` 하나를 표시하며 character name/selector가 없다.
  - `frontend/js/pages/chat_composer.js:395-427`은 Scene의 `present_character_ids`를 raw comma-joined ID로 출력하고 `active_facts`, `unresolved_hooks`를 렌더링하지 않는다. API 응답에는 두 필드가 `src/chitchat/api/routes/chat.py:317-326`으로 포함된다.
  - `designs.md:1431-1434`는 persona 이름 매핑, 최신 Scene 명시, 상태 표시를 요구한다.
- Expected Basis: 사용자가 선택한 모든 캐릭터의 변경과 현재 장면 continuity를 확인하고 다음 행동을 선택할 수 있어야 한다. 이는 `spec.md §19.2.1`, `designs.md §18.6`의 bounded state/Inspector 계약이다.
- Actual: 두 캐릭터 중 하나의 관계 변화만 보이거나 임의의 첫 row가 표시된다. 장면의 사실/미해결 훅은 Scene 탭에서 사라지고, 사용자는 opaque `ai_...` ID를 본다.
- Impact: 다중 NPC RP의 attribution과 causal agency가 숨겨져 사용자가 어떤 캐릭터가 무엇을 기억하는지, 어떤 훅이 살아있는지 판단할 수 없다.
- Suggested Action: session-scoped dynamic state list와 character selector/sections를 API·UI에 제공하고, Scene 탭에서 persona name 매핑과 active facts/hooks를 bounded 순서로 표시한다. selected message의 과거 결과와 current scene을 명시적으로 구분한다.
- Re-audit Method: 두 persona가 서로 다른 trust/memory/scene update를 반환하는 fixture로 API response와 UI 각 character section이 모두 일치하는지 확인한다.
- Confidence: High

### [A04-F008] 1023px 이하에서 Scene/Dynamic/Prompt Inspector가 통째로 숨겨짐

- Area: responsive layout, state visibility, browser UX
- Severity: Major
- Status: Confirmed
- Summary: 문서가 600–1023px overlay와 320/768 screenshot 검증을 요구하지만 CSS는 1023px 이하에서 dynamic state panel을 `display:none`으로 제거하고 대체 drawer/toggle을 제공하지 않는다.
- Evidence:
  - `frontend/css/components.css:1026-1057`의 `@media (max-width: 1023px)`에서 `.dynamic-state-panel { display: none; }`이다.
  - `frontend/js/pages/chat.js:48-70`의 상태/Scene/Inspector는 모두 이 panel 안에 있으며, compact 전용 버튼/route가 없다.
  - `designs.md:1436-1444`는 `600..1023px` overlay, `<600px` viewport/sticky tabs, tab roles/focus 이동/Escape를 요구한다.
  - 실제 headless screenshot `/tmp/chitchat-a04-768.png`, `/tmp/chitchat-a04-320.png`에서 conversation만 남고 우측 정보/Inspector가 표시되지 않았다.
- Expected Basis: 좁은 창에서도 사용자가 scene 변화와 prompt 근거를 확인할 수 있어야 한다. `designs.md:1320-1325`, `:1436-1444`의 responsive acceptance.
- Actual: 768px 및 320px에서는 상태·장면·프롬프트를 열 UI가 없다. 이는 모바일 target 제외 문구가 있던 초기 설계와 달리 현재 v1.2 contract가 명시한 compact 상태 확인을 충족하지 않는다.
- Impact: 실사용 노트북/작은 창에서 생활·모험 continuity와 실패 진단이 보이지 않아 RP agency가 화면 크기에 따라 사라진다.
- Suggested Action: 600–1023px overlay drawer와 `<600px` full-height Inspector를 구현하고 open/close focus, Escape, tab keyboard semantics를 연결한다. 단순히 panel을 숨기지 말고 scene/state data를 접근 가능하게 유지한다.
- Re-audit Method: seeded session에서 320/600/768/1023/1024/1440px screenshot + keyboard focus traversal로 Scene/Prompt/Turn tabs의 도달 가능성과 overflow를 확인한다.
- Confidence: High

### [A04-F009] 세션 상태·WS 실패·후처리 상태가 실제 사용자 복구 흐름으로 연결되지 않음

- Area: send/stop/retry, state machine, network recovery
- Severity: Major
- Status: Confirmed
- Summary: Send는 session status를 검사하지 않고, WS `onerror`는 console log만 남기며, `onclose`/retry/status badge가 없다. 서버가 보낸 `turn_result_status`도 frontend가 소비하지 않는다.
- Evidence:
  - `spec.md:1135-1156`은 Send를 `active`에서만, Stop을 `streaming`에서만 활성화하도록 한다.
  - `frontend/js/pages/chat_session.js:65-89`는 세션을 선택하면 status와 무관하게 input area를 표시하고 WS를 연결한다. `frontend/js/pages/chat_composer.js:122-125`의 `sendMessage()`는 WS OPEN만 검사하고 session status는 검사하지 않는다.
  - `src/chitchat/api/routes/chat.py:550-558`은 `done`에 `turn_result_status`/`scene_revision`을 보낸다. 그러나 `frontend/js/pages/chat_composer.js:60-93`에는 해당 필드를 읽어 status badge를 만드는 코드가 없다.
  - `frontend/js/pages/chat_composer.js:113-116`의 `onerror`는 `console.error`뿐이며 `onclose` handler, toast/banner, retry action, send state 복원이 없다.
  - `designs.md:1372-1382`는 analyzing/applied/no_change/failed badge와 stream failure 복구 안내를 요구한다.
- Expected Basis: 상태 머신 계약, `designs.md:1094-1106`의 오류/복구 안내, `designs.md:1372-1382`의 done status 소비.
- Actual: archived/failed/stopped 세션에도 Send가 시각적으로 활성일 수 있고 서버 전환 오류가 나서야 실패한다. 네트워크가 끊기면 `isStreaming`이 남아 Stop 버튼도 복구되지 않는다. post-turn 실패도 버블에서 보이지 않는다.
- Impact: 사용자는 메시지가 전송됐는지, 응답이 저장됐는지, 상태 분석이 실패했는지 알 수 없고, 재시도할 입력/CTA가 없어 실수·네트워크 오류가 RP 흐름을 끊는다.
- Suggested Action: session status를 UI 상태 source로 연결하고 Send/Stop/Archive를 명시적으로 gate한다. WS `onopen/onclose/onerror`에서 transport 상태를 복구하고, done status badge와 “응답 보존·상태 미적용” 안내를 render한다. 재전송 semantics와 duplicate user message 방지를 계약으로 닫는다.
- Re-audit Method: archived send, WS close during streaming, post-turn failed/no_change/applied payload fixture를 각각 실행해 버튼 상태·banner·message preservation·retry behavior를 검증한다.
- Confidence: High

### [A04-F010] Chat 화면을 떠나도 기존 WebSocket이 살아 있어 DOM이 사라진 뒤 예외가 발생할 수 있음

- Area: navigation lifecycle, streaming continuity, console behavior
- Severity: Major
- Status: Probable
- Summary: SPA가 채팅 DOM을 교체할 때 `chatWebSocket`을 닫거나 callback을 해제하지 않는다. 스트리밍 중 다른 페이지로 이동하면 callback이 없는 `#chat-messages`를 dereference한다.
- Evidence:
  - `frontend/js/chat.js`의 `renderChat()`는 `container.innerHTML`로 채팅 DOM을 교체하지만 기존 WS cleanup/exported disconnect가 없다 (`:23-75`).
  - `frontend/js/pages/chat_composer.js:34-44`는 module-scope WS를 유지하고, `:46-59`는 `document.getElementById('chat-messages')`가 null인지 검사하지 않고 `querySelector/appendChild`를 호출한다.
  - `:60-110`의 done/error callback도 같은 DOM을 대상으로 한다. 페이지 이동이 허용된다는 디자인 로딩 규칙(`designs.md:1094-1100`)과 충돌한다.
- Expected Basis: 다른 페이지로 이동하거나 채팅을 재진입해도 스트림 task/DOM callback이 안전하게 정리되고 console error가 없어야 한다.
- Actual: stream 중 Providers/Settings로 이동하면 old WS가 계속 frame/done을 받아 null DOM access를 수행할 가능성이 있다. 재진입 시 새 WS가 old WS를 닫기 전까지 중복 callback/상태 경합도 가능하다.
- Impact: console exception, response display loss, stale session state, stream cleanup 실패가 발생해 긴 RP 턴을 잃을 수 있다.
- Suggested Action: `renderChat` teardown에서 session-bound WS를 close하고 callback token/generation을 invalidate한다. callback에 DOM null guard를 두고 page/session match를 확인한다.
- Re-audit Method: mock slow stream에서 Chat→Providers→Chat 이동을 수행해 WS close count, console errors, no duplicate chunks, final DB assistant message를 확인한다.
- Confidence: Medium
- Notes: slow streaming browser run은 read-only 제한으로 실행하지 못해 Probable로 유지한다.

### [A04-F011] Older history pagination에 in-flight guard가 없어 빠른 클릭 시 동일 페이지가 중복 삽입될 수 있음

- Area: history pagination, continuity provenance, loading state
- Severity: Minor
- Status: Confirmed
- Summary: `loadOlderMessages()`가 요청 중 버튼을 disable하거나 cursor를 잠그지 않아 네트워크가 느릴 때 같은 `nextBefore`로 여러 요청이 진행될 수 있다.
- Evidence:
  - `frontend/js/pages/chat.js:123-127`은 click마다 `loadOlderMessages()`를 await 없이 호출한다.
  - `frontend/js/pages/chat_session.js:107-126`에는 in-flight flag/AbortController/버튼 disabled 상태가 없고, response 전까지 같은 `nextBefore`가 남는다. 각 응답은 `insertAdjacentHTML('afterbegin', ...)`로 삽입된다.
  - `designs.md:1320-1324`는 cursor page prepend와 bounded DOM을 acceptance로 둔다.
- Expected Basis: 한 cursor anchor에 대해 한 페이지가 한 번만 prepend되고 loading/error 상태가 명시되어야 한다.
- Actual: 빠른 double-click 또는 지연 응답 중 반복 click은 같은 page를 여러 번 삽입할 수 있다. DOM limit은 개수만 줄일 뿐 duplicate message ID/provenance를 제거하지 않는다.
- Impact: 대화 기록이 중복되어 보이고 older-page 경계가 오염된다. 다음 prompt history와 사용자에게 보이는 연속성이 다를 수 있다.
- Suggested Action: cursor별 in-flight lock, button disabled/loading label, stale response guard를 추가하고 message ID dedupe를 적용한다.
- Re-audit Method: 500ms delayed page fixture에서 2–3회 click을 발생시켜 network count 1, unique message IDs, cursor 연속성을 확인한다.
- Confidence: High

### [A04-F012] 내비게이션·세션 행·Inspector 탭이 키보드/스크린 리더 계약을 충족하지 않음

- Area: accessibility, navigation, inspector interaction
- Severity: Major
- Status: Confirmed
- Summary: clickable nav/session elements가 semantic button/link가 아니고 `tabindex`/role/name이 없다. Inspector tabs에도 요구된 ARIA roles, selection state, focus restore, Escape/arrow behavior가 구현되지 않았다.
- Evidence:
  - `frontend/index.html:21-33`의 nav는 `<li>`/`<div>`에 click listener만 붙일 수 있는 구조이며 role/tabindex가 없다. `frontend/js/app.js:63-68`은 click만 바인딩한다.
  - `frontend/js/pages/chat_session.js:41-53`의 session item은 `<div data-session-id>` click listener이며 keyboard handler/role/tabindex가 없다.
  - `frontend/js/pages/chat.js:53-56`의 panel tabs는 button이지만 `role=tablist/tab`, `aria-selected`, `aria-controls`가 없다. `:107-121`은 click만 처리한다.
  - Inspector/turn modal close는 `frontend/js/pages/chat_composer.js:436-459`의 click handler만 있고 Escape/focus return/focus trap이 없다.
  - `designs.md:1123-1165`, `:1436-1444`는 모든 interactive accessible name, tab roles, keyboard navigation, Escape/focus return을 요구한다.
- Expected Basis: designs 접근성 계약 및 shared usable-workflow 조건. 상태/Inspector는 마우스 없이도 접근되어야 한다.
- Actual: Tab 키로 주요 page/session row를 도달할 수 없고, tab semantics가 없어 screen reader가 선택 상태와 panel 관계를 알 수 없다. modal/Inspector를 Escape로 닫을 코드도 없다.
- Impact: 키보드/스크린리더 사용자는 setup, session selection, prompt/scene inspection을 수행할 수 없어 실제 RP workflow가 배제된다.
- Suggested Action: nav/session row를 `<button>`/`<a>`로 바꾸거나 role/button+tabindex+keydown을 제공하고, tabs/dialog에 ARIA state/controls, roving focus, Escape, focus restore를 구현한다.
- Re-audit Method: browser accessibility tree와 Tab/Shift+Tab/Escape/Arrow traversal을 1440px 및 compact drawer에서 실행해 모든 CTA와 panel state를 확인한다.
- Confidence: High

### [A04-F013] Provider setup stepper/health gating이 구현되지 않아 유효하지 않은 전환이 UI에서 구분되지 않음

- Area: Provider/model setup, hidden prerequisites, loading/error UX
- Severity: Major
- Status: Confirmed
- Summary: Provider page에는 문서가 요구한 setup stepper, durable health result, model cache table이 없고 Test/Fetch buttons가 항상 노출된다. Fetch API/service도 last health 성공을 강제하지 않는다.
- Evidence:
  - `spec.md:1348-1354`는 Test Connection과 Fetch Models의 enabled 조건을 정의하고 `:1131-1133`은 invalid transition을 명시한다.
  - `designs.md:474-496`는 Provider list/form/stepper/result/cache 구조와 “마지막 상태 검사 성공 전 Fetch disabled”를 요구한다.
  - `frontend/js/pages/providers.js:52-82`는 provider card에 Test/Fetch/Delete만 렌더링하며 health timestamp, stepper, cache table, disabled reason이 없다. `:158-173`은 결과를 toast로만 소비한다.
  - `src/chitchat/services/provider_service.py:190-250`은 `fetch_models()`에서 이전 health 성공을 검사하지 않고 cache를 교체한다.
- Expected Basis: first-run setup checklist (`designs.md:104-118`)과 spec CTA/state-machine contract.
- Actual: 사용자는 테스트 실패/미실행 상태에서도 모델 가져오기를 누를 수 있고, 페이지를 이동하면 마지막 health/cache freshness를 알 수 없다. 모델 fetch 실패 시 이전 cache 보존/오래됨 표시도 없다.
- Impact: 이후 ModelProfile/Vibe Fill에서 잘못된 모델을 선택하거나 provider readiness를 오판해 첫 플레이 가능한 RP 경로가 끊긴다.
- Suggested Action: provider별 health/cache state를 저장·표시하고, UI와 API 모두 `last health ok`를 gate한다. Fetch 진행률·기존 cache·실패 복구를 명시한다. Provider edit CTA도 추가해 잘못 저장된 endpoint를 복구 가능하게 한다.
- Re-audit Method: fresh provider에서 save→test fail→fetch click, test success→fetch, cached fetch fail fixture를 각각 실행해 status/disabled reason/cache preservation을 확인한다.
- Confidence: High

### [A04-F014] ChatProfile 생성 UI와 service가 AI persona 0개를 허용해 “캐릭터 없는 RP”를 만들 수 있음

- Area: ChatProfile composition, validation, life/adventure capability
- Severity: Major
- Status: Confirmed
- Summary: ChatProfile 계약은 최소 1개 AI persona인데 UI와 REST/service는 model만 검사하고 빈 `ai_persona_ids`를 저장한다. 그 결과 유효해 보이는 세션이 캐릭터 없는 generic prompt로 실행될 수 있다.
- Evidence:
  - `spec.md:1360-1363`은 ChatProfile Save에 model profile + 최소 1 AI persona를 요구한다.
  - `frontend/js/pages/chat_profiles.js:135-145`는 AI persona checkbox를 표시하지만 `:162-189`에서 model만 검사하고 선택된 persona가 0개인지 검사하지 않는다.
  - `src/chitchat/api/routes/profiles.py:66-74`의 `ai_persona_ids` default는 빈 배열이고 `src/chitchat/services/profile_service.py:328-361`은 list를 그대로 저장한다.
  - domain 모델 `src/chitchat/domain/profiles.py:176-190`에는 `min_length=1`이 있으나 route/service가 `ChatProfileData`를 검증하지 않는다. `tests/test_e2e_acceptance.py:235-247`도 nonexistent model과 빈 persona profile 저장을 통과시킨다.
  - prompt는 `src/chitchat/services/prompt_service.py:103-138`에서 활성 persona가 없으면 `ai_text=None`으로 조립된다.
- Expected Basis: ChatProfile의 canonical character composition과 living RP capability; `spec.md` CTA contract.
- Actual: 사용자는 모달에서 AI persona를 하나도 선택하지 않고 생성할 수 있고, API도 이를 거부하지 않는다. 이후 session은 만들어질 수 있으나 AI persona/dynamic state가 없는 대화가 된다.
- Impact: UI상 성공한 setup이 실제 “살아있는 캐릭터”를 제공하지 않아 사용자 목표와 runtime output 사이에 치명적 의미 단절이 생긴다.
- Suggested Action: API/service에서 referenced row 존재·활성·최소 1개·최대 5개를 검증하고 UI Save를 disabled/inline error로 gate한다. orphan model/profile/session도 같은 경계에서 차단한다.
- Re-audit Method: zero/disabled/nonexistent/multiple persona fixture를 POST해 422와 UI validation을 확인하고, valid profile에서 모든 canonical IDs가 prompt/dynamic/TurnResult에 이어지는지 검사한다.
- Confidence: High

## 6. Uncertainties and Clarifications Needed

- 외부 paid provider 품질, 장기 기억의 주관적 “즐거움”, 플레이어가 실제로 삶과 모험을 얼마나 즐기는지는 코드·단기 fixture로 보편 증명할 수 없다. 이 보고서는 observable continuity/agency/causality/복구 가능성만 판정한다.
- Vibe Fill 결과를 자동 저장할지, 사용자 승인 후 저장할지는 `designs.md`의 Lore/World 자동 저장 문구와 `implementation_summary.md`/Persona 검토 후 저장 문구가 충돌한다. 제품 owner가 계약을 명시해야 한다.
- seeded browser에서 실제 Provider stream, post-turn analyzer 응답, 다중 캐릭터 state 변화는 실행하지 않았다. 따라서 F010은 Probable이고, 실제 provider output fidelity는 미확정이다.
- `SC-06b`의 unsupported-parameter 동적 UI hiding은 문서상 v2로 이연되어 있어 이 보고서의 주요 finding으로 승격하지 않았다. 다만 raw JSON ModelProfile UI는 현재 계약상 알려진 범위 밖이다.
- backend 테스트 280개 green은 위 UI findings를 반증하지 않는다. 현재 테스트 트리에는 browser/DOM/accessibility/network lifecycle 검증이 없다.

## 7. Perspective Decision

**Decision: HOLD for RP-experience / usable living-world claim.**

정적 및 로컬 empty-state 검증으로 API 앱은 부팅되고 기본 빈 화면은 렌더링되지만, 현재 구현은 다음을 독립적으로 입증할 수 없다.

1. Vibe 입력/언어/생성 결과가 사용자 의도대로 승인되고 저장되는지
2. UserPersona와 모든 AI persona가 실제 prompt와 next-turn state에 도달하는지
3. provider에 전달된 실제 prompt 본문과 lore/world/scene 소비를 사용자가 요청 전에 확인하는지
4. no-change/failed/multi-character 상태가 다음 턴과 Inspector에서 지속·표시되는지
5. 좁은 화면·키보드·네트워크 실패에서도 복구 가능한 RP workflow가 유지되는지

`A04-F001`~`A04-F010`, `A04-F012`~`A04-F014`의 Major 항목은 현재 RP 경험 gate를 차단한다. `A04-F011`은 history provenance에 대한 Minor 회귀 위험이다. 수정 시 문서 계약을 먼저 확정하고, UI browser smoke와 mock provider/scene fixtures를 포함한 재감사를 수행해야 한다.
