# ChitChat 동적 월드 데이터 계층·생명주기·컨텍스트·플레이 가능성 감사 보고서

- **생성 일시**: 2026-12-07
- **감사 방식**: 4개 영역 읽기 전용 스웜(`schema-lifecycle`, `ai-pipeline`, `context-engine`, `gameplay-ux`) 병렬 감사 + `verifier` 코드/테스트/실DB 대조 교차 검증
- **근거 범위**: `src/chitchat/**`, `alembic/**`, `frontend/**`, `tests/**`, `spec.md`, `DESIGN_DECISIONS.md`, `designs.md`, `implementation_summary.md`, `VibeSmith_Dynamic_Persona_Generator_GPTs_Gems.md`, `docs/multi_audit/8/final_audit_report_8.md`, `docs/audit/live_runtime_2026-10-02.md`
- **가정 및 미확정 표기**: 실제 외부 클라우드 LLM(Gemini/OpenRouter/LM Studio) API 키 기반 실시간 다중 턴 플레이는 수행하지 않았으며, 코드·Alembic 실DB·테스트 스위트 정적/실행 근거를 기반으로 분석함.

---

## 1. 베이스라인 및 테스트 커버리지 공백

### 1.1 현재 런타임·정적 검사 베이스라인
- `.venv/bin/pytest -q`: **370 passed**, 309 warnings (10.79s, 실패 0건)
- `.venv/bin/ruff check .`: **0 errors**
- `.venv/bin/mypy src/chitchat`: **58개 파일 0 issues**
- 이전 감사 이력: `docs/multi_audit/8/final_audit_report_8.md`에서 `FIN-F001~FIN-F020` 범위 독립 PASS(368 tests)를 받았으나, `docs/audit/live_runtime_2026-10-02.md`의 실제 다중 턴 RP 검증은 `"성공 RP 턴 수: 0"` 상태로 남아 있었음.

### 1.2 370개 테스트가 치명 결함을 놓친 구조적 커버리지 공백 5가지
1. **실제 비어 있지 않은 스트림 다중 턴 E2E 전무**: `save_assistant_message()`를 호출하는 모든 기존 테스트(`test_session_state_machine.py`, `test_multi_audit_remediation.py`, `test_turn2_remediation.py`, `test_turn3_remediation.py`)가 `prompt_snapshot=None`으로 호출했고, `start_user_turn()` 테스트는 `_start_stream_unlocked`를 목(mock)으로 대체(`test_multi_audit_remediation.py:415`)하거나 빈 스트림만 테스트(`test_turn2_remediation.py:202`)함. 이로 인해 **어시스턴트 응답 원문 영구 덮어쓰기(`CRIT-01`)**가 8차례 감사를 통과함.
2. **`Base.metadata.create_all()` vs Alembic 실DB DDL 괴리**: 대다수 DB/서비스 테스트가 ORM `create_all()` 인메모리 DB를 사용해 Alembic 실제 DDL의 `ON DELETE CASCADE` 누락(`HIGH-09`)을 은폐함.
3. **WebSocket `producer_task` 취소 미검증**: `test_multi_audit_remediation.py:438`은 `_post_turn_process()` 태스크만 직접 취소해 `chat.py:_stream_ai_response()`가 `producer_task`를 취소하지 않는 결함(`CRIT-03`)을 놓침.
4. **한국어 자연 RP 픽스처 & 다중 청크 Worldbook 승인 테스트 부재**: `test_turn5_remediation.py`가 합성 보안/grounding 픽스처만 검증해 `PostTurnAnalyzer`의 과도한 exact-span·한국어 정규식 오탐(`CRIT-02`)과 Worldbook VibeFill 4청크(11~40개) 422 실패(`CRIT-05`)를 놓침.
5. **프론트엔드 CRUD·전환 레이스·reset 미검증**: Turn 6~7 브라우저 검증이 라우팅 취소와 `UserPersona`/`Settings` durable mutation에만 집중되어 `Provider`/`ModelProfile`/`ChatProfile`/`ChatSession` 편집·삭제 UI 부재 데드락(`CRIT-06`), 세션 전환 오염/WS 누수(`CRIT-08`), `UserPersona` `type="reset"` hidden ID 잔존 덮어쓰기(`CRIT-08`)를 놓침.

---

## 2. 종합 플레이 가능성 판정표

**종합 판정: ❌ 현재 상태에서는 "살아 숨 쉬는 동적 월드"로 실전 플레이 불가 (Not Playable)**

| 게임플레이 단계 | 판정 | 핵심 차단 사유 | 관련 결함 ID |
|---|---|---|---|
| 1. 초기 세계관·캐릭터 구축 | **부분 불가** | Worldbook VibeFill 기본 4청크(>10개) 승인 시 무조건 422; `LoreEntry` 1건 조건 위반 시 연결 세션 전체 크래시; 수동 AI 페르소나 생성 및 `WorldEntry.category` 수동 입력 UI 부재 | `CRIT-04`, `CRIT-05`, `HIGH-11`, `MED-06` |
| 2. 프로필 유지보수·조정 | **불가 (영구 데드락)** | 세션 1개 생성 즉시 `Provider`/`ModelProfile`/`ChatProfile` 편집 버튼과 `ChatSession` 삭제 버튼 부재 + 백엔드 409 참조 차단이 맞물려 설정 체인 영구 잠금 | `CRIT-06` |
| 3. 다중 턴 동적 RP 진행 | **1턴차 붕괴** | `save_assistant_message()` 변수 섀도잉으로 모든 AI 응답이 DB에서 사용자 입력으로 덮어씌워짐; 한국어 RP에서 `SceneState` 갱신/해소/요약/플래그 실패 및 32개 상한 동결; 중지 시 좀비 DB 변이; 2분 유휴 WS 크래시 | `CRIT-01`, `CRIT-02`, `CRIT-03`, `HIGH-12` |
| 4. VibeSmith 캐릭터 심리·기억 진화 | **절반 단절** | 정적 `relationships`와 라이브 `DynamicCharacterState` 프롬프트 모순; `topic_comfort`·`active_defense_strategy` 영구 동결; `PostTurnAnalyzer`에 캐릭터 심리 모델·다중 캐릭터 이름 매핑 누락; 최근 5개 FIFO 외 기억 검색 부재 | `CRIT-07`, `HIGH-02`, `HIGH-03`, `HIGH-04` |
| 5. 동적 상태 가시성 & 컨텍스트 정확도 | **심각한 왜곡** | `dynamic_state_text` 예산 부족 시 무음 탈락; 한국어 토큰 3~10배 과소추정; `PromptOrder`의 히스토리 상대 배치 무시; 로어북 `break` 버그 및 `SceneState` 미스캔; UI 동적 상태/턴 결과 핵심 필드 미표시 및 매 턴 탭 강제 탈취 | `CRIT-07`, `HIGH-01`, `HIGH-05`, `HIGH-06`, `HIGH-12` |
| 6. 플레이어 교정·복구·다중 세션 | **불가 / 위험** | 상태 수동 수정/초기화/재시도, 메시지 편집/재생성/되감기, 중도 프로필 전환 전면 부재; 빠른 세션 전환 시 크로스-세션 오염·WS 누수; `UserPersona` 새로 작성 덮어쓰기 | `CRIT-08`, `HIGH-07`, `HIGH-08`, `HIGH-09` |

---

## 3. 데이터 계층 구조 및 수명주기 매트릭스

### 3.1 엔티티 관계 계층 (`──>` DB FK, `..>` JSON 소프트 참조)

- `ProviderProfileRow` (`provider_profiles`, 1)
  - `──< ModelCacheRow` (`model_cache`, N, `provider_profile_id`, UNIQUE `(provider_profile_id, model_id)`)
  - `──< ModelProfileRow` (`model_profiles`, N, `provider_profile_id`; `model_id ..> model_cache.model_id`)
    - `──< ChatProfileRow` (`chat_profiles`, N, `model_profile_id`, 내장 `prompt_order_json`)
      - `..> AIPersonaRow` (`ai_personas`, 1..5 via `ai_persona_ids_json`)
      - `..> LorebookRow` (`lorebooks`, 0..5/10 via `lorebook_ids_json`) `──< LoreEntryRow` (`lore_entries`, N, `lorebook_id`)
      - `..> WorldbookRow` (`worldbooks`, 0..5/10 via `worldbook_ids_json`) `──< WorldEntryRow` (`world_entries`, N, `worldbook_id`)
      - `──< ChatSessionRow` (`chat_sessions`, N, `chat_profile_id`, `user_persona_id ──> user_personas.id`)
        - `──< ChatMessageRow` (`chat_messages`, N, `session_id`)
        - `──< SceneStateRow` (`scene_states`, 1:1 UNIQUE `session_id`; `state_blob` 내 `present_character_ids ..> ai_personas.id`)
        - `──< DynamicStateRow` (`dynamic_states`, N, UNIQUE `(session_id, character_id)`, `character_id ──> ai_personas.id`)
          - `──< MemoryRow` (`memories`, N, `dynamic_state_id`, **쓰기 전용 그림자 테이블**)
        - `──< TurnResultRow` (`turn_results`, N, `session_id`, `user_message_id ──> chat_messages.id`, `assistant_message_id` UNIQUE `──> chat_messages.id`, UNIQUE `(session_id, user_message_id)`)
- 레거시 고아 테이블: `PersonaCardRow` (`persona_cards`) — FK 없음, 런타임 읽기/쓰기 0건.

### 3.2 엔티티별 CRUD·만료·삭제·FK 수명주기 매트릭스

| 엔티티 | 생성 | 수정 | 만료 / 아카이브 | 삭제 메커니즘 | 실제 Alembic DB FK / 연쇄 |
|---|---|---|---|---|---|
| `provider_profiles` | `POST /api/providers` | `PUT /api/providers/{id}` | 없음 | `ModelProfile` 참조 차단(409) 후 KeyStore→캐시→Row 삭제(비원자) | 자식 FK `NO ACTION` |
| `model_cache` | `fetch-models` | 전체 교체(`replace_for_provider`) | 24h TTL(`save_model_profile` 시만 검사) | Provider 삭제 시 명시 삭제 | `provider_profile_id` `NO ACTION` |
| `model_profiles` | `POST /api/model-profiles` | `PUT /api/model-profiles/{id}` (`created_at` 덮어씀) | 없음 | `ChatProfile` 참조 차단(409) | `provider_profile_id` `NO ACTION` |
| `user_personas` | `POST /api/user-personas` | `PUT /api/user-personas/{id}` (`enabled` 미노출) | 없음 | `ChatSession` 참조 차단(409) | 자식 `chat_sessions` `NO ACTION` |
| `ai_personas` | `POST /api/personas` | `PUT /api/personas/{id}` | 없음 | `ChatProfile` JSON 참조만 차단(409) | `dynamic_states` DB+ORM `CASCADE` |
| `lorebooks` / `worldbooks` | `POST` | **`PUT` API 미구현** | 없음 | `ChatProfile` JSON 참조 차단(409) 후 ORM cascade | 자식 엔트리 DB `NO ACTION`, ORM `delete-orphan` |
| `lore_entries` / `world_entries` | `POST`, `vibe-fill/approve` | `PUT` (`WorldEntry.category` 불가) | 없음 | 단건 즉시 삭제 | 부모 FK `NO ACTION` |
| `chat_profiles` | `POST /api/chat-profiles` | `PUT /api/chat-profiles/{id}` (`created_at` 덮어씀) | 없음 | `ChatSession` 참조 차단(409) | `model_profile_id` `NO ACTION`; JSON 참조 무제약 |
| `chat_sessions` | `POST /api/sessions` (원자적 생성) | 상태 전이만 (`archived` API 없음) | `archived` 미구현 | `delete_graph()` 역순 삭제 | `chat_messages` DB **`NO ACTION`** (ORM과 드리프트) |
| `chat_messages` | WS 턴 (append-only) | 불가 | 없음 (256 KiB 스냅샷 누적) | 세션 삭제 시만 (`delete_by_session`은 실패) | `turn_results`가 **`NO ACTION`**으로 참조 |
| `scene_states` | 세션 생성 시 1:1 | `apply_post_turn_result` CAS | 없음 (배열 32/플래그 64 상한 → 동결) | `delete_graph` / DB `CASCADE` | `session_id` `ON DELETE CASCADE` |
| `dynamic_states` | 세션 생성 시 캐릭터별 | `apply_post_turn_result` CAS | 기억 32 / 이벤트 16 초과분 영구 삭제 | `delete_graph` / DB `CASCADE` | `character_id`, `session_id` `ON DELETE CASCADE` |
| `memories` | `apply_post_turn_result` | 매 턴 전체 삭제 후 재삽입 | 32개 초과분 삭제 | `delete_graph` / DB `CASCADE` | `dynamic_state_id` `ON DELETE CASCADE` |
| `turn_results` | `apply_post_turn_result` / `record_failed_turn_result` | 불가 (1:1 충돌 거부) | 없음 (턴당 무한 누적) | `delete_graph` | `session_id` `CASCADE`, **두 `message_id` `NO ACTION`** |

### 3.3 턴별 런타임 상태 전이 흐름
```text
WS 수신 (chat.py:529)
 └─> _stream_ai_response() (chat.py:549)
      └─> producer_task = create_task(ChatService.start_user_turn()) (chat.py:632)
           ├─ _session_locks[session_id] 획득 (chat_service.py:382)
           ├─ 1. save_user_message() → DB `chat_messages` 즉시 커밋 (line 383)
           ├─ 2. Session 전이: draft/stopped/failed → active → streaming (lines 414-417)
           ├─ 3. PromptService.build_prompt() → SceneState + DynamicState + Lore/World + History 조립 (line 467)
           ├─ 4. Provider.stream_chat() → WS 텍스트 청크 송신 (lines 499-515)
           ├─ 5. save_assistant_message() → DB `chat_messages` 커밋 (⚠️ line 271 content 섀도잉 발생)
           ├─ 6. _post_turn_process() [최대 30s 동기 블로킹, on_finish 전 대기] (lines 534, 568)
           │     ├─ PostTurnAnalyzer.analyze_turn() (post_turn_analyzer.py:245)
           │     └─ repos.apply_post_turn_result() [단일 트랜잭션 + CAS] (repositories.py:735)
           ├─ 7. Session 전이: streaming → active (lines 539-541)
           └─ 8. on_finish() → WS `{"type": "done"}` 송신 (line 543)
```

---

## 4. Data Consumption & Dead Data 매트릭스

| 데이터 계층 | 필드 / 테이블 | Chat LLM 주입 | 주입 형식 / 위치 | `PostTurnAnalyzer` 주입 | 상태 판정 |
|---|---|---|---|---|---|
| `WorldbookRow` | `name`, `description` | X | - | X | **DEAD DATA** |
| `WorldEntryRow` | `content` (`enabled=1`) | O | `system` (`worldbook` 블록) | X | 소비됨 (전역 priority·5000토큰 상한 누락) |
| `WorldEntryRow` | `title`, `category` | X | `category`는 스냅샷 메타 전용 | X | **DEAD DATA (프롬프트 미주입, 수동 생성 API 누락)** |
| `LorebookRow` | `name`, `description` | X | - | X | **DEAD DATA** |
| `LoreEntryRow` | `activation_keys_json`, `priority`, `enabled` | 매칭 입력 | `match_lore_entries()` | X | 소비됨 (`break` 버그·한국어/SceneState 미지원) |
| `LoreEntryRow` | `content` / `title` | `content`만 O | `system` (`lorebook` 블록) | X | `title` **DEAD DATA** |
| `AIPersonaRow` | 14개 평탄화 컬럼 | O (`enabled=1`) | `system` (`ai_persona`, 라벨+원시 JSON) | 1번 캐릭터 `name` 헤더만 | **모순·중복** (`relationships` 정적 수치 충돌, 4개 섹션 2중 주입) |
| `source_persona_json` | `behavior_rules`, `emotional_dynamics`, `memory_policy`, `response_rules`, `habits` | O | `ai_persona` 하단 `json.dumps` | **X** (`spec.md:1914` 위반) | 채팅은 중복 소비 / **Analyzer는 DEAD** |
| `source_persona_json` | `identity.{birthday, cultural_context, current_location, education}`, `skills.{secondary_skills, private_interests, things_avoided}`, `generation_summary.*` | X | - | X | **DEAD DATA** |
| `PersonaCardRow` | `persona_cards` 테이블 전체 | X | - | X | **DEAD TABLE** |
| `UserPersonaRow` | `description`, `speaking_style`, `boundaries` (`enabled=1`) | O | `system` (`user_persona`, 헤더 없음) | X | 소비됨 |
| `UserPersonaRow` | `name` | X | - | X | **DEAD DATA (프롬프트 미주입)** |
| `SceneState` | `location`, `time_label`, `situation_summary`, `active_events`, `active_facts`, `unresolved_hooks`, `scene_flags` | O | `system_base` 결합 (`[현재 장면 상태(SceneState)]`) | O (`model_dump_json`) | 소비됨 (빈 초기 헤더·예산 초과 크래시·해소 불가) |
| `SceneState` | `present_character_ids` | O (결함) | `- 등장 캐릭터: ai_...` (원시 ULID) | O (`model_dump_json`) | **형식 결함** (이름 매핑 누락) |
| `DynamicCharacterState` | `relationship_state` 8개 수치, `current_emotional_state` | 조건부 O | `ai_persona` 두 번째 블록 | O (JSON) | 소비됨 (**무음 탈락 위험**, `ai_persona` 비활성 시 소멸) |
| `DynamicCharacterState` | `topic_comfort`, `active_defense_strategy` | 읽기 O | `주제별 편안함:`, `활성 방어전략:` | 읽기 O / **쓰기 X** | **DEAD WRITE PATH** (영구 동결/빈값) |
| `DynamicCharacterState` | `memories` (최근 5) / `events` (최근 3) | 조건부 O | `최근 기억:`, `최근 이벤트:` | 최근 8 / 4 | 부분 소비 (**6~32번 기억·4~16번 이벤트·`impact`/`turn` 비가시**) |
| `MemoryRow` | `memories` 테이블 전체 | X | - | X | **100% WRITE-ONLY DEAD TABLE** |
| `TurnResultRow` | `summary`, `outcome`, `player_commitments`, `npc_actions` | X | - | X | **DEAD DATA (컨텍스트 미반영, UI 조회 전용)** |
| `ChatMessageRow` | `role`, `content` (최근 64건) | O (오염) | `messages[1:-1]` | 최근 10건 | **`CRIT-01` 오염** + 64메시지 하드캡 |
| `ChatMessageRow` | `token_estimate`, `prompt_snapshot_json` | X | - | X | `token_estimate` **DEAD** |
| `ModelCache` | `supports_system_prompt`, `supports_json_mode` | X | - | X | **DEAD CAPABILITY** (Gemini JSON mode 항상 False) |
| `UserPreferences` | `streaming_enabled`, `default_provider_id`, `ui_locale`, `font_size` | X | UI/Vibe만 일부 참조 | X | `streaming_enabled`/`default_provider_id`/`ui_locale`/`--font-size-base` **DEAD** |

---

## 5. 확정 결함 카탈로그

### 5.1 Critical (8건 — 즉시 플레이 불능 · 데이터 파괴 · 시스템 교착)

- **[CRIT-01] `ChatService.save_assistant_message()`의 `content` 변수 섀도잉으로 모든 AI 응답 영구 손실**
  - 근거: `src/chitchat/services/chat_service.py:229, 266-273, 308-313, 521-536, 591`
  - `prompt_snapshot.messages` 순회 중 `line 271`이 파라미터 `content`를 재할당해 마지막 슬롯(`current_input`)으로 덮어씀 → DB `assistant` 행이 사용자 입력으로 저장되고 2턴차 히스토리·로어 스캔·`PostTurnAnalyzer` 전체가 붕괴.
- **[CRIT-02] `PostTurnAnalyzer`의 과도한 exact-span·자동 승격 함정·한국어 제약이 `SceneState` 진화를 구조적으로 동결**
  - 근거: `src/chitchat/services/post_turn_analyzer.py:24-28, 53-72, 75-216, 398-411, 490-495`, `src/chitchat/domain/scene.py:28, 60-62, 105-108`
  - `event_resolve`/`fact_remove`/`hook_resolve` Catch-22(과거 저장 문구 정확 일치 + 이번 턴 원문 부분문자열 동시 요구), `summary_set` 합성 요약 금지, `scene_patch: null` + `established_facts`/`unresolved_hooks` 자동 승격 시 `evidence` 부재로 100% `ValueError`, `_FLAG_TOKEN_ALIASES` 영어 11단어 제한, `_NON_COMMITMENT_PATTERN`의 `(?:^|\s)안\s*`·`(?:으)?면`·`아니` 한국어 오탐(`"안으로"`, `"안녕하세요"`, `"정면"`, `"피아니스트"`), 단일 `except Exception`의 `character_updates` 전량 폐기, 32/64 상한 퇴거 정책 부재.
- **[CRIT-03] WebSocket 스트리밍 취소/에러 시 `producer_task` 미취소 → 좀비 LLM 실행 및 DB 무단 변이**
  - 근거: `src/chitchat/api/routes/chat.py:500-509, 539-545, 631-681`
  - `_stream_ai_response()` 예외/취소 시 `sender_task`만 취소하고 `producer_task`를 취소·대기하지 않아 백그라운드 DB 저장·후처리 상태 변이 지속 및 `QueueFull` 연쇄 오류 유발.
- **[CRIT-04] `LoreEntry` 쓰기(API/VibeFill) vs 읽기(`PromptService`) 스키마 불일치로 로어북 연결 세션 영구 크래시**
  - 근거: `src/chitchat/api/routes/profiles.py:117-131`, `src/chitchat/domain/profiles.py:86-117`, `src/chitchat/services/prompt_service.py:189-200`, `src/chitchat/domain/vibe_fill.py:647`
  - 쓰기는 `content=""`, 6,001~16,384자, casefold 중복 키를 201로 저장하지만 읽기는 비활성(`enabled=0`) 엔트리까지 `LoreEntryData`(`min_length=1, max_length=6000`, 중복 금지)로 역직렬화해 세션 전체가 `ValidationError`로 마비됨.
- **[CRIT-05] Worldbook VibeFill 기본 4청크 생성 결과(>10개)가 승인 API `max_length=10`에서 무조건 HTTP 422 실패**
  - 근거: `src/chitchat/services/vibe_fill_service.py:510-583`, `src/chitchat/domain/vibe_fill.py:902-904`, `src/chitchat/api/routes/profiles.py:759-769`, `frontend/js/pages/worldbooks.js:394, 461-463`
  - 10카테고리 기본 4청크(최대 40개) 생성 결과를 `WorldBatchSaveRequest(max_length=10)`가 거부하며 부분 선택 UI도 없음.
- **[CRIT-06] 미연결 편집/삭제 UI + 409 참조 차단 결합으로 세션 1개 생성 즉시 설정 체인 영구 UI 데드락**
  - 근거: `frontend/js/pages/chat_session.js:46-65`, `chat_profiles.js:70-87`, `models.js:69-85`, `providers.js:42-47, 79-85, 103-167`, `src/chitchat/services/profile_service.py:437-448, 509-520`
  - 백엔드 `DELETE /sessions/{id}`와 `PUT` API들은 있으나 UI 버튼 미노출(`providers.js`는 수정 로직 구현돼 있으나 버튼만 누락) + 409 참조 차단이 맞물려 수정·삭제·API 키 복구 불가.
- **[CRIT-07] `PromptAssembler`의 필수 `dynamic_state_text` 무음 탈락 및 `spec.md §19.2.3` 우선순위 위반**
  - 근거: `src/chitchat/domain/prompt_assembler.py:83-93, 102-113`, `src/chitchat/services/prompt_service.py:155, 172`, `spec.md:1864`
  - `dynamic_state_text`가 `candidates["ai_persona"]`의 두 번째 블록으로 묶여 `ai_persona` 비활성 시 동반 소멸하고, `prompt_order` 순 배분으로 예산 부족 시 경고 없이 all-or-nothing 무음 탈락.
- **[CRIT-08] 세션 전환 크로스-세션 오염·WS 누수 + `UserPersona` "새로 작성" 기존 데이터 덮어쓰기**
  - 근거: `frontend/js/pages/chat_session.js:76-157`, `chat_composer.js:51-60, 226-352, 488-543`, `user_personas.js:11, 16, 29-36, 54-65`
  - `selectSession()`/`connectWebSocket()`/상태 조회 가드 부재로 빠른 전환 시 크로스-세션 오염 및 세션당 WS 상한(`limit=2`) 누수 발생; `user_personas.js`의 `<button type="reset">`이 hidden `#up-id`를 비우지 않아 기존 페르소나 사일런트 덮어쓰기.

### 5.2 High (12건 — 동적 세계관·장기 RP 핵심 결함)

- **[HIGH-01]** `estimate_tokens()` `(len+3)//4`의 한국어 토큰 3~10배 과소추정 및 컨텍스트 초과 축소 재시도 부재 (`prompt_blocks.py:12-18`, `chat_service.py:464-517`) *(8K 로컬 모델 한국어 기준 Critical)*
- **[HIGH-02]** `AIPersonaRow.relationships` 정적 `relationship_state`와 라이브 `DynamicCharacterState` 충돌 + 4개 섹션 2중 JSON 주입 + `PostTurnAnalyzer`의 캐릭터 심리 모델·멀티캐릭터 이름 매핑 누락 (`personas.py:222-255`, `prompt_service.py:109-172`, `post_turn_analyzer.py:274-291, 529-556`)
- **[HIGH-03]** `topic_comfort`·`active_defense_strategy`·연관 기억 검색 미구현 + 쓰기 전용 `memories` 테이블 + 최근 5개 기억·64메시지 하드캡 장기 기억 절벽 (`dynamic_state_engine.py:86, 164-165, 228-229, 271-283`, `repositories.py:519, 854-869`)
- **[HIGH-04]** `SceneState.present_character_ids` 원시 ULID(`ai_...`) 주입 및 세션 초기값 `[]` (`prompt_service.py:74-75`, `chat_service.py:87`, `chat_composer.js:588-589`)
- **[HIGH-05]** 로어북/월드북 결함: `lorebook_matcher.py:76-77` `break`(스펙 `continue` 위반), `SceneState` 미스캔, 다중 월드북 전역 priority 미정렬·`5000`토큰 상한 누락, 한국어 띄어쓰기/활용/보조키/재귀 미지원 (`lorebook_matcher.py:48-84`, `prompt_service.py:175-205`)
- **[HIGH-06]** `PromptOrder`의 `chat_history`·`current_input` 상대 배치 무시(시스템 5종 `messages[0]` 고정 병합) + 실패/취소 고아 `user` 잔존 및 홀수 절단으로 역할 교대 깨짐 (`prompt_assembler.py:117-146`, `chat_service.py:383, 445-453`)
- **[HIGH-07]** 플레이어 교정·복구 루프 전면 부재(상태 수동 수정/초기화/재시도, 메시지 편집/재생성/되감기, 중도 프로필 전환) + `scene_states`/`dynamic_states` in-place 덮어쓰기 및 `turn_results` 역패치 미기록으로 롤백 구조적 불가 (`chat.py:131-400`, `models.py:308-404`, `spec.md §19.1.2`)
- **[HIGH-08]** `ChatProfile` 수정 및 `AIPersona` 비활성화/삭제 시 활성 세션 `DynamicState`/`SceneState` 정합성 붕괴 (`profile_service.py:148-159, 458-507`, `prompt_service.py:111, 160-171`, `post_turn_analyzer.py:275-289`)
- **[HIGH-09]** Alembic 실제 DDL vs ORM `ON DELETE CASCADE` 누락 드리프트(`chat_messages.session_id`, `turn_results.*_message_id`가 실DB에서 `NO ACTION` → `delete_by_id`/`delete_by_session`·메시지 삭제 시 `IntegrityError`) (`models.py:266, 389, 392`, `792a1c255924_initial_schema.py:161`, `a1c6a13881f4_create_scene_states_and_turn_results.py:44, 46`)
- **[HIGH-10]** 서비스 `ValueError`/`IntegrityError` 미변환 → 정상 클라이언트 오류 HTTP 500 반환 + `validation_error_handler` 필드 원인 일괄 은폐 (`app.py:148-172`, `profiles.py`, `personas.py`, `chat.py`)
- **[HIGH-11]** `WorldEntry.category` 수동 생성/수정/UI 전면 단절 + WAL 모드 마이그레이션 백업/복구 시 `wal_checkpoint` 및 `-wal`/`-shm` 사이드카 미처리 위험 (`profiles.py:146-158, 605-622, 688-714`, `worldbooks.js:164-286`, `migrations.py:138-164`)
- **[HIGH-12]** 실시간 채팅 UX 파손 4종: 스트리밍 중 Enter 사일런트 유실(`chat.js:117-122`), 30초 후처리 중 "분석 중" 상태 없이 Stop 시 완성 응답 화면 파괴(`chat_composer.js:122-129`), 120초 유휴 `TimeoutError` WS 크래시(`chat.py:517-546`), 페이지 복귀 `currentSessionId` 불일치(`app.js:32-38`) + 매 턴 Inspector 탭 강제 전환·동적 상태/턴 결과 핵심 필드 미렌더링·재로드 시 `turn_result_status` 소실(`chat_composer.js:114, 239-302, 580-651`)

### 5.3 Medium / Low 주요 요약
- **MED-01**: `PostTurnAnalyzer` 프롬프트 JSON 템플릿 `//` 주석 포함·`evidence` 예시 누락·닫히지 않은 코드 펜스 `ValueError` 미처리·`supports_json_mode` 미사용; `capability_mapper.py:69, 108` `null` 크래시 위험; Gemini `supports_json_mode` 항상 `False`; 런타임 `supported_parameters`/`max_output_tokens` 미검증.
- **MED-02**: 장기 세션 관계 수치 감쇠·체감 부재(10~15턴 내 100 포화), 감정 기본선 회귀 부재, 중복 기억 생성 및 100자 침묵 절단, `turn_number` 오프바이원/드리프트, `SceneState` `sorted()` 시간순 파괴.
- **MED-03**: `_session_tasks` 락 획득 전 덮어쓰기 및 `delete_session()` 락 내부 `pop()` 경합(`chat_service.py:150, 374-390`); 서버 재시작 시 `status="streaming"` 고착 세션 복구 부재; `Lorebook`/`Worldbook` `PUT` API 부재.
- **MED-04**: `build_prompt_preview()`(`max_output_tokens=1024`, 64건) vs 실실행(`2048`, 63건) 불일치 + 데스크톱 `mobile-open` 오부여(`chat.js:102`).
- **MED-05**: `lorebook_ids`/`worldbook_ids` 중복 허용·상한 불일치(5/10/무제한); `ModelProfile`/`ChatProfile`/`TurnResult` 수정 시 `created_at` 덮어쓰기; `UserPersona.enabled` API 미노출; `ModelCache` 전체 교체로 언로드 모델 단절; `SceneState` 빈 초기 헤더·예산 초과 영구 중단; 빈 `system_base` 크래시; `state_codec` 4 MiB 인코드/디코드 off-by-one; 번들 `chitchat.sqlite3` 구버전(`a1c6a13881f4`).
- **MED-06**: `personas.js` JSON 토글 OFF 시 수정 유실·`JSON.parse("null")` 함정·수동 AI 페르소나 생성 부재; `prompt_order.js` 활성 토글/기본값 초기화 부재·`BLOCK_COLORS` 오타(`lorebook_match`→`lorebook`); `settings.js` Dead 설정 및 `variables.css` 미정의 CSS 변수 6종(`--accent`, `--danger`, `--success`, `--bg-sidebar`, `--surface-elevated`, `--font-mono`).
- **LOW**: 로어북 스캔 윈도우 7+1 off-by-one 및 대소문자 정렬, `chat_history` 비활성 시 `truncated_count` 불일치, `AIPersonaRow` 감사 타임스탬프 누락, `lore_entries`/`world_entries` FK 인덱스 누락, `prompt_snapshot_json`/`turn_results` 아카이빙 부재, `vibe_fill.py` 스키마 축소·미사용 레거시 `DynamicStateEngine` 분석 메서드, OpenRouter/LM Studio 마지막 usage-only 청크 스킵, 스펙/`designs.md` 드리프트.

### 5.4 교차 검증 보정 메모
- `#9 C-2` (Alembic vs ORM `ON DELETE CASCADE` 누락) → 현재 `delete_graph()` 우회로 즉시 런타임 크래시는 없으므로 **High(`HIGH-09`)**로 보정.
- `#8 C-4` (복구/개입 루프 부재) → `spec.md §19.1.2`/`DD-31`의 의도적 v1.2.0 범위 제외이므로 **High(`HIGH-07`)**로 통합.
- `#10 CTX-C02` (`estimate_tokens()` 과소추정) → `spec.md §12.5` MVP 근사 명시 및 대형 모델 완화 효과를 반영해 **High(`HIGH-01`)**(단 8K 로컬 모델 한국어 기준 Critical)로 보정.
- `#7 L3` (`gemini_provider.py:213` `chunk.text`) → 신형 SDK에서 비텍스트 시 예외 대신 `None` 반환 가능(`text = chunk.text or ""` 가드 필요).

---

## 6. Verified Healthy (리메디에이션 중 반드시 보존할 불변조건)
1. `RepositoryRegistry.apply_post_turn_result()` 단일 트랜잭션·낙관적 CAS(`revision`, `version`)·메시지 귀속 검증 및 `record_failed_turn_result()` 보상 기록(`repositories.py:735-903`).
2. `engine.py:38-44`의 매 커넥션 `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL` 적용.
3. `ChatSessionRepository.delete_graph()` FK 안전 역순 삭제(`repositories.py:486-501`).
4. `state_codec.py`/`dynamic_state_engine.py`의 ZSTD 압축 1 MiB / 해제 4 MiB 폭탄 방어 및 identity 교차 검증.
5. `save_lore_entries_batch`/`save_world_entries_batch`의 `sha256(request_id:index)` 멱등성(`profile_service.py:295-377`).
6. `PromptOrder` 필수 블록(`system_base`, `current_input`) 검증(`prompt_order.py:27-51`), SPA 10개 페이지 primary GET `AbortController` 취소·UserPersona/Settings durable mutation·모달 포커스 트랩·CSP 헤더·WS capability 핸드셰이크.
