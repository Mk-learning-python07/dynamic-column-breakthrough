# Toth spreading pressure in C - measured options (2026-12-08)

psi_TOTH = qs * integral_0^{bP} (1 + s^t)^(-1/t) ds, computed (Python and C) by Simpson n=80 on a geometric grid
P' = P e^{-x}, x in [0, X], X = max(14, ln(max(bP, 1)) + 14), plus the analytic Henry tail.

## Accuracy of the Simpson rule itself (vs mpmath quad, 30 digits)
t = 0.3 ... 1.0, bP = 1e-6 ... 1e4: max relative error 5.2e-6, at low bP (Henry region). That equals Simpson's
h^4/180 for h = 14/80. At t = 1 the exact value is ln(1 + bP); Simpson is 5.2e-6 high at small bP.
In IAST both components carry nearly the same relative bias, so it largely cancels.

## Options measured
| Option | psi speed | Change vs before | Status |
|---|---|---|---|
| A: per node exp + 2 pow (c_rhs_s6) | 3.83 us | - | replaced |
| B: same grid, nodes by recurrence (e_k = r^k, (bP_k)^t = (bP)^t rt^k), 1 pow per node | 1.35 us (2.8x) | <= 6.2e-16 random cases, <= 3.4e-15 edge cases (t 0.05-3, P 0/NaN/inf) | ADOPTED c_rhs_toth1 (C only; Python unchanged) |
| IAST per-cell early stop (cells stop iterating once converged) | 1.3x more on Toth, 1.06x on 13X | dydt differs up to 1.6e-3 rel on non-trivial values | REJECTED: deviates from Python's procedure, small gain |
| Exact closed form (Lerch / incomplete beta: psi/qs = sum v^(n+1/t)/(t n + 1), v = z^t/(1+z^t)) | not built | removes the 5.2e-6 Simpson bias in Python AND C | OPEN: model-numerics change, needs re-validation of Toth cases |

## Effect of B
rhs on recorded activated-carbon trajectories (N=30): python 914/938 us, C before 595/614 us, C now 201/254 us per call.
Full runs (12 jittered each): C 3.6x (ads) and 3.7x (des) faster than Python; ensemble gate PASS.
Gates: parity_s2 326/326 (worst Toth psi 24 ulp vs Python), parity_s3 522/522, parity_s5 AC replays PASS,
--verify 137/137 with BT_RHS=c.
