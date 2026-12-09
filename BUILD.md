# Breakthrough Simulator — build & verify

Self-contained source tree. Nothing here is Windows-specific; the same three commands work
on Windows, macOS and Linux.

## 1. Environment

Python 3.9+ (3.13 is what the shipped Windows build uses).

    pip install -r requirements.txt

`scikit-sundae` is the one that matters — `bt_engine.py` imports it at module level, so the
app fails immediately without it. If pip has no wheel for your platform:

    conda install -c conda-forge scikit-sundae

On Debian/Ubuntu also `apt install python3-tk`. tkinter is optional: the app runs fine
without it, a packaged build just loses its only way to report a startup failure.

## 2. Check the machine

    python verify_install.py

Checks the interpreter, every dependency, the source tree, that all 22 assets `bt.html`
references exist, that the script load order is monotonic, the icon's size table — then runs
the engine's own 144-check suite and boots the server on a spare port to exercise the real
routes and the input validation. Exit status 0 means this machine can run the app.

Expect `144/144 checks passed`. Anything less is a real problem, not a platform quirk.

## 3. Run from source

Build the C engine library first; it is the default engine, and the builds
refuse to package without it. Without it, running from source falls back to the
Python engine and says so.

    bash core/build.sh                                  # Linux / macOS: core/bt_core.so|.dylib (gcc or clang)
    pip install ziglang && bash core/build_windows.sh   # Windows: core/bt_core.dll (run in Git Bash; or cross-build)

Then:

    python bt_server.py          # opens http://localhost:8000 (next free port if taken)

`BT_ENGINE=py` selects the Python engine. The web version is built with
`python tools/build_web.py --wasm` (needs `pip install ziglang`) and served
from `dist-web/` by any static web server.

Logs are written to `logs/app.log` beside the script as well as to the console.

## 3b. Run the automated checks

    bash autochecks/run.sh --server

Engine, CSV export, the experimental-data time parser, server-side validation,
the solve queue cap, Save Case and the solver fallback — no browser, no build,
about two minutes. It reads the source tree, so run it BEFORE building. It uses
nothing beyond POSIX plus bash 3.2, so the bash macOS ships is enough; `node` is
optional and only the frontend suite needs it. `autochecks/README.md` says what
each suite covers and which parts are worth running on more than one platform.

## 4. Package

Use the wrapper for your platform. Each one runs the 144-check self-test first
and aborts if it fails:

    build.bat                     # Windows  (finds and activates conda itself)
    ./build_macos.command         # macOS    (double-click in Finder, or run it)
    bash build.sh --package       # Linux    (./build.sh if the exec bit survived)

`build_macos.command` needs **no conda**. It takes `BT_PYTHON` if you set it,
otherwise any python ≥ 3.10 that has the dependencies, and failing that it
creates `.venv-bt/` beside itself, pip-installs into it, and reuses it every
run after. Then it hands off to `build.sh`, so there is one build path.

`build.sh --package` produces the right asset for the platform it is on: a
staged folder plus `.tar.gz` on Linux, a `ditto` zip of the `.app` on macOS
(never a plain zip — it drops the symlinks and resource forks inside the
bundle). It writes the `.sha256` with `sha256sum` or `shasum`, whichever
exists. It refuses to run anywhere that is not Linux or macOS.

Interpreter search order for `build.sh`: `BT_PYTHON`, then a conda `btapp`
environment (override with `BT_CONDA_ENV` / `BT_CONDA_ROOT`), then a `python3`
on `PATH` that can import everything.

Anything else is passed through to `build_exe.py`, which you can also call
directly:

    python build_exe.py --clean --check     # clean, then verify without building
    python build_exe.py

Per-platform notes the script handles for you:

| | Windows | macOS | Linux |
|---|---|---|---|
| Default mode | `--onefile` | `--onefile` | **`--onedir`** (`--onefile` re-extracts ~95 MB to /tmp on every launch AND every solve) |
| Output | `dist/BreakthroughSimulator.exe` | `dist/BreakthroughSimulator.app` (plus a raw binary) | `dist/BreakthroughSimulator/` + `run-breakthrough-simulator.sh`, `install.sh`, `BreakthroughSimulator.desktop.in`, `app-icon-256.png` |
| Console window | none (`--windowed`) | none (`--windowed`) | kept — `--windowed` is a no-op on Linux; launch via the `.desktop` entry or `run-*.sh` so no terminal is needed |
| Icon | embedded from `app.ico` | embedded from `app.icns` | `app-icon-256.png`, wired up by `install.sh` |
| Log location | `logs/` beside the exe | `logs/` beside the **.app**, not inside it | `logs/` at the distribution root, beside `run-*.sh` — NOT inside `BreakthroughSimulator/` |

Falls back to a per-user location (`%LOCALAPPDATA%`, `~/Library/Logs`, `~/.local/state`)
when the install directory is read-only.

On Linux the whole `dist/` tree is the deliverable: the binary alone will not run
without `_internal/` beside it. `install.sh` registers an application-menu entry
with absolute paths, so it refuses to install from `/tmp`; use
`./install.sh --copy-to "$HOME/Applications"`, and `--uninstall [--purge]` to remove it.
See `PACKAGING.md` for the full release procedure.

Build on the platform you are targeting. PyInstaller does not cross-compile.

## 5. After building

The script prints a checklist. The two worth being deliberate about:

- a run with the **Custom T probe field left blank** completes with 3 temperature traces
  (that path was a `NoneType` crash once);
- **no window appears** before the browser opens — there is no splash, by design.

## Distributing publicly (a download link on a website)

**A Windows `.exe` does not run on macOS or Linux.** Not "might warn" -- the kernel refuses
the file outright (`cannot execute binary file: Exec format error`). PyInstaller does not
cross-compile either, so there is no flag that fixes this. Three platforms means three builds,
each produced ON that platform:

| Platform | Build on | Ship | User has to |
|---|---|---|---|
| Windows | Windows | `BreakthroughSimulator.exe` | click through SmartScreen once |
| macOS | macOS (Apple Silicon and Intel are separate builds unless you make a universal2) | `BreakthroughSimulator.app`, zipped | see below -- this is the hard one |
| Linux | the OLDEST glibc you intend to support (releases: built in the Claude session for glibc 2.28, see how-to-commit.md §2) | `BreakthroughSimulator-linux-<arch>.tar.gz` (the whole `dist/` tree) | extract, then `./run-breakthrough-simulator.sh` |

### macOS is stricter than Windows, not looser

An unsigned, un-notarized `.app` downloaded from a website is quarantined. Since macOS 15
Sequoia, Control-click -> Open no longer bypasses it: the user must go to
**System Settings -> Privacy & Security**, find the blocked app, and click **Open Anyway**.
`xattr -dr com.apple.quarantine <app>` still works on every version, and ad-hoc signing
(`codesign --force --deep --sign - <app>`, free) at least removes the "is damaged" message.
Most people will not do that, and a fair number will assume the download is malware.

The fix is an Apple Developer Program membership (99 USD/year), which lets you sign with a
Developer ID and then **notarize** -- upload the app to Apple, get it scanned, staple the
ticket. A notarized app opens normally. There is no cheaper route; unlike Windows there is no
reputation that accrues over time.

If that is not worth it, say so on the download page and give the exact steps, or point macOS
and Linux users at the source instead -- `pip install -r requirements.txt` then
`python bt_server.py` has no Gatekeeper problem at all.

### Linux notes

- Build on the oldest distribution you plan to support. glibc is forward-compatible, not
  backward: a binary built on Ubuntu 24.04 will not start on 20.04.
- Ship a `.tar.gz`, not a bare binary: tar preserves the executable bit, a zip does not,
  and the `--onedir` layout must stay intact.
- There is no code signing and no Gatekeeper equivalent. Nothing to buy.

### Reducing antivirus false positives

`--noupx` and the version resource are already applied (UPX-packed self-extracting binaries
are a top heuristic trigger; an executable with no CompanyName reads as anonymous). Beyond
that: `--onedir` trips scanners noticeably less than `--onefile`, and a Windows code-signing
certificate (Azure Artifact Signing, ~10 USD/month, individuals eligible in the USA and
Canada) lets reputation accumulate across releases instead of resetting with every new build.
Signing proves who published the file, not that it is safe -- it does not stop a scanner.

### Checksums

Publish a SHA-256 next to each download so people can verify what they got:

    python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" dist/BreakthroughSimulator.exe

## Gotchas

- **A running instance blocks a rebuild.** The packaged app is a windowless server process:
  closing the browser tab does not stop it, and it holds `dist/logs/app.log` open. Preflight
  warns when port 8000 is busy. End it via Task Manager / Activity Monitor / `pkill -f
  BreakthroughSimulator`.
- **Never run `pyinstaller BreakthroughSimulator.spec` directly.** A leftover spec captures
  whatever console/windowed setting the previous run used. Always go through `build_exe.py`,
  which regenerates it. `--clean` deletes it.
- **`Ctrl+Shift+Alt+L`** in the app toggles a raw server-log panel in the Logs tab. It is
  deliberately undocumented in the UI — useful when answering "it did nothing".
- `Cp_gas` is **molar** [J/(mol·K)] everywhere. A value near 1000 is a mass-basis slip.
- `h_in = 0` is **adiabatic**, not isothermal. Isothermal is the high-h limit (~1e4);
  1e5 fails to converge.

## Validation data

Measured validation datasets are not part of this repository. `test-fixtures/` holds the
small synthetic files used to test the upload (see its README).
