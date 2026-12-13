# implementation_summary.md

## 문서 메타

- 문서 버전: `v1.1.3`
- 상위 문서: `spec.md v1.1.3`
- 목적: 구현자가 이 문서를 읽고 첫 코드를 열었을 때, 어디서 시작하고 어떤 순서로 무엇을 만들지 바로 판단할 수 있어야 한다.

---

## 1. 전체 런타임 흐름

```txt
main.py
  → create_app()  (FastAPI)
  → run_migrations(db_path)  (Alembic 프로그래밍 방식, sqlite3 stdlib)
  → create_db_engine(db_path)  (SQLAlchemy 2.0)
  → RepositoryRegistry(session_factory)
  → ProviderRegistry()  (Gemini/OpenRouter/LMStudio adapter)
  → ServiceRegistry:
      - ProviderService, PromptService, ChatService(+DynamicStateEngine), VibeFillService
  → app.state에 모든 서비스 등록
  → StaticFiles 마운트 (frontend/)
  → uvicorn.run(app)
```

종료 흐름:

```txt
SIGINT / SIGTERM
  → FastAPI lifespan shutdown
  → DB engine dispose
  → 서버 종료
```

---

## 2. 시스템 분해표

| 시스템 | 계층 | 책임 | 의존 |
|---|---|---|---|
| Config | config/ | OS별 app data 경로, Settings/UserPreferences 로딩 | pydantic-settings |
| Database | db/ | SQLAlchemy ORM 모델, Repository CRUD, Alembic 마이그레이션 | SQLAlchemy, Alembic |
| Domain | domain/ | 타입 계약, ID 생성, 프롬프트 조립, VibeSmith 페르소나, 동적 상태 | pydantic |
| Providers | providers/ | ChatProvider Protocol 구현 3종, CapabilityMapper | httpx, google-genai |
| Secrets | secrets/ | 로컬 암호화 저장소, secret_ref 기반 CRUD | cryptography |
| Services | services/ | 유스케이스 오케스트레이션: Chat, VibeFill, DynamicState, Prompt | repositories, domain |
| API | api/ | FastAPI 라우터, WebSocket 스트리밍, REST CRUD | FastAPI, services |
| Frontend | frontend/ | HTML/CSS/JS SPA, Neo-Brutal 디자인, WebSocket 클라이언트 | Vanilla JS |

---

## 3. 경계 계약 요약

### 3.1 Provider 경계

```python
# spec.md §8.1에서 동결
class ChatProvider(Protocol):
    provider_kind: ProviderKind
    async def validate_connection(self, profile: ProviderProfileData) -> ProviderHealth: ...
    async def list_models(self, profile: ProviderProfileData) -> list[ModelCapability]: ...
    async def get_model_capability(self, profile: ProviderProfileData, model_id: str) -> ModelCapability: ...
    async def stream_chat(self, profile: ProviderProfileData, request: ChatCompletionRequest) -> AsyncIterator[ChatStreamChunk]: ...
```

### 3.2 Service → Repository 경계

```python
# 모든 Repository는 동일 패턴을 따름
class BaseRepository(Generic[T]):
    def get_by_id(self, id: str) -> T | None: ...
    def get_all(self) -> list[T]: ...
    def upsert(self, item: T) -> T: ...
    def delete_by_id(self, id: str) -> bool: ...
```

### 3.3 API → Service 경계 (v1.0.0)

- FastAPI 라우터는 `request.app.state`를 통해 서비스에 접근한다.
- 라우터는 Provider/Repository를 직접 import하지 않는다 (Service를 통해서만 접근).
- WebSocket 엔드포인트는 ChatService.start_stream()을 호출하여 실시간 스트리밍을 수행한다.

### 3.4 Frontend → API 경계 (v1.1.1)

- 프론트엔드는 `api.js` 유틸리티를 통해 REST API와 WebSocket을 사용한다.
- `app.js` 단일 진입점에서 모든 페이지 모듈을 `import`하고, SPA 라우팅을 처리한다.
- 모든 API 호출은 `fetch()` 기반이며, 스트리밍은 WebSocket을 사용한다.
- **이벤트 바인딩**: 인라인 `onclick` 금지. `data-action` + `addEventListener` 이벤트 위임 필수.
- **상태 관리**: `store.js` StateStore 싱글톤 — `getState()`/`setState()`/`subscribe()` API로만 상태 관리.

---

## 4. 파일 책임표

### 4.1 config/

| 파일 | 책임 |
|---|---|
| `paths.py` | OS별 app data 디렉토리 결정, `ensure_app_dirs()` |
| `settings.py` | `AppSettings(BaseSettings)`: DB 경로, 로그 레벨, 기본 타임아웃 |
| `user_preferences.py` | `UserPreferences`: 테마, 폰트 크기, 스트리밍 설정, 기본 Provider ID, JSON 파일 영속화 |

### 4.2 db/

| 파일 | 책임 |
|---|---|
| `engine.py` | `create_engine()` 팩토리, session maker |
| `models.py` | SQLAlchemy ORM 모델: `ProviderProfileRow`, `ModelCacheRow`, `ModelProfileRow`, `UserPersonaRow`, `AIPersonaRow`, `LorebookRow`, `LoreEntryRow`, `WorldbookRow`, `WorldEntryRow`, `ChatProfileRow`, `ChatSessionRow`, `ChatMessageRow` |
| `repositories.py` | `RepositoryRegistry`: 테이블별 Repository 인스턴스 관리 |
| `migrations.py` | Alembic 프로그래밍 방식 마이그레이션 실행 |

### 4.3 domain/

| 파일 | 책임 |
|---|---|
| `ids.py` | `new_id(prefix)`: ULID 기반 정렬 가능 ID 생성 |
| `profiles.py` | Pydantic 프로필 타입: `ProviderProfileData`, `ModelProfileData`, `UserPersonaData`, `AIPersonaData`, `LorebookData`, `LoreEntryData`, `WorldbookData`, `WorldEntryData`, `ChatProfileData` |
| `provider_contracts.py` | Provider 통신 타입: `ChatProvider`, `ProviderHealth`, `ModelCapability`, `ModelGenerationSettings`, `ChatCompletionRequest`, `ChatCompletionMessage`, `ChatStreamChunk` |
| `prompt_blocks.py` | `PromptBlock`, `AssembledPrompt`, `PromptOrderItem` 타입 정의 |
| `prompt_assembler.py` | `assemble_prompt()`: PromptOrder에 따라 블록 조합, 토큰 예측, 히스토리 잘라내기 |
| `lorebook_matcher.py` | `match_lore_entries()`: 최근 8개 메시지 키워드 매칭, 우선순위 정렬, 토큰 예산 제한 |
| `chat_session.py` | `ChatSessionData`, `ChatMessageData` 타입, 상태 전이 검증 함수 |
| `vibe_fill.py` | strict 10-section Persona와 bounded Lore/World draft 파싱 |

### 4.4 providers/

| 파일 | 책임 |
|---|---|
| `base.py` | `ChatProvider` Protocol re-export, 공통 에러 타입 |
| `registry.py` | `ProviderRegistry`: provider_kind → adapter 매핑 |
| `gemini_provider.py` | `GeminiProvider`: google-genai로 모델 목록/스트리밍 |
| `openrouter_provider.py` | `OpenRouterProvider`: httpx로 OpenRouter API 호출 |
| `lmstudio_provider.py` | `LMStudioProvider`: httpx로 /v1/models, /v1/chat/completions |
| `capability_mapper.py` | Provider별 raw 응답 → `ModelCapability` 정규화 |

### 4.5 secrets/

| 파일 | 책임 |
|---|---|
| `key_store.py` | `KeyStore`: 로컬 암호화 저장소 get/set/delete, secret_ref = `chitchat:{provider_profile_id}` |

### 4.6 services/

| 파일 | 책임 |
|---|---|
| `provider_service.py` | Provider CRUD, 연결 테스트, 모델 목록 패치, model_cache 갱신 |
| `profile_service.py` | UserPersona/AIPersona/Lorebook/Worldbook/ModelProfile/ChatProfile CRUD, PromptOrder 갱신 |
| `prompt_service.py` | 프롬프트 조립 오케스트레이션, PromptSnapshot 생성 |
| `chat_service.py` | ChatSession CRUD, 상태 전이, 스트리밍 실행/취소, 메시지 저장 |
| `vibe_fill_service.py` | Vibe Fill (AI Persona, Lorebook, Worldbook) 연쇄 생성, 청크 분할 LLM 호출 및 진행률 콜백 관리 |

### 4.7 frontend/ (v1.0.0 이후 — PySide6 ui/ 대체)

| 파일 | 책임 |
|---|---|
| `index.html` | SPA 루트 HTML, 사이드바 + 메인 컨테이너 레이아웃 |
| `index.css` | Neo-Brutal 디자인 토큰, CSS 변수 기반 테마 |
| `js/app.js` | 단일 진입점, SPA 라우터, `navigateTo()` |
| `js/api.js` | REST API 유틸리티 (`apiGet`, `apiPost`, `apiPut`, `apiDelete`), `showToast()`, `escapeHtml()` |
| `js/store.js` | StateStore 싱글톤 — Pub-Sub 패턴 중앙 상태 관리 |
| `js/pages/chat.js` | 채팅 오케스트레이터 (레이아웃 + 이벤트 바인딩) |
| `js/pages/chat_session.js` | 세션 CRUD, 세션 생성 모달 |
| `js/pages/chat_composer.js` | WebSocket 스트리밍, 메시지 전송/수신, Inspector |
| `js/pages/chat_utils.js` | 공용 유틸리티 (`renderMessageBubble`) — 순환 import 방지 |
| `js/pages/providers.js` | Provider CRUD + 연결 테스트 |
| `js/pages/models.js` | ModelProfile CRUD |
| `js/pages/personas.js` | VibeFill strict draft 생성 + 명시적 승인 + 10-section 편집 |
| `js/pages/lorebooks.js` | Lorebook + LoreEntry CRUD + AI Vibe Fill |
| `js/pages/worldbooks.js` | Worldbook + WorldEntry CRUD + AI Vibe Fill |
| `js/pages/chat_profiles.js` | ChatProfile 다중 선택 조합 |
| `js/pages/prompt_order.js` | 프롬프트 블록 순서 편집 |
| `js/pages/settings.js` | 4섹션 설정 (언어, 표시, 일반, 데이터 관리) |

### 4.8 tests/

| 파일 | 검증 대상 |
|---|---|
| `test_prompt_assembler.py` | PromptOrder 순서, 블록 활성화/비활성화, 토큰 예측 |
| `test_lorebook_matcher.py` | 키워드 매칭, 대소문자 무시, 우선순위, 토큰 예산 |
| `test_provider_capability_mapper.py` | Gemini/OpenRouter/LMStudio raw → ModelCapability 변환 |
| `test_profile_validation.py` | Pydantic 모델 유효성 검증 경계값 |
| `test_secret_storage_policy.py` | 로컬 암호화 저장소 동작, DB와 저장소 파일에 평문 없음 검증 |

---

## 5. 알고리즘 메모

### 5.1 토큰 추정

```python
def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)
```

- 문자 4개당 1 토큰으로 근사한다.
- 빈 문자열은 최소 1을 반환한다.
- 이 공식은 정밀한 tokenizer를 대체하는 MVP 수준이다.

### 5.2 로어북 매칭

1. 최근 8개 메시지 + 현재 입력을 하나의 scan_text로 합친다.
2. casefold 정규화한다.
3. 모든 활성 lorebook의 활성 entry를 순회한다.
4. activation_key 중 하나라도 scan_text에 포함되면 후보에 추가한다.
5. 후보를 `(-priority, title.casefold(), id)` 기준으로 정렬한다.
6. 최대 12개, 최대 3000 토큰까지 선택한다.

### 5.3 컨텍스트 예산

1. `available = context_window_tokens - max_output_tokens` (최소 1024 보장)
2. system, persona, world, lore, current message 블록을 먼저 삽입한다.
3. 남은 예산으로 chat_history를 최신 → 과거 순으로 채운다.
4. 삽입되지 못한 메시지 ID를 `truncated_history_message_ids`로 기록한다.

### 5.4 ID 생성

```python
def new_id(prefix: str) -> str:
    return f"{prefix}{generate_ulid_lower()}"
```

- prefix는 반드시 언더스코어로 끝난다: `cp_`, `prov_`, `le_` 등.
- ULID는 시간 순 정렬이 가능하다.

### 5.5 Vibe Fill (AI Generation) 알고리즘 (v0.2.0)

**Phase 1 (Persona)**: 바이브 문자열 → strict versioned 10-section draft → 사용자 검토/승인 → canonical AIPersona와 runtime policy 투영.
**Phase 2 (Lorebook)**: 바이브 + Persona → `LORE_FILL_SYSTEM_PROMPT` 주입 → JSON 배열 파싱 → 중복 키/제목 검증 → 임시 목록 생성 → UI에서 체크 항목만 Append DB.
**Phase 3 (Worldbook)**: 바이브 + Persona(2) + Lorebook(2) → 10개 카테고리(역사, 지리 등)를 4그룹(청크)으로 분할 → `WORLD_FILL_SYSTEM_PROMPT`에 이전 청크의 생성 제목 목록 주입 → 연쇄 호출 → 응답 병합 → UI에서 선택 Append.

---

## 6. 동결된 공식 요약

| 공식 | 값 | 출처 |
|---|---|---|
| 토큰 추정 | `max(1, (len(text) + 3) // 4)` | spec.md §12.5 |
| 로어북 스캔 메시지 수 | `8` | spec.md §12.1 |
| 로어북 최대 매칭 entry 수 | `12` | spec.md §12.1 |
| 로어북 최대 삽입 토큰 | `3000` | spec.md §12.1 |
| 월드북 최대 삽입 토큰 | `5000` | spec.md §12.1 |
| 히스토리 예약 출력 토큰 | `1024` | spec.md §12.1 |
| 프롬프트 프리뷰 최대 문자 | `24000` | spec.md §12.1 |
| 토큰 예산 경고 | `80%` | designs.md §9.8 |
| 토큰 예산 에러 | `95%` | designs.md §9.8 |
| LM Studio 기본 context | `8192` | spec.md §10.3 |
| LM Studio 기본 output | `2048` | spec.md §10.3 |

---

## 7. MVP 최소 범위 (첫 플레이어블)

MVP는 다음 경로가 한 번이라도 완주되면 달성이다:

```txt
Provider 등록 → Key 저장 → 연결 테스트 → 모델 패치
→ ModelProfile 저장 → UserPersona 저장 → AIPersona 저장
→ ChatProfile 저장 → New Chat → Send → 스트리밍 응답 수신 → Stop → Show Prompt
```

MVP에서 반드시 동작해야 하는 것:

1. 3종 Provider 등록/연결 테스트/모델 패치
2. ModelProfile에서 capability 기반 파라미터 필터링
3. UserPersona, AIPersona, Lorebook, Worldbook CRUD
4. ChatProfile 조합 및 저장
5. PromptOrder 재정렬 및 저장
6. 프롬프트 조립 및 Inspector 표시
7. 스트리밍 채팅 Send/Stop
8. 프롬프트 스냅샷 저장 및 조회
9. PyInstaller one-folder 빌드

---

## 8. 구현 순서 권장

```txt
Phase 0: 문서 + 스캐폴딩                    ✅ 완료
Phase 1: Config, DB, Secret 저장소 기반      ✅ 완료
Phase 2: Provider Adapter + Capability Mapper ✅ 완료
Phase 3: Profile CRUD + UI 기본 화면         ✅ 완료
Phase 4: Prompt Assembly + Lore Matching     ✅ 완료
Phase 5: Chat Streaming + Inspector          ✅ 완료
Phase 6: 패키징 + 수용 테스트                ✅ 완료
정합성 감사 Remediation                       ✅ 완료 (7 버그 수정)
MVP Hardening                                  ✅ 완료 (#1~#6 전체 조치)
v0.1.1 UI 개선                                 ✅ 완료 (태그 선택, placeholder)
v0.1.2 전수조사 감사                           ✅ 완료 (스트리밍 실시간, 프로필 선택 등)
v0.1.3 잔여 감사 수정                          ✅ 완료 (아래 §8.1 참조)
v0.2.0 Vibe Fill Phase 1 (Persona)             ✅ 완료 (14필드 확장)
v0.2.0 Vibe Fill Phase 2 (Lorebook)            ✅ 완료 (복수 엔트리)
v0.2.0 Vibe Fill Phase 3 (Worldbook)           ✅ 완료 (청크 연쇄)
v0.3.0 i18n + 설정 시스템                       ✅ 완료 (357키 × 5개 언어)
v1.1.2 6차 감사 및 보안 강화 Remediation         ✅ 완료 (CORS 제한, Pydantic 검증, Inspector 버그)
```

각 Phase 완료 조건은 `audit_roadmap.md`에서 정의한다.

### 8.1 잔여 작업 목록 — v1.0.0 완료 현황

| 우선순위 | 항목 | 관련 문서 | 상태 |
|:---:|---|---|:---:|
| 🔴 높음 | PromptOrderPage 신규 구현 | spec §12.2, designs §10.9, DD-05 | ✅ 완료 |
| 🔴 높음 | SC-06a: ModelProfilePage 도메인 모델 매개변수 정합성 검증 | spec §11.1, designs §10.3, DD-13 | ✅ 완료 |
| 🔴 높음 | SC-06b: ModelProfilePage 미지원 파라미터 UI 동적 숨김 | spec §11.1, designs §10.3, DD-13, DD-27 | 🟡 v2 로드맵 이연 |
| 🟡 중간 | PromptSnapshot 구조 보완 | spec §12.6, designs §9.9 | ✅ 완료 |
| 🟡 중간 | Provider Setup State 시각화 | spec §13.1, designs §10.2 | ✅ 완료 |
| 🟡 중간 | ModelProfile Save 검증 강화 | spec §11.2, designs §10.3, DD-13 | ✅ 완료 |
| 🟡 중간 | 프롬프트 Inspector 패널 | spec §12.6, DD-05 | ✅ v1.0.0 완료 |
| 🟡 중간 | 데이터 무결성 검증 (7개 엔티티 삭제 참조 검사) | DD-12 | ✅ v1.0.0 완료 |
| 🟡 중간 | 설정 페이지 고도화 (DD-12 4섹션) | DD-12 | ✅ v1.0.0 완료 |
| 🟡 중간 | 토스트 알림 시스템 (alert 제거) | designs §5 | ✅ v1.0.0 완료 |
| ⚪ 낮음 | chat.js 모듈 분리 (DD-11 재평가) | DD-11 | ✅ v1.0.0 완료 |
| ⚪ 낮음 | 다크/라이트 테마 전환 | DD-12 | ✅ v1.0.0 완료 |

---

## 9. 유지보수 규칙

1. Provider 추가 시 `ChatProvider` Protocol을 구현하고 `ProviderRegistry`에 등록한다. Service/UI는 수정하지 않는다.
2. 새 PromptBlockKind 추가 시 `PromptBlockKind` Literal, `prompt_assembler.py`, `designs.md` PromptOrder 섹션을 동시에 갱신한다.
3. DB 스키마 변경 시: (a) v0.2.0부터 `create_all()` 대신 Alembic 단독 정책을 사용한다. (b) 스키마 변경이 필요하면 `alembic revision --autogenerate`로 새 리비전을 생성한다. (c) `run_migrations()`가 앱 시작 시 자동으로 호출되어 신규/기존/partial DB를 모두 처리한다.
4. 디자인 토큰 변경 시 `ui/theme.py`만 수정한다. 개별 위젯 파일에 하드코딩된 색상은 금지.
5. `spec.md`와 구현 코드가 충돌하면 코드 생성을 멈추고 문서를 먼저 갱신한다.

---

## 10. v1.0.0 프로필 관리 인프라

### 10.1 REST API 엔드포인트 현황

| 라우트 파일 | 대상 엔티티 | 엔드포인트 수 | 상태 |
|---|---|:---:|:---:|
| `api/routes/providers.py` | ProviderProfile | 6 | ✅ |
| `api/routes/personas.py` | AIPersona (VibeFill + PUT) | 5 | ✅ |
| `api/routes/profiles.py` | ModelProfile | 4 | ✅ |
| `api/routes/profiles.py` | ChatProfile | 4 | ✅ |
| `api/routes/profiles.py` | Lorebook + LoreEntry + VibeFill | 7 | ✅ |
| `api/routes/profiles.py` | Worldbook + WorldEntry + VibeFill | 7 | ✅ |
| `api/routes/profiles.py` | UserPersona | 3 | ✅ |
| `api/routes/chat.py` | ChatSession + WebSocket + Inspector | 6 | ✅ |
| `api/routes/settings.py` | UserPreferences | 3 | ✅ |
| `api/routes/health.py` | Health | 1 | ✅ |

### 10.2 프론트엔드 페이지 현황 (v1.1.1)

| 페이지/모듈 | 파일 | 주요 기능 | 상태 |
|---|---|---|:---:|
| 채팅 오케스트레이터 | `chat.js` | 3컬럼 레이아웃, 이벤트 바인딩, 하위 모듈 위임 | ✅ |
| 채팅 세션 | `chat_session.js` | 세션 CRUD, 세션 생성 모달 | ✅ |
| 채팅 컴포저 | `chat_composer.js` | WebSocket 스트리밍, 메시지 전송, 프롬프트 Inspector | ✅ |
| 채팅 유틸 | `chat_utils.js` | `renderMessageBubble` — 순환 import 방지용 분리 모듈 | ✅ |
| 공급자 | `providers.js` | CRUD, 연결 테스트, 모델 캐시, 이벤트 위임 | ✅ |
| 모델 설정 | `models.js` | ModelProfile CRUD, Provider 연동 모델 선택, 이벤트 위임 | ✅ |
| 페르소나 | `personas.js` | VibeFill draft 승인 + 10-section 접이식 편집 + JSON 토글 | ✅ |
| 로어북 | `lorebooks.js` | CRUD + LoreEntry 관리 + AI Vibe Fill + 이벤트 위임 | ✅ |
| 월드북 | `worldbooks.js` | CRUD + WorldEntry 관리 + AI Vibe Fill + 이벤트 위임 | ✅ |
| 채팅 프로필 | `chat_profiles.js` | 다중 선택 조합, 이벤트 위임 | ✅ |
| 프롬프트 순서 | `prompt_order.js` | 블록 순서 편집, 이벤트 위임 | ✅ |
| 설정 | `settings.js` | 4섹션 (언어, 표시, 일반, 데이터 관리), 설정 초기화 | ✅ |
| 상태 관리 | `store.js` | StateStore 싱글톤 — Pub-Sub 패턴 (`getState`/`setState`/`subscribe`) | ✅ |
| API 유틸 | `api.js` | REST 래퍼, `showToast()`, `escapeHtml()` | ✅ |
| 앱 진입점 | `app.js` | SPA 라우터, 모듈 import, `navigateTo()` | ✅ |

---

## 11. v1.1.2 6차 감사 및 보안 강화 조치 요약

v1.1.2 6차 기술 감사 및 보안 강화 작업을 통해 시스템 안전성과 예외 처리 신뢰성을 비약적으로 높였습니다.

### 11.1 CORS 자체 Origin Allowlist 격리 (SEC-F001)
- `app.py`에서 `CORSMiddleware` allow_origins 목록을 자체 로컬 Origin인 `["http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1", "http://localhost"]`로 극도로 좁히는 샌드박싱 제한을 적용하였습니다. 이를 통해 웹 브라우저 환경에서의 CSRF 공격에 노출될 잠재적 결함을 차단하여 비허용 Origin에 대한 응답 노출을 제한하였습니다.

### 11.2 Model Profile Pydantic Validation 및 422 반환 (DBG-F001)
- `api/routes/profiles.py`의 `ModelProfileCreateRequest` 내 `settings_json` 필드에 대해 Pydantic `@field_validator`를 탑재하여 JSON 파싱 성공 여부와 백엔드의 `ModelGenerationSettings` 스키마와의 100% 동치 검증을 강제하였습니다. 검증 실패 시 API 레벨에서 즉각 422 Unprocessable Entity 에러를 안전하게 반환하게 되어 데이터베이스 오염을 전적으로 방지합니다.

### 11.3 Prompt Inspector currentSessionId 예외 강건화
- 프론트엔드 `chat_composer.js`의 `showPromptSnapshot` 함수 내에 세션 ID 참조 유무를 확실하게 판정하고(`getState('currentSessionId')`), 없을 시에는 `showToast`를 사용하여 부드러운 경고 메세지 발신 후 조기 탈출하도록 코드를 강화하여, 브라우저 콘솔 ReferenceError 런타임 크래시를 전격 해소하였습니다.

### 11.4 CORS allowlist 차단 및 허용 검증 자동 테스트 및 격리 Mock App 설계 (SEC-F001 / DBG-F004)
- `tests/test_cors.py` 파일에 FastAPI `TestClient` 기반의 CORS 전용 검증 스위트를 구축하였습니다. 기존 `create_app()` 구동으로 인한 lifespan 컨텍스트 로딩(SQLite 마이그레이션 및 Secret 저장소 초기화)이 headless CI 환경에서 무거운 인프라 의존성을 유발하는 결함을 해결하기 위해, 실제 앱과 100% 동일한 `CORSMiddleware` 설정만을 장착한 Minimal Mock FastAPI 앱을 사용하여 회귀 테스트를 격리 설계하였습니다. 허용 로컬 Origin(`localhost:8000` 등)에서의 OPTIONS preflight 및 일반 API 요청 수용 여부와 비허용 외부 악성 Origin(`http://evil.example.com` 등)에서의 요청이 브라우저에서 Access-Control-Allow-Origin 헤더 누락으로 차단되는 상태를 어떠한 인프라 의존성(DB, Secret 저장소 등)도 없이 단 0.1초 만에 검증하는 초고속 회귀 테스트 게이트를 구축하였습니다.

### 11.5 ModelProfile settings_json 알 수 없는 키 차단 강건화 (DBG-F001)
- `ModelGenerationSettings` 클래스에 Pydantic의 `model_config = ConfigDict(extra="forbid")` 설정을 강력히 적용하여, 8대 표준 파라미터 외의 알 수 없는 임의의 키가 settings_json에 유입되는 것을 API 레이어에서 422 상태 코드로 원천 거부하도록 하드닝을 완료하였습니다. 또한 `tests/test_profile_validation.py`에 `test_extra_fields_forbidden` 테스트 케이스를 신규 탑재하여 이 동작을 엄격히 단언합니다.

### 11.6 spec.md 및 designs.md UI 숨김 현재형 명세 모순 해결 (IMP-F001)
- 미지원 파라미터 UI 숨김 기능(SC-06b)의 v2 로드맵 이연 결정에 맞추어, `spec.md:904` 및 `designs.md:1245` UI 인수 검증 내에 명시되어 있던 현재형 필수 명세를 "v2 로드맵 이연"으로 완벽히 보강 및 동기화하여 문서 간 정합성을 최종 동기화하였습니다.

### 11.7 e2e 수용 테스트 SC-06 도메인 capability 정교화 (IMP-F001)
- `tests/test_e2e_acceptance.py` 내의 `TestSC06_ParameterHiding` 클래스명과 한글 주석에 잔존하던 "UI 숨김"이라는 명세를 v2 로드맵 이연 명세에 맞추어 도메인 capability 스펙 준수를 단언하는 `TestSC06_DomainCapability`로 개정하였습니다. 이를 통해 도메인 모델(`ModelCapability`)이 매개변수의 supported_parameters 여부를 정확히 필터링하고 식별하는지를 단언하는 구조로 정교화하여 모호성을 완벽하게 해소하였습니다.

---

## 12. v1.2.0 Turn 8 remediation 완료

> 상태: **기능 구현 및 Turn 8 literal checklist 완료, 전체 audit gate HOLD**. 최신 계약은 spec.md §19.2.8과 DD-34다. `docs/audit/audit_report_9.md`는 coder remediation evidence이며, 2026-08-29 기준 독립 report 10은 기능 finding을 Verified로 유지하되 FIN-F019/XPF-F003 문서 provenance 복구 전까지 HOLD로 판정했다. 이후 판정은 `docs/audit/`의 더 높은 번호 독립 read-only 보고서가 대체한다.

### 12.8 Multi-audit Turn 2 remediation

- 상태: coder verification 완료, 새 numbered independent audit 대기.
- strict Persona/Lore/World draft와 승인 batch, capability/reference validation, closed Provider/WS completion, grounded post-turn, identity/migration/delete 경계를 구현했다.
- all-character/facts/hooks/status UI, UserPersona, pre/post payload inspector, compact drawer, keyboard/ARIA/DOM safety를 구현했다.
- 증거: `docs/remediation/turn2_remediation_evidence.md` — 294 tests, build, packaged DB, Chrome/CDP.

### 12.9 Independent Turn 3 residual remediation

- nested Persona schema, active bounded Vibe references, atomic cache swap을 적용했다.
- cleanup deadline, monitored WS sender, symmetric grounding/name mapping과 shared failed attribution을 적용했다.
- compact Settings/reconnect를 적용했다. 당시 공용 dialog/property-only control 완료 표기는 coder claim이었으며 Turn 4 독립 감사에서 focus remove 경로와 ARIA/dataset sink가 반증됐다.
- fresh hash-locked venv에서 303 tests와 build를 통과했다.
- coder evidence: `docs/remediation/turn3_remediation_evidence.md`; 독립 판정은 `docs/multi_audit/4/final_audit_report_4.md`의 HOLD다.

### 12.10 Turn 4 residual remediation

- 상태: coder remediation과 fresh locked verification 완료, Turn 5 독립 재감사 전까지 HOLD.
- 범위: dynamic-map item bounds, typed Scene evidence, 모든 dialog close focus, whole-frontend attribute sink, stable reference 422/WS error.
- 계약: spec §19.3.2 및 DD-37. 실행 증거는 `docs/remediation/turn4_remediation_evidence.md`에 누적한다.

### 12.11 Turn 5 residual remediation

- 상태: coder remediation과 fresh locked verification 완료, Turn 6 독립 재감사 전까지 HOLD.
- Scene evidence는 text target 직접 결합, canonical character name, 코드 소유 flag alias/state mapping과 2,000자/227-operation capacity를 사용한다.
- SPA navigation은 route별 AbortController가 persistent delegation을 단일 소유하며 abort된 async renderer는 listener를 등록하지 않는다.
- `scripts/verify_spa_lifecycle.mjs`로 10개 page의 1/2/10회 왕복, endpoint별 action 1회, dialog visible/focus를 package에서 재현한다.
- 계약: spec §19.3.3 및 DD-38. 실행 증거는 `docs/remediation/turn5_remediation_evidence.md`다.

### 12.12 Turn 6 rapid-navigation remediation

- 상태: coder remediation과 fresh locked verification 완료, Turn 7 독립 재감사 전까지 HOLD.
- router generation/AbortController가 10개 renderer의 navigation authority이며 REST helper가 signal을 fetch까지 전달한다.
- 모든 primary await는 abort/stale guard 뒤에서만 DOM/listener/focus를 commit한다. AbortError는 expected cancellation로 숨긴다.
- `scripts/verify_spa_rapid_navigation.mjs`가 page별 500ms primary delay와 10ms away-navigation을 package에서 검증한다.
- normal 1/2/10 lifecycle fixture와 delayed 10/10 matrix가 모두 PASS했다.
- 계약: spec §19.3.4, DD-39, designs.md §19. 증거는 `docs/remediation/turn6_remediation_evidence.md`다.

### 12.13 Turn 7 durable mutation remediation

- 상태: coder remediation과 fresh locked verification 완료, Turn 8 독립 재감사 전까지 HOLD.
- UserPersona create/update/delete와 Settings save/reset은 navigation signal과 분리해 server durable completion을 보장한다.
- mutation await 뒤 stale route는 toast/DOM refresh/focus를 commit하지 않고 current route의 실제 오류만 표시한다.
- `scripts/verify_spa_mutation_navigation.mjs`가 500ms mutation delay, 10ms away-navigation, API 재조회 durable outcome을 검증한다.
- mutation 5/5, primary rapid 10/10, normal 1/2/10 lifecycle이 packaged Chrome에서 PASS했다.
- 계약: spec §19.3.5, DD-40, designs.md §19.1. 증거는 `docs/remediation/turn7_remediation_evidence.md`다.

### 12.1 목표 런타임 흐름

```txt
사용자 메시지 저장
  → SceneState + DynamicState 조회
  → 최신 SceneState를 포함한 prompt 조립
  → assistant 응답 streaming
  → assistant message + PromptSnapshot 저장
  → PostTurnProcessor 실행 (timeout 30초)
      → 단일 구조화 분석 결과 파싱
      → TurnResult 검증
      → SceneStatePatch 검증/순수 적용
      → DynamicState 변경 후보 검증
  → PostTurnUnitOfWork.apply()
      → TurnResult insert
      → SceneState optimistic revision update
      → DynamicState update
      → commit 또는 전체 rollback
  → WebSocket done(turn_result_status, scene_revision)
```

### 12.2 시스템 분해

| 시스템 | 책임 | 금지 책임 |
|---|---|---|
| `TurnAnalyzer` | 후처리 prompt 생성, Provider 호출, strict JSON → TurnResult 후보 파싱 | DB write, patch 부분 적용 |
| `SceneStateService` | 기본 상태 생성, patch 불변식 검증, 순수 함수 방식 next state 계산 | LLM 호출, HTTP 응답 |
| `PostTurnProcessor` | analyzer/scene/dynamic orchestration, 실패 결과 정규화 | 직접 SQL commit |
| `PostTurnUnitOfWork` | TurnResult/SceneState/DynamicState 단일 transaction | prompt 작성, UI 로직 |
| `ChatService` | 기존 stream 흐름과 PostTurnProcessor 연결 | patch 세부 검증 중복 |
| Chat API | 읽기 API 및 WebSocket payload 변환 | 도메인 규칙 구현 |
| Inspector UI | 읽기 전용 표시와 접근성 | state mutation, retry |

### 12.3 신규/변경 파일 책임표

| 파일 | 책임 | 예상 크기 |
|---|---|---:|
| `src/chitchat/domain/scene_state.py` | `SceneState`, `SceneStatePatch`, validator, flag 계약 | M |
| `src/chitchat/domain/turn_result.py` | outcome/status literal과 `TurnResult` 계약 | S |
| `src/chitchat/services/scene_state_service.py` | patch 순수 적용기와 revision 검사 | M |
| `src/chitchat/services/turn_analyzer.py` | 구조화 후처리 prompt/응답 파서 | M |
| `src/chitchat/services/post_turn_processor.py` | 턴 후처리 orchestration과 failure normalization | M |
| `src/chitchat/db/models.py` | `SceneStateRow`, `TurnResultRow` | S |
| `src/chitchat/db/repositories.py` | 조회 repository와 `PostTurnUnitOfWork` | M |
| `alembic/versions/<revision>_add_scene_and_turn_state.py` | 신규 테이블 및 기존 세션 backfill | M |
| `src/chitchat/services/chat_service.py` | 최신 scene prompt 주입, 후처리 호출, done metadata 반환 | M |
| `src/chitchat/services/prompt_service.py` | SceneState prompt block 생성/전달 | S |
| `src/chitchat/api/routes/chat.py` | 두 GET API와 WebSocket done 확장 | M |
| `frontend/js/pages/chat_composer.js` | Turn/Scene Inspector 탭과 CTA | M |
| `frontend/js/api.js` | REST helper의 optional AbortSignal을 fetch까지 전달 | S |
| `frontend/css/components.css` | 상태 배지와 Inspector 섹션 | S |

### 12.4 알고리즘 메모

#### A. Scene patch 적용

```txt
validate revision
→ validate references and disjoint sets
→ deep-copy current state
→ apply scalar replacements
→ remove then add characters/events
→ remove then set flags
→ reject no-op
→ increment revision exactly once
```

입력 SceneState를 mutate하지 않는다. 실패 시 caller가 기존 객체를 그대로 재사용할 수 있어야 한다.

#### B. 후처리 실패 정규화

```txt
timeout / provider error / invalid JSON / schema error
→ TurnResult(
     outcome="no_state_change",
     analysis_status="failed",
     scene_patch=None,
     analysis_error=sanitized message <= 1000 chars,
     dynamic_state_mode="unchanged"
   )
→ failed TurnResult 저장
→ SceneState update 0건
→ SceneState와 DynamicState 변경 없음
```

#### C. 트랜잭션

`PostTurnUnitOfWork`는 기존 repository의 메서드를 순차 호출하지 않는다. 하나의 SQLAlchemy session/transaction 안에서 row insert/update를 수행한다. `SceneStateRow.revision == expected_revision` 조건이 0행을 갱신하면 conflict로 rollback한다.

#### D. Prompt 연결

SceneState는 system 영역의 별도 `[현재 장면 상태]` 블록으로 삽입한다. 빈 기본 상태면 블록을 생략한다. 최대 포함량은 location 200자, time 100자, summary 2000자, character 32개, event 최근 10개, flag 32개다. 초과 데이터는 저장 단계에서 이미 거부되어야 한다.

### 12.5 구현 순서

```txt
P13-A 문서 승인
→ P13-B 도메인 타입/순수 validator
→ P13-C DB migration/repository/UoW
→ P13-D analyzer/processor
→ P13-E ChatService/prompt/API 통합
→ P13-F Inspector UI
→ P13-G 수용 테스트/문서/감사
```

DB migration과 public WebSocket 계약 변경 전에 도메인 타입을 먼저 동결한다. Analyzer와 UI는 타입 동결 뒤 병렬 작업이 가능하지만 ChatService 통합은 persistence checkpoint 이후에만 시작한다.

### 12.6 유지보수 규칙

1. `TurnResult` JSON field를 추가할 때 spec, model, sample, API response, Inspector를 동시에 갱신한다.
2. SceneState migration 없이 blob schema를 변경하지 않는다. 향후 schema version 필드가 필요해지면 별도 DD를 작성한다.
3. player agency fixture는 삭제하거나 완화하지 않는다.
4. 후처리 실패를 streaming 실패로 승격하지 않는다.
5. TurnResult는 수정 API를 제공하지 않는다.

### 12.7 remediation 결과

- Persona/Vibe Fill/ChatProfile/DynamicState의 runtime identity를 `AIPersona(ai_)`로 통일하고 strict 10-section 원문/policy는 `source_persona_json`에 보존·소비한다.
- SceneState active facts/hooks와 character별 bounded DynamicState를 다음 prompt에 역전파한다.
- strict PromptOrder, total context allocator, 최근 64-message contiguous history, input/output/snapshot/blob hard cap을 적용한다.
- session single-writer, 명시적 user message linkage, TurnResult unique, Scene/Dynamic DB CAS, durable failure, 전체 graph delete를 적용한다.
- Provider URL policy, WebSocket Origin/capability/frame/rate, safe DOM, CSP, secret compensation을 적용한다.
- 검증: ruff PASS, mypy PASS, pytest 280 PASS, PyInstaller 108.1 MB build PASS, packaged health/index/FK smoke PASS.
- Turn 8 보강: message당 256 KiB query preview/page 2 MiB diagnostic cursor, chat_messages composite indexes, 2 MiB 전후/100 MiB 첫·중간 위치와 1천/1만/10만 다중 세션 query-plan/latency gate.
- Turn 6 보강: exact commitment, analyzer 64/256 KiB, session causal queue/aggregate rate, one-time capability, legacy blob preflight, cursor history/DOM 500, DOM-safe model option.

---

## 13. 동적 월드 리메디에이션 및 채팅 중심 UI 리팩토링 (Phase 0 ~ Phase 4, FD-01 ~ FD-13, 2026-12-07)

> 상태: **Phase 0 ~ Phase 4 + Round 2 Audit Polish Pass 최종 점검 PASS — v1.3.0 릴리즈 및 CI/CD 배포**
>
> 기준 계약: `spec.md §19.4`, `DESIGN_DECISIONS.md DD-41 ~ DD-46`, `designs.md §21`
>
> 실행 증거: `docs/remediation/dynamic_world_remediation_evidence.md`

### 13.1 핵심 아키텍처 변경 요약

1. **데이터 보존·스트리밍 취소·스키마 단일화 (`FD-01` ~ `FD-03`)**:
   - `ChatService.save_assistant_message()`의 스냅샷 루프 변수 섀도잉(`content` → `msg_content`)을 제거해 다중 턴 AI 응답 원문 손실을 복구했다.
   - `_stream_ai_response()` 취소/예외 경로에서 `producer_task.cancel()` + `await asyncio.gather(producer_task, return_exceptions=True)`를 강제하고, 응답 DB 커밋 직후 `{"type": "analyzing", "message_id": ...}` 이벤트를 분리 송신하며 30초 `ping`/`pong` keepalive(120초 무응답 안전 종료)를 적용했다.
   - `LoreEntry` 쓰기/읽기를 단일 상수(`LORE_CONTENT_MIN_LEN=1`, `LORE_CONTENT_MAX_LEN=6000`, 16 KiB UTF-8, 순서 보존 casefold 중복 제거)로 통일하고 `PromptService`가 `enabled=False`/손상 행을 경고 후 안전 스킵하도록 했다.
   - `WorldBatchSaveRequest`·`parse_world_response()` 상한을 40개(4청크×10)로 상향하고 청크 간 중복 제목을 제거했으며, `WorldEntry.category`를 API·도메인·UI 전 계층에 연결했다.
2. **한국어 동적 세계관 분석·2단계 컨텍스트 예산·오류 계약 (`FD-04` ~ `FD-06`)**:
   - `PostTurnAnalyzer` 근거 검증을 연산별로 재설계(추가: 어근/키워드 앵커 또는 구조화 출력 검증 + 인젝션 방어 유지; 해소/제거: verbatim 제거, SceneState 정규화 존재 + 짧은 사유; `summary_set`: 한국어/영어 합성 요약 허용; `scene_flags`: 영어 11단어 화이트리스트 제거; `_NON_COMMITMENT_PATTERN` 한국어 오탐 제거; `scene_patch` 실패 시 `analysis_status="partial"` 격리; `SceneState` 삽입순 유지 + 32/64 FIFO 퇴거).
   - `estimate_tokens()`를 `ceil(ascii * 0.25 + non_ascii * 1.5)` + 메시지당 `4`토큰 프레이밍으로 전환하고 Provider 400 초과 시 히스토리/로어북 50% 축소 1회 자동 재시도를 도입했다.
   - `PromptAssembler`에 2단계 예산 우선순위(`system_base`+`current_input` → `scene_state` → 캐릭터별 독립 `dynamic_state` 선할당 후 잔여 예산 배분), `PromptOrder` 후행 배치, 역할 교대 정규화, `present_character_ids` 이름 매핑, `AIPersona` 정적/라이브 모순 및 4섹션 중복 제거를 적용했다.
   - `app.py` 글로벌 핸들러(`ValueError`→422, `LookupError`/`KeyError`→404, `IntegrityError`→409)와 `validation_error_handler`의 구조화 `details: [{field, message}]`를 확정했다.
3. **Alembic 실DB CASCADE·WAL 안전 백업·턴 스냅샷 개입 (`FD-08` ~ `FD-10`)**:
   - 신규 Alembic 마이그레이션 `alembic/versions/f94c1a7b3e20_cascade_fks_indexes_and_turn_snapshots.py`에서 `batch_alter_table(..., recreate="always")`로 실제 SQLite DDL에 `chat_messages.session_id` 및 `turn_results.*_message_id` `ON DELETE CASCADE`, FK 인덱스 3종, `turn_results` 스냅샷 컬럼(`pre_scene_blob`, `pre_dynamic_blobs_json`)을 추가하고 번들 `chitchat.sqlite3`를 `head`와 동기화했다.
   - `migrations.py` 백업 전 `PRAGMA wal_checkpoint(TRUNCATE)`와 실패 복원 시 `-wal`/`-shm` 사이드카 정리를 추가했다.
   - 7개 플레이어 제어 API(`POST /rewind`, `POST /messages/{msg_id}/regenerate`, `POST /messages/{msg_id}/retry-analysis`, `PUT /scene-state`, `PUT /dynamic-state/{character_id}`, `POST /state/reset`, `PATCH /profile`), 기동 시 `streaming`→`stopped` 복구, `PUT /lorebooks/{id}`·`PUT /worldbooks/{id}`, `UserPersona.enabled`, `delete_ai_persona` 409 차단을 구현했다.
4. **VibeSmith 심리 루프·연관 기억 검색·어댑터 마감 (`FD-11`, `FD-12`)**:
   - `PostTurnAnalyzer`에 전체 캐릭터 `id ↔ name` 매핑과 압축 VibeSmith 심리 정책을 주입하고 `topic_comfort`/`active_defense_strategy` 갱신 경로를 `DynamicStateEngine.apply_analysis()`에 통합했다.
   - `memories` 테이블을 `mem.id` 보존 upsert + 32개 초과 아카이브 보존 + 키워드·감정 영향도·최신성 기반 상위 6개 연관 기억 검색 저장소로 승격했다.
   - 64메시지 초과 시 `SceneState.rolling_digest` 롤링 요약, 관계 80+ 상승폭 50% 체감 감쇠, 감정 기본선 회귀, 직전 `TurnResult` 연속성 블록 주입, `capability_mapper`/Gemini/OpenRouter/LM Studio 어댑터 보강(`supports_json_mode`, `chunk.text` 가드, trailing usage-only 청크, `stream=False`, 런타임 `supported_parameters`/`max_output_tokens`)을 완성했다.
5. **채팅 중심 3-존 UI · 클릭 오픈 `#settings-panel` · Monochrome Editorial B&W 테마 (`FD-07`, `FD-13`, `MED-06`)**:
   - 상시 `#sidebar`를 제거하고 `100vh` 3-존 워크스페이스(`#session-rail` 240px / `#chat-stage` 1fr max 760px / `#dynamic-state-panel` 320px)와 클릭 오픈 `#settings-panel`(`role="dialog" aria-modal="true"`, 9개 `data-page` 탭, 열기/닫기 중 활성 세션·WS·스크롤 무중단 유지)로 재편했다.
   - `frontend/css/variables.css`에 라이트(기본)/다크 무채색 팔레트·누락 CSS 변수 6종·`--font-size-base`(`13px`/`15px`/`17px`)를 정의하고, `frontend/js/icons.js`(단색 1.5px SVG)와 스택형 `frontend/js/dialog.js`를 도입해 UI 크롬 이모지를 0건으로 정리했다.

### 13.2 주요 신규·갱신 파일 책임

| 파일 | 책임 |
|---|---|
| `alembic/versions/f94c1a7b3e20_cascade_fks_indexes_and_turn_snapshots.py` | 실DB `ON DELETE CASCADE` 재생성, FK 인덱스 3종, `turn_results` 직전 스냅샷 컬럼 |
| `src/chitchat/services/dynamic_state_engine.py` | 관계 체감 감쇠, `topic_comfort`/`active_defense_strategy`, 감정 기본선 회귀, `score_and_select_memories()` |
| `src/chitchat/services/post_turn_analyzer.py` | 연산별 근거 검증, 한국어 오탐 제거, `partial` 격리, 다중 캐릭터 VibeSmith 심리 주입 |
| `src/chitchat/domain/prompt_blocks.py` / `prompt_assembler.py` | 한국어 가중 `estimate_tokens()`, 2단계 예산 배분, 후행 슬롯·역할 교대 정규화 |
| `frontend/js/icons.js` | UI 크롬용 단색 1.5px stroke 인라인 SVG 아이콘 레지스트리(Zero-Emoji) |
| `frontend/js/dialog.js` | `dialogStack` 기반 중첩 모달 및 `#settings-panel` 포커스 트랩·복원 컨트롤러 |
| `frontend/js/app.js` / `index.html` / `css/variables.css` | Chat-First 3-존 셸, WS 무중단 `#settings-panel` 라우터, Monochrome Editorial B&W 라이트/다크 토큰 |
| `tests/test_phase0_remediation.py` ~ `test_phase3_remediation.py` | Phase 0~3 RED→GREEN 회귀 테스트 26건 |
| `tests/test_round2_batch_a.py`, `tests/test_round2_batch_b.py` | Round 2 Polish Pass RED→GREEN 회귀 테스트 11건 (`R2-H01`~`H06`, `R2-M01`~`M06`, 누적 `407 passed`) |
| `scripts/verify_phase4_chat_first_ui.mjs` (+ 기존 3종 SPA 스크립트 갱신) | `#settings-panel`·3-존 Chat-First·B&W 이중 테마·키보드/포커스 트랩·동일 WS/스크롤 유지·반응형·Phase 0~2 액션 실브라우저 E2E |

### 13.3 Phase 0~4 및 Round 2 Polish Pass 최종 검증 근거 요약 (v1.3.0 릴리즈)

- **Round 2 Polish Pass 반영 (`DD-46`, `R2-H01`~`R2-H11`, `R2-M01`~`R2-M09`)**:
  - **Batch A (DB/상태 무결성)**: `reset_session_states_tx()` 단일 트랜잭션 `MemoryRow` 일괄 삭제(`R2-H01`), `rollback_messages_and_restore_snapshot()` 세션 어시스턴트 턴 수(`restored_turn_number`) 기준 메모리 정리 및 사후 캐릭터 프루닝(`R2-H02`), `retry_turn_analysis()` 최신 턴 한정 + `partial` 선복원(`R2-H03`), 스트리밍 중 FD-10 즉시 409 및 쌍 `user` 동시 되감기(`R2-M04`), 프로필 수정 기존 세션 동기화·SQL CAS·`rolling_digest` PUT·`delete_provider_atomic()`(`R2-M05`), `CancelledError` `streaming` 가드(`R2-H07`).
  - **Batch B (분석·컨텍스트·어댑터)**: `claim_bridged` 타깃↔클레임 앵커·`character_enter/leave` 발화 이름 근거 강제(`R2-H04`), Post-History `current_input` 구조화 사용자 프리픽스 결합(`R2-H05`), OpenRouter/LM Studio `ProviderApiError` HTTP 400 오버플로 재시도 및 빈 히스토리 월드/로어 50% 축소(`R2-H06`), 균형 슬라이딩 `rolling_digest` 및 `defer()` 경량 `turn_results` 조회(`R2-M01`, `R2-M02`), `PostTurnAnalyzer` capability 적용·`player_commitments` 항목 격리·`no_change` 감정 회귀(`R2-M03`), 부재 부모 북 404 및 비도메인 `ValueError` 정제(`R2-M06`).
  - **Batch C (프론트엔드·A11y·E2E)**: `analyzing`/committed 응답 보존 및 `재분석` 노출·`stopStreaming()` 서버 확인 대기(`R2-H07`), `resetSessionComposerCaches()`·마지막 버블 `재생성` 한정·WS 단절 시 입력 복원(`R2-H08`), `apiError()` 422 `details` 노출(`R2-H09`), `dialog.js` `document`-level `keydown` 위임·`tabindex="-1"`·`Ctrl+,` z-index 역전 차단(`R2-H10`), 고대비 `--block-1`..`--block-9` 및 WCAG AA 대비·`<600px`/`<1024px` 반응형·단일 `role="tablist"`·E2E 보강(`R2-H11`, `R2-M07`, `R2-M08`).
- **최종 통합 점검 관측 결과 (v1.3.0 릴리즈 승인)**:
  - `.venv/bin/pytest -q`: `407 passed, 498 warnings` (0 failed; Batch A `5 passed`, Batch B `6 passed`, 기존 396건 전원 통과)
  - `.venv/bin/ruff check .`: `All checks passed!` (0 errors)
  - `.venv/bin/mypy src/chitchat`: `Success: no issues found in 58 source files`
  - JS/MJS 구문 & 이모지 스캔: 22개 JS/MJS `ALL_JS_OK`, `EMOJI_HITS: 0`
  - 실DB Alembic 검증(`/tmp` 격리): 신규 DB·레거시 `a1c6a13881f4` 업그레이드 DB·번들 `chitchat.sqlite3` 모두 `f94c1a7b3e20`, `sqlite_master` `ON DELETE CASCADE` 확인, `PRAGMA foreign_key_check == []`
  - 실브라우저 E2E (Chrome CDP 1440×900, 코더 스웜 검증): `verify_spa_lifecycle.mjs 2`, `verify_spa_rapid_navigation.mjs`, `verify_spa_mutation_navigation.mjs`, `verify_phase4_chat_first_ui.mjs` 4종 모두 `pass: true, runtimeErrors: 0`
  - CI/CD & 패키징 빌드: `.github/workflows/ci.yml` & `.github/workflows/release.yml` 구성 및 `.venv/bin/python scripts/build.py --skip-tests --clean --zip` (`v1.3.0`) 패키징 스모크 확인
  - Sealed 문서 무결성: `ZERO_SEALED_DOCS_MODIFIED` (`docs/multi_audit/1`~`8`, `docs/remediation/turn2`~`turn8`, `dynamic_world_audit_report.md`, `dynamic_world_round2_audit_report.md` 무변경)
- 잔여 리스크: 실 외부 클라우드 API 키 기반 수동 장시간 RP 미실행(Mock Provider·실DB·실브라우저로 대체), 로컬 프록시 환경에서는 loopback 호출 시 `NO_PROXY=127.0.0.1,localhost` 필요.

---

## 14. 프로바이더 · 모델 조회 · API 라이프사이클 리메디에이션 (P0 ~ P2, `PROV-C01` ~ `PROV-M07`, 2026-12-13)

> 상태: **P0 ~ P2 코더 스웜 검증 완료 (최종 독립 재감사 대기)**
>
> 기준 계약: `spec.md §19.5`, `DESIGN_DECISIONS.md DD-47`, `designs.md §22`
>
> 실행 증거: `docs/remediation/provider_api_lifecycle_evidence.md`

### 14.1 핵심 변경 요약

1. **P0 즉시 복구 (`PROV-C01`, `PROV-C02`, `PROV-C05`, `PROV-H01`~`H03`, `PROV-H08` Key, `PROV-H10`, `PROV-M01`, `PROV-M05` temp)**:
   - `GeminiProvider._model_to_dict()` 및 `capability_mapper.map_gemini_model()`이 `google-genai==1.75.0`의 실제 `supported_actions`를 최우선 추출하도록 수정하고 `thinking`/`max_temperature`, `gemini-3-*`/`latest` JSON 모드 판정, 비채팅(`*-image*`/`*-tts`/`embedding*`/`aqa`/`veo`/`lyria`) 필터링, `display_name or model_id` 및 `<=0 -> None` 정규화, 이중 `models/` 제거를 적용했다.
   - `ProviderService.fetch_models()`의 중복 `validate_connection()`을 제거(단일 `list_models()`)하고 `ProviderApiError`/`ProviderConnectionError`를 정확한 HTTP 상태(`400`/`401`/`402`/`403`/`404`/`429`/`502`)로 매핑하며, 0건 시 `200 []` 호환 + `X-Chitchat-Warning-Code: NO_MODELS_FOUND` / `X-Chitchat-Warning` 헤더를 반환하도록 했다.
   - `ModelCacheRepository.replace_for_provider()` 배치 중복 `model_id` dedup, `api_key.strip()` 및 신규 `gemini`/`openrouter` 필수 API Key 검증(422), 손상 `KeyStore` `KeyStoreError` 복구 폴백, `provider_urls.py` 3사 정규화(Gemini 공백/공식 URL→`None`, LM Studio `/v1` 자동 보정, OpenRouter case-insensitive)를 구현했다.
   - Windows(`os.name == "nt"`) `KeyStore._lock()`을 `"r+b"`/`"a+b"` + `seek(0)` 1-byte 고정 락으로 수정하고 `NamedTemporaryFile` 예외 시 `unlink(missing_ok=True)`를 보장했다.
   - `frontend/js/pages/providers.js`에 3사 동적 폼(`syncProviderFormByKind`), `#pf-timeout` 정수 가드, `[테스트]`/`[모델 가져오기]` 로딩·중복 클릭 차단·0건 `warning` 토스트, 저장 직후 원클릭 `연결 테스트 및 모델 가져오기` 동선(`showPostCreateQuickSetup`)을 구현했다.
2. **P1 런타임 완결성 (`PROV-C03`, `PROV-C04`, `PROV-H05`~`H09`, `PROV-M02`~`M05`)**:
   - `GeminiProvider`를 네이티브 비동기 `client.aio.models.*` + `types.HttpOptions(timeout=timeout_seconds*1000)` + `await _aclose_gemini_client(client)`로 전환하고 `ThinkingConfig(thinking_budget=...)` 및 `usage["thoughts_token_count"]` 수집, `presence_penalty`/`frequency_penalty` 제거, `genai.errors.APIError`→`ProviderApiError(status_code=e.code)` 변환을 적용했다.
   - OpenRouter `output_modalities` 비채팅 필터·SSE 미드-스트림 오류 예외·무공백 `data:{...}` 파싱, LM Studio `/api/v0/models` 우선 조회(`loaded_context_length`, `embeddings` 제외)·선택적 로컬 Bearer 토큰·SSE 오류 예외를 적용했다.
   - `Provider.enabled` API/UI 토글 및 전 소비 경로(`test_connection`, `fetch_models`, `ChatService`, `PostTurnAnalyzer`, `VibeFillService`) 차단, `VibeFillService` capability 클램핑·`json_mode=True`·URL 검증·실제 사유 요약, `ChatService`↔`chat_composer.js` 11종 세분화 WS 오류 코드 1:1 정합, DB-first `delete_provider()` + KeyStore 후정리 + `UserPreferences.default_provider_id` 고아 정리를 완성했다.
3. **P2 온보딩 & 캐시 메타 완성도 (`PROV-H04`, `PROV-H11`, `PROV-M06`, `PROV-M07`, Low)**:
   - `ProviderResponse`(`cached_model_count`, `cache_fetched_at`)와 `ModelCacheResponse`(`fetched_at`, `is_expired`, `supported_parameters`, `supports_json_mode`, `is_thinking`) 확장, 기존 `ModelProfile` `PUT` 편집 시 24h TTL 차단 완화, `base_url` 변경 시 구 `model_cache` 무효화, LM Studio `top_k`/`seed` 전달을 구현했다.
   - Alembic 리비전 `0b4d8e2f6a11`로 FK 인덱스 2종(`ix_model_profiles_provider_profile`, `ix_chat_profiles_model_profile`)을 추가하고 번들 `chitchat.sqlite3`를 동기화했다.
   - `models.js` 인라인 `[모델 새로고침]`·24h 만료 배너·검색 필터(`#mp-model-search`)·Capability 배지·`supported_parameters` 기반 구조화 파라미터 폼(+양방향 `고급 JSON` 토글), 0-공급자 시 `providers` 탭 자동 오픈, 빈 상태 바로가기, `chat_profiles.js` 비활성 AI 페르소나 필터, VibeFill `Promise.all` 병렬 로드 및 `ModelProfile` 빠른 선택, `chat.js:147` 버전 표시를 완성했다.

### 14.2 주요 신규·갱신 파일 책임

| 파일 | 책임 |
|---|---|
| `alembic/versions/0b4d8e2f6a11_add_model_and_chat_profile_fk_indexes.py` | `model_profiles.provider_profile_id`·`chat_profiles.model_profile_id` FK 인덱스 가역 마이그레이션 |
| `src/chitchat/providers/gemini_provider.py` | `supported_actions`, 네이티브 `client.aio` + `HttpOptions(ms)` + `aclose()`, `ThinkingConfig`, `APIError.code` 보존 |
| `src/chitchat/secrets/key_store.py` | Windows `msvcrt.locking` `"r+b"`/`"a+b"` + `seek(0)` 1-byte 고정 락 및 임시 파일 예외 정리 |
| `src/chitchat/security/provider_urls.py` | Gemini 공백/공식 URL→`None`, LM Studio `/v1` 자동 보정, OpenRouter 대소문자 정규화 |
| `frontend/js/pages/providers.js` / `models.js` | 3사 동적 폼, 카드 캐시 메타, 인라인 새로고침, 모델 검색 피커, Capability 배지, 구조화 파라미터 폼 + JSON 토글 |
| `tests/test_provider_lifecycle_p0.py` ~ `test_provider_lifecycle_p2.py` | 실제 `google.genai.types.Model` 계약·Windows 락·네이티브 `client.aio`/Thinking·TTL 완화·Alembic FK 인덱스 RED→GREEN 12건 |

### 14.3 P0 ~ P2 코더 검증 근거 요약 (스웜 `@verifier` 실행 — 최종 독립 재감사 대기)

- `.venv/bin/ruff check .`: `All checks passed!` (0 errors)
- `.venv/bin/mypy src/chitchat`: `Success: no issues found in 58 source files`
- `.venv/bin/pytest -q`: `421 passed, 552 warnings in 16.02s` (P0 `4 passed` + P1 `3 passed` + P2 `5 passed`, 실제 `google.genai.types.Model` 검증·가짜 `MagicMock.supported_generation_methods` 0건)
- JS/MJS 구문 & 이모지 스캔: 22개 JS/MJS `ALL_22_JS_MJS_OK`, `frontend/**/*.{html,js,css}` `EMOJI_HITS: 0`
- 실브라우저 Chrome CDP E2E (격리 `/tmp` DB, port `8127`, 1440×900): `verify_spa_lifecycle.mjs 2`, `verify_spa_rapid_navigation.mjs`, `verify_spa_mutation_navigation.mjs`, `verify_phase4_chat_first_ui.mjs` (`providerDynamicForm` + `modelProfileUx` 포함) 4종 모두 `pass: true, runtimeErrors: 0`
- 실DB Alembic 검증(`/tmp` 격리): Fresh DB, `a1c6a13881f4 -> head`, `f94c1a7b3e20 -> head`, 번들 `chitchat.sqlite3` 모두 `0b4d8e2f6a11`, `PRAGMA foreign_key_check == []`, `ON DELETE CASCADE` 및 5개 FK 인덱스 확인
- Sealed 문서 무결성: `ZERO_SEALED_DOCS_MODIFIED`
- 잔여 리스크: 실제 외부 클라우드 API 키 기반 라이브 네트워크 호출 미실행, P0~P2 변경분 반영 후 PyInstaller 재빌드(`scripts/build.py`) 미실행, 최종 릴리스 판정은 별도 읽기 전용 독립 재감사 대기 상태다.
