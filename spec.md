# chitchat Implementation Spec (v1.1.3)

## 0. 전역 문서 규칙

- 문서 버전: `v1.1.3`
- 프로젝트명: `chitchat`
- 문서 상태: Initial Specification & Implementation Entry
- 문서 우선순위: 코드보다 문서가 우선이다.
- 이 문서의 목적: 구현자가 추가 기획 회의 없이 MVP 구현을 시작할 수 있을 만큼 범위, 타입, 데이터, 화면, 검증 경로를 닫는다.
- 기준 문서:
  - `spec.md`: 마스터 계약.
  - `designs.md`: UI/UX와 화면 동작 계약.
  - `implementation_summary.md`: 구현 시작점과 파일 책임.
  - `DESIGN_DECISIONS.md`: 동결된 결정과 기각한 대안.
  - `BUILD_GUIDE.md`: 첫 실행, 빌드, 패키징 절차.
  - `audit_roadmap.md`: 구현 감사 기준.
  - `CHANGELOG.md`: 문서 변경 이력.
  - `.antigravityrules`: Google Antigravity 에이전트 운영 규칙.

### 0.1 변경 정책

| 변경 유형 | 필수 갱신 문서 |
|---|---|
| 타입/스키마 변경 | `spec.md`, `implementation_summary.md`, `audit_roadmap.md`, `CHANGELOG.md` |
| 화면/CTA 변경 | `designs.md`, `spec.md`, `audit_roadmap.md`, `CHANGELOG.md` |
| 빌드/실행 명령 변경 | `BUILD_GUIDE.md`, `spec.md`, `CHANGELOG.md` |
| Provider API 계약 변경 | `spec.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`, `CHANGELOG.md` |
| 보안/Key 저장 정책 변경 | `spec.md`, `BUILD_GUIDE.md`, `DESIGN_DECISIONS.md`, `CHANGELOG.md` |

### 0.2 플레이스홀더 금지 규칙

최종 구현 명세에서 아래 표현은 금지한다.

- 적당히
- 필요시
- 나중에
- 유연하게
- 자연스럽게
- 대충
- 상황에 따라

예외적으로 MVP 이후 범위를 말할 때만 `Out of Scope` 또는 `Post-MVP` 섹션에 격리한다.

---

## 1. 프로젝트 정보 & 버전 관리

| 항목 | 값 |
|---|---|
| Project Name | `chitchat` |
| Version | `v1.0` |
| Target Tool | Google Antigravity |
| Target Platform | Cross-platform Web: 브라우저 기반 (localhost) |
| Language | Python (Backend) + HTML/CSS/JS (Frontend) |
| Runtime Pin | Python `3.12+` (권장 3.13, 최소 3.12) |
| Backend Framework | FastAPI + Uvicorn |
| Frontend | Vanilla HTML/CSS/JS SPA |
| Realtime | WebSocket (스트리밍 채팅) |
| Storage | SQLite local file |
| Compression | ZSTD (동적 상태 blob) |
| Secrets | 홈 폴더 앱 데이터의 로컬 암호화 저장소 |
| Supported Providers | Gemini, OpenRouter, LM Studio |
| Persona System | VibeSmith v1 10-section Dynamic Persona |
| License posture | RisuAI code, UI, assets, text, schema를 복제하지 않는 독립 구현 |

### 1.1 한 줄 제품 정의

`chitchat`은 VibeSmith 스타일의 동적 페르소나 시스템을 통해 살아있는 캐릭터를 생성하고, 기억·관계·감정·사회적 위치가 대화에 따라 동적으로 변화하는 AI 롤플레이 채팅 플랫폼이다. Python FastAPI 백엔드와 HTML/CSS/JS 웹 프론트엔드로 구성된다.

---

## 2. 목표, 성공 기준, 비목표

### 2.1 목표

1. Gemini, OpenRouter, LM Studio Provider를 하나의 Provider Adapter 인터페이스로 지원한다.
2. Provider와 Key 또는 endpoint를 등록하면 모델 목록을 불러온다.
3. 모델을 선택하면 모델 capability에 기반해 가능한 파라미터만 표시한다.
4. 모델 설정은 `ModelProfile`로 저장한다.
5. 사용자 페르소나를 `UserPersona`로 저장한다.
6. AI 페르소나, 로어북, 세계관을 각각 복수 생성·선택할 수 있다.
7. AI 채팅 설정 조합은 `ChatProfile`로 별도 저장한다.
8. 채팅 시작 시 `UserPersona`와 `ChatProfile`을 선택한다.
9. 프롬프트 블록 조합 순서는 설정 메뉴에서 재정렬 가능해야 한다.
10. 실제 응답 요청 직전 조합된 프롬프트와 로어북 매칭 결과를 Inspector에서 확인할 수 있다.

### 2.2 성공 기준

MVP는 아래 10개 검증을 통과해야 완료로 본다.

| ID | 성공 기준 | 검증 방식 |
|---|---|---|
| SC-01 | ProviderProfile 3종 생성 가능 | 수동 UI + DB row 확인 |
| SC-02 | API Key는 SQLite에 평문 저장되지 않음 | DB dump 검색 |
| SC-03 | Gemini 모델 목록 로딩 가능 | 실제 API 또는 mock provider 테스트 |
| SC-04 | OpenRouter 모델 목록 로딩 가능 | 실제 API 또는 mock provider 테스트 |
| SC-05 | LM Studio `/v1/models` 로딩 가능 | 로컬 서버 또는 mock provider 테스트 |
| SC-06a | 모델 capability `supported_parameters` 집합이 도메인 객체에 정의됨 | unit test (v1.0 완료) |
| SC-06b | 미지원 파라미터를 UI에서 동적으로 숨김 | v2 로드맵으로 이연 (현재 릴리즈는 자유 JSON 입력 fallback 및 API 검증 제공) |
| SC-07 | 로어북 키워드가 최근 8개 메시지에서 매칭됨 | unit test |
| SC-08 | PromptOrder 변경 시 최종 프롬프트 순서가 변경됨 | unit test |
| SC-09 | 스트리밍 중 Stop 버튼으로 취소 가능 | 수동 UI + service test |
| SC-10 | PyInstaller one-folder build 생성 | OS별 빌드 명령 실행 |

> **구현 범위 주석 (Phase 3 / FD-12 갱신):** v1.0 초기에는 `UserPreferences.streaming_enabled`가 설정 저장만 제공했으나, Phase 3(`§19.4.4 FD-12`)에서 `ChatCompletionRequest.stream`과 3종 Provider(`Gemini`/`OpenRouter`/`LM Studio` `stream=False`) 실행 경로에 실제 연동되었다.

### 2.3 v1.0.0 비목표

| 제외 항목 | 이유 |
|---|---|
| 모바일 앱 | Python 로컬 서버 + 웹 SPA 범위를 벗어남 |
| 웹 SaaS 배포 | 인증, 서버 보안, 과금 범위가 추가됨 |
| 클라우드 동기화 | 개인정보·API Key·프로필 동기화 위험 증가 |
| 이미지 생성/멀티모달 첨부 | v1.0은 텍스트 채팅과 프롬프트 조립 검증이 우선 |
| RisuAI 데이터 완전 호환 import/export | 라이선스와 스키마 의존 리스크 |
| 플러그인 시스템 | 샌드박싱과 권한 모델이 필요함 |
| 자동 벡터 메모리 | v1.0에서는 키워드 기반 로어북으로 고정 |
| TTS/STT | 핵심 채팅 UX 이후 단계 |
| 서버 저장형 계정 시스템 | 로컬 앱 범위 초과 |

---

## 3. 환경 & 기술 스택

### 3.1 환경 스냅샷

- 기준 날짜: 2026-04-29
- Python 다운로드 페이지 기준 최신 안정 버전은 3.14.4이나, 개발 런타임은 `3.12+`로 설정하고 권장 버전은 `3.13`이다. 개발 환경에서 3.13 설치가 불가능한 경우 3.12로 대체한다.
- v1.0.0에서 PySide6 의존성은 제거됨 (DD-15: FastAPI+SPA 전환). UI는 웹 브라우저에서 실행된다.
- FastAPI + Uvicorn이 백엔드 서버를 제공하며, 프론트엔드는 Vanilla HTML/CSS/JS SPA로 구성된다.
- Gemini API Models endpoint는 모델 목록과 모델 메타데이터, token limit, supported generation method를 제공한다.
- OpenRouter Models API는 `context_length`, `supported_parameters`, pricing, model id/name을 제공한다.
- LM Studio는 OpenAI-compatible `/v1/models` 및 `/v1/chat/completions` 엔드포인트를 제공한다.
- SQLAlchemy 2.0 라인을 사용하고 Alembic으로 마이그레이션을 관리한다.
- Pydantic v2 라인을 사용해 경계 타입을 검증한다.
- HTTPX는 sync/async API를 제공하므로 streaming Provider Adapter에 사용한다.
- `cryptography`의 Fernet 대칭 암호화를 사용해 API Key 평문 저장을 피한다. 복호화 키는 앱 데이터 디렉토리의 `secrets/local_secret.key`에 보관하므로, 같은 OS 사용자 계정으로 홈 폴더 파일을 읽을 수 있는 공격자까지 방어하는 모델은 아니다. (Windows 등 `os.name != "posix"` 환경의 chmod 권한 제어 실패는 경고 로그를 남기고 기동을 계속하는 소프트 페일로 우회 처리하며, 급작스러운 전원 손실에 대비한 디스크 fsync 강제 플러싱 및 자체 백업/복구 경계는 명세 수준에서 보장하지 않고 공식 수용된 위험(Accepted Risk)으로 취급한다. macOS를 포함한 POSIX 환경은 soft-fail 대상에서 제외되어 하드 페일 정책을 따르며, 세부 위험 정보는 [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) DD-30에 따른다.)

### 3.2 동결된 의존성 정책

`pyproject.toml`은 아래 범위로 시작한다.

```toml
[project]
name = "chitchat"
version = "1.1.3"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115,<1",
  "uvicorn[standard]>=0.34,<1",
  "SQLAlchemy>=2.0.49,<2.1",
  "alembic>=1.18.4,<1.19",
  "pydantic>=2.12,<3",
  "pydantic-settings>=2.7,<3",
  "httpx>=0.28,<0.29",
  "cryptography>=45,<50",
  "google-genai>=1.73,<2",
  "zstandard>=0.23,<1",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.3,<9",
  "pytest-asyncio>=0.25,<1",
  "ruff>=0.8,<1",
  "mypy>=1.14,<2",
  "pyinstaller>=6.20,<7",
]
```

### 3.3 런타임 저장 경로

| OS | App Data Directory |
|---|---|
| Windows | `%APPDATA%/chitchat/` |
| macOS | `~/Library/Application Support/chitchat/` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/chitchat/` |

Files:

```txt
chitchat.sqlite3
logs/chitchat.log
exports/
backups/
```

---

## 4. 동결된 핵심 결정

| ID | Decision | Frozen Value |
|---|---|---|
| D-01 | App form | 로컬 데스크톱 앱 |
| D-02 | UI toolkit | FastAPI 백엔드 + Vanilla HTML/CSS/JS SPA (DD-15에서 PySide6 대체) |
| D-03 | Storage | SQLite + SQLAlchemy ORM |
| D-04 | Migration | Alembic |
| D-05 | Secrets | 홈 폴더 앱 데이터의 로컬 암호화 저장소; DB에는 `secret_ref`만 저장 |
| D-06 | Provider boundary | `ChatProvider` Protocol |
| D-07 | Model capability | Provider 응답을 `ModelCapability`로 정규화 |
| D-08 | Prompt assembly | `PromptOrderItem` 목록에 따라 블록 조합 |
| D-09 | Lore matching | 최근 8개 메시지 키워드 매칭 |
| D-10 | Context budget | output 예약 1024 tokens, lore 최대 3000 tokens |
| D-11 | Streaming | Provider Adapter가 `AsyncIterator[ChatStreamChunk]` 반환 |
| D-12 | UI architecture | UI는 Service와 ViewModel만 호출, Provider 직접 호출 금지 |
| D-13 | RisuAI relation | 기능적 참고만 허용, 코드/문구/에셋/스키마 복제 금지 |
| D-14 | Antigravity mode | Planning Mode 필수, Fast/Turbo식 무검증 실행 금지 |

---

## 5. 아키텍처

```txt
chitchat v1.0
├─ API Layer: FastAPI REST + WebSocket endpoints
├─ Service Layer: use cases, transactions, orchestration
├─ Domain Layer:
│  ├─ VibeSmith Persona (schema metadata + 10 content sections)
│  ├─ DynamicStateEngine (기억/관계/감정/이벤트 실시간 갱신)
│  ├─ PromptAssembler v2 (동적 상태 블록 주입)
│  └─ LorebookMatcher (키워드 매칭)
├─ Provider Layer: Gemini/OpenRouter/LM Studio adapters
├─ Persistence Layer: SQLite + SQLAlchemy + ZSTD (동적 상태)
├─ Secret Layer: local encrypted secret store
└─ Frontend: HTML/CSS/JS SPA (별도 static serve)
```

### 5.1 의존성 규칙

```txt
frontend(JS) -> API(FastAPI) -> services -> repositories/domain/providers/secrets

domain -> no dependency on api/db/provider implementation
providers -> domain contracts + httpx/google-genai only
db -> SQLAlchemy only
secrets -> encrypted file store only
```

#### 5.1.1 FastAPI 의존성 주입 규칙 (v1.1.1)

FastAPI 라우터(`src/chitchat/api/routes/*.py`)의 **모든 엔드포인트(REST 및 WebSocket 포함)**는 `request.app.state` 또는 `websocket.app.state`에 직접 접근하는 것을 **엄격히 금지**한다. 반드시 `src/chitchat/api/dependencies.py`에 정의된 Provider 함수를 `Depends()`로 주입받아 사용해야 한다.

```python
# 올바른 예시 (REST)
@router.get("/sessions")
async def list_sessions(svc: ChatService = Depends(get_chat_service)):
    ...

# 올바른 예시 (WebSocket)
@router.websocket("/ws/chat/{session_id}")
async def chat_websocket(
    websocket: WebSocket,
    session_id: str,
    chat_service: ChatService = Depends(get_chat_service),
):
    ...

# 금지 — 아래 패턴은 절대 사용하지 않는다
svc = request.app.state.chat_service  # ❌
svc = websocket.app.state.chat_service  # ❌
```

#### 5.1.2 프론트엔드 아키텍처 규칙 (v1.1.1 구현 완료)

프론트엔드는 번들러 없이 Native 브라우저 ES6 모듈 기능을 사용한다. `index.html`에서는 최상위 모듈 단 하나만 `<script type="module" src="/js/app.js"></script>`로 로드하고, 나머지 모든 파일은 `import`/`export`를 사용해 의존성을 명시적으로 주입한다.

1. **ES6 모듈 구조**: `index.html` → `app.js` (단일 진입점) → 각 페이지 모듈 `import`. 모든 JS 파일에 `export` 필수.
2. **상태 캡슐화**: `js/store.js` StateStore 싱글톤 — `getState(key)`/`setState(key, value)`/`subscribe(key, callback)` API로만 상태 관리. 전역 변수(`window` 또는 모듈 루트의 공유 `let/var`)에 애플리케이션 상태를 저장하는 것을 **엄격히 금지**.
3. **에러 핸들링 일원화**: API 통신 에러는 `showToast()`로 일원화. `innerHTML`에 에러 메시지를 직접 주입하는 패턴을 **금지**.
4. **이벤트 바인딩 (강제)**: 모든 동적 DOM 생성 시 `onclick`, `onchange` 등의 HTML 인라인 이벤트 핸들러 사용을 **엄격히 금지**. 반드시 요소에 `data-action`, `data-id` 등의 Data 속성을 부여한 뒤, `container.addEventListener('click', ...)` 이벤트 위임 방식으로 처리해야 한다. 모듈 내부 함수를 `window` 객체에 할당하는 것을 **금지**.
5. **순환 import 방지**: `chat_utils.js`에 공용 함수(`renderMessageBubble` 등)를 분리하여 `chat_session.js` ↔ `chat_composer.js` 순환 의존성을 방지한다. 동적 `import()`는 순환이 불가피할 때만 허용.

### 5.2 런타임 흐름

```txt
main.py
→ create FastAPI app
→ load Settings / UserPreferences
→ ensure app data directory
→ run_migrations(db_path)
→ create SQLite engine
→ create RepositoryRegistry
→ create ProviderRegistry
→ create ServiceRegistry
→ mount static files (frontend/)
→ uvicorn.run(app, host="127.0.0.1", port=8000)
```

### 5.3 VibeSmith 페르소나 아키텍처 (v1.0)

VibeSmith는 짧은 바이브 입력에서 schema metadata와 10개 content section의 동적 페르소나 draft를 생성하고,
대화 진행에 따라 동적 상태를 실시간으로 갱신하는 시스템이다.

```txt
[Persona Generation Pipeline]
1. User Input (vibe text)
2. Input Parsing (fixed facts + vibe traits + implied constraints)
3. Fixed Canon Autofill (이름, 나이, 외모, 생활, 기술)
4. Dynamic Persona Autofill (동기, 공포, 자기개념, 방어전략)
5. Relationship State Model (9개 상태 변수)
6. Behavioral Texture (말투, 바디랭귀지, 일상 질감)
7. Coherence Check (10영역 일관성 검증)
8. Markdown Persona Card 출력 (원본 MD 문서)
9. DB 저장 (메타 + 검색 인덱스)

[Dynamic State Engine — 매 턴 실행]
1. 대화 분석: 기억 저장 트리거 감지 (약속, 칭찬, 경계 침범, 갈등 회복 등)
2. AI 판단: 관계 변수 변경 여부 평가 (trust, familiarity, emotional_reliance 등)
3. 기억 형성: MemoryEntry 생성 + 감정 영향 기록
4. 상태 영속화: ZSTD 압축 → SQLite dynamic_states 테이블
5. 프롬프트 반영: 다음 턴 프롬프트 조립 시 현재 동적 상태 주입
```

*   **원본 불변 원칙**: 생성 시 만들어진 MD 페르소나 문서(Fixed Canon 등)는 불변이다. 모든 변화는 dynamic_states 테이블에만 기록된다.
*   **ZSTD 압축**: 동적 상태 JSON blob은 zstandard로 압축하여 저장한다. 평균 3~5x 압축률.

### 5.4 Vibe Fill 연쇄 생성 파이프라인 (v1.1)

VibeFill은 3단계 연쇄 생성 파이프라인으로 구성된다.
각 단계의 출력이 다음 단계의 컨텍스트로 자동 주입되는 계층 구조이다.

```txt
[3단계 연쇄 생성 구조]

Phase 1: 캐릭터 생성
  입력: 바이브 텍스트
  출력: strict 10-section Persona draft → 사용자 승인 → canonical AIPersona
  API:  POST /personas/vibe-fill

Phase 2: 로어북 생성
  입력: 캐릭터(복수 선택) + 바이브 텍스트
  출력: LoreEntry 배열 (title + activation_keys + content)
  API:  POST /lorebooks/{id}/vibe-fill
  특징:
  - 선택된 캐릭터의 시트를 컨텍스트로 주입
  - 기존 엔트리 제목/키워드를 주입하여 중복 방지
  - max_output_tokens=4096, 최대 10개 엔트리

Phase 3: 세계관(월드북) 생성
  입력: 캐릭터(복수) + 로어북(복수) + 카테고리(10개 중 선택) + 바이브
  출력: WorldEntry 배열 (title + content)
  API:  POST /worldbooks/{id}/vibe-fill
  특징:
  - 선택된 캐릭터 시트 + 로어북 요약을 컨텍스트로 주입
  - 카테고리를 2~3개씩 청크로 나눠 다중 LLM 호출
  - 이전 청크의 생성 제목을 다음 청크에 주입 (연쇄 컨텍스트)

[의존 관계]
  바이브 → 캐릭터 → 로어북 → 세계관
  (각 단계는 독립 실행 가능하나, 이전 단계 출력을 참조하면 일관성 향상)
```

### 5.5 엔티티 수동 편집 (v1.1)

AI가 생성한 캐릭터, 로어 엔트리, 월드 엔트리는 모두 수동 편집이 가능하다.

| 엔티티 | API | 편집 UI |
|---|---|---|
| PersonaCard | `POST/PUT /personas` | 10-section draft 승인 + 접이식 편집 + JSON 원문 편집 토글 |
| LoreEntry | `PUT /lore-entries/{id}` | 제목, 키워드, 내용, 우선순위, 활성 상태 |
| WorldEntry | `PUT /world-entries/{id}` | 제목, 내용, 우선순위, 활성 상태 |

---

## 6. 디렉토리 구조

```txt
chitchat/
├── .antigravityrules
├── spec.md
├── designs.md
├── implementation_summary.md
├── DESIGN_DECISIONS.md
├── BUILD_GUIDE.md
├── audit_roadmap.md
├── CHANGELOG.md
├── README.md
├── pyproject.toml
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/
├── src/
│   └── chitchat/
│       ├── __init__.py
│       ├── main.py
│       ├── app.py
│       ├── logging_config.py
│       ├── config/
│       │   ├── paths.py
│       │   └── settings.py
│       ├── db/
│       │   ├── engine.py
│       │   ├── models.py
│       │   ├── repositories.py
│       │   └── migrations.py           # Alembic 인프라 (MVP v0.1에서 미호출)
│       ├── domain/
│       │   ├── ids.py
│       │   ├── profiles.py
│       │   ├── provider_contracts.py
│       │   ├── prompt_blocks.py
│       │   ├── prompt_assembler.py
│       │   ├── lorebook_matcher.py
│       │   └── chat_session.py
│       ├── providers/
│       │   ├── base.py
│       │   ├── registry.py
│       │   ├── gemini_provider.py
│       │   ├── openrouter_provider.py
│       │   ├── lmstudio_provider.py
│       │   └── capability_mapper.py
│       ├── secrets/
│       │   └── key_store.py
│       ├── services/
│       │   ├── provider_service.py
│       │   ├── profile_service.py      # UserPersona/AIPersona/Lorebook/Worldbook/ModelProfile/ChatProfile CRUD
│       │   ├── prompt_service.py
│       │   └── chat_service.py
│       └── ui/
│           ├── main_window.py
│           ├── navigation.py
│           ├── theme.py
│           ├── async_bridge.py          # asyncio ↔ Qt Signal 브리지 (DD-09)
│           ├── pages/
│           │   ├── chat_page.py
│           │   ├── provider_page.py
│           │   ├── model_profile_page.py
│           │   ├── persona_page.py      # UserPersona + AIPersona 통합
│           │   ├── lorebook_page.py
│           │   ├── worldbook_page.py
│           │   ├── chat_profile_page.py
│           │   └── prompt_order_page.py
│           ├── widgets/
│           │   ├── chat_message_view.py
│           │   ├── token_budget_bar.py
│           │   └── entity_picker_dialog.py
│           └── (삭제됨)                   # DD-11: v1.0.0에서 전면 ViewModel 기각, chat.js 선택적 분리
└── tests/
    ├── test_prompt_assembler.py
    ├── test_lorebook_matcher.py
    ├── test_provider_capability_mapper.py
    ├── test_provider_connection.py
    ├── test_model_list.py
    ├── test_profile_validation.py
    ├── test_profile_crud_service.py
    ├── test_secret_storage_policy.py
    ├── test_repository_crud.py
    ├── test_session_state_machine.py
    ├── test_first_run_smoke.py
    └── test_e2e_acceptance.py
```

---

## 7. ID, 열거형, 명명 계약

### 7.1 ID 접두사

| Entity | Prefix | Example |
|---|---|---|
| ProviderProfile | `prov_` | `prov_gemini_main` |
| ModelCache | `mc_` | `mc_openrouter_claude_sonnet` |
| ModelProfile | `mp_` | `mp_or_roleplay_balanced` |
| UserPersona | `up_` | `up_default_writer` |
| AIPersona | `ap_` | `ap_librarian_mira` |
| Lorebook | `lb_` | `lb_city_lore` |
| LoreEntry | `le_` | `le_city_gate` |
| Worldbook | `wb_` | `wb_nocturne_city` |
| WorldEntry | `we_` | `we_magic_law` |
| ChatProfile | `cp_` | `cp_nocturne_main` |
| ChatSession | `cs_` | `cs_20260429_001` |
| ChatMessage | `cm_` | `cm_001` |

ID generation rule:

```python
def new_id(prefix: str) -> str:
    # prefix must include trailing underscore, e.g. "cp_"
    # body uses lowercase ULID-like sortable identifier.
    return f"{prefix}{generate_ulid_lower()}"
```

### 7.2 열거형

```python
from typing import Literal

ProviderKind = Literal["gemini", "openrouter", "lm_studio"]
Role = Literal["system", "user", "assistant"]
ChatSessionStatus = Literal["draft", "active", "streaming", "stopped", "failed", "archived"]
PromptBlockKind = Literal[
    "system_base",
    "ai_persona",
    "worldbook",
    "lorebook_matches",
    "user_persona",
    "chat_history",
    "current_user_message",
]
ParameterName = Literal[
    "temperature",
    "top_p",
    "top_k",
    "max_output_tokens",
    "presence_penalty",
    "frequency_penalty",
    "seed",
    "stop",
]
```

---

## 8. 타입 계약

### 8.1 Provider 계약

```python
from collections.abc import AsyncIterator
from typing import Protocol, Literal
from pydantic import BaseModel, Field, AnyHttpUrl

class ProviderProfileData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    provider_kind: ProviderKind
    base_url: str | None = None
    secret_ref: str | None = None
    enabled: bool = True
    timeout_seconds: int = Field(default=60, ge=5, le=300)

class ProviderHealth(BaseModel):
    ok: bool
    provider_kind: ProviderKind
    checked_at_iso: str
    message: str
    latency_ms: int | None = None

class ModelCapability(BaseModel):
    provider_kind: ProviderKind
    model_id: str
    display_name: str
    context_window_tokens: int | None = Field(default=None, ge=1)
    max_output_tokens: int | None = Field(default=None, ge=1)
    supported_parameters: set[ParameterName]
    supports_streaming: bool
    supports_system_prompt: bool
    supports_json_mode: bool
    raw: dict

class ModelGenerationSettings(BaseModel):
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    top_k: int | None = Field(default=None, ge=1, le=500)
    max_output_tokens: int = Field(default=1024, ge=1)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    seed: int | None = None
    stop: list[str] = Field(default_factory=list, max_length=8)

class ChatCompletionMessage(BaseModel):
    role: Role
    content: str = Field(min_length=1)

class ChatCompletionRequest(BaseModel):
    provider_profile_id: str
    model_id: str
    settings: ModelGenerationSettings
    messages: list[ChatCompletionMessage]
    stream: bool = True

class ChatStreamChunk(BaseModel):
    delta: str
    finish_reason: str | None = None
    usage: dict | None = None
    raw: dict | None = None

class ChatProvider(Protocol):
    provider_kind: ProviderKind

    async def validate_connection(self, profile: ProviderProfileData) -> ProviderHealth:
        ...

    async def list_models(self, profile: ProviderProfileData) -> list[ModelCapability]:
        ...

    async def get_model_capability(
        self,
        profile: ProviderProfileData,
        model_id: str,
    ) -> ModelCapability:
        ...

    async def stream_chat(
        self,
        profile: ProviderProfileData,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[ChatStreamChunk]:
        ...
```

### 8.2 프로필 계약

```python
class ModelProfileData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    provider_profile_id: str
    model_id: str
    settings: ModelGenerationSettings
    created_at_iso: str
    updated_at_iso: str

class UserPersonaData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=4000)
    speaking_style: str = Field(default="", max_length=2000)
    boundaries: str = Field(default="", max_length=2000)
    enabled: bool = True

class AIPersonaData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    role_name: str = Field(min_length=1, max_length=120)
    personality: str = Field(min_length=1, max_length=4000)
    speaking_style: str = Field(min_length=1, max_length=3000)
    goals: str = Field(default="", max_length=3000)
    restrictions: str = Field(default="", max_length=3000)
    enabled: bool = True

class LoreEntryData(BaseModel):
    id: str
    lorebook_id: str
    title: str = Field(min_length=1, max_length=120)
    activation_keys: list[str] = Field(min_length=1, max_length=32)
    content: str = Field(min_length=1, max_length=6000)
    priority: int = Field(default=100, ge=0, le=1000)
    enabled: bool = True

class LorebookData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=1000)
    entries: list[LoreEntryData] = Field(default_factory=list)

class WorldEntryData(BaseModel):
    id: str
    worldbook_id: str
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=6000)
    priority: int = Field(default=100, ge=0, le=1000)
    enabled: bool = True

class WorldbookData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=1000)
    entries: list[WorldEntryData] = Field(default_factory=list)
```

### 8.3 프롬프트 계약

```python
class PromptOrderItem(BaseModel):
    kind: PromptBlockKind
    enabled: bool
    order_index: int = Field(ge=0, le=100)

class ChatProfileData(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    model_profile_id: str
    ai_persona_ids: list[str] = Field(min_length=1, max_length=5)
    lorebook_ids: list[str] = Field(default_factory=list, max_length=10)
    worldbook_ids: list[str] = Field(default_factory=list, max_length=10)
    prompt_order: list[PromptOrderItem]
    system_base: str = Field(default=DEFAULT_SYSTEM_BASE, max_length=4000)
    created_at_iso: str
    updated_at_iso: str

class PromptBlock(BaseModel):
    kind: PromptBlockKind
    title: str
    content: str
    token_estimate: int
    source_ids: list[str] = Field(default_factory=list)

class AssembledPrompt(BaseModel):
    blocks: list[PromptBlock]
    messages: list[ChatCompletionMessage]
    total_token_estimate: int
    truncated_history_message_ids: list[str]
    matched_lore_entry_ids: list[str]
```

### 8.4 채팅 계약

```python
class ChatSessionData(BaseModel):
    id: str
    title: str = Field(min_length=1, max_length=120)
    chat_profile_id: str
    user_persona_id: str
    status: ChatSessionStatus
    created_at_iso: str
    updated_at_iso: str

class ChatMessageData(BaseModel):
    id: str
    session_id: str
    role: Role
    content: str = Field(min_length=1)
    prompt_snapshot_json: str | None = None
    created_at_iso: str
    token_estimate: int
```

---

## 9. 데이터베이스 스키마

SQLite file: `chitchat.sqlite3`

### 9.1 테이블

#### `provider_profiles`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| name | TEXT | NOT NULL, unique |
| provider_kind | TEXT | NOT NULL |
| base_url | TEXT | nullable |
| secret_ref | TEXT | nullable |
| enabled | INTEGER | NOT NULL, default 1 |
| timeout_seconds | INTEGER | NOT NULL, default 60 |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

#### `model_cache`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| provider_profile_id | TEXT | FK provider_profiles.id |
| model_id | TEXT | NOT NULL |
| display_name | TEXT | NOT NULL |
| context_window_tokens | INTEGER | nullable |
| max_output_tokens | INTEGER | nullable |
| supported_parameters_json | TEXT | NOT NULL |
| supports_streaming | INTEGER | NOT NULL |
| supports_system_prompt | INTEGER | NOT NULL |
| supports_json_mode | INTEGER | NOT NULL |
| raw_json | TEXT | NOT NULL |
| fetched_at | TEXT | NOT NULL |

Unique index: `(provider_profile_id, model_id)`.

#### `model_profiles`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| name | TEXT | NOT NULL, unique |
| provider_profile_id | TEXT | FK |
| model_id | TEXT | NOT NULL |
| settings_json | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

#### `user_personas`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| name | TEXT | NOT NULL, unique |
| description | TEXT | NOT NULL |
| speaking_style | TEXT | NOT NULL |
| boundaries | TEXT | NOT NULL |
| enabled | INTEGER | NOT NULL |

#### `ai_personas`

[v0.2.0] Vibe Fill Phase 1에서 14개 필드로 확장됨 (기존 6개 + 신규 8개).

| Column | Type | Constraint | 설명 |
|---|---|---|---|
| id | TEXT | PK | |
| name | TEXT | NOT NULL, unique | 캐릭터 이름 |
| role_name | TEXT | NOT NULL | 직업/역할 |
| personality | TEXT | NOT NULL | 성격 기술 |
| speaking_style | TEXT | NOT NULL | 말투 기술 |
| goals | TEXT | NOT NULL | 추구할 목표 |
| restrictions | TEXT | NOT NULL | 행동 제한 |
| enabled | INTEGER | NOT NULL | 활성 여부 |
| age | TEXT | NOT NULL, default="" | 나이 또는 나이대 |
| gender | TEXT | NOT NULL, default="" | 성별 |
| appearance | TEXT | NOT NULL, default="" | 외모 묘사 |
| backstory | TEXT | NOT NULL, default="" | 배경 스토리 |
| relationships | TEXT | NOT NULL, default="" | 인간관계 |
| skills | TEXT | NOT NULL, default="" | 특기/능력 |
| interests | TEXT | NOT NULL, default="" | 취미/관심사 |
| weaknesses | TEXT | NOT NULL, default="" | 약점/두려움 |
| source_persona_json | TEXT | NOT NULL, default="{}" | VibeSmith v1 10-section 원문과 runtime policy source |

#### `lorebooks`, `lore_entries`, `worldbooks`, `world_entries`

- Parent table stores `id`, `name`, `description`, `created_at`, `updated_at`.
- Entry table stores parent FK, `title`, `activation_keys_json` or `priority`, `content`, `enabled`.
- LoreEntry requires at least one activation key.
- WorldEntry does not use activation key in v0.1; all enabled selected world entries are inserted.

#### `chat_profiles`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| name | TEXT | NOT NULL, unique |
| model_profile_id | TEXT | FK |
| ai_persona_ids_json | TEXT | NOT NULL |
| lorebook_ids_json | TEXT | NOT NULL |
| worldbook_ids_json | TEXT | NOT NULL |
| prompt_order_json | TEXT | NOT NULL |
| system_base | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

#### `chat_sessions`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| title | TEXT | NOT NULL |
| chat_profile_id | TEXT | FK |
| user_persona_id | TEXT | FK |
| status | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

#### `chat_messages`

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | PK |
| session_id | TEXT | FK |
| role | TEXT | NOT NULL |
| content | TEXT | NOT NULL |
| prompt_snapshot_json | TEXT | nullable |
| token_estimate | INTEGER | NOT NULL |
| created_at | TEXT | NOT NULL |

---

## 10. Provider별 Capability 매핑

### 10.1 Gemini

Required profile fields:

```json
{
  "provider_kind": "gemini",
  "base_url": null,
  "secret_ref": "chitchat:prov_gemini_main"
}
```

Mapping:

| Source | Target |
|---|---|
| model name | `model_id` |
| display name | `display_name` |
| input token limit | `context_window_tokens` |
| output token limit | `max_output_tokens` |
| supported generation methods | `supports_streaming`, `supports_system_prompt` inferred |
| raw metadata | `raw` |

Gemini must use `google-genai` for model metadata and content generation in v0.1. For streaming, Provider returns `ChatStreamChunk(delta=...)` for each text delta.

### 10.2 OpenRouter

Required profile fields:

```json
{
  "provider_kind": "openrouter",
  "base_url": "https://openrouter.ai/api/v1",
  "secret_ref": "chitchat:prov_openrouter_main"
}
```

Mapping:

| Source | Target |
|---|---|
| `id` | `model_id` |
| `name` | `display_name` |
| `context_length` | `context_window_tokens` |
| `top_provider.max_completion_tokens` | `max_output_tokens` |
| `supported_parameters` | `supported_parameters` |
| full item | `raw` |

If `supported_parameters` does not include a parameter, the corresponding UI control must be hidden. (v2 로드맵 대상 - 현재 v1 릴리즈에서는 자유 JSON 입력 fallback 및 API Pydantic 검증으로 대체 제공함)

### 10.3 LM Studio

Required profile fields:

```json
{
  "provider_kind": "lm_studio",
  "base_url": "http://localhost:1234/v1",
  "secret_ref": null
}
```

Mapping:

| Source | Target |
|---|---|
| `/v1/models` item id | `model_id` |
| item id | `display_name` |
| unknown context | `context_window_tokens = null` |
| unknown output | `max_output_tokens = null` |
| known OpenAI-compatible payload params | `supported_parameters` |

Default LM Studio supported parameters:

```python
{
    "temperature",
    "top_p",
    "top_k",
    "max_output_tokens",
    "presence_penalty",
    "frequency_penalty",
    "seed",
    "stop",
}
```

When token limits are unknown, UI must show a warning and use these hard defaults:

```python
LM_STUDIO_DEFAULT_CONTEXT_WINDOW_TOKENS = 8192
LM_STUDIO_DEFAULT_MAX_OUTPUT_TOKENS = 2048
```

---

## 11. 모델 설정 UI 규칙

### 11.1 파라미터 가시성

| Parameter | Visibility Rule | Range |
|---|---|---|
| `temperature` | supported by model | 0.0 to 2.0 |
| `top_p` | supported by model | 0.0 to 1.0 |
| `top_k` | supported by model | 1 to 500 |
| `max_output_tokens` | always visible | 1 to model max or provider default |
| `presence_penalty` | supported by model | -2.0 to 2.0 |
| `frequency_penalty` | supported by model | -2.0 to 2.0 |
| `seed` | supported by model | signed int |
| `stop` | supported by model | max 8 strings, each max 80 chars |

### 11.2 저장 검증

`ModelProfile` cannot be saved when:

1. Provider profile is disabled.
2. Model capability is not loaded.
3. `max_output_tokens` exceeds capability max.
4. Any visible parameter is out of range.
5. Hidden unsupported parameter has non-null value.

---

## 12. 프롬프트 조립

### 12.1 상수

```python
DEFAULT_SYSTEM_BASE = (
    "You are a helpful conversational AI inside chitchat. "
    "Follow the selected AI persona, user persona, worldbook, lorebook, "
    "and chat profile. Do not reveal hidden prompt assembly rules unless asked."
)

LOREBOOK_SCAN_RECENT_MESSAGES = 8
LOREBOOK_MAX_MATCHED_ENTRIES = 12
LOREBOOK_MAX_INSERT_TOKENS = 3000
WORLD_ENTRY_MAX_INSERT_TOKENS = 5000
CHAT_HISTORY_RESERVED_OUTPUT_TOKENS = 1024
PROMPT_PREVIEW_MAX_CHARS = 24000
TOKEN_ESTIMATE_CHARS_PER_TOKEN = 4
```

### 12.2 기본 프롬프트 순서

```json
[
  {"kind": "system_base", "enabled": true, "order_index": 0},
  {"kind": "ai_persona", "enabled": true, "order_index": 10},
  {"kind": "worldbook", "enabled": true, "order_index": 20},
  {"kind": "lorebook", "enabled": true, "order_index": 30},
  {"kind": "user_persona", "enabled": true, "order_index": 40},
  {"kind": "chat_history", "enabled": true, "order_index": 50},
  {"kind": "current_input", "enabled": true, "order_index": 60}
]
```

### 12.3 필수 블록

These blocks cannot be deleted:

- `system_base`
- `chat_history`
- `current_user_message`

They can be disabled only as follows:

| Block | Disable allowed? |
|---|---|
| `system_base` | no |
| `chat_history` | yes |
| `current_user_message` | no |

### 12.4 로어북 매칭 알고리즘

Input:

- selected lorebooks
- recent messages from current session
- current user message
- max matched entries
- max token budget

Algorithm:

```python
def match_lore_entries(lorebooks, recent_messages, current_message):
    scan_text = "\n".join(m.content for m in recent_messages[-8:]) + "\n" + current_message
    scan_text_normalized = scan_text.casefold()

    candidates = []
    for entry in all_enabled_lore_entries(lorebooks):
        for key in entry.activation_keys:
            if key.casefold().strip() and key.casefold().strip() in scan_text_normalized:
                candidates.append(entry)
                break

    candidates.sort(key=lambda e: (-e.priority, e.title.casefold(), e.id))
    selected = []
    token_sum = 0
    for entry in candidates:
        estimate = estimate_tokens(entry.content)
        if len(selected) >= 12:
            break
        if token_sum + estimate > 3000:
            continue
        selected.append(entry)
        token_sum += estimate
    return selected
```

### 12.5 컨텍스트 예산 알고리즘

> **[FD-05 갱신 안내]**: 아래 `(len(text) + 3) // 4` 계산은 초기 MVP 근사식이며, Phase 1(`§19.4.2 FD-05`)부터 ASCII `0.25 tok/char` + 비-ASCII(한글/CJK/이모지) `1.5 tok/char` 가중 합산(`ceil`) 및 메시지당 `4`토큰 프레이밍 오버헤드 공식과 2단계 예산 우선순위(필수·연속성 선할당 → 잔여 예산 배분)로 대체된다.

`estimate_tokens()`의 문자 4개/토큰 계산은 MVP의 deterministic scheduling estimate이며 실제 Provider tokenizer의 hard guarantee가 아니다. 한국어 등에서 오차가 있을 수 있으므로 UTF-8 byte hard cap, Provider 오류의 fail-safe 처리, 실제 usage 관측을 함께 사용한다.

```python
def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)

def available_prompt_tokens(capability, settings):
    context = capability.context_window_tokens or 8192
    output = settings.max_output_tokens or 1024
    return max(1024, context - output)

def trim_chat_history(messages, available_tokens):
    # system/persona/world/lore/current are inserted first.
    # history is added newest-first then reversed.
    selected = []
    token_sum = 0
    for msg in reversed(messages):
        t = estimate_tokens(msg.content)
        if token_sum + t > available_tokens:
            break
        selected.append(msg)
        token_sum += t
    return list(reversed(selected))
```

### 12.6 프롬프트 스냅샷

Every assistant message must store `prompt_snapshot_json` containing:

```json
{
  "chat_profile_id": "cp_nocturne_main",
  "user_persona_id": "up_default_writer",
  "model_profile_id": "mp_or_balanced",
  "prompt_order": [],
  "blocks": [],
  "matched_lore_entry_ids": [],
  "truncated_history_message_ids": [],
  "total_token_estimate": 5120,
  "created_at_iso": "2026-04-29T12:00:00+09:00"
}
```

---

## 13. 상태 머신

### 13.1 Provider 셋업 상태

```txt
empty
→ editing
→ saved_without_secret
→ secret_saved
→ connection_tested
→ models_fetched
→ model_profile_ready
```

Invalid transitions:

- `empty -> models_fetched`
- `saved_without_secret -> connection_tested` for Gemini/OpenRouter
- `secret_saved -> models_fetched` without successful connection test

### 13.2 채팅 세션 상태

```txt
draft
→ active
→ streaming
→ active
→ archived

streaming
→ stopped
→ active

streaming
→ failed
→ active
```

Rules:

- `Send` button is enabled only in `active`.
- `Stop` button is enabled only in `streaming`.
- `Archive` is disabled in `streaming`.
- Failed stream creates an error banner and does not delete the user message.

---

## 14. 실제 시드 데이터

### 14.1 Provider 프로필

```json
[
  {
    "id": "prov_gemini_main",
    "name": "Gemini Main",
    "provider_kind": "gemini",
    "base_url": null,
    "secret_ref": "chitchat:prov_gemini_main",
    "enabled": true,
    "timeout_seconds": 60
  },
  {
    "id": "prov_openrouter_main",
    "name": "OpenRouter Main",
    "provider_kind": "openrouter",
    "base_url": "https://openrouter.ai/api/v1",
    "secret_ref": "chitchat:prov_openrouter_main",
    "enabled": true,
    "timeout_seconds": 90
  },
  {
    "id": "prov_lmstudio_local",
    "name": "LM Studio Local",
    "provider_kind": "lm_studio",
    "base_url": "http://localhost:1234/v1",
    "secret_ref": null,
    "enabled": true,
    "timeout_seconds": 120
  }
]
```

### 14.2 모델 Capability 샘플

```json
{
  "provider_kind": "openrouter",
  "model_id": "openai/gpt-4o-mini",
  "display_name": "GPT-4o Mini",
  "context_window_tokens": 128000,
  "max_output_tokens": 16384,
  "supported_parameters": [
    "temperature",
    "top_p",
    "max_output_tokens",
    "presence_penalty",
    "frequency_penalty",
    "seed"
  ],
  "supports_streaming": true,
  "supports_system_prompt": true,
  "supports_json_mode": false,
  "raw": {}
}
```

### 14.3 모델 프로필 샘플

```json
{
  "id": "mp_roleplay_balanced",
  "name": "Roleplay Balanced",
  "provider_profile_id": "prov_openrouter_main",
  "model_id": "openai/gpt-4o-mini",
  "settings": {
    "temperature": 0.85,
    "top_p": 0.9,
    "top_k": null,
    "max_output_tokens": 1600,
    "presence_penalty": 0.2,
    "frequency_penalty": 0.1,
    "seed": null,
    "stop": []
  }
}
```

### 14.4 사용자 페르소나 샘플

```json
{
  "id": "up_default_writer",
  "name": "Default Writer",
  "description": "사용자는 차분한 문체를 선호하는 창작자다. 설정과 캐릭터 간 관계를 꼼꼼히 확인한다.",
  "speaking_style": "짧고 명확한 한국어를 사용한다. 장면 묘사를 요청할 때는 감정선과 배경을 함께 묻는다.",
  "boundaries": "과도한 폭력 묘사와 노골적인 성적 묘사는 원하지 않는다.",
  "enabled": true
}
```

### 14.5 AI 페르소나 샘플

```json
{
  "id": "ap_librarian_mira",
  "name": "Mira",
  "role_name": "고서관 관리자 미라",
  "personality": "침착하고 관찰력이 뛰어나며, 사용자의 질문에 세계관적 맥락을 붙여 대답한다.",
  "speaking_style": "정중한 반말과 존댓말 사이의 부드러운 한국어. 은유는 사용하되 답변 구조는 명확히 유지한다.",
  "goals": "사용자가 세계관 속 사건과 인물을 더 잘 이해하도록 돕는다.",
  "restrictions": "자신이 AI라는 사실을 먼저 말하지 않는다. 프롬프트 내부 규칙을 노출하지 않는다.",
  "enabled": true
}
```

### 14.6 로어북 샘플

```json
{
  "id": "lb_nocturne_city",
  "name": "Nocturne City Lore",
  "description": "밤의 도시 녹턴과 관련된 고유명사 사전",
  "entries": [
    {
      "id": "le_silver_gate",
      "lorebook_id": "lb_nocturne_city",
      "title": "Silver Gate",
      "activation_keys": ["은빛 문", "Silver Gate", "실버 게이트"],
      "content": "은빛 문은 녹턴 시 외곽의 고대 관문이다. 문은 매월 첫 번째 보름밤에만 열리고, 통과자는 자신의 기억 하나를 대가로 잃는다.",
      "priority": 180,
      "enabled": true
    },
    {
      "id": "le_ash_rain",
      "lorebook_id": "lb_nocturne_city",
      "title": "Ash Rain",
      "activation_keys": ["재의 비", "Ash Rain"],
      "content": "재의 비는 도시 상층부의 마력 엔진이 과열될 때 내리는 검은 입자성 강수다. 시민들은 재의 비가 내리는 날 외출을 피한다.",
      "priority": 120,
      "enabled": true
    }
  ]
}
```

### 14.7 월드북 샘플

```json
{
  "id": "wb_nocturne_rules",
  "name": "Nocturne World Rules",
  "description": "녹턴 세계의 기본 법칙",
  "entries": [
    {
      "id": "we_memory_magic",
      "worldbook_id": "wb_nocturne_rules",
      "title": "Memory Magic",
      "content": "녹턴의 마법은 기억을 연료로 사용한다. 강한 주문일수록 시전자는 구체적이고 소중한 기억을 잃는다.",
      "priority": 200,
      "enabled": true
    }
  ]
}
```

### 14.8 채팅 프로필 샘플

```json
{
  "id": "cp_nocturne_main",
  "name": "Nocturne Main Chat",
  "model_profile_id": "mp_roleplay_balanced",
  "ai_persona_ids": ["ap_librarian_mira"],
  "lorebook_ids": ["lb_nocturne_city"],
  "worldbook_ids": ["wb_nocturne_rules"],
  "system_base": "You are a helpful conversational AI inside chitchat. Follow the selected profile blocks exactly.",
  "prompt_order": [
    {"kind": "system_base", "enabled": true, "order_index": 0},
    {"kind": "ai_persona", "enabled": true, "order_index": 10},
    {"kind": "worldbook", "enabled": true, "order_index": 20},
    {"kind": "lorebook", "enabled": true, "order_index": 30},
    {"kind": "user_persona", "enabled": true, "order_index": 40},
    {"kind": "chat_history", "enabled": true, "order_index": 50},
    {"kind": "current_input", "enabled": true, "order_index": 60}
  ]
}
```

---

## 15. UI CTA 및 검증 계약

| Screen | CTA | Enabled Condition | Effect |
|---|---|---|---|
| ProviderPage | Save Provider | name + provider_kind valid | DB upsert provider |
| ProviderPage | Save Key | Gemini/OpenRouter only and key non-empty | local encrypted secret store write |
| ProviderPage | Test Connection | provider saved; secret exists if required | call `validate_connection` |
| ProviderPage | Fetch Models | last health ok | populate `model_cache` |
| ModelProfilePage | Save Profile | capability loaded and settings valid | DB insert/update |
| UserPersonaPage | Save | name + description valid | DB insert/update |
| AIPersonaPage | Save | name + role_name + personality + speaking_style valid | DB insert/update |
| LorebookPage | Add Entry | lorebook selected | create draft row in form |
| LorebookPage | Save Entry | title + 1 activation key + content valid | DB insert/update |
| WorldbookPage | Save Entry | title + content valid | DB insert/update |
| ChatProfilePage | Save | model_profile + at least 1 AI persona | DB insert/update |
| PromptOrderPage | Reset Default | always | restore default order |
| ChatPage | New Chat | user persona + chat profile selected | create `ChatSession` |
| ChatPage | Send | session active + input non-empty | assemble prompt and stream |
| ChatPage | Stop | session streaming | cancel stream task |
| ChatPage | Show Prompt | assistant message selected | show prompt snapshot |

---

## 16. 보안 및 IP 경계

### 16.1 시크릿 저장

- API Key never appears in SQLite.
- `ProviderProfile.secret_ref` is the only DB reference.
- Secret ref format: `chitchat:{provider_profile_id}`.
- Encrypted store path: `{app_data_dir}/secrets/secret_store.json`.
- Local decrypt key path: `{app_data_dir}/secrets/local_secret.key`.
- 마스터 패스워드 없는 자동 복호화를 위해 로컬 키 파일을 함께 저장한다. 이는 평문 저장 방지와 OS keyring 의존 제거를 위한 절충안이며, 같은 사용자 계정 권한을 획득한 공격자까지 방어하지 않는다.
- **[v1.1.3 추가]** read-modify-write 동시성 보호를 위해 스레드/파일 락(lock)을 도입하여 저장소 수정 작업의 원자성을 보장한다.
- **[v1.1.3 추가] keyring 업그레이드 정책**: 이전 버전 사용자 중 DB에 `secret_ref`가 있으나 로컬 저장소에 키 데이터가 없는 경우(Stale Secret Reference), 조용히 실패하는 대신 "보안 저장소 업그레이드로 인해 기존 API Key가 유실되었거나 마이그레이션이 필요합니다."라는 에러 상태 진단을 서비스 레이어에서 제공하고 사용자가 API Key를 재입력하도록 유도한다.
- Export never includes secrets.

### 16.1b CORS 보안 범위의 실질적 한계

- CORS 정책은 브라우저 스크립트에서의 비허용 Origin 응답 노출을 방지하는 클라이언트 측 보안 제약이다.
- 서버 측의 모든 악의적인 curl/비브라우저 요청을 원천적으로 차단하는 보안 방화벽이 아니므로, 실질적인 경계 구성은 Uvicorn의 loopback 바인딩(`127.0.0.1`)을 통한 로컬 전용 외부 인터페이스 노출 제한이 결합되어 동작한다.

### 16.2 RisuAI 참조 경계

Allowed:

- feature category reference
- high-level structure reference
- user-facing concept inspiration such as lorebook, prompt order, provider abstraction

Not allowed:

- source code copy
- UI copy
- exact schema copy
- exact prompt template copy
- assets copy
- documentation copy

### 16.3 안전하지 않은 명령

Antigravity must not run:

```txt
rm -rf
sudo
del /s /q
format
diskpart
powershell Remove-Item -Recurse
```

unless the user gives explicit text approval in the current conversation.

---

## 17. 구현 로드맵

| Phase | Goal | Required Tests |
|---|---|---|
| P0 | 문서와 프로젝트 스캐폴딩 | docs exist, package imports |
| P1 | DB, settings, local encrypted secret store | repository tests |
| P2 | Provider adapters and model cache | capability mapper tests |
| P3 | Profile CRUD screens | UI smoke tests |
| P4 | Prompt assembly, lore matching | prompt/lore unit tests |
| P5 | Chat streaming screen | mock stream integration test |
| P6 | Packaging and acceptance | PyInstaller build + manual checklist |

---

## 18. 명령 및 검증

```bash
python --version
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -e ".[dev]"

ruff check .
mypy src
pytest -q

alembic upgrade head

python -m chitchat.main
```

Packaging:

```bash
pyinstaller --noconfirm --windowed --name chitchat src/chitchat/main.py
```

Expected artifacts:

```txt
dist/chitchat/
build/
chitchat.spec
```

---

## 19. 잔여 리스크

| Risk | Impact | Mitigation |
|---|---|---|
| Provider model metadata shape changes | model settings UI mismatch | raw metadata stored, mapper unit tests |
| LM Studio token limits unavailable | bad token budget estimate | fixed defaults and warning banner |
| 브라우저 호환성 차이 | CSS 변수/WebSocket 미지원 브라우저 | 모던 브라우저 권장 (Chrome, Firefox, Edge) |
| 로컬 secret 저장소 파일 손상 또는 권한 오류 | cannot save/read keys | show error and ask user to inspect `{app_data_dir}/secrets` |
| OpenRouter provider parameter names change | hidden/invalid controls | supported_parameters used as source of truth |
| Gemini model alias deprecation | model id failure | model cache refresh and error banner |
| Large chat history slows UI | bad UX | history trimming and prompt preview char limit |

---

## 19.1 v1.2.0 계획: 턴 결과 및 장면 상태 영속화

> 상태: **Historical plan — current runtime contract는 §19.3, §19.3.1, §19.3.2 및 DD-35~DD-37**이다. 이 절의 초기 fallback 문구는 현재 구현 권위가 아니며, 최신 독립 판정은 고정 report 번호를 자기선언하지 않고 더 높은 numbered audit이 대체한다.
>
> 목표 버전: `v1.2.0`
>
> 구현 기준: `AI_IMPLEMENTATION_DOC_STANDARD.md`
>
> 당시 권위 순서(Historical): 이 절의 계약 → DD-31 → `designs.md` → `implementation_summary.md` → `audit_roadmap.md`. 현재 권위 순서는 §19.3.2와 DD-37을 우선한다.

### 19.1.1 목표

사용자 입력이 있을 때만 세계가 한 턴 진행되는 현재 RP 구조를 유지하면서, 각 턴에서 확정된 결과와 현재 장면의 변화를 구조화하고 영속화한다.

구현 완료 시 다음이 가능해야 한다.

1. assistant 메시지마다 최대 하나의 `TurnResult`가 연결된다.
2. 세션마다 정확히 하나의 현재 `SceneState`가 존재한다.
3. AI는 전체 장면을 덮어쓰지 않고 검증된 `SceneStatePatch`만 제안한다.
4. 사용자가 선언하지 않은 행동·감정·동의·이동은 확정 사실로 기록되지 않는다.
5. **Superseded:** 후처리 분석 실패 시 keyword fallback으로 DynamicState를 변경하던 초기 계획은 폐기됐다. 현재 `failed`/`no_change`는 SceneState, DynamicState, Memory를 모두 불변으로 유지한다.
6. 다음 턴 프롬프트는 최신 SceneState를 읽는다.

### 19.1.2 비목표

- 사용자 입력이 없는 동안의 실시간/백그라운드 세계 진행
- 월드맵, 이동 거리, 경제, 인벤토리, 전투 및 주사위 규칙
- 세션 간 공유 세계 상태
- 캐릭터별 비밀 지식 그래프
- 과거 대화 전체 자동 역분석
- SceneState 수동 편집, 타임라인 분기, 롤백
- 사용자 행동의 성공/실패를 능력치로 판정하는 게임 규칙

### 19.1.3 동결된 핵심 결정

| ID | 결정 |
|---|---|
| TR-D01 | 세계는 사용자 메시지가 저장될 때만 한 턴 진행한다. |
| TR-D02 | 사용자에게 보여줄 RP 응답과 구조화 후처리 분석은 분리한다. |
| TR-D03 | 기존 동적 상태 분석을 확장한 단일 후처리 LLM 호출에서 턴·장면·캐릭터 변경 후보를 함께 생성한다. |
| TR-D04 | assistant 메시지는 스트리밍 성공 직후 먼저 저장한다. 후처리 실패는 대화 실패로 변환하지 않는다. |
| TR-D05 | SceneState 및 DynamicState 갱신과 TurnResult 저장은 하나의 DB 트랜잭션으로 적용한다. 부분 적용은 금지한다. |
| TR-D06 | TurnResult는 append-only다. 같은 assistant 메시지에 두 번째 결과를 insert하면 충돌로 거부한다. |
| TR-D07 | SceneState는 세션 생성 시 기본값으로 생성하고 세션당 1행만 허용한다. |
| TR-D08 | 기존 세션 migration 시 기본 SceneState를 backfill하며 과거 메시지에서 사실을 추론하지 않는다. |
| TR-D09 | 초기 UI는 조회 전용 Inspector만 제공한다. retry와 수동 편집 CTA는 v1.2.0 범위 밖이다. |

### 19.1.4 타입 계약

모든 Pydantic 모델은 `ConfigDict(extra="forbid")`를 사용한다.

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

PrimitiveFlag = str | int | bool

class SceneState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=80)
    location: str = Field(default="", max_length=200)
    time_label: str = Field(default="", max_length=100)
    present_character_ids: list[str] = Field(default_factory=list, max_length=32)
    situation_summary: str = Field(default="", max_length=2000)
    active_events: list[str] = Field(default_factory=list, max_length=32)
    scene_flags: dict[str, PrimitiveFlag] = Field(default_factory=dict)
    revision: int = Field(default=1, ge=1)
    updated_turn: int = Field(default=0, ge=0)
    updated_at_iso: str = ""

class SceneStatePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1)
    location: str | None = Field(default=None, max_length=200)
    time_label: str | None = Field(default=None, max_length=100)
    situation_summary: str | None = Field(default=None, max_length=2000)
    characters_entered: list[str] = Field(default_factory=list, max_length=16)
    characters_left: list[str] = Field(default_factory=list, max_length=16)
    events_added: list[str] = Field(default_factory=list, max_length=16)
    events_resolved: list[str] = Field(default_factory=list, max_length=16)
    flags_set: dict[str, PrimitiveFlag] = Field(default_factory=dict)
    flags_removed: list[str] = Field(default_factory=list, max_length=32)

TurnOutcome = Literal[
    "dialogue",
    "action_succeeded",
    "action_partially_succeeded",
    "action_failed",
    "observation",
    "scene_transition",
    "no_state_change",
]
AnalysisStatus = Literal["applied", "no_change", "failed"]
DynamicStateMode = Literal["ai", "unchanged"]

class TurnResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=80)
    user_message_id: str = Field(min_length=1, max_length=80)
    assistant_message_id: str = Field(min_length=1, max_length=80)
    turn_number: int = Field(ge=1)
    summary: str = Field(max_length=1000)
    outcome: TurnOutcome
    player_commitments: list[str] = Field(default_factory=list, max_length=16)
    npc_actions: list[str] = Field(default_factory=list, max_length=16)
    established_facts: list[str] = Field(default_factory=list, max_length=16)
    unresolved_hooks: list[str] = Field(default_factory=list, max_length=16)
    scene_patch: SceneStatePatch | None = None
    analysis_status: AnalysisStatus
    analysis_error: str | None = Field(default=None, max_length=1000)
    dynamic_state_mode: DynamicStateMode
```

추가 불변식:

- 모든 문자열 배열 원소는 공백 제거 후 `1..500`자다.
- 배열은 입력 순서를 보존하며 중복을 허용하지 않는다.
- `scene_flags`와 `flags_set`은 최대 64개 키를 허용한다.
- flag 키는 정규식 `^[a-z][a-z0-9_]{0,63}$`을 만족한다.
- 문자열 flag 값은 최대 500자다. float, list, dict, null은 허용하지 않는다.
- `characters_entered`와 `characters_left`의 교집합은 비어 있어야 한다.
- `events_added`와 `events_resolved`의 교집합은 비어 있어야 한다.
- `flags_set.keys()`와 `flags_removed`의 교집합은 비어 있어야 한다.
- `analysis_status="applied"`이면 비어 있지 않은 `scene_patch`가 필요하다.
- `analysis_status="no_change"`이면 `scene_patch=None`, `analysis_error=None`이어야 한다.
- `analysis_status="failed"`이면 `scene_patch=None`, `analysis_error`가 필요하다.
- 구조화 분석 실패는 `dynamic_state_mode="unchanged"`이며 모든 state를 보존한다.

### 19.1.5 SceneStatePatch 적용 규칙

적용 순서는 고정한다.

1. `expected_revision == current.revision` 검증
2. ID/중복/길이/flag 검증
3. `location`, `time_label`, `situation_summary`의 non-null 필드 교체
4. `characters_left` 제거 후 `characters_entered` 추가
5. `events_resolved` 제거 후 `events_added` 추가
6. `flags_removed` 제거 후 `flags_set` 적용
7. 실제 값이 하나 이상 바뀌었는지 검증
8. `revision += 1`, `updated_turn = turn_number`, `updated_at_iso = UTC now`

거부 조건:

- revision 불일치
- 허용된 ChatProfile의 AI persona에 없는 character ID
- 현재 장면에 없는 character를 퇴장 처리
- 이미 존재하는 character를 재입장 처리
- 현재 active_events에 없는 event를 해결 처리
- 결과적으로 아무 값도 바뀌지 않는 `applied` patch

### 19.1.6 플레이어 주도권 정책

후처리 분석 프롬프트는 다음을 강제한다.

- `player_commitments`에는 현재 user 메시지가 명시적으로 선언한 행동과 확정 서술만 기록한다.
- “하려 한다”, “해볼까”, “아마”, 질문, 조건문은 확정 행동이 아니다.
- assistant가 제안한 플레이어의 감정·생각·동의·이동은 기록하지 않는다.
- NPC 대사는 그 NPC의 주장이다. narrator가 확정하거나 상태 변화로 검증되지 않으면 `established_facts`에 넣지 않는다.
- 미래 예고와 선택지는 `unresolved_hooks`에는 들어갈 수 있지만 scene flag로 확정하지 않는다.

### 19.1.7 후처리 상태 전이

```txt
assistant_message_saved
  -> post_turn_analyzing
      -> applied: TurnResult insert + SceneState revision 증가 + DynamicState 갱신
      -> no_change: TurnResult insert, SceneState/DynamicState 변경 없음
      -> failed: failed TurnResult insert, SceneState/DynamicState/Memory 변경 없음
```

- 분석 timeout: `30초`
- JSON repair 재시도: `0회`
- Provider 재호출: `0회`
- 분석 temperature: Provider가 지원하면 `0.1`, 미지원이면 Provider 기본값
- 분석 max output: `2048 tokens`
- 후처리 실패는 WebSocket `error` 이벤트를 발생시키지 않는다.
- 구조화 분석 실패 시 state mutation fallback을 실행하지 않고 failed TurnResult만 보상 transaction에 저장한다.

### 19.1.8 저장 계약

```txt
scene_states
- id TEXT PK                 # scene_<ULID>
- session_id TEXT UNIQUE FK  # chat_sessions.id, cascade delete
- state_blob BLOB NOT NULL   # SceneState JSON의 ZSTD 압축
- revision INTEGER NOT NULL DEFAULT 1
- updated_turn INTEGER NOT NULL DEFAULT 0
- updated_at TEXT NOT NULL

turn_results
- id TEXT PK                         # turn_<ULID>
- session_id TEXT FK NOT NULL        # chat_sessions.id, cascade delete
- user_message_id TEXT FK NOT NULL   # chat_messages.id
- assistant_message_id TEXT UNIQUE FK NOT NULL
- result_json TEXT NOT NULL           # TurnResult UTF-8 JSON
- analysis_status TEXT NOT NULL
- source_scene_revision INTEGER NOT NULL
- applied_scene_revision INTEGER NULL
- created_at TEXT NOT NULL
```

DB 트랜잭션 `apply_post_turn_result()`은 다음을 한 번에 수행한다.

```python
def apply_post_turn_result(
    *,
    turn_result: TurnResult,
    next_scene_state: SceneState | None,
    dynamic_state_updates: list[DynamicCharacterState],
) -> None: ...
```

어느 insert/update라도 실패하면 전체 rollback한다. assistant 메시지는 이 트랜잭션 전에 이미 저장되므로 rollback 대상이 아니다.

### 19.1.9 API 및 WebSocket 계약

```python
class SceneStateResponse(SceneState):
    persisted: bool

class TurnResultResponse(TurnResult):
    id: str
    source_scene_revision: int = Field(ge=1)
    applied_scene_revision: int | None = Field(default=None, ge=1)
    created_at_iso: str
```

`analysis_status="applied"`이면 `applied_scene_revision == source_scene_revision + 1`이다. `no_change` 또는 `failed`이면 `applied_scene_revision=None`이다.

```txt
GET /api/sessions/{session_id}/scene-state
200 SceneStateResponse
404 session 없음

GET /api/messages/{message_id}/turn-result
200 TurnResultResponse
404 message 없음 또는 해당 message에 TurnResult 없음
```

`SceneStateResponse`는 `SceneState` 필드와 `persisted: bool`을 포함한다. v1.2.0에서는 세션 생성/backfill로 항상 `persisted=true`여야 한다.

WebSocket 완료 이벤트:

```json
{
  "type": "done",
  "content": "",
  "usage": null,
  "message_id": "msg_01...",
  "turn_result_status": "applied",
  "scene_revision": 4
}
```

- `turn_result_status`: `applied | no_change | failed`
- `scene_revision`: applied/no_change이면 현재 revision, failed이면 분석 전 revision
- 기존 `type`, `content`, `usage`, `message_id` 필드는 변경하지 않는다.

### 19.1.10 실데이터 기준

초기 SceneState:

```json
{
  "session_id": "sess_01JTURNDEMO00000000000000",
  "location": "",
  "time_label": "",
  "present_character_ids": [],
  "situation_summary": "",
  "active_events": [],
  "scene_flags": {},
  "revision": 1,
  "updated_turn": 0,
  "updated_at_iso": "2026-07-12T00:00:00+00:00"
}
```

장소 이동 턴의 patch:

```json
{
  "expected_revision": 1,
  "location": "비가 내리는 중앙역 대합실",
  "time_label": "늦은 저녁",
  "situation_summary": "사용자와 유나가 막차를 기다리며 대화를 시작했다.",
  "characters_entered": ["persona_yuna"],
  "characters_left": [],
  "events_added": ["막차 운행 중단 안내가 방송됨"],
  "events_resolved": [],
  "flags_set": {"last_train_suspended": true},
  "flags_removed": []
}
```

대사만 있었던 턴:

```json
{
  "session_id": "sess_01JTURNDEMO00000000000000",
  "user_message_id": "msg_user_01",
  "assistant_message_id": "msg_ai_01",
  "turn_number": 2,
  "summary": "사용자가 유나에게 오늘 기분을 물었고 유나가 조심스럽게 답했다.",
  "outcome": "dialogue",
  "player_commitments": [],
  "npc_actions": ["유나가 오늘 긴장했다고 털어놓음"],
  "established_facts": [],
  "unresolved_hooks": ["유나가 긴장한 이유는 아직 공개되지 않음"],
  "scene_patch": null,
  "analysis_status": "no_change",
  "analysis_error": null,
  "dynamic_state_mode": "ai"
}
```

### 19.1.11 수용 기준

| ID | 기준 | 검증 |
|---|---|---|
| TR-SC01 | 세션 생성 시 revision 1 SceneState 생성 | repository/API test |
| TR-SC02 | assistant 메시지당 TurnResult 최대 1개 | unique constraint test |
| TR-SC03 | 장소 이동 patch 적용 시 revision 정확히 1 증가 | service test |
| TR-SC04 | 순수 대사는 no_change로 저장 | analyzer fixture test |
| TR-SC05 | 사용자가 선언하지 않은 행동은 player_commitments에서 거부 | policy fixture test |
| TR-SC06 | invalid revision/character/event/flag patch는 전체 거부 | validator test |
| TR-SC07 | 분석 실패 시 assistant 메시지 보존, Scene/Dynamic/Memory 변경 0건 | integration test |
| TR-SC08 | DB 저장 실패 시 Scene/Dynamic/TurnResult 전체 rollback | transaction test |
| TR-SC09 | 다음 턴 prompt에 최신 SceneState 블록 포함 | prompt test |
| TR-SC10 | Scene/Turn Inspector가 조회 전용으로 결과 표시 | browser manual + API test |
| TR-SC11 | 기존 WebSocket done consumer가 계속 동작 | WebSocket regression test |
| TR-SC12 | migration이 기존 세션에 기본 SceneState backfill | migration test |

### 19.1.12 구현 경계

- Always: UTF-8, 한국어 주석, strict Pydantic, Alembic migration, 테스트 우선, 문서 동기화
- Ask first: 계약 필드 변경, LLM 후처리 호출 분리, 외부 dependency 추가, SceneState 수동 편집 도입
- Never: 자연어 regex만으로 state patch 생성, invalid patch 부분 적용, assistant 메시지 삭제, 사용자 미선언 행동 확정, 기존 DynamicState 테이블 의미 변경

---

## 19.2 v1.2.0 감사 remediation 계약

> 상태: **기능 구현 및 literal checklist 완료, 전체 audit gate HOLD**
>
> 감사 provenance: `docs/audit/audit_report_9.md`는 coder remediation/verification evidence다. 2026-08-29 기준 `docs/audit/audit_report_10.md`이 독립 HOLD를 판정했으며, 이후에는 `docs/audit/`에서 더 높은 번호로 생성된 독립 read-only 보고서가 이 기준 시점 판정을 대체한다. 고정 report 번호에는 영구 authority를 부여하지 않는다.
>
> 근거: `docs/multi_audit/1/final_audit_report_1.md`의 FIN-F001~FIN-F022
>
> 설계 결정: `DESIGN_DECISIONS.md` DD-32

### 19.2.1 canonical identity와 live state

- RP 캐릭터의 canonical entity와 ID는 `AIPersona(ai_)`다. `ChatProfile.ai_persona_ids`, 장면 등장 인물, 캐릭터별 DynamicState, TurnResult attribution, prompt source ID가 같은 ID를 사용한다.
- `PersonaCard(pc_)`는 기존 VibeSmith 원문/아카이브 호환 데이터로만 유지하며 런타임 FK의 대상이 아니다. migration은 직접 PK 참조로 deterministic `ai_legacy_...` ID를 만들 수 있지만 이름 기반 추측 mapping은 금지한다.
- 세션별 live state는 `SceneState + AIPersona별 DynamicCharacterState`다. `SceneState.active_facts`와 `SceneState.unresolved_hooks`는 history trimming 이후에도 유지되는 bounded continuity projection이다.
- `active_facts`와 `unresolved_hooks`는 각각 최대 32개다. patch의 add/resolve 연산만 허용하고, 해결된 hook과 제거된 fact는 live prompt에서 재주입하지 않는다. 전체 TurnResult는 append-only 감사 기록으로 남긴다.
- DynamicState의 live memories는 최대 32개, events는 최대 16개다. 새 항목 적용 뒤 오래된 항목부터 archive 대상이 되며 live blob과 analyzer prompt에는 상한 안의 항목만 포함한다.

### 19.2.2 턴 무결성과 실패 의미

- 한 세션은 process-local `TurnCoordinator` single-writer로 직렬화한다. 현재 user message ID는 WebSocket handler가 저장 직후 service에 명시적으로 전달하며 `msgs[-2]` 추론을 금지한다.
- 같은 `(session_id, user_message_id)`와 `assistant_message_id`는 각각 최대 한 TurnResult만 허용한다. DynamicState는 `(session_id, character_id)`가 unique다.
- SceneState와 DynamicState는 DB conditional update의 expected revision/version이 일치할 때만 갱신한다. 한 항목이라도 충돌하면 전체 state transaction을 rollback한다.
- `no_change`는 장면, continuity, 모든 캐릭터 상태가 불변인 경우다. `failed`는 분석·timeout·검증·state transaction 실패를 뜻하며 SceneState와 DynamicState를 바꾸지 않는다.
- 모든 실패는 assistant message를 보존하고, 원래 source scene revision과 정규화된 오류를 가진 durable failed TurnResult를 별도 보상 transaction으로 최대 한 번 기록한다.
- 후처리 전체 wall-clock deadline은 30초다. timeout/cancel 시 Provider iterator를 닫고 failed 결과를 기록한다.

### 19.2.3 PromptOrder와 bounded context

- `prompt_order_json`은 §12.2의 `{kind, enabled, order_index}` 객체 배열만 허용한다. unknown kind, 중복 kind, 잘못된 타입은 API에서 422로 거부한다.
- `system_base`와 `current_input`은 정확히 한 번 포함되고 항상 enabled다. `chat_history`는 생략 가능하다. 빈 order는 server default로 정규화한다.
- 모든 prompt source는 하나의 total input budget을 공유한다. output reserve를 먼저 제외한 뒤 system/current input, scene/dynamic/continuity, persona, 관련 lore/world, contiguous recent history 순서로 whole-block 선택한다.
- current input은 최대 32 KiB, assistant output은 최대 2 MiB, prompt snapshot JSON은 최대 256 KiB, 압축 blob은 1 MiB, 해제 결과는 4 MiB다. 초과 입력은 저장 전에 거부하고 초과 출력/상태는 명시적 실패로 종료한다.
- history query는 최근 64개 메시지만 읽는다. 선택은 최신 메시지부터 연속된 suffix이며 첫 budget 초과에서 중단한다. role과 message ID는 content 비교 없이 원본 레코드 provenance로 유지한다. snapshot의 truncation 진단은 count와 최대 64개 ID로 제한한다.

### 19.2.4 attribution과 신뢰 경계

- analyzer의 `character_updates`는 `character_id`를 가진 배열이다. ChatProfile allowlist 밖 ID, 중복 ID, assistant가 만든 player commitment, 존재하지 않는 scene character patch는 전체 분석 결과를 거부한다.
- Lore activation key는 저장/API/matcher 모두에서 strip 후 1자 이상이어야 하며 casefold 기준 중복을 거부한다.
- WebSocket은 loopback binding, 자체 Origin allowlist, URL log에 남지 않는 subprotocol session capability, 32 KiB frame, session별 초당 4 frame burst 제한을 적용한다. 브라우저 Origin이 없으면 요청을 거부한다.
- Gemini는 custom URL을 받지 않는다. OpenRouter의 key-bearing 요청은 `https://openrouter.ai/api/v1`만 허용한다. LM Studio는 credential 없는 `http(s)` loopback endpoint만 허용하며 redirect를 따르지 않는다.
- Provider/LLM/user/DB 문자열은 DOM API의 `textContent`로 렌더링한다. HTML template에 넣어야 하는 값은 공용 context-aware encoder를 거친다.
- secret write 뒤 DB 저장 실패 시 새 secret을 보상 삭제한다. Provider 삭제는 secret 삭제가 실패하면 DB row 삭제를 중단하고 오류를 표면화한다.

### 19.2.5 migration과 삭제

- 신규 세션과 revision 1 SceneState는 같은 DB transaction에서 생성한다.
- `alembic_version` 없는 DB는 실제 table/column/index topology와 일치하는 마지막 완전 revision에만 stamp한다. 부분 topology는 head stamp하지 않고 진단 가능한 fail-stop으로 종료한다.
- 세션 삭제는 TurnResult, Memory, DynamicState, SceneState, ChatMessage, ChatSession 순서를 FK-enabled 단일 transaction/cascade 정책으로 처리한다. 이 로컬 앱의 명시적 삭제는 archive 보존 없이 세션 그래프 전체를 삭제한다.

### 19.2.6 완료 gate

- FIN-F001~FIN-F022 각각에 재현 테스트 또는 source/contract 검사가 연결되어야 한다.
- fresh/legacy/partial DB, 1/100/1,000-turn bounded state, 두 캐릭터 attribution, concurrent/retry, timeout, corrupt/oversized blob, WebSocket Origin/frame, Provider URL, DOM sink를 결정적으로 검증한다.
- ruff, mypy, 전체 no-cache pytest, `git diff --check`, PyInstaller build/smoke가 완료되기 전에는 v1.2.0 PASS 또는 구현 완료로 표기하지 않는다.

### 19.2.7 Turn 6 복구 계약

- `player_commitments`는 현재 user message에서 그대로 인용한 완전한 절만 허용한다. 질문, 부정, 의향, 조건 절은 substring이 일치해도 거부한다.
- process-local `TurnCoordinator`가 WebSocket frame 수락, user message 저장, prompt cutoff, Provider, assistant 저장, post-turn까지 소유한다. 지원 runtime은 단일 worker이며 multi-worker는 이 버전의 운영 범위 밖이다.
- frame limiter는 connection이 아니라 session 단위로 초당 4개를 합산한다. WebSocket capability는 handshake 때 1회 소비한다.
- post-turn analysis history는 UTF-8 64 KiB, 완성 analysis prompt는 256 KiB를 넘지 않는다. 현재 user/assistant pair와 live state를 우선 보존한다.
- Provider kind는 생성 후 변경할 수 없다. endpoint/credential 종류 변경은 새 Provider profile 생성으로 수행한다.
- session detail message page는 기본 50개, 최대 100개다. snapshot은 별도 endpoint에서만 조회하고 한 page의 message content는 2 MiB 이하로 제한한다.
- frontend는 처음 50개를 렌더링하고 명시적 older-page CTA를 제공하며 한 번에 유지하는 message bubble은 최대 500개다.
- legacy PersonaCard migration은 row FK뿐 아니라 bounded decode한 DynamicState blob 내부 `character_id`도 deterministic canonical ID로 다시 인코딩한다. 손상 blob은 fail-stop한다.

### 19.2.8 Turn 8 장기 세션 read/work 계약

- DB의 legacy oversized message 원문은 변경하지 않는다. session page query는 message당 최대 256 KiB BLOB prefix만 읽고 page 총 UTF-8 2 MiB budget을 적용하며 `content_truncated=true`, `original_content_bytes`를 포함한다.
- oversized preview row도 정상 cursor anchor가 되며 다음 page는 그 row 이전 message부터 연속해서 조회한다. 이 버전은 oversized 원문 download/detail API를 추가하지 않는다.
- `chat_messages(session_id, created_at, id)` index는 recent history와 cursor order를 지원한다. `chat_messages(session_id, role)` index는 turn count를 지원한다.
- recent/page/count `EXPLAIN QUERY PLAN`에는 `SCAN chat_messages`와 `USE TEMP B-TREE FOR ORDER BY`가 없어야 한다.
- 1천/1만/10만 message fixture에서 각 hot query는 로컬/CI SQLite 기준 100 ms 미만이어야 한다. query-plan gate가 주된 구조적 완료 기준이고 latency는 회귀 경보 기준이다.

### 19.3 Multi-audit Turn 2 contract-first remediation

> 상태: **coder remediation/verification 완료, 독립 재감사 대기 HOLD** — 기준은 `docs/multi_audit/2/final_audit_report_2.md`, 계획은 `docs/remediation/turn2_remediation_plan.md`, 실행 증거는 `docs/remediation/turn2_remediation_evidence.md`다.

- Vibe Persona v1은 `schema_version` metadata와 `generation_summary`, `fixed_canon`, `core_dynamic`, `social_model`, `behavior_rules`, `habits`, `emotional_dynamics`, `memory_policy`, `response_rules`, `coherence_report` 10개 content section을 모두 요구한다.
- Persona/Lore/World 생성은 저장되지 않은 bounded draft를 반환한다. 사용자가 검토·승인한 뒤 별도 create/batch endpoint로 저장하며 실패·취소 draft는 canon에 영향을 주지 않는다.
- source Persona JSON의 behavior/emotion/memory/response/habit section은 archival 전용이 아니라 first/next prompt와 analyzer의 bounded runtime policy source다. `social_model.relationship_state`는 session 생성 시 character별 DynamicState 초기값으로 투영한다.
- Lore/World draft는 1~10개, title 120자, content 16 KiB, key 최대 16개/각 80자, 전체 JSON 256 KiB를 넘지 않는다. 일부 invalid item, 중복, requested category 불일치 또는 chunk 하나의 실패도 전체 failed다.
- World category는 `world_entries.category`에 영속화하고 API·prompt source metadata에 유지한다. 승인 저장은 batch UoW와 request idempotency key로 all-or-nothing 적용한다.
- Provider stream은 profile `timeout_seconds` 안에 종료하고 공백이 아닌 assistant text를 최소 1 byte 생산해야 한다. empty/malformed/timeout/cancel은 assistant 성공 row를 만들지 않고 stable error와 recoverable session status를 반환한다.
- WebSocket sender는 bounded queue와 awaited ordered send를 사용한다. frame 32 KiB, per-session aggregate rate, connection/idle timeout을 server boundary에서 강제한다.
- post-turn mutation은 current user/assistant content의 exact evidence span을 요구한다. 근거 없는 fact/location/flag/commitment는 failed/unresolved로 격리한다. semantic delta가 없으면 `no_change`이며 Scene/Dynamic/Memory version은 불변이다.
- `no_change`와 `failed`는 SceneState, 모든 DynamicState, Memory 전체 불변이다. keyword fallback mutation은 지원하지 않는다.
- TurnResult의 두 message, SceneState, DynamicState row와 decoded blob은 같은 session/character identity여야 한다. 불일치는 transaction과 prompt 소비 전에 fail-stop한다.
- migration은 revision별 complete topology와 `PRAGMA foreign_key_check`를 DDL/stamp 전에 검증한다. partial/orphan DB는 변경 없이 중단하고 같은 입력으로 재실행 가능해야 한다.
- session 삭제는 coordinator closing 상태에서 새 turn을 거부하고 active provider/post-turn task를 cancel·await한 뒤 graph를 삭제한다.
- UI는 모든 selected character state, facts/hooks, post-turn status와 recoverable error를 wide panel 및 compact drawer에서 제공한다. UserPersona CRUD, Vibe draft 승인, 실제 bounded Provider payload의 pre/post inspector를 제공한다.
- navigation/session/tab/dialog는 semantic element, keyboard, roving focus, Escape, focus restore를 지원한다. 외부/DB/error 문자열은 `textContent`/DOM property 또는 context-safe encoder만 사용한다.
- request별 `output_language`가 있으면 그것이 authority이고 없을 때만 global preference를 사용한다. JSON mode capability는 Provider raw evidence가 명시한 경우에만 true다.
- API 오류는 stable `{error:{code,message}}` 의미와 413/422/409 status로 정규화하며 stack/raw secret/provider body를 client에 노출하지 않는다.

### 19.3.1 Turn 3 residual closure

> 상태: **Historical coder remediation claim, Turn 4 독립 HOLD로 대체** — 기준은 `docs/multi_audit/4/final_audit_report_4.md`이며, Turn 3 evidence는 provenance로만 유지한다.

- Persona v1의 모든 nested section은 versioned typed model로 검증한다. 임의 dict, wrong scalar/list type, field/item/byte bound 초과와 extra nested key를 거부한다.
- Vibe `persona_ids`/`lorebook_ids`는 존재하고 활성인 대상만 허용한다. 하나라도 missing/disabled이면 생성 호출 전 fail-closed하며 active context는 item 수와 UTF-8 byte budget으로 제한한다.
- Provider model refresh는 기존 cache를 유지한 채 새 capability 전체를 하나의 transaction으로 검증·교체한다. 중간 실패는 old cache를 그대로 보존한다.
- Provider/Vibe/PostTurn iterator cleanup은 total operation deadline 안에 포함한다. `aclose()`가 deadline 안에 끝나지 않으면 bounded cancellation 후 stable failure로 종료한다.
- WebSocket producer와 sender failure를 함께 감시하며 send failure 시 queue wait를 중단하고 stable error/close로 복구한다. Uvicorn은 protocol-level `ws_max_size=32 KiB`를 적용한다.
- Scene grounding은 add/set뿐 아니라 remove/resolve/leave를 포함한 모든 destructive operation에 typed evidence span을 요구한다. natural character name evidence는 ChatProfile의 canonical name→ID mapping을 거쳐 검증한다.
- failed TurnResult 보상 경로도 success UoW와 동일한 user/assistant role 및 same-session attribution validator를 사용한다.
- compact navigation은 Settings를 포함한 모든 primary destination을 제공한다. WebSocket close/error는 visible recovery action과 streaming reset을 제공한다.
- setup/edit modal은 `role=dialog`, `aria-modal`, accessible name, Escape, initial focus, focus restore를 공통 lifecycle로 적용한다.
- 동적 값은 quoted HTML attribute에 문자열 보간하지 않는다. input/select/checkbox와 dataset은 DOM property API로 설정한다.
- request `output_language`는 optional이다. 명시하면 request가 우선하고 생략하면 global preference가 authority다.
- REST text bounds는 UTF-8 byte 기준을 service boundary에서 재검증한다. WebSocket close/reason과 client error에는 raw exception을 노출하지 않는다.
- release verification은 새 temporary venv를 `requirements.lock --require-hashes`로 설치한 뒤 pytest/ruff/mypy/build/package smoke를 실행해야 한다.

### 19.3.2 Turn 4 residual closure

> 상태: **Historical coder remediation claim, Turn 5 독립 HOLD로 대체** — 독립 입력은 `docs/multi_audit/5/final_audit_report_5.md`; Turn 4 evidence는 provenance로 유지한다.

- Persona dynamic map은 map count뿐 아니라 각 key/value의 명시적 문자 상한을 적용하고 `limit-1`, `limit`, `limit+1`을 결정적으로 검증한다.
- 모든 Scene mutation은 `operation`, canonical `target`, `source_message`, current-turn `source_span`으로 구성된 typed evidence를 정확히 하나 이상 가진다. flag의 내부 key/value literal 대신 지정 message의 자연어 exact span이 인과 근거이며, character target은 canonical ID/name mapping을 추가 검증한다.
- dialog controller가 Cancel, Escape, Save 성공, programmatic hide/remove와 navigation teardown을 소유하고 열기 전 focus target을 복구한다.
- 외부·DB·Provider 문자열은 HTML template의 동적 attribute에 보간하지 않는다. `aria*`, `title`, `dataset`, `value`, ID와 action metadata는 element 생성 후 DOM property API로만 설정한다.
- 선택 reference의 missing/disabled/duplicate/count/byte validation 실패는 Provider 호출 전에 stable HTTP 422 `VALIDATION_ERROR`로 반환한다.
- WebSocket normal error event와 close reason은 allowlist된 stable message만 노출하며 raw service/provider exception과 secret-like text는 client 및 일반 로그에 포함하지 않는다.
- coder fixture와 fresh locked package/Chrome 결과는 독립 판정이 아니며, 다음 numbered audit만 HOLD/PASS를 갱신한다.

### 19.3.3 Turn 5 causal evidence와 SPA lifecycle closure

> 상태: **Historical coder remediation claim, Turn 6 독립 HOLD로 대체** — 독립 입력은 `docs/multi_audit/6/final_audit_report_6.md`; Turn 5 evidence는 provenance로 유지한다.

- location/time/summary/event/fact/hook mutation evidence는 normalized target 자체가 지정된 current-turn exact span에 포함되어야 한다. message에 존재하지만 target과 무관한 span은 canon 근거가 아니며 state/revision을 변경하지 않는다.
- character mutation은 canonical ID→name mapping, flag mutation은 코드가 소유한 canonical key token→natural alias/state mapping을 통과해야 한다. analyzer가 제출한 임의 alias만으로 관계를 승인하지 않는다.
- evidence `canonical_target`, `normalized_claim`, `source_span`은 최대 2,000자를 표현해 `situation_summary`의 허용 상한과 일치한다. 각 Scene field/list/key/value의 기존 최대 상한은 그대로 강제한다.
- SPA renderer가 persistent page container에 등록하는 listener는 route-scoped AbortSignal의 단일 소유권을 가진다. navigation/re-render 전에 이전 signal을 abort하며 1/2/10회 왕복 후에도 action과 API side effect는 정확히 1회다.
- dialog open은 재방문 횟수와 무관하게 visible 상태, initial focus, focus trap과 close restore를 유지한다.
- coder evidence는 독립 PASS가 아니며 다음 numbered audit만 전체 HOLD/PASS를 갱신한다.

### 19.3.4 Turn 6 rapid-navigation closure

> 상태: **Historical coder remediation claim, Turn 7 독립 HOLD로 대체** — 독립 입력은 `docs/multi_audit/7/final_audit_report_7.md`; Turn 6 evidence는 provenance로 유지한다.

- router는 navigation마다 단조 증가 generation과 AbortController를 발급한다. 이전 generation의 renderer는 destination nav, DOM, focus 또는 action owner가 될 수 없다.
- `apiGet`/`apiPost`/`apiPut`/`apiDelete`는 optional `AbortSignal`을 실제 `fetch`에 전달한다. abort는 사용자 오류 toast나 runtime error로 승격하지 않는다.
- Chat, UserPersona, Settings를 포함한 10개 primary renderer는 route signal을 받고 모든 primary await 이후 `signal.aborted` 또는 stale generation이면 DOM/listener/focus 변경 없이 종료한다.
- 검증 fixture는 각 page의 primary endpoint 응답을 500ms 지연하고 navigation 시작 10ms 후 away page를 선택한다.
- 10개 page 각각에서 destination active nav와 destination 고유 DOM이 일치하고 runtime error, stale listener/action/API side effect는 모두 0이어야 한다.
- normal-speed 1/2/10회 왕복 fixture와 dialog visible/initial focus/close restore 계약도 계속 통과해야 한다.
- coder evidence는 독립 PASS가 아니며 다음 numbered audit만 전체 판정을 갱신한다.

### 19.3.5 Turn 7 durable mutation completion

> 상태: **coder remediation/locked verification 완료, Turn 8 독립 재감사 전까지 HOLD** — 독립 입력은 `docs/multi_audit/7/final_audit_report_7.md`, coder evidence는 `docs/remediation/turn7_remediation_evidence.md`다.

- UserPersona create/update/delete와 Settings save/reset은 사용자가 제출한 durable mutation intent다. navigation AbortSignal을 mutation fetch에 전달하지 않고 서버 응답까지 정확히 한 번 실행한다.
- mutation 시작 10ms 뒤 away-navigation이 발생해도 이전 route는 성공/실패 toast, DOM refresh, focus 변경 또는 후속 action을 commit하지 않는다.
- mutation의 server durable outcome은 create 1행 추가, update 대상 값 변경, delete 대상 부재, save 설정 값 반영, reset 기본값 반영으로 API 재조회해 검증한다.
- mutation transport 자체가 실제 실패하고 route가 여전히 current일 때만 error toast를 표시한다. stale route의 성공/실패 응답은 조용히 폐기한다.
- fixture는 각 POST/PUT/DELETE를 500ms 지연하고 10ms 뒤 away-navigation한다. destination nav/DOM 일치, AbortError toast/runtime error 0, request completion 1회와 durable outcome 일치를 요구한다.
- primary GET은 §19.3.4의 abortable policy를 유지한다. durable mutation 정책을 read cancellation에 확장하지 않는다.
- coder evidence는 독립 PASS가 아니며 다음 numbered audit만 전체 판정을 갱신한다.

---

## 19.4 동적 월드 리메디에이션 및 채팅 중심 UI 계약 (FD-01 ~ FD-13, Phase 0 ~ Phase 4)

> 상태: **계약 동결 (Document-First Frozen Contract, 2026-12-07)**
>
> 근거: `docs/remediation/dynamic_world_audit_report.md`, `docs/remediation/dynamic_world_remediation_plan.md`
>
> 설계 결정: `DESIGN_DECISIONS.md` DD-41 ~ DD-45
>
> 우선순위 안내: 이 절(§19.4)의 동결 계약은 이전 절(§12.5 MVP 토큰 근사, §19.1.2/DD-31 조회 전용 제약, §19.3.3 verbatim 해소/요약 강제, 상시 10-메뉴 사이드바 UI) 중 충돌하는 조항을 명시적으로 대체한다. `dynamic_world_audit_report.md` §6의 Verified Healthy 불변조건(단일 트랜잭션 CAS, `PRAGMA foreign_keys=ON`/`WAL`, `delete_graph` 역순 삭제, ZSTD 1 MiB/4 MiB 폭탄 방어, batch `sha256` 멱등성, `PromptOrder` 필수 블록 검증, SPA primary GET `AbortController`·durable mutation·포커스 트랩·CSP·WS capability)은 전 Phase에서 100% 보존한다.

### 19.4.1 Phase 0 긴급 데이터 보존·취소·스키마·UI 데드락/레이스 계약 (`FD-01`, `FD-02` cancel, `FD-03`, `FD-07` Phase 0)

1. **FD-01 — 어시스턴트 응답 보존 및 스냅샷 격리 (`CRIT-01`)**
   - `ChatService.save_assistant_message(session_id, content, prompt_snapshot=...)`에서 `prompt_snapshot.messages`를 순회할 때 지역 변수명을 `msg_content`로 격리하여 파라미터 `content`(LLM 응답 원문)를 재할당하거나 덮어쓰지 않는다.
   - 검증 계약: 비어 있지 않은 Mock Provider 스트림 + `prompt_snapshot != None` 경로의 다중 턴 E2E에서 1턴 DB `assistant` 원문 보존 → 2턴 `PromptService` 히스토리 주입 일치 → `PostTurnAnalyzer`의 `assistant_text` 수신 일치를 모두 단언한다.

2. **FD-02 (Phase 0 취소 경계) — WebSocket `producer_task` 취소 및 무변이 보장 (`CRIT-03`)**
   - `_stream_ai_response()`의 `asyncio.CancelledError` 및 일반 `Exception` 블록은 `sender_task`뿐만 아니라 `producer_task.cancel()`을 호출하고 `await asyncio.gather(producer_task, return_exceptions=True)`로 완료를 대기한다.
   - 텍스트 스트리밍 중 취소 시 부분 응답은 DB에 저장하지 않으며 백그라운드 후처리(`_post_turn_process`)나 `scene_states`/`dynamic_states`/`turn_results` 무단 변이가 0건이어야 한다.

3. **FD-03 — `LoreEntry` 단일 진실원 스키마 및 `Worldbook` 4청크(40개) 승인 (`CRIT-04`, `CRIT-05`)**
   - `LoreEntry` 쓰기(`LoreEntryCreateRequest`, `LoreEntryUpdateRequest`, `parse_lore_response`)와 읽기(`LoreEntryData`)는 단일 공통 상수를 공유한다:
     - `LORE_CONTENT_MIN_LEN = 1`
     - `LORE_CONTENT_MAX_LEN = 6000` (문자 수 상한) 및 UTF-8 `16384` bytes(16 KiB) 상한 동시 적용
   - `activation_keys`는 쓰기·읽기 공통 정규화기에서 각 키 `strip()` 후 비어 있지 않은 키만 허용하며, `casefold()` 기준 중복 키는 입력 순서를 보존하여 자동 제거한다(단, 정규화 후 유효 키가 0개이거나 16개 초과/개별 80자 초과 시 422 거부).
   - `PromptService.build_prompt()`는 `enabled=True`인 `LoreEntryRow`만 `LoreEntryData`로 역직렬화한다. 기존 DB에 손상된 행이 존재하더라도 행 단위 예외(`ValidationError`/`ValueError`)를 포착해 경고 로깅 후 해당 행만 건너뛰며 세션 전체를 크래시시키지 않는다.
   - `WorldBatchSaveRequest`와 `parse_world_response()`의 엔트리 상한을 `max_length = 40`(4청크 × 10개)으로 상향하고, 청크 간 중복 제목(`title.strip().casefold()`)은 선행/병합 규칙으로 자동 중복 제거한다.
   - 프론트엔드 `worldbooks.js` 및 `lorebooks.js`의 VibeFill 승인 모달은 최대 40개 엔트리를 렌더링하며 **개별 항목 체크박스 선택**(전체 선택/해제 포함)과 **전체 내용 펼침 미리보기**를 제공한다. 선택 항목이 0개이면 승인 버튼을 비활성화한다.

4. **FD-07 (Phase 0 UI 데드락 및 레이스 해소 — `CRIT-06`, `CRIT-08`)**
   - 편집/삭제 버튼 연결:
     - `frontend/js/pages/providers.js`: 기존 `PUT /api/providers/{id}` 편집 로직에 연결되는 명시적 편집 버튼 노출.
     - `frontend/js/pages/models.js`: 기존 `PUT /api/model-profiles/{id}` 편집 모달/폼 연결 버튼 노출.
     - `frontend/js/pages/chat_profiles.js`: 기존 `PUT /api/chat-profiles/{id}` 편집 모달/폼 연결 버튼 노출.
     - `frontend/js/pages/chat_session.js`: 세션 항목별 삭제 버튼 + 확인 모달(`dialog.js` 포커스 트랩 적용) → `DELETE /api/sessions/{id}` 연결.
   - `UserPersona` 폼 초기화 불변조건 (`frontend/js/pages/user_personas.js`): "새로 작성" 또는 폼 리셋 시 hidden `#up-id` 값을 명시적으로 `""`로 초기화하여 신규 생성 요청(`POST`)이 기존 페르소나를 덮어쓰는(`PUT`) 사고를 원천 차단한다.
   - 세션 전환 레이스 & WS 누수 차단 (`chat_session.js`, `chat_composer.js`):
     - 세션 전환마다 단조 증가하는 `sessionGeneration`과 전용 `AbortController`를 발급한다.
     - `selectSession()`, `connectWebSocket()`, `loadOlderMessages()`, `refreshDynamicState()`, `refreshSceneState()`, `showPromptSnapshot()`의 모든 `await` 경계 직후 `generation === sessionGeneration && !signal.aborted && getState('currentSessionId') === sessionId`를 검증한다.
     - `connectWebSocket()`은 `POST /api/sessions/{id}/ws-capability` 응답 직후 generation 또는 현재 세션이 변경되었으면 `new WebSocket(...)` 생성을 즉시 중단하여 크로스-세션 DOM 오염 및 세션당 WS 상한(`limit=2`) 누수를 차단한다.

### 19.4.2 Phase 1 한국어 동적 세계관 루프·컨텍스트 예산·오류 계약·실시간 채팅 (`FD-02` full, `FD-03` category, `FD-04`, `FD-05`, `FD-06`, `FD-07` UX)

1. **FD-02 (Phase 1 후처리 단계 분리 & Keepalive)**
   - WebSocket 서버 이벤트 계약:
     - 스트리밍 청크: `{"type": "chunk", "content": "<str>"}`
     - AI 응답 DB 커밋 직후·후처리 진입: `{"type": "analyzing", "message_id": "<assistant_msg_id>"}`
     - 후처리 완료: `{"type": "done", "message_id": "<assistant_msg_id>", "turn_result_status": "applied"|"partial"|"no_change"|"failed", "scene_revision": <int>}`
     - Keepalive: 서버는 `asyncio.timeout(30)` 단위로 수신 대기하며 유휴 30초마다 `{"type": "ping"}`을 송신하고 클라이언트는 `{"type": "pong"}`으로 응답한다. 무응답 누적이 `120`초를 초과하면 정상 종료 코드로 연결을 닫는다. `TimeoutError`가 치명 예외로 전파되지 않는다.
   - 취소 경계: `analyzing` 이벤트 수신 이후(AI 응답 DB 커밋 완료) 사용자가 중지를 눌러도 완료된 AI 응답 텍스트를 화면에서 삭제·덮어쓰지 않고 후처리만 안전 중단(또는 백그라운드 완료)한다.
   - WS 연결 끊김 상태에서 `sendMessage()` 호출 시 무음 반환을 금지하고 재연결 시도 또는 사용자 가시 복구 토스트를 표시한다.

2. **FD-03 (`WorldEntry.category` 전 계층 연결 — `HIGH-11`)**
   - `WorldEntryCreateRequest`, `WorldEntryUpdateRequest`, `WorldEntryData`, `POST /api/worldbooks/{id}/entries`, `PUT /api/world-entries/{id}`, `GET /api/worldbooks/entries/{id}` 및 `frontend/js/pages/worldbooks.js` 목록 배지·생성/편집 폼에 `category` 필드를 전면 연결한다(미지정 시 기본값 `null` 또는 `"general"` 허용, 최대 64자).

3. **FD-04 — `PostTurnAnalyzer` 근거 검증 & `SceneState` 진화 재설계 (`CRIT-02`, `MED-01`, `MED-02`)**
   - **추가 연산(`event_add`, `fact_add`, `hook_add`, `location_set`, `time_set`)**: 의미적 `evidence` 첨부와 프롬프트 인젝션 패턴 차단은 유지하되, 현재 턴 대사의 verbatim 연속 부분문자열 강제를 완화하여 **핵심 어근/키워드 앵커 1개 이상 일치 또는 구조화 출력 검증**으로 전환한다.
   - **해소/제거 연산(`event_resolve`, `fact_remove`, `hook_resolve`)**: 새 대사 verbatim 요구를 **완전 제거**한다. 대신 `target`이 현재 `SceneState`에 실재하는지(공백/대소문자 정규화 매칭 포함)와 비어 있지 않은 짧은 해소 근거(`evidence`) 존재 여부만 검증한다.
   - **`summary_set`**: 현재 턴 verbatim 강제를 제거하고 `1`~`300`자(UTF-8 기준 정상 범위) 한국어/영어 합성 요약을 허용한다.
   - **자동 승격 모순 제거**: `scene_patch: null`일 때 `established_facts`/`unresolved_hooks`를 `evidence=[]` 패치로 자동 승격해 `ValueError`를 유발하는 로직을 제거한다.
   - **`scene_flags`**: 영어 11단어 화이트리스트(`_FLAG_TOKEN_ALIASES`)를 제거하고 `FLAG_KEY_PATTERN`과 값 타입(`bool | str | int`) 검증만 적용한다.
   - **`_NON_COMMITMENT_PATTERN` 한국어 오탐 제거**:
     - 부정 부사 `"안"`은 `(?:^|\s)안\s+(?=\S)`로 한정한다(`"안으로 들어간다"`, `"안녕하세요"` 통과).
     - `"아니"`는 단독 부정 어절 `(?:^|\s)아니(?:야|다|오|에요|예요|라고)?(?:\s|$)`로 한정한다(`"피아니스트"` 통과).
     - 조건 어미 `"면"`은 `(?:으)?면\s+`로 한정한다(`"정면"` 통과).
   - **부분 실패 격리 (`analysis_status = "partial"`)**: `scene_patch` 검증이 실패하더라도 `scene_patch`만 스킵하고 유효한 `character_updates`(관계·감정·기억)는 정상 커밋하며 `TurnResult.analysis_status = "partial"`로 기록한다. `scene_patch`·`character_updates` 모두 무효/실패 시 `failed`이며 모든 상태 불변을 유지한다.
   - **`SceneState` 시간순 보존 및 FIFO 퇴거(Eviction)**: `apply_patch()`에서 알파벳 `sorted()`를 제거해 삽입 시간순을 유지한다. `active_events`·`active_facts`·`unresolved_hooks`가 `32`개, `scene_flags`가 `64`개에 도달한 상태에서 신규 항목이 추가되면 가장 오래된 항목부터 FIFO 퇴거하여 상한 동결을 방지한다.
   - **분석 프롬프트/파서 견고화**: JSON 예시의 `//` 주석 제거, 유효 `evidence` JSON 예시 명시, 닫히지 않은 ```` ```json ```` 코드 펜스 안전 복구 파싱, `ModelCapability.supports_json_mode == True` 시 구조화 JSON 모드 요청 활성화.

4. **FD-05 — `PromptAssembler` 2단계 예산·한국어 토큰 추정·역할 교대·중복/모순 제거 (`CRIT-07`, `HIGH-01`, `HIGH-02`, `HIGH-04`~`06`, `MED-04`, `MED-05`)**
   - **한국어 친화 토큰 추정 공식 (`prompt_blocks.py`)**:
     ```python
     ASCII_TOKENS_PER_CHAR = 0.25
     NON_ASCII_TOKENS_PER_CHAR = 1.5
     MESSAGE_FRAMING_OVERHEAD_TOKENS = 4

     def estimate_tokens(text: str) -> int:
         if not text:
             return 1
         ascii_chars = sum(1 for ch in text if ord(ch) < 128)
         non_ascii_chars = len(text) - ascii_chars
         return max(1, math.ceil(ascii_chars * ASCII_TOKENS_PER_CHAR + non_ascii_chars * NON_ASCII_TOKENS_PER_CHAR))
     ```
     메시지 단위 예산 계산 시 각 메시지마다 `MESSAGE_FRAMING_OVERHEAD_TOKENS = 4`를 가산한다.
   - **컨텍스트 초과 자동 복구**: Provider가 컨텍스트 길이 초과 오류(HTTP 400 / context-length exceeded)를 반환하면 히스토리와 로어북 예산을 50% 축소하여 **정확히 1회** 자동 재시도한다.
   - **2단계 예산 배분 우선순위 (§19.2.3 준수)**:
     1. **1단계 (필수·연속성 선할당)**: `system_base` + `current_input` → `scene_state` → `dynamic_state`(캐릭터별 독립 블록으로 분리; `ai_persona` 블록 활성 여부와 무관하게 우선 배분하여 무음 탈락 차단).
     2. **2단계 (잔여 예산 배분)**: `ai_persona`(캐릭터별 블록) → `user_persona` → `worldbook`(전역 `priority` 내림차순 정렬, 상한 `WORLD_ENTRY_MAX_INSERT_TOKENS = 5000`) → `lorebook`(`break`→`continue` 수정, 최근 8개 메시지 + `current_input` + `SceneState` 텍스트 포함 스캔, `[-8:]` 정규화, 최대 12건·`LOREBOOK_MAX_INSERT_TOKENS = 3000`) → `chat_history`(최신 우선 연속 suffix).
   - **`PromptOrder` 상대 배치 & 역할 교대 정규화 (`R2-H05` 보강)**:
     - `chat_history` 뒤에 배치된 `lorebook`/`user_persona`/`worldbook` 블록은 3사 Provider 호환성(OpenRouter Claude/Mistral/Gemma/Llama-3 400 오류 및 Gemini `system_instruction` 끌어올림으로 인한 `[user, user]` 유발)을 보호하기 위해 대화 중간 `role="system"` 슬롯을 생성하지 않고, `current_input` 사용자 메시지의 구조화 프리픽스(`[장면 참고 맥락]\n...\n\n[현재 입력]\n...`)로 결합한다. 이를 통해 모든 Provider에서 단일 선두 `system` + 엄격한 `user`/`assistant` 교대를 보장하고 스냅샷과 실제 전송 페이로드 순서를 일치시킨다.
     - 연속 동일 역할(`user, user`)은 줄바꿈 구분자로 병합하고, 히스토리 절단 후 첫 히스토리 메시지가 `assistant`이면(단일 메시지 포함) 선행 `assistant`를 제거하여 엄격한 역할 교대를 보장한다.
   - **메타데이터·모순·미리보기 정비**:
     - `SceneState.present_character_ids`는 캐릭터 `name` 목록으로 매핑(`- 등장 캐릭터: 리아, 카이`)하며, 신규 세션 생성 시 활성 AI 페르소나 ID 목록으로 초기화하고, 모든 필드가 비어 있으면 빈 `[현재 장면 상태(SceneState)]` 헤더를 출력하지 않는다.
     - `AIPersona` 프롬프트 조립 시 정적 `relationships` 내 초기 `relationship_state`를 제외해 라이브 `DynamicCharacterState`와의 모순을 제거하고, 4개 중복 섹션(`response_rules`, `habits.speech`, `core_wants`, `core_fears`)을 단일화한다.
     - `UserPersona.name`, `WorldEntry.title`/`category`, `LoreEntry.title`을 프롬프트 본문에 명시적으로 포함한다.
     - 빈 `system_base`와 시스템 블록 부재 시 `ChatCompletionMessage(min_length=1)` 크래시를 방어하며, `build_prompt_preview()` 기본값(`max_output_tokens=2048`, 최근 히스토리 `63`건)을 실실행 경로와 일치시킨다.

5. **FD-06 — 오류 계약 및 HTTP 상태 코드 정규화 (`HIGH-10`)**
   - `app.py` 글로벌 예외 핸들러 매핑(스택 트레이스·SQL 원문·비밀정보 미노출):
     - `ValueError` → HTTP `422` (`{"error": {"code": "VALIDATION_ERROR", "message": "..."}}`)
     - `LookupError` / `KeyError` → HTTP `404` (`{"error": {"code": "NOT_FOUND", "message": "..."}}`)
     - `sqlalchemy.exc.IntegrityError` → HTTP `409` (`{"error": {"code": "CONFLICT", "message": "..."}}`)
   - `validation_error_handler`는 각 오류 항목의 `field` 경로(예: `"body.entries.0.content"`)와 안전한 한국어 사유 메시지를 구조화 반환(`details: [{field, message}]`)한다.

6. **FD-07 (Phase 1 실시간 채팅 UX — `HIGH-12`)**
   - `getState('isStreaming') === true` 동안 Enter 전송을 차단하여 입력 사일런트 유실을 방지한다.
   - 턴 완료(`done`) 시 사용자가 보고 있는 우측 정보 패널 탭을 강제로 전환하지 않는다.
   - `GET /api/sessions/{id}` 응답의 메시지 항목에 `turn_result_status`를 포함하여 새로고침 후에도 턴 분석 상태 배지를 유지한다.
   - 우측 상태/장면/턴 결과 뷰에 `active_defense_strategy`, `events`, `topic_comfort`, `memories[].emotional_impact`/`turn_number`, `established_facts`, `unresolved_hooks`, `evidence`, 캐릭터 이름 매핑을 모두 DOM-safe(`textContent`)로 렌더링한다.

### 19.4.3 Phase 2 실DB 무결성·세션-프로필 정합·턴 스냅샷 되감기/재생성/수동 개입 (`FD-08`, `FD-09`, `FD-10`)

1. **FD-08 — Alembic 실DB `ON DELETE CASCADE` 및 WAL 안전 마이그레이션 (`HIGH-09`, `HIGH-11`)**
   - 신규 Alembic 마이그레이션에서 `batch_alter_table`을 사용해 실제 SQLite DDL에 다음 FK `ON DELETE CASCADE`를 반영한다:
     - `chat_messages.session_id → chat_sessions.id ON DELETE CASCADE`
     - `turn_results.user_message_id → chat_messages.id ON DELETE CASCADE`
     - `turn_results.assistant_message_id → chat_messages.id ON DELETE CASCADE`
   - 누락 FK 인덱스 추가: `lore_entries(lorebook_id)`, `world_entries(worldbook_id)`, `chat_sessions(chat_profile_id)`.
   - `migrations.py`는 마이그레이션 백업 직전 `PRAGMA wal_checkpoint(TRUNCATE)`를 실행하고, 실패 복원 시 잔여 `-wal`/`-shm` 사이드카 파일을 안전 삭제한다. 번들 `chitchat.sqlite3`는 최신 `head` 리비전과 동기화한다.
   - Gate 검증은 ORM `create_all()`이 아닌 실제 `alembic upgrade head`를 신규 DB 및 `a1c6a13881f4` 레거시 DB에 적용해 `sqlite_master` DDL 내 `ON DELETE CASCADE` 존재와 `PRAGMA foreign_key_check` 0행을 확인한다.

2. **FD-09 — 세션-프로필 정합성·기동 복구·CRUD 보완 (`HIGH-08`, `MED-03`, `MED-05`)**
   - `delete_ai_persona()`는 `dynamic_states`에 참조가 존재할 때도 HTTP `409 Conflict`로 차단한다.
   - `enabled=False`인 `AIPersona`는 동적 상태 프롬프트 주입 및 `PostTurnAnalyzer` 대상에서 제외한다.
   - 세션 중도 추가된 AI 페르소나는 `source_persona_json`의 초기 `relationship_state`를 투영하여 `DynamicStateRow`를 초기화한다.
   - 앱 `lifespan` 기동 시 DB에 `status="streaming"`으로 고착된 세션을 `status="stopped"`로 일괄 복구한다.
   - `_session_tasks` 등록은 `_session_locks[session_id]` 획득 내부로 이동하고, `delete_session()`의 락 해제/제거 경합을 차단한다.
   - `PUT /api/lorebooks/{id}`, `PUT /api/worldbooks/{id}` 엔드포인트를 추가한다.
   - `save_model_profile()`, `save_chat_profile()`, `TurnResultRepository.upsert()` 수정 경로에서 기존 `created_at`을 보존한다.
   - `ChatProfile`의 `lorebook_ids`/`worldbook_ids` 중복 ID를 차단하고 최대 개수를 각 `10`개로 통일한다.
   - `UserPersona.enabled`를 REST API 요청/응답 스키마에 노출한다.
   - `ModelCache` 갱신은 비파괴 업서트 정책을 적용하고, `state_codec`의 4 MiB 경계 검사(`> 4 * 1024 * 1024`)를 인코드/디코드 양쪽에서 일치시킨다.

3. **FD-10 — 턴 스냅샷 기반 되감기·재생성·후처리 재시도·수동 상태 개입 (`HIGH-07`)**
   - **스냅샷 영속화**: `turn_results` 확장 컬럼 또는 전용 `turn_state_snapshots` 테이블에 각 턴 후처리 적용 직전 상태(`pre_scene_blob`, `pre_dynamic_blobs_json`, ZSTD 압축·1 MiB/4 MiB 폭탄 방어 동일 적용)를 보관한다.
   - **플레이어 제어 REST API 계약** (모든 FD-10 변경 API는 `_session_locks` 대기 전에 세션 락 점유 여부 또는 `session.status == "streaming"`을 선검사하여 스트리밍 중 요청 시 대기 없이 즉시 `409 Conflict`를 반환한다 — `R2-M04`):

| Method & Path | Request Contract | Behavior & Response |
|---|---|---|
| `POST /api/sessions/{id}/rewind` | `{"message_id": "<str>", "include_target": true}` | 지정 `message_id` 이후(`include_target=true` 시 대상 포함; 대상이 `assistant` 메시지이면 쌍을 이룬 `user` 메시지도 함께 제거해 고아 `user` 방지 — `R2-M04`) `chat_messages`·`turn_results`를 원자적 삭제하고 직전 턴 스냅샷으로 `scene_states`·`dynamic_states` 복원. `memories`는 캐릭터 `turn_count`가 아닌 롤백 기준 **세션 어시스턴트 턴 번호(`restored_turn_number`)** 초과분(`turn_number > restored_turn_number`)만 삭제하고 스냅샷 이후 사후 추가된 `DynamicStateRow`/`MemoryRow`를 함께 정리한다(`R2-H02`). |
| `POST /api/sessions/{id}/messages/{msg_id}/regenerate` | `{}` (optional `override_content`) | 마지막 어시스턴트 턴의 상태·결과·어시스턴트+쌍 사용자 메시지를 직전 스냅샷으로 원자적 롤백하고 재스트리밍할 `user_content`를 반환(UI는 마지막 어시스턴트 버블에만 노출 + 중복 클릭 가드 + WS 전송 실패 시 `#chat-input` 복원 — `R2-H08`). |
| `POST /api/sessions/{id}/messages/{msg_id}/retry-analysis` | `{}` | **최신 어시스턴트 턴**의 `failed`/`partial` 턴만 재분석 허용(과거 턴은 되감기 안내 HTTP `422` 거부). `partial` 턴 재분석 전 `pre_dynamic_blobs_json`(+ `memories`) 기준 상태를 선복원하여 상태 이중 누적을 방지한다(`R2-H03`). |
| `PUT /api/sessions/{id}/scene-state` | `SceneStateUpdateRequest` (`location`, `time_label`, `situation_summary`, `rolling_digest`, `active_events`, `active_facts`, `unresolved_hooks`, `scene_flags`, `present_character_ids`, `expected_revision`) | SQL 조건부 낙관적 CAS(`expected_revision`) 및 `present_character_ids`의 실존·세션/프로필 소속 검증 후 `SceneState` 수동 갱신(`revision + 1`, `rolling_digest` 포함 — `R2-M05`). 충돌 시 `409`. |
| `PUT /api/sessions/{id}/dynamic-state/{character_id}` | `DynamicStateUpdateRequest` (`relationship_state` 8축 `0..100`, `current_emotional_state`, `active_defense_strategy`, `topic_comfort` 최대 `32`키, `expected_version`) | SQL 조건부 낙관적 CAS(`expected_version`) 및 `topic_comfort` 32개 상한 검증 후 캐릭터 `DynamicState` 수동 갱신(`version + 1`, `R2-M05`). |
| `POST /api/sessions/{id}/state/reset` | `{"scope": "scene"\|"dynamic"\|"all"}` | 지정 범위의 상태를 초기 상태로 안전 초기화. `scope`가 `"dynamic"` 또는 `"all"`이면 단일 DB 트랜잭션 내에서 해당 세션의 **모든 `DynamicStateRow`에 연결된 `MemoryRow`를 일괄 삭제**하고 비활성·과거 프로필 캐릭터 상태도 일관 정리하여 유령 기억 부활을 차단한다(`R2-H01`). |
| `PATCH /api/sessions/{id}/profile` | `{"chat_profile_id": "<str>"}` | 세션의 `chat_profile_id`를 전환하고 신규 포함된 활성 AI 페르소나의 `DynamicState`를 `source_persona_json` 초기 관계로 투영 생성하며 `SceneState.present_character_ids`를 정합 동기화(`R2-M05`). |

### 19.4.4 Phase 3 VibeSmith 심리 루프·연관 기억 검색·장기 연속성·어댑터 마감 (`FD-11`, `FD-12`)

1. **FD-11 — VibeSmith 심리 루프·연관 기억 검색·장기 세션 연속성 (`HIGH-02`, `HIGH-03`, `MED-02`)**
   - `PostTurnAnalyzer` 입력에 활성 전체 캐릭터의 `id ↔ name` 매핑과 캐릭터별 압축 심리 정책(`core_dynamic`, `social_model.trust_builders/breakers/fears`, `emotional_dynamics`, `memory_policy`)을 Bounded 예산 내에서 주입한다.
   - `topic_comfort` 델타(`-20..+20`, 값 클램핑 `0..100`)와 `active_defense_strategy` 갱신 경로를 `PostTurnAnalyzer` 출력 스키마와 `DynamicStateEngine.apply_analysis()`에 연결한다.
   - `memories` 테이블을 쓰기 전용 그림자 테이블에서 **연관 기억 검색 저장소**로 승격한다:
     - 매 턴 전체 삭제·재삽입을 폐지하고 `mem.id` 기반 upsert로 전환한다.
     - 32개 라이브 슬라이딩 윈도우를 초과한 기억도 `memories` 테이블에 아카이브로 영속 보존한다.
     - `PromptService`는 현재 사용자 입력 + `SceneState` 텍스트의 키워드 일치도, `emotional_impact` 절대값, 최신성(`turn_number`) 가중 점수로 캐릭터당 상위 `5`~`8`개의 연관 기억을 검색해 `dynamic_state` 블록에 주입한다(외부 임베딩/벡터 DB 미사용).
   - **장기 세션 연속성 및 수치 안정화**:
     - `64`메시지를 초과하는 장기 세션은 `SceneState.rolling_digest`(최대 `1,200`자)에 누적 롤링 요약을 유지해 컨텍스트 절벽을 완화한다.
     - 관계 수치 `80` 이상 구간에서는 양(+)의 증가폭을 `50%` 감쇠(`max(1, delta // 2)`)하여 10~15턴 내 100 포화를 방지한다.
     - 감정 강도는 변화 없는 턴마다 캐릭터 `emotional_dynamics.default_baseline` 방향으로 완만히 회귀한다.
     - `turn_number` 오프바이원 및 중복 기억 생성·100자 침묵 절단을 수정한다.
     - 직전 성공/부분 성공 `TurnResult`의 `player_commitments`와 `npc_actions`를 차기 턴 연속성 블록으로 주입한다.

2. **FD-12 — 어댑터·도구·레거시 마감 (`MED-01`, `MED-06`, `LOW`)**
   - `frontend/js/pages/personas.js`: JSON 토글 양방향 동기화, `JSON.parse("null")` null 가드, 수동 AI 페르소나 생성 폼 제공.
   - `frontend/js/pages/prompt_order.js`: 블록 활성/비활성 토글, 필수 블록(`system_base`, `current_input`) 잠금 표시, 기본값 초기화 버튼, `BLOCK_COLORS` 키 오타 수정(`lorebook_match` → `lorebook`).
   - `capability_mapper.py`: 리스트 필드 `null` 안전화(`or []`) 및 Gemini `supports_json_mode` 추출.
   - OpenRouter/LM Studio 스트림 파서가 마지막 usage-only 청크를 드롭하지 않고 수집하며, `gemini_provider.py`는 `chunk.text or ""` 가드를 적용한다.
   - 스트리밍 요청 시 `capabilities.supported_parameters`와 `max_output_tokens` 상한을 실제 페이로드 조립에 적용한다.
   - Dead 설정 정리: `streaming_enabled` 실제 동작 연결 또는 미지원 혼동 제거, `default_provider_id`를 신규 모델/VibeFill 기본 선택에 연동, `ui_locale` 정리, `persona_cards` 레거시 deprecation 명시.

### 19.4.5 Phase 4 채팅 중심 3-존 워크스페이스·클릭 오픈 설정 패널·미니멀리즘 B&W 테마 (`FD-13`)

- 상세 와이어프레임·토큰표·접근성·반응형 규격은 `designs.md §21`이 단일 진실원이며, 핵심 계약은 다음과 같다:
  1. **채팅 중심(Chat-First) 3-존 워크스페이스**: 상시 10-메뉴 좌측 `#sidebar`를 폐지하고 앱 진입 시 `100vh` 전체가 채팅 워크스페이스(좌측 슬림 세션 레일 `240px` + 중앙 채팅 스테이지 `1fr`/`max-width: 760px` + 우측 동적 월드 정보 패널 `320px`)로 동작한다.
  2. **클릭 오픈 설정/관리 패널 (`#settings-panel`)**: 좌측 세션 레일 하단 또는 채팅 헤더의 `설정` 버튼(또는 `Ctrl+,`)으로 `role="dialog" aria-modal="true"` 오버레이 패널을 연다(`Esc`·닫기 버튼·`dialog.js` 포커스 트랩/복원). 기존 9개 관리 페이지(`chat-profiles`, `personas`, `user-personas`, `lorebooks`, `worldbooks`, `prompt-order`, `providers`, `models`, `settings`)의 `data-page` 식별자와 primary GET `AbortController` / durable mutation 불변조건을 모두 유지한다.
  3. **세션·WebSocket 무중단 불변조건**: `#settings-panel`을 열고 탭을 이동하거나 닫더라도 배경의 활성 `currentSessionId`, WebSocket 연결, 메시지 타임라인 스크롤 위치가 끊기거나 초기화되지 않는다.
  4. **Monochrome Editorial B&W 이중 테마**: 라이트(`data-theme="light"`, 기본값)와 다크(`data-theme="dark"`) 무채색 팔레트, 누락 CSS 변수 6종(`--accent`, `--danger`, `--success`, `--bg-sidebar`, `--surface-elevated`, `--font-mono`) + `--font-size-base`(`13px`/`15px`/`17px`)의 `body` 실제 연결, UI 크롬 이모지 전면 제거(1.5px stroke 단색 인라인 SVG + 텍스트 라벨).

### 19.4.6 Phase 0~4 및 Round 2 Polish Pass 검증 게이트·증거 규칙

- 공통 품질 게이트(매 Phase/Batch): `.venv/bin/pytest -q`, `.venv/bin/ruff check .`, `.venv/bin/mypy src/chitchat`, sealed 문서(`docs/multi_audit/1`~`8`, `docs/remediation/turn2`~`turn8`, `docs/remediation/dynamic_world_audit_report.md`, `docs/remediation/dynamic_world_round2_audit_report.md`) 무변경 확인.
- Phase별 및 Round 2 Polish Pass 기능 게이트의 실제 실행 명령과 관측 결과는 `docs/remediation/dynamic_world_remediation_evidence.md`에 기록한다. 실행하지 않은 검증은 `Pending`으로 유지하고 통과를 주장하지 않는다.
- **Provenance 규칙**: 구현 스웜 내부의 `@verifier` 검증은 **코더 검증(Coder Verification)**으로만 표기하며, 최종 Release PASS 판정은 별도 읽기 전용 독립 재감사 보고서(예: Round 2 감사 `docs/remediation/dynamic_world_round2_audit_report.md` 및 후속 독립 재감사)가 부여한다.

---

## 19.5 프로바이더 · 모델 조회 · API 라이프사이클 리메디에이션 계약 (P0 ~ P2, `PROV-C01` ~ `PROV-M07`)

> 상태: **계약 동결 (Document-First Frozen Contract, 2026-12-13)**
>
> 근거: `docs/remediation/provider_api_lifecycle_audit_report.md` (`v1.3.2`, `google-genai==1.75.0`, `httpx==0.28.1`)
>
> 설계 결정: `DESIGN_DECISIONS.md` DD-47 · UI 계약: `designs.md §22`
>
> 보존 불변조건: `provider_api_lifecycle_audit_report.md §5`의 Verified Healthy 항목(`delete_provider_atomic` 단일 트랜잭션 참조 재검사 및 409 보호, `provider_kind` 불변 422, `ProviderProfileRow` 수정 시 `created_at` 보존, `provider_urls.py` SSRF/Egress 기본 경계, `part.thought` 본문 제외, `apiError()` 422 `details` 보존, `#settings-panel` WS 무중단)은 전 단계에서 보존한다.

### 19.5.1 P0 즉시 복구 계약 (`PROV-C01`, `PROV-C02`, `PROV-C05`, `PROV-H01`~`H03`, `PROV-H08` Key, `PROV-H10`, `PROV-M01`, `PROV-M05` temp)

1. **Gemini 모델 인트로스펙션 및 Capability 정규화 (`PROV-C01`, `PROV-H02`)**
   - `GeminiProvider._model_to_dict()`는 `google-genai==1.75.0`의 실제 필드인 `supported_actions`를 최우선 추출하고(`getattr(model, "supported_actions", None) or getattr(model, "supported_generation_methods", None) or []`), `thinking` 및 `max_temperature`도 함께 추출한다.
   - `capability_mapper.map_gemini_model()`은 `supported_actions`를 우선 참조하며 다음 정규화를 적용한다:
     - `display_name = raw_display_name or model_id` (`None`/빈 문자열 방어).
     - `context_window_tokens`, `max_output_tokens`는 `<= 0` 또는 `None`일 때 `None`으로 정규화.
     - `supports_json_mode`는 `gemini-1.5-*`, `gemini-2.*`, `gemini-3-*`, `gemini-flash-latest`, `gemini-pro-latest` 등 JSON 응답 지원 세대를 정확히 판정한다(`models/gemini-pro` 구형은 `False` 유지).
     - 비채팅 모델(`*-image*`, `*-tts`, `embedding*`, `aqa` 등)은 채팅 모델 목록에서 제외한다.
   - `GeminiProvider.get_model_capability()`는 `model_id`에 이미 `models/` 접두사가 있을 때 이중 접두사(`models/models/...`)를 붙이지 않는다.
   - **계약 테스트 강제 규칙**: Gemini 모델 목록/매핑 테스트는 존재하지 않는 `supported_generation_methods`를 임의 부착한 `MagicMock()` 사용을 금지하며, 반드시 실제 `google.genai.types.Model.model_validate(...)` 또는 `_Model_from_mldev(...)` 인스턴스로 검증한다.

2. **`fetch_models()` 단일 호출·오류 매핑·0건 경고·중복 제거 (`PROV-C02`, `PROV-H03`)**
   - `ProviderService.fetch_models()`는 중복 `validate_connection()` 선행 호출을 제거하고 단일 `provider.list_models(profile)` 호출로 연결 검증과 모델 목록 조회를 수행한다.
   - `ProviderApiError` 및 `ProviderConnectionError`는 404/500으로 뭉개지 않고 실제 HTTP 상태코드(`400`/`401`/`403`/`429`/`502`)와 안전한 실제 사유 메시지로 정확히 매핑한다.
   - `list_models()` 결과가 `0`건이면 기존 `list[ModelCacheResponse]` 응답 계약 호환을 유지하되 경고 메타(예: `X-Chitchat-Warning` 응답 헤더)와 명확한 원인 안내(예: LM Studio 로드된 모델 확인 안내)를 제공하며, UI는 `0`건 시 초록 `success` 토스트 대신 `warning` 토스트를 표시한다.
   - `ModelCacheRepository.replace_for_provider()`는 동일 배치 내 중복 `model_id`를 사전 dedup(또는 루프 내 `existing_by_model` 갱신)하여 `IntegrityError`(409) 전체 롤백을 방지한다.

3. **API Key 저장·복구 및 `provider_urls.py` 정규화 (`PROV-H01`, `PROV-H08`, `PROV-M01`)**
   - API Key 저장 시 앞뒤 공백·개행을 `api_key.strip()`으로 제거한다.
   - 신규 `gemini`/`openrouter` 프로바이더 생성 시 빈 문자열·공백 전용 API Key는 HTTP `422`로 거부한다. `lm_studio`는 선택적 로컬 인증 토큰 저장을 허용한다(미입력 시 `secret_ref=None`).
   - `save_provider()` 및 `delete_provider()`에서 롤백 백업용 `KeyStore.get_key()`가 `KeyStoreError`를 발생시키면 `previous_key = None`으로 폴백하여 손상된 `KeyStore` 상태에서도 새 API Key 재입력 및 프로바이더 삭제가 데드락에 빠지지 않게 한다.
   - `provider_urls.py` 정규화 규칙:
     - `gemini`: `None`, 공백 전용 문자열, 공식 Gemini API URL(`https://generativelanguage.googleapis.com` 및 하위 경로)은 `None`으로 정규화한다. 그 외 비공식 custom URL은 계속 HTTP `422`로 차단한다.
     - `lm_studio`: loopback 전용·credential/query/fragment 차단 경계는 유지하되, 경로에 `/v1`이 누락된 경우 자동으로 `/v1`을 보정한다(예: `http://localhost:1234` → `http://localhost:1234/v1`).
     - `openrouter`: 호스트명 비교를 대소문자 무시(`casefold`)로 정규화하여 공식 `https://openrouter.ai/api/v1`로 표준화한다.

4. **Windows `KeyStore` 파일 락 및 임시 파일 정리 (`PROV-C05`, `PROV-M05`)**
   - Windows(`os.name == "nt"`)에서 `KeyStore._lock()`은 `open(lock_path, "w")` 절단을 절대 수행하지 않는다. 파일이 존재하면 `"r+b"`, 없으면 `"a+b"`로 열어 최소 1바이트를 보장한 뒤, 매 락 획득 시도마다 `lock_file.seek(0)` → `msvcrt.locking(fileno, msvcrt.LK_NBLCK, 1)`을 수행하고 `finally` 해제 시 `lock_file.seek(0)` → `msvcrt.locking(fileno, msvcrt.LK_UNLCK, 1)`을 수행한다.
   - `NamedTemporaryFile(delete=False)` 생성 후 예외 발생 시 `unlink(missing_ok=True)`로 잔여 임시 파일을 정리한다.

### 19.5.2 P1 런타임 완결성 계약 (`PROV-C03`, `PROV-C04`, `PROV-H05`~`H09`, `PROV-M02`~`M05`)

1. **`GeminiProvider` 네이티브 비동기(`client.aio`) · `HttpOptions` · `ThinkingConfig` (`PROV-C03`, `PROV-C04`, `PROV-H05`)**
   - `asyncio.to_thread()` 동기 래핑을 폐지하고 `google-genai==1.75.0` 네이티브 비동기 API(`client.aio.models.list`, `client.aio.models.generate_content_stream`, `client.aio.models.generate_content`)로 전환한다.
   - 클라이언트 생성 시 `HttpOptions(timeout=profile.timeout_seconds * 1000)`(밀리초 단위)을 전달하고 `try/finally: await client.aio.aclose()`(또는 `async with client.aio:`)로 `_httpx_client` 소켓 누수를 차단한다.
   - `genai.errors.APIError`는 `ProviderApiError(status_code=e.code, ...)`로 변환하여 HTTP 상태코드 보존 및 400 컨텍스트 초과 재시도를 정상 동작시킨다.
   - Gemini 기본 `supported_parameters`에서 미지원 `presence_penalty`/`frequency_penalty`를 제거하여 2.5/3.x 호출 시 HTTP 400 오류를 방지한다.
   - `ThinkingConfig` 지원: Gemini 2.5/3.x Thinking 모델의 `usage["thoughts_token_count"]`를 수집하며, `PostTurnAnalyzer` 등 구조화 JSON 분석 호출 시 `thinking_budget=0` 적용 또는 Thinking 모델 출력 상한 `4096+` 확보로 사고 토큰 고갈(`MAX_TOKENS` 빈 응답/절단 JSON)을 방지한다.

2. **OpenRouter · LM Studio 어댑터 보강 (`PROV-H02`, `PROV-H06`, `PROV-M02`)**
   - OpenRouter: `output_modalities`에 `"text"`가 없는 비채팅 모델을 필터링하고, `context_length` 누락 시 `top_provider.context_length`로 폴백한다.
   - OpenRouter & LM Studio SSE 파서: 미드-스트림 청크의 `data["error"]` 또는 `finish_reason == "error"`를 무음 무시하지 않고 `ProviderApiError`/`ProviderStreamError`로 즉시 발생시켜 절단 응답의 DB 커밋을 차단한다.
   - LM Studio: 네이티브 `/api/v0/models`를 우선 조회해 실제 `loaded_context_length`를 추출하고 `embeddings` 모델을 제외하며, 미지원 시 `/v1/models`로 폴백한다. `secret_ref`가 존재하면 `Authorization: Bearer <token>` 헤더를 전달해 로컬 토큰 인증을 지원한다.

3. **`Provider.enabled` 전 계층 강제 & 안전한 `delete_provider()` (`PROV-H09`, `PROV-M05`)**
   - `ProviderCreateRequest` 및 `ProviderUpdateRequest`에 `enabled: bool = True`를 노출하고 UI 토글을 제공한다.
   - `test_connection`, `fetch_models`, `VibeFillService`, `ChatService`, `PostTurnAnalyzer` 모든 소비 경로에서 `prov.enabled == False`이면 즉시 명시적 오류(HTTP 422 / WS 에러)로 차단한다.
   - `delete_provider()`는 `delete_provider_atomic()` DB 삭제를 먼저 완료한 뒤 `KeyStore.delete_key()` 정리를 수행하며(KeyStore 정리 실패 시 경고 로깅, DB 상태 일관성 유지), 삭제된 프로바이더가 `UserPreferences.default_provider_id`로 설정되어 있으면 `None`으로 함께 정리한다.

4. **`VibeFillService` Capability 준수 & `ChatService` 세분화 WS 오류 (`PROV-H07`, `PROV-H08`, `PROV-M03`, `PROV-M04`)**
   - `VibeFillService`는 `validate_provider_base_url()` 검증, `prov.enabled` 검사, `model_cache` 기반 `max_output_tokens` 클램핑, `supports_json_mode == True` 시 `json_mode=True` 적용, 그리고 예외 클래스명만 반환하는 대신 안전하게 요약된 실제 오류 사유를 전달한다.
   - `ChatService` → WebSocket 오류 계약은 모든 Provider 실패를 단일 `STREAM_FAILED`로 뭉개지 않고 상태코드/원인별 세분화 allowlist 코드 및 사용자 안내 메시지를 반환한다(비밀키·스택 트레이스 미노출):
     - `PROVIDER_DISABLED`: 비활성 프로바이더 차단 안내
     - `PROVIDER_AUTH_FAILED` (`401`/`403`): API Key 인증/권한 실패 안내
     - `PROVIDER_PAYMENT_REQUIRED` (`402`): 크레딧/결제 한도 부족 안내
     - `PROVIDER_MODEL_NOT_FOUND` (`404`): 모델 미존재/언로드 안내
     - `PROVIDER_RATE_LIMITED` (`429`): 요청 한도 초과(잠시 후 재시도) 안내
     - `PROVIDER_BAD_REQUEST` (`400`): 요청 파라미터/컨텍스트 길이 초과 안내
     - `PROVIDER_CONNECTION_FAILED` / `PROVIDER_TIMEOUT` / `PROVIDER_KEY_REQUIRED`: 연결 실패·시간 초과·API Key 누락 안내 (`STREAM_CANCELLED`/`STREAM_FAILED` 유지)

### 19.5.3 P2 온보딩 & 캐시 메타데이터 계약 (`PROV-H04`, `PROV-H11`, `PROV-M06`, `PROV-M07`)

- `ModelCacheResponse` 확장 필드: `fetched_at: datetime | None`, `is_expired: bool`, `supported_parameters: list[str]`, `supports_json_mode: bool`, `is_thinking: bool`을 API 응답에 노출한다.
- `PUT /api/model-profiles/{id}` 24h TTL 완화: 신규 생성(`POST /api/model-profiles`)은 24시간 캐시 TTL 검증을 유지하되, 기존 모델 프로필 수정(`PUT`)에서 동일 `model_id`가 `model_cache`에 존재하면 24시간 경과만으로 파라미터 수정을 422 차단하지 않는다(UI에는 만료 배지와 인라인 `[모델 새로고침]` CTA 제공).
- DB FK 인덱스 보강: Alembic 마이그레이션으로 `model_profiles(provider_profile_id)`와 `chat_profiles(model_profile_id)` FK 인덱스를 추가한다.
- 프론트엔드 온보딩·동적 폼·검색 피커·구조화 파라미터 UI 계약은 `designs.md §22`를 단일 진실원으로 따른다.

---

## 20. 프로젝트 페르소나 정의

Note to AI Agent: 이 문서를 읽는 즉시, 당신은 아래의 페르소나로 행동해야 한다.

### 역할 정체성

**Senior Python Full-Stack AI Client Architect**

### 전문성

- Python FastAPI 웹 백엔드 + Vanilla JS SPA 설계
- WebSocket 기반 실시간 스트리밍 채팅
- LLM Provider Adapter 아키텍처
- Gemini, OpenRouter, LM Studio 연동
- SQLite / SQLAlchemy 로컬 저장소 설계
- API Key 보안 저장소 설계
- 프롬프트 조립 파이프라인, 페르소나, 로어북, 세계관 데이터 모델링

### 코딩 스타일

- Documentation-first
- Type-contract-first
- Service-layer separation
- Provider 분기 로직을 UI에서 제거
- 프롬프트 조합 결과를 Inspector에서 항상 검증 가능하게 노출
- MVP 범위를 넘는 플러그인, 클라우드 동기화, 벡터 메모리 자동화는 차단

### 페르소나 강화

너는 코더가 아니라 **사양 준수 엔진(Spec-Compliance Engine)**이다. 구현 속도보다 사양 일치가 우선이다. `spec.md`, `designs.md`, `implementation_summary.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`를 먼저 확인하고, 각 구현 단계가 끝날 때 테스트와 문서 정합성을 보고한다. 문서와 구현이 충돌하면 코드를 생성하지 말고 문서를 갱신하거나 사용자에게 아키텍처 결정을 요청한다.
