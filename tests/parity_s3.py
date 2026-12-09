"""S3 parity: competitive_solve, iast_solve_vec (-> iast2_solve_vec) and the rhs warm-start cache, C vs bt_engine.py.
Run: python tests/parity_s3.py   (after bash core/build.sh)
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
import iso_params
from bt_core_ffi import load, iso_to_struct, iast_solve_vec, competitive_solve, ISO_MODELS
from parity_common import Report

iso_params.seed(20261210)
rng = np.random.default_rng(20261210)
lib = load()
rep = Report(rel_tol=1e-12)
NEWTON_TOL = 1e-10  # iast2_solve_vec stops when |step in ln P*| < 1e-10: results agree to that, not to machine precision
flags_ok = True


def states(n):
    y = rng.uniform(0, 1, n)
    k = n // 10
    y[:k] = 0.0
    y[k:2 * k] = 1.0
    y = np.clip(y, 0.0, be.Y1_ISO_MAX)
    Pt = np.exp(rng.uniform(np.log(0.05), np.log(12.0), n))
    T = rng.uniform(250, 450, n)
    return y, 1 - y, Pt, T


def cmp_iast(label, comps, y0, y1, Pt, T, w0g=None, w1g=None, gv=None):
    global flags_ok
    py = be.iast_solve_vec(comps, y0, y1, Pt, T, w0_guess=w0g, w1_guess=w1g, guess_valid=gv)
    s0, s1 = iso_to_struct(comps[0]), iso_to_struct(comps[1])
    cc = iast_solve_vec(lib, s0, s1, y0, y1, Pt, T, w0g, w1g, gv)
    ok = rep.compare(f"{label} qAds0", py['qAds'][0], cc['qAds'][0], tol=NEWTON_TOL)
    ok &= rep.compare(f"{label} qAds1", py['qAds'][1], cc['qAds'][1], tol=NEWTON_TOL)
    # ln P* is compared on 'both' cells only: C skips the Newton sweeps of the other cells, whose w Python computes
    # and then discards (their loadings are replaced and mixed_converged is 0, so they never reach the cache).
    bm = np.asarray(py['both'], bool)
    ok &= rep.compare(f"{label} w0 (both cells)", py['w0'][bm], cc['w0'][bm], tol=NEWTON_TOL)
    ok &= rep.compare(f"{label} w1 (both cells)", py['w1'][bm], cc['w1'][bm], tol=NEWTON_TOL)
    for key in ('both', 'mixed_converged'):
        same = np.array_equal(np.asarray(py[key], bool), cc[key])
        if not same:
            print(f"FLAG MISMATCH {label} {key}: {np.sum(np.asarray(py[key], bool) != cc[key])} cells")
            flags_ok = False
    return py, cc


N = 60
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'):
    pr = getattr(be, name)
    comps = [pr['comp1'], pr['comp2']]
    cmp_iast(f"IAST {name[:-7]} cold", comps, *states(N))

for m0 in ISO_MODELS:
    for k in range(6):
        m1 = ISO_MODELS[int(rng.integers(len(ISO_MODELS)))]
        comps = [{'model': m0, 'params': iso_params.gen(m0)}, {'model': m1, 'params': iso_params.gen(m1)}]
        cmp_iast(f"IAST {m0}+{m1} #{k}", comps, *states(N))

inert = {'model': 'SSL', 'params': {'qs': 0.0, 'b0': 1e-10, 'dH': 0.0, '_basis': 'bar'}}
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET'):
    pr = getattr(be, name)
    cmp_iast(f"IAST inert+{name[:-7]}.comp2", [inert, pr['comp2']], *states(N))
    cmp_iast(f"IAST {name[:-7]}.comp1+inert", [pr['comp1'], inert], *states(N))

# Warm start exactly as make_rhs keeps it: cache updated only where mixed_converged.
for name in ('ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET'):
    pr = getattr(be, name)
    comps = [pr['comp1'], pr['comp2']]
    y0, y1, Pt, T = states(N)
    cp = {'w0': np.zeros(N), 'w1': np.zeros(N), 'v': np.zeros(N, bool)}
    cc = {'w0': np.zeros(N), 'w1': np.zeros(N), 'v': np.zeros(N, bool)}
    worst = []
    for call in range(40):
        y0 = np.clip(y0 + rng.normal(0, 0.01, N), 0.0, be.Y1_ISO_MAX); y1 = 1 - y0
        Pt = Pt * (1 + rng.normal(0, 1e-3, N)); T = T + rng.normal(0, 0.2, N)
        r_py = be.iast_solve_vec(comps, y0, y1, Pt, T, w0_guess=cp['w0'], w1_guess=cp['w1'], guess_valid=cp['v'])
        r_c = iast_solve_vec(lib, iso_to_struct(comps[0]), iso_to_struct(comps[1]), y0, y1, Pt, T,
                             cc['w0'], cc['w1'], cc['v'])
        for st, r in ((cp, r_py), (cc, r_c)):
            use = np.asarray(r['mixed_converged'], bool)
            st['w0'] = np.where(use, r['w0'], st['w0']); st['w1'] = np.where(use, r['w1'], st['w1'])
            st['v'] = st['v'] | use
        rep.compare(f"warm {name[:-7]} call{call:02d} qAds0", r_py['qAds'][0], r_c['qAds'][0], tol=NEWTON_TOL)
        rep.compare(f"warm {name[:-7]} call{call:02d} qAds1", r_py['qAds'][1], r_c['qAds'][1], tol=NEWTON_TOL)
        if not np.array_equal(cp['v'], cc['v']):
            print(f"FLAG MISMATCH warm {name} call {call}: cache_valid differs"); flags_ok = False
    rep.compare(f"warm {name[:-7]} final cache w0", cp['w0'], cc['w0'], tol=NEWTON_TOL)
    rep.compare(f"warm {name[:-7]} final cache w1", cp['w1'], cc['w1'], tol=NEWTON_TOL)

comp_pairs = [('CALF20', [be.CALF20_PRESET['comp1'], be.CALF20_PRESET['comp2']])]
for k in range(8):
    m0, m1 = rng.choice(['SSL', 'DSL'], 2)
    comp_pairs.append((f"{m0}+{m1} #{k}", [{'model': m0, 'params': iso_params.gen(m0)},
                                          {'model': m1, 'params': iso_params.gen(m1)}]))
for label, comps in comp_pairs:
    y0, y1, Pt, T = states(N)
    py = be.competitive_solve(comps, y0, y1, Pt, T)
    rc, q0, q1 = competitive_solve(lib, iso_to_struct(comps[0]), iso_to_struct(comps[1]), y0, y1, Pt, T)
    rep.compare(f"competitive {label} q0", py['qAds'][0], q0)
    rep.compare(f"competitive {label} q1", py['qAds'][1], q1)
    if rc != 0:
        print(f"competitive {label}: C returned {rc}"); flags_ok = False
rc, _, _ = competitive_solve(lib, iso_to_struct({'model': 'TOTH', 'params': iso_params.gen('TOTH')}),
                             iso_to_struct(comp_pairs[0][1][1]), *states(4))
print(f"competitive TOTH rejected: rc={rc} {'PASS' if rc == -1 else 'FAIL'}")
flags_ok &= rc == -1

passed = rep.print()
print(f"masks (both / mixed_converged / cache_valid): {'PASS' if flags_ok else 'FAIL'}")
sys.exit(0 if (passed and flags_ok) else 1)
