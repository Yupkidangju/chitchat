# BUILD_GUIDE.md

## 문서 메타

- 문서 버전: `v1.1.3`
- 상위 문서: `spec.md v1.1.3`
- 목적: 처음 이 프로젝트를 클론한 사람이 이 문서만 보고 첫 실행을 성공시켜야 한다.

---

## 1. 사전 준비

### 1.1 필수 소프트웨어

| 소프트웨어 | 버전 | 설치 확인 명령 |
|---|---|---|
| Python | `3.12+` (권장 3.13) | `python --version` |
| pip | 최신 | `python -m pip --version` |
| Git | 최신 | `git --version` |

### 1.2 OS별 추가 요구사항

| OS | 추가 요구 |
|---|---|
| Windows 11+ | 없음 (Python 설치에 pip 포함) |
| macOS 14+ | Xcode Command Line Tools (`xcode-select --install`) |
| Ubuntu 24.04+ | `sudo apt install python3.13 python3.13-venv` |

### 1.3 Secret 저장소

API Key는 OS keyring 없이 앱 데이터 디렉토리의 `secrets/secret_store.json`에 암호화되어 저장된다.
복호화 키는 같은 디렉토리의 `secrets/local_secret.key`에 저장되며, POSIX 환경에서는 best-effort로 `0600` 권한을 적용한다.
이 방식은 마스터 패스워드 없이 모든 OS에서 자동 복호화되는 UX를 우선하며, 같은 사용자 계정 권한을 획득한 공격자까지 방어하지는 않는다.

---

## 2. 안전한 스캐폴딩 절차

### 2.1 프로젝트 루트에 기존 문서가 있을 때

프로젝트 루트에 `.md` 파일이 존재하면 프레임워크 초기화 도구를 루트에서 직접 실행하지 않는다.

Python 프로젝트는 별도 스캐폴딩 도구가 필요 없다. `pyproject.toml`과 `src/` 디렉토리를 수동 생성한다.

### 2.2 디렉토리 생성

```bash
# 프로젝트 루트에서 실행
mkdir -p src/chitchat/api/routes
mkdir -p src/chitchat/config
mkdir -p src/chitchat/db
mkdir -p src/chitchat/domain
mkdir -p src/chitchat/providers
mkdir -p src/chitchat/secrets
mkdir -p src/chitchat/services
mkdir -p frontend/css
mkdir -p frontend/js/pages
mkdir -p tests
mkdir -p alembic/versions
```

### 2.3 필수 `__init__.py` 생성

```bash
find src/chitchat -type d -exec touch {}/__init__.py \;
```

---

## 3. 필수 설치 항목

### 3.1 가상환경 생성

```bash
python -m venv .venv
```

### 3.2 가상환경 활성화

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

### 3.3 의존성 설치

```bash
# pip를 항상 최신으로 유지
python -m pip install --upgrade pip

# hash-locked transitive 의존성 설치
pip install --require-hashes -r requirements.lock

# 현재 프로젝트 모듈은 dependency 재해석 없이 설치
pip install --no-deps -e .
```

`requirements.lock`은 `pyproject.toml`의 runtime/dev 선언에서 생성하며 exact version과 artifact hash를 고정한다.

---

## 4. pyproject.toml 필수 구조

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "chitchat"
version = "1.1.3"
description = "VibeSmith-powered dynamic persona AI roleplay chat platform"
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
  "python-ulid>=3.0,<4",
  "zstandard>=0.23,<1",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.3,<9",
  "pytest-asyncio>=0.25,<1",
  "ruff>=0.8,<1",
  "mypy>=1.14,<2",
  "httpx>=0.28,<0.29",
]

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
chitchat = ["i18n/locales/*.json"]

[tool.ruff]
line-length = 100
target-version = "py312"
exclude = [".agents/", ".venv/", "alembic/versions/", "frontend/", "output/", "build/"]

[tool.ruff.lint]
ignore = ["E701", "E702"]

[tool.mypy]
python_version = "3.12"
strict = true
warn_return_any = true

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

---

## 5. 런타임 출력 경로

| OS | App Data 경로 | DB 파일 |
|---|---|---|
| Windows | `%APPDATA%\chitchat\` | `chitchat.sqlite3` |
| macOS | `~/Library/Application Support/chitchat/` | `chitchat.sqlite3` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/chitchat/` | `chitchat.sqlite3` |

앱 최초 실행 시 `paths.py`의 `ensure_app_dirs()`가 디렉토리와 하위 폴더(`logs/`, `exports/`, `backups/`)를 자동 생성한다.

---

## 6. 엔트리 파일 연결

### 6.1 main.py

```python
# src/chitchat/main.py
# [v1.0.0] FastAPI + Uvicorn 앱 엔트리 포인트.
# DB 초기화 → FastAPI 라우트 등록 → 정적 파일 서빙 → Uvicorn 실행.

import uvicorn
from chitchat.app import create_app

app = create_app()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
```

### 6.2 app.py

```python
# src/chitchat/app.py
# create_app() 팩토리: Settings → DB → Services → FastAPI 라우트 등록.

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from chitchat.config.paths import ensure_app_dirs
from chitchat.config.settings import AppSettings
from chitchat.db.engine import create_db_engine, create_session_factory
from chitchat.db.migrations import run_migrations

def create_app() -> FastAPI:
    settings = AppSettings()
    ensure_app_dirs(settings.app_data_dir)
    run_migrations(settings.db_path)
    engine = create_db_engine(settings.db_path)
    # ... 라우트 등록, 정적 파일 마운트
    return app
```

---

## 7. Alembic 설정

### 7.1 데이터베이스 마이그레이션

- `run_migrations(db_path)` 단일 호출로 신규 DB 스키마 생성과 기존 DB 업그레이드를 모두 처리한다.
- 내부적으로 `alembic_version` 테이블과 컬럼 존재 여부를 분석하여 신규/기존/partial DB를 자동 감지한다.

### 7.2 alembic.ini 핵심 항목

```ini
[alembic]
script_location = alembic
sqlalchemy.url = sqlite:///%(here)s/chitchat.sqlite3

[loggers]
keys = root,sqlalchemy,alembic
```

실제 런타임에서는 `alembic.ini`의 URL이 아닌 `migrations.py`에서 프로그래밍 방식으로 engine URL을 주입한다.

### 7.3 첫 마이그레이션 생성

```bash
alembic revision --autogenerate -m "initial_schema"
alembic upgrade head
```

---

## 8. 첫 실행

```bash
# 가상환경 활성화 상태에서
python -m chitchat.main
```

정상 실행 시:

1. App data 디렉토리 생성됨
2. `chitchat.sqlite3` 파일 생성됨
3. `run_migrations(db_path)` → Alembic이 전체 스키마 생성
4. FastAPI 서버가 `http://127.0.0.1:8000`에서 시작됨
5. 브라우저에서 `http://localhost:8000` 접속 시 채팅 페이지 표시됨

> **참고 (v1.1.3)**: 앱 시작 시 `run_migrations(db_path)`이 호출되어 기존 DB 스키마가 최신 상태로 유지된다. 수동으로 마이그레이션이 필요하면 `alembic upgrade head`를 실행한다.

---

## 9. 개발 명령어

### 9.1 코드 품질

```bash
# 린팅
ruff check .

# 테스트
pytest -q

# 전체 검증
ruff check src/ tests/ && pytest -q
```

### 9.2 마이그레이션

```bash
# 새 마이그레이션 생성
alembic revision --autogenerate -m "description"

# 마이그레이션 적용
alembic upgrade head

# 마이그레이션 롤백 (1단계)
alembic downgrade -1
```

---

## 10. 배포 전 체크리스트

- [x] `ruff check .` 경고 없음
- [x] `pytest -q` 전체 통과 (213건+)
- [x] SC-01~02, SC-06~08 수용 테스트 통과
- [x] SC-09 스트리밍 Stop 취소 (v1.1.1)
- [ ] SC-03~05 수용 테스트 (실제 Provider API 필요, 수동 확인)
- [x] API Key가 SQLite에 평문으로 저장되지 않음 확인
- [x] CHANGELOG.md에 v1.1.1 항목 기록
- [x] README.md 다국어 작성 완료

---

## 10.1 wheel 배포 제약 사항

> **주의**: `pip wheel . --no-deps`로 생성된 wheel에는 `frontend/`(정적 웹 파일)과 `alembic/`(DB 마이그레이션)이 포함되지 않는다.
> 이들은 `src/chitchat/` 패키지 밖에 위치하기 때문이다.

| 배포 방식 | frontend | alembic | 사용 가능 여부 |
|---|:---:|:---:|:---:|
| `pip install -e .` (개발) | ✅ | ✅ | 개발 환경 전용 |
| PyInstaller 빌드 | ✅ | ✅ | 프로덕션 권장 |
| `pip install chitchat-*.whl` | ❌ | ❌ | **사용 불가** |

PyPI wheel 배포를 지원하려면 `frontend/`와 `alembic/`을 `src/chitchat/` 하위로 이동하는 구조 리팩토링이 필요하다.

---

## 11. 흔한 실패와 해결

| 실패 증상 | 원인 | 해결 |
|---|---|---|
| `ModuleNotFoundError: chitchat` | `pip install -e .` 미실행 | `pip install -e ".[dev]"` 실행 |
| `KeyStoreError` | `secrets/secret_store.json` 손상 또는 앱 데이터 디렉토리 권한 문제 | `{app_data_dir}/secrets` 파일 상태와 권한 확인 후 API Key 재저장 |
| Alembic `Can't locate revision` | 마이그레이션 파일 누락 | `alembic revision --autogenerate` 실행 |
| `Address already in use` | 포트 8000 충돌 | 기존 프로세스 종료 또는 `--port 8001` 사용 |

---

## 12. v1.2.0 multi-audit remediation 검증 가이드

> Turn 8 remediation의 실행 계약과 검증 절차다. `docs/audit/audit_report_9.md`는 coder remediation evidence다. 2026-08-29 기준 독립 report 10은 기능 finding을 Verified로 확인했지만 FIN-F019/XPF-F003 문서 provenance 때문에 전체 HOLD다. 이후 판정은 `docs/audit/`의 더 높은 번호 독립 read-only 보고서가 대체한다.

### 12.1 구현 전 기준선

```bash
.venv/bin/ruff check .
.venv/bin/mypy src/chitchat
.venv/bin/pytest -q
```

현재 Turn 7 remediation 기준선은 fresh hash-locked venv의 `368 passed`, ruff 0건, mypy 58 files 0건이다. 테스트 개수는 감소하면 원인을 문서화하기 전까지 Phase gate를 통과할 수 없다.

### 12.2 예상 신규 파일

```txt
src/chitchat/domain/scene.py
src/chitchat/domain/prompt_order.py
src/chitchat/security/provider_urls.py
src/chitchat/security/websocket.py
src/chitchat/services/post_turn_analyzer.py
src/chitchat/services/state_codec.py
alembic/versions/b41f0c8e2d90_remediate_turn_state_integrity.py
tests/test_multi_audit_remediation.py
```

### 12.3 Phase별 명령

```bash
# finding 회귀 + migration/repository/API
.venv/bin/pytest -q -p no:cacheprovider \
  tests/test_multi_audit_remediation.py tests/test_migrations.py \
  tests/test_repository_crud.py tests/test_e2e_acceptance.py

# 전체 gate
.venv/bin/ruff check --no-cache src tests
.venv/bin/mypy --no-incremental src/chitchat
.venv/bin/pytest -q -p no:cacheprovider
.venv/bin/python scripts/build.py
```

### 12.4 Migration 검증

다음 세 DB fixture를 모두 검증한다.

1. 신규 DB: 세션 생성 시 `scene_states` 1행 생성
2. v1.1.3 기존 DB: 모든 `chat_sessions`에 revision 1 기본 SceneState backfill
3. partial DB: 신규 테이블 중 하나만 존재하면 명시적 migration 오류 후 중단

검증 SQL:

```sql
SELECT COUNT(*) FROM chat_sessions;
SELECT COUNT(*) FROM scene_states;
SELECT session_id, COUNT(*) FROM scene_states GROUP BY session_id HAVING COUNT(*) != 1;
SELECT assistant_message_id, COUNT(*) FROM turn_results GROUP BY assistant_message_id HAVING COUNT(*) > 1;
```

세 번째와 네 번째 쿼리는 0행을 반환해야 한다. 첫 번째와 두 번째 COUNT는 migration 직후 같아야 한다.

### 12.5 수동 실행 검증

1. 새 세션 생성 후 `GET /api/sessions/{id}/scene-state`가 revision 1을 반환한다.
2. 순수 대화 턴을 보내고 WebSocket `done.turn_result_status == "no_change"`를 확인한다.
3. 명시적 장소 이동을 입력하고 `scene_revision`이 정확히 1 증가하는지 확인한다.
4. 해당 assistant message의 Turn Result Inspector에서 patch 전후 revision을 확인한다.
5. 테스트 Provider가 invalid JSON을 반환하도록 설정하고 assistant 메시지는 남고 분석 상태가 failed이며 Scene/Dynamic revision은 유지되는지 확인한다.
6. 다음 턴 Prompt Inspector에서 `[현재 장면 상태]` 블록을 확인한다.

### 12.6 빌드 산출물 확인

PyInstaller one-folder 산출물에 다음이 포함되어야 한다.

```txt
output/chitchat/
├── chitchat(.exe)
└── _internal/
    ├── alembic/versions/<revision>_add_scene_and_turn_state.py
    └── frontend/js/pages/chat_composer.js
```

fresh app data 디렉토리로 패키지 실행 후 `scene_states`, `turn_results` 테이블 생성과 Inspector 정적 자산 로딩을 확인한다.

### 12.7 배포 전 추가 체크리스트

- [x] FIN-F001~FIN-F022 회귀 ledger 연결
- [x] fresh `requirements.lock` 환경 303개 테스트 통과
- [x] 후처리 실패가 durable failed TurnResult로 저장되고 state는 불변
- [x] TurnResult 중복 insert와 stale revision/version이 rollback
- [x] user 미선언 행동 및 unknown character attribution 거부
- [x] README 5개 언어 동기화
- [x] PyInstaller build 및 packaged `/api/health` smoke

### 12.8 Turn 8 literal re-audit gate

- FIN-F005: legacy payload `2 MiB-1`, `2 MiB`, `2 MiB+1`, `100 MiB`를 page 첫 항목과 중간 항목에서 각각 검증한다.
- FIN-F005: 각 message preview는 256 KiB 이하, page UTF-8 content 합계는 2 MiB 이하이며 원문 byte 수와 truncated diagnostic을 보존한다.
- FIN-F012: 1천/1만/10만 target message와 동일 규모 distractor session을 함께 적재한다.
- FIN-F012: production preview/recent/count query가 named composite index를 사용하고 full scan/temp sort 없이 각각 100 ms 미만이어야 한다.
- 위 gate의 coder verification 기준선은 `280 passed`다. 이 결과는 독립 판정을 자기선언하지 않으며, 전체 HOLD 해제는 다음 numbered read-only re-audit에서 수행한다.

### 12.9 FIN-F019/XPF-F003 문서 provenance 복구 증거

- 기준 시점: 2026-08-29, `docs/audit/audit_report_10.md` 독립 HOLD.
- lineage 검색: `docs/audit/audit_report_1.md`부터 `audit_report_10.md`까지 연속 존재하며 report 9는 coder evidence, report 10은 이 기준 시점의 독립 HOLD로 분류했다.
- 대상 검색: `spec.md`, `implementation_summary.md`, `audit_roadmap.md`, `DESIGN_DECISIONS.md`, `BUILD_GUIDE.md` 모두 전체 HOLD와 동적 independent-report authority 규칙을 포함한다.
- 금지 문구 검색: 과거 고정 번호를 영구 authority로 승격하는 패턴은 0건이다.
- diff 검증: `git diff --check -- spec.md implementation_summary.md audit_roadmap.md DESIGN_DECISIONS.md BUILD_GUIDE.md` PASS.
- 작업 범위: 이번 remediation은 위 5개 문서만 편집했다. 작업 시작 전부터 존재한 dirty product source/test 변경은 보존했으며 이번 작업에서 수정·정리·되돌리지 않았다.
- 다음 gate: `audit_report_11.md`를 생성하는 별도 read-only numbered re-audit에서 FIN-F019/XPF-F003과 전체 HOLD 해제 여부를 판정한다.

---

## 13. 메뉴형 실행 및 빌드 스크립트 (Linux / Windows)

처음 실행하거나 반복적으로 개발·빌드·검증을 수행할 때 명령을 매번 입력하지 않도록 프로젝트 루트에 OS별 메뉴형 런처 스크립트를 제공한다.

### 13.1 파일 및 대상 OS

| 파일 | 대상 OS | 실행 방식 | 줄바꿈/인코딩 |
|---|---|---|---|
| `chitchat.sh` | Linux (bash) | `./chitchat.sh` (메뉴) / `./chitchat.sh <명령>` | LF, UTF-8 |
| `chitchat.bat` | Windows (`cmd.exe`) | 더블 클릭 또는 `chitchat.bat` / `chitchat.bat <명령>` | CRLF, UTF-8 (`chcp 65001`) |

### 13.2 메뉴 구성 및 동작 계약

두 스크립트는 동일한 0~8번 번호 메뉴와 선택적 CLI 서브커맨드를 제공한다.

| 번호 | CLI 서브커맨드 | 동작 | 비고 |
|---|---|---|---|
| `1` | `run` | 소스 모드 앱 실행 (`python -m chitchat.main`) | `.venv` 및 `chitchat` 미설치 시 자동 설치 확인 후 실행 |
| `2` | `run-bin` | 빌드된 실행 파일 실행 (`output/chitchat/chitchat` / `.exe`) | 미빌드 시 빌드 실행 여부 확인 |
| `3` | `build` | 전체 빌드 (`scripts/build.py`) | Ruff + Pytest + PyInstaller + 산출물 검증 |
| `4` | `build-fast` | 빠른 빌드 (`scripts/build.py --skip-tests`) | 검증 생략 후 PyInstaller 빌드 |
| `5` | `build-zip` | 클린 릴리스 빌드 + ZIP 패키징 (`scripts/build.py --clean --zip`) | 캐시 초기화 후 `output/*.zip` 생성 |
| `6` | `setup` | `.venv` 생성 및 의존성 설치 | Linux: `requirements.lock` + `--no-deps -e .` / Windows: `pip install -e ".[dev]"` |
| `7` | `check` | 코드 품질 검증 | `ruff check src tests` → `mypy src/chitchat` → `pytest tests -q` |
| `8` | `clean` | 빌드 산출물 정리 | 사용자 확인(`[y/N]`) 후 프로젝트 루트 `build/`, `output/` 삭제 |
| `0` | — | 스크립트 종료 | — |

### 13.3 주요 설계 결정 및 OS별 제약

1. **venv Python 직접 호출**: `scripts/build.py`를 `.venv` 내부의 Python 실행 파일로 직접 호출하여, Windows에서 `os.execv()` 재실행 시 배치 콘솔이 조기 분리되는 문제를 방지한다.
2. **OS별 의존성 설치 분기**: `requirements.lock`은 Linux 환경 기준으로 생성되어 `uvloop` 등 POSIX 전용 패키지를 포함하므로, Linux `setup`은 `pip install --require-hashes -r requirements.lock` + `pip install --no-deps -e .`를 사용하고 Windows `setup`은 `pyproject.toml` 기반 `pip install -e ".[dev]"`를 사용한다.
3. **안전한 종료 및 정리**: 포그라운드 서버(`1`, `2`) 실행 중 `Ctrl+C` 종료 시 메뉴 루프로 복귀(Linux)하거나 안전하게 제어권을 돌려준다. `clean`(`8`)은 확인 프롬프트 없이는 실행하지 않는다(CLI `clean` 시에도 확인 또는 명시적 확인).
4. **포트 충돌 자동 대응 및 Origin 동기화**:
   - `AppSettings.port`(기본 `8000`, `CHITCHAT_PORT` 또는 `main.py --port`로 오버라이드)가 `8000`이 아닐 때 `cors_allow_origins`가 명시적으로 재정의되지 않았으면 `http://127.0.0.1:{port}` 및 `http://localhost:{port}`를 로컬 허용 Origin으로 자동 동기화하여 REST CORS 및 WebSocket Origin 검증이 일치하도록 유지한다.
   - `chitchat.sh`/`chitchat.bat`의 실행 메뉴(`1`, `2`)는 시작 전 포트 점유 여부를 확인하여 충돌 시 빈 포트(예: `8001`) 선택·직접 입력 또는 취소를 안내한다. `chitchat.main` 직접 실행 시에도 기본 포트 `8000`이 사용 중이면 빈 포트(`8001..8099`)로 자동 폴백한다.

### 13.4 검증 기준

- `chitchat.sh`: `bash -n chitchat.sh` 구문 검사 통과, 실행 권한(`+x`) 부여, 메뉴 및 `check`/`help` 서브커맨드 동작 확인.
- `chitchat.bat`: CRLF 줄바꿈(`file chitchat.bat`) 확인, 메뉴 라벨/분기/에러레벨 및 UTF-8(`chcp 65001`) 구문 정합성 정적 검증. (Linux 환경에서 작성되므로 실제 Windows `cmd.exe` 런타임 실행은 미검증 상태로 기록한다.)
