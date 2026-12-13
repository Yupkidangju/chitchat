# ChitChat 프로바이더 · 모델 조회 · API 소비 · 전체 라이프사이클 심층 감사 보고서

- **생성 일시**: 2026-12-13
- **기준 버전**: `v1.3.2` (`pyproject.toml`, `src/chitchat/__init__.py`)
- **실측 SDK 환경**: `google-genai==1.75.0`, `httpx==0.28.1`
- **감사 방식**: 4개 영역 읽기 전용 스웜(`schema-lifecycle #32`, `gameplay-ux #33`, `context-engine #34`, `ai-pipeline #35`) 병렬 감사 + `verifier #36`의 `.venv` SDK 직접 인트로스펙션 및 코드 대조 교차 검증
- **감사 범위**:
  1. 각 프로바이더(Google Gemini / OpenRouter / LM Studio)별 기본 API 설정 및 생성–수정–소비–만료–소멸 전과정
  2. 2026년 12월 13일 기준 모델 불러오기(`list_models` / `fetch_models` / `capability_mapper`) 및 모델 프로필 저장
  3. 모델 프로필 및 API Key의 실제 런타임 소비 경로(`test_connection`, `fetch_models`, `VibeFill`, `ChatService`, `PostTurnAnalyzer`)
  4. "한번 세팅하면 끝까지 원활히 동작하는지" 프론트엔드–백엔드 End-to-End 라이프사이클 및 온보딩 경험

---

## 1. 사용자 `v1.3.2` Gemini 실패 & 스크린샷 3장 확정 근본 원인

### 1.1 왜 Gemini `모델 가져오기` 후 `"캐시된 모델이 없습니다"`에 고착되었는가? (`PROV-C01` · `PROV-C02`)
1. **직접 근본 원인 (`google-genai==1.75.0` SDK 필드명 불일치 — 100% 재현)**:
   - `.venv`의 `google-genai==1.75.0` (`google.genai.models._Model_from_mldev()`, `google.genai.types.Model.model_fields`)를 직접 인트로스펙션한 결과, Gemini REST API의 `supportedGenerationMethods`는 **`supported_actions: list[str] | None`** 필드로 매핑됩니다(`hasattr(types.Model(...), "supported_generation_methods") == False`).
   - 그러나 `src/chitchat/providers/gemini_provider.py:289` (`_model_to_dict`)은 구형 `google-generativeai` 속성명인 `getattr(model, "supported_generation_methods", None) or []`만 읽어 **항상 `[]`를 반환**합니다.
   - 직후 `gemini_provider.py:111-114` (`list_models`)가 `if "generateContent" in methods:`로 필터링하므로 **모든 실제 Gemini 모델이 100% 탈락(0건)**합니다. `src/chitchat/providers/capability_mapper.py:60` 역시 `supported_actions`를 읽지 않습니다.
2. **UI/서비스 증폭 체인 (스크린샷 2 → 스크린샷 3)**:
   - `[테스트]`(`gemini_provider.py:73-79`)는 필터 없이 `len(models)`만 세어 `"연결 성공. N개 모델 감지."`로 통과합니다.
   - 이어서 `[모델 가져오기]`를 클릭하면 `provider_service.py:254` (`fetch_models`)가 **0건이어도 예외 없이 `replace_for_provider(id_, [])` 후 HTTP `200 []`**로 성공 반환합니다.
   - `frontend/js/pages/providers.js:200-201`은 0건에도 **`"0개 모델을 가져왔습니다."` 초록색 `success` 토스트**를 띄웁니다.
   - 결과적으로 DB `model_cache`는 0건으로 비어 `새 모델 프로필 추가`(`frontend/js/pages/models.js:180`)에서 `"캐시된 모델이 없습니다 — 먼저 모델을 가져오세요"` 상태에 영구 고착됩니다.

### 1.2 왜 Gemini 모달에 회색으로 `http://localhost:1234/v1`이 표시되었는가? (`PROV-H10` · `PROV-M01`)
- `frontend/js/pages/providers.js:126-144`가 공급자 종류(`#pf-kind`) 변경 리스너 없이 3사 모두에 `Base URL (선택)` + placeholder `http://localhost:1234/v1` 및 `API Key (선택)` + placeholder `sk-...`를 고정 표시합니다.
- 반면 백엔드 `src/chitchat/security/provider_urls.py:28-31`은 Gemini에 공백(`"   "`)이나 공식 URL(`https://generativelanguage.googleapis.com`)을 포함해 **어떤 문자열이라도 넣으면 HTTP 422(`"Gemini는 custom base URL을 허용하지 않습니다."`)로 거부**합니다.

---

## 2. 3사 프로바이더 생명주기 · 소비 지점 · 온보딩 매트릭스

### 2.1 프로바이더별 생성 → 소비 → 만료 → 소멸 매트릭스

| 단계 | Google Gemini (`gemini`) | OpenRouter (`openrouter`) | LM Studio (`lm_studio`) | 주요 단절 / 위험 지점 |
|---|---|---|---|---|
| **기본 `base_url`** | `None` (고정, 문자열 입력 시 422) | `https://openrouter.ai/api/v1` (빈값 자동 보정) | `http://localhost:1234/v1` (빈값 자동 보정, loopback 한정) | Gemini 공백/공식 URL 422 거부(`provider_urls.py:29`), LM Studio `/v1` 누락 미보정(`:49`), OpenRouter 대소문자 구분 |
| **API Key 정책** | 필수여야 하나 생성 시 미검증(`None`/공백 허용) | 필수여야 하나 생성 시 미검증(`None`/공백 허용) | 불필요(`secret_ref=None` 강제, 로컬 토큰 불가) | `.strip()` 미적용(복붙 앞뒤 공백·개행 그대로 암호화 저장) |
| **생성/수정 (`POST/PUT /providers`)** | `secret_ref="chitchat:<id>"`, `enabled=1` 고정 | 동일 | `secret_ref=None`, `enabled=1` 고정 | `KeyStore` 손상 시 `get_key()` 선호출로 키 재입력 복구 데드락(`provider_service.py:92`), `enabled` 토글 불가 |
| **연결 테스트 (`POST /test`)** | `client.models.list()` (필터 없음) | `GET {base_url}/models` | `GET {base_url}/models` | `provider.enabled` 미검사, Gemini `client.close()` 미호출 누수 |
| **모델 캐시 (`POST /fetch-models`)** | `validate_connection()` + `list_models()` **이중 호출** → 0건 탈락 | 이중 호출 → 비채팅 모델 혼입 가능 | 이중 호출 → `/v1/models`만 조회(`8192`/`2048` 고정) | 0건 침묵 `200 []`, 실패 시 `health.message` 폐기 + **404 오분류**, `ProviderError` **500 누출**, 배치 중복 `model_id` **409 롤백** |
| **모델 프로필 (`POST/PUT /model-profiles`)** | `provider.enabled` + `model_cache` + **24h TTL** + `supported_parameters` + `max_output_tokens` 검증 | 동일 | 동일 | 24h 경과 시 단순 파라미터 수정도 422 차단, `ModelCacheResponse`에 `fetched_at`·`supported_parameters` 미노출 |
| **삭제 (`DELETE /providers/{id}`)** | `ModelProfile` 참조 시 409 → `KeyStore.delete_key` → `delete_provider_atomic` | 동일 | `KeyStore` 생략 → `delete_provider_atomic` | `KeyStore` 손상 시 삭제 500 데드락(`provider_service.py:146`), DB 전 키 선삭제 위험, `default_provider_id` 고아 잔존 |

### 2.2 런타임 API 소비 지점 매트릭스

| 소비 지점 | 호출 경로 | `prov.enabled` 검사 | `model_cache` 제약 적용 | `json_mode` 적용 | 리소스 정리 | 에러 표면화 |
|---|---|---|---|---|---|---|
| `test_connection` | `provider_service.py:161` | X | N/A | N/A | Gemini 누수 / HTTP 정상 | 구체 메시지(원시 예외 포함) |
| `fetch_models` | `provider_service.py:222` | X | 생성자 | N/A | Gemini 누수 / HTTP 정상 | 404/500 오분류 + 0건 200 성공 |
| `VibeFill` (Persona/Lore/World) | `vibe_fill_service.py:105, 259, 420` | **X** | **X** (`8192/4096`, `temp=0.7` 하드코딩) | **X** (JSON 필수인데 `False`) | Gemini 누수 / HTTP 정상 | **예외 클래스명만 반환** |
| `ChatService` 본 턴 | `chat_service.py:482-711` | **X** | O (단 `[]` 우회, Gemini penalty 오허용) | N/A | Gemini 누수+좀비 스레드 / HTTP 정상 | **`STREAM_FAILED` 단일 뭉개기** |
| `PostTurnAnalyzer` 2차 분석 | `post_turn_analyzer.py:440-553` | **X** | O (단 `2048` 고정 → Thinking 고갈) | O (`supports_json_mode` 연동) | Gemini 누수+좀비 스레드 / HTTP 정상 | `TurnResult(status="failed")` 격리 |

### 2.3 End-to-End 온보딩 마찰 표 ("한번 세팅하면 원활히 사용")

| 단계 | 사용자 행동 | 현재 마찰 및 막힘 지점 | 근거 위치 |
|---|---|---|---|
| **0. 진입** | 첫 실행 (`0` 세션·`0` 프로필) | 설정 패널 열면 1단계(`공급자`)가 아닌 5단계(`채팅 프로필`)가 열림. 빈 상태 바로가기 버튼 없음. | `store.js:7`, `index.html:34-53`, `chat_session.js:531` |
| **1. 공급자 추가** | `공급자` → `+ 새 공급자` | 종류별 동적 폼 없음. Gemini에 `http://localhost:1234/v1` placeholder 노출(입력 시 422), `API Key (선택)`/`sk-...` 혼란, 저장 후 테스트·가져오기 원클릭 유도 없음. | `providers.js:126-178`, `provider_urls.py:25-49` |
| **2. 테스트·가져오기** | `[테스트]` / `[모델 가져오기]` | 로딩 표시·중복 클릭 방어 없음. 0건 반환에도 초록 성공 토스트, 실패 시 404/500 뭉개기, 카드에 캐시 수/갱신 시각 미표시. | `providers.js:79-96, 189-205`, `provider_service.py:222-227` |
| **3. 모델 프로필** | `모델 설정` → `+ 새 모델 프로필` | 캐시 0건 시 인라인 새로고침 버튼 없음. 24시간 TTL 만료가 숨겨졌다가 제출 시 422. 수백 개 모델 검색 불가, Capability 미표시, raw JSON `{}` 입력 부담. | `models.js:136-248`, `providers.py:47-55`, `profile_service.py:426-447` |
| **4. Vibe Fill** | 페르소나/로어/월드 Vibe Fill | 모달 오픈 시 전 공급자 모델 직렬 N+1 조회. 기존 `ModelProfile` 미재사용, 모델 미준비 시 막다른 길. | `personas.js:353-458`, `lorebooks.js:350-459`, `worldbooks.js:400-530` |
| **5. 채팅 프로필** | `+ 새 채팅 프로필` | 비활성 AI 페르소나가 체크박스에 노출되어 선택 시 422. 빈 상태 바로가기 없음. | `chat_profiles.js:73-74, 165-185` |

---

## 3. 확정 결함 전체 카탈로그 (중복 통합 · 교차 검증 완료)

### 3.1 Critical (5건)

1. **`PROV-C01` Gemini `모델 가져오기` 100% 0건 탈락 (`supported_actions` vs `supported_generation_methods`)**
   - **위치**: `src/chitchat/providers/gemini_provider.py:110-115, 283-292`, `src/chitchat/providers/capability_mapper.py:59-68`
   - **원인**: `google-genai==1.75.0`의 `types.Model`은 `supported_actions`만 제공하나 `_model_to_dict()`와 `map_gemini_model()`이 존재하지 않는 `supported_generation_methods`만 읽어 모든 Gemini 모델이 필터링 탈락.
   - **수정 기준**: `_model_to_dict()`에서 `getattr(model, "supported_actions", None) or getattr(model, "supported_generation_methods", None) or []`로 추출하고 `thinking`, `max_temperature`도 함께 수집. `map_gemini_model()`도 `supported_actions` 우선 참조.

2. **`PROV-C02` `POST /providers/{id}/fetch-models` 0건 침묵 성공 · 이중 호출 · 실패 원인 404/500 오분류 + UI 로딩 부재**
   - **위치**: `src/chitchat/services/provider_service.py:222-260`, `src/chitchat/api/routes/providers.py:185-210`, `frontend/js/pages/providers.js:189-205`
   - **원인**: (1) `list_models()` 0건 시 `200 []` + UI 초록 성공 토스트, (2) `validate_connection()` + `list_models()`로 `/models` 2회 전량 호출, (3) 실패 시 `health.message` 폐기 후 `ValueError`→404, `ProviderApiError`/`ProviderConnectionError` 미포착→500, (4) 버튼 로딩·중복 클릭 방어 없음.
   - **수정 기준**: `fetch_models()`에서 중복 `validate_connection()` 제거(단일 `list_models()` 호출), `ProviderApiError`/`ProviderConnectionError`를 400/401/403/429/502 등으로 정확 매핑해 실제 사유 반환, 0건 시 경고/명확한 안내(예: LM Studio 모델 미로딩 안내), 프론트엔드 로딩 상태 및 버튼 비활성화 적용.

3. **`PROV-C03` Gemini 2.5 / 3.x Thinking 모델의 `max_output_tokens` 사고 토큰 고갈 및 `PostTurnAnalyzer` 2048 고정·`thinking_config` 부재**
   - **위치**: `src/chitchat/providers/gemini_provider.py:182-195, 213-218, 255-260`, `src/chitchat/services/post_turn_analyzer.py:496-518`, `src/chitchat/services/chat_service.py:561-565`, `src/chitchat/services/vibe_fill_service.py:158, 334, 502`
   - **원인**: Gemini 2.5/3.x Thinking 모델은 `max_output_tokens`를 `thoughts_token_count + candidates_token_count` 합산 상한으로 소비하는데 `thinking_config` 제어와 `thoughts_token_count` 수집이 없고 `PostTurnAnalyzer`가 2048 고정 → 사고 토큰 고갈로 빈 텍스트(`MAX_TOKENS`) 또는 절단 JSON 발생.
   - **수정 기준**: `GeminiProvider`에 `ThinkingConfig` 지원(`PostTurnAnalyzer`·구조화 JSON 분석 호출 시 `thinking_budget=0` 또는 Thinking 모델 출력 상한 4096+ 확보) 및 `usage["thoughts_token_count"]` 수집 추가.

4. **`PROV-C04` `GeminiProvider`의 `genai.Client` 매 요청 `close()` 누락(소켓 누수) · `HttpOptions(timeout=ms)` 미전달 · 동기 `to_thread` 좀비 스레드**
   - **위치**: `src/chitchat/providers/gemini_provider.py:47-50, 71-73, 102-104, 136-140, 160, 199-269`
   - **원인**: 매 호출마다 새 `genai.Client`를 만들면서 `HttpOptions(timeout=profile.timeout_seconds * 1000)`(ms 단위) 미전달 및 `close()` 미호출로 내부 `_httpx_client` 소켓 누수. `asyncio.to_thread()` 동기 호출로 타임아웃/WS 취소 시 스레드 블로킹 I/O가 중단되지 않음.
   - **수정 기준**: `google-genai 1.75.0` 네이티브 비동기 API(`client.aio.models.list`, `client.aio.models.generate_content_stream`, `client.aio.models.generate_content`) + `HttpOptions(timeout=profile.timeout_seconds * 1000)` + `try/finally: await client.aio.aclose()`(또는 `async with client.aio:`)로 전환.

5. **`PROV-C05` Windows(`os.name == "nt"`) `KeyStore._lock()` `msvcrt.locking` 파일 락 치명 결함**
   - **위치**: `src/chitchat/secrets/key_store.py:83-114`
   - **원인**: 대기 루프 밖 `open(lock_path, "w")`가 즉시 파일을 절단해 타 프로세스 잠금 시 `PermissionError` 즉시 크래시, 루프 내 `write("L")` 후 `msvcrt.locking(..., 1)`은 바이트 1, 2, 3...을 잠그고 `finally`는 `seek(0)` 후 바이트 0만 언락해 상호 배제 파손.
   - **수정 기준**: Windows에서 `"a+b"`(또는 존재 시 `"r+b"`, 부재 시 `"w+b"`)로 열어 절단 없이 최소 1바이트 확보 후 매 시도마다 `lock_file.seek(0)` → `msvcrt.locking(fileno, msvcrt.LK_NBLCK, 1)`, 해제 시 `lock_file.seek(0)` → `msvcrt.locking(fileno, msvcrt.LK_UNLCK, 1)`로 고정.

### 3.2 High (11건)

1. **`PROV-H01` `KeyStore` 손상 시 공급자 수정(키 재입력) 및 삭제 영구 데드락**: `provider_service.py:89-93, 144-148`, `routes/providers.py:149-161` — 롤백 백업용 `get_key()` 선호출에서 `KeyStoreError` 발생 시 키 재입력(422)과 삭제(500) 모두 차단. (`KeyStoreError` 시 `previous_key = None`으로 폴백하여 새 키 덮어쓰기 및 삭제 허용.)
2. **`PROV-H02` `capability_mapper.py` `None`/`0` 1건 전체 크래시 + Gemini `gemini-3-*` JSON 모드 오판 + 비채팅 모델 혼입**: `capability_mapper.py:26-35, 51-81, 99-141`, `gemini_provider.py:110-115, 139`, `openrouter_provider.py:135-139` — `display_name or model_id`, `<= 0` → `None` 정규화, `gemini-3-`/`gemini-flash-latest` JSON 모드 판정 수정, Gemini `*-image*`/`*-tts` 및 OpenRouter `output_modalities`에 `"text"` 없는 모델 제외, `top_provider.context_length` 폴백, `supported_parameters=[]` 안전 기본값, `get_model_capability()` `models/` 중복 제거.
3. **`PROV-H03` `ModelCacheRepository.replace_for_provider()` 배치 내 중복 `model_id` 시 409 전체 롤백**: `repositories.py:175-193` — 루프 내 `existing_by_model[row.model_id] = row` 갱신(또는 사전 dedup).
4. **`PROV-H04` `ModelCache` 24시간 TTL 만료·언로드 모델 고착 + `ModelCacheResponse` 메타 미노출 + 인라인 새로고침 부재**: `profile_service.py:426-447`, `routes/providers.py:47-55, 213-230`, `models.js:136-209` — `fetched_at`·`is_expired`·`supported_parameters`·`supports_json_mode`·`is_thinking` API 노출, 기존 프로필 파라미터 수정(`PUT`) 시 만료 차단 완화 또는 자동/원클릭 갱신, `models.js` 인라인 `[모델 새로고침]` 버튼 추가.
5. **`PROV-H05` Gemini 2.5/3.x `presence_penalty`/`frequency_penalty` 일괄 전송(400) + `APIError.code` 소실**: `capability_mapper.py:26-35, 76`, `gemini_provider.py:182-192, 271-275` — 기본 지원 파라미터에서 미지원 penalty 제거, `genai.errors.APIError` → `ProviderApiError(status_code=e.code, ...)` 변환으로 400 오버플로 재시도 및 상태코드 보존.
6. **`PROV-H06` OpenRouter / LM Studio SSE 미드-스트림 오류(`data["error"]`, `finish_reason == "error"`) 무음 무시 및 절단 응답 DB 커밋**: `openrouter_provider.py:260-283`, `lmstudio_provider.py:243-266` — SSE 청크 내 `error` 객체 및 `finish_reason == "error"`를 `ProviderApiError`/`ProviderStreamError`로 즉시 발생.
7. **`PROV-H07` `VibeFillService`가 `ModelCapability`·`prov.enabled`·`json_mode=True`·실제 오류 원인 전면 무시**: `vibe_fill_service.py:126-198, 285-374, 466-565` — `model_cache` 기반 `max_output_tokens` 클램핑, `supports_json_mode` 시 `json_mode=True`, `prov.enabled` 검사, 예외 사유 요약 전달.
8. **`PROV-H08` `ChatService` → WS 에러 뭉개기(401/402/404/429/400 전부 `STREAM_FAILED`) + API Key 필수/`.strip()` 검증 부재**: `chat_service.py:531-538, 702-711`, `routes/chat.py:986-1008`, `provider_service.py:94-104` — Gemini/OpenRouter 신규 생성 시 빈 API Key 차단 및 `api_key.strip()` 적용, `ProviderApiError` 상태코드별 세분화 WS 에러 메시지(인증 실패/크레딧 부족/요청 한도 초과/컨텍스트 초과/연결 실패).
9. **`PROV-H09` `ProviderProfileRow.enabled` 제어 불가 및 런타임 전 경로 `enabled` 검사 누락**: `routes/providers.py:27-34`, `provider_service.py:111, 166, 204`, `chat_service.py:526`, `post_turn_analyzer.py:442`, `vibe_fill_service.py:126` — `ProviderCreateRequest`/`UpdateRequest`에 `enabled: bool = True` 노출, UI 토글 추가, 모든 소비 경로에 `if not prov.enabled` 차단 적용.
10. **`PROV-H10` `providers.js` 공급자 종류별 동적 폼 안내 전무(스크린샷 1 `Base URL` 함정 + `API Key` 필수/불필요 혼란 + `timeout` `NaN`)**: `frontend/js/pages/providers.js:126-168` — `gemini`는 `Base URL` 숨김+공식 API 안내, `openrouter`는 공식 URL 읽기 전용, `lm_studio`는 `http://localhost:1234/v1` placeholder, `API Key` 필수/선택·형식 힌트 동적 전환, `#pf-timeout` `required` 및 저장 직후 자동 테스트·모델 가져오기 원클릭 동선 제공.
11. **`PROV-H11` `models.js` raw JSON `{}` 진입 장벽 + 300~500+개 모델 검색 불가 + VibeFill N+1 직렬 선로딩**: `models.js:80-91, 136-248`, `api.js:120-136`, `personas.js`/`lorebooks.js`/`worldbooks.js` — 선택 모델 Capability 배지 표시, 검색 필터 입력 추가, 지원 파라미터 기반 구조화 입력 폼(+고급 JSON 토글), VibeFill 모달 병렬 로드(`Promise.all`) 및 `ModelProfile` 빠른 선택 지원.

### 3.3 Medium (7건) 및 Low 요약
- **`PROV-M01`** (`provider_urls.py:25-49`): Gemini 공백/공식 URL 422 거부, LM Studio `/v1` 누락 미보정(404), OpenRouter 대소문자 구분.
- **`PROV-M02`** (`lmstudio_provider.py`, `provider_service.py:29-30, 96`): LM Studio 네이티브 `/api/v0/models`·`/api/v1/models`(`loaded_context_length`, `embeddings` 제외) 미활용 및 로컬 토큰 인증 미지원.
- **`PROV-M03`** (`post_turn_analyzer.py:474, 503-544`, `chat_service.py:589`): `PostTurnAnalyzer` `stream=True`·`finish_reason` 조기 break·`timeout=30` 고정, `ChatService` 빈 `supported_params=[]` 우회, OpenRouter/LM Studio reasoning `delta.reasoning` 침묵 구간.
- **`PROV-M04`** (`vibe_fill_service.py:178, 353, 493, 511-588`): World Fill 4청크 단일 요청 누적 타임아웃 및 부분 실패 시 선행 청크 폐기 + `validate_provider_base_url` 미검증.
- **`PROV-M05`** (`key_store.py:198-211, 253-267`, `provider_service.py:143-157`, `user_preferences.py:117-124`): `KeyStore` 예외 시 임시 파일 미정리, `delete_provider()` DB 삭제 전 키 선삭제, 공급자 삭제 시 `default_provider_id` 고아 잔존.
- **`PROV-M06`** (`index.html:34-53`, `store.js:7`, `providers.js`/`models.js`/`chat_profiles.js`): 설정 패널 기본 탭 역순(공급자 0건 시 `providers` 자동 진입 필요), 빈 상태 바로가기·공급자 카드 캐시 수/시각 표시·폼 중복 제출 방어·`signal?.aborted` 보강.
- **`PROV-M07`** (`repositories.py:158-196`, `models.py:69, 79, 94, 234`): `base_url` 변경/퇴역 모델 구 `model_cache` 영구 잔류(stale 플래그/정리 부재), `ModelProfileRow.provider_profile_id`·`ChatProfileRow.model_profile_id` FK 인덱스 부재.
- **Low**: OpenRouter/LM Studio 매 호출 `AsyncClient` 재생성, SSE 무공백 `data:{...}` 미지원, LM Studio `top_k`/`seed` 미전달, `test_connection()` 미존재 ID `provider_kind="gemini"` 하드코딩·원시 예외 노출, `ProviderCreateRequest.name` 공백 전용 허용, 모달 의존 로드 실패 무음 삼킴·단일 항목 자동 선택 부재·`chat.js:147` `'v1.2'` 하드코딩.

### 3.4 교차 검증 기각/정정 메모
- `#34 context-engine P3-M04` 전반부(`save_provider()` 수정 시 `created_at` 덮어씀) → **기각 (False Positive)**: SQLite 인메모리 DB 직접 재현 결과 `ProviderProfileRow` 생성 시 `created_at`을 미지정하므로 `session.merge()`가 기존 `created_at`을 보존함.

---

## 4. 기존 테스트 모킹 맹점 분석 (왜 409개 테스트가 놓쳤는가?)

1. `tests/test_model_list.py:47-64` & `tests/test_phase3_remediation.py:523`: 실제 `google.genai.types.Model` 대신 `MagicMock()`에 존재하지 않는 레거시 속성 `supported_generation_methods = ["generateContent"]`를 임의 부착해 `PROV-C01`을 은폐함.
2. `tests/test_provider_connection.py:74-84`: `client.models.list.return_value = [MagicMock(), MagicMock()]`만 반환해 `types.Model` 스키마·`HttpOptions(timeout=ms)`·`client.close()` 호출을 미검증.
3. `tests/test_provider_capability_mapper.py:23-31, 50-53`: 수기 dict에 없는 키(`supported_generation_methods`, `supported_response_mime_types`)를 주입해 통과시켰으며, `display_name=None`, `context_length=0`, `gemini-3-flash-preview`, `supported_actions` 케이스가 0건.
4. **필수 계약 테스트**: `google.genai.types.Model.model_validate(...)` / `_Model_from_mldev(...)`로 생성한 **실제 SDK 모델 객체** 기반 `GeminiProvider.list_models()` 테스트, `fetch_models()` 0건/401/500/중복 ID 테스트, `KeyStore` 손상 상태 재입력/삭제 복구 테스트, Windows `msvcrt.locking` 오프셋/절단 방지 테스트를 반드시 추가해야 함.

---

## 5. Verified Healthy (수정 중 보존할 불변조건)
- `delete_provider_atomic()` 단일 트랜잭션 참조 재검사 + `ModelCache`·`ProviderProfile` 원자 삭제(`repositories.py:1340-1361`) 및 전 계층 409 참조 보호.
- `provider_kind` 변경 차단(422) 및 `ProviderProfileRow` 수정 시 `created_at` 보존.
- `provider_urls.py`의 SSRF/Egress 기본 경계(OpenRouter 공식 HTTPS 고정, LM Studio loopback 전용 + credential/query/fragment 차단, `follow_redirects=False`).
- `google-genai==1.75.0`의 `part.thought` 본문 자동 제외 및 OpenRouter/LM Studio `async with httpx.AsyncClient` + `finally: await stream.aclose()` 정리.
- `api.js:8-27` `apiError()` 422 `details` 보존, `models.js:185-204` 편집 시 기존 저장 `model_id` fallback 보존, `#settings-panel` 개폐 중 배경 세션·WS 무중단 유지.

---

## 6. 동결된 수정 로드맵 (P0 → P1 → P2)

- **P0 — 즉시 복구 (`PROV-C01`, `PROV-C02`, `PROV-C05`, `PROV-H01`~`H03`, `PROV-H10`, `PROV-M01`)**
  1. `gemini_provider.py` & `capability_mapper.py`: `supported_actions` 우선 추출(+`thinking`/`max_temperature`), `gemini-3-*`/`latest` JSON 모드 판정, 비채팅(`*-image*`/`*-tts`) 필터, `display_name`/`context_length` `None`/`0` 안전 정규화, `models/` 이중 접두사 제거.
  2. `provider_service.py` & `routes/providers.py` & `repositories.py` & `key_store.py` & `provider_urls.py`: `fetch_models()` 단일 `list_models()` 호출, `ProviderApiError`/`ProviderConnectionError` HTTP 상태 매핑, 0건 경고/안내, `replace_for_provider()` 배치 내 중복 dedup, `api_key.strip()` + Gemini/OpenRouter 신규 생성 시 필수 키 검증, 손상 `KeyStore` 수정/삭제 데드락 해소, Windows `msvcrt.locking` `r+b`/`a+b`+`seek(0)` 수정, `provider_urls.py` Gemini 공백/공식 URL·LM Studio `/v1` 자동 보정·OpenRouter 대소문자 정규화.
  3. `providers.js`: 종류별 동적 폼(Gemini `Base URL` 숨김+안내, OpenRouter 공식 URL 읽기 전용, LM Studio `http://localhost:1234/v1`, `API Key` 필수/선택 동적 표시, `#pf-timeout` `required`), `[테스트]`/`[모델 가져오기]` 로딩·중복 클릭 차단·0건 경고, 공급자 생성 직후 원클릭 `연결 테스트 및 모델 가져오기` 동선.
- **P1 — 런타임 완결성 (`PROV-C03`, `PROV-C04`, `PROV-H05`~`H09`, `PROV-M02`~`M05`)**
  4. `gemini_provider.py`: 네이티브 `client.aio.models.*` + `HttpOptions(timeout=timeout_seconds*1000)` + `await client.aio.aclose()` 전환, `genai.errors.APIError`→`ProviderApiError(status_code=e.code)`, `ThinkingConfig` 지원(`PostTurnAnalyzer` `thinking_budget=0` 또는 출력 상한 4096+, `thoughts_token_count` 수집), 미지원 penalty 제거.
  5. OpenRouter 비채팅(`output_modalities`) 필터·`top_provider.context_length` 폴백·SSE 미드-스트림 `error` 예외 처리; LM Studio `/api/v0/models` 우선 조회(실제 컨텍스트·임베딩 제외, `/v1/models` 폴백) 및 로컬 토큰 인증 허용; `VibeFillService` `model_cache` 클램핑·`json_mode=True`·실제 사유 전달; `ChatService`→WS 에러 세분화(401/402/429/400/연결실패); `Provider.enabled` API/UI 토글 및 전 소비 경로 차단; `delete_provider()` DB 선삭제→KeyStore 후정리 + `default_provider_id` 정리 + `KeyStore` 임시 파일 정리.
- **P2 — "한번 세팅" 온보딩 완성도 (`PROV-H04`, `PROV-H11`, `PROV-M06`, `PROV-M07`, `Low`)**
  6. `ModelCacheResponse`에 `fetched_at`·`is_expired`·`supported_parameters`·`supports_json_mode`·`is_thinking` 노출; `models.js` 인라인 `[모델 새로고침]`·24시간 TTL 수정 허용/원클릭 갱신·모델 검색 피커·지원 파라미터 기반 폼 UI(+고급 JSON 토글); 공급자 0건 시 설정 패널 첫 탭 `providers` 자동 진입, 빈 상태 바로가기, VibeFill 병렬 로드(`Promise.all`) 및 `ModelProfile` 빠른 선택, 공급자 카드 캐시 수/갱신 시각 표시, `ModelProfile`/`ChatProfile` FK 인덱스 보강.
