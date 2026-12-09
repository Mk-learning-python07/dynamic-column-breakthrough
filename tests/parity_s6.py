"""S6: full run_case with BT_RHS=c vs BT_RHS=py, judged against Python's own round-off noise.

Runs per configuration:
  py      - Python rhs (reference)
  py'1..5 - Python rhs evaluated at y*(1 + 1e-15 u), u uniform in [-1, 1] drawn afresh at EVERY call (5 seeds).
            This is the same kind of disturbance C introduces: ~1e-15 differences in every evaluation, passed through
            the same cancellations. Their spread is Python's own round-off envelope.
  py-tight- Python rhs at rtol 1e-7, atol 1e-10 (context only: the solver's own error at the default 1e-6/1e-9)
  c       - C rhs
CVODE adapts its steps, so ulp-level differences change the step sequence and every result moves slightly.
Pass: every metric |c - py| <= 2 x envelope + floor (floors: times 1e-6 rel, T 1e-6 K, y1 1e-7,
mass-balance err_pct 1e-6 percentage points).
Run: python tests/parity_s6.py [--quick]
"""
import io
import os
import sys
import time
import contextlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import bt_engine as be

QUICK = '--quick' in sys.argv
LEVELS = (0.05, 0.5, 0.95)
NUDGES = 5


def run(mode, preset, N, t_run, overrides, backend, jitter=0, rtol=1e-6, atol=1e-9):
    be.RHS_CHOICE = backend
    be.SOLVER_CHOICE = 'cvode'
    orig = be.make_rhs
    if jitter:
        rng = np.random.default_rng(jitter)

        def jittered(c):
            f = orig(c)

            def w(t, y):
                return f(t, y * (1 + 1e-15 * rng.uniform(-1.0, 1.0, y.size)))
            w.peak_v_abs = f.peak_v_abs
            return w
        be.make_rhs = jittered
    try:
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            r = be.run_case_py(mode, preset, N_grid=N, t_run=t_run, rtol=rtol, atol=atol, overrides=overrides)
        r.wall = time.perf_counter() - t0
    finally:
        be.make_rhs = orig
        be.RHS_CHOICE = 'py'
    return r


def crossings(r):
    c = r.case
    span = c.y_f - c.y1_0
    if abs(span) < 1e-12:
        return [np.nan] * len(LEVELS)
    z = (r.y1_out - c.y1_0) / span
    out = []
    for lv in LEVELS:
        k = np.argmax(z >= lv)
        if z[k] < lv or k == 0:
            out.append(np.nan); continue
        t0, t1, z0, z1 = r.t[k - 1], r.t[k], z[k - 1], z[k]
        out.append(t0 + (lv - z0) * (t1 - t0) / (z1 - z0))
    return out


def metrics(a, b):
    """Differences of b from reference a."""
    m = {}
    ca, cb = crossings(a), crossings(b)
    for lv, x, y in zip(LEVELS, ca, cb):
        m[f"t{int(lv * 100)} rel"] = abs(y - x) / abs(x) if np.isfinite(x) and np.isfinite(y) else (0.0 if np.isnan(x) and np.isnan(y) else np.inf)
    ka, kb = int(np.argmax(a.T_out)), int(np.argmax(b.T_out))
    m["T_out peak K"] = abs(a.T_out[ka] - b.T_out[kb])
    m["T_out peak time rel"] = abs(a.t[ka] - b.t[kb]) / max(abs(a.t[ka]), 1e-12)
    m["y1_out final"] = abs(a.y1_out[-1] - b.y1_out[-1])
    m["T_out final K"] = abs(a.T_out[-1] - b.T_out[-1])
    m["y1_out curve max"] = float(np.max(np.abs(np.interp(a.t, b.t, b.y1_out) - a.y1_out)))
    m["T_out curve max K"] = float(np.max(np.abs(np.interp(a.t, b.t, b.T_out) - a.T_out)))
    m["mb1 err_pct pp"] = abs(a.mb1['err_pct'] - b.mb1['err_pct'])
    m["mb2 err_pct pp"] = abs(a.mb2.get('err_pct', 0.0) - b.mb2.get('err_pct', 0.0))
    return m


FLOORS = {"t5 rel": 1e-6, "t50 rel": 1e-6, "t95 rel": 1e-6, "T_out peak K": 1e-6, "T_out peak time rel": 1e-6,
          "y1_out final": 1e-7, "T_out final K": 1e-6, "y1_out curve max": 1e-7, "T_out curve max K": 1e-6,
          "mb1 err_pct pp": 1e-6, "mb2 err_pct pp": 1e-6}

CONFIGS = [(f"{n[:-7]} {m}", n, m, None) for n in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET')
           for m in ('ads', 'des')]
CONFIGS += [("13X Darcy ads", 'ZEOLITE13X_PRESET', 'ads', {'useErgunInertial': False}),
            ("13X film ads", 'ZEOLITE13X_PRESET', 'ads', {'mtcMode': 'film'}),
            ("13X He inert ads", 'ZEOLITE13X_PRESET', 'ads', {'gas2': 'He'})]

if __name__ == '__main__':
    N = 15 if QUICK else 30
    T_RUN = 3000.0 if QUICK else 12000.0
    all_ok = True
    speed = []
    for label, name, mode, ov in CONFIGS:
        preset = getattr(be, name)
        rp = run(mode, preset, N, T_RUN, ov, 'py')
        ens = [metrics(rp, run(mode, preset, N, T_RUN, ov, 'py', jitter=s)) for s in range(1, NUDGES + 1)]
        noise = {k: max(e[k] for e in ens) for k in ens[0]}
        solver_err = metrics(rp, run(mode, preset, N, T_RUN, ov, 'py', rtol=1e-7, atol=1e-10))
        rc = run(mode, preset, N, T_RUN, ov, 'c')
        diff = metrics(rp, rc)
        bad = [k for k in diff if not diff[k] <= 2 * noise[k] + FLOORS[k]]
        ok = not bad
        all_ok &= ok
        speed.append((label, rp.wall, rc.wall))
        print(f"\n{label}  N={N} t_run={T_RUN:g}  steps py={len(rp.t)} c={len(rc.t)}  "
              f"wall py={rp.wall:.2f}s c={rc.wall:.2f}s ({rp.wall / rc.wall:.1f}x)  {'PASS' if ok else 'FAIL ' + str(bad)}")
        print(f"  {'metric':<22}{'solver err':>12}{'py envelope':>13}{'py vs C':>12}{'allowed':>12}")
        for k in diff:
            lim = 2 * noise[k] + FLOORS[k]
            print(f"  {k:<22}{solver_err[k]:>12.2e}{noise[k]:>13.2e}{diff[k]:>12.2e}{lim:>12.2e}"
                  f"{'' if diff[k] <= lim else '  <-- over'}")
        print(f"  reference values: t50={crossings(rp)[1]:.6g}s  T_out peak={rp.T_out.max():.4f}C  "
              f"mb1 err={rp.mb1['err_pct']:.4g}%  solver={rp.solver.get('used')}/{rc.solver.get('used')}", flush=True)
    tp, tc = sum(s[1] for s in speed), sum(s[2] for s in speed)
    print(f"\nTotal wall: py {tp:.1f}s, C {tc:.1f}s -> {tp / tc:.1f}x")
    print(f"S6 full-run parity: {'PASS' if all_ok else 'FAIL'}")
    sys.exit(0 if all_ok else 1)
