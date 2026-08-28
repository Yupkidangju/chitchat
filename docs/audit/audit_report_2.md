# D3D 재감사 보고서 — Turn 2

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 원 감사: `audit_report_1.md`
- 재감사 일자: 2026-07-12 (Asia/Seoul)
- 감사 방식: 기존 finding ID를 유지한 3-pass 연계 재감사
- 코드 수정: 없음
- 최종 판정: **HOLD**

코더 수정으로 `IMP-F002`, `DBG-F001`, `DBG-F002`는 해소되었다. 그러나 `IMP-F001`, `DBG-F003`, `SEC-F001`, `SEC-F002`, `SEC-F003`, `SEC-F004`는 완전한 통과 증거를 확보하지 못했으며, CORS 환경변수 override가 기존 보안 경계를 우회할 수 있는 신규 Major finding `SEC-F005`가 확인되었다.

### 재감사 집계

| 구분 | Verified | Needs Fix | Needs Spec Clarification | Hold |
|---|---:|---:|---:|---:|
| 원 finding | 3 | 5 | 1 | 1 |
| 신규 finding | 0 | 1 | 0 | 0 |

## 2. 감사 범위와 실행 증거

### 확인 범위

- 원 finding 관련 문서: `spec.md`, `BUILD_GUIDE.md`, `implementation_summary.md`, `DESIGN_DECISIONS.md`, `audit_roadmap.md`, `CHANGELOG.md`, `README.md`, `LESSONS_LEARNED.md`
- 관련 코드: 버전 metadata, CORS 설정, Secret 저장소, Provider/Chat/Vibe Fill 서비스
- 관련 테스트: `tests/test_cors.py`, `tests/test_secret_storage_policy.py` 및 전체 Python 테스트 트리

### 실행 명령

| 명령 | 결과 |
|---|---|
| `.venv/bin/ruff check .` | PASS — `All checks passed!` |
| `.venv/bin/mypy src/chitchat` | 실행 실패 — `.venv`에 `mypy` 모듈 없음 |
| `.venv/bin/pytest -q` | 실행 실패 — `.venv`에 `pytest` 모듈 없음 |
| `.venv/bin/python -m pip --version` | 실행 실패 — `.venv`에 `pip` 모듈 없음 |
| `python3 -m compileall -q src tests scripts alembic` | PASS |
| `git diff --check` | FAIL — `AGENTS.md` CRLF/후행 공백 및 `profiles.py` 후행 공백 검출 |

### 제외 범위

- 실제 Provider 자격 증명을 사용하는 연결 테스트
- 실제 브라우저 UI와 PyInstaller 산출물 실행
- 전체 pytest/mypy 결과: 현재 `.venv`가 실행 스크립트만 남고 모듈과 pip가 없는 불완전 상태라 재현 불가

## 3. Pass 1: Implementation Compliance 재감사

## [IMP-F001] 릴리스 버전 단일 권위 — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-004`, `BUILD-001`
- Area: 버전 metadata
- Severity: Major
- Status: Needs Fix
- 수정된 파일: `pyproject.toml`, `src/chitchat/api/app.py`, 주요 문서 메타
- 통과 증거:
  - `pyproject.toml:7`은 `1.1.3`이다.
  - `src/chitchat/api/app.py:123`, `src/chitchat/api/app.py:136`은 `1.1.3`이다.
  - `spec.md:1-6`, `BUILD_GUIDE.md:5-6`, `implementation_summary.md:5-6`, `audit_roadmap.md:5-6`은 v1.1.3으로 동기화되었다.
- 남은 증거:
  - `src/chitchat/main.py:51`은 사용자에게 `chitchat v1.0.0`을 출력한다.
  - `src/chitchat/api/routes/health.py:16`은 health API에 `version: 1.0.0`을 반환한다.
- Expected: 배포 metadata, 시작 화면, OpenAPI, health endpoint가 같은 canonical version을 사용해야 한다.
- Actual: 패키지/OpenAPI는 1.1.3이지만 CLI/health는 1.0.0이다.
- Impact: 운영 진단과 산출물 식별이 여전히 잘못될 수 있다.
- Suggested Fix: 버전 상수를 단일 위치에서 읽어 CLI, FastAPI, health가 공유하도록 한다.
- Re-audit Method: CLI 시작 출력, `/api/health`, `/openapi.json`, package metadata를 대조한다.
- Owner: Coder

## [IMP-F002] SC-06a 완료와 SC-06b 이연 충돌 — Re-audit #1

- Pass: Implementation
- Pattern: `IMP-003`, `IMP-004`
- Severity: Major
- Status: Verified
- Evidence:
  - `spec.md:98-100`은 SC-06a 완료와 SC-06b v2 이연을 분리한다.
  - `implementation_summary.md:300-306`도 같은 두 상태를 분리한다.
  - `designs.md:516-518`은 현재 자유 JSON UI와 SC-06b 미구현을 명시한다.
- 판단: 문서 authority 간 상태가 일치한다.
- Re-audit Method: 향후 v2 구현 전까지 `SC-06b`가 완료로 변경되지 않는지 전역 검색한다.
- Owner: Auditor

## 4. Pass 2: Debug / Engineering Quality 재감사

## [DBG-F001] 마이그레이션 호출 계약 불일치 — Re-audit #1

- Pass: Debug
- Pattern: `BUILD-001`, `DBG-001`
- Severity: Major
- Status: Verified
- Evidence:
  - `BUILD_GUIDE.md:209-225`, `BUILD_GUIDE.md:255-264`는 `run_migrations(db_path)` 후 engine 생성 순서다.
  - `spec.md:275-286`도 같은 순서다.
  - 실제 코드는 `src/chitchat/api/app.py:73-79`, 함수 계약은 `src/chitchat/db/migrations.py:44-49`와 일치한다.
- 판단: 문서와 실제 부팅 계약이 정렬되었다.
- Re-audit Method: fresh DB에서 문서 절차대로 부팅하고 migration 테스트를 실행한다.
- Owner: Auditor

## [DBG-F002] CORS 테스트의 설정 복제 — Re-audit #1

- Pass: Debug
- Pattern: `TEST-001`, `ARCH-001`
- Severity: Major
- Status: Verified
- Evidence:
  - `src/chitchat/config/settings.py:37-44`가 CORS allowlist의 단일 설정을 정의한다.
  - `src/chitchat/api/app.py:143-148`은 `_settings.cors_allow_origins`를 사용한다.
  - `tests/test_cors.py:17-29`도 `AppSettings().cors_allow_origins`를 사용한다.
- 판단: 앱과 격리 테스트의 하드코딩 복제 문제는 해소되었다.
- 남은 리스크: 설정 자체의 override 안전성은 신규 `SEC-F005`로 분리한다.
- Re-audit Method: canonical 설정 변경 시 앱과 테스트가 함께 바뀌는지 확인한다.
- Owner: Auditor

## [DBG-F003] 품질 게이트 완료 수치와 재현 증거 불일치 — Re-audit #1

- Pass: Debug
- Pattern: `IMP-003`, `TEST-001`
- Severity: Minor
- Status: Needs Fix
- Evidence:
  - `BUILD_GUIDE.md:298-306`은 pytest 전체 통과를 체크된 상태로 유지한다.
  - `audit_roadmap.md:565-573`의 Phase 12 검증 항목은 모두 미체크다.
  - 그럼에도 `audit_roadmap.md:575-577`은 Phase 12 완료를 선언한다.
  - `.venv/bin/pytest`와 `.venv/bin/mypy`는 존재하지만 해당 모듈이 없고 `.venv`에는 pip도 없다.
  - ruff만 현재 재현되어 통과했다.
- Expected: 완료 선언 전에 현재 환경에서 ruff/mypy/pytest가 모두 재현되고 체크포인트가 체크되어야 한다.
- Actual: 검증 미완료 체크리스트와 Phase 완료 선언이 공존한다.
- Impact: 수정 회귀와 테스트 실패 여부를 판정할 수 없다.
- Suggested Fix: `.venv`를 정상 복구하고 collect/full test/mypy를 실행한 뒤 실제 결과와 기준 시점을 기록한다.
- Re-audit Method: `.venv/bin/python -m pip --version`, `ruff`, `mypy`, `pytest --collect-only`, `pytest -q`를 연속 실행한다.
- Owner: Coder / Auditor

## 5. Pass 3: Security 재감사

## [SEC-F001] Secret 저장소 동시 갱신 무결성 — Re-audit #1

- Pass: Security
- Pattern: `SEC-001`, `TEST-001`
- Severity: Major
- Status: Needs Fix
- 수정 증거:
  - `src/chitchat/secrets/key_store.py:62-114`에 thread lock과 OS file lock이 추가되었다.
  - `set_key`, `get_key`, `delete_key`는 각각 `:247`, `:280`, `:314`에서 lock 범위에 들어간다.
  - `tests/test_secret_storage_policy.py:119-155`에 동시 thread set 테스트가 추가되었다.
- 남은 결함:
  - `src/chitchat/secrets/key_store.py:111-114`는 lock 해제 후 lock 파일을 삭제한다.
  - 프로세스 A가 unlock/unlink한 직후, 이미 이전 inode를 열고 대기하던 프로세스 B와 새 lock 파일 inode를 연 프로세스 C가 각각 다른 파일에 lock을 획득할 수 있다. 이 경우 B와 C의 임계영역이 겹쳐 cross-process RMW 유실이 다시 가능하다.
  - 추가 테스트는 한 프로세스의 여러 thread만 사용하므로 이 경로를 검출하지 못한다.
- Expected: 모든 프로세스가 영속적인 동일 lock inode를 사용해야 한다.
- Actual: lock 파일 삭제로 inode identity가 바뀔 수 있다.
- Impact: 다중 프로세스/재시작 경계에서 secret lost update 또는 삭제 되살아남이 가능하다.
- Suggested Fix: lock 파일을 삭제하지 않고 영속적으로 유지하며 mode를 제한한다. multiprocessing 기반 set/set 및 set/delete 테스트를 추가한다.
- Re-audit Method: 세 프로세스 barrier 테스트에서 한 프로세스가 대기 중인 동안 unlock/new opener 경합을 강제로 재현한다.
- Owner: Coder

## [SEC-F002] keyring 제거 upgrade 정책 — Re-audit #1

- Pass: Security
- Pattern: `SEC-001`, `DOC-BACKFILL-001`
- Severity: Major
- Status: Needs Fix
- 수정 증거:
  - `DESIGN_DECISIONS.md:822-850`은 자동 migration 대신 API Key 재입력 정책을 확정한다.
  - `provider_service.py`, `chat_service.py`, `vibe_fill_service.py`는 stale `secret_ref`에서 재입력 안내를 반환한다.
- 미충족 증거:
  - 전역 테스트 검색에서 stale `secret_ref` 및 재입력 안내를 검증하는 회귀 테스트를 찾지 못했다.
  - 전체 pytest도 현재 `.venv` 문제로 실행하지 못했다.
- Expected: 확정된 upgrade 정책이 Provider 연결, 모델 fetch, chat, 동적 상태, 3종 Vibe Fill 경로에서 결정적으로 검증되어야 한다.
- Actual: 구현 경로는 존재하지만 회귀 테스트와 실행 증거가 없다.
- Impact: 일부 호출 경로가 과거처럼 `None`을 전달하거나 사용자에게 다른 오류를 노출해도 탐지하기 어렵다.
- Suggested Fix: DB에는 `secret_ref`가 있고 KeyStore에는 키가 없는 fixture로 각 서비스 경로의 안내 결과를 테스트한다.
- Re-audit Method: 새 회귀 테스트와 전체 pytest를 실행해 메시지/오류 타입/API 변환을 확인한다.
- Owner: Coder

## [SEC-F003] CORS 보안 범위 과대서술 — Re-audit #1

- Pass: Security
- Pattern: `SEC-005`, `SEC-007`
- Severity: Minor
- Status: Needs Documentation Recovery
- 수정 증거:
  - `spec.md:1380-1384`는 CORS가 브라우저 응답 노출 제약이며 서버 방화벽이 아니라고 정확히 설명한다.
- 남은 충돌:
  - `DESIGN_DECISIONS.md:742-745`는 여전히 “완벽히 방어”, “요청 차단”, “완전한 안전망”을 주장한다.
  - `implementation_summary.md:372-382`는 “근본적으로 차단”, “요청이 ... 거부”, “완벽히 구축”이라고 주장한다.
  - `audit_roadmap.md:527`도 “CSRF 우회 공격 완전 차단”을 완료 상태로 유지한다.
- Expected: 하위 문서도 spec의 실제 CORS 보장 범위를 따라야 한다.
- Actual: master spec은 현실화됐지만 보조 문서의 hard-boundary 과대주장이 남아 있다.
- Impact: 운영자가 CORS를 서버 측 인증/요청 거부로 오해할 수 있다.
- Suggested Fix: 과거 결정 기록을 보존하되 후속 정정 메모를 연결하고 현재형 완료 주장을 응답 읽기/preflight 제한으로 좁힌다.
- Re-audit Method: CORS/CSRF 관련 문구 전역 검색 후 hard boundary와 heuristic을 분류한다.
- Owner: Architect / Coder

## [SEC-F004] Secret 파일 내구성과 권한 실패 정책 — Re-audit #1

- Pass: Security
- Pattern: `SEC-001`, `SEC-005`
- Severity: Minor
- Status: Needs Spec Clarification
- Evidence:
  - `src/chitchat/secrets/key_store.py:163-175`는 key를 직접 기록하고 기존 key mode를 재검증하지 않는다.
  - `src/chitchat/secrets/key_store.py:155-161`은 chmod 실패를 warning으로만 처리한다.
  - key atomic 생성, fsync, 권한 실패 hard-fail 또는 정식 Accepted Risk 결정이 추가되지 않았다.
- Expected: 원 감사에서 요청한 owner·사유·재검토 조건 또는 hard-fail 정책이 필요하다.
- Actual: Phase 12 범위와 문서에서 이 finding이 누락되었다.
- Impact: 비정상 파일시스템/ACL/전원 손실 환경에서 key 노출 또는 복구 불능 가능성이 남는다.
- Suggested Fix: key atomic write/mode 검증을 구현하거나 지원 OS별 Accepted Risk를 정식 기록한다.
- Re-audit Method: permissive mode, chmod 실패, 중단 write fixture를 검증한다.
- Owner: Architect / Human

## [SEC-F005] CORS allowlist 환경변수가 보안 경계를 검증 없이 우회한다

- Pass: Security
- Pattern: `SEC-002`, `SEC-005`, `SEC-007`
- Area: runtime config, dev bypass, CORS hard boundary
- Severity: Major
- Status: Needs Fix
- Summary: CORS allowlist를 `AppSettings`로 옮기면서 `CHITCHAT_CORS_ALLOW_ORIGINS` 환경변수로 override할 수 있게 되었으나, wildcard 또는 비-local Origin을 거부하는 validator와 release fence가 없다.
- Evidence:
  - `src/chitchat/config/settings.py:27-44` — 모든 설정에 `CHITCHAT_` env prefix가 적용되고 CORS 값은 단순 `list[str]`이다.
  - `src/chitchat/api/app.py:143-148` — 검증 없이 설정값을 middleware에 적용한다.
  - `tests/test_cors.py:17-35` — default 설정만 사용하며 wildcard/외부 Origin override 거부를 검증하지 않는다.
- Expected: 로컬 무인증 API의 hard boundary라면 `*`, `null`, 외부 host, 예상하지 않은 scheme/port를 시작 단계에서 거부하거나 명시적 개발 모드 뒤로 제한해야 한다.
- Actual: 환경변수 한 줄로 기존 remediation 이전의 permissive CORS 상태를 복구할 수 있다.
- Impact: 잘못된 배포 환경 또는 로컬 설정으로 악성 웹 Origin이 무인증 API 응답을 읽을 수 있다.
- Suggested Fix: CORS Origin validator로 허용 scheme/host/port를 고정하고 wildcard를 금지한다. 확장 필요 시 인증이 활성화된 명시적 모드에서만 허용한다.
- Re-audit Method: wildcard, 외부 도메인, `null`, 잘못된 scheme 환경변수에서 `AppSettings` 또는 앱 시작이 실패하는지 테스트한다.
- Owner: Architect / Coder

## 6. Cross-Pass Conflict 재감사

## [XPF-F001] 완료된 CORS remediation과 실제 보안 경계 — Re-audit #1

- Related Findings: `DBG-F002`, `SEC-F003`, `SEC-F005`
- Severity: Major
- Status: Hold
- Conflict: 설정 source of truth는 단일화되어 Debug finding은 해소됐지만, 문서는 여전히 완전 차단을 주장하고 새 canonical 설정은 환경변수로 permissive 값이 주입될 수 있다.
- Resolution: CORS 설정 validator/release fence를 추가하고 모든 현재형 보안 문서를 실제 보장으로 정렬한다.
- Gate Impact: 보안 hard boundary가 코드와 문서에서 같은 강도로 강제되지 않아 PASS 불가.
- Required Fix Before PASS: `SEC-F003`, `SEC-F005` 해소 및 실제 앱 대상 회귀 검증.

## 7. Required Fixes Before PASS

1. `IMP-F001`: CLI와 health version을 canonical v1.1.3 source에 연결
2. `DBG-F003`: 정상 `.venv`에서 mypy/pytest를 재현하고 Phase 12 gate를 증거와 동기화
3. `SEC-F001`: 영속 lock 파일 및 multiprocessing 경쟁 테스트로 cross-process lock 보장
4. `SEC-F002`: stale secret upgrade 경로별 회귀 테스트 추가
5. `SEC-F003`: 보조 문서의 CORS 과대주장 정정
6. `SEC-F004`: key 내구성/권한 실패 정책 확정
7. `SEC-F005`: CORS 환경변수 override validator 또는 release fence 추가
8. `XPF-F001`: CORS 코드·테스트·문서 hard boundary 재정렬

## 8. Accepted Risks

표준이 요구하는 owner, 사유, 만료/재검토 조건을 갖춘 Accepted Risk는 확인되지 않았다.

## 9. Needs Spec Clarification

- POSIX chmod 실패 및 비-POSIX ACL에서 Secret 저장을 계속 허용할지 여부
- Secret key 손상/유실 시 backup 또는 재입력만 지원할지 여부
- CORS allowlist가 운영자 확장 가능한 설정인지 불변 보안 상수인지 여부

## 10. 재감사 체크리스트

- [ ] CLI/OpenAPI/health/package version 일치
- [ ] `.venv` pip, pytest, mypy 정상 설치
- [ ] `ruff check .`, `mypy src/chitchat`, `pytest -q` 전체 통과
- [ ] Phase 12 검증 체크박스와 완료 판정 동기화
- [ ] multiprocessing Secret lock 경쟁 테스트 통과
- [ ] stale secret 서비스/API 경로 회귀 테스트 통과
- [ ] CORS wildcard/외부 Origin override 시작 거부 테스트 통과
- [ ] CORS 관련 문서 hard-boundary 표현 전역 정합성 확인
- [ ] Secret key atomic write, mode, chmod 실패 정책 검증
- [ ] `git diff --check` 정리

## 11. Final Decision

**HOLD**

3개 원 finding은 해소되었지만 Major finding이 남아 있고 신규 CORS configuration bypass가 발견되었다. 또한 전체 pytest/mypy가 실행되지 않아 Phase 12 완료 주장을 재현할 수 없다. 코드 변경 없이 본 보고서만 생성하였다.
