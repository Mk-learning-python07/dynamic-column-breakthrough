"""P4 parity: C post-processing vs bt_engine.run_case on the SAME solver trajectory.

  1. numpy/scipy rules: np.sum (pairwise), np.trapezoid, scipy.integrate.simpson (odd/even n), np.linspace on random
     data, every n from 2 to 3000: bit-identical.
  2. run_case (Python) is run with its solver output captured; bt_postprocess gets that exact (tau, Y) plus the C case.
     Every series, both mass-balance dicts, T_bed_final_C and the final IAST check compared:
     rel <= 1e-12; values from the scalar IAST (q*_iast, actual-T loadings and what derives from them) rel <= 1e-10.
     err_pct / closure_pct of the flux balances are residuals |n_in - n_out - acc| / |acc| (or / n_in, n_ref): they
     are judged against the size of their terms, |diff| <= 1e-10 x 100 x (|n_in| + |n_out| + |acc|) / denominator,
     as S5 judges cancelled rhs terms. Their inputs n_in, n_out, mole_accum stay at rel 1e-12. (A one-ulp difference
     in the C initial loading - from the scalar IAST, P1 tolerance - becomes 3.5e-12 relative in a 0.006 % residual.)
Run: python tests/parity_p4.py
"""
import ctypes as C
import io
import math
import os
import sys
import contextlib
import numpy as np
from scipy.integrate import simpson

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import bt_engine as be
import bt_core_bridge as br

lib = br.load()
DP = C.POINTER(C.c_double)
dp = lambda a: a.ctypes.data_as(DP)
rng = np.random.default_rng(20261213)
fails = []

bad_rules = 0
for n in range(2, 3001):
    y = rng.normal(0, 1, n) * np.exp(rng.normal(0, 3, n))
    x = np.cumsum(rng.uniform(0.01, 2.0, n))
    Z = np.linspace(0.0, float(rng.uniform(0.05, 2.0)), n)
    zc = np.empty(n); lib.bt_linspace(0.0, float(Z[-1]), n, dp(zc))
    checks = [(np.sum(y), lib.bt_np_sum(dp(y), n)), (np.trapezoid(y, x=x), lib.bt_trapezoid(dp(y), dp(x), n)),
              (simpson(y, x=Z), lib.bt_simpson(dp(y), dp(Z), n)), (simpson(y, x=x), lib.bt_simpson(dp(y), dp(x), n))]
    if not np.array_equal(Z, zc):
        bad_rules += 1; fails.append(f"linspace n={n}")
    for k, (a, b) in enumerate(checks):
        if not (a == b or (math.isnan(a) and math.isnan(b))):
            bad_rules += 1
            if bad_rules < 10:
                fails.append(f"rule {('sum', 'trapezoid', 'simpson-uniform', 'simpson-nonuniform')[k]} n={n}: "
                             f"{a!r} vs {b!r} rel {abs(a - b) / abs(a):.1e}")
print(f"1. integration rules, n = 2..3000: {4 * 2999 + 2999 - bad_rules}/{5 * 2999} bit-identical")

IAST_DERIVED = {'q1_iast', 'q2_iast', 'q_eq_actualT', 'err_pct_actualT', 'q1_eq_end_actualT', 'q_eq_target_actualT'}
worst = [0.0, '']
nfield = 0


def cmp(label, key, a, b, tol):
    global nfield
    a = np.asarray(a, dtype=float).ravel(); b = np.asarray(b, dtype=float).ravel()
    nfield += a.size
    if a.shape != b.shape:
        fails.append(f"{label} {key}: shape {a.shape} vs {b.shape}"); return
    nanok = np.array_equal(np.isnan(a), np.isnan(b))
    m = ~np.isnan(a) & (a != b)
    rel = float(np.max(np.abs(a[m] - b[m]) / np.maximum(np.abs(a[m]), 1e-300))) if m.any() else 0.0
    if rel > worst[0]:
        worst[0], worst[1] = rel, f"{label}:{key}"
    if not nanok or rel > tol:
        fails.append(f"{label} {key}: rel {rel:.2e} nan_ok {nanok}")


def cmp_abs(label, key, a, b, allowed):
    global nfield
    nfield += 1
    if abs(a - b) > allowed:
        fails.append(f"{label} {key}: |diff| {abs(a - b):.2e} > allowed {allowed:.2e}")


def run_and_compare(label, name, mode, N, ov):
    preset = getattr(be, name)
    cap = {}
    orig = be._solve_states

    def capture(*a, **k):
        t, y, info = orig(*a, **k); cap['t'], cap['y'] = t, y; return t, y, info
    be._solve_states = capture; be.SOLVER_CHOICE = 'cvode'; be.RHS_CHOICE = 'c'
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = be.run_case_py(mode, preset, N_grid=N, t_run=3000.0, overrides=ov)
    finally:
        be._solve_states = orig; be.RHS_CHOICE = 'py'
    p = dict(preset); p.update(mode=mode, N_grid=N, t_run=3000.0); p.update(ov or {})
    cs = br.build_case_c(p)
    o = br.postprocess_c(cs, cap['t'], cap['y'])
    for k in br.SERIES:
        cmp(label, k, getattr(r, k), o[k], 1e-12)
    for m in ('mb1', 'mb2'):
        pm, cm = getattr(r, m), o[m]
        for k, v in pm.items():
            if k in ('closure_ref', 'trace'):
                if k == 'closure_ref' and v != cm['closure_ref']:
                    fails.append(f"{label} {m}.closure_ref {v} vs {cm['closure_ref']}")
                continue
            ck = {'q1_eq_end_actualT': 'q_eq_actualT', 'q_eq_target_actualT': 'q_eq_actualT'}.get(k, k)
            if k in ('err_pct', 'closure_pct') and not (m == 'mb2' and k == 'err_pct'):
                terms = abs(pm['n_in']) + abs(pm['n_out']) + abs(pm['mole_accum'])
                den = {'n_acc': abs(pm['mole_accum']), 'n_in': abs(pm['n_in']),
                       'n_out': abs(pm['n_out'])}.get(pm.get('closure_ref', 'n_acc') if k == 'closure_pct' else 'n_acc')
                allowed = 1e-10 * 100 * terms / max(den, 1e-30)
                cmp_abs(label, f"{m}.{k}", v, cm[ck], allowed)
                continue
            tol = 1e-10 if k in IAST_DERIVED else 1e-12
            cmp(label, f"{m}.{k}", v, cm[ck], tol)
    cmp(label, 'T_bed_final_C', r.T_bed_final_C, o['T_bed_final_C'], 1e-12)
    for k in ('q1_dynamic', 'q2_dynamic'):
        cmp(label, k, r.iast_check[k], o[k], 1e-12)
    for k in ('q1_iast', 'q2_iast'):
        cmp(label, k, r.iast_check[k], o[k], 1e-10)


configs = []
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    for mode in ('ads', 'des'):
        for N in (9, 10, 30):
            configs.append((f"{name[:-7]} {mode} N{N}", name, mode, N, None))
for ov in ({'tProbePct': 50}, {'tProbePct': 0}, {'tProbePct': 100}, {'tProbePct': 25.0},
           {'useErgunInertial': False}, {'gas2': 'He'}, {'y_Feed': 1.0}, {'dispModel': 'edwards79'},
           {'flowMode': 'v0'}, {'isothermMode': 'competitive'}):
    for mode in ('ads', 'des'):
        configs.append((f"13X {mode} N21 {ov}", 'ZEOLITE13X_PRESET', mode, 21, ov))
for c in configs:
    run_and_compare(*c)
print(f"2. post-processing: {len(configs)} configs, {nfield} values compared, worst rel {worst[0]:.2e} ({worst[1]})")
for f in fails[:15]:
    print("FAIL", f)
print(f"P4 post-processing: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
