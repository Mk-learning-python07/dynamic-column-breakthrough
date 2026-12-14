"""Bridge from bt_engine.py to the C core (core/): ctypes structs, Case marshalling, and the two ways the C code runs.

run_case_c() runs a whole case in C (case, CVODE, post-processing) and returns the same Result as
bt_engine.run_case_py; it is what bt_engine.run_case uses by default. make_c_rhs(c) swaps only the
right-hand side into the Python engine (BT_RHS=c), which is how the C port was gated function by function.
The struct layouts must match core/bt_core.h; bt_abi_version() refuses a stale library.
"""
import ctypes as C
import os
import sys

import numpy as np

ABI_VERSION = 18

ISO_FIELDS = ['qs', 'b0', 'dH', 't', 'c0', 'dH2', 'n', 'Ps', 'kH', 'dHH', 'nH', 'qsH', 'H',
              'qsb', 'qsd', 'd0', 'dHb', 'dHd', 'nb', 'nd',
              'bS0', 'dHbS', 'bL0', 'dHbL', 'dS0', 'dHdS', 'dL0', 'dHdL']
ISO_MODELS = ['DSL', 'SSL', 'TOTH', 'LINEAR', 'ANTILANG', 'QUAD', 'SSLF',
              'DSLF', 'DSBET', 'FREUND', 'BET', 'TYPEV', 'SIPSH']
BASIS = {'bar': 0, 'kPa': 1, 'concM3': 2, 'concL': 3}
DISP = {'r76': 0, 'wicke78': 1, 'wakao711': 2, 'edwards79': 3, 'custom': 4}
HEAT_MODES = {'const': 1, 'linearQ': 2, 'isosteric': 3}
MTC_MODES = {'constant': 0, 'macropore': 1, 'film': 2, 'micropore': 3, 'combined': 4}
RHS_ERRORS = {1: 'N_grid must be >= 3', 2: 'competitive mode needs SSL/DSL components', 3: 'out of memory'}


class BtCase(C.Structure):
    _fields_ = [('use_inertial', C.c_int)] + \
               [(k, C.c_double) for k in ('ergA', 'ergB0', 'rho_g0', 'VMAX', 'P0', 'T0', 'eps', 'v0', 'L',
                                          'Cp_gas', 'k_z')]


class BtIso(C.Structure):
    _fields_ = [('model', C.c_int), ('basis', C.c_int)] + [(k, C.c_double) for k in ISO_FIELDS]


class BtHeat(C.Structure):
    _fields_ = [('mode', C.c_int), ('value', C.c_double), ('m', C.c_double), ('c', C.c_double)]


class BtMtc(C.Structure):
    _fields_ = [(k, C.c_int) for k in ('mode', 'res_film', 'res_macro', 'res_knudsen', 'res_micro',
                                       'use_knudsen_solo')] + \
               [(k, C.c_double) for k in ('Rp', 'eps_p', 'tort', 'mu', 'v_super', 'rho_s', 'r_pore',
                                          'Dc1', 'Rc1', 'Dc2', 'Rc2', 'M1', 'M2', 'kLDF1', 'kLDF2')]


RHS_DOUBLES = ('dZ', 'M1', 'M2', 'v1', 'v2', 'r_p', 'mu', 'DL_custom', 'rho_s', 'Cp_s', 'Cp_ads', 'eps_fac', 'h_in',
               'r_in', 'qs0', 'Lv0', 'psi', 'pi1', 'pi2', 'pi3', 'Tamb_s', 'PF_s', 'TF_s', 'vF_s', 'y_f', 'Dm_const')


class BtRhsCase(C.Structure):
    _fields_ = [('erg', BtCase), ('comp', BtIso * 2), ('heat', BtHeat * 2), ('mtc', BtMtc)] + \
               [(k, C.c_int) for k in ('N', 'isotherm_mode', 'disp_model', 'inert1', 'inert2', 'thermal_mode', 'dm_mode', 'inlet_bc')] + \
               [(k, C.c_double) for k in RHS_DOUBLES]


class BtParams(C.Structure):
    _fields_ = [(k, C.c_int) for k in ('mode', 'N_grid', 'flow_mode', 'use_inertial', 'disp_model', 'isotherm_mode',
                                       'inert1', 'inert2', 'use_knudsen_solo', 'thermal_mode', 'dm_mode', 'inlet_bc')] + \
               [(k, C.c_double) for k in ('t_run', 'y_Feed', 'T_Feed_C', 'P_Feed_bar', 'T_amb', 'Q_Feed', 'v0_input',
                                          'L_column', 'r_in', 'r_out', 'epsilon', 'epsilon_p', 'r_p', 'tort', 'mu',
                                          'rho_s', 'Cp_s', 'Cp_gas', 'k_z', 'h_in', 'h_out', 'rho_w', 'Cp_w', 'k_w',
                                          'M1', 'M2', 'v1', 'v2', 'r_pore', 'Dc1', 'Rc1', 'Dc2', 'Rc2', 'kLDF1',
                                          'kLDF2', 'DL_custom', 'tProbePct', 'Dm_custom')] + \
               [('comp', BtIso * 2), ('heat', BtHeat * 2), ('mtc', BtMtc)]


CASE_INTS = ('N', 'inert1', 'inert2', 'use_knudsen_solo', 'use_inertial', 'trace2', 'mode', 'isotherm_mode',
             'disp_model', 'thermal_mode', 'dm_mode', 'inlet_bc')
CASE_DOUBLES = ('y_Feed_input', 'y_Feed', 'dZ', 't_run', 'L', 'r_in', 'r_out', 'eps', 'eps_p', 'r_p', 'tort', 'mu',
                'rho_s', 'Cp_s', 'Cp_gas', 'Cp_ads', 'k_z', 'h_in', 'h_out', 'rho_w', 'Cp_w', 'k_w', 'M1', 'M2', 'v1',
                'v2', 'r_pore', 'Dc1', 'Rc1', 'Dc2', 'Rc2', 'kLDF1', 'kLDF2', 'tProbePct', 'T_Feed_C', 'P_Feed_bar',
                'T_amb', 'P_Feed', 'T_Feed', 'qs0', 'qsat1', 'qsat2', 'Q_Feed', 'v0', 'P0', 'T0', 'VMAX', 'Dm_feed',
                'dp_part', 'kappa', 'ergA', 'ergB0', 'rho_g0', 'DL_custom', 'Dl_feed', 'Pe_feed', 'Ar_num', 'Re_mf',
                'u_mf', 'u_super', 'fluid_ratio', 'eps_fac', 'psi', 'pi1', 'pi2', 'pi3', 'Lv0', 'bed_csa',
                'mass_ads', 'P_bar_feed', 'q1e', 'q2e', 'bt1', 'bt2', 'beta1', 'tau_run', 'Tamb_s', 'PF_s', 'TF_s',
                'vF_s', 'y_f', 'y2_feed', 'y1_0', 'x1_0', 'x2_0', 'q1_init', 'q2_init', 'P_0dim', 'T_0dim', 'Tw_0',
                'q1_eq_start', 'q2_eq_start', 'q1_eq_end', 'q2_eq_end', 'q1_eq_swing', 'q2_eq_swing', 'dP_cell_rel',
                'Dm_custom')


class BtCaseFull(C.Structure):
    _fields_ = [(k, C.c_int) for k in CASE_INTS] + [(k, C.c_double) for k in CASE_DOUBLES] + \
               [('comp', BtIso * 2), ('rhs', BtRhsCase)]


CASE_ERRORS = {1: 'tProbePct out of range', 2: 'zero adsorption capacity', 3: 'competitive needs SSL/DSL',
               4: 'unknown dispModel', 5: 'unknown isothermMode', 6: 'N_grid < 3', 7: 'custom D_L out of range'}


def params_to_struct(p):
    """Marshal a full parameter dict (preset + overrides + mode/N_grid/t_run) into BtParams.
    Reads the same keys build_case reads, so a missing required key raises the same KeyError."""
    import bt_engine as _be
    s = BtParams()
    s.mode = 1 if p['mode'] == 'des' else 0
    s.N_grid = int(p['N_grid'])
    s.t_run = float(p['t_run'])
    s.y_Feed = float(p['y_Feed'])
    for k in ('L_column', 'r_in', 'r_out', 'epsilon', 'epsilon_p', 'r_p', 'tort', 'mu', 'rho_s', 'Cp_s', 'Cp_gas',
              'k_z', 'h_in', 'h_out', 'rho_w', 'Cp_w', 'k_w', 'r_pore', 'Dc1', 'Rc1', 'Dc2', 'Rc2', 'kLDF1', 'kLDF2',
              'T_Feed_C', 'P_Feed_bar', 'T_amb'):
        setattr(s, k, float(p[k]))
    g1, g2 = _be.GASES[p['gas1']], _be.GASES[p['gas2']]
    s.M1, s.M2, s.v1, s.v2 = g1['mw'], g2['mw'], g1['dv'], g2['dv']
    s.inert1, s.inert2 = int(p['gas1'] in _be.INERT_GASES), int(p['gas2'] in _be.INERT_GASES)
    s.comp[0], s.comp[1] = iso_to_struct(p['comp1']), iso_to_struct(p['comp2'])
    s.heat[0] = heat_to_struct(p.get('heatCfg1') or {'mode': 'auto'})
    s.heat[1] = heat_to_struct(p.get('heatCfg2') or {'mode': 'auto'})
    s.use_knudsen_solo = int(bool(p['useKnudsenSolo']))
    s.mtc = mtc_to_struct(p['mtcMode'], p['resFlags'], *([0.0] * 11), int(bool(p['useKnudsenSolo'])), 0.0, 0.0,
                          0.0, 0.0)
    probe = p.get('tProbePct')
    s.tProbePct = float('nan') if (probe is None or (isinstance(probe, str) and not probe.strip())) else float(probe)
    if p.get('flowMode') == 'v0':
        s.flow_mode, s.v0_input, s.Q_Feed = 1, float(p['v0_input']), float('nan')
    else:
        s.flow_mode, s.Q_Feed, s.v0_input = 0, float(p['Q_Feed']), float('nan')
    s.use_inertial = int(p.get('useErgunInertial', True) is not False)
    s.disp_model = DISP.get(p.get('dispModel', 'r76'), -1)
    s.DL_custom = float(p['DL_custom']) if p.get('DL_custom') is not None else float('nan')
    s.isotherm_mode = {'IAST': 0, 'competitive': 1}.get(p.get('isothermMode', 'IAST'), -1)
    s.thermal_mode = _be.THERMAL_MODES.get(p.get('thermalMode') or _be.THERMAL_DEFAULT, -1)
    s.dm_mode = _be.DM_MODES.get(p.get('dmMode') or _be.DM_DEFAULT, -1)
    s.inlet_bc = _be.INLET_BCS.get(p.get('inletBC') or _be.INLET_DEFAULT, -1)
    s.Dm_custom = float(p['Dm_custom']) if p.get('Dm_custom') is not None else float('nan')
    return s


def build_case_c(p, lib=None):
    """C build_case: returns BtCaseFull, or raises ValueError(code, message) like bt_engine.build_case."""
    lib = lib or load()
    ps, cs = params_to_struct(p), BtCaseFull()
    rc = lib.bt_build_case(C.byref(ps), C.byref(cs))
    if rc != 0:
        raise ValueError(rc, lib.bt_last_error().decode())
    return cs


class BtSolveOpts(C.Structure):
    _fields_ = [(k, C.c_double) for k in ('rtol', 'atol', 'first_step', 'min_step', 'max_step')] + \
               [('max_num_steps', C.c_long)] + [(k, C.c_int) for k in ('max_order', 'max_nonlin_iters', 'max_conv_fails')] + \
               [('jitter_seed', C.c_ulonglong), ('jitter_amp', C.c_double)] + \
               [('max_record_mb', C.c_double), ('max_wall_s', C.c_double), ('stab_lim_det', C.c_int), ('stall_order', C.c_int)]


class BtSolveInfo(C.Structure):
    _fields_ = [('status', C.c_int), ('message', C.c_char * 384), ('npoints', C.c_int), ('ngroups', C.c_int)] + \
               [(k, C.c_long) for k in ('nsteps', 'nfev', 'njev', 'nfev_jac', 'nlinsetups', 'netf', 'nni', 'ncfn')] + \
               [('peak_v', C.c_double), ('t_last', C.c_double), ('t_order_cap', C.c_double)]


def solve_cvode_c(cs, rtol=1e-6, atol=1e-9, jitter_seed=0, jitter_amp=1e-15, lib=None):
    """Run the C CVODE driver on a BtCaseFull. Returns (tau, y [npoints x 6N], info dict); info['status'] != 0 = failed."""
    lib = lib or load()
    o = BtSolveOpts()
    lib.bt_solve_default_opts(C.byref(o))
    o.rtol, o.atol, o.jitter_seed, o.jitter_amp = rtol, atol, jitter_seed, jitter_amp
    tp, yp = C.POINTER(C.c_double)(), C.POINTER(C.c_double)()
    info = BtSolveInfo()
    lib.bt_solve_cvode(C.byref(cs), C.byref(o), C.byref(tp), C.byref(yp), C.byref(info))
    n = 6 * cs.N
    npts = info.npoints
    tau = np.ctypeslib.as_array(tp, shape=(npts,)).copy() if tp else np.empty(0)
    y = np.ctypeslib.as_array(yp, shape=(npts * n,)).reshape(npts, n).copy() if yp else np.empty((0, n))
    lib.bt_free(tp); lib.bt_free(yp)
    d = {f: getattr(info, f) for f, _ in BtSolveInfo._fields_}
    d['message'] = info.message.decode()
    return tau, y, d


MB_DOUBLES = ('mole_accum', 'q_bt', 'n_in', 'n_out', 'err_pct', 'closure_pct')
MB_DOUBLES2 = ('q_breakthrough', 'q_eq_target', 'err_pct_actualT', 'q_eq_actualT', 'T_bed_final_C', 'q_solid')
REF_NAMES = {0: 'n_acc', 1: 'n_in', 2: 'n_out'}
SERIES = ('t', 'tau', 'y1_out', 'x1_last', 'P_out', 'T_out', 'Tw_out', 'x2_last', 'q1_last', 'q2_last', 'v_out',
          'T25', 'T50', 'T75', 'Tcustom')


class BtMB(C.Structure):
    _fields_ = [(k, C.c_double) for k in MB_DOUBLES] + [('closure_ref', C.c_int)] + \
               [(k, C.c_double) for k in MB_DOUBLES2]


class BtResult(C.Structure):
    _fields_ = [('np', C.c_int), ('N', C.c_int)] + [(k, C.POINTER(C.c_double)) for k in SERIES] + \
               [('mb1', BtMB), ('mb2', BtMB)] + \
               [(k, C.c_double) for k in ('T_bed_final_C', 'q1_dynamic', 'q1_iast', 'q2_dynamic', 'q2_iast')] + \
               [('trace2', C.c_int), ('y1_min', C.c_double)]


def postprocess_c(cs, tau, Y, lib=None):
    """C post-processing of a trajectory (tau [np], Y [np x 6N] variable-major). Returns a plain dict."""
    lib = lib or load()
    tau = np.ascontiguousarray(tau, dtype=np.float64)
    Y = np.array(Y, dtype=np.float64, order='C')
    y1_min = lib.bt_clamp_reported_y1(int(cs.N), int(tau.size), Y.ctypes.data_as(C.c_void_p))
    res = BtResult()
    rc = lib.bt_postprocess(C.byref(cs), int(tau.size), tau.ctypes.data_as(C.POINTER(C.c_double)),
                            Y.ctypes.data_as(C.POINTER(C.c_double)), C.byref(res))
    if rc != 0:
        raise MemoryError('bt_postprocess failed')
    out = {k: np.ctypeslib.as_array(getattr(res, k), shape=(res.np,)).copy() for k in SERIES}
    out['y1_min'] = y1_min
    for m in ('mb1', 'mb2'):
        mb = getattr(res, m)
        out[m] = {k: getattr(mb, k) for k in MB_DOUBLES + MB_DOUBLES2}
        out[m]['closure_ref'] = REF_NAMES[mb.closure_ref]
    for k in ('T_bed_final_C', 'q1_dynamic', 'q1_iast', 'q2_dynamic', 'q2_iast', 'trace2'):
        out[k] = getattr(res, k)
    lib.bt_result_free(C.byref(res))
    return out


def run_case_c(mode, preset, N_grid=30, t_run=12000.0, rtol=1e-6, atol=1e-9, overrides=None, jitter_seed=0):
    """bt_engine.run_case on the C engine (case, CVODE, post-processing all in C; no LSODA/BDF fallbacks).
    Returns a bt_engine.Result with the same attributes, dict keys and key order as run_case."""
    import time as _time
    import bt_engine as be
    lib = load()
    be._print_env_banner()
    t_start = _time.perf_counter()
    print(f"[run_case] sim started -- engine=C mode={mode} N_grid={N_grid} t_run={t_run}", flush=True)
    p = dict(preset)
    p['mode'], p['N_grid'], p['t_run'] = mode, N_grid, t_run
    if overrides:
        p.update(overrides)
    ps = params_to_struct(p)
    o = BtSolveOpts()
    lib.bt_solve_default_opts(C.byref(o))
    o.rtol, o.atol = rtol, atol
    if jitter_seed:
        o.jitter_seed, o.jitter_amp = jitter_seed, 1e-15
    cs, res, info = BtCaseFull(), BtResult(), BtSolveInfo()
    tp, yp = C.POINTER(C.c_double)(), C.POINTER(C.c_double)()
    dp_warn = None
    if lib.bt_build_case(C.byref(ps), C.byref(cs)) == 0:       # warn before a run that may take long
        dp_warn = be.pressure_drop_warning(cs)
        if dp_warn:
            print(f"[run_case] WARNING -- {dp_warn}", flush=True)
    rc = lib.bt_run(C.byref(ps), C.byref(o), C.byref(cs), C.byref(res), C.byref(info), C.byref(tp), C.byref(yp))
    solve_dt = _time.perf_counter() - t_start
    n = 6 * cs.N
    try:
        if rc > 0:
            raise ValueError(info.message.decode())
        if rc < 0:
            raise RuntimeError(solver_failure_message(info.message.decode(), info.peak_v, cs.VMAX, dp_warn))
        Y = np.ctypeslib.as_array(yp, shape=(info.npoints * n,)).reshape(info.npoints, n).copy()
        raw = {'cs': {k: getattr(cs, k) for k in CASE_DOUBLES + CASE_INTS},
               'series': {k: np.ctypeslib.as_array(getattr(res, k), shape=(res.np,)).copy() for k in SERIES},
               'mb1': {k: getattr(res.mb1, k) for k, _ in BtMB._fields_},
               'mb2': {k: getattr(res.mb2, k) for k, _ in BtMB._fields_},
               'scal': {k: getattr(res, k) for k in ('T_bed_final_C', 'q1_dynamic', 'q1_iast', 'q2_dynamic', 'q2_iast')},
               'y1_min': res.y1_min,
               'info': {k: getattr(info, k) for k, _ in BtSolveInfo._fields_ if k != 'message'}}
    finally:
        lib.bt_free(tp); lib.bt_free(yp)
        if rc == 0:
            lib.bt_result_free(C.byref(res))
    r = assemble_result(p, raw, solve_dt, dp_warn)
    r.full_state = Y
    print(f"[run_case] full complete -- total {_time.perf_counter() - t_start:.2f}s "
          f"(y1_out final={r.y1_out[-1]:.6f}, target y_Feed={r.case.y_Feed})", flush=True)
    return r


def solver_failure_message(msg, peak_v, VMAX, dp_warn):
    """RuntimeError text when CVODE fails on the C engine (the web build has the same text in bt_results.js)."""
    return ("Every available solver failed on this case. SUNDIALS CVODE (C engine): "
            f"{msg}. What to try, in order: a shorter t_run, and a check that the isotherm "
            "parameters suit the temperature and pressure of this run. (Diagnostic: peak |velocity| reached "
            f"{peak_v:.4g} x v0 against VMAX={VMAX:g} x v0.)" + (f" {dp_warn}" if dp_warn else ""))


def assemble_result(p, raw, solve_dt, dp_warn):
    """bt_engine.Result from a finished C run, given as plain values (raw: cs fields, series, mb1/mb2 struct fields,
    scalars, y1_min, solver info). Pure, so the web build's JS twin (web/engine/bt_results.js assembleResult) can be
    gated against it on identical inputs (tests/parity_w3.py)."""
    import bt_engine as be
    cs, info, out = raw['cs'], raw['info'], raw['series']
    warnings = [dp_warn] if dp_warn else []
    if raw['y1_min'] < -be.Y1_NEG_REFLECT:
        warnings.append(f"y1 went to {raw['y1_min']:.3g} (below -{be.Y1_NEG_REFLECT:g}); those values are "
                        "reported as computed, the solution is suspect there")
        print(f"[run_case] WARNING -- {warnings[-1]}", flush=True)
    n = 6 * int(cs['N'])
    c = be.Case()
    nanok = lambda v: None if (isinstance(v, float) and v != v) else v
    for k in CASE_DOUBLES:
        setattr(c, k, float(cs[k]))
    c.tProbePct, c.DL_custom, c.beta1 = nanok(c.tProbePct), nanok(c.DL_custom), nanok(c.beta1)
    c.Dm_custom = nanok(c.Dm_custom)
    c.N = int(cs['N'])
    c.inert1, c.inert2 = bool(cs['inert1']), bool(cs['inert2'])
    c.use_inertial, c.trace2 = bool(cs['use_inertial']), bool(cs['trace2'])
    c.use_knudsen_solo = p['useKnudsenSolo']
    c.mode = p['mode']
    inert_iso = {'model': 'SSL', 'params': {'qs': 0.0, 'b0': 1e-10, 'dH': 0.0, '_basis': 'bar'}}
    c.comp1 = inert_iso if c.inert1 else p['comp1']
    c.comp2 = inert_iso if c.inert2 else p['comp2']
    c.res_flags, c.mtc_mode = p['resFlags'], p['mtcMode']
    c.hCfg1 = p.get('heatCfg1') or {'mode': 'auto'}
    c.hCfg2 = p.get('heatCfg2') or {'mode': 'auto'}
    c.disp_model = p.get('dispModel', be.DISP_DEFAULT)
    c.isotherm_mode = p.get('isothermMode', 'IAST')
    c.thermal = p.get('thermalMode') or be.THERMAL_DEFAULT
    c.thermal_mode = be.THERMAL_MODES[c.thermal]
    c.dm = p.get('dmMode') or be.DM_DEFAULT
    c.dm_mode = be.DM_MODES[c.dm]
    c.inlet = p.get('inletBC') or be.INLET_DEFAULT
    c.inlet_bc = be.INLET_BCS[c.inlet]

    m1, m2 = raw['mb1'], raw['mb2']
    tier = 'SUNDIALS CVODE (C engine)'
    r = be.Result()
    r.case = c
    r.warnings = warnings
    r.solver = {'used': 'cvode', 'label': 'SUNDIALS CVODE', 'tier': tier, 'engine': 'C', 'fallback': False,
                'constrained': bool(c.use_inertial),
                'attempts': [{'solver': 'cvode', 'ok': True, 'seconds': round(solve_dt, 2), 'nfev': int(info['nfev']),
                              'njev': int(info['njev']), 'points': int(info['npoints'])}]}
    if info['t_order_cap'] >= 0:
        r.solver['order_capped_at_s'] = float(info['t_order_cap'])
        print(f"[run_case] solver -- CVODE stalled at t={info['t_order_cap']:.4g}s; restarted from that state with "
              "the BDF order capped at 4", flush=True)
    r.tau, r.t = out['tau'], out['t']
    r.y1_out = out['y1_out']
    r.y2_out = 1 - r.y1_out
    for k in ('x1_last', 'P_out', 'T_out', 'Tw_out', 'x2_last', 'q1_last', 'q2_last', 'v_out', 'T25', 'T50', 'T75',
              'Tcustom'):
        setattr(r, k, out[k])
    r.mb1 = {'mole_accum': m1['mole_accum'], 'q_bt': m1['q_bt'], 'q_solid': m1['q_solid'], 'n_in': m1['n_in'], 'n_out': m1['n_out'],
             'err_pct': m1['err_pct'], 'closure_pct': m1['closure_pct'], 'closure_ref': REF_NAMES[m1['closure_ref']],
             'T_bed_final_C': m1['T_bed_final_C'], 'q1_eq_end_actualT': m1['q_eq_actualT'],
             'err_pct_actualT': m1['err_pct_actualT']}
    r.mb2 = {'mole_accum': m2['mole_accum'], 'q_bt': m2['q_bt'], 'q_solid': m2['q_solid'], 'q_breakthrough': m2['q_breakthrough'],
             'q_eq_target': m2['q_eq_target'], 'err_pct': m2['err_pct'], 'n_in': m2['n_in'], 'n_out': m2['n_out'],
             'closure_pct': m2['closure_pct'], 'closure_ref': REF_NAMES[m2['closure_ref']], 'trace': bool(c.trace2),
             'T_bed_final_C': m2['T_bed_final_C'], 'q_eq_target_actualT': m2['q_eq_actualT'],
             'err_pct_actualT': m2['err_pct_actualT']}
    r.mole_accum_1, r.q1_bt = r.mb1['mole_accum'], r.mb1['q_bt']
    r.mole_accum_2, r.q2_bt = r.mb2['mole_accum'], r.mb2['q_bt']
    scal = raw['scal']
    r.T_bed_final_C = scal['T_bed_final_C']
    r.iast_check = {'q1_dynamic': scal['q1_dynamic'], 'q1_iast': scal['q1_iast'],
                    'q2_dynamic': scal['q2_dynamic'], 'q2_iast': scal['q2_iast']}
    nfev = int(info['nfev']) + int(info['nfev_jac'])
    print(f"[run_case] sim ended -- {tier} solve took {solve_dt:.2f}s | nfev={nfev} njev={int(info['njev'])}"
          + (f" | avg {solve_dt / nfev * 1e6:.1f} us/rhsfn-call" if nfev else "")
          + f" | peak |velocity| seen: {info['peak_v']:.4g} x v0 (VMAX={cs['VMAX']:g} x v0)", flush=True)
    print(f"[run_case] solver -- used=cvode fallback=False constraints={'on' if c.use_inertial else 'off'} "
          f"n_unknowns={n} | cvode:ok {round(solve_dt, 2)}s ({int(info['npoints'])} steps) | engine=C band LU, "
          f"{int(info['ngroups'])} Jacobian groups", flush=True)
    _mb_warn = be.mass_balance_warning(r)
    if _mb_warn:
        r.warnings.append(_mb_warn)
        print(f"[run_case] WARNING -- {_mb_warn}", flush=True)
    return r


def _f(v):
    return float('nan') if v is None else float(v)


def case_to_struct(c):
    s = BtCase()
    s.use_inertial = 1 if c.use_inertial else 0
    for f, _ in BtCase._fields_[1:]:
        setattr(s, f, _f(getattr(c, f, None)))
    return s


def iso_to_struct(comp):
    s = BtIso()
    s.model = ISO_MODELS.index(comp['model'])
    p = comp['params']
    s.basis = BASIS[p.get('_basis', 'bar')]
    for k in ISO_FIELDS:
        setattr(s, k, float(p[k]) if k in p else float('nan'))
    return s


def heat_to_struct(hcfg):
    s = BtHeat()
    hcfg = hcfg or {'mode': 'auto'}
    s.mode = HEAT_MODES.get(hcfg.get('mode'), 0)
    for k in ('value', 'm', 'c'):
        setattr(s, k, float(hcfg[k]) if k in hcfg and hcfg[k] is not None else float('nan'))
    return s


def mtc_to_struct(mode, res_flags, Rp, eps_p, tort, mu, v_super, rho_s, r_pore, Dc1, Rc1, Dc2, Rc2,
                  use_knudsen_solo, M1, M2, kLDF1, kLDF2):
    if mode not in MTC_MODES:
        raise ValueError(f"Unknown mtcMode {mode!r}. Expected one of: " + ", ".join(sorted(MTC_MODES)))
    s = BtMtc()
    s.mode = MTC_MODES[mode]
    rf = res_flags or {}
    s.res_film, s.res_macro = int(bool(rf.get('film'))), int(bool(rf.get('macro')))
    s.res_knudsen, s.res_micro = int(bool(rf.get('knudsen'))), int(bool(rf.get('micro')))
    s.use_knudsen_solo = int(bool(use_knudsen_solo))
    for k, v in (('Rp', Rp), ('eps_p', eps_p), ('tort', tort), ('mu', mu), ('v_super', v_super), ('rho_s', rho_s),
                 ('r_pore', r_pore), ('Dc1', Dc1), ('Rc1', Rc1), ('Dc2', Dc2), ('Rc2', Rc2), ('M1', M1), ('M2', M2),
                 ('kLDF1', kLDF1), ('kLDF2', kLDF2)):
        setattr(s, k, _f(v))
    return s


def rhs_case_to_struct(c):
    """Marshal a bt_engine Case into BtRhsCase, raising the same errors Python's rhs would raise."""
    s = BtRhsCase()
    s.erg = case_to_struct(c)
    s.comp[0], s.comp[1] = iso_to_struct(c.comp1), iso_to_struct(c.comp2)
    s.heat[0], s.heat[1] = heat_to_struct(c.hCfg1), heat_to_struct(c.hCfg2)
    s.mtc = mtc_to_struct(c.mtc_mode, c.res_flags, c.r_p, c.eps_p, c.tort, c.mu, c.eps * c.v0, c.rho_s, c.r_pore,
                          c.Dc1, c.Rc1, c.Dc2, c.Rc2, c.use_knudsen_solo, c.M1, c.M2, c.kLDF1, c.kLDF2)
    s.N = int(c.N)
    if c.isotherm_mode not in ('IAST', 'competitive'):
        raise ValueError(f"isothermMode must be 'IAST' or 'competitive', got '{c.isotherm_mode}'.")
    s.isotherm_mode = 1 if c.isotherm_mode == 'competitive' else 0
    s.thermal_mode = int(getattr(c, 'thermal_mode', 0))
    s.dm_mode = int(getattr(c, 'dm_mode', 0))
    s.inlet_bc = int(getattr(c, 'inlet_bc', 0))
    if c.disp_model not in DISP:
        raise ValueError(f"Unknown dispModel {c.disp_model!r}. Expected one of: " + ", ".join(sorted(DISP)))
    s.disp_model = DISP[c.disp_model]
    if c.disp_model == 'custom':
        import bt_engine as _be
        if c.DL_custom is None or not (0.0 < c.DL_custom <= _be.DL_CUSTOM_MAX):
            raise ValueError(f"custom D_L must be in (0, {_be.DL_CUSTOM_MAX:g}] m2/s, got {c.DL_custom!r}")
    s.inert1, s.inert2 = int(bool(c.inert1)), int(bool(c.inert2))
    for k in RHS_DOUBLES:
        setattr(s, k, _f(c.Dm_feed if k == 'Dm_const' else getattr(c, k)))
    return s


def _lib_dirs():
    here = os.path.dirname(os.path.abspath(__file__))
    dirs = [os.path.join(here, 'core'), here]
    base = getattr(sys, '_MEIPASS', None)
    if base:
        dirs = [os.path.join(base, 'core'), base] + dirs
    return dirs


def _libname():
    if sys.platform.startswith('win'):
        return 'bt_core.dll'
    if sys.platform == 'darwin':
        return 'bt_core.dylib'
    return 'bt_core.so'


_LIB = None


def load():
    """Load and type the C core once. Raises OSError/RuntimeError with a clear message if unavailable."""
    global _LIB
    if _LIB is not None:
        return _LIB
    name = _libname()
    path = next((os.path.join(d, name) for d in _lib_dirs() if os.path.exists(os.path.join(d, name))), None)
    if path is None:
        raise OSError(f"C core {name} not found in {_lib_dirs()} - build it with core/build.sh")
    lib = C.CDLL(path)
    d, i = C.c_double, C.c_int
    DP, BP, IP = C.POINTER(C.c_double), C.POINTER(C.c_ubyte), C.POINTER(C.c_int)
    pc, pi_, ph, pm = C.POINTER(BtCase), C.POINTER(BtIso), C.POINTER(BtHeat), C.POINTER(BtMtc)
    sig = {
        'bt_abi_version': (i, []),
        'bt_aff_bar': (d, [d, d, i, d, d]),
        'bt_clamp_q': (d, [d]), 'bt_clamp_q0': (d, [d]), 'bt_clamp_psi': (d, [d]),
        'bt_weno_edge': (d, [d, d, d]), 'bt_weno_int': (d, [d, d, d]),
        'bt_compute_Dm': (d, [d, d, d, d, d, d]),
        'bt_knudsen_Dm': (d, [d, d, d]),
        'bt_axial_dispersion': (d, [i, d, d, d, d, d, d, d]),
        'bt_wakao_film_coeff': (d, [d] * 8),
        'bt_ergun_B': (d, [pc, d, d]), 'bt_ergun_V': (d, [pc, d, d, d]),
        'bt_clip_ergun_v': (d, [pc, d]), 'bt_thermal_peclet': (d, [pc, d, d]),
        'bt_ergun_DP': (d, [pc, d, d, d]),
        'bt_q': (d, [pi_, d, d]), 'bt_psi': (d, [pi_, d, d]), 'bt_sat_cap': (d, [pi_]),
        'bt_competitive_solve': (i, [pi_, pi_, i] + [DP] * 4 + [DP] * 2),
        'bt_iast2_solve_vec': (None, [pi_, pi_, i] + [DP] * 4 + [BP, d, i, DP, DP, BP] + [DP] * 4 + [BP]),
        'bt_iast_solve_vec': (None, [pi_, pi_, i] + [DP] * 4 + [DP, DP, BP] + [DP] * 4 + [BP, BP]),
        'bt_isosteric_heat': (d, [pi_, ph, d, d, d]),
        'bt_compute_MTC': (None, [pm, d, d, d, d, d, d, DP, DP]),
        'bt_rhs_create': (C.c_void_p, [C.POINTER(BtRhsCase), C.POINTER(C.c_int)]),
        'bt_rhs_eval': (i, [C.c_void_p, d, DP, DP]),
        'bt_rhs_peak_v': (d, [C.c_void_p]),
        'bt_rhs_get_cache': (None, [C.c_void_p, DP, DP, BP]),
        'bt_rhs_free': (None, [C.c_void_p]),
        'bt_rhs_debug': (DP, [C.c_void_p, C.c_char_p]),
        'bt_build_case': (i, [C.POINTER(BtParams), C.POINTER(BtCaseFull)]),
        'bt_last_error': (C.c_char_p, []),
        'bt_compute_qs0': (d, [pi_, pi_, d]),
        'bt_isotherm_solve_scalar': (None, [i, pi_, pi_, d, d, d, d, DP, DP]),
        'bt_eq_loading': (None, [C.POINTER(BtCaseFull), d, d, DP, DP]),
        'bt_build_initial_condition': (None, [C.POINTER(BtCaseFull), DP]),
        'bt_rhs_ncells': (i, [C.c_void_p]),
        'bt_rhs_set_jitter': (None, [C.c_void_p, C.c_ulonglong, d]),
        'bt_solve_default_opts': (None, [C.POINTER(BtSolveOpts)]),
        'bt_solve_cvode': (i, [C.POINTER(BtCaseFull), C.POINTER(BtSolveOpts), C.POINTER(DP), C.POINTER(DP),
                               C.POINTER(BtSolveInfo)]),
        'bt_free': (None, [C.c_void_p]),
        'bt_postprocess': (i, [C.POINTER(BtCaseFull), i, DP, DP, C.POINTER(BtResult)]),
        'bt_result_free': (None, [C.POINTER(BtResult)]),
        'bt_np_sum': (d, [DP, i]),
        'bt_trapezoid': (d, [DP, DP, i]),
        'bt_simpson': (d, [DP, DP, i]),
        'bt_linspace': (None, [d, d, i, DP]),
        'bt_reflect_negative_y1': (None, [C.c_void_p, C.c_int] + [C.c_void_p] * 10),
        'bt_clamp_reported_y1': (C.c_double, [C.c_int, C.c_int, C.c_void_p]),
        'bt_run': (i, [C.POINTER(BtParams), C.POINTER(BtSolveOpts), C.POINTER(BtCaseFull), C.POINTER(BtResult),
                       C.POINTER(BtSolveInfo), C.POINTER(DP), C.POINTER(DP)]),
        'bt_jac_nnz': (i, [i]),
        'bt_jac_pattern_csc': (None, [i, IP, IP]),
        'bt_group_columns': (i, [i, IP, IP, IP, IP]),
        'bt_constraints': (None, [i, DP]),
        'bt_fd_jacobian': (i, [C.c_void_p, d, DP, DP, DP, i, IP, IP, IP, DP, DP]),
    }
    for fname, (res, args) in sig.items():
        fn = getattr(lib, fname)
        fn.restype, fn.argtypes = res, args
    if lib.bt_abi_version() != ABI_VERSION:
        raise RuntimeError(f"{path} has ABI {lib.bt_abi_version()}, bridge expects {ABI_VERSION}: rebuild the C core")
    lib.bt_core_path = path
    _LIB = lib
    return lib


def dptr(a):
    return None if a is None else a.ctypes.data_as(C.POINTER(C.c_double))


def bptr(a):
    return None if a is None else a.ctypes.data_as(C.POINTER(C.c_ubyte))


class CRhs:
    """rhs(t, y) -> dydt backed by bt_rhs_eval; drop-in for the closure bt_engine.make_rhs(c) returns.
    The returned array is a reused buffer, exactly like the Python rhs."""

    def __init__(self, c, lib=None):
        self.lib = lib or load()
        self.N = int(c.N)
        self._case = rhs_case_to_struct(c)
        err = C.c_int(0)
        self._h = self.lib.bt_rhs_create(C.byref(self._case), C.byref(err))
        if not self._h:
            raise ValueError(RHS_ERRORS.get(err.value, f"bt_rhs_create error {err.value}"))
        self._out = np.empty(6 * self.N)
        self._outp = dptr(self._out)
        self._yp_cache = None
        self.peak_v_abs = np.zeros(1)

    def __call__(self, t, y):
        y = np.ascontiguousarray(y, dtype=np.float64)
        self.lib.bt_rhs_eval(self._h, float(t), dptr(y), self._outp)
        self.peak_v_abs[0] = self.lib.bt_rhs_peak_v(self._h)
        return self._out

    def debug(self, name):
        p = self.lib.bt_rhs_debug(self._h, name.encode())
        if not p:
            raise KeyError(name)
        return np.ctypeslib.as_array(p, shape=(self.N,)).copy()

    def cache(self):
        w0, w1, v = np.empty(self.N), np.empty(self.N), np.empty(self.N, np.uint8)
        self.lib.bt_rhs_get_cache(self._h, dptr(w0), dptr(w1), bptr(v))
        return w0, w1, v.astype(bool)

    def __del__(self):
        h = getattr(self, '_h', None)
        if h:
            self.lib.bt_rhs_free(h)
            self._h = None


def make_c_rhs(c):
    """C-backed replacement for bt_engine.make_rhs(c)."""
    return CRhs(c)
