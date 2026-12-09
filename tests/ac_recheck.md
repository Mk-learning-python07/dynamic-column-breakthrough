# Activated carbon (Toth/IAST, Dantas et al. 2011) - recheck after c_rhs_toth1 (2026-12-08)

No experimental breakthrough data for this preset is in the project, so the recheck is numerical.

## 1. Equilibrium: Simpson n=80 (current) vs reference n=2000 (error ~1e-11)
96 states (T 280-350 K, P 0.5-3 bar, y1 0.01-0.9), both components of the mixed IAST loading:
max relative difference 9.4e-7 (T 350 K, 1.3 bar, y1 0.01, CO2), median 2.2e-7 - below the solver rtol (1e-6).
Simpson's own 5.2e-6 psi bias largely cancels between the two components.

## 2. Full runs (N=30, t_run 12000 s): effect of an exact Toth psi vs noise and solver error
| metric | ads: effect | ads: run sd | ads: solver err | des: effect | des: run sd | des: solver err |
|---|---|---|---|---|---|---|
| t5 s | 1.9e-5 | 3.3e-4 | 1.0e-4 | 2.6e-5 | 7.1e-5 | 3.5e-5 |
| t50 s | 9.8e-5 | 7.6e-5 | 4.7e-6 | 3.9e-4 | 5.2e-4 | 7.4e-4 |
| t95 s | 1.4e-2 (on 64.18 s) | 4.1e-3 | 1.4e-2 | 7.9e-5 | 1.7e-3 | 4.6e-4 |
| T_out peak C | 1.2e-4 | 1.7e-4 | 3.0e-5 | 2.3e-6 | 3.8e-6 | 8.6e-7 |
| mb1 err % | 1.8e-3 | 8.2e-4 | 2.2e-3 | 7.0e-5 | 2.4e-4 | 8.5e-4 |
Run sd: 8 Python runs with 1e-15 rhs jitter. Solver err: rtol 1e-6 vs 1e-7.
Conclusion: an exact Toth psi would move nothing beyond solver error / run noise. Not needed.

## 3. Robustness sweep, both backends (CVODE only, no fallbacks)
y_Feed 0.05 / 0.15 / 0.3 / 0.5 x ads/des x N 20 / 30 / 60 = 24 configs: no failures, no degenerate runs.
t50 C vs Python <= 4e-5 relative in 23/24; the 24th (des, y 0.3, N 30, 1.2e-4 = 2 ms on 17 s) is run noise:
10 jittered runs each, Python 17.02168 +- 0.00056 s (range 17.0211-17.0228), C 17.02206 +- 0.0010 s, Welch t 1.02.
mb1 error <= 0.71 % (ads, N=20) and halves with each grid doubling (0.48 -> 0.32 -> 0.16 % at y 0.05); mb2 <= 0.028 %.
C speed on these full runs 1.5-7x (N=60 lowest: post-processing and solver overhead are Python).
