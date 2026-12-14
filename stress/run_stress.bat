@echo off
setlocal
cd /d "%~dp0.."
set Q=
set W=
if /i "%1"=="quick" (set Q=--quick& set W=%2) else (set W=%1)
set WK=
if not "%W%"=="" set WK=--workers %W%
python -c "import tqdm" 2>nul || echo Progress bar missing: pip install tqdm  ^(falls back to one line per case^)
python stress\engine_stress.py --engine both %Q% %WK%
python stress\ui_stress.py --mode basic --target server %Q% %WK%
python stress\ui_stress.py --mode advanced --target server %Q% %WK%
if exist autochecks\ui_checks.py (
  echo --- autochecks\ui_checks.py
  python autochecks\ui_checks.py --target server
)
echo Summaries: stress\logs\*\summary.txt
dir /b /ad stress\logs
