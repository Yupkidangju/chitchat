@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul 2>&1
title chitchat Run and Build Manager

pushd "%~dp0" >nul 2>&1
if errorlevel 1 (
    echo   [X] 프로젝트 디렉토리로 이동할 수 없습니다.
    exit /b 1
)

for %%I in (.) do set "PROJECT_ROOT=%%~fI"

set "INTERACTIVE_MODE=1"
if not "%~1"=="" set "INTERACTIVE_MODE=0"

if "%INTERACTIVE_MODE%"=="0" (
    call :run_cli "%~1"
    set "EXIT_CODE=!errorlevel!"
    popd >nul 2>&1
    exit /b !EXIT_CODE!
)

:menu_loop
call :print_menu
set "CHOICE="
set /p "CHOICE=  선택 [0-8]: "
if defined CHOICE set "CHOICE=%CHOICE: =%"

if not defined CHOICE goto :menu_loop
if "%CHOICE%"=="1" (
    call :action_run_source
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="2" (
    call :action_run_binary
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="3" (
    call :action_build full
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="4" (
    call :action_build fast
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="5" (
    call :action_build zip
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="6" (
    call :action_setup
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="7" (
    call :action_check
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="8" (
    call :action_clean
    call :pause_prompt
    goto :menu_loop
)
if "%CHOICE%"=="0" goto :menu_exit
if /i "%CHOICE%"=="q" goto :menu_exit
if /i "%CHOICE%"=="exit" goto :menu_exit

echo   [!] 0~8 사이의 번호를 입력해주세요.
goto :menu_loop

:menu_exit
echo.
echo   종료합니다.
popd >nul 2>&1
exit /b 0

:: ── CLI 서브커맨드 분기 ──────────────────────────────────────────────────────
:run_cli
set "CMD=%~1"
if /i "%CMD%"=="run"        goto :action_run_source
if /i "%CMD%"=="run-bin"    goto :action_run_binary
if /i "%CMD%"=="build"      (call :action_build full & exit /b !errorlevel!)
if /i "%CMD%"=="build-fast" (call :action_build fast & exit /b !errorlevel!)
if /i "%CMD%"=="build-zip"  (call :action_build zip  & exit /b !errorlevel!)
if /i "%CMD%"=="setup"      goto :action_setup
if /i "%CMD%"=="check"      goto :action_check
if /i "%CMD%"=="clean"      goto :action_clean
if /i "%CMD%"=="help"       goto :print_help
if /i "%CMD%"=="-h"         goto :print_help
if /i "%CMD%"=="--help"     goto :print_help

echo   [X] 알 수 없는 명령: %CMD%
call :print_help
exit /b 2

:print_help
echo 사용법:
echo   chitchat.bat              대화형 메뉴 실행
echo   chitchat.bat ^<명령^>       지정된 작업 바로 실행
echo.
echo 명령 목록:
echo   run          소스 모드 앱 실행 (python -m chitchat.main)
echo   run-bin      빌드된 실행 파일 실행 (output\chitchat\chitchat.exe)
echo   build        전체 빌드 (코드 검증 + PyInstaller)
echo   build-fast   빠른 빌드 (코드 검증 생략 + PyInstaller)
echo   build-zip    클린 릴리스 빌드 + ZIP 패키징
echo   setup        가상환경(.venv) 생성 및 의존성 설치
echo   check        코드 품질 검증 (ruff + mypy + pytest)
echo   clean        빌드 캐시/산출물(build\, output\) 정리 (확인 후 삭제)
echo   help         이 도움말 출력
exit /b 0

:: ── 유틸리티 함수 ────────────────────────────────────────────────────────────
:get_app_version
set "APP_VERSION=unknown"
if exist "%PROJECT_ROOT%\src\chitchat\__init__.py" (
    for /f "usebackq tokens=1,* delims==" %%A in ("%PROJECT_ROOT%\src\chitchat\__init__.py") do (
        set "KEY=%%A"
        set "KEY=!KEY: =!"
        if "!KEY!"=="__version__" (
            for /f "tokens=1 delims=#" %%C in ("%%B") do (
                set "VAL=%%C"
                set "VAL=!VAL: =!"
                set "VAL=!VAL:"=!"
                set "APP_VERSION=!VAL!"
            )
        )
    )
)
exit /b 0

:find_venv_python
set "VENV_PY="
if exist "%PROJECT_ROOT%\.venv\Scripts\python.exe" (
    set "VENV_PY=%PROJECT_ROOT%\.venv\Scripts\python.exe"
    exit /b 0
)
if exist "%PROJECT_ROOT%\venv\Scripts\python.exe" (
    set "VENV_PY=%PROJECT_ROOT%\venv\Scripts\python.exe"
    exit /b 0
)
exit /b 1

:find_system_python
set "SYS_PY_CMD="
for %%P in ("py -3.14" "py -3.13" "py -3.12" "py -3" "python") do (
    %%~P -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "SYS_PY_CMD=%%~P"
        exit /b 0
    )
)
exit /b 1

:prompt_yes_no
:: %~1 = 질문, %~2 = 기본값 (Y 또는 N) -> errorlevel 0(예) / 1(아니오)
set "Q_TEXT=%~1"
set "Q_DEF=%~2"
if /i "%Q_DEF%"=="N" (
    set "Q_HINT=[y/N]"
) else (
    set "Q_DEF=Y"
    set "Q_HINT=[Y/n]"
)
:prompt_yn_loop
set "YN_ANS="
set /p "YN_ANS=  [?] %Q_TEXT% %Q_HINT%: "
if defined YN_ANS set "YN_ANS=%YN_ANS: =%"
if not defined YN_ANS (
    if /i "%Q_DEF%"=="Y" exit /b 0
    exit /b 1
)
if /i "%YN_ANS%"=="y"   exit /b 0
if /i "%YN_ANS%"=="yes" exit /b 0
if /i "%YN_ANS%"=="n"   exit /b 1
if /i "%YN_ANS%"=="no"  exit /b 1
echo     y 또는 n을 입력해주세요.
goto :prompt_yn_loop

:pause_prompt
if "%INTERACTIVE_MODE%"=="1" (
    echo.
    set "_PAUSE="
    set /p "_PAUSE=  계속하려면 Enter를 누르세요... "
)
exit /b 0

:ensure_environment
:: %~1 = 1 이면 PyInstaller 도 함께 확인
set "NEED_PYI=%~1"
call :find_venv_python
set "MISSING_REASON="
if errorlevel 1 (
    set "MISSING_REASON=가상환경(.venv)이 없습니다."
    goto :env_missing
)
"%VENV_PY%" -c "import chitchat" >nul 2>&1
if errorlevel 1 (
    set "MISSING_REASON=가상환경에 chitchat 패키지가 설치되어 있지 않습니다."
    goto :env_missing
)
if "%NEED_PYI%"=="1" (
    "%VENV_PY%" -c "import PyInstaller" >nul 2>&1
    if errorlevel 1 (
        set "MISSING_REASON=가상환경에 PyInstaller가 설치되어 있지 않습니다."
        goto :env_missing
    )
)
exit /b 0

:env_missing
echo   [!] %MISSING_REASON%
if "%INTERACTIVE_MODE%"=="1" (
    call :prompt_yes_no "지금 가상환경 설정 및 의존성 설치(6번)를 진행할까요?" Y
    if errorlevel 1 exit /b 1
    call :action_setup
    if errorlevel 1 exit /b 1
    call :find_venv_python
    if errorlevel 1 (
        echo   [X] 환경 설정 후에도 가상환경을 찾을 수 없습니다.
        exit /b 1
    )
    "%VENV_PY%" -c "import chitchat" >nul 2>&1
    if errorlevel 1 (
        echo   [X] 환경 설정 후에도 chitchat 모듈을 불러올 수 없습니다.
        exit /b 1
    )
    if "%NEED_PYI%"=="1" (
        "%VENV_PY%" -c "import PyInstaller" >nul 2>&1
        if errorlevel 1 (
            echo   [X] 환경 설정 후에도 PyInstaller를 불러올 수 없습니다.
            exit /b 1
        )
    )
    exit /b 0
)
echo   [X] 먼저 'chitchat.bat setup'을 실행하여 환경을 준비하세요.
exit /b 1

:: ── 메뉴 출력 ────────────────────────────────────────────────────────────────
:print_menu
call :get_app_version
call :find_venv_python
if errorlevel 1 (
    set "VENV_STATUS=미설치"
) else (
    "%VENV_PY%" -c "import chitchat" >nul 2>&1
    if errorlevel 1 (
        set "VENV_STATUS=패키지 미설치"
    ) else (
        for /f "delims=" %%V in ('"!VENV_PY!" --version 2^>^&1') do set "PY_VER_STR=%%V"
        set "VENV_STATUS=준비됨 (!PY_VER_STR!)"
    )
)

if exist "%PROJECT_ROOT%\output\chitchat\chitchat.exe" (
    set "BIN_STATUS=있음 (output\chitchat\chitchat.exe)"
) else (
    set "BIN_STATUS=없음"
)

echo.
echo   ==================================================
echo     chitchat v!APP_VERSION! 실행 ^& 빌드 메뉴 (Windows)
echo   ==================================================
echo     가상환경(.venv): !VENV_STATUS!
echo     빌드 실행 파일:  !BIN_STATUS!
echo   --------------------------------------------------
echo     [1] 앱 실행 (소스 모드 - 개발 서버)
echo     [2] 앱 실행 (빌드된 실행 파일)
echo     [3] 전체 빌드 (코드 검증 + PyInstaller)
echo     [4] 빠른 빌드 (검증 생략 + PyInstaller)
echo     [5] 클린 릴리스 빌드 + ZIP 패키징
echo     [6] 가상환경(.venv) 설정 및 의존성 설치
echo     [7] 코드 품질 검증 (Ruff + Mypy + Pytest)
echo     [8] 빌드 캐시/산출물 정리 (build\, output\)
echo     [0] 종료
echo   ==================================================
exit /b 0

:: ── 액션 구현 ────────────────────────────────────────────────────────────────
:action_setup
echo.
echo [가상환경 및 의존성 설치]
call :find_venv_python
if errorlevel 1 (
    call :find_system_python
    if errorlevel 1 (
        echo   [X] Python 3.12 이상을 찾을 수 없습니다. Python 3.12+ 를 설치하고 PATH 또는 py 런처를 확인해주세요.
        exit /b 1
    )
    echo   [*] 시스템 Python 확인: !SYS_PY_CMD!
    echo   [*] 가상환경 생성 중: !PROJECT_ROOT!\.venv
    !SYS_PY_CMD! -m venv "!PROJECT_ROOT!\.venv"
    if errorlevel 1 (
        echo   [X] 가상환경 생성에 실패했습니다.
        exit /b 1
    )
    set "VENV_PY=!PROJECT_ROOT!\.venv\Scripts\python.exe"
    echo   [OK] 가상환경 생성 완료
) else (
    echo   [OK] 기존 가상환경 사용: !VENV_PY!
)

echo   [*] pip 업그레이드 중...
"!VENV_PY!" -m pip install --upgrade pip
if errorlevel 1 (
    echo   [!] pip 업그레이드에 실패했습니다. 현재 pip로 계속 진행합니다.
)

:: Windows에서는 requirements.lock이 Linux 전용 패키지(uvloop)를 포함하므로 pyproject.toml([dev]) 기준으로 설치한다.
echo   [*] 프로젝트 및 개발/빌드 의존성 설치 중 (pip install -e ".[dev]")...
"!VENV_PY!" -m pip install -e ".[dev]"
if errorlevel 1 (
    echo   [X] 의존성 설치에 실패했습니다.
    exit /b 1
)
echo   [OK] 의존성 및 chitchat 설치 완료!
exit /b 0

:is_port_free
:: %~1 = port -> errorlevel 0(사용 가능) / 1(사용 중)
if not defined PORT_PY_CALL exit /b 0
%PORT_PY_CALL% -c "import socket,sys; p=int(sys.argv[1]); s=socket.socket(); s.settimeout(0.2); busy=(s.connect_ex(('127.0.0.1',p))==0); s.close(); sys.exit(1 if busy else 0)" %~1 >nul 2>&1
if errorlevel 1 exit /b 1
%PORT_PY_CALL% -c "import socket,sys; s=socket.socket(); s.bind(('127.0.0.1',int(sys.argv[1]))); s.close()" %~1 >nul 2>&1
if errorlevel 1 exit /b 1
exit /b 0

:resolve_launch_port
set "RESOLVED_PORT=8000"
if defined CHITCHAT_PORT set "RESOLVED_PORT=%CHITCHAT_PORT%"
set "PORT_PY_CALL="
call :find_venv_python
if not errorlevel 1 (
    set "PORT_PY_CALL="!VENV_PY!""
) else (
    call :find_system_python
    if not errorlevel 1 set "PORT_PY_CALL=!SYS_PY_CMD!"
)
if not defined PORT_PY_CALL exit /b 0

call :is_port_free "!RESOLVED_PORT!"
if not errorlevel 1 exit /b 0

set "FREE_PORT="
for /l %%P in (8001,1,8050) do (
    if not defined FREE_PORT (
        call :is_port_free %%P
        if not errorlevel 1 set "FREE_PORT=%%P"
    )
)

echo   [!] 포트 !RESOLVED_PORT!이(가) 이미 다른 프로세스에서 사용 중입니다.
if "%INTERACTIVE_MODE%"=="0" (
    if defined FREE_PORT (
        echo   [!] 대신 사용 가능한 포트 !FREE_PORT!번으로 시작합니다.
        set "RESOLVED_PORT=!FREE_PORT!"
        exit /b 0
    )
    echo   [X] 사용 가능한 대체 포트(8001~8050)를 찾지 못했습니다.
    exit /b 1
)

if not defined FREE_PORT set "FREE_PORT=8001"

:port_prompt_loop
set "PORT_ANS="
set /p "PORT_ANS=  [?] 사용 가능한 포트 !FREE_PORT!번으로 실행할까요? (직접 입력: 포트 번호, 취소: n) [Y/n/포트]: "
if defined PORT_ANS set "PORT_ANS=%PORT_ANS: =%"
if not defined PORT_ANS (
    set "RESOLVED_PORT=!FREE_PORT!"
    exit /b 0
)
if /i "%PORT_ANS%"=="y" (
    set "RESOLVED_PORT=!FREE_PORT!"
    exit /b 0
)
if /i "%PORT_ANS%"=="yes" (
    set "RESOLVED_PORT=!FREE_PORT!"
    exit /b 0
)
if /i "%PORT_ANS%"=="n" (
    echo   [!] 실행을 취소했습니다.
    exit /b 1
)
if /i "%PORT_ANS%"=="no" (
    echo   [!] 실행을 취소했습니다.
    exit /b 1
)
%PORT_PY_CALL% -c "import sys; p=int(sys.argv[1]); sys.exit(0 if 1 <= p <= 65535 else 1)" "%PORT_ANS%" >nul 2>&1
if errorlevel 1 (
    echo     Y, n 또는 1~65535 사이의 포트 번호를 입력해주세요.
    goto :port_prompt_loop
)
call :is_port_free "%PORT_ANS%"
if errorlevel 1 (
    echo   [!] 포트 %PORT_ANS%도 이미 사용 중입니다. 다른 포트를 입력해주세요.
    goto :port_prompt_loop
)
set "RESOLVED_PORT=%PORT_ANS%"
exit /b 0

:action_run_source
echo.
echo [앱 실행 - 소스 모드]
call :ensure_environment 0
if errorlevel 1 exit /b 1

call :resolve_launch_port
if errorlevel 1 exit /b 0

echo   [*] 서버를 시작합니다: http://127.0.0.1:!RESOLVED_PORT! (종료: Ctrl+C)
set "ORIG_CHITCHAT_PORT=%CHITCHAT_PORT%"
set "CHITCHAT_PORT=!RESOLVED_PORT!"
"!VENV_PY!" -m chitchat.main
set "RC=%errorlevel%"
set "CHITCHAT_PORT=%ORIG_CHITCHAT_PORT%"
set "ORIG_CHITCHAT_PORT="
if "%RC%"=="0" (
    echo   [OK] 앱 서버가 종료되었습니다.
    exit /b 0
)
echo   [!] 앱이 종료되었습니다 (종료 코드: %RC%).
exit /b %RC%

:action_run_binary
echo.
echo [앱 실행 - 빌드된 실행 파일]
set "BIN_PATH=%PROJECT_ROOT%\output\chitchat\chitchat.exe"
if not exist "!BIN_PATH!" (
    echo   [!] 빌드된 실행 파일이 없습니다: !BIN_PATH!
    if "%INTERACTIVE_MODE%"=="1" (
        call :prompt_yes_no "지금 전체 빌드(3번)를 먼저 진행할까요?" Y
        if errorlevel 1 exit /b 1
        call :action_build full
        if errorlevel 1 exit /b 1
    ) else (
        echo   [X] 먼저 'chitchat.bat build'를 실행하세요.
        exit /b 1
    )
)

call :resolve_launch_port
if errorlevel 1 exit /b 0

echo   [*] 패키지 실행 파일을 시작합니다: !BIN_PATH! (http://127.0.0.1:!RESOLVED_PORT!, 종료: Ctrl+C)
set "ORIG_CHITCHAT_PORT=%CHITCHAT_PORT%"
set "CHITCHAT_PORT=!RESOLVED_PORT!"
"!BIN_PATH!"
set "RC=%errorlevel%"
set "CHITCHAT_PORT=%ORIG_CHITCHAT_PORT%"
set "ORIG_CHITCHAT_PORT="
if "%RC%"=="0" (
    echo   [OK] 패키지 앱이 종료되었습니다.
    exit /b 0
)
echo   [!] 패키지 앱이 종료되었습니다 (종료 코드: %RC%).
exit /b %RC%

:action_build
set "BUILD_MODE=%~1"
set "BUILD_ARGS="
set "BUILD_LABEL=전체 빌드 (코드 검증 + PyInstaller)"

if /i "%BUILD_MODE%"=="fast" (
    set "BUILD_ARGS=--skip-tests"
    set "BUILD_LABEL=빠른 빌드 (검증 생략 + PyInstaller)"
)
if /i "%BUILD_MODE%"=="zip" (
    set "BUILD_ARGS=--clean --zip"
    set "BUILD_LABEL=클린 릴리스 빌드 + ZIP 패키징"
)

echo.
echo [%BUILD_LABEL%]
call :ensure_environment 1
if errorlevel 1 exit /b 1

"!VENV_PY!" "%PROJECT_ROOT%\scripts\build.py" %BUILD_ARGS%
if errorlevel 1 (
    echo   [X] 빌드에 실패했습니다.
    exit /b 1
)
echo   [OK] 빌드 작업이 완료되었습니다.
exit /b 0

:action_check
echo.
echo [코드 품질 검증: Ruff + Mypy + Pytest]
call :ensure_environment 0
if errorlevel 1 exit /b 1

set "RUFF_OK=0"
set "MYPY_OK=0"
set "PYTEST_OK=0"

echo   [*] 1/3 Ruff 린트 검사...
"!VENV_PY!" -m ruff check src tests
if not errorlevel 1 (
    echo   [OK] Ruff 통과
    set "RUFF_OK=1"
) else (
    echo   [X] Ruff 실패
)

echo   [*] 2/3 Mypy 타입 검사...
"!VENV_PY!" -m mypy src/chitchat
if not errorlevel 1 (
    echo   [OK] Mypy 통과
    set "MYPY_OK=1"
) else (
    echo   [X] Mypy 실패
)

echo   [*] 3/3 Pytest 테스트 실행...
"!VENV_PY!" -m pytest tests -q --tb=short
if not errorlevel 1 (
    echo   [OK] Pytest 통과
    set "PYTEST_OK=1"
) else (
    echo   [X] Pytest 실패
)

echo.
echo   ── 검증 요약 ──
if "%RUFF_OK%"=="1"   (echo   [OK] Ruff:   PASS) else (echo   [X]  Ruff:   FAIL)
if "%MYPY_OK%"=="1"   (echo   [OK] Mypy:   PASS) else (echo   [X]  Mypy:   FAIL)
if "%PYTEST_OK%"=="1" (echo   [OK] Pytest: PASS) else (echo   [X]  Pytest: FAIL)

if "%RUFF_OK%"=="1" if "%MYPY_OK%"=="1" if "%PYTEST_OK%"=="1" exit /b 0
exit /b 1

:action_clean
echo.
echo [빌드 캐시/산출물 정리]
set "HAS_TARGET=0"
if exist "%PROJECT_ROOT%\build"  set "HAS_TARGET=1"
if exist "%PROJECT_ROOT%\output" set "HAS_TARGET=1"

if "%HAS_TARGET%"=="0" (
    echo   [OK] 정리할 build\ 또는 output\ 디렉토리가 없습니다.
    exit /b 0
)

echo   삭제 대상:
if exist "%PROJECT_ROOT%\build"  echo     - %PROJECT_ROOT%\build
if exist "%PROJECT_ROOT%\output" echo     - %PROJECT_ROOT%\output

call :prompt_yes_no "위 빌드 디렉토리를 삭제하시겠습니까?" N
if errorlevel 1 (
    echo   [!] 정리를 취소했습니다.
    exit /b 0
)

if exist "%PROJECT_ROOT%\build" (
    rmdir /s /q "!PROJECT_ROOT!\build"
    echo   [OK] 삭제 완료: !PROJECT_ROOT!\build
)
if exist "%PROJECT_ROOT%\output" (
    rmdir /s /q "!PROJECT_ROOT!\output"
    echo   [OK] 삭제 완료: !PROJECT_ROOT!\output
)
exit /b 0
