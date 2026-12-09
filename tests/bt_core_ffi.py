"""Test-side access to the C core: re-exports bt_core_bridge (single source of the struct layouts)
plus helpers the parity tests use."""
import ctypes as C
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bt_core_bridge as _bridge
from bt_core_bridge import (ABI_VERSION, ISO_FIELDS, ISO_MODELS, BASIS, HEAT_MODES, MTC_MODES, RHS_ERRORS,  # noqa: F401
                            BtCase, BtIso, BtHeat, BtMtc, BtRhsCase, case_to_struct, iso_to_struct, heat_to_struct,
                            mtc_to_struct, rhs_case_to_struct, dptr, bptr)

DISP = _bridge.DISP


def load():
    return _bridge.load()


def CRhs(lib, c):
    return _bridge.CRhs(c, lib)


def iast_solve_vec(lib, s0, s1, y0, y1, Pt, T, w0g=None, w1g=None, gv=None):
    n = len(y0)
    y0, y1, Pt, T = (np.ascontiguousarray(a, dtype=np.float64) for a in (y0, y1, Pt, T))
    gv8 = None if gv is None else np.ascontiguousarray(gv, dtype=np.uint8)
    w0g = None if w0g is None else np.ascontiguousarray(w0g, dtype=np.float64)
    w1g = None if w1g is None else np.ascontiguousarray(w1g, dtype=np.float64)
    q0, q1, w0, w1 = (np.empty(n) for _ in range(4))
    both, mc = np.empty(n, np.uint8), np.empty(n, np.uint8)
    lib.bt_iast_solve_vec(s0, s1, n, dptr(y0), dptr(y1), dptr(Pt), dptr(T), dptr(w0g), dptr(w1g), bptr(gv8),
                          dptr(q0), dptr(q1), dptr(w0), dptr(w1), bptr(both), bptr(mc))
    return {'qAds': [q0, q1], 'w0': w0, 'w1': w1, 'both': both.astype(bool), 'mixed_converged': mc.astype(bool)}


def competitive_solve(lib, s0, s1, y0, y1, Pt, T):
    n = len(y0)
    y0, y1, Pt, T = (np.ascontiguousarray(a, dtype=np.float64) for a in (y0, y1, Pt, T))
    q0, q1 = np.empty(n), np.empty(n)
    rc = lib.bt_competitive_solve(s0, s1, n, dptr(y0), dptr(y1), dptr(Pt), dptr(T), dptr(q0), dptr(q1))
    return rc, q0, q1
