@echo off
REM Runs every C-engine gate on this PC and writes tests\windows_results.txt (summary) + tests\win_*.txt (full logs).
REM Takes about 45-75 minutes. Double-click, or run from a terminal in the repository folder.
setlocal
cd /d "%~dp0\.."
if not defined BT_CONDA_ENV set "BT_CONDA_ENV=btapp"

REM ---- use the active environment if it has the deps, else activate btapp (same search as build.bat) ----
python -c "import sksundae, numpy, scipy" >nul 2>nul
if not errorlevel 1 goto :have_python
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
    pause
    exit /b 2
)
call "%CONDA_ROOT%\Scripts\activate.bat" "%CONDA_ROOT%" >nul
call conda activate "%BT_CONDA_ENV%"
if errorlevel 1 (
    echo [FAIL] Could not activate the "%BT_CONDA_ENV%" environment.
    call conda env list
    pause
    exit /b 2
)
python -c "import sksundae, numpy, scipy" 2>nul
if errorlevel 1 (
    echo [FAIL] "%BT_CONDA_ENV%" is active but does not have numpy/scipy/sksundae.
    pause
    exit /b 2
)
cd /d "%~dp0\.."
:have_python
cd /d "%~dp0\.."
set "OUT=tests\windows_results.txt"
set "PYTHONUNBUFFERED=1"
set "BT_ENGINE="

call :say "C engine checks on Windows - %date% %time%" new
python -c "import sys,platform,numpy,scipy,sksundae;print(sys.version.split()[0],platform.platform(),'numpy',numpy.__version__,'scipy',scipy.__version__,'sksundae',sksundae.__version__)" > tests\win_env.txt 2>&1
python -c "import bt_core_bridge as b; b.load(); print('bt_core.dll loads, ABI', b.ABI_VERSION)" >> tests\win_env.txt 2>&1
type tests\win_env.txt
type tests\win_env.txt >> "%OUT%"

set "BT_ENGINE=py"
call :step "verify, Python engine (about 3 min)" verify_py "bt_engine.py --verify"
set "BT_ENGINE=c"
call :step "verify, C engine (about 1 min)" verify_c "bt_engine.py --verify"
set "BT_ENGINE="

call :step "C engine is the default, Python fallback (1 min)" engine_default "tests\engine_default.py"
call :step "parity_s1 isotherm primitives (1 min)" parity_s1 "tests\parity_s1.py"
call :step "parity_s2 isotherms (1 min)" parity_s2 "tests\parity_s2.py"
call :step "parity_s3 IAST / competitive (1 min)" parity_s3 "tests\parity_s3.py"
call :step "parity_s4 heat / MTC (1 min)" parity_s4 "tests\parity_s4.py"
call :step "parity_s5 rhs replay (3 min)" parity_s5 "tests\parity_s5.py"
call :step "parity_p1 case builder (2 min)" parity_p1 "tests\parity_p1.py"
call :step "parity_p2 Jacobian set-up (1 min)" parity_p2 "tests\parity_p2.py"
call :step "parity_p4 post-processing (3 min)" parity_p4 "tests\parity_p4.py"
call :step "parity_neg_y1 y1 below zero (1 min)" parity_neg_y1 "tests\parity_neg_y1.py"
call :step "parity_p3 C CVODE vs Python, ensembles (10-20 min)" parity_p3 "tests\parity_p3.py"
call :step "parity_p5 whole C engine vs Python, ensembles (10-20 min)" parity_p5 "tests\parity_p5.py"

call :say "=== scan, 100 random cases, seed 1 (10-20 min; one line per case below)"
python tests\scan_failures.py 100 1 tests\win_scan1.jsonl
python -c "import json,collections;R=[json.loads(l) for l in open(r'tests\win_scan1.jsonl')];print('scan:',dict(collections.Counter(r['status'] for r in R)),'not ok:',[r['k'] for r in R if r['status']!='ok'])" > tests\win_scan1_summary.txt 2>&1
type tests\win_scan1_summary.txt
type tests\win_scan1_summary.txt >> "%OUT%"

call :say "=== done %date% %time%"
echo.
echo ================= SUMMARY (tests\windows_results.txt) =================
type "%OUT%"
pause
exit /b 0

REM ---- :say "text" [new] - print to the screen and to the summary file ----
:say
echo(%~1
if "%~2"=="new" goto :say_new
>>"%OUT%" echo(%~1
exit /b 0
:say_new
>"%OUT%" echo(%~1
exit /b 0

REM ---- :step "title" logname "python args" - live output on screen, full log in tests\win_<logname>.txt,
REM      result lines into the summary ----
:step
echo.
call :say "=== %~1   [started %time%]"
python %~3 2>&1 | python tests\win_tee.py tests\win_%~2.txt
python tests\win_tee.py --summary tests\win_%~2.txt > tests\win_%~2_sum.txt
echo --- result:
type tests\win_%~2_sum.txt
type tests\win_%~2_sum.txt >> "%OUT%"
exit /b 0
