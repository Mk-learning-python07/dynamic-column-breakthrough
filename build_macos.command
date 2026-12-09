#!/usr/bin/env bash
# macOS build, double-clickable. The counterpart of build.bat on Windows.
#
#   double-click in Finder, or from a terminal:
#     ./build_macos.command            verify + build + zip the .app + sha256
#     ./build_macos.command --check    preflight only, no build
#     ./build_macos.command --clean    clean first
#     ./build_macos.command --no-package   build the .app, skip the zip
#
# No conda needed. If it cannot find an interpreter with the dependencies it
# makes a virtual environment in .venv-bt/ beside this script and installs
# them there, then reuses it on every later run.
#
#   BT_PYTHON=/path/to/python3   use this interpreter, skip the search
#   BT_VENV=/path/to/venv        put the virtual environment somewhere else
#
# macOS ships bash 3.2, so nothing here uses bash 4 syntax or GNU-only tools.
set -u

cd "$(dirname "$0")" || exit 1
ROOT=$PWD
VENV=${BT_VENV:-$ROOT/.venv-bt}
DEPS='import numpy, scipy, sksundae, fastapi, uvicorn, PyInstaller'
PKGS="numpy scipy scikit-sundae fastapi uvicorn pyinstaller"
MIN_PY=310   # 3.10

say() { printf '%s\n' "$*"; }
die() { printf '\n[FAIL] %s\n' "$*" >&2; pause_if_clicked; exit 1; }

# A double-clicked .command opens a Terminal window that closes on exit, which
# would take the error message with it.
pause_if_clicked() {
  case "${BT_NO_PAUSE:-}" in 1|true) return ;; esac
  if [ -t 0 ]; then
    printf '\nPress return to close this window.'
    read -r _ || true
  fi
}

case "${1:-}" in -h|--help) sed -n '2,17p' "$0"; exit 0 ;; esac

say "=============================================================================="
say " Breakthrough Simulator - macOS build"
say " folder : $ROOT"
say " system : $(sw_vers -productName 2>/dev/null || echo macOS) $(sw_vers -productVersion 2>/dev/null) $(uname -m)"
say "=============================================================================="
say ""

[ "$(uname -s)" = Darwin ] || die "this is the macOS script. Use build.sh on Linux, build.bat on Windows."
[ -f build_exe.py ] || die "build_exe.py is not here. Keep this script beside the sources (the portable/ folder is a complete set)."

usable() {
  [ -x "$1" ] || return 1
  v=$("$1" -c 'import sys;print(sys.version_info[0]*100+sys.version_info[1])' 2>/dev/null) || return 1
  [ "$v" -ge "$MIN_PY" ] 2>/dev/null || return 1
  "$1" -c "$DEPS" >/dev/null 2>&1
}

PYBIN=""
if [ -n "${BT_PYTHON:-}" ]; then
  usable "$BT_PYTHON" || die "BT_PYTHON=$BT_PYTHON is not a python >= 3.10 with the dependencies."
  PYBIN=$BT_PYTHON
elif usable "$VENV/bin/python"; then
  PYBIN=$VENV/bin/python
  say "  [ok]  using the virtual environment in $VENV"
else
  for c in python3 python "$HOME/miniforge3/bin/python" "$HOME/miniconda3/bin/python"; do
    p=$(command -v "$c" 2>/dev/null || echo "$c")
    if usable "$p"; then PYBIN=$p; say "  [ok]  found $p with the dependencies"; break; fi
  done
fi

if [ -z "$PYBIN" ]; then
  # Nothing ready. Build a venv from the newest python3 that is at least 3.10.
  BASE=""
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    p=$(command -v "$c" 2>/dev/null) || continue
    v=$("$p" -c 'import sys;print(sys.version_info[0]*100+sys.version_info[1])' 2>/dev/null) || continue
    if [ "$v" -ge "$MIN_PY" ] 2>/dev/null; then BASE=$p; break; fi
  done
  [ -n "$BASE" ] || die "no python 3.10+ found. Install one (python.org, Homebrew \"brew install python\",
       or Miniforge) and run this again."
  say "  [..]  no interpreter with the dependencies -- making one"
  say "        base   : $BASE ($("$BASE" -c 'import sys;print(sys.version.split()[0])'))"
  say "        venv   : $VENV"
  say "        installing: $PKGS"
  say ""
  "$BASE" -m venv "$VENV" || die "could not create the virtual environment at $VENV."
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
  # shellcheck disable=SC2086
  "$VENV/bin/python" -m pip install $PKGS || die "pip install failed. If it was scikit-sundae, it needs a
       wheel for this macOS and architecture -- try Miniforge and
       conda install -c conda-forge scikit-sundae, then re-run with
       BT_PYTHON=\$HOME/miniforge3/envs/<env>/bin/python"
  usable "$VENV/bin/python" || die "the virtual environment still cannot import everything. Run:
       $VENV/bin/python -c '$DEPS'"
  PYBIN=$VENV/bin/python
  say ""
  say "  [ok]  virtual environment ready. Later runs reuse it."
fi

say "  [ok]  python $("$PYBIN" -c 'import sys;print(sys.version.split()[0])') ($("$PYBIN" -c 'import platform;print(platform.machine())'))"
say ""
say "  Note: a build runs on the architecture you are on. An arm64 build does"
say "  NOT run on an Intel Mac, and the asset name carries the architecture."
say ""

# Hand over to build.sh, which does the verify, the build and the ditto zip.
PACKAGE=--package
PASS=""
for a in "$@"; do
  case "$a" in
    --no-package) PACKAGE="" ;;
    *) PASS="$PASS $a" ;;
  esac
done
case "$PASS" in *--check*) PACKAGE="" ;; esac

# shellcheck disable=SC2086
BT_PYTHON=$PYBIN bash "$ROOT/build.sh" $PACKAGE $PASS
rc=$?
say ""
if [ $rc -eq 0 ]; then
  case "$PASS" in
    *--check*) say "Preflight only -- nothing was built. Re-run without --check." ;;
    *) if [ -n "$PACKAGE" ]; then
         say "Done. The .app is in dist/, and the zip beside it is what you upload."
         say "Walk checks_macos.txt before shipping it -- Gatekeeper section especially."
       else
         say "Done. The .app is in dist/. No zip was made (--no-package)."
       fi ;;
  esac
else
  say "Build FAILED (exit $rc). The last [FAIL] line above says why."
fi
pause_if_clicked
exit $rc
