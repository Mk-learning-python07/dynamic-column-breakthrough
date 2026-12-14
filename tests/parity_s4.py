"""S4 parity: isosteric_heat (all modes, all 13 models) and compute_MTC (5 modes, every resistance-flag combination).
All heat modes are compared against Python called with per-cell arrays, exactly as rhs calls it (DSBET + 'auto' works
with arrays since the np.maximum fix in _isosteric_numeric).
Run: python tests/parity_s4.py   (after bash core/build.sh)
"""
import ctypes as C
import itertools
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
import iso_params
from bt_core_ffi import load, iso_to_struct, heat_to_struct, mtc_to_struct, ISO_MODELS
from parity_common import Report

iso_params.seed(20261211)
rng = np.random.default_rng(20261211)
lib = load()
rep = Report(rel_tol=1e-12)
FD_TOL = 1e-9  # DSBET auto heat is a central difference with step 1e-5: ulp-level q differences are magnified ~1e5
N = 300


def cell_states(n):
    Pbar = np.exp(rng.uniform(np.log(1e-3), np.log(12.0), n))
    T = rng.uniform(250, 450, n)
    q = np.abs(rng.normal(1.0, 1.0, n))
    Pbar[:3] = [1e-5, 1.0, 1e-14]
    return Pbar, T, q


for model in ISO_MODELS:
    for k in range(5):
        p = iso_params.gen(model)
        s = iso_to_struct({'model': model, 'params': p})
        Pbar, T, q = cell_states(N)
        for hcfg in ({'mode': 'auto'}, {'mode': 'isosteric'}, {'mode': 'const', 'value': float(rng.uniform(-50000, -5000))},
                     {'mode': 'linearQ', 'm': float(rng.uniform(-8000, 8000)), 'c': float(rng.uniform(-50000, -5000))}):
            hs = heat_to_struct(hcfg)
            py = np.asarray(be.isosteric_heat(model, p, Pbar, T, hcfg, q), dtype=float) * np.ones(N)
            cc = np.array([lib.bt_isosteric_heat(s, hs, Pbar[j], T[j], q[j]) for j in range(N)])
            tol = FD_TOL if (model == 'DSBET' and hcfg['mode'] in ('auto', 'isosteric')) else None
            rep.compare(f"heat {hcfg['mode']:<9} {model:<8} #{k}", py, cc, tol=tol)

for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    pr = dict(getattr(be, name)); pr.update(mode='ads', N_grid=30, t_run=1000.0)
    c = be.build_case(pr)
    Pbar, T, _ = cell_states(N)
    for comp, hc in ((c.comp1, c.hCfg1), (c.comp2, c.hCfg2)):
        q = np.abs(rng.normal(1.0, 1.0, N))
        py = np.asarray(be.isosteric_heat(comp['model'], comp['params'], Pbar, T, hc, q), dtype=float) * np.ones(N)
        s, hs = iso_to_struct(comp), heat_to_struct(hc)
        cc = np.array([lib.bt_isosteric_heat(s, hs, Pbar[j], T[j], q[j]) for j in range(N)])
        rep.compare(f"heat preset {name[:-7]} {comp['model']} {hc.get('mode')}", py, cc)

flag_sets = [dict(zip(('film', 'macro', 'knudsen', 'micro'), bits)) for bits in itertools.product((False, True), repeat=4)]
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    pr = dict(getattr(be, name)); pr.update(mode='ads', N_grid=30, t_run=1000.0)
    c = be.build_case(pr)
    Tk = rng.uniform(250, 450, N)
    Pa = np.exp(rng.uniform(np.log(2e4), np.log(1.2e6), N))
    Dm = be.compute_Dm(Tk, Pa, c.M1, c.M2, c.v1, c.v2)
    y = rng.uniform(0, 1, N); y[:20] = 0.0; y[20:40] = 1.0
    C1 = Pa * y / (be.R_GAS * Tk); C2 = Pa * (1 - y) / (be.R_GAS * Tk)
    Q1 = np.abs(rng.normal(1.0, 1.0, N)); Q2 = np.abs(rng.normal(0.5, 0.5, N)); Q1[:10] = 0.0
    Dc1 = c.Dc1 if c.Dc1 else 1e-14; Dc2 = c.Dc2 if c.Dc2 else 2e-14
    Rc1 = c.Rc1 if c.Rc1 else 1e-6; Rc2 = c.Rc2 if c.Rc2 else 1e-6
    runs = [('constant', c.res_flags, False), ('macropore', c.res_flags, False), ('macropore', c.res_flags, True),
            ('film', c.res_flags, False), ('micropore', c.res_flags, False)]
    runs += [('combined', fs, False) for fs in flag_sets]
    for mode, flags, kn in runs:
        args = (mode, flags, Dm, Tk, Pa, c.r_p, c.eps_p, c.tort, c.mu, c.eps * c.v0, Q1, Q2, C1, C2, c.rho_s, c.r_pore,
                Dc1, Rc1, Dc2, Rc2, kn, c.M1, c.M2, c.kLDF1, c.kLDF2)
        K1p, K2p = be.compute_MTC(*args)
        ms = mtc_to_struct(mode, flags, c.r_p, c.eps_p, c.tort, c.mu, c.eps * c.v0, c.rho_s, c.r_pore,
                           Dc1, Rc1, Dc2, Rc2, kn, c.M1, c.M2, c.kLDF1, c.kLDF2)
        K1c, K2c = np.empty(N), np.empty(N)
        a, b = C.c_double(), C.c_double()
        for j in range(N):
            lib.bt_compute_MTC(ms, Dm[j], Tk[j], Q1[j], Q2[j], C1[j], C2[j], C.byref(a), C.byref(b))
            K1c[j], K2c[j] = a.value, b.value
        tag = mode if mode != 'combined' else 'combined ' + ''.join(k[0] if v else '-' for k, v in flags.items())
        tag += ' knudsen' if kn else ''
        rep.compare(f"MTC {name[:-7]} {tag} K1", np.asarray(K1p) * np.ones(N), K1c)
        rep.compare(f"MTC {name[:-7]} {tag} K2", np.asarray(K2p) * np.ones(N), K2c)

sys.exit(0 if rep.print() else 1)
