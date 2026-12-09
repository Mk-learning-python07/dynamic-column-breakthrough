"""W1 gate: the WebAssembly build (web/engine/bt_core.wasm, run in Node) vs the native C engine.

  1. layout: every struct field the JS loader reads has the same offset and size in the wasm32 build as in the
     native (ctypes) build, except fields whose C type is long or a pointer (4 bytes on wasm32).
  2. ensembles, 9 configs (as P5): K jittered runs per side; |Welch t| <= 3.5 and |dmean| <= solver err + 3 SE on
     t5/t50/t95, T_out peak, mb1/mb2 err_pct; at most 3 degenerate runs per side. libm differs (wasi-libc vs
     glibc/msvcrt), so results agree to solver error, not bit for bit.
Run: python tests/parity_w1.py [K]      (needs node >= 18 on PATH)
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import contextlib
import ctypes as C
from types import SimpleNamespace
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import bt_engine as be
import bt_core_bridge as br
from parity_s6 import crossings, CONFIGS

K = int(sys.argv[1]) if len(sys.argv) > 1 else 8
NODE = os.environ.get('BT_NODE', 'node')
RUNNER = os.path.join(HERE, 'wasm', 'w1_runs.mjs')
fails = []


def quiet(fn):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn()


# ---- 1. layout ----
lay = json.loads(subprocess.run([NODE, RUNNER, '--layout'], capture_output=True, text=True, check=True).stdout)
nfield, nskip = 0, 0
for sname in ('BtCase', 'BtIso', 'BtHeat', 'BtMtc', 'BtRhsCase', 'BtParams', 'BtCaseFull', 'BtSolveOpts',
              'BtSolveInfo', 'BtMB', 'BtResult'):
    cls = getattr(br, sname)
    wasm = lay[sname]['fields']
    has_wide = False
    for name, t in cls._fields_:
        off, size = getattr(cls, name).offset, getattr(cls, name).size
        wide = t in (C.c_long,) or (isinstance(t, type) and issubclass(t, C._Pointer))
        has_wide |= wide
        if has_wide:
            nskip += 1
            continue
        nfield += 1
        if (wasm[name][0], wasm[name][3]) != (off, size):
            fails.append(f"layout {sname}.{name}: wasm off/size {wasm[name][0]}/{wasm[name][3]} native {off}/{size}")
    if not has_wide and lay[sname]['size'] != C.sizeof(cls):
        fails.append(f"layout {sname} size wasm {lay[sname]['size']} native {C.sizeof(cls)}")
print(f"1. layout: {nfield} fields at identical offsets (BtParams {lay['BtParams']['size']} bytes both); "
      f"{nskip} fields after a long/pointer are read through the wasm table only")

# ---- 2. ensembles ----
T_MAX = 3.5
FLOOR = 1e-6


def metrics(t, y1, T, mb1, mb2, y_f, y1_0):
    r = SimpleNamespace(t=np.asarray(t), y1_out=np.asarray(y1), T_out=np.asarray(T),
                        case=SimpleNamespace(y_f=y_f, y1_0=y1_0))
    t5, t50, t95 = crossings(r)
    return {'t5': t5, 't50': t50, 't95': t95, 'T_out peak': float(np.max(r.T_out)), 'mb1 err_pct': mb1,
            'mb2 err_pct': mb2}


def native(mode, preset, ov, seed=0, rtol=1e-6, atol=1e-9):
    t0 = time.perf_counter()
    r = quiet(lambda: br.run_case_c(mode, preset, N_grid=30, t_run=12000.0, overrides=ov, jitter_seed=seed,
                                    rtol=rtol, atol=atol))
    m = metrics(r.t, r.y1_out, r.T_out, r.mb1['err_pct'], r.mb2.get('err_pct', 0.0), r.case.y_f, r.case.y1_0)
    return m, time.perf_counter() - t0


tmp = tempfile.mkdtemp()
for label, name, mode, ov in CONFIGS:
    preset = getattr(be, name)
    p = dict(preset); p.update(mode=mode, N_grid=30, t_run=12000.0); p.update(ov or {})
    pbin = os.path.join(tmp, 'p.bin')
    open(pbin, 'wb').write(bytes(br.params_to_struct(p)))
    base, _ = native(mode, preset, ov)
    tight, _ = native(mode, preset, ov, rtol=1e-7, atol=1e-10)
    nat, wn = [], []
    for s in range(1, K + 1):
        m, w = native(mode, preset, ov, seed=5000 + s); nat.append(m); wn.append(w)
    outj = os.path.join(tmp, 'w.json')
    subprocess.run([NODE, RUNNER, pbin, ','.join(str(9000 + s) for s in range(1, K + 1)), outj], check=True)
    wruns = json.load(open(outj))
    deg = sum(1 for w in wruns if w['rc'] != 0)
    was = [metrics(w['t'], w['y1_out'], w['T_out'], w['mb1'], w['mb2'], w['y_f'], w['y1_0']) for w in wruns if w['rc'] == 0]
    ok, worst = deg <= 3, 0.0
    for k in base:
        a = np.array([d[k] for d in nat], float); b = np.array([d[k] for d in was], float)
        if np.all(np.isnan(a)) and np.all(np.isnan(b)):
            continue
        dmean = abs(b.mean() - a.mean())
        se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
        tstat = (b.mean() - a.mean()) / se if se > 0 else (0.0 if dmean == 0 else np.inf)
        serr = abs(tight[k] - base[k])
        good = abs(tstat) <= T_MAX and dmean <= max(serr, FLOOR) + 3 * se
        ok &= good
        worst = max(worst, abs(tstat))
        if not good:
            fails.append(f"ensemble {label} {k}: t={tstat:.2f} dmean={dmean:.2e} serr={serr:.2e} se={se:.2e}")
    ws = np.median([w['seconds'] for w in wruns if w['rc'] == 0])
    print(f"2. {label:<22} degenerate wasm={deg}  max |Welch t| {worst:.2f}  median wall native {np.median(wn):.3f}s  "
          f"wasm (node) {ws:.3f}s  {'PASS' if ok else 'FAIL'}", flush=True)
for f in fails[:15]:
    print("FAIL", f)
print(f"W1 WebAssembly engine: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
