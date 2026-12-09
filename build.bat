@echo off
setlocal EnableDelayedExpansion
title Breakthrough Simulator - build

REM Activates the "btapp" conda environment and builds the Windows executable.
REM Double-click it, or run it with build_exe.py arguments:
REM     build.bat              full build
REM     build.bat --check      preflight only
REM     build.bat --clean      clean, then build
REM     build.bat --onedir     folder build instead of a single exe
REM Override the environment or conda location if they are not the defaults:
REM     set BT_CONDA_ENV=someotherenv
REM     set BT_CONDA_ROOT=D:\tools\miniconda3

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
if not defined BT_CONDA_ENV set "BT_CONDA_ENV=btapp"

echo ==============================================================================
echo  Breakthrough Simulator build
echo  folder : %ROOT%
echo  env    : %BT_CONDA_ENV%
echo ==============================================================================
echo.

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
    echo        Set it explicitly and run again, e.g.
    echo            set BT_CONDA_ROOT=C:\Users\%USERNAME%\anaconda3
    echo            build.bat
    goto :fail
)
echo   [ok]  conda root: %CONDA_ROOT%

REM ---- activate ---------------------------------------------------------------
call "%CONDA_ROOT%\Scripts\activate.bat" "%CONDA_ROOT%"
if errorlevel 1 (
    echo [FAIL] conda base activation failed.
    goto :fail
)
call conda activate "%BT_CONDA_ENV%"
if errorlevel 1 (
    echo [FAIL] Could not activate the "%BT_CONDA_ENV%" environment.
    echo        Existing environments:
    call conda env list
    goto :fail
)
echo   [ok]  environment active: %CONDA_DEFAULT_ENV%
for /f "delims=" %%V in ('python -c "import sys;print(sys.version.split()[0])"') do set "PYVER=%%V"
echo   [ok]  python %PYVER%
echo.

REM ---- build ------------------------------------------------------------------
cd /d "%ROOT%"
if not exist "build_exe.py" (
    echo [FAIL] build_exe.py is not in %ROOT%.
    echo        Keep build.bat in the same folder as the sources.
    goto :fail
)

echo Running engine self-check...
python bt_engine.py --verify
if errorlevel 1 (
    echo.
    echo [FAIL] bt_engine.py --verify failed. Not building.
    goto :fail
)
echo.

python build_exe.py %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
    echo [FAIL] build_exe.py exited %RC%.
    goto :fail
)

echo ==============================================================================
echo  Build finished. Output is in %ROOT%\dist
echo.
echo  Next, for a release:
echo    ren dist\BreakthroughSimulator.exe BreakthroughSimulator-windows.exe
echo    (then follow PACKAGING.md section 6)
echo ==============================================================================
goto :done

:fail
set "RC=1"

:done
echo.
if "%RC%"=="0" (echo Done.) else (echo Finished with errors.)
pause
endlocal & exit /b %RC%
