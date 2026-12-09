#!/usr/bin/env bash
# Builds the Linux or macOS distribution. Counterpart of build.bat on Windows.
#
#   ./build.sh                    verify + build
#   ./build.sh --clean            clean, then verify + build
#   ./build.sh --check            preflight only
#   ./build.sh --package          verify + build + release asset + sha256
#                                 Linux: staged folder -> .tar.gz
#                                 macOS: .app -> .zip via ditto (never plain zip)
#   ./build.sh --package --clean  all of it, from scratch
#   ./build.sh --package --install   ... then install it, replacing any
#                                 existing installation (Linux; into
#                                 ~/Applications, or BT_INSTALL_DIR)
#   ./build.sh --uninstall        remove the installed copy (menu entry and
#                                 folder) and stop; add --purge for its logs
#
# Any other argument is passed straight through to build_exe.py.
# Overrides:  BT_CONDA_ENV=name   BT_CONDA_ROOT=/path/to/conda
set -u

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ENV_NAME=${BT_CONDA_ENV:-btapp}
APP_NAME=BreakthroughSimulator
ARCH=$(uname -m)
case "$(uname -s)" in
  Darwin) OS=macos ;;
  Linux)  OS=linux ;;
  *) printf '[FAIL] %s is not Linux or macOS. Use build.bat on Windows.\n' "$(uname -s)" >&2
     exit 1 ;;
esac

PACKAGE=0
INSTALL=0
UNINSTALL=0
PURGE=0
PASS=()
for a in "$@"; do
  case "$a" in
    --package) PACKAGE=1 ;;
    --install) INSTALL=1; PACKAGE=1 ;;
    --uninstall) UNINSTALL=1 ;;
    --purge) PURGE=1 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) PASS+=("$a") ;;
  esac
done

say()  { printf '%s\n' "$*"; }
die()  { printf '[FAIL] %s\n' "$*" >&2; exit 1; }

# ---- uninstall (Linux) ---------------------------------------------------------
# Finds the installed copy through its menu entry, as install.sh does, so it
# works however old the installation is. Deletes only a folder that carries our
# launcher, never $HOME or a system path.
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
MENU_ENTRY="$APPS_DIR/breakthrough-simulator.desktop"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/BreakthroughSimulator"

app_running() {
  for e in /proc/[0-9]*/exe; do
    case "$(readlink "$e" 2>/dev/null)" in
      */BreakthroughSimulator/BreakthroughSimulator) return 0 ;;
    esac
  done
  return 1
}

uninstall_existing() {
  if app_running; then
    die "the Breakthrough Simulator is running. Close its browser tabs, wait a few seconds for it to exit, then retry."
  fi
  if [ ! -f "$MENU_ENTRY" ]; then
    say "  [ok]  no installation found (no $MENU_ENTRY)"
    return 0
  fi
  local dir
  dir=$(sed -n 's|^Path=||p' "$MENU_ENTRY" | head -1)
  [ -n "$dir" ] || dir=$(dirname -- "$(sed -n 's|^Exec=||p' "$MENU_ENTRY" | head -1)")
  rm -f -- "$MENU_ENTRY"
  command -v update-desktop-database >/dev/null 2>&1 && \
      update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
  say "  [ok]  removed menu entry $MENU_ENTRY"
  case "$dir" in
    ""|/|"$HOME"|"$HOME"/|/usr*|/etc*|/bin*|/lib*|/opt|/opt/)
      say "  [warn] not deleting \"$dir\" -- remove it by hand if it is ours." ;;
    "$ROOT"|"$ROOT"/*)
      say "  [warn] the installation points inside this source tree ($dir) -- left in place." ;;
    *)
      if [ -f "$dir/run-breakthrough-simulator.sh" ]; then
        rm -rf -- "$dir" && say "  [ok]  deleted installed folder $dir"
      elif [ -n "$dir" ]; then
        say "  [warn] $dir is not an installation (no launcher) -- left in place."
      fi ;;
  esac
  if [ "$PURGE" -eq 1 ] && [ -d "$STATE_DIR" ]; then
    rm -rf -- "$STATE_DIR" && say "  [ok]  deleted logs $STATE_DIR"
  fi
}

if [ "$UNINSTALL" -eq 1 ]; then
  [ "$OS" = linux ] || die "--uninstall is for Linux. On macOS, drag the .app to the Bin."
  say "Removing the existing installation..."
  uninstall_existing
  [ "$PACKAGE" -eq 1 ] || exit 0
  say ""
fi
if [ "$INSTALL" -eq 1 ] && [ "$OS" != linux ]; then
  die "--install is for Linux. On macOS, drag the .app to Applications."
fi

say "=============================================================================="
say " Breakthrough Simulator build"
say " folder : $ROOT"
say " env    : $ENV_NAME"
say " os     : $OS $ARCH"
say "=============================================================================="
say ""

# ---- find an interpreter -----------------------------------------------------
# Three ways in, in order: BT_PYTHON pointing straight at one (what the macOS
# launcher uses for its venv), a conda environment, or a python3 on PATH that
# already has the dependencies. Conda is how the Windows and Linux builds are
# made, but it is not a requirement -- PyInstaller only needs an interpreter
# with the packages in it.
PYBIN=""
DEPS='import numpy, scipy, sksundae, fastapi, uvicorn, PyInstaller'

has_deps() { "$1" -c "$DEPS" >/dev/null 2>&1; }

if [ -n "${BT_PYTHON:-}" ]; then
  [ -x "$BT_PYTHON" ] || die "BT_PYTHON=$BT_PYTHON is not executable."
  has_deps "$BT_PYTHON" || die "BT_PYTHON=$BT_PYTHON is missing packages. Run: $BT_PYTHON -c '$DEPS'"
  PYBIN=$BT_PYTHON
  say "  [ok]  python: $PYBIN (BT_PYTHON)"
else
  CONDA_ROOT=${BT_CONDA_ROOT:-}
  if [ -z "$CONDA_ROOT" ] && [ -n "${CONDA_EXE:-}" ]; then
    CONDA_ROOT=$(dirname -- "$(dirname -- "$CONDA_EXE")")
  fi
  if [ -z "$CONDA_ROOT" ]; then
    for d in "$HOME/anaconda3" "$HOME/miniconda3" "$HOME/miniforge3" \
             "$HOME/mambaforge" /opt/conda /opt/anaconda3 /opt/miniconda3 \
             /usr/local/anaconda3 /usr/local/miniconda3; do
      if [ -f "$d/etc/profile.d/conda.sh" ]; then CONDA_ROOT=$d; break; fi
    done
  fi
  if [ -n "$CONDA_ROOT" ]; then
    say "  [ok]  conda root: $CONDA_ROOT"
    # shellcheck disable=SC1091
    . "$CONDA_ROOT/etc/profile.d/conda.sh" || die "could not source conda.sh"
    if conda activate "$ENV_NAME" 2>/dev/null; then
      say "  [ok]  environment active: ${CONDA_DEFAULT_ENV:-$ENV_NAME}"
      PYBIN=$(command -v python)
    else
      printf '[warn] could not activate "%s" -- looking for a plain python3.\n' "$ENV_NAME" >&2
      conda env list >&2
    fi
  fi
  if [ -z "$PYBIN" ]; then
    for cand in python3 python; do
      c=$(command -v "$cand" 2>/dev/null) || continue
      if has_deps "$c"; then PYBIN=$c; say "  [ok]  python: $PYBIN (on PATH)"; break; fi
    done
  fi
fi
[ -n "$PYBIN" ] || die "no interpreter with the dependencies. Either activate the \"$ENV_NAME\" conda
       environment, set BT_PYTHON=/path/to/python, or on macOS run
       ./build_macos.command, which makes a virtual environment for you."
say "  [ok]  python $("$PYBIN" -c 'import sys;print(sys.version.split()[0])') ($("$PYBIN" -c 'import platform;print(platform.machine())'))"
say ""

cd "$ROOT" || die "cannot cd to $ROOT"
[ -f build_exe.py ] || die "build_exe.py is not in $ROOT. Keep build.sh beside the sources."

say "Running engine self-check..."
"$PYBIN" bt_engine.py --verify || die "bt_engine.py --verify failed. Not building."
say ""

"$PYBIN" build_exe.py "${PASS[@]+"${PASS[@]}"}" || die "build_exe.py failed."

case " ${PASS[*]-} " in *" --check "*) exit 0 ;; esac
[ "$PACKAGE" -eq 1 ] || {
  say ""
  say "Build finished. Output in $ROOT/dist"
  say "Re-run with --package to stage the release tarball."
  exit 0
}

# ---- package -----------------------------------------------------------------
say ""
say "=============================================================================="
say " PACKAGE"
say "=============================================================================="
cd "$ROOT/dist" || die "dist/ not found."

sha256_of() {
  # sha256sum is GNU; macOS ships shasum instead. Print "<hash>  <file>" either way.
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1"
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1"
  else
    printf '[warn] no sha256sum or shasum -- checksum not written\n' >&2
    return 1
  fi
}

if [ "$OS" = macos ]; then
  # A macOS build is an .app bundle. It must be zipped with ditto: plain zip
  # drops symlinks and the bundle's resource forks, and the copy that comes out
  # the other end will not launch.
  BUNDLE="$APP_NAME.app"
  [ -d "$BUNDLE" ] || die "dist/$BUNDLE is missing. PyInstaller did not produce a bundle -- check the build log."
  command -v ditto >/dev/null 2>&1 || die "ditto not found (it ships with macOS)."
  ASSET="$APP_NAME-macos-$ARCH.zip"
  rm -f -- "$ASSET" 2>/dev/null || true
  ditto -c -k --sequesterRsrc --keepParent "$BUNDLE" "$ASSET" || die "ditto failed."
  say ""
  say "Bundle contents check:"
  [ -x "$BUNDLE/Contents/MacOS/$APP_NAME" ] \
    && say "  [ok]  Contents/MacOS/$APP_NAME is executable" \
    || die "Contents/MacOS/$APP_NAME is missing or not executable."
  say ""
  sha256_of "$ASSET" | tee "$ASSET.sha256" || true
  say ""
  say "  asset : $PWD/$ASSET"
  say "  size  : $(du -h "$ASSET" | cut -f1)"
  say ""
  say "Gatekeeper: this build is UNSIGNED. A user who downloads it must strip the"
  say "quarantine flag or right-click -> Open (PACKAGING.md 2.3). Say so in the"
  say "release notes -- otherwise the first report you get is \"it is damaged\"."
  say ""
  say "Smoke test it before uploading (PACKAGING.md 2.4):"
  say "  cd /tmp && rm -rf smoke && mkdir smoke && cd smoke"
  say "  ditto -x -k \"$PWD/$ASSET\" . && xattr -w com.apple.quarantine \\"
  say "      \"0081;00000000;Safari;\" \"$APP_NAME.app\" && open \"$APP_NAME.app\""
  exit 0
fi

STAGE="$APP_NAME-linux-$ARCH"
rm -rf -- "$STAGE" 2>/dev/null || true
if [ -e "$STAGE" ]; then
  die "$PWD/$STAGE already exists and could not be removed. Delete it and retry."
fi
mkdir -p -- "$STAGE"

missing=0
for f in "$APP_NAME" run-breakthrough-simulator.sh install.sh \
         "$APP_NAME.desktop.in" app-icon-256.png; do
  if [ -e "$f" ]; then
    cp -a -- "$f" "$STAGE"/
  else
    printf '[FAIL] dist/%s is missing -- rebuild with a current build_exe.py.\n' "$f" >&2
    missing=1
  fi
done
[ "$missing" -eq 0 ] || exit 1

TARBALL="$STAGE.tar.gz"
rm -f -- "$TARBALL" 2>/dev/null || true
tar -czf "$TARBALL" -- "$STAGE" || die "tar failed."

say ""
say "Executable bits inside the tarball:"
tar -tvzf "$TARBALL" | grep -E "($STAGE/run-breakthrough-simulator.sh|$STAGE/install.sh|$STAGE/$APP_NAME/$APP_NAME)\$" || true
say ""
sha256_of "$TARBALL" | tee "$TARBALL.sha256" || true
say ""
say "  asset : $PWD/$TARBALL"
say "  size  : $(du -h "$TARBALL" | cut -f1)"
say ""
say "Smoke test it before uploading (PACKAGING.md 1.3):"
say "  cd /tmp && rm -rf smoke && mkdir smoke && cd smoke"
say "  tar -xzf \"$PWD/$TARBALL\" && cd \"$STAGE\" && ./run-breakthrough-simulator.sh"
say ""
if [ "$INSTALL" -eq 1 ]; then
  DEST=${BT_INSTALL_DIR:-$HOME/Applications}
  say "=============================================================================="
  say " INSTALL  ->  $DEST"
  say "=============================================================================="
  # install.sh replaces a copy already at the destination and, with --yes, the
  # older copy the menu entry pointed at. Logs are kept.
  sh "$STAGE/install.sh" --copy-to "$DEST" --yes || die "install.sh failed."
  say ""
  say "Installed. Launch it from the application menu, or:"
  say "  \"$DEST/$STAGE/run-breakthrough-simulator.sh\""
else
  say "Install it for real from a PERMANENT folder, never /tmp:"
  say "  ./install.sh --copy-to \"\$HOME/Applications\""
  say "or rebuild with:  ./build.sh --package --install"
fi
