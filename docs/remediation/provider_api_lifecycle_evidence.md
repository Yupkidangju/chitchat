# ChitChat 프로바이더 · 모델 조회 · API 라이프사이클 리메디에이션 증거 로그 (P0 ~ P2)

- **생성 일시**: 2026-12-13
- **문서 역할**: `docs/remediation/provider_api_lifecycle_audit_report.md` (`PROV-C01` ~ `PROV-M07`, P0 → P1 → P2) 리메디에이션의 실제 실행 명령, 테스트, 정적 분석, 브라우저 E2E, 빌드 검증 증거를 기록하는 단일 증거 로그
- **근거 문서**:
  - 감사 보고서 (Sealed): [provider_api_lifecycle_audit_report.md](provider_api_lifecycle_audit_report.md)
  - 마스터 계약: [spec.md](../../spec.md) (`§19.5`)
  - 설계 결정: [DESIGN_DECISIONS.md](../../DESIGN_DECISIONS.md) (`DD-47`)
  - UI 설계 지시서: [designs.md](../../designs.md) (`§22`)
- **기록 원칙 (Provenance 엄수)**:
  - 실제 실행하여 관측한 명령과 결과만 기록한다(미실행 검증 통과 주장·수치 추정·결과 조작 금지).
  - 구현 스웜 내부 `@verifier` 검증은 **코더 검증(Coder Verification)**으로 기록하며, 최종 독립 PASS 판정은 별도 읽기 전용 독립 재감사 보고서가 부여한다.
  - Gemini 모델 조회 테스트는 가짜 `MagicMock(supported_generation_methods=...)`를 금지하며 실제 `google.genai.types.Model.model_validate(...)` / `_Model_from_mldev(...)` 인스턴스 검증만 인정한다.
  - Sealed 문서(`docs/multi_audit/1`~`8`, `docs/remediation/turn2`~`turn8`, `docs/remediation/dynamic_world_*audit_report.md`, `docs/remediation/provider_api_lifecycle_audit_report.md`)는 수정하지 않는다.

---

## 0. 베이스라인 및 선행 계약 동결 (2026-12-13)

- **감사 기준 버전**: `v1.3.2` (`google-genai==1.75.0`, `httpx==0.28.1`)
- **베이스라인 테스트 수치**: `409 passed` (`provider_api_lifecycle_audit_report.md §4` 기준; P0 신규 4건 추가 후 `413 passed` 실측)
- **Document-First 선행 계약 동결 완료 (`@docs`)**:
  - `spec.md`: `§19.5` (P0~P2 계약: Gemini `supported_actions`/`client.aio`/`HttpOptions`/`ThinkingConfig`, `fetch_models()` 단일 호출·오류 매핑·0건 경고, `Provider.enabled`·API Key `.strip()`/필수·LM Studio 로컬 토큰, `provider_urls.py` 정규화, Windows `msvcrt.locking`, `ModelCacheResponse` 확장 & `PUT /model-profiles` TTL 완화, `VibeFillService` & `ChatService` 세분화 WS 오류) 기록 완료.
  - `DESIGN_DECISIONS.md`: `DD-47` 기록 완료.
  - `designs.md`: `§22` (공급자 종류별 동적 폼, 로딩/원클릭 테스트·가져오기 CTA, 카드 캐시 메타, `models.js` 인라인 새로고침·검색 피커·Capability 배지·구조화 파라미터 폼, 0-공급자 자동 진입·빈 상태 바로가기·VibeFill 병렬 로드/`ModelProfile` 빠른 선택) 기록 완료.

---

## 1. P0 Gate — 즉시 복구 (`PROV-C01`, `PROV-C02`, `PROV-C05`, `PROV-H01`~`H03`, `PROV-H08` Key, `PROV-H10`, `PROV-M01`, `PROV-M05` temp)

- **게이트 상태**: **PASS (Coder Verification)** (스웜 `@verifier` 실행, 2026-12-13; 최종 독립 재감사 대기)

### 1.1 변경 파일 요약
- **Backend (`@backend`)**:
  - `src/chitchat/providers/gemini_provider.py`: `_model_to_dict()` `supported_actions` 우선 추출(+`thinking`, `max_temperature`, `isinstance` 기반 레거시 폴백), `list_models()` 비채팅(`*-image*`, `imagen`, `*-tts`, `embedding*`, `aqa`, `veo`, `lyria`) 필터링 및 `genai.errors.APIError.code` → `ProviderApiError(status_code=...)` 전파, `get_model_capability()` 이중 `models/models/` 접두사 제거(`PROV-C01`, `PROV-H02`).
  - `src/chitchat/providers/capability_mapper.py`: `map_gemini_model()` `supported_actions` 우선·`gemini-3-*`/`gemini-flash-latest`/`gemini-pro-latest` JSON 모드 판정·`display_name or model_id` 및 `<= 0 -> None` 정규화; `map_openrouter_model()` `display_name or model_id`, `<= 0 -> None`, `top_provider.context_length` 폴백(`PROV-C01`, `PROV-H02`).
  - `src/chitchat/services/provider_service.py`, `src/chitchat/api/routes/providers.py`: `fetch_models()` 중복 `validate_connection()` 제거(단일 `list_models()` 호출), 미존재 프로바이더 `LookupError`(404), `ProviderApiError`(400/401/402/403/404/429→정확 코드, 기타 502) 및 `ProviderConnectionError`(401/502) 매핑, 0건 반환 시 `200 []` 호환 + `X-Chitchat-Warning-Code: NO_MODELS_FOUND` 및 percent-encoded UTF-8 `X-Chitchat-Warning` 헤더 첨부; `name`/`api_key` `.strip()`·신규 `gemini`/`openrouter` 빈 API Key 422 거부·손상 `KeyStore` `get_key()`/`delete_key()` `KeyStoreError` 복구 폴백(`PROV-C02`, `PROV-H01`, `PROV-H08`).
  - `src/chitchat/db/repositories.py`: `ModelCacheRepository.replace_for_provider()` 배치 내 중복 `model_id` dedup(`PROV-H03`).
  - `src/chitchat/security/provider_urls.py`: Gemini 공백/공식 `https://generativelanguage.googleapis.com...` → `None`, LM Studio 경로 누락 시 `/v1` 자동 보정, OpenRouter scheme/host 대소문자 무시 정규화(`PROV-M01`).
  - `src/chitchat/secrets/key_store.py`: Windows `msvcrt.locking` `"r+b"`/`"a+b"`(`"w"` 절단 금지)·최소 1바이트 보장·획득/해제 전 `seek(0)` 고정(획득 시에만 언락) 및 `NamedTemporaryFile` 예외 시 `unlink(missing_ok=True)` 정리(`PROV-C05`, `PROV-M05`).
  - `tests/test_provider_lifecycle_p0.py` (신규 4개 RED→GREEN 테스트: 실제 `google.genai.types.Model._from_response(_Model_from_mldev(...))` 및 `Model.model_validate(...)` 사용, 가짜 `MagicMock.supported_generation_methods` 0건, 결정적 Windows `msvcrt` 락 테스트 포함) 및 `tests/test_profile_crud_service.py` (신규 Gemini 픽스처 `api_key="test-key"` 정렬).
- **Frontend (`@frontend`)**:
  - `frontend/js/pages/providers.js`: `syncProviderFormByKind` 3사 동적 폼(`gemini` Base URL 숨김+공식 안내+`AIza...` 필수 / `openrouter` 읽기 전용 공식 URL+`sk-or-...` 필수 / `lm_studio` `http://localhost:1234/v1`+로컬 토큰 선택, DOM property 기반 속성 설정), `#pf-timeout` `required step="1"` + 정수 범위(`5..300`) 가드 및 폼 중복 제출 차단, `[테스트]`/`[모델 가져오기]` 로딩 비활성화(`inFlightActions`) 및 0건 시 종류별 안내 `warning` 토스트(`getZeroModelsGuidance`), 신규 저장 직후 원클릭 `연결 테스트 및 모델 가져오기` 흐름(`showPostCreateQuickSetup`) 구현(`PROV-H10`, `PROV-C02`).

### 1.2 품질 게이트 결과 (코더 검증 — 스웜 `@verifier` 실행)
- `.venv/bin/pytest tests/test_provider_lifecycle_p0.py -v`: **`4 passed, 21 warnings in 2.02s`** (가짜 `MagicMock.supported_generation_methods` 0건, 실제 `google.genai.types.Model` `supported_actions` 계약 확인)
- `.venv/bin/pytest -q`: **`413 passed, 516 warnings in 15.06s`** (0 failed)
- `.venv/bin/ruff check .`: **`All checks passed!`** (0 errors)
- `.venv/bin/mypy src/chitchat`: **`Success: no issues found in 58 source files`**
- `node --check frontend/js/pages/providers.js`: **`PROVIDERS_JS_OK`**; `frontend/**/*.{html,js,css}` → **`EMOJI_HITS: 0`**
- Sealed 문서 무변경 (`git status --short`): **`ZERO_SEALED_DOCS_MODIFIED`**

### 1.3 P0 핵심 검증 항목
- [x] `PROV-C01` / `PROV-H02`: 실제 `google.genai.types.Model._from_response(_Model_from_mldev(...))` 및 `Model.model_validate(...)` (`supported_actions == True`, `supported_generation_methods == False`) 기반 Gemini 모델 추출·`gemini-3-*`/`latest` JSON 모드·비채팅 필터·`display_name`/`<=0` 정규화·이중 `models/` 제거 — `tests/test_provider_lifecycle_p0.py` PASS (`@verifier`)
- [x] `PROV-C02` / `PROV-H01` / `PROV-H03` / `PROV-H08` / `PROV-M01`: `fetch_models()` 단일 `list_models()` 호출·HTTP 401/429/502/404 매핑·0건 `X-Chitchat-Warning-Code: NO_MODELS_FOUND` 헤더·배치 `model_id` dedup·`api_key.strip()`/필수 검증·손상 `KeyStore` 키 재입력/삭제 복구·`provider_urls.py` 3사 정규화 — `tests/test_provider_lifecycle_p0.py` PASS (`@verifier`)
- [x] `PROV-C05` / `PROV-M05`: 결정적 Windows `msvcrt.locking` (`r+b`, `(2,1,0)->(2,1,0)->(0,1,0)`, 1-byte) 및 `NamedTemporaryFile` 예외 정리 — `tests/test_provider_lifecycle_p0.py` PASS (`@verifier`)
- [x] `PROV-H10` / `PROV-C02` UI: `providers.js` `syncProviderFormByKind`, `#pf-timeout` 정수 가드, 로딩/비활성 `[테스트]`/`[모델 가져오기]` + `inFlightActions`, 0건 `warning` 토스트, `showPostCreateQuickSetup` 원클릭 CTA — 코드 감사 + `PROVIDERS_JS_OK` + `EMOJI_HITS: 0` (`@verifier`)

---

## 2. P1 Gate — 런타임 완결성 (`PROV-C03`, `PROV-C04`, `PROV-H05`~`H09`, `PROV-M02`~`M05`)

- **게이트 상태**: **PASS (Coder Verification)** (스웜 `@verifier` 실행, 2026-12-13; 최종 독립 재감사 대기)

### 2.1 변경 파일 요약
- **Backend (`@backend`)**:
  - `src/chitchat/domain/provider_contracts.py`: `ChatCompletionRequest.thinking_budget: int | None` (`0..32768`) 추가(`PROV-C03`).
  - `src/chitchat/providers/capability_mapper.py`: `_GEMINI_DEFAULT_PARAMS`에서 미지원 `presence_penalty`/`frequency_penalty` 제거(`PROV-H05`), LM Studio `loaded_context_length`/`max_context_length` → `context_window_tokens` 매핑(`PROV-M02`).
  - `src/chitchat/providers/gemini_provider.py`: `validate_connection`/`list_models`/`get_model_capability`/`stream_chat` 네이티브 비동기 `client.aio.models.*` + `types.HttpOptions(timeout=timeout_seconds*1000)` + `try/finally: await _aclose_gemini_client(client)` 전환(`PROV-C04`), `ThinkingConfig(thinking_budget=...)` 및 `usage["thoughts_token_count"]` 수집(`PROV-C03`), penalty 제거 및 `genai.errors.APIError` → `ProviderApiError(status_code=e.code)` 변환(`PROV-H05`).
  - `src/chitchat/providers/openrouter_provider.py`: `architecture.output_modalities`에 `"text"` 없는 비채팅 모델 제외(`PROV-H02`), SSE 미드-스트림 `data["error"]`/`finish_reason == "error"` 예외 및 무공백 `data:{...}` 파싱(`PROV-H06`).
  - `src/chitchat/providers/lmstudio_provider.py`: `/api/v0/models` 우선 조회(`type == "embeddings"` 제외, `loaded_context_length` 수집, `/v1/models` 폴백), 선택적 로컬 `Authorization: Bearer <token>` 지원, SSE 미드-스트림 오류 및 무공백 `data:{...}` 파싱(`PROV-M02`, `PROV-H06`).
  - `src/chitchat/services/post_turn_analyzer.py`: `prov.enabled` 검사(`PROV-H09`), `gemini-2.5-flash*` `thinking_budget=0` 및 Gemini Thinking 모델 `max_output_tokens >= 4096`(capability 클램핑) 확보(`PROV-C03`), 조기 `finish_reason` break 제거·프로바이더 타임아웃 준수(`PROV-M03`)·LM Studio 선택적 토큰 로드.
  - `src/chitchat/services/vibe_fill_service.py`: `_prepare_runtime_config()` 통합(`prov.enabled`, `validate_provider_base_url()`, `model_cache` `max_output_tokens`/`temperature` 클램핑, `supports_json_mode` 시 `json_mode=True`, `gemini-2.5-flash*` `thinking_budget=0`) 및 `_format_vibe_error()` 실제 사유 요약(`PROV-H07`, `PROV-H09`, `PROV-M04`).
  - `src/chitchat/services/chat_service.py`, `src/chitchat/api/routes/chat.py`: `prov.enabled` 차단(`ProviderDisabledError`), `supported_parameters_json == "[]"` 엄격 필터링(`PROV-M03`), 세분화 WS 오류 코드 11종(`PROVIDER_DISABLED`, `PROVIDER_AUTH_FAILED`, `PROVIDER_PAYMENT_REQUIRED`, `PROVIDER_MODEL_NOT_FOUND`, `PROVIDER_RATE_LIMITED`, `PROVIDER_BAD_REQUEST`, `PROVIDER_CONNECTION_FAILED`, `PROVIDER_TIMEOUT`, `PROVIDER_KEY_REQUIRED`, `STREAM_CANCELLED`, `STREAM_FAILED`) 적용(`PROV-H08`).
  - `src/chitchat/api/routes/providers.py`, `src/chitchat/services/provider_service.py`: `POST`/`PUT /api/providers` `enabled: bool = True` 노출 및 `test_connection`/`fetch_models` 비활성 차단(`PROV-H09`), LM Studio 선택적 로컬 토큰 저장/조회(`PROV-M02`), DB-first `delete_provider()` + `KeyStore` 후정리 + `UserPreferences.default_provider_id` 고아 정리(`PROV-M05`).
  - Tests: `tests/test_provider_lifecycle_p1.py` (신규 3개 RED→GREEN 테스트, 실제 `google.genai.types` 객체 기반), `tests/test_provider_capability_mapper.py` (Gemini 기본 파라미터 8→6 정렬), `tests/test_vibe_fill_service.py`.
- **Frontend (`@frontend`)**:
  - `frontend/js/pages/providers.js`, `frontend/css/components.css`: 생성/편집 모달 `#pf-enabled` 토글 및 비활성 카드 `.disabled-provider`/`.badge-warning` `비활성` 배지·액션 비활성화(`PROV-H09`).
  - `frontend/js/pages/chat_composer.js`: `WS_ERROR_LABELS`/`formatWsErrorNotice(data)`로 백엔드 11종 WS 오류 코드 1:1 매핑 및 `role="alert"` 상세 표시(`PROV-H08`).

### 2.2 품질 게이트 결과 (코더 검증 — 스웜 `@verifier` 실행)
- `.venv/bin/pytest tests/test_provider_lifecycle_p1.py -v`: **`3 passed, 30 warnings in 2.11s`**
- `.venv/bin/pytest -q`: **`416 passed, 543 warnings in 15.25s`** (0 failed)
- `.venv/bin/ruff check .`: **`All checks passed!`** (0 errors)
- `.venv/bin/mypy src/chitchat`: **`Success: no issues found in 58 source files`**
- `node --check frontend/js/pages/providers.js` & `chat_composer.js`: **`P1_JS_OK`**; `EMOJI_HITS: 0`
- Sealed 문서 무변경 (`git status --short`): **`ZERO_SEALED_DOCS_MODIFIED`**

### 2.3 P1 핵심 검증 항목
- [x] `PROV-C03` / `PROV-C04` / `PROV-H05`: 실제 `google.genai.types` 객체(`Model.model_validate`, `GenerateContentResponse`, `GenerateContentConfig`, `ThinkingConfig`) 기반 네이티브 `client.aio` + `HttpOptions(timeout=ms)` + `aclose()`, `thoughts_token_count` 수집, penalty 제거, `APIError.code` 보존 — `tests/test_provider_lifecycle_p1.py` PASS (`@verifier`)
- [x] `PROV-H06` / `PROV-M02`: OpenRouter `output_modalities` 필터·미드-스트림 SSE 오류 예외, LM Studio `/api/v0/models` 및 로컬 Bearer 토큰 인증 — `tests/test_provider_lifecycle_p1.py` PASS (`@verifier`)
- [x] `PROV-H07` / `PROV-H08` / `PROV-H09` / `PROV-M03`~`M05`: `Provider.enabled` 전 경로 차단 및 UI 토글, `VibeFillService` capability 클램핑·`json_mode=True`·실제 사유 요약, 11종 WS 오류 코드 백엔드↔프론트엔드 1:1 정합, DB-first `delete_provider()` + `default_provider_id` 정리 — `tests/test_provider_lifecycle_p1.py` + 교차 경계 감사 PASS (`@verifier`)

---

## 3. P2 Gate — 온보딩 & 캐시 메타 완성도 (`PROV-H04`, `PROV-H11`, `PROV-M06`, `PROV-M07`, Low)

- **게이트 상태**: **PASS (Coder Verification)** (스웜 `@verifier` 실행, 2026-12-13; 최종 독립 재감사 대기)

### 3.1 변경 파일 요약
- **Backend / DB (`@backend`)**:
  - `src/chitchat/api/routes/providers.py`: `ProviderResponse`에 `cached_model_count: int = 0`·`cache_fetched_at: str | None = None` 노출(`GET`/`POST`/`PUT /providers`), `ModelCacheResponse`에 `supports_json_mode: bool`·`supported_parameters: list[str]`·`fetched_at: str | None`·`is_expired: bool`(24h TTL)·`is_thinking: bool` 노출(`GET /providers/{id}/models`, `POST /providers/{id}/fetch-models`) (`PROV-H04`).
  - `src/chitchat/db/repositories.py`, `src/chitchat/services/provider_service.py`: 단일 `GROUP BY` 기반 `ModelCacheRepository.get_provider_cache_stats()` / `ProviderService.get_provider_cache_stats()` 추가; `save_provider()`에서 기존 프로바이더의 `base_url` 변경 시 `delete_by_provider()`로 구 `model_cache` 자동 정리(`PROV-M07`).
  - `src/chitchat/services/profile_service.py`: 기존 `ModelProfile` 편집(`PUT`)에서 동일 `(provider_profile_id, model_id)`가 캐시에 존재하면 24h TTL 차단 완화(신규 `POST`, 모델 변경 `PUT`, `provider.enabled`, `supported_parameters`, `max_output_tokens` 경계 검증은 엄격 유지) (`PROV-H04`).
  - `src/chitchat/db/models.py`, `alembic/versions/0b4d8e2f6a11_add_model_and_chat_profile_fk_indexes.py`, `src/chitchat/db/migrations.py`, `chitchat.sqlite3`: 가역 Alembic 리비전 `0b4d8e2f6a11`(부모 `f94c1a7b3e20`)으로 FK 인덱스 2종(`ix_model_profiles_provider_profile`, `ix_chat_profiles_model_profile`) 추가, `migrations.py` 스탬프 탐지 갱신, 번들 `chitchat.sqlite3` 동기화(`version_num=0b4d8e2f6a11`, `PRAGMA foreign_key_check=[]`, WAL checkpoint 완료) (`PROV-M07`).
  - `src/chitchat/providers/lmstudio_provider.py`: `stream_chat()` 페이로드에 `top_k`·`seed` 전달(Low).
  - `tests/test_provider_lifecycle_p2.py`: 신규 5개 RED→GREEN 테스트(RED 5 failed → GREEN 5 passed; 실제 `google.genai.types.Model._from_response(_Model_from_mldev(...))` 기반 메타데이터, `PUT` TTL 완화 vs 엄격 경계, `base_url` 캐시 무효화, LM Studio `top_k`/`seed`, fresh/legacy Alembic upgrade+downgrade+re-upgrade FK 인덱스 검증).
- **Frontend (`@frontend`)**:
  - `frontend/js/pages/providers.js`: 프로바이더 카드에 `cached_model_count`(`캐시 모델 N개`/`캐시 0개`) 배지 및 `cache_fetched_at` 시각 표시, `fetchModels()` 후 카드 재조회 및 `store.js` `hasProviders` 동기화(`PROV-H04`, `PROV-M06`).
  - `frontend/js/pages/models.js`, `frontend/css/components.css`: 인라인 `[모델 새로고침]` 버튼(`POST /providers/{id}/fetch-models` + 로딩 + 0건 경고), 24h 만료 배너(`fetched_at`, `is_expired`), `#mp-model-search` 실시간 검색 필터, `#mp-capability-badges`(`context_window_tokens`, `max_output_tokens`, `supports_json_mode`, `is_thinking`, `is_expired`), `supported_parameters` 기반 구조화 파라미터 폼 + 양방향 `#mp-json-toggle`(`고급 JSON`), 중복 제출 방어, `providers` 빈 상태 바로가기 구현(`PROV-H04`, `PROV-H11`).
  - `frontend/js/store.js`, `frontend/js/app.js`, `frontend/js/pages/chat.js`: 0-공급자 시 `#settings-panel` `providers` 탭 자동 오픈(`hasProviders === false`), `chitchat:navigate-settings` 빈 상태 바로가기 이벤트 연동, `/api/health` 버전 전달 및 `chat.js:147` 폴백 `'v1.2'` → `'v1.3.2'` 수정(`PROV-M06`, Low).
  - `frontend/js/pages/chat_profiles.js`: 빈 상태 바로가기(`providers`/`models`/`personas`), 비활성 AI 페르소나(`enabled === false`) 신규 선택 제외(기존 선택 건 `[비활성 - 선택 해제 필요]` 표시), 중복 제출 방어(`PROV-M06`).
  - `frontend/js/pages/personas.js`, `lorebooks.js`, `worldbooks.js`: VibeFill 직렬 N+1 조회 → `Promise.all` 병렬 로드, 비활성 프로바이더 제외, `ModelProfile` 빠른 선택기, `providers` 빈 상태 바로가기 추가(`PROV-H11`, `PROV-M06`).
  - `scripts/verify_phase4_chat_first_ui.mjs`: `providerDynamicForm` 및 `modelProfileUx` 브라우저 E2E 검증 추가.

### 3.2 품질 게이트 결과 (코더 검증 — 스웜 `@verifier` 실행)
- `.venv/bin/pytest tests/test_provider_lifecycle_p2.py -v`: **`5 passed, 12 warnings in 2.34s`** (실제 `google.genai.types.Model` 계약 확인, 가짜 `MagicMock.supported_generation_methods` 0건)
- `.venv/bin/pytest -q`: **`421 passed, 552 warnings in 16.02s`** (0 failed)
- `.venv/bin/ruff check .`: **`All checks passed!`** (0 errors)
- `.venv/bin/mypy src/chitchat`: **`Success: no issues found in 58 source files`**
- `node --check` 22개 JS/MJS 파일: **`ALL_22_JS_MJS_OK`**; `frontend/**/*.{html,js,css}` → **`EMOJI_HITS: 0`**
- `/tmp` 격리 실DB Alembic 검증 (`ALEMBIC_P2_GATE6_PASS`): Fresh DB, 레거시 `a1c6a13881f4 -> head`, 레거시 `f94c1a7b3e20 -> head`, 번들 `chitchat.sqlite3` 4종 모두 `version=[('0b4d8e2f6a11',)]`, `PRAGMA foreign_key_check == []`, `ON DELETE CASCADE`(`chat_messages` + `turn_results` 3건) 및 5개 FK 인덱스(`ix_lore_entries_lorebook`, `ix_world_entries_worldbook`, `ix_chat_sessions_chat_profile`, `ix_model_profiles_provider_profile`, `ix_chat_profiles_model_profile`) 확인.
- Sealed 문서 무변경 (`git status --short` + `git diff`): **`ZERO_SEALED_DOCS_MODIFIED`**

### 3.3 P2 핵심 검증 항목
- [x] `PROV-H04` / `PROV-M07`: `ModelCacheResponse` 확장 메타(`fetched_at`, `is_expired`, `supported_parameters`, `supports_json_mode`, `is_thinking`), `ProviderResponse` 캐시 통계, `PUT /model-profiles` TTL 편집 완화, `base_url` 변경 시 캐시 무효화, `ModelProfile`/`ChatProfile` FK 인덱스(`0b4d8e2f6a11`) — `tests/test_provider_lifecycle_p2.py` + `ALEMBIC_P2_GATE6_PASS` (`@verifier`)
- [x] `PROV-H11` / `PROV-M06`: `providers.js` 카드 캐시 수/갱신 시각, `models.js` 인라인 `[모델 새로고침]`·검색 필터·Capability 배지·구조화 파라미터 폼(+고급 JSON 양방향 토글), 0-공급자 `providers` 자동 진입, 빈 상태 바로가기, `chat_profiles.js` 비활성 페르소나 필터, VibeFill 병렬 로드(`Promise.all`) 및 `ModelProfile` 빠른 선택 — Chrome CDP E2E `providerDynamicForm` + `modelProfileUx` PASS (`@verifier`)

---

## 4. Final Completion Gates — 통합 검증 요약 (스웜 `@verifier` 코더 검증 — 최종 독립 재감사 대기)

- **게이트 상태**: **PASS (Coder Verification Complete — 최종 독립 재감사 대기)**

### 4.1 7개 완료 게이트 관측 결과 (`@verifier` 직접 실행)
- [x] Gate 1 — `.venv/bin/ruff check .`: **`All checks passed!`** (0 errors)
- [x] Gate 2 — `.venv/bin/mypy src/chitchat`: **`Success: no issues found in 58 source files`**
- [x] Gate 3 — `.venv/bin/pytest -q`: **`421 passed, 552 warnings in 16.02s`** (`test_provider_lifecycle_p0.py` `4 passed`, `test_provider_lifecycle_p1.py` `3 passed`, `test_provider_lifecycle_p2.py` `5 passed`, 가짜 `MagicMock.supported_generation_methods` 0건)
- [x] Gate 4 — JS/MJS 구문 & Zero-Emoji 스캔: 22개 JS/MJS **`ALL_22_JS_MJS_OK`**, `frontend/**/*.{html,js,css}` **`EMOJI_HITS: 0`**
- [x] Gate 5 — 실브라우저 Chrome CDP E2E (격리 `/tmp` DB, uvicorn port `8127`, 1440×900, `/api/health` → `{"status":"ok","version":"1.3.2","app":"chitchat"}`):
  - `node scripts/verify_spa_lifecycle.mjs 2`: **`pass: true, runtimeErrors: 0`** (`10/10 pages`)
  - `node scripts/verify_spa_rapid_navigation.mjs`: **`pass: true, runtimeErrors: 0`** (`10/10 pages`, `chatStillMounted: true`)
  - `node scripts/verify_spa_mutation_navigation.mjs`: **`pass: true, runtimeErrors: 0`** (`5/5 durable mutations`)
  - `node scripts/verify_phase4_chat_first_ui.mjs`: **`pass: true, runtimeErrors: 0`** (`providerDynamicForm`: `geminiOk: true, openrouterOk: true, lmStudioOk: true, hasEnabledToggle: true`; `modelProfileUx`: `hasModelEdit: true, hasRefreshBtn: true, hasSearch: true, hasStructuredParams: true, jsonToggleSyncs: true`)
  - 스웜 `@verifier` 시각 점검 완료 (Chrome CDP 1440×900 캡처 확인):
    - Gemini 프로바이더 생성 모달: Base URL 숨김 및 공식 API 안내 표시, Monochrome Editorial B&W 스타일, 이모지 0건, 레이아웃 겹침·잘림 없음 확인
    - 모델 프로필 편집 모달: 인라인 모델 새로고침, 모델 검색 피커, Capability 배지, 구조화 파라미터 폼(+고급 JSON 토글), 이모지 0건, 레이아웃 겹침·잘림 없음 확인
- [x] Gate 6 — `/tmp` 격리 실DB Alembic 마이그레이션 (`ALEMBIC_P2_GATE6_PASS`): Fresh DB, `a1c6a13881f4 -> head`, `f94c1a7b3e20 -> head`, 번들 `chitchat.sqlite3` 모두 `0b4d8e2f6a11`, `PRAGMA foreign_key_check == []`, `ON DELETE CASCADE` 및 5개 FK 인덱스 확인
- [x] Gate 7 — Sealed 문서 무변경 (`git status --short` + `git diff`): **`ZERO_SEALED_DOCS_MODIFIED`** (`docs/multi_audit/1`~`8`, `docs/remediation/turn2`~`turn8`, `dynamic_world_audit_report.md`, `dynamic_world_round2_audit_report.md`, `provider_api_lifecycle_audit_report.md` 무변경)

### 4.2 P0 ~ P2 누적 코더 검증 요약표
| 단계 | 주요 해결 항목 | 신규 테스트 | 누적 `pytest` | `ruff` / `mypy` | 코더 검증 Gate |
|---|---|---:|---:|---|---|
| Baseline | 감사 기준(`v1.3.2`) | — | `409` (보고서 기준) | — | — |
| P0 | `PROV-C01`/`C02`/`C05`, `PROV-H01`~`H03`/`H08`/`H10`, `PROV-M01`/`M05` | +4 | `413 passed` | 0 / 0 | **PASS (Coder)** |
| P1 | `PROV-C03`/`C04`, `PROV-H05`~`H09`, `PROV-M02`~`M05` | +3 | `416 passed` | 0 / 0 | **PASS (Coder)** |
| P2 / Final | `PROV-H04`/`H11`, `PROV-M06`/`M07`, Low, 4종 Chrome E2E, Alembic `0b4d8e2f6a11` | +5 | `421 passed` | 0 / 0 | **PASS (Coder)** |

---

## 5. 잔여 리스크 및 Provenance 메모

- 실제 외부 클라우드 API 키(Gemini / OpenRouter) 기반 라이브 네트워크 호출은 로컬 오프라인 테스트 스위트 범위 밖이며, 실제 `google.genai.types.Model` SDK 객체 기반 계약 테스트 및 Mock/로컬 HTTP 서버로 대체 검증했다.
- 본 P0~P2 Final Gate(7개 게이트)에는 PyInstaller 패키징 재빌드(`python scripts/build.py`)가 포함되지 않아 P0~P2 변경분 반영 후 재빌드 검증은 미실행 상태다(릴리스 전 패키징 재빌드 권장).
- 모든 스웜 `@verifier` 결과는 **코더 검증(Coder Verification)**이며, 최종 독립 PASS 판정은 별도 읽기 전용 독립 재감사에서 확정한다. Git `commit`/`push`/`tag`는 사용자 명시 요청 전까지 수행하지 않는다.
