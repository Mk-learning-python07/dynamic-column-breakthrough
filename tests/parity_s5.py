"""S5 parity: the full C rhs vs bt_engine.make_rhs, replayed on real solver trajectories.

For each configuration run_case() runs with a recorder around make_rhs that stores every (t, y) the solver passed.
A fresh Python rhs and a fresh C rhs are then fed that exact sequence (so the IAST warm-start cache follows the same
path). At every call:
  Gate A - intermediates: Pea, Peh, Dm_j, C1j, C2j, dH1, dH2, K1a, K2a, fy1, fP, fT, fv, om1-4, sig1-2
           rel <= 1e-12; Q1a, Q2a rel <= 1e-10 (IAST Newton tolerance). Python values read from rhs's locals.
  Gate B - outputs: |py - c| <= 1e-10 * M, where M is the sum of the absolute values of the terms that make up that
           element (the floating-point error scale). dydt cancels heavily near equilibrium (dx = K*(x*-x)) and in
           dP = (rP + P/T*rT)/rdenom, so a pure relative test on the cancelled result is meaningless there.
Also: NaN pattern identical, peak_v_abs identical, final IAST cache within Newton tolerance.
Why not bit-identical: numpy 2.5 on X86_V4 uses its own vectorised exp/log/pow (baseline, cannot be disabled);
the C library differs by 1-4 ulp, and the cancellations above amplify that.
Run: python tests/parity_s5.py [--quick]   (after bash core/build.sh)
"""
import io
import os
import sys
import contextlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
from bt_core_ffi import load, CRhs

lib = load()
TOL_INT, TOL_Q, TOL_OUT = 1e-12, 1e-10, 1e-10
QUICK = '--quick' in sys.argv
VARS = ['y1', 'x1', 'P', 'T', 'Tw', 'x2']
TOL_DH_FD = 1e-9  # DSBET 'auto' heat is a central difference (step 1e-5): q ulps are magnified ~1e5
INTERMEDIATES = ['Pea', 'Peh', 'Dm_j', 'C1j', 'C2j', 'dH1', 'dH2', 'K1a', 'K2a', 'fy1', 'fP', 'fT', 'fv',
                 'om1', 'om2', 'om3', 'om4', 'sig1', 'sig2', 'Q1a', 'Q2a']

BASE = [(n, m) for n in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET') for m in ('ads', 'des')]
VARIANTS = [
    ('13X disp wicke78', 'ZEOLITE13X_PRESET', 'ads', {'dispModel': 'wicke78'}),
    ('13X disp wakao711', 'ZEOLITE13X_PRESET', 'ads', {'dispModel': 'wakao711'}),
    ('13X disp edwards79', 'ZEOLITE13X_PRESET', 'ads', {'dispModel': 'edwards79'}),
    ('13X disp custom', 'ZEOLITE13X_PRESET', 'ads', {'dispModel': 'custom', 'DL_custom': 3.2e-4}),
    ('13X mtc film', 'ZEOLITE13X_PRESET', 'ads', {'mtcMode': 'film'}),
    ('13X mtc micropore', 'ZEOLITE13X_PRESET', 'ads', {'mtcMode': 'micropore'}),
    ('13X mtc constant', 'ZEOLITE13X_PRESET', 'ads', {'mtcMode': 'constant'}),
    ('13X mtc combined all', 'ZEOLITE13X_PRESET', 'ads',
     {'mtcMode': 'combined', 'resFlags': {'film': True, 'macro': True, 'knudsen': True, 'micro': True}}),
    ('13X knudsen solo', 'ZEOLITE13X_PRESET', 'ads', {'useKnudsenSolo': True}),
    ('13X Darcy (no inertial)', 'ZEOLITE13X_PRESET', 'ads', {'useErgunInertial': False}),
    ('13X heat auto', 'ZEOLITE13X_PRESET', 'ads', {'heatCfg1': {'mode': 'auto'}, 'heatCfg2': {'mode': 'auto'}}),
    ('13X gas2 He (inert)', 'ZEOLITE13X_PRESET', 'ads', {'gas2': 'He'}),
    ('13X y_Feed 1 (trace2)', 'ZEOLITE13X_PRESET', 'ads', {'y_Feed': 1.0}),
    ('AC TOTH des edwards79', 'ACTIVATED_CARBON_PRESET', 'des', {'dispModel': 'edwards79'}),
    ('13X comp1 DSBET heat auto', 'ZEOLITE13X_PRESET', 'ads',
     {'comp1': {'model': 'DSBET', 'params': {'qsb': 3.0, 'bS0': 1e-6, 'dHbS': -40000.0, 'bL0': 2e-7, 'dHbL': -12000.0,
                                             'qsd': 2.0, 'dS0': 5e-7, 'dHdS': -28000.0, 'dL0': 1e-7, 'dHdL': -9000.0,
                                             '_basis': 'bar'}},
      'heatCfg1': {'mode': 'auto'}}),
]


MAX_CALLS = 6000


class _StopRecording(Exception):
    pass


def record(preset, mode, N, t_run, overrides):
    """Every (t, y) the solver passes to rhs, capped at MAX_CALLS (a trajectory is all S5 needs)."""
    calls = []
    orig = be.make_rhs

    def recorder(c):
        f = orig(c)

        def w(t, y):
            if len(calls) >= MAX_CALLS:
                raise _StopRecording()
            calls.append((float(t), np.array(y, dtype=float, copy=True)))
            return f(t, y)
        w.peak_v_abs = f.peak_v_abs
        return w
    be.make_rhs = recorder
    old_solver = be.SOLVER_CHOICE
    be.SOLVER_CHOICE = 'cvode'
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            be.run_case_py(mode, preset, N_grid=N, t_run=t_run, overrides=overrides)
    except _StopRecording:
        pass
    except Exception as e:
        if not calls:
            raise
        if len(calls) < MAX_CALLS:
            print(f"   (run_case raised {type(e).__name__} after {len(calls)} calls; replaying those)")
    finally:
        be.make_rhs = orig
        be.SOLVER_CHOICE = old_solver
    return calls


class LocalsCapture:
    """sys.settrace hook that snapshots the locals of bt_engine's inner rhs() when it returns."""

    def __init__(self):
        self.locals = {}

    def __call__(self, frame, event, arg):
        if frame.f_code.co_name == 'rhs' and frame.f_code.co_filename == be.__file__:
            return self._local
        return None

    def _local(self, frame, event, arg):
        if event == 'return':
            self.locals = {k: (np.array(v, copy=True) if isinstance(v, np.ndarray) else v)
                           for k, v in frame.f_locals.items()}
        return self._local


def magnitudes(c, y, L):
    """Sum of |terms| for each output element (floating-point error scale), from Python's own locals."""
    N, dZ = c.N, c.dZ
    dZ2 = dZ ** 2
    A = np.abs
    y1, x1, P, T, Tw, x2 = (y[k * N:(k + 1) * N] for k in range(6))
    fy1, fP, fT, fv = L['fy1'], L['fP'], L['fT'], L['fv']
    om1, om2, om3, om4, sig1, sig2 = L['om1'], L['om2'], L['om3'], L['om4'], L['sig1'], L['sig2']
    K1, K2 = np.asarray(L['K1a']) * np.ones(N), np.asarray(L['K2a']) * np.ones(N)
    x1s, x2s = L['Q1a'] / c.qs0, L['Q2a'] / c.qs0
    m_dx1 = A(K1) * c.Lv0 * (A(x1s) + A(x1))
    m_dx2 = A(K2) * c.Lv0 * (A(x2s) + A(x2))
    P5, T5, y5, v5 = L['P_0p5'], L['T_0p5'], L['y1_0p5'], L['v_0p5']
    flux = fP * fv / fT
    flux_prev = np.concatenate([[P5 * v5 / T5], flux[:-1]])
    pv = fP * fv
    pv_prev = np.concatenate([[P5 * v5], pv[:-1]])
    Tn = np.concatenate([T[1:], [fT[-1]]]); Tp = np.concatenate([[T5], T[:-1]])
    m_rP = A(T / dZ) * (A(flux) + A(flux_prev)) + A(c.psi * T) * (m_dx1 + m_dx2)
    m_rT = A(om1 / dZ2) * 2 * (A(Tn) + 2 * A(T) + A(Tp)) + A(om2 / dZ) * (A(pv) + A(pv_prev)) \
        + A(om3 * T) * (m_dx1 + m_dx2) + A(sig1) * m_dx1 + A(sig2) * m_dx2 + A(om4) * (A(T) + A(Tw))
    rden = A(1 + P * om2 / T)
    m_dP = (m_rP + A(P / T) * m_rT) / rden
    m_dT = (m_rT + A(om2) * m_rP) / rden
    yn = np.concatenate([y1[1:], [fy1[-1]]]); yp = np.concatenate([[y5], y1[:-1]])
    fPp = np.concatenate([[P5], fP[:-1]]); fTp = np.concatenate([[T5], fT[:-1]])
    fy1p = np.concatenate([[y5], fy1[:-1]]); fvp = np.concatenate([[v5], fv[:-1]])
    m_dy1 = A(T / (L['Pea'] * P * dZ2)) * 2 * (A(fP / fT) * (A(yn) + A(y1)) + A(fPp / fTp) * (A(y1) + A(yp))) \
        + A(T / (P * dZ)) * (A(fy1 * fP * fv / fT) + A(fy1p * fPp * fvp / fTp)) \
        + A(c.psi * T / P) * m_dx1 + A(y1 / P) * m_dP + A(y1 / T) * m_dT
    Twn = np.concatenate([Tw[1:], [c.Tamb_s]]); Twp = np.concatenate([[c.Tamb_s], Tw[:-1]])
    m_dTw = A(c.pi1 / dZ2) * 2 * (A(Twn) + 2 * A(Tw) + A(Twp) + A(c.Tamb_s)) + A(c.pi2) * (A(T) + A(Tw)) \
        + A(c.pi3) * (A(Tw) + A(c.Tamb_s))
    return [m_dy1, m_dx1, m_dP, m_dT, m_dTw, m_dx2]


def replay(label, preset, mode, N, t_run, overrides):
    p = dict(preset); p.update(mode=mode, N_grid=N, t_run=t_run)
    p.update(overrides or {})
    calls = record(preset, mode, N, t_run, overrides)
    c = be.build_case(p)
    rp, rc = be.make_rhs(c), CRhs(lib, c)
    cap = LocalsCapture()
    worst_out = np.zeros(6)
    worst_int = {k: 0.0 for k in INTERMEDIATES}
    exact = total = rev = nan_bad = 0
    for t, y in calls:
        sys.settrace(cap)
        try:
            a = np.array(rp(t, y), copy=True)
        finally:
            sys.settrace(None)
        b = rc(t, y)
        L = cap.locals
        exact += int(np.sum(a == b)); total += a.size
        rev += int(np.sum(L['fv'][:-1] < 0))
        if not np.array_equal(np.isnan(a), np.isnan(b)):
            nan_bad += 1
        for k in INTERMEDIATES:
            pv = np.asarray(L[k], float) * np.ones(N)
            cv = rc.debug(k)
            m = np.isfinite(pv) & np.isfinite(cv) & (pv != cv)
            if m.any():
                worst_int[k] = max(worst_int[k], float(np.max(np.abs(pv[m] - cv[m]) / np.maximum(np.abs(pv[m]), 1e-300))))
        mags = magnitudes(c, y, L)
        for k in range(6):
            pa, cb = a[k * N:(k + 1) * N], b[k * N:(k + 1) * N]
            m = np.isfinite(pa) & np.isfinite(cb) & (pa != cb)
            if m.any():
                worst_out[k] = max(worst_out[k], float(np.max(np.abs(pa[m] - cb[m]) / (mags[k][m] + 1e-300))))
    pk_py, pk_c = float(rp.peak_v_abs[0]), float(rc.peak_v_abs[0])
    w0p, w1p = rp.__closure__ and None, None
    dsbet_fd = set()
    for k, sk, comp, hc in (('dH1', 'sig1', c.comp1, c.hCfg1), ('dH2', 'sig2', c.comp2, c.hCfg2)):
        if comp['model'] == 'DSBET' and hc.get('mode') not in ('const', 'linearQ'):
            dsbet_fd |= {k, sk}  # sig = -dH qs0 rho_s / (T0 denom) carries dH's finite-difference noise
    int_ok = all(v <= (TOL_Q if k in ('Q1a', 'Q2a') else TOL_DH_FD if k in dsbet_fd else TOL_INT)
                 for k, v in worst_int.items())
    out_ok = bool(np.all(worst_out <= TOL_OUT))
    pk_ok = pk_py == pk_c or abs(pk_py - pk_c) <= TOL_INT * abs(pk_py)
    ok = int_ok and out_ok and nan_bad == 0 and pk_ok
    wi = max(worst_int, key=worst_int.get)
    print(f"{label:<26} N={N:<3} calls={len(calls):<6} exact={exact / total:6.1%} reversed_faces={rev:<6} "
          f"A:int worst {wi}={worst_int[wi]:.1e} {'ok' if int_ok else 'BAD'} | "
          f"B:out/M " + " ".join(f"{v}:{w:.1e}" for v, w in zip(VARS, worst_out)) +
          f" {'ok' if out_ok else 'BAD'} | peak_v {'same' if pk_ok else 'DIFF'} | {'PASS' if ok else 'FAIL'}", flush=True)
    return ok


if __name__ == '__main__':
    ok = True
    N = 12 if QUICK else 20
    T_RUN = 1500.0 if QUICK else 4000.0
    for name, mode in BASE:
        ok &= replay(f"{name[:-7]} {mode}", getattr(be, name), mode, N, T_RUN, None)
    for label, name, mode, ov in VARIANTS:
        ok &= replay(label, getattr(be, name), mode, N, 1500.0, ov)
    if not QUICK:
        ok &= replay("ZEOLITE13X ads N=60", be.ZEOLITE13X_PRESET, 'ads', 60, 2000.0, None)
    print(f"\nS5 rhs replay: {'PASS' if ok else 'FAIL'} (A: intermediates rel <= {TOL_INT:g}, Q <= {TOL_Q:g}; "
          f"B: |py-c| <= {TOL_OUT:g} x sum|terms|)")
    sys.exit(0 if ok else 1)
