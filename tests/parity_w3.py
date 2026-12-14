"""W3 gate: the web build's result path (web/engine/bt_results.js) vs the desktop bridge and engine, on the SAME
WebAssembly run: the JS payload is compared with bt_core_bridge.assemble_result + bt_engine.result_to_json applied to
the raw numbers that run produced.

  1. payload: identical keys and order (recursively) and identical values - every series value after _round_sig,
     every meta number, string and warning text - except meta.solver.attempts[0].seconds (a timing);
  2. warnings: the low-pressure-drop text equals bt_engine.pressure_drop_warning on the same case;
  3. errors: input errors give the server's 400 text (as W2); C input errors (rc > 0) give the 422 text the desktop
     server gives for the same body, character for character.
Run: python tests/parity_w3.py
"""
import copy
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import contextlib
from types import SimpleNamespace
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
with contextlib.redirect_stdout(io.StringIO()):
    import bt_engine as be
    import bt_core_bridge as br
    import bt_server as srv
from fastapi import HTTPException

NODE = os.environ.get('BT_NODE', 'node')
RUNNER = os.path.join(HERE, 'wasm', 'w3_results.mjs')
fails = []


def body_from(preset, mode='ads', **ov):
    b = copy.deepcopy(preset)
    b.update(mode=mode, N_grid=30, t_run=12000.0)
    b['heatCfg1'] = b.get('heatCfg1') or {'mode': 'auto'}
    b['heatCfg2'] = b.get('heatCfg2') or {'mode': 'auto'}
    b.setdefault('tProbePct', None)
    b.update(ov)
    return b


bodies = []
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    for mode in ('ads', 'des'):
        bodies.append(body_from(getattr(be, name), mode))
Z = be.ZEOLITE13X_PRESET
for ov in ({'tProbePct': 40}, {'gas2': 'He'}, {'y_Feed': 1.0}, {'isothermMode': 'competitive'},
           {'dispModel': 'custom', 'DL_custom': 3e-4}, {'useErgunInertial': False}, {'flowMode': 'v0'},
           {'mtcMode': 'film'}, {'mtcMode': 'combined', 'resFlags': {'film': True, 'macro': True, 'knudsen': True, 'micro': True},
                                 'Dc1': 1e-13, 'Dc2': 1e-13},
           {'mtcMode': 'micropore', 'Dc1': 3e-14, 'Dc2': 3e-14}, {'mtcMode': 'constant', 'kLDF1': 0.05, 'kLDF2': 0.2},
           {'N_grid': 7, 't_run': 900}, {'N_grid': 100, 't_run': 3000}, {'gas1': 'He', 'gas2': 'N2'},
           {'P_Feed_bar': 6.0, 'Q_Feed': 0.2},                                   # low pressure drop warning
           {'P_Feed_bar': 0.4, 'Q_Feed': 7.0, 'mtcMode': 'film', 'L_column': 0.03},  # mass balance on a tiny uptake
           {'tProbePct': 'abc'}, {'gas1': 'He', 'gas2': 'He'}, {'dispModel': 'custom', 'DL_custom': 2.0},
           {'thermalMode': 'insulated'}, {'thermalMode': 'adiabatic'}, {'thermalMode': 'isothermal'},  # heat-transfer modes
           {'thermalMode': 'cooled'},                                            # rejected
           {'dmMode': 'feed'}, {'dmMode': 'custom', 'Dm_custom': 1.6e-5},         # D_m modes
           {'dmMode': 'custom'}):                                                # rejected
    bodies.append(body_from(Z, 'ads' if 'des' not in ov else 'des', **ov))
bodies.append(body_from(be.ACTIVATED_CARBON_PRESET, 'ads', isothermMode='competitive'))   # rejected (Toth)
bodies.append(body_from(Z, 'ads', comp1={'model': 'SSL', 'params': {'qs': 0.0, 'b0': 1e-5, 'dH': -2e4, '_basis': 'bar'}}))

tmp = tempfile.mkdtemp()
json.dump(bodies, open(os.path.join(tmp, 'in.json'), 'w'), allow_nan=False)
subprocess.run([NODE, RUNNER, os.path.join(tmp, 'in.json'), os.path.join(tmp, 'out.json')], check=True)


def dec(v):
    if isinstance(v, dict):
        if set(v) == {'__nf'}:
            return float(v['__nf'])
        return {k: dec(x) for k, x in v.items()}
    if isinstance(v, list):
        return [dec(x) for x in v]
    return v


js = dec(json.load(open(os.path.join(tmp, 'out.json'))))


def same(a, b, path, diffs):
    if isinstance(a, dict) and isinstance(b, dict):
        if list(a.keys()) != list(b.keys()):
            diffs.append(f"{path}: keys {list(a.keys())[:6]}... vs {list(b.keys())[:6]}...")
            return
        for k in a:
            if path == '.meta.solver.attempts[0]' and k == 'seconds':
                continue
            same(a[k], b[k], f"{path}.{k}", diffs)
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            diffs.append(f"{path}: length {len(a)} vs {len(b)}"); return
        for i, (x, y) in enumerate(zip(a, b)):
            same(x, y, f"{path}[{i}]", diffs)
            if len(diffs) > 5:
                return
    elif isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str):
        if a != b:
            diffs.append(f"{path}: {a!r} vs {b!r}")
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if not (a == b or (math.isnan(a) and math.isnan(b))):
            diffs.append(f"{path}: {a!r} vs {b!r}")
    else:
        diffs.append(f"{path}: type {type(a).__name__} vs {type(b).__name__}")


n_ok = n_err = n_vals = 0
for b, j in zip(bodies, js):
    label = f"{b.get('gas1')}/{b.get('gas2')} {b['mode']} {b.get('mtcMode')} {b.get('isothermMode', 'IAST')}"
    if 'crash' in j:
        fails.append(f"JS crashed: {j['crash'][:300]}"); continue
    if 'status' in j:
        n_err += 1
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                name, mode, base, N, t = srv.prepare_request(json.loads(json.dumps(b)))
                try:
                    r = br.run_case_c(mode, base, N_grid=N, t_run=t)
                    py = (200, 'ok')
                except Exception as e:
                    py = (422, f"Solve failed: {e}\n\nThe run that failed: " + srv._config_line(b))
        except HTTPException as e:
            py = (e.status_code, e.detail)
        if py != (j['status'], j['detail']):
            fails.append(f"{label}: error differs\n   py {py[0]} {py[1][:300]}\n   js {j['status']} {j['detail'][:300]}")
        continue
    n_ok += 1
    raw = j['raw']
    raw['series'] = {k: np.array(v, dtype=float) for k, v in raw['series'].items()}
    with contextlib.redirect_stdout(io.StringIO()):
        r = br.assemble_result(j['p'], raw, j['solveDt'], j['dpWarn'])
        py_payload = be.result_to_json(r, j['body'])
    py_payload = json.loads(json.dumps(py_payload, allow_nan=True))
    diffs = []
    same(py_payload, j['payload'], '', diffs)
    n_vals += sum(len(v) for v in py_payload['out'].values())
    if diffs:
        fails.append(f"{label}: " + "; ".join(diffs[:5]))
    pw = be.pressure_drop_warning(SimpleNamespace(**{k: raw['cs'][k] for k in ('dP_cell_rel', 'N', 'P_Feed')}))
    if pw != j['dpWarn']:
        fails.append(f"{label}: pressure warning differs\n   py {pw}\n   js {j['dpWarn']}")
warned = sum(1 for j in js if 'payload' in j and j['payload']['meta']['warnings'])
print(f"1. payloads: {n_ok} runs, {n_vals} series values + every meta field compared; {warned} runs carry warnings")
print(f"2/3. errors: {n_err} bodies rejected, same status and text as the desktop server")
for f in fails[:12]:
    print("FAIL", f)
print(f"W3 web results: {'PASS' if not fails else 'FAIL'} ({len(fails)} differences)")
sys.exit(0 if not fails else 1)
