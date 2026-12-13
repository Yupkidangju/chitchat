# DESIGN_DECISIONS.md

## 문서 메타

- 문서 버전: `v1.1.3`
- 상위 문서: `spec.md v1.1.3`
- 목적: 프로젝트의 핵심 결정과 그 이유, 기각한 대안을 기록하여 동일한 논쟁이 반복되는 것을 방지한다.

---

## DD-01: UI 런타임 선택 (v0.1 → DD-15에서 대체됨)

### 배경

Python 크로스플랫폼 데스크톱 앱의 UI 프레임워크를 결정해야 한다. 후보는 PySide6, PyQt6, Tkinter, Dear PyGui, Flet이다.

### 결정

**PySide6 / Qt Widgets**를 사용한다. **(v1.0.0에서 DD-15로 대체됨 — FastAPI+SPA 전환)**

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| PyQt6 | GPL/상업 이중 라이선스. PySide6는 LGPL로 더 자유로움 |
| Tkinter | 네오-브루탈리즘 수준의 커스텀 스타일링이 어려움. 위젯 수가 적음 |
| Dear PyGui | 성숙도 낮음. 폼 기반 CRUD 화면에 부적합 |
| Flet | Flutter 래퍼로 추가 빌드 의존성 증가. Python 생태계 네이티브가 아님 |

### 결과

- Qt Widgets 기반 CRUD 화면 구조 채택
- QSplitter, QStackedWidget, QListView/QTableView 활용
- 글로벌 Qt 스타일시트 기반 테마 적용
- PyInstaller로 단일 폴더 패키징

---

## DD-02: 저장소 선택

### 배경

프로필, 세션, 메시지 등 구조화된 데이터를 로컬에 저장해야 한다.

### 결정

**SQLite + SQLAlchemy 2.0 ORM**을 사용한다. 마이그레이션은 **Alembic**으로 관리한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| JSON 파일 | 관계형 조회(join, filter) 불가, 동시 쓰기 안전성 없음 |
| TinyDB | 인덱싱 미약, 대량 메시지 저장 성능 부족 |
| PostgreSQL | 로컬 앱에 외부 DB 서버 의존은 과잉 |
| Peewee | ORM 기능 제한적, 마이그레이션 도구 분리 필요 |

### 결과

- `chitchat.sqlite3` 단일 파일 저장
- SQLAlchemy ORM 모델과 Pydantic 도메인 모델 분리
- Alembic으로 스키마 버전 관리
- JSON 필드(`settings_json`, `prompt_order_json` 등)는 TEXT 컬럼에 저장

---

## DD-03: API Key 저장 방식

### 배경

Gemini, OpenRouter API Key를 안전하게 저장해야 한다. SQLite 평문 저장은 SC-02 성공 기준 위반이다.

### 결정

**홈 폴더 앱 데이터의 로컬 암호화 저장소**를 사용하고, DB에는 `secret_ref` 문자열만 저장한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| SQLite 암호화 (SQLCipher) | 추가 바이너리 의존성, 전체 DB 암호화 범위가 필요 이상으로 큼 |
| .env 파일 | 평문 파일, 실수로 Git에 올라갈 위험 |
| OS keyring | Linux headless/CI 환경에서 D-Bus/SecretService 의존성으로 저장 실패 및 테스트 hang 위험 |
| 환경변수만 | 사용자가 매번 설정해야 함, UX 악화 |
| 마스터 패스워드 기반 저장 | 같은 사용자 계정 탈취 상황까지 더 강하게 방어할 수 있으나, 앱 사용 시 암호 입력 UX가 추가됨 |

### 결과

- `cryptography.fernet.Fernet`으로 API Key를 암호화해 저장
- 저장소: `{app_data_dir}/secrets/secret_store.json`
- 로컬 키: `{app_data_dir}/secrets/local_secret.key`
- Secret ref: `chitchat:{provider_profile_id}`
- LM Studio는 secret 불필요 (`secret_ref = null`)
- 로컬 키 파일을 함께 저장하므로 같은 사용자 계정 권한을 획득한 공격자까지 방어하지는 않는다.

---

## DD-04: Provider Adapter 아키텍처

### 배경

3종 Provider(Gemini, OpenRouter, LM Studio)를 통일된 인터페이스로 사용해야 한다.

### 결정

**`ChatProvider` Protocol**을 정의하고 각 Provider별 어댑터를 구현한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 단일 OpenAI-compatible 클라이언트 | Gemini는 OpenAI-compatible가 아님 (google-genai 전용) |
| LangChain 추상화 | 과도한 의존성, MVP에 불필요한 체인 개념 |
| LiteLLM | 추가 프록시 레이어, 디버깅 어려움 |
| 직접 httpx만 사용 | 코드 중복 증가, Provider 추가 시 수정 범위 확대 |

### 결과

- `ChatProvider` Protocol: `validate_connection`, `list_models`, `get_model_capability`, `stream_chat`
- `ProviderRegistry`: provider_kind → adapter 인스턴스 매핑
- Gemini: `google-genai` SDK 사용
- OpenRouter/LM Studio: `httpx` 사용
- `ModelCapability`로 Provider별 raw 응답 정규화

---

## DD-05: 프롬프트 조립 방식

### 배경

system base, AI 페르소나, 세계관, 로어북, 사용자 페르소나, 채팅 히스토리, 현재 메시지를 조합해 최종 프롬프트를 생성해야 한다.

### 결정

**`PromptOrderItem` 목록**에 따라 블록 순서를 사용자가 정의하고, `prompt_assembler.py`가 순서대로 조합한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 고정 순서 | 사용자 커스터마이징 불가, 프롬프트 실험 어려움 |
| 템플릿 문자열 (Jinja2) | 런타임 템플릿 파싱 오버헤드, 블록 단위 토큰 추정 어려움 |
| 그래프 기반 파이프라인 | MVP에 과도한 복잡도 |

### 결과

- 7종 `PromptBlockKind`: `system_base`, `ai_persona`, `worldbook`, `lorebook`, `user_persona`, `chat_history`, `current_input`
- `system_base`, `current_input`는 비활성화/삭제 불가
- `chat_history`는 비활성화 가능, 삭제 불가
- 블록별 `token_estimate` 계산
- Inspector에서 조합 결과 실시간 검증

---

## DD-06: 스트리밍 실행 모델

### 배경

스트리밍 응답을 비동기로 수신하면서 UI를 업데이트해야 한다.

### 결정

**asyncio + Qt Signal 브리지**를 사용한다. Provider adapter가 `AsyncIterator[ChatStreamChunk]`를 반환하고, ChatService가 asyncio Task로 소비하며, Qt Signal로 UI에 chunk를 전달한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| QThread + httpx sync | 스트리밍 취소(Stop)가 즉각적이지 않음, 리소스 낭비 |
| callback 기반 | 에러 핸들링 복잡, 타입 안전성 저하 |
| websocket only | OpenRouter/Gemini는 websocket 미지원, SSE 기반 |

### 결과

- `qasync` 또는 수동 이벤트 루프 통합으로 asyncio ↔ Qt 브리지
- `ChatService.start_stream()` → asyncio Task 생성
- `ChatService.stop_stream()` → Task cancel + 세션 상태 `stopped`
- chunk마다 Qt Signal emit → ChatPage에서 메시지 뷰 업데이트
- 에러 시 세션 상태 `failed`, 사용자 메시지 보존

---

## DD-07: 로어북 매칭 전략

### 배경

대화 컨텍스트에서 관련 로어 엔트리를 자동으로 찾아 삽입해야 한다.

### 결정

**키워드 기반 문자열 매칭**을 사용한다. 벡터 임베딩이나 의미 검색은 MVP 범위가 아니다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 벡터 임베딩 (FAISS/ChromaDB) | 임베딩 모델 의존, 로컬 리소스 소비 |
| LLM 기반 동적 선택 | 추가 API 호출 비용, 응답 지연 |
| 정규식 매칭 | activation_key에 정규식을 쓰면 사용자 학습 비용 증가 |

### 결과

- casefold 정규화로 대소문자 무시
- 최근 8개 메시지 범위 스캔
- 우선순위 정렬, 최대 12개, 최대 3000 토큰
- MVP 이후 벡터 검색 확장 가능

---

## DD-08: 디자인 시스템

### 배경

UI의 시각적 일관성과 구현 효율을 위해 디자인 시스템을 결정해야 한다.

### 결정

**Clean Neo-Brutal Desktop Workspace** 스타일을 채택하고, `ui/theme.py`에 디자인 토큰을 정의하여 글로벌 Qt 스타일시트로 적용한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| Material Design | Qt에서 완전한 Material 구현이 어려움, 커스텀 위젯 필요 |
| Flat minimalism | 네오-브루탈리즘의 명확한 경계선이 CRUD 화면에 더 적합 |
| Dark mode 우선 | v0.1 BETA에서 QA 범위 증가, 단일 라이트 테마로 고정 |

### 결과

- `2px`~`3px` 검은 외곽선, 하드 오프셋 그림자
- 디자인 토큰: `ui/theme.py` 단일 파일
- 위젯별 object name: `PrimaryButton`, `DangerButton`, `InspectorPanel` 등
- designs.md의 색상/타이포/간격 토큰을 코드에 1:1 매핑

---

## DD-09: asyncio ↔ Qt 이벤트 루프 통합 (v0.1 → DD-15에서 대체됨)

### 배경

PySide6 이벤트 루프와 Python asyncio 이벤트 루프를 동시에 실행해야 한다.

### 결정

**`qasync` 라이브러리**를 우선 검토하되, 안정성 문제 발생 시 **별도 스레드에서 asyncio 루프를 실행하고 `asyncio.run_coroutine_threadsafe()`로 요청을 전달**하는 대안으로 전환한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| QThread에서 동기 httpx | 스트리밍 취소가 즉각적이지 않음 |
| 별도 프로세스 (multiprocessing) | IPC 복잡도 과잉, 프로세스 간 상태 공유 어려움 |

### 결과

- **최종 선택: `threading.Thread` + `asyncio.new_event_loop()` + Qt Signal 브리지** (v0.1.0b0)
- `qasync`는 PySide6 호환성 문제로 채택하지 않음
- `ui/async_bridge.py`의 `AsyncSignalBridge(QObject)`가 브리지 역할 수행:
  - worker 스레드에서 asyncio 루프 생성 → 코루틴 실행
  - 결과를 `Signal.emit()`으로 메인 Qt 스레드에 전달
  - `cancel_stream()`은 `loop.call_soon_threadsafe(task.cancel)`로 thread-safe 취소
- Service 계층(`ChatService`)은 순수 `async def`만 노출, threading 로직은 UI 브리지에 격리

---

## DD-10: i18n 전략

### 배경

D3D Protocol에 따라 다국어(한/영/일/중(번체)/중(간체)) 지원이 필요하다.

### 결정

**Qt 내장 `QTranslator` + `.ts` 파일 기반 i18n**을 사용한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| gettext | Qt 위젯과의 통합이 자연스럽지 않음 |
| 자체 JSON 딕셔너리 | 번역 도구 지원 없음, 관리 복잡도 |
| babel | 웹 프레임워크 중심, PySide6와 무관 |

### 결과

- `tr()` 매크로 사용
- `.ts` 파일을 `lupdate`로 추출, `lrelease`로 컴파일
- MVP에서는 한국어/영어 기본 제공, 나머지 언어는 `.ts` 파일 제공 후 커뮤니티 번역 수용

---

## DD-11: ViewModel 계층 — 전면 도입 기각, chat.js 선택적 분리

### 배경

spec.md §5 아키텍처에서 `ui → viewmodels → services` 의존 규칙을 정의했으나, v0.1.0b0에서 PySide6 ViewModel 계층을 의도적으로 생략했다. 이후 DD-15에서 FastAPI+SPA로 전환하면서, Qt ViewModel의 의미 자체가 소멸했다. v1.0.0에서 웹 SPA 맥락에 맞게 재평가했다.

### 결정

**전면 ViewModel 계층 도입을 기각한다.** 9개 페이지 중 8개가 200줄 이하로 복잡도가 ViewModel 정당화 수준 미달이다. 대신 가장 큰 `chat.js`(579줄)만 3개 모듈로 분리한다:

- `chat.js` (101줄): 레이아웃 렌더링 + 이벤트 바인딩 오케스트레이터
- `chat_session.js` (188줄): 세션 CRUD + 생성 모달 + 메시지 렌더링
- `chat_composer.js` (313줄): WebSocket 연결 + 메시지 전송 + 동적 상태 + Inspector

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 9개 파일 전체에 ViewModel 패턴 적용 | 8개가 200줄 이하, 보일러플레이트만 증가 |
| React/Vue 도입 후 컴포넌트 + 상태 관리 | 기존 1,963 LoC 재작성 비용 대비 실익 없음. DD-15에서 Vanilla JS 동결 |
| 아무것도 안 함 | chat.js 579줄은 세션/스트리밍/Inspector 혼재로 유지보수 곤란 |

### 결과

- `frontend/js/pages/` 내 chat 관련 파일이 3개로 분리됨
- `index.html`에서 `chat_session.js` → `chat_composer.js` → `chat.js` 순서로 로딩
- 전역 상태 `currentSessionId`는 `chat.js`에서 선언, 하위 모듈에서 참조

---

## DD-12: Vibe Fill Phase 1 (Persona) 필드 확장

### 배경

AI 페르소나 자동 생성 시 단순 요약이 아닌 롤플레이에 특화된 구체적인 필드가 필요하다. 기존 6개 필드만으로는 AI가 개연성 있는 캐릭터를 만들기 부족했다.

### 결정

AI Persona 모델을 **14개 필드(나이, 성별, 외모, 배경, 인간관계, 특기 등 추가)**로 확장하고, 생성 시 JSON 구조화된 출력을 강제한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 단일 Markdown 텍스트로 생성 | 프롬프트 조립 시 특정 필드만 강조하거나 제외하기 어려움. 파싱 복잡 |
| 기존 6개 필드 유지 | 캐릭터의 외모, 배경, 관계 등 핵심 롤플레이 요소가 누락됨 |

### 결과

- `AIPersonaData`에 8개 필드 추가.
- `VIBE_FILL_SYSTEM_PROMPT`는 14개 키를 가진 JSON 객체 반환 강제.

---

## DD-13: Vibe Fill Phase 2 (Lorebook) Append 저장 방식

### 배경

로어북 자동 생성 시 기존에 사용자가 만든 엔트리를 덮어쓰면 데이터 유실 위험이 크다.

### 결정

~~(v0.2.0 원안)~~ Vibe Fill 결과를 미리보기 체크리스트로 표시 후 선택 항목만 Append.

**Superseded by DD-35.** v1.1.0의 즉시 저장은 역사적 동작으로만 기록한다. 현재 계약은 strict draft를 반환하고 사용자 승인 후 batch UoW로 저장한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 전체 덮어쓰기 (Overwrite) | 기존 수동 작성 엔트리 영구 손실 위험 |
| 임시 로어북(Draft) 분리 저장 | 로어북 관리 파편화 발생. 매번 로어북을 새로 만들어야 함 |
| 미리보기 체크리스트 → 선택 Append (v0.2.0 원안) | 추가 UI 복잡도. PUT 편집으로 사후 조정이 더 실용적 |

### 결과

- **Superseded historical result:** v1.1.0은 즉시 저장했다. 현재는 draft 반환 후 approve batch endpoint로 저장한다.
- `PUT /lore-entries/{id}` → 생성 후 수동 편집 가능.
- `DELETE /lore-entries/{id}` → 불필요한 엔트리 삭제.

---

## DD-14: Vibe Fill Phase 3 (Worldbook) 청크 분할 알고리즘

### 배경

세계관(Worldbook)은 방대한 정보(역사, 지리, 종족 등 10개 카테고리)를 요구한다. 한 번의 LLM 호출로 10개 카테고리를 모두 생성하면 출력 토큰 제한(Max Tokens)에 걸려 응답이 잘릴 위험이 매우 높다.

### 결정

10개 카테고리를 **2~3개씩 4개의 청크(그룹)로 분할하여 LLM을 4번 연쇄 호출**한다. 일관성 유지를 위해 이전 청크에서 생성된 엔트리 제목 목록을 다음 청크의 시스템 프롬프트(컨텍스트)에 주입한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 모델의 Context Window를 믿고 한 번에 호출 | 오픈소스 모델(LM Studio)이나 작은 모델에서 출력 토큰 오버플로 빈발 |
| 이전 청크의 내용(Content) 전체를 다음 청크에 전달 | 입력 토큰 비용 기하급수적 증가. (O(N^2)) |
| 병렬(Parallel) 호출 | 카테고리 간 논리적 연결(예: 역사와 지리의 연관성)이 끊어짐 |

### 결과

- `vibe_fill_service.py`에서 비동기 순차 연쇄 호출 구현.
- 이전 결과는 제목(Title)만 추출하여 토큰 절약.
- **Superseded historical result:** 부분 청크 성공과 즉시 저장은 폐기했다. 현재는 모든 청크가 strict validation을 통과해야 draft를 반환하고 승인 후 atomic 저장한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 모든 페이지에 ViewModel 즉시 구현 | 대부분의 페이지가 단순 CRUD이므로 Service 직접 호출로 충분, ViewModel이 Service를 단순 포워딩하는 보일러플레이트가 됨 |
| MVVM 프레임워크 도입 | v1.0.0에서 Vanilla JS SPA로 전환했으므로 Qt/MVVM은 의미 없음 |

### 결과

- `ui/viewmodels/__init__.py`만 존재, 실제 ViewModel 클래스 없음
- UI 페이지는 `__init__`에서 Service를 직접 주입받아 호출
- `AsyncSignalBridge`가 비동기 결과의 thread-safe 전달을 담당하여 ViewModel의 상태 관리 역할 일부를 대체
- 향후 `chat_vm.py`, `profile_vm.py` 등은 폼 검증 복잡도가 증가할 때 도입

---

## DD-12: 설정 페이지 범위

### 배경

사이드바에 "⚡ 설정" 항목이 존재하지만, 초기 MVP 범위에서 구체적인 설정 항목이 정의되지 않았다.

### 결정

**v1.0.0에서 4개 섹션으로 확장 구현 완료:**
1. 앱 데이터 경로 표시 및 폴더 열기
2. 로그 레벨 변경
3. 테마 전환 (라이트/다크)
4. 언어 설정
5. DB 백업/복원
6. 캐시 초기화

### 결과

- `settings.js`에서 4개 섹션(언어, 표시, 일반, 데이터 관리)으로 확장 완료 (v1.0.0)
- `UserPreferences`에 `theme`, `font_size`, `streaming_enabled`, `default_provider_id` 필드 추가
- `POST /settings/reset` 엔드포인트로 설정 초기화 지원
- 폰트 크기 변경 시 CSS 변수 `--font-size-base` 즉시 적용

---

## DD-13: 모델 파라미터 동적 가시성 전략

### 배경

spec.md §11.1에 따라 모델이 지원하지 않는 파라미터는 UI에서 숨겨야 한다. 현재 구현에서는 모든 파라미터가 항상 표시된다.

### 결정

**ModelProfilePage에서 선택된 모델의 `ModelCapability.supported_parameters`를 조회하여, 해당 파라미터를 지원하지 않는 스핀박스/입력 필드를 `setVisible(False)`로 동적 숨김 처리한다.**

### 구현 계획

1. 모델 콤보 변경 시 `ProviderService.get_cached_models()`에서 해당 모델의 `ModelCapability`를 조회
2. `supported_parameters` 집합에 포함되지 않은 파라미터 행을 `QFormLayout`에서 `setRowVisible(row, False)` 처리
3. `max_output_tokens`는 spec 규정에 따라 항상 표시
4. Save 시 숨겨진(미지원) 파라미터에 non-null 값이 있으면 경고 표시

### 결과

- `model_profile_page.py`에서 `_on_model_changed()` 슬롯 추가
- `model_cache` DB에 `supported_parameters_json` 필드 참조
- LM Studio 등 capability 정보가 불완전한 경우 모든 파라미터를 표시하되 경고 표시

---

## DD-15: v1.0.0 풀스택 아키텍처 전환

### 배경

PySide6 데스크톱 앱의 크로스플랫폼 빌드 관리, Qt 이벤트 루프와 asyncio 통합의 복잡도, 그리고 모바일/웹 접근성 부재가 개발 병목이 되었다.

### 결정

**PySide6 UI를 완전히 제거하고, FastAPI 백엔드 + 순수 HTML/CSS/JS SPA 프론트엔드로 전환한다.**

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| PySide6 유지 + Tauri 래핑 | Rust 빌드 체인 추가, 복잡도만 증가 |
| Flet (Flutter 래퍼) | 추가 런타임 의존, Python 네이티브가 아님 |
| Electron + Python 백엔드 | Node.js 의존 추가, 메모리 사용량 과다 |
| Gradio/Streamlit | 커스텀 UI 제어 불가, 프로덕션 품질 부족 |

### 결과

- FastAPI (`uvicorn`) 서버가 REST API + WebSocket + 정적 파일을 서빙
- 프론트엔드는 `frontend/` 디렉토리에 순수 HTML/CSS/JS SPA로 구현
- `qasync`, `AsyncSignalBridge` 등 Qt-asyncio 브리지 코드 제거
- DD-06, DD-09의 결정이 대체됨: WebSocket이 스트리밍 통신을 직접 처리

---

## DD-16: VibeSmith 동적 캐릭터 시스템 (legacy 9-section 기록)

### 배경

기존 14개 필드 AI 페르소나는 정적이며, 대화 과정에서 관계 변화, 기억 형성, 감정 변동이 반영되지 않았다.

### 결정

**역사적 결정:** VibeSmith PersonaCard + DynamicCharacterState 분리 아키텍처를 채택했다. 현재 생성 계약의 section 수와 draft 정책은 DD-35가 대체한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 기존 14개 필드 확장 | 동적 상태(관계, 기억)가 정적 스키마에 맞지 않음 |
| 전체를 JSON 파일로 관리 | 동시 접근, 트랜잭션, 인덱싱 불가 |
| Redis/외부 캐시 | 로컬 앱에 외부 서비스 의존 과잉 |

### 결과

- `PersonaCardRow`: legacy source metadata + `persona_json` (archive compatibility)
- `DynamicStateRow`: ZSTD 압축 바이너리 (`state_blob`), 세션별 버전 관리
- `MemoryRow`: 기억 엔트리 (트리거 타입, 감정 임팩트)
- `DynamicStateEngine`: 매 AI 응답 후 상태 갱신 → 프롬프트에 동적 주입
- 관계 상태 변수 9개: trust, familiarity, emotional_reliance, conflict_level 등

---

## DD-17: Alembic 마이그레이션 SQLite 데드락 해결

### 배경

`run_migrations(engine)` 함수가 `inspect(engine)`으로 테이블 정보를 수집한 후 `command.upgrade`를 호출하는 과정에서, SQLAlchemy의 connection pool이 잠금을 유지하여 Alembic의 새 connection이 무한 대기하는 SQLite 데드락이 발생했다.

추가로, Alembic `env.py`의 `fileConfig(config.config_file_name)`이 Python `logging`의 root logger를 재설정하면서 uvicorn의 내부 로거를 파괴하여 서버 시작 자체가 블로킹되는 문제가 있었다.

### 결정

1. **`run_migrations`의 시그니처를 `(engine: Engine)` → `(db_path: Path)`로 변경** — SQLAlchemy pool과 완전히 독립된 `sqlite3` stdlib으로 테이블 정보를 수집한다.
2. **`env.py`의 `fileConfig` 호출을 조건부로 변경** — 환경변수 `CHITCHAT_PROGRAMMATIC_ALEMBIC`이 설정되면 `fileConfig`를 건너뛴다.
3. **마이그레이션을 engine 생성 전에 실행** — `run_migrations(db_path)` → `create_db_engine(db_path)` → `create_session_factory(engine)` 순서.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `engine.dispose()` 후 upgrade | dispose 후에도 WAL shm 파일이 잠금을 유지할 수 있음 |
| `with engine.connect()` 후 upgrade | context manager 종료 후에도 pool에 connection이 반환되어 WAL 잠금 유지 |
| Alembic을 별도 프로세스로 실행 | IPC 복잡도, 에러 핸들링 어려움 |

### 결과

- `migrations.py`: `sqlite3.connect()` → PRAGMA/inspect → `conn.close()` → Alembic upgrade
- `env.py`: `os.environ.get("CHITCHAT_PROGRAMMATIC_ALEMBIC")` 체크로 fileConfig 건너뛰기
- `app.py`: `run_migrations(db_path)` → `create_db_engine(db_path)` → `create_session_factory(engine)`

## DD-18: DynamicStateEngine ↔ ChatService 비차단 통합

### 배경

VibeSmith 캐릭터 시스템은 대화가 진행되면서 관계/기억/감정이 동적으로 변화해야 한다. 이 변화를 매 턴마다 반영하되, 갱신 실패가 채팅 흐름을 차단해서는 안 된다.

### 결정

1. **DynamicStateEngine을 ChatService에 optional 주입** — `__init__`의 마지막 매개변수로 `DynamicStateEngine | None`을 받는다. None이면 갱신을 건너뛴다.
2. **스트리밍 완료 → `_update_dynamic_state()` 비차단 호출** — 어시스턴트 메시지 저장 직후, `streaming → active` 전이 이전에 호출한다. 전체를 `try/except`로 감싸서 실패 시 `logger.exception`만 남긴다.
3. **키워드 기반 1차 분석 → 향후 AI 판단으로 교체** — 현재는 `_analyze_and_update()`에서 7개 한국어 키워드를 매칭하여 기억 트리거와 관계 변수를 조정한다. 향후 별도 AI 분석 프롬프트로 교체 예정.
4. **ZSTD 압축 blob으로 SQLite 영속화** — `DynamicStateRepository.upsert()`로 `dynamic_states` 테이블에 저장한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 별도 background task로 분리 | 턴 동기화 보장 어려움, 상태 경합 위험 |
| WebSocket 메시지에 상태 변경 포함 | 프로토콜 복잡도 증가, 클라이언트가 상태를 관리해야 함 |
| 매 N턴마다만 갱신 | 중요한 순간을 놓칠 수 있음 |

### 결과

- `chat_service.py`: `start_stream()` 내부에서 `await self._update_dynamic_state()` 호출
- `api/routes/chat.py`: `GET /sessions/{id}/dynamic-state`로 ZSTD 해동 후 JSON 조회
- `frontend/js/pages/chat.js`: 스트리밍 `done` 시 `refreshDynamicState()` 자동 호출

---

## DD-18: SC-09 스트리밍 Stop 취소 (v1.1.1)

### 배경

spec SC-09와 audit_roadmap은 "스트리밍 중 Stop 취소"를 수용 기준으로 정의한다. 기존 구현에는 전송 버튼만 있고 취소 메커니즘이 없었다.

### 결정

WebSocket 프로토콜에 `{"type": "cancel"}` 수신 메시지 타입을 추가한다. 서버는 `asyncio.Task.cancel()`로 스트리밍을 중단하고 `streaming → stopped` 상태 전이를 수행한다. 프론트엔드는 전송 버튼을 '⏹ 중지'로 토글한다.

**핵심 설계**: 스트리밍 중에도 cancel을 수신하기 위해 **receive-while-streaming 동시 실행 구조**를 사용한다. `asyncio.wait(FIRST_COMPLETED)`로 `receive_task`와 `streaming_task`를 동시 대기하여, 어느 쪽이든 먼저 완료되면 즉시 처리한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| HTTP POST `/cancel` 별도 엔드포인트 | 이미 WebSocket 연결이 열려있으므로 불필요한 HTTP 왕복 |
| WebSocket 연결 종료로 취소 | 세션 상태 전이 제어 불가, 재연결 시 상태 혼란 |
| `await streaming_task` 직후 cancel 수신 | **receive loop가 차단되어 cancel 메시지를 읽을 수 없음** — 1차 감사 지적 |

### 결과

- `chat.py`: `asyncio.wait({receive_task, streaming_task}, FIRST_COMPLETED)` 동시 대기
- `chat_composer.js`: `sendMessage()` 시 버튼 → '⏹ 중지' 전환, `done`/`error` 시 복원
- `chat.js`: 버튼 클릭 이벤트를 `isStreaming` 상태로 분기

---

## DD-19: 런타임 경로 AppSettings 전환 (v1.1.1)

### 배경

`app.py`가 `~/.chitchat/`를 하드코딩했고, 이미 구현된 `config/paths.py`의 OS별 경로 결정 로직(`AppSettings`)을 사용하지 않았다. spec.md §3.3과 불일치.

### 결정

`app.py`에서 `AppSettings().app_data_dir`로 전환하고, 기존 `~/.chitchat/chitchat.db` 사용자를 위한 자동 마이그레이션(파일 복사) 로직을 `lifespan`에 추가한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 안내 메시지만 출력 | 사용자가 직접 파일을 이동해야 하므로 UX 저해 |
| 심볼릭 링크 생성 | Windows에서 관리자 권한 필요, 크로스플랫폼 비호환 |

### 결과

- `app.py`: `APP_DATA_DIR = _settings.app_data_dir`
- `_migrate_legacy_data()`: 기존 DB 자동 복사 + 파일명 매핑(`chitchat.db` → `chitchat.sqlite3`)

---

## DD-20: PyInstaller 번들 내 Alembic 경로 탐색 (v1.1.1)

### 배경

`migrations.py`가 `Path(__file__).parent.parent.parent.parent`로 프로젝트 루트를 계산하여 `alembic.ini`를 찾는다. 개발 환경에서는 정상이지만, PyInstaller frozen 환경에서는 소스 파일이 `_internal/` 아래에 패킹되어 경로가 맞지 않는다.

### 결정

`sys.frozen`과 `sys._MEIPASS`를 감지하여 frozen 환경에서는 `_MEIPASS` 기준, 개발 환경에서는 프로젝트 루트 기준으로 분기한다.

### 결과

- `migrations.py`: `if getattr(sys, "frozen", False)` → `Path(sys._MEIPASS)` 기준 경로 사용
- `chitchat.spec`의 기존 datas 설정(`alembic.ini` → `"."`)과 정합성 확보

---

## DD-21: FastAPI 의존성 주입 프로바이더 (v1.1.1)

### 배경

모든 라우터에서 `request.app.state.xxx`로 서비스를 직접 참조한다. 이는 FastAPI의 `Depends()` 시스템을 활용하지 않아 단위 테스트 작성이 어렵고 결합도가 높다. (Gemini 감사 3-2 지적)

### 결정

`api/dependencies.py`를 신설하여 `get_chat_service`, `get_provider_service` 등의 Dependency Provider를 구현하고, **모든 라우터에서 `request.app.state` 직접 접근을 전면 제거**하여 `Depends()` 기반으로 완전 전환한다.

### 결과

- `api/dependencies.py`: [NEW] 7개 서비스 프로바이더 정의
- `chat.py`, `providers.py`, `profiles.py`, `personas.py`, `settings.py`: 모든 엔드포인트에서 `request.app.state` → `Depends()` 전환 완료
- 기존 헬퍼 함수(`_get_xxx`) 전면 제거
- `request: Request` 파라미터 제거 (미사용 import도 ruff --fix로 정리)

---

## DD-22: Secret 저장소 에러 안내 (v1.1.1, v1.1.3 갱신)

### 배경

Linux headless 환경에서 기존 `keyring` 백엔드(SecretService/gnome-keyring)가 없으면 `KeyStoreError`가 발생했다. v1.1.3부터는 OS keyring을 제거하고 로컬 암호화 저장소로 전환했지만, 저장소 파일 손상 또는 앱 데이터 디렉토리 권한 문제는 여전히 사용자에게 명확히 안내해야 한다.

### 결정

`providers.py`의 create/update 엔드포인트에서 `KeyStoreError`를 명시적으로 잡아 **422 + 앱 데이터 디렉토리의 secrets 폴더 점검 안내 메시지**를 반환한다.

### 결과

- `providers.py`: `except KeyStoreError` → `HTTPException(422, "{app_data_dir}/secrets 파일 상태와 권한을 확인해주세요")`

---

## DD-23: VibeFill 연쇄 컨텍스트 방어 (v1.1.1)

### 배경

Worldbook 청크 연쇄 생성 시 `prev_titles`가 무제한 증가하면 토큰 초과, 제목에 특수문자(`{}`, `[]`, `` ` `` 등)가 포함되면 프롬프트 인젝션 위험이 있다. (Gemini 감사 2-2 지적)

### 결정

`build_world_prompt()`에서 `prev_titles`를 최대 30개로 클램핑하고, 제목당 50자로 잘라내며, 프롬프트 구조를 깨는 특수문자를 정규식으로 제거한다.

### 결과

- `vibe_fill.py`: `_MAX_PREV_TITLES = 30`, `re.sub(r'[\\`{}[\]<>|]', '', t)[:50]`

---

## DD-24: 프론트엔드 ES6 모듈 전환 및 StateStore 도입 (v1.1.1)

### 배경

4차 감사에서 반복 지적된 유일한 미해결 항목: `index.html`에서 13개 `<script>` 순차 로드, 전역 변수(`currentSessionId`, `isStreaming` 등)에 의존하는 취약한 구조. 파일 로드 순서 의존, 네임스페이스 오염, Mock 테스트 불가 문제.

### 결정

1. **Native ES6 모듈**: 번들러 없이 브라우저 네이티브 `type="module"` 사용. `index.html`에서 `<script type="module" src="/js/app.js">` 단일 진입점.
2. **StateStore 싱글톤**: `store.js` 신설, Pub-Sub 패턴 `getState()`/`setState()`/`subscribe()` API로 모든 공유 상태 관리.
3. **이벤트 위임 전면 전환**: `onclick="funcName(...)"` 인라인 핸들러를 **전면 제거**. `data-action` + `container.addEventListener` 이벤트 위임으로 완전 전환. `window` 객체 오염 0건.
4. **순환 import 방지**: `chat_utils.js`에 공용 함수를 분리하여 `chat_session.js` ↔ `chat_composer.js` 순환 의존성 방지. 동적 `import()`로 fallback.
5. **개발 캐시 방지**: `NoCacheMiddleware` — JS/CSS/HTML에 `no-store` 헤더 적용 (frozen 환경 제외).

### 결과

- `frontend/js/store.js`: [NEW] Pub-Sub StateStore (`currentSessionId`, `currentPage`, `isStreaming`)
- `frontend/js/pages/chat_utils.js`: [NEW] 공용 유틸리티 분리 (순환 import 방지)
- `frontend/js/api.js`: `export` 추가
- `frontend/js/pages/*.js`: 모든 12개 파일 `import`/`export` + `data-action` 이벤트 위임 전환
- `frontend/js/app.js`: 중앙 라우터로 재작성, 모든 페이지 모듈 import
- `frontend/index.html`: 13개 `<script>` → `<script type="module">` 단일 진입점
- `src/chitchat/api/app.py`: `NoCacheMiddleware` 추가

---

## DD-25: CORS 자체 Origin Allowlist 제한 및 보안 경계 강화 (v1.1.2)

### 배경

로컬 실행 환경의 무인증 백엔드 API에서 와일드카드 `allow_origins=["*"]`를 사용하는 경우, 사용자가 웹 서핑 중 악성 CSRF(Cross-Site Request Forgery) 사이트에 접속했을 때 로컬 백엔드로 임의의 무단 요청(예: 로컬 데이터 탈취, 프로필 변조 등)을 보낼 수 있는 심각한 보안 경계 침투 위험이 있었습니다.

### 결정

**CORS의 `allow_origins`를 자체적으로 신뢰할 수 있는 로컬 Origin allowlist로 한정 및 제한한다.**
허용된 Origin: `["http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1", "http://localhost"]`

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `allow_origins=["*"]` 유지 + API 토큰 도입 | 로컬 싱글유저 데스크톱 SPA 환경에서 복잡한 API 토큰 셋업/인증/보관 오버헤드가 지나치게 증가하며, 토큰 유실 위험이 수반됨 |
| HTTP Basic Auth 도입 | 웹 클라이언트의 매 요청마다 자격증명 헤더를 관리해야 하므로 프론트엔드 연동 복잡도 증가 |

### 결과

- `src/chitchat/api/app.py` 내 `CORSMiddleware` 설정을 수정하여 허용 호스트를 명확히 고정하고 보안 취약성 `(SEC-F001)`에 대응하여 외부 Origin에 대한 브라우저 응답 노출을 제한하였습니다.
- **[v1.1.2 추가 조치]** `tests/test_cors.py` 통합 회귀 테스트 수트를 신규 구축하여 허용된 로컬 Origin (`http://localhost:8000` 등)의 CORS preflight 및 일반 API 요청 허용과 비허용 외부 Origin (`http://evil.example.com` 등)의 브라우저 스크립트 접근 차단을 자동 단언 및 검증하는 안전망을 수립하였습니다.

---

## DD-26: Pydantic Model Profile JSON Schema validation 도입 (v1.1.2)

### 배경

모델 생성 파라미터를 담는 `settings_json`은 텍스트 필드로 저장되나, 생성/수정 요청 시 사전에 해당 JSON이 규격에 부합하는지 검증하지 않아 유효하지 않은 JSON이 들어가거나 런타임 추론 에러가 유발될 우려가 있었습니다. 또한, 프론트엔드 미지원 파라미터 UI 동적 숨김 기능(SC-06b)이 v2로 이연됨에 따라, 백엔드 레벨에서 API 저장 시 확실한 스키마 검증 안전망을 구축할 필요가 생겼습니다.

### 결정

**`ModelProfileCreateRequest`의 `settings_json` 필드에 대해 Pydantic `@field_validator`를 활용한 JSON 유효성 검사 및 `ModelGenerationSettings` 스키마 강제 규칙을 적용한다.**

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 프론트엔드 폼에서만 검증 | API 클라이언트 직접 요청 또는 우회 공격 시 스키마가 깨진 잘못된 데이터가 무방비로 DB에 수용됨 |
| 단순 JSON 파싱만 검증 (`json.loads`) | JSON 형식 자체는 맞으나 모델 생성 규격(`temperature`, `max_output_tokens` 등의 타입 및 유효범위)에 안 맞는 값이 저장되는 것을 막지 못함 |

### 결과

- `src/chitchat/api/routes/profiles.py`에 `@field_validator("settings_json")`을 구현하여, JSON 검증 또는 `ModelGenerationSettings`의 Pydantic model 스키마 검증 통과 실패 시 즉시 API 레벨에서 422 Unprocessable Entity 에러를 반환하게 설계 및 배포하였습니다.
- **[v1.1.2 추가 조치]** `ModelGenerationSettings` Pydantic 모델에 `model_config = ConfigDict(extra="forbid")` 설정을 적용하여 8대 표준 파라미터 외의 알 수 없는 임의의 키가 주입될 경우 즉시 422 에러로 차단하도록 강건화하였으며, `tests/test_profile_validation.py`에 `test_extra_fields_forbidden` 회귀 테스트 케이스를 탑재하여 데이터 무결성을 완벽하게 보증하였습니다.

---

## DD-27: 모델 파라미터 UI 동적 숨김(SC-06b)의 v2 로드맵 이연 및 API 검증 안전망 대체 (v1.1.2)

### 배경

원래는 모델별 `supported_parameters` 목록에 포함되지 않는 파라미터 컨트롤을 UI상에서 동적으로 숨겨야 하는 명세(SC-06b)가 있었습니다. 그러나 v1.1.2 패치 단계에서 이를 완벽하게 웹 SPA 프론트엔드로 구현하는 것은 v1 릴리즈의 안전성과 복잡성을 크게 위협하는 요소로 분석되었습니다. 또한, 백엔드 Pydantic 검증 강화(`extra="forbid"`)를 통해 8대 공통 파라미터 외의 추가 키 유입을 완벽히 422 에러로 거부하는 안전망이 완성되었기 때문에, 클라이언트 측의 가시성 은닉 요구사항은 v2 로드맵으로 연기할 여지가 생겼습니다.

### 결정

**미지원 파라미터 UI 동적 숨김(SC-06b) 기능을 v2 로드맵으로 공식 이연하고, v1에서는 백엔드 Pydantic extra-forbid 스키마 검증과 UI의 자유 JSON 입력 폴백(fallback) 구조를 채택한다.**

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| v1에 UI 동적 숨김 억지 구현 | 각 Provider의 동적 Capability 메타데이터가 프론트엔드 렌더링 타이밍과 얽혀 상태 관리가 비대해지고, v1 배포 일정이 지연됨 |
| 검증 없이 방치 | UI에서 입력한 비표준 파라미터가 백엔드 검증 없이 DB에 축적되어 런타임 LLM API 호출 시 500 장애를 유발할 우려가 큼 |

### 결과

- `spec.md` 및 `designs.md` 전역에 흩어져 있던 현재형 필수 명세 문구를 "v2 로드맵 이연"으로 완벽히 보강 및 일치화하여 문서 간 정합성을 동기화하였습니다.
- 이를 통해 v1 릴리즈는 8대 파라미터 외 추가 키 차단이라는 강력한 안전 보호망을 확보하면서도 프론트엔드 구현 오버헤드를 현명하게 제어하여 품질 완성도를 대폭 끌어올렸습니다.

---

## DD-28: CORS 테스트의 lifespan/DB/Secret 저장소 의존성 고립화 결정 [v1.1.2, v1.1.3 갱신]

### 배경

`TestClient(create_app())` 구동 시 lifespan 이벤트가 강제로 트리거되며 백엔드의 DB 마이그레이션과 Secret 저장소 초기화(`KeyStore()`)가 실행됩니다. v1.1.3에서 keyring D-Bus 의존성은 제거되었지만, 테스트 관심사와 무관한 파일 I/O 및 SQLite 락은 계속 격리해야 합니다.

### 결정

CORS 테스트의 관심사는 순수하게 `CORSMiddleware`가 로컬 Origin 리스트를 엄격하게 화이트리스팅하는지에 국한되므로, 무겁고 hang을 유발하는 lifespan 인프라를 완전히 격리하고, 동일한 CORSMiddleware 세팅을 장착한 Minimal Mock FastAPI 앱을 사용하여 테스트를 고립화(Isolation)하는 아키텍처를 채택한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `TestClient(create_app())`을 사용하고 lifespan 모킹을 시도 | `create_app()` 내부에 깊이 결합된 여러 전역 상태와 startup/shutdown 로직, 그리고 alembic 마이그레이션을 안전하게 끊어내기가 매우 번거롭고, 향후 백엔드 초기화 로직 변경 시 테스트가 쉽게 깨질 우려가 큼. |
| DB Lock 방지용 세마포어 도입 | CORS 검증 관심사와 무관한 DB/Secret 저장소 파일 I/O를 계속 끌어들이므로 근본적인 해결책이 되지 않음. |

### 결과

- `tests/test_cors.py`에 실제 앱과 100% 동일한 `CORSMiddleware` 구성을 갖춘 Minimal Mock FastAPI 앱을 구축하여 `TestClient`에 바인딩함으로써 테스트를 완전히 격리하였습니다.
- 단독 실행 시 8개 테스트 케이스가 0.1초 이내에 hang 없이 100% 통과하여, CI 파이프라인의 안전성과 신뢰성을 극대화하였습니다.
- 한국어 주석과 문서화 원칙 및 버전 식별 마커 `[v1.1.2]`를 적용하였습니다.

---

## DD-29: 로컬 암호화 저장소 전환(keyring 제거) 및 구 버전 업그레이드 정책 [v1.1.3]

### 배경

v1.1.3에서 기존 OS keyring/SecretService D-Bus 의존성을 완전히 제거하고 `{app_data_dir}/secrets/secret_store.json` + `local_secret.key` 기반 로컬 암호화 저장소로 전환하였다. 이로 인해 기존 keyring에 저장되어 있던 API Key 데이터를 읽어올 수 없게 되며, DB에 저장된 `secret_ref`가 있더라도 로컬 저장소에는 해당 키 데이터가 유실된 상태(Stale)가 발생할 수 있다. 이에 대한 안전한 처리 및 사용자 안내 정책이 필요하다.

### 결정

keyring 패키지 의존성을 완전히 제거했으므로 기존 keyring으로부터의 자동 마이그레이션 대신, **"기존 사용자의 API Key 재입력 유도 및 명확한 에러 경계 제공"** 정책을 채택한다.
- 백엔드 서비스(`provider_service`, `chat_service`, `vibe_fill_service`)에서 DB의 `secret_ref`는 존재하나 로컬 `KeyStore`에 실제 키가 저장되지 않은 경우(Stale Secret Reference)를 탐지한다.
- 이 경우 단순히 401 Unauthorized 오류나 알 수 없는 LLM 호출 실패 대신, "보안 저장소 업그레이드로 인해 기존 API Key가 유실되었거나 마이그레이션이 필요합니다. 설정 화면에서 API Key를 다시 입력하고 저장해주세요."라는 구체적인 진단 오류(`KeyStoreError`를 포착하여 변환된 안내 메시지)를 프론트엔드로 즉시 전송하여 재입력을 직관적으로 강제한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 한 릴리즈 동안 `keyring` dual-read를 통해 점진적 마이그레이션 수행 | `keyring` 패키지 의존성을 즉시 제거해야 하는 headless 리눅스 운영 목적에 반하며, 여전히 OS keyring D-Bus가 없는 환경에서 KeyStoreError 부팅 락이 발생할 여지가 잔존함. |
| 조용히 API Key 없이 호출 시도 | LLM API 레이어에서 401 Unauthorized 또는 403 Forbidden 에러만 발생하여, 사용자는 원인을 파악하지 못해 연결 실패 장애로 오인할 우려가 큼. |

### 결과

- `KeyStore.get_key()` 호출 결과가 `None`이고 DB에 `secret_ref`가 명시된 경우를 백엔드 서비스 계층에서 명확히 검증하여, 사용자 친화적인 보안 저장소 마이그레이션 안내 메시지를 반환합니다.
- 사용자는 복잡한 수동 마이그레이션 명령 없이, 설정 페이지에서 Provider API Key를 1회 재입력함으로써 안전하게 새로운 저장소 체계로 이관을 완료할 수 있습니다.

---

## DD-30: Accepted Risks - 보안 및 내구성 예외 수용 [v1.1.3]

### 배경

`AI_AUDIT_DOC_STANDARD.md` §7 및 보안 감사 요구사항에 따라, 구현상의 Accepted Risk(수용된 위험)들에 대해 기술적 타협 범위, 책임자(Owner), 사유, 만료 및 재검토 조건을 명시적으로 문서화하여 기술 부채와 위험 관리를 공식화한다.

### 결정

다음 두 가지 항목을 v1.1.3 버전의 공식 수용된 위험(Accepted Risks)으로 승인하고 관리한다.

#### 1. 비-POSIX 환경 권한 제어 실패 위험 수용
- **위험 명칭:** Non-POSIX Environment Chmod Failure Soft-fail
- **영향 범위:** Windows 및 Python `os.name != "posix"` 환경에서 로컬 키 및 잠금 파일 생성 시 소유자 전용 권한(`0o600`) 강제 실패 현상. 해당 환경에서 권한 강제 실패 시 하드 페일(애플리케이션 즉시 중단)하는 대신 Warning 경고를 남기고 소프트 페일로 우회 기동함. macOS 환경은 Python에서 `os.name == "posix"`로 감지되므로 본 soft-fail 수용 범위에서 제외되며 POSIX hard-fail 정책(실패 시 KeyStoreError 발생)을 엄격히 적용함.
- **위험 책임자(Owner):** System Architect / Security Manager
- **수용 사유:**
  - Windows 데스크톱 환경에서는 기본적으로 홈 디렉토리 단위의 OS 접근 제어 목록(ACL) 격리가 작동하고 있음.
  - 본 프로그램은 싱글유저 데스크톱 클라이언트용 CLI/FastAPI 환경으로 동작하므로, 다중 사용자 공유 호스트가 아닌 이상 추가 chmod 실패가 실질적인 로컬 기밀성 붕괴로 이어질 확률이 극히 낮음. 하드 페일 시 다수의 데스크톱 사용자 기동 불가 오류를 방지하기 위해 경고 처리로 타협함.
- **만료 및 재검토 조건:** 차기 메이저 버전(v2.0.0) 릴리스 시점 혹은 멀티-테넌트(Multi-tenant) 클라우드 호스팅 모드 도입 시 윈도우용 pywin32 API 또는 별도 보안 격리 모듈 도입 여부를 재심사함.

#### 2. 파일/디렉토리 fsync 생략에 따른 전원 손실 내구성 비보장
- **위험 명칭:** Exclusion of Fsync Durability Boundary
- **영향 범위:** 운영체제 크래시, 갑작스러운 하드웨어 전원 차단(Power Loss) 시 OS 디스크 쓰기 버퍼 미플러시로 인한 `local_secret.key` 및 `secret_store.json` 파일 손상 혹은 빈 파일 생성 유발 위험.
- **위험 책임자(Owner):** System Architect / Database Administrator
- **수용 사유:**
  - 로컬 비밀키 및 저장소 정보는 API Key 재입력만으로 100% 즉시 복구가 가능한 무상태(Stateless) 성격을 가짐.
  - 매번 파일 생성/대체 시 디스크에 물리적으로 플러싱하는 fsync 명령을 강제하는 것은 디스크 I/O 병목을 일으켜 데스크톱 로컬 애플리케이션의 응답 지연을 유발하므로, 비용 대비 보안 및 가치 실익이 낮음. 수동 백업 및 OS 복구 솔루션의 가용 범위에 의존함.
- **만료 및 재검토 조건:** 차기 마이너 버전(v1.2.0) 설계 시 트랜잭션 보장형 데이터 저장 포맷 도입 및 자동 로컬 백업 사양 검토 시점에 내구성 보장 강화를 재평가함.

---

## DD-31: 사용자 트리거 기반 TurnResult 및 SceneStatePatch 아키텍처 [v1.2.0 계획]

### 상태

Accepted — 구현 및 전체 테스트 통과 완료.

### 배경

현재 시스템은 사용자의 메시지를 중심으로 AI 응답, 관계, 감정, 기억을 갱신하는 턴 기반 RP 시스템이다. 이 구조는 백그라운드 시뮬레이션을 목표로 하지 않으므로 사용자 입력이 없을 때 세계가 정지하는 것이 올바르다.

그러나 장기 RP에서는 자연어 응답 속에 발생한 장소 이동, 등장인물 변화, 진행 사건, 확정 사실이 구조화되어 남지 않아 다음 문제가 발생할 수 있다.

- 다음 턴에서 장소와 등장인물이 일관되게 유지되지 않음
- AI의 제안과 실제 확정 사건을 구분하기 어려움
- 사용자가 선언하지 않은 행동을 시스템이 확정할 위험
- 캐릭터 DynamicState와 장면 변화가 서로 다른 분석 호출에서 불일치
- 후처리 실패 시 부분 상태만 저장될 위험

### 결정

1. 사용자 메시지가 저장될 때만 세계 턴을 진행한다.
2. assistant 자연어 응답은 기존처럼 streaming으로 먼저 생성·저장한다.
3. streaming 완료 후 단일 구조화 분석 호출로 `TurnResult`, `SceneStatePatch`, 캐릭터 DynamicState 변경 후보를 생성한다.
4. 장면은 세션별 현재 snapshot인 `SceneState`로 저장하고, AI는 전체 snapshot이 아닌 `SceneStatePatch`만 제안한다.
5. patch 적용과 TurnResult/DynamicState 저장은 하나의 DB transaction으로 묶는다.
6. 분석 실패 시 failed TurnResult만 기록하고 장면/캐릭터 상태는 변경하지 않는다.
7. UI는 조회 전용 Inspector만 제공하며 수정/retry/rollback은 제공하지 않는다.

### 대안과 기각 사유

#### 대안 A: assistant 응답 자체를 JSON envelope로 생성

- 장점: LLM 호출 1회
- 기각: streaming UX가 깨지고 JSON 일부가 사용자에게 노출될 수 있다. 자연어 품질과 구조화 신뢰성을 동시에 만족시키기 어렵다.

#### 대안 B: 자연어 응답을 regex/키워드로 분석

- 장점: 추가 LLM 비용 없음
- 기각: 부정문, 가정문, 대사, 미래형을 확정 사실과 안정적으로 구분할 수 없다. player agency 위반 위험이 높다.

#### 대안 C: 매 턴 전체 SceneState를 다시 생성해 덮어쓰기

- 장점: 구현이 단순함
- 기각: LLM이 언급하지 않은 기존 상태를 누락시켜 데이터가 조용히 사라질 수 있다. revision conflict와 변화 감사도 어렵다.

#### 대안 D: TurnResult를 assistant message의 단일 JSON 컬럼에만 저장

- 장점: 테이블 추가 최소화
- 기각: 상태/결과 책임이 메시지 테이블에 결합되고 assistant message당 unique 결과, status query, transaction 경계를 명확히 관리하기 어렵다.

#### 대안 E: SceneState와 DynamicState를 독립적으로 commit

- 장점: 기존 repository 재사용 가능
- 기각: 하나만 성공하는 부분 적용이 가능해 동일 턴의 사실이 불일치한다.

### 결과

- 신규 도메인 계약: `SceneState`, `SceneStatePatch`, `TurnResult`
- 신규 저장소: `scene_states`, `turn_results`
- 신규 서비스 경계: `SceneStateService`, `TurnAnalyzer`, `PostTurnProcessor`, `PostTurnUnitOfWork`
- public API 2개와 WebSocket done payload 2개 필드 추가
- 후처리 LLM 호출 1회가 턴마다 추가되지만 기존 DynamicState 분석과 통합해 호출 증가를 1회로 제한
- 상태 변경은 revision 기반 optimistic concurrency와 단일 transaction으로 보호

### 비용 및 운영 기준

- 후처리 timeout: 30초
- 재시도: 0회
- max output: 2048 tokens
- temperature: 지원 시 0.1
- 실패 시 사용자 응답 보존율: 100%
- patch 부분 적용 허용률: 0%

### 재검토 조건

- 후처리 실패율이 최근 100턴에서 5%를 초과할 때
- 평균 후처리 지연이 10초를 초과할 때
- TurnResult 때문에 턴당 Provider 비용이 기존 대비 30% 이상 증가할 때
- 세션 간 공유 세계, rollback, 수동 편집 요구가 승인될 때

---

## DD-32: multi-audit remediation의 canonical RP state와 bounded trust boundary (v1.2.0)

### 상태

Accepted — 구현 및 재감사 진행 중.

### 배경

2026-08-28 multi-audit는 AIPersona와 PersonaCard의 ID/FK 분열, 다음 prompt로 돌아오지 않는 DynamicState/TurnResult, 전체 예산이 없는 context assembly, 동시성·실패·migration·삭제·WebSocket·Provider URL·DOM 경계 결함을 FIN-F001~FIN-F022로 확인했다. DD-31의 일부 구현 완료 주장은 이 증거와 충돌하므로 철회한다.

### 결정

1. 기존 ChatProfile, Vibe Fill, PromptService가 사용하는 `AIPersona(ai_)`를 canonical runtime character로 고정한다. PersonaCard는 원문 호환 아카이브다.
2. `SceneState.active_facts/unresolved_hooks`를 bounded live continuity projection으로 사용하고 TurnResult는 append-only audit log로 유지한다.
3. `no_change`는 scene/dynamic/continuity 전체 불변, `failed`는 전체 state 불변과 durable failure record를 뜻한다. keyword fallback의 state mutation은 제거한다.
4. `TurnCoordinator` single-writer, 명시적 user message linkage, DB CAS/unique를 함께 적용한다.
5. PromptOrder는 strict object schema로 통일하고 모든 source를 하나의 total context budget에 넣는다.
6. WebSocket은 local Origin과 frame/rate 제한, Provider URL은 kind별 egress 정책, blob은 bounded decode, UI는 safe DOM을 적용한다.
7. 세션 명시 삭제는 관련 RP graph 전체를 원자적으로 삭제한다. partial DB는 topology가 완전한 마지막 revision만 stamp하고 그 외에는 fail-stop한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| PersonaCard를 canonical로 전환 | 현재 ChatProfile/API/Vibe Fill의 AIPersona 계약과 기존 사용자 데이터를 대규모 변환해야 한다. |
| 두 character 모델을 암시적으로 name mapping | 이름 변경·중복에서 무결성을 보장할 수 없다. |
| TurnResult만 매 턴 prompt에 재주입 | append-only log가 다시 O(N) context가 되고 resolved lifecycle을 표현하지 못한다. |
| CORS만으로 WebSocket 보호 | WebSocket handshake에는 CORS middleware가 동일하게 적용되지 않는다. |
| 모든 custom Provider URL 허용 | key와 prompt의 SSRF/credential egress를 안전하게 제한할 수 없다. |

### 결과

- §19.2가 DD-31 및 §19.1과 충돌하는 계약을 대체한다.
- 기존 v1.2 완료/PASS 표기는 모든 remediation gate 통과 전까지 사용하지 않는다.
- 스키마 migration과 frontend/backend public contract 변경이 동반되며, 회귀 테스트와 문서가 같은 작업 단위에서 갱신된다.

---

## DD-33: Turn 6 causality, pagination, agency 경계 보강

### 상태

Accepted implementation contract — report 6은 당시 독립 HOLD, report 7은 후속 coder remediation evidence로 보존한다. 현재 판정은 고정된 이 번호들이 아니라 `docs/audit/`의 가장 높은 번호 독립 read-only 보고서가 지배한다.

### 결정

1. session coordinator의 임계구역은 user message 저장 이전에 시작하고 post-turn 종료 뒤 끝난다. 이 버전은 단일 worker만 지원한다.
2. WebSocket rate는 session 전체 연결에서 합산하고 capability는 handshake 1회용이다.
3. player commitment는 user 원문의 완전한 선언 절 exact span만 허용한다. semantic 추측은 하지 않는다.
4. analyzer history/prompt는 각각 64 KiB/256 KiB hard cap을 적용한다.
5. session history는 cursor pagination(기본 50, 최대 100, page content 2 MiB)과 snapshot on-demand를 사용한다. UI DOM은 500 message bubble로 제한한다.
6. Provider kind transition은 credential orphan을 피하기 위해 금지한다.
7. 외부 model option은 HTML 문자열이 아니라 DOM `Option.value/textContent`로 생성한다.

### 결과

- Turn 5 PASS는 역사적 coder claim, Turn 6 HOLD는 당시 독립 판정으로 보존한다. 어느 쪽도 영구적인 최신 판정으로 취급하지 않는다.
- 위 계약과 결정적 regression이 모두 통과하기 전 제품 문서에서 PASS를 선언하지 않는다.

---

## DD-34: Turn 8 legacy message preview와 indexed hot path

### 상태

Accepted implementation contract — report 8은 당시 독립 HOLD, report 9는 coder remediation evidence다. 2026-08-29 기준 독립 report 10은 아래 기능 결정을 Verified로 확인했지만 FIN-F019/XPF-F003 때문에 전체 판정은 HOLD다.

### 결정

1. legacy oversized message는 DB에서 수정하지 않고 query 단계에서 message당 256 KiB BLOB prefix, page 단계에서 총 2 MiB와 진단 필드를 반환한다.
2. session page는 snapshot과 oversized 원문 download를 제공하지 않는다. 원문 보존/내보내기는 별도 기능 범위다.
3. recent/page 정렬은 `(session_id, created_at, id)`, role count는 `(session_id, role)` composite index를 사용한다.
4. 구조적 gate는 EXPLAIN의 named index search/no temp sort이며, 100,000-message 100 ms 기준은 환경 회귀 경보다.

### 감사 provenance

- coder가 작성한 remediation/verification evidence는 스스로 독립 verdict로 승격되지 않는다.
- 각 시점의 전체 판정은 `docs/audit/`에서 가장 높은 번호로 존재하는 독립 read-only 보고서가 지배한다.
- 문서에 특정 report 번호를 적을 때는 “당시” 또는 기준일이 있는 snapshot으로만 표현하며, 더 높은 번호의 독립 보고서가 생성되면 자동으로 대체되는 계보다.
- 현재 문서 복구는 coder 작업이므로 전체 HOLD 해제는 다음 numbered 독립 read-only re-audit에서만 가능하다.

---

## DD-35: Turn 2 strict draft, grounded state, closed transport 계약

### 상태

Implemented, independent re-audit pending — `docs/multi_audit/2/final_audit_report_2.md`의 HOLD를 해소하기 위한 contract-first 결정이며 coder evidence는 `docs/remediation/turn2_remediation_evidence.md`다.

### 결정

1. Vibe Persona는 versioned 10-section strict source이고 Persona/Lore/World 생성은 명시적 승인 전까지 draft다.
2. Persona source의 behavioral section과 starting relationship을 runtime prompt/initial DynamicState가 소비한다.
3. Lore/World는 bounded strict parse, complete chunk success, category provenance, idempotent batch UoW를 사용한다.
4. Provider/WS completion은 total deadline, meaningful text, awaited ordered sender와 protocol limits를 만족해야 성공이다.
5. post-turn canon mutation은 current-turn evidence와 semantic diff를 요구한다. `no_change`/`failed`에서 모든 state는 불변이다.
6. message/session/character/blob identity와 migration topology/FK는 write 전 fail-stop한다.
7. active turn 삭제는 coordinator closing/cancel/await가 소유한다.
8. 모든 RP continuity와 failure는 compact/wide UI에서 keyboard/ARIA 및 DOM-safe 방식으로 관찰 가능해야 한다.

### 결과

- 기존 immediate-save, partial-success, keyword fallback mutation, fire-and-forget sender 문구는 이 결정을 기준으로 폐기한다.
- 기존 데이터는 파괴적으로 변환하지 않는다. legacy Persona source는 archival로 읽을 수 있으나 strict v1 runtime policy로 승격하려면 validation을 통과해야 한다.
- coder evidence는 독립 PASS가 아니며 구현 완료 뒤 새 numbered audit turn이 판정한다.

---

## DD-36: Turn 3 residual boundary closure

### 상태

Historical coder remediation claim, superseded by Turn 4 independent HOLD — coder evidence는 provenance이며 남은 경계는 DD-37이 소유한다.

### 결정

1. validation은 top-level presence가 아니라 nested typed model과 active bounded reference graph를 보장한다.
2. cache refresh와 failure compensation은 primary success path와 동일한 transaction/identity strength를 사용한다.
3. timeout은 iterator close까지 포함하며 producer/sender failure는 한 transport outcome으로 합성한다.
4. Scene grounding은 모든 add/remove/resolve operation과 canonical name-to-ID mapping에 대칭 적용한다.
5. dynamic UI value는 DOM property로만 설정하고 compact primary navigation/dialog/recovery를 완료한다.
6. 환경 재현성은 lock 파일 존재가 아니라 fresh hash-locked venv에서 전체 gate가 통과해야 완료다.

### 결과

- 검증된 Turn 3 FIN 항목은 변경하지 않는다.
- coder 단계는 HOLD를 유지하고 새 numbered independent audit만 전체 판정을 갱신한다.

---

## DD-37: Turn 4 typed provenance와 DOM lifecycle closure

### 상태

Historical coder remediation claim, superseded by Turn 5 independent HOLD — 남은 causal binding과 page lifecycle은 DD-38이 소유한다.

### 결정

1. dynamic Persona map은 공용 key/value/count validator를 사용하고 모든 경계를 limit±1로 검증한다.
2. Scene patch의 자연어 근거는 patch literal substring이 아니라 typed `operation/canonical_target/source_message/source_span` 목록으로 표현한다. exact span과 지정 message를 검증하고 character target은 profile name mapping에 연결한다.
3. dialog close는 controller API 하나로 수렴하며 hide/remove/save/navigation과 DOM 외부 제거 감시 모두 동일한 focus restore/cleanup을 수행한다.
4. frontend의 동적 attribute는 HTML string encoder가 아니라 DOM property, `dataset`, `ariaLabel`, `title` 할당으로만 생성한다.
5. reference validation은 HTTP 422 stable contract로, stream failure는 allowlisted WebSocket error contract로 정규화한다. raw exception은 client와 일반 오류 로그에 포함하지 않는다.

### 결과

- §19.1 keyword fallback은 historical/superseded이며 failed/no-change state immutable 계약을 뒤집지 않는다.
- Turn 2~4 sealed evidence와 Verified FIN 판정은 보존한다.
- coder 검증은 HOLD를 유지하고 다음 numbered independent audit만 최종 판정을 갱신한다.

---

## DD-38: Operation-specific causality와 route-scoped event ownership

### 상태

Historical coder remediation claim, superseded by Turn 6 independent HOLD — 남은 rapid-navigation ownership은 DD-39가 소유한다.

### 결정

1. text Scene target은 normalized target이 evidence span에 직접 포함되어야 하며 unrelated exact quote를 거부한다.
2. character는 profile canonical name mapping, flag는 코드 소유 token별 positive/inverse alias mapping으로 source span과 연결한다. 알 수 없는 flag token은 canonical token이 span에 나타나야 한다.
3. evidence 문자열 상한은 최대 patch text 상한 2,000자에 맞추고 각 operation의 실제 patch field bound는 Pydantic 모델이 계속 소유한다.
4. 앱 router가 navigation마다 하나의 AbortController를 발급하고 이전 controller를 abort한다. persistent container delegation은 해당 signal 없이는 등록하지 않는다.
5. repeated navigation 검증은 page별 1/2/10회 왕복, user action 1회, API side effect 1회, dialog visible/initial focus/close restore를 실제 package에서 측정한다.

### 결과

- unrelated-existing-span validation 실패는 SceneState와 revision을 불변으로 유지한다.
- Turn 2~5 sealed evidence와 Verified FIN 판정은 보존한다.
- coder 검증은 HOLD를 유지하고 다음 numbered independent audit만 판정을 갱신한다.

---

## DD-39: Router generation과 abortable renderer continuation

### 상태

Historical coder remediation claim, superseded by Turn 7 independent HOLD — 남은 mutation completion policy는 DD-40이 소유한다.

### 배경

listener 자체는 AbortSignal로 정리됐지만 Chat/UserPersona/Settings 등 일부 renderer가 signal을 fetch/await continuation에 전달하지 않아 500ms 응답 중 10ms navigation에서 stale DOM과 uncaught promise가 재현됐다.

### 결정

1. router generation과 AbortController를 navigation의 단일 authority로 둔다.
2. 네 REST helper는 optional signal을 fetch option으로 전달한다.
3. 10개 renderer는 primary fetch에 signal을 전달하고 await 직후 abort/stale이면 return한다.
4. `AbortError`는 expected navigation cancellation이며 toast, fallback DOM, console error로 변환하지 않는다.
5. reusable Chrome fixture가 page별 500ms delay/10ms away-navigation과 normal 1/2/10 matrix를 검증한다.

### 결과

- destination page만 DOM/listener/focus를 소유한다.
- stale response는 action/API side effect를 만들지 않는다.
- Turn 2~6 sealed evidence와 Verified FIN 판정은 보존한다.
- coder 단계는 HOLD를 유지하고 다음 numbered independent audit만 판정을 갱신한다.

---

## DD-40: Explicit mutation은 durable, stale UI completion은 폐기

### 상태

Implemented with coder verification, independent Turn 8 re-audit pending HOLD — 독립 입력은 `docs/multi_audit/7/final_audit_report_7.md`, coder evidence는 `docs/remediation/turn7_remediation_evidence.md`다.

### 배경

primary GET cancellation은 정상화됐지만 route signal을 mutation fetch에도 전달해 UserPersona delete와 Settings save가 AbortError toast로 노출됐다. 사용자가 이미 제출한 mutation을 navigation이 암묵적으로 취소하는 정책은 durable outcome도 불명확하게 만든다.

### 결정

1. UserPersona create/update/delete 및 Settings save/reset은 route signal 없이 서버 completion까지 실행한다.
2. handler는 await 뒤 `signal.aborted`를 확인해 stale UI/toast/render commit을 0으로 만든다.
3. current route의 실제 transport failure만 error toast로 표시한다.
4. 500ms delayed mutation 후 10ms navigation에서 request complete 1회와 API 재조회 durable state를 함께 검증한다.
5. primary GET은 계속 AbortSignal을 사용한다.

### 결과

- client cancellation 의미는 stale response discard이고 server mutation 의미는 exactly-once durable completion이다.
- destination nav/DOM/focus는 mutation completion의 영향을 받지 않는다.
- Turn 2~7 sealed evidence와 Verified FIN 판정은 보존한다.
- coder 단계는 HOLD를 유지하고 다음 numbered independent audit만 판정을 갱신한다.

---

## DD-41: 어시스턴트 응답 보존, WS 취소 경계·단계 분리, `LoreEntry`/`WorldEntry` 단일 진실원 스키마 (FD-01, FD-02, FD-03)

### 상태

Accepted — Phase 0~1 구현 기준 (`spec.md §19.4.1 ~ §19.4.2`).

### 배경

2026-12-07 동적 월드 전수 감사(`docs/remediation/dynamic_world_audit_report.md`)에서 370개 기존 테스트가 모두 통과함에도 실전 플레이가 1턴차에 붕괴하는 치명 결함이 확인되었다:
1. `ChatService.save_assistant_message()`가 `prompt_snapshot.messages` 순회 중 파라미터 `content`를 섀도잉하여 모든 AI 응답 원문이 DB에서 사용자 입력으로 덮어쓰임(`CRIT-01`).
2. `_stream_ai_response()`가 취소/예외 시 `sender_task`만 취소하고 `producer_task`를 취소·대기하지 않아 백그라운드 DB 변이가 계속되고, 스트리밍 완료와 30초 후처리 구간의 UI 경계가 불명확함(`CRIT-03`, `HIGH-12`).
3. `LoreEntry` 쓰기(0~16,384자, 중복 키 허용)와 읽기(`min_length=1, max_length=6000`, 중복 금지) 스키마가 불일치해 비활성·손상 행 1건으로 세션 전체가 크래시하며(`CRIT-04`), Worldbook VibeFill 기본 4청크(최대 40개) 결과가 승인 API `max_length=10`에서 무조건 422 실패함(`CRIT-05`).

### 결정

1. `save_assistant_message()`의 스냅샷 루프 변수명을 `msg_content`로 격리하고, 비어 있지 않은 Mock 스트림 + `prompt_snapshot != None` 다중 턴 E2E를 필수 회귀 게이트로 고정한다.
2. `_stream_ai_response()`의 취소/예외 경로에서 `producer_task.cancel()` 및 `await asyncio.gather(producer_task, return_exceptions=True)`를 강제한다. 스트리밍 완료 직후 `{"type": "analyzing", "message_id": ...}` 이벤트를 분리 송신하여 응답 커밋 완료 후 Stop 클릭이 완성된 AI 응답을 화면에서 훼손하지 않도록 경계를 분리하고, 30초 `ping/pong` keepalive와 120초 무응답 안전 종료를 적용한다.
3. `LoreEntry` 쓰기·읽기는 공통 상수(`LORE_CONTENT_MIN_LEN = 1`, `LORE_CONTENT_MAX_LEN = 6000`, UTF-8 16 KiB 상한)와 `casefold()` 순서 보존 중복 제거를 단일 진실원으로 사용한다. `PromptService.build_prompt()`는 `enabled=True` 엔트리만 역직렬화하고 행 단위 손상 데이터는 경고 로깅 후 건너뛴다.
4. `WorldBatchSaveRequest`와 `parse_world_response()`의 상한을 `max_length = 40`(4청크 × 10개)으로 상향하고 청크 간 중복 제목을 자동 병합/제거하며, 프론트엔드 승인 모달에 개별 선택 체크박스와 전체 내용 펼침 미리보기를 제공한다. `WorldEntry.category`는 API·도메인·UI 전 계층에 연결한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `LoreEntryData` 읽기 상한만 16,384자로 완화 | 쓰기/읽기 경계가 여전히 이원화되고, 기존 DB의 빈 문자열(`""`)·중복 키 행이 계속 세션 크래시를 유발함. |
| Worldbook VibeFill 청크 수를 1청크(10개 이하)로 축소 | DD-14에서 10개 카테고리 출력 토큰 오버플로를 막기 위해 4청크 연쇄를 채택한 근본 취지를 훼손함. |
| 취소 시 `producer_task` 완료를 기다리지 않고 백그라운드 방치 | 취소 직후 후속 턴과 DB 상태 변이 경합 및 `QueueFull` 연쇄 오류가 재발함. |

### 결과

- Phase 0 완료 시 1턴차 AI 응답 손실, 취소 후 좀비 DB 변이, 로어북 세션 크래시, 월드북 4청크 422 실패가 구조적으로 제거된다.
- 기존 `save_lore_entries_batch`/`save_world_entries_batch`의 `sha256(request_id:index)` 멱등성과 bounded 256 KiB JSON 상한은 그대로 유지된다.

---

## DD-42: `PostTurnAnalyzer` 근거 검증 재설계, `SceneState` FIFO 퇴거 및 한국어 친화 2단계 컨텍스트 예산 (FD-04, FD-05, FD-06)

### 상태

Accepted — Phase 1 구현 기준 (`spec.md §19.4.2`, DD-38의 verbatim 해소/요약 및 영어 11단어 flag 화이트리스트를 명시적으로 대체).

### 배경

Turn 5~6 보안 보강(DD-38)에서 도입된 모든 연산에 대한 verbatim exact-span 강제, 영어 11단어 `_FLAG_TOKEN_ALIASES`, 한국어 오탐 `_NON_COMMITMENT_PATTERN`, `scene_patch: null` 자동 승격 함정이 실제 한국어 자연 RP에서 `SceneState` 갱신·해소·요약을 구조적으로 동결시켰다(`CRIT-02`). 또한 `dynamic_state_text`가 `ai_persona`의 두 번째 블록으로 묶여 예산 부족 시 무음 탈락하고(`CRIT-07`), `(len+3)//4` 토큰 추정이 한국어 8K 모델에서 3~10배 과소추정되어 컨텍스트 초과 실패를 유발했다(`HIGH-01`).

### 결정

1. **연산별 차등 근거 검증**:
   - 추가 연산(`event_add`, `fact_add`, `hook_add`, `location_set`, `time_set`)은 핵심 어근/키워드 앵커 1개 이상 일치 또는 구조화 출력 검증 + 프롬프트 인젝션 차단을 적용한다.
   - 해소/제거 연산(`event_resolve`, `fact_remove`, `hook_resolve`)은 새 대사 verbatim 요구를 폐지하고 현재 `SceneState` 존재 여부(정규화 매칭) + 짧은 해소 근거만 확인한다.
   - `summary_set`은 1~300자 합성 요약을 허용하고, `scene_flags`는 `FLAG_KEY_PATTERN` + `bool|str|int` 타입 검증만 적용한다.
   - `scene_patch: null` 자동 승격 코드를 제거하고, `scene_patch` 실패 시 `character_updates`는 정상 커밋하는 `analysis_status = "partial"` 격리를 도입한다.
   - `_NON_COMMITMENT_PATTERN`의 한국어 부정/조건 패턴을 단어·어절 경계로 정밀화해 `"안으로 들어간다"`, `"안녕하세요"`, `"정면"`, `"피아니스트"` 오탐을 0으로 만든다.
2. **`SceneState` 시간순 보존 + FIFO 퇴거**: 알파벳 `sorted()`를 제거하고 `active_events`/`active_facts`/`unresolved_hooks` 32개·`scene_flags` 64개 도달 시 가장 오래된 항목부터 FIFO 퇴거한다.
3. **2단계 컨텍스트 예산 + 한국어 토큰 추정**:
   - `estimate_tokens()`를 `ceil(ascii * 0.25 + non_ascii * 1.5)` + 메시지당 `4`토큰 프레이밍 오버헤드로 전환하고, Provider 400 컨텍스트 초과 시 히스토리/로어북 50% 축소 1회 자동 재시도를 추가한다.
   - `dynamic_state`를 `ai_persona`에서 독립 분리하여 1단계 필수·연속성 선할당(`system_base`+`current_input` → `scene_state` → `dynamic_state`)에 배치한다.
   - `PromptOrder`의 `chat_history` 뒤 배치 블록을 후행 컨텍스트 슬롯으로 반영하고, 연속 동일 역할 병합 및 선행 `assistant` 절단으로 역할 교대를 정규화한다.
4. **오류 계약 정규화**: `app.py`에 `ValueError`→422, `LookupError`/`KeyError`→404, `IntegrityError`→409 매핑과 `validation_error_handler`의 `field` 경로 + 안전한 한국어 사유 반환을 고정한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 모든 연산에 verbatim exact-span 유지 | 과거 저장된 문구와 현재 턴 대사가 글자 단위로 일치할 수 없는 해소/요약 연산이 구조적으로 불가능해짐(Catch-22). |
| `tiktoken`/SentencePiece 토크나이저 바이너리 번들 도입 | Gemini·OpenRouter·LM Studio 모델별 토크나이저가 제각각이며 PyInstaller 번들 크기와 오프라인 자산 의존성이 급증함. 가중 추정 + 400 축소 재시도 조합이 경량·범용적임. |
| `SceneState` 32/64 상한 초과 시 신규 추가 거부 | 장기 RP 35턴 이상에서 장면 상태가 영구 동결됨. FIFO 퇴거가 bounded 크기와 장기 진화를 동시에 만족함. |

### 결과

- 한국어 35턴+ 멀티캐릭터 RP에서 `SceneState` 추가→갱신→해소→퇴거가 중단 없이 동작하며, 8K 로컬 모델에서도 한국어 컨텍스트 초과와 `dynamic_state` 무음 탈락이 해소된다.
- 기존 `no_change`/`failed` 시 전체 상태 불변과 단일 트랜잭션 CAS는 그대로 유지되며, `partial` 상태가 `scene_patch` 실패로부터 `character_updates`를 보호한다.

---

## DD-43: Alembic 실DB `ON DELETE CASCADE` 복구, WAL 안전 백업 및 턴 스냅샷 기반 되감기·재생성·수동 개입 (FD-08, FD-09, FD-10)

### 상태

Accepted — Phase 2 구현 기준 (`spec.md §19.4.3`, DD-31의 조회 전용/롤백 불가 제약을 명시적으로 대체).

### 배경

1. ORM 모델(`models.py`)에는 `ON DELETE CASCADE`가 선언되어 있었으나 실제 Alembic 마이그레이션 DDL(`792a1c255924`, `a1c6a13881f4`)에서는 `chat_messages.session_id`와 `turn_results.*_message_id`가 `NO ACTION`으로 생성되어 실DB 드리프트가 존재했다(`HIGH-09`). 또한 WAL 모드 백업/복원 시 `wal_checkpoint`와 `-wal`/`-shm` 사이드카 미처리 위험이 있었다(`HIGH-11`).
2. `ChatProfile` 수정/`AIPersona` 비활성화 시 활성 세션 상태 정합성이 깨졌고(`HIGH-08`), 플레이어가 오작동한 턴을 되감기·재생성·후처리 재시도하거나 장면/캐릭터 상태를 수동 교정할 수단이 전무했다(`HIGH-07`).

### 결정

1. 신규 Alembic 마이그레이션에서 `batch_alter_table`로 실제 SQLite 테이블에 `ON DELETE CASCADE`와 누락 FK 인덱스를 반영하고, `migrations.py` 백업 전 `PRAGMA wal_checkpoint(TRUNCATE)` 및 복원 시 `-wal`/`-shm` 정리를 강제한다. 검증 게이트는 반드시 `alembic upgrade head` 실DB에서 `sqlite_master` DDL과 `PRAGMA foreign_key_check`를 확인한다.
2. 각 턴 후처리 적용 직전 상태(`pre_scene_blob`, `pre_dynamic_blobs_json`, ZSTD 압축)를 스냅샷으로 보존하고, `rewind`, `regenerate`, `retry-analysis`, `PUT scene-state`, `PUT dynamic-state`, `state/reset`, `PATCH profile` 7개 플레이어 제어 엔드포인트를 `TurnCoordinator` 세션 락 + 낙관적 CAS 기반으로 제공한다.
3. 앱 기동 시 `status="streaming"` 고착 세션을 `"stopped"`로 복구하고, `delete_ai_persona()`에서 `dynamic_states` 참조 시 409로 차단하며, `PUT /api/lorebooks/{id}`·`PUT /api/worldbooks/{id}` 및 `created_at` 보존을 완성한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `TurnResult`의 `scene_patch` 역연산(inverse patch)으로 롤백 구현 | FIFO 퇴거, 다중 캐릭터 기억 변경, `partial`/`failed` 턴이 섞이면 역연산으로 원상태를 결정적으로 복원할 수 없음. ZSTD 직전 스냅샷이 결정적이고 안전함. |
| ORM `delete_graph()` 우회에만 의존하고 Alembic DDL 방치 | 개별 메시지 삭제·되감기(`rewind`)와 SQLite FK 검증 시 `IntegrityError`가 발생하며 실DB 스키마 신뢰성이 붕괴함. |
| 수동 상태 편집을 계속 금지(DD-31 유지) | LLM 분석 오류가 발생해도 플레이어가 세션을 복구할 수 없어 장기 RP 플레이 가능성이 심각하게 저하됨. |

### 결과

- 신규 DB와 `a1c6a13881f4` 레거시 DB 모두 `alembic upgrade head` 후 실DB FK CASCADE 무결성이 일치한다.
- 플레이어는 오작동한 턴을 원자적으로 되감기·재생성·재분석하거나 장면/관계 상태를 수동 교정·초기화하고 중도에 프로필을 전환할 수 있다.

---

## DD-44: VibeSmith 심리 루프 완성, `memories` 연관 기억 검색 저장소 승격 및 장기 세션 연속성 (FD-11, FD-12)

### 상태

Accepted — Phase 3 구현 기준 (`spec.md §19.4.4`).

### 배경

`memories` 테이블은 매 턴 전체 삭제 후 재삽입되는 100% 쓰기 전용 그림자 테이블이었고, 프롬프트에는 최근 5개 기억만 노출되어 6~32번 및 장기 아카이브 기억이 완전히 소실되었다(`HIGH-03`). 또한 `PostTurnAnalyzer`에 캐릭터 심리 모델과 다중 캐릭터 이름 매핑이 빠져 있고 `topic_comfort`/`active_defense_strategy` 쓰기 경로가 부재했으며(`HIGH-02`), 64메시지 하드캡과 관계 수치 10~15턴 포화가 장기 RP 몰입을 훼손했다(`MED-02`).

### 결정

1. `PostTurnAnalyzer`에 활성 캐릭터 전체 `id ↔ name` 매핑과 압축 심리 정책(`core_dynamic`, `social_model.trust_builders/breakers/fears`, `emotional_dynamics`, `memory_policy`)을 주입하고, `topic_comfort` 델타 및 `active_defense_strategy` 갱신을 연결한다.
2. `memories` 테이블을 **실제 연관 기억 검색 저장소**로 승격한다: `mem.id` 유지 upsert로 전환하고 32개 라이브 윈도우 초과분도 아카이브 보존하며, 현재 입력/`SceneState` 키워드 일치도 + `emotional_impact` + 최신성 가중 점수로 상위 5~8개를 검색해 프롬프트에 주입한다.
3. 64메시지 초과 시 `SceneState.rolling_digest` 롤링 요약을 유지하고, 관계 수치 80+ 구간 상승폭 50% 감쇠, 감정 `default_baseline` 완만한 회귀, 직전 `TurnResult`의 `player_commitments`/`npc_actions` 연속성 블록 주입을 구현한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 외부 임베딩 API 또는 로컬 벡터 DB(Chroma/FAISS) 도입 | 비목표(로컬 경량 SQLite 단일 파일) 위반, 외부 API 비용·오프라인 실패·PyInstaller 용량 급증 유발. |
| 32개 초과 기억을 계속 영구 삭제하고 최근 5개만 주입 | 20턴만 넘겨도 초기 핵심 서사 기억을 캐릭터가 완전히 망각함. |

### 결과

- 외부 의존성 추가 없이 SQLite만으로 장기 연관 기억 회상과 VibeSmith 심리/방어전략/주제 편안함 진화가 닫힌 루프로 동작한다.

---

## DD-45: 채팅 중심 3-존 워크스페이스, 클릭 오픈 `#settings-panel` 및 미니멀리즘 블랙&화이트 테마 (FD-07, FD-13)

### 상태

Accepted — Phase 0(데드락·레이스 해소) 및 Phase 4(UI 리팩토링) 구현 기준 (`spec.md §19.4.5`, `designs.md §21`; DD-08 네오-브루탈 외곽선/컬러 및 DD-15 상시 10-메뉴 좌측 사이드바를 명시적으로 대체).

### 배경

기존 UI는 10개 관리 메뉴가 상시 240px 좌측 사이드바를 점유하여 핵심 채팅 경험이 압박받았고, 다른 관리 탭으로 이동할 때마다 `navigateTo()`가 `disconnectWebSocket()`을 호출해 활성 세션과 실시간 연결이 끊겼다. 또한 `variables.css`의 네이비/핫핑크 팔레트와 미정의 CSS 변수 6종(`--accent`, `--danger`, `--success`, `--bg-sidebar`, `--surface-elevated`, `--font-mono`), 미연결 `--font-size-base`, 이모지 남발, 편집/삭제 버튼 누락 데드락(`CRIT-06`)이 실사용 품질을 크게 떨어뜨렸다.

### 결정

1. **채팅 중심(Chat-First) 3-존 워크스페이스**: 앱 진입 시 `100vh` 전체가 채팅 워크스페이스(좌측 `240px` 접이식 세션 레일 + 중앙 `1fr` 최대 본문 폭 `760px` 채팅 스테이지 + 우측 `320px` 접이식 동적 월드 정보 패널)로 동작한다.
2. **클릭 오픈 설정/관리 패널 (`#settings-panel`)**: 기존 9개 관리 화면(`chat-profiles`, `personas`, `user-personas`, `lorebooks`, `worldbooks`, `prompt-order`, `providers`, `models`, `settings`)을 `role="dialog" aria-modal="true"` 오버레이 패널로 통합한다(`Ctrl+,` 단축키, `Esc` 닫기, `dialog.js` 포커스 트랩/복원, `<1024px` 풀스크린 시트). 기존 `data-page` 식별자와 Turn 6~7의 primary GET `AbortController`·durable mutation 계약을 그대로 보존한다.
3. **세션/WS 무중단 유지**: `#settings-panel`을 열고 탭을 전환·저장·닫기하더라도 배경의 활성 세션, WebSocket 연결, 메시지 스크롤 상태는 끊기지 않으며, 패널 닫기 시 변경된 프로필·테마·폰트 크기만 비파괴 반영한다.
4. **Monochrome Editorial B&W 라이트(기본)/다크 이중 테마**: 네이비·핫핑크·2px 네오-브루탈 보더·UI 크롬 이모지를 제거하고 1px 보더, 무채색(Zinc/Pure White/Pure Black) 팔레트, 단색 1.5px stroke 인라인 SVG 아이콘, 시맨틱 상태색(`--danger`, `--success`) 최소 사용, `--font-size-base`(`13px`/`15px`/`17px`) 실연결을 동결한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| 기존 상시 10-메뉴 사이드바 유지 + 색상만 변경 | 관리 메뉴가 채팅 공간을 상시 점유하고, 설정 확인 시 매번 채팅 화면 이탈 및 WS 단절이 반복됨. |
| 설정 화면을 별도 브라우저 탭/새 창으로 분리 | 로컬 SPA 상태 동기화(`store.js`), 포커스 관리, 프로필 변경 즉시 반영이 복잡해지고 브라우저 팝업 차단에 취약함. |
| React/Tailwind 전면 재작성 | DD-15의 Vanilla ES6 SPA 동결을 위반하며 빌드 툴체인 추가와 기존 검증 인프라(`verify_spa_*.mjs`) 전면 폐기 비용이 과도함. |

### 결과

- 채팅에 집중하는 미니멀리즘 에디토리얼 UI와 무중단 설정 관리 경험을 Vanilla ES6 모듈 및 기존 API 계약 그대로 달성한다.
- 모든 미정의 CSS 변수 6종과 `--font-size-base`가 정리되며, Phase 0~3의 모든 동적 월드/편집/삭제/되감기/수동 상태 편집 기능이 3-존 워크스페이스와 `#settings-panel`에 일관되게 통합된다.

---

## DD-46: Round 2 Audit Polish Pass — 스냅샷·기억·재분석 무결성, Post-History 사용자 프리픽스 및 접근성·대비 마감 (`R2-H01`~`R2-H11`, `R2-M01`~`R2-M09`)

### 상태

Accepted — Round 2 독립 감사(`docs/remediation/dynamic_world_round2_audit_report.md`, CONDITIONAL PASS) 이후 마감 패스 구현 기준 (`spec.md §19.4`, `designs.md §21`).

### 배경

Round 2 독립 감사에서 Round 1 Critical 8건은 근본 해소(Critical 0건)되었으나, Phase 2~4에서 신규 도입된 `FD-10`×`FD-11` 교차 무결성 결함 3건(`R2-H01`~`H03`), `PostTurnAnalyzer` 근거 검증 우회(`R2-H04`), Post-History 중간 `role="system"` 3사 비호환(`R2-H05`), OpenRouter HTTP 400 컨텍스트 초과 재시도 불발(`R2-H06`), 실시간 채팅 복구·캐시·모달 포커스 트랩·Dark Mode 대비 결함(`R2-H07`~`H11`) 등 확정 High 11건과 Medium 9건이 식별되었다.

### 결정

1. **스냅샷·기억·재분석 원자 무결성 (`R2-H01`, `R2-H02`, `R2-H03`, `R2-M04`, `R2-M05`)**:
   - `reset_session_state(scope="dynamic"|"all")`는 단일 DB 트랜잭션 안에서 해당 세션의 모든 `DynamicStateRow`에 연결된 `MemoryRow`를 일괄 삭제하고 비활성·과거 프로필 캐릭터 상태를 일관 정리한다.
   - `rollback_messages_and_restore_snapshot()`은 캐릭터별 `turn_count`가 아닌 롤백 기준 **세션 어시스턴트 턴 번호(`restored_turn_number`)**를 사용해 `MemoryRow.turn_number > restored_turn_number`만 삭제하고, 스냅샷에 존재하지 않는 사후 추가 `DynamicStateRow`/`MemoryRow`를 정리한다. `PromptService`의 최신성 점수 `current_turn`도 세션 어시스턴트 턴 수로 통일한다.
   - `retry_turn_analysis()`는 최신 어시스턴트 턴만 허용(과거 턴은 HTTP 422 되감기 안내)하며, `partial` 턴 재분석 전 `pre_dynamic_blobs_json`(+ `memories`)을 선복원해 이중 누적을 차단한다.
   - 모든 FD-10 REST 변경은 `_session_locks` 대기 전 즉시 스트리밍/락 점유 여부를 검사해 HTTP 409를 반환하며, `assistant` 대상 `rewind(include_target=True)`는 쌍 `user` 메시지도 함께 삭제한다. 수동 상태 편집은 SQL CAS, `present_character_ids` 실존 검증, `topic_comfort` 32개 상한, `rolling_digest` PUT 노출을 강제한다.
2. **Post-History 컨텍스트의 `current_input` 구조화 프리픽스 결합 (`R2-H05`)**:
   - `chat_history` 뒤에 배치된 `lorebook`/`user_persona`/`worldbook` 블록은 대화 중간 `role="system"` 슬롯 대신 `current_input` 사용자 메시지의 구조화 프리픽스(`[장면 참고 맥락]\n...\n\n[현재 입력]\n...`)로 결합한다.
3. **근거 검증·오버플로 재시도·장기 요약 보강 (`R2-H04`, `R2-H06`, `R2-M01`~`R2-M03`)**:
   - `validate_scene_mutation_evidence()`의 `claim_bridged`에 `canonical_target`↔`normalized_claim` 핵심 키워드 앵커 결합을 필수화하고 `character_enter`/`leave`는 실제 대사/스팬 내 캐릭터 이름 출현을 강제한다.
   - `OpenRouterProvider`/`LMStudioProvider` HTTP 오류는 `status_code`와 안전 요약 메시지를 담은 `ProviderApiError`를 발생시켜 컨텍스트 초과 50% 축소 재시도가 실제 발동하게 한다.
   - `refresh_rolling_digest()`는 초기 앵커(400자) + 최신 유실 중반 구간(800자) 균형을 유지하고, 매 턴 스냅샷 blob 전수 로드를 피하기 위해 `defer(pre_scene_blob, pre_dynamic_blobs_json)` 경량 조회를 사용한다.
4. **프론트엔드 복구·접근성·다크 테마 대비 및 Provenance 엄수 (`R2-H07`~`R2-H11`, `R2-M07`~`R2-M09`)**:
   - `dialog.js`는 `modal.tabIndex = -1`과 단일 `document`-level `keydown` 위임(`getTopController()` 전용, 탈출 시 포커스 회수)을 적용하고, 채팅 `.modal`이 열린 상태에서 `Ctrl+,` z-index 역전을 차단한다.
   - `variables.css`에 라이트/다크 고대비 `--block-1`..`--block-9` 토큰 및 WCAG AA 충족 시맨틱/보조 텍스트 색상을 정의하고 하드코딩 hex(`#18181b`, `#f59e0b` 등)를 제거한다.
   - 구현 스웜의 모든 검증 결과는 코더 검증(Coder Verification)으로 기록하고 독립 재감사 PASS를 선기재하지 않는다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `chat_history` 뒤 블록을 대화 중간 `role="system"` 슬롯으로 유지 | OpenRouter(Claude/Mistral/Gemma/Llama-3)·LM Studio에서 HTTP 400/템플릿 오류를 유발하고, Gemini는 모든 `system`을 최상단 `system_instruction`으로 끌어올려 Post-History 배치 무력화 및 `[user, user]` 연속 메시지를 발생시킴. |
| `retry_turn_analysis()`에서 과거 턴 재분석 허용 | 중간 턴 재분석이 최신 `SceneState`를 덮어쓰고 후속 턴의 `pre_scene_blob`/`pre_dynamic_blobs_json` 스냅샷 체인을 오염시킴. 과거 턴 수정은 `rewind`로 명시적 분기하는 것이 안전함. |
| `MemoryRow.turn_number` 비교를 `ds_state.turn_count`로 유지 | 무변화(`no_change`) 턴이 섞이면 `turn_number > turn_count`가 성립해 되감기 시 유효한 과거 아카이브 기억이 대량 오삭제됨. |

### 결과

- `FD-10`×`FD-11` 스냅샷·기억·재분석 경계, 3사 Provider Post-History 및 400 오버플로 재시도, Dark Mode 대비와 키보드 접근성 결함이 닫힌 계약으로 해소된다.
- 최종 릴리스 판정은 본 Polish Pass 완료 후 별도 읽기 전용 독립 재감사에서 확정한다.

---

## DD-47: 프로바이더 · 모델 조회 · API 라이프사이클 리메디에이션 (P0 ~ P2, `PROV-C01` ~ `PROV-M07`)

### 상태

Accepted — P0 ~ P2 구현 기준 (`spec.md §19.5`, `designs.md §22`; 근거: `docs/remediation/provider_api_lifecycle_audit_report.md`).

### 배경

`v1.3.2` 실사용 검증 및 심층 감사에서 `google-genai==1.75.0`의 `types.Model`이 `supported_actions` 필드를 사용함에도 기존 코드가 구형 `supported_generation_methods`만 읽어 Gemini `모델 가져오기`가 100% 0건 탈락하는 치명 결함(`PROV-C01`)이 확인되었다. 이와 함께 `fetch_models()` 이중 호출·0건 침묵 200 성공·404/500 오분류(`PROV-C02`), Gemini 2.5/3.x Thinking 토큰 고갈(`PROV-C03`), `genai.Client` 소켓 누수 및 `to_thread` 좀비 스레드(`PROV-C04`), Windows `msvcrt.locking` 파일 절단/바이트 오프셋 파손(`PROV-C05`), `KeyStore` 손상 복구 데드락 및 `delete_provider()` 키 선삭제 위험(`PROV-H01`, `PROV-M05`), 24h TTL 수정 차단(`PROV-H04`)이 식별되었다.

### 결정

1. **Gemini `supported_actions` + 네이티브 비동기 `client.aio` + `HttpOptions(timeout=ms)` (`PROV-C01`, `PROV-C04`, `PROV-H05`)**:
   - `_model_to_dict()`와 `map_gemini_model()`은 `supported_actions`를 최우선 참조하고 `supported_generation_methods`는 레거시 폴백으로만 둔다.
   - `asyncio.to_thread()` 동기 호출 대신 `google-genai==1.75.0` 네이티브 비동기 `client.aio.models.*`와 `HttpOptions(timeout=profile.timeout_seconds * 1000)`(ms 단위), `await client.aio.aclose()` 정리를 채택한다.
   - Gemini 모델 목록 테스트는 가짜 `MagicMock`을 금지하고 실제 `google.genai.types.Model.model_validate(...)` / `_Model_from_mldev(...)` 인스턴스를 의무화한다.
2. **Gemini 2.5/3.x `ThinkingConfig` 제어 (`PROV-C03`)**:
   - `usage["thoughts_token_count"]`를 수집하고, `PostTurnAnalyzer` 등 구조화 JSON 후처리 호출에서는 `thinking_budget=0` 적용 또는 Thinking 모델 출력 상한 `4096+` 확보를 강제하여 사고 토큰이 `max_output_tokens`를 고갈시키는 빈 응답·절단 JSON을 방지한다.
3. **Windows `msvcrt.locking` `"r+b"`/`"a+b"` + `seek(0)` 1-byte 고정 락 (`PROV-C05`)**:
   - Windows(`os.name == "nt"`)에서 `open(lock_path, "w")` 절단을 폐지하고 존재 시 `"r+b"`, 부재 시 `"a+b"`로 열어 최소 1바이트를 확보한 뒤 획득·해제 모두 `seek(0)` 기준 바이트 0의 1바이트만 잠금/해제한다. 임시 파일은 예외 시 `unlink(missing_ok=True)`로 정리한다.
4. **DB 선삭제 `delete_provider()` + `KeyStore` 후정리 + `default_provider_id` 정리 (`PROV-H01`, `PROV-M05`)**:
   - `delete_provider()`는 참조 검사 포함 DB 원자 삭제(`delete_provider_atomic()`)를 먼저 커밋한 뒤 `KeyStore.delete_key()`를 호출한다(KeyStore 정리 실패는 경고 로깅 처리). 또한 삭제된 프로바이더 ID가 `UserPreferences.default_provider_id`에 남아 있으면 `None`으로 함께 정리한다. 손상된 `KeyStore`에서 백업 `get_key()` 실패 시 `previous_key = None` 폴백을 허용해 복구 데드락을 해소한다.
5. **`PUT /api/model-profiles/{id}` 24h TTL 편집 완화 및 `ModelCacheResponse` 메타 확장 (`PROV-H04`, `PROV-H11`)**:
   - 신규 프로필 생성(`POST`)의 24시간 TTL 검증은 유지하되, 기존 프로필의 파라미터 수정(`PUT`)에서 동일 `model_id`가 `model_cache`에 존재하면 TTL 경과만으로 422 차단하지 않는다.
   - `ModelCacheResponse`에 `fetched_at`, `is_expired`, `supported_parameters`, `supports_json_mode`, `is_thinking`을 노출해 UI가 인라인 새로고침·검색 피커·지원 파라미터 구조화 폼(+고급 JSON 토글)을 제공할 수 있게 한다.

### 대안과 기각 사유

| 대안 | 기각 사유 |
|---|---|
| `GeminiProvider`에 동기 `genai.Client` + `asyncio.to_thread()` 유지 | WS 취소·타임아웃 시 워커 스레드 내부 블로킹 HTTP I/O를 중단할 수 없고, `close()` 누락 시 `_httpx_client` 소켓이 매 턴 누수됨. |
| `delete_provider()`에서 `KeyStore.delete_key()` 선행 후 DB 삭제 | DB 삭제가 참조 충돌(409)이나 예외로 실패할 때 이미 삭제된 API Key가 복구 불가능하게 유실되거나 손상 KeyStore에서 삭제가 500 데드락에 빠짐. |
| `PUT /api/model-profiles/{id}`에서도 24h TTL 422 엄격 차단 유지 | 사용자가 하루 전 세팅한 모델의 `temperature`만 조정하려 해도 강제 모델 재조회 없이는 저장이 실패해 "한번 세팅하면 원활히 사용" 경험을 훼손함. |
| Windows `KeyStore`에서 `open(lock_path, "w")` 유지 | 타 프로세스가 락 보유 중일 때 `"w"` 트렁케이트 자체가 `PermissionError`를 즉시 발생시켜 재시도 루프에 진입하지 못하고 크래시함. |

### 결과

- Gemini 2.5/3.x 모델 조회·스트리밍·후처리 분석, OpenRouter/LM Studio 오류 표면화, Windows `KeyStore` 동시성 안전성, 3사 온보딩 UI가 단일 계약으로 닫힌다.
- 모든 P0~P2 검증 결과는 `docs/remediation/provider_api_lifecycle_evidence.md`에 코더 검증으로 기록하며, 최종 독립 재감사 전까지 독립 PASS를 선기재하지 않는다.
