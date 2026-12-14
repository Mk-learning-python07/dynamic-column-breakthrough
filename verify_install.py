#!/usr/bin/env python3
"""Can this machine run the app from source? Checks the interpreter, every dependency, the source tree and
the assets bt.html references, runs the engine self-test, and boots the server on a spare port to exercise
the real routes and the input validation. Exit status 0 means ready.
"""

import importlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
PROBLEMS = []
WARNINGS = []


def ok(msg):
    """Print a check that passed.

    Inputs:
        msg : str - message
    Outputs:
        None
    """
    print(f"  [ok]   {msg}")


def warn(msg):
    """Print a warning and record it for the summary.

    Inputs:
        msg : str - message
    Outputs:
        None - appends msg to WARNINGS
    """
    print(f"  [warn] {msg}")
    WARNINGS.append(msg)


def bad(msg):
    """Print a problem and record it for the summary.

    Inputs:
        msg : str - message
    Outputs:
        None - appends msg to PROBLEMS
    """
    print(f"  [FAIL] {msg}")
    PROBLEMS.append(msg)


def head(title):
    """Print a section heading with a rule.

    Inputs:
        title : str - heading
    Outputs:
        None
    """
    print("\n" + title)
    print("-" * 78)


def check_platform():
    """Report OS and Python, fail below 3.9, and print platform build notes.

    Inputs:
        none
    Outputs:
        None
    """
    head("PLATFORM")
    v = sys.version_info
    ok(f"{platform.system()} {platform.release()} ({platform.machine()})")
    if v < (3, 9):
        bad(f"Python {v.major}.{v.minor} is too old; 3.9+ required.")
    else:
        ok(f"Python {v.major}.{v.minor}.{v.micro}  ({sys.executable})")
    if sys.platform == "darwin":
        print("         macOS: a --windowed build produces BreakthroughSimulator.app next to")
        print("         the raw binary; that bundle is the one to double-click. Logs go beside")
        print("         the .app, not inside it.")
    elif sys.platform.startswith("linux"):
        print("         Linux: PyInstaller's --windowed is a no-op here, so the build keeps a")
        print("         console. build_exe.py asks for --console on Linux to avoid the warning.")
        print("         Logs go to ./logs next to the binary.")


def check_deps():
    """Check runtime imports (fastapi, uvicorn, numpy, scipy, sksundae) and optional tkinter/PyInstaller.

    Inputs:
        none
    Outputs:
        None
    """
    head("DEPENDENCIES")
    for mod, why in [("fastapi", "web framework"),
                     ("uvicorn", "server"),
                     ("numpy", "arrays"),
                     ("scipy", "integration / sparse")]:
        try:
            m = importlib.import_module(mod)
            ok(f"{mod} {getattr(m, '__version__', '')}".rstrip() + f"   ({why})")
        except ImportError as e:
            bad(f"{mod} not importable ({e}).  pip install {mod}")
    try:
        m = importlib.import_module("sksundae")
        ok(f"sksundae {getattr(m, '__version__', '')}".rstrip() + "   (SUNDIALS CVODE)")
    except ImportError as e:
        bad("sksundae not importable (" + str(e) + "). bt_engine imports it at module level, "
            "so nothing will solve without it.  pip install scikit-sundae")
    try:
        importlib.import_module("tkinter")
        ok("tkinter   (startup-failure dialog in a packaged build)")
    except ImportError:
        warn("tkinter missing. The app runs fine; a packaged build just loses its only way to "
             "report a startup failure to the user. On Debian/Ubuntu: apt install python3-tk")
    try:
        import PyInstaller
        ok(f"PyInstaller {PyInstaller.__version__}   (only needed to package)")
    except ImportError:
        warn("PyInstaller not installed -- fine for running from source, required to build.")


def check_tree():
    """Check source files, asset folders, bt.html asset references, script order and app.ico.

    Inputs:
        none
    Outputs:
        None
    """
    head("SOURCE TREE")
    for name in ("bt_server.py", "bt_engine.py", "bt.html", "build_exe.py"):
        p = os.path.join(ROOT, name)
        if os.path.isfile(p):
            ok(f"{name} ({os.path.getsize(p):,} bytes)")
        else:
            bad(f"{name} missing")
    for d in ("static", "vendor"):
        p = os.path.join(ROOT, d)
        if not os.path.isdir(p):
            bad(f"{d}/ missing")
            continue
        n = sum(len(f) for _, _, f in os.walk(p))
        ok(f"{d}/ ({n} files)")

    html_path = os.path.join(ROOT, "bt.html")
    if not os.path.isfile(html_path):
        return
    html = open(html_path, encoding="utf-8").read()
    refs = sorted(set(re.findall(r'(?:src|href)="(/(?:static|vendor)/[^"]+)"', html)))
    missing = [r for r in refs if not os.path.isfile(os.path.join(ROOT, r.lstrip("/")))]
    if missing:
        for m in missing:
            bad(f"bt.html references {m}, which is not on disk")
    else:
        ok(f"all {len(refs)} assets referenced by bt.html exist")
    order = re.findall(r'src="/static/js/(\d\d)-', html)
    if order != sorted(order):
        bad(f"script load order is not monotonic: {','.join(order)}")
    else:
        ok(f"script load order {order[0]}..{order[-1]} is monotonic")

    icon = os.path.join(ROOT, "app.ico")
    if os.path.isfile(icon):
        d = open(icon, "rb").read()
        n = int.from_bytes(d[4:6], "little")
        sizes = sorted((d[6 + 16 * i] or 256) for i in range(n))
        ok(f"app.ico ({n} sizes: {', '.join(str(s) for s in sizes)})")
    else:
        warn("app.ico missing -- a build would get PyInstaller's generic icon.")


def check_engine():
    """Import bt_engine and run bt_engine.py --verify.

    Inputs:
        none
    Outputs:
        None
    """
    head("ENGINE")
    sys.path.insert(0, ROOT)
    try:
        importlib.import_module("bt_engine")
        ok("bt_engine imports cleanly")
    except Exception as e:
        bad(f"bt_engine failed to import: {type(e).__name__}: {e}")
        return
    finally:
        sys.path.pop(0)

    print("\n  running bt_engine.py --verify (this solves a few small cases; ~1 min) ...")
    try:
        r = subprocess.run([sys.executable, "bt_engine.py", "--verify"], cwd=ROOT,
                           capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        bad("--verify did not finish within 15 minutes")
        return
    tail = [l for l in r.stdout.splitlines() if "checks passed" in l]
    fails = [l for l in r.stdout.splitlines() if "[FAIL]" in l]
    for f in fails:
        print("   ", f.strip())
    if tail:
        (ok if not fails else bad)(tail[-1].strip())
    else:
        bad("--verify produced no result line")
        print(r.stdout[-600:])


def _free_port():
    """Ask the OS for an unused local TCP port.

    Inputs:
        none
    Outputs:
        port : int - free port on 127.0.0.1
    """
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def check_server():
    """Boot bt_server.py on a spare port, probe the pages/assets/API and the input validation, then stop it.

    Inputs:
        none
    Outputs:
        None
    """
    head("SERVER (booted for real on a spare port)")
    port = _free_port()
    # The server takes its port from BT_PORT, so there is no need to rewrite its
    # source into a temp file any more -- and doing so silently stopped working
    # when the port line changed, which skipped this whole check without failing.
    env = dict(os.environ, BT_NO_BROWSER="1", BT_PORT=str(port),
               BT_PORT_TRIES="1", BT_STARTUP_GRACE="300")
    server = os.path.join(ROOT, "bt_server.py")
    if not os.path.isfile(server):
        bad("bt_server.py is missing; cannot run the live check.")
        return
    proc = subprocess.Popen([sys.executable, server], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        base = f"http://127.0.0.1:{port}"
        deadline = time.time() + 60
        up = False
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    up = True
                    break
            except OSError:
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
        if not up:
            bad("server did not come up within 60 s")
            out = proc.stdout.read() if proc.stdout else ""
            print(out[-1200:])
            return
        ok(f"server started on port {port}")

        for path, want in [("/", 200), ("/static/css/app.css", 200), ("/static/css/palettes.css", 200),
                           ("/vendor/katex/katex.min.js", 200),
                           ("/static/js/01-constants.js", 200),
                           ("/static/js/12-main.js", 200),
                           ("/api/presets", 200),
                           ("/api/serverlog?lines=5", 200),
                           ("/static/js/does-not-exist.js", 404)]:
            try:
                with urllib.request.urlopen(base + path, timeout=15) as r:
                    got = r.status
            except urllib.error.HTTPError as e:
                got = e.code
            except Exception as e:
                got = f"{type(e).__name__}"
            (ok if got == want else bad)(f"{path} -> {got} (expected {want})")

        body = json.dumps({"mode": "ads", "N_grid": 20, "t_run": 100, "epsilon": 3}).encode()
        req = urllib.request.Request(base + "/api/simulate", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30):
                bad("a payload with epsilon=3 was accepted")
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf8", "replace")
            (ok if e.code == 400 and "epsilon" in txt
             else bad)(f"epsilon=3 rejected with {e.code}: {txt[:90]}")
        except Exception as e:
            bad(f"validation check could not run: {e}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()



def main():
    """Run all install checks and print the summary.

    Inputs:
        none
    Outputs:
        code : int - 0 if no problems, 1 otherwise
    """
    print("=" * 78)
    print("Breakthrough Simulator -- install check")
    print(f"  {ROOT}")
    print("=" * 78)
    check_platform()
    check_deps()
    check_tree()
    if not PROBLEMS:
        check_engine()
        check_server()
    else:
        print("\n(skipping the engine and server checks until the problems above are fixed)")

    print("\n" + "=" * 78)
    if PROBLEMS:
        print(f"{len(PROBLEMS)} problem(s):")
        for p in PROBLEMS:
            print(f"  - {p}")
    if WARNINGS:
        print(f"{len(WARNINGS)} warning(s):")
        for w in WARNINGS:
            print(f"  - {w}")
    if not PROBLEMS:
        print("READY. This machine can run the app from source.")
        print("  next:  python bt_server.py          (then open http://localhost:8000)")
        print("         python build_exe.py --check  (to package)")
    print("=" * 78)
    return 1 if PROBLEMS else 0


if __name__ == "__main__":
    sys.exit(main())
