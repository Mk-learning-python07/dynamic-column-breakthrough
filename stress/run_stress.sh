#!/bin/bash
# usage: run_stress.sh [quick] [workers]
cd "$(dirname "$0")/.."; PY=${PYTHON:-python3}; Q=""; W=""
if [ "$1" = "quick" ]; then Q="--quick"; W="$2"; else W="$1"; fi
WK=""; [ -n "$W" ] && WK="--workers $W"
$PY -c "import tqdm" 2>/dev/null || echo "Progress bar missing: pip install tqdm  (falls back to one line per case)"
rc=0
$PY stress/engine_stress.py --engine both $Q $WK || rc=1
$PY stress/ui_stress.py --mode basic --target server $Q $WK || rc=1
$PY stress/ui_stress.py --mode advanced --target server $Q $WK || rc=1
if [ -f autochecks/ui_checks.py ]; then echo "--- autochecks/ui_checks.py"; $PY autochecks/ui_checks.py --target server || rc=1; fi
echo "Summaries: stress/logs/*/summary.txt"; ls -d stress/logs/*/ | tail -4
exit $rc
