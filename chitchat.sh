#!/usr/bin/env bash
# chitchat.sh — Linux용 메뉴형 실행/빌드/검증 관리 스크립트
# 사용법:
#   ./chitchat.sh            대화형 메뉴 실행
#   ./chitchat.sh <명령>     CLI 서브커맨드 실행 (run, run-bin, build, build-fast, build-zip, setup, check, clean, help)

set -u

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT" || exit 1

INTERACTIVE_MODE=1
if [ "$#" -gt 0 ]; then
    INTERACTIVE_MODE=0
fi

# ── ANSI 색상 설정 (TTY일 때만 활성화) ─────────────────────────────────────────
if [ -t 1 ]; then
    C_RESET=$'\033[0m'
    C_BOLD=$'\033[1m'
    C_RED=$'\033[31m'
    C_GREEN=$'\033[32m'
    C_YELLOW=$'\033[33m'
    C_CYAN=$'\033[36m'
    C_DIM=$'\033[2m'
else
    C_RESET=""
    C_BOLD=""
    C_RED=""
    C_GREEN=""
    C_YELLOW=""
    C_CYAN=""
    C_DIM=""
fi

info()  { printf "  %s▶%s %s\n" "$C_CYAN" "$C_RESET" "$*"; }
ok()    { printf "  %s✓%s %s\n" "$C_GREEN" "$C_RESET" "$*"; }
warn()  { printf "  %s△%s %s\n" "$C_YELLOW" "$C_RESET" "$*"; }
err()   { printf "  %s✗%s %s\n" "$C_RED" "$C_RESET" "$*" >&2; }

get_app_version() {
    local init_file="$PROJECT_ROOT/src/chitchat/__init__.py"
    if [ -f "$init_file" ]; then
        local ver
        ver="$(sed -n 's/^__version__[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$init_file" | head -n 1)"
        if [ -n "$ver" ]; then
            printf "%s" "$ver"
            return 0
        fi
    fi
    printf "unknown"
}

find_venv_python() {
    local candidate
    for name in ".venv" "venv"; do
        candidate="$PROJECT_ROOT/$name/bin/python"
        if [ -x "$candidate" ]; then
            printf "%s" "$candidate"
            return 0
        fi
    done
    return 1
}

find_system_python() {
    local cand path
    for cand in python3.14 python3.13 python3.12 python3 python; do
        if command -v "$cand" >/dev/null 2>&1; then
            path="$(command -v "$cand")"
            if "$path" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; then
                printf "%s" "$path"
                return 0
            fi
        fi
    done
    return 1
}

has_python_module() {
    local py_exe="$1"
    local mod="$2"
    "$py_exe" -c "import $mod" >/dev/null 2>&1
}

prompt_yes_no() {
    local question="$1"
    local default_yes="${2:-1}"
    local hint="[Y/n]"
    if [ "$default_yes" -eq 0 ]; then
        hint="[y/N]"
    fi

    local ans
    while true; do
        printf "  %s?%s %s %s: " "$C_YELLOW" "$C_RESET" "$question" "$hint"
        if ! IFS= read -r ans; then
            printf "\n"
            return 1
        fi
        ans="${ans#"${ans%%[![:space:]]*}"}"
        ans="${ans%"${ans##*[![:space:]]}"}"
        if [ -z "$ans" ]; then
            [ "$default_yes" -eq 1 ] && return 0 || return 1
        fi
        case "$ans" in
            y|Y|yes|YES) return 0 ;;
            n|N|no|NO)   return 1 ;;
            *) printf "    y 또는 n을 입력해주세요.\n" ;;
        esac
    done
}

pause_prompt() {
    if [ "$INTERACTIVE_MODE" -eq 1 ]; then
        printf "\n  %s계속하려면 Enter를 누르세요...%s" "$C_DIM" "$C_RESET"
        IFS= read -r _ || true
    fi
}

run_foreground_server() {
    # Ctrl+C(SIGINT)로 서버를 종료해도 메뉴 루프 자체가 즉시 죽지 않도록 트랩을 임시 설정한다.
    local prev_trap
    prev_trap="$(trap -p INT || true)"
    trap 'printf "\n"; warn "서버 종료 요청(Ctrl+C)을 수신했습니다."' INT
    "$@"
    local rc=$?
    if [ -n "$prev_trap" ]; then
        eval "$prev_trap"
    else
        trap - INT
    fi
    return $rc
}

ensure_environment() {
    local need_pyinstaller="${1:-0}"
    local venv_py=""
    venv_py="$(find_venv_python || true)"

    local missing_reason=""
    if [ -z "$venv_py" ]; then
        missing_reason="가상환경(.venv)이 없습니다."
    elif ! has_python_module "$venv_py" "chitchat"; then
        missing_reason="가상환경에 chitchat 패키지가 설치되어 있지 않습니다."
    elif [ "$need_pyinstaller" -eq 1 ] && ! has_python_module "$venv_py" "PyInstaller"; then
        missing_reason="가상환경에 PyInstaller가 설치되어 있지 않습니다."
    fi

    if [ -z "$missing_reason" ]; then
        return 0
    fi

    warn "$missing_reason"
    if [ "$INTERACTIVE_MODE" -eq 1 ]; then
        if prompt_yes_no "지금 가상환경 설정 및 의존성 설치(6번)를 진행할까요?" 1; then
            action_setup || return 1
            venv_py="$(find_venv_python || true)"
            if [ -z "$venv_py" ] || ! has_python_module "$venv_py" "chitchat"; then
                err "환경 설정 후에도 chitchat 모듈을 불러올 수 없습니다."
                return 1
            fi
            if [ "$need_pyinstaller" -eq 1 ] && ! has_python_module "$venv_py" "PyInstaller"; then
                err "환경 설정 후에도 PyInstaller를 불러올 수 없습니다."
                return 1
            fi
            return 0
        fi
        return 1
    fi

    err "먼저 './chitchat.sh setup'을 실행하여 환경을 준비하세요."
    return 1
}

action_setup() {
    printf "\n%s[가상환경 및 의존성 설치]%s\n" "$C_BOLD" "$C_RESET"

    local venv_py=""
    venv_py="$(find_venv_python || true)"

    if [ -z "$venv_py" ]; then
        local sys_py=""
        sys_py="$(find_system_python || true)"
        if [ -z "$sys_py" ]; then
            err "Python 3.12 이상을 찾을 수 없습니다. Python 3.12+ 및 venv 패키지를 설치해주세요."
            return 1
        fi
        info "시스템 Python 확인: $("$sys_py" --version 2>&1) ($sys_py)"
        info "가상환경 생성 중: $PROJECT_ROOT/.venv"
        if ! "$sys_py" -m venv "$PROJECT_ROOT/.venv"; then
            err "가상환경 생성에 실패했습니다. (Ubuntu: sudo apt install python3-venv 확인)"
            return 1
        fi
        venv_py="$PROJECT_ROOT/.venv/bin/python"
        ok "가상환경 생성 완료"
    else
        ok "기존 가상환경 사용: $venv_py"
    fi

    info "pip 업그레이드 중..."
    if ! "$venv_py" -m pip install --upgrade pip; then
        warn "pip 업그레이드에 실패했습니다. 현재 pip로 계속 진행합니다."
    fi

    if [ -f "$PROJECT_ROOT/requirements.lock" ]; then
        info "hash-locked 의존성 설치 중 (requirements.lock)..."
        if "$venv_py" -m pip install --require-hashes -r "$PROJECT_ROOT/requirements.lock"; then
            info "프로젝트 editable 설치 중 (--no-deps -e .)..."
            if ! "$venv_py" -m pip install --no-deps -e "$PROJECT_ROOT"; then
                err "프로젝트 editable 설치에 실패했습니다."
                return 1
            fi
            ok "의존성 및 chitchat 설치 완료!"
            return 0
        fi

        warn "requirements.lock 설치에 실패했습니다 (현재 Python 버전과 lock 버전이 다를 수 있습니다)."
        if [ "$INTERACTIVE_MODE" -eq 1 ]; then
            if prompt_yes_no "대신 pyproject.toml 기준(pip install -e \".[dev]\")으로 설치할까요?" 0; then
                "$venv_py" -m pip install -e "$PROJECT_ROOT[dev]" || {
                    err "의존성 설치에 실패했습니다."
                    return 1
                }
                ok "개발 의존성 설치 완료!"
                return 0
            fi
        fi
        return 1
    else
        info "pyproject.toml 기준 개발 의존성 설치 중 (pip install -e \".[dev]\")..."
        if ! "$venv_py" -m pip install -e "$PROJECT_ROOT[dev]"; then
            err "의존성 설치에 실패했습니다."
            return 1
        fi
        ok "의존성 및 chitchat 설치 완료!"
        return 0
    fi
}

_is_port_free() {
    local py_exe="$1"
    local port="$2"
    "$py_exe" -c '
import socket, sys
p = int(sys.argv[1])
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    s.settimeout(0.2)
    if s.connect_ex(("127.0.0.1", p)) == 0:
        sys.exit(1)
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    try:
        s.bind(("127.0.0.1", p))
    except OSError:
        sys.exit(1)
' "$port" >/dev/null 2>&1
}

_find_free_port() {
    local py_exe="$1"
    local start_port="${2:-8001}"
    "$py_exe" -c '
import socket, sys
start = int(sys.argv[1])
for p in range(start, 8100):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        if s.connect_ex(("127.0.0.1", p)) == 0:
            continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", p))
            print(p)
            sys.exit(0)
        except OSError:
            continue
sys.exit(1)
' "$start_port" 2>/dev/null
}

resolve_launch_port() {
    local desired_port="${CHITCHAT_PORT:-8000}"
    local py_exe=""
    py_exe="$(find_venv_python || find_system_python || true)"
    if [ -z "$py_exe" ]; then
        RESOLVED_PORT="$desired_port"
        return 0
    fi

    if _is_port_free "$py_exe" "$desired_port"; then
        RESOLVED_PORT="$desired_port"
        return 0
    fi

    local free_port=""
    free_port="$(_find_free_port "$py_exe" 8001 || true)"
    warn "포트 ${desired_port}이(가) 이미 다른 프로세스에서 사용 중입니다."

    if [ "$INTERACTIVE_MODE" -eq 0 ]; then
        if [ -n "$free_port" ]; then
            warn "대신 사용 가능한 포트 ${free_port}번으로 시작합니다."
            RESOLVED_PORT="$free_port"
            return 0
        fi
        err "사용 가능한 대체 포트(8001~8099)를 찾지 못했습니다."
        return 1
    fi

    if [ -z "$free_port" ]; then
        free_port="8001"
    fi

    local ans
    while true; do
        printf "  %s?%s 사용 가능한 포트 %s번으로 실행할까요? (직접 입력: 포트 번호, 취소: n) [Y/n/포트]: " \
            "$C_YELLOW" "$C_RESET" "$free_port"
        if ! IFS= read -r ans; then
            printf "\n"
            return 1
        fi
        ans="${ans#"${ans%%[![:space:]]*}"}"
        ans="${ans%"${ans##*[![:space:]]}"}"
        if [ -z "$ans" ] || [ "$ans" = "y" ] || [ "$ans" = "Y" ] || [ "$ans" = "yes" ] || [ "$ans" = "YES" ]; then
            RESOLVED_PORT="$free_port"
            return 0
        fi
        if [ "$ans" = "n" ] || [ "$ans" = "N" ] || [ "$ans" = "no" ] || [ "$ans" = "NO" ]; then
            warn "실행을 취소했습니다."
            return 1
        fi
        if [[ "$ans" =~ ^[0-9]+$ ]] && [ "$ans" -ge 1 ] && [ "$ans" -le 65535 ]; then
            if _is_port_free "$py_exe" "$ans"; then
                RESOLVED_PORT="$ans"
                return 0
            fi
            warn "포트 ${ans}도 이미 사용 중입니다. 다른 포트를 입력해주세요."
        else
            printf "    Y, n 또는 1~65535 사이의 포트 번호를 입력해주세요.\n"
        fi
    done
}

action_run_source() {
    printf "\n%s[앱 실행 - 소스 모드]%s\n" "$C_BOLD" "$C_RESET"
    ensure_environment 0 || return 1

    local venv_py
    venv_py="$(find_venv_python)"
    RESOLVED_PORT=""
    resolve_launch_port || return 0

    info "서버를 시작합니다: http://127.0.0.1:${RESOLVED_PORT} (종료: Ctrl+C)"
    run_foreground_server env CHITCHAT_PORT="$RESOLVED_PORT" "$venv_py" -m chitchat.main
    local rc=$?
    if [ "$rc" -eq 0 ] || [ "$rc" -eq 130 ]; then
        ok "앱 서버가 종료되었습니다."
        return 0
    fi
    err "앱 실행 중 오류가 발생했습니다 (종료 코드: $rc)."
    return "$rc"
}

action_run_binary() {
    printf "\n%s[앱 실행 - 빌드된 실행 파일]%s\n" "$C_BOLD" "$C_RESET"
    local bin_path="$PROJECT_ROOT/output/chitchat/chitchat"

    if [ ! -f "$bin_path" ]; then
        warn "빌드된 실행 파일이 없습니다: $bin_path"
        if [ "$INTERACTIVE_MODE" -eq 1 ]; then
            if prompt_yes_no "지금 전체 빌드(3번)를 먼저 진행할까요?" 1; then
                action_build "full" || return 1
            else
                return 1
            fi
        else
            err "먼저 './chitchat.sh build'를 실행하세요."
            return 1
        fi
    fi

    if [ ! -x "$bin_path" ]; then
        chmod +x "$bin_path" || {
            err "실행 권한을 부여할 수 없습니다: $bin_path"
            return 1
        }
    fi

    RESOLVED_PORT=""
    resolve_launch_port || return 0

    info "패키지 실행 파일을 시작합니다: $bin_path (http://127.0.0.1:${RESOLVED_PORT}, 종료: Ctrl+C)"
    run_foreground_server env CHITCHAT_PORT="$RESOLVED_PORT" "$bin_path"
    local rc=$?
    if [ "$rc" -eq 0 ] || [ "$rc" -eq 130 ]; then
        ok "패키지 앱이 종료되었습니다."
        return 0
    fi
    err "패키지 실행 중 오류가 발생했습니다 (종료 코드: $rc)."
    return "$rc"
}

action_build() {
    local mode="${1:-full}"
    local label="전체 빌드 (코드 검증 + PyInstaller)"
    local build_args=()

    case "$mode" in
        full)
            label="전체 빌드 (코드 검증 + PyInstaller)"
            ;;
        fast)
            label="빠른 빌드 (검증 생략 + PyInstaller)"
            build_args=(--skip-tests)
            ;;
        zip)
            label="클린 릴리스 빌드 + ZIP 패키징"
            build_args=(--clean --zip)
            ;;
    esac

    printf "\n%s[%s]%s\n" "$C_BOLD" "$label" "$C_RESET"
    ensure_environment 1 || return 1

    local venv_py
    venv_py="$(find_venv_python)"
    if ! "$venv_py" "$PROJECT_ROOT/scripts/build.py" "${build_args[@]}"; then
        err "빌드에 실패했습니다."
        return 1
    fi
    ok "빌드 작업이 완료되었습니다."
    return 0
}

action_check() {
    printf "\n%s[코드 품질 검증: Ruff + Mypy + Pytest]%s\n" "$C_BOLD" "$C_RESET"
    ensure_environment 0 || return 1

    local venv_py
    venv_py="$(find_venv_python)"
    local ruff_ok=0 mypy_ok=0 pytest_ok=0

    info "1/3 Ruff 린트 검사..."
    if "$venv_py" -m ruff check "$PROJECT_ROOT/src" "$PROJECT_ROOT/tests"; then
        ok "Ruff 통과"
        ruff_ok=1
    else
        err "Ruff 실패"
    fi

    info "2/3 Mypy 타입 검사..."
    if "$venv_py" -m mypy "$PROJECT_ROOT/src/chitchat"; then
        ok "Mypy 통과"
        mypy_ok=1
    else
        err "Mypy 실패"
    fi

    info "3/3 Pytest 테스트 실행..."
    if "$venv_py" -m pytest "$PROJECT_ROOT/tests" -q --tb=short; then
        ok "Pytest 통과"
        pytest_ok=1
    else
        err "Pytest 실패"
    fi

    printf "\n  ── 검증 요약 ──\n"
    [ "$ruff_ok" -eq 1 ]   && ok "Ruff:   PASS" || err "Ruff:   FAIL"
    [ "$mypy_ok" -eq 1 ]   && ok "Mypy:   PASS" || err "Mypy:   FAIL"
    [ "$pytest_ok" -eq 1 ] && ok "Pytest: PASS" || err "Pytest: FAIL"

    if [ "$ruff_ok" -eq 1 ] && [ "$mypy_ok" -eq 1 ] && [ "$pytest_ok" -eq 1 ]; then
        return 0
    fi
    return 1
}

action_clean() {
    printf "\n%s[빌드 캐시/산출물 정리]%s\n" "$C_BOLD" "$C_RESET"
    local targets=()
    [ -d "$PROJECT_ROOT/build" ]  && targets+=("$PROJECT_ROOT/build")
    [ -d "$PROJECT_ROOT/output" ] && targets+=("$PROJECT_ROOT/output")

    if [ "${#targets[@]}" -eq 0 ]; then
        ok "정리할 build/ 또는 output/ 디렉토리가 없습니다."
        return 0
    fi

    printf "  삭제 대상:\n"
    for dir in "${targets[@]}"; do
        printf "    - %s\n" "$dir"
    done

    if ! prompt_yes_no "위 빌드 디렉토리를 삭제하시겠습니까?" 0; then
        warn "정리를 취소했습니다."
        return 0
    fi

    for dir in "${targets[@]}"; do
        rm -rf -- "$dir"
        ok "삭제 완료: $dir"
    done
    return 0
}

print_help() {
    cat <<'EOF'
사용법:
  ./chitchat.sh              대화형 메뉴 실행
  ./chitchat.sh <명령>       지정된 작업 바로 실행

명령 목록:
  run          소스 모드 앱 실행 (python -m chitchat.main)
  run-bin      빌드된 실행 파일 실행 (output/chitchat/chitchat)
  build        전체 빌드 (코드 검증 + PyInstaller)
  build-fast   빠른 빌드 (코드 검증 생략 + PyInstaller)
  build-zip    클린 릴리스 빌드 + ZIP 패키징
  setup        가상환경(.venv) 생성 및 의존성 설치
  check        코드 품질 검증 (ruff + mypy + pytest)
  clean        빌드 캐시/산출물(build/, output/) 정리 (확인 후 삭제)
  help         이 도움말 출력
EOF
}

print_menu() {
    local version venv_py venv_status bin_status
    version="$(get_app_version)"
    venv_py="$(find_venv_python || true)"

    if [ -z "$venv_py" ]; then
        venv_status="${C_YELLOW}미설치${C_RESET}"
    elif has_python_module "$venv_py" "chitchat"; then
        local py_ver
        py_ver="$("$venv_py" --version 2>&1)"
        venv_status="${C_GREEN}준비됨${C_RESET} (${py_ver})"
    else
        venv_status="${C_YELLOW}패키지 미설치${C_RESET}"
    fi

    if [ -x "$PROJECT_ROOT/output/chitchat/chitchat" ]; then
        bin_status="${C_GREEN}있음${C_RESET} (output/chitchat/chitchat)"
    elif [ -f "$PROJECT_ROOT/output/chitchat/chitchat" ]; then
        bin_status="${C_YELLOW}실행권한 없음${C_RESET}"
    else
        bin_status="${C_DIM}없음${C_RESET}"
    fi

    printf "\n"
    printf "  %s==================================================%s\n" "$C_BOLD" "$C_RESET"
    printf "  %s  chitchat v%s 실행 & 빌드 메뉴 (Linux)%s\n" "$C_BOLD" "$version" "$C_RESET"
    printf "  %s==================================================%s\n" "$C_BOLD" "$C_RESET"
    printf "    가상환경(.venv): %s\n" "$venv_status"
    printf "    빌드 바이너리:   %s\n" "$bin_status"
    printf "  --------------------------------------------------\n"
    printf "    %s[1]%s 앱 실행 (소스 모드 - 개발 서버)\n" "$C_CYAN" "$C_RESET"
    printf "    %s[2]%s 앱 실행 (빌드된 실행 파일)\n" "$C_CYAN" "$C_RESET"
    printf "    %s[3]%s 전체 빌드 (코드 검증 + PyInstaller)\n" "$C_CYAN" "$C_RESET"
    printf "    %s[4]%s 빠른 빌드 (검증 생략 + PyInstaller)\n" "$C_CYAN" "$C_RESET"
    printf "    %s[5]%s 클린 릴리스 빌드 + ZIP 패키징\n" "$C_CYAN" "$C_RESET"
    printf "    %s[6]%s 가상환경(.venv) 설정 및 의존성 설치\n" "$C_CYAN" "$C_RESET"
    printf "    %s[7]%s 코드 품질 검증 (Ruff + Mypy + Pytest)\n" "$C_CYAN" "$C_RESET"
    printf "    %s[8]%s 빌드 캐시/산출물 정리 (build/, output/)\n" "$C_CYAN" "$C_RESET"
    printf "    %s[0]%s 종료\n" "$C_YELLOW" "$C_RESET"
    printf "  %s==================================================%s\n" "$C_BOLD" "$C_RESET"
}

run_cli_command() {
    case "$1" in
        run)        action_run_source ;;
        run-bin)    action_run_binary ;;
        build)      action_build "full" ;;
        build-fast) action_build "fast" ;;
        build-zip)  action_build "zip" ;;
        setup)      action_setup ;;
        check)      action_check ;;
        clean)      action_clean ;;
        help|-h|--help)
            print_help
            return 0
            ;;
        *)
            err "알 수 없는 명령: $1"
            print_help
            return 2
            ;;
    esac
}

main() {
    if [ "$INTERACTIVE_MODE" -eq 0 ]; then
        run_cli_command "$1"
        exit $?
    fi

    local choice
    while true; do
        print_menu
        printf "  선택 [0-8]: "
        if ! IFS= read -r choice; then
            printf "\n"
            break
        fi
        choice="${choice#"${choice%%[![:space:]]*}"}"
        choice="${choice%"${choice##*[![:space:]]}"}"

        case "$choice" in
            1) action_run_source; pause_prompt ;;
            2) action_run_binary; pause_prompt ;;
            3) action_build "full"; pause_prompt ;;
            4) action_build "fast"; pause_prompt ;;
            5) action_build "zip"; pause_prompt ;;
            6) action_setup; pause_prompt ;;
            7) action_check; pause_prompt ;;
            8) action_clean; pause_prompt ;;
            0|q|Q|exit)
                printf "\n  종료합니다.\n"
                break
                ;;
            "")
                ;;
            *)
                warn "0~8 사이의 번호를 입력해주세요."
                ;;
        esac
    done
}

main "$@"
