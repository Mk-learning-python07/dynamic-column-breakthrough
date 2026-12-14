#!/usr/bin/env bash
# Headless checks - no browser, no clicking. See autochecks/README.md.
#
#   bash autochecks/run.sh             engine + frontend suites  (~60 s)
# Linux and macOS both. Nothing here needs GNU-only tools or bash 4, so it runs
# on the bash 3.2 that macOS ships.
#   bash autochecks/run.sh --server    also the server API suite (~2 min)
#
# Needs the app's python environment active (conda activate btapp).
# node is optional: without it the frontend suite is skipped, not failed.
set -u
cd "$(dirname "$0")/.."
ROOT="$PWD"
WORK="${TMPDIR:-/tmp}/bt-autochecks"
mkdir -p "$WORK"
rc=0
skipped=""

PY=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1 \
     && "$cand" -c "import sksundae, numpy" >/dev/null 2>&1; then PY="$cand"; break; fi
done
if [ -z "$PY" ]; then
  echo "[FAIL] No python with the app's dependencies on PATH."
  echo "       Activate the environment first:  conda activate btapp"
  exit 2
fi
echo "python : $("$PY" -c 'import sys;print(sys.version.split()[0], "on", sys.platform)')"
command -v node >/dev/null 2>&1 && echo "node   : $(node --version)" || echo "node   : not installed"
echo "os     : $(uname -s) $(uname -m)"
echo "folder : $ROOT"

echo
echo "=============== 1/3  ENGINE  (real solves) ==============="
# (a pipeline would hide the script's exit status behind grep's)
BTDIR="$ROOT" "$PY" autochecks/run_engine.py "$WORK/result.json" \
  > "$WORK/engine.out" 2>/dev/null || rc=1
grep -v '^\[' "$WORK/engine.out"

echo
echo "=============== 2/3  FRONTEND  (real source, no browser) ==============="
if command -v node >/dev/null 2>&1; then
  node autochecks/autochecks.js "$ROOT" "$WORK/result.json" || rc=1
else
  echo "  SKIPPED - node is not installed."
  echo "  This suite is pure JavaScript and platform-independent, so running it"
  echo "  on either machine covers both. Install node, or run it on the other OS."
  skipped="$skipped frontend"
fi

want_ui=0; for a in "$@"; do [ "$a" = "--ui" ] && want_ui=1; done
if [ "${1:-}" = "--server" ] || [ "${2:-}" = "--server" ]; then
  echo
  echo "=============== 3/3  SERVER API ==============="
  rm -rf "$WORK/app" && mkdir -p "$WORK/app"
  cp -r bt_server.py bt_engine.py bt.html static vendor "$WORK/app/" 2>/dev/null
  ( cd "$WORK/app" && BT_PORT=8123 BT_STARTUP_GRACE=600 "$PY" bt_server.py \
      > "$WORK/server.log" 2>&1 & echo $! > "$WORK/srv.pid" )
  sleep 8
  BT_PORT=8123 "$PY" autochecks/servercheck.py || rc=1
  kill "$(cat "$WORK/srv.pid")" 2>/dev/null
  echo "  (server log: $WORK/server.log)"
else
  echo
  echo "=============== 3/3  SERVER API ==============="
  echo "  SKIPPED - pass --server to run it."
  skipped="$skipped server"
fi

echo
if [ $rc -eq 0 ]; then
  echo "ALL AUTOMATED CHECKS PASSED${skipped:+  (skipped:$skipped)}"
else
  echo "SOME AUTOMATED CHECKS FAILED - scroll up for the FAIL lines."
fi
if [ "$want_ui" = "1" ]; then
  echo
  echo "=============== BROWSER CHECKS (ui_checks.py, needs: pip install playwright; python -m playwright install chromium) ==============="
  "$PY" autochecks/ui_checks.py || rc=1
else
  echo "(browser checks: bash autochecks/run.sh --ui   or   python autochecks/ui_checks.py)"
fi
exit $rc
