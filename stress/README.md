Stress suite (new files only; nothing here edits the app).
- engine_stress.py: no browser. Sweeps presets x ads/des x thermal modes x N_grid, seeded fuzz, bt_server._validate_body fuzz. `--engine c|py|both`, `--seed N`, `--quick`, `--case-timeout S` (default 300).
- ui_stress.py: Playwright/Chromium UI runs. `--mode basic|advanced`, `--target server|web`, `--quick`, `--only substr`, `--headed`.
- common.py: logging, progress bar, server/web-build helpers. `BT_STRESS_PY=<python>` picks the interpreter for the bt_server.py subprocess.
Install once: `pip install playwright tqdm`, then `python -m playwright install chromium`
Run all: `stress\run_stress.bat [quick] [workers]` (Windows) or `bash stress/run_stress.sh [quick] [workers]` (Linux). Runs autochecks/ui_checks.py last if it exists.
Parallel: `--workers N` (default CPU count - 1; `--workers 1` = serial). Engine: worker processes (spawn); a case over --case-timeout is killed and recorded FAIL, the others go on.
UI: one chromium per worker from a shared case queue; web target shares one static server, server target starts one bt_server per worker (server_w<k>.log).
Progress: tqdm bar with PASS/WARN/FAIL counts and ETA (without tqdm: one line per case). The console shows nothing else until the final summary + FAIL/WARN list.
Logs: stress/logs/<timestamp>_<name>/ with run.log (all per-case detail), worker_<k>.log (worker stdout/stderr), results.jsonl, summary.txt (sorted by case), shots/ (FAIL/WARN UI screenshots).
PASS = all checks held. WARN = soft issue (closure 1-5 %, solver fallback, run not complete, preflight-skipped model). FAIL = exception, NaN, closure >5 %, JS error, bad range, timeout. Exit code 1 if any FAIL.
New UI cases (basic and advanced): new/tour (17/19 basic, 18/20 advanced steps, targets visible), new/timeplay, new/chart_view, new/report_summary_des13x (summary t5 = tile), new/stale_results.
Basic only: new/basic_logs (<= 12 lines, show-all), new/gas_warning. Advanced only: new/molar_inlet_<preset>, new/auto_run_length_des13x.
