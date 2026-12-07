# ChitChat Phase 0~4 구현 완료 Round 2 전면 감사 보고서

- **생성 일시**: 2026-12-07
- **감사 방식**: 5개 영역 읽기 전용 스웜(`context-engine #19`, `gameplay-ux #20`, `schema-lifecycle #21`, `ai-pipeline #22`, `ui-theme-e2e #23`) 병렬 재감사 + `verifier #24` 코드·테스트·실DB·JS 구문 직접 교차 검증
- **감사 대상**: `docs/remediation/dynamic_world_remediation_plan.md`(`FD-01`~`FD-13`, Phase 0~4) 구현 전체 및 `docs/remediation/dynamic_world_remediation_evidence.md`
- **최종 판정**: **🟡 CONDITIONAL PASS (조건부 통과)**
  - Round 1 Critical 8건(`CRIT-01`~`CRIT-08`)의 핵심 원인이 모두 해결되어 Round 2 **Critical은 0건**이며, 정상 흐름의 한국어 다중 턴 동적 월드 RP 플레이 및 Chat-First B&W UI + 무중단 설정 패널 동작이 확인됨.
  - 단, Phase 2~4에서 신규 도입된 `FD-10`×`FD-11` 기억/스냅샷 정합성 결함 3건(`R2-H01`~`H03`), 근거 검증 우회(`R2-H04`), Post-History 3사 호환성·OpenRouter 오버플로 재시도 불발(`R2-H05`~`H06`), 실시간 채팅 복구·A11y·Dark Mode 불가시(`R2-H07`~`H11`) 등 **확정 High 11건**과 **Medium 9건**이 남아 있어 Final Release PASS 전 집중 마감 패스(Polish Pass)가 필요함.

---

## 1. 독립 실행 검증 결과 (테스트 · 정적 검사 · 실DB 마이그레이션 · 무결성)

| 검증 항목 | 실행 방법 / 명령 | 독립 관측 결과 |
|---|---|---|
| 단위/통합 테스트 | `.venv/bin/pytest -q --tb=short` | **396 passed**, 435 warnings (13.67s, 실패 0건; 기존 370 → +26 신규 회귀 테스트) |
| 정적 린트 / 타입 | `.venv/bin/ruff check .` & `.venv/bin/mypy src/chitchat` | **0 errors** / **58개 파일 0 issues** |
| 프론트엔드/E2E 구문 | `node --check` (`frontend/js/*.js`, `pages/*.js`, `scripts/verify_*.mjs`) | **22/22 파일 통과 (`ALL_JS_OK`)** |
| 신규 Phase 0~3 테스트 실효성 점검 | `tests/test_phase0~3_remediation.py` 직접 열람 | `prompt_snapshot != None` 다중 턴 E2E(`test_phase0:169`), WS `producer_task` 취소(`test_phase0:278`), 한국어 36턴 `SceneState` 추가→해소→FIFO 32/64(`test_phase1:157`), 스냅샷 `regenerate`/`rewind`(`test_phase2:441`), 40턴 `memories` 아카이브+연관 검색(`test_phase3:266`) 모두 실제 경로 검증 확인 *(단, `reset_session_state` 이후 기억 부활, `partial`/비최신 턴 재분석, 무변화 턴 포함 롤백, OpenRouter HTTP 400 재시도, `Esc`/`Ctrl+,` 시나리오는 미커버)* |
| 실DB 마이그레이션 (`/tmp` 격리) | Fresh DB + 레거시 `a1c6a13881f4` 업그레이드 + 번들 `chitchat.sqlite3` 읽기 전용 검사 | **3종 모두 `f94c1a7b3e20` 일치**, `PRAGMA foreign_key_check == []`, `chat_messages.session_id` 및 `turn_results.(session_id, user_message_id, assistant_message_id)` 실제 SQLite DDL `ON DELETE CASCADE` 확인, FK 인덱스 3종(`ix_lore_entries_lorebook`, `ix_world_entries_worldbook`, `ix_chat_sessions_chat_profile`) 및 스냅샷 컬럼(`pre_scene_blob`, `pre_dynamic_blobs_json`) 존재 확인 |
| Sealed 산출물 무결성 | `git status --short` | `docs/multi_audit/1..8` 및 `docs/remediation/turn2..8` **0건 변경 (완전 보존)** |
| 증거 로그 대조 | `dynamic_world_remediation_evidence.md` & `implementation_summary.md` | 테스트/린트/마이그레이션 수치는 실측과 일치. **불일치 2건 확인**: (1) `evidence.md:149`는 `rolling_digest`를 `GET`/`PUT scene-state` 노출로 적었으나 실제 `PUT` 스키마(`chat.py:107-118`)에 미포함, (2) `implementation_summary.md:576, 620-628`이 이번 Round 2 독립 판정 전 이미 전체 독립 PASS를 기정사실로 선기재 |

---

## 2. `CRIT-01~08` & `FD-01~FD-13` 해소 스코어카드

### 2.1 Round 1 Critical 8건 해소 현황 (Round 2 Critical 0건)
- `CRIT-01` (`FD-01` `save_assistant_message` 섀도잉): **PASS** (`chat_service.py:345` `msg_content` 분리)
- `CRIT-02` (`FD-04` `PostTurnAnalyzer` 동결): **PARTIAL** (한국어 36턴 해소·합성요약·플래그·FIFO·`partial` 격리는 해소 / 근거 우회 결함 `R2-H04` 잔존)
- `CRIT-03` (`FD-02` WS `producer_task` 좀비 취소): **PASS** (`chat.py:1015-1018, 1038-1041` 취소·대기 완료)
- `CRIT-04` (`FD-03` `LoreEntry` 쓰기/읽기 크래시): **PASS** (단일 `1..6000`자·16 KiB·casefold 중복 제거·비활성/손상 행 스킵)
- `CRIT-05` (`FD-03` Worldbook 4청크 422): **PASS** (40개 승인·청크 간 중복 제거·UI 개별 체크박스/전문 펼침)
- `CRIT-06` (`FD-07` 편집/삭제 UI 데드락): **PASS** (`providers`/`models`/`chat_profiles` 편집 + `chat_session` 삭제 확인 모달)
- `CRIT-07` (`FD-05` `dynamic_state` 무음 탈락): **PASS** (2단계 예산 1단계 독립 필수 선할당)
- `CRIT-08` (`FD-07` `#up-id` reset 덮어쓰기 & WS 크로스-세션 하이잭): **PARTIAL** (핵심 `#up-id` reset·`ws-capability` 가드는 해소 / `chat_composer.js` 모듈 캐시 미초기화 `R2-H08` 잔존)

### 2.2 `FD-01 ~ FD-13` 종합 판정표

| FD | 대응 Round 1 항목 | 판정 | 요약 근거 |
|---|---|---|---|
| `FD-01` | `CRIT-01` | **PASS** | 어시스턴트 응답 보존·2턴 히스토리·후처리 입력 정합 완전 복구 |
| `FD-02` | `CRIT-03`, `HIGH-12`(WS) | **PARTIAL** | `producer_task` 취소·`analyzing`→`done`·30s keepalive 구현. `analyzing` 중단 시 `재분석` 버튼 누락·`data.committed` 레이스·`stopStreaming()` 조기 복원(`R2-H07`) 잔존 |
| `FD-03` | `CRIT-04`, `CRIT-05`, `HIGH-11`(category) | **PASS** | `LoreEntry` 단일 제약·40개 4청크 승인·`WorldEntry.category` 전 계층 CRUD 완료(UI 편집 후 책 제목 하드코딩 덮어쓰기 `R2-M08`만 경미 잔존) |
| `FD-04` | `CRIT-02`, `MED-01`, `MED-02` | **PARTIAL** | 한국어 해소/요약/플래그/FIFO/`partial`/JSON mode 구현. `claim_bridged`·`character_enter/leave` 환각 우회(`R2-H04`) 및 capability 미적용·`player_commitments` 전량 폐기(`R2-M03`) 잔존 |
| `FD-05` | `CRIT-07`, `HIGH-01`, `HIGH-02`(프롬프트), `HIGH-04~06`, `MED-04` | **PARTIAL** | 2단계 예산·한국어 `estimate_tokens()`·중복/모순 제거·이름 매핑·로어 `continue`/SceneState 스캔·다중 월드북 5000캡 완료. Post-History 중간 `role="system"`(`R2-H05`) 및 OpenRouter HTTP 400 재시도 불발(`R2-H06`) 잔존 |
| `FD-06` | `HIGH-10` | **PARTIAL** | 백엔드 `app.py` 422/404/409·`details` 구조화 완료. 프론트엔드 `apiError()`가 `details`를 폐기(`R2-H09`) 및 부재 부모 북 409/422 혼재(`R2-M06`) |
| `FD-07` | `CRIT-06`, `CRIT-08`, `HIGH-12`(UI) | **PARTIAL** | 편집/삭제·reset·WS 가드·Enter 차단·확장 필드/배지 렌더링 완료. `chat_composer.js` 세션 캐시 미초기화(`R2-H08`), `analyzing` 중단 복구 누락(`R2-H07`) 잔존 |
| `FD-08` | `HIGH-09`, `HIGH-11`(WAL) | **PASS** | Alembic `f94c1a7b3e20` 실DB `ON DELETE CASCADE`·FK 인덱스 3종·스냅샷 컬럼·WAL checkpoint/`-wal`/`-shm` 정리·번들 DB 동기화 실증 통과 |
| `FD-09` | `HIGH-08`, `MED-03`, `MED-05` | **PARTIAL** | `delete_ai_persona` 409·기동 `streaming` 복구·`PUT` 북·`created_at` 보존·중복 북 차단·`UserPersona.enabled`·4 MiB 경계 일치 완료. `PUT /chat-profiles/{id}` 기존 세션 미동기화·`PostTurnAnalyzer:406` 초기 관계 미투영·`GET dynamic-state` 고아 노출(`R2-M05`) 잔존 |
| `FD-10` | `HIGH-07` | **FAIL** | 7개 REST+UI 기능 구현은 됐으나 핵심 상태 무결성 결함 4건 확정: 리셋 유령 기억 부활(`R2-H01`), 되감기 아카이브 기억 오삭제+프로필 전환 고아(`R2-H02`), `partial`/과거 턴 재분석 상태 오염(`R2-H03`), UI `regenerateMessage()` 비최신 노출·중복 클릭·WS 단절 시 입력 유실(`R2-H08`) |
| `FD-11` | `HIGH-02`(Analyzer), `HIGH-03`, `MED-02` | **PARTIAL** | 멀티캐릭터 심리 주입·`topic_comfort`·`active_defense_strategy`·80+ 체감·`memories` 아카이브+연관 검색·`rolling_digest`·직전 `TurnResult` 연속성 구현. `reset`/`rollback` 기억 무결성 충돌(`R2-H01`, `R2-H02`), `rolling_digest` 초반 고착(`R2-M01`), `turn_results` 매 턴 전수 로드(`R2-M02`), 템플릿 `""` 방어전략 해제(`R2-M03`) 잔존 |
| `FD-12` | `MED-01`, `MED-06`, `LOW` | **PARTIAL** | `capability_mapper` null 가드·Gemini `supports_json_mode`/`chunk.text`·usage-only 청크·`streaming_enabled`/`default_provider_id`·수동 페르소나·`prompt_order.js` 완료. OpenRouter 400 재시도 불발(`R2-H06`), `PostTurnAnalyzer` capability 미적용(`R2-M03`), `personas.js` `vf-lang`/JSON 무음 무시(`R2-M08`) 잔존 |
| `FD-13` | 신규 UI 리팩토링 (3-Zone·`#settings-panel`·B&W) | **PARTIAL** | `#sidebar` 제거·3-존·무중단 `#settings-panel`·B&W 토큰·미정의 CSS 0건·구 팔레트 0건·Zero-Emoji Chrome 구현 완료. `dialog.js` `Esc`/포커스 트랩 이탈 + `Ctrl+,` z-index 역전(`R2-H10`), Dark Mode Inspector `BLOCK_COLORS` 1.00:1 불가시(`R2-H11`), `<600px` 반응형·WCAG AA 대비·ARIA `tablist`·E2E 검증 공백(`R2-M07`, `R2-M08`) 잔존 |

---

## 3. 확정 결함 전체 카탈로그 (교차 검증 완료)

### 3.1 Critical — **0건**

### 3.2 High — **11건 (Final Release PASS 전 필수 수정 대상)**

1. **`R2-H01` (`FD-10`×`FD-11`) — `reset_session_state()` `memories` 테이블 미삭제로 초기화 후 유령 기억 부활**
   - **근거**: `src/chitchat/services/chat_service.py:1139-1163`, `src/chitchat/services/prompt_service.py:226-244`
   - **원인**: `scope="dynamic"|"all"` 리셋 시 `DynamicStateRow.state_blob`만 초기화하고 `memories` 테이블의 `MemoryRow`를 삭제하지 않아, 직후 `PromptService.build_prompt()`가 `get_memories_for_dynamic_state(row.id)`로 리셋 전 기억을 그대로 프롬프트에 재주입함(과거 프로필 캐릭터 `DynamicStateRow`/`MemoryRow`도 미정리).
   - **수정 방향**: 단일 DB 트랜잭션 안에서 해당 세션 모든 `DynamicStateRow`의 연결 `MemoryRow`를 함께 `DELETE`하고 비활성 과거 캐릭터 상태도 일관 정리.

2. **`R2-H02` (`FD-10`×`FD-11`) — `rollback_messages_and_restore_snapshot()` `turn_number > turn_count` 단위 불일치 아카이브 기억 오삭제 및 프로필 전환 신규 캐릭터 미복원**
   - **근거**: `src/chitchat/db/repositories.py:1056-1126`, `src/chitchat/services/prompt_service.py:242`, `src/chitchat/services/post_turn_analyzer.py:570-575`
   - **원인**: (1) `MemoryRow.turn_number`는 세션 전체 턴 번호인데 `repositories.py:1104`가 캐릭터 변이 횟수인 `ds_state.turn_count`와 비교해 `MemoryRow.turn_number > ds_state.turn_count`로 삭제 → 무변화 턴이 있는 세션에서 되감기 시 유효한 과거 아카이브 기억 대량 오삭제(`prompt_service.py:242`의 최신성 점수 `current_turn`도 동일 왜곡). (2) 스냅샷 시점 이후 `switch_session_profile()`로 추가·변이된 캐릭터의 `DynamicStateRow`/`MemoryRow`를 복원/정리하지 않음.
   - **수정 방향**: `rollback_messages_and_restore_snapshot()`에 롤백 기준 세션 턴 번호(`restored_turn_number = restored_scene.updated_turn` 또는 잔여 assistant 메시지 수)를 전달해 `MemoryRow.turn_number > restored_turn_number`로 삭제하고, `snap_map` 밖의 사후 생성 `DynamicStateRow`도 함께 삭제/초기화. `prompt_service.py:242`의 `current_turn`도 세션 어시스턴트 턴 수 기준으로 통일.

3. **`R2-H03` (`FD-10`) — `retry_turn_analysis()` `partial` 턴 `DynamicState` 이중 누적 및 비최신 과거 턴 재분석 시 최신 상태/스냅샷 체인 오염**
   - **근거**: `src/chitchat/services/chat_service.py:965-1012`, `src/chitchat/db/repositories.py:818-866`
   - **원인**: (1) `partial` 턴은 1차 시도에서 `DynamicState`가 이미 커밋됐으나 `retry_turn_analysis()`가 `existing_tr.pre_dynamic_blobs_json`으로 복원하지 않고 재분석해 관계 증감·`topic_comfort`·`NarrativeEvent`·`turn_count`가 이중 누적됨. (2) 최신 어시스턴트 턴 제한이 없어 과거 턴 재분석 시 현재 최신 `SceneState`를 덮어쓰고 중간 턴 스냅샷 체인을 깨뜨림.
   - **수정 방향**: `regenerate_message()`와 동일하게 **최신 어시스턴트 턴**만 재분석 허용(과거 턴은 되감기 안내 422), `partial` 턴 재분석 전 `pre_dynamic_blobs_json`(+ `memories`) 기준 상태를 선복원한 뒤 분석·적용.

4. **`R2-H04` (`FD-04`) — `validate_scene_mutation_evidence()` `claim_bridged` 및 `character_enter/leave` 검증 우회 (환각 타깃 통과)**
   - **근거**: `src/chitchat/services/post_turn_analyzer.py:248-258, 271-278`
   - **원인**: (1) `claim_bridged`가 `canonical_target`과의 연결을 전혀 검사하지 않아 대사와 무관한 환각 `canonical_target`에 짧은 `normalized_claim`만 붙여도 통과. (2) `character_enter/leave` 조건이 `and`로 되어 있어 `source_span`에 캐릭터 이름이 전혀 없어도 `normalized_claim == name`만으로 통과.
   - **수정 방향**: `claim_bridged`에서 `_has_keyword_anchor(evidence.canonical_target, evidence.normalized_claim)`(또는 타깃↔클레임 핵심 토큰 교집합)을 필수 결합하고, `character_enter/leave`는 `_normalize_scene_claim(name) in norm_span or _normalize_scene_claim(name) in _normalize_scene_claim(raw_msg)`가 반드시 성립하도록 수정.

5. **`R2-H05` (`FD-05`) — `PromptOrder` Post-History 배치 시 중간 `role="system"` 삽입으로 3사 Provider 호환성 파괴 및 Gemini `[user, user]` 유발**
   - **근거**: `src/chitchat/domain/prompt_assembler.py:239-248, 281-288`, `src/chitchat/providers/gemini_provider.py:167-179`
   - **원인**: `chat_history` 뒤 배치 블록을 `chat_history`와 `current_input` 사이 **두 번째 `MessageSlot(role="system")`**로 삽입해 OpenRouter(Claude/Mistral/Gemma/Llama-3)·LM Studio에서 HTTP 400/Jinja 템플릿 오류 유발, Gemini에서는 최상단 `system_instruction`으로 끌어올려져 Post-History가 무력화되며 직전 히스토리가 `user`일 때 `contents`에 연속 `[user, user]`가 전송됨.
   - **수정 방향**: Post-History 컨텍스트는 중간 `role="system"` 슬롯 대신 `current_input` 사용자 메시지의 명확한 구조화 프리픽스(`[장면 참고 맥락]\n...\n\n[현재 입력]\n...`)로 결합해 모든 Provider에서 단일 선두 `system` + 엄격한 `user`/`assistant` 교대를 보장하고 `dynamic_state` 배치와 스냅샷 순서도 일치시킴.

6. **`R2-H06` (`FD-05`×`FD-12`) — OpenRouter HTTP 400 컨텍스트 초과 50% 축소 재시도 Dead Code (절대 미발동)**
   - **근거**: `src/chitchat/providers/openrouter_provider.py:285-289`, `src/chitchat/providers/lmstudio_provider.py:273-277`, `src/chitchat/services/chat_service.py:57-78, 639-650`
   - **원인**: `OpenRouterProvider`가 HTTP 400 시 `ProviderApiError` 대신 `ProviderStreamError("OpenRouter 스트리밍 실패: HTTP 400")`를 던지고 응답 본문을 버려 `_is_context_overflow_error()`와 100% 불일치. 반대로 `LMStudioProvider`는 모든 400(모델 미로딩 포함)에 불필요한 재시도를 유발.
   - **수정 방향**: `OpenRouterProvider`/`LMStudioProvider` HTTP 오류 시 `status_code`와 안전하게 요약된 에러 코드/메시지를 담은 `ProviderApiError`를 발생시키고, `_is_context_overflow_error()`는 `400` + 컨텍스트 초과 시그널 기반으로 판별하며 히스토리가 비어 있을 때는 `worldbook`/`lorebook` 예산도 50% 축소.

7. **`R2-H07` (`FD-02`×`FD-10`) — `analyzing` 중단 시 `재분석` 버튼 미노출 + `data.committed` 레이스 덮어쓰기 + `stopStreaming()` 조기 복원 레이스**
   - **근거**: `frontend/js/pages/chat_composer.js:290-312, 404-411`, `src/chitchat/services/chat_service.py:685-690`
   - **원인**: (1) `analyzing` 중 오류/중단 시 `attachAssistantActions(..., null, ...)`로 `statusCode=null`을 넘겨 `재분석` 버튼 분기가 건너뛰어짐. (2) `analyzing` 프레임 도착 직전 취소 시 `data.committed === true`인데도 `.message-analyzing` 미존재로 DB 저장 완료 응답을 오류 텍스트로 덮어씀. (3) `stopStreaming()`이 서버 `STREAM_CANCELLED` 확인 전 즉시 `_restoreSendButton()`을 호출해 직후 입력이 서버에서 무음 폐기됨. (4) `chat_service.py:688-689`는 `session.status == "streaming"` 확인 없이 `stopped` 전이.
   - **수정 방향**: `chat_composer.js:290`에서 `analyzingMsg || (data.committed && data.message_id)`를 보존 분기로 처리하고 `statusCode='failed'`를 전달해 `재분석` 버튼 노출; `stopStreaming()`은 `"중지 요청 중..."` 비활성 상태로 대기 후 서버 응답/`onclose`에서만 `_restoreSendButton()` 호출; `chat_service.py:688`에 `if session and session.status == "streaming":` 가드 추가.

8. **`R2-H08` (`FD-07`×`FD-10`) — 세션 전환/삭제 시 `chat_composer.js` 모듈 캐시 미초기화 + `regenerateMessage()` 비최신 노출·중복 클릭·WS 단절 시 입력 유실**
   - **근거**: `frontend/js/pages/chat_composer.js:26-28, 267-284, 1063-1165`, `frontend/js/pages/chat_utils.js:98`, `frontend/js/pages/chat_session.js:168-278`
   - **원인**: (1) `selectSession()`/`confirmDeleteSession()`이 `lastSceneState`/`characterNameById`/`lastDynamicCharacters`를 초기화하지 않아 세션 전환 직후 `장면 편집` 시 이전 세션 상태 전송 위험. (2) 모든 과거 어시스턴트 버블에 `재생성` 버튼 노출, in-flight 중복 클릭 가드 부재, REST 롤백 후 WS 단절 시 `res.user_content` 입력창 복원 없이 유실.
   - **수정 방향**: `resetSessionComposerCaches()`로 세션 전환/삭제 시 캐시 초기화 + `done` 시 `renderedMessageIds` 갱신; `재생성` 버튼은 마지막 어시스턴트 메시지에만 표시하고 `isActionInFlight` 가드 추가; `sendTextToSession()` 실패 시 `#chat-input.value = res.user_content` 복원 및 재연결 안내 토스트 표시.

9. **`R2-H09` (`FD-06` UI) — `api.js` `apiError()`가 백엔드 422 `error.details` 필드 오류 목록 폐기**
   - **근거**: `frontend/js/api.js:8-11` vs `src/chitchat/api/app.py:172-194`
   - **원인**: `validation_error_handler`가 반환하는 `body.error.details` (`[{field, message}]`)를 `apiError()`가 무시하고 일반 문구만 반환.
   - **수정 방향**: `body?.error?.details?.length` 존재 시 `details.map(d => `${d.field}: ${d.message}`).join(' / ')`를 에러 메시지에 결합해 토스트로 노출.

10. **`R2-H10` (`FD-13` A11y/Modal) — `dialog.js` 비포커스 영역 클릭·목록 재렌더 후 `Esc`/포커스 트랩 이탈 + 채팅 `.modal`(`1400`) 위 `Ctrl+,` 입력 시 `#settings-panel`(`1200`) 스태킹/포커스 역전**
    - **근거**: `frontend/js/dialog.js:66-122`, `frontend/js/app.js:152-161`, `frontend/css/layout.css:48`, `frontend/css/components.css:229`
    - **원인**: (1) `keydown`이 `document`가 아닌 `modal`에 바인딩되고 `tabindex="-1"`이 없어 여백 클릭 또는 중첩 모달 저장 후 목록 재렌더 시 `activeElement`가 `document.body`로 이탈 → `Esc` 무력화 및 `Tab` 탈출(`focusable()`에 `summary, a[href]`도 누락). (2) 채팅 `.modal`(`z-index: 1400`) 열린 상태에서 `Ctrl+,` 입력 시 `#settings-panel`(`z-index: 1200`)이 `dialogStack` 최상단에 푸시되어 시각은 채팅 모달이 덮고 키보드는 숨겨진 설정 패널이 잡는 역전 발생.
    - **수정 방향**: `dialog.js`에 `modal.tabIndex = -1` 부여 + `document` 레벨 단일 `keydown` 핸들러(최상위 `getTopController()`만 `Esc`/`Tab` 처리, 포커스가 `modal` 밖이면 첫/끝 요소 복귀) + `summary, a[href]` 포함; `app.js:153` `Ctrl+,` 핸들러에서 다른 최상위 채팅 `.modal`이 열려 있으면 먼저 닫거나 단축키 무시.

11. **`R2-H11` (`FD-13` Dark Theme) — Dark Mode 프롬프트 Inspector `BLOCK_COLORS` 배경 동화(1.00:1 불가시) 및 하드코딩 컬러 잔존**
    - **근거**: `frontend/js/pages/chat_composer.js:159-169, 467-474, 731, 738, 746`, `frontend/css/variables.css:84-85`
    - **원인**: `BLOCK_COLORS`에 어두운 hex(`#18181b`, `#09090b`, `#27272a`, `#3f3f46`)가 하드코딩되어 Dark Mode `.token-budget-track`(`#18181b`) 위에서 `system_base` 1.00:1(완전 불가시), `current_input` 1.12:1; `#f59e0b`/`#94a3b8` 하드코딩 및 `467-474` 레거시 컬러 데드코드 잔존.
    - **수정 방향**: `variables.css` 라이트/다크 각각에 대비 확보된 `--block-1`..`--block-9` 토큰을 정의하고 `BLOCK_COLORS`와 `#f59e0b`→`var(--warning)` 치환, 데드 컬러 제거.

---

### 3.3 Medium — **9건 (중복 통합)**

- **`R2-M01` (`FD-11`)**: `refresh_rolling_digest()`(`chat_service.py:839-849`)가 T1부터 순차 채우다 1,200자에서 `break`해 70~100턴 장기 세션에서 최근 유실 중반 구간 영구 탈락 → 초기 앵커(400자) + 최신 유실 구간(800자) 균형 유지 필요.
- **`R2-M02` (`FD-11`)**: `PromptService.build_prompt()`(`prompt_service.py:96`)와 `refresh_rolling_digest()`(`chat_service.py:816`)가 매 턴 `turn_results.get_by_session_id()`로 전체 스냅샷 blob을 전수 로드 + `id` 타이브레이커 부재 → `defer(pre_scene_blob, pre_dynamic_blobs_json)` 경량 조회 추가 필요.
- **`R2-M03` (`FD-04`/`FD-11`/`FD-12`)**: `PostTurnAnalyzer`(`post_turn_analyzer.py:453-473, 510, 558-560, 755`)가 모델 `supported_parameters`/`max_output_tokens` capability 미적용, JSON 템플릿 `"active_defense_strategy": ""`로 매 턴 방어전략 해제, `no_change` 턴 `regress_emotional_baseline()` 미호출, `player_commitments` 1건 실패 시 턴 전체 `failed` 폐기(부분 격리 누락) 및 `"앞면"`/`"가면"` 잔여 오탐.
- **`R2-M04` (`FD-10`)**: 스트리밍 중 FD-10 REST 요청이 409 즉시 거부 대신 `_session_locks` 대기 후 사후 실행(`chat_service.py:860-878`: 락 진입 전 `locked()`/`status == "streaming"` 선검사 필요), `assistant` 메시지 대상 `rewind(include_target=True)` 시 쌍을 이룬 `user` 메시지 고아 잔존(`chat_service.py:882-904`).
- **`R2-M05` (`FD-09`/`FD-10`)**: `PUT /chat-profiles/{id}` 수정 시 기존 세션 미동기화 + `PostTurnAnalyzer:406` 사후 추가 캐릭터 초기 관계 미투영 + `GET /sessions/{id}/dynamic-state` 비활성/제거 캐릭터 잔존 + 수동 상태 편집의 SQL CAS/`present_character_ids` 실존 검증/`topic_comfort` 32개 상한/`rolling_digest` PUT 미노출 + `ProviderService.delete_provider()` 2-트랜잭션 비원자성.
- **`R2-M06` (`FD-06`/`FD-05`)**: 부재 부모 북에 엔트리 생성 시 404 대신 409/422 반환 및 비도메인 `ValueError` 일괄 422 노출; `PromptAssembler` 단일 `assistant` 선행 미제거·Stage 1 `dynamic_state` 초과 관측성 누락·`update_chat_profile_prompt_order()` 정규화 우회.
- **`R2-M07` (`FD-13` CSS/A11y)**: `<600px` `.chat-stage-header`/`.prompt-block-item` 가로 오버플로 및 `<1024px` 모바일 드로어 `aria-expanded`/포커스/세션 클릭 자동닫힘 미비; WCAG AA 대비 미달(Dark `--text-muted` 3.67~4.12:1, Dark `.btn-stop` 3.76:1, Light `--success` 3.30:1/`--warning` 2.94:1); `#settings-panel` `ul[role="tablist"]` 구조 위반 및 `showPromptSnapshot()` `aria-selected` 미동기화.
- **`R2-M08` (`FD-07`/`FD-12`/`FD-13` 프론트엔드·E2E)**: `#settings-panel` 일부 탭/모달 `signal?.aborted` 누락; `personas.js` `vf-lang` 글로벌 설정 무시·`.pe-json-section` 파싱 실패 무음 무시; `worldbooks.js`/`lorebooks.js` 엔트리 편집 후 책 이름 `'월드북'`/`'로어북'` 하드코딩 덮어쓰기; `verify_phase4_chat_first_ui.mjs`의 키보드(`Ctrl+,`/`Esc`/`Tab` 트랩)·반응형(`<1024px`/`<600px`)·동일 WS 소켓/스크롤 유지·실제 편집 `PUT` 검증 공백.
- **`R2-M09` (문서 정합성)**: `implementation_summary.md:576, 620-628` 조기 독립 PASS 선기재, `README.md` 5개 언어 v1.2.0 정체, `evidence.md:149` `PUT scene-state` `rolling_digest` 오기, `spec.md:105` `streaming_enabled` v2 표기, `designs.md:1609` `#info-panel` vs `#dynamic-state-panel`, `CHANGELOG.md:19, 38` 중복 헤더.

### 3.4 Low 요약
- `lorebook_matcher.py:59`/`prompt_service.py:263` 정렬 키 `e.id` 타이브레이커 누락, `build_prompt_preview()` `max_output_tokens` 클램핑 불일치, VibeFill 월드 엔트리 `[history] [역사]` 이중 접두사, `build_dynamic_prompt_block()` 기억/이벤트 `turn_number`/`emotional_impact` 본문 미출력, `prompt_service.py` 중복 `ai_personas` 조회 및 비-dict JSON 방어.
- `f94c1a7b3e20` `downgrade()` CASCADE 비대칭·`migrations.py:120-121` unstamped 토폴로지 판별 단순화·`ModelCache.replace_for_provider()` 배치 내 중복 `model_id` `IntegrityError`·미사용 레거시 도메인/테이블 정리.
- `start_user_turn()` 락 후 `_closing_sessions` 재검사·`PostTurnAnalyzer` `finish_reason` 조기 break·`switch_session_profile()` 활성 페르소나 0명 가드.
- `--font-size-base` `.input` 미적용·`#btn-ws-reconnect` 레이아웃 이탈·실시간 사용자 말풍선 `data-msg-id` 미부착·`dialog.js` `MutationObserver` 범위 최적화·관리 탭 `window.confirm()` 잔존.

---

## 4. Round 2 Verified Healthy (정상 검증 항목)
- **`CRIT-01`/`03`/`04`/`05`/`06`/`07` 근본 해소**: 어시스턴트 응답 보존(`chat_service.py:345`), 취소 시 `producer_task` 취소/대기(`chat.py:1015-1041`), `LoreEntry` 단일 제약 및 손상 행 격리, Worldbook 40개 승인 및 청크 중복 제거, 편집/삭제 UI + 확인 모달, 2단계 예산 배분 및 한국어 가중치 토큰 추정(`prompt_blocks.py:13-36`).
- **Alembic `f94c1a7b3e20` ↔ ORM 100% 일치 & WAL 안전성**: `ON DELETE CASCADE` 3종·FK 인덱스 3종·스냅샷 컬럼·WAL checkpoint/`-wal`/`-shm` 정리·번들 DB 동기화 실DB 검증 통과.
- **Chat-First 3-Zone & 무중단 `#settings-panel` & Zero-Emoji B&W 기반**: 상시 `#sidebar` 제거, 구 네이비/핫핑크 팔레트 0건, UI 크롬 이모지 0건, 미정의 CSS 변수 0건, `icons.js` 12종 단색 SVG, 배경 세션/WS 무중단 유지, XSS 방어, SPA 라우터 비동기 취소·durable mutation.
