"""Gate for the y1 < 0 branch (bt_engine.reflect_negative_y1 / bt_reflect_negative_y1, Y1_NEG_REFLECT = 1e-5).

1. C vs Python reflection at recorded states with some y1 cells forced negative (-1e-12 .. -3e-5, both sides of
   Y1_NEG_REFLECT): reflected q*, mirror-point q and C agree to rel 1e-9 (IAST Newton tol 1e-10). The whole rhs
   at these states is covered by parity_s5's replay rule; dx = K(q* - x) cancels, so it is not compared here.
2. Continuity at y1 = 0 on the C rhs: slopes d f / d y1_j over [h, 2h] and [-2h, -h] agree (same Jacobian on
   both sides), where the clip gave a jump of 100x or more. y1 = 0 exactly is not used: there the LDF ratio
   Q/C is 0/0 and falls back to its floors, and IAST treats y <= 1e-12 as absent (both pre-existing, unchanged),
   so h >= 1e-10. Tolerance 5e-3 (before: 100x jumps): K1 is kept at the mirror point (even in y1), its slope flips sign, but it
   multiplies q1* - x1 ~ 0 at the front edge.
3. The straight-line continuation past -Y1_NEG_REFLECT joins without a jump in value.
"""
import os
import sys
import io
import contextlib
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bt_engine as be
import bt_core_bridge as br

CONFIGS = [('ZEOLITE13X_PRESET', 'ads', {}),
           ('ZEOLITE13X_PRESET', 'ads', {'mtcMode': 'film'}),
           ('ZEOLITE13X_PRESET', 'des', {'mtcMode': 'micropore', 'Dc1': 1e-13, 'Dc2': 1e-13}),
           ('ACTIVATED_CARBON_PRESET', 'ads', {'mtcMode': 'combined'}),
           ('ACTIVATED_CARBON_PRESET', 'des', {'mtcMode': 'macropore'}),
           ('CALF20_PRESET', 'ads', {}),
           ('CALF20_PRESET', 'des', {'mtcMode': 'film', 'useErgunInertial': False}),
           ('ZEOLITE13X_PRESET', 'ads', {'gas2': 'He'})]
NEG = [-1e-12, -1e-9, -1e-7, -5e-6, -3e-5]


def main():
    rng = np.random.default_rng(7)
    ok = True
    worst = 0.0
    import ctypes as C
    lib = br.load()
    dp = lambda arr: arr.ctypes.data_as(C.c_void_p)
    for name, mode, ov in CONFIGS:
        p = dict(getattr(be, name)); p.update(mode=mode, N_grid=20, t_run=3000.0); p.update(ov)
        with contextlib.redirect_stdout(io.StringIO()):
            c = be.build_case(p)
        cs = br.build_case_c(p)
        tau, Y, info = br.solve_cvode_c(cs)
        N = c.N
        rc = br.rhs_case_to_struct(c)
        w_cfg, n_neg = 0.0, 0
        for _ in range(60):
            k = int(rng.integers(1, len(tau)))
            y = Y[k].copy()
            cells = rng.choice(N, size=int(rng.integers(1, 5)), replace=False)
            y[cells] = rng.choice(NEG, size=cells.size)
            n_neg += cells.size
            y1v, Pv, Tv = y[:N], y[2 * N:3 * N], y[3 * N:4 * N]
            Tj = np.maximum(Tv, 50.0 / c.T0) * c.T0
            Pj = Pv * c.P0
            Pbar = np.maximum(Pj, 1.0) / 1e5
            y1c = np.clip(y1v, 0.0, be.Y1_ISO_MAX)
            res = be.isotherm_solve_vec(c, [c.comp1, c.comp2], y1c, 1 - y1c, Pbar, Tj)
            Q1, Q2 = np.array(res['qAds'][0], float), np.array(res['qAds'][1], float)
            C1 = Pj * y1c / (be.R_GAS * Tj)
            C2 = Pj * (1 - y1c) / (be.R_GAS * Tj)
            neg = y1v < 0
            py = be.reflect_negative_y1(c, y1v, neg, Pbar, Pj, Tj, Q1, Q2, C1, C2)
            cq = [np.ascontiguousarray(v, dtype=float).copy() for v in (Q1, Q2, Q1, Q2, C1, C2)]
            args = [np.ascontiguousarray(v, dtype=float) for v in (y1v, Pbar, Pj, Tj)]
            lib.bt_reflect_negative_y1(C.byref(rc), N, *[dp(a) for a in args], *[dp(a) for a in cq])
            for a_, b_ in zip(py, cq):
                d = np.abs(np.asarray(a_) - b_) / np.maximum(np.abs(np.asarray(a_)), 1e-30)
                w_cfg = max(w_cfg, float(d[neg].max()))
        good = w_cfg <= 1e-9
        ok &= good
        worst = max(worst, w_cfg)
        print(f"1. {name[:-7]:<17} {mode} {str(ov):<58} negative cells {n_neg:4d}  worst rel (q*, qm, C) {w_cfg:.2e}  "
              f"{'PASS' if good else 'FAIL'}")

    p = dict(be.ZEOLITE13X_PRESET); p.update(mode='ads', N_grid=20, t_run=3000.0, mtcMode='film')
    with contextlib.redirect_stdout(io.StringIO()):
        c = be.build_case(p)
    cs = br.build_case_c(p)
    tau, Y, info = br.solve_cvode_c(cs)
    f = br.CRhs(c)
    N = c.N
    j = N // 2
    k = int(np.argmax(Y[:, j] > 1e-8))          # just before the front reaches cell j: y1 ~ 0 there
    k = max(k - 1, 1)
    y = Y[k].copy()
    y[j] = 0.0
    t = tau[k]
    worst_jump = 0.0
    for h in (1e-10, 1e-9):   # above the IAST presence threshold y > 1e-12 (unchanged, see note)
        yp = y.copy(); yp[j] = h
        ym = y.copy(); ym[j] = -h
        yp2 = y.copy(); yp2[j] = 2 * h
        ym2 = y.copy(); ym2[j] = -2 * h
        sp = (f(t, yp2).copy() - f(t, yp).copy()) / h
        sm = (f(t, ym).copy() - f(t, ym2).copy()) / h
        rows = [v * N + j for v in range(6) if abs(sp[v * N + j]) > 0]
        jump = max(abs(sp[i] - sm[i]) / max(abs(sp[i]), abs(sm[i])) for i in rows)
        worst_jump = max(worst_jump, jump)
    good = worst_jump < 5e-3
    ok &= good
    print(f"2. slope of f at y1 = 0 from +h and -h (13X film, cell {j}): worst relative jump {worst_jump:.2e}  "
          f"{'PASS' if good else 'FAIL'}")

    d = be.Y1_NEG_REFLECT
    vals = []
    for yy in (-d * (1 - 1e-9), -d * (1 + 1e-9)):
        y2 = y.copy(); y2[j] = yy
        vals.append(f(t, y2).copy())
    rows = [v * N + j for v in range(6) if abs(vals[0][v * N + j]) > 0]
    gap = max(abs(vals[0][i] - vals[1][i]) / max(abs(vals[0][i]), 1e-300) for i in rows)
    good = gap < 1e-6
    ok &= good
    print(f"3. value across y1 = -{d:g} (straight-line join): worst relative gap {gap:.2e}  {'PASS' if good else 'FAIL'}")
    print(f"y1 < 0 branch: {'PASS' if ok else 'FAIL'}")
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
