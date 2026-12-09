"""P5 gate: whole run on the C engine (bt_run: case + CVODE + post-processing in C) vs bt_engine.run_case.

  1. result_to_json payload: identical structure (every key, recursively), identical value types (None stays None),
     identical series lengths only where the solver path is shared - so lengths are not compared; values are judged in 3.
  2. input errors: every build_case error is raised as ValueError by both engines.
  3. end-to-end ensembles (K jittered runs per engine, 9 configs): |Welch t| <= 3.5 and |dmean| <= solver err + 3 SE,
     at most 3 degenerate runs per side; wall-clock table.
Run: python tests/parity_p5.py [K] [--no-ensemble]
"""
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

K = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8
NO_ENSEMBLE = '--no-ensemble' in sys.argv
fails = []


def structure(o, path=''):
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            out.update(structure(v, f"{path}.{k}"))
        out[path or '.'] = ('dict', tuple(o.keys()))
        return out
    if isinstance(o, list):
        kinds = sorted({type(x).__name__ for x in o}) if o else []
        return {path: ('list', tuple(kinds))}
    return {path: (type(o).__name__,)}


def quiet(fn):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn()


cfgs = [(n, m, ov) for n in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET') for m in ('ads', 'des')
        for ov in (None,)]
cfgs += [('ZEOLITE13X_PRESET', 'ads', ov) for ov in ({'tProbePct': 40}, {'gas2': 'He'}, {'y_Feed': 1.0},
                                                    {'isothermMode': 'competitive'},
                                                    {'dispModel': 'custom', 'DL_custom': 3e-4},
                                                    {'useErgunInertial': False}, {'flowMode': 'v0'})]
be.SOLVER_CHOICE = 'cvode'
for name, mode, ov in cfgs:
    preset = getattr(be, name)
    p = dict(preset); p.update(overrides=None)
    rp = quiet(lambda: be.run_case_py(mode, preset, N_grid=20, t_run=3000.0, overrides=ov))
    rc = quiet(lambda: br.run_case_c(mode, preset, N_grid=20, t_run=3000.0, overrides=ov))
    inp = dict(preset); inp.update(ov or {})
    sp, sc = structure(be.result_to_json(rp, inp)), structure(be.result_to_json(rc, inp))
    if sp != sc:
        diff = sorted(set(sp.items()) ^ set(sc.items()))[:4]
        fails.append(f"JSON structure {name[:-7]} {mode} {ov}: {diff}")
print(f"1. result_to_json structure: {len(cfgs)} configs compared")

errs = [{'tProbePct': 150}, {'gas1': 'He', 'gas2': 'He'}, {'dispModel': 'foo'}, {'isothermMode': 'bar'},
        {'dispModel': 'custom'}, {'dispModel': 'custom', 'DL_custom': 5.0}]
for ov in errs:
    res = []
    for fn in (lambda: be.run_case_py('ads', be.ZEOLITE13X_PRESET, N_grid=10, t_run=100.0, overrides=ov),
               lambda: br.run_case_c('ads', be.ZEOLITE13X_PRESET, N_grid=10, t_run=100.0, overrides=ov)):
        try:
            quiet(fn); res.append('no error')
        except ValueError as e:
            res.append('ValueError')
    if res != ['ValueError', 'ValueError']:
        fails.append(f"error {ov}: python {res[0]}, C {res[1]}")
res = []
try:
    quiet(lambda: br.run_case_c('ads', be.ACTIVATED_CARBON_PRESET, N_grid=10, t_run=100.0,
                                overrides={'isothermMode': 'competitive'})); res.append('none')
except ValueError:
    res.append('ValueError')
if res != ['ValueError']:
    fails.append("competitive + Toth not rejected by C")
print(f"2. input errors: {len(errs) + 1} cases")

T_MAX = 3.5
FLOOR = {'t5': 1e-6, 't50': 1e-6, 't95': 1e-6, 'T_out peak': 1e-6, 'mb1 err_pct': 1e-6, 'mb2 err_pct': 1e-6}


def signed(r):
    t5, t50, t95 = crossings(r)
    return {'t5': t5, 't50': t50, 't95': t95, 'T_out peak': float(np.max(r.T_out)),
            'mb1 err_pct': r.mb1['err_pct'], 'mb2 err_pct': r.mb2.get('err_pct', 0.0)}


def run_c(mode, preset, ov, seed):
    t0 = time.perf_counter()
    r = quiet(lambda: br.run_case_c(mode, preset, N_grid=30, t_run=12000.0, overrides=ov, jitter_seed=seed))
    r.wall = time.perf_counter() - t0
    return r


def attempt(fn, mb_ref):
    try:
        r = fn()
    except RuntimeError as e:
        if 'Every available solver failed' not in str(e):
            raise
        return None
    return None if abs(r.mb1['err_pct']) > 10 * max(abs(mb_ref), 1e-3) else r


speed = []
for label, name, mode, ov in ([] if NO_ENSEMBLE else CONFIGS):
    preset = getattr(be, name)
    ref = run_py(mode, preset, 30, 12000.0, ov, 'py')
    tight = signed(run_py(mode, preset, 30, 12000.0, ov, 'py', rtol=1e-7, atol=1e-10))
    base = signed(ref)
    py, cc, nf, wp, wc = [], [], {'py': 0, 'c': 0}, [], []
    for s in range(1, K + 1):
        r = attempt(lambda: run_py(mode, preset, 30, 12000.0, ov, 'py', jitter=s), ref.mb1['err_pct'])
        if r is None: nf['py'] += 1
        else: py.append(signed(r)); wp.append(r.wall)
        r = attempt(lambda: run_c(mode, preset, ov, 5000 + s), ref.mb1['err_pct'])
        if r is None: nf['c'] += 1
        else: cc.append(signed(r)); wc.append(r.wall)
    worst_t, ok = 0.0, nf['py'] <= 3 and nf['c'] <= 3
    for k in base:
        a = np.array([d[k] for d in py], float); b = np.array([d[k] for d in cc], float)
        if np.all(np.isnan(a)) and np.all(np.isnan(b)):
            continue
        dmean = abs(b.mean() - a.mean())
        se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
        tstat = (b.mean() - a.mean()) / se if se > 0 else (0.0 if dmean == 0 else np.inf)
        serr = abs(tight[k] - base[k])
        good = abs(tstat) <= T_MAX and dmean <= max(serr, FLOOR[k]) + 3 * se
        ok &= good
        worst_t = max(worst_t, abs(tstat))
        if not good:
            fails.append(f"ensemble {label} {k}: t={tstat:.2f} dmean={dmean:.2e} serr={serr:.2e} se={se:.2e}")
    speed.append((label, np.median(wp), np.median(wc)))
    print(f"3. {label:<22} degenerate py={nf['py']} C={nf['c']}  max |Welch t| {worst_t:.2f}  "
          f"median wall py {np.median(wp):.2f}s  C engine {np.median(wc):.3f}s  ({np.median(wp) / np.median(wc):.0f}x)  "
          f"{'PASS' if ok else 'FAIL'}", flush=True)
if speed:
    tp, tc = sum(s[1] for s in speed), sum(s[2] for s in speed)
    print(f"   total of medians: py {tp:.1f}s, C engine {tc:.2f}s -> {tp / tc:.0f}x")
for f in fails[:15]:
    print("FAIL", f)
print(f"P5 whole C engine: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
