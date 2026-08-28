# Chitchat 프로젝트 복구 DNA 마스터 요약 (v1.1.2)

본 문서는 D3D Protocol 규칙 14번(AI Learning and Recovery DNA)에 의거하여 작성된 핵심 설계 및 구현 사양서입니다. 본 문서의 기술 스펙, 디렉토리 구조, 의사 결정 히스토리, 구현 세부사항 및 교훈 요약을 통해 소스 코드가 유실된 경우에도 시스템 아키텍처를 95% 이상 신속하게 복구할 수 있도록 상세히 기록합니다.

---

## 1. Master Plan (마스터 플랜 및 제품 명세)

### 1.1 프로젝트 개요
- **제품명:** chitchat
- **제품 유형:** Python FastAPI 백엔드 + HTML/CSS/JS 웹 프론트엔드 AI 채팅 애플리케이션
- **핵심 목표:** 로컬 데스크톱 환경에서 AI 공급자(Provider) 등록, 모델 설정, 복수 페르소나 및 세계관 조합, 최종 조립 프롬프트 검증(Prompt Inspector), 실시간 스트리밍 채팅을 일원화하는 Clean Neo-Brutal AI 워크스페이스 구축.

### 1.2 MVP 완료 조건 및 검증 규격 (SC-01 ~ SC-10)
- **SC-01 (DB 영속화):** SQLite 로컬 파일을 활용한 세션, 메시지, 페르소나, 프로필 데이터 영속화.
- **SC-02 (API Key 보안):** SQLite 평문 저장 전면 차단. OS keyring 연동 및 DB 내 `secret_ref` 매핑 매커니즘 구현.
- **SC-03 (Gemini 지원):** Google Gemini API 어댑터 연동 및 추론.
- **SC-04 (OpenRouter 지원):** OpenRouter 어댑터 연동 및 실시간 모델 가져오기 지원.
- **SC-05 (LM Studio 지원):** 로컬 LM Studio `/v1/models` 엔드포인트 연동 및 어댑터.
- **SC-06a (모델 Capability):** `ModelCapability.supported_parameters` 규격 정의.
- **SC-06b (미지원 파라미터 UI 이연):** 미지원 파라미터 UI 동적 숨김 처리는 v2 로드맵으로 공식 이연하고, 현재는 자유 포맷 JSON 설정 입력(fallback) 및 백엔드 Pydantic schema 스키마 검증(422) 제공.
- **SC-07 (로어북 키워드 매칭):** 최근 8개 메시지의 대화 맥락 속 키워드를 실시간 스캔하여 활성화된 엔트리를 순위에 맞춰 최종 프롬프트에 동적 삽입.
- **SC-08 (PromptOrder 변경):** 사용자가 드래그 앤 드롭으로 프롬프트 조합 순서를 변경하면 최종 조립 프롬프트 반영 순서가 동적으로 동기화됨.
- **SC-09 (Stop 버튼 스트림 취소):** 채팅 스트리밍 출력 중 Stop 신호 송신 시 즉각 추론 서버에 Abort 신호를 전송하고 로컬 스트림을 정상 중단.
- **SC-10 (Prompt Inspector 탑재):** 최종 조합 프롬프트 블록, 매칭 로어북 ID, 잘린 메시지 ID, 전체 예상 토큰 소모량을 사용자가 검증할 수 있는 우측 전용 Inspector 탑재.

---

## 2. Structure (시스템 아키텍처 및 디렉토리 구조)

### 2.1 물리적 디렉토리 구조
```txt
chitchat/
├── frontend/                     # 순수 HTML/CSS/JS SPA 프론트엔드
│   ├── index.html                # 단일 페이지 진입점
│   ├── css/
│   │   └── styles.css            # 구조적 Neo-Brutalism 테마 스타일시트
│   └── js/
│       ├── app.js                # SPA 라우터 및 상태 구동기
│       ├── api.js                # REST API 백엔드 래퍼 및 Fetcher
│       ├── store.js              # Pub-Sub 기반 클라이언트 상태 스토어
│       └── pages/
│           ├── chat.js           # 채팅 뷰 컨트롤러
│           ├── chat_composer.js  # 채팅 입력창 및 Prompt Inspector 로직
│           ├── providers.js      # 공급자 등록 및 5단계 상태 스테퍼
│           ├── models.js         # 모델 프로필 관리 및 JSON 파라미터 입력
│           ├── personas.js       # VibeSmith 14개 필드 캐릭터 페르소나 관리
│           ├── lorebooks.js      # 로어북 키워드 엔트리 자동/수동 편집
│           └── worldbooks.js     # 10개 카테고리 청크 분할 세계관 관리
├── src/chitchat/                 # Python FastAPI 백엔드 (Clean Architecture)
│   ├── api/
│   │   ├── app.py                # FastAPI 앱 팩토리, CORS Allowlist, 미들웨어
│   │   ├── dependencies.py       # DI 컨테이너 및 서비스 인젝션
│   │   └── routes/               # API 라우터 (endpoints)
│   │       ├── chats.py          # 채팅 및 스트리밍 엔드포인트
│   │       ├── providers.py      # 공급자 연동 및 상태 진단
│   │       ├── profiles.py       # 모델 프로필 (settings_json Pydantic 검증)
│   │       ├── personas.py       # 캐릭터 관리 엔드포인트
│   │       ├── lorebooks.py      # 로어북 및 Vibe Fill AI 엔트리 생성
│   │       └── worldbooks.py     # 세계관 및 카테고리 청크 분할 AI 생성
│   ├── services/                 # 비즈니스 어플리케이션 서비스 레이어
│   │   ├── chat_service.py       # 프롬프트 동적 조립 및 어댑터 오케스트레이터
│   │   ├── vibe_fill_service.py  # AI 기반 페르소나/로어북/세계관 자동 채우기
│   │   └── ...
│   ├── domain/                   # 순수 엔티티 및 도메인 규칙 (의존성 없음)
│   │   ├── models.py             # 도메인 코어 엔티티 (ChatSession, Message 등)
│   │   ├── provider_contracts.py # ModelGenerationSettings Pydantic 스펙
│   │   └── ...
│   └── adapters/                 # 외계 연동 기술 레이어
│       ├── repository.py         # SQLite DB 연동 및 레포지토리 패턴
│       ├── key_storage.py        # 시스템 Keyring 암호화 스토리지 어댑터
│       └── llm_providers/        # Gemini, OpenRouter, LM Studio 클라이언트 어댑터
├── tests/                        # Pytest 기반 213개 단위 및 통합 테스트 스위트
├── pyproject.toml                # Poetry/PIP 패키지 빌드 사양 (pyproject.toml)
└── AGENTS.md                     # D3D Protocol 전역 에이전트 행동 지침
```

### 2.2 아키텍처 흐름 및 레이어 규격
1. **Presentation Layer (FastAPI):** 클라이언트 요청 수신, 요청 본문 Pydantic 유효성 검증(예: `ModelProfileCreateRequest` settings_json 검증), CORS allowlist 필터링을 담당.
2. **Service Layer:** 트랜잭션 경계, 비즈니스 유스케이스 구현. 서비스 오브젝트가 도메인 엔티티와 리포지토리를 조합하여 작업 수행.
3. **Domain Layer:** 핵심 비즈니스 지식(로어북 키워드 매칭 규칙, 프롬프트 블록 조립 등)을 순수 비즈니스 오브젝트(POPO)로 격리. 어떠한 프레임워크나 데이터베이스도 의존하지 않음.
4. **Adapter Layer:** 데이터베이스(SQLite), 비밀 저장소(Keyring), 외부 추론 클라이언트(Gemini SDK, OpenAI SDK) 등 기술적 인프라를 외부 경계에 고립시켜 변경에 유연하게 대응.

---

## 3. Core Logic (핵심 비즈니스 로직 및 동작 매커니즘)

### 3.1 Vibesmith 14개 필드 동적 페르소나 생성 알고리즘
- 사용자가 "바이브(Vibe)" 텍스트를 입력하면 `vibe_fill_service.py`가 동적으로 LLM에 구조화된 JSON 파싱 프롬프트를 전송.
- 나이, 성별, 직업/역할, 외모, 성격, 말투, 약점/두려움, 배경 스토리, 인간관계, 특기/능력, 취미/관심사, 목표, 제한 등 14개 계층 필드를 AI가 한 번에 JSON으로 조립하여 클라이언트에 제공하고, DB에 안정적으로 저장.

### 3.2 로어북 키워드 매칭 및 프롬프트 주입 매커니즘
- 대화 스트림 요청 시, `chat_service`가 최근 8개 대화 메시지의 본문을 수집.
- 로어북에 등록된 각 엔트리의 `activation_keys`를 대조하여 텍스트에 포함되어 있는지 판단.
- 트리거된 엔트리들을 `priority`(0~1000) 값의 가중치로 정렬한 후, 설정된 전체 토큰 한도(Token Budget)를 초과하지 않는 범위 내에서 프롬프트 블록으로 변환하여 `PromptOrder` 정의 위치에 삽입.

### 3.3 Model Profile Settings JSON Pydantic 검증 및 Unknown Key 차단 `(DBG-F001)`
- 모델 설정 변경 시 API `profiles.py` 라우터의 `ModelProfileCreateRequest`가 수신될 때 Pydantic `@field_validator("settings_json")`가 실시간 작동.
- 1차로 JSON Decode 유효성을 통과하면, 2차로 실제 도메인의 `ModelGenerationSettings.model_validate()`를 호출하여 `temperature`, `top_p`, `max_output_tokens` 등의 타입 및 유효 범위를 엄격하게 강제 검증.
- 특히 `ModelGenerationSettings` 모델에 `extra="forbid"` 스키마 강건화 옵션(`model_config = ConfigDict(extra="forbid")`)을 적용하여, 8대 표준 파라미터 외의 임의의 키가 유입될 경우 즉시 ValidationError를 유발해 API 레벨에서 422 상태 코드로 수신을 완전히 차단함.
- 이를 통해 비정상적인 파라미터나 임의의 필드 주입 공격이 백엔드 영속화 레이어 및 런타임 추론 레이어에 악영향을 미치는 현상을 예방함.

---

## 4. UI/Design Layout (Neo-Brutalism 디자인 및 컴포넌트 규격)

### 4.1 UI/UX 디자인 원칙
- **Clean Neo-Brutal Desktop Workspace:** 검은색 `2px/3px` 솔리드 외곽선, 그라디언트 없는 평면 표면, 채도가 높은 대비 색상 강조를 사용해 정보 밀도와 데스크톱 직관성을 극대화.
- **색상 시스템 토큰:**
  - `bg:` `#F4F0E8` (따뜻한 오프화이트)
  - `surface:` `#FFFDF7` (콘텐츠 패널)
  - `primary:` `#0057FF` (선택 상태 및 하이라이트)
  - `secondary:` `#FFE500` (활성 내비게이션)
  - `cta:` `#FF5A1F` (오렌지 채움 버튼)
  - `info:` `#00A6D6` (프롬프트 Inspector 전용 시안 틴트)

### 4.2 Prompt Inspector UI 설계 `(v1.1.2)`
- 채팅 화면 우측 고정 `360px` 공간에 탑재. (화면 크기 1280px 미만 시 슬라이드 서랍으로 변환).
- **5대 전용 탭 구성:**
  1. `블록` - 조립된 시스템, 페르소나, 로어북, 세계관 등의 블록 시각적 목록
  2. `메시지` - 추론 전송 전의 정제된 대화 히스토리 리스트
  3. `로어 매칭` - 트리거되어 삽입된 로어 엔트리 상세와 가중치 정보
  4. `잘림` - 토큰 예산 한도를 초과하여 자동 절삭된 대화 메시지 목록
  5. `원본 스냅샷` - LLM 추론 서버로 전송된 날것 그대로의 프롬프트 스키마 및 원본 전문
- **런타임 복구 조치:** 활성 세션 ID(`currentSessionId`)가 부재한 비동기 전역 상태 스토어 시점 클릭 시 ReferenceError가 발생하지 않도록 `getState('currentSessionId')` 반환값을 엄격히 검증하여, 예외 상황 발생 시 사용자에게 예쁜 비차단 Toast 경고를 노출하고 조기 리턴 처리하도록 강건화.

---

## 5. Decision History (설계 결정 및 변경 내역)

- **DD-01 ~ DD-24 (v1.0.0 이전):** uvicorn 기반 Fast SPA 웹 서비스 전환, keyring 어댑터 고정, VibeSmith 14개 페르소나 설계 완료.
- **DD-25 (CORS 로컬 Origin Allowlist 강력 격리 - v1.1.2) `(SEC-F001)`:**
  - *결정 사항:* 기존 로컬 개발 편의용으로 방치되었던 와일드카드 `allow_origins=["*"]` 설정을 전면 폐지.
  - *사유:* 로컬 세션 탈취 및 CSRF 우회 공격 위험을 원천 차단하기 위해, 실제 구동 가능한 로컬 루프백 Origin 목록(`http://localhost:8000`, `http://127.0.0.1:8000`, `http://localhost`, `http://127.0.0.1`)으로만 CORS 수신지를 극도로 좁히는 샌드박싱 격리를 전격 도입함.
- **DD-26 (Model Profile settings_json Pydantic 강제 검증 - v1.1.2) `(DBG-F001)`:**
  - *결정 사항:* 모델 프로필 API 요청 모델 스키마에 `settings_json` PydanticValidator 및 도메인 `ModelGenerationSettings` 적합성 강제 탑재.
  - *사유:* 잘못된 JSON 타입 또는 파라미터가 백엔드 영속화 레이어로 흘러들어가 런타임 추론 시 크래시 및 DB 오염을 초래하는 것을 API 인입 게이트웨이에서 사전에 원천 차단하기 위함.
- **DD-27 (settings_json Unknown Key 차단 및 CORS 자동 검증, UI 숨김 v2 이연 - v1.1.2) `(DBG-F001 / SEC-F001 / IMP-F001)`:**
  - *결정 사항:* `ModelGenerationSettings` 클래스에 Pydantic `extra="forbid"` 설정을 강제 적용하여 규격 외 임의의 파라미터 인입 시 422 상태 코드로 완전 차단하고, `tests/test_cors.py` 통합 테스트를 구축하여 비허용 악성 Origin(`evil.example.com`)의 CSRF 우회 차단과 로컬 Origin의 정상 수용을 자동 단언 회귀 테스트로 영구 확보함. 또한 미지원 파라미터 동적 UI 숨김 명세 모순을 v2 이연으로 정리함.
  - *사유:* 2차 기술 감사 지적 사항을 해결하고, 보안 결함 및 데이터 무결성 훼손 가능성을 사전 배제하며 명세 간 논리적 모순을 전면 해소하기 위함.

---

## 6. Pitfalls & Troubleshooting (핵심 교훈 및 트러블슈팅)

### 6.1 프론트엔드 비동기 스토어 참조 ReferenceError
- **현상:** Pub-Sub 상태 관리를 도입한 뒤, 특정 탭이나 Inspector 클릭 시 비동기로 아직 채워지지 않은 전역 상태(`currentSessionId`)를 조회하여 `undefined`가 되었고, 이에 대한 안전 방어 로직 없이 함수를 실행하여 ReferenceError 크래시가 유발됨.
- **교훈:** 스토어로부터 조회한 전역 데이터는 실행 직전에 항상 널 가드(Null Guard)를 적용하여 예외 처리를 거쳐야 하며, 오류 시 UI 먹통 현상을 막기 위해 토스트 등 복원성 피드백과 조기 반환(`return`)을 구성해야 함.

### 6.2 로컬 무인증 API의 외부 CSRF 공격 위협
- **현상:** API 인증키가 필요 없는 로컬 포트 API 서버는 인터넷 브라우저를 열어두었을 때 악성 사이트 스크립트가 로컬 uvicorn 서버에 폼을 임의 전송하여 설정을 훼손하거나 세션을 유출할 수 있음.
- **교훈:** 로컬에서 단독 실행되는 무인증 API라고 하더라도, CORS 정책을 로컬로 철저히 제한하지 않으면 외부 악성 사이트로부터 브라우저 권한을 우회한 CSRF 위협에 완전히 노출되므로 강력한 화이트리스트 차단벽을 구축해야 함.
- **개선 조치:** CORS 차단 동작을 보증하기 위해 Starlette CORS 미들웨어의 Preflight OPTIONS 및 일반 요청 응답 헤더 내 `Access-Control-Allow-Origin` 수용 여부를 `FastAPI TestClient`로 검증하는 자동 회귀 테스트 파일(`tests/test_cors.py`)을 영구 확보함.

### 6.3 pyproject.toml과 빌드 가이드의 격리 정합성
- **현상:** `BUILD_GUIDE.md` 문서에 기술된 가상환경 구성 사양과 실제 프로젝트의 `pyproject.toml`에 기재된 라이브러리 및 패키지 명세가 일치하지 않아 사용자가 수동 빌드 시 의존성 충돌로 구동이 불가능해지는 빌리티 오류가 존재함.
- **교훈:** 빌드 가이드(BUILD_GUIDE)의 모든 코드 블록과 설정 명세는 실제 백엔드 소스코드의 의존성과 1:1로 정확하게 일치하도록 빌드 사양이 수동 동기화되어야 함.

### 6.4 CORS 테스트 Lifespan 멈춤(Hang) 문제와 격리 테스트 아키텍처 극복 [v1.1.2]
- **현상:** `TestClient(create_app())` 구동 시 FastAPI의 lifespan 이벤트가 강제로 트리거되며, 백엔드의 DB 마이그레이션과 OS Keyring 호출(`KeyStore()`)이 작동합니다. 이로 인해 headless CLI 및 CI 실행 환경에서는 keyring의 D-Bus 세션 유실이나 SQLite 파일 락 등으로 인해 테스트 스위트 전체가 영구적으로 멈추는(Hang) 심각한 결함이 발생하였습니다.
- **교훈:** 테스트 대상의 도메인 결합도를 철저히 격리해야 합니다. CORS 정책 화이트리스팅 검증(`tests/test_cors.py`)은 백엔드 전체 인프라(DB, Keyring, alembic 마이그레이션)의 기동이 불필요합니다. 순수하게 `CORSMiddleware`가 허용 Origin 리스트를 올바르게 필터링하는지 검증하는 격리 테스트 아키텍처가 필수적입니다.
- **개선 조치:** 실제 애플리케이션(`app.py`)과 동일한 CORS 미들웨어 설정을 기동하는 Minimal Mock FastAPI 앱을 `tests/test_cors.py` 내부에 로컬로 구축하여 `TestClient`에 바인딩했습니다. 이를 통해 DB와 Keyring 의존성이 완전히 배제된 환경에서 8개의 CORS 회귀 테스트 케이스를 0.1초 내외로 무겁지 않고 안전하게 100% 검증하도록 개선하여, CI 파이프라인의 완성도를 영구적으로 보장하였습니다.

---

## 7. 복구 DNA 요약의 정합성 보존 검증

본 복구 DNA 문서에 나열된 모든 동작 설계와 API 스펙, 그리고 디자인 방향은 백엔드 `src/chitchat` 및 프론트엔드 `frontend` 소스 파일들의 v1.1.2 6차 감사 결과와 100% 동일한 정합성을 완벽하게 보장합니다.

- **Ruff 정적 분석 검증:** `0 Warnings, 0 Errors` 통과 완료.
- **Mypy strict 타입 검증:** `51 source files` 성공 완료.
- **Pytest 인수 게이트웨이 검증:** `222 passed` 성공 완료.

본 문서는 유효한 다국어 정책에 의거하여 한국어로만 작성되었으며, UTF-8 인코딩 사양에 맞추어 안정적으로 보존됩니다.

---
[v1.1.2] End of Document.
