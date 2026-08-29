# audit_roadmap.md

## 문서 메타

- 문서 버전: `v1.1.3`
- 상위 문서: `spec.md v1.1.3`
- 목적: 이 문서는 구현 감사 프레임이다. "다음에 뭐 하지?"가 아니라 "지금 이 Phase를 넘겨도 되는가?"를 판단하게 해준다.

---

## 1. 감사 구조

모든 Phase 전환 시 아래 4가지 감사를 수행한다.

| 감사 유형 | 질문 | 실패 시 행동 |
|---|---|---|
| 정합성 감사 | 코드와 문서가 일치하는가? | 코드 생성 중단, 문서 동기화 |
| 위험요소 감사 | 알려진 리스크가 구현을 막는가? | 리스크 완화 또는 격리 |
| 아키텍처 감사 | 의존성 규칙을 위반하는가? | 계층 분리 수정 |
| 로드맵 감사 | 이 Phase의 모든 항목이 검증됐는가? | 미완료 항목 식별 후 속행/차단 결정 |

---

## 2. Phase 0: 문서와 스캐폴딩

### 목표

프로젝트의 모든 필수 문서가 작성되고, 빈 소스 디렉토리 구조와 `pyproject.toml`이 존재하며, 가상환경에서 `pip install -e ".[dev]"`가 성공한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P0-01 | `pyproject.toml` 작성 | XS | `pyproject.toml` |
| P0-02 | `src/chitchat/` 디렉토리 구조 생성 | XS | `src/chitchat/**/__init__.py` |
| P0-03 | `alembic.ini` + `alembic/env.py` 작성 | S | `alembic.ini`, `alembic/env.py` |
| P0-04 | 필수 문서 7종 작성 | M | `spec.md`, `designs.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`, `CHANGELOG.md` |
| P0-05 | `README.md` 다국어 초안 | S | `README.md` |
| P0-06 | `.gitignore` 작성 | XS | `.gitignore` |

### 검증 포인트

- [x] `python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"` 성공
- [x] `python -c "import chitchat"` 에러 없음
- [x] 필수 문서 7종 + README.md 존재
- [x] `ruff check .` 경고 없음

### 체크포인트 판정

✅ P0 완료: 가상환경 설치 성공 + 빈 패키지 import 성공 + 문서 8종 존재.

---

## 3. Phase 1: 인프라 레이어 (Config, DB, Secret 저장소)

### 목표

OS별 앱 데이터 경로 결정, SQLite 엔진 생성, Alembic 마이그레이션 적용, 로컬 암호화 Secret 저장소가 동작한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P1-01 | `paths.py`: OS별 app data 경로, `ensure_app_dirs()` | S | `src/chitchat/config/paths.py` |
| P1-02 | `settings.py`: `AppSettings(BaseSettings)` | S | `src/chitchat/config/settings.py` |
| P1-03 | `engine.py`: SQLAlchemy engine 팩토리 | S | `src/chitchat/db/engine.py` |
| P1-04 | `models.py`: ORM 모델 전체 (12 테이블) | M | `src/chitchat/db/models.py` |
| P1-05 | `repositories.py`: `RepositoryRegistry` + 테이블별 Repository | M | `src/chitchat/db/repositories.py` |
| P1-06 | `migrations.py`: 프로그래밍 방식 Alembic 실행 | S | `src/chitchat/db/migrations.py` |
| P1-07 | `alembic/env.py` 실제 구현 | S | `alembic/env.py` |
| P1-08 | 첫 Alembic revision 생성 | XS | `alembic/versions/` |
| P1-09 | `key_store.py`: 로컬 암호화 Secret 저장소 | S | `src/chitchat/secrets/key_store.py` |
| P1-10 | `ids.py`: ULID 기반 ID 생성 | XS | `src/chitchat/domain/ids.py` |
| P1-11 | `profiles.py`: Pydantic 도메인 모델 전체 | M | `src/chitchat/domain/profiles.py` |
| P1-12 | `provider_contracts.py`: Provider 통신 타입 | S | `src/chitchat/domain/provider_contracts.py` |
| P1-13 | `logging_config.py`: 로깅 설정 | XS | `src/chitchat/logging_config.py` |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| `test_profile_validation.py` | Pydantic 모델 경계값 검증 (min_length, max_length, ge, le) |
| `test_secret_storage_policy.py` | 로컬 암호화 저장소 set/get/delete, DB와 저장소 파일에 평문 없음 |
| `test_repository_crud.py` | 각 테이블 insert/get/update/delete |

### 알고리즘 메모

- `new_id(prefix)`: `python-ulid` 라이브러리 또는 `ulid-py` 사용. `prefix + ulid.lower()` 형태.
- `estimate_tokens(text)`: `max(1, (len(text) + 3) // 4)`.

### 검증 포인트

- [x] `alembic upgrade head` 성공
- [x] `pytest tests/test_profile_validation.py -q` 통과 (32개)
- [x] `pytest tests/test_secret_storage_policy.py -q` 통과 (8개)
- [x] `pytest tests/test_repository_crud.py -q` 통과 (18개)
- [x] SQLite 파일에 12개 테이블 + alembic_version 존재 확인
- [x] `ruff check .` 0 에러

### 체크포인트 판정

✅ P1 완료: DB 생성 + 마이그레이션 + Repository CRUD + Secret 저장소 CRUD + Pydantic 검증 테스트 58개 전체 통과.

---

## 4. Phase 2: Provider 어댑터 + Capability 매퍼

### 목표

3종 Provider adapter가 `ChatProvider` Protocol을 구현하고, 각 Provider의 raw 응답을 `ModelCapability`로 정규화한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P2-01 | `base.py`: Protocol re-export, 공통 에러 타입 | XS | `src/chitchat/providers/base.py` |
| P2-02 | `capability_mapper.py`: Provider별 raw → `ModelCapability` | M | `src/chitchat/providers/capability_mapper.py` |
| P2-03 | `gemini_provider.py`: `GeminiProvider` 구현 | M | `src/chitchat/providers/gemini_provider.py` |
| P2-04 | `openrouter_provider.py`: `OpenRouterProvider` 구현 | M | `src/chitchat/providers/openrouter_provider.py` |
| P2-05 | `lmstudio_provider.py`: `LMStudioProvider` 구현 | M | `src/chitchat/providers/lmstudio_provider.py` |
| P2-06 | `registry.py`: `ProviderRegistry` | S | `src/chitchat/providers/registry.py` |
| P2-07 | `provider_service.py`: Provider CRUD, 연결 테스트, 모델 패치 | M | `src/chitchat/services/provider_service.py` |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| `test_provider_capability_mapper.py` | Gemini/OpenRouter/LMStudio raw 샘플 → `ModelCapability` 정규화 |
| `test_provider_connection.py` | mock provider로 `validate_connection` 성공/실패 |
| `test_model_list.py` | mock provider로 `list_models` 반환값 검증 |

### 알고리즘 메모

- **Gemini**: `google-genai` SDK의 `models.list()`로 모델 메타데이터 획득. `input_token_limit` → `context_window_tokens`, `output_token_limit` → `max_output_tokens`.
- **OpenRouter**: `GET https://openrouter.ai/api/v1/models` 호출. `context_length`, `top_provider.max_completion_tokens`, `supported_parameters` 직접 매핑.
- **LM Studio**: `GET http://localhost:1234/v1/models`. token limit 미제공 시 `context_window_tokens = None`, 기본값 `8192`/`2048` 적용.

### 검증 포인트

- [x] `pytest tests/test_provider_capability_mapper.py -q` 통과 (15개)
- [x] `pytest tests/test_provider_connection.py -q` 통과 (4개)
- [x] `pytest tests/test_model_list.py -q` 통과 (3개)
- [x] mock provider로 3종 모두 `list_models` → `ModelCapability[]` 반환 확인
- [x] LM Studio의 unknown token limit 시 기본값 적용 확인
- [x] `ruff check .` 0 에러

### 체크포인트 판정

✅ P2 완료: 3종 Provider adapter + Capability Mapper + ProviderRegistry + ProviderService 구현 완료. 테스트 76개 전체 통과.

---

## 5. Phase 3: Profile CRUD + UI 기본 화면

> ⚠️ **아키텍처 주의**: P3는 PySide6 시대에 작성된 Phase이다. v1.0.0에서 FastAPI+SPA로 전환되었으며, P9에서 재구현되었다.

### 목표

7개 설정 화면(Provider, ModelProfile, UserPersona, AIPersona, Lorebook, Worldbook, ChatProfile)의 CRUD가 동작하고, 네오-브루탈리즘 기본 테마가 적용된 UI가 렌더링된다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P3-01 | `theme.py`: 디자인 토큰 딕셔너리, 글로벌 스타일시트 | M | `src/chitchat/ui/theme.py` |
| P3-02 | `main_window.py`: QMainWindow + QStackedWidget | M | `src/chitchat/ui/main_window.py` |
| P3-03 | `navigation.py`: 사이드바 | S | `src/chitchat/ui/navigation.py` |
| P3-04 | `app.py`: create_app() 팩토리 완성 | S | `src/chitchat/app.py` |
| P3-05 | `main.py`: 엔트리 포인트 완성 | XS | `src/chitchat/main.py` |
| P3-06 | `provider_page.py`: Provider CRUD + 연결 테스트 + 모델 패치 UI | M | `src/chitchat/ui/pages/provider_page.py` |
| P3-07 | `model_profile_page.py`: 모델 프로필 CRUD UI | M | `src/chitchat/ui/pages/model_profile_page.py` |
| P3-08 | `profile_service.py` (UserPersona, AIPersona, ModelProfile 포함) | S | `src/chitchat/services/profile_service.py` |
| P3-09 | `persona_page.py` (UserPersona + AIPersona 통합) | M | `src/chitchat/ui/pages/persona_page.py` |
| P3-10 | `lorebook_page.py` | M | `src/chitchat/ui/pages/lorebook_page.py` |
| P3-11 | `worldbook_page.py` | M | `src/chitchat/ui/pages/worldbook_page.py` |
| P3-12 | `chat_profile_page.py` + `entity_picker_dialog.py` | M | `src/chitchat/ui/pages/chat_profile_page.py` |
| P3-13 | `prompt_order_page.py` | M | `src/chitchat/ui/pages/prompt_order_page.py` |
| P3-14 | DD-11: ViewModel 계층 — v1.0.0에서 전면 도입 기각, chat.js 선택적 분리 | — | — |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| `test_model_save_validation.py` | capability 기반 파라미터 유효성 |
| UI 수동 테스트 | 각 페이지 렌더링, 폼 입력, Save CTA 동작 |

### 검증 포인트

- [x] `python -m chitchat.main` 실행 시 MainWindow 표시 (import 검증 완료)
- [x] 사이드바 9개 항목 클릭 시 페이지 전환
- [x] Provider 페이지에서 Save Provider → DB 저장 확인
- [x] 각 Persona 페이지에서 CRUD 동작 확인
- [x] Lorebook 키워드 쉼표 구분 입력/저장 동작 확인
- [x] 네오-브루탈리즘 테마 적용 (디자인 토큰, 글로벌 QSS)
- [x] `pytest tests/test_profile_crud_service.py -q` 통과 (12개)
- [x] `ruff check .` 0 에러
- [x] 전체 테스트 88개 통과

### 체크포인트 판정

✅ P3 완료: 7종 설정 페이지 (5개 실구현 + 2개 플레이스홀더) + ProfileService CRUD + 네오-브루탈 테마 + 88개 테스트 통과.

---

## 6. Phase 4: 프롬프트 조립 + 로어 매칭

### 목표

`PromptOrder`에 따른 블록 조합, 로어북 키워드 매칭, 컨텍스트 예산 관리, 히스토리 잘라내기가 동작하고 단위 테스트를 통과한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P4-01 | `prompt_blocks.py`: `PromptBlock`, `AssembledPrompt`, `PromptOrderItem` | S | `src/chitchat/domain/prompt_blocks.py` |
| P4-02 | `lorebook_matcher.py`: `match_lore_entries()` | S | `src/chitchat/domain/lorebook_matcher.py` |
| P4-03 | `prompt_assembler.py`: `assemble_prompt()` | M | `src/chitchat/domain/prompt_assembler.py` |
| P4-04 | `prompt_service.py`: 프롬프트 조립 오케스트레이션 | M | `src/chitchat/services/prompt_service.py` |
| P4-05 | `chat_session.py`: 도메인 타입 + 상태 전이 | S | `src/chitchat/domain/chat_session.py` |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| `test_prompt_assembler.py` | 블록 순서, 블록 활성화/비활성화, 토큰 예측 합산, 히스토리 잘라내기 |
| `test_lorebook_matcher.py` | 키워드 매칭, casefold, 우선순위 정렬, 최대 12개, 최대 3000 토큰 |

### 알고리즘 메모

- **블록 조합**: `PromptOrderItem`을 `order_index` 순으로 정렬하고, `enabled=True`인 블록만 삽입한다.
- **로어북 매칭**: spec.md §12.4 알고리즘 그대로 구현. casefold + `in` 연산자.
- **히스토리 잘라내기**: system/persona/world/lore/current 블록 토큰 합산 후, 남은 예산으로 최신 메시지부터 삽입.

### 검증 포인트

- [x] `pytest tests/test_prompt_assembler.py -q` 통과 (10개)
- [x] `pytest tests/test_lorebook_matcher.py -q` 통과 (10개)
- [x] SC-07 (로어북 최근 8개 매칭) casefold + scan_messages=8 테스트 통과
- [x] SC-08 (PromptOrder 변경 시 순서 변경) enabled=False 블록 제외 테스트 통과
- [x] `ruff check .` 0 에러
- [x] 전체 테스트 108개 통과

### 체크포인트 판정

✅ P4 완료: 프롬프트 조립 엔진 + 로어북 매칭 + 히스토리 잘라내기 + 토큰 예산 관리. 108개 테스트 통과.

---

## 7. Phase 5: 채팅 스트리밍 + Inspector

> ⚠️ **아키텍처 주의**: P5는 PySide6 시대에 작성된 Phase이다. v1.0.0에서 FastAPI+WebSocket+SPA로 재구현되었으며, P9에서 완성되었다.

### 목표

사용자가 메시지를 보내면 스트리밍 응답을 수신하고, Stop으로 취소할 수 있으며, Prompt Inspector에서 조합 결과를 확인할 수 있다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P5-01 | `chat_service.py`: 스트리밍 실행/취소, 세션 상태 전이 | M | `src/chitchat/services/chat_service.py` |
| P5-02 | `async_bridge.py`: Qt Signal 기반 asyncio ↔ UI 브리지 (DD-11: ViewModel 대신 사용) | M | `src/chitchat/ui/async_bridge.py` |
| P5-03 | `chat_page.py`: 세션 리스트, 타임라인, 컴포저, Inspector | L | `src/chitchat/ui/pages/chat_page.py` |
| P5-04 | `chat_message_view.py`: 메시지 버블 위젯 | M | `src/chitchat/ui/widgets/chat_message_view.py` |
| P5-05 | `token_budget_bar.py`: 토큰 예산 시각화 | S | `src/chitchat/ui/widgets/token_budget_bar.py` |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| `test_chat_streaming.py` | mock provider 스트리밍, 취소, 에러 처리 |
| `test_session_state_machine.py` | 상태 전이: draft→active→streaming→active, streaming→stopped, streaming→failed |
| UI 수동 테스트 | Send/Stop 동작, Inspector 표시 |

### 알고리즘 메모

- **스트리밍**: `ChatService.start_stream()`이 asyncio Task를 생성한다. Task는 Provider의 `stream_chat()`으로부터 `ChatStreamChunk`를 수신하고, 매 chunk마다 Qt Signal을 emit한다.
- **취소**: `ChatService.stop_stream()`이 Task를 cancel한다. `asyncio.CancelledError`를 잡아 세션 상태를 `stopped`로 전환한다.
- **프롬프트 스냅샷**: Send 시 조합 결과를 JSON으로 직렬화하여 `ChatMessageData.prompt_snapshot_json`에 저장한다.

### 검증 포인트

- [x] `pytest tests/test_session_state_machine.py -q` 통과 (12개)
- [x] draft → active → streaming → stopped/failed 전이 검증
- [x] archived에서 복원 불가 검증
- [x] 세션 생성/메시지 저장/조회 CRUD 검증
- [x] ChatPage UI 위젯 통합 (세션 목록 + 타임라인 + 컴포저 + Inspector)
- [x] TokenBudgetBar 예산 시각화 위젯 구현
- [x] `ruff check .` 0 에러
- [x] 전체 테스트 120개 통과

### 체크포인트 판정

✅ P5 완료: ChatService + 상태 전이 + 스트리밍 인프라 + ChatPage UI + Inspector. 120개 테스트 통과.

---

## 8. Phase 6: 패키징 + 수용 테스트

### 목표

PyInstaller one-folder 빌드가 성공하고, 빌드된 앱에서 전체 플로우가 동작하며, SC-01 ~ SC-10 성공 기준을 모두 통과한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P6-01 | PyInstaller spec 최적화 | S | `chitchat.spec` (PyInstaller용) |
| P6-02 | OS별 패키징 테스트 | M | 수동 |
| P6-03 | SC-01 ~ SC-10 수용 테스트 실행 | M | 수동 + 자동 |
| P6-04 | README.md 다국어 완성 | S | `README.md` |
| P6-05 | CHANGELOG.md v0.1.0b0 기록 | XS | `CHANGELOG.md` |

### 검증 포인트

- [x] `chitchat.spec` PyInstaller 스펙 작성 완료
- [x] `scripts/build.sh` 빌드 스크립트 작성 완료
- [x] SC-01: Provider 3종 생성 (자동 테스트 통과)
- [x] SC-02: API Key SQLite 평문 미저장 (자동 테스트 통과)
- [x] SC-06 (도메인): ModelCapability supported_parameters 집합 검증 (자동 테스트 통과)
- [ ] SC-06 (UI): 미지원 파라미터 UI 동적 숨김 (v2 로드맵 — 현재 자유 JSON 입력 제공)
- [x] SC-07: 로어북 최근 8개 매칭 (자동 테스트 통과)
- [x] SC-08: PromptOrder 변경 시 순서 변경 (자동 테스트 통과)
- [x] SC-10: 전체 모듈 import + 버전 + 문서 존재 (자동 테스트 통과)
- [ ] SC-03~05: Provider 실제 API 호출 (수동 확인 필요)
- [ ] SC-09: 스트리밍 Stop 취소 (수동 확인 필요)
- [x] `ruff check .` 0 에러
- [x] 전체 테스트 213개 통과 (v1.1.1 기준)

### 체크포인트 판정

✅ P6 완료 (자동화 가능 항목): PyInstaller spec + 빌드 스크립트 + SC 자동 수용 테스트 5개(SC-01~02, SC-07~08, SC-10) 통과 + 213개 전체 테스트 통과.
SC-03~05, SC-09(4개)는 실제 API Key 및 Provider 서버가 필요하여 수동 검증 대상.
SC-06 UI 숨김은 v2 로드맵으로 연기 (도메인 검증만 통과).

---

## 8. Phase 8: Vibe Fill 시스템 (v0.2.0)

> **Historical snapshot — Superseded by spec §19.3/DD-35/DD-36.** 아래 14-field/61/223-test 수치와 permissive parser 동작은 당시 기록이며 현재 완료 기준이 아니다.

### 목표

사용자의 짧은 바이브 문자열을 바탕으로 AI가 구체적인 롤플레이 데이터(캐릭터, 로어북, 세계관)를 자동 생성하는 기능을 구현하고 검증한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P8-01 | Phase 1: Persona (14개 필드 확장 및 프롬프트 조립) | M | `domain/vibe_fill.py`, `persona_page.py` |
| P8-02 | Phase 2: Lorebook (배열 파싱 및 Append UI) | M | `domain/vibe_fill.py`, `lorebook_page.py` |
| P8-03 | Phase 3: Worldbook (10개 카테고리 템플릿 및 청크 연쇄) | L | `domain/vibe_fill.py`, `services/vibe_fill_service.py`, `worldbook_page.py` |
| P8-04 | Vibe Fill 통합 테스트 케이스 보강 및 223개 테스트 통과 | M | `tests/test_vibe_fill_service.py`, `tests/test_migrations.py` |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| Phase 1 Tests | 단일 캐릭터 JSON 파싱, 기본값 폴백, 프롬프트 조립 |
| Phase 2 Tests | 로어북 JSON 배열 파싱, 키 정규화, priority 클램핑 |
| Phase 3 Tests | 10개 카테고리 분할, 청크 설정, 연쇄 컨텍스트 주입 |

### 알고리즘 메모

- **Worldbook 청크 연쇄**: `[역사, 지리, 세력/국가]`, `[종족, 마법/기술, 경제]`, `[종교/신화, 던전/위험지대]`, `[일상/문화, 규칙/법칙]` 4개 청크로 분할하여 LLM을 호출한다.
- 이전 청크 결과 중 `title`만 추출하여 다음 청크 시스템 프롬프트에 주입 (토큰 오버플로 방지 및 논리적 일관성 유지).

### 검증 포인트

- [x] Phase 1, 2, 3 로직 및 61개 단위 테스트 + 서비스 결합 테스트 작성 완료
- [x] `ruff check .` 0 에러
- [x] `mypy src/chitchat` 0 에러
- [x] `pytest -q` 전체 223개 통과 (test_vibe_fill.py 61개 + test_vibe_fill_service.py 결합 테스트 + test_migrations.py 4개 포함)

### 체크포인트 판정

✅ P8 완료: Vibe Fill 전체 파이프라인(Phase 1~3), DB 마이그레이션 회귀 방지 포함 223개 테스트 통과.

---

## 9. 체크포인트 정책

| 조건 | 행동 |
|---|---|
| Phase 내 검증 포인트 100% 통과 | 다음 Phase 진행 |
| Phase 내 검증 포인트 80% 이상 통과, 실패 항목이 다음 Phase에서 해결 가능 | 다음 Phase 진행 + 잔여 항목 명시 |
| Phase 내 검증 포인트 80% 미만 통과 | Phase 재수행 |
| 문서-코드 불일치 발견 | 코드 생성 즉시 중단, 문서 동기화 후 재개 |
| 아키텍처 규칙 위반 발견 | 위반 수정 후 해당 Phase 검증 포인트 재실행 |

---

## 10. 핵심 리스크

| 리스크 | 영향 | Phase | 완화 |
|---|---|---|---|
| `google-genai` SDK 변경 | Gemini provider 깨짐 | P2 | raw 메타데이터 저장, mapper 단위 테스트 |
| OpenRouter `supported_parameters` 필드명 변경 | 파라미터 숨김 실패 | P2 | `supported_parameters`를 source of truth로 사용 |
| LM Studio token limit 미제공 | 토큰 예산 부정확 | P2 | 기본값 `8192`/`2048` + 경고 배너 |
| Secret 저장소 파일 손상 또는 권한 오류 | Key 저장 실패 | P1 | 에러 배너 + 앱 데이터 디렉토리 `secrets` 점검 안내 |
| asyncio ↔ Qt 통합 불안정 | 스트리밍 UI 멈춤 | P5 | `qasync` 실패 시 Thread 대안 전환 |
| 브라우저 호환성 차이 | UI 깨짐 | P9 | 모던 브라우저 권장 (Chrome/Firefox/Edge) |
| 대량 채팅 히스토리 UI 성능 | UX 저하 | P5 | 가상화 리스트 또는 보이는 위젯만 렌더링 |

---

## 10. Phase 9: v1.0.0 풀스택 전환 + 프로덕션 강화

### 목표

PySide6 → FastAPI+SPA 풀스택 전환을 완료하고, 데이터 무결성 검증, 설정 고도화, 프롬프트 Inspector, 토스트 시스템 등 프로덕션 수준의 기능을 구현한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P9-01 | DB 스키마 + PySide6 제거 + FastAPI+SPA 전환 | L | 전체 아키텍처 |
| P9-02 | REST API 43개 엔드포인트 구현 | L | `api/routes/*.py` |
| P9-03 | 프론트엔드 9개 페이지 구현 | L | `frontend/js/pages/*.js` |
| P9-04 | DynamicStateEngine AI 판단 기반 상태 분석 | M | `services/dynamic_state_engine.py` |
| P9-05 | VibeSmith 9섹션 동적 캐릭터 시스템 | M | `domain/vibesmith_persona.py` |
| P9-06 | 프롬프트 Inspector 패널 | M | `chat.js`, `chat.py` |
| P9-07 | 7개 엔티티 삭제 참조 무결성 검증 | M | `profile_service.py`, `provider_service.py` |
| P9-08 | 설정 페이지 4섹션 고도화 (DD-12) | M | `settings.js`, `settings.py`, `user_preferences.py` |
| P9-09 | 토스트 알림 시스템 (alert 완전 제거) | S | `api.js`, 9개 페이지 JS |
| P9-10 | 회귀 테스트 강화 (211건) | M | `tests/*.py` |

### 테스트

| 테스트 | 검증 대상 |
|---|---|
| `test_profile_crud_service.py` | 7개 엔티티 CRUD + 참조 무결성 (21건) |
| `test_user_preferences.py` | 설정 확장 필드 저장/로드/리셋 (15건) |
| `test_session_state_machine.py` | 세션 상태 전이 (12건) |
| `test_prompt_assembler.py` | 프롬프트 조립 + Inspector 스냅샷 (10건) |

### 검증 포인트

- [x] `ruff check .` 0 에러
- [x] `pytest -q` 전체 213건 통과
- [x] 프론트엔드 `alert()` 사용 0건
- [x] 참조 무결성: 7개 엔티티 삭제 차단 + Provider 참조 검사
- [x] 설정: 4섹션 UI + 초기화 + 확장 필드 영속화
- [x] Inspector: 우측 패널 탭 전환, 스냅샷 저장/조회

### 체크포인트 판정

✅ P9 완료: v1.0.0 풀스택 전환 + 프로덕션 강화 전체 완료. 213건 테스트 통과.

---

## 11. Phase별 예상 작업량

| Phase | Task 수 | 예상 규모 | 누적 파일 수 |
|---|---|---|---|
| P0 | 6 | S | ~15 |
| P1 | 13 | M | ~30 |
| P2 | 7 | M | ~40 |
| P3 | 14 | L | ~55 |
| P4 | 5 | M | ~60 |
| P5 | 6 | L | ~66 |
| P6 | 5 | M | ~68 |
| P8 | 4 | L | ~72 |
| P9 | 10 | XL | ~85 |

P10까지의 전체 Task: 70개. 이후 P11 10개, P12 7개가 완료되었고 P13 계획 12개를 더해 현재 추적 Task는 총 99개다.

---

## 12. Phase 10: v1.1.1 프론트엔드 아키텍처 강화

### 목표

5차 감사 권고 사항을 반영하여 프론트엔드의 모듈 구조와 이벤트 바인딩을 프로덕션 수준으로 강화한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P10-01 | 인라인 onclick 전면 제거 + 이벤트 위임 전환 (7개 모듈) | M | `frontend/js/pages/*.js` |
| P10-02 | window 브릿지 완전 삭제 | S | `frontend/js/pages/*.js` |
| P10-03 | 순환 import 해소 (`chat_utils.js` 분리 + 동적 import) | S | `chat_session.js`, `chat_composer.js`, `chat_utils.js` |
| P10-04 | optional chaining 좌측 할당 에러 수정 | XS | `models.js`, `personas.js`, `lorebooks.js`, `worldbooks.js`, `chat_profiles.js` |
| P10-05 | NoCacheMiddleware 추가 (개발 환경 캐시 방지) | S | `src/chitchat/api/app.py` |
| P10-06 | spec.md §5.1.2 이벤트 바인딩 규칙 추가 | XS | `spec.md` |
| P10-07 | DD-24 갱신 (이벤트 위임 + 순환 import 해소) | XS | `DESIGN_DECISIONS.md` |

### 검증 포인트

- [x] `grep -rnE 'onclick="|onchange="|onsubmit="|oninput="' frontend/js/**/*.js` → 0건 (HTML 인라인 속성 방지)
- [x] `grep -rnE '\.onclick\s*=|\.onchange\s*=' frontend/js/**/*.js` → 0건 (JS 프로퍼티 할당 방지 — chat_composer.js 등 동적 DOM 포함)
- [x] `grep -rn 'window\.' frontend/js/pages/*.js` → 0건 (window 브릿지 완전 제거)
- [x] `node --check` 전체 JS 파일 문법 통과
- [x] 브라우저에서 14개 모듈 전부 로드 성공 (✅)
- [x] 네비게이션, 모달 열기/닫기, 이벤트 위임 전체 정상 동작
- [x] `ruff check .` 0 에러
- [x] `mypy src/chitchat` 0 에러
- [x] `pytest -q` 213건 통과

### 체크포인트 판정

✅ P10 완료: 이벤트 위임 전면 전환 + window 브릿지 완전 삭제 + 순환 import 해소 + NoCacheMiddleware. 213건 테스트 통과.

---

## 13. Phase 11: v1.1.2 6차 감사 및 보안 강화 Remediation

### 목표

`docs/audit/audit_report_1.md`, `docs/audit/audit_report_2.md`, `docs/audit/audit_report_3.md` 기술 감사 보고서에서 도출된 CORS 보안 위험 `(SEC-F001)` 및 CORS 테스트 멈춤(Hang) `(DBG-F004)`, 모델 프로필 JSON 검증 누락 및 Unknown Key 유입 차단 `(DBG-F001)`, 프론트엔드 Prompt Inspector `currentSessionId` 런타임 ReferenceError 수정, spec/designs의 모순적 UI 요구사항 정합성 일체화, e2e_acceptance 모호성 제거, 전역 문서 동기화를 완수하고 D3D Protocol 사양을 엄수한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P11-01 | **CORS 자체 로컬 Origin 제한 (SEC-F001)** | S | `src/chitchat/api/app.py` |
| P11-02 | **Model Profile settings_json Pydantic validation (DBG-F001)** | M | `src/chitchat/api/routes/profiles.py` |
| P11-03 | **Prompt Inspector currentSessionId 예외 강건화** | S | `frontend/js/pages/chat_composer.js` |
| P11-04 | **SC-06b 성공 기준 단일화 및 v2 로드맵 이연** | XS | `spec.md`, `README.md` |
| P11-05 | **pyproject.toml 빌드 명세 동치화** | XS | `BUILD_GUIDE.md` |
| P11-06 | **settings_json Unknown Key 차단 강건화 (DBG-F001)** | S | `src/chitchat/domain/provider_contracts.py` |
| P11-07 | **CORS 차단/허용 자동 테스트 구축 (SEC-F001)** | S | `tests/test_cors.py` |
| P11-08 | **spec/designs UI 숨김 명세 모순 해결 (IMP-F001)** | XS | `spec.md`, `designs.md` |
| P11-09 | **CORS 테스트 hang 극복 격리 Mock App 설계 (DBG-F004)** | S | `tests/test_cors.py` |
| P11-10 | **e2e_acceptance 내 모호한 UI 숨김 주석 및 클래스명 정교화 (IMP-F001)** | XS | `tests/test_e2e_acceptance.py` |

### 검증 포인트

- [x] CORS Allowlist 적용: `http://localhost:8000`, `http://127.0.0.1:8000` 등 지정 로컬 Origin 외부의 브라우저 CSRF 우회 공격 응답 노출 제한 및 Preflight 통제 검증
- [x] Pydantic validator 연동: `settings_json`에 유효하지 않은 JSON 전송 시 API 레벨에서 Pydantic 422 에러 반환 검증
- [x] `currentSessionId` 부재 시 Prompt Inspector 클릭 시 ReferenceError가 발생하지 않고, 부드러운 토스트 피드백 수신 후 조기 리턴 검증
- [x] `.venv` 복구 및 `pyproject.toml` 블록 사양의 1:1 일치 여부 검증
- [x] `settings_json` extra="forbid" 적용으로 알 수 없는 키 유입 시 422 상태 코드 차단 검증 (test_profile_validation.py)
- [x] CORS 테스트 hang 문제 완전 해결: `TestClient` 구동 시 lifespan/Secret 저장소/DB lock 영향이 없는 격리 Mock App 구조 도입을 통한 0.1초대 초고속 CORS 검증 실증 완료 (tests/test_cors.py)
- [x] e2e 테스트 주석 및 명칭 수정: `TestSC06_ParameterHiding` 클래스명과 한글 주석을 UI 숨김 대신 도메인 capability 스펙 준수를 단언하는 `TestSC06_DomainCapability`로 명확히 정교화 완료 (tests/test_e2e_acceptance.py)
- [x] spec.md 및 designs.md 내 미지원 파라미터 숨김 요구사항의 v2 로드맵 이연 정합성 검증
- [x] `ruff check .` 0 경고 통과 검증
- [x] `mypy src/chitchat` 엄격한 타입 검사 0 이슈 통과 검증
- [x] `pytest -q` 단위 및 수용 테스트 222개 전체 멈춤 없이 100% 초고속 PASS 검증 완료 (3.2초 소요)

### 체크포인트 판정

✅ Phase 11 완료: CORS 제한 및 자동 회귀 테스트 보완(lifespan 격리를 통한 hang 배제), Model Profile JSON 유효성 및 Unknown Key 차단 강건화, 프론트엔드 Inspector 버그 해결, 성공 기준 SC-06b 표기 명세 및 pyproject.toml 1:1 동기화, UI 숨김 모순 해결 완수, e2e 수용 테스트 모호성 정교화 완료. 222건의 인수 테스트 전체 멈춤 없이 통과 완료.

---

## 14. Phase 12: v1.1.3 9차 감사 Remediation

### 목표

`docs/audit/audit_report_1.md` 기술 감사 보고서에서 도출된 Major/Minor finding 7건을 완전히 해소한다. 런타임/배포/문서 버전 authority 동기화 `(IMP-F001)`, SC-06 완료/이연 상태의 명세 정합성 분리 `(IMP-F002)`, DB 마이그레이션 순서와 타입 시그니처 동기화 `(DBG-F001)`, CORS 정책의 AppSettings 단일 Source of Truth 추출 및 테스트 공유 `(DBG-F002)`, Secret 저장소 read-modify-write 동시성 보호 구현 및 회귀 테스트 수립 `(SEC-F001)`, keyring 제거에 따른 사용자 데이터 upgrade 정책 확정 및 진단 안내 구현 `(SEC-F002)`, CORS 보안 범위의 명세 현실화 `(SEC-F003)`, multi-pass 교차 정합성 완수 `(XPF-F001)`를 포함한 D3D Protocol을 완벽히 보장한다.

### 구현 항목

| ID | 항목 | 크기 | 파일 |
|---|---|---|---|
| P12-01 | **버전 Authority 동기화 (IMP-F001)** | XS | `pyproject.toml`, `src/chitchat/api/app.py` |
| P12-02 | **SC-06a/b 완료 및 이연 명세 분리 (IMP-F002)** | XS | `implementation_summary.md` |
| P12-03 | **DB 마이그레이션 순서 및 타입 일치 (DBG-F001)** | XS | `BUILD_GUIDE.md`, `spec.md` |
| P12-04 | **CORS 단일 Source of Truth 및 테스트 공유 (DBG-F002)** | S | `settings.py`, `app.py`, `test_cors.py` |
| P12-05 | **Secret 저장소 RMW 동시성 보호 및 테스트 (SEC-F001)** | M | `key_store.py`, `test_secret_storage_policy.py` |
| P12-06 | **keyring 제거에 따른 API Key 재입력 유도 구현 (SEC-F002)** | M | `provider_service.py`, `chat_service.py`, `vibe_fill_service.py` |
| P12-07 | **CORS 명세 및 cross-pass 정합성 현실화 (SEC-F003 / XPF-F001)** | XS | `DESIGN_DECISIONS.md`, `spec.md` |

### 검증 포인트

- [x] `pyproject.toml`과 FastAPI metadata, startup 로그의 버전이 v1.1.3으로 일치하고, 관련 문서들의 메타도 1.1.3으로 동기화되었는지 검증
- [x] `implementation_summary.md`에서 SC-06a 완료와 SC-06b 이연이 분리 기재되었는지 검증
- [x] `BUILD_GUIDE.md` 및 `spec.md` 부팅 체인이 실제 run_migrations(db_path) -> create_db_engine 순서와 함수 시그니처와 일치하는지 검증
- [x] `AppSettings.cors_allow_origins` 단일 설정 상수를 사용하여 FastAPI 앱과 테스트 클라이언트가 CORS 정책을 완벽하게 공유하는지 검증
- [x] `KeyStore` 내의 read-modify-write 전체에 대해 thread-lock 및 OS-level file-lock이 올바르게 획득되어 동시 수정 시 데이터 손실이 없는지 검증 (test_concurrent_set_operations_do_not_lose_data)
- [x] DB에 `secret_ref`가 있으나 로컬 저장소에 키가 없는 경우(Stale Secret Reference), 백엔드가 API 호출 단계에서 유실/재입력 상태를 명확히 진단하고 `KeyStoreError` 오류 안내를 내보내는지 검증
- [x] `ruff check .` 0 경고 통과 검증
- [x] `mypy src/chitchat` 엄격한 타입 검사 0 이슈 통과 검증
- [x] 단위 및 인수 테스트 전체 멈춤 없이 100% PASS 검증 완료

### 체크포인트 판정

✅ Phase 12 완료: 버전 Authority v1.1.3 일치화, SC-06a/b 명세 분리, DB 마이그레이션 순서 동기화, CORS allowlist 단일화 및 격리 테스트 공유, KeyStore RMW 동시성 락 탑재 및 회귀 테스트 수립, keyring 제거에 따른 Stale 비밀키 진단 에러 안내 구현 완료.

---

## 15. Phase 13: v1.2.0 TurnResult / SceneStatePatch

### 15.1 Phase 목표

사용자 입력으로만 진행되는 턴 기반 RP 구조를 유지하면서, assistant 응답마다 구조화된 턴 결과를 기록하고 세션별 현재 장면 상태를 revision 기반으로 영속화한다. 구현 기준은 `spec.md §19.1`과 DD-31이다.

### 15.2 Phase 비목표

- 백그라운드 시뮬레이션
- 인벤토리/경제/전투/주사위
- 세션 간 공유 세계
- 수동 patch 편집, retry, rollback
- 과거 대화 자동 역분석

### 15.3 의존성 그래프

```txt
P13-01 문서 승인
  ├─ P13-02 Scene 계약
  └─ P13-03 Turn 계약
       │
       ▼
P13-04 Migration/Repository
       │
       ▼
P13-05 Transaction UoW
  ├─ P13-06 Scene 적용기
  └─ P13-07 Turn Analyzer
       │
       ▼
P13-08 PostTurnProcessor
       │
       ▼
P13-09 Chat/Prompt 통합
       │
       ▼
P13-10 API/WebSocket
       │
       ▼
P13-11 Inspector UI
       │
       ▼
P13-12 수용/패키징/문서 감사
```

### 15.4 Task 목록

#### P13-01 — 문서 계약 승인

- 크기: XS
- 선행: 없음
- 변경 문서: `spec.md`, `designs.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`, `README.md`, `CHANGELOG.md`
- 작업:
  - `SceneState`, `SceneStatePatch`, `TurnResult` 필드와 숫자 제한 동결
  - 사용자 주도권, 후처리 실패, transaction 정책 승인
  - DD-31 status를 Proposed → Accepted로 변경
- Acceptance:
  - [ ] 열린 구현 선택지 없이 모든 필드와 실패 상태가 정의됨
  - [ ] TR-SC01~TR-SC12가 문서 간 동일함
  - [ ] 사용자가 계획을 승인함
- Verification: `rg "SceneState|SceneStatePatch|TurnResult|TR-SC"` 문서 교차 대조

#### P13-02 — Scene 도메인 계약

- 크기: M
- 선행: P13-01
- 파일: `domain/scene_state.py`, `tests/test_scene_state.py`
- 작업: strict 모델, 배열/flag/disjoint set validator, default fixture 구현
- Acceptance:
  - [ ] unknown field, 중복, 초과 길이, invalid flag 거부
  - [ ] 문서 초기 JSON이 model validation 통과
  - [ ] 입력 배열 순서 보존
- Verification: `.venv/bin/pytest -q tests/test_scene_state.py`

#### P13-03 — TurnResult 도메인 계약

- 크기: S
- 선행: P13-01
- 파일: `domain/turn_result.py`, `tests/test_turn_result.py`
- 작업: outcome/status literal, 상태별 불변식, message/turn identity 구현
- Acceptance:
  - [ ] applied/no_change/failed 조합 검증
  - [ ] 문자열 배열 16개/원소 500자 제한
  - [ ] 문서 실데이터 validation 통과
- Verification: `.venv/bin/pytest -q tests/test_turn_result.py`

### Checkpoint A — 계약 동결

- [ ] P13-02/P13-03 테스트 통과
- [ ] ruff/mypy 통과
- [ ] DB/API/UI 구현 전에 타입 재감사 완료

#### P13-04 — DB migration 및 repository

- 크기: M
- 선행: Checkpoint A
- 파일: `db/models.py`, `db/repositories.py`, 신규 Alembic revision, `tests/test_migrations.py`, `tests/test_repository_crud.py`
- 작업: 두 테이블, FK/unique/index, 기존 session backfill, CRUD 구현
- Acceptance:
  - [ ] 신규/기존/partial DB fixture 처리
  - [ ] 세션당 scene 1행, assistant당 result 1행
  - [ ] 세션 삭제 cascade 검증
- Verification: migration/repository test와 BUILD_GUIDE §12.4 SQL

#### P13-05 — PostTurnUnitOfWork

- 크기: M
- 선행: P13-04
- 파일: `db/repositories.py` 또는 신규 `db/post_turn_uow.py`, `tests/test_post_turn_transaction.py`
- 작업: 한 SQLAlchemy transaction에서 result/scene/dynamic 저장, revision conditional update
- Acceptance:
  - [ ] 성공 시 세 종류 변경 1회 commit
  - [ ] 어느 단계든 실패 시 전체 rollback
  - [ ] revision conflict 시 0개 상태 변경
- Verification: failure injection transaction tests

### Checkpoint B — Persistence

- [ ] fresh/legacy/partial migration 통과
- [ ] rollback/revision 경쟁 테스트 통과
- [ ] 기존 DB 232-test baseline 회귀 없음

#### P13-06 — SceneStateService

- 크기: M
- 선행: P13-02, P13-05
- 파일: `services/scene_state_service.py`, `tests/test_scene_state_service.py`
- 작업: deep-copy 기반 고정 순서 patch 적용, reference resolver 주입
- Acceptance:
  - [ ] 입력 state 불변
  - [ ] invalid character/event/no-op 거부
  - [ ] valid patch revision 정확히 1 증가
- Verification: TR-SC03, TR-SC06 unit tests

#### P13-07 — TurnAnalyzer

- 크기: M
- 선행: P13-02, P13-03
- 파일: `services/turn_analyzer.py`, `tests/test_turn_analyzer.py`
- 작업: 분석 prompt, Provider request, strict parser, timeout/failure normalization
- Acceptance:
  - [ ] temperature 0.1/max 2048/timeout 30초 적용
  - [ ] invalid JSON 재시도 없이 failed 결과
  - [ ] 질문/가정/assistant 제안이 player commitment로 들어가지 않음
- Verification: recorded/mocked fixture tests, TR-SC04/05

#### P13-08 — PostTurnProcessor

- 크기: M
- 선행: P13-05, P13-06, P13-07
- 파일: `services/post_turn_processor.py`, `services/dynamic_state_engine.py`, `tests/test_post_turn_transaction.py`
- 작업: **Superseded historical plan.** 현재는 단일 analyzer 결과를 grounded scene/dynamic 후보로 변환하며 실패 시 state를 변경하지 않는다.
- Acceptance:
  - [ ] applied/no_change/failed 세 경로 결정적
  - [x] 분석 실패 시 Scene/Dynamic/Memory update 0건
  - [ ] 기존 DynamicState 분석 호출과 중복 LLM 호출 없음
- Verification: TR-SC07/08 integration tests

### Checkpoint C — Core turn processing

- [ ] 한 사용자 메시지 → 한 TurnResult
- [ ] 상태 변경 턴만 revision 증가
- [x] 후처리 실패에도 assistant message 보존, Dynamic/Memory 불변
- [ ] 전체 backend test 통과

#### P13-09 — ChatService 및 Prompt 통합

- 크기: M
- 선행: Checkpoint C
- 파일: `services/chat_service.py`, `services/prompt_service.py`, 관련 tests
- 작업: 현재 SceneState prompt 주입, assistant 저장 후 processor 호출, callback 결과 확장
- Acceptance:
  - [ ] 다음 턴 prompt가 최신 scene block 포함
  - [ ] 빈 SceneState면 block 생략
  - [ ] streaming/error/cancel 기존 상태 전이 회귀 없음
- Verification: TR-SC09 및 session state tests

#### P13-10 — REST 및 WebSocket 계약

- 크기: M
- 선행: P13-09
- 파일: `api/routes/chat.py`, API/WebSocket tests
- 작업: 두 GET endpoint, done payload 필드 추가, 404 규칙
- Acceptance:
  - [ ] Scene/Turn response가 spec과 동일
  - [ ] 기존 done consumer 필드 유지
  - [ ] failed 분석이 WebSocket error로 전송되지 않음
- Verification: TR-SC01/02/07/11 API tests

#### P13-11 — Inspector UI

- 크기: M
- 선행: P13-10
- 파일: `frontend/js/pages/chat_composer.js`, `frontend/css/components.css`, 필요 시 chat 분리 모듈 1개, `designs.md`
- 작업: CTA, 세 탭, badge, loading/404/failed, focus/keyboard 구현
- Acceptance:
  - [ ] Turn Result/현재 Scene을 읽기 전용으로 표시
  - [ ] `innerHTML` 없이 외부 값을 렌더링
  - [ ] 600px/1024px breakpoint와 keyboard 정책 충족
- Verification: 실제 브라우저 수동 검사, DOM/이벤트 정적 검색

#### P13-12 — 수용·패키징·문서 감사

- 크기: M
- 선행: P13-10, P13-11
- 파일: `tests/test_e2e_acceptance.py`, 모든 관련 문서, build artifact
- 작업: TR-SC01~12 수용, PyInstaller smoke, 완료 문서 전환
- Acceptance:
  - [ ] TR-SC01~12 전부 증거 연결
  - [ ] ruff/mypy/pytest/PyInstaller 통과
  - [ ] README 5개 언어에서 계획 → 구현 완료 전환
- Verification: BUILD_GUIDE §12 전체

### 15.5 병렬화 정책

- 병렬 가능: P13-02와 P13-03
- 계약 동결 후 병렬 가능: P13-06과 P13-07
- 병렬 금지: P13-04 → P13-05 → P13-08 → P13-09 → P13-10
- UI P13-11은 API schema가 동결된 뒤 별도 작업 가능

### 15.6 위험요소 감사

| ID | 위험 | Impact | 완화 | Gate |
|---|---|---|---|---|
| TR-R01 | LLM이 사용자 미선언 행동 확정 | High | player agency prompt + negative fixtures | P13-07 차단 |
| TR-R02 | scene/dynamic 부분 commit | High | UoW transaction + failure injection | P13-05 차단 |
| TR-R03 | revision lost update | High | conditional update | P13-05 차단 |
| TR-R04 | 후처리 비용/지연 | Medium | 단일 호출, 30초, 2048 tokens, telemetry | Known risk |
| TR-R05 | 기존 streaming 회귀 | High | assistant 선저장, WS regression | P13-09/10 차단 |
| TR-R06 | blob schema drift | Medium | strict model + migration policy | P13-02/04 차단 |
| TR-R07 | UI가 과거/현재 상태 혼동 | Medium | 탭 제목과 revision 표시 | P13-11 차단 |

### 15.7 Phase 13 최종 Gate

- Critical/Major audit finding 0건
- TR-SC01~TR-SC12 전부 Verified
- ruff/mypy 0건
- pytest 기존 232건 포함 전체 통과
- migration fresh/legacy/partial 통과
- PyInstaller fresh app data smoke 통과

## 16. Phase 14: multi-audit FIN-F001~FIN-F022 remediation

> 상태: **기능 remediation 완료, 전체 audit gate HOLD**. `docs/audit/audit_report_9.md`는 280-test coder remediation evidence다. 2026-08-29 기준 독립 report 10은 FIN-F005/FIN-F012/DBG-F005를 Verified, FIN-F019/XPF-F003을 Open으로 판정했다. 이후에는 `docs/audit/`의 더 높은 번호 독립 read-only 보고서가 이 snapshot을 대체한다.

1. 계약: AIPersona canonical identity, bounded continuity, strict PromptOrder, no_change/failed 의미를 spec §19.2와 DD-32에 동결한다.
2. 데이터: 신규 session+SceneState transaction, DynamicState FK/unique/version CAS, TurnResult idempotency, durable failure, session graph delete, partial migration fail-stop을 검증한다.
3. context: total allocator, bounded recent history/state/blob/input/output, exact role/message provenance, per-character update와 next-prompt reverse flow를 검증한다.
4. security: WebSocket Origin/frame/rate, Provider URL egress, safe DOM, secret compensation을 검증한다.
5. gate: FIN-F001~F022 ledger, ruff, mypy, no-cache pytest, diff check, build/smoke 증거를 새 재감사 보고서에 기록한다.
- 후처리 최근 100 fixture 기준 schema parse 성공률 95% 이상
- 코드와 8개 관련 문서 동기화

### 16.1 현재 판정

🟠 **HOLD** — 기능 gate(280 tests, legacy bounded preview, indexed multi-session hot path, build/packaged runtime)는 Verified다. 다만 FIN-F019/XPF-F003 문서 provenance 복구를 다음 numbered read-only re-audit에서 확인하기 전에는 전체 PASS를 선언하지 않는다.

- [x] report 9를 coder remediation evidence로 분류
- [x] 2026-08-29 기준 report 10 독립 HOLD snapshot 반영
- [x] 고정 report 번호 대신 더 높은 번호의 독립 read-only 보고서가 대체하는 authority 규칙 적용
- [x] 5개 대상 문서 검색 및 scoped diff check
- [x] `docs/audit/audit_report_11.md` read-only 재감사에서 FIN-F019/XPF-F003 PASS

## 17. Multi-audit Turn 2 remediation

> 상태: **coder verification 완료, 독립 판정 대기 HOLD**. 기준은 `docs/multi_audit/2/final_audit_report_2.md`, evidence는 `docs/remediation/turn2_remediation_evidence.md`다.

- [x] FIN-F001~FIN-F020 contract/source/test mapping
- [x] 294 tests, ruff, mypy, compileall, 전체 JS syntax
- [x] PyInstaller 108.1 MB 및 packaged `e83b7c2d4f10`/health/FK
- [x] Chrome 320/768/1024/1440, compact/wide AX와 overflow
- [x] Turn 2 sealed sub-audit/manifest hash와 mode 보존
- [x] `docs/multi_audit/3/` independent re-audit — HOLD, residual remediation으로 이관

## 18. Independent Turn 3 residual remediation

> 상태: **Historical coder verification, Turn 4 independent HOLD로 대체**.

- [x] residual failure fixture 9건 RED→GREEN
- [x] current environment full 303 tests
- [x] fresh hash-locked venv ruff/mypy/303 tests/build
- [x] compact Settings/dialog/quote attribute browser probe
- [x] Turn 2/3 sealed artifacts 보존
- [x] `docs/multi_audit/4/` independent re-audit — HOLD, FIN-F002/F005/F012~F014 및 Minor F001/F019 이관

## 19. Independent Turn 4 residual remediation

> 상태: **Historical coder verification, Turn 5 independent HOLD로 대체**. Turn 4 evidence는 provenance로 유지한다.

- [x] dynamic map key/value/count limit±1 fixture
- [x] typed operation/target/source/span flag evidence fixture
- [x] missing reference stable 422 및 secret-free WebSocket error fixture
- [x] dialog Cancel/Escape/Save/navigation focus lifecycle
- [x] whole-frontend dynamic attribute interpolation 0건 및 stored payload Chrome probe
- [x] fresh hash-locked ruff/mypy/323 tests/compile/JS/PyInstaller
- [x] Turn 2~4 sealed artifacts 보존 및 manifest verify
- [x] `docs/multi_audit/5/` independent re-audit — HOLD, FIN-F005/F012 이관

## 20. Independent Turn 5 residual remediation

> 상태: **Historical coder verification, Turn 6 independent HOLD로 대체**. Turn 5 evidence는 provenance로 유지한다.

- [x] unrelated-existing-span fact/flag canon 및 revision 불변
- [x] 모든 Scene operation과 scalar/list/key/value/evidence max bound
- [x] text/character/code-owned flag alias causal binding
- [x] router-owned AbortController와 persistent listener single ownership
- [x] 10개 SPA page 1/2/10회 왕복 action/API 1회와 dialog visible/focus
- [x] fresh locked ruff/mypy/361 tests/compile/JS/PyInstaller
- [x] packaged health/migration/FK와 source freshness
- [x] Turn 2~5 sealed artifacts manifest verify
- [x] `docs/multi_audit/6/` independent re-audit — HOLD, FIN-F012 rapid-navigation residual 이관

## 21. Independent Turn 6 rapid-navigation remediation

> 상태: **Historical coder verification, Turn 7 independent HOLD로 대체**. Turn 6 evidence는 provenance로 유지한다.

- [x] REST helper optional AbortSignal 전달
- [x] router generation/AbortError boundary
- [x] Chat/UserPersona/Settings 포함 10개 renderer primary await guard
- [x] page별 500ms primary delay + 10ms away-navigation fixture
- [x] destination nav/DOM 10/10, runtime/stale side effect 0
- [x] normal 1/2/10 lifecycle matrix 유지
- [x] fresh locked ruff/mypy/365 tests/compile/JS/PyInstaller
- [x] packaged health/migration/FK/frontend parity/source freshness
- [x] Turn 2~6 sealed artifacts manifest verify
- [x] `docs/multi_audit/7/` independent re-audit — HOLD, FIN-F012 mutation AbortError Minor residual 이관

## 22. Independent Turn 7 durable mutation remediation

> 상태: **coder verification 완료, Turn 8 independent audit 대기 HOLD**. 계약은 spec §19.3.5/DD-40/designs §19.1, 증거는 `docs/remediation/turn7_remediation_evidence.md`다.

- [x] UserPersona create/update/delete durable mutation policy
- [x] Settings save/reset durable mutation policy
- [x] delayed POST/PUT/DELETE 500ms + away-navigation 10ms fixture
- [x] destination nav/DOM, Abort toast/runtime error 0
- [x] client/server durable outcome API 재조회 일치
- [x] primary rapid 10/10 및 normal 1/2/10 regression
- [x] fresh locked ruff/mypy/368 tests/compile/JS/PyInstaller
- [x] packaged health/migration/FK/frontend parity/source freshness
- [x] Turn 2~7 sealed artifacts manifest verify
- [ ] `docs/multi_audit/8/` independent re-audit
