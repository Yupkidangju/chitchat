# CHANGELOG.md

이 프로젝트의 모든 주요 변경사항을 기록한다.

형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를 따르며,
버전 관리는 [Semantic Versioning](https://semver.org/lang/ko/)을 준수한다.

---

## [Unreleased]

## [v1.4.0] - 2026-12-13

### 추가됨

- **프로바이더 · 모델 조회 · API 라이프사이클 리메디에이션 (P0 ~ P2, `PROV-C01` ~ `PROV-M07`)**:
  - `Provider.enabled` 생성/수정/UI 토글 및 전 소비 경로(`test_connection`, `fetch_models`, `ChatService`, `PostTurnAnalyzer`, `VibeFillService`) 차단, 세분화 WS 오류 코드 11종(`PROVIDER_DISABLED`/`PROVIDER_AUTH_FAILED`/`PROVIDER_PAYMENT_REQUIRED`/`PROVIDER_MODEL_NOT_FOUND`/`PROVIDER_RATE_LIMITED`/`PROVIDER_BAD_REQUEST`/`PROVIDER_CONNECTION_FAILED`/`PROVIDER_TIMEOUT`/`PROVIDER_KEY_REQUIRED` 등)과 UI 알림 연동을 추가했다.
  - `ProviderResponse`(`cached_model_count`, `cache_fetched_at`) 및 `ModelCacheResponse`(`fetched_at`, `is_expired`, `supported_parameters`, `supports_json_mode`, `is_thinking`) 확장, 가역 Alembic 리비전 `0b4d8e2f6a11`(`ix_model_profiles_provider_profile`, `ix_chat_profiles_model_profile` FK 인덱스), LM Studio `/api/v0/models` 우선 조회·선택적 로컬 Bearer 토큰·`top_k`/`seed` 전달, 실제 `google.genai.types.Model` 기반 회귀 테스트(`tests/test_provider_lifecycle_p0.py`~`p2.py`)를 추가했다.
  - `providers.js` 3사 동적 폼(`gemini`/`openrouter`/`lm_studio`)·저장 직후 원클릭 테스트/가져오기 CTA·카드 캐시 메타, `models.js` 인라인 `[모델 새로고침]`·모델 검색 피커·Capability 배지·`supported_parameters` 기반 구조화 파라미터 폼(+양방향 `고급 JSON` 토글), 0-공급자 시 `providers` 자동 진입·빈 상태 바로가기·VibeFill `Promise.all` 병렬 로드 및 `ModelProfile` 빠른 선택을 추가했다.

### 수정됨

- **Gemini `모델 가져오기` 0건 탈락 · 네이티브 비동기 전환 · Windows `KeyStore` 락 · 3사 런타임 안정화 (P0 ~ P2, `PROV-C01` ~ `PROV-M07`)**:
  - `google-genai==1.75.0`의 `supported_actions` 우선 추출·비채팅 모델 필터·`gemini-3-*`/`latest` JSON 모드 판정·이중 `models/` 제거로 Gemini 모델 목록 0건 탈락을 해결하고, 네이티브 `client.aio.models.*` + `HttpOptions(timeout=ms)` + `aclose()`, `ThinkingConfig` 및 `thoughts_token_count` 수집, 미지원 penalty 제거, `APIError.code` 보존을 적용했다.
  - `fetch_models()` 중복 `validate_connection()` 제거·HTTP `400`/`401`/`402`/`403`/`404`/`429`/`502` 매핑·0건 `X-Chitchat-Warning-Code: NO_MODELS_FOUND` 경고·배치 `model_id` dedup, `api_key.strip()`/필수 검증, 손상 `KeyStore` 복구 폴백, DB-first `delete_provider()` + `default_provider_id` 정리, `provider_urls.py` 3사 정규화, Windows `msvcrt.locking` `"r+b"`/`"a+b"` + `seek(0)` 1-byte 고정 락 및 임시 파일 예외 정리를 수정했다.
  - OpenRouter `output_modalities` 필터 및 OpenRouter/LM Studio SSE 미드-스트림 오류 예외, LM Studio `trust_env=False` 로컬 프록시 우회, `VibeFillService` capability 클램핑·`json_mode=True`·실제 사유 요약, 기존 `ModelProfile` `PUT` 편집 시 24h TTL 차단 완화 및 `base_url` 변경 시 구 캐시 무효화, `chat_profiles.js` 비활성 페르소나 필터, 비활성 프로바이더 카드 중복 배지 정리, `chat.js` 폴백 버전(`v1.4.0`) 및 CI/Release 워크플로우 Alembic head(`0b4d8e2f6a11`) 검증 동기화를 완료했다. 실행 검증 증거는 `docs/remediation/provider_api_lifecycle_evidence.md`에 기록했다.

## [v1.3.2] - 2026-12-07

### 수정됨

- **한글 Windows `cp949` 기동 크래시(`UnicodeDecodeError`) 해결**:
  - `alembic.ini`의 UTF-8 한글 주석을 순수 ASCII로 교체해 `cp949`/`cp1252` 환경에서도 파싱 가능하게 수정했다.
  - `src/chitchat/db/migrations.py`가 `Config(str(_ALEMBIC_INI))` 대신 프로그래밍 방식 `Config()`를 사용해 런타임에서 OS 기본 로케일로 `alembic.ini`를 읽지 않도록 원천 차단했다.
  - `chitchat.spec` PyInstaller 옵션에 `[("X utf8", None, "OPTION")]`을 추가해 바이너리 자체에 Python UTF-8 Mode(`-X utf8`)를 내장했다.
  - `src/chitchat/main.py`에 Windows `cmd` VT100 ANSI 색상 활성화(`os.system("")`)·UTF-8 stdout/stderr 재설정·ASCII 안전 배너를 적용하고, `src/chitchat/secrets/key_store.py` 락 파일 오픈에 `encoding="utf-8"`을 명시했다.
  - `tests/test_migrations.py`에 `alembic.ini` `cp949` 파싱·INI 우회 마이그레이션 회귀 테스트를 추가하고, `.github/workflows/release.yml`에 패키징 바이너리 기동 스모크 검증을 추가했다.

## [v1.3.1] - 2026-12-07

### 수정됨

- **CI Ruff 린트 규칙 명시 및 Windows 빌드 UTF-8 환경 고정**: `pyproject.toml` `[tool.ruff.lint]`에 `select = ["E4", "E7", "E9", "F"]`를 명시해 최신 CI Ruff(`0.17.6+`)에서 기본 규칙 변경으로 인한 실패(292건)를 해소하고, `.github/workflows/release.yml` `build` 잡에 `PYTHONUTF8=1`·`PYTHONIOENCODING=utf-8`을 설정해 Windows 러너(`cp1252`)의 `scripts/build.py` 출력 인코딩 오류를 예방했다.

## [v1.3.0] - 2026-12-07

### 추가됨

- **CI/CD 및 크로스플랫폼 자동 릴리즈 파이프라인**: `.github/workflows/ci.yml`(ruff, mypy, pytest, Alembic 실DB FK/CASCADE, JS 구문/이모지 검사)과 `.github/workflows/release.yml`(`v*` 태그 시 Ubuntu/Windows/macOS PyInstaller ZIP 빌드, `SHA256SUMS.txt` 및 GitHub Release 자동 발행)을 추가했다.
- **동적 월드 플레이어 개입·복구 루프 (`FD-10`, Phase 2)**: 턴 후처리 직전 ZSTD 상태 스냅샷(`pre_scene_blob`, `pre_dynamic_blobs_json`) 저장과 7개 플레이어 제어 API(`POST /api/sessions/{id}/rewind`, `POST /api/sessions/{id}/messages/{msg_id}/regenerate`, `POST /api/sessions/{id}/messages/{msg_id}/retry-analysis`, `PUT /api/sessions/{id}/scene-state`, `PUT /api/sessions/{id}/dynamic-state/{character_id}`, `POST /api/sessions/{id}/state/reset`, `PATCH /api/sessions/{id}/profile`) 및 채팅 타임라인/우측 패널 UI 액션을 추가했다.
- **VibeSmith 심리 루프 및 SQLite 연관 기억 검색 (`FD-11`, Phase 3)**: `PostTurnAnalyzer`에 활성 전체 캐릭터 `id ↔ name` 매핑과 압축 심리 정책(`core_dynamic`, `social_model`, `emotional_dynamics`, `memory_policy`)을 주입하고 `topic_comfort`/`active_defense_strategy` 갱신을 연결했다. 쓰기 전용이었던 `memories` 테이블을 `mem.id` 보존 upsert 및 32개 초과 아카이브 기반 연관 기억 검색 저장소로 승격하고, 64메시지 초과 시 `SceneState.rolling_digest`, 관계 80+ 50% 체감 감쇠, 감정 기본선 회귀, 직전 `TurnResult` 연속성 블록 주입을 구현했다.
- **CRUD 및 관리 UI 보완 (`FD-03`, `FD-07`, `FD-09`, `MED-06`)**: `PUT /api/lorebooks/{id}`, `PUT /api/worldbooks/{id}`, `WorldEntry.category` 전 계층 CRUD/UI, `UserPersona.enabled` API/UI, `providers.js`/`models.js`/`chat_profiles.js` 편집 버튼, `chat_session.js` 세션 삭제 확인 모달, `personas.js` 수동 생성 모달, `prompt_order.js` 활성 토글·필수 블록 잠금·기본값 초기화를 추가했다.
- **Phase 4 채팅 중심 E2E 검증 (`FD-13`)**: `scripts/verify_phase4_chat_first_ui.mjs`를 추가하고 기존 SPA 검증 스크립트 3종을 `#settings-panel` 구조에 맞춰 갱신했다.

### 변경됨

- **채팅 중심(Chat-First) 3-존 워크스페이스 · 클릭 오픈 `#settings-panel` · Monochrome Editorial B&W 테마 (`FD-13`, DD-45, Phase 4)**: 상시 10-메뉴 좌측 `#sidebar`를 폐지하고 `100vh` 3-존 채팅 워크스페이스(`#session-rail` 240px / `#chat-stage` 1fr max 760px / `#dynamic-state-panel` 320px)로 재편했다. 기존 9개 관리 화면은 활성 세션·WebSocket·스크롤을 끊지 않고 열리고 닫히는 클릭 오픈 `#settings-panel`(`role="dialog" aria-modal="true"`, `Ctrl+,`/`Esc`, 스택형 `dialog.js` 포커스 트랩/복원, `<1024px` 풀스크린 시트)로 통합했다. 라이트(기본)/다크 무채색 B&W 토큰과 미정의 CSS 변수 6종·`--font-size-base`(`13px`/`15px`/`17px`)를 `variables.css`에 정의하고, `icons.js` 단색 1.5px SVG로 교체해 UI 크롬 이모지를 전면 제거했다.
- **`PostTurnAnalyzer` 근거 검증 재설계 및 `SceneState` FIFO 퇴거 (`FD-04`, DD-42, Phase 1)**: 추가 연산의 어근/키워드 앵커 검증, 해소/제거 연산의 verbatim 요구 제거, 한국어/영어 합성 `summary_set` 허용, 영어 11단어 `scene_flags` 화이트리스트 제거, `scene_patch` 실패 시 `analysis_status="partial"` 격리, `SceneState` 삽입 시간순 보존 및 32/64 상한 FIFO 퇴거를 적용했다.
- **2단계 컨텍스트 예산 및 한국어 친화 토큰 추정 (`FD-05`, DD-42, Phase 1)**: `estimate_tokens()`를 `0.25` ASCII / `1.5` 비-ASCII 가중 합산 + 메시지당 `4`토큰 프레이밍으로 전환하고 Provider 400 초과 시 히스토리/로어북 50% 축소 1회 자동 재시도를 추가했다. `dynamic_state`를 `ai_persona`에서 분리해 1단계 필수 선할당에 배치하고 `PromptOrder` 후행 슬롯과 역할 교대 정규화를 적용했다.
- **WebSocket 후처리 단계 분리 및 Keepalive (`FD-02`, Phase 1)**: 응답 DB 커밋 직후 `{"type": "analyzing", "message_id": ...}` 이벤트를 분리 송신해 후처리 중 Stop 시 완성 AI 응답을 보존하고, 30초 `ping`/`pong` keepalive와 120초 유휴 정상 종료를 도입했다.
- **문서 계약 및 증거 동기화 (v1.3.0 릴리즈 최종 점검 완료)**: `spec.md`(§2.2, §12.5, §19.4), `DESIGN_DECISIONS.md`(DD-41~DD-46), `designs.md`(§1, §21), `README.md`(5개 언어), `implementation_summary.md`(§13), `docs/remediation/dynamic_world_remediation_evidence.md`(§1~§8)에 Phase 0~4 및 Round 2 Polish Pass(`R2-H01`~`R2-H11`, `R2-M01`~`R2-M09`)와 v1.3.0 최종 검증 결과(`407 passed`, ruff 0, mypy 58/0, 22 JS/MJS OK, `EMOJI_HITS: 0`, Alembic `f94c1a7b3e20` `PRAGMA foreign_key_check == []`, 빌드·CI/CD 워크플로우 점검)를 기록했다.

- **Independent Turn 7 durable mutation remediation**: UserPersona create/update/delete와 Settings save/reset을 navigation 취소와 분리하고 stale UI/toast completion을 차단했다. delayed mutation 5/5 durable outcome, primary rapid 10/10, normal 1/2/10, fresh locked 368-test/package evidence를 기록했으며 Turn 8 독립 재감사 전까지 HOLD다.

- **Independent Turn 6 rapid-navigation remediation**: router generation, abortable REST helper와 10개 renderer의 primary await stale guard를 구현했다. 500ms response/10ms away-navigation 10/10 및 normal 1/2/10 packaged Chrome, fresh locked 365-test evidence를 기록했으며 Turn 7 독립 재감사 전까지 HOLD다.

- **Independent Turn 5 residual remediation**: operation-specific Scene causality, 2,000자/227-operation evidence capacity, unrelated span canon 불변, route-scoped AbortController와 10개 SPA page 1/2/10회 왕복 fixture를 구현했다. fresh locked 361-test/package/Chrome coder evidence를 기록했으며 Turn 6 독립 재감사 전까지 HOLD다.

- **Independent Turn 4 residual remediation**: Persona dynamic-map limit±1, typed Scene mutation provenance, stable reference 422/WebSocket error, controller-owned dialog close focus와 whole-frontend DOM property attribute boundary를 구현했다. fresh locked 323-test/package/Chrome coder evidence를 기록했으며 Turn 5 독립 재감사 전까지 HOLD다.

- **Independent Turn 3 residual remediation**: nested Persona validation, active bounded Vibe context, atomic model cache, cleanup deadline/monitored sender, symmetric grounding, shared failure attribution, compact recovery/dialog accessibility, property-only DOM controls와 fresh hash-locked gate를 구현했다. Turn 4 독립 재감사 대기 상태다.

- **Multi-audit Turn 2 remediation**: strict Vibe draft/승인, capability/reference validation, atomic category-aware batch, closed Provider/WebSocket completion, grounded state mutation, restartable migration, coordinator delete, all-character accessible Inspector와 hash-locked build를 구현했다. 독립 판정은 새 numbered audit turn 대기 상태다.

- **v1.2 감사 remediation 계약 동결**: AIPersona canonical ID, bounded Scene/Dynamic continuity, strict PromptOrder, total context budget, single-writer/CAS, durable failure, migration/delete 정책을 `spec.md` §19.2와 DD-32에 확정했다.
- **v1.2 완료 주장 재검증**: 기존 완료 주장을 감사 중 일시 철회한 뒤 FIN-F001~FIN-F022를 `docs/audit/audit_report_5.md`에서 모두 Verified로 재판정했다.
- **Turn 6 HOLD 재개방**: `docs/audit/audit_report_6.md`가 valid reorder, legacy blob identity, cancel durability, multi-connection causality, analyzer size, DOM attribute, history pagination 결함을 재현하여 Turn 5 PASS를 최신 판정에서 철회했다.
- **Turn 7 remediation 완료**: exact commitment, analyzer hard cap, causal session queue, aggregate WebSocket rate, one-time capability, legacy blob preflight, DOM-safe model option, Provider kind 불변, cursor history/DOM 500을 구현하고 272 tests/build/runtime/Chrome으로 재검증했다.
- **Turn 8 HOLD 재개방**: legacy 3 MiB first-row가 page 2 MiB cap을 우회하고 chat_messages hot path가 full scan/temp sort를 수행하는 문제를 최신 판정으로 채택했다.
- **Turn 9 remediation 완료**: message당 256 KiB DB preview/page 2 MiB diagnostic cursor와 chat_messages composite indexes를 추가하고 100,000-message EXPLAIN/latency, 274 tests, build/packaged migration으로 검증했다.
- **Turn 8 재감사 체크리스트 완전 보강**: legacy message를 2 MiB-1/정확히 2 MiB/2 MiB+1/100 MiB 및 page 첫/중간 위치에서 검증하고, 1천/1만/10만 메시지를 동일 규모의 다른 세션과 함께 실제 preview/recent/count query plan 및 100 ms gate로 검증했다. 전체 기준선은 280 tests다.
- **canonical RP identity 통합**: Persona/Vibe Fill/ChatProfile/DynamicState를 AIPersona ID로 통일하고 9섹션 원문 JSON을 canonical row에 보존한다.
- **bounded organic state**: active fact/hook, per-character DynamicState, strict PromptOrder, total context budget, 최근 64-message history와 bounded snapshot/blob을 다음 prompt에 연결한다.
- **턴 무결성 복구**: session single-writer, 명시적 message linkage, Scene/Dynamic CAS, TurnResult idempotency, durable failure, 전체 session graph delete를 적용한다.

### 수정됨

- **Round 2 Audit Polish Pass 무결성·호환성·접근성 마감 (`R2-H01`~`R2-H11`, `R2-M01`~`R2-M09`, `tests/test_round2_batch_a.py`·`test_round2_batch_b.py` 11건 추가)**:
  - `reset_session_state()` 단일 트랜잭션 `MemoryRow` 삭제 및 과거/비활성 캐릭터 정리(`R2-H01`), `rollback_messages_and_restore_snapshot()` 세션 어시스턴트 턴 수(`restored_turn_number`) 기준 메모리 정리 및 사후 캐릭터 프루닝(`R2-H02`), `retry_turn_analysis()` 최신 턴 한정 + `partial` 선복원(`R2-H03`), 스트리밍 중 FD-10 즉시 409·`assistant` 되감기 시 쌍 `user` 동시 삭제(`R2-M04`), 프로필 수정 기존 세션 동기화·SQL CAS·`PUT /scene-state` `rolling_digest` 노출·`delete_provider_atomic()`(`R2-M05`).
  - `validate_scene_mutation_evidence()` `claim_bridged` 타깃↔클레임 앵커·`character_enter`/`leave` 발화 이름 근거 강제(`R2-H04`), Post-History 중간 `role="system"` 제거 및 `current_input` 구조화 사용자 프리픽스 결합(`R2-H05`), OpenRouter/LM Studio `ProviderApiError` HTTP 400 오버플로 재시도 및 빈 히스토리 월드/로어 50% 축소(`R2-H06`), 균형 슬라이딩 `rolling_digest`·`defer()` 경량 `turn_results` 조회·`PostTurnAnalyzer` capability/항목 격리/감정 회귀·부재 부모 북 404(`R2-M01`~`M03`, `R2-M06`).
  - `analyzing`/committed 응답 보존·`재분석` 노출·`stopStreaming()` 서버 확인 대기(`R2-H07`), `resetSessionComposerCaches()`·마지막 버블 `재생성` 한정·WS 단절 시 입력 복원(`R2-H08`), `apiError()` 422 `details` 결합(`R2-H09`), `dialog.js` `document`-level `keydown`·`tabindex="-1"`·`Ctrl+,` z-index 역전 차단(`R2-H10`), Dark Mode `--block-1`..`--block-9` 및 WCAG AA 대비·`<600px`/`<1024px` 반응형·단일 `role="tablist"`·`verify_phase4_chat_first_ui.mjs` 보강(`R2-H11`, `R2-M07`, `R2-M08`).
- **AI 응답 원문 영구 덮어쓰기 수정 (`CRIT-01`/`FD-01`, Phase 0)**: `ChatService.save_assistant_message()`의 스냅샷 루프 변수 `content` 섀도잉을 `msg_content`로 격리하여 다중 턴 AI 응답 저장·히스토리·후처리 붕괴를 해결했다.
- **WebSocket 취소 좀비 DB 변이 수정 (`CRIT-03`/`FD-02`, Phase 0)**: `_stream_ai_response()` 취소/예외 시 `producer_task.cancel()` 및 `asyncio.gather(..., return_exceptions=True)` 대기를 강제했다.
- **`LoreEntry` 스키마 불일치 및 `Worldbook` 4청크 422 수정 (`CRIT-04`/`CRIT-05`/`FD-03`, Phase 0)**: `LoreEntry` 쓰기/읽기 상수(`1..6000`자 / 16 KiB / 순서 보존 casefold 중복 제거)를 단일화하고 `PromptService`가 비활성·손상 행을 경고 스킵하도록 수정했다. `WorldBatchSaveRequest`·`parse_world_response()` 상한을 40개로 상향하고 청크 간 중복 제목 제거 및 승인 모달 체크박스·펼침 미리보기를 추가했다.
- **한국어 부정/조건 오탐·프롬프트 모순·세션 전환 레이스·UserPersona 덮어쓰기 수정 (`CRIT-02`/`CRIT-06`/`CRIT-08`/`HIGH-02`~`12`)**: `_NON_COMMITMENT_PATTERN` 한국어 오탐(`"안으로 들어간다"`, `"안녕하세요"`, `"정면"`, `"피아니스트"`), `AIPersona` 정적/라이브 모순 및 4섹션 중복, `present_character_ids` 원시 ULID 노출, 로어북 `break` 버그 및 `SceneState` 미스캔, `user_personas.js` `#up-id` 미초기화, `chat_session.js`/`chat_composer.js` `sessionGeneration`·`AbortSignal`·`ws-capability` 이후 소켓 누수, 스트리밍 중 Enter 유실, 매 턴 Inspector 강제 전환, 글로벌 422/404/409 오류 계약을 수정했다.
- **Alembic 실DB `ON DELETE CASCADE` 및 WAL 복원 무결성 수정 (`HIGH-09`/`HIGH-11`/`FD-08`/`FD-09`, Phase 2)**: Alembic 리비전 `f94c1a7b3e20`으로 실제 SQLite DDL `ON DELETE CASCADE` 및 FK 인덱스 3종을 반영하고 번들 `chitchat.sqlite3`를 동기화했으며, `migrations.py`의 `PRAGMA wal_checkpoint(TRUNCATE)` 백업·`-wal`/`-shm` 복원 정리, 기동 시 `streaming` 고착 세션 복구, `created_at` 보존, `state_codec` 4 MiB 경계(`>`)를 수정했다.
- **Provider 어댑터 및 능력 매핑 안정화 (`FD-12`, Phase 3)**: `capability_mapper.py` null 안전화 및 현대 Gemini `supports_json_mode` 추출, `gemini_provider.py` `chunk.text` 가드, OpenRouter/LM Studio trailing usage-only 청크 및 `stream=False` 지원, 런타임 `supported_parameters`/`max_output_tokens`/`streaming_enabled` 적용, `chat_history` 비활성 시 `truncated_count == 0`을 수정했다.
- 실제 Chrome 화면에서 확인한 채팅 입력 폭과 하단 높이를 복구했다. 좁은 화면의 공급자 버튼 이탈, 프롬프트 정렬 압축, 정보 패널 접기/복원 및 overlay 닫기도 수정했다. 전체 10개 화면과 320~1920px 채팅 배치를 점검했으며 실행 범위와 증거는 `docs/audit/ui_layout_2026-10-02.md`에 기록했다.

### 보안

- WebSocket Origin/frame/rate 경계, Provider URL egress 정책, bounded blob decode, safe DOM, secret/DB 보상 workflow를 v1.2 완료 조건에 추가했다.
- WebSocket session capability와 CSP/security headers를 적용하고 320/768/1440px responsive layout을 검증했다.

## [v1.2.0] - 2026-07-12

### 추가됨 (v1.2.0 턴 결과 및 장면 상태 영속화 구현 완료)

- **장면 상태 및 턴 결과 SQLite 스키마 추가**: `scene_states`와 `turn_results` 테이블을 SQLite DB에 정의하고 기존 세션들에 대해 1단계 장면 상태 데이터(ZSTD 압축 blob)를 backfill하는 alembic 마이그레이션 적용
- **Pydantic 도메인 모델 및 패치 상태 전이 엔진**: `SceneState`, `SceneStatePatch`, `TurnResult` 도메인 Pydantic 모델을 정의하고, 공백/ status별 필수 필드/flags 교집합 검증 및 7단계 패치 상태 전이(`apply_patch`) 구현
- **원자적 DB 트랜잭션 단위 구현**: `RepositoryRegistry.apply_post_turn_result` 메서드를 통해 TurnResult 저장, SceneState 갱신, DynamicState 및 Memory 동기화를 단일 트랜잭션 내에서 원자적으로 처리(실패 시 자동 rollback)
- **통합 후처리 분석 서비스**: `PostTurnAnalyzer` 서비스를 구현하여 LLM 1회 호출로 장면 패치와 캐릭터 상태 변화를 단일 Structured JSON 결과로 통합 도출하고, 오류 발생 시 "failed" 상태로 fallback 처리하도록 연동
- **REST API 엔드포인트 구현**: `GET /api/sessions/{session_id}/scene-state` 및 `GET /api/messages/{message_id}/turn-result` REST API 엔드포인트 구현
- **프롬프트 조립에 최신 장면 상태 연동**: `PromptService.build_prompt` 에 `session_id` 인자를 추가하여 최신 장면 상태 데이터를 가져와 system_base 프롬프트 하단에 주입하도록 개선
- **프론트엔드 Scene/Turn Inspector UI**: 채팅 우측 정보 패널에 '🎬 장면' 탭을 추가하여 실시간 장면 상태(장소, 시간, 등장 캐릭터, 이벤트, 플래그)를 렌더링하고, AI 메시지 하단에 '🔍 턴 결과' 버튼을 노출하여 턴 후처리 결과 팝업 Inspector를 시각화

## [v1.1.3] - 2026-07-12

### 수정됨 (9차 감사 Remediation — Vibe Fill 스키마 수정 + 문서 정합성)

- **API Key 저장소 keyring 의존 제거 및 동시성 락 강화**: OS keyring/SecretService 의존성을 제거하고 `{app_data_dir}/secrets/secret_store.json` + `local_secret.key` 기반 로컬 암호화 저장소로 전환. DB에는 기존처럼 `secret_ref`만 저장하며, 마스터 패스워드 없는 자동 복호화 UX와 그 보안 한계를 문서화. 또한 read-modify-write 동시성 보호를 위해 스레드 및 파일 락(Lock)을 적용하여 다중 접근 시 데이터 무결성을 보장
- **구버전 비밀키 진단 에러 안내**: OS keyring 의존 제거로 인해 기존 저장 데이터가 stale 상태가 되었을 때, 단순 API key 미인증 오류 대신 "보안 저장소 업그레이드로 인해 기존 API Key가 유실되었거나 마이그레이션이 필요합니다."라는 구체적인 안내를 반환하도록 서비스 레이어에 에러 핸들러 및 명확한 진단 가이드 추가
- **CORS 설정 단일화 및 격리 테스트**: CORS 허용 오리진을 `AppSettings` 단일 설정 상수로 추출하여 앱 구동과 Mock App CORS 회귀 테스트가 동일한 source of truth를 활용하도록 공유화
- **DB 마이그레이션 순서 동기화**: 실제 SQLite 잠금 방지 체계에 맞게 `BUILD_GUIDE.md` 및 `spec.md`에서 부팅 순서를 `run_migrations(db_path)` 호출 후 engine 생성으로 전면 동기화
- **Vibe Fill UI 스키마 일치**: `personas.js` Vibe Fill 모달에 Provider/Model 선택 UI 추가. 백엔드 `VibeFillRequest`가 요구하는 `provider_profile_id`, `model_id` 필수 필드를 전송하도록 수정 — 기존에는 422 에러 발생
- **btn.onclick 프로퍼티 할당 제거**: `chat_composer.js` L68의 `btn.onclick = ...` → `btn.addEventListener('click', ...)` 전환 (spec §5.1.2 이벤트 바인딩 강제 규칙 준수)
- **기본 테마 light 전환**: `user_preferences.py` 기본값을 `dark` → `light`로 변경. designs.md §디자인 금지 사항 "v0.1 BETA에서 다크 기본 테마 금지" 준수
- **문서 정합성 명확화**: spec.md에 SC-06 capability UI 및 스트리밍 비활성화의 v1.0 구현 범위 주석 추가. audit_roadmap.md P10 검증 정규식 범위를 `frontend/js/**/*.js`로 확장
- **SC-06 성공 기준 분리**: spec.md SC-06을 SC-06a(도메인 검증, v1 완료) + SC-06b(UI 동적 숨김, v2 연기)로 분리. audit_roadmap P6 체크포인트도 동일 반영. designs.md 구현 상태를 PySide6 → 웹 SPA 기준으로 갱신. `implementation_summary.md`에도 이 상태를 동일하게 반영
- **Vibe Fill 모델 필드명 수정**: `personas.js` ModelCacheResponse 필드 `m.id`/`m.name` → `m.model_id`/`m.display_name` (undefined 버그 수정)
- **스트리밍 설정 UI 설명 현실화**: "한 번에 표시됩니다" → "v2에서 지원 예정 (현재 설정 저장만 가능)"

### 수정됨 (v1.1.2: 6차 감사 및 보안 강화 Remediation — CORS 제한 및 멈춤 해소, Pydantic 검증, 프론트엔드 Inspector 버그 수정, 인라인 이벤트 제거, e2e_acceptance 정교화)

- **CORS 테스트 멈춤(Hang) 현상 극복 격리 Mock App 설계 (DBG-F004 / SEC-F001)**: FastAPI `TestClient(create_app())` 구동 시 lifespan 컨텍스트에서 발생하는 Secret 저장소 및 SQLite DB lock 멈춤(hang)을 원천 배제하기 위해, 실제 앱과 100% 동일한 `CORSMiddleware` 설정만을 장착한 Minimal Mock FastAPI 앱을 사용하여 회귀 테스트(`tests/test_cors.py`)를 격리 구현함. 이를 통해 0.1초대 초고속 검증 및 CI 환경에서의 멈춤 없는 100% 테스트 재현성을 보장함.
- **e2e_acceptance 내 모호한 UI 숨김 주석 및 클래스명 정교화 (IMP-F001)**: `tests/test_e2e_acceptance.py` 내의 `TestSC06_ParameterHiding` 클래스명과 한국어 주석에 남아있던 "UI 숨김" 등 v2 이연 명세와의 모순을 해결하기 위해, 도메인 capability 스펙 준수를 단언하는 `TestSC06_DomainCapability` 및 도메인 모델 매개변수 정합성 검증 주석으로 명확히 정교화함.
- **CORS allowlist 차단 및 허용 검증 자동 테스트 수립 (SEC-F001)**: FastAPI `TestClient` 기반 통합 회귀 테스트 파일(`tests/test_cors.py`)을 신규 도입하여 허용된 로컬 Origin의 CORS Preflight OPTIONS 및 일반 API 요청 허용과 비허용 외부 Origin(`http://evil.example.com`)의 요청 차단을 자동 단언 및 검증함.
- **ModelProfile settings_json Unknown Key 차단 강건화 (DBG-F001)**: `ModelGenerationSettings` 클래스에 Pydantic의 `model_config = ConfigDict(extra="forbid")` 설정을 적용하여 8대 표준 파라미터 외의 알 수 없는 임의의 키 유입 시 API 레이어에서 422 Unprocessable Entity로 강력히 거부하고 차단함.
- **spec.md 및 designs.md UI 숨김 현재형 모순 해결 (IMP-F001)**: SC-06b 미지원 파라미터 숨김 기능의 v2 이연 결정에 맞추어, `spec.md:904` 및 `designs.md:1245` UI 인수 검증 내의 현재형 요구사항 문구를 "v2 로드맵 이연"으로 완벽히 보강 및 동기화함.
- **CORS 자체 Origin Allowlist 제한 (SEC-F001)**: `app.py`에서 무인증 로컬 API의 외부 CSRF 공격 차단을 위해 CORS allow_origins를 자체 로컬 Origin인 `["http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1", "http://localhost"]`로 강력히 격리 및 제한
- **Model Profile JSON Validation 추가 (DBG-F001)**: `profiles.py`에서 모델 프로필 생성/수정 시 `settings_json` 필드에 대해 Pydantic `@field_validator`를 도입하여 JSON 유효성 검사 및 `ModelGenerationSettings` 스키마 검증을 강제하고 실패 시 422 Unprocessable Entity 반환
- **Prompt Inspector currentSessionId 참조 오류 해결**: `chat_composer.js` 내 `showPromptSnapshot` 함수 호출 시 활성 세션 ID가 없을 경우 발생하는 ReferenceError를 `getState('currentSessionId')` 예외 검사 및 `showToast` 토스트 안내 후 조기 반환(`return`) 구조로 해결
- **성공 기준 단일화 (XPF-F001)**: SC-06b(미지원 파라미터 UI 동적 숨김) 기능에 대해 백엔드 스키마 유효성 검사 및 v2 로드맵 이연 결정을 공식 채택하여 `spec.md`, `README.md` 등 모든 전역 문서 간 표기 정합성 단일화
- **onclick 인라인 핸들러 완전 제거**: `lorebooks.js`(L156), `worldbooks.js`(L156)에 잔존하던 `onclick='showLoreEntryEditModal(${JSON.stringify(e)...})'` 안티 패턴을 `data-action` + 이벤트 위임으로 전환. ES6 모듈 스코프 격리 100% 달성
- **빈 window 브릿지 주석 정리**: 6개 페이지 모듈(chat_profiles, lorebooks, worldbooks, personas, providers, models) 하단의 `// [v1.1.2] window 브릿지` 비활성 주석 잔해 삭제
- **개별 엔트리 조회 API 추가**: `GET /lorebooks/entries/{entry_id}`, `GET /worldbooks/entries/{entry_id}` 엔드포인트 신설 — 이벤트 위임에서 entry ID만으로 편집 모달 데이터를 가져오기 위해 필요


### 수정됨 (v1.1.1: 구현 감사 Remediation)

- **동적 상태 갱신 수정**: `chat_service.py`에서 `cp.ai_persona_id`(존재하지 않는 속성) → `cp.ai_persona_ids_json`(JSON 배열) 기반으로 수정. 첫 번째 페르소나를 주요 캐릭터로 사용
- **SC-09 스트리밍 Stop 취소**: WebSocket 핸들러를 receive-while-streaming 동시 실행 구조로 재설계. 스트리밍 중에도 cancel 메시지를 수신하여 `asyncio.Task.cancel()`로 즉시 중단
- **PyInstaller 번들 마이그레이션 수정**: `migrations.py`가 frozen 환경에서 `sys._MEIPASS` 기준으로 `alembic.ini`와 `alembic/`을 탐색하도록 수정
- **런타임 경로 정합성**: `app.py`의 하드코딩 `~/.chitchat/` → `AppSettings` 기반 OS별 경로(`config/paths.py`)로 전환. 기존 경로 DB 자동 마이그레이션 구현
- **ruff E402 해소**: `alembic/env.py`의 `import os` 위치 상단 이동, ruff exclude에 `output/`, `build/` 추가
- **mypy 0 errors**: `DynamicCharacterState` import 정리, dict generic type-arg 추가, `_dse` 유니온 좁히기
- **wheel 제약 문서화**: BUILD_GUIDE에 wheel 배포 제약 사항(frontend/alembic 미포함) 명시
- **모달 DOM 메모리 누수 수정**: `chat_session.js` 취소/완료 시 `display='none'` → `.remove()`로 DOM 완전 제거
- **VibeFill 연쇄 방어 로직**: `build_world_prompt()`에서 prev_titles를 최대 30개 클램핑 + 특수문자 제거
- **Secret 저장소 오류 UI 안내**: `providers.py`에서 `KeyStoreError`를 422 + 저장소 점검 안내 메시지로 변환
- **DI 완전 적용**: `api/dependencies.py` 신설 + 모든 라우터(chat/providers/profiles/personas/settings) 및 **WebSocket 엔드포인트**에서 `request.app.state`/`websocket.app.state` 직접 접근 전면 제거, `Depends()` 기반 서비스 주입으로 전환
- **에러 표시 UX 전면 일원화**: 전체 프론트엔드 14개소의 `innerHTML` 인라인 에러(`var(--danger)` 스타일) → `showToast()` + 빈 상태 메시지로 통일 (chat_session, lorebooks, worldbooks, personas, providers, models, chat_profiles, settings, chat_composer, prompt_order)
- **WebSocket 좀비 Task 방어**: `chat_websocket` 핸들러에 `finally` 블록 추가 — 클라이언트 강제 종료 시에도 streaming_task를 확실히 취소
- **spec.md 아키텍처 규칙 추가**: §5.1.1 FastAPI DI 강제 규칙(WebSocket 포함), §5.1.2 프론트엔드 ES6 모듈화 규칙
- **Repository 메서드 추가**: `LoreEntryRepository.get_by_id()`, `WorldEntryRepository.get_by_id()` 신설 (수동 편집 엔드포인트 지원)
- **ES6 모듈 전면 전환**: `index.html`에서 13개 `<script>` 순차 로드 → `<script type="module" src="/js/app.js">` 단일 진입점으로 전환. 모든 JS 파일에 `import`/`export` 적용
- **StateStore 싱글톤 도입**: `store.js` 신설 — Pub-Sub 패턴 중앙 상태 관리자. `currentSessionId`, `isStreaming`, `currentPage` 전역 변수 제거 → `getState()`/`setState()` API로 전환
- **인라인 onclick 전면 제거 + 이벤트 위임**: 모든 7개 페이지 모듈(providers, models, personas, lorebooks, worldbooks, chat_profiles, prompt_order)에서 `onclick="..."` 인라인 핸들러 → `data-action` + `container.addEventListener` 이벤트 위임으로 완전 전환
- **window 브릿지 완전 삭제**: ES6 모듈 스코프 격리 100% 달성. `window.funcName = funcName` 패턴 완전 제거
- **순환 import 해소**: `chat_utils.js` 신설 — `renderMessageBubble`을 분리하여 `chat_session.js` ↔ `chat_composer.js` 순환 의존성 방지. 동적 `import()` 전략 적용
- **개발 환경 캐시 방지**: `NoCacheMiddleware` 추가 — JS/CSS/HTML 파일에 `Cache-Control: no-store` 헤더 자동 적용 (frozen 번들 환경 제외)

---

### 추가됨 (v1.1.0: 로어북/월드북 AI 생성 + 수동 편집)

- **로어북 AI Vibe Fill**: 캐릭터(페르소나) 복수 선택 + 바이브 입력으로 로어 엔트리 자동 생성
  - `POST /lorebooks/{id}/vibe-fill` 엔드포인트 신규
  - VibeFillService.generate_lore_entries() 연동, 생성 즉시 DB 자동 저장
  - 프론트엔드 AI 생성 모달: Provider/Model 드롭다운, 캐릭터 체크박스
- **월드북 AI Vibe Fill**: 캐릭터 + 로어북 복수 참조 + 카테고리 10개 선택으로 세계관 엔트리 자동 생성
  - `POST /worldbooks/{id}/vibe-fill` 엔드포인트 신규
  - 카테고리 2~3개씩 청크 분할 다중 LLM 호출 (토큰 제한 대응)
  - 프론트엔드 AI 생성 모달: 캐릭터/로어북/카테고리 체크박스, Provider/Model 드롭다운
- **LoreEntry 수동 편집**: `PUT /lore-entries/{id}` 엔드포인트 + 편집 모달 UI
- **WorldEntry 수동 편집**: `PUT /world-entries/{id}` 엔드포인트 + 편집 모달 UI
- **페르소나 수동 편집**: `PUT /personas/{id}` 엔드포인트 + 9섹션 접이식 편집 UI + JSON 원문 편집 토글

### 추가됨 (v1.0.0: VibeSmith 동적 페르소나 + Web 전환)

- **프롬프트 Inspector**: 채팅 우측 패널에 탭 방식 Inspector 추가
  - 토큰 예산 바 (세그먼트별 색상, 사용률 표시)
  - 블록 구성 목록 (kind + 토큰 추정)
  - 로어 매칭 결과 칩
  - 잘린 히스토리 메시지 ID 칩
  - 메타 정보 (프로필 ID, 모델 ID, 생성 시각)
  - 어시스턴트 메시지의 [🔍 프롬프트] 버튼 → Inspector 자동 전환
  - `GET /sessions/{id}/messages/{msg_id}/snapshot` 엔드포인트 신규
- **데이터 무결성 검증**: 프로필 삭제 시 연관 참조 검사 추가 (7개 엔티티)
  - 참조 중인 엔티티 삭제 시 409 Conflict 반환
  - Provider → ModelProfile, ModelProfile → ChatProfile, AIPersona → ChatProfile
  - Lorebook/Worldbook → ChatProfile, ChatProfile/UserPersona → ChatSession
- **설정 페이지 고도화 (DD-12)**: 4개 섹션으로 확장
  - 🌐 언어 설정: UI 로케일 + Vibe Fill 출력 언어
  - 🎨 표시 설정: 다크/라이트 테마 전환, 폰트 크기 (small/medium/large)
  - ⚙️ 일반 설정: 스트리밍 활성화, 기본 Provider 선택
  - 🗂️ 데이터 관리: 앱 경로 표시, 설정 초기화
  - `POST /settings/reset` 엔드포인트 신규
- **다크/라이트 테마 전환**: CSS 변수 이중 팔레트 (data-theme 속성)
  - 다크 테마 기본, 라이트 테마 `[data-theme="light"]`로 전환
  - 앱 시작 시 저장된 테마 자동 적용, 설정 저장 시 즉시 반영
- **토스트 알림 시스템**: 전체 프론트엔드 `alert()` → `showToast()` 전환
  - 4가지 타입: success, error, warning, info
  - 삭제 성공/실패, 참조 무결성 에러(409) 등 시각적 피드백
- **페르소나 삭제 UI**: 페르소나 카드에 삭제 버튼 추가
- **chat.js 모듈 분리 (DD-11 재평가)**: 579줄 → 3개 모듈로 분리
  - `chat.js` (101줄): 오케스트레이터
  - `chat_session.js` (188줄): 세션 CRUD + 모달
  - `chat_composer.js` (313줄): WebSocket + 스트리밍 + Inspector

- **아키텍처 전환**: PySide6 데스크톱 앱 → Python FastAPI 백엔드 + HTML/CSS/JS 웹 프론트엔드
- **VibeSmith 동적 페르소나 시스템**: 14필드 정적 구조 → 9섹션 동적 구조
  - Fixed Canon, Core Dynamic Model, Social & Relationship Model, Adaptive Behavior Rules
  - Habits & Behavioral Texture, Emotional Dynamics, Memory Update Policy
  - Response Generation Rule, Coherence Check Report
- **동적 상태 엔진**: 매 AI 응답 후 기억/관계/감정/사회적 위치를 자동 갱신
- **원본 캐릭터 MD 문서**: 생성 시 원본 Markdown 페르소나 카드 저장 (불변)
- **SQLite+ZSTD 동적 상태 저장**: 동적 요소를 압축하여 별도 테이블에 영속화
- **프롬프트 어셈블러 v2**: 동적 상태 블록을 프롬프트 조립 시 자동 주입
- **WebSocket 스트리밍 채팅**: FastAPI WebSocket을 통한 실시간 AI 응답 수신
- **프론트엔드 SPA 모듈**: Neo-Brutal 디자인 시스템 기반 5개 페이지 완성
  - `providers.js`: Provider CRUD + 연결 테스트 + 모델 가져오기
  - `personas.js`: VibeSmith 페르소나 관리 + Vibe Fill 생성 폼
  - `chat.js`: 2패널 세션 목록 + WebSocket 실시간 채팅
  - `settings.js`: UI 언어 / Vibe Fill 출력 언어 설정
  - `api.js`: REST API 공통 클라이언트 유틸리티
- **서비스 레이어 연결**: ChatService, PromptService를 app.state에 등록
- **PersonaCardRepository**: VibeSmith 페르소나 카드 CRUD 리포지토리 추가
- **채팅 세션 CRUD API**: /api/sessions 엔드포인트 실제 DB 연동
- **Vibe Fill AI 생성 연결**: /api/personas/vibe-fill이 실제 VibeFillService를 호출하여 AI 페르소나 생성 + DB 자동 저장
- **VibeFillService + DynamicStateEngine**: app.state에 등록하여 라우트에서 접근 가능
- **레거시 테스트 전면 재작성**: VibeFillResult(fields) → VibeFillResult(persona_data) 9섹션 구조 반영
- **DynamicStateRepository**: ZSTD 압축 blob 기반 동적 상태 CRUD 리포지토리 추가
- **ChatService ↔ DynamicStateEngine 통합**: 스트리밍 완료 후 자동 동적 상태 갱신 (기억/관계/감정) + ZSTD 영속화
- **동적 상태 REST API**: `/api/sessions/{id}/dynamic-state` — ZSTD blob 해동 후 JSON 응답
- **프론트엔드 동적 상태 패널**: 채팅 우측 3컬럼 레이아웃, 관계 바 차트 + 기억 로그, 스트리밍 완료 시 자동 갱신
- **implementation_summary.md 동기화**: v0.3.0 PySide6 → v1.0.0 FastAPI+SPA 아키텍처 반영
- **AI 판단 기반 동적 상태 분석**: `build_analysis_prompt` + `parse_analysis_response` + `apply_analysis` — 키워드 폴백 이중 안전장치
- **SC-12 AI 분석 테스트**: 프롬프트 생성, JSON 파싱(성공/실패), apply 적용, 변경량 클램핑 검증 (200 passed)
- **profiles REST API**: ModelProfile, ChatProfile, Lorebook, Worldbook CRUD 20개 엔드포인트 (`api/routes/profiles.py`)
- **프론트엔드 프로필 관리 5종**: models.js, chat_profiles.js, lorebooks.js, worldbooks.js, prompt_order.js
- **SPA 라우터 완성**: 모든 9개 사이드바 페이지 라우트 연결 (스텁 제거)
- **채팅 세션 생성 모달**: ChatProfile + UserPersona 선택 → 세션 생성 워크플로우 완성
- **UserPersona CRUD API**: GET/POST/DELETE `/api/user-personas` 엔드포인트 추가
- **자동 UserPersona 생성**: 사용자 페르소나 미등록 시 '기본 사용자' 자동 생성

### 수정됨 (v1.0.0)

- **SQLite 마이그레이션 데드락 해결**: `run_migrations`를 `sqlite3` stdlib 기반으로 전환하여 SQLAlchemy pool 잠금 데드락 방지 (DD-17)
- **Alembic fileConfig 블로킹 수정**: uvicorn 내에서 fileConfig가 로거를 파괴하는 문제를 환경변수 조건부 호출로 해결

### 제거됨 (v1.0.0)

- PySide6 UI 레이어 전체 (pages, widgets, theme, navigation, main_window)
- PyInstaller 빌드 시스템 (chitchat.spec, scripts/build.sh)

### 추가됨 (v0.3.0: i18n + 사용자 설정 시스템)

- **i18n 국제화 시스템**: JSON 기반 경량 번역 엔진
  - `i18n/translator.py`: 싱글톤 Translator 클래스, tr() 전역 단축 함수
  - `i18n/locales/`: 5개 로케일 지원 (ko, en, ja, zh_tw, zh_cn) — **357키 × 5개 언어**
  - **전체 UI 문자열 전수 전환**: 버튼, 라벨, 타이틀, 상태 메시지, placeholder 예시, tooltip, 다이얼로그 — 10개 페이지 + navigation + main_window 완전 적용
  - 키 미존재 시 키 문자열 자체를 반환하여 UI 크래시 방지 (폴백)

- **사용자 설정 영속화**: `config/user_preferences.py`
  - `app_data_dir/settings.json`에 평문 JSON 저장 (민감 정보 없음)
  - UI 언어(ui_locale), Vibe Fill 출력 언어(vibe_output_language) 설정 지원
  - 파일 미존재/파싱 실패 시 기본값 자동 폴백

- **설정 페이지**: `ui/pages/settings_page.py`
  - UI 언어 드롭다운 (5개 로케일)
  - Vibe Fill AI 출력 언어 선택 (한국어/영어)
  - 앱 버전, 데이터 경로 표시
  - 설정 변경 시 즉시 저장, UI 언어 변경 시 재시작 안내

- **Vibe Fill 다국어 출력**: 시스템 프롬프트 3개에 `{output_language}` 동적 주입
  - `get_vibe_system_prompt()`, `get_lore_system_prompt()`, `get_world_system_prompt()` 함수 추가
  - `VibeFillService`가 `UserPreferences.vibe_output_language`를 읽어 출력 언어 자동 적용

- **테스트 확장**: 223개 (i18n 13건 — 5개 로케일 키 패리티 검증 포함, UserPreferences 8건)

### 추가됨 (v0.2.0: Vibe Fill Phase 1 — AI 기반 캐릭터 자동 생성)

- **Vibe Fill 시스템**: 바이브 텍스트 입력 → AI가 14개 필드를 자동 생성
  - `domain/vibe_fill.py`: 시스템 프롬프트 템플릿, JSON Schema, LLM 응답 파싱
  - `services/vibe_fill_service.py`: Provider LLM 스트리밍 호출, 에러 핸들링
  - Provider/Model 선택 드롭다운으로 사용자가 원하는 LLM 지정 가능

- **AI Persona 14개 필드 확장**: 기존 6개 → 14개
  - 신규 필드: 나이(age), 성별(gender), 외모(appearance), 배경(backstory), 인간관계(relationships), 특기(skills), 취미(interests), 약점(weaknesses)
  - `db/models.py`: `AIPersonaRow`에 8개 컬럼 추가 (default="" 하위호환)
  - `domain/profiles.py`: `AIPersonaData`에 8개 필드 추가
  - `services/profile_service.py`: `save_ai_persona()`에 8개 매개변수 추가

- **AI Persona UI 전면 개편**: `ui/pages/persona_page.py`
  - Vibe Fill 입력 영역 (바이브 텍스트 + Provider/Model 드롭다운 + AI로 채우기 버튼)
  - 4개 섹션으로 구조화 (기본정보/외면/내면/서사/능력/행동규칙)
  - QScrollArea 적용으로 14개 필드 스크롤 지원
  - AsyncSignalBridge를 통한 비동기 LLM 호출

- **프롬프트 조립 확장**: `services/prompt_service.py`
  - AI Persona 텍스트를 14개 필드 구조화된 캐릭터 시트로 결합
  - 빈 필드 자동 스킵으로 기존 데이터 하위호환

- **테스트**: `tests/test_vibe_fill.py` (16개)
  - 프롬프트 조립, 다양한 JSON 형식 파싱, 에러 핸들링, 타입 변환 검증

### 추가됨 (v0.2.0: Vibe Fill Phase 2 — AI 로어북 엔트리 자동 생성)

- **Lorebook Vibe Fill 시스템**: 바이브 + 캐릭터 컨텍스트 → 로어 엔트리 복수 건 자동 생성
  - `domain/vibe_fill.py`: `LORE_FILL_SYSTEM_PROMPT`, `LoreFillResult`, `build_lore_prompt()`, `parse_lore_response()` 추가
  - `services/vibe_fill_service.py`: `generate_lore_entries()` 메서드 추가 — 캐릭터 시트 조립, 기존 엔트리 중복 방지, LLM 호출
  - AI Persona 선택적 주입으로 캐릭터 세계관 연계 생성

- **로어북 UI 전면 개편**: `ui/pages/lorebook_page.py`
  - Vibe Fill 패널: AI Persona 드롭다운 + 바이브 입력 + Provider/Model 선택
  - 생성 미리보기 체크리스트: 개별 체크 on/off로 선택 저장
  - Append 방식: 기존 엔트리 유지, 새 엔트리만 추가
  - QScrollArea 적용으로 확장 UI 지원

- **트리거 + 우선순위 자동 결정**: AI가 activation_keys와 priority를 자동 판단
  - 키워드: 최소 2개, 유의어/약칭 포함
  - 우선순위: 핵심 300~500, 일반 100~200, 부가 50~100

- **테스트**: `tests/test_vibe_fill.py` (22개 추가, 총 38개)
  - 로어 프롬프트 조립, JSON 배열 파싱, 엔트리 검증, 키 정규화, priority 클램핑

### 추가됨 (v0.2.0: Vibe Fill Phase 3 — AI 세계관 자동 생성)

- **Worldbook Vibe Fill 시스템**: 바이브 + 캐릭터 + 로어북 컨텍스트 → 세계관 엔트리 청크 분할 생성
  - `domain/vibe_fill.py`: 10개 세계관 카테고리 정의, 청크 분할 설정, `WORLD_FILL_SYSTEM_PROMPT`, `WorldFillResult`, `build_world_prompt()`, `parse_world_response()`
  - `services/vibe_fill_service.py`: `generate_world_entries()` — 청크별 LLM 연쇄 호출, `_build_lore_summaries()` 로어북 요약 조립
  - AI Persona + Lorebook 복수 선택으로 세계관 연계 생성

- **10개 세계관 카테고리**: 역사, 지리, 세력/국가, 종족, 마법/기술, 경제, 종교/신화, 던전/위험지대, 일상/문화, 규칙/법칙

- **청크 분할 생성 알고리즘**:
  - 카테고리를 2~3개씩 4그룹으로 분할하여 LLM 4번 호출
  - 이전 청크의 엔트리 제목을 다음 청크에 연쇄 컨텍스트로 주입 (일관성 유지 + 토큰 절약)
  - 부분 실패 시 이전 청크 결과 유지

- **월드북 UI 전면 개편**: `ui/pages/worldbook_page.py`
  - Vibe Fill 패널: AI Persona×2 + Lorebook×2 드롭다운 + 카테고리 체크박스 + Provider/Model
  - QProgressBar 진행률 표시: "2/4 — 종족, 마법, 경제 생성 중..."
  - 생성 미리보기 체크리스트 + Append 저장

- **테스트**: `tests/test_vibe_fill.py` (23개 추가, 총 61개)
  - 카테고리 정의, 청크 분할, 프롬프트 조립, JSON 배열 파싱, 연쇄 컨텍스트

### 수정됨 (v0.1.4: 구현 감사 수정)

- `ui/pages/chat_profile_page.py`: **버그 수정 (HIGH)** — PromptOrder 보존 버그
  - 기존: ChatProfile 편집 저장 시 항상 `_DEFAULT_PROMPT_ORDER`로 덮어씀
  - 수정: 기존 프로필 편집 시 DB에 저장된 `prompt_order_json`을 유지, 새 프로필 생성 시에만 기본값 사용
  - PromptOrderPage에서 변경한 순서가 ChatProfile 수정 저장 시 초기화되는 문제 해결

- `domain/prompt_blocks.py`: **개선** — AssembledPrompt에 spec §12.6 계약 필드 추가
  - `matched_lore_entry_ids`: 매칭된 로어 엔트리 ID 목록
  - `truncated_history_message_ids`: 예산 초과로 잘린 히스토리 메시지 ID 목록

- `services/prompt_service.py`: **개선** — 조립 결과에 `matched_lore_entry_ids` 수집

- `services/chat_service.py`: **개선** — PromptSnapshot에 실제 `truncated_history_message_ids` 반영
  - 기존: 항상 빈 배열 → 수정: assembled에서 수집한 실제 ID 사용

- `tests/test_e2e_acceptance.py`: **개선** — SC-10 `test_all_imports_resolve` 빈 테스트 보강
  - 21개 핵심 모듈의 실제 import 검증 로직 추가

### 수정됨 (v0.1.4: mypy 34건 전수 해결)

- **12개 파일, 34건 mypy 오류 전수 수정** → `mypy src/chitchat` 0 errors (53 source files)
- `app.py`: `QCoreApplication.setStyleSheet` 접근 오류 → `isinstance(qapp, QApplication)` assert 보장
- `provider_page.py`: `object.message` 접근 → `getattr` 패턴으로 안전 접근, 6건 unused `type: ignore` 제거
- `prompt_service.py`: `LoreEntryRow`/`WorldEntryRow` 타입 추론 혼선 → 변수명 분리 (`entry` → `lore_entry`)
- `persona_page.py`: `QTextEdit`/`QLineEdit` 타입 불일치 → 별도 `.clear()` 호출로 분리
- `chat_profile_page.py`: `callable` → `Callable[[str], None]`, QLayoutItem None 안전 처리
- `chat_page.py`: QLayoutItem None 안전 처리 2곳
- `prompt_order_page.py`: QLayoutItem None 안전 처리
- `model_profile_page.py`: `QAbstractSpinBox.value()` 접근 → `dict[str, QDoubleSpinBox | QSpinBox]` 명시
- `chat_service.py`: `dict`/`list` 제네릭 타입 인자 추가 5건, `ChatProfileRow`/`UserPersonaRow` 반환 타입 명시
- `openrouter_provider.py`, `lmstudio_provider.py`: `dict` → `dict[str, object]` 명시
- `token_budget_bar.py`: unused `type: ignore[override]` 제거

### 수정됨 (v0.1.4: truncated_history_message_ids 실제 산출)

- `domain/prompt_assembler.py`: 히스토리 잘라내기 시 인덱스 추적 → `included_indices` 기반 잘린 메시지 ID 산출
  - `history_message_ids` 선택 매개변수 추가: 전달 시 잘린 메시지 ID를 `AssembledPrompt.truncated_history_message_ids`에 기록
  - **버그 수정 (HIGH)**: `included_indices`를 상위 스코프에서 초기화하여 `history_budget <= 0`일 때 `UnboundLocalError` 방지
- `services/prompt_service.py`: `build_prompt()`에 `history_message_ids` 매개변수 추가 및 assembler에 전달
- `services/chat_service.py`: 스트리밍 시작 시 `history_ids`를 `build_prompt()`에 전달

### 변경됨 (v0.1.4: 문서-코드 정합성 동기화)

- `spec.md`: 런타임 흐름 `run Alembic migrations` → `Base.metadata.create_all(engine)` 갱신 (실제 구현 반영)
- `spec.md`: 아키텍처 §5 ViewModel 계층에 DD-11 (의도적 간소화) 명시
- `spec.md`: 의존성 규칙 §5.1에 MVP v0.1 허용 규칙 (`ui → services` 직접 호출) 추가
- `spec.md`: 디렉토리 구조 §6을 현재 실제 파일에 맞게 전면 갱신
  - `model_service.py` 제거 (profile_service.py에 통합)
  - ViewModel 파일 제거 (DD-11에 따라 v0.2 도입 예정)
  - `async_bridge.py`, `entity_picker_dialog.py` 추가
  - 테스트 파일 12개로 현행화
- `implementation_summary.md`: §3.3~3.4 경계 계약을 DD-11에 맞게 전면 갱신 (ViewModel → Service 직접 호출)
- `audit_roadmap.md`: P5 `chat_vm.py` → `async_bridge.py`로 교체, P5-06 asyncio 통합 항목 제거
- `audit_roadmap.md`: P3 구현 항목에서 `provider_vm.py`, `profile_vm.py`, `prompt_order_list.py` 제거 → 현행 구조 반영
- `audit_roadmap.md`: 테스트 수치 129개 → 134개 갱신
- `BUILD_GUIDE.md`: 체크리스트에 `mypy src/chitchat` 통과 항목 추가, 테스트 수치 134개로 갱신
- `BUILD_GUIDE.md`: SC 수용 테스트 문구를 자동화 가능 항목(SC-01~02, SC-06~08, SC-10) + 수동 확인 항목(SC-03~05, SC-09)으로 구분
- `BUILD_GUIDE.md`: 디렉토리 생성 스크립트에서 viewmodels 폴더를 DD-11 주석으로 변경
- `README.md`: License/Contributing TBD → 실제 내용 교체

### 추가됨 (v0.1.3: 잔여 감사 수정)

- `ui/pages/prompt_order_page.py`: **신규** — 프롬프트 블록 순서 재정렬 페이지 (SC-08)
  - 7종 블록의 순서 변경, 활성화/비활성화, 미리보기, 기본값 복원
  - DD-05 결정에 따른 잠금 규칙 적용 (system_base/current_input 고정)
  - ChatProfile별 독립적 PromptOrder 저장
- `ui/pages/model_profile_page.py`: **개선** — 모델 파라미터 동적 가시성 (SC-06, DD-13)
  - supported_parameters 기반 미지원 파라미터 자동 숨김
  - capability 정보 불완전 시 경고 표시 + 전체 파라미터 노출
  - spec §11.2 Save Validation 5개 조건 적용 (Provider 비활성화, capability 미로드, max_output 초과, 범위 검증, 숨겨진 파라미터 경고)
- `ui/pages/provider_page.py`: **개선** — Provider Setup State 시각화 (spec §13.1)
  - 5단계 셋업 진행 상태를 시각적 체크리스트로 표시
  - Provider 선택/테스트/모델 패치 시 자동 갱신
- `services/chat_service.py`: **개선** — PromptSnapshot spec §12.6 규격 준수
  - chat_profile_id, user_persona_id, model_profile_id, prompt_order, blocks, matched_lore_entry_ids, truncated_history_message_ids, total_token_estimate, created_at_iso 필드 포함
- `ui/navigation.py`: 사이드바에 '📝 프롬프트 순서' 항목 추가
- `services/profile_service.py`: `update_chat_profile_prompt_order()` 메서드 추가

### 변경됨 (v0.1.3: 문서 동기화)

- `DESIGN_DECISIONS.md`: DD-11 (ViewModel 간소화), DD-12 (설정 페이지 범위), DD-13 (파라미터 가시성 전략) 추가
- `DESIGN_DECISIONS.md`: DD-05 PromptBlockKind 이름 코드 기준 통일
- `implementation_summary.md`: v0.1.2/v0.1.3 Phase 상태 갱신, §8.1 잔여 작업 목록 추가
- `designs.md`: PromptOrderPage 구현 상태 기재, §9.10 블록 이름 통일

### 추가됨 (v0.1.2: 전수조사 감사 수정)

- `ui/pages/chat_page.py`: 스트리밍 실시간 표시 — AI 응답이 매 청크마다 버블에 표시됨
  - 기존: 스트리밍 완료 후에만 버블 생성 → 개선: 실시간 `update_content()` 호출
- `ui/pages/chat_page.py`: ChatProfile / UserPersona 선택 드롭다운 추가
  - 사용자가 직접 프로필·페르소나를 선택 후 세션 생성 (기존: 자동 첫 번째 선택)
- `ui/pages/chat_page.py`: 세션 삭제 버튼 추가
- `ui/widgets/chat_message_view.py`: `update_content()` 메서드 추가 (스트리밍 실시간 갱신)
- `db/repositories.py`: `ChatSessionRepository.delete_by_id()` 추가
- `db/repositories.py`: `ChatMessageRepository.delete_by_session()` 추가
- `services/chat_service.py`: `delete_session()` 메서드 추가

### 변경됨 (v0.1.2: 문서 정합성)

- `spec.md`: PromptBlockKind 이름 통일 (`lorebook_matches` → `lorebook`, `current_user_message` → `current_input`)
  - 코드 구현과 spec 문서 간 명칭 불일치 해소 (§12.2, §14.8)
- `app.py`, `main_window.py`: 버전 문자열을 `v0.1.2`로 통일

### 추가됨 (v0.1.1: UI 개선)

- `ui/widgets/entity_picker_dialog.py`: 참조 엔티티 선택을 위한 공용 모달 다이얼로그 신규 생성
  - 검색 필터, 최대 선택 개수 제한, 빈 상태 안내 문구 지원
  - AI 페르소나 / 로어북 / 월드북 3곳에서 재사용

### 변경됨 (v0.1.1: UI 개선)

- `ui/pages/persona_page.py`: 모든 입력 필드에 구체적인 Placeholder 예제 추가
  - '경계', '목표', '제한' 등 모호했던 필드 라벨에 보조 설명 추가 (예: "경계 (원치 않는 내용)")
- `ui/pages/chat_profile_page.py`: 참조 엔티티 선택 UI를 태그 + [추가...] 다이얼로그 패턴으로 전면 개선
  - 기존 QListWidget(MultiSelection) 방식에서 EntityPickerDialog 기반으로 변경
  - 선택된 항목이 태그 형태로 표시되며 [×] 버튼으로 개별 해제 가능
  - 빈 상태일 때 안내 문구가 표시되어 사용자 행동을 유도
  - 시스템 프롬프트 필드에도 Placeholder 예제 추가
- `designs.md`: v0.1.1 구현 상태와 동기화 — Persona 필드 placeholder 및 ChatProfilePage 와이어프레임 갱신

### 수정됨 (버그 픽스)

- `scripts/build.py`: 사용하지 않는 `shutil` 모듈 import 제거 및 f-string 구문 오류 수정 (ruff lint 실패 버그 해결)

### 추가됨 (P0: 스캐폴딩)

- `pyproject.toml`: 빌드 설정 및 의존성 정의
- `src/chitchat/`: 11개 `__init__.py`로 패키지 구조 생성
- `alembic.ini` + `alembic/env.py` + `alembic/script.py.mako`: Alembic 마이그레이션 설정
- `.gitignore`: Python 프로젝트 표준 제외 패턴
- `README.md`: 5개 언어(한/영/일/중번체/중간체) 초안 작성

### 추가됨 (P1: 인프라 레이어)

- `src/chitchat/domain/ids.py`: ULID 기반 정렬 가능 ID 생성 (`new_id()`)
- `src/chitchat/domain/provider_contracts.py`: Provider 경계 계약 타입 전체
- `src/chitchat/domain/profiles.py`: Pydantic 프로필 도메인 모델 전체
- `src/chitchat/domain/chat_session.py`: 채팅 세션/메시지 도메인 타입 + 상태 전이 검증
- `src/chitchat/config/paths.py`: OS별 앱 데이터 경로 결정 + `ensure_app_dirs()`
- `src/chitchat/config/settings.py`: `AppSettings(BaseSettings)` pydantic-settings 기반 설정
- `src/chitchat/logging_config.py`: 콘솔 + 파일 동시 로깅 (UTF-8 강제)
- `src/chitchat/db/engine.py`: SQLAlchemy 엔진 팩토리 (WAL 모드, FK 강제)
- `src/chitchat/db/models.py`: ORM 모델 12개 테이블 정의
- `src/chitchat/db/repositories.py`: Repository 패턴 12종 + RepositoryRegistry
- `src/chitchat/db/migrations.py`: 프로그래밍 방식 Alembic 마이그레이션 실행
- `src/chitchat/secrets/key_store.py`: 로컬 암호화 Secret 저장소 (set/get/delete)
- `alembic/versions/792a*_initial_schema.py`: 첫 마이그레이션 (12 테이블)
- P1 테스트 58개: 프로필 검증, Secret 저장 정책, Repository CRUD

### 추가됨 (P2: Provider 레이어)

- `src/chitchat/providers/base.py`: Protocol re-export, 3종 에러 타입 (Connection, Api, Stream)
- `src/chitchat/providers/capability_mapper.py`: 3종 Provider raw → ModelCapability 통합 매퍼
- `src/chitchat/providers/gemini_provider.py`: Gemini Provider adapter (google-genai SDK)
- `src/chitchat/providers/openrouter_provider.py`: OpenRouter Provider adapter (httpx, SSE)
- `src/chitchat/providers/lmstudio_provider.py`: LM Studio Provider adapter (로컬 서버, API Key 불필요)
- `src/chitchat/providers/registry.py`: ProviderRegistry (provider_kind → adapter 싱글턴)
- `src/chitchat/services/provider_service.py`: Provider CRUD, 연결 테스트, 모델 패치/캐시 갱신
- P2 테스트 18개: capability mapper, 연결 mock, 모델 목록 mock

### 추가됨 (P3: Profile CRUD + UI)

- `src/chitchat/ui/theme.py`: 네오-브루탈리즘 디자인 토큰 + 글로벌 QSS
- `src/chitchat/ui/navigation.py`: 사이드바 네비게이션 (9개 항목)
- `src/chitchat/ui/main_window.py`: QMainWindow + QStackedWidget 페이지 라우팅
- `src/chitchat/ui/pages/provider_page.py`: Provider CRUD + 연결 테스트 + 모델 패치 UI
- `src/chitchat/ui/pages/persona_page.py`: UserPersona + AIPersona 관리 페이지
- `src/chitchat/ui/pages/lorebook_page.py`: 로어북 + 엔트리 3-column 관리
- `src/chitchat/ui/pages/worldbook_page.py`: 월드북 + 엔트리 3-column 관리
- `src/chitchat/services/profile_service.py`: 7종 엔티티 CRUD 서비스
- `src/chitchat/app.py`: 앱 팩토리 (의존성 조립)
- `src/chitchat/main.py`: 앱 엔트리포인트
- P3 테스트 12개: ProfileService CRUD 통합 테스트

### 추가됨 (P4: Prompt Assembly + Lore Matching)

- `src/chitchat/domain/prompt_blocks.py`: PromptBlock, AssembledPrompt, estimate_tokens()
- `src/chitchat/domain/lorebook_matcher.py`: casefold 키워드 매칭, priority 정렬, 토큰 제한
- `src/chitchat/domain/prompt_assembler.py`: PromptOrder 기반 블록 조합, 히스토리 잘라내기
- `src/chitchat/services/prompt_service.py`: ChatProfile 기반 프롬프트 조립 오케스트레이션
- P4 테스트 20개: 로어북 매칭 10개 + 프롬프트 조립 10개

### 추가됨 (P5: Chat Streaming + Inspector)

- `src/chitchat/services/chat_service.py`: 스트리밍 실행/취소, 세션 상태 전이, 메시지 저장
- `src/chitchat/ui/pages/chat_page.py`: 세션 목록 + 타임라인 + 컴포저 + Inspector 탭
- `src/chitchat/ui/widgets/token_budget_bar.py`: 토큰 예산 시각화 바
- `src/chitchat/ui/widgets/chat_message_view.py`: 채팅 메시지 버블 위젯
- P5 테스트 12개: 세션 상태 전이 + ChatService CRUD

### 추가됨 (P6: 패키징 + 수용 테스트)

- `chitchat.spec`: PyInstaller 빌드 스펙 (one-folder, hidden imports)
- `scripts/build.sh`: 빌드 스크립트 (검증 → 빌드 → 산출물 확인)
- `tests/test_e2e_acceptance.py`: SC-01~SC-10 자동 수용 테스트 (9개)
- `BUILD_GUIDE.md`: v0.1.0b0으로 최신화, 체크리스트 갱신

### 수정됨 (정합성 감사 Remediation)

- `provider_contracts.py`: ChatProvider Protocol에 `api_key` 파라미터 추가 (Protocol ↔ 구현 시그니처 일치)
- `chat_service.py`: ChatCompletionRequest 생성 시 `provider_profile_id` 추가, `run_stream()` 래퍼 추가, `get_available_*` 도우미 메서드 추가
- `prompt_assembler.py`: 히스토리 role 매칭을 인덱스 기반으로 변경 (BUG-05 수정)
- `prompt_service.py`: worldbook 정렬 `_priority` 참조 제거 (BUG-06 수정)
- `chat_page.py`: `_on_send()`에서 `run_stream()` 호출하여 채팅 루프 완성, `_repos` 직접 접근 제거
- `LESSONS_LEARNED.md` 신규 생성 (D3D 필수 문서 G-05)

### 추가됨 (MVP Hardening)

- `ui/async_bridge.py`: Qt Signal 기반 asyncio ↔ UI 브리지 (스트리밍/비동기 작업 thread-safe)
- `ui/pages/model_profile_page.py`: 모델 프로필 CRUD UI (Provider → 모델 선택 → 파라미터 설정)
- `ui/pages/chat_profile_page.py`: 채팅 프로필 CRUD UI (ModelProfile + AI Persona + Lorebook/Worldbook + system_base)

### 변경됨 (MVP Hardening)

- `chat_page.py`: Signal 브리지로 전면 교체 (worker 스레드에서 UI 직접 접근 제거)
- `provider_page.py`: asyncio.get_event_loop() → AsyncSignalBridge worker 스레드로 교체
- `chat_service.py`: run_stream()/stop_stream() 삭제 (AsyncSignalBridge가 대체)
- `.gitignore`: chitchat.spec repo 포함으로 변경
- `BUILD_GUIDE.md`: v0.1.0b0은 create_all 사용, Alembic은 v0.2 이후로 명확화
- `app.py`: model_profiles/chat_profiles placeholder → 실제 페이지로 교체
- `async_bridge.py`: `task_finished` Signal + busy guard 추가 (공용 패턴 보강)
- `README.md`: v0.1.0b0 베타 DB 경고문 5개 언어 추가
- `tests/test_first_run_smoke.py`: 첨 완주 루트 9단계 E2E smoke 테스트 (5개)

### 변경됨

- `spec.md`: Python 런타임 핀 `3.13.13` → `3.12+` (권장 3.13, 최소 3.12) 완화
- `pyproject.toml`: build-backend를 `setuptools.build_meta`로 변경, Python 3.12+ 대응
- `BUILD_GUIDE.md`: Python 버전 요구사항 `3.12+`로 동기화

- `spec.md` v0.1 BETA: 마스터 스펙 문서 초안 작성
  - 프로젝트 정체성, 목표, 성공 기준 10개, 비목표 9개 정의
  - 동결 결정 14건 기록
  - 6계층 아키텍처 정의 (UI, ViewModel, Service, Domain, Provider, Persistence)
  - Typed Contract 전체 정의 (Provider, Profile, Prompt, Chat)
  - DB 스키마 12개 테이블 정의
  - Provider별 Capability Mapping 규칙 정의 (Gemini, OpenRouter, LM Studio)
  - 프롬프트 조립 상수, 기본 순서, 로어북 매칭 알고리즘, 컨텍스트 예산 알고리즘 정의
  - 상태 머신 정의 (Provider Setup, Chat Session)
  - 실데이터 샘플 8종 정의
  - UI CTA/검증 계약 정의
  - 보안/IP 경계 정의
  - 6단계 구현 로드맵 정의
  - 잔여 리스크 7건 식별

- `designs.md` v0.1 BETA: UI/UX 디자인 문서 작성
  - Clean Neo-Brutal Desktop Workspace 디자인 방향 결정
  - 정보 아키텍처 정의 (9개 네비게이션 항목)
  - 색상 시스템 16개 토큰 정의
  - 타이포그래피 스케일 8단계 정의
  - 레이아웃 그리드 및 반응형 브레이크포인트 4단계 정의
  - 핵심 컴포넌트 11종 규격 정의
  - 9개 페이지 와이어프레임(ASCII) 정의
  - 인터랙션/모션 규칙 정의
  - 접근성 기준 정의
  - PySide6 위젯 매핑표 정의
  - 열린 질문 5건 기록

- `implementation_summary.md` v0.1 BETA: 구현 요약 문서 작성
  - 전체 런타임 흐름 정의
  - 시스템 분해표 9개 시스템 정의
  - 경계 계약 4종 정의
  - 파일 책임표 전체 정의 (8개 디렉토리, 30+ 파일)
  - 알고리즘 메모 4종 (토큰 추정, 로어북 매칭, 컨텍스트 예산, ID 생성)
  - 동결 공식 11개 요약
  - MVP 최소 범위 정의
  - 6단계 구현 순서 정의
  - 유지보수 규칙 5건 정의

- `DESIGN_DECISIONS.md` v0.1 BETA: 핵심 결정 문서 작성
  - DD-01 ~ DD-10: 10건의 아키텍처 결정 기록
  - UI 런타임, 저장소, API Key, Provider Adapter, 프롬프트 조립, 스트리밍, 로어북, 디자인 시스템, asyncio 통합, i18n

- `BUILD_GUIDE.md` v0.1 BETA: 빌드 가이드 작성
  - 사전 준비, 안전한 스캐폴딩, 의존성 설치, 엔트리 파일 연결
  - Alembic 설정, 첫 실행 절차, 개발 명령어
  - PyInstaller 패키징, 배포 전 체크리스트, 흔한 실패 해결

- `audit_roadmap.md` v0.1 BETA: 구현 감사 로드맵 작성
  - 4종 감사 구조 정의 (정합성, 위험요소, 아키텍처, 로드맵)
  - P0~P6 총 7단계 Phase 정의
  - Phase별 구현 항목 56개 Task 정의
  - Phase별 테스트 및 검증 포인트 정의
  - 체크포인트 정책 정의
  - 핵심 리스크 7건 식별

- `CHANGELOG.md` v0.1 BETA: 변경 이력 문서 생성
