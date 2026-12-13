# ChitChat 프로바이더 · 모델 조회 · API 라이프사이클 리메디에이션 코더 Handoff 프롬프트

아래 프롬프트를 코더 에이전트에게 그대로 복사해 전달하면, 감사 보고서([provider_api_lifecycle_audit_report.md](provider_api_lifecycle_audit_report.md))를 기준으로 **Gemini `모델 가져오기` 0건 장애(`PROV-C01`)**, **스크린샷 `Base URL` 혼란(`PROV-H10`)**, **Gemini 2.5/3.x Thinking·리소스 누수(`PROV-C03`/`C04`)**, **Windows `KeyStore` 락(`PROV-C05`)**, 그리고 3사(Gemini/OpenRouter/LM Studio) 생성–조회–소비–소멸 전과정을 P0 → P1 → P2 순서로 수정·검증합니다.

---

## 1. Master Full-Scope Handoff Prompt (P0 → P2 전체 일괄 완수용 — 권장)

```text
당신은 ChitChat 프로젝트의 프로바이더 · 모델 조회 · API 소비 전생애주기 리메디에이션 전담 코더입니다.
실제 v1.3.2 배포본 테스트에서 Gemini API Key 입력 후 `모델 가져오기`가 0건으로 실패하고 `Base URL` 입력란이 혼란스러운 문제가 발생했으며, 심층 감사 결과 Critical 5건(PROV-C01~C05), High 11건(PROV-H01~H11), Medium 7건(PROV-M01~M07)이 확정되었습니다.
아래 감사 보고서를 읽고 P0 → P1 → P2 순서대로 끝까지 구현·검증하십시오.

[필독 기준 문서]
1. docs/remediation/provider_api_lifecycle_audit_report.md (PROV-C01~C05, PROV-H01~H11, PROV-M01~M07 근거 및 수정 기준)
2. AGENTS.md, AI_CODING_STANDARD.md, spec.md, DESIGN_DECISIONS.md, designs.md

[필수 작업 원칙 — Document-First & 실제 SDK 계약 테스트]
1. 계약/UX가 바뀌는 항목은 구현 전 또는 동일 작업 단위에서 spec.md / DESIGN_DECISIONS.md / designs.md에 반영하십시오.
2. 각 우선순위(P0/P1/P2)마다 실패를 재현하는 RED 회귀 테스트를 먼저 작성한 뒤 구현하여 GREEN으로 만드십시오.
3. **절대 금지(테스트 모킹 맹점 재발 방지)**: Gemini 모델 조회 테스트에서 `MagicMock()`에 존재하지 않는 `supported_generation_methods` 속성을 임의 부착하지 마십시오. 반드시 설치된 `google.genai.types.Model.model_validate(...)` 또는 `_Model_from_mldev(...)`로 생성한 **실제 `types.Model` 인스턴스**(`supported_actions` 사용)를 주입해 계약 테스트를 작성하십시오.

[구현 범위 — P0 → P1 → P2]

■ P0 — 즉시 복구 (Gemini 모델 조회 + fetch-models + Windows 락 + 공급자 폼 UX)
1. PROV-C01 / PROV-H02 (`gemini_provider.py`, `capability_mapper.py`):
   - `_model_to_dict()`에서 `supported_actions`를 우선 추출(`supported_generation_methods`는 레거시 폴백)하고 `thinking`, `max_temperature`도 수집하십시오.
   - `map_gemini_model()`이 `supported_actions`를 우선 참조하고, `gemini-3-`/`gemini-flash-latest` 포함 JSON 모드 판정을 수정하며, 비채팅(`*-image*`, `*-tts`, `embedding*`, `aqa`) 모델을 필터링하고, `display_name=None` → `model_id`, `<= 0` → `None`으로 안전 정규화하십시오. `get_model_capability()`의 `models/` 이중 접두사도 제거하십시오.
2. PROV-C02 / PROV-H01 / PROV-H03 / PROV-H08 일부 / PROV-M01 (`provider_service.py`, `routes/providers.py`, `repositories.py`, `provider_urls.py`):
   - `fetch_models()`에서 중복 `validate_connection()`을 제거하고 단일 `list_models()` 호출로 전환하십시오.
   - `ProviderApiError`/`ProviderConnectionError`를 400/401/403/429/502 등으로 정확 매핑해 실제 원인을 반환하고, 0건 반환 시 명확한 안내 오류/경고(예: LM Studio 로드된 모델 없음 안내)를 제공하십시오.
   - `ModelCacheRepository.replace_for_provider()` 배치 내 중복 `model_id`를 dedup하여 409 롤백을 방지하십시오.
   - `api_key.strip()`을 적용하고 Gemini/OpenRouter 신규 생성 시 빈 API Key를 422 차단하십시오.
   - `save_provider()`/`delete_provider()`에서 손상된 `KeyStore` `get_key()` 실패 시 `previous_key = None` 폴백으로 키 재입력 및 삭제 데드락을 제거하십시오.
   - `provider_urls.py`: Gemini 공백 문자열은 `None` 정규화·공식 URL 입력 시 `None` 정규화 또는 명확 안내, LM Studio `/v1` 누락 시 자동 보정, OpenRouter 도메인 대소문자 무시.
3. PROV-C05 / PROV-M05 일부 (`key_store.py`):
   - Windows(`os.name == "nt"`) `KeyStore._lock()`에서 `open(lock_path, "w")` 즉시 절단을 제거하고 `"a+b"`/`"r+b"`로 열어 매 시도마다 `seek(0)` 후 1바이트 `LK_NBLCK` 잠금, `finally`에서 `seek(0)` 후 1바이트 `LK_UNLCK` 해제하십시오.
   - `NamedTemporaryFile(delete=False)` 예외 시 임시 파일 `unlink(missing_ok=True)` 정리를 보장하십시오.
4. PROV-H10 / PROV-C02 UI (`frontend/js/pages/providers.js`):
   - `#pf-kind` 종류(`gemini` / `openrouter` / `lm_studio`)에 따라 폼을 동적으로 전환하십시오:
     - `gemini`: `Base URL` 입력란 숨김(또는 읽기 전용 공식 API 안내), `API Key` 필수 표시(`AIza...` 힌트)
     - `openrouter`: `Base URL` 읽기 전용 `https://openrouter.ai/api/v1`, `API Key` 필수 표시(`sk-or-...` 힌트)
     - `lm_studio`: `Base URL` `http://localhost:1234/v1` placeholder, `API Key` 선택(로컬 토큰용) 표시
   - `#pf-timeout`에 `required`를 부여하고, `[테스트]`/`[모델 가져오기]` 클릭 시 버튼 비활성화+로딩 텍스트 표시, 0건 반환 시 `warning` 토스트, 공급자 저장 직후 원클릭 `연결 테스트 및 모델 가져오기` 흐름을 제공하십시오.

■ P1 — 런타임 완결성 (Gemini 2.5/3.x · OpenRouter · LM Studio · 전 소비 경로)
5. PROV-C03 / PROV-C04 / PROV-H05 (`gemini_provider.py`, `post_turn_analyzer.py`, `capability_mapper.py`):
   - `GeminiProvider`를 네이티브 비동기 `client.aio.models.*` + `HttpOptions(timeout=profile.timeout_seconds * 1000)` + `try/finally: await client.aio.aclose()`로 전환하십시오.
   - `genai.errors.APIError`를 `ProviderApiError(status_code=e.code, ...)`로 변환해 HTTP 상태코드와 400 컨텍스트 초과 재시도를 살리십시오.
   - Gemini 2.5/3.x `ThinkingConfig` 지원(`PostTurnAnalyzer` 분석 호출 시 `thinking_budget=0` 또는 Thinking 모델 출력 상한 4096+ 확보) 및 `usage["thoughts_token_count"]` 수집을 추가하고, `_GEMINI_DEFAULT_PARAMS`에서 미지원 `presence_penalty`/`frequency_penalty`를 제거하십시오.
6. PROV-H06 / PROV-H07 / PROV-H08 / PROV-H09 / PROV-M02~M05:
   - OpenRouter: `architecture.output_modalities`에 `"text"` 없는 비채팅 모델 제외, `top_provider.context_length` 폴백, SSE 미드-스트림 `data["error"]` 및 `finish_reason == "error"` 예외 발생.
   - LM Studio: 네이티브 `/api/v0/models`(또는 `/api/v1/models`) 우선 조회로 실제 `loaded_context_length` 확보 및 `embeddings` 제외(`/v1/models` 폴백), 로컬 토큰 인증 시 Bearer 키 전달 허용.
   - `VibeFillService`: `model_cache` 기반 `max_output_tokens` 클램핑, `supports_json_mode` 시 `json_mode=True`, 실제 오류 사유 요약 반환, `validate_provider_base_url` 적용.
   - `ChatService` → WS 에러를 401/402/404/429/400/연결실패로 세분화하고 빈 `supported_params=[]` 우회 수정.
   - `Provider.enabled` API/UI 토글을 추가하고 `test_connection`/`fetch_models`/`ChatService`/`PostTurnAnalyzer`/`VibeFillService` 전 경로에서 비활성 공급자를 차단하십시오.
   - `delete_provider()`를 DB 선삭제 → `KeyStore` 후정리 순서로 안전화하고, 삭제 시 `UserPreferences.default_provider_id` 고아 참조를 초기화하십시오.

■ P2 — "한번 세팅" 온보딩 완성도 (models.js · VibeFill · TTL UX)
7. PROV-H04 / PROV-H11 / PROV-M06 / PROV-M07:
   - `ModelCacheResponse`에 `fetched_at`, `is_expired`, `supported_parameters`, `supports_json_mode`, `is_thinking`을 노출하고, 공급자 카드에 캐시 모델 수·최근 갱신 시각을 표시하십시오.
   - `models.js`에 인라인 `[모델 새로고침]` 버튼, 모델 검색 필터(300~500+개 대응), 선택 모델 Capability 배지, 지원 파라미터 기반 구조화 입력 폼(+고급 JSON 토글)을 추가하고, 기존 `ModelProfile` 파라미터 수정(`PUT`) 시 24시간 TTL 만료로 불필요하게 막히지 않도록(또는 원클릭 자동 갱신) 개선하십시오.
   - 공급자 0건 상태에서 설정 패널을 열면 1단계 `providers` 탭이 먼저 열리게 하고, `models`/`chat-profiles`/VibeFill 빈 상태에 바로가기 버튼과 VibeFill `Promise.all` 병렬 로드 및 `ModelProfile` 선택 옵션을 추가하십시오.
   - `chat.js:147` fallback 버전 표기 수정 및 `ModelProfile`/`ChatProfile` FK 인덱스 보강(필요 시 Alembic 마이그레이션 포함).

[절대 금지 사항]
- 기존 sealed 감사 문서(`docs/multi_audit/1`~`8`, `docs/remediation/turn2`~`turn8`, `docs/remediation/dynamic_world_*audit_report.md`, `docs/remediation/provider_api_lifecycle_audit_report.md`)를 수정하지 마십시오.
- 실행하지 않은 검증을 통과했다고 보고하지 마십시오.
- 사용자 명시 요청 없이 `git commit`, `git push`, `git tag`를 실행하지 마십시오.

[최종 완료 게이트]
아래 모든 명령을 직접 실행하고 실제 결과를 `docs/remediation/provider_api_lifecycle_evidence.md`에 기록한 뒤 보고하십시오:
1. `.venv/bin/ruff check .` (0 errors)
2. `.venv/bin/mypy src/chitchat` (0 issues)
3. `.venv/bin/pytest -q` (실제 `google.genai.types.Model` 계약 테스트 및 P0~P2 회귀 테스트 포함 전수 PASS)
4. `node --check` 전체 JS/MJS 통과 및 UI 크롬 이모지 0건
5. 실브라우저 SPA 검증(`verify_spa_lifecycle.mjs`, `verify_spa_rapid_navigation.mjs`, `verify_spa_mutation_navigation.mjs`, `verify_phase4_chat_first_ui.mjs`) PASS
```

---

## 2. Phase별 분할 Handoff 프롬프트 (단계별 검수용)

### P0: Gemini 모델 조회 복구 + `fetch-models` + Windows 락 + 공급자 폼 UX
```text
docs/remediation/provider_api_lifecycle_audit_report.md의 P0 항목(PROV-C01, PROV-C02, PROV-C05, PROV-H01~H03, PROV-H10, PROV-M01)만 구현하십시오.
1) gemini_provider.py / capability_mapper.py: `supported_actions` 우선 추출, `thinking`/`max_temperature` 수집, `gemini-3-*` JSON 모드 판정, 비채팅(`*-image*`/`*-tts`) 필터, `display_name`/`context_length` `None`/`0` 정규화, `models/` 이중 접두사 제거 + 실제 `google.genai.types.Model` 계약 테스트 추가(MagicMock 가짜 속성 금지).
2) provider_service.py / routes/providers.py / repositories.py / provider_urls.py / key_store.py: `fetch_models()` 단일 호출·예외 HTTP 매핑·0건 경고, `replace_for_provider()` 중복 dedup, `api_key.strip()` 및 필수 키 검증, 손상 `KeyStore` 수정/삭제 데드락 해소, Windows `msvcrt.locking` `r+b`+`seek(0)` 수정, `provider_urls.py` 정규화.
3) providers.js: 종류별 동적 폼(Gemini Base URL 숨김, OpenRouter 읽기 전용, LM Studio localhost placeholder, API Key 필수/선택 전환, timeout required), 로딩 상태, 0건 경고, 저장 후 원클릭 테스트/가져오기 유도.
ruff/mypy/pytest/node --check 전수 PASS 후 보고하십시오. (Git 커밋 금지)
```

### P1: Gemini 2.5/3.x 비동기·Thinking + OpenRouter/LM Studio + 소비 경로 일관화
```text
docs/remediation/provider_api_lifecycle_audit_report.md의 P1 항목(PROV-C03, PROV-C04, PROV-H05~H09, PROV-M02~M05)을 구현하십시오.
1) gemini_provider.py: 네이티브 `client.aio.models.*` + `HttpOptions(timeout=timeout_seconds*1000)` + `await client.aio.aclose()`, `APIError.code` → `ProviderApiError`, `ThinkingConfig`(`PostTurnAnalyzer` `thinking_budget=0` 또는 출력 상한 4096+, `thoughts_token_count` 수집), 미지원 penalty 제거.
2) openrouter_provider.py / lmstudio_provider.py: OpenRouter `output_modalities` 비채팅 필터·`top_provider.context_length`·SSE 미드-스트림 `error` 예외; LM Studio `/api/v0/models` 우선 조회(실제 컨텍스트·임베딩 제외) 및 로컬 토큰 인증 허용.
3) vibe_fill_service.py / chat_service.py / provider_service.py: VibeFill `model_cache` 클램핑·`json_mode=True`·실제 사유 전달, ChatService WS 에러 세분화(401/402/429/400), `Provider.enabled` API/UI 토글 및 전 소비 경로 차단, `delete_provider()` DB 선삭제→KeyStore 후정리 + `default_provider_id` 정리.
ruff/mypy/pytest PASS 후 보고하십시오. (Git 커밋 금지)
```

### P2: "한번 세팅" 온보딩 완성도 (`models.js` · TTL UX · 검색 피커 · 파라미터 폼)
```text
docs/remediation/provider_api_lifecycle_audit_report.md의 P2 항목(PROV-H04, PROV-H11, PROV-M06, PROV-M07, Low)을 구현하고 spec.md/designs.md/provider_api_lifecycle_evidence.md를 동기화하십시오.
1) `ModelCacheResponse`에 `fetched_at`/`is_expired`/`supported_parameters`/`supports_json_mode`/`is_thinking` 노출 및 공급자 카드 캐시 수/갱신 시각 표시.
2) `models.js`: 인라인 `[모델 새로고침]`, 24시간 TTL 수정 허용/원클릭 갱신, 검색 가능한 모델 피커, 지원 파라미터 기반 구조화 입력 폼(+고급 JSON 토글).
3) 공급자 0건 시 설정 패널 첫 탭 `providers` 자동 진입, 빈 상태 바로가기 버튼, VibeFill `Promise.all` 병렬 로드 및 `ModelProfile` 빠른 선택, `chat.js:147` fallback 버전 수정.
ruff/mypy/pytest/node --check 및 4종 실브라우저 SPA 검증 PASS 후 보고하십시오. (Git 커밋 금지)
```
