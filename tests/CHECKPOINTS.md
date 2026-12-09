# C rhs port - checkpoint procedure

Every step ends on a git tag. A tag is only created after its gate passes.
To go back to the last working state: `git checkout <tag>` (look), or
`git switch -c retry-<step> <tag>` (start again from it). Never `git reset --hard` on the development repository.

## Full C pipeline (plan: project doc claude/c-pipeline-plan.md)
| Tag | Step | Gate | Result |
|---|---|---|---|
| c_pipe_p7 | C engine is the default (BT_ENGINE unset -> C; =py -> Python). If the C core does not load and BT_ENGINE is unset, the run uses Python and the result carries a warning; with BT_ENGINE=c the load error is raised. run_case_py = the Python engine (parity tests call it). build_exe.py: preflight loads core/bt_core.{dll,so,dylib} and checks the ABI, --add-binary puts it at core/ in the bundle, post-build check lists the bundle. Logs tab and Computed params name the engine. | tests/engine_default.py; --verify both engines; P5; PyInstaller onedir build on Linux + /api/simulate on the frozen app | 5/5; 144/144 C, 144/144 Python; P5 PASS; frozen app [env] engine=C bt_core.so, run on C (2176 steps) |
| c_pipe_p6_win | Windows 11, python 3.13.15, numpy 2.5.3, scipy 1.18.1, sksundae 1.1.3, bt_core.dll ABI 15 (zig cc build) | tests/run_all_windows.bat -> tests/windows_results.txt | --verify 144/144 both engines; S1-S5, P1, P2, P4, neg_y1 PASS; P3 PASS; P5 9/9 PASS (max \|Welch t\| 2.22; C 7-31x faster: 13X ads 11.1 s -> 0.39 s); scan seed 1 x100: 99 ok, 1 timeout = case 27 (dP/P per cell 4e-8, 'very low pressure drop') |
| c_pipe_p3f | Stall fallback inside CVODE (C): BDF order varies up to 5 with stability limit detection; if 5000 steps advance < 0.1 % of the run, CVodeReInit at the current state with max order 4 (once); solver['order_capped_at_s'] + log line; ABI 15. Outlet stays at P_feed (user decision); meta['dP_bed_Pa']; advice: higher feed flow, smaller particles or a longer column | --verify both, P3, P5, S6; 600-case scans with/without | 140/140 both; P3/P5/S6 PASS; scans 596 -> 598/600 finish (rescued seed1 210, seed2 19; also seed1-old 155); triggered in 8/600, 4 of them would have finished anyway (y1/yF change <= 8e-5, faster); still failing seed1 27, seed2 214 (dP/P per cell 4e-8, 9e-8) |
| c_pipe_p3e | Python brought level with C where possible: CVODE step limit from the same 200 MB recorded-trajectory budget (max_record_steps(N), was 500 000); mass-balance warning when the closure residual is < 0.5 % of the flow (bed uptake tiny), both engines; low-pressure-drop advice = higher feed flow or smaller particles only | --verify both, P3, P5, S6 | 140/140 both; P3/P5/S6 PASS; all 74 scan runs with mb1 >= 5 % get the warning (residual <= 0.23 % of flow); STALD stays C-only (sksundae has no option) |
| c_pipe_p3d | Low pressure drop warning (both engines): Case.dP_cell_rel = \|Ergun dP over one cell at feed\| / P (C: BtCaseFull.dP_cell_rel, ABI 14); below 1e-6 'Low pressure drop' (may be slow), below 1e-7 'Very low pressure drop' (likely to stall); printed before the solve, added to the failure message, in meta['warnings'] (+ y1 < -1e-5 warning) and meta['dP_cell_rel'] | --verify (+2 checks), parity_p1, p4, p5 | 140/140 both engines; P1 PASS (new field compared); P4, P5 PASS. Scans: dP_cell_rel < 1e-6 in 91/600 cases, 3 failed, all < 1e-7 (3 of 6) |
| c_pipe_p3c | y1 < 0 handling in both engines (Y1_NEG_REFLECT = 1e-5): isotherm continued by point reflection q(-a) = 2q(0) - q(a), straight line past -1e-5; LDF K1 and isosteric heats at the mirror point, K2 reflected like q; recorded y1 in (-1e-5, 0) reported as 0, below -1e-5 kept and WARNED; ABI 13 | tests/parity_neg_y1.py + all S/P gates + --verify (both engines) + scans | neg_y1 PASS (C vs Py rel <= 1.1e-14; slope jump across 0 <= 1.1e-3, was ~100x); S1-S5, P1-P5, S6 PASS; 138/138 both engines; P5 max \|Welch t\| 1.97 (was 3.12); scans 298/300 + 298/300 (was 296 on seed 2) |
| c_pipe_p3b | CVODE stability limit detection on (CVodeSetStabLimDet, order 5 kept); whole-run budgets: 200 MB recorded trajectory + 900 s wall clock -> status -1003 with the points so far; ABI 12. IDA prototyped and dropped | `BT_ENGINE=c python bt_engine.py --verify`, tests/parity_p3.py, tests/parity_p5.py, tests/scan_failures.py | 138/138; P3 9/9 PASS; P5 9/9 PASS (max \|Welch t\| 3.12, limit 3.5); scan seed 1 (old micropore Dc): 286 -> 290/300 finish; scan seed 2 (realistic Dc): 296/300 |
| c_pipe_p5 | whole run in one C call (bt_run) + BT_ENGINE=c\|py switch in run_case (default py); Result/JSON built from C outputs | `BT_ENGINE=c python bt_engine.py --verify`, tests/parity_p5.py | 138/138 on the C engine; JSON structure identical (13 configs); 7 input-error cases; 8-vs-8 end-to-end ensembles, 9 configs, max \|Welch t\| 2.20, 0 degenerate; 4-18x faster (total 9x) |
| c_pipe_p4 | post-processing (core/bt_post.c): outlet series, v_out, probes, inlet-face series, mass balances, T_bed, actual-T loadings, final IAST check | tests/parity_p4.py | numpy/scipy sum, trapezoid, simpson (odd/even), linspace: 14 995/14 995 bit-identical (n 2..3000); 38 configs, 924 635 values on the same trajectory, worst rel 2.0e-12; flux-balance residual % judged on term scale |
| c_pipe_p3 | C CVODE driver (core/bt_solve.c): SUNDIALS 7.9.0 bundled, band LU (cell-major, half-bandwidth 17), P2 Jacobian, C rhs called directly | tests/parity_p3.py (12-vs-12 ensembles, Python post-processing on both sides) | 9/9 configs PASS, 54 rows, max \|Welch t\| 2.28, 0 degenerate runs either side; forced failure (rtol = atol = 0) reported as CV_ILL_INPUT; full runs 8.4x faster |
| c_pipe_p2 | Jacobian set-up (core/bt_jac.c): CSC pattern, constraints, column groups, colored FD Jacobian | tests/parity_p2.py | pattern + constraints N 3..100 identical; groups = scipy in 42 (N, order) cases; 180/180 FD Jacobians bit-identical to sksundae's formula (6 configs, identity + random groups, with/without constraints) |
| c_pipe_p1 | case builder, scalar equilibria, initial state (core/bt_case.c) | tests/parity_p1.py | 285 configs, 27948 fields, 97.6 % bit-identical, worst 9.9e-14; 11 error cases match (incl. which error wins) |

Note (P2): scipy group_columns with order=None (as sksundae calls it) shuffles columns with an OS-seeded RNG, so the
Python engine's Jacobian grouping differs run to run (35-41 groups, values equal up to round-off). The C pipeline
groups in natural order: 30 groups at every N (the minimum: 6 variables x 5-cell stencil), ~25 % fewer rhs calls per
Jacobian, reproducible runs.

Notes (P3):
- Linear solver: KLU was chosen first, then dropped - KLU and BTF are LGPL-2.1 (the engine is
  distributed as a binary and as WebAssembly, which links statically). SUNDIALS' band LU (BSD-3) with cell-major ordering needs no sparse library.
- CVODE's max_num_steps (500 000) is a per-call limit; in CV_ONE_STEP mode (one step per call, both engines) there is
  therefore no overall step cap - same in Python and C.
- sksundae 1.2.0 aborts the process (double free) after correctly raising on rtol = atol = 0 (pre-existing; the app
  does not expose tolerances). The C driver returns CV_ILL_INPUT cleanly.

## Run a gate
First `python tests/test_report_selfcheck.py` (proves the gate can fail), then:
```
bash core/build.sh                        # Linux/macOS, needs gcc
python -W ignore tests/parity_sN.py       # exit code 0 = PASS
```
Windows: use the prebuilt core\bt_core.dll (see core/build_windows.sh), then the same python command.

## Steps
| Tag | Step | Gate | Pass rule |
|---|---|---|---|
| c_rhs_s1 | primitives: aff_bar, clamps, weno, Dm, knudsen, dispersion x5, wakao, ergun x4, Peh | tests/parity_s1.py | 126/126, rel <= 1e-12 |
| c_rhs_s2 | 13 isotherms q + psi, sat_cap | tests/parity_s2.py | 326/326 + 5 sat_cap defaults, rel <= 1e-12 |
| c_rhs_s3 | competitive_solve, iast2_solve_vec, iast_solve_vec, warm-start cache | tests/parity_s3.py | 522/522; masks identical; competitive rel <= 1e-12; IAST outputs rel <= 1e-10 (= Newton tol) |
| c_rhs_s4 | isosteric_heat, compute_MTC | tests/parity_s4.py | 327/327; rel <= 1e-12, DSBET auto heat rel <= 1e-9 (finite difference) |
| c_rhs_s5 | full rhs | tests/parity_s5.py --quick | 20/20 configs; A: intermediates rel <= 1e-12 (Q <= 1e-10); B: each dydt element within 1e-10 x sum of |terms|; NaN pattern + peak_v identical |
| c_rhs_fix2 | inert-carrier absent component -> 0 (Python + C) | --verify both backends, parity_s3, s5 He replay, s6 He ensemble K=24 | 137/137 x2; 522/522; PASS; 0/24 degenerate both, PASS |
| c_rhs_toth1 | Toth psi node recurrence in C (2.8x psi, 3.6-3.7x AC runs) | parity_s2, s3, s5 AC replays, --verify BT_RHS=c, s6 ensemble AC ads/des | 326/326 (Toth 24 ulp); 522/522; PASS; 137/137; PASS |
| c_rhs_fix3 | inert gas loads exactly 0 at start/end equilibrium (mb2 shows 0 %) | --verify both backends | 138/138 x2 |
| c_rhs_s6 | BT_RHS=c switch in bt_engine.py (default py), bt_core_bridge.py, Windows DLL build | `BT_RHS=c python bt_engine.py --verify` + tests/parity_s6_ensemble.py | 135/135 both backends; ensemble: \|Welch t\| <= 3.5 and \|dmean\| <= solver err + 3 SE on every metric, <= 3 degenerate runs per backend |

## Expected differences
C uses the C library exp/log/pow; numpy uses its own vectorised versions. They differ by 1-4 ulp.
log() near 1 (psi of DSBET/BET-like terms) magnifies that to <= ~200 ulp (rel ~2e-14). Not a porting error:
the same Python function called with scalars instead of arrays matches C exactly.

Iterative solvers: IAST stops when the Newton step in ln P* is < 1e-10, so C and Python agree to that tolerance,
not to machine precision. Seen only at the near-pure clip edge (y = 1e-6): rel up to 1.4e-11.

DSBET heat with mode 'auto' is a central difference (step 1e-5 relative), which magnifies 1-4 ulp q differences
by ~1e5: seen up to 4.4e-11.

Whole rhs: dydt cancels heavily (dx = K(x*-x) near equilibrium, dP = rP + (P/T) rT), so 1-4 ulp input differences
show up as large *relative* differences of a cancelled result (seen 8e-6 at |dP| ~ 1e-6). The S5 gate therefore measures
each element against the sum of the absolute values of its terms (the floating-point error scale) and separately
requires every intermediate to match to 1e-12. numpy 2.5 on X86_V4 has its vectorised exp/log/pow compiled in as
baseline (NPY_DISABLE_CPU_FEATURES cannot switch them off), so bit-identical dydt is not reachable.

Full runs (S6): CVODE adapts its steps, so 1e-15 differences change the step sequence and every result moves a little.
Python alone, with its rhs input jittered by 1e-15 at every call, moves a desorption t95 by ~0.03 s. So one C run vs one
Python run compares two random draws. tests/parity_s6.py prints that single-run comparison (information only);
tests/parity_s6_ensemble.py is the gate: 12 jittered Python runs vs 12 jittered C runs per config, compared as
distributions.
Criterion history (kept visible on purpose): the first full ensemble run (tests/parity_s6_ensemble_result_v1.txt) used
|dmean| <= solver error without a sampling-noise term; 8 configs flagged rows with |Welch t| <= 2.42. A 12-run mean
difference carries its own noise (SE), so the rule became |dmean| <= solver error + 3 SE. Re-evaluated on the v1 numbers:
48/48 rows pass, worst ratio 0.62. The 9th config (He) then exposed the degenerate-run problem below.

## Known pre-existing Python issues (NOT changed, need a decision)
### FIXED in c_rhs_fix2: 13X + He (inert carrier) jammed the CO2 front in ~1 of 12 runs
Symptom: with a 1e-15 rhs jitter, ~1/12 runs (both backends) gave no breakthrough, T peak 132-189 C, mb1 error 31-37%,
and CVODE reported success; others failed outright.
Cause: iast_solve_vec's inert-carrier branch computed the adsorbing component's loading with the model's own clamp,
which returns 1e-8 at P = 0. A cell pinned at y1 = 0 by CVODE's y >= 0 constraint then had q* = 1e-8 with C = 0, so
q*/C ~ 1e4 collapsed the macropore LDF constant (K1 9e-6 vs ~0.06 1/s) - the same jammed-front mechanism fixed earlier
in competitive_solve. The cell stayed at exactly 0 from t ~ 3 ms and blocked the front. Non-inert IAST and competitive
already return exactly 0 for an absent component.
Fix: absent component (y <= 1e-12) -> loading 0 in the inert branch (Python + C). New --verify check (137 total) fails on
the old code. Result: 24 jittered runs per backend, 0 degenerate (was 2/24 Python); good-run results unchanged
(t50 86.3721 vs 86.3722 s, T peak 98.165 C, mb1 0.1167 vs 0.1170 %, all within spread). C vs Python ensemble: PASS,
|Welch t| <= 1.28 (tests/parity_s6_he_fixed_result.txt).

### FIXED in c_rhs_fix3: inert component mass balance showed 100 %
eq_loading (start/end equilibrium) and the single-cell iast_solve took the inert gas's loading from the isotherm clamp,
1e-8 instead of 0; it seeded x2_0, stayed there (K2 = 0), and err_pct = |0 - 1e-8| / 1e-8 = 100 % (1e6 % at actual T).
Now a zero-capacity component loads exactly 0, so err_pct is 0 by itself. He/Ar ads and des: 0 %; N2 and CALF-20
controls unchanged. New --verify check (138), fails on the old code. Python only (C rhs already gave 0).

### FIXED in c_rhs_fix1: DSBET + heat mode 'auto' crashed rhs
_isosteric_numeric used builtin max(T*1e-5, 1e-3); rhs passes T per cell, so it raised ValueError on the first call.
Now np.maximum (same value per cell). New --verify check (136 total) fails on the old code, passes on the new.
parity_s4 compares the array path; parity_s5 replays a DSBET + auto case (dH/sig tolerance 1e-9, finite difference).

## Decisions (user)
- 2026-12-08: 13X film T_out peak systematic -0.3 mK (Welch t -2.4/-2.9, about the solver error) - ACCEPTED.
- 2026-12-08: activated carbon rechecked (tests/ac_recheck.md): exact Toth psi would change nothing beyond solver error;
  24-config sweep clean on both backends.

- 2026-12-09: CVODE stability limit detection ON by default (C engine only; sksundae does not expose it). Step limit
  replaced by a 200 MB memory budget for the recorded trajectory (+ 900 s wall clock). IDA dropped. Failure scans use
  realistic micropore Dc (1e-15..1e-12 m2/s at Rc 1 um -> Dc/Rc^2 1e-3..1 1/s; Ruthven 1984 Fig 6.13 CO2-4A 5-9e-13).

## Solver robustness findings (2026-12-09, tests/scan_failures.py)
- Hot feed into a cold bed (50-94 C vs 25 C): an odd-even (checkerboard) pressure / face-velocity mode appears and
  BDF order 4-5 goes unstable -> h ~2e-8 s forever (cases seed1 86/134/144/213). Max order 3 or stability limit
  detection fixes it. Over 300 cases: ord5 286, ord5+STALD 290, ord4+STALD 289, ord3 290 finish; ord5+STALD moves
  finished results least (181 identical, y1/yF <= 3.4e-4, T <= 12 mK, mb1 <= 0.19 points). One case (seed1 155) that
  ord5 finished in 0.13 s stalls with STALD (same oscillation); seed2 109 stalls either way. Root cause = the
  collocated P/v discretisation admits the odd-even mode; not fixed.
- IDA (prototype, not kept): rescued exactly the 4 STALD cases, none of the Newton failures.
- Micropore k = 15 Dc/Rc^2 of 500-1300 1/s (old scan range, not realistic): Newton fails every step in the desorption
  tail where y1/x1 reach the clamp at 0. With realistic Dc: 99/101 micro cases finish; seed2 26/122 still fail with
  ncfn ~ steps at the leading edge of the front (open).
- mb1 >= 5 % in 39/287 seed1 runs is identical on the Python engine (4 digits): low P, high Q, residence ~0.04 s, the
  bed takes up < 0.04 % of the throughput so n_in - n_out is integration error. Reporting issue, not a C bug.
- Without a budget CVODE recorded every step until the OOM killer stopped it (>3 GB).

- 2026-12-09: outlet pressure stays = P_feed (Haghpanah 2013 adsorption-step BCs: inlet velocity fixed, outlet
  pressure fixed); no separate P_out input. CVODE: variable order to 5 + STALD, order 4 after a stall.
- 2026-12-09: low pressure drop handled by a warning that names the inputs to change (option c), not by a
  reformulation. UI must still show meta['warnings'] (bt.html/JS on the PC).
- 2026-12-09: Newton failures fixed by continuing the isotherm through y1 = 0 (reflection), not by softplus /
  zero-below smoothing / exact Jacobian / tighter tolerances (all measured, see findings). User rule: recorded y1 in
  (-1e-5, 0) is reported as 0.

## y1 < 0 findings (2026-12-09)
- Cause of the Newton failures: y1 clipped to 0 before the isotherm -> slope of the y1 equation jumps ~-6e4 -> ~-400
  at y1 = 0; Newton trial values at the front edge (y1 ~ 1e-11) cross it every step.
- Not the cause / not a cure: FD Jacobian accuracy (column-wise central differences = autodiff stand-in: 26/122/13
  still fail, 5-10x slower); WENO eps 1e-10 -> 1e-6 (1/7); rtol 1e-8 (fixes 1/6 Newton cases, 4/60 good cases then
  fail, 6x slower; atol 1e-9: 1.7x slower); softplus eps 1e-10 (5/6 but shifts y1 >= 0: y1c(0) = 6.9e-11, 31 % at
  1e-10, breaks the q1(0) = 0 check); C1 smoothstep that is 0 below 0 (2/6: zero slope below 0 is the defect).
- Reflection alone left a second kink in film/macropore: K = f(q/C) at the clipped point. K1/heat at the mirror
  point + K2 reflected -> slope jump <= 1.1e-3. Remaining pre-existing kinks inside |y1| <= 1e-12: IAST treats
  y <= 1e-12 as absent, and the LDF q/C ratio at y1 = 0 falls back to its 1e-12 floors.
- Darcy runs (no y1 >= 0 constraint), 112 finished scan cases: min recorded y1 -8e-8; 48 runs below -1e-9; none
  below -1e-5. Case seed2 64 (Darcy film) went 40164 -> 2785 steps.
- Remaining failures, 600 cases (seed 1 + 2, realistic Dc): seed1 27, seed2 19, seed2 214 = per-cell dP/P 4e-8..9.5e-8
  (pressure tolerance problem); seed1 210 = STALD at order 5 pins h at 1.17e-3 s (finishes with STALD off, ord4+STALD
  or ord3; rhs bit-identical to c_pipe_p3b at all its accepted states, the trajectory just differs).

## Observed while testing (Python behaviour, unchanged)
13X preset + mtcMode 'micropore' (Dc=1e-11, Rc=1e-6, k=150/s) at N=12, t_run=1500: run_case did not finish in 300 s
(CVODE + fallbacks). S5 replays the first 6000 calls of such runs.

## Results log
- c_rhs_s1: 126/126, max 4 ulp, rel 4.7e-16
- c_rhs_s2: 326/326, q max 7 ulp; psi max 160 ulp (DSBET), rel 1.9e-14; Toth Simpson sum reproduces numpy pairwise sum bit for bit
- c_rhs_s3: 522/522; masks (both, mixed_converged, cache_valid over 40 warm-start calls) identical; 518 rows <= 1e-12, 4 rows 1.6e-12..1.4e-11 (y=1e-6 edge, both converged same sweep); competitive exact to <= 1e-12; non-SSL/DSL competitive rejected
- c_rhs_s4: 327/327; heat: 13 models x 5 param sets x (auto, const, linearQ) + preset components; MTC: 3 presets x (constant, macropore +/- knudsen, film, micropore, combined x 16 flag sets). 5 rows (DSBET auto heat) 1.1e-11..4.4e-11. Gate bug found and fixed in this step: Report.print read the tol column as the result (s3 rows were all PASS, re-run confirms); self-check test added.
- c_rhs_s5: 20/20 configs (6 preset runs + 14 variants: 4 dispersion models, film/micropore/constant/combined MTC, Knudsen solo, Darcy, auto heat, He inert, y_Feed=1 with 10122 reversed faces, Toth desorption). Worst intermediate 5.9e-14 (WENO face), worst output 6.2e-15 of term scale, peak_v identical.
- c_rhs_s5 re-run on the final library (Toth b hoisted, discarded IAST cells skipped): 20/20 PASS, same worst values.
- c_rhs_s6: --verify 135/135 with BT_RHS=py and BT_RHS=c (CLAUDE.md said 139; this bt_engine.py has 135). Speed on
  N=30 full runs (single runs, CVODE): 13X ads 7-9x, 13X des 8x, CALF-20 6-10x, Darcy 8x, film 7-9x, He 10x,
  activated carbon (Toth) 0.8-1.1x. Toth psi is an 80-interval Simpson integral: numpy runs it in SIMD, C in scalar
  libm pow; exact-preserving fixes (b once per integral, skip discarded IAST cells) took 460 -> ~240 us/call on a test
  state, ~600-800 us/call on real trajectories, about numpy's speed. Faster needs a numerical change (decision).
- c_rhs_toth1: Toth psi node values by recurrence (one pow per node). See tests/toth_variants.md for Simpson accuracy (5.2e-6), measured options and what was rejected.

## Browser build (plan: project doc claude/web-app-plan.md)
| Tag | Step | Gate | Result |
|---|---|---|---|
| w_1 | C engine as WebAssembly (zig cc wasm32-wasi reactor), JS loader | tests/parity_w1.py | 281 struct fields at identical offsets; 9 ensembles max Welch t 3.07; WASM 1.0-1.4x native time |
| w_2 | JS twin of prepare_request, input validation, params_to_struct | tests/parity_w2.py | 264 request bodies same outcome and message; 234 parameter sets byte-identical or same error |
| w_3 | JS twin of assemble_result, warnings, result_to_json | tests/parity_w3.py | 22 runs, 776,748 values plus all meta identical |
| w_4 | Web Worker engine, in-page /api/ answers, dist-web assembler | tests/web_w4.py (Playwright) | load, run payload identical to Node, Stop 0.01 s, 400 text, cp_gas, download, log |
| w_5 | UI shows engine warnings and the bed pressure drop (desktop and browser) | screenshot | toast + Computed params row |
| w_6 | Functional sweep of dist-web in Chromium, all outside requests blocked | tests/web_w6.py | 5 presets x ads/des (all charts and tabs filled), PNG/CSV/results CSV downloads, formatted report, save case -> load back, validation upload, NIST Cp, isotherm preview, 5 MTC modes, Darcy/Ergun, pre-flight block, tour, theme, How-to (69 KaTeX formulas offline), 0 page errors, 0 outside requests |
