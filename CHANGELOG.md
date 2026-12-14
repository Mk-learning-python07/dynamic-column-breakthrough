# Changelog

Covers `bt.html`, `bt_engine.py`, `bt_server.py`, `build_exe.py`. For `bt_engine.py`'s
earlier, pre-existing history (function-level physics/unit fixes), see `log.md`.

## v6 (unreleased)

Physics and numerics:
- **Thermal modes** (`thermalMode`, Heat transfer step; Python, C, WebAssembly): `nonisothermal` (full
  bed / wall / ambient model, unchanged default), `insulated` (wall stores heat, no loss to ambient, wall
  ends closed), `adiabatic` (no heat leaves the bed, wall held), `isothermal` (bed at T_feed; the pressure
  balance loses its thermal coupling). Energy closure 0.02-0.04 % in all four modes.
- **Molecular diffusivity modes** (`dmMode`, ABI 17): `feed` (Fuller once at feed T and P, the new
  default), `custom` (`Dm_custom`, e.g. a paper's constant), `local` (Fuller per cell, the earlier
  behaviour; cases saved before v6 load as `local` and reproduce their numbers).
- **Edwards-Richardson axial dispersion corrected** to Ruthven Eq. 7.9:
  D_L = 0.73 D_m + 0.5 v d_p / (1 + 13 x 0.73 D_m/(v d_p)). The earlier formula went to 0.58 v d_p instead of
  0.73 D_m at low velocity (about half the right D_L at low Re, 9 % high at Haghpanah's velocity). Only runs
  that chose this correlation change; the default (0.7 D_m + 0.5 v d_p) does not.
- **Mass balance (reported) corrected** (Haghpanah 2013 Eqs 43-46): the bed inventory is integrated by the
  trapezoid rule over the inlet face, the cell centres and the outlet face with their true values, and the
  outflow (Eq. 45) uses the outlet-face pressure. Before, Simpson's rule placed the cell centres at
  linspace(0, L, N), stretching the profile by N/(N-1): the reported CO2 error was 1.2 % at N 30 (0.6 % at
  N 60) for a solution that conserves mass to about 1e-3 %. Also corrects the reported breakthrough
  loading, the comp-2 balance and the final mean bed temperature. The solution itself is unchanged.
- **Heat of adsorption at the partial pressure**: with *From isotherm*, the site loadings that weight a
  dual-site blend (DSL, DSLF), and DSBET's Clausius-Clapeyron heat, are evaluated at each component's
  partial pressure y_i P in the cell instead of the total pressure. Where a gas is dilute (the leading edge
  of a front) the heat now follows the stronger site. CALF-20 15/30 % CO2: peaks +0.3-0.4 K, fronts within
  0.2 %. No change for single-site models, Constant / Linear modes, or sites of equal energy. Explained in
  the How to use tab.
- **Exact isosteric heat** as a second isotherm-based heat mode for DSL and DSLF (`heatCfg` mode
  `isosteric`): the isotherm's own RT^2 (dq/dT)_P / [P (dq/dP)_T] in closed form, sites weighted by
  q_s theta (1 - theta), minus n RT per site on a concentration basis. The site-energy blend stays the default.
- **Constant k**: the request is rejected unless k is given (> 0) for both components.
- **Basic and Advanced modes**: a header switch (asked once on first launch, then remembered). Basic shows
  the material, gases, feed, column, thermal mode, isotherms and the mass-transfer rate (constant k, optionally
  the same for both components, or the preset's macropore estimate) with D_L from the basic correlation or a
  constant; everything else keeps its value, is still used and is saved. Basic Computed params leaves out the
  solver-level rows. "Same k for both components" works in both modes.
- **Basic mode lists what it hides**: each input step ends with "Also used in this step: n values", a collapsed
  read-only list of the hidden inputs that act in this run (thermal-mode-unused ones left out), with a
  "Change in Advanced" button that opens that step.
- **Presets no longer inherit the previous preset's values**: every material input a preset does not give
  returns to the page default (13X pellet, Haghpanah 2013 Table 3), and the preset note names those inputs.
  Before, choosing Mg-MOF-74 or UTSA-16 after CALF-20 kept CALF-20's density, voidage and heat transfer.
  Leaving the Haghpanah validation preset returns its column, wall, feed and run settings to the defaults.
  Activated carbon now sets the bed voidage from Dantas et al. 2011 (0.52, Tables 2-3).
- **Automatic run length** (always in Basic; "Automatic run length" box in Advanced): no t_run to set. The app
  estimates a length, runs, and checks the end state: outlet y1 within 0.01 % of the feed (adsorption) or below
  0.01 % of it (desorption), with outlet and mid-bed temperatures steady to 0.5 K over the last tenth of the run,
  so the final loading matches the isotherm (adsorption) or the bed is clean (desorption). Not finished: the
  run is repeated at 2x (four times at most, then a warning). Finished before half the run: repeated once at
  1.3x the end-state time. The length used is written back to t_run. Estimate: adsorption 8 t_bt (3 t_bt
  isothermal); desorption 2 t_eq + 3 t_bt, where t_eq is when the y1 = 0.01 % y_feed characteristic leaves the
  column (speed v / (1 + (1-eps)/eps rho_s dq1/dC1) there, Ruthven Eq. 8.10). On the presets the CO2 removed
  in desorption now equals the initial loading (0.00 %) and the adsorbed loading the feed isotherm (0.00-0.17 %).
- **Inlet boundary option, inletBC (Advanced, Feed card "Inlet holds")**: 'velocity' (default, Haghpanah 2013
  Table 2: v = v0 at the inlet face) or 'molar' (mass-flow controller: the face carries the feed's molar flow,
  rho v = rho_F v_F, solved by 4 fixed-point passes on v = v_F (P_F/T_F) T/P). With the velocity inlet the bed
  takes in more than Q_feed by about the pressure-drop fraction (a carbon bed with 0.15 mm particles: 5 % over
  40 s); with 'molar' it takes exactly Q_feed (1.00000). Same face in the rhs, the post-processing (n_in) and
  the C core; case files, the report and the server and browser input checks carry it; the Haghpanah preset
  sets 'velocity'. --verify 168 -> 170 (unknown inletBC rejected; molar face flow = feed).
- **Validation, published results only**: How to has "How the engine was checked" (Ward & Pini 2022, Nguyen et
  al. 2022, Vysyaraju et al. 2024, Zafanelli et al. 2023: loading error, outlet NRMSE, temperature RMSE). The
  digitised data are not distributed (copyright not cleared, no decision taken); the same statement is in
  validation/README.md, VALIDATION.md (and its generator), the repo README and the wiki (Limitations).
- **Documentation for v6** (README, wiki, How to): Windows is the only desktop download (Linux and macOS use the
  web version; the v5 Linux build stays on its release); Using the App gains Basic and Advanced, automatic run
  length, the results tiles with captured by t5, Solver checks, Front / Full, time play, min/g, this session's
  runs and the report summary; The Model gains the thermal modes, D_m modes, the corrected Edwards-Richardson
  form, the inlet option, the mass-balance quadrature, the Python stall rescue, 170 checks, the 40-cell default
  and the grid-ripple numbers; Adsorbent Presets gains the validation case, page defaults for borrowed values and
  the gas-change warning; Isotherm Models gains the Basic list, kJ/mol and b at T_ref; Troubleshooting gains
  grid ripple, the Front view and the PowerShell form of BT_ENGINE. The How to input notes no longer name the
  old "Thermal & Transport" card. Mass balance tab: "mole balance error".
- **Default grid 40 cells (was 30)**, both modes (page, desktop server and browser engine defaults). A sharp front
  narrower than a cell gives the outlet flow a small ripple before breakthrough, one wiggle per cell crossed
  (13X default case: 0.88 % at 30 cells, 0.30 % at 60, 0.05 % at 100; the same with the bed held isothermal, so not
  thermal). Skarstrom shows the same at 30 cells on Nguyen 2022 (0.022 % vs the app's 0.030 %, same period).
  A run at 40 cells still takes about a second.
  The N_grid hint, How to (feed list and a "Grid ripple" paragraph) and the report's outlet-flow note say 40 and
  explain the ripple.
- **Checklist round 2**: ui_checks gains 27 checks (3.10, 5.20, 10.10, 13.50-13.57, 17.50-17.64; 12.23 now matches the
  Windows path), 140 in all; checks_windows.txt marks stress-covered items [S], obsolete ones [-] and the visual ones
  "LOOK", leaving the build, exe, update panel, local-data and old-case items for a person. Validation upload: a
  toast now names skipped or suspect rows (e.g. "3 row(s) had an unreadable time value and were skipped"), not
  only the Logs tab.
- **Basic for materials chemists**: (1) Basic always offers Langmuir, DSL, Sips, DSLF, Toth and Henry; Sips, DSLF
  or Toth on an extended-Langmuir preset switches the mixing rule to IAST with a toast. (2) Energies in J/mol or
  kJ/mol (display only, stored J/mol; bounds scale), loadings labelled mol/kg = mmol/g, and "b at a reference
  temperature" fills b0 = b(T_ref) exp(dE/RT_ref). (3) Inner-diameter box beside r_in; the mass of adsorbent is
  editable and sets rho_s; a note that the default column is the 200 g 13X column and lab columns run at 5-50
  SCCM. (4) Breakthrough tile, report summary and session list give the amount captured by t5 (mmol/g, share of
  q*); charts can plot time per gram (min/g). Basic starts isothermal (no heat-transfer data needed), Advanced
  keeps non-isothermal; the temperature tile and report say when a run is isothermal. Fixed: the X-axis switch
  cleared the Front/Full marking; the report summary said "CO2" whatever the gas. ui_checks 17.42-17.44.
- **Local stress round 2 (Windows, 15 workers)**: engine C 137/137, Basic UI 73/73, Advanced UI 56/56. Python
  engine 136/137: sweep/haghpanah/des/adiabatic/N60 takes 264-278 s even run alone and passed the 300 s case
  limit with 15 workers sharing the CPU; the Python engine now gets 900 s per case (C keeps 300 s).
  autochecks/ui_checks.py stopped at "server did not come up in 90 s": it redirected the server's output to a file
  without PYTHONUNBUFFERED, so on Windows the "Open http://..." line sat in the buffer. It now sets
  PYTHONUNBUFFERED and BT_NO_BROWSER, writes server.log into its run folder and shows its tail on failure;
  bt_server flushes that line itself.
- **Stress server stays up**: the local Windows run lost every case after adv/isotherm/DSBET. Its solve took
  1.1 s, but the page sent no heartbeat for an hour (PC asleep), so bt_server's auto-exit closed it and the next
  29 cases hit a refused connection. The stress server now runs with BT_NO_AUTOEXIT=1, and each worker checks its
  server before every case and starts a new one if it does not answer.
- **This session's runs**: every completed run is listed on the Case library tab (inputs and summary: t5, t50,
  peak or lowest T, mole balance errors, run length), named from the inputs as
  preset_mode_yF_QF_T_P_thermal_N_HHMM. Kept in sessionStorage, so the browser erases it when the tab closes;
  curves are not stored (Re-run solves again). The same inputs again move the entry to the top. Keep copies the
  inputs to the Case library; Save Case uses the same name when the name box is empty. PRIVACY, wiki and How to
  say so. ui_checks 17.41.
- **Validation upload, time column**: a file with no time header (e.g. sample, y_out, T_C) was read with y_out as
  time, because short names ("t") matched any header containing the letter. Short names now match the header's
  first word only, temperature headers are never taken as time, and such a file gets the "Could not find a time
  column" message.
- **Narrow screens**: below 760 px the header tools wrap onto their own centred row; at 390 and 600 px the page no
  longer scrolls sideways (it was 718 px wide).
- **Preset edited**: changing an isotherm value of a preset sets the picker to Custom and the yellow note reads
  "Edited from the X preset." instead of keeping the preset's own text.
- **Checks automated**: autochecks/ui_checks.py runs 110 items of checks_windows/linux.txt in Chromium (marked
  [A]) and writes Y/N with a note into a copy; run.sh/run.bat --ui. Out-of-date items fixed (AC t_run warning,
  CALF-20 stays Competitive, tour counts 17/18, mole balance error under 0.1 % at N 30).
- **Stress suite in parallel**: stress/ runs on N-1 workers with a tqdm progress bar (detail in run.log and
  worker_<k>.log), a per-case timeout that replaces a hung worker, and new UI cases for the tour, time play, chart
  view, report summary, stale results, Basic logs, gas warning, molar inlet and automatic run length.
- **Last desktop release**: 2026.09v6 is the final PyInstaller build (README, wiki Limitations, v7 plan); v7 moves
  to a hosted API behind the web interface and keeps v6's field names for two components.
- **Tour, both modes**: steps carry their mode (Advanced only: mixing rule, reality check; Basic only: "Also used")
  and Basic wording where it differs (run length is automatic; mass transfer is Macropore or Constant k). New
  steps: Basic or Advanced, gas pair (changing a gas keeps the preset's isotherms), thermal mode, Checks, and
  after a run the result tiles and the chart view. The run-length step no longer describes the old fixed
  4-6x band. Steps whose target is absent are skipped and counted out (17 / 18 steps before a run, 19 / 20 after).
- **Time play** (static/js/15-timeplay.js): a slider, Play (1x, 2x, 4x) and Reset under the chart toggles draw
  every result chart up to time t with a cursor, and read out y1, y2, T at the outlet and the last-cell loading
  at t. Both modes. Bed-profile animation (part 2) is planned for v7 (archive/v7-wip/README.md).
- **Report summary** (both modes, before section 1): what was run in one sentence; t5 (bed clearing for
  desorption), t50, t_bt, loadings against q* at feed (removed vs initial loading for desorption), temperature
  extreme, run length and whether it was automatic, mole balance errors, solver; where each material input came
  from (the preset's source, 13X defaults, or entered); and the model-prediction note.
- **Basic logs**: the Logs tab lists what each run did (input check, run, feed, run length and extensions,
  result, mole balance error, warnings and errors); "show every solver message" gives the full log; the server
  process log is Advanced only. Result line: "Mole balance error" (was "Mole conservation").
- **Citations** (references.json, the one source for app, report and wiki): all 27 DOIs resolve to the cited
  paper (Crossref, 2026-12-13), none retracted (SciPy 1.0 carries an author correction); Leva & Grummer (1948)
  gains its DOI 10.1021/ie50459a012; "used for" notes updated for v6 (Ruthven Eq. 8.10 / 8.13 in the run length,
  Haghpanah Table 2 velocity inlet and Table 3 defaults, carbon / Mg-MOF-74 / UTSA-16 borrowed values, CVODE
  stall handling). make_refs.py regenerated 00-references.js, wiki/References.md, bt.html, publish-wiki.sh.
- **Basic mode, nothing oversold** (review of every Basic screen):
  - Changing a gas after picking a preset kept the preset's isotherms silently (CH4 on the 13X preset ran CO2
    adsorption under the name CH4). Checks now warn until that component's isotherm is edited.
  - Presets that borrow bed, particle or heat-transfer values (Mg-MOF-74, UTSA-16: isotherms only; carbon:
    some values) say so in a visible line under the preset, not only in the collapsed citation note.
  - "Load validated preset" -> "Load a literature preset"; the preset hint and the tour say "published".
  - "Can I trust this run?" -> "Solver checks", with the line "A model prediction from these inputs: check it
    against measured breakthrough data before using it for design."
  - The outlet-cell check is scaled by the feed loading: a cleaned bed read 12 % (two tiny numbers).
  - Mass balance cards say "Simulated" (were "Measured"), describe the adsorbed-phase loading and say the check
    is against the run's own isotherm inputs; the beta note no longer calls breakthrough time "reliable".
  - A run-length warning from the hidden t_run box no longer counts in Basic (automatic run length).
  - Charts open on the front ("Show: Front | Full run" beside the x-axis toggle, with the window stated): the
    run continues to 0.01 % for the loadings, which put a 13X desorption front in the first 3 % of the axis.
  - How-to: desorption text updated for the automatic run length; status bar shows the elapsed time of runs
    shorter than a second.
- **Python engine stall rescue**: a CVODE run whose rhs calls advance less than 0.1 % of the run over 20 000
  calls is stopped and re-run from t = 0 with the BDF order capped at 3, then 2, before the LSODA/BDF
  fallbacks (solver['order_capped_at_s'] records it, as on the C engine). Beds with a very small pressure drop
  per cell (< 1e-6 of P) could crawl for 20+ min: a CALF-20 case at 8.6 bar and 76 C now takes 20 s (stall
  caught, then 2.2 s at order 3); a carbon case that needs order 5 (4-11 s) still gets it, which is why the
  order is not capped up front. The C engine already survives these through CVODE's stability-limit detection.
- **Stress suite**: the engine sweep doubles a run (up to twice) that has not reached its end state, as the
  app does; CALF-20 adiabatic adsorption holds a 55.6 C plateau at 93 % of the feed until its thermal wave
  leaves (5-8x t_bt) and reaches the feed by 10-12x.
- **Diagnostics**: the "peak |velocity|" log line and the solver-failure note give the peak as a multiple of
  v0 (they said m/s; a 51.6 there was 51.6 x v0, the start-up surge).
- **Case files and results**: loading a case keeps its t_run (the mode switch reset it to 11922 / 250370 s);
  a run whose inputs changed afterwards is marked stale (banner, dimmed tiles) and Save Case then stores the
  inputs only; loading a case without results clears the old experimental-data overlay; "Automatic run
  length" and "Same k" are saved and restored. Cancel does nothing when no run is going; a cancelled or failed
  automatic extension keeps the last completed run on screen; leaving the Haghpanah preset resets t_run.
- **Adsorbed-phase loading, q_solid (ABI 18)**: mass-balance dicts carry q_solid, the change of the solid
  inventory only. q_bt (moles accumulated / adsorbent mass) also counts the gas held in the bed voids, which
  read 0.005 mol/kg on 13X and up to 1 % of the swing on the carbon; tiles and the equilibrium-agreement rows
  now use q_solid, and the Results card lists both.
- **Desorption suggestion in Advanced** uses the same estimate (band 0.75-1.25x of it) instead of a fixed 8-12x
  t_bt, which ended the 13X desorption with 1.7 of 4.3 mol/kg CO2 still on the bed. Adsorption stays 4-6x.
  Switching mode sets t_run to the band's middle.
- **Fixed: CO2/He (and Ar, Kr) could not run.** The noble-gas component is a zero-capacity SSL (qs = 0), and the
  page, the server and the browser engine's input checks all rejected qs = 0; parameters of a noble-gas
  component are no longer range-checked.
- **Loading tiles are judged at feed conditions** (feed y, P, T). Desorption: the CO2 tile shows how much
  left the bed ("CO2 removed") against the initial loading, q1* at feed; the gas-2 tile shows its final
  loading against pure gas 2 at feed P and T. A loading above the feed-condition value (bed ended cooler than
  the feed) is chipped "above feed equilibrium" instead of "well short". A cleaned bed that reads a hair below
  zero from the outlet-flux integral shows 0.
- `--verify` 144 -> 168 checks, both engines (D_m modes, Haghpanah mass balance < 0.05 % at N 30,
  Edwards-Richardson limits, constant k per component, exact isosteric heat).

Interface:
- **Seven colour palettes** with a picker beside the light/dark toggle, kept between sessions: Ink and
  Indigo (default), High-Contrast Crisp, Process Control, Academic Monograph, Precision Slate, Green and
  Gold (the v5 scheme) and **Accessible** (colour-blind safe series chosen under protan/deutan/tritan
  simulation, AAA text, every series with its own line style and marker so charts read in greyscale).
  Layered contrast targets for cards, sub-panels, input wells, dividers and selected states.
- Reports and chart exports use the selected palette's light colours on white.
- Measured thermocouple columns T1..T4 are drawn in their own probe's colour; the custom probe has its own.
- Credits name the C engine's bundled runtimes (SUNDIALS, Zig runtime, wasi-libc, mingw-w64 start-up);
  licence text: MIT for the software, CC BY 4.0 for the documentation.

## 2026.09v5

Gates and numbers for every step (`c_pipe_p1`..`c_pipe_p7`, `w_1`..`w_7`) are in `tests/CHECKPOINTS.md`.

- **C engine, default** (`core/`, `bt_core_bridge.py`, ABI 15). Case builder (`bt_case.c`), rhs
  (`bt_core.c`, all 13 isotherms, IAST/competitive, heat, MTC, Ergun, WENO), Jacobian set-up
  (`bt_jac.c`), CVODE driver (`bt_solve.c`, SUNDIALS 7.9.0 bundled, BSD-3; band LU half-bandwidth 17 in
  cell-major order; KLU dropped, LGPL) and post-processing (`bt_post.c`). `BT_ENGINE` unset -> C,
  `=py` -> Python (`run_case_py`); C core not loadable with `BT_ENGINE` unset -> Python run plus a result
  warning; `=c` -> the load error is raised. C vs Python: per-function parity 1e-12 (S1-S4), rhs replay
  (S5), whole runs as jittered ensembles, Welch t <= 3.5 (P5: 9/9, max 2.22 on Windows). Windows
  speed-up 7-31x (13X ads 11.1 s -> 0.39 s). v4 Python vs v5 Python vs v5 C on 13X/AC ads/des:
  t5/t50 within 0.006 %. The C engine has no LSODA/BDF fallback; `BT_ENGINE=py` keeps them.
- **CVODE stability limit detection on** (both engines). Fixes the hot-feed odd-even pressure stall.
  **Stall restart:** 5000 steps advancing < 0.1 % of the run -> CVodeReInit at the current state with
  max order 4, once (`solver['order_capped_at_s']`, UI note). **Budgets:** 200 MB recorded trajectory
  (Python: `max_record_steps(N)` as the CVODE step limit; was 500 000 steps) and 900 s wall clock ->
  status -1003 with a message. IDA tried and dropped. Scans with realistic micropore Dc 1e-15..1e-12:
  598/600 finish; the 2 left have dP/P per cell 4e-8 and 9e-8.
- **y1 < 0 continued by point reflection** (both engines): q(-a) = 2 q(0) - q(a) for a < 1e-5, then a
  straight line with the secant slope; K1 and heat at the mirror point, K2 reflected about K2(0). Removes
  the kink that failed Newton on almost every step ahead of a fresh front (exact Jacobian, rtol 1e-8,
  softplus, smoothstep did not). Reported y1 in (-1e-5, 0) -> 0 (`clamp_reported_y1`); below -1e-5 kept
  and warned. `tests/parity_neg_y1.py`.
- **Low pressure drop warning** (`pressure_drop_warning`, `Case.dP_cell_rel`): per-cell Ergun dP/P <
  1e-6 'Low pressure drop' (may be slow), < 1e-7 'Very low pressure drop' (3 of 6 such scan cases
  stalled). Names a higher feed flow, smaller particles or a longer column (not a higher P_feed: dP/P
  per cell falls ~1/P^2 at fixed Q). Printed before the solve, appended to a failure message,
  `meta['warnings']`, `meta['dP_cell_rel']`, `meta['dP_bed_Pa']`. Outlet pressure stays P_feed by
  design (no P_out input).
- **Mass-balance warning** (`mass_balance_warning`) when the closure residual is < 0.5 % of the flow
  through the bed: the relative error is against a tiny uptake, not a lost amount.
- **UI:** result warnings as a toast and in Logs (yellow); Computed params row 'Bed pressure drop at
  feed'; P_feed tip says the outlet is held at P_feed; Logs and Computed params name the engine.
- **Report section 2 'Binary equilibrium'** (`mixingRuleHtml`, `mixRuleName` in 11-report.js): IAST or
  extended single/dual-site Langmuir with the equations as `competitive_solve` evaluates them, the
  same-numbered-site pairing, the equal-capacity consistency check with numbers, q1*, q2* and S12 at
  feed (adsorption). Mixing-rule labels in the results table, MTC table, equations table and loading
  insight follow the run (were fixed 'IAST').
- **Web version** (`web/`, `core/bt_wasm.c`, `tools/build_web.py` -> `dist-web/`). C engine as
  WebAssembly (zig cc wasm32-wasi reactor, 221 KB, names stripped) in a module Web Worker; JS twins of
  `prepare_request`, input validation, `params_to_struct`, `assemble_result`, warnings and
  `result_to_json`, gated byte- or character-identical against Python (W1-W3); `web/bt_web.js` answers
  the page's `/api/*` calls in the browser, so the UI code is shared. Every asset carries
  `?v=<content hash>`. Playwright sweeps W4 and W6 (offline, under a sub-path). Hosting: GitHub Pages,
  `gh-pages` branch of the public repo, pushed by `publish-web.sh`. Header 'Desktop app' link (web
  only); How-to privacy note true for both builds; wasi-libc in Credits.
- **Build:** `build_exe.py` preflight loads `core/bt_core.{dll,so,dylib}` and checks the ABI, bundles it
  at `core/`, checks the bundle after the build; Linux onedir drops the host's libstdc++/libgcc_s (the
  system copies are used). Linux release built with python-build-standalone (uv) and manylinux wheels,
  C core by `zig cc -target x86_64-linux-gnu.2.28`: highest glibc symbol in the bundle 2.27.
- `--verify` 139 -> 144 checks, both engines.
- **CALF-20 preset uses competitive (extended-Langmuir) mixing** (was IAST),
  as in Nguyen et al. (2022). Competitive CO2 loadings match the paper's
  measured binary loadings (Fig. 7) within 1.5 % at y_CO2 0.05-0.80; IAST
  agreed within 1.2 %. N2 co-adsorption is under-predicted by both rules.
  Engine `CALF20_PRESET` matches; 139/139.
- **CALF-20 preset back to molecular diffusion only** (Knudsen off, no preset
  pore radius), as in the paper. Knudsen at r_pore 71.9 nm moved tau50 by
  less than 1 % in every validation run.
- **Local CALF-20 validation** ("CALF20 Validation Dataset/", git-ignored;
  checks section 15): the paper's Fig. 5 adsorption runs (5/15/30 % CO2) and
  Fig. 7 loadings, simulated with the Table 2 column and the Table S1
  conditions (100 ccm; T 23.4 / 20.3 / 21.8 °C; 0.97 / 0.97 / 0.98 bar).
  tau50 -4.9 / +12.1 / -0.2 %, R2 y/y_feed 0.974 / 0.892 / 0.996. The 15 % curve integrates to
  1.75-1.99 mol/kg against 2.10 in Fig. 7, which accounts for its late front.

## 2026.09v4 (released)

- **Thermal Peclet number fixed (engine).** `Pe_h = eps*v0*L*rho_g*Cp_gas/k_z`
  now uses the molar gas density `rho_g = P*P0/(R*T*T0)`; the code carried only
  the ratio P/T, dropping `P0/(R*T0)` (38.7 mol/m³ at the base case, Pe_h 4.2
  instead of 162.6). Pe_h sets the inlet Danckwerts face temperature, which was
  tracking the hot first cell. One helper, `thermal_peclet`, in the rhs,
  post-processing and `--verify`. Base case: t50 1790 -> 1709 s, peak T
  unchanged, closure 0.07 % / 0.005 %, 139/139 checks.
- **Two-page UI replaces the sidebar layout.** Six-step Inputs (last: Run
  setup with case name, t_run, N_grid), live red/yellow step flags from the
  pre-flight rules, Results with every v4 tab, How to page, Case menu, new
  palette, responsive. Old page in archive/ui-v4-2026.09/.
- **Review follow-ups.** Results summary tiles and trust line, side-panel
  checks, inline messages under flagged fields, gas-pair chips, value + unit
  boxes (display only; cases stay in base units), isotherm preview, Okabe-Ito
  chart colours. Inter and IBM Plex Mono bundled in vendor/fonts (OFL-1.1);
  the Google Fonts link is gone.
- **Feed flow units.** `Q_feed` takes SLPM, SCCM, NLPM, NmL/min, SCFH, SCFM
  (standard/normal, editable reference T_ref/P_ref: S* 0 °C, N* 25 °C, SCF* 60 °F,
  all 1 atm), LPM, mL/min, m³/h (actual, at feed T,P) and mol/s, mmol/min.
  The browser converts to SLPM (0 °C, 1 atm) before the payload, so the engine
  is unchanged; a readout shows the SLPM equivalent and the resulting
  interstitial v0. The v0 input is labelled interstitial. Unit + refs save with
  the case; cases without them load as SLPM.
- **Custom D_L [m²/s].** New `dispModel: 'custom'` with `DL_custom`, held
  uniform along the bed (engine, server bounds (0, 1], UI card + field,
  prefilled from the current correlation). +3 verify checks (127).
- **Experimental overlay on the Normalised Outlet Molar Flow chart** when the
  upload has both y_out and q_out: (q_out·y_out)/(Q_feed·y_feed), SLPM basis,
  with RMSE/MAE/R² in the validation tab.
- **y_Feed = 1 accepted.** Solved as y1 = 1-1e-4, y2 = 1e-4 (Y_FEED_MAX, engine
  + browser; server upper bound now inclusive; meta keeps y_Feed_input). Found:
  on the Zeolite 13X preset any y1 >= ~0.8 fails in CVODE at t~1 s with
  N_grid = 20 (constraint / corrector failure at the inlet front), pre-existing
  and independent of the clamp; N_grid >= 30 runs (y=1, N=30, 6000 s: mb1 0.38%,
  mb2 closure 4.3% vs n_in). Run header + toast warn when y1 >= 0.8 and N < 30.
- **Validation upload units.** q_out in any Q_feed unit (default "same as
  Q_feed", incl. its T_ref/P_ref) and T in °C/K/°F, chosen on the Experimental validation tab or
  written in the header (`q_out [SCCM]`, `T1 [K]`, header wins). Raw values are
  kept and converted in the browser to SLPM / °C before any chart, fit or mass
  balance; changing a unit re-converts and redraws. Template follows the
  selected units; status line, log and report section 8 state the units read.
  Median-temperature sanity warning (> 200 °C looks like K).
- **Trace Comp 2 (y_Feed -> 1).** y2 = 1 - y1 is not a state and y1 had only
  a >= 0 constraint, so y1 > 1 flipped IAST to its pure branch mid-solve. The
  isotherm now sees y1 clipped to 1 - 1e-6 (Y1_ISO_MAX; inactive below that, so
  earlier cases are unchanged). Adsorption with y2_feed < 1e-3 (Y2_TRACE) is
  flagged `trace2`: t_bt,2 n/a, Comp 2 equilibrium deviation "not assessed",
  Comp 2 closure vs max(n_in, n_out) (pure CO2: 4.3% -> 0.71%). 1e-4 floor
  keeps x2 ~2 orders above atol. +10 checks (verify_pure_feed; 138).
- **Solver robustness (v4_dev_4): slow and stopping edge cases investigated and
  addressed.** Mainly concentrated feeds at start-up. Cause: with an
  adsorbing carrier (N2-saturated bed), CO2 displaces N2 faster than it is
  taken up -> P to ~1.26 P0 within 0.05 s, then collapse below P_out; the very
  permeable default column turns that into face velocities of +65 / -55 v0.
  Reversed faces (fv < 0) broke the forward-only WENO stencil (y1 -> -0.77).
  Fix: direction-aware upwinding in make_rhs() - a face with fv < 0 takes its
  y1/P/T value from the mirrored stencil weno_int(u[i+2], u[i+1], u[i]);
  fv >= 0 faces untouched. Always on. Plain WENO still fails for these cases
  with 900 s and the full CVODE->LSODA->BDF chain (LSODA uses the whole 420 s
  budget). Preset sweep (default column, N 30, y1 0.25-0.9999, IAST and
  competitive): 43/43 run, mb1 0.1-0.8%; identical to plain WENO where plain
  worked (1e-4 in y, 0.01 K). Ruled out: steady-P IC, molar-flux inlet, feed
  ramp, unconstrained CVODE, LSODA, check-valve outlet, clean bed (worse with
  N2 in the voids), Van Leer (same result, needs the same direction logic).
- **Zeolite 13X defaults to competitive (extended DSL).** Presets now carry
  their mixing rule (IAST unless stated); 13X shares one pair of site
  capacities across both gases. IAST releases ~2x more N2 at trace CO2, which
  is what made the start-up surge large. Old cases without isothermMode still
  load as IAST. Engine ZEOLITE13X_PRESET (verify only) unchanged.
- **Competitive clamp fix.** competitive_solve() clamped q to 1e-8 via
  _clamp_q; at y_i = 0 that made q*/C ~ 1e4 ahead of the front, collapsing the
  macropore LDF constant ~4 orders and jamming the front: silent wrong runs
  (CALF-20 0.25, UTSA-16 0.9999: x1 = 12.7, 250 C, mb1 30-38%, reported ok).
  Now _clamp_q0 (>= 0, exactly 0 at y_i = 0, as IAST). +1 check (139).
- **Jacobian sparsity +2 offset (v4_dev_5).** A reversed face j+1/2 reads
  u[j+2], so the CVODE sparsity stencil is now (-2, -1, 0, 1, 2); the old
  (-2..1) pattern left those entries out (Newton still converged, results
  unaffected: t5/t50/mb1 identical to 0.1 s / 0.001% on 5 cases). 139/139.
- Checked alternatives to direction-aware WENO, none adopted: plain WENO at
  N 40/50 rescues 2/11 and 0/11 (non-monotonic); central FDM at N 150
  (Pe/N 1.8) runs 11/12 but stalls on CALF-20 IAST 0.9999, needs N > Pe/2 and
  exceeds the N_grid <= 100 cap; inlet/outlet volumes + valves need ~50 mL /
  0.1 bar to work. Grid convergence: N 30 puts t5 2-3% early vs N 150 (both
  schemes agree at N 150 within 0.2%) - consider a higher default N_grid.
- Note: the "use N_grid >= 30 for y1 >= 0.8" warning predates the fix; N 20
  now runs those cases - revisit.
- Upload gate carries the q_out / T unit dropdowns, synced with the Experimental validation tab.

## 2026.09v3 (in test)

What changed for a user, since `2026.09v2`. The per-file notes below are the
running technical record and are not organised by release.

- **Re-issue 2026-09-23.** Default axial dispersion back to Ruthven Eq. 7.6
  (`DISP_DEFAULT = 'r76'`; the Wakao default was an oversight). All citations
  now come from `references.json` via `make_refs.py` (wiki References page,
  Credits, preset source notes, `static/js/00-references.js` for the citation
  box and report section 9); `build_exe.py` preflight fails if they are stale.
  Wrong SciPy DOI, CALF-20 source, SuperLU_MT entry and "Holman & Lloyd"
  corrected.

- **The solver no longer has a single point of failure.** CVODE is still the
  primary integrator, but a run it cannot converge is retried with SciPy LSODA
  and then SciPy BDF over the same equations. A run that needed a fallback says
  so in the toast, the Logs tab, Computed Params and the exported report,
  because the fallbacks do not enforce the non-negativity constraints CVODE
  does. `BT_SOLVER=cvode` restores the old behaviour.
- **Outlet flows in the CSV export**: `v_out [m/s]`, `OutletComp1Flow [SLPM]`
  and `OutletComp2Flow [SLPM]`, built from the same flux term the mass balance
  integrates. 17 columns, 18 with a custom temperature probe.
- **Competitive mode and a Toth preset no longer produce a 500.** Picking a
  preset whose isotherm that mode cannot solve switches the app to IAST and
  says why; doing it by hand is refused by the pre-flight check.
- **A run whose `t_run` is more than 100x its breakthrough time is flagged** —
  correct, but drawn as a vertical line against the axis, which reads as
  broken. Activated Carbon at the 12000 s default is the case that prompted it.
- **The tab bar wraps** instead of hiding tabs behind a scrollbar that was not
  drawn, which put "How To Use" out of reach once experimental data added an
  eighth tab.
- **Shutdown after the last tab closes** takes a short grace period, so
  reloading a tab does not stop the application. `BT_EXIT_GRACE` /
  `BT_SHUTDOWN_LIMIT` override the timing.
- **A tab that finds others open says so once** — they share one server and one
  solve queue.
- **Every solve logs its full configuration** (`[simulate] config -- ...`), so a
  failure can be diagnosed from the log alone. The preset name never identified
  a run, because the page sends every field individually.
- **macOS**: `build_macos.command`, double-clickable and needing no conda, plus
  `checks_macos.txt`. `build.sh --package` produces a `ditto` zip of the `.app`
  on macOS and a `.tar.gz` on Linux.
- **`autochecks/`**: 81 headless checks (engine, frontend, server API) that need
  no browser and no build.

## bt_engine.py

- **`ACTIVATED_CARBON_PRESET` missing its own physical properties**: silently inherited
  `rho_s`/`Cp_s`/`epsilon_p`/`tort`/`r_p` from `ZEOLITE13X_PRESET` via the dict
  comprehension -- physically wrong, since AC and zeolite are different materials. Fixed
  using the actual values from the preset's own source paper (Dantas et al. 2011, Table 1):
  `rho_s=1138`, `Cp_s=880`, `epsilon_p=0.46`, `tort=2.2`, `r_p=1.9mm` (was silently using
  Zeolite's 1130/1070/0.35/3.0/1.0mm). Confirmed this is the correct source paper by
  matching Table 8's Toth parameters exactly against the preset's existing `comp1`/`comp2`.

- **`GAS_SHOMATE` + `shomate_cp()` / `cp_gas_mixture()`**: NIST-JANAF Shomate-equation gas-phase
  Cp for all 13 supported gases, mole-fraction-mixed for a feed composition. Backs the new
  `Cp_gas` NIST validator (see `bt.html`/`bt_server.py` entries). CO2's coefficients are
  fetch-verified against the live NIST WebBook; the rest are from the same standard Chase
  1998 tables but weren't individually re-fetched (the WebBook's session-based caching made
  per-gas fetches unreliable in that session) — worth a spot-check if a specific value
  matters for a publication. Verified: CO2 (37.13), N2 (29.12), Ar (20.786, exact,
  T-independent) all match published reference values; the app's own 25% CO2/75% N2 default
  feed gives 31.1 J/mol.K via Shomate vs. the UI's existing 30.7 default (~1.4% apart).
- **`get_psat_water()` + `WATER_ANTOINE_RANGES`**: water's saturation vapor pressure via the
  NIST Antoine equation (fetch-verified against the live NIST WebBook), piecewise over four
  non-overlapping temperature ranges (Bridgeman & Aldrich 1964 below 379K, Liu & Lindsay 1970
  above). Verified against known reference points: 101,291 Pa at 373.15K (vs. 101,325 Pa,
  the actual boiling point) and 3,166.7 Pa at 298.15K (vs. ~3,169 Pa reference) — both within
  ~0.1%. Prepared ahead of a future humid-feed capability; not yet wired into
  `build_case()`/`run_case()`.

- **`Cp_gas` / `Cp_ads` unit bug**: `Cp_ads = Cp_gas` requires both in *molar* basis
  (`om2`'s energy-balance term divides by the universal gas constant `R_GAS`, which is
  inherently molar). A prior attempt to convert `Cp_gas` to mass-basis broke this shared
  assumption — `bt.html` now sends `Cp_gas` unconverted, and `bt_engine.py` is unchanged
  from its original, correct form.
- **CVODE `first_step`**: SUNDIALS' own initial-step-size estimate depends in part on the
  requested `t_out`, so a longer `t_run` could produce a larger initial guess for the same
  early, sensitive transient (from the uniform initial pressure profile) than a shorter
  `t_run` would — explaining a real convergence failure seen only at longer run lengths.
  Fixed with an explicit, `t_run`-independent `first_step` in the solver options.
- **Dual mass-balance reference**: `eq_loading()` now accepts an optional `T_K` (defaults
  to `T_Feed`, preserving prior behavior). `run_case()` uses this to add a second reference
  point — equilibrium at the bed's actual final temperature — alongside the existing
  isothermal-`T_Feed` one, since the two diverge whenever `T_amb != T_Feed`. Both exposed as
  `err_pct` / `err_pct_actualT` in `mb1`/`mb2`.
- **Buffer reuse + IAST warm-start** in `make_rhs()`: per-cell work arrays allocated once
  and reused via closure instead of `np.empty()` on every call; IAST Newton solve seeded
  from the previous call's converged state where valid. Both verified to leave results
  unchanged, only faster.
- Comment cleanup: trimmed several docstrings/inline comments that had accumulated
  investigation narrative rather than staying as concise reference documentation.
- **`CALF20_PRESET`**: new preset from Nguyen et al. (2022), Chem. Eng. J. 442, 136263 --
  its own Table 2 (`rho_s=570`, `Cp_s=1371`, `epsilon=0.4`, `mu`, `k_z`, `h_in`, `h_out`,
  all directly from the table). `Cp_gas` converted from the table's mass-basis NIST values
  (CO2=841, N2=1040 J/kg.K) to molar (30.32 J/mol.K at y_Feed=0.15) -- cross-checked against
  `shomate_cp()`: both agree to within 0.3%, independently validating both sources.
  **Isotherm**: uses `bt.html`'s existing `calf20_co2n2` preset's DSL (CO2) / SSL (N2)
  parameters (confirmed to be the same material/fit, per your own confirmation) --
  cited there to a companion paper (139550) rather than 136263 (this preset's other
  properties' source), but not re-fit here since it's the same underlying material.
- Also found: `ZEOLITE13X_PRESET`'s own internal `Cp_gas=1010` is still mass-basis, not
  molar -- the earlier `Cp_gas` fix only corrected the `bt.html` transfer path (which always
  overrides this via `body` in `bt_server.py`, so real UI runs are unaffected), not this
  preset's own value when used directly (e.g. in Python testing). Not fixed here to avoid
  scope creep into re-verifying established baselines -- flagged for a future pass.

- **Default-case `.json` presets + matched validation data**: `.json` files for all three
  materials (`bt.html`'s "Load Case" schema exactly, `Cp_gas` confirmed/kept molar), the
  AC and CALF-20 ones built to match a specific validation CSV's exact operating
  conditions and column geometry (not the generic default geometry) -- load the preset,
  upload the matching CSV, direct solver-vs-experiment comparison. AC preset **verified**:
  ran it through the same parameter-translation path `bt.html` uses, got a CO2
  half-breakthrough time of 113.7 min vs. the paper's own reported ~100-115 min.
- **CALF-20's dimensionless time axis corrected**: the SI's "Time [-]" column is
  `tau = t/(L/v0)`, not minutes (an earlier version of this dataset wrongly assumed the
  latter). `Q_Feed=100 sccm` confirmed via the paper's own Supplementary Table S1 (provided
  directly) for the CO2/N2 adsorption runs specifically -- resolves the preset's earlier
  `Q_Feed="TODO"` placeholder. Cross-checked by directly simulating the corrected preset in
  `bt_engine.py` and comparing predicted vs. converted-data breakthrough timing -- landed
  within a reasonable range, not an order-of-magnitude mismatch. That same 100 sccm does
  **not** carry over to the single-component Figs. 3/4 runs (confirmed wrong for those by
  the same direct-simulation check -- ~150x mismatch) -- those are now shipped with time
  left as raw, unconverted `tau`, clearly labeled, rather than guessing a second flow rate.
  Desorption (Fig. 6) dropped entirely -- the paper's own Supplementary Table S2 confirms
  it uses a helium purge, a 3rd component this app's 2-component model can't represent.

- **Fixed `rho_s`/`Cp_s`/`k_z` default values**: didn't match the paper (Haghpanah 2013)
  everything else on the form was already sourced from -- were 1010/856/0.28, corrected to
  1130/1070/0.09 to match Table 3 exactly.
- **Default material property reference table**: new section in How To Use, citing the
  exact source (paper, table) for each preset's `rho_s`/`Cp_s`/particle properties/isotherm,
  plus a warning that these don't auto-update for a custom (non-preset) isotherm choice.
- **Bug audit pass -- fixed a silently-stale `Cp_gas` in `ACTIVATED_CARBON_PRESET`**: its
  dict-comprehension inheritance from `ZEOLITE13X_PRESET` didn't exclude `Cp_gas`, so it
  silently carried over Zeolite's own (separately-flagged, mass-basis) value of 1010
  instead of the correct molar value for this preset's own y_Feed=0.15 -- a 33x error.
  Computed and set explicitly to 30.323 J/mol.K. Confirmed measurable impact on a real
  solve (peak outlet temperature rise roughly doubled once fixed). The bt.html side of
  this same preset had an analogous, more severe issue -- see its own changelog entry.
- **Noble-gas (He/Ar/Kr) edge case: skip IAST, fall back to single-component isotherm.**
  These gases don't adsorb appreciably on the sorbents this app targets, but the existing
  2-component IAST Newton solver wasn't built for a genuinely-zero-capacity component:
  traced analytically and confirmed empirically that it drives the solver into a
  near-singular Jacobian every RHS call -- a real test case (CO2/Ar-like config) went from
  ~5s to 66.75s (12.6x slower) for the same N_grid, though it did NOT actually produce
  NaN/Inf thanks to existing `_clamp_q`/`_clamp_psi` floors (an initial concern that turned
  out not to be the real problem here). Added a `sat_cap()`-based check to `iast_solve()`
  and `iast_solve_vec()`: when either component's own declared saturation capacity is
  ~0, skip the Newton solve entirely and compute the other component's single-component
  isotherm directly at its own partial pressure -- confirmed against the full Newton
  solve's own converged answer to 7 significant figures before relying on it, and confirmed
  it restores the ~5s runtime. Separately, added `INERT_GASES = {'He','Ar','Kr'}` (Kr
  included as a judgment call -- adsorbs more than He/Ar but still negligible next to
  CO2/N2 at this app's operating temperatures; Xe deliberately excluded, and isn't in
  `GASES` either) and made `build_case()` force any component whose gas identity is in that
  set to zero-capacity isotherm parameters, REGARDLESS of whatever isotherm was otherwise
  configured for it -- confirmed this override fires correctly even when the component's
  isotherm was left with real, unmodified adsorbing-gas parameters (e.g. switching only the
  gas dropdown from N2 to Ar without touching N2's leftover DSL isotherm).
- **Noble-gas follow-up: force K (LDF mass-transfer coefficient) to exactly 0 too.** With the
  inert component's loading already forced to exactly 0 (previous entry), `compute_MTC()`'s
  own `ratio()` floor (`max(Q, 1e-12)`) was dividing that tiny floor value against a real,
  non-tiny concentration, driving K toward ~1e12 -- numerically meaningless (there's no real
  mass-transfer process to rate-limit for a species that never adsorbs) and a stiffness risk
  for that species' own LDF ODE. Added `c.inert1`/`c.inert2` flags in `build_case()` (same
  `INERT_GASES` check as the isotherm forcing) and force K to exactly 0 for that component
  right after `compute_MTC()` returns in the RHS -- confirmed via a full run (both
  adsorption and desorption modes) that this stays fast and NaN-free.
- **Confirmed (not a new fix) that desorption-mode bed initialization is already correctly
  "pure comp-2"** for a noble-gas case, as a natural consequence of the IAST fix above:
  `c.q1e`/`c.q2e` (used directly as `c.q1_init`/`c.q2_init` in desorption mode) come from
  `iast_solve()` at feed conditions, which already returns exactly 0 for the inert
  component. Verified directly via `build_case()` rather than assumed.
- **Tried, then reverted, an "empty bed" alternative for adsorption-mode initialization**
  (`p['adsInitMode']`). The RHS itself was confirmed well-behaved at that initial state (no
  NaN/Inf, bounded derivatives), but a full run against this sandbox's only available
  solver -- a crude, Jacobian-free `scipy.solve_ivp(method='BDF')` stub standing in for the
  real sksundae CVODE, which isn't installable here -- took over 150s for a 15-cell case
  that normally takes ~5-8s, and did not complete within a reasonable wait. Read as a real
  stiffness increase (both components relaxing from far-from-equilibrium simultaneously,
  instead of just one) that could plausibly be fine under the real production solver's
  proper analytical Jacobian, but this could not be verified in this environment. Removed
  rather than ship something with an unverified performance/stability characteristic --
  reintroduce only with real-solver testing. Default (pre-saturated with Comp 2) bed
  initialization is completely unaffected -- confirmed byte-for-byte identical to before via
  the existing "ADS q1_init is exactly 0.0" verification check, which never stopped passing.

## bt_engine.py (comprehensive post-change bug-fix pass)

- **Found and fixed a real crash: both components ending up non-adsorbing raised a bare
  `ZeroDivisionError`.** `compute_qs0()` returns 0 when both `comp1`/`comp2` are forced to
  zero capacity (e.g. gas1=He, gas2=Ar) -- `c.qsat1 = c.qsat2 = 0` a couple lines later, then
  `q1i / c.qsat1` a few lines after that crashes with an opaque error. The UI itself can no
  longer produce this (Comp 1's dropdown excludes noble gases -- see bt.html's own entry
  below), but a direct API call or an old/hand-edited saved case still could. Reproduced the
  crash directly with `build_case()` before fixing it: added a guard right after `c.qs0` is
  computed that raises a clear, actionable `ValueError` naming both gases and explaining the
  fix (set one of them to a real adsorbing species) instead of crashing opaquely or silently
  returning a degenerate all-zero result. `bt_server.py` already catches any exception
  generically and surfaces `str(e)` as the HTTP error detail, so this message reaches the
  user without any server-side changes -- confirmed by reading that path rather than
  assuming it. Confirmed the fix doesn't affect the normal single-inert case (still gives
  `qs0 > 0` from the real component's own capacity) or any of the 68 existing verification
  checks.

### Investigating: pure-Darcy (useErgunInertial=False) much slower / occasionally fails on the Zeolite 13X base case

Reported: Ergun (default) ~42s, Darcy 294s on the same base case -- an active investigation,
not yet resolved. Documented here in detail since it spans several ruled-out theories and
one fix that was tried and reverted; useful to have the full trail in one place rather than
scattered across commit messages.

**Ruled out**: `ergA` (the viscous/Darcy coefficient) is computed identically regardless of
`use_inertial` -- confirmed by reading `build_case()`, it never touches that flag. The
*only* code difference between the two modes is `ergun_B()` returning 0 vs a real value --
no other branch, solver option, or code path differs. Requested and received the actual
console diagnostic lines from a real run (this sandbox can't install `sksundae` to
reproduce directly): Ergun took ~42s; a later Darcy run took 68.94s (nfev=13526,
njev=776, both far above a normal run's ~3600/200); another outright failed after 1.39s
with SUNDIALS' own `[cvHandleFailure, Error: -15] unable to satisfy inequality constraints`
at t=0.1165 (dimensionless tau) -- a genuine numerical breakdown, not just slowness: CVODE
tried to take a step that would have pushed one of the six constrained state variables
(y1, x1, P, T, Tw, x2 all have `>=0` or `>0` constraints -- see `build_constraints()`) past
its physical bound, and couldn't recover.

**One fix attempt, tried and reverted**: hypothesized that `ergun_B()` returning an exact
`0.0` for Darcy creates a mismatch with the Jacobian sparsity pattern (built once,
generically, assuming the full nonlinear Ergun coupling is always present) that could
degrade a direct sparse solver's (SuperLU_MT) pivoting/conditioning. Tried flooring B at
`1e-8` of its would-be Ergun value instead of exact zero. This was WRONG and caused a
worse, confirmed regression: a tiny-but-nonzero B pushes `ergun_V()`'s branch selection
(`B_arr > 1e-30`) into its quadratic-formula path, which suffers catastrophic cancellation
(`sqrt(A^2 + 4*B*g) - A` subtracts two nearly-equal numbers) for small B -- a working
23s stub-solver case became a 90+ second hang. Reverted immediately (confirmed
byte-identical to the prior delivered file via `diff`) rather than ship an untested
"improvement" a second time in the same session.

**Second hypothesis, tested and disproven**: `run_case()` hard-codes `'first_step': 1e-5`
for every solve. Hypothesized that Ergun's self-limiting sqrt(pressure-gradient) velocity
response tolerates this fine but Darcy's unbounded-until-VMAX linear one needs a smaller
starting step, and that CVODE was repeatedly rejecting/cutting down from a first step
that's too large specifically for Darcy. Changed it to `1e-7` (a change that can only make
CVODE more conservative, never less stable -- a fundamentally lower-risk kind of edit than
the reverted formula change above). The user then clarified that the reported 68.94s /
294s / CV_CONSTR_FAIL runs above were ALREADY made with `first_step=1e-7`, not the
original `1e-5` -- meaning this change had already been tested, before I made it, and does
NOT resolve the issue. Reverted to the original `1e-5` and corrected the solver-options
comment to record this rather than leave an inaccurate "not yet confirmed, looks promising"
note in the code.

**Checked, weakens (but doesn't rule out) a spatial-discretization-instability theory**:
the convective terms use WENO reconstruction (`weno_edge()`/`weno_int()`) at both cell
edges and interior points -- a shock-capturing scheme specifically designed to stay
non-oscillatory near sharp fronts, which argues against a naive centered-difference
Peclet-number instability being the culprit, though it doesn't rule out the underlying
*velocity field itself* (not the scheme reconstructing the transported quantities) being
the problem if Darcy's unbounded response produces an unexpectedly large value somewhere.

**Current state: added diagnostic instrumentation, not another fix.** Two unverified fix
attempts in the same investigation is enough reason to stop guessing and gather real data
instead. Added `peak_v_abs` to `make_rhs()`'s closure (alongside the existing `w0_cache`/
`w1_cache` IAST warm-start pattern) -- tracks the single largest `|velocity|` `ergun_V()`
computes across every `rhs()` call in the whole solve, exposed via `rhs.peak_v_abs` so
`run_case()` can report it in its own diagnostic print line AND in the `CVODE failed to
converge` error message, regardless of whether the solve succeeds or fails. This is
purely additive -- one extra `np.max(np.abs(fv))` comparison after `fv` is already fully
computed, reading a value that already exists rather than computing anything new -- so it
cannot change results or introduce a new failure mode; confirmed against the full 68-check
verification suite and a direct Ergun-vs-Darcy comparison (which, expectedly, shows nearly
identical peak velocities -- 16.16 vs 16.35 m/s, both far under VMAX=100 -- with the stub
solver available in this sandbox, since that solver's own generic BDF stepping was already
confirmed earlier not to reproduce the issue at all). The real, useful test is what this
reports on the user's own next run: if Darcy's peak velocity comes back dramatically
higher than Ergun's, or pinned at VMAX itself, that's concrete confirmation of the
velocity-magnitude theory; if it's similar (as the stub shows here), that rules it out and
points elsewhere -- either way, an actual number instead of another guess.

**Explicitly considered and set aside**: switching the underlying solver library from
`sksundae` to `scikits.odes`. Both wrap the same underlying SUNDIALS C library -- the
actual CVODE algorithm doesn't change based on which Python binding calls it -- so if the
root cause is what the evidence so far points to (a genuine numerical/physical issue with
how the Darcy momentum balance responds, not a `sksundae`-specific implementation bug),
switching wrappers would not fix it, while being a far larger and riskier undertaking than
anything tried above. Not pursued unless the peak-velocity diagnostic or further evidence
specifically implicates something `sksundae`-specific rather than the underlying model.

**Found a real documentation bug in `ergun_B()`/`ergun_V()`/`ergun_DP()` -- and it had
already caused a wrong conclusion earlier in this same investigation.** Their docstrings
and parameter names (`p_dim`, `t_dim`, "Dimensional pressure [Pa] and temperature [K]",
"Returns: Velocity [m/s]") all claim these functions take/return dimensional quantities.
Traced every call site directly (not assumed): every one of them -- the main RHS's
`Pv`/`Tv`, and post-processing's raw dimensionless solver output -- passes P/P0 and T/T0
(values near 1.0), and the "velocity" they return is combined algebraically with other
already-dimensionless quantities (`fP`, `fT`, `c.vF_s=1.0`) in the RHS's own flux terms --
consistent only if everything here is dimensionless throughout, confirmed via dimensional
analysis of `c.ergA`/`c.ergB0` (both built with `v0`/`L`/`P0` reference-scale factors that
only make sense if paired with dimensionless P/T and produce a dimensionless V/v0, not
Pa/K in, m/s out). This is a real, standalone documentation bug -- fixed both docstrings
to say so explicitly -- but it's not just cosmetic: an earlier diagnostic script in this
same investigation trusted these names and called `ergun_B(c, c.P0, c.T0)` (the actual
dimensional reference values) instead of `ergun_B(c, 1.0, 1.0)` (the correct dimensionless
feed-condition call), producing an inflated "inertial term is ~94x the viscous term"
claim that was reported to the user as fact. Recomputed correctly: at feed conditions,
the dimensionless inertial coefficient is actually SMALLER than the viscous one (B/A ~
0.53, not 94), so the two are roughly comparable in magnitude, not one dominating --
correcting that earlier claim explicitly rather than let it stand uncorrected.

**New, more precise, quantified hypothesis, not yet confirmed**: with the corrected
numbers (`c.ergA ~ 0.0011`, `c.ergB0*rho_g0 ~ 0.00058`, both genuinely tiny dimensionless
coefficients for this case), computed how sensitive each model's velocity response is to a
plausible dimensionless pressure difference between adjacent cells: at just 0.01 (1% of
P0, easily reached by a modest bed-wide pressure drop spread over N_grid=30 cells, let
alone a Newton-iteration exploratory probe or a genuine transient spike), Darcy's linear
V=G/A already reaches ~271x v0 -- past `c.VMAX = 100.0` -- while Ergun's self-limiting
sqrt(A^2+4Bg) response stays at ~22x v0, comfortably under it. Re-examined `VMAX` itself
with the corrected dimensionless understanding: it's a dimensionless multiplier of v0 (100x
the reference velocity), not a literal "100 m/s" physical cap as its bare name suggests --
an earlier turn in this investigation dismissed a "hard VMAX clip causing a discontinuity"
theory specifically because 100 m/s sounded far too generous to ever be hit; that dismissal
no longer holds once VMAX is correctly understood as dimensionless, and the numbers above
suggest it may be hit routinely under Darcy for this case, not just as a rare safety net. A
value clipped hard at VMAX introduces a non-differentiable kink in the RHS exactly at the
clip boundary -- precisely the kind of thing that can degrade an implicit solver's Newton
convergence if the trajectory sits at or crosses that boundary repeatedly, and is
consistent with everything observed so far (early failure time, run-to-run sensitivity,
why Ergun's much stronger self-limiting damping keeps it comfortably clear of the same
boundary). Not yet confirmed against the real solver -- this is exactly what the
peak-velocity diagnostic added earlier in this investigation will show directly: if it
comes back at or near 100 for the Darcy runs, that's concrete confirmation; if it stays
well clear of 100, this hypothesis is refuted and something else is going on. No code
change made based on this yet -- two unverified fix attempts already in this investigation
is reason enough to gather that data first rather than guess a third time.

**Third attempt, at explicit request: removed the VMAX clip for pure Darcy, kept it for
Ergun.** Added `clip_ergun_v(c, v)`, a single centralized helper right after `ergun_V()`:
returns `v` unclipped when `c.use_inertial` is False, applies the existing `[-VMAX, VMAX]`
clip unchanged when it's True. Replaced all 5 call sites that previously clipped
`ergun_V()`'s result directly (3 in the RHS's inlet/interior/outlet velocity computation,
2 in post-processing's outlet-velocity-ratio reporting, one of which is inside the
verification suite's own scipy-based reference check) with calls through this helper, and
removed the now-unused local `clip = lambda ...` inside `make_rhs()` that those 3 RHS call
sites were the only users of. Centralizing this in one function rather than editing each
call site's condition separately means there's exactly one place, not five, that could get
this wrong. Ergun keeps the existing safety-net protection unchanged by construction --
`clip_ergun_v` is a no-op whenever `use_inertial` is True, confirmed both by direct
scalar/array unit tests against the function itself (a 271.371 input correctly comes back
clipped to 100.0 for Ergun, unclipped at 271.371 for Darcy, in both scalar and array form)
and by the full 68-check verification suite passing unchanged (every existing check uses
Ergun by default, so this is exactly the "no behavior change here" confirmation needed).
Also ran a full end-to-end solve both ways with the sandbox's stub solver afterward --
Ergun completed in the same ~25s as before with an unchanged peak velocity of ~16x v0,
Darcy in the same ~23s as before, neither producing NaN.

Removing the clip does not remove the only protection against a genuinely runaway
trajectory: `build_constraints()` already places hard `>=0`/`>0` inequality constraints on
all six state variables at the SUNDIALS level -- a mechanism designed to work WITH an
implicit solver's own step-rejection logic, unlike a discontinuity baked directly into the
RHS. `max_num_steps=5000` also still bounds how long a truly pathological case can spend
trying before giving up with a clear error, rather than hanging indefinitely.

**Honest limit, same one as the whole investigation**: the stub solver available in this
sandbox never drives velocity anywhere near VMAX=100 for this case regardless of Ergun or
Darcy (peak ~16x v0 either way, confirmed just above) -- consistent with everything found
earlier (this solver's own generic BDF stepping doesn't reproduce the reported symptom at
all). That means this change can only be confirmed correct in the sense of "does what it
was asked to do, safely, without touching Ergun" -- confirmed directly. Whether it actually
resolves the real, reported CV_CONSTR_FAIL / 7x-slower issue against the real solver is not
yet known and can't be tested here; that's what the next real run will show.

**Fourth attempt -- this one confirmed working, with real numbers from the user's own
machine, not another guess.** The user reported their own separate, independent Darcy
implementation runs in a couple of seconds and doesn't use SUNDIALS' inequality
constraints, then tested muting `constraints_idx`/`constraints_type` directly on the same
Zeolite 13X Darcy base case that motivated this whole investigation:

| | With constraints (previous) | Constraints muted |
|---|---|---|
| Solve time | 284.09s | 84.26s (3.4x faster) |
| nfev | 85215 | 13909 (6.1x fewer) |
| njev | 1922 | 1029 |
| Peak velocity | 26.11 m/s | 26.11 m/s (identical) |
| y1_out final | 0.249186 | 0.249187 |

Two things this confirms directly, not by inference: constraints are the dominant cost
(nfev dropping 6x with the identical answer to 5 decimal places means CVODE was doing a
lot of extra, wasted work navigating around the constraint check, not doing different or
more accurate work), and the earlier VMAX theory was never actually the mechanism -- peak
velocity (26.11 m/s) is far under VMAX=100 in both cases, so removing that clip earlier
was harmless but not what needed to happen. Checked the isotherm/IAST/MTC code for
independent defensive flooring before making this change, given removing a SUNDIALS-level
safety check is a bigger step than the previous three attempts: confirmed `make_rhs()`
already clips y1 to [0,1] internally (`np.clip(y1v, 0.0, 1.0)`), and the isotherm/IAST/MTC
functions floor their own inputs independently throughout (`np.maximum(..., 1e-10)` and
similar, checked directly rather than assumed) -- SUNDIALS' constraints were an
ADDITIONAL layer on top of these, not the only protection, so removing them for Darcy
doesn't remove all safety nets.

Implemented conditionally, same pattern as the VMAX change: `constraints_idx`/
`constraints_type` are only added to `solver_options` when `c.use_inertial` is True.
Ergun was never reported to have this problem, so its behavior (constraints still
enforced) is left untouched. Confirmed directly (not just by code reading) by
monkeypatching `CVODE.__init__` to inspect the actual kwargs it receives: Ergun still
gets both `constraints_idx` and `constraints_type`, Darcy gets neither. Re-ran the full
68-check verification suite (unaffected, since the stub silently ignores this kwarg
either way) and a full end-to-end solve both ways (Ergun ~22s peak velocity ~16x v0
matching the established baseline exactly, Darcy ~21s with no NaN) to confirm nothing
else broke.

### New feature: Competitive (extended-Langmuir) isotherm mode, alongside IAST

Added a second mixture-isotherm option -- direct extended (multi-site competitive)
Langmuir, selectable per case via `isothermMode` ('IAST', the existing default, or
'competitive') -- at explicit request, motivated by wanting a mode that matches a specific
local dataset's own extended-DSL fit more closely than IAST does for that case.

**`competitive_solve(comps, y0, y1, Ptotal, T)`**: closed-form, no iteration needed (unlike
IAST's Newton solve) -- `q_i = qs_i,site * k_i,site * P_i / (1 + sum_j k_j,site * P_j)`,
summed over sites. SSL is treated as DSL with its second site's capacity at 0, so one
formula covers both models exactly (not an approximation -- a zero-capacity site
contributes nothing regardless of its own affinity). Only SSL/DSL are supported; anything
else raises `ValueError` with a clear message naming the offending component and model.
Unlike IAST, this formula needs none of `iast_solve()`'s pure/near-pure guard or
inert-component shortcut (both documented at length in that function's own docstring) --
it's already continuous and exact at every y in [0,1], including the inert-component limit,
without any special-casing.

Verified directly before wiring it in anywhere: at y=0 or y=1 it matches the corresponding
pure-component `q_DSL()`/`q_SSL()` exactly (bit-for-bit, not approximately); for an
intermediate mixture (y1=0.25 on the Zeolite 13X base case) it gives a meaningfully
different N2 loading than IAST (0.061 vs 0.017 mol/kg) while CO2 stays close (4.266 vs
4.278) -- the expected-direction difference between these two theoretical frameworks, not
an arbitrary one, confirming the implementation does something genuinely different rather
than accidentally reducing to IAST.

**`c.isotherm_mode`**, added to `build_case()`, defaulting to `'IAST'`: validated
immediately at case-build time (not left to fail inside `competitive_solve()` on first
call) -- rejects an unrecognized mode string, and rejects `'competitive'` paired with a
non-SSL/DSL model on either component, both with specific, actionable error messages.
Confirmed both reject cleanly with a real `build_case()` call before touching anything else.

**Dispatch**: two thin wrapper functions, `isotherm_solve()`/`isotherm_solve_vec()`, matching
`iast_solve()`/`iast_solve_vec()`'s own signatures exactly (down to `iast_solve()`'s `y` as a
`[y0,y1]` list vs `competitive_solve()`'s separate `y0,y1` args, and `iast_solve_vec()`'s
warm-start kwargs, which `competitive_solve()` accepts but ignores since there's no Newton
state to warm-start). Rewired all 4 production call sites -- feed-condition loading in
`build_case()`, the RHS's per-cell hot path, `eq_loading()`'s general-case branch, and
the end-of-run equilibrium cross-check -- to go through these wrappers instead of calling
`iast_solve`/`iast_solve_vec` directly. Left the `--verify` suite's own direct `iast_solve()`
calls untouched, since those specifically test IAST's own behavior, not the new dispatch.

**Verification**: full 68-check suite passes unchanged with the new code in place (default
mode is still 'IAST', and the dispatch is a pure pass-through in that case). Ran real
end-to-end solves in both modes on the Zeolite 13X base case: both completed with no NaN;
competitive mode was also noticeably faster (3.87s vs 6.90s at N_grid=15) as an incidental
benefit of skipping the Newton iteration entirely, though speed wasn't the ask here.
`result_to_json()`'s meta now includes `isothermMode` (mirroring how `mtcMode` is already
exposed), confirmed present and correct via a real server request for both modes, plus
confirmed the TOTH-rejection error surfaces cleanly through the full stack (bt_engine.py's
`ValueError` -> bt_server.py's existing generic exception handler -> HTTP 500 with the
specific message) rather than a raw traceback.

## bt.html

- **Reorganized the sidebar input flow into a logical top-to-bottom order**: Feed Gases (new
  section) -> Isotherm Model -> Feed & Operating Mode -> Column Geometry -> Thermal &
  Transport -> Mass Transfer Coefficient -> Reality Check -> Experimental Validation ->
  Reports. Previously the gas identity pickers (`gas1`/`gas2`) were buried inside Mass
  Transfer Coefficient, disconnected from where a user would naturally think to set them,
  and Isotherm Model came after the geometry/thermal sections rather than right after
  choosing components. Extracted the gas pickers into their own new "Feed Gases" section at
  the top; left the Fuller-diffusivity formula/preview in Mass Transfer Coefficient where it
  contextually belongs (it's a derived quantity, not an identity choice), updating its
  wording from "picked here" to "picked in Feed Gases above". Updated the How To Use
  sidebar-sections list and the guided tour (renumbered 1-9, added a Feed Gases step) to
  match. Verified via a div-tag balance check on the sidebar and a full JS syntax pass after
  the restructuring, since this moved large blocks of markup by string extraction rather
  than hand-editing in place.

- **`Cp_gas` NIST validator**: a "Check vs NIST" button next to the `Cp_gas` field posts the
  feed composition/temperature to the new `/api/cp_gas` endpoint and shows the computed
  value with a "use this" link to auto-fill it -- a cross-check against an unverified
  default, not a forced overwrite.
- **Dry-basis disclaimer**: a visible banner in the header and a note at the top of How To
  Use, stating the current version does not model water vapor / humidity co-adsorption.
- **New "Experimental Validation" tab**: only visible once a CSV with a `y_out` column is
  loaded (hidden otherwise, and hidden again if cleared). Shows RMSE/MAE/R² between the
  simulation and uploaded data for each available quantity (composition/temperature/flow),
  interpolating the simulated curve onto the experimental data's own time points since the
  two rarely share a grid. Verified the interpolation + metrics math against synthetic,
  known-answer data (injected noise ~0.003-0.005 -> RMSE came out ~0.0031, R² ~0.99999).
  Same computation (`computeExpValidationRows()`) is shared with a new section 6 in the
  Export Report, so both show identical numbers for the same run.
- **Fixed a real KaTeX rendering bug in the Export Report**: its CSS mixes self-contained
  `data:`-URI fonts with some relative-path ones (`url(fonts/KaTeX_AMS-Regular.woff)`) --
  since the report opens as a separate `blob:` URL document with no such relative path
  available, those specific fonts would silently fail to load. Confirmed this actually
  affects the report's own dual-metric note (`T_amb \ne T_feed` needs KaTeX_AMS). Fixed by
  rewriting relative font URLs to absolute against the original page before embedding.
- **"Save as PDF" button** added directly into the generated report (`window.print()`),
  hidden from the actual saved/printed output via `@media print`.
- **Fixed: report charts used the live, possibly zoomed/panned view instead of the default
  one.** `generateFormattedReport()` was reading `inst.view` (the interactive chart's
  current, mutable state) rather than `inst.home` (the stable, full-data-range view the
  "reset zoom" button itself resets to) -- confirmed via that same reset-button code path.
  If a chart had been zoomed/panned before clicking Export Report, the report would have
  silently captured that cropped view instead of the full curve. Now uses `inst.home`.
- **Fixed a real bug in the just-added Experimental Validation tab**: its content included
  a `\(y_1\)` math label but never called `renderMath()` after setting `innerHTML`, unlike
  every other tab that shows math (`howtoArea`, `mtcModeTip`, etc.) -- the label would have
  rendered as literal, unrendered LaTeX source. Fixed.
- **Investigated but did not confirm**: a KaTeX relative-path font issue in the Export
  Report (`url(fonts/KaTeX_AMS-Regular.woff)`, which `bt_server.py` has no route for at
  all). Confirmed this fallback path is genuinely broken, but also confirmed every one of
  KaTeX's 20 font-face blocks already has a working, self-contained `data:`-URI `woff2` as
  its *primary* source -- since every realistic modern browser supports woff2 natively, the
  broken fallback should never actually be reached in practice. Rewrote the fallback paths
  to absolute anyway (harmless, verified no regression against the real CSS: all 20 working
  data: URIs survive unchanged), but this likely isn't the cause of the reported "separate
  fonts" symptom -- see the response to the user for what's still unconfirmed.
- **Stack-overflow crash**: several `Math.max(...array)` / `.push(...array)` spread calls
  hit JS's argument-count limit on large output arrays (tens of thousands of points).
  Replaced with loop-based `arrMax`/`arrMin` and equivalent, which have no such limit.
- **`Cp_gas` unit fix**: reverted an earlier, incorrect molar→mass conversion in
  `gatherSimParams()` — see the `bt_engine.py` entry above for why this was the actual bug.
- **HTML/script injection**: free-text fields (case name, uploaded filename) were inserted
  unescaped into `innerHTML` and into the report's own `window.open()`'d document (where an
  injected `<script>` tag would actually execute). Fixed with a shared `escapeHtml()`.
- **Velocity chart**: was plotting `v/v0` (dimensionless) unlabeled as such; now plots actual
  velocity `v = (v/v0)*v0` in m/s.
- **Early transient flattening**: the uniform initial pressure profile produces a fast,
  non-physical velocity spike at `t≈0` (nothing to do with the real breakthrough physics).
  `flattenEarlyTransient()` holds the display value flat at the first stable point instead
  of showing the spike or trimming data — applied to velocity, flow-ratio, and the
  corresponding raw-data/CSV export, all from one shared function.
- **Mass Transfer Model report section**: rewritten from a one-line mode label into an
  actual resistances-in-series breakdown, including per-resistance isolated rate constants
  (film/macropore/micropore) so the dominant, rate-limiting step is visible directly.
- **Dual mass-balance display**: `mkRow()` (shared by the Mass Balance tab and the report)
  now shows both the isothermal-`T_Feed` and actual-final-`T` error rows per component.
- Comment cleanup: removed an 89-line embedded changelog block and trimmed several other
  verbose inline comments to concise, why-not-what notes. (User-facing explanatory text
  shown in the app itself — the dual-metric note, the mass-transfer writeup — is left
  untouched; that's application content, not a code comment.)
- **Moved the dry-basis disclaimer from the header to the footer**, alongside the existing
  privacy/license notes. Frees up header space for actual controls; the disclaimer text
  itself (including "planned for a future version") is unchanged.
- **Fixed the favicon.ico 404**: added an inline `data:image/svg+xml` favicon (reusing the
  header logo's own gradient/path, verified to render correctly) directly in `<head>`, so
  the browser never requests `/favicon.ico` at all -- works regardless of deployment method
  (`bt_server.py`, direct `file://` open, etc.), unlike a server-side route would.
- **Fixed "Save as PDF" button positioning**: was `position:fixed`, which kept it glued to
  the viewport and overlapping content while scrolling. Changed to a normal, in-flow element
  at the top of the report only -- still hidden from the actual saved output via
  `@media print`.
- **Fixed the report showing the raw preset slug instead of its proper name**: "Preset:
  zeolite13x_co2n2" instead of "Preset: Zeolite 13X — CO₂/N₂". The main page's own dropdown
  never had this problem (an `<option>`'s displayed text is separate from its `value`
  attribute), but the report embedded `inp.presetSel` (the raw value) directly instead of
  looking up `PRESETS[inp.presetSel].label`. Fixed with a graceful fallback to the raw
  string for the "custom" option, which isn't in `PRESETS` and reads fine as-is.
- **Bug audit pass -- found and fixed a major, previously-invisible bug**: `applyPreset()`
  only ever updated the isotherm model/params, gas selections, and citation when a preset
  was selected. It never touched `rho_s`, `Cp_s`, `Cp_gas`, `epsilon_p`, `tort`, `r_p`,
  `mu`, `k_z`, `h_in`, `h_out` -- so selecting e.g. "Activated Carbon" from the dropdown
  silently left every physical/thermal property field at whatever the previously-active
  preset (or a manual edit) had set them to, with no visual indication anything was
  missing. Added a `matProps` object to each preset with a verified physical-property
  source and had `applyPreset()` apply those fields; presets without a verified source
  (Mg-MOF-74, UTSA-16) now show an explicit note in the citation box that these fields
  are not set automatically, rather than silently leaving stale values in place.
- **Noble-gas (He/Ar/Kr) edge case, client-side mirror of the bt_engine.py fix**: added the
  same `sat_cap()`-style zero-capacity guard to `iastSolve()` (the JS IAST implementation
  used for live preview panels -- Computed Params, MTC preview), so those previews don't
  hang/slow down the same way the backend solver did before its own fix. Deliberately did
  NOT reuse the existing `satCap()` helper for this: in JS, `0||1e4` evaluates to `1e4`, so
  `satCap()`'s `p.qs||1e4` fallback (meant to guard a genuinely *missing* qs) also silently
  masks a legitimately-set `qs:0` -- exactly the value this needed to detect -- so the new
  guard reads `p.qs` directly instead. Also added `INERT_GASES` (mirrors bt_engine.py's) and
  hooked `updateFullerPreview()` (already the natural trigger point -- runs on every
  gas1/gas2 change and on preset load) to force any He/Ar/Kr component to a zero-capacity
  SSL isotherm regardless of whatever was previously configured for it, matching the
  backend's guarantee, with a visible note (new `#inertGasNote` element in Feed Gases)
  explaining why that component's isotherm fields just changed.
- **Noble-gas follow-up: `computeMTC()` now takes `inert1`/`inert2` parameters** and forces
  K to exactly 0 for that component internally (in both the `mode==='constant'` early return
  and the main macropore/film/micropore/combined return), mirroring the same
  `compute_MTC()` fix on the Python side and for the same reason (its `ratio()` floor would
  otherwise blow K up toward ~1e12 for an exactly-zero loading). Fixed at the function level
  rather than patching each call site externally, since `computeMTC()` has 4 call sites in
  this file -- the live sidebar preview (`updateMTCPreview()`), the report generator's own
  independent recomputation and its per-resistance isolation breakdown (both fed via a
  shared `mtcArgs` array, so adding the two flags there covers both automatically), and one
  inside `buildSimWorker()`'s bundled worker code, which an existing comment already flags
  as dead code ("unused (real solve is server-side)") and was deliberately left alone.
  Verified the fix against all four (mode, inert-flag) combinations directly with a Node
  harness before relying on it.
- **Gas dropdowns now nudge Comp 1 toward the strongly-adsorbing species and prevent
  picking the same gas twice.** Rewrote `populateGasSelects()` around a new
  `rebuildGasOptions(id)` that filters each `<select>`'s OWN option list against the OTHER
  select's current value: Comp 1's list additionally excludes noble gases (He/Ar/Kr)
  entirely, so they're only ever selectable for Comp 2. Wired both selects' onchange to a
  new `onGasChange(id)` that rebuilds the OTHER select's options after a change (each
  select's own list already excludes the other's prior value, so the currently-selected gas
  is always still valid post-rebuild -- confirmed this bidirectional exclusion logic with a
  4-step Node harness scenario before relying on it, including the case that actually
  matters: switching Comp 2 to a noble gas correctly removes it from Comp 1's list without
  disturbing Comp 1's current selection, and vice versa). This makes the constraint
  impossible to violate through the UI (the conflicting option is never offered) rather
  than validated after the fact.
- **Reverted the "empty bed" adsorption-init toggle** added earlier this session (UI field,
  `gatherSimParams()`/`INPUT_IDS` wiring, How To Use text) -- see the matching, more
  detailed bt_engine.py changelog entry for why. `onModeChange()`, `gatherSimParams()`, and
  `INPUT_IDS` are back to their pre-existing form.
- Fixed a duplicate "Feed Gases" bullet in How To Use (both added across two edits earlier
  this session) -- merged into one.

### Experimental Validation: multi-probe temperature support

Extended the existing single-file CSV/XLSX upload feature to support up to 4 axial
temperature probe columns at once (named `T1`..`T4`, or `temp1`..`temp4`/
`temperature1`..`temperature4`), for local validation against a rig with several
thermocouples -- not for the published app dataset, which will use Wilkins et al.'s own
13X breakthrough data instead. Paired in order with the 4 simulated traces already on the
Column Temperature Profiles chart (z/L = 0.25/0.50/0.75/custom), each drawn in a matching
color (probe 1 red like z/L=0.25, probe 2 blue like z/L=0.50, etc.) so multiple probes
don't all render in the same indistinguishable color -- this is a stable, predictable
pairing for a side-by-side visual comparison, not a claim that probe N physically sits at
that z/L, since an uploaded rig's own column geometry has no guaranteed relationship to
this app's z/L convention. Falls back to the original single-column matching (bare
`temp`/`temperature`/`tout`/`T`) if no numbered columns are found, so existing single-probe
uploads still work unchanged.

Also fixed the fit-metrics comparison (Experimental Validation tab): it was comparing the
uploaded temperature against `out.Tout` (the column outlet), which isn't even one of the
four traces the temperature chart actually displays -- found while extending this to
multiple probes, since the natural fix (pair each uploaded probe with its corresponding
displayed trace, by position) is a strict improvement over comparing against an
undisplayed quantity for the old single-probe case too.

Found and fixed a real, pre-existing bug in the same column-matching code while testing
the extension: the time-column pattern list checked bare `t` before `time`, and since a
bare `T` (temperature) header lowercases to the same string as `t`, a file containing both
a proper "time" column and a bare "T" column would incorrectly match "T" as the time
column before "time" was ever tried. Reordered the pattern list (`time` first, bare `t`
last) so more specific patterns win. Verified directly: a mock header set with both `time`
and bare `T` now correctly resolves `time` as the time column and `T` as a temperature
probe, confirmed via a standalone test harness before and after the fix, plus 5 other
header-naming scenarios (multi-probe T1-T4, temperature1/2, single-probe fallback,
bare-t-for-time, and the user's own real header style) all re-verified together.

Verified with the actual uploaded data (25% CO2 Zeolite 13X breakthrough + 3-probe
temperature rig, provided for local validation): processed both raw CSVs into a single
merged file (`time, y_out, T1, T2, T3`) per the exact transformation given -- `y_out =
y_norm * y_Feed` for the breakthrough data, and the temperature data filtered to
`Rel. Time (s) > 240` and re-zeroed (assumption: the 240s offset is a logging start-time
difference between the two separate data-acquisition systems, not the experiment's actual
start -- flagged to the user since this wasn't explicit in their own processing snippet).
After re-zeroing, both datasets independently span almost exactly the same ~9900s
duration, which supports that assumption; the merged y_out column starts near 0 and
reaches ~0.251 (vs. y_Feed=0.25) by t=9899s, consistent with the user's own description of
the experiment completing near 10,000s.

### New feature: Isotherm Mode toggle (IAST / Competitive)

Frontend half of the new competitive-isotherm feature (see bt_engine.py's own entry for the
backend math/dispatch). Section renamed "Isotherm Model (IAST)" -> "Isotherm Model" (it's no
longer IAST-only), with a new mode toggle (matching the existing Darcy/Ergun segmented-
control pattern) right below the preset selector: **IAST** (default, any of 12 models) or
**Competitive** (extended Langmuir, SSL/DSL only).

Added `competitiveSolve()`, a JS mirror of the Python `competitive_solve()` -- same formula,
same SSL-as-DSL-with-zero-second-site handling -- plus `isothermSolve()`, a dispatcher so
existing `iastSolve(comps,y,Ptotal,T)` call sites (client-side previews of feed-condition
loading) can stay consistent with whatever the backend will actually compute, not silently
show an IAST-based number while Competitive mode is selected on the backend.

`populateModelSelects()` now filters the per-component model dropdowns to SSL/DSL only when
competitive mode is active -- same "exclude at the option level, not after the fact" approach
as the existing gas-dropdown constraint. `setIsothermMode()` handles the toggle, re-filters,
and reconciles `compState`/the param fields if a component's previous model got filtered out
(e.g. switching to Competitive while on TOTH). Verified this reconciliation directly with a
DOM mock accurate enough to matter here: an inaccurate first attempt at the mock suggested a
problem that turned out to be the mock's own fault, not the code's -- a bare object doesn't
reproduce a real `<select>` element's behavior of automatically falling back to its first
remaining `<option>` when the currently-selected one is removed via `innerHTML`. Corrected
the mock to replicate that specific DOM behavior, then confirmed the fix actually works as
intended: switching to Competitive with Comp 1 on TOTH correctly falls back the dropdown to
SSL (the new first option) and reconciles `compState` to match, while Comp 2 (already DSL)
is left untouched.

Wired `isothermMode` into `gatherSimParams()` (sent with every simulate request) and into
saved-report save/load (`gatherReport()`/`applyReport()`, following the exact same pattern
already used for `mtcMode`) -- restoration is scoped to `#isothermModeTabs .mtc-tab[data-
mode=...]` specifically rather than a bare `.mtc-tab[data-mode=...]` query, since mtcMode's
own tabs share the same attribute name and CSS class (their actual values don't currently
collide with 'IAST'/'competitive', but scoping doesn't rely on that never changing). Added
an "Isotherm mode" row to the generated report's params table, matching the existing "MTC
mode" row, fed by a new `isothermMode` key added to `result_to_json()`'s meta output on the
Python side. Updated the three remaining "(IAST)"-suffixed references (How To Use bullet,
guided tour step, How To Use `<h2>`) that were now inaccurate given IAST is one of two modes,
not the only one.

Verified end to end against the real running server, not just in isolation: a normal
request (default IAST) and an explicit `isothermMode: "competitive"` request both return
200 with the mode correctly echoed back in the response's meta; a competitive-mode request
against the Activated Carbon preset (TOTH, unsupported) correctly surfaces the specific
`ValueError` message through the full stack as an HTTP 500, not a raw traceback. Full
syntax/div-balance checks and the existing duplicate-function/dangling-reference checks all
still pass clean.

## bt.html (comprehensive post-change bug-fix pass)

- **Comp 1's gas dropdown now excludes noble gases, and picking a gas for either component
  removes it from the other's list.** Rewrote `populateGasSelects()` around a new
  `rebuildGasOptions(id)` that filters each `<select>`'s own option list against the OTHER
  select's current value -- Comp 1's list additionally excludes He/Ar/Kr entirely. Wired
  both selects' onchange to a new `onGasChange(id)` that rebuilds the other select's options
  after a change. Verified the bidirectional exclusion with a 4-step Node harness scenario
  (switching Comp 2 to a noble gas correctly narrows Comp 1's list without disturbing Comp
  1's current selection, and vice versa) before relying on it.
- **Found and fixed a real bug this same change introduced**: `applyPreset()` and
  `applyReport()` (via its generic `INPUT_IDS` loop) both set `gas1`/`gas2` via direct
  `.value = ...` assignment. Once each select's option list depends on the OTHER's current
  value, this silently no-ops whenever the target value isn't currently a valid option --
  e.g. applying a "CO2/N2" preset while gas2 already held 'CO2' left gas1 stuck on whatever
  it was before, with compState's isotherm quietly set to CO2 while the dropdown still
  showed something else entirely. Reproduced this exact sequence with a standalone harness
  before fixing it, then added `setGasPair(gasA, gasB)`: resets both selects to their full,
  unconstrained candidate lists first (so an explicit pair can always be applied regardless
  of prior state), assigns the values, then re-derives the mutual exclusion. Both
  `applyPreset()` and `applyReport()` now use it instead of direct assignment. Re-ran the
  harness scenario with the fix in place to confirm it resolves correctly.
- **Added KaTeX to the footer credit line**, found during a library-attribution audit (see
  bt_server.py's own changelog entry for the full investigation): confirmed KaTeX (with its
  auto-render extension, fonts embedded as base64) is the one genuine third-party library
  bt.html bundles, and separately confirmed the charts themselves are NOT a third-party
  library -- an existing code comment states they explicitly "replace Chart.js" with a
  custom canvas engine "ported from isotherm-explorer" (the same author's own earlier
  project). Added "math rendering by KaTeX (MIT License, Khan Academy)" to the existing
  footer credit, alongside the Claude and theory citations already there.

### Dead code cleanup -- and a near-miss worth documenting honestly

Asked to check for lingering unused frontend code. Found a real, substantial chunk (~100KB,
607 lines, ~6% of the file) that turned out to be genuinely dead -- but also came within one
step of removing ~85KB of the actual, live application by mistake, which is worth recording
here rather than glossing over.

**What's actually dead, confirmed and removed:**
- `buildSimWorker()` -- a function with zero call sites anywhere in the file (confirmed via
  a full-file reference search, not just a local check), whose own comment already said
  "unused... but kept rather than deleted" specifically because it reads from three
  `<script>` blocks that were, at the time, still present.
- `diffgrokLibSrc` (66.5KB) -- a minified client-side ODE solver bundle (`DiffGrok`,
  exposing `cvode`/`lsoda`/`Cvode`) from what was evidently an earlier, pre-Python-backend
  version of this app. Wrapped in an IIFE (`var DiffGrok=(()=>{...})()`), so it only
  exposes that ONE global -- verified this specifically (not assumed), and confirmed that
  global is referenced nowhere except inside `workerCoreSrc`'s own inert text.
- `workerCoreSrc` (32.7KB) -- confirmed `type="text/plain"` (inert; browsers never execute
  a script tag with this type, only read it as text), and its only reader was the
  now-removed `buildSimWorker()`.

**The near-miss**: the third script block, `physicsCoreSrc` (85KB), looked like part of the
same dead chain at first glance -- `buildSimWorker()`'s own comment lists it alongside the
other two, and it has `/*WORKER_PURE_START*/`/`/*WORKER_PURE_END*/` markers suggesting a
piece of it was carved out for that same dead worker. An initial pass very nearly removed
all three together. Before finalizing, extracted every top-level name `physicsCoreSrc`
actually defines and found 292 of them -- including `applyPreset`, `onGasChange`,
`setGasPair`, `renderMath`, `GASES`, `PRESETS`, `computeMTC`, `iastSolve`, `startTour`,
`showTab`, and dozens more that are unmistakably the live application itself, several
edited directly in earlier changelog entries above. Unlike `diffgrokLibSrc`, this script
has no IIFE wrapper, so every one of its top-level declarations leaks into the global
scope and is what the rest of the page actually calls. Removing it would have deleted
most of the working application under the mistaken belief it was unused. Reverted that
draft entirely and redid the removal excluding `physicsCoreSrc`'s range completely, with
an explicit assertion in the removal script itself (`assert p_start > d_end and p_end <
b_start`) checked before writing anything, specifically so this couldn't be gotten wrong
silently. `physicsCoreSrc` is confirmed byte-for-byte identical between the original and
cleaned files (85111 characters in each, exact match) -- it was never touched.

**Verification on the final result**: syntax check (9 script blocks now, matching 11 minus
the 2 removed), div balance unchanged (292/292, confirming no real HTML `<div>` was
affected -- unlike the reverted draft, which showed a suspicious div-count drop that was
itself a clue something live had been caught in the removal), zero remaining references to
any of the removed names anywhere in the file, all 6 spot-checked live functions
(`applyPreset`, `onGasChange`, `setGasPair`, `renderMath`, `startTour`, `computeMTC`)
confirmed present and unchanged, and a full function-name diff between the original and
cleaned files showing exactly two functions removed -- `buildSimWorker` (intentional) and
`runSimCore` (which only ever existed as inert text inside `workerCoreSrc`, never a real,
callable function to begin with) -- nothing else.

**Also found, left as-is**: two `id` attributes (`flowModeLabelWrap`, `lastLogWrap`) that
appear nowhere else in the file (no CSS rule, no JS reference) -- genuinely unused, but
harmless (an unreferenced `id` attribute has no functional effect), and not worth a
further edit on their own after the substantial cleanup above.

### State refresh between runs: previous results no longer stay visible, unmarked as stale

Reported directly: after a second simulation is run, the app should refresh state rather
than continue showing the previous run's results. Traced this to `simData` (the global
holding the current results) never being cleared or reset anywhere -- it's only ever
*assigned* (on a successful run, or loading a saved report), confirmed by finding every
assignment site in the file. That means starting a second run left the first run's charts
and tables fully visible and unmarked as stale until the new results arrived -- or forever,
if the new run failed, was cancelled, or the user changed something meaningful (like
`isothermMode`, discovered live during this same investigation) without noticing the
displayed results still belonged to the old run.

Added `clearResultsDisplay()`, called at the very start of `runSimulation()` before the
new request even goes out: sets `simData = null`, resets `paramsTable`/`dataTable` to their
original "Run simulation first" placeholder (same `innerHTML` pattern `dataTable` already
uses elsewhere in the file, confirmed consistent rather than assumed), and dims `#chartGrid`
via a new `.chart-grid.stale` CSS class (`opacity:0.35; pointer-events:none`) rather than
touching the custom charting engine's own internal DOM -- deliberately the lower-risk of the
two options, since destroying and rebuilding chart internals on every run risked breaking
the engine's own state for no real benefit over just visually marking it stale. The `.stale`
class is removed at the top of `renderCharts()`, so it clears the instant real results are
ready, not on a timer or a separate cleanup step.

Found two more places with the exact same "populated once, never reset" problem while
verifying this was complete, not just assumed to be: `mbTable`/`mbNote` (the Mass Balance
Summary card, a separate table from `paramsTable` -- confirmed by finding where each is
independently populated in `renderResults()`) were missed on the first pass, since
`paramsTable`/`dataTable` were the two most visually obvious "Run simulation first"
placeholders to search for. Added both to `clearResultsDisplay()`. Also found that the
Experimental Validation tab's own stale-data handling (`renderExpValidationTab()`, which
already correctly shows "no simulation has been run yet" for `simData === null`) is only
ever invoked when that tab *becomes* active (`showTab()`) -- if it's already the active tab
when a new run starts, nothing would otherwise prompt it to re-check `simData`, leaving the
previous run's fit-metrics table looking current. `clearResultsDisplay()` now calls it
directly when that tab is active, using the same `classList.contains('active')` check
`clearExpData()` already uses elsewhere for the same tab.

Verified: full syntax and div-balance checks pass unchanged, and the established
duplicate-function/dangling-getElementById-reference checks turn up nothing new (only the
long-standing, harmless `tourOverlay` reference, created dynamically rather than declared
in markup).

## bt_server.py

- **`/api/cp_gas`**: new endpoint backing the `bt.html` NIST validator -- pure computation
  (`cp_gas_mixture()`), runs directly on the request coroutine rather than needing the
  subprocess treatment `/api/simulate` requires for the actual solve.
- **Cancellation didn't reach the backend, and the whole server blocked during any solve**:
  `run_case()` was called directly inside `async def simulate()` — a synchronous, CPU-bound
  call on the event loop thread blocks it entirely, so the UI's Cancel button had no effect
  and every other request (other tabs, `/api/presets`) froze for the solve's full duration.
  Fixed by running the solve in a separate process (`multiprocessing`, explicit `'spawn'`
  context) with the event loop polling for completion or client disconnect.
- **Queue deadlock**: the first version of that fix only read the result queue after the
  worker process exited. `multiprocessing.Queue.put()` blocks if the payload doesn't fit
  the OS pipe buffer in one write (a modest run's JSON alone measured ~170KB, over the
  usual 64KB) — the worker could then never exit, since nothing was draining the queue it
  was blocked on. Fixed by draining the queue every polling iteration instead.
- **`freeze_support()`**: required before any `multiprocessing` use once frozen into a
  Windows `.exe` — without it, `'spawn'` re-launches the executable itself for every
  worker, which re-runs the whole program from the top instead of just the worker function.
- Verified against a real, running server: normal and full-size solves complete correctly,
  a forced mid-solve disconnect genuinely terminates the worker process (confirmed via the
  process table, not just the client giving up), the server stays responsive to other
  requests during an active solve, and both error paths (bad input, in-worker exception)
  still surface a clear message with the full traceback on the server console.

### Hardening pass -- "the app shouldn't brick the PC, the user shouldn't be able to corrupt the app"

Six changes, each verified directly rather than assumed -- see below for how:

- **Global crash handler (`sys.excepthook`), installed as the very first statement, before
  any other import.** Previously only `bt_engine`'s own import was guarded; a failure
  importing fastapi/uvicorn THEMSELVES (or anything else, anywhere) would flash a packaged
  .exe's console window and close it instantly -- no terminal history to scroll back
  through, so the error is gone before anyone can read it and the app just looks silently
  broken. Now prints the traceback and pauses for Enter in frozen mode. Verified directly:
  simulated an uncaught ImportError and confirmed both the traceback prints and `input()`
  is actually reached with the right prompt; separately confirmed this does NOT
  double-fire for the existing `bt_engine` import-failure path's own `sys.exit(1)` --
  `SystemExit` bypasses `sys.excepthook` entirely (confirmed empirically, not assumed).
- **Input bounds on `N_grid`/`t_run`.** Nothing previously stopped a direct API call, a
  hand-edited saved report, or a tampered request from setting `N_grid` to an absurd value
  -- confirmed this actually hangs the solver for a long time even at a fairly modest
  N_grid, well past what the UI's own `max="100"` hint (a client-side-only attribute,
  trivially bypassed) was ever meant to allow. Added server-side bounds
  (`N_GRID_MIN/MAX=5/100`, `T_RUN_MIN/MAX=1/1e6` seconds) enforced before spawning
  anything, returning a clear 400. Verified against a real running server: N_grid too
  high, too low, and negative t_run all correctly rejected; a valid request still
  completes normally.
- **Wall-clock timeout on a single solve (`SOLVE_TIMEOUT_SECONDS=900`), independent of the
  input bounds above.** The bounds catch known-risky inputs; this catches ANY combination
  that ends up slow for a reason neither the bounds nor CVODE's own internal step cap
  anticipated. Verified against a real running server with the threshold temporarily
  patched to a few seconds: a slow request is correctly terminated with a 504 at the
  patched threshold rather than running to completion, the server stays fully responsive
  immediately afterward (a plain GET succeeds right away), and -- the part that actually
  matters -- a follow-up solve request is able to start immediately rather than hanging,
  confirming the concurrency semaphore below doesn't leak when a solve is killed by timeout
  rather than finishing normally.
- **Concurrency limit (`MAX_CONCURRENT_SOLVES=2`, `asyncio.Semaphore`).** Nothing previously
  stopped several browser tabs (or a scripted client) from spawning that many simultaneous
  CVODE subprocesses with no ceiling -- each one CPU- and memory-heavy, on a tool that was
  only ever meant for single-user local use. Wrapped the entire spawn/poll/cleanup body in
  `async with _solve_semaphore`.
- **Parent-liveness watchdog inside the solve subprocess.** `daemon=True` on the `Process`
  object only guarantees cleanup if the PARENT exits NORMALLY (Python's own atexit hook) --
  it does nothing if the parent is killed outright (Task Manager "End Task", a crash), which
  would otherwise leave an orphaned Python process running a CVODE solve indefinitely,
  consuming CPU/RAM with nothing left to report its result to. Added a background thread in
  the worker that polls `multiprocessing.parent_process().is_alive()` every 2s and calls
  `os._exit()` (not `sys.exit()` -- a normal Python exit can't interrupt CVODE's blocking C
  solve loop, but killing the whole process from a separate thread can) the moment the
  parent disappears. Verified directly with a standalone reproduction before touching the
  real code: spawned a wrapper process that itself spawns a worker with this watchdog,
  SIGKILL'd the wrapper from outside, confirmed the worker disappeared within 3 seconds;
  separately confirmed it does NOT self-terminate spuriously while the parent stays alive
  (checked 4 seconds of normal operation with no false trigger).
- **Friendly already-running detection.** Double-launching the app (e.g. clicking a desktop
  shortcut twice) previously hit `uvicorn.run()`'s own bind failure, surfacing as a raw
  traceback that looks like the app is broken. Added `_port_in_use()` -- a quick test-socket
  bind attempt before `uvicorn.run()` -- and if the port's already taken, print a plain
  "already running, opening it" message, open the browser to the existing instance, and
  exit cleanly instead. Verified against a real running server: launching a second copy
  while the first is up correctly prints the friendly message and exits without a
  traceback, rather than crashing.

Also confirmed unrelated to any of the above, while investigating: bt_server.py remains
pure ASCII throughout (checked every character in the file) -- Windows consoles on legacy
codepages throw `UnicodeEncodeError` on a `print()` containing certain non-ASCII characters,
which kills the whole process instantly, so this was worth confirming explicitly rather
than assuming after all the edits above; still true a `uvicorn.run(..., reload=True)` isn't
used anywhere (that also breaks under PyInstaller); and the app already binds to
`127.0.0.1` only, which stays off the network boundary Windows Firewall prompts for.

### Source protection (Nuitka/PyArmor) -- considered, not implemented

Asked whether source-mod prevention via Nuitka or PyArmor is needed. Checked first what
PyInstaller already does: it ships compiled `.pyc` bytecode inside the exe, not the raw
`.py` source files -- confirmed directly by compiling `bt_server.py` and comparing. An end
user of the packaged exe never sees editable source in the first place; decompiling `.pyc`
back to readable-ish source is well-established (uncompyle6/decompyle3/pycdc) but is a real
step up in effort from "open a text file," which may already be enough depending on what
the actual concern is. Recommendation was to hold off on Nuitka/PyArmor rather than add
either: this is a scientific/engineering tool whose credibility partly rests on its physics
being auditable against the papers it cites throughout (Haghpanah, Dantas, Rajagopalan,
etc.) -- obfuscating it undermines that. PyArmor's packed/encrypted-bytecode pattern is
also a heavier antivirus-heuristic match than plain PyInstaller, worsening the SmartScreen
/ Defender false-positive risk already flagged for the current build, not improving it.
Nuitka (a genuine compiler, not a dedicated obfuscator, with real machine code as a natural
side effect) would be the lower-risk of the two if this becomes a real requirement later,
but wasn't pursued without a clearer picture of the actual threat model -- "prevent
internal engineers from accidentally breaking things" and "prevent IP theft by a third
party" call for very different responses, and it wasn't clear which (if either) this was.

### Startup splash screen (tkinter)

Added a small "Starting up, please wait..." window with an indeterminate progress bar,
shown only in packaged (`sys.frozen`) mode, closing itself automatically once the real
server becomes reachable. tkinter chosen over PyQt6: it's already in Python's standard
library (zero additional bundle size or new dependency to manage), and this needed nothing
PyQt6's extra weight would justify -- PyQt6 alone is commonly 50-100MB+ once bundled, cutting
against the size discussion elsewhere in this file.

Runs as its own separate process (`multiprocessing.Process`, reusing the app's existing
`_mp_ctx`), not a thread in the main process: tkinter needs its event loop on a process's
own main thread, and the main process already needs uvicorn on ITS main thread, so a
separate process avoids the two fighting over the same one. Polls for real server
readiness via `_wait_for_server_ready()` (new -- a real TCP connect-attempt loop) rather
than a fixed sleep, and reused the same helper to fix the browser-auto-open logic, which
previously guessed `time.sleep(1.2)` and could open the browser before uvicorn was actually
ready on a slower machine.

Verified thoroughly rather than just written and hoped: installed a real `python3-tk` +
Xvfb in this environment specifically to test with an actual Tk window rather than
reasoning about untested GUI code. Confirmed directly: (1) the readiness-poll helper
detects a server becoming reachable within ~0.1s of it actually opening, and correctly
returns after a timeout rather than hanging forever if nothing ever listens; (2) a real
spawned splash process closes itself within a similar margin of the server actually
becoming ready, tested against the exact function extracted from the final file, not just
a similar-looking draft; (3) the timeout fallback closes the window even when the server
never becomes ready, so a startup failure elsewhere can't leave an orphaned window stuck on
screen; (4) all of the previous hardening pass's own checks (bounds, timeout, concurrency,
normal solve) still pass unchanged, since the splash only activates in frozen mode.

Found one real gap while testing and fixed it: a failure INSIDE the spawned splash process
(e.g. Tcl/Tk not bundled correctly) happens asynchronously, after `Process.start()` has
already returned -- the parent-side try/except around `.start()` cannot catch it, which
was confirmed directly by deliberately forcing a subprocess-bootstrap failure and watching
it bypass that guard entirely. Fixed by also wrapping the ENTIRE body of `_show_splash()`
itself in a bare try/except, so any failure inside the child degrades silently to "no
splash shown" rather than printing a traceback for what's meant to be a purely cosmetic
feature. `build_exe.py` now explicitly bundles tkinter (`--hidden-import` and
`--collect-all`) rather than relying on PyInstaller's static analysis to notice it, since
it's only imported inside a function PyInstaller never sees called directly (it only runs
via `multiprocessing.Process`) -- exactly the pattern that scanner is prone to missing.

**Redesigned into a MATLAB-style credits screen**, at the request that it name what went
into building this: a "Developed by" line (a `DEVELOPER_NAME` constant at the top of the
file, left as an explicit placeholder -- personal attribution isn't something to guess at)
alongside a Claude (Anthropic) credit matching the tone already used in bt.html's own
footer ("Built with (heart) using Claude"); a "Built with" line for Python/NumPy/SciPy/
sksundae; and a condensed "Scientific basis" list organized by material rather than full
bibliographic entries (those already live in bt.html's own How To Use tab and exported
reports) -- Haghpanah (2013) and Wilkins & Rajendran (2019) for Zeolite 13X, Dantas (2011)
for Activated Carbon, Rajagopalan et al. (2016) for Mg-MOF-74/UTSA-16, Nguyen et al. (2022)
for CALF-20, and Ruthven (1984) / Wilkins, Rajendran & Farooq (2021) for the underlying
theory -- cross-checked against the exact citation strings already used elsewhere in
bt.html rather than retyped from memory. Added a `min_display_seconds` floor (1.8s
default) so the credits are actually readable rather than flashing past instantly on a
fast machine, on top of the existing readiness-based auto-close and timeout fallback.

Found and fixed a real bug while re-verifying the redesign: one label passed a tuple
`pady=(0, 10)` to the WIDGET CONSTRUCTOR, where tkinter only accepts a single value --
tuple padding is only valid on `.pack()`. This raised `_tkinter.TclError: bad screen
distance "0 10"` inside the try/except-wrapped function, which silently swallowed it and
exited the process almost immediately -- exactly the kind of failure that try/except was
designed to hide gracefully, which meant the bug produced no visible error at all, just a
splash that closed far too early. Caught it by re-running the same three-scenario test
suite (instant-ready-with-min-display, delayed-ready, never-ready-timeout) against the
redesigned version and noticing the first one closed at 0.7s instead of the expected 1.8s;
traced it to the exact line by running the same code with the try/except temporarily
removed so the real exception could surface. Re-ran all three scenarios after the fix --
all closed within 0.6s of their expected time. Also took an actual screenshot (a real Tk
window under a fresh, isolated Xvfb display, captured with ImageMagick's `import`) to
confirm the layout itself renders cleanly with no text overflow or overlap, rather than
trusting the widget-construction code by inspection alone.

Honest limit: verified with a real Tk window under Xvfb on Linux, and the specific
async-failure gap above was found and fixed based on that testing -- but not yet confirmed
against an actual Windows build that PyInstaller bundles Tcl/Tk's own DLLs correctly there
too. If it doesn't appear on Windows for that reason, the fix above means the app still
starts and works normally regardless; it would just be silently missing the splash. Also
note: "Segoe UI" (the font used throughout) will render as a generic fallback sans-serif
on the Linux test environment used to verify this -- it's a standard Windows system font
and will render as intended on the actual target platform.

**Added proper attribution for the numerical solver stack**, researched directly rather
than guessed: confirmed via sksundae's own documentation
(scikit-sundae.readthedocs.io) that `linsolver='sparse'` -- which `bt_engine.py` actually
uses, checked directly in the source rather than assumed -- is backed by SuperLU_MT
specifically, and that sksundae's own GitHub README explicitly requests this exact
attribution: cite sksundae itself, cite SUNDIALS per its own recommendations, and cite
SuperLU_MT via its reference guide if the sparse solver is used. Added all three to the
splash's "Built with" section: sksundae's own citation (Randall, 2024, its GitHub-listed
BibTeX entry), both papers sksundae's documentation itself cites for SUNDIALS (Hindmarsh
et al. 2005, the original SUNDIALS paper; Gardner et al. 2022, the more recent
flexibility-focused one), and SuperLU_MT's own reference-guide citation (Demmel, Gilbert &
Li, 1999, the asynchronous parallel supernodal algorithm paper -- the one specific to the
"MT" parallel variant, not the general sequential SuperLU citation). Window grown from
480x400 to 500x460 to fit the extra lines without crowding; re-ran all three timing
scenarios and re-screenshotted after the change to confirm neither the closing behavior
nor the layout broke.

**Replaced the `DEVELOPER_NAME` placeholder with the actual creator name, and added a
Licenses section.** The name was already present in bt.html's own footer ("Dynamic Column
Breakthrough Simulator (c) &lt;year&gt; Muthukrishnan Anand") -- used that directly rather
than a second, possibly-different name. Also switched the "Developed by" line to a
"(c) {year} Name" format matching the footer's own copyright style, using
`datetime.datetime.now().year` so it stays current automatically the same way the footer's
own `<span class="foot-year">` does via JS, rather than a value that goes stale.

Added a new "Licenses" section, researched rather than assumed: confirmed via
sksundae's own GitHub README and documentation that sksundae, SUNDIALS, and SuperLU_MT are
all BSD-3-Clause (the README states this directly -- "we only link against and distribute
packages with a BSD-3 license"), and confirmed NumPy and SciPy's licenses independently
(both BSD-3-Clause; Python itself is the PSF License, not BSD). Since every numerical
library here shares the same BSD-3-Clause license, this collapses into a single compact
line rather than five near-identical ones. This app's own license (CC BY 4.0) is also
listed, matching bt.html's own footer badge. Window grown again, 500x460 to 500x510, to
fit the new section; re-ran all three timing scenarios and re-screenshotted once more to
confirm the final layout is still clean at this size.

**Audited bt.html for any other third-party libraries needing attribution** (the "for
plotting etc." question), rather than assume the credits list was already complete.
Checked every embedded/bundled library reference in the file directly: found KaTeX (math
rendering, with its auto-render extension bundled inline, fonts embedded as base64) --
confirmed via its own GitHub license file it's MIT License, Khan Academy. Separately
checked the charting itself specifically, since that's what "plotting" would usually mean:
found an existing code comment stating the charts explicitly "replace Chart.js" with a
custom, hand-written "interactive canvas plot engine... ported from isotherm-explorer" --
i.e. the same author's own earlier project, not a third-party dependency, so nothing to
attribute there. No other charting library (Plotly, D3, Highcharts, etc.) is referenced
anywhere in the file. Added KaTeX to both: bt.html's own existing footer credit line
(the natural home for a frontend-only dependency, alongside the Claude and theory
citations already there) and the Python splash's "Built with"/"Licenses" sections (for a
complete "about this application" picture, since it's part of what the whole tool is built
from even though the backend process itself never touches it). Window grown once more,
500x510 to 500x545, for the two new lines; re-ran all three timing scenarios and
re-screenshotted to confirm the final, complete layout is still clean.

**Audited bt_server.py's own top-level imports specifically** (the "to create the server
we use other libraries that are missing" follow-up), rather than assume the previous
audit of bt.html covered everything. Listed every `import`/`from` line in the file: found
`fastapi` and `uvicorn` as the only genuinely-missing third-party dependencies -- these
are what actually make the client-server architecture work (FastAPI defines the routes,
uvicorn is the ASGI server actually running them), and neither had been credited anywhere
despite the whole "local web server" design being built on them. Everything else imported
(`asyncio`, `socket`, `threading`, `multiprocessing`, `tkinter`, etc.) is Python's own
standard library, already covered by the existing Python credit -- confirmed this
explicitly rather than assume, since `tkinter` in particular is easy to mistake for a
separate dependency given it's only imported deep inside `_show_splash()`, but it ships
with CPython itself. Verified licenses before adding either: FastAPI is MIT License,
uvicorn is BSD-3-Clause (Encode OSS Ltd) -- confirmed via uvicorn's own LICENSE.md text
directly, not just a secondary source. Added "Local web server via FastAPI and uvicorn"
to "Built with", and folded each into the existing license lines by license family
(uvicorn alongside the other BSD-3-Clause entries, FastAPI alongside KaTeX's MIT entry)
rather than adding two more near-duplicate lines. Window grown once more, 500x545 to
500x565, for the one new "Built with" line; re-ran all three timing scenarios -- one came
back outside tolerance on the first pass (2.83s vs an expected ~1.8s, from three tests run
back-to-back), re-ran that specific scenario four more times in isolation and got a
consistent ~1.94-1.96s each time, confirming the first result was a one-time timing blip
from resource contention between concurrent test runs, not a real regression, before
trusting the fix and re-screenshotting the final layout.

**Answered directly, and verified rather than only cited the code**: the splash (and the
browser auto-open) are both gated behind the same `if getattr(sys, 'frozen', False):`
check, which is only ever true inside an actual PyInstaller-built .exe -- a plain
`python bt_server.py` run never sets `sys.frozen`, so neither ever fires there; the user
gets the console banner only and opens the browser manually, exactly as before this
session's work started. Confirmed this empirically, not just by reading the gate: ran
`python bt_server.py` normally and checked the live process list at the 3-second mark --
only the one server process existed, no splash/tkinter child anywhere.

## build_exe.py

- **Filename bug**: bundled `bt_viewer.html` via `--add-data`, but `bt_server.py` looks up
  `bt.html` at runtime — a packaged `.exe` would fail to find its own UI. Fixed to
  `--add-data=bt.html:.`, matching the actual filename.
- Not yet verified against a real Windows build (no Windows machine / no `sksundae` wheel
  available where this was written) — the bundling approach itself was smoke-tested on
  Linux with scipy substituted for `sksundae`. Report back what PyInstaller's own error
  messages say if the real Windows build hits a missing hidden-import.
- **Confirmed working on Windows** (PyInstaller 6.22.2, Python 3.13, conda env) — builds
  and runs the default case successfully end to end. Output is ~200MB, which is expected
  given `--collect-all` on both scipy and sksundae, not a build defect.
- **Explicitly bundles tkinter** (`--hidden-import=tkinter`, `--collect-all=tkinter`) for
  the new startup splash screen in bt_server.py -- it's only imported inside a function
  called via `multiprocessing.Process`, not at module level, which PyInstaller's static
  import scanner is prone to missing. Not yet confirmed this correctly bundles Tcl/Tk's own
  DLLs on an actual Windows build; the splash screen degrades to silently not appearing
  rather than breaking anything if it doesn't (see bt_server.py's own changelog entry).

### Packaging size — deferred ideas (not yet tried)

Revisit these when packaging work resumes; none implemented or tested yet.

1. **UPX compression** — lowest risk, still not tried. PyInstaller auto-detects UPX if
   installed and compresses bundled binaries, often 30-50% smaller with zero functional
   change. Just install UPX and re-run `build_exe.py`; no script changes needed.
2. **Switch numpy/scipy off Intel MKL** — likely still the single biggest win available,
   larger than item 3 below, and NOT addressed by anything done here. The build log showed
   MKL-linked BLAS (`mkl_blacs`, `mkl_rt.dll`, `impi.dll` warnings) — MKL bundles multiple
   copies of the same routines compiled for different CPU instruction sets
   (SSE/AVX/AVX2/AVX512). A `pip`-based numpy/scipy (or `conda install nomkl`) typically
   uses OpenBLAS instead, dramatically smaller. Requires rebuilding the conda env and
   re-verifying the whole pipeline works, but no code changes. Still open.
3. **Narrow `--collect-all scipy` to just what's used** — DONE, with real measurements and
   real testing, though still short of a full Windows-build confirmation (see caveat
   below). Measured scipy's actual local install at 111MB total. bt_engine.py's own code
   only calls `scipy.integrate.simpson`/`trapezoid` and `scipy.sparse.lil_matrix`, but a
   naive "exclude everything else" would have broken the build: actually importing just
   those two in isolation and inspecting `sys.modules` showed scipy's own internals
   transitively pull in `linalg`, `optimize`, `special`, `spatial`, `fft`, and `constants`
   too (this is why the item was flagged "highest risk" -- confirmed that risk was real).
   The 10 submodules that ARE genuinely unused even transitively (`stats` 18MB, `io` 7.1MB,
   `signal` 5.2MB, `interpolate` 4.1MB, `ndimage` 2.3MB, `cluster` 1.2MB, `fftpack` 1.1MB,
   `odr`/`misc`/`datasets` ~1MB combined -- about 40MB, roughly a third of scipy's total)
   were verified safe by blocking all ten at Python's own import mechanism (raising
   ImportError if anything tried to import them) and re-running the full `--verify` suite
   (68/68 checks) plus real `run_case()` scenarios covering adsorption, desorption, the
   noble-gas bypass, and combined-mode mass transfer -- all passed with the blocks active.
   `build_exe.py` now excludes exactly those 10 via `--exclude-module`, and switched
   `--collect-all=scipy` to `--collect-binaries=scipy` (compiled extensions only, not the
   ~40MB of now-excluded pure-Python source/data). Also added defensive
   `--exclude-module` for matplotlib/tkinter/PyQt5/PySide2/PySide6/IPython/pytest/pandas --
   confirmed absent from every import statement in bt_engine.py/bt_server.py, harmless to
   list even if not installed. **Caveat**: this is the strongest verification possible
   without an actual Windows PyInstaller build -- a Python-level import guard is not
   identical to PyInstaller's own static modulegraph analysis, which could theoretically
   need one of these files for a reason a runtime guard wouldn't catch. If the built exe
   raises "No module named scipy.X", remove that one line from
   `EXCLUDED_SCIPY_SUBMODULES` in `build_exe.py` and rebuild.
4. **Reverted item 3 back to `--collect-all=scipy` / `--collect-all=sksundae`** per an
   explicit request to return to the confirmed-working-on-real-Windows baseline rather than
   the narrower, import-guard-verified-but-not-Windows-verified build. The exclude list
   itself is still valid and captured above if picked back up later -- nothing about the
   Python-level verification changed, only the choice of which risk to accept.

