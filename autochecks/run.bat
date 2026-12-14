@echo off
setlocal EnableDelayedExpansion
title Breakthrough Simulator - automated checks

REM Headless checks - no browser, no clicking. See autochecks\README.md.
REM     autochecks\run.bat              engine + frontend suites  (~60 s)
REM     autochecks\run.bat --server     also the server API suite (~2 min)
REM     autochecks\run.bat --ui         also the browser checks (ui_checks.py, needs playwright)
REM Finds and activates the "btapp" conda environment the same way build.bat does.
REM     set BT_CONDA_ENV=someotherenv
REM     set BT_CONDA_ROOT=D:\tools\miniconda3

set "HERE=%~dp0"
if "%HERE:~-1%"=="\" set "HERE=%HERE:~0,-1%"
for %%I in ("%HERE%\..") do set "ROOT=%%~fI"
if not defined BT_CONDA_ENV set "BT_CONDA_ENV=btapp"
set "WORK=%TEMP%\bt-autochecks"
if not exist "%WORK%" mkdir "%WORK%"
set "RC=0"
set "SKIPPED="

REM ---- locate conda -----------------------------------------------------------
set "CONDA_ROOT="
if defined BT_CONDA_ROOT set "CONDA_ROOT=%BT_CONDA_ROOT%"
if not defined CONDA_ROOT if defined CONDA_EXE (
    for %%I in ("%CONDA_EXE%\..\..") do set "CONDA_ROOT=%%~fI"
)
if not defined CONDA_ROOT (
    for %%D in (
        "%USERPROFILE%\anaconda3"
        "%USERPROFILE%\Anaconda3"
        "%USERPROFILE%\miniconda3"
        "%USERPROFILE%\Miniconda3"
        "%USERPROFILE%\miniforge3"
        "%LOCALAPPDATA%\anaconda3"
        "%LOCALAPPDATA%\Continuum\anaconda3"
        "%ProgramData%\anaconda3"
        "%ProgramData%\Anaconda3"
        "%ProgramData%\miniconda3"
        "C:\anaconda3"
        "C:\miniconda3"
    ) do (
        if not defined CONDA_ROOT if exist "%%~D\Scripts\activate.bat" set "CONDA_ROOT=%%~D"
    )
)
if not defined CONDA_ROOT (
    echo [FAIL] Could not find an Anaconda/Miniconda installation.
    echo        set BT_CONDA_ROOT=C:\Users\%USERNAME%\anaconda3   and run again.
    exit /b 2
)
call "%CONDA_ROOT%\Scripts\activate.bat" "%CONDA_ROOT%" >nul
call conda activate "%BT_CONDA_ENV%"
if errorlevel 1 (
    echo [FAIL] Could not activate the "%BT_CONDA_ENV%" environment.
    call conda env list
    exit /b 2
)
python -c "import sksundae, numpy" 2>nul
if errorlevel 1 (
    echo [FAIL] "%BT_CONDA_ENV%" is active but does not have the app's dependencies.
    exit /b 2
)
for /f "delims=" %%V in ('python -c "import sys;print(sys.version.split()[0])"') do set "PYVER=%%V"
echo python : %PYVER%  ^(env %CONDA_DEFAULT_ENV%^)
where node >nul 2>nul
if errorlevel 1 (set "HAVE_NODE=0") else (set "HAVE_NODE=1")
if "%HAVE_NODE%"=="1" (
    for /f "delims=" %%V in ('node --version') do echo node   : %%V
) else (
    echo node   : not installed
)
echo folder : %ROOT%
cd /d "%ROOT%"

echo.
echo =============== 1/3  ENGINE  ^(real solves^) ===============
set "BTDIR=%ROOT%"
REM (a pipe would hide python's exit code behind findstr's)
python autochecks\run_engine.py "%WORK%\result.json" > "%WORK%\engine.out" 2>nul
if errorlevel 1 set "RC=1"
findstr /v /b "[" "%WORK%\engine.out"

echo.
echo =============== 2/3  FRONTEND  ^(real source, no browser^) ===============
if "%HAVE_NODE%"=="1" (
    node autochecks\autochecks.js "%ROOT%" "%WORK%\result.json"
    if errorlevel 1 set "RC=1"
) else (
    echo   SKIPPED - node is not installed.
    echo   This suite is pure JavaScript and platform-independent, so running it
    echo   on the Linux box covers Windows too. Or: winget install OpenJS.NodeJS.LTS
    set "SKIPPED=!SKIPPED! frontend"
)

echo.
echo =============== 3/3  SERVER API ===============
if /i "%~1"=="--server" (
    if exist "%WORK%\app" rmdir /s /q "%WORK%\app"
    mkdir "%WORK%\app"
    copy /y bt_server.py "%WORK%\app\" >nul
    copy /y bt_engine.py "%WORK%\app\" >nul
    copy /y bt.html      "%WORK%\app\" >nul
    xcopy /e /i /q /y static "%WORK%\app\static" >nul
    xcopy /e /i /q /y vendor "%WORK%\app\vendor" >nul 2>nul
    set "BT_PORT=8123"
    set "BT_STARTUP_GRACE=600"
    start "bt-autochecks-server" /min /d "%WORK%\app" cmd /c "python bt_server.py > ""%WORK%\server.log"" 2>&1"
    timeout /t 10 /nobreak >nul
    python autochecks\servercheck.py
    if errorlevel 1 set "RC=1"
    taskkill /f /fi "WINDOWTITLE eq bt-autochecks-server*" >nul 2>nul
    echo   ^(server log: %WORK%\server.log^)
) else (
    echo   SKIPPED - pass --server to run it.
    set "SKIPPED=!SKIPPED! server"
)

echo.
if /i "%~1"=="--ui" goto :ui
if /i "%~2"=="--ui" goto :ui
echo (browser checks: autochecks\run.bat --ui   or   python autochecks\ui_checks.py)
goto :done
:ui
echo =============== BROWSER CHECKS ^(ui_checks.py; needs pip install playwright and python -m playwright install chromium^) ===============
python autochecks\ui_checks.py
if errorlevel 1 set "RC=1"
:done
if "%RC%"=="0" (
    echo ALL AUTOMATED CHECKS PASSED  !SKIPPED!
) else (
    echo SOME AUTOMATED CHECKS FAILED - scroll up for the FAIL lines.
)
exit /b %RC%
