"""P1 parity: C case builder (bt_build_case + scalar equilibria + initial condition) vs bt_engine.build_case.

Compared for every configuration:
  - all 102 numeric Case attributes (None <-> NaN, bool <-> 0/1): rel <= 1e-12; fields that come from the scalar
    IAST (q1e, q2e, bt1, bt2, beta1, x/q initial and equilibrium loadings) rel <= 1e-10 (iterative solver);
  - the initial state vector (6N);
  - the struct handed to bt_rhs_create vs bt_core_bridge.rhs_case_to_struct(python Case), field by field;
  - errors: Python raises ValueError <=> C returns the matching error code (first error wins in both).
Run: python tests/parity_p1.py
"""
import ctypes as C
import math
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
import bt_core_bridge as br
import iso_params

lib = br.load()
iso_params.seed(20261212)
rng = np.random.default_rng(20261212)
TOL, TOL_IAST = 1e-12, 1e-10
IAST_FIELDS = {'q1e', 'q2e', 'bt1', 'bt2', 'beta1', 'x1_0', 'x2_0', 'q1_init', 'q2_init', 'q1_eq_start',
               'q2_eq_start', 'q1_eq_end', 'q2_eq_end', 'q1_eq_swing', 'q2_eq_swing'}
stats = {'configs': 0, 'fields': 0, 'exact': 0, 'worst': 0.0, 'worst_at': '', 'fail': []}


def num(v):
    if v is None:
        return float('nan')
    return float(v)


def same(a, b, tol):
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b), 0.0
    if a == b:
        return True, 0.0
    rel = abs(a - b) / max(abs(a), 1e-300)
    return rel <= tol, rel


def struct_items(s, prefix=''):
    for name, typ in s._fields_:
        v = getattr(s, name)
        if hasattr(typ, '_fields_'):
            yield from struct_items(v, prefix + name + '.')
        elif hasattr(typ, '_length_'):
            for i in range(typ._length_):
                yield from struct_items(v[i], f"{prefix}{name}[{i}].")
        else:
            yield prefix + name, float(v)


def check(label, p):
    stats['configs'] += 1
    py_err = c_err = None
    try:
        c = be.build_case(p)
    except ValueError as e:
        py_err = str(e)
    try:
        cs = br.build_case_c(p)
    except ValueError as e:
        c_err = e.args
    if py_err or c_err:
        ok = bool(py_err) and bool(c_err) and expected_code(py_err) == c_err[0]
        if not ok:
            stats['fail'].append(f"{label}: python error={py_err!r} C error={c_err!r}")
        return
    bad = []
    for k, v in vars(c).items():
        if isinstance(v, (dict, str)):
            continue
        if not hasattr(cs, k):
            bad.append(f"{k} missing in C"); continue
        tol = TOL_IAST if k in IAST_FIELDS else TOL
        ok, rel = same(num(v), float(getattr(cs, k)), tol)
        stats['fields'] += 1; stats['exact'] += (rel == 0.0)
        if rel > stats['worst']:
            stats['worst'], stats['worst_at'] = rel, f"{label}:{k}"
        if not ok:
            bad.append(f"{k} py={v!r} c={getattr(cs, k)!r}")
    y0p = be.build_initial_condition(c)
    y0c = np.empty(6 * c.N)
    lib.bt_build_initial_condition(C.byref(cs), y0c.ctypes.data_as(C.POINTER(C.c_double)))
    N = c.N
    for k, nm in enumerate(('y1', 'x1', 'P', 'T', 'Tw', 'x2')):
        a, b = y0p[k * N:(k + 1) * N], y0c[k * N:(k + 1) * N]
        tol = TOL_IAST if nm in ('x1', 'x2') else 0.0   # x1_0/x2_0 come from the scalar IAST; the rest must be exact
        if not np.all(np.abs(a - b) <= tol * np.abs(a)):
            bad.append(f"initial condition block {nm} differs (max {np.max(np.abs(a - b)):.2e})")
    ref = br.rhs_case_to_struct(c)
    for (ka, va), (kb, vb) in zip(struct_items(ref), struct_items(cs.rhs)):
        tol = TOL_IAST if ka.split('.')[-1] in IAST_FIELDS else TOL
        ok, rel = same(va, vb, tol)
        if not ok:
            bad.append(f"rhs.{ka} py={va} c={vb}")
    if bad:
        stats['fail'].append(f"{label}: " + "; ".join(bad[:6]))


def expected_code(msg):
    for code, key in ((1, 'tProbePct'), (2, 'zero adsorption capacity'), (3, 'Competitive isotherm mode'),
                      (4, 'dispModel'), (5, 'isothermMode'), (7, 'custom D_L')):
        if key in msg:
            return code
    return -1


PRESETS = ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET')


def base(name, mode, N=30, **ov):
    p = dict(getattr(be, name)); p.update(mode=mode, N_grid=N, t_run=12000.0); p.update(ov)
    return p


for name in PRESETS:
    for mode in ('ads', 'des'):
        for N in (5, 30, 100):
            check(f"{name[:-7]} {mode} N{N}", base(name, mode, N))
variants = [
    {'flowMode': 'v0'}, {'useErgunInertial': False}, {'dispModel': 'wicke78'}, {'dispModel': 'wakao711'},
    {'dispModel': 'edwards79'}, {'dispModel': 'custom', 'DL_custom': 3.2e-4}, {'gas2': 'He'}, {'gas2': 'Ar'},
    {'gas1': 'He'}, {'gas1': 'H2', 'gas2': 'CH4'}, {'y_Feed': 1.0}, {'y_Feed': 0.999}, {'y_Feed': 1e-13},
    {'tProbePct': 0}, {'tProbePct': 37.5}, {'tProbePct': 100}, {'tProbePct': '  '},
    {'heatCfg1': {'mode': 'auto'}, 'heatCfg2': None}, {'mtcMode': 'film'}, {'mtcMode': 'combined'},
    {'isothermMode': 'competitive'}, {'T_Feed_C': 80.0, 'P_Feed_bar': 5.0}, {'T_Feed_C': -30.0, 'P_Feed_bar': 0.2},
]
for name in PRESETS:
    for mode in ('ads', 'des'):
        for ov in variants:
            if ov.get('isothermMode') == 'competitive' and name == 'ACTIVATED_CARBON_PRESET':
                continue
            check(f"{name[:-7]} {mode} {ov}", base(name, mode, **ov))

models = iso_params.ISO_MODELS if hasattr(iso_params, 'ISO_MODELS') else br.ISO_MODELS
for k in range(120):
    m1, m2 = models[int(rng.integers(len(models)))], models[int(rng.integers(len(models)))]
    if k < 4:
        m1 = m2 = 'LINEAR'
    p = base('ZEOLITE13X_PRESET', ('ads', 'des')[k % 2], int(rng.integers(5, 101)),
             comp1={'model': m1, 'params': iso_params.gen(m1)}, comp2={'model': m2, 'params': iso_params.gen(m2)},
             heatCfg1={'mode': 'auto'}, heatCfg2={'mode': 'auto'}, y_Feed=float(rng.uniform(0.01, 0.95)))
    for key in ('L_column', 'epsilon', 'r_p', 'mu', 'rho_s', 'k_z', 'h_in', 'Q_Feed', 'Cp_s', 'r_in'):
        p[key] = p[key] * float(rng.uniform(0.7, 1.3))
    p['T_Feed_C'] = float(rng.uniform(0, 80)); p['P_Feed_bar'] = float(rng.uniform(0.5, 6))
    check(f"random #{k} {m1}+{m2}", p)

errors = [
    ('probe 150', base('ZEOLITE13X_PRESET', 'ads', tProbePct=150)),
    ('probe -1', base('ZEOLITE13X_PRESET', 'ads', tProbePct=-1)),
    ('both He', base('ZEOLITE13X_PRESET', 'ads', gas1='He', gas2='He')),
    ('competitive Toth', base('ACTIVATED_CARBON_PRESET', 'ads', isothermMode='competitive')),
    ('dispModel foo', base('ZEOLITE13X_PRESET', 'ads', dispModel='foo')),
    ('isothermMode bar', base('ZEOLITE13X_PRESET', 'ads', isothermMode='bar')),
    ('custom DL None', base('ZEOLITE13X_PRESET', 'ads', dispModel='custom')),
    ('custom DL 2', base('ZEOLITE13X_PRESET', 'ads', dispModel='custom', DL_custom=2.0)),
    ('custom DL -1', base('ZEOLITE13X_PRESET', 'ads', dispModel='custom', DL_custom=-1.0)),
    ('probe + both He (first wins)', base('ZEOLITE13X_PRESET', 'ads', tProbePct=150, gas1='He', gas2='He')),
    ('disp + isomode (first wins)', base('ZEOLITE13X_PRESET', 'ads', dispModel='foo', isothermMode='bar')),
]
for label, p in errors:
    check(f"ERROR {label}", p)

print(f"configs {stats['configs']}, fields compared {stats['fields']}, bit-identical {stats['exact'] / max(stats['fields'], 1):.2%}, "
      f"worst rel {stats['worst']:.2e} ({stats['worst_at']})")
for f in stats['fail'][:20]:
    print("FAIL", f)
ok = not stats['fail']
print(f"P1 case builder: {'PASS' if ok else 'FAIL'} ({len(stats['fail'])} failing configs)")
sys.exit(0 if ok else 1)
