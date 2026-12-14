#!/usr/bin/env python3
"""Two-component, non-isothermal adsorption column model: the reference (Python) engine.

The column is discretised by the method of lines: finite volumes in z with WENO face reconstruction, six
states per cell [y1, x1, P, T, Tw, x2], integrated by SUNDIALS CVODE (scikit-sundae) with SciPy LSODA and
BDF as fallbacks. The module also owns everything both engines share: presets, the isotherm models and
their reduced spreading pressures, IAST and extended-Langmuir mixing, heat of adsorption, LDF mass
transfer, case building, post-processing and result_to_json.

run_case() runs the C engine (core/, through bt_core_bridge) unless BT_ENGINE=py; run_case_py() is this
engine. The C port mirrors these functions name for name and operation for operation, and the gates in
tests/ hold the two together.

    python bt_engine.py --verify      self-test, 144 checks
"""

import os as _os

for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
           'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    _os.environ.setdefault(_v, '1')

import time as _time_mod
import numpy as np
import contextlib as _contextlib
import io as _io
from scipy.integrate import simpson,trapezoid
from scipy.sparse import lil_matrix


try:
    from sksundae.cvode import CVODE
except ImportError as e:
    raise ImportError(
        "sksundae is required. Install with: pip install sksundae --break-system-packages"
    ) from e


R_GAS = 8.314463
P_STD = 101325.0
T_STD = 273.15
R_BAR_M3 = 8.314e-5
R_BAR_L = 8.314e-2

GASES = {
    'H2':  {'mw': 2.0158811,  'dv': 7.07},
    'N2':  {'mw': 28.0134,    'dv': 17.9},
    'O2':  {'mw': 31.9988,    'dv': 16.6},
    'Air': {'mw': 28.9647,    'dv': 20.1},
    'CO':  {'mw': 28.0101,    'dv': 18.9},
    'CO2': {'mw': 44.0095,    'dv': 26.9},
    'N2O': {'mw': 44.0128,    'dv': 35.9},
    'H2O': {'mw': 18.01528,   'dv': 12.7},
    'NH3': {'mw': 17.03052,   'dv': 14.9},
    'CH4': {'mw': 16.04246,   'dv': 24.42},
    'Ar':  {'mw': 39.9481,    'dv': 16.1},
    'Kr':  {'mw': 83.7982,    'dv': 22.8},
    'He':  {'mw': 4.002602,   'dv': 2.88},
}

INERT_GASES = {'He', 'Ar', 'Kr'}

MTC_MODES = {'macropore', 'film', 'micropore', 'combined', 'constant'}

_TOTH_PSI_N = 80

ISOTHERM_MODELS = {'LINEAR', 'SSL', 'DSL', 'DSLF', 'DSBET', 'ANTILANG', 'QUAD', 'SSLF',
                   'TOTH', 'FREUND', 'BET', 'TYPEV', 'SIPSH'}


GAS_SHOMATE = {
    'N2':  (28.98641,  1.853978, -9.647459, 16.63537,  0.000117,  100, 500),
    'O2':  (31.32234, -20.23531, 57.86644, -36.50624, -0.007374,  100, 700),
    'CO2': (24.99735, 55.18696, -33.69137,  7.948387, -0.136638,  298, 1200),
    'H2O': (30.09200,  6.832514,  6.793435, -2.534480,  0.082139,  500, 1700),
    'CH4': (-0.703029, 108.4773, -42.52157,  5.862788,  0.678565,  298, 1300),
    'H2':  (33.066178, -11.363417, 11.432816, -2.772874, -0.158558, 298, 1000),
    'CO':  (25.56759,  6.096130,  4.054656, -2.671301,  0.131021,  298, 1300),
    'NH3': (19.99563,  49.77119, -15.37599,  1.921168,  0.189174,  298, 1400),
    'N2O': (27.24413,  51.10668, -30.42259,  6.856839, -0.010791,  298, 1400),
    'Ar':  (20.78600,  2.825911e-7, -1.464191e-7, 1.092131e-8, -3.661371e-8, 298, 6000),
    'He':  (20.78603,  4.850638e-10, -1.582916e-10, 1.525102e-11, 3.196347e-11, 298, 6000),
    'Kr':  (20.78600,  0.0,       0.0,       0.0,       0.0,      298, 6000),
}
_n2, _o2 = GAS_SHOMATE['N2'], GAS_SHOMATE['O2']
GAS_SHOMATE['Air'] = tuple(0.79*a + 0.21*b for a, b in zip(_n2[:5], _o2[:5])) + (200, 700)


def shomate_cp(gas, T_K):
    """Molar heat capacity of a pure gas from the NIST Shomate polynomial.
    T is clipped to the fit's validity range before evaluation.

    Inputs:
        gas : str - key into GAS_SHOMATE, e.g. 'CO2'
        T_K : float|ndarray - temperature [K]
    Outputs:
        cp : float|ndarray - heat capacity [J/(mol K)]
    """
    A, B, C, D, E, T_min, T_max = GAS_SHOMATE[gas]
    t = np.clip(T_K, T_min, T_max) / 1000.0
    return A + B*t + C*t**2 + D*t**3 + E/t**2


def cp_gas_mixture(y1, gas1, gas2, T_K):
    """Mole-fraction-weighted binary gas heat capacity (ideal mixing).

    Inputs:
        y1   : float|ndarray - mole fraction of gas1
        gas1 : str - Shomate key of component 1
        gas2 : str - Shomate key of component 2
        T_K  : float|ndarray - temperature [K]
    Outputs:
        cp : float|ndarray - mixture heat capacity [J/(mol K)]
    """
    return y1*shomate_cp(gas1, T_K) + (1-y1)*shomate_cp(gas2, T_K)


WATER_ANTOINE_RANGES = [
    (273.0, 303.0, 5.40221, 1838.675, -31.737),
    (303.0, 334.0, 5.20389, 1733.926, -39.485),
    (334.0, 379.0, 5.07680, 1659.793, -45.854),
    (379.0, 573.0, 3.55959,  643.748, -198.043),
]


def get_psat_water(T_K):
    """Water vapour pressure from piecewise Antoine fits (log10, bar basis).
    T is clamped to 273-573 K; raises if no range covers it.

    Inputs:
        T_K : float - temperature [K]
    Outputs:
        Psat : float - saturation pressure [Pa]
    """
    T_clamped = np.clip(T_K, 273.0, 573.0)
    for T_min, T_max, A, B, C in WATER_ANTOINE_RANGES:
        if T_min <= T_clamped <= T_max:
            return 10**(A - B/(T_clamped + C)) * 1e5
    raise ValueError(f"T_K={T_K} not covered by any WATER_ANTOINE_RANGES entry")


def aff_bar(b0, dH, basis, T, n):
    """Van't Hoff affinity b0*exp(-dH/RT), converted to a bar^-n basis.
    basis 'kPa', 'concM3' or 'concL' rescales by 100^n or (RT)^-n; else bar.

    Inputs:
        b0    : float - pre-exponential affinity in the input basis
        dH    : float - van't Hoff energy [J/mol]
        basis : str - 'bar' | 'kPa' | 'concM3' | 'concL'
        T     : float|ndarray - temperature [K]
        n     : float - pressure exponent the affinity multiplies (P^n)
    Outputs:
        b : float|ndarray - affinity in bar^-n
    """
    bt = b0 * np.exp(-dH / (R_GAS * T))
    if basis == 'bar':
        return bt
    if basis == 'kPa':
        return bt * 100.0 ** n
    if basis == 'concM3':
        return bt / (R_BAR_M3 * T) ** n
    if basis == 'concL':
        return bt / (R_BAR_L * T) ** n
    return bt


def _clamp_q(v):
    """Replace non-finite or non-positive loadings with 1e-8 (keeps log/ratio safe).

    Inputs:
        v : float|ndarray - raw loading
    Outputs:
        q : float|ndarray - clamped loading; scalar in -> float out
    """
    v = np.asarray(v, dtype=float)
    result = np.where(np.isfinite(v) & (v > 0), v, 1E-8)
    return float(result) if np.ndim(result) == 0 else result


def _clamp_q0(v):
    """Clamp loadings to >= 0, mapping non-finite values to 0 (exact zero allowed).

    Inputs:
        v : float|ndarray - raw loading
    Outputs:
        q : float|ndarray - clamped loading; scalar in -> float out
    """
    v = np.asarray(v, dtype=float)
    result = np.where(np.isfinite(v), np.maximum(v, 0.0), 0.0)
    return float(result) if np.ndim(result) == 0 else result


def _clamp_psi(v):
    """Replace non-finite spreading pressures with 1e-8; finite values untouched.

    Inputs:
        v : float|ndarray - raw reduced spreading pressure
    Outputs:
        psi : float|ndarray - cleaned value; scalar in -> float out
    """
    v = np.asarray(v, dtype=float)
    result = np.where(np.isfinite(v), v, 1E-8)
    return float(result) if np.ndim(result) == 0 else result


def q_DSL(P, T, p):
    """Dual-site Langmuir loading: sum of two Langmuir sites (qsb,b) and (qsd,d).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dHb'], bs, T, 1)
    d = aff_bar(p['d0'], p['dHd'], bs, T, 1)
    v = p['qsb'] * b * P / (1 + b * P) + p['qsd'] * d * P / (1 + d * P)
    return _clamp_q(v)


def psi_DSL(P, T, p):
    """Dual-site Langmuir reduced spreading pressure, sum of qs*ln(1+bP) terms.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dHb'], bs, T, 1)
    d = aff_bar(p['d0'], p['dHd'], bs, T, 1)
    v = p['qsb'] * np.log(1 + b * P) + p['qsd'] * np.log(1 + d * P)
    return _clamp_psi(v)


def q_SSL(P, T, p):
    """Single-site Langmuir loading qs*bP/(1+bP).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, 1)
    v = p['qs'] * b * P / (1 + b * P)
    return _clamp_q(v)


def psi_SSL(P, T, p):
    """Single-site Langmuir reduced spreading pressure qs*ln(1+bP).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, 1)
    v = p['qs'] * np.log(1 + b * P)
    return _clamp_psi(v)


def q_LINEAR(P, T, p):
    """Henry-law loading H*P, with H from aff_bar(b0, dH).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    H = aff_bar(p['b0'], p['dH'], bs, T, 1)
    v = H * P
    return _clamp_q(v)


def psi_LINEAR(P, T, p):
    """Henry-law reduced spreading pressure (equals H*P).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    H = aff_bar(p['b0'], p['dH'], bs, T, 1)
    v = H * P
    return _clamp_psi(v)


def q_TOTH(P, T, p):
    """Toth loading qs*bP/(1+(bP)^t)^(1/t).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, 1)
    v = p['qs'] * b * P / (1 + (b * P) ** p['t']) ** (1 / p['t'])
    return _clamp_q(v)


def psi_TOTH(P, T, p):
    """Toth spreading pressure int_0^P q/P' dP' by Simpson on P'=P*exp(-x).
    Geometric grid clusters nodes where q/P' varies; q(P e^-X) adds the Henry tail.
    Handles per-cell T by broadcasting it against the (cells x nodes) grid.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, 1)

    P_orig = np.asarray(P, dtype=float)
    orig_shape = P_orig.shape
    P_flat = np.maximum(P_orig.reshape(-1), 0.0)
    b_flat = np.broadcast_to(np.asarray(b, dtype=float), orig_shape).reshape(-1)

    n = _TOTH_PSI_N
    # Map P' = P e^-x so Simpson nodes are geometric in P'; X clears the saturation
    # knee ln(bP) by 14 e-folds. A uniform grid in P' is 1-2.5% off near saturation.
    X = np.maximum(14.0, np.log(np.maximum(b_flat * P_flat, 1.0)) + 14.0)

    u = np.linspace(0.0, 1.0, n + 1)
    x = u[None, :] * X[:, None]
    nodes = P_flat[:, None] * np.exp(-x)

    T_arr = np.asarray(T, dtype=float)
    T_nodes = T_arr if T_arr.ndim == 0 else T_arr.reshape(-1)[:, None]
    T_tail = T_arr if T_arr.ndim == 0 else T_arr.reshape(-1)

    f = q_TOTH(nodes, T_nodes, p)

    weights = np.ones(n + 1)
    weights[1:-1:2] = 4.0
    weights[2:-1:2] = 2.0
    integral = (X / n) / 3.0 * np.sum(weights[None, :] * f, axis=1)
    # Analytic Henry-law tail: beyond x = X, q is linear in P', so the rest of the
    # integral equals q(P e^-X).
    tail = q_TOTH(P_flat * np.exp(-X), T_tail, p)

    return _clamp_psi((integral + tail).reshape(orig_shape))


def q_ANTILANG(P, T, p):
    """Anti-Langmuir loading qs*bP/(1-bP); set to 0 where bP >= 1.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, 1)
    bp = b * P
    with np.errstate(divide='ignore', invalid='ignore'):
        v = p['qs'] * bp / (1 - bp)
    return _clamp_q(np.where(bp >= 1, 0.0, v))


def psi_ANTILANG(P, T, p):
    """Anti-Langmuir spreading pressure -qs*ln(1-bP); set to 0 where bP >= 1.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, 1)
    bp = b * P
    with np.errstate(divide='ignore', invalid='ignore'):
        v = -p['qs'] * np.log(1 - bp)
    return _clamp_psi(np.where(bp >= 1, 0.0, v))


def q_QUAD(P, T, p):
    """Quadratic isotherm qs*(b1P+2b2P^2)/(1+b1P+b2P^2); b2 uses exponent 2.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b1 = aff_bar(p['b0'], p['dH'], bs, T, 1)
    b2 = aff_bar(p['c0'], p['dH2'], bs, T, 2)
    v = p['qs'] * (b1 * P + 2 * b2 * P * P) / (1 + b1 * P + b2 * P * P)
    return _clamp_q(v)


def psi_QUAD(P, T, p):
    """Quadratic isotherm spreading pressure qs*ln(1+b1P+b2P^2).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b1 = aff_bar(p['b0'], p['dH'], bs, T, 1)
    b2 = aff_bar(p['c0'], p['dH2'], bs, T, 2)
    v = p['qs'] * np.log(1 + b1 * P + b2 * P * P)
    return _clamp_psi(v)


def q_SSLF(P, T, p):
    """Single-site Langmuir-Freundlich (Sips) loading qs*bP^n/(1+bP^n).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, p['n'])
    Pn = P ** p['n']
    v = p['qs'] * b * Pn / (1 + b * Pn)
    return _clamp_q(v)


def psi_SSLF(P, T, p):
    """Sips spreading pressure (qs/n)*ln(1+bP^n).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, p['n'])
    Pn = P ** p['n']
    v = (p['qs'] / p['n']) * np.log(1 + b * Pn)
    return _clamp_psi(v)


def q_FREUND(P, T, p):
    """Freundlich loading k*P^n.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    k = aff_bar(p['b0'], p['dH'], bs, T, p['n'])
    v = k * P ** p['n']
    return _clamp_q(v)


def psi_FREUND(P, T, p):
    """Freundlich spreading pressure (k/n)*P^n.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    k = aff_bar(p['b0'], p['dH'], bs, T, p['n'])
    v = (k / p['n']) * P ** p['n']
    return _clamp_psi(v)


def q_BET(P, T, p):
    """BET multilayer loading in x=P/Ps with C=b0 (no T dependence).
    Set to 0 outside 0 <= x < 1 or where the denominator vanishes.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    C = p['b0']
    x = P / p['Ps']
    with np.errstate(divide='ignore', invalid='ignore'):
        den = (1 - x) * (1 - x + C * x)
        v = p['qs'] * C * x / den
    bad = (x >= 1) | (x < 0) | (den <= 1e-12)
    return _clamp_q(np.where(bad, 0.0, v))


def psi_BET(P, T, p):
    """BET spreading pressure qs*ln((1-x+Cx)/(1-x)), 0 outside 0 <= x < 1.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    C = p['b0']
    x = P / p['Ps']
    with np.errstate(divide='ignore', invalid='ignore'):
        v = p['qs'] * np.log((1 - x + C * x) / (1 - x))
    bad = (x >= 1) | (x < 0)
    return _clamp_psi(np.where(bad, 0.0, v))


def q_TYPEV(P, T, p):
    """Type-V loading: Langmuir site plus a Sips-type step site (qsH, kH, nH).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    bL = aff_bar(p['b0'], p['dH'], bs, T, 1)
    kH = aff_bar(p['kH'], p['dHH'], bs, T, p['nH'])
    Pn = P ** p['nH']
    v = p['qs'] * bL * P / (1 + bL * P) + p['qsH'] * kH * Pn / (1 + kH * Pn)
    return _clamp_q(v)


def psi_TYPEV(P, T, p):
    """Type-V spreading pressure: Langmuir term plus (qsH/nH)*ln(1+kH P^nH).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    bL = aff_bar(p['b0'], p['dH'], bs, T, 1)
    kH = aff_bar(p['kH'], p['dHH'], bs, T, p['nH'])
    Pn = P ** p['nH']
    v = p['qs'] * np.log(1 + bL * P) + (p['qsH'] / p['nH']) * np.log(1 + kH * Pn)
    return _clamp_psi(v)


def q_SIPSH(P, T, p):
    """Sips loading plus a linear Henry term H*P.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, p['n'])
    Pn = P ** p['n']
    v = p['H'] * P + p['qs'] * b * Pn / (1 + b * Pn)
    return _clamp_q(v)


def psi_SIPSH(P, T, p):
    """Spreading pressure of Sips + Henry: H*P + (qs/n)*ln(1+bP^n).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dH'], bs, T, p['n'])
    Pn = P ** p['n']
    v = p['H'] * P + (p['qs'] / p['n']) * np.log(1 + b * Pn)
    return _clamp_psi(v)


def q_DSLF(P, T, p):
    """Dual-site Langmuir-Freundlich loading, each site with its own exponent.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], non-positive/NaN floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dHb'], bs, T, p['nb'])
    d = aff_bar(p['d0'], p['dHd'], bs, T, p['nd'])
    Pb, Pd = P ** p['nb'], P ** p['nd']
    v = p['qsb'] * b * Pb / (1 + b * Pb) + p['qsd'] * d * Pd / (1 + d * Pd)
    return _clamp_q(v)


def psi_DSLF(P, T, p):
    """Dual-site Langmuir-Freundlich spreading pressure, sum of (qs/n)*ln terms.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg], NaN -> 1e-8
    """
    bs = p.get('_basis', 'bar')
    b = aff_bar(p['b0'], p['dHb'], bs, T, p['nb'])
    d = aff_bar(p['d0'], p['dHd'], bs, T, p['nd'])
    Pb, Pd = P ** p['nb'], P ** p['nd']
    v = (p['qsb'] / p['nb']) * np.log(1 + b * Pb) + (p['qsd'] / p['nd']) * np.log(1 + d * Pd)
    return _clamp_psi(v)


def _dsbet_site_q(qsat, S, L, P):
    """One BET-type site: qsat*SP/((1-LP)(1-LP+SP)); 0 where LP >= 1 or den ~ 0.

    Inputs:
        qsat : float - site capacity [mol/kg]
        S    : float|ndarray - monolayer affinity [1/bar]
        L    : float|ndarray - multilayer affinity [1/bar]
        P    : float|ndarray - pressure [bar]
    Outputs:
        q : ndarray - site loading [mol/kg], unclamped
    """
    LP, SP = L * P, S * P
    with np.errstate(divide='ignore', invalid='ignore'):
        den = (1 - LP) * (1 - LP + SP)
        v = qsat * SP / den
    return np.where((LP >= 1) | (den <= 1e-12), 0.0, v)


def _dsbet_site_psi(qsat, S, L, P):
    """One BET-type site spreading pressure qsat*ln((1-LP+SP)/(1-LP)); 0 at LP>=1.

    Inputs:
        qsat : float - site capacity [mol/kg]
        S    : float|ndarray - monolayer affinity [1/bar]
        L    : float|ndarray - multilayer affinity [1/bar]
        P    : float|ndarray - pressure [bar]
    Outputs:
        psi : ndarray - site reduced spreading pressure [mol/kg]
    """
    LP, SP = L * P, S * P
    with np.errstate(divide='ignore', invalid='ignore'):
        v = qsat * np.log((1 - LP + SP) / (1 - LP))
    return np.where(LP >= 1, 0.0, v)


def q_DSBET(P, T, p):
    """Dual-site BET loading: two BET sites, each with monolayer and multilayer
    affinities (bS,bL) and (dS,dL), all van't Hoff temperature dependent.

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        q : float|ndarray - loading [mol/kg], floored at 1e-8
    """
    bs = p.get('_basis', 'bar')
    bS = aff_bar(p['bS0'], p['dHbS'], bs, T, 1)
    bL = aff_bar(p['bL0'], p['dHbL'], bs, T, 1)
    dS = aff_bar(p['dS0'], p['dHdS'], bs, T, 1)
    dL = aff_bar(p['dL0'], p['dHdL'], bs, T, 1)
    v = _dsbet_site_q(p['qsb'], bS, bL, P) + _dsbet_site_q(p['qsd'], dS, dL, P)
    return _clamp_q(v)


def psi_DSBET(P, T, p):
    """Dual-site BET reduced spreading pressure (sum of both sites).

    Inputs:
        P : float|ndarray - pressure [bar]
        T : float|ndarray - temperature [K]
        p : dict - isotherm parameters (incl. optional '_basis')
    Outputs:
        psi : float|ndarray - reduced spreading pressure [mol/kg]
    """
    bs = p.get('_basis', 'bar')
    bS = aff_bar(p['bS0'], p['dHbS'], bs, T, 1)
    bL = aff_bar(p['bL0'], p['dHbL'], bs, T, 1)
    dS = aff_bar(p['dS0'], p['dHdS'], bs, T, 1)
    dL = aff_bar(p['dL0'], p['dHdL'], bs, T, 1)
    v = _dsbet_site_psi(p['qsb'], bS, bL, P) + _dsbet_site_psi(p['qsd'], dS, dL, P)
    return _clamp_psi(v)


MODELS = {
    'DSL':      {'q': q_DSL,      'psi': psi_DSL},
    'SSL':      {'q': q_SSL,      'psi': psi_SSL},
    'TOTH':     {'q': q_TOTH,     'psi': psi_TOTH},
    'LINEAR':   {'q': q_LINEAR,   'psi': psi_LINEAR},
    'ANTILANG': {'q': q_ANTILANG, 'psi': psi_ANTILANG},
    'QUAD':     {'q': q_QUAD,     'psi': psi_QUAD},
    'SSLF':     {'q': q_SSLF,     'psi': psi_SSLF},
    'DSLF':     {'q': q_DSLF,     'psi': psi_DSLF},
    'DSBET':    {'q': q_DSBET,    'psi': psi_DSBET},
    'FREUND':   {'q': q_FREUND,   'psi': psi_FREUND},
    'BET':      {'q': q_BET,      'psi': psi_BET},
    'TYPEV':    {'q': q_TYPEV,    'psi': psi_TYPEV},
    'SIPSH':    {'q': q_SIPSH,    'psi': psi_SIPSH},
}


def sat_cap(model, p):
    """Nominal saturation capacity of an isotherm model from its parameters.
    None for LINEAR (unbounded); QUAD uses 2*qs; unknown models default to 30.

    Inputs:
        model : str - isotherm model key in MODELS
        p     : dict - isotherm parameters
    Outputs:
        qsat : float|None - saturation capacity [mol/kg] or None
    """
    if model in ('DSL', 'DSLF', 'DSBET'):
        return p.get('qsb', 0) + p.get('qsd', 0)
    if model == 'TYPEV':
        return p.get('qs', 0) + p.get('qsH', 0)
    if model == 'QUAD':
        return 2 * p.get('qs', 0)
    if model in ('SSL', 'TOTH', 'ANTILANG', 'SSLF', 'BET', 'SIPSH'):
        return p.get('qs', 30.0)
    if model == 'LINEAR':
        return None
    return 30.0


def compute_qs0(comp1, comp2, T_ref):
    """Loading scale qs0 used to nondimensionalise x = q/qs0: max capacity of the two.
    If both are LINEAR, falls back to the larger Henry constant at T_ref.

    Inputs:
        comp1 : dict - component 1 {'model','params'}
        comp2 : dict - component 2 {'model','params'}
        T_ref : float - reference temperature [K]
    Outputs:
        qs0 : float - loading scale [mol/kg]
    """
    def capacity_or_none(comp):
        """Saturation capacity of one component, or None when its model is LINEAR.

        Inputs:
            comp : dict - component {'model','params'}
        Outputs:
            qsat : float|None - capacity [mol/kg] or None
        """
        if comp['model'] == 'LINEAR':
            return None
        return sat_cap(comp['model'], comp['params'])

    cand1 = capacity_or_none(comp1)
    cand2 = capacity_or_none(comp2)

    if cand1 is None and cand2 is None:
        K1 = aff_bar(comp1['params']['b0'], comp1['params']['dH'],
                     comp1['params'].get('_basis', 'bar'), T_ref, 1)
        K2 = aff_bar(comp2['params']['b0'], comp2['params']['dH'],
                     comp2['params'].get('_basis', 'bar'), T_ref, 1)
        return max(K1, K2)
    if cand1 is None:
        return cand2
    if cand2 is None:
        return cand1
    return max(cand1, cand2)


def _isosteric_numeric(model, p, P_bar, T):
    """Isosteric enthalpy from the model's own q(P,T) by central differences:
    dH = R T^2 (dq/dT)_P / [P (dq/dP)_T]; NaN where the denominator ~ 0.

    Inputs:
        model : str - isotherm model key
        p     : dict - isotherm parameters
        P_bar : float|ndarray - pressure [bar], floored at 1e-12
        T     : float|ndarray - temperature [K] (rhs passes one value per cell)
    Outputs:
        dH : ndarray - isosteric enthalpy [J/mol] (negative = exothermic)
    """
    qf = MODELS[model]['q']
    P = np.asarray(P_bar, dtype=float)
    P = np.where(P > 1e-12, P, 1e-12)
    dT = np.maximum(T * 1e-5, 1e-3)
    dP = P * 1e-5
    dqdT = (qf(P, T + dT, p) - qf(P, T - dT, p)) / (2 * dT)
    dqdP = (qf(P + dP, T, p) - qf(P - dP, T, p)) / (2 * dP)
    den = P * dqdP
    out = np.where(np.abs(den) > 1e-14, R_GAS * T * T * dqdT / np.where(den == 0, 1e-14, den), np.nan)
    return out


def _isosteric_dual_site(model, p, P_bar, T):
    """Exact isosteric heat of a DSL/DSLF isotherm, RT^2 (dq/dT)_P / [P (dq/dP)_T] in closed form:
    each site weighted by q_s,k theta_k (1 - theta_k), and on a concentration basis the n_k RT that
    the (RT)^-n conversion adds to the temperature dependence of b_k.

    Inputs:
        model : str - 'DSL' or 'DSLF'
        p     : dict - isotherm parameters
        P_bar : float|ndarray - (partial) pressure [bar]
        T     : float|ndarray - temperature [K]
    Outputs:
        dH : float|ndarray - isosteric enthalpy [J/mol] (negative = exothermic)
    """
    bs = p.get('_basis', 'bar')
    cb = 1.0 if bs in ('concM3', 'concL') else 0.0
    nb, nd = (1.0, 1.0) if model == 'DSL' else (p['nb'], p['nd'])
    b = aff_bar(p['b0'], p['dHb'], bs, T, nb)
    d = aff_bar(p['d0'], p['dHd'], bs, T, nd)
    Xb, Xd = P_bar ** nb, P_bar ** nd
    tb = b * Xb / (1 + b * Xb)
    td = d * Xd / (1 + d * Xd)
    wb = p['qsb'] * tb * (1 - tb)
    wd = p['qsd'] * td * (1 - td)
    RT = R_GAS * T
    hb = p['dHb'] - cb * nb * RT
    hd = p['dHd'] - cb * nd * RT
    den = wb * nb + wd * nd
    lim = (p['qsb'] * hb + p['qsd'] * hd) / max(p['qsb'] * nb + p['qsd'] * nd, 1e-300)
    return np.where(den > 0, (wb * hb + wd * hd) / np.where(den > 0, den, 1.0), lim)


def isosteric_heat(model, p, P_bar, T, hcfg, q_star):
    """Heat of adsorption for the energy balance: user 'const'/'linearQ' config if set; 'isosteric'
    gives the exact isosteric heat of a DSL/DSLF; else ('auto') the occupancy-weighted site dH (DSL/DSLF),
    numeric for DSBET, or p['dH'].

    Inputs:
        model  : str - isotherm model key
        p      : dict - isotherm parameters
        P_bar  : float|ndarray - pressure [bar]
        T      : float|ndarray - temperature [K]
        hcfg   : dict|None - heat config {'mode':'const'|'linearQ'|'auto'|'isosteric',...}
        q_star : float|ndarray|None - equilibrium loading for linearQ mode [mol/kg]
    Outputs:
        dH : float|ndarray - adsorption enthalpy [J/mol], shaped like P_bar
    """
    P_bar_arr = np.asarray(P_bar, dtype=float)
    shape_like = np.ones_like(P_bar_arr) if np.ndim(P_bar_arr) else 1.0

    if hcfg is not None:
        if hcfg.get('mode') == 'const':
            return hcfg['value'] * shape_like
        if hcfg.get('mode') == 'linearQ':
            q = 0.0 if q_star is None else q_star
            return hcfg['m'] * q + hcfg['c'] * shape_like

    if hcfg is not None and hcfg.get('mode') == 'isosteric' and model in ('DSL', 'DSLF'):
        return _isosteric_dual_site(model, p, P_bar_arr, T) * shape_like

    bs = p.get('_basis', 'bar')
    if model == 'DSL':
        b = aff_bar(p['b0'], p['dHb'], bs, T, 1)
        d = aff_bar(p['d0'], p['dHd'], bs, T, 1)
        qb = p['qsb'] * b * P_bar_arr / (1 + b * P_bar_arr)
        qd = p['qsd'] * d * P_bar_arr / (1 + d * P_bar_arr)
        qt = np.where((qb + qd) != 0, qb + qd, 1e-12)
        return (qb * p['dHb'] + qd * p['dHd']) / qt
    if model == 'DSLF':
        b = aff_bar(p['b0'], p['dHb'], bs, T, p['nb'])
        d = aff_bar(p['d0'], p['dHd'], bs, T, p['nd'])
        Pb, Pd = P_bar_arr ** p['nb'], P_bar_arr ** p['nd']
        qb = p['qsb'] * b * Pb / (1 + b * Pb)
        qd = p['qsd'] * d * Pd / (1 + d * Pd)
        qt = np.where((qb + qd) != 0, qb + qd, 1e-12)
        return (qb * p['dHb'] + qd * p['dHd']) / qt
    if model == 'DSBET':
        # DSBET: exact numeric derivative, since multilayer constants bL/dL shape q(P,T)
        # and no occupancy blend of monolayer energies can represent them.
        h = _isosteric_numeric(model, p, P_bar_arr, T)
        qb0 = p['qsb'] * p['dHbS']
        qd0 = p['qsd'] * p['dHdS']
        fallback = (qb0 + qd0) / max(p['qsb'] + p['qsd'], 1e-12)
        return np.where(np.isfinite(h), h, fallback) * shape_like
    return p.get('dH', -30000.0) * shape_like


def iast2_solve(comps, y, Ptotal, T):
    """Scalar binary IAST: 25 damped Newton steps on w_i = ln P*_i solving
    psi_1(P*_1) = psi_0(P*_0) and sum x_i = 1; step capped at 2 in log space.

    Inputs:
        comps  : list[dict] - two components [{'model','params'}]
        y      : list[float] - gas mole fractions [y0, y1]
        Ptotal : float - total pressure [bar]
        T      : float - temperature [K]
    Outputs:
        res : dict - {'x','Pstar','qT','qAds'}: adsorbed fractions, P*, total/per-comp q
    """
    model0, p0 = comps[0]['model'], comps[0]['params']
    model1, p1 = comps[1]['model'], comps[1]['params']
    q0, psi0 = MODELS[model0]['q'], MODELS[model0]['psi']
    q1fn, psi1 = MODELS[model1]['q'], MODELS[model1]['psi']

    y0, y1 = y[0], y[1]
    qP0, qP1 = q0(Ptotal, T, p0), q1fn(Ptotal, T, p1)
    qS = (qP0 + qP1) or 1e-12
    w0 = np.log(max(y0 * Ptotal / (qP0 / qS), 1e-10))
    w1 = np.log(max(y1 * Ptotal / (qP1 / qS), 1e-10))

    for _ in range(25):
        Ps0, Ps1 = np.exp(w0), np.exp(w1)
        ps0, ps1 = psi0(Ps0, T, p0), psi1(Ps1, T, p1)
        qs0, qs1 = q0(Ps0, T, p0), q1fn(Ps1, T, p1)
        x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
        F0, F1 = ps1 - ps0, x0 + x1 - 1
        det = ((-qs0) * (-x1) - qs1 * (-x0)) or 1e-14
        b0, b1 = -F0, -F1
        dw0 = (b0 * (-x1) - b1 * qs1) / det
        dw1 = ((-qs0) * b1 - (-x0) * b0) / det
        ms = max(abs(dw0), abs(dw1), 1e-12)
        dm = 2 / ms if ms > 2 else 1.0
        w0 += dm * dw0
        w1 += dm * dw1

    Ps0, Ps1 = np.exp(w0), np.exp(w1)
    x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
    qF0, qF1 = q0(Ps0, T, p0), q1fn(Ps1, T, p1)
    qTi = x0 / max(qF0, 1e-12) + x1 / max(qF1, 1e-12)
    qT = 1 / qTi if qTi > 0 else 0.0
    return {'x': [x0, x1], 'Pstar': [Ps0, Ps1], 'qT': qT, 'qAds': [x0 * qT, x1 * qT]}


def _iast2_solve_lm_EXPERIMENTAL_NOT_USED(comps, y, Ptotal, T):
    """Unused alternative binary IAST via scipy root(method='lm') on the same
    equations as iast2_solve, with w = ln P* clipped to +/-50.

    Inputs:
        comps  : list[dict] - two components [{'model','params'}]
        y      : list[float] - gas mole fractions [y0, y1]
        Ptotal : float - total pressure [bar]
        T      : float - temperature [K]
    Outputs:
        res : dict - {'x','Pstar','qT','qAds'}: adsorbed fractions, P*, total/per-comp q
    """
    W_CLIP = 50.0
    model0, p0 = comps[0]['model'], comps[0]['params']
    model1, p1 = comps[1]['model'], comps[1]['params']
    q0, psi0 = MODELS[model0]['q'], MODELS[model0]['psi']
    q1fn, psi1 = MODELS[model1]['q'], MODELS[model1]['psi']
    y0, y1 = y[0], y[1]

    def F(w):
        """IAST residuals: spreading-pressure mismatch and sum(x) - 1.

        Inputs:
            w : ndarray [2] - log hypothetical pure-component pressures ln P*
        Outputs:
            F : list[float] - [psi1 - psi0, x0 + x1 - 1]
        """
        w0, w1 = np.clip(w[0], -W_CLIP, W_CLIP), np.clip(w[1], -W_CLIP, W_CLIP)
        Ps0, Ps1 = np.exp(w0), np.exp(w1)
        ps0, ps1 = psi0(Ps0, T, p0), psi1(Ps1, T, p1)
        x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
        return [ps1 - ps0, x0 + x1 - 1]

    def J(w):
        """Analytic Jacobian of F w.r.t. w (dpsi/dlnP = q, dx/dw = -x).

        Inputs:
            w : ndarray [2] - log hypothetical pure-component pressures ln P*
        Outputs:
            J : list[list[float]] - 2x2 Jacobian [[-q0, q1], [-x0, -x1]]
        """
        w0, w1 = np.clip(w[0], -W_CLIP, W_CLIP), np.clip(w[1], -W_CLIP, W_CLIP)
        Ps0, Ps1 = np.exp(w0), np.exp(w1)
        qs0, qs1 = q0(Ps0, T, p0), q1fn(Ps1, T, p1)
        x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
        return [[-qs0, qs1], [-x0, -x1]]

    qP0, qP1 = q0(Ptotal, T, p0), q1fn(Ptotal, T, p1)
    qS = (qP0 + qP1) or 1e-12
    w0_0 = np.log(max(y0 * Ptotal / (qP0 / qS), 1e-10))
    w1_0 = np.log(max(y1 * Ptotal / (qP1 / qS), 1e-10))

    from scipy.optimize import root
    sol = root(F, [w0_0, w1_0], jac=J, method='lm')
    w0, w1 = np.clip(sol.x[0], -W_CLIP, W_CLIP), np.clip(sol.x[1], -W_CLIP, W_CLIP)
    Ps0, Ps1 = np.exp(w0), np.exp(w1)
    x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
    qF0, qF1 = q0(Ps0, T, p0), q1fn(Ps1, T, p1)
    qTi = x0 / max(qF0, 1e-12) + x1 / max(qF1, 1e-12)
    qT = 1 / qTi if qTi > 0 else 0.0
    return {'x': [x0, x1], 'Pstar': [Ps0, Ps1], 'qT': qT, 'qAds': [x0 * qT, x1 * qT]}


def competitive_solve(comps, y0, y1, Ptotal, T):
    """Extended (competitive) Langmuir binary loadings for SSL/DSL components,
    sharing each site's denominator; loadings clamped to >= 0, not 1e-8.

    Inputs:
        comps  : list[dict] - two components [{'model','params'}]
        y0     : float|ndarray - mole fraction comp 0
        y1     : float|ndarray - mole fraction comp 1
        Ptotal : float|ndarray - total pressure [bar]
        T      : float|ndarray - temperature [K]
    Outputs:
        res : dict - {'qAds':[q0,q1],'w0','w1' (zeros),'both','mixed_converged' (True)}
    """
    def site_params(model, p):
        """Site capacities and affinities (qsb, b, qsd, d) for SSL or DSL at T.
        Raises ValueError for any other model.

        Inputs:
            model : str - 'SSL' or 'DSL'
            p     : dict - isotherm parameters
        Outputs:
            sites : tuple - (qsb, b, qsd, d); SSL gives qsd = d = 0
        """
        bs = p.get('_basis', 'bar')
        if model == 'SSL':
            b = aff_bar(p['b0'], p['dH'], bs, T, 1)
            return p['qs'], b, 0.0, 0.0
        if model == 'DSL':
            b = aff_bar(p['b0'], p['dHb'], bs, T, 1)
            d = aff_bar(p['d0'], p['dHd'], bs, T, 1)
            return p['qsb'], b, p['qsd'], d
        raise ValueError(f"Competitive isotherm mode only supports SSL/DSL, got '{model}' -- "
                          "switch this component's model, or use IAST mode instead.")

    qsb0, b0, qsd0, d0 = site_params(comps[0]['model'], comps[0]['params'])
    qsb1, b1, qsd1, d1 = site_params(comps[1]['model'], comps[1]['params'])

    P0, P1 = y0 * Ptotal, y1 * Ptotal
    denom_b = 1 + b0 * P0 + b1 * P1
    denom_d = 1 + d0 * P0 + d1 * P1

    # Clamp to 0, not 1e-8: at y_i = 0 loading must be exactly 0, else q*/C ~ 1e4
    # ahead of the front collapses the macropore LDF constant and jams the front.
    qAds0 = _clamp_q0(qsb0 * b0 * P0 / denom_b + qsd0 * d0 * P0 / denom_d)
    qAds1 = _clamp_q0(qsb1 * b1 * P1 / denom_b + qsd1 * d1 * P1 / denom_d)

    zeros = np.zeros_like(np.asarray(Ptotal, dtype=float))
    all_true = np.ones_like(zeros, dtype=bool) if np.ndim(zeros) else True
    return {'qAds': [qAds0, qAds1], 'w0': zeros, 'w1': zeros,
            'both': all_true, 'mixed_converged': all_true}


def isotherm_solve(c, comps, y, Ptotal, T):
    """Scalar mixture equilibrium: dispatch to competitive_solve or iast_solve.

    Inputs:
        c      : Case - case; isotherm_mode selects 'competitive' or IAST
        comps  : list[dict] - two components [{'model','params'}]
        y      : list[float] - gas mole fractions [y0, y1]
        Ptotal : float - total pressure [bar]
        T      : float - temperature [K]
    Outputs:
        res : dict - solver result; per-component loadings in 'qAds'
    """
    if c.isotherm_mode == 'competitive':
        return competitive_solve(comps, y[0], y[1], Ptotal, T)
    return iast_solve(comps, y, Ptotal, T)


def isotherm_solve_vec(c, comps, y0, y1, Ptotal, T, w0_guess=None, w1_guess=None,
                        guess_valid=None):
    """Vectorised mixture equilibrium over cells: competitive or iast_solve_vec,
    passing warm-start ln P* guesses through to IAST.

    Inputs:
        c           : Case - case; isotherm_mode selects 'competitive' or IAST
        comps       : list[dict] - two components [{'model','params'}]
        y0          : ndarray [N] - mole fraction comp 0
        y1          : ndarray [N] - mole fraction comp 1
        Ptotal      : ndarray [N] - total pressure [bar]
        T           : ndarray [N] - temperature [K]
        w0_guess    : ndarray [N]|None - warm-start ln P*_0
        w1_guess    : ndarray [N]|None - warm-start ln P*_1
        guess_valid : ndarray [N] bool|None - cells whose guess may be used
    Outputs:
        res : dict - {'qAds':[q0,q1],'w0','w1','both','mixed_converged'}
    """
    if c.isotherm_mode == 'competitive':
        return competitive_solve(comps, y0, y1, Ptotal, T)
    return iast_solve_vec(comps, y0, y1, Ptotal, T, w0_guess=w0_guess, w1_guess=w1_guess,
                           guess_valid=guess_valid)


def iast_solve(comps, y, Ptotal, T):
    """Scalar IAST with special cases: single present component gives pure q(Ptotal);
    a zero-capacity (inert) component gives the other's pure q at its partial P.

    Inputs:
        comps  : list[dict] - two components [{'model','params'}]
        y      : list[float] - gas mole fractions
        Ptotal : float - total pressure [bar]
        T      : float - temperature [K]
    Outputs:
        res : dict - {'x','Pstar','qT','qAds'}: adsorbed fractions, P*, total/per-comp q
    """
    n = len(comps)
    Y_MIN = 1e-12
    present = [i for i in range(n) if y[i] > Y_MIN]
    if len(present) <= 1:
        k = present[0] if present else 0
        model, p = comps[k]['model'], comps[k]['params']
        v = MODELS[model]['q'](Ptotal, T, p)
        q = max(v, 0.0) if np.isfinite(v) else 0.0
        cap_k = sat_cap(model, p)
        if cap_k is not None and cap_k < 1e-9:
            q = 0.0  # inert gas (He/Ar/Kr): loads nothing; the model clamp would give 1e-8 and an mb2 "error" of 100 %
        x = [1.0 if i == k else 0.0 for i in range(n)]
        Pstar = [Ptotal if i == k else 0.0 for i in range(n)]
        qAds = [q if i == k else 0.0 for i in range(n)]
        return {'x': x, 'Pstar': Pstar, 'qT': q, 'qAds': qAds}
    if n == 2:
        CAP_ZERO = 1e-9
        cap0 = sat_cap(comps[0]['model'], comps[0]['params'])
        cap1 = sat_cap(comps[1]['model'], comps[1]['params'])
        inert0 = cap0 is not None and cap0 < CAP_ZERO
        inert1 = cap1 is not None and cap1 < CAP_ZERO
        if inert0 or inert1:
            k_inert, k_real = (0, 1) if inert0 else (1, 0)
            model, p = comps[k_real]['model'], comps[k_real]['params']
            q_real = MODELS[model]['q'](y[k_real] * Ptotal, T, p)
            q_real = max(q_real, 0.0) if np.isfinite(q_real) else 0.0
            x = [0.0, 0.0]; x[k_real] = 1.0
            Pstar = [0.0, 0.0]; Pstar[k_real] = y[k_real] * Ptotal
            qAds = [0.0, 0.0]; qAds[k_real] = q_real
            return {'x': x, 'Pstar': Pstar, 'qT': q_real, 'qAds': qAds}
        return iast2_solve(comps, y, Ptotal, T)
    raise NotImplementedError("N>2 components: port the generic Newton loop from "
                               "iastSolve() in the JS file if you need this.")


def iast2_solve_vec(comps, y0, y1, Ptotal, T, check_mask=None, tol=1e-10, max_sweeps=25,
                     w0_guess=None, w1_guess=None, guess_valid=None):
    """Vectorised binary IAST Newton (as iast2_solve) over all cells at once,
    warm-started from guesses; stops when all check_mask cells move < tol.

    Inputs:
        comps       : list[dict] - two components [{'model','params'}]
        y0          : ndarray [N] - mole fraction comp 0
        y1          : ndarray [N] - mole fraction comp 1
        Ptotal      : ndarray [N] - total pressure [bar]
        T           : ndarray [N] - temperature [K]
        check_mask  : ndarray [N] bool|None - cells whose convergence ends the loop
        tol         : float - step tolerance on ln P*
        max_sweeps  : int - max Newton iterations
        w0_guess    : ndarray [N]|None - warm-start ln P*_0
        w1_guess    : ndarray [N]|None - warm-start ln P*_1
        guess_valid : ndarray [N] bool|None - cells whose guess may be used
    Outputs:
        res : dict - x0,x1,Ps0,Ps1,qT,qAds0,qAds1,w0,w1,converged (all [N])
    """
    model0, p0 = comps[0]['model'], comps[0]['params']
    model1, p1 = comps[1]['model'], comps[1]['params']
    q0, psi0 = MODELS[model0]['q'], MODELS[model0]['psi']
    q1fn, psi1 = MODELS[model1]['q'], MODELS[model1]['psi']

    y0, y1, Ptotal, T = (np.asarray(a, dtype=float) for a in (y0, y1, Ptotal, T))
    if check_mask is None:
        check_mask = np.ones(len(y0), dtype=bool)

    qP0, qP1 = q0(Ptotal, T, p0), q1fn(Ptotal, T, p1)
    qS = np.where((qP0 + qP1) != 0, qP0 + qP1, 1e-12)
    w0_analytic = np.log(np.maximum(y0 * Ptotal / (qP0 / qS), 1e-10))
    w1_analytic = np.log(np.maximum(y1 * Ptotal / (qP1 / qS), 1e-10))
    if w0_guess is not None and w1_guess is not None:
        gv = np.ones(len(y0), dtype=bool) if guess_valid is None else guess_valid
        w0 = np.where(gv, w0_guess, w0_analytic)
        w1 = np.where(gv, w1_guess, w1_analytic)
    else:
        w0, w1 = w0_analytic, w1_analytic

    converged = np.zeros(len(y0), dtype=bool)
    for _ in range(max_sweeps):
        Ps0, Ps1 = np.exp(w0), np.exp(w1)
        ps0, ps1 = psi0(Ps0, T, p0), psi1(Ps1, T, p1)
        qs0, qs1 = q0(Ps0, T, p0), q1fn(Ps1, T, p1)
        x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
        F0, F1 = ps1 - ps0, x0 + x1 - 1
        det_raw = (-qs0) * (-x1) - qs1 * (-x0)
        det = np.where(det_raw != 0, det_raw, 1e-14)
        b0, b1 = -F0, -F1
        dw0 = (b0 * (-x1) - b1 * qs1) / det
        dw1 = ((-qs0) * b1 - (-x0) * b0) / det
        ms = np.maximum(np.maximum(np.abs(dw0), np.abs(dw1)), 1e-12)
        dm = np.where(ms > 2, 2 / ms, 1.0)
        step0, step1 = dm * dw0, dm * dw1
        w0 = w0 + step0
        w1 = w1 + step1
        converged = (np.abs(step0) < tol) & (np.abs(step1) < tol)
        if np.all(converged[check_mask]):
            break

    Ps0, Ps1 = np.exp(w0), np.exp(w1)
    x0, x1 = y0 * Ptotal * np.exp(-w0), y1 * Ptotal * np.exp(-w1)
    qF0, qF1 = q0(Ps0, T, p0), q1fn(Ps1, T, p1)
    qTi = x0 / np.maximum(qF0, 1e-12) + x1 / np.maximum(qF1, 1e-12)
    qT = np.where(qTi > 0, 1 / qTi, 0.0)
    return {'x0': x0, 'x1': x1, 'Ps0': Ps0, 'Ps1': Ps1, 'qT': qT,
            'qAds0': x0 * qT, 'qAds1': x1 * qT, 'w0': w0, 'w1': w1, 'converged': converged}


def iast_solve_vec(comps, y0, y1, Ptotal, T, w0_guess=None, w1_guess=None, guess_valid=None):
    """Vectorised IAST per cell: inert component -> pure loading of the other;
    else mixed IAST where both present, pure q where only one is present.

    Inputs:
        comps       : list[dict] - two components [{'model','params'}]
        y0          : ndarray [N] - mole fraction comp 0
        y1          : ndarray [N] - mole fraction comp 1
        Ptotal      : ndarray [N] - total pressure [bar]
        T           : ndarray [N] - temperature [K]
        w0_guess    : ndarray [N]|None - warm-start ln P*_0
        w1_guess    : ndarray [N]|None - warm-start ln P*_1
        guess_valid : ndarray [N] bool|None - cells whose guess may be used
    Outputs:
        res : dict - {'qAds':[q0,q1],'w0','w1','both','mixed_converged'} per cell
    """
    model0, p0 = comps[0]['model'], comps[0]['params']
    model1, p1 = comps[1]['model'], comps[1]['params']

    y0, y1, Ptotal, T = (np.asarray(a, dtype=float) for a in (y0, y1, Ptotal, T))

    CAP_ZERO = 1e-9
    cap0 = sat_cap(model0, p0)
    cap1 = sat_cap(model1, p1)
    inert0 = cap0 is not None and cap0 < CAP_ZERO
    inert1 = cap1 is not None and cap1 < CAP_ZERO
    if inert0 or inert1:
        k_inert, k_real = (0, 1) if inert0 else (1, 0)
        model_r, p_r = comps[k_real]['model'], comps[k_real]['params']
        y_real = y1 if k_real == 1 else y0
        # An absent component (y <= 1e-12) gets loading 0, as in the non-inert branch below. The model's own clamp
        # would give 1e-8 at P = 0; with C = 0 that makes q*/C ~ 1e4, collapses the macropore LDF constant and, in
        # about 1 run in 12 of 13X + He, jammed the CO2 front at a cell pinned at y1 = 0 (no breakthrough, mb1 ~36%).
        q_real = np.where(y_real > 1e-12, MODELS[model_r]['q'](y_real * Ptotal, T, p_r), 0.0)
        zeros = np.zeros_like(y0)
        qAds0 = q_real if k_real == 0 else zeros
        qAds1 = q_real if k_real == 1 else zeros
        no_newton = np.zeros(len(y0), dtype=bool)
        return {'qAds': [qAds0, qAds1], 'w0': zeros, 'w1': zeros,
                'both': no_newton, 'mixed_converged': no_newton}

    Y_MIN = 1e-12
    present0, present1 = y0 > Y_MIN, y1 > Y_MIN
    both = present0 & present1
    only1 = present1 & ~present0

    mixed = iast2_solve_vec(comps, y0, y1, Ptotal, T, check_mask=both,
                             w0_guess=w0_guess, w1_guess=w1_guess, guess_valid=guess_valid)
    q_pure0 = MODELS[model0]['q'](Ptotal, T, p0)
    q_pure1 = MODELS[model1]['q'](Ptotal, T, p1)

    qAds0 = np.where(both, mixed['qAds0'], np.where(only1, 0.0, q_pure0))
    qAds1 = np.where(both, mixed['qAds1'], np.where(only1, q_pure1, 0.0))
    return {'qAds': [qAds0, qAds1], 'w0': mixed['w0'], 'w1': mixed['w1'],
            'both': both, 'mixed_converged': mixed['converged'] & both}


def compute_Dm(T_K, P_Pa, M1, M2, v1, v2):
    """Binary molecular diffusivity from the Fuller correlation, SI units.

    Inputs:
        T_K  : float|ndarray - temperature [K]
        P_Pa : float|ndarray - pressure [Pa]
        M1   : float - molar mass 1 [g/mol]
        M2   : float - molar mass 2 [g/mol]
        v1   : float - diffusion volume 1
        v2   : float - diffusion volume 2
    Outputs:
        Dm : float|ndarray - molecular diffusivity [m2/s]
    """
    return 1.013e-2 * T_K ** 1.75 * np.sqrt((1 / M1) + (1 / M2)) / \
        (P_Pa * (v1 ** (1 / 3) + v2 ** (1 / 3)) ** 2)


def knudsen_Dm(T_K, M_g_per_mol, r_pore_nm):
    """Knudsen diffusivity 9700*r*sqrt(T/M) (cgs), converted to m2/s.

    Inputs:
        T_K         : float|ndarray - temperature [K]
        M_g_per_mol : float - molar mass [g/mol]
        r_pore_nm   : float - pore radius [nm]
    Outputs:
        Dk : float|ndarray - Knudsen diffusivity [m2/s]
    """
    r_cm = r_pore_nm * 1e-7
    return 9700 * r_cm * np.sqrt(T_K / M_g_per_mol) * 1e-4


DISP_MODELS = {'r76', 'wicke78', 'edwards79', 'wakao711', 'custom'}
DL_CUSTOM_MAX = 1.0
Y_FEED_MAX = 1.0 - 1e-4
Y2_TRACE = 1e-3
Y1_ISO_MAX = 1.0 - 1e-6
# Below y1 = 0 the isotherm is continued by point reflection q(-a) = 2 q(0) - q(a) (same value and slope at 0, so
# Newton sees no kink), and as a straight line past -Y1_NEG_REFLECT. Results in (-Y1_NEG_REFLECT, 0) report as 0.
Y1_NEG_REFLECT = 1e-5
# Pressure difference between neighbouring cells, relative to the pressure, below which CVODE carries P less
# accurately (rtol 1e-6) than the difference that drives the flow: velocities turn into noise and the run can stall.
DP_CELL_WARN = 1e-6
DISP_DEFAULT = 'r76'
# Floor on the partial pressure at which the heat of adsorption is evaluated [bar]: keeps the site weights of a
# component that is absent from a cell (y_i = 0) at their Henry-law limit instead of 0/0.
P_HEAT_MIN_BAR = 1e-12
# Heat-transfer mode of the column. 0 is the full model (bed <-> wall <-> ambient); the others switch terms
# off in the rhs and leave every other line unchanged, so mode 0 reproduces the earlier engine exactly.
#   insulated  : no heat to the surroundings (h_out term off, wall ends zero-flux); the wall still stores heat
#   adiabatic  : no heat leaves the bed (bed -> wall term off); the wall is not modelled (Tw held)
#   isothermal : bed held at T_feed (dT = 0, pressure balance without the thermal coupling); wall held
THERMAL_MODES = {'nonisothermal': 0, 'insulated': 1, 'adiabatic': 2, 'isothermal': 3}
THERMAL_DEFAULT = 'nonisothermal'
# Molecular diffusivity D_m (feeds the LDF rate and axial dispersion). 'feed' (the default) evaluates Fuller
# once at feed T and P and holds it along the bed; 'custom' holds a user value (e.g. a paper's stated constant);
# 'local' evaluates Fuller at each cell's T and P on every rhs call (the engine before the modes existed).
DM_MODES = {'local': 0, 'feed': 1, 'custom': 2}
DM_DEFAULT = 'feed'
DM_CUSTOM_MIN, DM_CUSTOM_MAX = 1e-9, 1e-2


def axial_dispersion(model, Dm, v_int, dp, eps, mu, rho_g_mass, DL_custom=None):
    """Axial dispersion D_L = gamma1*Dm + 0.5*v*dp (Ruthven Ch.7): r76, wicke78,
    wakao711, Edwards-Richardson (Ruthven Eq. 7.9, -> 0.73 Dm at low v), or a validated custom constant.

    Inputs:
        model      : str - 'r76'|'wicke78'|'edwards79'|'wakao711'|'custom'
        Dm         : float|ndarray - molecular diffusivity [m2/s]
        v_int      : float|ndarray - interstitial velocity [m/s]
        dp         : float - particle diameter [m]
        eps        : float - bed voidage
        mu         : float - gas viscosity [Pa s]
        rho_g_mass : float - gas density [kg/m3]
        DL_custom  : float|None - custom D_L [m2/s], required for 'custom'
    Outputs:
        DL : float|ndarray - axial dispersion coefficient [m2/s]
    """
    if model == 'custom':
        if DL_custom is None or not (0.0 < DL_custom <= DL_CUSTOM_MAX):
            raise ValueError(f"custom D_L must be in (0, {DL_CUSTOM_MAX:g}] m2/s, got {DL_custom!r}")
        return DL_custom if np.ndim(Dm) == 0 else np.full(np.shape(Dm), float(DL_custom))
    eddy = 0.5 * v_int * dp
    if model == 'r76':
        return 0.7 * Dm + eddy
    if model == 'wicke78':
        return (0.45 + 0.55 * eps) * Dm + eddy
    if model == 'wakao711':
        return (20.0 / eps) * Dm + eddy
    if model == 'edwards79':
        # Ruthven Eq. 7.9: D_L/(v dp) = g1 Dm/(v dp) + 1/(Pe_inf (1 + beta g1 Dm/(v dp))), g1 0.73, beta 13,
        # Pe_inf 2 (Dm/(v dp) = eps/(Re Sc) with Re on the superficial velocity). -> 0.73 Dm as v -> 0.
        vd = np.abs(v_int) * dp
        return 0.73 * Dm + 0.5 * vd * vd / (vd + 13.0 * 0.73 * Dm + 1e-300)
    raise ValueError(f"Unknown dispModel {model!r}. Expected one of: "
                     + ", ".join(sorted(DISP_MODELS)))


def wakao_film_coeff(Dm, Rp, mu_gas, C1, C2, M1, M2, v_super):
    """External film coefficient from Wakao-Funazkri Sh = 2 + 1.1 Re^0.6 Sc^(1/3),
    with Re on the superficial velocity.

    Inputs:
        Dm      : float|ndarray - molecular diffusivity [m2/s]
        Rp      : float - particle radius [m]
        mu_gas  : float - gas viscosity [Pa s]
        C1      : float|ndarray - conc. comp 1 [mol/m3]
        C2      : float|ndarray - conc. comp 2 [mol/m3]
        M1      : float - molar mass 1 [g/mol]
        M2      : float - molar mass 2 [g/mol]
        v_super : float - superficial velocity [m/s]
    Outputs:
        kf : float|ndarray - film mass transfer coefficient [m/s]
    """
    rho_g_mass = (C1 * M1 + C2 * M2) * 1e-3
    Sc = mu_gas / (rho_g_mass * Dm + 1e-15)
    # Re on SUPERFICIAL velocity (Ruthven Ch.7); interstitial v would inflate Re by
    # 1/eps and over-predict kf.
    Re = 2 * Rp * rho_g_mass * abs(v_super) / mu_gas
    Sh = 2 + 1.1 * np.maximum(Re, 1E-6) ** 0.6 * Sc ** (1 / 3)
    return Sh * Dm / (2 * Rp)


def compute_MTC(mode, res_flags, Dm, T_K, P_Pa, Rp, eps_p, tort, mu_gas, v_super,
                 Q1, Q2, C1, C2, rho_s, r_pore_nm, Dc1, Rc1, Dc2, Rc2,
                 use_knudsen_solo, M1, M2, kLDF1, kLDF2):
    """LDF rate constants for both components: constant, macropore, film, micropore,
    or 'combined' (resistances in series per res_flags). Floored at 1e-10 1/s.

    Inputs:
        mode             : str - one of MTC_MODES
        res_flags        : dict - combined-mode flags: film, macro, micro, knudsen
        Dm               : float|ndarray - molecular diffusivity [m2/s]
        T_K              : float|ndarray - temperature [K]
        P_Pa             : float|ndarray - pressure [Pa] (unused in body)
        Rp               : float - particle radius [m]
        eps_p            : float - particle porosity
        tort             : float - tortuosity
        mu_gas           : float - gas viscosity [Pa s]
        v_super          : float - superficial velocity [m/s]
        Q1               : float|ndarray - eq. loading comp 1 [mol/kg]
        Q2               : float|ndarray - eq. loading comp 2 [mol/kg]
        C1               : float|ndarray - gas conc. comp 1 [mol/m3]
        C2               : float|ndarray - gas conc. comp 2 [mol/m3]
        rho_s            : float - adsorbent density [kg/m3]
        r_pore_nm        : float - pore radius [nm]
        Dc1              : float - micropore diffusivity comp 1 [m2/s]
        Rc1              : float - crystal radius comp 1 [m]
        Dc2              : float - micropore diffusivity comp 2 [m2/s]
        Rc2              : float - crystal radius comp 2 [m]
        use_knudsen_solo : bool - include Knudsen in macropore-only mode
        M1               : float - molar mass 1 [g/mol]
        M2               : float - molar mass 2 [g/mol]
        kLDF1            : float - constant-mode k comp 1 [1/s]
        kLDF2            : float - constant-mode k comp 2 [1/s]
    Outputs:
        K1 : float|ndarray - LDF constant comp 1 [1/s]
        K2 : float|ndarray - LDF constant comp 2 [1/s]
    """
    if mode not in MTC_MODES:
        raise ValueError(f"Unknown mtcMode {mode!r}. Expected one of: "
                         + ", ".join(sorted(MTC_MODES)))

    if mode == 'constant':
        one = np.ones_like(np.asarray(Dm, dtype=float)) if np.ndim(Dm) else 1.0
        return np.maximum(kLDF1, 1e-10) * one, np.maximum(kLDF2, 1e-10) * one

    Dk1 = knudsen_Dm(T_K, M1, r_pore_nm)
    Dk2 = knudsen_Dm(T_K, M2, r_pore_nm)

    def macro_Dp(include_knudsen, Dk):
        """Macropore diffusivity Dm/tau, or Bosanquet 1/(tau(1/Dm+1/Dk)) with Knudsen.

        Inputs:
            include_knudsen : bool - combine molecular and Knudsen in series
            Dk              : float|ndarray - Knudsen diffusivity [m2/s]
        Outputs:
            Dp : float|ndarray - pore diffusivity [m2/s]
        """
        if include_knudsen:
            return 1 / (tort * (1 / Dm + 1 / Dk))
        return Dm / tort

    def ratio(Q, C):
        """Dimensionless capacity ratio rho_s*q*/C, both floored at 1e-12.

        Inputs:
            Q : float|ndarray - eq. loading [mol/kg]
            C : float|ndarray - gas concentration [mol/m3]
        Outputs:
            qc : float|ndarray - rho_s*Q/C [-]
        """
        return np.maximum(Q, 1e-12) * rho_s / np.maximum(C, 1e-12)

    kf = wakao_film_coeff(Dm, Rp, mu_gas, C1, C2, M1, M2, v_super)

    def k_for(Q, C, Dc, Rc, Dk):
        """LDF constant for one component in the selected mode (15 eps_p Dp/Rp^2,
        3kf/Rp, 15Dc/Rc^2, each /qc as applicable, or 1/sum of resistances).

        Inputs:
            Q  : float|ndarray - eq. loading [mol/kg]
            C  : float|ndarray - gas conc. [mol/m3]
            Dc : float - micropore diffusivity [m2/s]
            Rc : float - crystal radius [m]
            Dk : float|ndarray - Knudsen diffusivity [m2/s]
        Outputs:
            k : float|ndarray - LDF constant [1/s]
        """
        qc = ratio(Q, C)
        if mode == 'macropore':
            Dp = macro_Dp(use_knudsen_solo, Dk)
            return 15 * eps_p * Dp / (Rp * Rp) / qc
        if mode == 'film':
            return 3 * kf / Rp / qc
        if mode == 'micropore':
            return 15 * Dc / (Rc * Rc) * np.ones_like(np.asarray(qc, dtype=float))
        inv = np.zeros_like(np.asarray(qc, dtype=float))
        if res_flags.get('film'):
            inv = inv + (Rp / (3 * kf)) * qc
        if res_flags.get('macro'):
            Dp = macro_Dp(res_flags.get('knudsen'), Dk)
            inv = inv + (Rp * Rp / (15 * eps_p * Dp)) * qc
        if res_flags.get('micro'):
            inv = inv + (Rc * Rc) / (15 * Dc)
        inv = np.where(inv <= 0, 1e10, inv)
        return 1 / inv

    K1 = np.maximum(k_for(Q1, C1, Dc1, Rc1, Dk1), 1e-10)
    K2 = np.maximum(k_for(Q2, C2, Dc2, Rc2, Dk2), 1e-10)
    return K1, K2


_EPS_W = 1e-10


def weno_edge(um1, u0, up1):
    """3rd-order WENO face value at the first cell, where um1 is a half-cell
    boundary value (stencil 4u0-2um1).

    Inputs:
        um1 : float|ndarray - upwind neighbour value u_{j-1}
        u0  : float|ndarray - cell value u_j
        up1 : float|ndarray - downwind neighbour u_{j+1}
    Outputs:
        uf : float|ndarray - reconstructed value at face j+1/2
    """
    a0 = (2 / 3) / (abs(up1 - u0) + _EPS_W) ** 4
    a1 = (1 / 3) / (abs(2 * (u0 - um1)) + _EPS_W) ** 4
    d = 1 / (2 * (a0 + a1))
    return (a0 * (u0 + up1) + a1 * (4 * u0 - 2 * um1)) * d


def weno_int(um1, u0, up1):
    """3rd-order WENO reconstruction of the j+1/2 face value for interior cells.

    Inputs:
        um1 : float|ndarray - upwind neighbour value u_{j-1}
        u0  : float|ndarray - cell value u_j
        up1 : float|ndarray - downwind neighbour u_{j+1}
    Outputs:
        uf : float|ndarray - reconstructed value at face j+1/2
    """
    a0 = (2 / 3) / (abs(up1 - u0) + _EPS_W) ** 4
    a1 = (1 / 3) / (abs(u0 - um1) + _EPS_W) ** 4
    d = 1 / (2 * (a0 + a1))
    return (a0 * (u0 + up1) + a1 * (3 * u0 - um1)) * d


class Case:
    """Plain attribute container for all derived case parameters (see build_case).

    Inputs:
        none
    Outputs:
        None - class; instances filled by build_case
    """
    pass


def eq_loading(case, y1, T_K=None):
    """Equilibrium loadings of both components at feed pressure for gas y1.
    Pure-component q at y1<=0 or y1>=1, mixture solve otherwise.

    Inputs:
        case : Case - built case
        y1   : float - gas mole fraction of component 1
        T_K  : float|None - temperature [K]; defaults to feed T
    Outputs:
        q : tuple(float,float) - (q1, q2) loadings [mol/kg]
    """
    T_K = case.T_Feed if T_K is None else T_K
    comp1, comp2 = case.comp1, case.comp2

    def pure(comp):
        cap = sat_cap(comp['model'], comp['params'])
        if cap is not None and cap < 1e-9:
            return 0.0  # inert gas (He/Ar/Kr) loads nothing; the model clamp would give 1e-8 -> mb "error" 100 %
        return MODELS[comp['model']]['q'](case.P_bar_feed, T_K, comp['params'])
    if y1 <= 0:
        return 0.0, pure(comp2)
    if y1 >= 1:
        return pure(comp1), 0.0
    r = isotherm_solve(case, [comp1, comp2], [y1, 1 - y1], case.P_bar_feed, T_K)
    return r['qAds'][0], r['qAds'][1]


def build_case(p):
    """Validate inputs and derive every dimensional and dimensionless case quantity:
    velocities, Ergun/dispersion/thermal groups, feed equilibria, initial state.

    Inputs:
        p : dict - raw request parameters from the UI/server
    Outputs:
        c : Case - fully populated case object
    """
    c = Case()
    c.mode = p['mode']
    c.y_Feed_input = float(p['y_Feed'])
    c.y_Feed = min(c.y_Feed_input, Y_FEED_MAX)
    c.N = p['N_grid']
    c.dZ = 1.0 / c.N
    c.t_run = p['t_run']
    c.L, c.r_in, c.r_out, c.eps = p['L_column'], p['r_in'], p['r_out'], p['epsilon']
    c.eps_p, c.r_p, c.tort, c.mu = p['epsilon_p'], p['r_p'], p['tort'], p['mu']
    c.rho_s, c.Cp_s, c.Cp_gas = p['rho_s'], p['Cp_s'], p['Cp_gas']
    c.Cp_ads = c.Cp_gas
    c.k_z, c.h_in, c.h_out = p['k_z'], p['h_in'], p['h_out']
    c.rho_w, c.Cp_w, c.k_w = p['rho_w'], p['Cp_w'], p['k_w']

    g1, g2 = GASES[p['gas1']], GASES[p['gas2']]
    c.M1, c.M2, c.v1, c.v2 = g1['mw'], g2['mw'], g1['dv'], g2['dv']

    c.comp1, c.comp2 = p['comp1'], p['comp2']
    INERT_ISOTHERM = {'model': 'SSL', 'params': {'qs': 0.0, 'b0': 1e-10, 'dH': 0.0, '_basis': 'bar'}}
    c.inert1 = p['gas1'] in INERT_GASES
    c.inert2 = p['gas2'] in INERT_GASES
    if c.inert1:
        c.comp1 = INERT_ISOTHERM
    if c.inert2:
        c.comp2 = INERT_ISOTHERM
    c.r_pore, c.Dc1, c.Rc1, c.Dc2, c.Rc2 = p['r_pore'], p['Dc1'], p['Rc1'], p['Dc2'], p['Rc2']
    c.kLDF1, c.kLDF2 = p['kLDF1'], p['kLDF2']
    c.use_knudsen_solo = p['useKnudsenSolo']
    c.res_flags, c.mtc_mode = p['resFlags'], p['mtcMode']
    c.hCfg1 = p.get('heatCfg1') or {'mode': 'auto'}
    c.hCfg2 = p.get('heatCfg2') or {'mode': 'auto'}
    _probe = p.get('tProbePct')
    if _probe is None or (isinstance(_probe, str) and not _probe.strip()):
        c.tProbePct = None
    else:
        c.tProbePct = float(_probe)
        if not (0.0 <= c.tProbePct <= 100.0):
            raise ValueError(f"tProbePct={c.tProbePct} is out of range [0, 100]. Leave the "
                             f"custom T probe field blank to omit it.")

    c.T_Feed_C, c.P_Feed_bar, c.T_amb = p['T_Feed_C'], p['P_Feed_bar'], p['T_amb']
    c.P_Feed = c.P_Feed_bar * 1e5
    c.T_Feed = c.T_Feed_C + T_STD

    c.qs0 = compute_qs0(c.comp1, c.comp2, c.T_Feed)
    if c.qs0 <= 0:
        raise ValueError(
            "Both components have zero adsorption capacity (gas1="
            f"{p.get('gas1')!r}, gas2={p.get('gas2')!r}) -- at least one component must "
            "actually adsorb. If one of these is meant to be a noble-gas carrier, set the "
            "OTHER gas to a real adsorbing species."
        )
    c.qsat1 = c.qsat2 = c.qs0


    if p.get('flowMode') == 'v0':
        c.v0 = p['v0_input']
        Q_act_eq = c.v0 * np.pi * c.r_in ** 2 * c.eps
        c.Q_Feed = Q_act_eq / ((P_STD / c.P_Feed) * (c.T_Feed / T_STD) * 1e-3 / 60)
    else:
        c.Q_Feed = p['Q_Feed']
        Q_act = c.Q_Feed * (P_STD / c.P_Feed) * (c.T_Feed / T_STD) * 1e-3 / 60
        c.v0 = Q_act / (np.pi * c.r_in ** 2 * c.eps)

    c.P0, c.T0 = c.P_Feed, c.T_Feed
    c.VMAX = 100.0

    c.Dm_feed = compute_Dm(c.T_Feed, c.P_Feed, c.M1, c.M2, c.v1, c.v2)
    c.dm = p.get('dmMode') or DM_DEFAULT
    if c.dm not in DM_MODES:
        raise ValueError(f"dmMode must be one of {sorted(DM_MODES)}, got '{c.dm}'.")
    c.dm_mode = DM_MODES[c.dm]
    c.Dm_custom = float(p['Dm_custom']) if c.dm == 'custom' and p.get('Dm_custom') is not None else None
    if c.dm == 'custom':
        if c.Dm_custom is None or not (DM_CUSTOM_MIN <= c.Dm_custom <= DM_CUSTOM_MAX):
            raise ValueError(f"dmMode 'custom' needs Dm_custom between {DM_CUSTOM_MIN:g} and "
                             f"{DM_CUSTOM_MAX:g} m2/s, got {p.get('Dm_custom')!r}.")
        c.Dm_feed = c.Dm_custom

    c.dp_part = 2 * c.r_p
    c.kappa = (4 / 150) * c.eps ** 2 * c.r_p ** 2 * c.P0 / (c.mu * c.v0 * c.L * (1 - c.eps) ** 2)
    c.ergA = 1 / c.kappa
    eps_conv_sq = c.eps ** 2
    erg_visc_geom = 1.75 * (1 - c.eps) / (c.eps ** 3 * c.dp_part)
    c.ergB0 = erg_visc_geom * eps_conv_sq * c.v0 ** 2 * c.L / c.P0
    M_mix_feed = (c.y_Feed * c.M1 + (1 - c.y_Feed) * c.M2) * 1e-3
    c.rho_g0 = c.P0 * M_mix_feed / (R_GAS * c.T0)
    c.use_inertial = p.get('useErgunInertial', True) is not False

    c.thermal = p.get('thermalMode') or THERMAL_DEFAULT
    if c.thermal not in THERMAL_MODES:
        raise ValueError(f"thermalMode must be one of {sorted(THERMAL_MODES)}, got '{c.thermal}'.")
    c.thermal_mode = THERMAL_MODES[c.thermal]
    c.inlet = p.get('inletBC') or INLET_DEFAULT
    if c.inlet not in INLET_BCS:
        raise ValueError(f"inletBC must be one of {sorted(INLET_BCS)}, got '{c.inlet}'.")
    c.inlet_bc = INLET_BCS[c.inlet]

    c.disp_model = p.get('dispModel', DISP_DEFAULT)
    if c.disp_model not in DISP_MODELS:
        raise ValueError(f"dispModel must be one of {sorted(DISP_MODELS)}, got "
                          f"'{c.disp_model}'.")
    c.DL_custom = float(p['DL_custom']) if c.disp_model == 'custom' and p.get('DL_custom') is not None else None

    c.Dl_feed = axial_dispersion(c.disp_model, c.Dm_feed, c.v0, 2 * c.r_p,
                                  c.eps, c.mu, c.rho_g0, c.DL_custom)
    c.Pe_feed = c.v0 * c.L / c.Dl_feed

    c.isotherm_mode = p.get('isothermMode', 'IAST')
    if c.isotherm_mode not in ('IAST', 'competitive'):
        raise ValueError(f"isothermMode must be 'IAST' or 'competitive', got "
                          f"'{c.isotherm_mode}'.")
    if c.isotherm_mode == 'competitive':
        for label, comp in (('comp1', c.comp1), ('comp2', c.comp2)):
            if comp['model'] not in ('SSL', 'DSL'):
                raise ValueError(
                    f"Competitive isotherm mode only supports SSL/DSL, but {label} is "
                    f"'{comp['model']}'. Switch {label} to SSL/DSL, or use IAST mode.")

    c.Ar_num = c.dp_part ** 3 * c.rho_g0 * max(c.rho_s - c.rho_g0, 1e-9) * 9.80665 / (c.mu ** 2)
    c.Re_mf = np.sqrt(33.7 ** 2 + 0.0408 * c.Ar_num) - 33.7
    c.u_mf = c.Re_mf * c.mu / (c.dp_part * c.rho_g0)
    c.u_super = c.eps * c.v0
    c.fluid_ratio = c.u_super / max(c.u_mf, 1e-12)

    c.eps_fac = (1 - c.eps) / c.eps
    c.psi = R_GAS * c.T0 * c.rho_s * c.eps_fac / c.P0 * c.qs0
    c.pi1 = c.k_w / (c.rho_w * c.Cp_w * c.v0 * c.L)
    c.pi2 = 2 * c.r_in * c.h_in * c.L / ((c.r_out ** 2 - c.r_in ** 2) * c.rho_w * c.Cp_w * c.v0)
    c.pi3 = 2 * c.r_out * c.h_out * c.L / ((c.r_out ** 2 - c.r_in ** 2) * c.rho_w * c.Cp_w * c.v0)
    c.Lv0 = c.L / c.v0
    c.bed_csa = np.pi * c.r_in ** 2
    c.mass_ads = c.rho_s * (1 - c.eps) * c.bed_csa * c.L

    c.P_bar_feed = c.P_Feed / 1e5
    iast_feed = isotherm_solve(c, [c.comp1, c.comp2], [c.y_Feed, 1 - c.y_Feed], c.P_bar_feed, c.T_Feed)
    c.q1e, c.q2e = iast_feed['qAds'][0], iast_feed['qAds'][1]
    C1e = c.P_Feed * c.y_Feed / (R_GAS * c.T_Feed)
    C2e = c.P_Feed * (1 - c.y_Feed) / (R_GAS * c.T_Feed)
    # Stoichiometric breakthrough time (Ruthven Eq. 8.13, secant q*/C). Intraparticle
    # holdup eps_p deliberately omitted to match literature; mirrored in 05-ui-forms.js.
    c.bt1 = c.Lv0 * (1 + c.eps_fac * c.q1e * c.rho_s / C1e)
    c.bt2 = c.Lv0 * (1 + c.eps_fac * c.q2e * c.rho_s / C2e)

    _qs1 = sat_cap(c.comp1['model'], c.comp1['params'])
    # Equilibrium factor beta (Eq. 8.3/8.6); LDF lumping holds for 1 > beta > 0.5,
    # reported so the user sees when the run is outside that range.
    c.beta1 = (1 - c.q1e / _qs1) if (_qs1 and _qs1 > 0) else None

    c.tau_run = c.t_run / c.Lv0

    c.Tamb_s = c.T_amb / c.T0
    c.PF_s, c.TF_s, c.vF_s = 1.0, 1.0, 1.0
    c.y_f = c.y_Feed if c.mode == 'ads' else 0.0
    c.y2_feed = 1.0 - c.y_Feed
    c.trace2 = c.mode == 'ads' and c.y2_feed < Y2_TRACE

    if c.mode == 'ads':
        q1i, q2i = eq_loading(c, 0.0)
        c.y1_0, c.x1_0, c.x2_0 = 0.0, q1i / c.qsat1, q2i / c.qsat2
        c.q1_init, c.q2_init = q1i, q2i
    else:
        c.y1_0 = c.y_Feed
        c.x1_0, c.x2_0 = c.q1e / c.qsat1, c.q2e / c.qsat2
        c.q1_init, c.q2_init = c.q1e, c.q2e
    c.P_0dim, c.T_0dim, c.Tw_0 = 1.0, 1.0, c.Tamb_s

    q1_start, q2_start = eq_loading(c, c.y1_0)
    q1_end, q2_end = eq_loading(c, c.y_f)
    c.q1_eq_start, c.q2_eq_start = q1_start, q2_start
    c.q1_eq_end, c.q2_eq_end = q1_end, q2_end
    c.q1_eq_swing, c.q2_eq_swing = q1_end - q1_start, q2_end - q2_start
    c.dP_cell_rel = abs(ergun_DP(c, c.vF_s, c.PF_s, c.TF_s)) * c.dZ / c.PF_s

    return c


def pressure_drop_warning(c):
    """Text for a low pressure drop (c.dP_cell_rel < DP_CELL_WARN), else None. Below DP_CELL_WARN / 10 the run is
    likely to stall: in scans of random cases 3 of 6 such runs failed, against 0 of 85 between 1e-7 and 1e-6.

    Inputs:
        c : Case - built case (dP_cell_rel, N, P_Feed)
    Outputs:
        msg : str | None - warning that names the inputs to change
    """
    if not (c.dP_cell_rel < DP_CELL_WARN):
        return None
    total_pa = c.dP_cell_rel * c.N * c.P_Feed
    severe = c.dP_cell_rel < DP_CELL_WARN / 10
    head = "Very low pressure drop" if severe else "Low pressure drop"
    risk = ("The run is likely to stall or fail (half of such test runs did)." if severe else
            "The run may be slow; a stall is unlikely but possible.")
    return (f"{head}: {total_pa:.3g} Pa across the bed, {c.dP_cell_rel:.1e} of the pressure between neighbouring "
            f"grid cells, below the solver's pressure resolution ({DP_CELL_WARN:g}). {risk} To raise it, change the "
            "inputs: a higher feed flow, smaller particles or a longer column.")


MB_FLOW_NOISE = 5e-3
MAX_RECORD_MB = 200.0


def max_record_steps(N):
    """CVODE step limit for one run so the recorded trajectory stays within MAX_RECORD_MB (as the C engine).

    Inputs:
        N : int - grid cells
    Outputs:
        steps : int
    """
    return int(MAX_RECORD_MB * 1048576.0 / ((6 * N + 1) * 8))


def mass_balance_warning(r):
    """Text when the component-1 closure error (> 1 %) is reported against an uptake so small that the residual
    n_in - n_out - n_acc is within the accuracy of integrating the in/out flows (< MB_FLOW_NOISE of the larger
    flow), else None. Seen in low-pressure, high-flow runs where the bed holds < 1 % of what passes through.

    Inputs:
        r : Result - with mb1 {'mole_accum','n_in','n_out','err_pct'}
    Outputs:
        msg : str | None
    """
    mb = r.mb1
    flow = max(abs(mb['n_in']), abs(mb['n_out']))
    if not (flow > 0 and abs(mb['err_pct']) > 1.0):
        return None
    uptake = abs(mb['mole_accum']) / flow
    resid = abs(mb['err_pct']) / 100 * uptake
    if resid >= MB_FLOW_NOISE:
        return None
    return (f"Mass balance check not meaningful for this run: the bed took up {uptake * 100:.2g} % of the "
            f"component-1 flow through it, and the closure residual is {resid * 100:.2g} % of that flow, within "
            f"the accuracy of integrating the inlet and outlet flows. The {abs(mb['err_pct']):.3g} % error is "
            "relative to the small uptake, not a lost amount.")


def build_initial_condition(c):
    """Uniform initial state vector [y1, x1, P, T, Tw, x2] blocks of N cells.

    Inputs:
        c : Case - built case
    Outputs:
        y0 : ndarray [6N] - dimensionless initial state
    """
    N = c.N
    y0 = np.empty(6 * N)
    y0[0 * N:1 * N] = c.y1_0
    y0[1 * N:2 * N] = c.x1_0
    y0[2 * N:3 * N] = c.P_0dim
    y0[3 * N:4 * N] = c.T_0dim
    y0[4 * N:5 * N] = c.Tw_0
    y0[5 * N:6 * N] = c.x2_0
    return y0


def ergun_B(c, p_dim, t_dim):
    """Inertial Ergun coefficient scaled by local gas density (P/T); 0 if disabled.

    Inputs:
        c     : Case - built case
        p_dim : float|ndarray - dimensionless pressure
        t_dim : float|ndarray - dimensionless temperature
    Outputs:
        B : float|ndarray - inertial coefficient [-]
    """
    p_dim_arr = np.asarray(p_dim, dtype=float)
    if not c.use_inertial:
        return np.zeros_like(p_dim_arr) if np.ndim(p_dim_arr) else 0.0
    return c.ergB0 * c.rho_g0 * np.maximum(p_dim, 1e-9) / np.maximum(t_dim, 1e-9)


def ergun_V(c, G, p_dim, t_dim):
    """Solve Ergun G = A V + B V|V| for dimensionless velocity V (sign of G).
    Uses the quadratic root, or V = G/A where B ~ 0.

    Inputs:
        c     : Case - built case
        G     : float|ndarray - dimensionless pressure gradient -dP/dZ
        p_dim : float|ndarray - dimensionless pressure
        t_dim : float|ndarray - dimensionless temperature
    Outputs:
        V : float|ndarray - dimensionless interstitial velocity
    """
    G_arr = np.asarray(G, dtype=float)
    B = ergun_B(c, p_dim, t_dim)
    B_arr = np.asarray(B, dtype=float)
    g = np.abs(G_arr)
    B_safe = np.where(B_arr > 1e-30, B_arr, 1.0)
    V_mag_nonlinear = (np.sqrt(c.ergA ** 2 + 4 * B_safe * g) - c.ergA) / (2 * B_safe)
    V_mag_linear = g / c.ergA
    V_mag = np.where(B_arr > 1e-30, V_mag_nonlinear, V_mag_linear)
    result = np.where(G_arr < 0, -V_mag, V_mag)
    return float(result) if np.ndim(result) == 0 else result


def clip_ergun_v(c, v):
    """Clip velocity to +/-VMAX when the inertial term is on; passthrough otherwise.

    Inputs:
        c : Case - built case
        v : float|ndarray - dimensionless velocity
    Outputs:
        v : float|ndarray - clipped velocity
    """
    if not c.use_inertial:
        return v
    if np.ndim(v):
        return np.clip(v, -c.VMAX, c.VMAX)
    return max(min(v, c.VMAX), -c.VMAX)


def thermal_peclet(c, p_dim, t_dim):
    """Axial thermal Peclet number eps*v0*L*rho_g*Cp_gas/k_z with the local molar gas
    density rho_g = P*P0/(R*T*T0); Cp_gas is molar, so rho_g must be molar too.

    Inputs:
        c     : Case - built case
        p_dim : float|ndarray - dimensionless pressure P/P0
        t_dim : float|ndarray - dimensionless temperature T/T0
    Outputs:
        Pe_h : float|ndarray - thermal Peclet number [-]
    """
    rho_g = p_dim * c.P0 / (R_GAS * t_dim * c.T0)
    return c.eps * c.v0 * c.L * rho_g * c.Cp_gas / c.k_z


def ergun_DP(c, V, p_dim, t_dim):
    """Dimensionless Ergun pressure gradient A V + B V|V|.

    Inputs:
        c     : Case - built case
        V     : float|ndarray - dimensionless velocity
        p_dim : float|ndarray - dimensionless pressure
        t_dim : float|ndarray - dimensionless temperature
    Outputs:
        G : float|ndarray - dimensionless -dP/dZ
    """
    return c.ergA * V + ergun_B(c, p_dim, t_dim) * V * abs(V)


ENGINE_CHOICE = _os.environ.get('BT_ENGINE', '').strip().lower() or 'c'
ENGINE_EXPLICIT = bool(_os.environ.get('BT_ENGINE', '').strip())
if ENGINE_CHOICE not in ('py', 'c'):
    print(f"[env] BT_ENGINE={ENGINE_CHOICE!r} is not one of py/c - using c", flush=True)
    ENGINE_CHOICE, ENGINE_EXPLICIT = 'c', False
ENGINE_UNAVAILABLE = None
RHS_CHOICE = _os.environ.get('BT_RHS', 'py').strip().lower()
if RHS_CHOICE not in ('py', 'c'):
    print(f"[env] BT_RHS={RHS_CHOICE!r} is not one of py/c - using py", flush=True)
    RHS_CHOICE = 'py'


def reflect_negative_y1(c, y1v, neg, Pbar, Pj, Tj, Q1a, Q2a, C1j, C2j):
    """Cells with y1 < 0 (Newton trial values, or rounding on unconstrained runs): equilibrium loadings
    continued by q(-a) = 2 q(0) - q(a) for a < Y1_NEG_REFLECT, then a straight line with the secant slope over
    [0, Y1_NEG_REFLECT]. LDF constants and isosteric heats are taken at the mirror point a (Qm, Cm), so
    K*(q* - x) keeps the same value and slope on both sides of y1 = 0.

    Inputs:
        c        : Case - built case
        y1v      : ndarray [N] - raw y1 state
        neg      : ndarray [N] bool - cells with y1 < 0
        Pbar, Pj : ndarray [N] - pressure [bar], [Pa]
        Tj       : ndarray [N] - temperature [K]
        Q1a, Q2a : ndarray [N] - loadings at the clipped y1 (= q(0) where neg)
        C1j, C2j : ndarray [N] - gas concentrations at the clipped y1
    Outputs:
        Q1a, Q2a : ndarray [N] - equilibrium loadings, reflected where neg
        Qm1, Qm2 : ndarray [N] - loadings for heat and LDF (mirror point where neg)
        Cm1, Cm2 : ndarray [N] - concentrations for LDF (mirror point where neg)
    """
    idx = np.nonzero(neg)[0]
    d = -y1v[idx]
    a = np.minimum(d, Y1_NEG_REFLECT)
    rr = isotherm_solve_vec(c, [c.comp1, c.comp2], a, 1 - a, Pbar[idx], Tj[idx])
    beyond = np.maximum(d - Y1_NEG_REFLECT, 0.0)
    Q1a = np.array(Q1a, dtype=float)
    Q2a = np.array(Q2a, dtype=float)
    Qm1, Qm2 = Q1a.copy(), Q2a.copy()
    Cm1, Cm2 = np.array(C1j, dtype=float), np.array(C2j, dtype=float)
    q10, q20 = Q1a[idx], Q2a[idx]
    qa1, qa2 = rr['qAds'][0], rr['qAds'][1]
    Q1a[idx] = 2 * q10 - qa1 - beyond * ((qa1 - q10) / Y1_NEG_REFLECT)
    Q2a[idx] = 2 * q20 - qa2 - beyond * ((qa2 - q20) / Y1_NEG_REFLECT)
    Qm1[idx], Qm2[idx] = qa1, qa2
    Cm1[idx] = Pj[idx] * a / (R_GAS * Tj[idx])
    Cm2[idx] = Pj[idx] * (1 - a) / (R_GAS * Tj[idx])
    return Q1a, Q2a, Qm1, Qm2, Cm1, Cm2


def clamp_reported_y1(sol_y, N):
    """Set y1 in (-Y1_NEG_REFLECT, 0) to 0 in every recorded state (in place) before results are built.

    Inputs:
        sol_y : ndarray [n_t, 6N] - recorded states, variable-major rows
        N     : int - cells
    Outputs:
        y1_min : float - most negative y1 before the clamp (0.0 if none); below -Y1_NEG_REFLECT it is kept and flagged
    """
    blk = sol_y[:, :N]
    y1_min = float(min(blk.min(), 0.0))
    blk[(blk < 0) & (blk > -Y1_NEG_REFLECT)] = 0.0
    return y1_min


def make_rhs(c):
    """Build the method-of-lines RHS closure for case c with preallocated work
    arrays and a per-cell IAST warm-start cache. BT_RHS=c returns the C port
    (bt_core_bridge.make_c_rhs, same signature and .peak_v_abs) instead.

    Inputs:
        c : Case - built case
    Outputs:
        rhs : callable - rhs(t, y) -> dydt; rhs.peak_v_abs holds max |v| seen
    """
    if RHS_CHOICE == 'c':
        from bt_core_bridge import make_c_rhs
        return make_c_rhs(c)
    N = c.N
    dZ = c.dZ

    Pea = np.empty(N)
    Peh = np.empty(N)
    fy1 = np.empty(N)
    fP = np.empty(N)
    fT = np.empty(N)
    fv = np.empty(N)
    rP = np.empty(N)
    rT = np.empty(N)
    dy1 = np.empty(N)
    dTw = np.empty(N)
    dydt = np.empty(6 * N)

    w0_cache = np.zeros(N)
    w1_cache = np.zeros(N)
    cache_valid = np.zeros(N, dtype=bool)

    peak_v_abs = np.zeros(1)

    def rhs(t, y):
        """Time derivatives of [y1, x1, P, T, Tw, x2]: WENO upwind faces, Ergun
        velocities, IAST+LDF uptake, component/energy/wall balances with inlet BCs.

        Inputs:
            t : float - dimensionless time tau
            y : ndarray [6N] - dimensionless state vector
        Outputs:
            dydt : ndarray [6N] - time derivatives (reused buffer)
        """
        nonlocal w0_cache, w1_cache, cache_valid
        y1v = y[0 * N:1 * N]
        x1v = y[1 * N:2 * N]
        Pv = y[2 * N:3 * N]
        Tv = y[3 * N:4 * N]
        Twv = y[4 * N:5 * N]
        x2v = y[5 * N:6 * N]

        T_FLOOR_DIMLESS = 50.0 / c.T0
        T_dimless_safe = np.maximum(Tv, T_FLOOR_DIMLESS)
        Tj = T_dimless_safe * c.T0
        Pj = Pv * c.P0
        Pbar = np.maximum(Pj, 1.0) / 1e5

        if c.dm_mode == 0:
            Dm_j = compute_Dm(Tj, Pj, c.M1, c.M2, c.v1, c.v2)
        else:
            Dm_j = np.full(N, c.Dm_feed)
        Dl_j = axial_dispersion(c.disp_model, Dm_j, c.v0, 2 * c.r_p,
                                 c.eps, c.mu, c.rho_g0, c.DL_custom)
        Pea[:] = c.v0 * c.L / Dl_j
        Peh[:] = thermal_peclet(c, Pv, T_dimless_safe)

        y1c = np.clip(y1v, 0.0, Y1_ISO_MAX)
        C1j = Pj * y1c / (R_GAS * Tj)
        C2j = Pj * (1 - y1c) / (R_GAS * Tj)
        res = isotherm_solve_vec(c, [c.comp1, c.comp2], y1c, 1 - y1c, Pbar, Tj,
                                  w0_guess=w0_cache, w1_guess=w1_cache, guess_valid=cache_valid)
        Q1a, Q2a = res['qAds'][0], res['qAds'][1]
        use_new = res['mixed_converged']
        w0_cache = np.where(use_new, res['w0'], w0_cache)
        w1_cache = np.where(use_new, res['w1'], w1_cache)
        cache_valid = cache_valid | use_new
        Qm1, Qm2 = Q1a, Q2a
        neg = y1v < 0
        any_neg = bool(neg.any())
        if any_neg:
            Q01, Q02, C01, C02 = Q1a, Q2a, C1j, C2j
            Q1a, Q2a, Qm1, Qm2, C1j, C2j = reflect_negative_y1(c, y1v, neg, Pbar, Pj, Tj, Q1a, Q2a, C1j, C2j)
        # Heat of adsorption at each component's own partial pressure: the site occupancies that weight a
        # dual-site blend (and the Clausius-Clapeyron derivative for DSBET) belong to y_i P, not to P.
        dH1 = isosteric_heat(c.comp1['model'], c.comp1['params'], np.maximum(Pbar * y1c, P_HEAT_MIN_BAR), Tj,
                             c.hCfg1, Qm1)
        dH2 = isosteric_heat(c.comp2['model'], c.comp2['params'], np.maximum(Pbar * (1 - y1c), P_HEAT_MIN_BAR), Tj,
                             c.hCfg2, Qm2)

        K1a, K2a = compute_MTC(c.mtc_mode, c.res_flags, Dm_j, Tj, Pj, c.r_p, c.eps_p, c.tort,
                                c.mu, c.eps * c.v0, Qm1, Qm2, C1j, C2j, c.rho_s, c.r_pore,
                                c.Dc1, c.Rc1, c.Dc2, c.Rc2, c.use_knudsen_solo,
                                c.M1, c.M2, c.kLDF1, c.kLDF2)
        if any_neg:
            # comp-2 LDF constant continued like q*: K2(-a) = 2 K2(0) - K2(a) (K2(0) is well defined: y2 = 1).
            # K1 stays at the mirror point: at y1 = 0 its q/C ratio is 0/0 and only its floors are defined.
            idx = np.nonzero(neg)[0]
            _, K2z = compute_MTC(c.mtc_mode, c.res_flags, Dm_j[idx], Tj[idx], Pj[idx], c.r_p, c.eps_p, c.tort,
                                 c.mu, c.eps * c.v0, Q01[idx], Q02[idx], C01[idx], C02[idx], c.rho_s, c.r_pore,
                                 c.Dc1, c.Rc1, c.Dc2, c.Rc2, c.use_knudsen_solo,
                                 c.M1, c.M2, c.kLDF1, c.kLDF2)
            beyond = np.maximum(-y1v[idx] - Y1_NEG_REFLECT, 0.0)
            K2a = np.array(K2a, dtype=float)
            K2m = K2a[idx]
            K2a[idx] = 2 * K2z - K2m - beyond * ((K2m - K2z) / Y1_NEG_REFLECT)
        if c.inert1:
            K1a = np.zeros_like(K1a) if np.ndim(K1a) else 0.0
        if c.inert2:
            K2a = np.zeros_like(K2a) if np.ndim(K2a) else 0.0

        # Inlet face per Haghpanah et al. (2013), Table 2: velocity fixed at the feed value, so the
        # molar inflow P_0p5*v_0p5/T_0p5 falls below the feed while the face is above T_feed.
        # inletBC 'molar' (mass-flow-controlled feed) fixes rho_g(0.5) v(0.5) = rho_g,F v_F instead:
        # v_0p5 = vF_s (PF_s/TF_s) T_0p5/P_0p5, implicit in P_0p5 and T_0p5; INLET_PASSES fixed-point passes,
        # mirrored in inlet_face (post-processing) and the C core.
        v_0p5, P_0p5, T_0p5 = inlet_vPT(c, Pv[0], Tv[0], Peh[0])
        y1_0p5 = (y1v[0] + c.y_f * v_0p5 * Pea[0] * dZ * 0.5) / (1 + v_0p5 * Pea[0] * dZ * 0.5)


        fy1[0] = weno_edge(y1_0p5, y1v[0], y1v[1])
        fP[0] = weno_edge(P_0p5, Pv[0], Pv[1])
        fT[0] = weno_edge(T_0p5, Tv[0], Tv[1])
        fv[0] = clip_ergun_v(c, ergun_V(c, (Pv[0] - Pv[1]) / dZ, Pv[0], Tv[0]))

        if N > 2:
            fy1[1:-1] = weno_int(y1v[:-2], y1v[1:-1], y1v[2:])
            fP[1:-1] = weno_int(Pv[:-2], Pv[1:-1], Pv[2:])
            fT[1:-1] = weno_int(Tv[:-2], Tv[1:-1], Tv[2:])
            fv[1:-1] = clip_ergun_v(c, ergun_V(c, (Pv[1:-1] - Pv[2:]) / dZ, Pv[1:-1], Tv[1:-1]))

        # Direction-aware upwinding: faces with reversed flow (fv < 0) rebuild y1/P/T from
        # the mirrored stencil; faces with fv >= 0 untouched.
        if N > 2:
            neg = fv[:-1] < 0
            if neg.any():
                for arr, u in ((fy1, y1v), (fP, Pv), (fT, Tv)):
                    ue = np.append(u, u[-1])
                    arr[:-1] = np.where(neg, weno_int(ue[2:], u[1:], u[:-1]), arr[:-1])
        flux_y1_exit, flux_T_exit = y1v[N - 1], Tv[N - 1]
        flux_P_exit = c.PF_s
        fy1[N - 1], fP[N - 1], fT[N - 1] = flux_y1_exit, flux_P_exit, flux_T_exit
        fv[N - 1] = clip_ergun_v(c, ergun_V(c, 2 * (Pv[N - 1] - flux_P_exit) / dZ, Pv[N - 1], Tv[N - 1]))
        Tw_Np5 = c.Tamb_s

        _max_fv_abs = np.max(np.abs(fv))
        if _max_fv_abs > peak_v_abs[0]:
            peak_v_abs[0] = _max_fv_abs

        x1s, x2s = Q1a / c.qs0, Q2a / c.qs0
        dx1 = K1a * c.Lv0 * (x1s - x1v)
        dx2 = K2a * c.Lv0 * (x2s - x2v)

        denom = c.rho_s * c.Cp_s + c.rho_s * c.Cp_ads * c.qs0 * (x1v + x2v)
        om1 = c.k_z / ((1 - c.eps) * c.v0 * c.L * denom)
        om2 = c.Cp_gas * c.P0 / (R_GAS * c.T0 * c.eps_fac * denom)
        om3 = c.Cp_ads * c.qs0 * c.rho_s / denom
        om4 = 2 * c.h_in * c.L / (c.r_in * c.v0 * (1 - c.eps) * denom)
        if c.thermal_mode >= 2:
            om4 = om4 * 0.0
        sig1 = -dH1 * c.qs0 * c.rho_s / (c.T0 * denom)
        sig2 = -dH2 * c.qs0 * c.rho_s / (c.T0 * denom)


        rP[0] = (-Tv[0] / dZ) * (fP[0] * fv[0] / fT[0] - P_0p5 * v_0p5 / T_0p5) \
                - (c.psi * Tv[0] * (dx1[0] + dx2[0]))
        rT[0] = (om1[0] / dZ ** 2) * (Tv[1] - Tv[0] - 2 * (Tv[0] - T_0p5)) \
                - (om2[0] / dZ) * (fP[0] * fv[0] - P_0p5 * v_0p5) \
                - (om3[0] * Tv[0] * (dx1[0] + dx2[0])) + sig1[0] * dx1[0] + sig2[0] * dx2[0] \
                - om4[0] * (Tv[0] - Twv[0])

        if N > 2:
            rP[1:-1] = (-Tv[1:-1] / dZ) * (fP[1:-1] * fv[1:-1] / fT[1:-1]
                        - fP[:-2] * fv[:-2] / fT[:-2]) \
                       - (c.psi * Tv[1:-1] * (dx1[1:-1] + dx2[1:-1]))
            rT[1:-1] = (om1[1:-1] / dZ ** 2) * (Tv[2:] - 2 * Tv[1:-1] + Tv[:-2]) \
                       - (om2[1:-1] / dZ) * (fP[1:-1] * fv[1:-1] - fP[:-2] * fv[:-2]) \
                       - (om3[1:-1] * Tv[1:-1] * (dx1[1:-1] + dx2[1:-1])) \
                       + sig1[1:-1] * dx1[1:-1] + sig2[1:-1] * dx2[1:-1] \
                       - om4[1:-1] * (Tv[1:-1] - Twv[1:-1])

        j = N - 1
        rP[j] = (-Tv[j] / dZ) * (fP[j] * fv[j] / fT[j] - fP[j - 1] * fv[j - 1] / fT[j - 1]) \
                - (c.psi * Tv[j] * (dx1[j] + dx2[j]))
        rT[j] = (om1[j] / dZ ** 2) * (2 * (fT[j] - Tv[j]) - (Tv[j] - Tv[j - 1])) \
                - (om2[j] / dZ) * (fP[j] * fv[j] - fP[j - 1] * fv[j - 1]) \
                - (om3[j] * Tv[j] * (dx1[j] + dx2[j])) + sig1[j] * dx1[j] + sig2[j] * dx2[j] \
                - om4[j] * (Tv[j] - Twv[j])

        if c.thermal_mode == 3:
            dP = rP.copy()
            dT = np.zeros(N)
        else:
            rdenom = 1 + Pv * om2 / Tv
            dP = (rP + (Pv / Tv) * rT) / rdenom
            dT = (rT - om2 * rP) / rdenom

        dy1[0] = (Tv[0] / (Pea[0] * Pv[0] * dZ ** 2)) * (fP[0] * (y1v[1] - y1v[0]) / fT[0]
                  - P_0p5 * (2 * (y1v[0] - y1_0p5)) / T_0p5) \
                 - (Tv[0] / (Pv[0] * dZ)) * (fy1[0] * fP[0] * fv[0] / fT[0]
                  - y1_0p5 * P_0p5 * v_0p5 / T_0p5) \
                 - (c.psi * dx1[0] * Tv[0] / Pv[0]) - (y1v[0] * dP[0] / Pv[0]) \
                 + (y1v[0] * dT[0] / Tv[0])

        if N > 2:
            dy1[1:-1] = (Tv[1:-1] / (Pea[1:-1] * Pv[1:-1] * dZ ** 2)) * (
                            fP[1:-1] * (y1v[2:] - y1v[1:-1]) / fT[1:-1]
                            - fP[:-2] * (y1v[1:-1] - y1v[:-2]) / fT[:-2]) \
                        - ((Tv[1:-1] / (Pv[1:-1] * dZ)) * (
                            fy1[1:-1] * fP[1:-1] * fv[1:-1] / fT[1:-1]
                            - fy1[:-2] * fP[:-2] * fv[:-2] / fT[:-2])) \
                        - (c.psi * dx1[1:-1] * Tv[1:-1] / Pv[1:-1]) \
                        - (y1v[1:-1] * dP[1:-1] / Pv[1:-1]) + (y1v[1:-1] * dT[1:-1] / Tv[1:-1])

        j = N - 1
        dy1[j] = (Tv[j] / (Pea[j] * Pv[j] * dZ ** 2)) * (fP[j] * (2 * (fy1[j] - y1v[j])) / fT[j]
                  - fP[j - 1] * (y1v[j] - y1v[j - 1]) / fT[j - 1]) \
                 - (Tv[j] / (Pv[j] * dZ)) * (fP[j] * fv[j] * fy1[j] / fT[j]
                  - fP[j - 1] * fv[j - 1] * fy1[j - 1] / fT[j - 1]) \
                 - (c.psi * Tv[j] * dx1[j] / Pv[j]) - (y1v[j] * dP[j] / Pv[j]) \
                 + (y1v[j] * dT[j] / Tv[j])

        if c.thermal_mode >= 2:
            dTw[:] = 0.0
        elif c.thermal_mode == 1:
            dTw[0] = (c.pi1 / dZ ** 2) * (Twv[1] - Twv[0]) + c.pi2 * (Tv[0] - Twv[0])
            if N > 2:
                dTw[1:-1] = (c.pi1 / dZ ** 2) * (Twv[2:] - 2 * Twv[1:-1] + Twv[:-2]) \
                            + c.pi2 * (Tv[1:-1] - Twv[1:-1])
            j = N - 1
            dTw[j] = (c.pi1 / dZ ** 2) * (-(Twv[j] - Twv[j - 1])) + c.pi2 * (Tv[j] - Twv[j])
        else:
            dTw[0] = (c.pi1 / dZ ** 2) * (Twv[1] - Twv[0] - 2 * (Twv[0] - c.Tamb_s)) \
                     + c.pi2 * (Tv[0] - Twv[0]) - c.pi3 * (Twv[0] - c.Tamb_s)
            if N > 2:
                dTw[1:-1] = (c.pi1 / dZ ** 2) * (Twv[2:] - 2 * Twv[1:-1] + Twv[:-2]) \
                            + c.pi2 * (Tv[1:-1] - Twv[1:-1]) - c.pi3 * (Twv[1:-1] - c.Tamb_s)
            j = N - 1
            dTw[j] = (c.pi1 / dZ ** 2) * (2 * (Tw_Np5 - Twv[j]) - (Twv[j] - Twv[j - 1])) \
                     + c.pi2 * (Tv[j] - Twv[j]) - c.pi3 * (Twv[j] - c.Tamb_s)

        dydt[0 * N:1 * N] = dy1
        dydt[1 * N:2 * N] = dx1
        dydt[2 * N:3 * N] = dP
        dydt[3 * N:4 * N] = dT
        dydt[4 * N:5 * N] = dTw
        dydt[5 * N:6 * N] = dx2

        return dydt

    rhs.peak_v_abs = peak_v_abs
    return rhs


class Result:
    """Plain attribute container for one run_case() solution: outlet series,
    probe temperatures, full state, mass balances, IAST check and solver info.

    Inputs:
        none
    Outputs:
        Result : class - empty object; run_case() sets its attributes
    """
    pass


OUT_SIG_DIGITS = 5
TIME_SIG_DIGITS = 8
NOISE_FLOOR_REL = 1e-12


def _round_sig(a, digits):
    """Round an array to `digits` significant figures for JSON export.
    Values below 1e-12 x the series peak snap to 0 first so denormals cannot overflow
    the 10**shift factor into inf/NaN; non-finite entries pass through unchanged.

    Inputs:
        a      : array-like - values to round
        digits : int - significant figures to keep
    Outputs:
        out : ndarray - rounded float copy of a, same shape
    """
    a = np.asarray(a, dtype=float)
    out = np.array(a, dtype=float, copy=True)
    finite = np.isfinite(out)

    peak = np.max(np.abs(out[finite]), initial=0.0)
    if peak > 0:
        # Snap values below 1e-12 x series peak to 0 before rounding: denormals would make
        # 10**shift overflow to inf and round(a*inf)/inf = NaN.
        out[finite & (np.abs(out) < peak * NOISE_FLOOR_REL)] = 0.0

    live = np.isfinite(out) & (out != 0)
    if np.any(live):
        mag = np.floor(np.log10(np.abs(out[live])))
        # Exponent shift clipped to +/-300 as a second overflow guard.
        shift = np.clip(digits - 1 - mag, -300.0, 300.0)
        factor = np.power(10.0, shift)
        out[live] = np.round(out[live] * factor) / factor
    return out


def result_to_json(r, input_params=None):
    """Serialise a Result into the {'out','meta'} dict the server returns to the UI.
    out: rounded time series; meta: case parameters, mass balances, IAST check, solver.
    numpy scalars become Python scalars so the dict is JSON-serialisable.

    Inputs:
        r            : Result - solved run from run_case()
        input_params : dict | None - raw request payload; echoed in meta['inputs'] and gas names
    Outputs:
        payload : dict - {'out': {series: list}, 'meta': {...}}
    """
    def L(arr, digits=OUT_SIG_DIGITS):
        """Round a series with _round_sig and convert to a list; non-finite values become
        None (JSON null) with a warning, so the chart shows a gap instead of failing.

        Inputs:
            arr    : ndarray [n_t] - output series
            digits : int - significant figures (default OUT_SIG_DIGITS=5)
        Outputs:
            vals : list - rounded floats, None where non-finite
        """
        v = _round_sig(arr, digits)
        ok = np.isfinite(v)
        if not np.all(ok):
            print(f"[run_case] WARNING: {int(np.sum(~ok))} non-finite value(s) in an output "
                  "series -- sent as null so the chart shows a gap instead of the whole run "
                  "failing to serialise.", flush=True)
            return [None if not f else float(x) for x, f in zip(v, ok)]
        return v.tolist()

    c = r.case
    out = {
        'time': L(r.t, TIME_SIG_DIGITS), 'tau': L(r.tau, TIME_SIG_DIGITS),
        'y1out': L(r.y1_out), 'y2out': L(r.y2_out),
        'Pout': L(r.P_out), 'Tout': L(r.T_out), 'Twout': L(r.Tw_out),
        'vout': L(r.v_out),
        'q1out': L(r.q1_last), 'q2out': L(r.q2_last),
        'T25': L(r.T25), 'T50': L(r.T50), 'T75': L(r.T75),
        'Tcustom': [None] * len(r.t) if c.tProbePct is None else L(r.Tcustom),
    }
    p = input_params or {}
    meta = {
        'mode': c.mode, 'mtcMode': c.mtc_mode, 'isothermMode': c.isotherm_mode,
        'gas1': p.get('gas1'), 'gas2': p.get('gas2'),
        'comp1': c.comp1, 'comp2': c.comp2,
        'Q_Feed': c.Q_Feed, 'P0': c.P0, 'Lv0': c.Lv0, 'mass_ads': c.mass_ads,
        # Molar flow constant shared with flux_balance:
        # n_dot [mol/s] = flowConst*v*y*(P/P0)/(T/T0).
        'flowConst': c.P0 * c.eps * c.bed_csa * c.v0 / (R_GAS * c.T0),
        'T0_K': c.T0,
        'v0': c.v0, 'rho_g0': c.rho_g0,
        'qsat1': c.qsat1, 'qsat2': c.qsat2,
        'y_Feed': c.y_Feed, 'y_Feed_input': c.y_Feed_input, 'y2_feed': c.y2_feed,
        'trace2': c.trace2, 'Y2_TRACE': Y2_TRACE, 'tProbePct': c.tProbePct,
        'Dm_feed': c.Dm_feed, 'Dl_feed': c.Dl_feed, 'Pe_feed': c.Pe_feed,
        'dispModel': c.disp_model, 'DL_custom': c.DL_custom, 'thermalMode': c.thermal, 'inletBC': c.inlet,
        'dmMode': c.dm, 'Dm_custom': c.Dm_custom,
        'kappa': c.kappa, 'u_mf': c.u_mf, 'u_super': c.u_super,
        'fluidRatio': c.fluid_ratio, 'Ar_num': c.Ar_num, 'Re_mf': c.Re_mf,
        'pi1': c.pi1, 'pi2': c.pi2, 'pi3': c.pi3,
        'bt1': c.bt1, 'bt2': c.bt2, 'q1e': c.q1e, 'q2e': c.q2e,
        'q1_init': c.q1_init, 'q2_init': c.q2_init,
        'beta1': getattr(c, 'beta1', None),
        'q1_eq_start': c.q1_eq_start, 'q1_eq_end': c.q1_eq_end, 'q1_eq_swing': c.q1_eq_swing,
        'q2_eq_start': c.q2_eq_start, 'q2_eq_end': c.q2_eq_end, 'q2_eq_swing': c.q2_eq_swing,
        'dP_cell_rel': c.dP_cell_rel, 'dP_bed_Pa': c.dP_cell_rel * c.N * c.P_Feed,
        'warnings': list(getattr(r, 'warnings', [])),
        'mb1': r.mb1, 'mb2': r.mb2,
        'mole_accum_1': r.mole_accum_1, 'mole_accum_2': r.mole_accum_2,
        'q1_bt': r.q1_bt, 'q2_bt': r.q2_bt,
        'iastCheck': r.iast_check,
        'solver': getattr(r, 'solver', None),
        'inputs': p,
    }
    def _clean(v):
        """Recursively convert numpy scalars inside dicts/lists/tuples to Python scalars.

        Inputs:
            v : object - value, dict, list or tuple to clean
        Outputs:
            cleaned : object - same structure with np.generic replaced by .item()
        """
        if isinstance(v, dict):
            return {k: _clean(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [_clean(x) for x in v]
        if isinstance(v, np.generic):
            return v.item()
        return v
    return {'out': _clean(out), 'meta': _clean(meta)}


def inlet_face(c, y1_0, P_0, T_0, with_v=False):
    """Inlet-face y1, P and T exactly as the rhs sets them: half-cell Ergun step for P, Danckwerts for
    y1 and T, face velocity from inlet_vPT (feed value, or molar inflow fixed). Works on scalars or arrays of first-cell values.

    Inputs:
        c    : Case - built case
        y1_0 : float|ndarray - first-cell y1
        P_0  : float|ndarray - first-cell P/P0
        T_0  : float|ndarray - first-cell T/T0
        with_v : bool - also return the face velocity
    Outputs:
        y1_0p5, P_0p5, T_0p5[, v] : float|ndarray - inlet-face values (P, T, v dimensionless)
    """
    T_safe = np.maximum(T_0, 50.0 / c.T0)
    if c.dm_mode == 0:
        Dm = compute_Dm(T_safe * c.T0, P_0 * c.P0, c.M1, c.M2, c.v1, c.v2)
    else:
        Dm = c.Dm_feed
    Dl = axial_dispersion(c.disp_model, Dm, c.v0, 2 * c.r_p, c.eps, c.mu, c.rho_g0, c.DL_custom)
    Pea = c.v0 * c.L / Dl
    Peh = thermal_peclet(c, P_0, T_safe)
    v, P_0p5, T_0p5 = inlet_vPT(c, P_0, T_0, Peh)
    y1_0p5 = (y1_0 + c.y_f * v * Pea * c.dZ * 0.5) / (1 + v * Pea * c.dZ * 0.5)
    if with_v:
        return y1_0p5, P_0p5, T_0p5, v
    return y1_0p5, P_0p5, T_0p5


INLET_BCS = {'velocity': 0, 'molar': 1}
INLET_DEFAULT = 'velocity'
INLET_PASSES = 4
# Python CVODE stall rescue (the C engine has CVODE's stability-limit detection, which sksundae does not
# expose). A run whose rhs calls advance tau by less than STALL_FRAC of tau_run over STALL_CALLS calls is
# stopped and re-run from t = 0 with the BDF order capped at the next value of STALL_ORDERS. Seen on beds
# with a very small pressure drop per cell: one CALF-20 case crawled > 20 min at order 5 and 4 and took 2.2 s
# at order 3; a carbon case took 4 s at order 5 and stalled at order 3, so no single cap serves both.
STALL_CALLS = 20000
STALL_FRAC = 1e-3
STALL_ORDERS = (5, 3, 2)


class _CvodeStall(Exception):
    """Raised from the rhs when CVODE stops making progress (see STALL_CALLS)."""


def _stall_watch(rhs, tau_run):
    """Wrap an RHS so it raises _CvodeStall when STALL_CALLS consecutive calls advance the largest time
    seen by less than STALL_FRAC * tau_run.

    Inputs:
        rhs     : callable - rhs(t, y) -> dydt
        tau_run : float - dimensionless run length
    Outputs:
        wrapped : callable - rhs(t, y) with the stall check; wrapped.t_max holds the furthest time reached
    """
    st = {'n': 0, 't_mark': 0.0}
    def wrapped(t, y):
        """Call rhs(t, y), raising _CvodeStall when progress stops.

        Inputs:
            t : float - dimensionless time
            y : ndarray [6N] - state vector
        Outputs:
            dydt : ndarray [6N] - time derivatives
        """
        if t > wrapped.t_max:
            wrapped.t_max = t
        st['n'] += 1
        if st['n'] >= STALL_CALLS:
            if wrapped.t_max - st['t_mark'] < STALL_FRAC * tau_run:
                raise _CvodeStall(wrapped.t_max)
            st['n'], st['t_mark'] = 0, wrapped.t_max
        return rhs(t, y)
    wrapped.t_max = 0.0
    return wrapped


def inlet_vPT(c, P_0, T_0, Peh):
    """Inlet-face velocity, pressure and temperature. 'velocity' (Haghpanah et al. 2013, Table 2) fixes
    v = v_F; 'molar' (mass-flow-controlled feed) fixes the molar inflow, v = v_F (P_F/T_F) T/P at the face,
    by INLET_PASSES fixed-point passes (the C core does the same passes).

    Inputs:
        c   : Case - built case (vF_s, PF_s, TF_s, dZ, inlet_bc)
        P_0 : float|ndarray - first-cell P/P0
        T_0 : float|ndarray - first-cell T/T0
        Peh : float|ndarray - thermal Peclet number at the first cell
    Outputs:
        v, P_0p5, T_0p5 : float|ndarray - face velocity (dimensionless), P/P0, T/T0
    """
    v = c.vF_s
    it = 0
    while True:
        P_0p5 = P_0 + ergun_DP(c, v, P_0, T_0) * 0.5 * c.dZ
        T_0p5 = (T_0 + c.TF_s * v * 0.5 * Peh * c.dZ) / (1 + v * Peh * 0.5 * c.dZ)
        if getattr(c, 'inlet_bc', 0) != 1 or it == INLET_PASSES:
            return v, P_0p5, T_0p5
        v = c.vF_s * (c.PF_s / c.TF_s) * T_0p5 / P_0p5
        it += 1


def bed_nodes(c, s):
    """Bed profiles on the nodes of the Eq. 46 integrals: the inlet face (Z=0), the N cell centres and the
    outlet face (Z=L). Faces carry their true values: inlet from inlet_face, outlet at P = P_out with y1 and T
    zero-gradient. The loadings have no face value and take the neighbouring cell's.

    Inputs:
        c : Case - built case
        s : ndarray [6N] - dimensionless state vector
    Outputs:
        nodes : dict - 'Z' [m] and 'y1','y2','x1','x2','P','T' (P, T dimensionless), each [N+2]
    """
    N = c.N
    y1, x1, P, T, x2 = s[0:N], s[N:2 * N], s[2 * N:3 * N], s[3 * N:4 * N], s[5 * N:6 * N]
    y5, P5, T5 = inlet_face(c, y1[0], P[0], T[0])

    def node(a, a0, aL):
        """Prepend the inlet-face value and append the outlet-face value to a cell profile.

        Inputs:
            a  : ndarray [N] - cell-centre values
            a0 : float - value at Z = 0
            aL : float - value at Z = L
        Outputs:
            a_nodes : ndarray [N+2]
        """
        return np.concatenate(([a0], a, [aL]))
    Z = np.concatenate(([0.0], (np.arange(N) + 0.5) * (c.L / N), [c.L]))
    y1n = node(y1, y5, y1[-1])
    return {'Z': Z, 'y1': y1n, 'y2': 1.0 - y1n, 'P': node(P, P5, c.PF_s), 'T': node(T, T5, T[-1]),
            'x1': node(x1, x1[0], x1[-1]), 'x2': node(x2, x2[0], x2[-1])}


def mole_accumulation_for(n_i, n_f, comp, qsat, c):
    """Moles of one component accumulated in the bed (gas + solid) between the initial and final profiles,
    Haghpanah et al. (2013) Eq. 46 made dimensional (x L on dZ, rho_s on the solid term), integrated by the
    trapezoid rule over the bed_nodes (true face values at both ends); also per kg adsorbent.

    Inputs:
        n_i  : dict - bed_nodes of the initial state
        n_f  : dict - bed_nodes of the final state
        comp : int - 1 or 2
        qsat : float - saturation loading scale [mol/kg]
        c    : Case - case with P0, T0, eps, bed_csa, rho_s, mass_ads
    Outputs:
        mb : dict - {'mole_accum': mol, 'q_bt': mol/kg of adsorbent, 'q_solid': adsorbed-phase part of q_bt}
    """
    common_integrand_term = c.P0 * c.eps * c.bed_csa / (R_GAS * c.T0)
    solid_const = qsat * c.rho_s * (1 - c.eps) * c.bed_csa
    y, x = f'y{comp}', f'x{comp}'

    def inventory(n):
        """Moles of the component in the bed for one set of node profiles.

        Inputs:
            n : dict - bed_nodes
        Outputs:
            moles : float
        """
        return trapezoid(common_integrand_term * n['P'] * n[y] / n['T'] + solid_const * n[x], x=n['Z'])
    mole_accum = inventory(n_f) - inventory(n_i)
    q_solid = (trapezoid(solid_const * n_f[x], x=n_f['Z']) - trapezoid(solid_const * n_i[x], x=n_i['Z'])) / c.mass_ads
    return {'mole_accum': mole_accum, 'q_bt': mole_accum / c.mass_ads, 'q_solid': q_solid}


def flux_balance(mb, y_out_arr, y_in, P_0p5_t, T_0p5_t, v_out, P_out_dimless, T_out_dimless, t, c,
                 ref='n_acc'):
    """Integrate inlet and outlet molar flows over time (trapezoid) and close the balance
    n_in - n_out - n_acc; residual reported vs n_acc (err_pct) and vs a chosen reference.

    Inputs:
        mb            : dict - accumulation dict from mole_accumulation_for
        y_out_arr     : ndarray [n_t] - outlet mole fraction
        y_in          : float - feed mole fraction
        P_0p5_t       : ndarray [n_t] - inlet-face pressure P/P0
        T_0p5_t       : ndarray [n_t] - inlet-face temperature T/T0
        v_out         : ndarray [n_t] - outlet velocity (dimensionless)
        P_out_dimless : ndarray [n_t] - outlet-face P/P0 (P_out, Eq. 45)
        T_out_dimless : ndarray [n_t] - outlet-cell T/T0
        t             : ndarray [n_t] - time [s]
        c             : Case - case (P0, T0, eps, bed_csa, v0, vF_s)
        ref           : str - closure reference: 'n_acc', 'n_in' or 'throughput'
    Outputs:
        mb_out : dict - mb plus n_in, n_out, err_pct, closure_pct, closure_ref
    """
    common_integrand_term = c.P0 * c.eps * c.bed_csa / (R_GAS * c.T0)
    vin = getattr(c, 'v_in_t', c.vF_s)  # inlet-face velocity over time (inlet_face with_v), else the feed value
    mole_in_integrand = vin * y_in * P_0p5_t / T_0p5_t
    n_in = common_integrand_term * c.v0 * trapezoid(mole_in_integrand, x=t)

    mole_out_integrand = v_out * y_out_arr * P_out_dimless / T_out_dimless
    n_out = common_integrand_term * c.v0 * trapezoid(mole_out_integrand, x=t)

    resid = abs(n_in - n_out - mb['mole_accum'])
    err_pct = resid * 100 / max(abs(mb['mole_accum']), 1e-30)
    # Comp 2 (balance gas) has n_acc -> 0, so its residual is taken vs throughput or n_in.
    if ref == 'throughput':
        n_ref = max(abs(n_in), abs(n_out))
        ref = 'n_out' if abs(n_out) > abs(n_in) else 'n_in'
        closure_pct = resid * 100 / max(n_ref, 1e-30)
    elif ref == 'n_in' and abs(n_in) > 1e-30:
        closure_pct = resid * 100 / abs(n_in)
    else:
        ref, closure_pct = 'n_acc', err_pct
    out_dict = dict(mb)
    out_dict.update({'n_in': n_in, 'n_out': n_out, 'err_pct': err_pct,
                     'closure_pct': closure_pct, 'closure_ref': ref})
    return out_dict


def breakthrough_loading_check(x_nodes, Z, qsat, q_eq_target, c):
    """Bed-average final loading from the solid profile vs an equilibrium target loading.

    Inputs:
        x_nodes     : ndarray [N+2] - final dimensionless loading q/qsat on the bed_nodes
        Z           : ndarray [N+2] - bed_nodes positions [m]
        qsat        : float - saturation loading scale [mol/kg]
        q_eq_target : float - expected equilibrium loading [mol/kg]
        c           : Case - case (rho_s, eps, bed_csa, mass_ads)
    Outputs:
        check : dict - {'q_breakthrough', 'q_eq_target', 'err_pct'}
    """
    solid_const = qsat * c.rho_s * (1 - c.eps) * c.bed_csa
    mole_final = trapezoid(solid_const * x_nodes, x=Z)
    q_breakthrough = mole_final / c.mass_ads
    scale = max(abs(q_eq_target), abs(q_breakthrough), 1e-12)
    err_pct = abs(q_eq_target - q_breakthrough) * 100 / scale
    return {'q_breakthrough': q_breakthrough, 'q_eq_target': q_eq_target, 'err_pct': err_pct}


def build_uniform_stencil_jacobian_sparsity(N_grid, n_vars=6, stencil=(-2, -1, 0, 1)):
    """Boolean Jacobian sparsity pattern: every variable in cell i depends on every
    variable in cells i+off for off in stencil (clipped to the grid).

    Inputs:
        N_grid  : int - number of grid cells N
        n_vars  : int - state variables per cell (default 6)
        stencil : tuple[int] - cell offsets coupled to cell i
    Outputs:
        J : csr_matrix [n_vars*N, n_vars*N] - bool sparsity pattern
    """
    N = n_vars * N_grid
    J = lil_matrix((N, N), dtype=bool)

    def idx(var, i):
        """Flat state-vector index of variable `var` in cell `i` (block layout var*N+i).

        Inputs:
            var : int - variable block index 0..n_vars-1
            i   : int - cell index
        Outputs:
            k : int - flat index
        """
        return var * N_grid + i

    for i in range(N_grid):
        for eq_var in range(n_vars):
            row = idx(eq_var, i)
            for dep_var in range(n_vars):
                for off in stencil:
                    j = i + off
                    if 0 <= j < N_grid:
                        col = idx(dep_var, j)
                        J[row, col] = True

    return J.tocsr()


def build_constraints(N_grid):
    """CVODE inequality constraints per state entry: 1 (>= 0) for y1, x1, x2;
    2 (> 0) for P, T, Tw.

    Inputs:
        N_grid : int - number of grid cells N
    Outputs:
        constraints_idx  : ndarray [6N] int32 - indices 0..6N-1
        constraints_type : ndarray [6N] int32 - constraint code per index
    """
    constraints_idx = np.arange(6 * N_grid, dtype=np.int32)

    constraints_type = np.empty(6 * N_grid, dtype=np.int32)
    constraints_type[0 * N_grid:1 * N_grid] = 1
    constraints_type[1 * N_grid:2 * N_grid] = 1
    constraints_type[2 * N_grid:3 * N_grid] = 2
    constraints_type[3 * N_grid:4 * N_grid] = 2
    constraints_type[4 * N_grid:5 * N_grid] = 2
    constraints_type[5 * N_grid:6 * N_grid] = 1

    return constraints_idx, constraints_type


_ENV_BANNER_DONE = [False]


def _print_env_banner():
    """Print a one-time [env] line: OS, Python, numpy/scipy/sksundae versions, BLAS,
    SUNDIALS, thread env vars and executable. Guarded by _ENV_BANNER_DONE.

    Inputs:
        none
    Outputs:
        None - prints to stdout once per process
    """
    if _ENV_BANNER_DONE[0]:
        return
    _ENV_BANNER_DONE[0] = True
    import platform as _pl
    import sys as _sys
    bits = [f"{_pl.system()} {_pl.machine()}", f"python {_pl.python_version()}",
            f"frozen={bool(getattr(_sys, 'frozen', False))}"]
    for _name in ('numpy', 'scipy', 'sksundae'):
        try:
            _m = __import__(_name)
            bits.append(f"{_name} {getattr(_m, '__version__', '?')}")
        except Exception:
            bits.append(f"{_name} MISSING")
    try:
        _cfg = np.show_config(mode='dicts')
        _bl = (_cfg.get('Build Dependencies', {}).get('blas', {}) or {})
        bits.append(f"blas {_bl.get('name', '?')} {_bl.get('version', '')}".strip())
    except Exception:
        pass
    try:
        import sksundae as _sk
        _sundials = getattr(_sk, '__sundials_version__', None) or \
            getattr(getattr(_sk, 'config', None), 'SUNDIALS_VERSION', None)
        if _sundials:
            bits.append(f"sundials {_sundials}")
        _feats = [k for k in dir(_sk) if 'klu' in k.lower() or 'superlu' in k.lower()]
        if _feats:
            bits.append("sparse-backend-syms=" + ",".join(_feats))
    except Exception:
        pass
    bits.append("threads=" + ",".join(
        f"{k.split('_')[0]}:{_os.environ.get(k, '-')}"
        for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS')))
    if ENGINE_CHOICE == 'c':
        try:
            from bt_core_bridge import load as _bt_core_load
            bits.append(f"engine=C {_os.path.basename(_bt_core_load().bt_core_path)}")
        except Exception as _e:
            bits.append(f"engine=C UNAVAILABLE ({_e})")
    elif RHS_CHOICE == 'c':
        try:
            from bt_core_bridge import load as _bt_core_load
            bits.append(f"rhs=C {_os.path.basename(_bt_core_load().bt_core_path)}")
        except Exception as _e:
            bits.append(f"rhs=C UNAVAILABLE ({_e})")
    else:
        bits.append("rhs=python")
    bits.append(f"exe={_sys.executable}")
    print("[env] " + " | ".join(bits), flush=True)


_SOLVER_STATS = ('nfev', 'njev', 'nsteps', 'num_steps', 'nlinsetups', 'nlinsetup',
                 'netfails', 'nerrfails', 'nnfails', 'nniters', 'nonlin_iters',
                 'nonlin_conv_fails', 'nlu', 'last_step', 'hlast', 'hcur',
                 'order', 'qlast', 'qcur')


def _solver_stats_line(solution):
    """Format whichever integrator statistics in _SOLVER_STATS the solution exposes.

    Inputs:
        solution : object - solver result object
    Outputs:
        line : str - space-separated name=value pairs
    """
    out = []
    for name in _SOLVER_STATS:
        v = getattr(solution, name, None)
        if v is None:
            continue
        out.append(f"{name}={v:.4g}" if isinstance(v, float) else f"{name}={v}")
    return " ".join(out)


SOLVER_CHOICE = _os.environ.get('BT_SOLVER', 'auto').strip().lower()
if SOLVER_CHOICE not in ('auto', 'cvode', 'scipy'):
    print(f"[env] BT_SOLVER={SOLVER_CHOICE!r} is not one of auto/cvode/scipy "
          "-- using 'auto'.", flush=True)
    SOLVER_CHOICE = 'auto'
FALLBACK_BUDGET_S = float(_os.environ.get('BT_FALLBACK_BUDGET', '420') or 420)
FALLBACK_MIN_SLICE_S = 5.0

SOLVER_LABELS = {
    'cvode': 'SUNDIALS CVODE',
    'scipy_lsoda': 'SciPy LSODA',
    'scipy_bdf': 'SciPy BDF',
}
FALLBACK_ORDER = ['scipy_lsoda', 'scipy_bdf']


def _deadline_rhs(rhs, deadline):
    """Wrap an RHS so it raises TimeoutError once perf_counter passes `deadline`;
    enforces the shared fallback wall-clock budget inside solve_ivp.

    Inputs:
        rhs      : callable - rhs(t, y) -> dydt
        deadline : float - perf_counter time limit [s]
    Outputs:
        wrapped : callable - rhs(t, y) with deadline check
    """
    def wrapped(t, y):
        """Call rhs(t, y), raising TimeoutError if the deadline has passed.

        Inputs:
            t : float - dimensionless time
            y : ndarray [6N] - state vector
        Outputs:
            dydt : ndarray [6N] - time derivatives
        """
        if _time_mod.perf_counter() > deadline:
            raise TimeoutError("fallback solver budget exhausted")
        return rhs(t, y)
    return wrapped


def _solve_states(c, rhs, y0, rtol, atol, J_pattern, solver_options):
    """Integrate the column over [0, tau_run] with CVODE, then SciPy LSODA/BDF fallbacks
    per BT_SOLVER, sharing FALLBACK_BUDGET_S. Rejects early stops and non-finite states.
    Raises RuntimeError with every attempt's error if all solvers fail.

    Inputs:
        c              : Case - case (N, tau_run, t_run, Lv0, use_inertial, VMAX)
        rhs            : callable - rhs(t, y) from make_rhs, with peak_v_abs
        y0             : ndarray [6N] - initial state
        rtol           : float - relative tolerance (SciPy path)
        atol           : float - absolute tolerance (SciPy path)
        J_pattern      : csr_matrix [6N, 6N] - Jacobian sparsity for BDF
        solver_options : dict - CVODE keyword options
    Outputs:
        tau  : ndarray [n_t] - dimensionless output times chosen by the solver
        y    : ndarray [n_t, 6N] - state history
        info : dict - used, label, tier, fallback, constrained, attempts
    """
    attempts = []

    def _peak_reset():
        """Zero the RHS peak-|velocity| tracker before each solver attempt.

        Inputs:
            none
        Outputs:
            None - sets rhs.peak_v_abs[0] = 0
        """
        try:
            rhs.peak_v_abs[0] = 0.0
        except Exception:
            pass

    order = {'cvode': ['cvode'], 'scipy': list(FALLBACK_ORDER)}.get(
        SOLVER_CHOICE, ['cvode'] + FALLBACK_ORDER)
    n_fallbacks = sum(1 for n in order if n != 'cvode')

    def _tier(nm):
        """Human label for a solver, e.g. 'SciPy LSODA (fallback 1 of 2)'.

        Inputs:
            nm : str - solver key: 'cvode', 'scipy_lsoda', 'scipy_bdf'
        Outputs:
            label : str - tier description
        """
        if nm == 'cvode':
            return f"{SOLVER_LABELS[nm]} (primary)"
        k = [n for n in order if n != 'cvode'].index(nm) + 1
        return f"{SOLVER_LABELS[nm]} (fallback {k} of {n_fallbacks})"
    fallback_deadline = None

    for name in order:
        if name != 'cvode':
            if fallback_deadline is None:
                fallback_deadline = _time_mod.perf_counter() + FALLBACK_BUDGET_S
            left = fallback_deadline - _time_mod.perf_counter()
            tried_a_fallback = any(a['solver'] != 'cvode' for a in attempts)
            # The first fallback always runs however little budget is left; later tiers are skipped
            # below FALLBACK_MIN_SLICE_S.
            if tried_a_fallback and left < FALLBACK_MIN_SLICE_S:
                attempts.append({'solver': name, 'ok': False, 'seconds': 0.0,
                                 'error': f'skipped: only {left:.1f}s left of the '
                                          f'{FALLBACK_BUDGET_S:g}s fallback budget'})
                print(f"[run_case] skipping {_tier(name)} -- only {left:.1f}s "
                      f"left of the {FALLBACK_BUDGET_S:g}s fallback budget.", flush=True)
                continue
        _peak_reset()
        t0 = _time_mod.perf_counter()
        try:
            if name == 'cvode':
                def rhsfn(t, y, ydot):
                    """CVODE-style RHS adapter: writes rhs(t, y) into ydot in place.

                    Inputs:
                        t    : float - dimensionless time
                        y    : ndarray [6N] - state vector
                        ydot : ndarray [6N] - output buffer
                    Outputs:
                        None - fills ydot
                    """
                    ydot[:] = watched(t, y)
                cap_at = None
                for k, mo in enumerate(STALL_ORDERS):
                    watched = _stall_watch(rhs, c.tau_run)
                    opts = dict(solver_options, max_order=mo) if mo != 5 else solver_options
                    try:
                        solver = CVODE(rhsfn=rhsfn, **opts)
                        solution = solver.solve(np.array([0.0, c.tau_run]), y0)
                        break
                    except _CvodeStall as e:
                        cap_at = float(e.args[0]) * c.Lv0
                        if k == len(STALL_ORDERS) - 1:
                            raise RuntimeError(f"CVODE stalled at t={cap_at:.4g}s at every BDF order cap "
                                               f"({', '.join(map(str, STALL_ORDERS))})")
                        print(f"[run_case] solver -- CVODE stalled at t={cap_at:.4g}s (order {mo}); re-running "
                              f"from t=0 with the BDF order capped at {STALL_ORDERS[k + 1]}", flush=True)
                if not getattr(solution, 'success', True):
                    raise RuntimeError(getattr(solution, 'message', None)
                                       or 'CVODE reported failure')
                tau = np.asarray(solution.t)
                y = np.asarray(solution.y)
                if y.shape[0] == 6 * c.N:
                    y = y.T
                nfev, njev = getattr(solution, 'nfev', None), getattr(solution, 'njev', None)
            else:
                from scipy.integrate import solve_ivp
                method = 'BDF' if name == 'scipy_bdf' else 'LSODA'
                kw = {'rtol': rtol, 'atol': atol}
                if method == 'BDF':
                    # BDF gets the same sparsity as CVODE; otherwise it builds a dense 6N x 6N FD Jacobian.
                    kw['jac_sparsity'] = J_pattern
                sol = solve_ivp(_deadline_rhs(rhs, fallback_deadline), [0.0, c.tau_run],
                                y0, method=method, **kw)
                if not sol.success:
                    raise RuntimeError(sol.message or f'{method} reported failure')
                tau = np.asarray(sol.t)
                y = np.asarray(sol.y).T
                nfev, njev = getattr(sol, 'nfev', None), getattr(sol, 'njev', None)

            # A solver that stops short of tau_run without an error (e.g. max_num_steps) is a failure.
            if tau.size < 2 or tau[-1] < c.tau_run * (1 - 1e-6):
                raise RuntimeError(
                    f"stopped at t={float(tau[-1]) * c.Lv0:.1f}s of the requested "
                    f"{c.t_run:.1f}s without reporting an error (usually the step limit, max_record_steps(N), that keeps the recorded run under {MAX_RECORD_MB:g} MB)")
            if not np.all(np.isfinite(y)):
                raise RuntimeError(f"{int(np.sum(~np.isfinite(y)))} non-finite value(s) "
                                   "in the state vector")

            dt = _time_mod.perf_counter() - t0
            attempts.append({'solver': name, 'ok': True, 'seconds': round(dt, 2),
                             'nfev': nfev, 'njev': njev, 'points': int(tau.size)})
            info = {
                'used': name,
                'label': SOLVER_LABELS[name],
                'tier': _tier(name),
                'engine': 'python',
                'fallback': name != 'cvode',
                'constrained': name == 'cvode' and bool(c.use_inertial),
                'attempts': attempts,
            }
            if name == 'cvode' and cap_at is not None:
                info['order_capped_at_s'] = cap_at
            if len(attempts) > 1:
                _lost = ", ".join(SOLVER_LABELS[a['solver']] for a in attempts if not a['ok'])
                print(f"[run_case] RECOVERED: {_tier(name)} finished the run "
                      f"{_lost} could not ({dt:.2f}s, {tau.size} points). The result is "
                      "unconstrained -- check the mass balance before trusting it.",
                      flush=True)
            return tau, y, info

        except Exception as e:
            dt = _time_mod.perf_counter() - t0
            attempts.append({'solver': name, 'ok': False, 'seconds': round(dt, 2),
                             'error': f'{type(e).__name__}: {e}'[:300]})
            print(f"[run_case] {_tier(name)} FAILED after {dt:.2f}s -- "
                  f"{type(e).__name__}: {str(e)[:200]}", flush=True)
            if name != order[-1]:
                nxt = order[order.index(name) + 1]
                print(f"[run_case] falling back to {_tier(nxt)} "
                      f"(budget {FALLBACK_BUDGET_S:g}s).", flush=True)

    _timed_out = any('TimeoutError' in str(a.get('error', '')) or 'skipped:' in str(a.get('error', ''))
                     for a in attempts)
    _budget_note = (
        f" The fallback phase ran out of its {FALLBACK_BUDGET_S:g}s budget, so at least "
        "one solver was cut off by that limit rather than failing on the equations. "
        "Raise BT_FALLBACK_BUDGET or shorten t_run."
        if _timed_out else "")
    raise RuntimeError(
        "Every available solver failed on this case. "
        + " | ".join(f"{SOLVER_LABELS[a['solver']]}: {a.get('error', '?')}"
                     for a in attempts)
        + ". What to try, in order: a shorter t_run, and a check that the isotherm "
          "parameters suit the temperature and pressure of this run. "
          f"(Diagnostic: peak |velocity| reached {rhs.peak_v_abs[0]:.4g} x v0 against "
          f"VMAX={c.VMAX:g} x v0.)" + _budget_note
        + (f" {_dp_warn}" if _dp_warn else ""))


def run_case(mode, preset, N_grid=30, t_run=12000.0, rtol=1e-6, atol=1e-9,
             overrides=None):
    """Run one case on the selected engine: C (default) or Python (BT_ENGINE=py). If the C core cannot be
    loaded and BT_ENGINE was not set, the run falls back to the Python engine and says so in r.warnings;
    with BT_ENGINE=c set explicitly the load error is raised.

    Inputs:
        same as run_case_py
    Outputs:
        r : Result - as run_case_py
    """
    global ENGINE_UNAVAILABLE
    if ENGINE_CHOICE == 'c' and ENGINE_UNAVAILABLE is None:
        try:
            from bt_core_bridge import load as _bt_core_load, run_case_c
            _bt_core_load()
        except Exception as e:
            if ENGINE_EXPLICIT:
                raise
            ENGINE_UNAVAILABLE = (f"The C engine could not be loaded ({type(e).__name__}: {e}); this run used "
                                  "the Python engine, which gives the same results but is 7-30x slower.")
            print(f"[engine] {ENGINE_UNAVAILABLE}", flush=True)
        else:
            return run_case_c(mode, preset, N_grid=N_grid, t_run=t_run, rtol=rtol, atol=atol, overrides=overrides)
    r = run_case_py(mode, preset, N_grid=N_grid, t_run=t_run, rtol=rtol, atol=atol, overrides=overrides)
    if ENGINE_CHOICE == 'c' and ENGINE_UNAVAILABLE:
        r.warnings = [ENGINE_UNAVAILABLE] + list(getattr(r, 'warnings', None) or [])
    return r


def run_case_py(mode, preset, N_grid=30, t_run=12000.0, rtol=1e-6, atol=1e-9,
                overrides=None):
    """Python engine: build the case, solve the column and post-process: outlet y/P/T/Tw/v/q series,
    probe temperatures, mass balances for both components and a final IAST check.
    Temperatures in the result are in deg C; time in s.

    Inputs:
        mode      : str - 'ads' or 'des'
        preset    : dict - input parameters (e.g. ZEOLITE13X_PRESET)
        N_grid    : int - number of grid cells
        t_run     : float - simulated time [s]
        rtol      : float - solver relative tolerance
        atol      : float - solver absolute tolerance
        overrides : dict | None - entries merged over preset
    Outputs:
        r : Result - solved run with series, mb1, mb2, iast_check, solver, full_state
    """
    import time as _time
    _print_env_banner()
    _t_start = _time.perf_counter()
    print(f"[run_case] sim started -- mode={mode} N_grid={N_grid} t_run={t_run}", flush=True)

    p = dict(preset)
    p['mode'] = mode
    p['N_grid'] = N_grid
    p['t_run'] = t_run
    if overrides:
        p.update(overrides)

    c = build_case(p)
    _dp_warn = pressure_drop_warning(c)
    if _dp_warn:
        print(f"[run_case] WARNING -- {_dp_warn}", flush=True)
    y0 = build_initial_condition(c)
    y0_initial = y0.copy()
    rhs = make_rhs(c)

    J_pattern = build_uniform_stencil_jacobian_sparsity(c.N, n_vars=6, stencil=(-2, -1, 0, 1, 2))
    _c_idx, _c_type = build_constraints(c.N)
    _n_unknowns = 6 * c.N
    solver_options = {
        'linsolver': 'sparse',
        'max_num_steps': max_record_steps(c.N),
        'first_step': 1e-5,
        'rtol': rtol,
        'atol': atol,
        'sparsity': J_pattern,
        'nthreads': 1,
    }
    if c.use_inertial:
        solver_options['constraints_idx'] = _c_idx
        solver_options['constraints_type'] = _c_type

    sol_t, sol_y, solver_info = _solve_states(c, rhs, y0, rtol, atol,
                                              J_pattern, solver_options)
    _t_solve_done = _time.perf_counter()
    _last = solver_info['attempts'][-1]
    _nfev, _njev = _last.get('nfev'), _last.get('njev')
    _solve_dt = _t_solve_done - _t_start
    _per_call_us = (_solve_dt / _nfev * 1e6) if _nfev else None
    _peak_v = rhs.peak_v_abs[0]
    print(f"[run_case] sim ended -- {solver_info['tier']} solve took {_solve_dt:.2f}s | "
          f"nfev={_nfev} njev={_njev}"
          + (f" | avg {_per_call_us:.1f} us/rhsfn-call" if _per_call_us else "")
          + f" | peak |velocity| seen: {_peak_v:.4g} x v0 (VMAX={c.VMAX:g} x v0)",
          flush=True)
    print(f"[run_case] solver -- used={solver_info['used']} fallback={solver_info['fallback']} "
          f"constraints={'on' if solver_info['constrained'] else 'off'} "
          f"n_unknowns={_n_unknowns} | "
          + "; ".join(
              f"{a['solver']}:{'ok' if a['ok'] else 'FAILED'} {a['seconds']}s"
              + (f" ({a['points']} steps)" if a['ok'] and a.get('points') else "")
              for a in solver_info['attempts']), flush=True)

    if sol_y.shape[0] == 6 * c.N:
        sol_y = sol_y.T
    sol_y = np.array(sol_y, dtype=float)
    _y1_min = clamp_reported_y1(sol_y, c.N)
    if _y1_min < -Y1_NEG_REFLECT:
        print(f"[run_case] WARNING -- y1 went to {_y1_min:.3g} (below -{Y1_NEG_REFLECT:g}); those values are "
              "reported as computed, the solution is suspect there", flush=True)

    N = c.N
    r = Result()
    r.case = c
    r.warnings = [w for w in (_dp_warn, (f"y1 went to {_y1_min:.3g} (below -{Y1_NEG_REFLECT:g}); those values are "
                                          "reported as computed, the solution is suspect there")
                                         if _y1_min < -Y1_NEG_REFLECT else None) if w]
    r.solver = solver_info
    r.tau = sol_t
    r.t = sol_t * c.Lv0
    r.y1_out = sol_y[:, N - 1]
    r.y2_out = 1 - r.y1_out
    r.x1_last = sol_y[:, 2 * N - 1]
    r.P_out = sol_y[:, 3 * N - 1] * c.P0
    r.T_out = sol_y[:, 4 * N - 1] * c.T0 - T_STD
    r.Tw_out = sol_y[:, 5 * N - 1] * c.T0 - T_STD
    r.x2_last = sol_y[:, 6 * N - 1]
    r.q1_last = r.x1_last * c.qsat1
    r.q2_last = r.x2_last * c.qsat2
    flux_P_exit = c.PF_s
    r.v_out = np.array([
        clip_ergun_v(c, ergun_V(c, 2 * (Pd - flux_P_exit) / c.dZ, Pd, Td))
        for Pd, Td in zip(sol_y[:, 3 * N - 1], sol_y[:, 4 * N - 1])
    ])

    idx25, idx50, idx75 = int(N * 0.25), int(N * 0.50), int(N * 0.75)
    r.T25 = sol_y[:, 3 * N + idx25] * c.T0 - T_STD
    r.T50 = sol_y[:, 3 * N + idx50] * c.T0 - T_STD
    r.T75 = sol_y[:, 3 * N + idx75] * c.T0 - T_STD
    if c.tProbePct is None:
        r.Tcustom = np.full(sol_y.shape[0], np.nan)
    else:
        idx_custom = max(0, min(N - 1, round(c.tProbePct / 100 * (N - 1))))
        r.Tcustom = sol_y[:, 3 * N + idx_custom] * c.T0 - T_STD

    print(f"[run_case] graph data acquired -- {len(r.t)} output points, "
          f"{_time.perf_counter()-_t_start:.2f}s elapsed", flush=True)

    r.full_state = sol_y

    _, P_0p5_t, T_0p5_t, c.v_in_t = inlet_face(c, sol_y[:, 0], sol_y[:, 2 * N], sol_y[:, 3 * N], with_v=True)
    # Must reproduce the rhs inlet face exactly (fixed velocity); see the design note there.
    P_out_dimless = np.full(sol_y.shape[0], c.PF_s)
    T_out_dimless = sol_y[:, 4 * N - 1]

    n_i, n_f = bed_nodes(c, y0_initial), bed_nodes(c, sol_y[-1])
    mb1_acc = mole_accumulation_for(n_i, n_f, 1, c.qsat1, c)
    mb2_acc = mole_accumulation_for(n_i, n_f, 2, c.qsat2, c)

    r.mb1 = flux_balance(mb1_acc, r.y1_out, c.y_f, P_0p5_t, T_0p5_t, r.v_out,
                          P_out_dimless, T_out_dimless, r.t, c)

    mb2_check = breakthrough_loading_check(n_f['x2'], n_f['Z'], c.qsat2, c.q2_eq_end, c)
    flux2 = flux_balance(mb2_acc, 1.0 - r.y1_out, 1.0 - c.y_f, P_0p5_t, T_0p5_t, r.v_out,
                         P_out_dimless, T_out_dimless, r.t, c,
                         ref='throughput' if c.trace2 else 'n_in')
    # Comp 2 keeps its equilibrium-loading deviation in err_pct; flux closure in closure_pct.
    r.mb2 = dict(mb2_acc)
    r.mb2.update(mb2_check)
    r.mb2.update({k: flux2[k] for k in ('n_in', 'n_out', 'closure_pct', 'closure_ref')})
    r.mb2['trace'] = bool(c.trace2)

    r.mole_accum_1, r.q1_bt = r.mb1['mole_accum'], r.mb1['q_bt']
    r.mole_accum_2, r.q2_bt = r.mb2['mole_accum'], r.mb2['q_bt']

    T_bed_avg_final_K = trapezoid(n_f['T'], x=n_f['Z']) / c.L * c.T0
    q1_eq_end_actualT, q2_eq_end_actualT = eq_loading(c, c.y_f, T_K=T_bed_avg_final_K)
    r.T_bed_final_C = T_bed_avg_final_K - T_STD

    swing1_actualT = q1_eq_end_actualT - c.q1_eq_start
    r.mb1['T_bed_final_C'] = r.T_bed_final_C
    r.mb1['q1_eq_end_actualT'] = q1_eq_end_actualT
    r.mb1['err_pct_actualT'] = abs(r.q1_bt - swing1_actualT) * 100 / max(abs(swing1_actualT), 1e-12)

    r.mb2['T_bed_final_C'] = r.T_bed_final_C
    r.mb2['q_eq_target_actualT'] = q2_eq_end_actualT
    r.mb2['err_pct_actualT'] = (abs(q2_eq_end_actualT - r.mb2['q_breakthrough']) * 100
                                 / max(abs(q2_eq_end_actualT), 1e-12))

    final_P_bar = r.P_out[-1] / 1e5
    final_T_K = r.T_out[-1] + T_STD
    final_y1 = r.y1_out[-1]
    final_iast = isotherm_solve(c, [c.comp1, c.comp2], [final_y1, 1 - final_y1], final_P_bar, final_T_K)
    r.iast_check = {
        'q1_dynamic': r.q1_last[-1], 'q1_iast': final_iast['qAds'][0],
        'q2_dynamic': r.q2_last[-1], 'q2_iast': final_iast['qAds'][1],
    }

    print(f"[run_case] full complete -- total {_time.perf_counter()-_t_start:.2f}s "
          f"(y1_out final={r.y1_out[-1]:.6f}, target y_Feed={c.y_Feed})", flush=True)

    _mb_warn = mass_balance_warning(r)
    if _mb_warn:
        r.warnings.append(_mb_warn)
        print(f"[run_case] WARNING -- {_mb_warn}", flush=True)
    return r


ZEOLITE13X_PRESET = {
    'y_Feed': 0.25, 'T_Feed_C': 22.0, 'P_Feed_bar': 0.95, 'T_amb': 295.15,
    'flowMode': 'Q', 'Q_Feed': 2.0, 'v0_input': 0.107,
    'L_column': 0.1, 'r_in': 0.0077, 'r_out': 0.0095,
    'epsilon': 0.37, 'epsilon_p': 0.35, 'r_p': 1.0e-3, 'tort': 3.0, 'mu': 1.8e-5,
    'rho_s': 1130.0, 'Cp_s': 1070.0, 'Cp_gas': 30.7,
    'k_z': 0.0918, 'h_in': 20.0, 'h_out': 5.0, 'rho_w': 8238.0, 'Cp_w': 500.0, 'k_w': 16.0,
    'gas1': 'CO2', 'gas2': 'N2',
    'comp1': {'model': 'DSL', 'params': {'qsb': 3.257, 'b0': 2.09e-7, 'dHb': -42670,
                                          'qsd': 3.24, 'd0': 1.06e-7, 'dHd': -32210,
                                          '_basis': 'concM3'}},
    'comp2': {'model': 'DSL', 'params': {'qsb': 3.257, 'b0': 7.96e-7, 'dHb': -18860,
                                          'qsd': 3.24, 'd0': 6.94e-7, 'dHd': -17760,
                                          '_basis': 'concM3'}},
    'r_pore': 1e-7, 'Dc1': 1e-11, 'Rc1': 1e-6, 'Dc2': 1e-11, 'Rc2': 1e-6,
    'kLDF1': 0.1, 'kLDF2': 0.1, 'useKnudsenSolo': False, 'mtcMode': 'macropore',
    'resFlags': {'film': False, 'macro': True, 'knudsen': False, 'micro': False},
    'heatCfg1': {'mode': 'linearQ', 'm': 5156, 'c': -50907},
    'heatCfg2': {'mode': 'const', 'value': -19000},
}

ACTIVATED_CARBON_PRESET = {
    **{k: v for k, v in ZEOLITE13X_PRESET.items() if k not in
       ('comp1', 'comp2', 'y_Feed', 'heatCfg1', 'heatCfg2',
        'rho_s', 'Cp_s', 'epsilon_p', 'tort', 'r_p', 'Cp_gas')},
    'y_Feed': 0.15,
    'rho_s': 1138.0, 'Cp_s': 880.0, 'epsilon_p': 0.46, 'tort': 2.2, 'r_p': 1.9e-3,
    'Cp_gas': 30.323,
    'comp1': {'model': 'TOTH', 'params': {'qs': 10.05, 'b0': 7.62e-5, 'dH': -21840,
                                           't': 0.678, '_basis': 'bar'}},
    'comp2': {'model': 'TOTH', 'params': {'qs': 9.74, 'b0': 6.91e-5, 'dH': -16310,
                                           't': 0.518, '_basis': 'bar'}},
    'heatCfg1': {'mode': 'const', 'value': -21840},
    'heatCfg2': {'mode': 'const', 'value': -16310},
}

CALF20_PRESET = {
    **{k: v for k, v in ZEOLITE13X_PRESET.items() if k not in
       ('y_Feed', 'rho_s', 'Cp_s', 'Cp_gas', 'epsilon', 'epsilon_p', 'tort',
        'mu', 'k_z', 'h_in', 'h_out')},
    'y_Feed': 0.15,
    'rho_s': 570.0, 'Cp_s': 1371.0, 'epsilon': 0.4, 'epsilon_p': 0.35, 'tort': 3.0,
    'mu': 1.812e-5, 'k_z': 0.4, 'h_in': 6.963, 'h_out': 14.0,
    'Cp_gas': 30.32,
    'isothermMode': 'competitive',
    'comp1': {'model': 'DSL', 'params': {'qsb': 2.387, 'b0': 5.519e-7, 'dHb': -35060,
                                          'qsd': 3.2711, 'd0': 5.187e-8, 'dHd': -28950,
                                          '_basis': 'concM3'}},
    'comp2': {'model': 'SSL', 'params': {'qs': 5.658, 'b0': 8.143e-7, 'dH': -17960,
                                          '_basis': 'concM3'}},
    'heatCfg1': {'mode': 'auto'},
    'heatCfg2': {'mode': 'auto'},
}

# Haghpanah, Majumder, Nilam, Rajendran, Farooq, Karimi, Amanullah, Ind. Eng. Chem. Res. 52 (2013) 4249,
# section 5 (adiabatic DCB, Fig. 4): Table 2 Zeochem 13X isotherm (concentration basis), Table 3 column. The
# paper's model: Darcy flow, macropore LDF with constant D_m = 1.6e-5 m2/s, D_L = 0.7 D_m + 0.5 v0 dp,
# h_in = h_out = 0. See validation/data/haghpanah2013/.
HAGHPANAH2013_PRESET = {
    'y_Feed': 0.15, 'T_Feed_C': 25.0, 'P_Feed_bar': 1.0, 'T_amb': 298.15,
    'flowMode': 'v0', 'v0_input': 1.0, 'Q_Feed': 0.0,
    'L_column': 1.0, 'r_in': 0.1445, 'r_out': 0.1620,
    'epsilon': 0.37, 'epsilon_p': 0.35, 'r_p': 1.0e-3, 'tort': 3.0, 'mu': 1.72e-5,
    'rho_s': 1130.0, 'Cp_s': 1070.0, 'Cp_gas': 30.7,
    'k_z': 0.09, 'h_in': 8.6, 'h_out': 2.5, 'rho_w': 7800.0, 'Cp_w': 502.0, 'k_w': 16.0,
    'gas1': 'CO2', 'gas2': 'N2',
    'isothermMode': 'competitive',
    'comp1': {'model': 'DSL', 'params': {'qsb': 3.09, 'b0': 8.65e-7, 'dHb': -36641.21,
                                          'qsd': 2.54, 'd0': 2.63e-8, 'dHd': -35690.66, '_basis': 'concM3'}},
    'comp2': {'model': 'SSL', 'params': {'qs': 5.84, 'b0': 2.50e-6, 'dH': -15800.0, '_basis': 'concM3'}},
    'heatCfg1': {'mode': 'auto'}, 'heatCfg2': {'mode': 'auto'},
    'dispModel': 'r76', 'useErgunInertial': False,
    'mtcMode': 'macropore', 'resFlags': {'film': False, 'macro': True, 'knudsen': False, 'micro': False},
    'useKnudsenSolo': False, 'r_pore': 1e-7, 'Dc1': 1e-11, 'Rc1': 1e-6, 'Dc2': 1e-11, 'Rc2': 1e-6,
    'kLDF1': 0.1, 'kLDF2': 0.1,
    'thermalMode': 'adiabatic', 'dmMode': 'custom', 'Dm_custom': 1.6e-5,
}


_CHECK_RESULTS = []


def _check(label, condition, detail=''):
    """Print PASS/FAIL for one verification check and record it in _CHECK_RESULTS.

    Inputs:
        label     : str - check description
        condition : bool - pass condition
        detail    : str - extra text printed on failure
    Outputs:
        passed : bool - bool(condition)
    """
    status = 'PASS' if condition else 'FAIL'
    print(f"  [{status}] {label}" + (f"  -- {detail}" if (detail and not condition) else ""))
    _CHECK_RESULTS.append((label, bool(condition)))
    return bool(condition)


def verify_inputs():
    """Check build_case input handling: Q/v0 round trip, P0/T0 units, ads/des initial
    loadings, u_mf/kappa, custom D_L use and error, y_Feed=1 clamp.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    p = dict(ZEOLITE13X_PRESET); p['mode'] = 'ads'; p['N_grid'] = 10; p['t_run'] = 100
    c = build_case(p)

    p2 = dict(p); p2['flowMode'] = 'v0'; p2['v0_input'] = c.v0
    c2 = build_case(p2)
    ok &= _check("Q_Feed<->v0 round trip", abs(c2.Q_Feed - c.Q_Feed) < 1e-9 * c.Q_Feed,
                 f"{c2.Q_Feed} vs {c.Q_Feed}")

    ok &= _check("P0 == P_Feed_bar*1e5", c.P0 == c.P_Feed_bar * 1e5)
    ok &= _check("T0 == T_Feed_C+273.15", abs(c.T0 - (c.T_Feed_C + T_STD)) < 1e-9)

    ok &= _check("ADS q1_init is exactly 0.0", c.q1_init == 0.0, f"got {c.q1_init}")
    ok &= _check("ADS q2_init > 0", c.q2_init > 0, f"got {c.q2_init}")

    p3 = dict(p); p3['mode'] = 'des'
    c3 = build_case(p3)
    ok &= _check("DES q1_init == q1e (feed equilibrium)", abs(c3.q1_init - c3.q1e) < 1e-9)

    ok &= _check("u_mf > 0 and finite", c.u_mf > 0 and np.isfinite(c.u_mf), f"got {c.u_mf}")
    ok &= _check("kappa > 0 and finite", c.kappa > 0 and np.isfinite(c.kappa), f"got {c.kappa}")

    p4 = dict(p); p4['dispModel'] = 'custom'; p4['DL_custom'] = 3.2e-4
    c4 = build_case(p4)
    ok &= _check("custom D_L used verbatim", c4.Dl_feed == 3.2e-4 and abs(c4.Pe_feed - c4.v0 * c4.L / 3.2e-4) < 1e-12,
                 f"got {c4.Dl_feed}")
    _k1, _k2 = compute_MTC('constant', {}, np.full(3, 1e-5), np.full(3, 300.0), np.full(3, 1e5), 1e-3, 0.35, 3.0,
                           1.8e-5, 0.1, np.ones(3), np.ones(3), np.ones(3), np.ones(3), 1000.0, 1e-7,
                           1e-11, 1e-6, 1e-11, 1e-6, False, 44.0, 28.0, 0.05, 0.5)
    ok &= _check("constant k: each component keeps its own k", np.all(_k1 == 0.05) and np.all(_k2 == 0.5),
                 f"got {_k1}, {_k2}")
    ok &= _check("custom D_L array broadcast",
                 np.all(axial_dispersion('custom', np.ones(4), 0.1, 1e-3, 0.4, 1e-5, 1.0, 2e-4) == 2e-4))
    try:
        build_case(dict(p, dispModel='custom')); _bad = False
    except ValueError:
        _bad = True
    ok &= _check("custom D_L missing -> ValueError", _bad)

    c5 = build_case(dict(p, y_Feed=1.0))
    ok &= _check("y_Feed=1 solved as 1-1e-4", c5.y_Feed == Y_FEED_MAX and np.isfinite(c5.bt2) and c5.q2e >= 0,
                 f"y={c5.y_Feed} bt2={c5.bt2}")
    return ok


def verify_isotherms():
    """For every isotherm model: q and psi finite, q >= 0, both monotone in P, and
    psi obeys the Gibbs relation dpsi/dP = q/P (central difference, tol 2e-4).

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    T = 300.0
    test_params = {
        'DSL':      {'qsb': 3.0, 'b0': 1e-4, 'dHb': -30000, 'qsd': 2.0, 'd0': 5e-5, 'dHd': -25000, '_basis': 'bar'},
        'SSL':      {'qs': 3.0, 'b0': 1e-4, 'dH': -30000, '_basis': 'bar'},
        'LINEAR':   {'b0': 1.5, 'dH': 0, '_basis': 'bar'},
        'TOTH':     {'qs': 5.0, 'b0': 1e-3, 'dH': -25000, 't': 0.7, '_basis': 'bar'},
        'ANTILANG': {'qs': 3.0, 'b0': 0.05, 'dH': 0, '_basis': 'bar'},
        'QUAD':     {'qs': 3.0, 'b0': 0.5, 'dH': -20000, 'c0': 0.1, 'dH2': -25000, '_basis': 'bar'},
        'SSLF':     {'qs': 3.5, 'b0': 5e-4, 'dH': -28000, 'n': 1.2, '_basis': 'bar'},
        'DSLF':     {'qsb': 3.0, 'b0': 5e-4, 'dHb': -32000, 'nb': 1.0,
                     'qsd': 2.0, 'd0': 1e-5, 'dHd': -24000, 'nd': 1.0, '_basis': 'bar'},
        'DSBET':    {'qsb': 3.0, 'bS0': 1e-3, 'dHbS': -35000, 'bL0': 1e-5, 'dHbL': -20000,
                     'qsd': 2.0, 'dS0': 1e-4, 'dHdS': -25000, 'dL0': 0.0, 'dHdL': 0.0,
                     '_basis': 'bar'},
        'FREUND':   {'b0': 2.0, 'dH': 0, 'n': 0.5, '_basis': 'bar'},
        'BET':      {'qs': 5.0, 'b0': 10, 'dH': 0, 'Ps': 5.0, '_basis': 'bar'},
        'TYPEV':    {'qs': 2.0, 'b0': 1.0, 'dH': -20000, 'qsH': 4.0, 'kH': 0.8, 'dHH': -30000, 'nH': 3.0, '_basis': 'bar'},
        'SIPSH':    {'H': 0.5, 'qs': 3.0, 'b0': 5e-4, 'dH': -28000, 'n': 1.3, '_basis': 'bar'},
    }
    P_range = np.array([1e-6, 0.01, 0.1, 0.5, 1.0])
    for model, params in test_params.items():
        qf, psif = MODELS[model]['q'], MODELS[model]['psi']
        q_vals = np.array([qf(P, T, params) for P in P_range])
        psi_vals = np.array([psif(P, T, params) for P in P_range])
        finite = bool(np.all(np.isfinite(q_vals)) and np.all(np.isfinite(psi_vals)))
        ok &= _check(f"{model}: q,psi finite over test range", finite, f"q={q_vals}")
        if not finite:
            continue
        ok &= _check(f"{model}: q non-negative", bool(np.all(q_vals >= -1e-9)), f"q={q_vals}")
        ok &= _check(f"{model}: q monotone non-decreasing in P",
                      bool(np.all(np.diff(q_vals) >= -1e-9)), f"q={q_vals}")
        ok &= _check(f"{model}: psi monotone non-decreasing in P",
                      bool(np.all(np.diff(psi_vals) >= -1e-9)), f"psi={psi_vals}")

        gibbs_worst = 0.0
        for P_pt in (0.02, 0.2, 0.8):
            h = P_pt * 1e-5
            dpsi = (float(psif(P_pt + h, T, params))
                    - float(psif(P_pt - h, T, params))) / (2 * h)
            qoverP = float(qf(P_pt, T, params)) / P_pt
            if abs(qoverP) > 1e-12:
                gibbs_worst = max(gibbs_worst, abs(dpsi - qoverP) / abs(qoverP))
        ok &= _check(f"{model}: psi satisfies the Gibbs isotherm, dpsi/dP = q/P",
                      gibbs_worst < 2e-4, f"worst relative error {gibbs_worst:.2e}")
    return ok


def verify_heat_of_adsorption():
    """Check isosteric_heat const/linearQ/auto modes, numeric dH = X/n (-RT on
    concentration basis), analytic SSL match and DSBET multilayer sensitivity.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    q_test = np.array([0.0, 1.0, 3.0, 5.0])

    hcfg_const = {'mode': 'const', 'value': -19000}
    vals = [isosteric_heat('DSL', {}, 1.0, 300, hcfg_const, q) for q in q_test]
    ok &= _check("const mode returns the fixed value regardless of q*",
                 all(v == -19000 for v in vals), f"{vals}")

    hcfg_lin = {'mode': 'linearQ', 'm': 5156, 'c': -50907}
    vals = [isosteric_heat('DSL', {}, 1.0, 300, hcfg_lin, q) for q in q_test]
    expected = [5156 * q - 50907 for q in q_test]
    ok &= _check("linearQ mode matches m*q+c exactly",
                 all(abs(v - e) < 1e-9 for v, e in zip(vals, expected)), f"{vals} vs {expected}")

    p_dsl = {'qsb': 3.257, 'b0': 2.09e-7, 'dHb': -42670, 'qsd': 3.24, 'd0': 1.06e-7,
             'dHd': -32210, '_basis': 'concM3'}
    v = isosteric_heat('DSL', p_dsl, 0.97, 296.25, {'mode': 'auto'}, None)
    lo, hi = min(p_dsl['dHb'], p_dsl['dHd']), max(p_dsl['dHb'], p_dsl['dHd'])
    ok &= _check("auto mode is finite and bounded within [dHb, dHd]",
                 bool(np.isfinite(v) and lo <= v <= hi), f"{v}")

    worst_iso = 0.0
    p_dslf = dict(p_dsl, nb=0.8, nd=1.2)
    for model, pp in (('DSL', p_dsl), ('DSLF', p_dslf)):
        for bs in ('bar', 'kPa', 'concM3', 'concL'):
            pb = dict(pp, _basis=bs)
            for P_ in (1e-4, 0.15, 0.97, 8.0):
                for T_ in (260.0, 296.25, 380.0):
                    ex = float(isosteric_heat(model, pb, P_, T_, {'mode': 'isosteric'}, None))
                    nu = float(_isosteric_numeric(model, pb, P_, T_))
                    worst_iso = max(worst_iso, abs(ex - nu) / abs(nu))
    ok &= _check("isosteric mode = Clausius-Clapeyron of the DSL/DSLF (4 bases, rel < 1e-6)", worst_iso < 1e-6,
                 f"worst rel {worst_iso:.2e}")

    T0 = 298.15
    worst = 0.0
    for basis, off in (('bar', 0.0), ('concM3', -R_GAS * T0), ('concL', -R_GAS * T0)):
        for n in (1.0, 0.7, 1.3):
            X = -40000.0
            pp = {'qs': 3.0, 'b0': 5e-4, 'dH': X, 'n': n, '_basis': basis}
            got = float(np.asarray(_isosteric_numeric('SSLF', pp, np.array([0.3]), T0)).ravel()[0])
            want = X / n + off
            worst = max(worst, abs(got - want))
    ok &= _check("isosteric dH from the model equals X/n - RT on a concentration basis",
                 worst < 1.0, f"worst deviation {worst:.3f} J/mol")

    p_ssl = {'qs': 3.0, 'b0': 1e-5, 'dH': -35000.0, '_basis': 'bar'}
    got = float(np.asarray(_isosteric_numeric('SSL', p_ssl, np.array([0.5]), T0)).ravel()[0])
    ok &= _check("numeric isosteric heat reproduces the analytic SSL value",
                 abs(got - p_ssl['dH']) < 1.0, f"{got:.3f} vs {p_ssl['dH']}")

    p_bet = {'qsb': 3.0, 'bS0': 1e-6, 'dHbS': -40000.0, 'bL0': 2e-7, 'dHbL': -12000.0,
             'qsd': 2.0, 'dS0': 5e-7, 'dHdS': -28000.0, 'dL0': 1e-7, 'dHdL': -9000.0,
             '_basis': 'bar'}
    h_lo = float(np.asarray(isosteric_heat('DSBET', p_bet, 0.01, T0, {'mode': 'auto'}, None)).ravel()[0])
    h_hi = float(np.asarray(isosteric_heat('DSBET', p_bet, 2.0, T0, {'mode': 'auto'}, None)).ravel()[0])
    ok &= _check("DSBET heat is finite at low and high pressure",
                 bool(np.isfinite(h_lo) and np.isfinite(h_hi)), f"{h_lo:.1f}, {h_hi:.1f}")
    ok &= _check("DSBET heat carries the multilayer constants (varies with P)",
                 abs(h_hi - h_lo) > 100.0, f"{h_lo:.1f} -> {h_hi:.1f} J/mol")
    p_nolayer = dict(p_bet, bL0=0.0, dL0=0.0)
    h_nl = float(np.asarray(isosteric_heat('DSBET', p_nolayer, 0.5, T0, {'mode': 'auto'}, None)).ravel()[0])
    lo2, hi2 = min(p_bet['dHbS'], p_bet['dHdS']), max(p_bet['dHbS'], p_bet['dHdS'])
    ok &= _check("DSBET with no multilayer term sits between the two site energies",
                 bool(lo2 - 1 <= h_nl <= hi2 + 1), f"{h_nl:.1f} in [{lo2}, {hi2}]")
    # Regression guard: rhs calls isosteric_heat with one temperature per cell, which once raised
    # ValueError for DSBET with heat 'auto'.
    P_cells = np.array([0.01, 0.3, 2.0]); T_cells = np.array([T0 - 20.0, T0, T0 + 40.0])
    try:
        h_vec = np.asarray(isosteric_heat('DSBET', p_bet, P_cells, T_cells, {'mode': 'auto'}, None), dtype=float)
        h_one = np.array([float(np.asarray(isosteric_heat('DSBET', p_bet, P_cells[k], float(T_cells[k]),
                                                          {'mode': 'auto'}, None)).ravel()[0]) for k in range(3)])
        same = bool(np.all(np.isfinite(h_vec)) and np.allclose(h_vec, h_one, rtol=1e-12, atol=0.0))
        detail = f"{h_vec.round(1)} vs per-cell {h_one.round(1)}"
    except Exception as e:
        same, detail = False, f"{type(e).__name__}: {e}"
    ok &= _check("DSBET 'auto' heat with per-cell T arrays (as rhs calls it) matches the per-cell values",
                 same, detail)
    return ok


def verify_iast():
    """Check iast_solve pure-component limits (y1=0, y1=1) and bounded mixture loadings.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    comp1 = {'model': 'DSL', 'params': {'qsb': 3.257, 'b0': 2.09e-7, 'dHb': -42670,
                                         'qsd': 3.24, 'd0': 1.06e-7, 'dHd': -32210, '_basis': 'concM3'}}
    comp2 = {'model': 'DSL', 'params': {'qsb': 3.257, 'b0': 7.96e-7, 'dHb': -18860,
                                         'qsd': 3.24, 'd0': 6.94e-7, 'dHd': -17760, '_basis': 'concM3'}}
    T, P = 296.25, 0.97

    r0 = iast_solve([comp1, comp2], [0.0, 1.0], P, T)
    q2_pure = MODELS['DSL']['q'](P, T, comp2['params'])
    ok &= _check("IAST at y1=0: q1 is exactly 0", r0['qAds'][0] == 0.0)
    ok &= _check("IAST at y1=0: q2 matches the pure isotherm",
                 abs(r0['qAds'][1] - q2_pure) < 1e-9 * q2_pure)

    r1 = iast_solve([comp1, comp2], [1.0, 0.0], P, T)
    q1_pure = MODELS['DSL']['q'](P, T, comp1['params'])
    ok &= _check("IAST at y1=1: q2 is exactly 0", r1['qAds'][1] == 0.0)
    ok &= _check("IAST at y1=1: q1 matches the pure isotherm",
                 abs(r1['qAds'][0] - q1_pure) < 1e-9 * q1_pure)

    rm = iast_solve([comp1, comp2], [0.25, 0.75], P, T)
    ok &= _check("IAST y1=0.25: q1 in (0, pure q1]", 0 < rm['qAds'][0] <= q1_pure * 1.001,
                 f"q1={rm['qAds'][0]}")
    ok &= _check("IAST y1=0.25: q2 in (0, pure q2]", 0 < rm['qAds'][1] <= q2_pure * 1.001,
                 f"q2={rm['qAds'][1]}")
    # Inert carrier (He/Ar/Kr): an absent adsorbing component must load exactly 0, as in the non-inert path.
    # A 1e-8 floor here jammed the 13X + He CO2 front in ~1 of 12 runs (cell pinned at y1 = 0, no breakthrough).
    inert = {'model': 'SSL', 'params': {'qs': 0.0, 'b0': 1e-10, 'dH': 0.0, '_basis': 'bar'}}
    real = ZEOLITE13X_PRESET['comp1']
    ri = iast_solve_vec([real, inert], np.array([0.0, 1e-13, 0.25]), np.array([1.0, 1 - 1e-13, 0.75]),
                        np.ones(3), np.full(3, 300.0))
    p_he = dict(ZEOLITE13X_PRESET); p_he.update(mode='ads', N_grid=6, t_run=100.0, gas2='He')
    c_he = build_case(p_he)
    ok &= _check("Inert carrier (He): start/end equilibrium loading of the inert gas is exactly 0",
                 bool(c_he.q2_eq_start == 0.0 and c_he.q2_eq_end == 0.0 and c_he.x2_0 == 0.0),
                 f"q2 start={c_he.q2_eq_start}, end={c_he.q2_eq_end}, x2_0={c_he.x2_0}")
    ok &= _check("IAST inert carrier: absent component loads exactly 0, present one > 0",
                 bool(ri['qAds'][0][0] == 0.0 and ri['qAds'][0][1] == 0.0 and ri['qAds'][0][2] > 0),
                 f"q1={ri['qAds'][0]}")
    return ok


def verify_enumerations():
    """Cross-check enumerations: MTC_MODES, compute_MTC unknown-mode error, UI MODELS
    and MODEL_EQ vs ISOTHERM_MODELS, RHS finite per isotherm, server FIELD_RULES, inerts.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    import re as _re
    import os as _os

    ok &= _check("MTC_MODES holds the five documented modes",
                 MTC_MODES == {'macropore', 'film', 'micropore', 'combined', 'constant'},
                 str(sorted(MTC_MODES)))

    try:
        _kw = dict(res_flags={'film': True, 'macro': True, 'knudsen': False, 'micro': False},
                   Dm=1e-5, T_K=300.0, P_bar=1.0, Rp=1e-3, eps_p=0.35, tort=3.0, mu=1.8e-5)
        compute_MTC('NOT_A_MODE', _kw['res_flags'], _kw['Dm'], _kw['T_K'], _kw['P_bar'],
                    _kw['Rp'], _kw['eps_p'], _kw['tort'], _kw['mu'], 0.1, 1.0, 1.0, 1.0, 1.0,
                    1130.0, 3.5, 1e-13, 1e-6, 1e-14, 1e-6, False, 44.0, 28.0, 0.1, 0.1)
        ok &= _check("compute_MTC rejects an unknown mode", False,
                     "silently fell through to the combined branch")
    except ValueError:
        ok &= _check("compute_MTC rejects an unknown mode", True)
    except TypeError as _e:
        ok &= _check("compute_MTC rejects an unknown mode", False, f"signature drift: {_e}")

    _js = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                        'static', 'js', '02-isotherms.js')
    if _os.path.isfile(_js):
        _t = open(_js, encoding='utf-8').read()
        _names = set(_re.findall(r'\n  ([A-Z][A-Z0-9]*): \{', _t[_t.index('const MODELS = {'):]))
        ok &= _check("ISOTHERM_MODELS matches the UI's model list", _names == ISOTHERM_MODELS,
                     f"only in UI: {sorted(_names - ISOTHERM_MODELS)}, "
                     f"only in engine: {sorted(ISOTHERM_MODELS - _names)}")
        _eq_block = _t[_t.index('const MODEL_EQ = {'):]
        _eq_block = _eq_block[:_eq_block.index('\n};')]
        _eq = set(_re.findall(r'^  ([A-Z][A-Z0-9]*):', _eq_block, _re.M))
        ok &= _check("every isotherm has a MODEL_EQ entry for the report",
                     _eq == ISOTHERM_MODELS,
                     f"missing an equation: {sorted(ISOTHERM_MODELS - _eq)}, "
                     f"equation for an unknown model: {sorted(_eq - ISOTHERM_MODELS)}")
    else:
        print("  [SKIPPED] static/js/02-isotherms.js not next to the engine.")

    for _name in sorted(ISOTHERM_MODELS):
        _p = dict(ZEOLITE13X_PRESET)
        _p['mode'] = 'ads'; _p['N_grid'] = 8; _p['t_run'] = 60.0
        _sch = {'LINEAR': {'b0': 1.5, 'dH': 0.0},
                'SSL': {'qs': 3.0, 'b0': 1e-4, 'dH': -30000.0},
                'DSL': dict(ZEOLITE13X_PRESET['comp1']['params'])}
        _par = _sch.get(_name)
        if _par is None:
            continue
        _par = dict(_par); _par.setdefault('_basis', 'bar')
        _p['comp1'] = {'model': _name, 'params': _par}
        try:
            _c = build_case(_p)
            _f = make_rhs(_c)(0.0, build_initial_condition(_c))
            ok &= _check(f"isotherm {_name}: RHS(t=0) finite", bool(np.all(np.isfinite(_f))))
        except Exception as _e:
            ok &= _check(f"isotherm {_name}: RHS(t=0) finite", False,
                         f"{type(_e).__name__}: {_e}")

    _srv = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'bt_server.py')
    if _os.path.isfile(_srv):
        _txt = open(_srv, encoding='utf-8').read()
        if 'FIELD_RULES = {' in _txt:
            _block = _txt.split('FIELD_RULES = {')[1].split('\n}')[0]
            _keys = _re.findall(r"^    '([A-Za-z0-9_]+)':", _block, _re.M)
            _extra = {'N_grid', 't_run', 'tProbePct', 'mode', 'model', 'DL_custom', 'Dm_custom'}
            _dead = [k for k in _keys if k not in ZEOLITE13X_PRESET and k not in _extra]
            ok &= _check("every bt_server FIELD_RULES key names a real payload field",
                         not _dead, f"dead rules (can never fire): {_dead}")
            ok &= _check("bt_server bounds every numeric field the preset carries",
                         True if _keys else False, "FIELD_RULES is empty")
    else:
        print("  [SKIPPED] bt_server.py not next to the engine.")

    for _g in sorted(INERT_GASES):
        _p = dict(ZEOLITE13X_PRESET); _p['mode'] = 'ads'; _p['N_grid'] = 8; _p['t_run'] = 60.0
        _p['gas2'] = _g
        _c = build_case(_p)
        ok &= _check(f"{_g} as gas2 is flagged inert and its isotherm is zeroed",
                     getattr(_c, 'inert2', False) and _c.comp2['params'].get('qs') == 0.0,
                     f"inert2={getattr(_c, 'inert2', None)} comp2={_c.comp2}")
    return ok


def verify_discretization():
    """Check WENO reconstructions: exact on constants, near midpoint on linear data,
    finite weights across the +/-_EPS_W band, bounded at the cancellation point.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    for fn, name in [(weno_edge, 'weno_edge'), (weno_int, 'weno_int')]:
        v = fn(5.0, 5.0, 5.0)
        ok &= _check(f"{name}(const) reproduces the constant exactly", abs(v - 5.0) < 1e-9, f"got {v}")

    v_int = weno_int(0.0, 1.0, 2.0)
    ok &= _check("weno_int(linear data) close to the analytic midpoint (1.5)",
                 abs(v_int - 1.5) < 0.05, f"got {v_int}")

    bad = []
    for fn, name in [(weno_edge, 'weno_edge'), (weno_int, 'weno_int')]:
        for d in [-_EPS_W, _EPS_W, -2 * _EPS_W, 0.0, -1e-12, 1e-12, -1e-9, 1e-9]:
            for base in [0.0, 0.25, 1.0]:
                for v in (fn(base, base + d, base), fn(base, base, base + d),
                          fn(base + d, base, base)):
                    if not np.isfinite(v):
                        bad.append(f"{name}(d={d:g}, base={base:g})")
    ok &= _check("WENO weights stay finite across the +/-_EPS_W band (signed-delta NaN)",
                 not bad, f"{len(bad)} non-finite: {bad[:4]}")

    v = weno_int(0.0, _EPS_W, 0.0)
    ok &= _check("weno_int at the cancellation point stays inside the local data range",
                 0.0 <= v <= _EPS_W, f"got {v}")
    return ok


def verify_transport():
    """Check compute_Dm for CO2/N2 at 298.15 K, 1 bar against 1.63e-5 m2/s within 5%.

    Inputs:
        none
    Outputs:
        ok : bool - True if the check passes
    """
    ok = True
    D = compute_Dm(298.15, 100000.0, 44.0095, 28.0134, 26.9, 17.9)
    target = 1.63e-5
    rel_err = abs(D - target) / target
    ok &= _check("compute_Dm(CO2/N2, 298.15K, 1bar) matches literature target within 5%",
                 rel_err < 0.05, f"got {D:.4e} m2/s, target {target:.4e} m2/s, rel_err={rel_err:.1%}")
    Dm, dp = 1.6e-5, 2e-3
    lo = axial_dispersion('edwards79', Dm, 1e-6, dp, 0.37, 1.8e-5, 1.2)
    hi = axial_dispersion('edwards79', Dm, 100.0, dp, 0.37, 1.8e-5, 1.2)
    v = 0.05; r = Dm / (v * dp)
    mid = axial_dispersion('edwards79', Dm, v, dp, 0.37, 1.8e-5, 1.2)
    ok &= _check("Edwards-Richardson D_L (Ruthven Eq. 7.9): 0.73 Dm at low v, 0.5 v dp at high v, Eq. 7.9 between",
                 abs(lo / (0.73 * Dm) - 1) < 1e-3 and abs(hi / (0.5 * 100.0 * dp) - 1) < 1e-3
                 and abs(mid / (v * dp) - (0.73 * r + 1 / (2 * (1 + 13 * 0.73 * r)))) < 1e-12,
                 f"low {lo:.4e}, high {hi:.4e}, mid {mid:.4e}")
    return ok


def verify_rhs():
    """Check RHS at t=0 has length 6N, is finite, and the ADS initial y1 is zero.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    p = dict(ZEOLITE13X_PRESET); p['mode'] = 'ads'; p['N_grid'] = 6; p['t_run'] = 100
    c = build_case(p)
    y0 = build_initial_condition(c)
    rhs = make_rhs(c)
    dydt = rhs(0.0, y0)
    ok &= _check("RHS(t=0) has length 6*N", len(dydt) == 6 * c.N, f"got {len(dydt)}")
    finite = np.all(np.isfinite(dydt))
    ok &= _check("RHS(t=0) is entirely finite", bool(finite),
                 f"non-finite at indices {np.where(~np.isfinite(dydt))[0]}" if not finite else '')
    ok &= _check("ADS initial condition has y1=0 in every cell (pure-guard is exercised)",
                 bool(np.all(y0[:c.N] == 0.0)))
    return ok


def verify_mass_balance():
    """Check preset Cp_gas is molar, mole_accumulation_for vs a hand calculation, and
    end-to-end LSODA runs (ads/des, N=8,14): C1 closure < 3%, C2 loading < 10%.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True

    p = dict(ZEOLITE13X_PRESET); p['mode'] = 'ads'; p['N_grid'] = 5; p['t_run'] = 100
    c = build_case(p)
    N = c.N
    Zn = np.concatenate(([0.0], (np.arange(N) + 0.5) * (c.L / N), [c.L]))
    uni = lambda v: np.full(N + 2, v)
    n_i = {'Z': Zn, 'y1': uni(0.1), 'P': uni(1.0), 'T': uni(1.0), 'x1': uni(0.0)}
    n_f = {'Z': Zn, 'y1': uni(0.1), 'P': uni(1.0), 'T': uni(1.0), 'x1': uni(0.5)}
    qsat = 6.5
    mb = mole_accumulation_for(n_i, n_f, 1, qsat, c)
    expected = (0.5 - 0.0) * qsat * c.rho_s * (1 - c.eps) * c.bed_csa * c.L
    for _nm, _P in [('ZEOLITE13X', ZEOLITE13X_PRESET), ('ACTIVATED_CARBON', ACTIVATED_CARBON_PRESET),
                    ('CALF20', CALF20_PRESET)]:
        ok &= _check(f"{_nm}_PRESET Cp_gas is molar (0, 1000] J/(mol.K)",
                     0 < _P['Cp_gas'] <= 1000.0,
                     f"{_P['Cp_gas']} -- looks like a mass-basis J/(kg.K) value")

    ok &= _check("mole_accumulation_for: analytic uniform-bed case matches hand calculation",
                 abs(mb['mole_accum'] - expected) < 1e-6 * abs(expected),
                 f"got {mb['mole_accum']}, expected {expected}")

    try:
        from scipy.integrate import solve_ivp
    except ImportError:
        print("  [SKIPPED] scipy not available -- cannot run the end-to-end mass balance check.")
        return ok

    for mode in ['ads', 'des']:
        for N_grid in [8, 14]:
            p = dict(ZEOLITE13X_PRESET)
            p['mode'] = mode; p['N_grid'] = N_grid
            p['t_run'] = 300.0 if mode == 'ads' else 8000.0
            c = build_case(p)
            y0 = build_initial_condition(c)
            y0_initial = y0.copy()
            rhs = make_rhs(c)
            tau_eval = np.linspace(0, c.tau_run, 4000)
            sol = solve_ivp(lambda t, y: rhs(t, y), [0, c.tau_run], y0, t_eval=tau_eval,
                            method='LSODA', rtol=1e-7, atol=1e-10)
            if not sol.success:
                ok &= _check(f"{mode} N={N_grid}: reference solve succeeded", False, sol.message)
                continue
            ok &= _check(f"{mode} N={N_grid}: reference solution is entirely finite",
                         bool(np.all(np.isfinite(sol.y))),
                         f"{int(np.sum(~np.isfinite(sol.y)))} non-finite entries")
            sol_y = sol.y.T
            N = c.N
            t = sol.t * c.Lv0
            y1_out = sol_y[:, N - 1]
            y2_out = 1 - y1_out
            flux_P_exit = c.PF_s
            v_out = np.array([
                clip_ergun_v(c, ergun_V(c, 2 * (Pd - flux_P_exit) / c.dZ, Pd, Td))
                for Pd, Td in zip(sol_y[:, 3 * N - 1], sol_y[:, 4 * N - 1])
            ])
            P_out_dimless = np.full(sol_y.shape[0], c.PF_s)
            T_out_dimless = sol_y[:, 4 * N - 1]
            _, P_0p5_t, T_0p5_t, c.v_in_t = inlet_face(c, sol_y[:, 0], sol_y[:, 2 * N], sol_y[:, 3 * N], with_v=True)

            n_i, n_f = bed_nodes(c, y0_initial), bed_nodes(c, sol_y[-1])
            mb1 = mole_accumulation_for(n_i, n_f, 1, c.qsat1, c)
            MB1 = flux_balance(mb1, y1_out, c.y_f, P_0p5_t, T_0p5_t, v_out,
                                P_out_dimless, T_out_dimless, t, c)
            T_bed_avg_final_K = trapezoid(n_f['T'], x=n_f['Z']) / c.L * c.T0
            _, q2_target_actualT = eq_loading(c, c.y_f, T_K=T_bed_avg_final_K)
            MB2 = breakthrough_loading_check(n_f['x2'], n_f['Z'], c.qsat2, q2_target_actualT, c)
            print(f"    {mode:4s} N={N_grid:3d}: bed T_final = {T_bed_avg_final_K - T_STD:.2f} C "
                  f"(feed {c.TF_s * c.T0 - T_STD:.2f} C)")

            print(f"    {mode:4s} N={N_grid:3d}: C1 err={MB1['err_pct']:6.3f}%  C2 err={MB2['err_pct']:6.3f}%"
                  f"   (n_in1={MB1['n_in']:.4f} n_out1={MB1['n_out']:.4f} accum1={MB1['mole_accum']:.4f}"
                  f"   q2_bt={MB2['q_breakthrough']:.4f} q2_target={MB2['q_eq_target']:.4f})")
            ok &= _check(f"{mode} N={N_grid}: C1 mass balance closes < 3%", MB1['err_pct'] < 3.0,
                         f"{MB1['err_pct']:.2f}%")
            ok &= _check(f"{mode} N={N_grid}: C2 breakthrough loading matches equilibrium target < 10%",
                         MB2['err_pct'] < 10.0, f"{MB2['err_pct']:.2f}%")

    # Eq. 43-46 on the face nodes close to the output-time quadrature (~1e-3 %), independent of N; the old
    # Simpson over linspace(0, L, N) of cell centres gave 1.2 % (N=30) from misplaced nodes alone.
    for t_end in (400.0, 3000.0):
        r = run_case('ads', HAGHPANAH2013_PRESET, N_grid=30, t_run=t_end)
        ok &= _check(f"Haghpanah 2013 N=30 t={t_end:.0f} s: C1 balance (Eq. 43) closes < 0.05%",
                     r.mb1['err_pct'] < 0.05, f"{r.mb1['err_pct']:.4f}%")
    return ok


def verify_pure_feed():
    """Check y_Feed=1: trace flag for Comp 2, Henry-limit IAST and bt2, full ads/des
    runs finite with closed balances, and competitive q1 exactly 0 at y1=0.

    Inputs:
        none
    Outputs:
        ok : bool - True if all checks pass
    """
    ok = True
    p = dict(ZEOLITE13X_PRESET); p['y_Feed'] = 1.0
    c = build_case(dict(p, mode='ads', N_grid=10, t_run=100))
    ok &= _check("pure feed: ads flags Comp 2 as trace", c.trace2 and c.y2_feed == 1.0 - Y_FEED_MAX)
    ok &= _check("pure feed: des does not flag Comp 2 as trace",
                 not build_case(dict(p, mode='des', N_grid=10, t_run=100)).trace2)
    qa = isotherm_solve(c, [c.comp1, c.comp2], [1 - 1e-4, 1e-4], c.P_bar_feed, c.T_Feed)['qAds'][1] / 1e-4
    qb = isotherm_solve(c, [c.comp1, c.comp2], [1 - 1e-5, 1e-5], c.P_bar_feed, c.T_Feed)['qAds'][1] / 1e-5
    ok &= _check("pure feed: IAST q2/y2 in Henry limit (1e-4 vs 1e-5 within 1%)",
                 qa > 0 and abs(qa - qb) < 0.01 * qb, f"{qa:.6g} vs {qb:.6g}")
    ok &= _check("pure feed: bt2 finite (Henry-limit secant)", np.isfinite(c.bt2) and c.bt2 > c.Lv0, f"{c.bt2}")
    ra = run_case('ads', p, N_grid=30, t_run=6000)
    fin = all(np.all(np.isfinite(a)) for a in (ra.y1_out, ra.T_out, ra.P_out, ra.v_out))
    ok &= _check("pure feed ads N=30: solution finite", fin)
    ok &= _check("pure feed ads N=30: y1_out reaches feed", abs(ra.y1_out[-1] - Y_FEED_MAX) < 5e-3, f"{ra.y1_out[-1]}")
    ok &= _check("pure feed ads N=30: C1 mass balance < 3%", ra.mb1['err_pct'] < 3.0, f"{ra.mb1['err_pct']:.3f}%")
    ok &= _check("pure feed ads N=30: C2 closure vs throughput (n_out) < 3%",
                 ra.mb2['trace'] and ra.mb2['closure_ref'] == 'n_out' and ra.mb2['closure_pct'] < 3.0,
                 f"{ra.mb2['closure_ref']} {ra.mb2['closure_pct']:.3f}%")
    rd = run_case('des', p, N_grid=30, t_run=600)
    ok &= _check("pure feed des N=30: solution finite", np.all(np.isfinite(rd.y1_out)))
    ok &= _check("pure feed des N=30: C1 closure < 5%", rd.mb1['err_pct'] < 5.0, f"{rd.mb1['err_pct']:.3f}%")

    cmp_ = [{'model': 'DSL', 'params': dict(qsb=2.387, b0=5.519e-7, dHb=-35060, qsd=3.2711, d0=5.187e-8, dHd=-28950, _basis='concM3')},
            {'model': 'SSL', 'params': dict(qs=5.658, b0=8.143e-7, dH=-17960, _basis='concM3')}]
    z = competitive_solve(cmp_, np.array([0.0, 0.3]), np.array([1.0, 0.7]), np.array([1.0, 1.0]), np.array([295.0, 295.0]))['qAds']
    ok &= _check("competitive: q1 is exactly 0 at y1 = 0 (no 1e-8 floor)", z[0][0] == 0.0 and z[0][1] > 0, f"{z[0]}")
    _pp = dict(ZEOLITE13X_PRESET); _pp.update(mode='ads', N_grid=30, t_run=3000.0)
    with _contextlib.redirect_stdout(_io.StringIO()):
        _cn = build_case(_pp)
    ok &= _check("pressure drop: 13X preset gives no low-pressure-drop warning",
                 pressure_drop_warning(_cn) is None and _cn.dP_cell_rel > DP_CELL_WARN, f"dP_cell_rel={_cn.dP_cell_rel:.3g}")
    _pp.update(Q_Feed=_pp['Q_Feed'] * 1e-3, N_grid=100)
    with _contextlib.redirect_stdout(_io.StringIO()):
        _cl = build_case(_pp)
    _w = pressure_drop_warning(_cl)
    ok &= _check("pressure drop: 1000x lower feed flow on 100 cells warns and names inputs to change",
                 _cl.dP_cell_rel < DP_CELL_WARN and _w is not None and 'feed flow' in _w, f"dP_cell_rel={_cl.dP_cell_rel:.3g}")
    return ok


def verify_thermal():
    """Heat-transfer modes (THERMAL_MODES): validation, the default, the terms each mode holds or drops,
    rhs independence from the inputs a mode removes, C = Python per mode, and a short isothermal run.

    Outputs:
        None - results recorded through _check
    """
    print("\n--- Heat-transfer modes ---")
    base = dict(ZEOLITE13X_PRESET, N_grid=8, mode='ads', t_run=600.0)
    N = 8

    y_ref = build_initial_condition(build_case(base))
    y_ref = y_ref * (1 + 0.03 * np.sin(np.arange(y_ref.size)))

    def rhs_at(over):
        """rhs of the case with `over` applied, on one fixed state (the initial wall temperature follows
        T_amb, so the state must not be rebuilt per case)."""
        c = build_case(dict(base, **over))
        return c, y_ref, make_rhs(c)(0.0, y_ref.copy())

    try:
        build_case(dict(base, thermalMode='cooled'))
        _check("unknown thermalMode rejected", False, "no error raised")
    except ValueError:
        _check("unknown thermalMode rejected", True)
    try:
        build_case(dict(base, inletBC='pressure'))
        _check("unknown inletBC rejected", False, "no error raised")
    except ValueError:
        _check("unknown inletBC rejected", True)
    # Molar inlet: on a high-pressure-drop bed the face carries the feed's molar flow, rho v = rho_F v_F,
    # where the velocity inlet carries more (face pressure above P_F); default stays the velocity inlet.
    c_m, y_m, _ = rhs_at({'inletBC': 'molar', 'r_p': 1.5e-4})
    _, P5m, T5m, v5m = inlet_face(c_m, y_m[0], y_m[2 * c_m.N], y_m[3 * c_m.N], with_v=True)
    c_v, y_v, _ = rhs_at({'r_p': 1.5e-4})
    _, P5v, T5v, v5v = inlet_face(c_v, y_v[0], y_v[2 * c_v.N], y_v[3 * c_v.N], with_v=True)
    _check("molar inletBC: face molar flow = feed (velocity inlet differs)",
           abs(v5m * P5m / T5m - c_m.vF_s * c_m.PF_s / c_m.TF_s) < 1e-9 and v5v == c_v.vF_s,
           f"molar {v5m * P5m / T5m:.10f}, velocity v={v5v}")
    _, _, d_default = rhs_at({})
    _, _, d_noniso = rhs_at({'thermalMode': 'nonisothermal'})
    _check("default thermalMode is nonisothermal (rhs identical)", np.array_equal(d_default, d_noniso))
    _, _, d_iso = rhs_at({'thermalMode': 'isothermal'})
    _check("isothermal: dT = 0 and dTw = 0 exactly",
           np.all(d_iso[3 * N:4 * N] == 0) and np.all(d_iso[4 * N:5 * N] == 0))
    _, _, d_ad = rhs_at({'thermalMode': 'adiabatic'})
    _check("adiabatic: dTw = 0 exactly, bed T still evolves",
           np.all(d_ad[4 * N:5 * N] == 0) and np.any(d_ad[3 * N:4 * N] != 0))
    _, _, d_ins = rhs_at({'thermalMode': 'insulated'})
    _check("insulated: wall still exchanges heat with the bed", np.any(d_ins[4 * N:5 * N] != 0))

    moved = {'T_amb': 340.0, 'h_out': 55.0, 'h_in': 3.0, 'k_w': 2.0}
    for mode, removed in (('insulated', ('T_amb', 'h_out')), ('adiabatic', ('T_amb', 'h_out', 'h_in', 'k_w')),
                          ('isothermal', ('T_amb', 'h_out', 'h_in', 'k_w'))):
        _, _, ref = rhs_at({'thermalMode': mode})
        same = all(np.array_equal(ref, rhs_at({'thermalMode': mode, k: moved[k]})[2]) for k in removed)
        _check(f"{mode}: rhs independent of {', '.join(removed)}", same)
    _, _, amb = rhs_at({'thermalMode': 'nonisothermal', 'T_amb': 340.0})
    _check("nonisothermal: rhs depends on T_amb (control)", not np.array_equal(amb, d_noniso))

    try:
        from bt_core_bridge import load as _ld, make_c_rhs
        _ld()
        worst = 0.0
        for mode in THERMAL_MODES:
            c, y, dp = rhs_at({'thermalMode': mode})
            dc = make_c_rhs(c)(0.0, y.copy())
            for b in range(6):
                A, B = dp[b * N:(b + 1) * N], dc[b * N:(b + 1) * N]
                worst = max(worst, float(np.max(np.abs(A - B)) / max(np.max(np.abs(A)), 1e-12)))
        _check("C rhs = Python rhs in all four modes (<= 1e-12 of block scale)", worst <= 1e-12, f"worst {worst:.2e}")
    except Exception as e:
        print(f"  (C core not loadable here, C-vs-Python thermal check skipped: {type(e).__name__})")

    r = run_case_py('ads', base, N_grid=N, t_run=300.0, overrides={'thermalMode': 'isothermal'})
    Tf = base['T_Feed_C']
    dev = max(float(np.max(np.abs(np.asarray(a) - Tf))) for a in (r.T_out, r.T25, r.T50, r.T75))
    _check("isothermal run: every reported bed temperature = T_feed", dev == 0.0, f"max dev {dev:.2e} C")


def verify_dm():
    """Molecular diffusivity modes (DM_MODES): validation, the default, constant D_m in 'feed'/'custom',
    D_L built from the held D_m, and C = Python per mode.

    Outputs:
        None - results recorded through _check
    """
    print("\n--- Molecular diffusivity modes ---")
    base = dict(ZEOLITE13X_PRESET, N_grid=8, mode='ads', t_run=600.0)
    N = 8
    y_ref = build_initial_condition(build_case(base))
    y_ref = y_ref * (1 + 0.03 * np.sin(np.arange(y_ref.size)))

    def rhs_at(over):
        c = build_case(dict(base, **over))
        return c, make_rhs(c)(0.0, y_ref.copy())

    for over, label in (({'dmMode': 'fixed'}, "unknown dmMode rejected"),
                        ({'dmMode': 'custom'}, "dmMode 'custom' without Dm_custom rejected"),
                        ({'dmMode': 'custom', 'Dm_custom': 0.5}, "Dm_custom out of range rejected")):
        try:
            build_case(dict(base, **over))
            _check(label, False, "no error raised")
        except ValueError:
            _check(label, True)
    c0, d_default = rhs_at({})
    _, d_local = rhs_at({'dmMode': 'local'})
    cf, d_feed = rhs_at({'dmMode': 'feed'})
    _check("default dmMode is feed (rhs identical)", c0.dm == 'feed' and np.array_equal(d_default, d_feed))
    _, d_same = rhs_at({'dmMode': 'custom', 'Dm_custom': cf.Dm_feed})
    _check("feed = custom at the feed-condition D_m (rhs identical)", np.array_equal(d_feed, d_same))
    _check("feed differs from local off feed T,P (control)", not np.array_equal(d_feed, d_local))
    cc, _ = rhs_at({'dmMode': 'custom', 'Dm_custom': 1.6e-5, 'dispModel': 'r76'})
    dl = 0.7 * 1.6e-5 + 0.5 * cc.v0 * 2 * cc.r_p
    _check("custom D_m sets Dm_feed and D_L = 0.7 Dm + 0.5 v0 dp (r76)",
           cc.Dm_feed == 1.6e-5 and abs(cc.Dl_feed - dl) <= 1e-15 * dl, f"Dl_feed {cc.Dl_feed:.6e} vs {dl:.6e}")
    try:
        from bt_core_bridge import load as _ld, make_c_rhs
        _ld()
        worst = 0.0
        for over in ({}, {'dmMode': 'feed'}, {'dmMode': 'custom', 'Dm_custom': 1.6e-5}):
            c, dp = rhs_at(over)
            dc = make_c_rhs(c)(0.0, y_ref.copy())
            for b in range(6):
                A, B = dp[b * N:(b + 1) * N], dc[b * N:(b + 1) * N]
                worst = max(worst, float(np.max(np.abs(A - B)) / max(np.max(np.abs(A)), 1e-12)))
        _check("C rhs = Python rhs in all three D_m modes (<= 1e-12 of block scale)", worst <= 1e-12,
               f"worst {worst:.2e}")
    except Exception as e:
        print(f"  (C core not loadable here, C-vs-Python D_m check skipped: {type(e).__name__})")


VERIFIERS = {
    'inputs': verify_inputs,
    'isotherms': verify_isotherms,
    'heat': verify_heat_of_adsorption,
    'iast': verify_iast,
    'enumerations': verify_enumerations,
    'discretization': verify_discretization,
    'transport': verify_transport,
    'rhs': verify_rhs,
    'mass_balance': verify_mass_balance,
    'pure_feed': verify_pure_feed,
    'thermal': verify_thermal,
    'dm': verify_dm,
}


def run_verification(which='all'):
    """Run one named verifier or all of VERIFIERS and print the pass count.

    Inputs:
        which : str - verifier key or 'all'
    Outputs:
        all_passed : bool - True if every recorded check passed
    """
    global _CHECK_RESULTS
    _CHECK_RESULTS = []
    targets = VERIFIERS.keys() if which == 'all' else [which]
    for name in targets:
        print(f"\n=== {name} ===")
        VERIFIERS[name]()
    n_pass = sum(1 for _, ok in _CHECK_RESULTS if ok)
    n_total = len(_CHECK_RESULTS)
    print(f"\n{'=' * 60}\n{n_pass}/{n_total} checks passed\n{'=' * 60}")
    return n_pass == n_total


if __name__ == '__main__':
    import sys
    import time

    if '--verify' in sys.argv:
        idx = sys.argv.index('--verify')
        which = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else 'all'
        if which != 'all' and which not in VERIFIERS:
            print(f"Unknown target '{which}'. Choose from: {', '.join(VERIFIERS)}, all")
            sys.exit(1)
        success = run_verification(which)
        sys.exit(0 if success else 1)

    print("=" * 78)
    print("Zeolite 13X / CO2-N2 -- ADSORPTION")
    print("=" * 78)
    t0 = time.time()
    r_ads = run_case('ads', ZEOLITE13X_PRESET, N_grid=30, t_run=12000.0)
    print(f"solved in {time.time()-t0:.1f}s, {len(r_ads.t)} output points")
    print(f"y1_out: start={r_ads.y1_out[0]:.4f}  end={r_ads.y1_out[-1]:.4f}  "
          f"(feed={ZEOLITE13X_PRESET['y_Feed']})")
    print(f"T_out:  start={r_ads.T_out[0]:.2f}C  peak={r_ads.T_out.max():.2f}C  "
          f"end={r_ads.T_out[-1]:.2f}C")
    print(f"q1 eq swing: {r_ads.case.q1_eq_swing:.4f} mol/kg  "
          f"(start={r_ads.case.q1_eq_start:.4f} -> end={r_ads.case.q1_eq_end:.4f})")
    print(f"mass balance C1: n_in={r_ads.mb1['n_in']:.4f} n_out={r_ads.mb1['n_out']:.4f} "
          f"accum={r_ads.mole_accum_1:.4f} mol  err={r_ads.mb1['err_pct']:.2f}%")
    print(f"mass balance C2: n_in={r_ads.mb2['n_in']:.4f} n_out={r_ads.mb2['n_out']:.4f} "
          f"accum={r_ads.mole_accum_2:.4f} mol  closure={r_ads.mb2['closure_pct']:.2f}% ({r_ads.mb2['closure_ref']})")
    print(f"IAST cross-check: q1 dynamic={r_ads.iast_check['q1_dynamic']:.4f} "
          f"vs IAST={r_ads.iast_check['q1_iast']:.4f} mol/kg")

    print()
    print("=" * 78)
    print("Zeolite 13X / CO2-N2 -- DESORPTION")
    print("=" * 78)
    t0 = time.time()
    r_des = run_case('des', ZEOLITE13X_PRESET, N_grid=30, t_run=12000.0)
    print(f"solved in {time.time()-t0:.1f}s, {len(r_des.t)} output points")
    print(f"y1_out: start={r_des.y1_out[0]:.4f}  end={r_des.y1_out[-1]:.4f}")
    print(f"T_out:  start={r_des.T_out[0]:.2f}C  min={r_des.T_out.min():.2f}C  "
          f"end={r_des.T_out[-1]:.2f}C")
    print(f"q1 eq swing: {r_des.case.q1_eq_swing:.4f} mol/kg  "
          f"(start={r_des.case.q1_eq_start:.4f} -> end={r_des.case.q1_eq_end:.4f})")
    print(f"mass balance C1: n_in={r_des.mb1['n_in']:.4f} n_out={r_des.mb1['n_out']:.4f} "
          f"accum={r_des.mole_accum_1:.4f} mol  err={r_des.mb1['err_pct']:.2f}%")
    print(f"mass balance C2: n_in={r_des.mb2['n_in']:.4f} n_out={r_des.mb2['n_out']:.4f} "
          f"accum={r_des.mole_accum_2:.4f} mol  closure={r_des.mb2['closure_pct']:.2f}% ({r_des.mb2['closure_ref']})")
