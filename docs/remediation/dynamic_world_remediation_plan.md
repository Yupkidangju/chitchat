# ChitChat 동적 월드 리메디에이션 계획 및 구현 로드맵

- **작성 일시**: 2026-12-07
- **근거 문서**: [dynamic_world_audit_report.md](dynamic_world_audit_report.md), `spec.md`, `DESIGN_DECISIONS.md`, `designs.md`, `AI_IMPLEMENTATION_DOC_STANDARD.md`, `AI_CODING_STANDARD.md`
- **문서 성격**: 구현자가 추가 기획 회의 없이 바로 착수·검증·완료할 수 있는 동결된 리메디에이션 마스터 플랜

---

## 1. 범위 닫기 (Scope Closure)

### 1.1 목표
1. **동적 월드 데이터 파이프라인 전면 복구**: AI 응답 손실(`CRIT-01`), 한국어 `SceneState` 동결(`CRIT-02`), 취소 좀비 변이(`CRIT-03`), 스키마 불일치·422 실패(`CRIT-04`, `CRIT-05`), 컨텍스트 예산 무음 탈락(`CRIT-07`)을 해결하여 30~100+턴 한국어 멀티캐릭터 RP가 일관되게 진화하도록 복구한다.
2. **실DB 무결성 및 플레이어 주도권 확보**: Alembic `ON DELETE CASCADE` 복구, 세션-프로필 동기화, 스냅샷 기반 되감기·재생성·후처리 재시도·상태 수동 개입(`HIGH-07`~`HIGH-09`), VibeSmith 심리 루프 및 연관 기억 검색(`HIGH-02`, `HIGH-03`)을 완성한다.
3. **채팅 중심 UI + 클릭 오픈 설정 패널 + 미니멀리즘 블랙&화이트 테마 리팩토링**:
   - 설정/관리 UI 데드락(`CRIT-06`)과 세션 전환 레이스(`CRIT-08`)를 해소한다.
   - 기존 10개 메뉴 상시 사이드바를 제거하고 **채팅 중심 3-존 워크스페이스**로 재편하며, 모든 관리/설정 화면(`공급자`, `모델`, `페르소나`, `사용자 역할`, `로어북`, `월드북`, `채팅 프로필`, `프롬프트 순서`, `일반 설정`)은 **클릭으로 열리는 별도 오버레이 패널**로 통합하고, 전체 UI를 **미니멀리즘 블랙 & 화이트(Monochrome Editorial B&W)** 라이트/다크 이중 테마로 일관되게 리팩토링한다.

### 1.2 정량 성공 기준 (Exit Criteria)
- `.venv/bin/ruff check .` 0 errors, `.venv/bin/mypy src/chitchat` 0 issues.
- `.venv/bin/pytest -q` 기존 370개 + Phase 0~4 신규 회귀 테스트(Mock Provider 비어 있지 않은 다중 턴 E2E, 한국어 RP 35턴+ `SceneState` 추가/갱신/해소/퇴거, Alembic 실DB `ON DELETE CASCADE`, WS 취소 무변이, Worldbook 4청크 25+개 승인, 되감기/재생성/수동 상태 수정, 연관 기억 검색) 100% PASS.
- `alembic upgrade head`로 신규 DB 및 `a1c6a13881f4` 구버전 DB 업그레이드 후 `PRAGMA foreign_key_check` 0건.
- SPA 브라우저 검증(`scripts/verify_spa_lifecycle.mjs`, `verify_spa_rapid_navigation.mjs`, `verify_spa_mutation_navigation.mjs` + 신규 채팅 중심/설정 패널/B&W 라이트·다크 테마/편집·삭제·세션전환·UserPersona reset E2E) 100% PASS, 런타임 콘솔 에러 0건.
- `spec.md`, `DESIGN_DECISIONS.md`, `designs.md`, `implementation_summary.md`, `CHANGELOG.md`, `docs/remediation/dynamic_world_remediation_evidence.md` 동기화 및 빌드(`python scripts/build.py`) 검증 완료.

### 1.3 비목표 (Non-Goals)
- 다중 사용자 클라우드 서버/외부 DBMS(PostgreSQL) 전환.
- 외부 임베딩 API/벡터 DB 신규 도입(로컬 SQLite + 키워드·감정영향·최신성 기반 연관 기억 검색 범위 유지).
- 기존 sealed 감사 산출물(`docs/multi_audit/1`~`8`) 및 이전 턴 기록(`docs/remediation/turn2`~`turn8`) 수정.
- 사용자 명시 승인 없는 Git `commit` / `push` / `tag`.

---

## 2. 동결된 아키텍처 & UI 결정 (Frozen Decisions: FD-01 ~ FD-13)

### FD-01. 어시스턴트 응답 보존 및 스냅샷 격리 (`CRIT-01`)
- `ChatService.save_assistant_message()`(`src/chitchat/services/chat_service.py:266-273`)에서 스냅샷 루프 지역 변수명을 `msg_content`로 분리하여 파라미터 `content`(LLM 응답 원문)가 절대 덮어쓰이지 않도록 고정한다.
- E2E 테스트는 반드시 **비어 있지 않은 Mock 스트림 + `prompt_snapshot != None`** 경로에서 1턴 저장 → DB `assistant` 원문 일치 → 2턴차 `PromptService` 히스토리 및 `PostTurnAnalyzer` `assistant_text` 반영을 검증한다.

### FD-02. WebSocket 취소 생명주기, 후처리 단계 분리, Keepalive (`CRIT-03`, `HIGH-12`)
- `_stream_ai_response()`(`src/chitchat/api/routes/chat.py:631-681`)의 `CancelledError` 및 일반 `Exception` 블록에서 `sender_task`뿐만 아니라 `producer_task.cancel()` 후 `await asyncio.gather(producer_task, return_exceptions=True)`를 수행한다.
- 스트리밍과 후처리 단계 분리:
  1. `save_assistant_message()` 커밋 직후 백엔드는 WS로 `{"type": "analyzing", "message_id": "<assistant_msg_id>"}` 이벤트를 전송한다.
  2. `_post_turn_process()` 완료 후 `{"type": "done", ...}` 이벤트를 전송한다.
  3. **취소 경계**: 텍스트 스트리밍 중 중지하면 스트림을 취소하고 부분 응답은 저장하지 않지만, 이미 `analyzing` 단계(AI 응답 DB 커밋 완료)에 진입한 뒤 사용자가 중지를 누르면 완료된 AI 응답 텍스트를 화면에서 덮어쓰지 않고 후처리만 중단 또는 백그라운드 완료 처리한다.
- WS Keepalive: 서버는 `asyncio.timeout(30)` 단위로 수신 대기하며 타임아웃 시 `{"type": "ping"}` 전송(클라이언트 `{"type": "pong"}` 응답, 무응답 120초 초과 시 안전 종료). `TimeoutError`를 정상 핸들링하고 연결 끊김 시 프론트엔드 `sendMessage()`가 무음 반환 대신 재연결 토스트를 표시한다.

### FD-03. `LoreEntry` & `WorldEntry` 단일 진실원 스키마 및 4청크 승인 (`CRIT-04`, `CRIT-05`, `HIGH-11`)
- `LoreEntry` 제약 단일화: 쓰기(`LoreEntryCreateRequest`, `parse_lore_response`)와 읽기(`LoreEntryData`)가 공통 상수 `LORE_CONTENT_MIN_LEN = 1`, `LORE_CONTENT_MAX_LEN = 6000`(및 UTF-8 16 KiB 상한)을 사용한다. `activation_keys`는 쓰기·읽기 모두에서 공백 제거 후 `casefold()` 기준 중복 자동 제거(순서 보존)한다.
- `PromptService.build_prompt()`(`prompt_service.py:189-200`)는 `enabled=True`인 로어 엔트리만 역직렬화하며, 기존 DB의 손상 행 1건 때문에 전체 세션이 크래시하지 않도록 행 단위 예외 포착 + 경고 로깅 후 건너뛴다.
- `WorldBatchSaveRequest`(`profiles.py:761`) 및 `parse_world_response()`(`vibe_fill.py:902`)의 승인 상한을 `max_length=40`(4청크 × 10개)으로 상향하고, 청크 간 중복 제목은 자동 병합/중복 제거한다. 프론트엔드 `worldbooks.js` / `lorebooks.js` 승인 모달에 개별 체크박스 선택과 전체 내용 펼침 미리보기를 제공한다.
- `WorldEntry.category`: `WorldEntryCreateRequest`, `WorldEntryUpdateRequest`, `WorldEntryData`, `PUT /api/world-entries/{id}`, `worldbooks.js` 목록 배지 및 추가/편집 폼에 전면 연결한다.

### FD-04. `PostTurnAnalyzer` 근거 검증 & `SceneState` 진화 재설계 (`CRIT-02`, `MED-01`, `MED-02`)
- **근거 검증 재설계** (`post_turn_analyzer.py`):
  - **추가(`event_add`, `fact_add`, `hook_add`, `location_set`, `time_set`)**: 의미적 근거(`evidence`) 첨부는 유지하되, verbatim 연속 부분문자열 강제를 완화하여 **핵심 어근/키워드 앵커 1개 이상 일치 또는 구조화 출력 검증**으로 전환한다(프롬프트 인젝션 패턴 차단은 유지).
  - **해소/제거(`event_resolve`, `fact_remove`, `hook_resolve`)**: 새 대사 verbatim 요구를 **완전 제거**한다. 대신 `target`이 현재 `SceneState`에 실제 존재하는 항목인지(정규화 매칭 포함)와 짧은 해소 근거 존재 여부만 검사한다.
  - **`summary_set`**: 현재 턴 원문 verbatim 강제를 제거하고 1~300자 한국어/영어 합성 요약을 허용한다.
  - **`established_facts` / `unresolved_hooks` 자동 승격 모순 제거**: `scene_patch: null`일 때 `evidence=[]` 패치를 자동 조립해 스스로 `ValueError`를 내는 코드(`lines 401-408`)를 제거한다.
  - **`scene_flags`**: 영어 11단어 화이트리스트(`_FLAG_TOKEN_ALIASES`)를 제거하고 `FLAG_KEY_PATTERN` + 값 타입(`bool | str | int`) 검증만 적용한다.
  - **`_NON_COMMITMENT_PATTERN` 한국어 오탐 수정**: `"안"`을 `(?:^|\s)안\s+(?=\S)`(독립 부정 부사)로, `"아니"`를 단독 부정 어절(`(?:^|\s)아니(?:야|다|오|에요|예요|라고)?(?:\s|$)`)로, `"면"`을 조건 어미(`(?:으)?면\s+`)로 한정하여 `"안으로 들어간다"`, `"안녕하세요"`, `"정면"`, `"피아니스트"` 오탐을 제거한다.
  - **부분 실패 격리**: `scene_patch` 검증이 실패해도 `scene_patch`만 스킵(`analysis_status="partial"`)하고 유효한 `character_updates`(관계·감정·기억)는 정상 커밋한다.
- **`SceneState` 시간순 보존 & 상한 퇴거(Eviction)**: `apply_patch()`의 알파벳 `sorted()`를 제거해 삽입 시간순을 유지한다. `active_events`/`active_facts`/`unresolved_hooks` 32개 및 `scene_flags` 64개 도달 시 가장 오래된 항목부터 FIFO 퇴거(eviction)하여 영구 동결을 방지한다.
- **프롬프트·파서 견고화**: 분석 프롬프트 JSON 템플릿의 `//` 주석 제거, `evidence` 정확한 JSON 예시 추가, 닫히지 않은 ```` ```json ```` 복구 파싱, `supports_json_mode=True` 모델에서 JSON mode/structured output 요청 활성화.

### FD-05. `PromptAssembler` 예산 우선순위 · 한국어 토큰 추정 · 역할 교대 · 중복/모순 제거 (`CRIT-07`, `HIGH-01`, `HIGH-02`, `HIGH-04`, `HIGH-05`, `HIGH-06`, `MED-04`, `MED-05`)
- **`spec.md §19.2.3` 2단계 예산 배분**:
  1. **필수·연속성 선할당**: `system_base` + `current_input` → `scene_state` → `dynamic_state`(캐릭터별 개별 블록으로 분리하여 `ai_persona` 활성 여부와 독립적으로 필수 우선순위 확보).
  2. **잔여 예산 배분**: `ai_persona`(캐릭터별 블록) → `user_persona` → `worldbook`(전역 `priority` 내림차순 정렬, `WORLD_ENTRY_MAX_INSERT_TOKENS = 5000` 상한) → `lorebook`(`break`→`continue` 수정, `SceneState` 텍스트 포함 스캔, `[-8:]` off-by-one 수정, `max_tokens=3000` 상한) → `chat_history`(최신 우선).
- **한국어 친화 토큰 추정 & 초과 재시도**:
  - `estimate_tokens(text)`(`prompt_blocks.py:12-18`)를 ASCII `0.25 tok/char`, 비-ASCII(한글/CJK/이모지) `1.5 tok/char` 가중 합산(`ceil`) + 메시지당 `4`토큰 프레이밍 오버헤드로 교체한다.
  - Provider가 컨텍스트 길이 초과(400)를 반환하면 히스토리/로어북을 50% 축소해 1회 자동 재시도한다.
- **`PromptOrder` 상대 배치 & 역할 교대 정규화**:
  - `chat_history` 뒤에 배치된 `lorebook`/`user_persona`/`worldbook` 블록은 `messages` 배열에서 `chat_history` 뒤(`current_input` 직전)의 후행 `system`/`user` 컨텍스트 슬롯으로 배치해 스냅샷과 실제 전송 구조를 일치시킨다.
  - `messages` 조립 시 연속 동일 역할(`user, user`)을 병합하고, 히스토리 절단 결과 `assistant`가 첫 히스토리 턴이 되면 선행 `assistant`를 제거해 역할 교대를 보장한다.
- **`SceneState` / `AIPersona` / `UserPersona` / 메타 주입 정비**:
  - `SceneState.present_character_ids`를 캐릭터 `name`으로 매핑(`"- 등장 캐릭터: 리아, 카이"`)하고, 신규 세션 생성 시 활성 AI 페르소나 ID로 초기화하며, 모든 필드가 비어 있으면 빈 헤더를 출력하지 않는다.
  - `AIPersona` 프롬프트 조립 시 `relationships`에서 정적 초기 `relationship_state`를 제외해 라이브 `DynamicCharacterState`와 모순을 제거하고, 4개 중복 섹션(`response_rules`, `habits.speech`, `core_wants`, `core_fears`)을 단일화한다.
  - `UserPersona.name`, `WorldEntry.title`/`category`, `LoreEntry.title`을 프롬프트 본문에 포함한다.
  - 빈 `system_base` + 다른 시스템 블록 부재 시 `ChatCompletionMessage(min_length=1)` 크래시를 방어하고, `build_prompt_preview()` 기본값(`max_output_tokens=2048`, 히스토리 63건)을 실실행과 일치시킨다.

### FD-06. 오류 계약 & HTTP 상태 코드 정규화 (`HIGH-10`)
- `app.py` 글로벌 예외 핸들러에 `ValueError`→422, `LookupError`/`KeyError`→404, `sqlalchemy.exc.IntegrityError`→409 매핑을 추가한다(내부 트레이스백/SQL 원문 미노출).
- `validation_error_handler`는 각 오류 항목의 `field` 경로와 안전한 한글 사유 메시지를 반환해 프론트엔드 폼이 사용자에게 구체적 복구 안내를 표시할 수 있게 한다.

### FD-07. UI 데드락 해소 · 세션 레이스 가드 · 실시간 채팅 UX 안정화 (`CRIT-06`, `CRIT-08`, `HIGH-12`)
- `providers.js`, `models.js`, `chat_profiles.js`에 편집 버튼 연결(기존 `PUT` API 호출), `chat_session.js`에 세션 삭제 버튼(+확인 모달, `DELETE /api/sessions/{id}`) 연결.
- `user_personas.js`에서 `새로 작성` 클릭 시 `#up-id` hidden input을 명시적으로 `""` 초기화한다.
- `selectSession()`, `connectWebSocket()`, `loadOlderMessages()`, `refreshDynamicState()`, `refreshSceneState()`, `showPromptSnapshot()`에 `sessionGeneration` + `AbortSignal` + `getState('currentSessionId') === sessionId` 가드를 추가하고, `ws-capability` 응답 직후 generation 불일치 시 소켓 연결을 즉시 중단한다.
- 스트리밍 중 Enter 입력 차단(`getState('isStreaming')`), 매 턴 완료 시 Inspector 탭 강제 전환 제거, `DynamicState`(`defense_strategy`, `events`, `topic_comfort`, `memories[].impact/turn`) 및 `TurnResult`(`facts`/`hooks`/`evidence`, 캐릭터 이름 매핑, `GET /sessions/{id}` 응답에 `turn_result_status` 포함)를 UI에 완전 렌더링한다.

### FD-08. Alembic 실DB 무결성 & WAL 안전 마이그레이션 (`HIGH-09`, `HIGH-11`)
- 신규 Alembic 마이그레이션에서 `batch_alter_table`로 `chat_messages.session_id`와 `turn_results.user_message_id`/`assistant_message_id`에 `ON DELETE CASCADE`를 실제 SQLite DDL에 반영하고, `lore_entries.lorebook_id`, `world_entries.worldbook_id`, `chat_sessions.chat_profile_id` 등 누락 FK 인덱스를 추가한다.
- `migrations.py` 백업 전 `PRAGMA wal_checkpoint(TRUNCATE)`를 실행하고, 실패 복원 시 잔여 `-wal`/`-shm` 사이드카 파일을 정리한다. 번들 `chitchat.sqlite3`를 최신 `head` 리비전으로 동기화(또는 생성/초기화 정책 명시)한다.

### FD-09. 세션-프로필 정합성 · 기동 복구 · CRUD 보완 (`HIGH-08`, `MED-03`, `MED-05`)
- `delete_ai_persona()`에서 `dynamic_states` 참조 시 409 차단; `enabled=False` 페르소나는 동적 상태 프롬프트 주입 및 `PostTurnAnalyzer` 대상에서 제외; 세션 중도 추가된 페르소나는 `source_persona_json` 초기 `relationship_state`로 초기화.
- 앱 기동(`lifespan`) 시 DB에 `status="streaming"`으로 고착된 세션을 `status="stopped"`로 일괄 복구.
- `_session_tasks` 등록을 `_session_locks` 획득 내부로 이동하고 `delete_session()`의 락 정리 경합을 제거한다.
- `PUT /api/lorebooks/{id}`, `PUT /api/worldbooks/{id}` 추가; `save_model_profile`/`save_chat_profile`/`TurnResultRepository.upsert` 수정 시 기존 `created_at` 보존; `lorebook_ids`/`worldbook_ids` 중복 차단 및 상한 10개 통일; `UserPersona.enabled` API 노출; `ModelCache` 비파괴 업서트; `state_codec` 4 MiB 경계(`>`) 일치.

### FD-10. 턴 스냅샷 기반 되감기·재생성·수동 상태 개입 (`HIGH-07`)
- `turn_results` 확장(또는 `turn_state_snapshots` 테이블 추가): 각 턴 후처리 적용 직전 상태(`pre_scene_blob`, `pre_dynamic_blobs_json`)를 ZSTD 압축 보관한다.
- 신규 엔드포인트 및 UI 액션:
  - `POST /api/sessions/{id}/rewind`: 지정 `message_id` 이후 메시지와 `turn_results`를 원자적으로 삭제하고 직전 턴 스냅샷으로 `scene_states`/`dynamic_states` 복원.
  - `POST /api/sessions/{id}/messages/{msg_id}/regenerate`: 마지막 어시스턴트 턴 롤백 후 동일 사용자 입력으로 재스트리밍.
  - `POST /api/sessions/{id}/messages/{msg_id}/retry-analysis`: `failed`/`partial` 턴의 `PostTurnAnalyzer` 재실행.
  - `PUT /api/sessions/{id}/scene-state`, `PUT /api/sessions/{id}/dynamic-state/{character_id}`, `POST /api/sessions/{id}/state/reset`: 플레이어 수동 상태 교정·초기화.
  - `PATCH /api/sessions/{id}/profile`: 세션 중도 `ChatProfile`/로어북/월드북 전환 및 신규 캐릭터 상태 안전 초기화.

### FD-11. VibeSmith 심리 루프 · 연관 기억 검색 · 장기 연속성 (`HIGH-02`, `HIGH-03`, `MED-02`)
- `PostTurnAnalyzer`에 전체 캐릭터 `id ↔ name` 매핑과 캐릭터별 압축 심리 정책(`core_dynamic`, `social_model.trust_builders/breakers/fears`, `emotional_dynamics`, `memory_policy`)을 주입한다.
- `topic_comfort` 델타 및 `active_defense_strategy` 갱신 경로를 `PostTurnAnalyzer`와 `DynamicStateEngine`에 구현한다.
- 쓰기 전용이었던 `memories` 테이블을 **실제 연관 기억 검색 저장소**로 승격한다(`mem.id` 유지 upsert, 32개 라이브 슬라이딩 윈도우 초과분도 `memories`에 아카이브 유지, 현재 입력/`SceneState` 키워드·`emotional_impact`·최신성 점수로 상위 5~8개 검색해 프롬프트 주입).
- 64메시지 초과 시 롤링 세션 요약(`SceneState.rolling_digest` 등) 유지, 관계 수치 체감(80+ 구간 상승폭 50% 감쇠) 및 감정 `default_baseline` 완만한 회귀, `turn_number` 오프바이원 수정, 직전 `TurnResult`의 `player_commitments`/`npc_actions` 차기 턴 연속성 블록 주입.

### FD-12. 어댑터·도구·레거시 마감 (`MED-01`, `MED-06`, `LOW`)
- `personas.js` JSON 토글 양방향 동기화·`JSON.parse("null")` 가드·수동 페르소나 생성 폼; `prompt_order.js` 활성 토글·필수 블록 잠금·기본값 초기화·`BLOCK_COLORS` 오타 수정(`lorebook`).
- `capability_mapper.py` `null` 안전화(`or []`) 및 Gemini `supports_json_mode` 추출; OpenRouter/LM Studio 마지막 usage-only 청크 수용; `capabilities.supported_parameters`/`max_output_tokens` 스트리밍 시 적용.
- Dead 설정 정리(`streaming_enabled` 실제 비스트리밍 지원 또는 UI 제거, `default_provider_id` 새 공급자/모델 기본 선택 연동, `ui_locale` 정리), 레거시 `persona_cards` deprecation 정리.

### FD-13. 채팅 중심 UI 리팩토링 · 클릭 오픈 설정/관리 패널 · 미니멀리즘 블랙&화이트 테마 (신규 핵심 요구사항)
1. **채팅 중심(Chat-First) 3-존 워크스페이스**:
   - 기존 상시 240px 10개 메뉴 좌측 네비게이션(`#sidebar`)을 폐지하고, 앱 진입 시 전체 뷰포트(`100vh`)가 **채팅 워크스페이스**로 동작한다.
   - **좌측 슬림 세션 레일 (`240px`, 접기 가능)**: `chitchat` 워드마크 + 버전, `+ 새 세션`, 세션 목록(활성 표시·삭제 버튼), 하단 고정 **`설정 및 관리`** 버튼 + **라이트/다크 전환 버튼**.
   - **중앙 채팅 스테이지 (`1fr`, 대화 폭 `max-width: 760px` 중앙 정렬)**:
     - 상단 미니멀 헤더(`48px`): 세션 제목, 연결 프로필/등장 캐릭터 요약, WS 연결 상태 dot, 우측 **`정보 패널`** 토글 버튼, **`설정`** 버튼.
     - 타임라인: 높은 가독성(`line-height: 1.65`), 턴별 인라인 액션(`프롬프트`, `턴 분석`, `되감기`, `재생성`, `재분석`).
     - 하단 컴포저: 입력창 + `전송 전 확인` + `전송/중지` + 후처리 `"장면·관계 분석 중..."` 인라인 상태 배지.
   - **우측 동적 월드 정보 패널 (`320px`, 접기 가능)**: `상태` / `장면` / `Inspector` 탭 + 상태 수동 편집/초기화 UI.
   - **세션/WS 유지 원칙**: 설정 패널을 열고 닫아도 활성 세션·WebSocket·스크롤 상태가 끊기지 않는다(기존 `navigateTo()` 시 `disconnectWebSocket()` 강제 호출 및 페이지 복귀 불일치 근본 해소).
2. **클릭으로 여는 별도 설정/관리 패널 (`#settings-panel`)**:
   - 헤더/세션 레일의 `설정` 버튼(또는 `Ctrl+,`) 클릭 시 `role="dialog" aria-modal="true"` 독립 오버레이 패널로 오픈(`Esc` 또는 닫기 버튼으로 복귀, `dialog.js` 포커스 트랩/포커스 복원 적용).
   - 데스크톱: `min(1080px, 92vw) × min(860px, 90vh)` 중앙 오버레이 패널(배경 스크림 `rgba(0,0,0,0.45)`). 모바일(`<1024px`): `100vw × 100vh` 풀스크린 시트.
   - 패널 내 좌측 그룹 메뉴(기존 9개 `data-page` 식별자 유지):
     - `월드 & 캐릭터`: `chat-profiles`, `personas`, `user-personas`, `lorebooks`, `worldbooks`, `prompt-order`
     - `시스템 & 모델`: `providers`, `models`, `settings`
   - 패널 닫기 시 변경된 프로필·테마·폰트 크기를 활성 채팅 화면에 비파괴 반영한다.
3. **미니멀리즘 블랙 & 화이트 (Monochrome Editorial B&W) 테마 토큰 (`frontend/css/variables.css`)**:
   - 기존 `#1a1a2e` / `#e94560` 네이비·핫핑크 팔레트, 2px 컬러 보더, UI 크롬 이모지 남발을 전면 제거한다(텍스트 라벨 + 단색 1.5px stroke 인라인 SVG 아이콘 사용).
   - **Monochrome Light (기본, `data-theme="light"`)**:
     - `--bg-primary: #ffffff`, `--bg-secondary: #fafafa`, `--bg-tertiary: #f4f4f5`, `--bg-card: #ffffff`, `--bg-sidebar: #fafafa`, `--surface-elevated: #ffffff`
     - `--text-primary: #09090b`, `--text-secondary: #52525b`, `--text-muted: #71717a`
     - `--accent-primary: #09090b`, `--accent-primary-fg: #ffffff`, `--accent: #09090b`, `--border: #e4e4e7`, `--border-strong: #18181b`
   - **Monochrome Dark (`data-theme="dark"`)**:
     - `--bg-primary: #09090b`, `--bg-secondary: #0f0f12`, `--bg-tertiary: #18181b`, `--bg-card: #121215`, `--bg-sidebar: #0c0c0e`, `--surface-elevated: #1c1c21`
     - `--text-primary: #fafafa`, `--text-secondary: #a1a1aa`, `--text-muted: #71717a`
     - `--accent-primary: #fafafa`, `--accent-primary-fg: #09090b`, `--accent: #fafafa`, `--border: #27272a`, `--border-strong: #fafafa`
   - 공통 규격: `--border-width: 1px`, `--border-radius: 6px`, `--border-radius-lg: 10px`, `--font-mono: 'JetBrains Mono', ui-monospace, monospace`, `--danger`, `--success` 시맨틱 토큰(상태 dot·오류 알림에만 최소 사용) 모두 정의하고, `--font-size-base`(`13px`/`15px`/`17px`)를 `body` 기본 크기로 실제 연결한다.

---

## 3. 단계별 구현 로드맵 (Phase 0 → Phase 4)

| Phase | 목표 | 해결 결함 ID | 주요 수정 대상 |
|---|---|---|---|
| **Phase 0** | 1턴차 데이터 손실·좀비 변이·422/크래시·UI 데드락 즉시 차단 | `CRIT-01`, `CRIT-03`, `CRIT-04`, `CRIT-05`, `CRIT-06`, `CRIT-08` | `chat_service.py`, `chat.py`, `profiles.py`, `domain/profiles.py`, `domain/vibe_fill.py`, `prompt_service.py`, `chat_session.js`, `chat_composer.js`, `chat_profiles.js`, `models.js`, `providers.js`, `user_personas.js` |
| **Phase 1** | 한국어 동적 세계관 루프·컨텍스트 예산·실시간 채팅 정상화 | `CRIT-02`, `CRIT-07`, `HIGH-01`, `HIGH-02`(프롬프트), `HIGH-04`~`06`, `HIGH-10`~`12`, `MED-04` | `post_turn_analyzer.py`, `scene.py`, `prompt_assembler.py`, `prompt_blocks.py`, `lorebook_matcher.py`, `prompt_service.py`, `app.py`, `profiles.py`, `worldbooks.js`, `chat.js`, `chat_composer.js` |
| **Phase 2** | 실DB CASCADE 무결성·세션-프로필 정합·스냅샷 되감기/재생성/수동 상태 개입 | `HIGH-07`~`09`, `HIGH-11`(WAL), `MED-03`, `MED-05` | `alembic/versions/*`, `models.py`, `repositories.py`, `migrations.py`, `profile_service.py`, `provider_service.py`, `state_codec.py`, `chat.py`, `chat_service.py`, `chat_composer.js` |
| **Phase 3** | VibeSmith 심리 루프·연관 기억 검색·장기 세션 연속성·어댑터 마감 | `HIGH-02`(Analyzer), `HIGH-03`, `MED-01`, `MED-02`, `LOW` | `post_turn_analyzer.py`, `dynamic_state_engine.py`, `repositories.py`, `prompt_service.py`, `providers/*`, `capability_mapper.py`, `user_preferences.py` |
| **Phase 4** | 채팅 중심 UI + 클릭 오픈 설정 패널 + 미니멀리즘 B&W 테마 리팩토링 & 통합 검증 | `FD-13`, `MED-06`, `designs.md` 드리프트 | `frontend/index.html`, `frontend/css/*`, `frontend/js/app.js`, `frontend/js/pages/*`, `scripts/verify_spa_*.mjs`, `designs.md`, `spec.md`, `DESIGN_DECISIONS.md`, `implementation_summary.md` |

### Phase별 필수 실행 절차 & Gate
모든 Phase는 **`spec.md`/`DESIGN_DECISIONS.md`/`designs.md` 계약 선갱신 → RED 회귀 테스트 추가 → 구현 → GREEN + 전체 품질 게이트 → `docs/remediation/dynamic_world_remediation_evidence.md` 증거 기록** 순서를 따른다.
- **Phase 0 Gate**: Mock Provider 비어 있지 않은 다중 턴 E2E(1턴 저장→2턴 히스토리→후처리), WS 취소 무변이, `LoreEntry` 비활성/불일치 방어, Worldbook 4청크(25+개) 승인, 편집/삭제 버튼/세션 전환/UserPersona reset 검증 + `pytest`/`ruff`/`mypy` PASS.
- **Phase 1 Gate**: 한국어 RP 35턴+ `SceneState` 추가→갱신→해소→FIFO 퇴거 테스트, 한국어 선언문 오탐 0건, `dynamic_state` 필수 예산 보존, 한국어 8K 예산 내 초과 복구, `analyzing`→`done` WS 상태 전환 테스트 + `pytest`/`ruff`/`mypy` PASS.
- **Phase 2 Gate**: `alembic upgrade head` + 실DB `ON DELETE CASCADE` 및 `PRAGMA foreign_key_check`, WAL checkpoint 복원 테스트, 되감기/재생성/수동 상태 수정/프로필 전환 API·서비스 테스트 + `pytest`/`ruff`/`mypy` PASS.
- **Phase 3 Gate**: 멀티캐릭터 VibeSmith 심리 주입, `topic_comfort`/`active_defense_strategy` 변화, `memories` 연관 검색, 64메시지+ 롤링 요약 장기 RP 테스트 + `pytest`/`ruff`/`mypy` PASS.
- **Phase 4 Gate**:
  1. 채팅 중심 UI(3-존), 클릭 오픈 설정 패널(9개 관리 탭, 배경 세션/WS 무중단 유지), 미니멀리즘 B&W 라이트·다크 테마 및 Phase 0~2 기능(편집/삭제/되감기/재생성/상태 수동수정) 전수 동작 확인.
  2. `scripts/verify_spa_lifecycle.mjs`, `verify_spa_rapid_navigation.mjs`, `verify_spa_mutation_navigation.mjs` + 신규 채팅 중심 E2E 실브라우저 실행 PASS(콘솔 에러 0건).
  3. 전체 `.venv/bin/pytest -q`, `.venv/bin/ruff check .`, `.venv/bin/mypy src/chitchat`, `python scripts/build.py` PASS.

---

## 4. 문서 동기화 체크리스트
- `spec.md`: FD-01~FD-13 반영(`estimate_tokens` 한국어 가중치, `LoreEntry` 단일 제약, Worldbook 40개 승인, `analyzing` WS 이벤트, 되감기/수동 상태 편집 계약, 채팅 중심 셸 및 설정 패널 계약).
- `DESIGN_DECISIONS.md`: 신규 DD 항목으로 근거 검증 완화 경계, `memories` 연관 기억 저장소 승격, 턴 스냅샷 롤백 구조, 채팅 중심+설정 패널+B&W 테마 결정 기록.
- `designs.md`: 3-존 채팅 중심 워크스페이스 구조도, 클릭 오픈 설정 패널 와이어프레임, B&W 라이트/다크 토큰표, 반응형·접근성 규격 전면 갱신.
- `implementation_summary.md` & `CHANGELOG.md` & `docs/remediation/dynamic_world_remediation_evidence.md`: 변경 파일·테스트 증거·빌드 결과·잔여 리스크 기록.
