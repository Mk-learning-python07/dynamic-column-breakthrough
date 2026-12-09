"""S2 parity: 13 isotherm models (q, psi) and sat_cap, C vs bt_engine.py.
Synthetic parameter sets for every model (the presets only use DSL/SSL/TOTH), plus the preset components.
Run: python tests/parity_s2.py   (after bash core/build.sh)
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
from bt_core_ffi import load, iso_to_struct, ISO_MODELS
from parity_common import Report

rng = np.random.default_rng(20261209)
lib = load()
rep = Report(rel_tol=1e-12)
SETS = 12
PTS = 400


def lu(lo, hi):
    return float(np.exp(rng.uniform(np.log(lo), np.log(hi))))


def dh():
    return float(rng.uniform(-45000, -8000))


def basis():
    return str(rng.choice(['bar', 'kPa', 'concM3', 'concL']))


def gen(model):
    bs = basis()
    if model == 'DSL':
        return dict(qsb=lu(.5, 6), b0=lu(1e-9, 1e-3), dHb=dh(), qsd=lu(.1, 4), d0=lu(1e-9, 1e-3), dHd=dh(), _basis=bs)
    if model == 'SSL':
        return dict(qs=lu(.5, 8), b0=lu(1e-9, 1e-3), dH=dh(), _basis=bs)
    if model == 'TOTH':
        return dict(qs=lu(.5, 12), b0=lu(1e-7, 1e-2), dH=dh(), t=rng.uniform(.3, 1.0), _basis=bs)
    if model == 'LINEAR':
        return dict(b0=lu(1e-8, 1e-2), dH=dh(), _basis=bs)
    if model == 'ANTILANG':
        return dict(qs=lu(.1, 3), b0=lu(1e-6, 1e-3), dH=dh(), _basis='bar')
    if model == 'QUAD':
        return dict(qs=lu(.5, 5), b0=lu(1e-8, 1e-3), dH=dh(), c0=lu(1e-14, 1e-6), dH2=dh() * 2, _basis=bs)
    if model == 'SSLF':
        return dict(qs=lu(.5, 8), b0=lu(1e-8, 1e-3), dH=dh(), n=rng.uniform(.4, 1.6), _basis=bs)
    if model == 'DSLF':
        return dict(qsb=lu(.5, 6), b0=lu(1e-8, 1e-3), dHb=dh(), nb=rng.uniform(.4, 1.6),
                    qsd=lu(.1, 4), d0=lu(1e-8, 1e-3), dHd=dh(), nd=rng.uniform(.4, 1.6), _basis=bs)
    if model == 'DSBET':
        return dict(qsb=lu(.5, 4), bS0=lu(1e-7, 1e-3), dHbS=dh(), bL0=lu(1e-7, 1e-4), dHbL=dh(),
                    qsd=lu(.1, 3), dS0=lu(1e-7, 1e-3), dHdS=dh(), dL0=lu(1e-7, 1e-4), dHdL=dh(), _basis='bar')
    if model == 'FREUND':
        return dict(b0=lu(1e-6, 1e-2), dH=dh(), n=rng.uniform(.2, 1.0), _basis=bs)
    if model == 'BET':
        return dict(qs=lu(.5, 6), b0=lu(2, 200), Ps=lu(.5, 50))
    if model == 'TYPEV':
        return dict(qs=lu(.2, 3), b0=lu(1e-8, 1e-3), dH=dh(), qsH=lu(1, 10), kH=lu(1e-6, 1e-2),
                    dHH=dh(), nH=rng.uniform(1.5, 6), _basis=bs)
    if model == 'SIPSH':
        return dict(H=lu(1e-3, 1), qs=lu(.5, 6), b0=lu(1e-8, 1e-3), dH=dh(), n=rng.uniform(.4, 1.6), _basis=bs)
    raise KeyError(model)


def grid(n):
    P = np.exp(rng.uniform(np.log(1e-9), np.log(200.0), n))
    T = rng.uniform(180, 700, n)
    P[:6] = [0.0, 1e-300, 1.0, 100.0, -0.5, np.nan]
    return P, T


def check(label, model, params):
    s = iso_to_struct({'model': model, 'params': params})
    P, T = grid(PTS)
    qpy = be.MODELS[model]['q'](P, T, params)
    ppy = be.MODELS[model]['psi'](P, T, params)
    qc = np.array([lib.bt_q(s, a, b) for a, b in zip(P, T)])
    pc = np.array([lib.bt_psi(s, a, b) for a, b in zip(P, T)])
    a = rep.compare(f"q   {label}", qpy, qc)
    b = rep.compare(f"psi {label}", ppy, pc)
    cap_py = be.sat_cap(model, params)
    cap_c = lib.bt_sat_cap(s)
    c = (cap_py is None and np.isnan(cap_c)) or (cap_py is not None and cap_py == cap_c)
    if not c:
        print(f"sat_cap MISMATCH {label}: py={cap_py} c={cap_c}")
    return a and b and c


ok = True
for model in ISO_MODELS:
    worst_q = worst_psi = None
    for k in range(SETS):
        ok &= check(f"{model:<8} set{k:02d}", model, gen(model))
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    pr = getattr(be, name)
    for comp in ('comp1', 'comp2'):
        ok &= check(f"{pr[comp]['model']:<8} {name[:-7]}.{comp}", pr[comp]['model'], pr[comp]['params'])
for params in ({'qs': 0.0, 'b0': 1e-10, 'dH': 0.0, '_basis': 'bar'}, {'b0': 1e-3, 'dH': -2e4}):
    ok &= check("SSL      inert/partial", 'SSL', params) if 'qs' in params else True
sat_extra = [('SSL', {'b0': 1, 'dH': 0}), ('DSL', {'qsb': 2.0}), ('QUAD', {}), ('TYPEV', {'qsH': 3.0}), ('LINEAR', {})]
for m, p in sat_extra:
    s = iso_to_struct({'model': m, 'params': p})
    cp, cc = be.sat_cap(m, p), lib.bt_sat_cap(s)
    good = (cp is None and np.isnan(cc)) or cp == cc
    print(f"sat_cap default-keys {m:<7} py={cp} c={cc} {'PASS' if good else 'FAIL'}")
    ok &= good

passed = rep.print()
sys.exit(0 if (passed and ok) else 1)
