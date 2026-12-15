// Results for the web build: the JS twin of bt_core_bridge.run_case_c / assemble_result, bt_engine warnings and
// bt_engine.result_to_json, plus the /api/simulate flow (bt_server). Same keys, same order, same numbers;
// gated by tests/parity_w3.py.
import { BT } from './bt_data.js?v=2f7e04e7e6';
import { PyError, fmtG, fmtE, fmtF, reprFloat, pyBool } from './bt_pyfmt.js?v=2f7e04e7e6';
import { prepareRequest, runParams, paramsToStruct, HttpError } from './bt_inputs.js?v=2f7e04e7e6';

const has = (d, k) => d !== null && typeof d === 'object' && Object.prototype.hasOwnProperty.call(d, k);
const get = (d, k, dflt) => (has(d, k) ? d[k] : dflt);
const nanToNull = (v) => (typeof v === 'number' && v !== v ? null : v);
function pyStr(x) {
  if (x === null || x === undefined) return 'None';
  if (x === true) return 'True';
  if (x === false) return 'False';
  if (typeof x === 'number') return Number.isInteger(x) && Math.abs(x) < 1e21 ? String(x) : reprFloat(x);
  if (typeof x === 'string') return x;
  return JSON.stringify(x);
}

// ---- bt_engine warnings ----------------------------------------------------------------------------------------
export function pressureDropWarning(c) {
  if (!(c.dP_cell_rel < BT.DP_CELL_WARN)) return null;
  const totalPa = c.dP_cell_rel * c.N * c.P_Feed;
  const severe = c.dP_cell_rel < BT.DP_CELL_WARN / 10;
  const head = severe ? 'Very low pressure drop' : 'Low pressure drop';
  const risk = severe ? 'The run is likely to stall or fail (half of such test runs did).'
                      : 'The run may be slow; a stall is unlikely but possible.';
  return `${head}: ${fmtG(totalPa, 3)} Pa across the bed, ${fmtE(c.dP_cell_rel, 1)} of the pressure between neighbouring `
    + `grid cells, below the solver's pressure resolution (${fmtG(BT.DP_CELL_WARN)}). ${risk} To raise it, change the `
    + 'inputs: a higher feed flow, smaller particles or a longer column.';
}

export function massBalanceWarning(r) {
  const mb = r.mb1;
  const flow = Math.max(Math.abs(mb.n_in), Math.abs(mb.n_out));
  if (!(flow > 0 && Math.abs(mb.err_pct) > 1.0)) return null;
  const uptake = Math.abs(mb.mole_accum) / flow;
  const resid = Math.abs(mb.err_pct) / 100 * uptake;
  if (resid >= BT.MB_FLOW_NOISE) return null;
  return `Mass balance check not meaningful for this run: the bed took up ${fmtG(uptake * 100, 2)} % of the `
    + `component-1 flow through it, and the closure residual is ${fmtG(resid * 100, 2)} % of that flow, within `
    + `the accuracy of integrating the inlet and outlet flows. The ${fmtG(Math.abs(mb.err_pct), 3)} % error is `
    + 'relative to the small uptake, not a lost amount.';
}

export function solverFailureMessage(msg, peakV, VMAX, dpWarn) {
  return 'Every available solver failed on this case. SUNDIALS CVODE (C engine): '
    + `${msg}. What to try, in order: a shorter t_run, and a check that the isotherm `
    + 'parameters suit the temperature and pressure of this run. (Diagnostic: peak |velocity| reached '
    + `${fmtG(peakV, 4)} x v0 against VMAX=${fmtG(VMAX)} x v0.)` + (dpWarn ? ` ${dpWarn}` : '');
}

// Python round(x, 2) for a timing figure (not compared by the gates).
const round2 = (x) => Math.round(x * 100) / 100;

// ---- bt_core_bridge.assemble_result -----------------------------------------------------------------------------
export function assembleResult(p, raw, solveDt, dpWarn, log = () => {}) {
  const { cs, info, series: out } = raw;
  const warnings = dpWarn ? [dpWarn] : [];
  if (raw.y1_min < -BT.Y1_NEG_REFLECT) {
    warnings.push(`y1 went to ${fmtG(raw.y1_min, 3)} (below -${fmtG(BT.Y1_NEG_REFLECT)}); those values are `
      + 'reported as computed, the solution is suspect there');
    log(`[run_case] WARNING -- ${warnings[warnings.length - 1]}`);
  }
  const n = 6 * cs.N;
  const c = {};
  for (const k of BT.CASE_DOUBLES) c[k] = cs[k];
  c.tProbePct = nanToNull(c.tProbePct); c.DL_custom = nanToNull(c.DL_custom); c.beta1 = nanToNull(c.beta1);
  c.Dm_custom = nanToNull(c.Dm_custom);
  c.N = cs.N;
  c.inert1 = !!cs.inert1; c.inert2 = !!cs.inert2;
  c.use_inertial = !!cs.use_inertial; c.trace2 = !!cs.trace2;
  c.use_knudsen_solo = p.useKnudsenSolo;
  c.mode = p.mode;
  const inertIso = () => ({ model: 'SSL', params: { qs: 0.0, b0: 1e-10, dH: 0.0, _basis: 'bar' } });
  c.comp1 = c.inert1 ? inertIso() : p.comp1;
  c.comp2 = c.inert2 ? inertIso() : p.comp2;
  c.res_flags = p.resFlags; c.mtc_mode = p.mtcMode;
  c.hCfg1 = pyBool(get(p, 'heatCfg1', null)) ? p.heatCfg1 : { mode: 'auto' };
  c.hCfg2 = pyBool(get(p, 'heatCfg2', null)) ? p.heatCfg2 : { mode: 'auto' };
  c.disp_model = get(p, 'dispModel', BT.DISP_DEFAULT);
  c.thermal = get(p, 'thermalMode', null) || BT.THERMAL_DEFAULT;
  c.inlet = get(p, 'inletBC', null) || BT.INLET_DEFAULT;
  c.dm = get(p, 'dmMode', null) || BT.DM_DEFAULT;
  c.isotherm_mode = get(p, 'isothermMode', 'IAST');

  const m1 = raw.mb1, m2 = raw.mb2;
  const tier = 'SUNDIALS CVODE (C engine)';
  const r = { case: c, warnings };
  r.solver = { used: 'cvode', label: 'SUNDIALS CVODE', tier, engine: 'C', fallback: false, constrained: c.use_inertial,
               attempts: [{ solver: 'cvode', ok: true, seconds: round2(solveDt), nfev: info.nfev, njev: info.njev,
                            points: info.npoints }] };
  if (info.t_order_cap >= 0) {
    r.solver.order_capped_at_s = info.t_order_cap;
    log(`[run_case] solver -- CVODE stalled at t=${fmtG(info.t_order_cap, 4)}s; restarted from that state with `
      + 'the BDF order capped at 4');
  }
  r.tau = out.tau; r.t = out.t;
  r.y1_out = out.y1_out;
  r.y2_out = out.y1_out.map((v) => 1 - v);
  for (const k of ['x1_last', 'P_out', 'T_out', 'Tw_out', 'x2_last', 'q1_last', 'q2_last', 'v_out', 'T25', 'T50', 'T75', 'Tcustom'])
    r[k] = out[k];
  const ref = (i) => BT.REF_NAMES[String(i)];
  r.mb1 = { mole_accum: m1.mole_accum, q_bt: m1.q_bt, q_solid: m1.q_solid, n_in: m1.n_in, n_out: m1.n_out, err_pct: m1.err_pct,
            closure_pct: m1.closure_pct, closure_ref: ref(m1.closure_ref), T_bed_final_C: m1.T_bed_final_C,
            q1_eq_end_actualT: m1.q_eq_actualT, err_pct_actualT: m1.err_pct_actualT };
  r.mb2 = { mole_accum: m2.mole_accum, q_bt: m2.q_bt, q_solid: m2.q_solid, q_breakthrough: m2.q_breakthrough, q_eq_target: m2.q_eq_target,
            err_pct: m2.err_pct, n_in: m2.n_in, n_out: m2.n_out, closure_pct: m2.closure_pct,
            closure_ref: ref(m2.closure_ref), trace: c.trace2, T_bed_final_C: m2.T_bed_final_C,
            q_eq_target_actualT: m2.q_eq_actualT, err_pct_actualT: m2.err_pct_actualT };
  r.mole_accum_1 = r.mb1.mole_accum; r.q1_bt = r.mb1.q_bt;
  r.mole_accum_2 = r.mb2.mole_accum; r.q2_bt = r.mb2.q_bt;
  const scal = raw.scal;
  r.T_bed_final_C = scal.T_bed_final_C;
  r.iast_check = { q1_dynamic: scal.q1_dynamic, q1_iast: scal.q1_iast, q2_dynamic: scal.q2_dynamic, q2_iast: scal.q2_iast };
  const nfev = info.nfev + info.nfev_jac;
  log(`[run_case] sim ended -- ${tier} solve took ${fmtF(solveDt, 2)}s | nfev=${nfev} njev=${info.njev}`
    + (nfev ? ` | avg ${fmtF(solveDt / nfev * 1e6, 1)} us/rhsfn-call` : '')
    + ` | peak |velocity| seen: ${fmtG(info.peak_v, 4)} x v0 (VMAX=${fmtG(cs.VMAX)} x v0)`);
  log(`[run_case] solver -- used=cvode fallback=False constraints=${c.use_inertial ? 'on' : 'off'} `
    + `n_unknowns=${n} | cvode:ok ${round2(solveDt)}s (${info.npoints} steps) | engine=C (WebAssembly) band LU, `
    + `${info.ngroups} Jacobian groups`);
  const mbWarn = massBalanceWarning(r);
  if (mbWarn) { r.warnings.push(mbWarn); log(`[run_case] WARNING -- ${mbWarn}`); }
  return r;
}

// ---- bt_engine._round_sig and result_to_json --------------------------------------------------------------------
const POW10 = new Map();
const pow10 = (k) => { if (!POW10.has(k)) POW10.set(k, Number(`1e${k}`)); return POW10.get(k); };   // correctly rounded 10**k
function rint(x) {                                    // numpy.round to an integer: half to even
  const f = Math.floor(x), d = x - f;
  if (d < 0.5) return f;
  if (d > 0.5) return f + 1;
  return f % 2 === 0 ? f : f + 1;
}

export function roundSig(a, digits) {
  const out = Float64Array.from(a);
  let peak = 0;
  for (const v of out) if (Number.isFinite(v) && Math.abs(v) > peak) peak = Math.abs(v);
  if (peak > 0) {
    const floor = peak * BT.NOISE_FLOOR_REL;
    for (let i = 0; i < out.length; i++) if (Number.isFinite(out[i]) && Math.abs(out[i]) < floor) out[i] = 0;
  }
  for (let i = 0; i < out.length; i++) {
    const v = out[i];
    if (!Number.isFinite(v) || v === 0) continue;
    const mag = Math.floor(Math.log10(Math.abs(v)));
    const shift = Math.min(Math.max(digits - 1 - mag, -300), 300);
    const factor = pow10(shift);
    out[i] = rint(v * factor) / factor;
  }
  return out;
}

export function resultToJson(r, inputParams, log = () => {}) {
  const L = (arr, digits = BT.OUT_SIG_DIGITS) => {
    const v = roundSig(arr, digits);
    let bad = 0;
    const res = Array.from(v, (x) => (Number.isFinite(x) ? x : (bad++, null)));
    if (bad) log(`[run_case] WARNING: ${bad} non-finite value(s) in an output series -- sent as null so the chart `
      + 'shows a gap instead of the whole run failing to serialise.');
    return res;
  };
  const c = r.case;
  const out = {
    time: L(r.t, BT.TIME_SIG_DIGITS), tau: L(r.tau, BT.TIME_SIG_DIGITS),
    y1out: L(r.y1_out), y2out: L(r.y2_out),
    Pout: L(r.P_out), Tout: L(r.T_out), Twout: L(r.Tw_out),
    vout: L(r.v_out),
    q1out: L(r.q1_last), q2out: L(r.q2_last),
    T25: L(r.T25), T50: L(r.T50), T75: L(r.T75),
    Tcustom: c.tProbePct === null ? r.t.map(() => null) : L(r.Tcustom),
  };
  const p = inputParams || {};
  const meta = {
    mode: c.mode, mtcMode: c.mtc_mode, isothermMode: c.isotherm_mode,
    gas1: get(p, 'gas1', null), gas2: get(p, 'gas2', null),
    comp1: c.comp1, comp2: c.comp2,
    Q_Feed: c.Q_Feed, P0: c.P0, Lv0: c.Lv0, mass_ads: c.mass_ads,
    flowConst: c.P0 * c.eps * c.bed_csa * c.v0 / (BT.R_GAS * c.T0),
    T0_K: c.T0,
    v0: c.v0, rho_g0: c.rho_g0,
    qsat1: c.qsat1, qsat2: c.qsat2,
    y_Feed: c.y_Feed, y_Feed_input: c.y_Feed_input, y2_feed: c.y2_feed,
    trace2: c.trace2, Y2_TRACE: BT.Y2_TRACE, tProbePct: c.tProbePct,
    Dm_feed: c.Dm_feed, Dl_feed: c.Dl_feed, Pe_feed: c.Pe_feed,
    dispModel: c.disp_model, DL_custom: c.DL_custom, thermalMode: c.thermal, inletBC: c.inlet,
    dmMode: c.dm, Dm_custom: c.Dm_custom,
    kappa: c.kappa, u_mf: c.u_mf, u_super: c.u_super,
    fluidRatio: c.fluid_ratio, Ar_num: c.Ar_num, Re_mf: c.Re_mf,
    pi1: c.pi1, pi2: c.pi2, pi3: c.pi3,
    bt1: c.bt1, bt2: c.bt2, q1e: c.q1e, q2e: c.q2e,
    q1_init: c.q1_init, q2_init: c.q2_init,
    beta1: has(c, 'beta1') ? c.beta1 : null,
    q1_eq_start: c.q1_eq_start, q1_eq_end: c.q1_eq_end, q1_eq_swing: c.q1_eq_swing,
    q2_eq_start: c.q2_eq_start, q2_eq_end: c.q2_eq_end, q2_eq_swing: c.q2_eq_swing,
    dP_cell_rel: c.dP_cell_rel, dP_bed_Pa: c.dP_cell_rel * c.N * c.P_Feed,
    warnings: [...(r.warnings || [])],
    mb1: r.mb1, mb2: r.mb2,
    mole_accum_1: r.mole_accum_1, mole_accum_2: r.mole_accum_2,
    q1_bt: r.q1_bt, q2_bt: r.q2_bt,
    iastCheck: r.iast_check,
    solver: r.solver || null,
    inputs: p,
  };
  return { out, meta: JSON.parse(JSON.stringify(meta, (k, v) => (typeof v === 'number' && !Number.isFinite(v) ? `__nonfinite_${v}` : v)),
                                 (k, v) => (typeof v === 'string' && v.startsWith('__nonfinite_') ? Number(v.slice(12)) : v)) };
}

// The server answers 500 when a payload holds NaN or Infinity (JSON cannot carry them): same here.
export function checkSerialisable(payload) {
  const bad = [];
  const walk = (v, path) => {
    if (typeof v === 'number' && !Number.isFinite(v)) bad.push(path);
    else if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) walk(x, `${path}.${k}`);
  };
  walk(payload, '');
  if (bad.length)
    throw new HttpError(500, 'The solve finished but its result could not be encoded as JSON (Out of range float values '
      + "are not JSON compliant). Please report this with the Advanced Logs output, which names the affected series.");
}

// ---- bt_server._config_line --------------------------------------------------------------------------------------
export function configLine(body) {
  const isDict = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
  const m = (key) => {
    const c = get(body, key, null);
    if (!isDict(c)) return '?';
    const pars = pyBool(get(c, 'params', null)) ? c.params : {};
    return `${pyStr(get(c, 'model', '?'))}/${pyStr(isDict(pars) ? get(pars, '_basis', '?') : '?')}`;
  };
  const h = (key) => { const c = get(body, key, null); return isDict(c) ? pyStr(get(c, 'mode', '?')) : '?'; };
  const momentum = (b) => { const v = get(b, 'useErgunInertial', null); return v === null ? '?' : (pyBool(v) ? 'ergun' : 'darcy'); };
  const flags = pyBool(get(body, 'resFlags', null)) ? body.resFlags : {};
  const on = ['film', 'macro', 'knudsen', 'micro'].filter((k) => pyBool(get(flags, k, null))).join(',') || 'none';
  const flow = get(body, 'flowMode', '?');
  const flowVal = flow === 'Q' ? get(body, 'Q_Feed', null) : get(body, 'v0_input', null);
  const g = (k) => pyStr(get(body, k, '?'));
  return `comp1=${m('comp1')} comp2=${m('comp2')} `
    + `heat=${h('heatCfg1')}/${h('heatCfg2')} `
    + `isotherm=${g('isothermMode')} mtc=${g('mtcMode')} `
    + `res[${on}] momentum=${momentum(body)} `
    + `gases=${g('gas1')}/${g('gas2')} `
    + `y_Feed=${g('y_Feed')} flow=${pyStr(flow)}:${pyStr(flowVal)} `
    + `T=${g('T_Feed_C')}C P=${g('P_Feed_bar')}bar `
    + `r_p=${g('r_p')} rho_s=${g('rho_s')}`;
}

// ---- the /api/simulate flow: prepare, run in WebAssembly, build the payload ---------------------------------------
// Returns the result_to_json payload, or throws HttpError(status, detail) with the server's message.
export function simulate(eng, body, { log = () => {}, opts = {} } = {}) {
  const prep = prepareRequest(body);
  if (prep.ignored.length)
    log(`[simulate] ignored ${prep.ignored.length} key(s) the engine does not read: ` + prep.ignored.slice(0, 12).join(', ')
      + (prep.ignored.length > 12 ? ' ...' : ''));
  log(`[simulate] case queued -- preset=${prep.presetName} mode=${pyStr(prep.mode)} N_grid=${prep.N_grid} `
    + `t_run=${fmtG(prep.t_run)}s start=webassembly`);
  log('[simulate] config -- ' + configLine(prep.body));
  const fail = (msg) => {
    log(`[simulate] the failing run was -- ${configLine(prep.body)}`);
    return new HttpError(422, `Solve failed: ${msg}\n\nThe run that failed: ` + configLine(prep.body));
  };
  const p = runParams(prep);
  const t0 = (typeof performance !== 'undefined' ? performance : Date).now();
  log(`[run_case] sim started -- engine=C (WebAssembly) mode=${pyStr(p.mode)} N_grid=${p.N_grid} t_run=${reprFloat(p.t_run)}`);
  let ps;
  try { ps = paramsToStruct(p); } catch (e) { if (e instanceof PyError) throw fail(e.message); throw e; }
  let dpWarn = null;
  const pre = eng.buildCase(ps);
  if (pre.rc === 0) {
    dpWarn = pressureDropWarning(pre.cs);
    if (dpWarn) log(`[run_case] WARNING -- ${dpWarn}`);
  }
  const run = eng.run(ps, opts);
  const solveDt = ((typeof performance !== 'undefined' ? performance : Date).now() - t0) / 1000;
  if (run.rc > 0) throw fail(run.info.message);
  if (run.rc < 0) throw fail(solverFailureMessage(run.info.message, run.info.peak_v, run.cs.VMAX, dpWarn));
  const raw = { cs: run.cs, info: run.info, series: Object.fromEntries(Object.entries(run.series).map(([k, v]) => [k, Array.from(v)])),
                mb1: run.res.mb1, mb2: run.res.mb2,
                scal: { T_bed_final_C: run.res.T_bed_final_C, q1_dynamic: run.res.q1_dynamic, q1_iast: run.res.q1_iast,
                        q2_dynamic: run.res.q2_dynamic, q2_iast: run.res.q2_iast },
                y1_min: run.res.y1_min };
  const r = assembleResult(p, raw, solveDt, dpWarn, log);
  const payload = resultToJson(r, prep.body, log);
  checkSerialisable(payload);
  log(`[run_case] full complete -- total ${fmtF(solveDt, 2)}s (y1_out final=${fmtF(r.y1_out[r.y1_out.length - 1], 6)}, `
    + `target y_Feed=${reprFloat(r.case.y_Feed)})`);
  return { payload, raw, p, prep, solveDt, dpWarn };
}

export { HttpError };
