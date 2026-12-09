"""S1 parity: C primitives vs bt_engine.py, called the way make_rhs calls them.
Run: python tests/parity_s1.py   (after bash core/build.sh)
"""
import os
import sys
import types
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
from bt_core_ffi import load, case_to_struct, BASIS, DISP
from parity_common import Report

rng = np.random.default_rng(20261208)
lib = load()
rep = Report(rel_tol=1e-12)
M = 4000


def cvec(fn, *cols):
    cols = [np.broadcast_to(np.asarray(x, dtype=float), np.broadcast(*cols).shape).ravel() for x in cols]
    return np.array([fn(*args) for args in zip(*cols)])


def logu(lo, hi, n=M):
    return np.exp(rng.uniform(np.log(lo), np.log(hi), n))


SPECIAL = np.array([0.0, -0.0, 1e-300, -1e-300, 1e-8, -1.0, 1.0, 1e300, np.nan, np.inf, -np.inf])

T = np.concatenate([rng.uniform(150, 800, M), [50.0, 273.15, 1e4]])
for basis in BASIS:
    for n in (1.0, 0.37, 2.5):
        b0 = logu(1e-9, 1e3, T.size)
        dH = rng.uniform(-60000, 5000, T.size)
        py = np.array([be.aff_bar(b0[k], dH[k], basis, T[k:k + 1], n)[0] for k in range(T.size)])
        cc = cvec(lambda a, h, t: lib.bt_aff_bar(a, h, BASIS[basis], t, n), b0, dH, T)
        rep.compare(f"aff_bar {basis} n={n}", py, cc)

v = np.concatenate([rng.normal(0, 3, M), SPECIAL])
rep.compare("_clamp_q", be._clamp_q(v), cvec(lib.bt_clamp_q, v))
rep.compare("_clamp_q0", be._clamp_q0(v), cvec(lib.bt_clamp_q0, v))
rep.compare("_clamp_psi", be._clamp_psi(v), cvec(lib.bt_clamp_psi, v))


def stencils(n):
    base = rng.uniform(0, 1.2, n)
    u = np.stack([base + rng.normal(0, s, n) for s in (0.3, 0.3, 0.3)])
    k = n // 4
    u[:, :k] = base[:k]
    u[1, k:2 * k] = u[0, k:2 * k]
    u[2, 2 * k:3 * k] = u[1, 2 * k:3 * k] + 1e-12
    return u


u = stencils(M)
py = np.array([be.weno_edge(float(a), float(b), float(c)) for a, b, c in u.T])
rep.compare("weno_edge (scalar, as rhs)", py, cvec(lib.bt_weno_edge, *u))
rep.compare("weno_int (array, as rhs)", be.weno_int(u[0], u[1], u[2]), cvec(lib.bt_weno_int, *u))
py = np.array([be.weno_int(float(a), float(b), float(c)) for a, b, c in u.T])
rep.compare("weno_int (scalar)", py, cvec(lib.bt_weno_int, *u))

cases = {}
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    for mode in ('ads', 'des'):
        p = dict(getattr(be, name)); p.update(mode=mode, N_grid=30, t_run=1000.0)
        cases[f"{name[:-7]}/{mode}"] = be.build_case(p)

Tk = rng.uniform(200, 700, M)
Pa = logu(1e3, 2e6)
for key, c in cases.items():
    if key.endswith('/des'):
        continue
    tag = key.split('/')[0]
    rep.compare(f"compute_Dm [{tag}]", be.compute_Dm(Tk, Pa, c.M1, c.M2, c.v1, c.v2),
                cvec(lambda t, p: lib.bt_compute_Dm(t, p, c.M1, c.M2, c.v1, c.v2), Tk, Pa))
    rep.compare(f"knudsen_Dm [{tag}]", be.knudsen_Dm(Tk, c.M1, c.r_pore),
                cvec(lambda t: lib.bt_knudsen_Dm(t, c.M1, c.r_pore), Tk))
    Dm = be.compute_Dm(Tk, Pa, c.M1, c.M2, c.v1, c.v2)
    for model in DISP:
        dl = 0.37e-3
        py = be.axial_dispersion(model, Dm, c.v0, 2 * c.r_p, c.eps, c.mu, c.rho_g0, dl)
        cc = cvec(lambda d: lib.bt_axial_dispersion(DISP[model], d, c.v0, 2 * c.r_p, c.eps, c.mu, c.rho_g0, dl), Dm)
        rep.compare(f"axial_dispersion {model} [{tag}]", py, cc)
    C1 = Pa * 0.3 / (be.R_GAS * Tk); C2 = Pa * 0.7 / (be.R_GAS * Tk)
    C1[:50] = 0.0
    py = be.wakao_film_coeff(Dm, c.r_p, c.mu, C1, C2, c.M1, c.M2, c.eps * c.v0)
    cc = cvec(lambda d, a, b: lib.bt_wakao_film_coeff(d, c.r_p, c.mu, a, b, c.M1, c.M2, c.eps * c.v0), Dm, C1, C2)
    rep.compare(f"wakao_film_coeff [{tag}]", py, cc)

pd = np.concatenate([rng.uniform(0.2, 2.0, M), [0.0, -0.1, 1e-12, np.nan]])
td = np.concatenate([rng.uniform(0.5, 2.0, M), [1.0, 1.0, 1e-12, 1.0]])
G = np.concatenate([rng.normal(0, 50, M), [0.0, -0.0, np.nan, 1e6]])
for key, c in cases.items():
    for inertial in (True, False):
        cc_ = types.SimpleNamespace(**vars(c)); cc_.use_inertial = inertial
        if inertial and getattr(cc_, 'VMAX', None) is None:
            continue
        s = case_to_struct(cc_)
        tag = f"[{key} inert={'on' if inertial else 'off'}]"
        rep.compare(f"ergun_B {tag}", be.ergun_B(cc_, pd, td), cvec(lambda p, t: lib.bt_ergun_B(s, p, t), pd, td))
        rep.compare(f"ergun_V arr {tag}", be.ergun_V(cc_, G, pd, td),
                    cvec(lambda g, p, t: lib.bt_ergun_V(s, g, p, t), G, pd, td))
        py = np.array([be.ergun_V(cc_, float(g), float(p), float(t)) for g, p, t in zip(G, pd, td)])
        rep.compare(f"ergun_V scalar {tag}", py, cvec(lambda g, p, t: lib.bt_ergun_V(s, g, p, t), G, pd, td))
        V = be.ergun_V(cc_, G, pd, td)
        rep.compare(f"clip_ergun_v arr {tag}", be.clip_ergun_v(cc_, V), cvec(lambda x: lib.bt_clip_ergun_v(s, x), V))
        py = np.array([be.clip_ergun_v(cc_, float(x)) for x in V])
        rep.compare(f"clip_ergun_v scalar {tag}", py, cvec(lambda x: lib.bt_clip_ergun_v(s, x), V))
        py = np.array([be.ergun_DP(cc_, float(x), float(p), float(t)) for x, p, t in zip(V, pd, td)])
        rep.compare(f"ergun_DP scalar {tag}", py, cvec(lambda x, p, t: lib.bt_ergun_DP(s, x, p, t), V, pd, td))
        rep.compare(f"thermal_peclet {tag}", be.thermal_peclet(cc_, pd, td),
                    cvec(lambda p, t: lib.bt_thermal_peclet(s, p, t), pd, td))

sys.exit(0 if rep.print() else 1)
