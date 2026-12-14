# Automated checks

Everything in the two `checks_*.txt` files that a machine can decide, decided
by a machine. No browser, no clicking, no build required — these run against
the **source tree**, not the packaged `.exe`.

Lines marked `[A]` in `checks_windows.txt` / `checks_linux.txt` are covered
here. Lines marked `[ ]` are not, and never will be: they need eyes on the app.

---

## What to run

### Windows

```bat
autochecks\run.bat
autochecks\run.bat --server
```

Run it from a plain `cmd` window in the project folder — double-clicking works
too. It finds and activates `btapp` itself, exactly the way `build.bat` does,
so you do **not** need to activate conda first. Override with
`set BT_CONDA_ENV=...` / `set BT_CONDA_ROOT=...` if your install is unusual.

### Linux / macOS

```bash
conda activate btapp
bash autochecks/run.sh
bash autochecks/run.sh --server
```

`run.sh` does not hunt for conda — activate the environment yourself first.

### Exit status

`0` = everything passed. Non-zero = read the `FAIL` lines. `2` means it could
not even start (no environment, no dependencies).

---

## Browser checks (ui_checks.py)

A fourth tool drives the real page in headless Chromium and decides the `[ ]` items a browser can decide
(visible text, element presence, values after an action, run outputs, saved-case round trips, report HTML, tour,
Basic/Advanced, presets, thermal modes, ...). It covers sections 2, 3, 4, 5, 6, 12, 13, 16 and 17.

```
pip install playwright
python -m playwright install chromium
python autochecks/ui_checks.py                    # desktop app: starts bt_server.py itself on a free port from 8700
python tools/build_web.py && python autochecks/ui_checks.py --target web --checks checks_linux.txt
python autochecks/ui_checks.py --only 17          # one section
python autochecks/ui_checks.py --list             # every check id with its item text
```

`autochecks\run.bat --ui` / `bash autochecks/run.sh --ui` run it after the other suites. In the cloud set
`BT_STRESS_PY=/path/to/python` so the server gets an interpreter that has scipy.

Output goes to `autochecks/logs/<time>/`: `ui_checks.log`, `results.json`, a screenshot for every N and ?, and an
**annotated copy** of the checklist (`checks_windows.txt` on Windows, `checks_linux.txt` otherwise, or `--checks FILE`)
with each automated item set to `[Y]` / `[N]` / `[?]` and `{ui_checks: <id>: note}` appended. Your own checklist file is
never modified: read the copy, then carry the verdicts over. Any page error or console error fails the check it happens in.
Check ids are section.item (counted in `checks_linux.txt`; section 16 in `checks_windows.txt`).

Always left to a person or the packaged exe: the .exe / installer / build scripts, file-explorer dialogs, ports held
by other programs, the update panel against GitHub, printing and PDF appearance, visual judgement (legends, colours,
dark-mode lists, pixel layout) and the local Z13X / CALF-20 datasets (sections 14 and 15). The log lists every
remaining `[ ]` item at the end. An N from this tool is a result about the app (or about an out-of-date checklist
item), not a harness failure: read its note and the screenshot.

---

## What the three suites cover

| # | Suite | File | Time | Covers |
|---|-------|------|------|--------|
| 1 | Engine | `run_engine.py` | ~45 s | Real CVODE solves. `meta.flowConst × SLPM factor == Q_Feed` exactly; the custom temperature probe; the N_grid 90 / 100 and t_run 1e6 regressions — no null or NaN in any output series, mass balance under 0.1 % at N_grid 100, y1 ending at y_Feed. |
| 2 | Frontend | `autochecks.js` | ~1 s | Pulls the real functions out of `08-sim.js` and `10-charts.js` and runs them — no DOM, and no second copy of the logic to drift. The actual `downloadCSV()` runs against a `Blob` stub: column count (17, or 18 with a probe), row width, outlet-flow asymptotics, `v_out = v_ratio × v0`, monotonic time, plus every time-parser fixture in `test-fixtures/`. |
| 3 | Server | `servercheck.py` | ~90 s | Starts `bt_server.py` on port 8123 and hits the API: server-side input validation (bad preset, N_grid, t_run, y_Feed), the 2-running + 4-queued cap and the exact 429 text, and `/api/savecase` — name collisions, missing body, `../../` in a name. |

Suite 3 runs the server from a **scratch copy** under `%TEMP%` / `$TMPDIR`, so
Save Case writes its test files there and never into your project folder.

---

## Windows vs Linux: what actually differs

Suites 1 and 3 are worth running on **both** machines — that is the point of
having them. What they are really comparing:

- **Suite 1** is where a solver difference would show up. Same preset, same
  grid, same tolerances on both boxes, so the printed `err_pct` and point
  counts should match Windows to the digits shown. If Linux drifts, the
  SuperLU_MT build is the first suspect, not the model.
- **Suite 3** exercises the parts that are genuinely platform-specific: the
  queue cap behaves differently under `fork` (Linux) and `spawn` (Windows),
  because on Windows every solve re-runs the frozen startup. The cap and the
  429 message should still be identical.
- **Suite 2 is platform-independent.** It is pure JavaScript reading source
  files. Running it on either machine covers both — there is no value in
  running it twice.

`node` is only needed for suite 2. If it is missing the runner says so, skips
that suite and carries on; it does not fail. On Windows:
`winget install OpenJS.NodeJS.LTS`.

---

## What is deliberately NOT covered

These stay manual because they are about what you see:

- the toast text after loading a file with bad rows, and the points plotting
- the queue cap *through the browser* — tabs queueing without a hang
- Save Case / Run Simulation from the buttons
- charts drawing with no gaps at high grid counts
- everything in sections 0–3, 8 and 9 (build, startup, ports, update panel)

---

## Adding a check

Put it in the suite that owns it and keep the `ok(name, condition, detail)`
shape — `detail` is what gets pasted into the checklist as evidence, so make it
a number, not a word. Then mark the checklist line `[A]` with that number.
