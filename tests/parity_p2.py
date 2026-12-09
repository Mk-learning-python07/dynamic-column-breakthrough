"""P2 parity: Jacobian sparsity, constraints, column grouping and the colored finite-difference Jacobian.

  1. CSC pattern == bt_engine.build_uniform_stencil_jacobian_sparsity(N, 6, (-2..2)).tocsc()  (indptr, indices)
  2. constraints == bt_engine.build_constraints(N) types
  3. bt_group_columns == scipy.optimize._numdiff.group_columns(J, order) for given orders (identity, reversed,
     random permutations): integer arrays identical
  4. bt_fd_jacobian == sksundae 1.2.0's FD formula (transcribed below), both driving the SAME C rhs with identical
     call history (so the IAST warm-start cache matches), on states recorded from real solver runs, with and without
     constraints, for identity-order and random-order groups: must be bit-identical.
Run: python tests/parity_p2.py
"""
import ctypes as C
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import bt_engine as be
import bt_core_bridge as br
from scipy.optimize._numdiff import group_columns
from parity_s5 import record

lib = br.load()
IP, DP = C.POINTER(C.c_int), C.POINTER(C.c_double)
ip = lambda a: a.ctypes.data_as(IP)
dp = lambda a: a.ctypes.data_as(DP)
fails = []


def c_pattern(N):
    nnz = lib.bt_jac_nnz(N)
    colptr, rowind = np.empty(6 * N + 1, np.int32), np.empty(nnz, np.int32)
    lib.bt_jac_pattern_csc(N, ip(colptr), ip(rowind))
    return colptr, rowind


n_pat = n_grp = 0
for N in range(3, 101):
    J = be.build_uniform_stencil_jacobian_sparsity(N, n_vars=6, stencil=(-2, -1, 0, 1, 2)).tocsc()
    J.sort_indices()
    cp, ri = c_pattern(N)
    if not (np.array_equal(J.indptr, cp) and np.array_equal(J.indices, ri)):
        fails.append(f"pattern N={N}")
    idx, typ = be.build_constraints(N)
    conj = np.empty(6 * N)
    lib.bt_constraints(N, dp(conj))
    if not (np.array_equal(idx, np.arange(6 * N)) and np.array_equal(typ.astype(float), conj)):
        fails.append(f"constraints N={N}")
    n_pat += 1
    if N in (3, 5, 10, 30, 60, 100):
        rng = np.random.default_rng(N)
        orders = [np.arange(6 * N), np.arange(6 * N)[::-1].copy()] + [rng.permutation(6 * N) for _ in range(5)]
        for o in orders:
            o = np.ascontiguousarray(o, np.int32)
            g_py = group_columns(J, order=o)
            g_c = np.empty(6 * N, np.int32)
            ng = lib.bt_group_columns(6 * N, ip(cp), ip(ri), ip(o), ip(g_c))
            if not (np.array_equal(g_py, g_c) and ng == g_py.max() + 1):
                fails.append(f"groups N={N}")
            n_grp += 1
print(f"1-2. pattern + constraints, N = 3..100: {n_pat} grids checked")
print(f"3. column groups vs scipy, {n_grp} (N, order) cases")


def sksundae_fd(rhs, t, y, yp, J, groups, conj):
    """sksundae 1.2.0 _cy_cvode.pyx FD Jacobian (sparse branch), transcribed."""
    y_tmp = y.copy()
    yp_tmp = np.empty_like(yp)
    uround = np.finfo(np.float64).eps
    srur = np.sqrt(uround)
    sign = (y >= 0).astype(float) * 2 - 1
    inc = srur * sign * np.maximum(srur, np.abs(y))
    if conj is not None:
        mask1 = np.abs(conj) == 1
        flip1 = ((y + inc) * conj < 0)
        inc[mask1 & flip1] *= -1
        mask2 = np.abs(conj) == 2
        flip2 = ((y + inc) * conj <= 0)
        inc[mask2 & flip2] *= -1
    inc_inv = 1. / inc
    JJ = np.zeros(J.nnz)
    for k in range(int(groups.max()) + 1):
        cols = np.where(groups == k)[0]
        y_tmp[cols] += inc[cols]
        yp_tmp[:] = rhs(t, y_tmp)
        diff = yp_tmp - yp
        for j in cols:
            start, end = J.indptr[j], J.indptr[j + 1]
            JJ[start:end] = inc_inv[j] * diff[J.indices[start:end]]
        y_tmp[cols] = y[cols]
    return JJ


cases = [('ZEOLITE13X_PRESET', 'ads', None), ('ZEOLITE13X_PRESET', 'des', None),
         ('ACTIVATED_CARBON_PRESET', 'ads', None), ('CALF20_PRESET', 'ads', None),
         ('ZEOLITE13X_PRESET', 'ads', {'useErgunInertial': False}), ('ZEOLITE13X_PRESET', 'ads', {'gas2': 'He'})]
n_jac = exact = 0
for name, mode, ov in cases:
    N = 12
    preset = getattr(be, name)
    calls = record(preset, mode, N, 1500.0, ov)[:1500]
    p = dict(preset); p.update(mode=mode, N_grid=N, t_run=1500.0); p.update(ov or {})
    c = be.build_case(p)
    J = be.build_uniform_stencil_jacobian_sparsity(N, n_vars=6, stencil=(-2, -1, 0, 1, 2)).tocsc()
    J.sort_indices()
    cp, ri = c_pattern(N)
    conj = None
    if c.use_inertial:
        conj = np.empty(6 * N); lib.bt_constraints(N, dp(conj))
    g_id = np.empty(6 * N, np.int32)
    ng_id = lib.bt_group_columns(6 * N, ip(cp), ip(ri), None, ip(g_id))
    g_rand = group_columns(J).astype(np.int32)
    for groups, ng, tag in ((g_id, ng_id, 'identity'), (g_rand, int(g_rand.max()) + 1, 'random')):
        ra, rb = br.CRhs(c, lib), br.CRhs(c, lib)
        for i, (t, y) in enumerate(calls):
            ya = np.array(ra(t, y)); rb(t, y)
            if i % 100 == 50:
                fy = ya.copy()
                Jc = np.empty(J.nnz); work = np.empty(12 * N)
                lib.bt_fd_jacobian(C.c_void_p(ra._h), t, dp(np.ascontiguousarray(y)), dp(fy),
                                   dp(conj) if conj is not None else None, ng, ip(groups), ip(cp), ip(ri),
                                   dp(Jc), dp(work))
                Jp = sksundae_fd(rb, t, np.ascontiguousarray(y), fy, J, groups, conj)
                n_jac += 1
                same = np.array_equal(Jc, Jp)
                exact += same
                if not same:
                    d = np.abs(Jc - Jp); fails.append(f"FD Jacobian {name} {mode} {ov} {tag} call {i}: max diff {d.max():.2e}")
    print(f"4. FD Jacobian {name[:-7]} {mode} {ov or ''}: groups identity {ng_id}, random {int(g_rand.max()) + 1}", flush=True)
print(f"   {exact}/{n_jac} Jacobians bit-identical")
for f in fails[:15]:
    print("FAIL", f)
print(f"P2 Jacobian set-up: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
