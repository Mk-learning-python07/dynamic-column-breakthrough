"""P3 gate: C CVODE driver (SUNDIALS 7.9.0, band LU, C rhs, C case) vs the Python engine (sksundae CVODE, SuperLU_MT).

Both sides use bt_engine's Python post-processing, so only the solver path differs. Ensembles as in S6:
K Python runs (rhs input jittered by 1e-15 per call) vs K C-driver runs (same jitter, xorshift seeds), signed metrics.
Pass per metric: |Welch t| <= 3.5 and |dmean| <= solver error + 3 SE; at most 3 degenerate runs per side.
Also: a forced failure (rtol = atol = 0) must be reported as a failure (see the note in main).
Run: python tests/parity_p3.py [K] [--only "label"]
"""
import ctypes as C
import io
import os
import sys
import time
import contextlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import bt_engine as be
import bt_core_bridge as br
from parity_s6 import run as run_py, crossings, CONFIGS

K = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 12
ONLY = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
T_MAX = 3.5
FLOOR = {'t5': 1e-6, 't50': 1e-6, 't95': 1e-6, 'T_out peak': 1e-6, 'mb1 err_pct': 1e-6, 'mb2 err_pct': 1e-6}


def run_cdrv(mode, preset, N, t_run, overrides, jitter=0, rtol=1e-6, atol=1e-9, max_num_steps=None):
    p = dict(preset); p.update(mode=mode, N_grid=N, t_run=t_run); p.update(overrides or {})
    cs = br.build_case_c(p)
    orig = be._solve_states

    def c_solve(c, rhs, y0, rtol_, atol_, J_pattern, solver_options):
        lib = br.load()
        o = br.BtSolveOpts(); lib.bt_solve_default_opts(C.byref(o))
        o.rtol, o.atol, o.jitter_seed, o.jitter_amp = rtol, atol, jitter, 1e-15
        if max_num_steps:
            o.max_num_steps = max_num_steps
        tp, yp, info = C.POINTER(C.c_double)(), C.POINTER(C.c_double)(), br.BtSolveInfo()
        t0 = time.perf_counter()
        lib.bt_solve_cvode(C.byref(cs), C.byref(o), C.byref(tp), C.byref(yp), C.byref(info))
        dt = time.perf_counter() - t0
        n = 6 * cs.N
        tau = np.ctypeslib.as_array(tp, shape=(info.npoints,)).copy()
        y = np.ctypeslib.as_array(yp, shape=(info.npoints * n,)).reshape(info.npoints, n).copy()
        lib.bt_free(tp); lib.bt_free(yp)
        if info.status != 0:
            raise RuntimeError("Every available solver failed on this case. C CVODE: " + info.message.decode())
        att = [{'solver': 'cvode', 'ok': True, 'seconds': round(dt, 3), 'nfev': info.nfev, 'njev': info.njev,
                'points': info.npoints}]
        return tau, y, {'used': 'cvode', 'label': 'C CVODE (band)', 'tier': 'C CVODE (band)', 'fallback': False,
                        'constrained': bool(c.use_inertial), 'attempts': att, 'solve_seconds': dt}
    be._solve_states = c_solve
    try:
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            r = be.run_case_py(mode, preset, N_grid=N, t_run=t_run, rtol=rtol, atol=atol, overrides=overrides)
        r.wall = time.perf_counter() - t0
    finally:
        be._solve_states = orig
    return r


def signed(r):
    t5, t50, t95 = crossings(r)
    return {'t5': t5, 't50': t50, 't95': t95, 'T_out peak': float(np.max(r.T_out)),
            'mb1 err_pct': r.mb1['err_pct'], 'mb2 err_pct': r.mb2.get('err_pct', 0.0)}


def attempt(fn, mb_ref):
    try:
        r = fn()
    except RuntimeError as e:
        if 'Every available solver failed' not in str(e):
            raise
        return None
    return None if abs(r.mb1['err_pct']) > 10 * max(abs(mb_ref), 1e-3) else r


if __name__ == '__main__':
    all_ok = True
    w_py = w_c = 0.0
    p13 = be.ZEOLITE13X_PRESET
    # Forced failure: rtol = atol = 0 is rejected by CVODE on its first call (zero error weight). The C pipeline must
    # report it as a failure in the same form as Python ("Every available solver failed ... <CVODE flag>").
    # Not run on the Python side: sksundae 1.2.0 raises correctly, then aborts the process (double free) while freeing
    # the failed CVODE object - a pre-existing sksundae bug, reachable only with zero tolerances.
    # (max_num_steps cannot force a failure: in CV_ONE_STEP mode CVODE counts it per call, one step per call.)
    try:
        run_cdrv('ads', p13, 30, 12000.0, None, rtol=0.0, atol=0.0)
        ok_fail, c_msg = False, 'did not fail'
    except RuntimeError as e:
        c_msg = str(e)
        ok_fail = 'Every available solver failed' in c_msg and 'CV_ILL_INPUT' in c_msg
    all_ok &= ok_fail
    print(f"forced failure (rtol = atol = 0): C pipeline -> {c_msg[:110]!r} -> {'ok' if ok_fail else 'FAIL'}")
    for label, name, mode, ov in CONFIGS:
        if ONLY and label != ONLY:
            continue
        preset = getattr(be, name)
        ref = run_py(mode, preset, 30, 12000.0, ov, 'py')
        tight = signed(run_py(mode, preset, 30, 12000.0, ov, 'py', rtol=1e-7, atol=1e-10))
        base = signed(ref)
        py, cc, nf = [], [], {'py': 0, 'c': 0}
        for s in range(1, K + 1):
            r = attempt(lambda: run_py(mode, preset, 30, 12000.0, ov, 'py', jitter=s), ref.mb1['err_pct'])
            if r is None: nf['py'] += 1
            else: py.append(signed(r)); w_py += r.wall
            r = attempt(lambda: run_cdrv(mode, preset, 30, 12000.0, ov, jitter=1000 + s), ref.mb1['err_pct'])
            if r is None: nf['c'] += 1
            else: cc.append(signed(r)); w_c += r.wall
        print(f"\n{label} (K={K} each; degenerate runs py={nf['py']} C-driver={nf['c']})")
        print(f"  {'metric':<12}{'py mean':>17}{'py std':>10}{'C mean':>17}{'C std':>10}{'|dmean|':>10}"
              f"{'solver err':>11}{'Welch t':>9}  result")
        cfg_ok = nf['py'] <= 3 and nf['c'] <= 3
        for k in base:
            a = np.array([d[k] for d in py], float); b = np.array([d[k] for d in cc], float)
            if np.all(np.isnan(a)) and np.all(np.isnan(b)):
                continue
            dmean = abs(b.mean() - a.mean())
            se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
            tstat = (b.mean() - a.mean()) / se if se > 0 else (0.0 if dmean == 0 else np.inf)
            serr = abs(tight[k] - base[k])
            ok = abs(tstat) <= T_MAX and dmean <= max(serr, FLOOR[k]) + 3 * se
            cfg_ok &= ok
            print(f"  {k:<12}{a.mean():>17.10g}{a.std(ddof=1):>10.2e}{b.mean():>17.10g}{b.std(ddof=1):>10.2e}"
                  f"{dmean:>10.2e}{serr:>11.2e}{tstat:>9.2f}  {'ok' if ok else 'OUT'}", flush=True)
        all_ok &= cfg_ok
        print(f"  -> {'PASS' if cfg_ok else 'FAIL'}", flush=True)
    print(f"\nWall over the good jittered full runs (Python post-processing on both sides): "
          f"py {w_py:.1f}s, C driver {w_c:.1f}s -> {w_py / max(w_c, 1e-9):.1f}x")
    print(f"P3 C CVODE driver: {'PASS' if all_ok else 'FAIL'}")
    sys.exit(0 if all_ok else 1)
