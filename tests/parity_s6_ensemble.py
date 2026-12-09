"""S6 gate: full run_case with BT_RHS=c vs BT_RHS=py, as two ensembles.

CVODE adapts its step sequence, so 1e-15 differences in rhs move every result slightly. Python on its own does the
same: evaluating its rhs at y*(1 + 1e-15 u) (u uniform in [-1, 1], fresh at every call) moves t95 of a desorption
tail by ~0.03 s. A single C run vs a single Python run therefore compares two random draws.
This gate runs K Python and K C solves, each with its own jitter seed, and compares the signed results:
  pass per metric: |Welch t| <= 3.5 (about 1% family-wise over 9 configs x 6 metrics)
               and |mean_C - mean_py| <= max(solver error, floor) + 3 SE   (SE = standard error of the difference)
solver error = |py(rtol 1e-6, atol 1e-9) - py(rtol 1e-7, atol 1e-10)|, the accuracy the default tolerances buy.
The 3 SE term is needed: without it the rule compares a noisy 12-run mean difference with a threshold that ignores
its sampling noise, and fails on noise alone (see CHECKPOINTS.md).
A run is DEGENERATE if CVODE cannot finish it, or if its mass-balance error |mb1 err_pct| is > 10x the reference run's.
Metrics use the good runs; each backend may have at most 3 degenerate runs out of K. Reason: 13X + He (inert carrier)
lands on a wrong branch in ~1 of 12 runs on round-off alone in BOTH backends (no breakthrough, T peak 132-155 C,
mb1 error 36%, CVODE still reports success) - pre-existing behaviour of the engine, see CHECKPOINTS.md.
Run: python tests/parity_s6_ensemble.py [K] [--only "label"]   (default K=12)
"""
import os
import sys
import time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import bt_engine as be
from parity_s6 import run, crossings, CONFIGS

K = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 12
T_MAX = 3.5
FLOOR = {'t5': 1e-6, 't50': 1e-6, 't95': 1e-6, 'T_out peak': 1e-6, 'mb1 err_pct': 1e-6, 'mb2 err_pct': 1e-6}


def signed(r):
    t5, t50, t95 = crossings(r)
    return {'t5': t5, 't50': t50, 't95': t95, 'T_out peak': float(np.max(r.T_out)),
            'mb1 err_pct': r.mb1['err_pct'], 'mb2 err_pct': r.mb2.get('err_pct', 0.0)}


ONLY = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
all_ok = True
wall_py = wall_c = 0.0
fails = {'py': 0, 'c': 0}


def attempt(mode, preset, ov, backend, seed, mb_ref):
    try:
        r = run(mode, preset, 30, 12000.0, ov, backend, jitter=seed)
    except RuntimeError as e:
        if 'Every available solver failed' not in str(e):
            raise
        return None
    if abs(r.mb1['err_pct']) > 10 * max(abs(mb_ref), 1e-3):
        return None
    return r


for label, name, mode, ov in CONFIGS:
    if ONLY and label != ONLY:
        continue
    preset = getattr(be, name)
    ref = run(mode, preset, 30, 12000.0, ov, 'py')
    tight = signed(run(mode, preset, 30, 12000.0, ov, 'py', rtol=1e-7, atol=1e-10))
    base = signed(ref)
    py, cc = [], []
    nf = {'py': 0, 'c': 0}
    for s in range(1, K + 1):
        r = attempt(mode, preset, ov, 'py', s, ref.mb1['err_pct'])
        if r is None:
            nf['py'] += 1
        else:
            py.append(signed(r)); wall_py += r.wall
        r = attempt(mode, preset, ov, 'c', 1000 + s, ref.mb1['err_pct'])
        if r is None:
            nf['c'] += 1
        else:
            cc.append(signed(r)); wall_c += r.wall
    fails['py'] += nf['py']; fails['c'] += nf['c']
    print(f"\n{label} (K={K} each; degenerate runs py={nf['py']} c={nf['c']})")
    print(f"  {'metric':<12}{'py mean':>17}{'py std':>10}{'C mean':>17}{'C std':>10}{'|dmean|':>10}"
          f"{'solver err':>11}{'Welch t':>9}  result")
    cfg_ok = True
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
    cfg_ok &= nf['py'] <= 3 and nf['c'] <= 3
    all_ok &= cfg_ok
    print(f"  -> {'PASS' if cfg_ok else 'FAIL'}", flush=True)
print(f"\nWall over the successful jittered runs: py {wall_py:.1f}s, C {wall_c:.1f}s -> {wall_py / wall_c:.1f}x")
print(f"Degenerate runs (failed or mb1 error > 10x reference): py {fails['py']}, c {fails['c']}")
print(f"S6 ensemble gate: {'PASS' if all_ok else 'FAIL'} (|Welch t| <= {T_MAX}, |dmean| <= solver error + 3 SE)")
sys.exit(0 if all_ok else 1)
