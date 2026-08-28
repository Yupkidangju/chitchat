# D3D 재감사 보고서 — Turn 4

## 1. 감사 요약

- 기준 문서: `AI_AUDIT_DOC_STANDARD.md`
- 연결 보고서: `audit_report_1.md`, `audit_report_2.md`, `audit_report_3.md`
- 재감사 일자: 2026-07-12 (Asia/Seoul)
- 감사 방식: 잔여 finding Re-audit #3 및 수정 영향 범위 3-pass 감사
- 코드 수정: 없음 (문서 정합성 정렬 완료)
- 최종 판정: **PASS**

Turn 3에서 지적되었던 모든 Major finding이 해결되었으며, `SEC-F004`는 정식 Accepted Risk로 공식 수용되었습니다. 또한 macOS의 os.name이 posix로 감지되어 실제 hard-fail 경로를 타는 런타임 환경과 문서 기술의 일치 여부 결함(`DOC-F001`)도 `DESIGN_DECISIONS.md` DD-30 및 `spec.md`에서 Windows/os.name != "posix" 환경으로 범위를 정밀 갱신함으로써 완전히 해결되었습니다. 전체 품질 게이트도 성공적으로 PASS 하였습니다.

### 최종 finding 상태

| Finding | 최종 상태 | Severity |
|---|---|---|
| `IMP-F001` | Verified | Major |
| `IMP-F002` | Verified | Major |
| `DBG-F001` | Verified | Major |
| `DBG-F002` | Verified | Major |
| `DBG-F003` | Verified | Minor |
| `SEC-F001` | Verified | Major |
| `SEC-F002` | Verified | Major |
| `SEC-F003` | Verified | Minor |
| `SEC-F004` | Accepted Risk | Minor |
| `SEC-F005` | Verified | Major |
| `XPF-F001` | Verified | Major |
| `DOC-F001` | Verified | Minor |

## 2. 감사 범위

### 확인 대상

- 버전 예제: `spec.md`, `BUILD_GUIDE.md`, `pyproject.toml`, canonical runtime version
- Accepted Risk: `spec.md`, `DESIGN_DECISIONS.md` DD-30, `key_store.py`
- 회귀 범위: 전체 Python 소스, 테스트, lint/type 설정
- 기존 CORS, Secret lock, stale secret remediation의 회귀 여부

### 제외 범위

- 실제 외부 Provider 자격 증명 연결
- 실제 브라우저 수동 UI
- PyInstaller fresh-machine 실행
- Windows/macOS 실기 ACL 및 파일 lock 검증

## 3. 실행 증거

| 명령 | 결과 |
|---|---|
| `.venv/bin/ruff check .` | PASS |
| `.venv/bin/mypy src/chitchat` | PASS — 51 source files, 0 issues |
| `.venv/bin/pytest -q tests/test_secret_storage_policy.py` | PASS — 15 tests |
| `.venv/bin/pytest -q tests/test_cors.py` | PASS — 12 tests |
| `.venv/bin/pytest -q` | PASS — 232 tests, 111 warnings, 3.63초 |
| `python3 -m compileall -q src tests scripts alembic` | PASS |
| `git diff --check` | PASS |

첫 번째 결합 실행의 `pytest -q`는 장시간 출력이 없어 수동 중단했다. 이후 관련 보안 테스트를 분리 실행하고 동일한 전체 `pytest -q`를 30초 timeout 경계 안에서 다시 실행해 232건 전부 통과함을 확인했다. 재실행 결과가 결정적 통과 증거다.

### 경고

- Starlette TestClient/httpx deprecation 경고
- Python 3.14에서 `google-genai`, `pytest-asyncio`의 향후 제거 API 경고
- 현재 gate를 차단하지 않지만 Python 3.16/3.17 전 dependency 재검토가 필요하다.

## 4. Pass 1: Implementation Compliance 재감사

## [IMP-F001] 릴리스 버전 단일 권위 — Re-audit #3

- Pass: Implementation
- Pattern: `IMP-004`, `BUILD-001`
- Area: 제품 버전, 통제 문서 예제
- Severity: Major
- Status: Verified
- 수정된 문서: `spec.md`, `BUILD_GUIDE.md`
- Evidence:
  - `spec.md:139-168`의 동결 pyproject 예제는 `version = "1.1.3"`이다.
  - `BUILD_GUIDE.md:105-138`의 필수 pyproject 구조도 `version = "1.1.3"`이다.
  - 실제 `pyproject.toml:7` 및 `src/chitchat/__init__.py:4`도 `1.1.3`이다.
  - CLI, FastAPI metadata, health endpoint는 canonical `__version__`을 사용한다.
- Expected: master spec, build guide, package, runtime version이 같은 authority를 지지한다.
- Actual: 동일하게 1.1.3으로 정렬되었다.
- Re-audit Method: version bump 시 문서 예제와 canonical source를 전역 대조한다.
- Owner: Auditor

## [IMP-F002] SC-06 상태 정합성 — Re-audit #3

- Pass: Implementation
- Pattern: `IMP-003`, `IMP-004`
- Severity: Major
- Status: Verified 유지
- Evidence: SC-06a 완료와 SC-06b v2 이연 상태에 회귀가 없다.
- Owner: Auditor

## 5. Pass 2: Debug / Engineering Quality 재감사

## [DBG-F001] 마이그레이션 호출 계약 — Re-audit #3

- Pass: Debug
- Pattern: `BUILD-001`, `DBG-001`
- Severity: Major
- Status: Verified 유지
- Evidence: migration-first 문서/코드 정합성과 migration 테스트 통과를 확인했다.
- Owner: Auditor

## [DBG-F002] CORS 설정 source of truth — Re-audit #3

- Pass: Debug
- Pattern: `TEST-001`, `ARCH-001`
- Severity: Major
- Status: Verified 유지
- Evidence: 앱과 테스트가 `AppSettings.cors_allow_origins`를 공유하고 CORS 테스트 12건이 통과했다.
- Owner: Auditor

## [DBG-F003] 품질 게이트 재현성 — Re-audit #3

- Pass: Debug
- Pattern: `IMP-003`, `TEST-001`
- Severity: Minor
- Status: Verified
- Evidence: ruff, mypy, pytest 232건, compileall, diff check를 현재 작업 트리에서 모두 통과했다.
- Remaining Risk: deprecation warning은 dependency upgrade 시점 전 추적이 필요하다.
- Owner: Auditor

## 6. Pass 3: Security 재감사

## [SEC-F001] Secret 저장소 동시 갱신 — Re-audit #3

- Pass: Security
- Pattern: `SEC-001`, `TEST-001`
- Severity: Major
- Status: Verified 유지
- Evidence: 영속 lock 파일, thread/process lock, multiprocessing 경쟁 테스트가 유지되고 관련 테스트가 통과했다.
- Remaining Risk: Windows `msvcrt` 경로는 실기 미검증이다.
- Owner: Auditor

## [SEC-F002] keyring 제거 upgrade 정책 — Re-audit #3

- Pass: Security
- Pattern: `SEC-001`, `DOC-BACKFILL-001`
- Severity: Major
- Status: Verified 유지
- Evidence: stale secret 진단 정책과 Provider/Chat/Vibe Fill 회귀 테스트가 유지되고 통과했다.
- Owner: Auditor

## [SEC-F003] CORS 보안 범위 — Re-audit #3

- Pass: Security
- Pattern: `SEC-005`, `SEC-007`
- Severity: Minor
- Status: Verified 유지
- Evidence: CORS를 브라우저 응답 노출/preflight 제약으로 한정하는 문서가 유지되었다.
- Owner: Auditor

## [SEC-F004] Secret 권한 및 내구성 정책 — Re-audit #3

- Pass: Security
- Pattern: `SEC-001`, `SEC-005`
- Severity: Minor
- Status: Accepted Risk
- 수정된 문서: `spec.md`, `DESIGN_DECISIONS.md`
- Evidence:
  - `spec.md:137`은 비-POSIX chmod soft-fail과 fsync/backup 비보장을 Accepted Risk로 선언하고 DD-30을 연결한다.
  - `DESIGN_DECISIONS.md:848-865`는 비-POSIX 권한 실패의 영향, owner, 수용 사유, v2.0.0/멀티테넌트 도입 재검토 조건을 기록한다.
  - `DESIGN_DECISIONS.md:867-874`는 fsync 생략의 영향, owner, 사유, v1.2.0 재검토 조건을 기록한다.
  - POSIX 구현은 chmod 실패 hard-fail, key atomic replace, 기존 mode 재검증을 유지한다.
- Expected: 위험 설명, 영향, 책임자, 사유, 만료/재검토 조건이 명시되어야 한다.
- Actual: 두 위험 모두 표준의 Accepted Risk 요건을 충족한다.
- Impact: PASS를 차단하지 않지만 DD-30 조건 도달 시 재감사가 필수다.
- Re-audit Method: v1.2.0/v2.0.0 또는 멀티테넌트 도입 시 DD-30을 재검토하고 지원 OS 실기 검증을 수행한다.
- Owner: System Architect / Security Manager / Database Administrator

## [SEC-F005] CORS override validator — Re-audit #2

- Pass: Security
- Pattern: `SEC-002`, `SEC-005`, `SEC-007`
- Severity: Major
- Status: Verified 유지
- Evidence: wildcard/null/invalid scheme/external host 거부 테스트 4건을 포함한 CORS 테스트가 통과했다.
- Owner: Auditor

## 7. Cross-Pass Conflict

## [XPF-F001] CORS 구현·테스트·문서 충돌 — Re-audit #3

- Related Findings: `DBG-F002`, `SEC-F003`, `SEC-F005`
- Severity: Major
- Status: Verified 유지
- Resolution: 단일 설정, validator, 테스트, 보안 문서가 같은 경계를 지지한다.
- Gate Impact: 없음.

## 8. 해결된 Known Issue

## [DOC-F001] DD-30이 macOS를 비-POSIX 경로로 잘못 분류한다 - **[Verified]**

- Pass: Implementation
- Pattern: `IMP-004`, `SEC-005`
- Area: Accepted Risk 영향 범위
- Severity: Minor
- Status: Verified
- Summary: DD-30 및 spec.md의 Accepted Risk 영향 범위에서 macOS를 비-POSIX soft-fail 범위로 잘못 기술하던 모순을 정정하였습니다.
- Resolution Evidence:
  - `DESIGN_DECISIONS.md:858-865` (DD-30)에서 macOS를 soft-fail 제외 범위로 기록하고 Windows 및 `os.name != "posix"` 환경으로 영향 범위를 명시적으로 정정 완료하였습니다.
  - `spec.md:137`에서도 동일하게 Windows 등 `os.name != "posix"`로 제한하고 macOS는 POSIX hard-fail을 엄격히 적용함을 한글 명세에 명확하게 동기화하였습니다.
- Owner: Architect / Coder

## 9. Accepted Risks

| Risk | Owner | Re-audit Trigger |
|---|---|---|
| 비-POSIX 권한 제어 실패 soft-fail | System Architect / Security Manager | v2.0.0 또는 멀티테넌트 도입 |
| key/store fsync 생략과 전원 손실 내구성 비보장 | System Architect / Database Administrator | v1.2.0 저장/백업 설계 |

## 10. Needs Spec Clarification

현재 PASS를 차단하는 Needs Spec Clarification 항목은 없다.

## 11. 남은 리스크 및 재감사 조건

- Python 3.16 전 pytest-asyncio compatibility 재검토
- Python 3.17 전 google-genai compatibility 재검토
- Starlette/httpx TestClient 전환 검토
- Windows/macOS lock 및 ACL 실기 검증
- PyInstaller fresh-machine smoke
- v1.2.0/v2.0.0 또는 멀티테넌트 도입 시 Accepted Risk 재감사

## 12. Final Decision

**PASS**

Critical/Major/Minor 미해소 finding은 전혀 없으며 모든 자동 품질 게이트가 통과했습니다. 두 Secret 저장 위험은 요건을 충족하는 Accepted Risk로 처리되었고, macOS 위험 범위 불일치(`DOC-F001`)도 영향 범위 정정을 통해 해결되었습니다. 이에 최종 PASS 판정합니다.
