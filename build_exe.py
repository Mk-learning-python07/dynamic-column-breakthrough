#!/usr/bin/env python3
"""Desktop build: preflight checks, then PyInstaller.

Preflight refuses to build on anything that would ship a broken app: missing sources or assets, stale
citations, a C core that does not load or has the wrong ABI, missing dependencies. On Linux it also writes
the launchers and the menu-entry installer, and drops the host C++ runtime so the glibc floor stays at
the wheels' 2.28.

    python build_exe.py [--check] [--onedir | --onefile] [--clean] [--console] [--force]
"""

import argparse
import datetime as _dt
import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_NAME = "BreakthroughSimulator"

REQUIRED_FILES = ["bt_server.py", "bt_engine.py", "bt.html"]

ICON_FILE = "app.ico"
ICON_MAC = "app.icns"

VERSION_FILE = "version_info.txt"

ASSET_DIRS = ["static", "vendor"]

RUNTIME_DEPS = ["fastapi", "uvicorn", "numpy", "scipy", "sksundae"]

OPTIONAL_HIDDEN = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
]

EXCLUDES = ["matplotlib", "PyQt5", "PyQt6", "PySide2", "PySide6", "IPython", "pytest", "pandas"]

OK, WARN, FAIL = "  [ok]  ", "  [warn]", "  [FAIL]"
_problems: list[str] = []
_warnings: list[str] = []


def ok(msg):
    """Print a preflight success line.

    Inputs:
        msg : str - message
    Outputs:
        None
    """
    print(f"{OK} {msg}")


def warn(msg):
    """Print a preflight warning and record it for the summary.

    Inputs:
        msg : str - message
    Outputs:
        None - appends msg to _warnings
    """
    print(f"{WARN} {msg}")
    _warnings.append(msg)


def fail(msg):
    """Print a preflight problem and record it; problems block the build unless --force.

    Inputs:
        msg : str - message
    Outputs:
        None - appends msg to _problems
    """
    print(f"{FAIL} {msg}")
    _problems.append(msg)


def check_python():
    """Report the interpreter and fail below Python 3.9.

    Inputs:
        none
    Outputs:
        None
    """
    v = sys.version_info
    ok(f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")
    if v < (3, 9):
        fail("Python 3.9+ required.")


def check_pyinstaller():
    """Fail if PyInstaller cannot be imported.

    Inputs:
        none
    Outputs:
        None
    """
    try:
        import PyInstaller
        ok(f"PyInstaller {PyInstaller.__version__}")
    except ImportError:
        fail("PyInstaller not installed. pip install pyinstaller")


def check_sources():
    """Fail if any of REQUIRED_FILES is missing from ROOT.

    Inputs:
        none
    Outputs:
        None
    """
    for name in REQUIRED_FILES:
        p = ROOT / name
        if p.is_file():
            ok(f"{name} ({p.stat().st_size:,} bytes)")
        else:
            fail(f"{name} missing from {ROOT}")


def check_asset_dirs():
    """Fail if an asset directory (static/, vendor/) is missing or empty; report its size.

    Inputs:
        none
    Outputs:
        None
    """
    for name in ASSET_DIRS:
        d = ROOT / name
        if not d.is_dir():
            fail(f"{name}/ missing -- the UI will load with no {'styling or scripts' if name == 'static' else 'KaTeX or spreadsheet support'}.")
            continue
        files = [f for f in d.rglob("*") if f.is_file()]
        if not files:
            fail(f"{name}/ is empty.")
        else:
            total = sum(f.stat().st_size for f in files)
            ok(f"{name}/ ({len(files)} files, {total / 1024:.0f} KB)")


def check_asset_manifest():
    """Fail for every /static or /vendor path referenced by bt.html that is not on disk.

    Inputs:
        none
    Outputs:
        None
    """
    html_path = ROOT / "bt.html"
    if not html_path.is_file():
        return
    import re
    html = html_path.read_text(encoding="utf-8")
    refs = sorted(set(re.findall(r'(?:src|href)="(/(?:static|vendor)/[^"]+)"', html)))
    if not refs:
        fail("bt.html references no /static or /vendor assets -- is it the de-inlined version?")
        return
    missing = [r for r in refs if not (ROOT / r.lstrip("/")).is_file()]
    for m in missing:
        fail(f"bt.html references {m}, which does not exist on disk.")
    if not missing:
        ok(f"all {len(refs)} assets referenced by bt.html exist")

    referenced = {ROOT / r.lstrip("/") for r in refs}
    # Stylesheets pull in further files (the bundled fonts) through url(); follow them.
    for css in [f for f in list(referenced) if f.suffix == ".css" and f.is_file()]:
        for u in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css.read_text(encoding="utf-8")):
            if u.startswith(("data:", "http:", "https:", "#")):
                continue
            dep = (css.parent / u.split("?")[0].split("#")[0]).resolve()
            if dep.is_file():  # woff/ttf fallbacks after a present woff2 are optional
                referenced.add(dep)
    referenced = {f.resolve() for f in referenced}
    on_disk = {f for d in ASSET_DIRS for f in (ROOT / d).rglob("*") if f.is_file()} if all(
        (ROOT / d).is_dir() for d in ASSET_DIRS) else set()
    on_disk = {f.resolve() for f in on_disk if not re.match(r"(OFL|LICENSE|COPYING)", f.name, re.I)}
    unused = sorted(f.relative_to(ROOT.resolve()).as_posix() for f in on_disk - referenced)
    if unused:
        warn(f"{len(unused)} bundled file(s) not referenced by bt.html: {', '.join(unused[:6])}"
             + (" ..." if len(unused) > 6 else ""))


def check_references():
    """Run make_refs.py --check and fail if the generated citations are stale.

    Inputs:
        none
    Outputs:
        None
    """
    if not (ROOT / "make_refs.py").is_file():
        fail("make_refs.py missing -- citations cannot be checked against references.json.")
        return
    r = subprocess.run([sys.executable, str(ROOT / "make_refs.py"), "--check"], capture_output=True, text=True)
    if r.returncode == 0:
        ok("citations match references.json")
    else:
        fail((r.stdout + r.stderr).strip() or "make_refs.py --check failed")


def check_server_mounts():
    """Fail if bt_server.py does not mount the static asset directories.

    Inputs:
        none
    Outputs:
        None
    """
    src = (ROOT / "bt_server.py")
    if not src.is_file():
        return
    text = src.read_text(encoding="utf-8")
    if "StaticFiles" in text and 'app.mount' in text:
        ok("bt_server.py mounts the static asset directories")
    else:
        fail("bt_server.py does not mount /static and /vendor (missing StaticFiles). "
             "The packaged app will serve bt.html with no CSS or JS.")


def write_lockfile():
    """Write requirements-lock.txt from pip freeze --all, with a provenance header.

    Inputs:
        none
    Outputs:
        lock : Path|None - lockfile path, or None if pip freeze could not run
    """
    lock = ROOT / "requirements-lock.txt"
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "freeze", "--all"],
                           capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            warn(f"could not run pip freeze ({r.returncode}); lockfile not refreshed.")
            return None
    except Exception as e:
        warn(f"could not run pip freeze ({e}); lockfile not refreshed.")
        return None
    lines = [l for l in r.stdout.splitlines() if l.strip() and not l.startswith("-e ")]
    header = [
        "# Exact environment this build was produced from.",
        f"# python {sys.version.split()[0]} on {sys.platform}",
        f"# written by build_exe.py on {_dt.datetime.now():%Y-%m-%d %H:%M}",
        "#",
        "# Rebuild reproducibly with:  pip install -r requirements-lock.txt",
        "",
    ]
    lock.write_text("\n".join(header + sorted(lines, key=str.lower)) + "\n", encoding="utf-8")
    ok(f"requirements-lock.txt refreshed ({len(lines)} packages pinned)")
    return lock


def check_lockfile():
    """Warn if packages pinned in requirements-lock.txt are not installed here.

    Inputs:
        none
    Outputs:
        None
    """
    lock = ROOT / "requirements-lock.txt"
    if not lock.is_file():
        warn("requirements-lock.txt missing -- it is written automatically at build time, so "
             "this is expected before the first build.")
        return
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                           capture_output=True, text=True, timeout=180)
        now = {l.split("==")[0].lower() for l in r.stdout.splitlines() if "==" in l}
        was = {l.split("==")[0].lower() for l in lock.read_text(encoding="utf-8").splitlines()
               if "==" in l and not l.startswith("#")}
        base = {"pip", "setuptools", "wheel", "distribute", "pkg-resources"}
        missing = sorted((was - now) - base)
        if missing:
            warn(f"{len(missing)} package(s) in the lockfile are not installed here: "
                 + ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else ""))
        else:
            ok(f"requirements-lock.txt matches this environment ({len(was)} packages)")
    except Exception:
        pass


def check_not_running():
    """Warn if 127.0.0.1:8000 is in use, i.e. a previous build is still running and locks the exe.

    Inputs:
        none
    Outputs:
        None
    """
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sk:
        sk.settimeout(0.4)
        try:
            sk.connect(("127.0.0.1", 8000))
            in_use = True
        except OSError:
            in_use = False
    if in_use:
        warn("something is already serving 127.0.0.1:8000 -- most likely a previous "
             "BreakthroughSimulator still running. End it before building, or the new exe "
             "cannot replace the old one "
             "(Task Manager / Activity Monitor / pkill -f BreakthroughSimulator).")
    else:
        ok("port 8000 is free (no previous instance holding the exe or its log)")


def _icon_for_platform():
    """Pick the icon file PyInstaller should use on this platform.

    Inputs:
        none
    Outputs:
        p : Path|None - .icns/.ico on macOS, .ico on Windows, None on Linux or if missing
    """
    if sys.platform == "darwin":
        for name in (ICON_MAC, ICON_FILE):
            p = ROOT / name
            if p.is_file():
                return p
        return None
    if sys.platform.startswith("linux"):
        return None
    p = ROOT / ICON_FILE
    return p if p.is_file() else None


def check_icon():
    """Check the app icon exists and, with Pillow, that the .ico has 16/32/48/256 px entries.

    Inputs:
        none
    Outputs:
        p : Path|None - icon path, or None on Linux
    """
    p = ROOT / ICON_FILE
    if not p.is_file():
        warn(f"{ICON_FILE} missing -- a Windows build will get PyInstaller's generic icon.")
    if sys.platform == "darwin":
        micon = ROOT / ICON_MAC
        if micon.is_file():
            ok(f"{ICON_MAC} ({micon.stat().st_size / 1024:.0f} KB, macOS icon)")
        else:
            warn(f"{ICON_MAC} missing -- PyInstaller would try to convert {ICON_FILE}, which "
                 "requires Pillow and fails the build without it.")
    elif sys.platform.startswith("linux"):
        ok("no icon needed (PyInstaller ignores --icon on Linux)")
        return None
    try:
        from PIL import Image
        with Image.open(p) as im:
            sizes = sorted(im.ico.sizes()) if hasattr(im, 'ico') else []
        have = {w for w, _ in sizes}
        missing = [n for n in (16, 32, 48, 256) if n not in have]
        if missing:
            warn(f"{ICON_FILE} has no {missing} px entr{'y' if len(missing) == 1 else 'ies'} "
                 f"(has {sorted(have)}) -- Windows will downsample for those.")
        else:
            ok(f"{ICON_FILE} ({len(sizes)} sizes: {', '.join(str(w) for w, _ in sizes)})")
    except ImportError:
        ok(f"{ICON_FILE} present ({p.stat().st_size:,} bytes; install Pillow to verify sizes)")
    except Exception as e:
        warn(f"{ICON_FILE} could not be read as an icon: {e}")
    return p


def check_runtime_deps():
    """Fail for every module in RUNTIME_DEPS that cannot be imported.

    Inputs:
        none
    Outputs:
        None
    """
    for mod in RUNTIME_DEPS:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "")
            ok(f"{mod} {ver}".rstrip())
        except ImportError as e:
            if mod == "sksundae":
                fail(f"sksundae not importable ({e}). bt_engine imports it at module level, "
                     "so the built exe would fail on the first solve.")
            else:
                fail(f"{mod} not importable ({e}).")


def check_tkinter():
    """Warn if tkinter is missing (the startup-failure dialog needs it).

    Inputs:
        none
    Outputs:
        None
    """
    try:
        importlib.import_module("tkinter")
        ok("tkinter available (startup-failure dialog)")
    except ImportError:
        warn("tkinter not available -- the exe will still build and run, but a startup failure "
             "will have no way to tell the user anything (that dialog is the only use left).")


def check_engine_imports():
    """Fail if bt_engine cannot be imported from ROOT.

    Inputs:
        none
    Outputs:
        None
    """
    sys.path.insert(0, str(ROOT))
    try:
        importlib.import_module("bt_engine")
        ok("bt_engine imports cleanly")
    except Exception as e:
        fail(f"bt_engine failed to import: {type(e).__name__}: {e}")
    finally:
        sys.path.pop(0)


def _core_libname():
    if sys.platform.startswith("win"):
        return "bt_core.dll"
    return "bt_core.dylib" if sys.platform == "darwin" else "bt_core.so"


def check_c_core():
    """Fail if the C engine library is missing, does not load or has the wrong ABI: the exe runs on it by default.

    Inputs:
        none
    Outputs:
        None
    """
    lib = ROOT / "core" / _core_libname()
    if not lib.is_file():
        fail(f"core/{lib.name} missing -- the exe would fall back to the 7-30x slower Python engine. "
             f"Build it first: bash core/build.sh (Linux/macOS), bash core/build_windows.sh (Windows dll via pip ziglang).")
        return
    sys.path.insert(0, str(ROOT))
    try:
        br = importlib.import_module("bt_core_bridge")
        br.load()
        ok(f"core/{lib.name} loads, ABI {br.ABI_VERSION} ({lib.stat().st_size / 1024:.0f} KB)")
    except Exception as e:
        fail(f"core/{lib.name} does not load: {type(e).__name__}: {e} -- rebuild it from this source tree.")
    finally:
        sys.path.pop(0)


LINUX_SYSTEM_LIBS = ("libstdc++.so.6", "libgcc_s.so.1")


def _drop_host_cxx_runtime(target, onedir):
    """Linux: remove the build host's libstdc++ / libgcc_s that PyInstaller copies into the bundle, so the
    user's own system copies are used. The host copies need the host's glibc (2.35-2.38 on a current distro)
    and would stop the app on older systems; the bundled extensions only need GLIBCXX <= 3.4.21 (GCC 5),
    which every supported distribution provides.

    Inputs:
        target : Path - dist/<app> folder (onedir) or the single executable
        onedir : bool - folder build (onefile archives cannot be edited after the build)
    Outputs:
        None - prints what was removed
    """
    if not onedir:
        warn("onefile Linux build keeps the host libstdc++/libgcc_s: it needs at least the build host's glibc")
        return
    for name in LINUX_SYSTEM_LIBS:
        for p in target.rglob(name):
            if p.is_file() and not p.is_symlink():
                p.unlink()
                print(f"  [ok]   removed bundled {p.relative_to(target)} (the system copy is used)")


def check_bundled_core(target, onedir):
    """After the build: confirm the C engine library is inside the bundle at core/<lib>.

    Inputs:
        target : Path - dist/<app> folder (onedir) or the single executable
        onedir : bool - folder build
    Outputs:
        found : bool | None - None if the onefile archive could not be read
    """
    name = _core_libname()
    if onedir:
        return any(p.name == name and p.parent.name == "core" for p in target.rglob(name))
    try:
        from PyInstaller.archive.readers import CArchiveReader
        return f"core/{name}" in {k.replace(os.sep, "/") for k in CArchiveReader(str(target)).toc}
    except Exception:
        return None


def resolve_hidden_imports():
    """Keep the OPTIONAL_HIDDEN uvicorn modules that import in this environment.

    Inputs:
        none
    Outputs:
        found : list[str] - modules to pass as --hidden-import
    """
    found = []
    for mod in OPTIONAL_HIDDEN:
        try:
            importlib.import_module(mod)
            found.append(mod)
        except Exception:
            pass
    ok(f"{len(found)}/{len(OPTIONAL_HIDDEN)} uvicorn hidden imports resolved")
    return found


def preflight():
    """Run every preflight check and print the problem/warning summary.

    Inputs:
        none
    Outputs:
        hidden : list[str] - resolved hidden imports
    """
    print("=" * 78)
    print("PREFLIGHT")
    print("=" * 78)
    check_python()
    check_pyinstaller()
    check_sources()
    check_asset_dirs()
    check_asset_manifest()
    check_references()
    check_icon()
    check_not_running()
    check_lockfile()
    check_server_mounts()
    check_runtime_deps()
    check_tkinter()
    check_engine_imports()
    check_c_core()
    hidden = resolve_hidden_imports()
    print("-" * 78)
    if _problems:
        print(f"{len(_problems)} problem(s) must be fixed before building:")
        for p in _problems:
            print(f"  - {p}")
    if _warnings:
        print(f"{len(_warnings)} warning(s):")
        for w in _warnings:
            print(f"  - {w}")
    if not _problems and not _warnings:
        print("All checks passed.")
    print()
    return hidden


def _size_of(p):
    """Total size of a file or directory tree.

    Inputs:
        p : Path - file or directory
    Outputs:
        n : int - size [bytes]
    """
    if p.is_dir():
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return p.stat().st_size


def clean():
    """Delete build/, dist/ (except dist/logs), the spec and __pycache__; report files locked by a running app.

    Inputs:
        none
    Outputs:
        None - prints what was removed or skipped
    """
    freed = 0
    locked = []
    targets = [ROOT / "build", ROOT / f"{APP_NAME}.spec"]
    dist = ROOT / "dist"
    if dist.is_dir():
        kept = [c for c in sorted(dist.iterdir()) if c.name == "logs"]
        targets += [c for c in sorted(dist.iterdir()) if c.name != "logs"]
        if not kept:
            targets.append(dist)
        else:
            print(f"  keeping dist/logs/ ({_size_of(kept[0]) / 1024:.0f} KB of run logs)")
    targets += sorted(ROOT.rglob("__pycache__"))

    for p in targets:
        if not p.exists():
            continue
        is_dir = p.is_dir()
        name = p.relative_to(ROOT).as_posix() + ("/" if is_dir else "")
        n = _size_of(p)
        try:
            if is_dir:
                shutil.rmtree(p, onerror=_note_locked(locked))
                if p.exists():
                    remaining = _size_of(p)
                    freed += n - remaining
                    print(f"  partly removed {name}  ({(n - remaining) / 1024 / 1024:.1f} MB; "
                          f"{remaining / 1024 / 1024:.1f} MB still in use)")
                    continue
            else:
                p.unlink()
            freed += n
            size = f"  ({n / 1024 / 1024:.1f} MB)" if n > 1024 * 1024 else ""
            print(f"  removed {name}{size}")
        except PermissionError as e:
            locked.append(getattr(e, "filename", str(p)))
            print(f"  SKIPPED {name} -- in use by another process")
        except OSError as e:
            print(f"  SKIPPED {name} -- {e}")

    print(f"freed {freed / 1024 / 1024:.1f} MB" if freed else "nothing to clean")
    if locked:
        print()
        print("  Some files could not be deleted because something still has them open:")
        for f in sorted(set(locked))[:6]:
            print(f"    {f}")
        print()
        print("  This is almost always the app itself still running. Closing the browser tab")
        print("  does NOT stop it -- the packaged build is a windowless server process, so it")
        print("  keeps running (and keeps logs/app.log open) until you end it:")
        print("    Windows : Task Manager -> Details -> BreakthroughSimulator.exe -> End task")
        print("    macOS   : Activity Monitor -> BreakthroughSimulator -> Quit")
        print("    Linux   : pkill -f BreakthroughSimulator")
        print("  Nothing here is needed for a build, so you can also just leave them.")


def _note_locked(bucket):
    """Build an rmtree onerror handler that collects paths locked by another process.

    Inputs:
        bucket : list[str] - receives the locked paths
    Outputs:
        handler : callable - onerror(func, path, exc_info)
    """
    def handler(func, path, exc_info):
        """Record path in bucket if the removal failed with PermissionError.

        Inputs:
            func     : callable - failing os function
            path     : str - path that could not be removed
            exc_info : tuple - sys.exc_info() of the failure
        Outputs:
            None
        """
        err = exc_info[1]
        if isinstance(err, PermissionError):
            bucket.append(path)
    return handler


LINUX_DESKTOP = """[Desktop Entry]
Type=Application
Name=Breakthrough Simulator
Comment=Two-component dynamic column breakthrough simulator (offline)
Exec=__EXEC__
Icon=__ICON__
Path=__DIR__
Terminal=false
StartupNotify=false
Categories=Science;Education;
"""

LINUX_RUN_SH = """#!/bin/sh
# Starts the simulator. The UI is your web browser -- no window appears here.
# Detaches from this terminal when started from one; app output goes to logs/app.log.
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BIN="$DIR/__BIN__"
if [ ! -x "$BIN" ]; then
  echo "run-breakthrough-simulator.sh: $BIN is missing or not executable." >&2
  echo "Extract the whole tarball and keep the folder layout intact." >&2
  exit 1
fi
if [ -t 1 ] && command -v setsid >/dev/null 2>&1; then
  setsid "$BIN" "$@" >/dev/null 2>&1 < /dev/null &
  echo "Breakthrough Simulator started (pid $!). Your browser will open shortly."
  echo "Log: $DIR/logs/app.log"
else
  # No terminal (launched from the application menu): keep a trace on disk,
  # otherwise a startup failure is invisible.
  exec "$BIN" "$@" >> "$DIR/launch.log" 2>&1
fi
"""

LINUX_INSTALL_SH = r"""#!/bin/sh
# Registers this copy in your application menu. Nothing is installed system-wide;
# the menu entry points at wherever this folder lives, so it must live somewhere
# permanent.
#
#   ./install.sh                 install from this folder
#   ./install.sh --copy-to DIR   copy this folder into DIR first, then install
#   ./install.sh --force         install from a temporary folder anyway
#   ./install.sh --uninstall     remove the menu entry
#   ./install.sh --uninstall --purge   also delete the installed folder and logs
#   ./install.sh --uninstall --purge --yes   ... without asking
#
# Upgrading: run the new version's install.sh. A previous installation found
# through the menu entry, or already sitting at the --copy-to destination, is
# replaced; --yes removes it without asking. Logs are kept.
set -e

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ENTRY="$APPS/breakthrough-simulator.desktop"
FORCE=0
COPY_TO=""
UNINSTALL=0
PURGE=0
ASSUME_YES=0
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/BreakthroughSimulator"

while [ $# -gt 0 ]; do
  case "$1" in
    --force) FORCE=1 ;;
    --copy-to) COPY_TO="$2"; shift ;;
    --copy-to=*) COPY_TO="${1#*=}" ;;
    --uninstall) UNINSTALL=1 ;;
    --purge) PURGE=1 ;;
    -y|--yes) ASSUME_YES=1 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "install.sh: unknown option $1" >&2; exit 2 ;;
  esac
  shift
done

if [ "$UNINSTALL" -eq 1 ]; then
  TARGETDIR=""
  if [ -f "$ENTRY" ]; then
    TARGETDIR=$(sed -n 's|^Path=||p' "$ENTRY" | head -1)
    [ -n "$TARGETDIR" ] || TARGETDIR=$(dirname -- "$(sed -n 's|^Exec=||p' "$ENTRY" | head -1)")
  fi
  rm -f "$ENTRY"
  command -v update-desktop-database >/dev/null 2>&1 && \
      update-desktop-database "$APPS" >/dev/null 2>&1 || true
  echo "Removed $ENTRY"
  [ -n "$TARGETDIR" ] && echo "It pointed at: $TARGETDIR"

  if [ "$PURGE" -eq 1 ]; then
    for VICTIM in "$TARGETDIR" "$STATE"; do
      [ -n "$VICTIM" ] || continue
      [ -d "$VICTIM" ] || continue
      case "$VICTIM" in
        "$HOME"|"$HOME"/|/|/usr*|/etc*|/bin*|/lib*)
          echo "install.sh: refusing to delete $VICTIM" >&2; continue ;;
      esac
      if [ "$ASSUME_YES" -ne 1 ]; then
        printf 'Delete %s ? [y/N] ' "$VICTIM"
        read -r ANS </dev/tty || ANS=n
        case "$ANS" in y|Y|yes|YES) ;; *) echo "kept $VICTIM"; continue ;; esac
      fi
      rm -rf -- "$VICTIM"
      echo "Deleted $VICTIM"
    done
  else
    echo "The application folder and logs were left in place."
    echo "Add --purge to delete them too."
  fi
  exit 0
fi

# An installation is a folder carrying our launcher. Anything else is never deleted.
is_install() { [ -n "$1" ] && [ -d "$1" ] && [ -f "$1/run-breakthrough-simulator.sh" ]; }
remove_install() {
  case "$1" in
    ""|/|"$HOME"|"$HOME"/|/usr*|/etc*|/bin*|/lib*|/opt|/opt/)
      echo "install.sh: refusing to delete $1" >&2; return 1 ;;
  esac
  is_install "$1" || { echo "install.sh: $1 is not an installation - left in place." >&2; return 1; }
  rm -rf -- "$1"
  echo "Removed previous installation: $1"
}
confirm() {
  [ "$ASSUME_YES" -eq 1 ] && return 0
  printf '%s [Y/n] ' "$1"
  read -r ANS </dev/tty || ANS=y
  case "$ANS" in n|N|no|NO) return 1 ;; *) return 0 ;; esac
}

OLD=""
[ -f "$ENTRY" ] && OLD=$(sed -n 's|^Path=||p' "$ENTRY" | head -1)

app_running() {
  for e in /proc/[0-9]*/exe; do
    case "$(readlink "$e" 2>/dev/null)" in
      */BreakthroughSimulator/BreakthroughSimulator) return 0 ;;
    esac
  done
  return 1
}
if app_running; then
  echo "install.sh: the Breakthrough Simulator is running. Close its browser tabs," >&2
  echo "wait a few seconds for it to exit, then run install.sh again." >&2
  exit 1
fi

if [ -n "$COPY_TO" ]; then
  mkdir -p "$COPY_TO"
  TARGET=$(CDPATH= cd -- "$COPY_TO" && pwd)/$(basename -- "$DIR")
  if [ "$TARGET" = "$DIR" ]; then
    echo "install.sh: --copy-to points at this folder already." >&2
    exit 2
  fi
  if [ -e "$TARGET" ]; then
    # Copying over a previous version would leave its stale files behind.
    is_install "$TARGET" || { echo "install.sh: $TARGET exists and is not an installation." >&2; exit 1; }
    confirm "Replace the existing installation at $TARGET?" || { echo "Nothing changed."; exit 0; }
    remove_install "$TARGET"
    [ "$OLD" = "$TARGET" ] && OLD=""
  fi
  echo "Copying to $TARGET ..."
  mkdir -p "$TARGET"
  cp -a "$DIR"/. "$TARGET"/
  DIR="$TARGET"
  FORCE=1
fi

case "$DIR" in
  /tmp/*|/var/tmp/*|/run/*|/dev/shm/*)
    if [ "$FORCE" -ne 1 ]; then
      echo "install.sh: this folder is $DIR" >&2
      echo "" >&2
      echo "That is a temporary location - it is cleared on reboot, and the menu" >&2
      echo "entry would point at a folder that no longer exists." >&2
      echo "" >&2
      echo "Move the folder somewhere permanent and run install.sh there, e.g." >&2
      echo "  ./install.sh --copy-to \"\$HOME/.local/share\"" >&2
      echo "or, to install from here anyway:" >&2
      echo "  ./install.sh --force" >&2
      exit 1
    fi
    echo "install.sh: WARNING - installing from a temporary folder ($DIR)." >&2
    echo "install.sh: the menu entry will break when it is cleared." >&2 ;;
esac

BIN="$DIR/__BINREL__"
if [ ! -x "$BIN" ]; then
  echo "install.sh: $BIN is missing or not executable." >&2
  echo "Extract the whole tarball and keep the folder layout intact." >&2
  exit 1
fi

mkdir -p "$APPS"
sed -e "s|__EXEC__|$DIR/run-breakthrough-simulator.sh|" \
    -e "s|__ICON__|$DIR/app-icon-256.png|" \
    -e "s|__DIR__|$DIR|" \
    "$DIR/__DESKTOP__" > "$ENTRY"
chmod 644 "$ENTRY"
command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$APPS" >/dev/null 2>&1 || true

echo "Installed: $ENTRY"
echo "Points at: $DIR"

if [ -n "$OLD" ] && [ "$OLD" != "$DIR" ] && is_install "$OLD"; then
  echo ""
  echo "The menu entry previously pointed at an older copy: $OLD"
  if confirm "Delete that older copy?"; then
    remove_install "$OLD" || true
  else
    echo "Kept $OLD. Delete it yourself when you no longer need it."
  fi
fi
echo "If you move this folder, run ./install.sh again."
echo "Uninstall:  ./install.sh --uninstall"
"""


def _write_linux_launchers(target, onedir):
    """Write the Linux run script, install script, .desktop template and icon into dist/.

    Inputs:
        target : Path - built binary or onedir folder
        onedir : bool - True for a --onedir build
    Outputs:
        None
    """
    dist = ROOT / "dist"
    exe = (target / APP_NAME) if onedir else target
    rel = exe.relative_to(dist).as_posix()

    sh = dist / "run-breakthrough-simulator.sh"
    sh.write_text(LINUX_RUN_SH.replace("__BIN__", rel), encoding="utf-8")
    sh.chmod(0o755)

    desktop = dist / f"{APP_NAME}.desktop.in"
    desktop.write_text(LINUX_DESKTOP, encoding="utf-8")

    inst = dist / "install.sh"
    inst.write_text(
        LINUX_INSTALL_SH.replace("__DESKTOP__", desktop.name).replace("__BINREL__", rel),
        encoding="utf-8")
    inst.chmod(0o755)

    icon_png = ROOT / "app-icon-256.png"
    if icon_png.is_file():
        shutil.copy2(icon_png, dist / "app-icon-256.png")
    else:
        warn("app-icon-256.png missing -- the menu entry will have no icon.")

    ok(f"wrote {sh.name}, {inst.name} and {desktop.name}")
    print("  Linux: ship the whole dist/ tree as a .tar.gz. Users run")
    print("  ./run-breakthrough-simulator.sh, or ./install.sh once to get a menu entry.")
    print("  A .desktop file needs ABSOLUTE Exec/Icon paths, which are only known at")
    print("  install time -- that is why the shipped .desktop is a .in template.")
    print("  install.sh REFUSES to register a copy sitting in /tmp (the entry would")
    print("  break on reboot); --copy-to DIR relocates it first, --force overrides.")


def build(hidden, onedir, console):
    """Refresh the lockfile, run PyInstaller and print the post-build checklist.

    Inputs:
        hidden  : list[str] - hidden imports
        onedir  : bool - folder build instead of a single file
        console : bool - keep a console window
    Outputs:
        code : int - 0 on success, PyInstaller's exit code or 1 on failure
    """
    sep = os.pathsep
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--console" if (console or sys.platform.startswith("linux")) else "--windowed",
        f"--name={APP_NAME}",
        "--onedir" if onedir else "--onefile",
        f"--add-data=bt.html{sep}.",
        f"--add-data=static{sep}static",
        f"--add-data=vendor{sep}vendor",
        f"--add-binary=core/{_core_libname()}{sep}core",
        "--hidden-import=bt_core_bridge",
        "--noupx",
        "--collect-all=scipy",
        "--collect-all=sksundae",
        "--hidden-import=tkinter",
        "--collect-all=tkinter",
    ]
    icon = _icon_for_platform()
    if icon is not None:
        cmd.append(f"--icon={icon}")
    vf = ROOT / VERSION_FILE
    if vf.is_file() and os.name == "nt":
        cmd.append(f"--version-file={vf}")
    cmd += [f"--hidden-import={m}" for m in hidden]
    cmd += [f"--exclude-module={m}" for m in EXCLUDES]
    cmd.append("bt_server.py")

    print("=" * 78)
    print("BUILD")
    print("=" * 78)
    write_lockfile()
    print(" ".join(cmd), "\n")
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        print(f"\nPyInstaller exited {result.returncode}.")
        return result.returncode

    target = ROOT / "dist" / (APP_NAME if onedir else APP_NAME + (".exe" if os.name == "nt" else ""))
    app_bundle = ROOT / "dist" / f"{APP_NAME}.app"
    print("\n" + "=" * 78)
    if target.exists():
        if target.is_dir():
            size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
        else:
            size = target.stat().st_size
        print(f"Built: {target}  ({size / 1024 / 1024:.0f} MB)")
        core_in = check_bundled_core(target, onedir)
        if core_in is False:
            print(f"  [FAIL] core/{_core_libname()} is NOT in the bundle -- the exe will run the Python engine.")
            return 1
        print(f"  [ok]   core/{_core_libname()} is in the bundle (C engine)" if core_in
              else f"  [warn] could not list the onefile archive; confirm 'engine=C' in logs/app.log after the first run")
        if sys.platform.startswith("linux"):
            _drop_host_cxx_runtime(target, onedir)
            try:
                _write_linux_launchers(target, onedir)
            except Exception as e:
                warn(f"could not write Linux launchers: {e}")
        if app_bundle.exists():
            print(f"       {app_bundle}  <- this is the one to double-click on macOS")
        print("~200 MB is expected -- scipy and sksundae are collected whole.")
        print("\nBefore shipping, launch it once and confirm:")
        if sys.platform.startswith("linux"):
            print("  0. (Linux keeps a console: PyInstaller's --windowed is Windows/macOS only.")
            print("      Launch via the generated .desktop file or run-*.sh so no terminal")
            print("      is needed; running the binary directly ties it to that terminal.)")
        else:
            print("  0. NO console window appears (windowed build; pass --console to get one back)")
        print("  1. the exe shows the app icon in Explorer and the taskbar (not a generic one),")
        print("     and NO splash or extra window appears -- the browser opens on its own,")
        print("     a few seconds in (the exe unpacks ~200 MB before the server starts)")
        print("  2. the page has styling (not plain black text) -- that is /static and /vendor")
        print("  3. a default run completes and draws charts, and the Logs tab says 'C engine'")
        print("  4. a run with the Custom T probe field BLANK completes with 3 temperature traces")
        print("  5. Export Report opens a new tab with equations and embedded figures")
        print("\nIf it fails to start, a dialog names the log file. It is written to")
        print("  logs/app.log next to the executable -- next to the .app on macOS, not inside")
        print("  it -- falling back to the per-user location (%LOCALAPPDATA%, ~/Library/Logs,")
        print("  ~/.local/state) when the install directory is read-only.")
    else:
        print(f"Build reported success but {target} is missing.")
        return 1
    print("=" * 78)
    return 0


def main():
    """Parse the CLI, run preflight, optionally clean, then build.

    Inputs:
        none - reads sys.argv
    Outputs:
        code : int - process exit status
    """
    ap = argparse.ArgumentParser(description="Build the Breakthrough Simulator executable.")
    ap.add_argument("--check", action="store_true", help="run preflight only, build nothing")
    ap.add_argument("--onedir", action="store_true", help="build a folder, not a single file")
    ap.add_argument("--onefile", action="store_true",
                    help="force a single-file build (Linux defaults to --onedir: onefile "
                         "re-extracts ~100 MB to /tmp on every launch AND on every solve)")
    ap.add_argument("--clean", action="store_true",
                    help="delete build/, dist/, the spec and __pycache__ (works with --check)")
    ap.add_argument("--console", action="store_true",
                    help="keep a console window (debugging; default is windowed, no cmd)")
    ap.add_argument("--force", action="store_true", help="build even if preflight found problems")
    args = ap.parse_args()

    hidden = preflight()

    if args.clean:
        print("=" * 78)
        print("CLEAN")
        print("=" * 78)
        clean()
        print()

    if args.check:
        return 1 if _problems else 0
    if _problems and not args.force:
        print("Not building. Fix the problems above, or pass --force.")
        return 1
    onedir = args.onedir or (sys.platform.startswith("linux") and not args.onefile)
    if onedir and not args.onedir:
        print("Linux: building --onedir (pass --onefile to override).\n")
    return build(hidden, onedir, args.console)


if __name__ == "__main__":
    sys.exit(main())
