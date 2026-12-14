"""W2 gate: the web build's input path (web/engine/bt_inputs.js) vs the desktop server and bridge.

  1. requests: bt_server.prepare_request(body) vs prepareRequest(body) on realistic UI bodies and mutations of them
     (bad numbers, strings, None, out-of-range, unknown/duplicate/inert gases, bad isotherms, BET Ps, tProbePct, N_grid,
     t_run, presetName): same outcome; for errors the same status and the same message, character for character;
     for accepted bodies the same merged parameter dict (key order included).
  2. struct bytes: bytes(params_to_struct(p)) vs the bytes the JS writer puts in wasm memory, for every accepted
     body plus the P1-style config set (3 presets x modes x grids, variants, 120 random isotherm pairs): identical;
     Python errors (KeyError/ValueError/TypeError) raised by the JS twin with the same type and message.
Run: python tests/parity_w2.py
"""
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import contextlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
with contextlib.redirect_stdout(io.StringIO()):
    import bt_engine as be
    import bt_core_bridge as br
    import bt_server as srv
import iso_params
from fastapi import HTTPException

NODE = os.environ.get('BT_NODE', 'node')
RUNNER = os.path.join(HERE, 'wasm', 'w2_inputs.mjs')
rng = np.random.default_rng(20261209)
iso_params.seed(20261209)
fails = []
if subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'gen_web_data.py'), '--check']).returncode:
    fails.append("web/engine/bt_data.js is stale")


def ui_body(name, mode='ads'):
    b = copy.deepcopy(srv.PRESETS[name])
    b.update(mode=mode, N_grid=30, t_run=12000)
    b['heatCfg1'] = b.get('heatCfg1') or {'mode': 'auto'}
    b['heatCfg2'] = b.get('heatCfg2') or {'mode': 'auto'}
    b.setdefault('tProbePct', None)
    if name != 'zeolite13x':
        b['presetName'] = name
    return b


bodies = []
for name in srv.PRESETS:
    for mode in ('ads', 'des'):
        bodies.append(ui_body(name, mode))
BAD_VALUES = [None, 'abc', '', ' 5 ', '1e-3', 'nan', 'inf', '-inf', '1_000', True, False, -1, 0, 1e9, -1e-300, 1e-300,
              [1], {'a': 1}, 0.5, 2.5e-7, 123456789.0]
fields = list(srv.FIELD_RULES)
for k in range(260):
    b = ui_body(list(srv.PRESETS)[k % 2], ('ads', 'des')[k % 3 == 0])
    nmut = 1 + int(rng.integers(3))
    for _ in range(nmut):
        r = rng.random()
        if r < 0.45:
            b[fields[int(rng.integers(len(fields)))]] = BAD_VALUES[int(rng.integers(len(BAD_VALUES)))]
        elif r < 0.55:
            b[('gas1', 'gas2')[int(rng.integers(2))]] = ['He', 'Ar', 'Kr', 'CO2', 'N2', 'Xe', None, 5][int(rng.integers(8))]
        elif r < 0.62:
            ck = ('comp1', 'comp2')[int(rng.integers(2))]
            m = list(iso_params.ISO_MODELS if hasattr(iso_params, 'ISO_MODELS') else br.ISO_MODELS)
            model = m[int(rng.integers(len(m)))]
            b[ck] = {'model': model, 'params': iso_params.gen(model)}
            if rng.random() < 0.3:
                pk = list(b[ck]['params'])[0]
                b[ck]['params'][pk] = BAD_VALUES[int(rng.integers(len(BAD_VALUES)))]
        elif r < 0.66:
            b['isothermMode'] = ['competitive', 'IAST', 'foo', None][int(rng.integers(4))]
        elif r < 0.70:
            b['mtcMode'] = ['film', 'combined', 'micropore', 'constant', 'bogus', None][int(rng.integers(6))]
            if b['mtcMode'] == 'constant' and rng.random() < 0.7:
                for _k in ('kLDF1', 'kLDF2'):
                    b[_k] = [0.1, 0, -1, None, 'x', float('nan'), 2e4, '0.05'][int(rng.integers(8))]
        elif r < 0.74:
            b['dispModel'] = ['custom', 'r76', 'wicke78', 'zz', None][int(rng.integers(5))]
            if rng.random() < 0.5:
                b['DL_custom'] = [3e-4, None, 'x', 2.0][int(rng.integers(4))]
        elif r < 0.79:
            b['tProbePct'] = [None, '', '  ', 37.5, '40', 150, -1, 'abc', True, float('nan')][int(rng.integers(10))]
        elif r < 0.85:
            b['N_grid'] = [30, 5, 4, 100, 101, '30', '30.5', 30.7, None, 'x', True][int(rng.integers(11))]
        elif r < 0.90:
            b['t_run'] = [12000, 1, 0.5, 1e6, 2e6, '600', 'abc', None, float('inf')][int(rng.integers(9))]
        elif r < 0.93:
            b['presetName'] = ['zeolite13x', 'activated_carbon', 'calf20', 5][int(rng.integers(4))]
        elif r < 0.96:
            b['comp1'] = {'model': 'BET', 'params': {'qs': 2.0, 'b0': 1e-5, 'dH': -2e4, 'Ps': [0.5, 5.0, 'x'][int(rng.integers(3))]}}
        else:
            b['mode'] = ['ads', 'des', 'foo', None][int(rng.integers(4))]
    if rng.random() < 0.1:
        b['someUiOnlyKey'] = 1
    bodies.append(b)
# thermalMode (added with the heat-transfer modes): fixed cases appended after the seeded set, so the
# random bodies above are unchanged.
for k, tm in enumerate(['nonisothermal', 'insulated', 'adiabatic', 'isothermal', 'cooled', None, 3, '']):
    b = ui_body(list(srv.PRESETS)[k % 2], ('ads', 'des')[k % 2])
    b['thermalMode'] = tm
    bodies.append(b)
# dmMode / Dm_custom (added with the D_m modes), appended the same way.
for k, (dm, dmc) in enumerate([('local', None), ('feed', None), ('custom', 1.6e-5), ('custom', None),
                               ('custom', 'abc'), ('custom', 0.5), ('fixed', None), (None, None), (2, None), ('', 3e-5)]):
    b = ui_body(list(srv.PRESETS)[k % 2], ('ads', 'des')[k % 2])
    b['dmMode'] = dm
    if dmc is not None:
        b['Dm_custom'] = dmc
    bodies.append(b)


def js_json(o):
    """What a body looks like after JSON.stringify in the browser: NaN and +/-Infinity become null."""
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: js_json(v) for k, v in o.items()}
    if isinstance(o, list):
        return [js_json(v) for v in o]
    return o


bodies = [js_json(b) for b in bodies]


def py_req(body):
    body = json.loads(json.dumps(body))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            name, mode, base, N, t = srv.prepare_request(body)
        p = dict(base); p['mode'], p['N_grid'], p['t_run'] = mode, N, t
        return {'ok': True, 'params': p}
    except HTTPException as e:
        return {'status': e.status_code, 'detail': e.detail}
    except Exception as e:
        return {'status': 500, 'detail': 'Internal Server Error'}


def py_struct(p):
    try:
        return {'hex': bytes(br.params_to_struct(p)).hex()}
    except (KeyError, ValueError, TypeError) as e:
        msg = str(e) if not isinstance(e, KeyError) else repr(e.args[0])
        return {'err': [type(e).__name__, msg]}


def norm(v):
    """JSON-comparable form; JS has one number type, so ints compare as floats (22 == 22.0)."""
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, (int, float)):
        return None if v != v else float(v)
    if isinstance(v, dict):
        return {k: norm(x) for k, x in v.items()}
    return [norm(x) for x in v]


cases = [{'kind': 'req', 'body': b} for b in bodies]
tmp = tempfile.mkdtemp()
json.dump(cases, open(os.path.join(tmp, 'in.json'), 'w'), allow_nan=False)
subprocess.run([NODE, RUNNER, os.path.join(tmp, 'in.json'), os.path.join(tmp, 'out.json')], check=True)
js = json.load(open(os.path.join(tmp, 'out.json')))
n_ok = n_err = 0
accepted = []
for c, j in zip(cases, js):
    p = py_req(c['body'])
    if 'crash' in j:
        fails.append(f"JS crashed on a request: {j['crash'][:200]}"); continue
    if p.get('ok') != j.get('ok'):
        fails.append(f"request outcome differs: py={str(p)[:160]} js={str(j)[:160]}"); continue
    if p.get('ok'):
        n_ok += 1
        if json.dumps(norm(p['params'])) != json.dumps(norm(j['params'])):
            fails.append(f"merged params differ: {set(map(str, p['params'].items())) ^ set(map(str, j['params'].items()))}")
        accepted.append(p['params'])
    else:
        n_err += 1
        if (p['status'], p['detail']) != (j['status'], j['detail']):
            fails.append(f"error differs:\n   py {p['status']} {p['detail'][:300]}\n   js {j['status']} {j['detail'][:300]}")
print(f"1. requests: {len(cases)} bodies, {n_ok} accepted, {n_err} rejected with a message")

# P1-style configs (desktop run_case parameter dicts)
configs = list(accepted)
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    for mode in ('ads', 'des'):
        for N in (5, 30, 100):
            p = dict(getattr(be, name)); p.update(mode=mode, N_grid=N, t_run=12000.0); configs.append(p)
variants = [{'flowMode': 'v0'}, {'useErgunInertial': False}, {'useErgunInertial': 0}, {'dispModel': 'custom', 'DL_custom': 3.2e-4},
            {'gas2': 'He'}, {'gas1': 'H2', 'gas2': 'CH4'}, {'tProbePct': '  '}, {'tProbePct': 37.5}, {'heatCfg1': None},
            {'heatCfg1': {'mode': 'const', 'value': -3e4}}, {'heatCfg2': {'mode': 'linearQ', 'm': 100.0, 'c': -2e4}},
            {'mtcMode': 'combined', 'resFlags': {'film': 1, 'macro': [], 'knudsen': 'x', 'micro': {}}},
            {'isothermMode': 'competitive'}, {'isothermMode': 'other'}, {'dispModel': None}, {'resFlags': None},
            {'mtcMode': 'bogus'}, {'comp1': {'model': 'NOPE', 'params': {}}}, {'comp2': {'model': 'SSL', 'params': {'_basis': 'mmHg'}}},
            {'comp1': {'model': 'SSL', 'params': {'_basis': 'kPa', 'qs': '2.5', 'b0': 1e-5, 'dH': -2e4}}},
            {'L_column': None}, {'gas1': 'Xe'},
            {'thermalMode': 'insulated'}, {'thermalMode': 'adiabatic'}, {'thermalMode': 'isothermal'},
            {'thermalMode': 'nonisothermal'}, {'thermalMode': 'cooled'}, {'thermalMode': None},
            {'dmMode': 'feed'}, {'dmMode': 'custom', 'Dm_custom': 1.6e-5}, {'dmMode': 'custom'}, {'dmMode': 'fixed'},
            {'dmMode': None}, {'dmMode': 'local', 'Dm_custom': 2e-5}]
for ov in variants:
    p = dict(be.ZEOLITE13X_PRESET); p.update(mode='ads', N_grid=30, t_run=12000.0); p.update(ov); configs.append(p)
models = br.ISO_MODELS
for k in range(120):
    m1, m2 = models[int(rng.integers(len(models)))], models[int(rng.integers(len(models)))]
    p = dict(be.ZEOLITE13X_PRESET); p.update(mode=('ads', 'des')[k % 2], N_grid=int(rng.integers(5, 101)), t_run=12000.0,
                                            comp1={'model': m1, 'params': iso_params.gen(m1)},
                                            comp2={'model': m2, 'params': iso_params.gen(m2)}, y_Feed=float(rng.uniform(0.01, 0.95)))
    for key in ('L_column', 'epsilon', 'r_p', 'mu', 'rho_s', 'k_z', 'h_in', 'Q_Feed', 'Cp_s', 'r_in'):
        p[key] = p[key] * float(rng.uniform(0.7, 1.3))
    configs.append(p)
del_key = dict(be.ZEOLITE13X_PRESET); del_key.update(mode='ads', N_grid=30, t_run=12000.0); del del_key['mu']; configs.append(del_key)

cases = [{'kind': 'struct', 'p': js_json(p)} for p in configs]
json.dump(cases, open(os.path.join(tmp, 'in.json'), 'w'), allow_nan=False)
subprocess.run([NODE, RUNNER, os.path.join(tmp, 'in.json'), os.path.join(tmp, 'out.json')], check=True)
js = json.load(open(os.path.join(tmp, 'out.json')))
same_bytes = errs = 0
for c, j in zip(cases, js):
    p = py_struct(c['p'])
    if 'crash' in j:
        fails.append(f"JS crashed on params: {j['crash'][:300]}"); continue
    if 'hex' in p and 'hex' in j:
        if p['hex'] == j['hex']:
            same_bytes += 1
        else:
            a, b = bytes.fromhex(p['hex']), bytes.fromhex(j['hex'])
            off = next(i for i in range(len(a)) if a[i] != b[i])
            fails.append(f"BtParams bytes differ from offset {off}")
    elif p.get('err') != j.get('err'):
        fails.append(f"params error differs: py={p.get('err') or 'bytes'} js={j.get('err') or 'bytes'}")
    else:
        errs += 1
print(f"2. BtParams: {len(cases)} parameter sets, {same_bytes} byte-identical, {errs} raise the same Python error")
for f in fails[:15]:
    print("FAIL", f)
print(f"W2 web inputs: {'PASS' if not fails else 'FAIL'} ({len(fails)} differences)")
sys.exit(0 if not fails else 1)
