# D3D 감사 보고서 — Turn 1

## 1. 감사 요약

- 감사 기준: `AI_AUDIT_DOC_STANDARD.md`
- 감사 일자: 2026-07-12 (Asia/Seoul)
- 프로젝트: `chitchat` — Python/FastAPI 백엔드 + Vanilla JavaScript SPA + SQLite/Alembic
- 감사 방식: Implementation Compliance, Debug / Engineering Quality, Security의 독립 3-pass
- 최종 판정: **HOLD**
- 판정 근거: Critical finding은 없으나, 릴리스/문서 권위 충돌 2건과 빌드 절차 불일치 1건, Secret 저장소 전환 및 동시성 경계 2건, CORS 보안 검증 과대주장 1건 등 Major finding이 남아 있다. `AI_AUDIT_DOC_STANDARD.md` §9에 따라 Major finding은 수정되거나 명시적 Accepted Risk로 처리되기 전에는 PASS가 아니다.

### Finding 집계

| Pass | Critical | Major | Minor | Info |
|---|---:|---:|---:|---:|
| Implementation | 0 | 2 | 0 | 0 |
| Debug / Engineering Quality | 0 | 2 | 1 | 0 |
| Security | 0 | 2 | 1 | 0 |
| Cross-Pass | 0 | 1 | 0 | 0 |

## 2. 감사 범위

### 2.1 확인한 입력

- 통제 문서: `spec.md`, `designs.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`, `BUILD_GUIDE.md`, `audit_roadmap.md`, `CHANGELOG.md`, `README.md`, `LESSONS_LEARNED.md`
- 소스: `src/chitchat/`, `frontend/`, `alembic/`, `scripts/build.py`, `chitchat.spec`
- 테스트: `tests/`의 Python 테스트 18개 파일
- 설정/의존성: `pyproject.toml`, `requirements.txt`, `alembic.ini`
- 현재 작업 트리의 추적 및 미추적 변경사항을 포함한 로컬 상태

### 2.2 범위 인벤토리

- 런타임: Python `>=3.12`; 감사 환경은 Python `3.14.4`
- 백엔드: FastAPI, Uvicorn, SQLAlchemy, Alembic, Pydantic
- 프론트엔드: 정적 HTML/CSS 및 ES6 모듈 SPA
- 저장소: SQLite, JSON 사용자 설정, Fernet 기반 로컬 Secret 저장소
- 패키징: PyInstaller one-folder 빌드
- Source 디렉토리: `src/chitchat/`, `frontend/`, `alembic/`, `scripts/`
- Test 디렉토리: `tests/`

### 2.3 누락 입력

- `SECURITY.md` 없음
- `kanban_board.md` 없음
- ADR 전용 디렉토리 없음; 설계 결정은 `DESIGN_DECISIONS.md`에 통합됨
- CI/CD workflow 없음
- `audit_roadmap.md:508`이 참조하는 과거 `audit_report_1.md`~`audit_report_3.md`는 감사 시작 시 프로젝트 루트에 존재하지 않았음

### 2.4 제외 범위

- `.git/`: 버전 관리 내부 데이터
- `.antigravity/archive/`: 과거 아카이브/참고 자료
- 실제 Gemini/OpenRouter/LM Studio 연결: 외부 자격 증명과 실행 서비스가 필요함
- 브라우저 수동 UI 확인: 이번 감사 환경에서 실제 브라우저 세션을 실행하지 않음
- PyInstaller 산출물 실빌드: 빌드 의존성과 가상환경이 준비되지 않음
- wheel/배포 산출물 설치 검증: fresh build 환경이 준비되지 않음

### 2.5 실행한 명령과 결과

| 명령 | 결과 |
|---|---|
| `git status --short` | 사용자 작업 트리에 다수의 수정 및 미추적 파일이 있음을 확인; 변경하지 않고 보존 |
| `rg --files ...` | 문서, 소스, 테스트, 설정 범위 인벤토리 작성 |
| `python3 -m compileall -q src tests scripts alembic` | PASS |
| `pytest -q` | 실행 불가: `/bin/bash: pytest: command not found` |
| 테스트 함수 정적 집계 | `def test_` 패턴 205개; 파라미터화 개수 및 동적 수집은 미반영 |
| 문서/소스 `rg`, `git diff`, 줄 번호 대조 | PASS; 아래 finding의 증거로 사용 |

## 3. Pass 1: Implementation Compliance Findings

## [IMP-F001] 릴리스 버전의 단일 권위가 붕괴되어 있다

- Pass: Implementation
- Pattern: `IMP-004`, `BUILD-001`
- Area: 버전 메타데이터, 릴리스 문서, 런타임 식별자
- Severity: Major
- Status: Needs Fix
- Summary: 변경 문서는 v1.1.3을 현재 remediation으로 기록하지만 패키지와 FastAPI 런타임은 계속 v1.0.0을 노출한다. 여러 보조 문서는 v1.1.2로 남아 있다.
- Evidence:
  - `CHANGELOG.md:10-14` — 미출시 영역에서 v1.1.3 변경을 선언한다.
  - `pyproject.toml:5-8` — 배포 패키지 버전은 `1.0.0`이다.
  - `src/chitchat/api/app.py:132-138` — OpenAPI/FastAPI 버전은 `1.0.0`이다.
  - `implementation_summary.md:5-6`, `DESIGN_DECISIONS.md:5-6`, `audit_roadmap.md:5-6` — 문서 버전 및 상위 spec을 v1.1.2로 표시한다.
- Expected: SemVer 정책에 따라 릴리스/미출시 상태를 명확히 구분하고, 배포 패키지·런타임·통제 문서가 하나의 canonical version 또는 명시된 문서 스키마 버전을 참조해야 한다.
- Actual: v1.0.0, v1.1.2, v1.1.3이 각각 현재 상태처럼 노출된다.
- Impact: 산출물 식별, 장애 재현, changelog 추적, 재감사 기준점이 불명확하다. v1.1.3 코드가 v1.0.0 패키지로 배포될 수 있다.
- Suggested Fix: 현재 변경이 미출시라면 제품 버전과 문서 버전의 의미를 분리해 명시하고, 릴리스 시 canonical version을 한 곳에서 파생한다. 이미 v1.1.3 릴리스라면 `pyproject.toml`, FastAPI metadata, CLI 출력, 관련 문서 메타를 같은 버전으로 갱신한다.
- Re-audit Method: 버전 문자열 전역 검색, wheel/PyInstaller metadata 확인, `/openapi.json`의 version과 CLI 시작 문구 대조.
- Owner: Architect / Coder
- Notes: AGENTS.md의 version change 규칙에 따른 `audit_roadmap.md` 재작성 여부도 함께 확인해야 한다.

## [IMP-F002] SC-06b 이연 결정과 구현 완료표가 충돌한다

- Pass: Implementation
- Pattern: `IMP-003`, `IMP-004`
- Area: Phase 완료 주장, UI acceptance authority
- Severity: Major
- Status: Needs Documentation Recovery
- Summary: 마스터 spec과 designs는 파라미터 동적 숨김을 v2로 이연했지만, 구현 요약의 잔여 작업표는 동일 항목을 완료로 표시한다.
- Evidence:
  - `spec.md:98-100` — SC-06b를 v2 로드맵으로 이연한다.
  - `designs.md:516-518` — 현재 UI는 자유 JSON textarea이며 SC-06b는 미구현이라고 명시한다.
  - `implementation_summary.md:300-306` — `ModelProfilePage 파라미터 동적 가시성`을 `✅ 완료`로 표시한다.
  - `implementation_summary.md:386-390` — 후반부에서는 SC-06b 이연과 도메인 테스트로의 정교화를 다시 설명한다.
- Expected: 완료표가 도메인 capability(SC-06a) 완료와 UI 동적 숨김(SC-06b) 이연을 분리해야 한다.
- Actual: 하나의 보조 문서 안에서 완료와 이연이 동시에 주장된다.
- Impact: 다음 감사자나 구현자가 UI가 shipped 되었다고 잘못 판단할 수 있으며 Phase gate의 신뢰성이 훼손된다.
- Suggested Fix: 완료표의 항목을 SC-06a와 SC-06b로 분리하고 SC-06b를 `Deferred to Later Phase`로 표시하며 추적 ID를 연결한다.
- Re-audit Method: `SC-06`, `파라미터 동적 가시성`, `supported_parameters` 전역 검색 후 spec/design/summary/test 상태를 대조한다.
- Owner: Architect / Coder
- Notes: 코드 변경 없이 문서 복구만으로 해소 가능한 finding이다.

## 4. Pass 2: Debug / Engineering Quality Findings

## [DBG-F001] BUILD_GUIDE의 마이그레이션 호출 계약이 실제 코드와 반대다

- Pass: Debug
- Pattern: `BUILD-001`, `DBG-001`
- Area: 부팅 체인, 빌드/실행 가이드
- Severity: Major
- Status: Needs Fix
- Summary: 실제 코드는 SQLite 잠금 방지를 위해 `run_migrations(db_path)`를 engine 생성 전에 호출하지만 BUILD_GUIDE와 spec 일부는 `run_migrations(engine)` 및 engine 우선 생성을 안내한다.
- Evidence:
  - `src/chitchat/db/migrations.py:44-49` — 함수 계약은 `db_path: Path`이며 Engine을 받지 않는 이유를 명시한다.
  - `src/chitchat/api/app.py:73-79` — migration 후 engine 생성 순서다.
  - `BUILD_GUIDE.md:209-225`, `BUILD_GUIDE.md:255-264` — engine을 먼저 만들고 `run_migrations(engine)`을 호출하도록 안내한다.
  - `spec.md:275-286` — 같은 과거 부팅 순서를 유지한다.
  - `DESIGN_DECISIONS.md:521-547` — 현재 결정은 db_path 및 migration-first 순서다.
- Expected: `BUILD_GUIDE.md`와 spec 부팅 체인이 실제 함수 시그니처 및 DD-17을 따라야 한다.
- Actual: 문서 예제를 그대로 실행하면 타입/런타임 오류가 발생하며, 해결했던 SQLite deadlock 구조를 재도입하도록 유도한다.
- Impact: 신규 개발자의 첫 실행 실패, 잘못된 리팩터링, 배포 재현성 저하.
- Suggested Fix: 문서 코드와 순서를 `run_migrations(settings.db_path)` → `create_db_engine(settings.db_path)`로 동기화하고 관련 설명을 모두 갱신한다.
- Re-audit Method: 문서 명령만 사용한 fresh clone 부팅, `mypy`로 예제 계약 확인, `tests/test_migrations.py` 재실행.
- Owner: Coder
- Notes: 코드 자체는 DD-17과 일치한다.

## [DBG-F002] CORS 회귀 테스트가 제품 설정을 테스트하지 않고 복제본을 테스트한다

- Pass: Debug
- Pattern: `TEST-001`, `ARCH-001`
- Area: 회귀 테스트 신뢰성, 설정 source of truth
- Severity: Major
- Status: Needs Fix
- Summary: 테스트가 `create_app()`의 CORS 설정을 import/추출하지 않고 allowlist 전체를 별도 Mock App에 복사한다. 제품 설정이 다시 `*`로 바뀌어도 테스트는 계속 통과한다.
- Evidence:
  - `src/chitchat/api/app.py:141-154` — 실제 CORS 설정이 함수 내부에 하드코딩되어 있다.
  - `tests/test_cors.py:17-38` — 테스트가 동일 목록을 독립적으로 재작성한다.
  - `tests/test_cors.py:19`, `DESIGN_DECISIONS.md:814-817`, `implementation_summary.md:380-381` — 복제본을 “실제 앱과 100% 동일”, “완전한 안전망”으로 주장한다.
- Expected: 테스트가 제품의 canonical CORS policy를 직접 사용하거나 실제 `create_app()`의 middleware 설정을 lifespan 없이 검사해야 한다.
- Actual: 제품과 테스트 사이에 기계적 연결이 없어 drift를 검출하지 못한다.
- Impact: 보안 회귀가 테스트 녹색 상태로 배포될 수 있다.
- Suggested Fix: allowlist를 단일 설정 상수/팩토리로 추출해 앱과 테스트가 공유하거나, `create_app()`이 생성한 middleware options를 DB lifespan 진입 없이 단언한다.
- Re-audit Method: 실제 앱 allowlist를 의도적으로 바꾼 mutation test에서 CORS 테스트가 실패하는지 확인한다.
- Owner: Coder
- Notes: 테스트 고립 자체는 타당하지만 설정 복제는 고립과 별개의 문제다.

## [DBG-F003] 문서의 품질 게이트 완료 수치가 현재 재현 증거와 일치하지 않는다

- Pass: Debug
- Pattern: `IMP-003`, `TEST-001`
- Area: 검증 권위, 테스트 실행 증거
- Severity: Minor
- Status: Needs Documentation Recovery
- Summary: 문서는 213, 222, 223개 테스트 통과를 서로 다른 현재/과거 완료 문맥에서 사용하며, 이번 감사 환경에는 pytest가 없어 최신 상태를 재현하지 못했다.
- Evidence:
  - `BUILD_GUIDE.md:298-305` — 배포 전 체크리스트에서 213건+ 통과를 체크한다.
  - `audit_roadmap.md:535-541` — 222개 전체 PASS 및 Phase 완료를 주장한다.
  - 현재 정적 집계는 테스트 함수 205개이나 parameterization 때문에 pytest 수집 수와 동일하지 않다.
  - 실행 결과: `pytest -q` → `/bin/bash: pytest: command not found`.
- Expected: Phase별 과거 baseline과 현재 release gate를 구분하고, 최신 커밋/환경/명령/수집 개수를 재현 가능하게 기록해야 한다.
- Actual: 완료 숫자가 혼재하며 이번 작업 트리의 최신 테스트 결과를 확인할 수 없다.
- Impact: 테스트 감소 또는 누락을 탐지하기 어렵고 “전체 PASS” 주장의 기준 시점이 모호하다.
- Suggested Fix: 테스트 개수 대신 명령과 기준 commit/version을 우선 기록하고, 최신 환경에서 `pytest --collect-only -q` 및 전체 테스트 결과를 갱신한다.
- Re-audit Method: dev dependencies 설치 후 `pytest --collect-only -q`, `pytest -q`, `ruff check .`, `mypy src/chitchat` 실행 결과를 기록한다.
- Owner: Coder / Auditor
- Notes: 이번 감사에서는 소스/테스트의 UTF-8 컴파일은 성공했다.

## 5. Pass 3: Security Findings

## [SEC-F001] Secret 저장소 read-modify-write에 동시성 보호가 없어 키가 유실될 수 있다

- Pass: Security
- Pattern: `SEC-001`, `TEST-001`
- Area: secret 저장 무결성, 동시 요청
- Severity: Major
- Status: Needs Fix
- Summary: `set_key`와 `delete_key`는 전체 JSON을 읽고 수정한 뒤 atomic replace하지만, 프로세스/스레드 잠금이나 충돌 검출이 없다. 두 요청이 같은 초기 payload를 읽으면 마지막 replace가 다른 요청의 변경을 덮어쓴다.
- Evidence:
  - `src/chitchat/secrets/key_store.py:120-169` — 저장소 전체 read/write 구현과 atomic replace만 존재한다.
  - `src/chitchat/secrets/key_store.py:190-200` — `set_key`가 read-modify-write를 수행한다.
  - `src/chitchat/secrets/key_store.py:255-264` — `delete_key`도 같은 패턴이다.
  - `tests/test_secret_storage_policy.py:19-78` — 직렬 CRUD와 손상 JSON만 검증하며 동시 set/delete 회귀가 없다.
- Expected: 단일 사용자 로컬 앱이라도 FastAPI 동시 요청 경계에서 프로세스 내 lock 및 필요 시 OS 파일 lock/세대 검증으로 갱신을 직렬화해야 한다.
- Actual: 각 replace는 원자적이나 read-modify-write 트랜잭션은 원자적이지 않다.
- Impact: 서로 다른 Provider API Key가 조용히 사라지거나 삭제가 되살아날 수 있으며, 이는 자격 증명 저장 무결성 실패다.
- Suggested Fix: KeyStore 단위 잠금과 저장소 파일 lock을 적용하고, 잠금 안에서 read-modify-write 전체를 수행한다. 다중 인스턴스/프로세스가 허용되지 않는다면 그 hard boundary를 코드와 문서로 강제한다.
- Re-audit Method: barrier를 사용해 두 KeyStore 인스턴스의 동시 set/set, set/delete를 반복하고 모든 기대 항목이 보존되는지 검증한다.
- Owner: Architect / Coder
- Notes: `Path.replace()`는 torn write를 줄이지만 lost update를 막지 않는다.

## [SEC-F002] OS keyring에서 로컬 암호화 저장소로의 사용자 데이터 전환 경계가 없다

- Pass: Security
- Pattern: `SEC-001`, `DOC-BACKFILL-001`
- Area: secret migration, upgrade compatibility
- Severity: Major
- Status: Needs Spec Clarification
- Summary: v1.1.3은 keyring 의존 제거를 선언하지만 기존 keyring 값의 import, 재입력 요구, stale `secret_ref` 판별 정책이 코드·문서·테스트에 없다.
- Evidence:
  - `CHANGELOG.md:12-15` — 저장소 전환을 사용자 영향 설명 없이 수정사항으로 선언한다.
  - `DESIGN_DECISIONS.md:75-94` — 새 저장 경계만 정의하고 기존 keyring 데이터 전환은 정의하지 않는다.
  - `src/chitchat/secrets/key_store.py:120-123`, `src/chitchat/secrets/key_store.py:222-230` — 새 JSON에 항목이 없으면 기존 DB의 `secret_ref`가 있어도 `None`을 반환한다.
  - 전역 검색에서 keyring migration/import 구현과 회귀 테스트를 찾지 못했다.
- Expected: 업그레이드 시 기존 비밀값을 안전하게 이관하거나, 명시적으로 재입력을 요구하고 stale ref를 사용자에게 진단 가능하게 알려야 한다.
- Actual: DB의 `secret_ref`는 유지되지만 새 저장소가 비어 있으면 secret 부재로 조용히 처리된다.
- Impact: 업그레이드 후 연결·채팅·Vibe Fill이 실패할 수 있고, 사용자는 원인을 알기 어렵다. 자동 삭제/이관을 잘못 설계하면 secret 노출 위험도 있다.
- Suggested Fix: 제품 결정이 필요하다. ① 일회성 keyring import 후 검증·삭제, ② 기존 사용자의 API Key 재입력 강제와 진단 UI, ③ 한 릴리스 동안 dual-read 후 명시적 종료 중 하나를 문서화하고 테스트한다.
- Re-audit Method: 기존 DB에 `secret_ref`가 있고 old keyring에만 키가 있는 업그레이드 fixture로 시작·연결·재저장 흐름을 검증한다.
- Owner: Architect / Human
- Notes: 사용자 secret을 다루므로 임의 migration보다 명세 확정이 먼저다.

## [SEC-F003] CORS allowlist를 완전한 CSRF 차단 및 요청 거부로 과대서술한다

- Pass: Security
- Pattern: `SEC-005`, `SEC-007`
- Area: 보안 문서, 브라우저 네트워크 경계
- Severity: Minor
- Status: Needs Documentation Recovery
- Summary: CORS는 브라우저가 비허용 응답을 스크립트에 노출하지 않도록 제한하는 정책이지, 모든 실제 요청을 서버에서 인증·거부하는 보안 경계가 아니다. 현재 테스트도 일반 GET이 200으로 처리된 뒤 ACAO 헤더가 없음을 확인할 뿐이다.
- Evidence:
  - `tests/test_cors.py:80-96` — 비허용 일반 GET의 status code를 거부로 단언하지 않고 응답 헤더 부재만 확인한다.
  - `implementation_summary.md:371-372` — CSRF 잠재 결함을 “근본적으로 차단”했다고 주장한다.
  - `DESIGN_DECISIONS.md:742-745`, `audit_roadmap.md:525-527` — “완벽히 방어”, “요청 차단”, “완전 차단”으로 표현한다.
  - `src/chitchat/main.py:56-60` — loopback bind는 실질적인 추가 경계로 존재한다.
- Expected: CORS의 보호 범위(브라우저 응답 읽기와 preflight)를 정확히 서술하고 loopback bind, 요청 content type, 인증 부재, DNS rebinding/로컬 악성 프로세스 등 잔여 위험을 구분해야 한다.
- Actual: heuristic/브라우저 정책을 완전한 서버 측 요청 차단처럼 표현한다.
- Impact: 향후 non-loopback bind나 simple-request mutation endpoint가 추가될 때 보안 수준을 과신할 수 있다.
- Suggested Fix: 문서 표현을 CORS의 실제 보장으로 제한하고, state-changing endpoint에 Origin/Host 검증 또는 CSRF token이 필요한지 threat model에서 결정한다.
- Re-audit Method: 허용/비허용 Origin의 실제 mutation 요청, preflight, simple request, Host 헤더 케이스를 제품 앱에서 검증하고 문서와 대조한다.
- Owner: Architect / Coder
- Notes: 현재 `127.0.0.1` bind는 외부 인터페이스 노출을 제한하므로 SEC-003 non-loopback finding은 발생시키지 않았다.

## [SEC-F004] 로컬 암호화 저장소의 파일 내구성 및 권한 실패가 hard fail이 아니다

- Pass: Security
- Pattern: `SEC-001`, `SEC-005`
- Area: key file durability, file mode enforcement
- Severity: Minor
- Status: Accepted Risk 아님 — Needs Spec Clarification
- Summary: key 파일은 직접 `write_bytes`로 생성되고 기존 파일 권한은 재검증하지 않으며, `chmod` 실패는 경고 후 계속한다. 문서는 best-effort와 동일 사용자 공격자 비보호를 밝히지만, 권한 실패 시 계속 실행할지에 대한 risk owner와 재검토 조건은 없다.
- Evidence:
  - `src/chitchat/secrets/key_store.py:97-118` — chmod 실패는 warning이며 key 생성은 atomic replace가 아니다.
  - `src/chitchat/secrets/key_store.py:150-169` — store는 atomic replace지만 fsync/디렉토리 fsync는 없다.
  - `BUILD_GUIDE.md:31-33`, `DESIGN_DECISIONS.md:89-94` — 보안 한계는 설명하지만 Accepted Risk의 owner/만료/재검토 조건은 없다.
- Expected: 지원 OS별 권한 보장 수준과 실패 정책을 정하고, 수용한다면 owner·사유·재검토 조건을 기록해야 한다.
- Actual: 보호 실패가 경고로만 남고 이후 secret 쓰기가 계속될 수 있다.
- Impact: 잘못된 umask/ACL/파일시스템에서 key 또는 ciphertext가 의도보다 넓게 읽힐 수 있고, 전원 손실 시 키 손상으로 전체 secret이 복구 불능이 될 수 있다.
- Suggested Fix: key도 안전한 임시 파일+atomic replace로 만들고 기존 파일 mode를 매번 검증한다. chmod 실패를 hard fail로 할지 OS별 Accepted Risk로 둘지 명세화한다.
- Re-audit Method: permissive 기존 key mode, chmod 실패, write 중단, 디렉토리 권한 오류 fixture로 동작을 검증한다.
- Owner: Architect / Human
- Notes: 현재 문서의 일반적 한계 고지는 긍정적이나 표준의 Accepted Risk 요건을 충족하지 않는다.

## 6. Cross-Pass Conflicts

## [XPF-F001] 완료된 보안 remediation 주장과 실제 검증 경계가 충돌한다

- Related Findings: `DBG-F002`, `SEC-F003`
- Severity: Major
- Status: Hold
- Conflict: Implementation 문서는 CORS remediation과 회귀 안전망을 완료로 선언하지만 Debug pass는 테스트가 제품 설정 복제본만 검증함을 확인했고, Security pass는 CORS의 보장 범위가 문서에서 과대서술됨을 확인했다.
- Resolution: CORS 정책을 canonical source로 단일화하고 제품 앱을 대상으로 mutation/Origin/Host 경계를 검증한 뒤 문서 표현을 실제 보장에 맞춘다.
- Gate Impact: 보안 hard boundary와 테스트 증거가 같은 결론을 지지하지 않으므로 PASS 불가.
- Required Fix Before PASS: `DBG-F002`를 해소하고 `SEC-F003`의 문서 또는 추가 enforcement를 정렬한다.

## 7. PASS 전 필수 수정

1. `IMP-F001`: 제품/문서/런타임 버전 authority 확정 및 동기화
2. `IMP-F002`: SC-06a 완료와 SC-06b 이연 상태 분리
3. `DBG-F001`: migration-first 및 `run_migrations(db_path)`로 빌드 문서 동기화
4. `DBG-F002`: CORS 정책의 단일 source of truth와 실제 제품 설정 회귀 테스트
5. `SEC-F001`: Secret 저장소 read-modify-write 동시성 보호 및 회귀 테스트
6. `SEC-F002`: keyring → 로컬 저장소 업그레이드 정책 확정 및 검증
7. `XPF-F001`: CORS 보안 주장, enforcement, 테스트 증거 정렬

## 8. Accepted Risks

현재 표준의 owner·사유·만료/재검토 조건을 모두 충족하는 Accepted Risk는 확인되지 않았다.

## 9. Needs Spec Clarification

- `SEC-F002`: 기존 keyring API Key의 upgrade 처리 정책
- `SEC-F004`: POSIX 권한 설정 실패 시 hard fail 여부와 비-POSIX 지원 수준
- 릴리스 상태: v1.1.3이 미출시 작업명인지 실제 제품 버전인지
- CI/CD 부재가 의도된 로컬 전용 운영 정책인지, 향후 품질 게이트 대상인지

## 10. 판단 근거 및 남은 리스크

- 긍정적 증거:
  - loopback bind(`127.0.0.1`)가 코드에 고정되어 있어 기본 non-loopback 노출은 확인되지 않았다.
  - DB에는 실제 API Key 대신 `secret_ref`를 저장하는 경계가 유지된다.
  - Fernet ciphertext, UTF-8 명시 JSON I/O, 임시 파일 replace, 손상 JSON 오류 처리가 구현되어 있다.
  - `ModelGenerationSettings(extra="forbid")` 및 API validator가 unknown key/범위 오류를 차단한다.
  - 전체 Python 소스와 테스트의 `compileall`이 성공했다.
- 남은 리스크:
  - 전체 pytest/ruff/mypy 및 패키징을 현재 작업 트리에서 재현하지 못했다.
  - 실제 브라우저 UI와 외부 Provider 연결은 확인하지 않았다.
  - PyInstaller 산출물에 cryptography 런타임 요소가 정상 포함되는지 확인하지 않았다.
  - 실제 upgrade 사용자 데이터에서 old keyring 접근 상실의 영향이 검증되지 않았다.

## 11. 재감사 체크리스트

- [ ] 원 finding ID를 유지한 remediation 기록 작성
- [ ] `python -m pip install -e ".[dev]"`가 완료된 fresh 환경 준비
- [ ] `ruff check .`
- [ ] `mypy src/chitchat`
- [ ] `pytest --collect-only -q`
- [ ] `pytest -q`
- [ ] 문서 명령만으로 fresh DB 부팅 및 migration 확인
- [ ] 실제 `create_app()` CORS policy 회귀 테스트
- [ ] CORS mutation/preflight/simple-request/Host 케이스 확인
- [ ] KeyStore 동시 set/set, set/delete 회귀 테스트
- [ ] old keyring 보유 사용자의 upgrade fixture 검증
- [ ] PyInstaller one-folder 빌드 및 fresh machine 실행 smoke
- [ ] 버전 문자열과 배포 metadata 전역 대조

## 12. Final Decision

**HOLD**

코드 컴파일과 여러 국소 보안 개선은 확인되었으나, Major finding 7건(교차 finding 포함)이 해결 또는 정식 수용되지 않았다. 특히 Secret 저장소 전환의 사용자 upgrade 경계와 동시 갱신 무결성, 빌드 가이드의 실제 부팅 계약 불일치, CORS 테스트와 문서의 과대주장은 배포 가능 상태를 입증하지 못하게 한다. 코드는 이번 감사에서 수정하지 않았다.
