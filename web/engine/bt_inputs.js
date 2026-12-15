// Inputs for the web build: the JS twin of bt_server.prepare_request / _validate_body and
// bt_core_bridge.params_to_struct. Same checks, same order, same messages; gated by tests/parity_w2.py.
import { BT } from './bt_data.js?v=2f7e04e7e6';
import { PyError, pyFloat, pyInt, pyBool, pyRepr, fmtG, reprFloat, getKey, isDict } from './bt_pyfmt.js?v=2f7e04e7e6';

export class HttpError extends Error {
  constructor(status, detail) { super(detail); this.status = status; this.detail = detail; }
}

const has = (d, k) => isDict(d) && Object.prototype.hasOwnProperty.call(d, k);
const get = (d, k, dflt) => (has(d, k) ? d[k] : dflt);
const sorted = (a) => [...a].sort();
// str(x) inside an f-string, for values that came from JSON (JS integers are Python ints).
function pyStr(x) {
  if (typeof x === 'string') return x;
  if (typeof x === 'number') return Number.isInteger(x) && Math.abs(x) < 1e21 ? String(x) : reprFloat(x);
  return pyRepr(x);
}
const isFinite_ = (v) => !(v !== v || v === Infinity || v === -Infinity);
const ENGINE_KEYS = new Set(BT.ENGINE_KEYS);

function validateBody(body) {
  const problems = [];
  for (const [key, [lo, hi, label, exLo, exHi]] of Object.entries(BT.FIELD_RULES)) {
    if (!has(body, key) || body[key] === null) continue;
    let v;
    try { v = pyFloat(body[key]); } catch (e) {
      if (!(e instanceof PyError) || !['TypeError', 'ValueError'].includes(e.pyType)) throw e;
      problems.push(`${label} (${key}) is not a number: ${pyRepr(body[key])}`);
      continue;
    }
    if (!isFinite_(v)) { problems.push(`${label} (${key}) is not finite`); continue; }
    if (exLo ? v <= lo : v < lo)
      problems.push(`${label} (${key}) = ${fmtG(v)} must be ${exLo ? 'greater than' : 'at least'} ${fmtG(lo)}`);
    else if (exHi ? v >= hi : v > hi)
      problems.push(`${label} (${key}) = ${fmtG(v)} must be ${exHi ? 'less than' : 'at most'} ${fmtG(hi)}`);
  }
  const num = (k) => { try { return pyFloat(getKey(body, k)); } catch (e) { return null; } };
  const rIn = num('r_in'), rOut = num('r_out'), rP = num('r_p');
  if (rIn !== null && rOut !== null && rOut <= rIn) problems.push(`r_out (${fmtG(rOut)}) must be larger than r_in (${fmtG(rIn)})`);
  if (rIn !== null && rP !== null && rP >= rIn) problems.push(`r_p (${fmtG(rP)}) must be smaller than r_in (${fmtG(rIn)})`);

  const mtc = get(body, 'mtcMode', null);
  if (mtc !== null && !BT.MTC_MODES_SORTED.includes(mtc))
    problems.push(`mtcMode (${pyRepr(mtc)}) must be one of: ` + BT.MTC_MODES_SORTED.join(', '));

  if (mtc === 'constant')
    for (const [i, k] of [[1, 'kLDF1'], [2, 'kLDF2']]) {
      const v = num(k);
      if (v === null || !Number.isFinite(v)) problems.push(`mtcMode 'constant' needs ${k} [1/s] for component ${i}`);
      else if (!(v > 0 && v <= 1e4)) problems.push(`Component ${i} LDF constant k (${k}) = ${fmtG(v)} must be greater than 0 and at most 10000`);
    }

  const g1 = get(body, 'gas1', null), g2 = get(body, 'gas2', null);
  for (const [label, g] of [['gas1', g1], ['gas2', g2]])
    if (g !== null && !(typeof g === 'string' && has(BT.GASES, g)))
      problems.push(`${label} (${pyRepr(g)}) is not a known gas: ` + sorted(Object.keys(BT.GASES)).join(', '));
  if (g1 !== null && g1 === g2)
    problems.push(`gas1 and gas2 are both ${pyRepr(g1)}; this is a two-component simulation`);
  else if (BT.INERT_GASES.includes(g1) && BT.INERT_GASES.includes(g2))
    problems.push(`gas1 (${g1}) and gas2 (${g2}) are both inert (K forced to zero), so nothing would adsorb; at least one must be an adsorbing gas`);

  const modeV = get(body, 'mode', null);
  if (modeV !== null && modeV !== 'ads' && modeV !== 'des') problems.push(`mode (${pyRepr(modeV)}) must be 'ads' or 'des'`);

  const thermalV = get(body, 'thermalMode', null);
  if (thermalV !== null && !BT.THERMAL_MODES_SORTED.includes(thermalV))
    problems.push(`thermalMode (${pyRepr(thermalV)}) must be one of: ` + BT.THERMAL_MODES_SORTED.join(', '));

  const dispV = get(body, 'dispModel', null);
  if (dispV !== null && !BT.DISP_MODELS_SORTED.includes(dispV))
    problems.push(`dispModel (${pyRepr(dispV)}) must be one of: ` + BT.DISP_MODELS_SORTED.join(', '));
  if (dispV === 'custom' && num('DL_custom') === null) problems.push("dispModel 'custom' needs DL_custom [m2/s]");

  const inV = get(body, 'inletBC', null);
  if (inV !== null && !BT.INLET_BCS_SORTED.includes(inV))
    problems.push(`inletBC (${pyRepr(inV)}) must be one of: ` + BT.INLET_BCS_SORTED.join(', '));
  const dmV = get(body, 'dmMode', null);
  if (dmV !== null && !BT.DM_MODES_SORTED.includes(dmV))
    problems.push(`dmMode (${pyRepr(dmV)}) must be one of: ` + BT.DM_MODES_SORTED.join(', '));
  if (dmV === 'custom' && num('Dm_custom') === null) problems.push("dmMode 'custom' needs Dm_custom [m2/s]");

  for (const [n, ck] of [[1, 'comp1'], [2, 'comp2']]) {
    const c = get(body, ck, null);
    if (!isDict(c)) {
      if (c !== null) problems.push(`${ck} must be an object, got ${pyTypeOf(c)}`);
      continue;
    }
    const model = get(c, 'model', null);
    if (model !== null && !BT.ISOTHERM_MODELS_SORTED.includes(model))
      problems.push(`${ck}.model (${pyRepr(model)}) is not a known isotherm model: ` + BT.ISOTHERM_MODELS_SORTED.join(', '));
    const pars = get(c, 'params', null);
    if (pars === null) continue;
    // A noble gas is a zero-capacity SSL (qs = 0, K forced to zero): its parameters are not ranged.
    if (BT.INERT_GASES.includes(n === 1 ? g1 : g2)) continue;
    if (!isDict(pars)) { problems.push(`${ck}.params must be an object, got ${pyTypeOf(pars)}`); continue; }
    for (const [k, v] of Object.entries(pars)) {
      const rule = BT.ISOTHERM_PARAM_RULES[k];
      if (!rule || !has(BT.ISOTHERM_PARAM_RULES, k)) continue;
      const [lo, hi, label, exLo, exHi] = rule;
      let fv;
      try { fv = pyFloat(v); } catch (e) {
        if (!(e instanceof PyError) || !['TypeError', 'ValueError'].includes(e.pyType)) throw e;
        problems.push(`Component ${n} ${label} (${k}) is not a number: ${pyRepr(v)}`);
        continue;
      }
      if (!isFinite_(fv)) { problems.push(`Component ${n} ${label} (${k}) is not finite`); continue; }
      if (exLo ? fv <= lo : fv < lo)
        problems.push(`Component ${n} ${label} (${k}) = ${fmtG(fv)} must be ${exLo ? 'greater than' : 'at least'} ${fmtG(lo)}`);
      else if (exHi ? fv >= hi : fv > hi)
        problems.push(`Component ${n} ${label} (${k}) = ${fmtG(fv)} must be ${exHi ? 'less than' : 'at most'} ${fmtG(hi)}`);
    }
    if (pyStr(get(body, 'isothermMode', 'IAST')) === 'competitive' && !BT.COMPETITIVE_MODELS.includes(model))
      problems.push(`Component ${n} uses the ${pyStr(model)} isotherm, but Competitive (extended-Langmuir) mixing is `
        + 'defined only for SSL and DSL parameter sets. Switch the mixing rule to IAST, or assign an SSL or DSL '
        + 'isotherm to this component.');
    if (model === 'BET') {
      let ps = null, pf = null;
      try { ps = pyFloat(get(pars, 'Ps', null)); pf = pyFloat(get(body, 'P_Feed_bar', null)); } catch (e) { ps = pf = null; }
      if (ps !== null && pf !== null && ps <= pf)
        problems.push(`Component ${n} BET saturation pressure Ps = ${fmtG(ps)} must be above the feed pressure `
          + `(${fmtG(pf)} bar); at or above Ps the BET expression returns zero loading, so the component would `
          + 'silently not adsorb');
    }
  }

  const probe = get(body, 'tProbePct', null);
  if (probe !== null && pyStr(probe).trim() !== '') {
    try {
      const pv = pyFloat(probe);
      if (!(pv >= 0 && pv <= 100)) problems.push(`tProbePct (${fmtG(pv)}) must be between 0 and 100, or omitted`);
    } catch (e) {
      if (!(e instanceof PyError) || !['TypeError', 'ValueError'].includes(e.pyType)) throw e;
      problems.push(`tProbePct is not a number: ${pyRepr(probe)}`);
    }
  }
  return problems;
}

function pyTypeOf(x) {
  if (x === true || x === false) return 'bool';
  if (typeof x === 'number') return Number.isInteger(x) ? 'int' : 'float';
  if (typeof x === 'string') return 'str';
  if (Array.isArray(x)) return 'list';
  return 'dict';
}

// bt_server.prepare_request: { presetName, mode, base (merged params), N_grid, t_run, ignored[] } or HttpError(400).
export function prepareRequest(bodyIn) {
  const body = JSON.parse(JSON.stringify(bodyIn));          // as the server receives it: NaN -> null, undefined dropped
  const presetName = get(body, 'presetName', 'zeolite13x');
  if (!(typeof presetName === 'string' && has(BT.PRESETS, presetName)))
    throw new HttpError(400, `Unknown presetName '${pyStr(presetName)}'. Choose from: ${Object.keys(BT.PRESETS).join(', ')}`);
  const base = JSON.parse(JSON.stringify(BT.PRESETS[presetName]));
  for (const [k, v] of Object.entries(body)) if (ENGINE_KEYS.has(k)) base[k] = v;
  const ignored = sorted(Object.keys(body).filter((k) => !ENGINE_KEYS.has(k) && k !== 'presetName'));
  const mode = get(body, 'mode', 'ads');
  let N_grid, t_run;
  try { N_grid = pyInt(get(body, 'N_grid', 40)); } catch (e) {
    if (e instanceof PyError && ['TypeError', 'ValueError'].includes(e.pyType))
      throw new HttpError(400, `N_grid must be a whole number, got ${pyRepr(get(body, 'N_grid', null))}.`);
    throw new HttpError(500, 'Internal Server Error');
  }
  try { t_run = pyFloat(get(body, 't_run', 12000.0)); } catch (e) {
    if (e instanceof PyError) throw new HttpError(400, `t_run must be a number, got ${pyRepr(get(body, 't_run', null))}.`);
    throw e;
  }
  if (t_run !== t_run || t_run === Infinity || t_run === -Infinity) throw new HttpError(400, 't_run must be a finite number.');
  if (!(BT.N_GRID_MIN <= N_grid && N_grid <= BT.N_GRID_MAX))
    throw new HttpError(400, `N_grid=${N_grid} is out of range [${BT.N_GRID_MIN}, ${BT.N_GRID_MAX}].`);
  if (!(BT.T_RUN_MIN <= t_run && t_run <= BT.T_RUN_MAX))
    throw new HttpError(400, `t_run=${reprFloat(t_run)} is out of range [${reprFloat(BT.T_RUN_MIN)}, ${reprFloat(BT.T_RUN_MAX)}] seconds.`);
  const problems = validateBody(body);
  if (problems.length) throw new HttpError(400, 'Invalid input: ' + problems.join('; '));
  return { presetName, mode, base, N_grid, t_run, ignored, body };
}

// run_case's parameter dict: preset + overrides + mode/N_grid/t_run.
export function runParams(prep) {
  const p = JSON.parse(JSON.stringify(prep.base));
  p.mode = prep.mode; p.N_grid = prep.N_grid; p.t_run = prep.t_run;
  return p;
}

const nanIfMissing = (d, k) => (has(d, k) ? pyFloat(d[k]) : NaN);

function isoToStruct(comp) {
  const model = getKey(comp, 'model');
  const mi = BT.ISO_MODELS.indexOf(model);
  if (mi < 0) throw new PyError('ValueError', `${pyRepr(model)} is not in list`);
  const p = getKey(comp, 'params');
  const basis = get(p, '_basis', 'bar');
  if (!(typeof basis === 'string' && has(BT.BASIS, basis))) throw new PyError('KeyError', pyRepr(basis));
  const s = { model: mi, basis: BT.BASIS[basis] };
  for (const k of BT.ISO_FIELDS) s[k] = nanIfMissing(p, k);
  return s;
}

function heatToStruct(h) {
  const hc = pyBool(h) ? h : { mode: 'auto' };
  const m = get(hc, 'mode', null);
  const s = { mode: typeof m === 'string' && has(BT.HEAT_MODES, m) ? BT.HEAT_MODES[m] : 0 };
  for (const k of ['value', 'm', 'c']) s[k] = has(hc, k) && hc[k] !== null ? pyFloat(hc[k]) : NaN;
  return s;
}

function mtcToStruct(mode, resFlags, useKnudsenSolo) {
  if (!(typeof mode === 'string' && has(BT.MTC_MODES, mode)))
    throw new PyError('ValueError', `Unknown mtcMode ${pyRepr(mode)}. Expected one of: ` + sorted(Object.keys(BT.MTC_MODES)).join(', '));
  const rf = pyBool(resFlags) ? resFlags : {};
  const s = { mode: BT.MTC_MODES[mode], res_film: +pyBool(get(rf, 'film', null)), res_macro: +pyBool(get(rf, 'macro', null)),
              res_knudsen: +pyBool(get(rf, 'knudsen', null)), res_micro: +pyBool(get(rf, 'micro', null)),
              use_knudsen_solo: +pyBool(useKnudsenSolo) };
  for (const k of ['Rp', 'eps_p', 'tort', 'mu', 'v_super', 'rho_s', 'r_pore', 'Dc1', 'Rc1', 'Dc2', 'Rc2', 'M1', 'M2', 'kLDF1', 'kLDF2'])
    s[k] = 0.0;
  return s;
}

// bt_core_bridge.params_to_struct -> an object for the BtParams layout writer. Throws PyError like Python would.
export function paramsToStruct(p) {
  const s = {};
  s.mode = getKey(p, 'mode') === 'des' ? 1 : 0;
  s.N_grid = pyInt(getKey(p, 'N_grid'));
  s.t_run = pyFloat(getKey(p, 't_run'));
  s.y_Feed = pyFloat(getKey(p, 'y_Feed'));
  for (const k of ['L_column', 'r_in', 'r_out', 'epsilon', 'epsilon_p', 'r_p', 'tort', 'mu', 'rho_s', 'Cp_s', 'Cp_gas',
                   'k_z', 'h_in', 'h_out', 'rho_w', 'Cp_w', 'k_w', 'r_pore', 'Dc1', 'Rc1', 'Dc2', 'Rc2', 'kLDF1', 'kLDF2',
                   'T_Feed_C', 'P_Feed_bar', 'T_amb'])
    s[k] = pyFloat(getKey(p, k));
  const gas1 = getKey(p, 'gas1'), gas2 = getKey(p, 'gas2');
  const g1 = typeof gas1 === 'string' && has(BT.GASES, gas1) ? BT.GASES[gas1] : (() => { throw new PyError('KeyError', pyRepr(gas1)); })();
  const g2 = typeof gas2 === 'string' && has(BT.GASES, gas2) ? BT.GASES[gas2] : (() => { throw new PyError('KeyError', pyRepr(gas2)); })();
  s.M1 = g1.mw; s.M2 = g2.mw; s.v1 = g1.dv; s.v2 = g2.dv;
  s.inert1 = +BT.INERT_GASES.includes(gas1); s.inert2 = +BT.INERT_GASES.includes(gas2);
  s.comp = [isoToStruct(getKey(p, 'comp1')), isoToStruct(getKey(p, 'comp2'))];
  s.heat = [heatToStruct(get(p, 'heatCfg1', null) || { mode: 'auto' }), heatToStruct(get(p, 'heatCfg2', null) || { mode: 'auto' })];
  const uks = getKey(p, 'useKnudsenSolo');
  s.use_knudsen_solo = +pyBool(uks);
  s.mtc = mtcToStruct(getKey(p, 'mtcMode'), getKey(p, 'resFlags'), +pyBool(uks));
  const probe = get(p, 'tProbePct', null);
  s.tProbePct = probe === null || (typeof probe === 'string' && !probe.trim()) ? NaN : pyFloat(probe);
  if (get(p, 'flowMode', null) === 'v0') { s.flow_mode = 1; s.v0_input = pyFloat(getKey(p, 'v0_input')); s.Q_Feed = NaN; }
  else { s.flow_mode = 0; s.Q_Feed = pyFloat(getKey(p, 'Q_Feed')); s.v0_input = NaN; }
  s.use_inertial = +(get(p, 'useErgunInertial', true) !== false);
  const dm = get(p, 'dispModel', 'r76');
  s.disp_model = typeof dm === 'string' && has(BT.DISP, dm) ? BT.DISP[dm] : -1;
  s.DL_custom = get(p, 'DL_custom', null) !== null ? pyFloat(p.DL_custom) : NaN;
  const im = get(p, 'isothermMode', 'IAST');
  s.isotherm_mode = im === 'IAST' ? 0 : im === 'competitive' ? 1 : -1;
  const tm = get(p, 'thermalMode', null) || BT.THERMAL_DEFAULT;
  s.thermal_mode = typeof tm === 'string' && has(BT.THERMAL_MODES, tm) ? BT.THERMAL_MODES[tm] : -1;
  const dmm = get(p, 'dmMode', null) || BT.DM_DEFAULT;
  s.dm_mode = typeof dmm === 'string' && has(BT.DM_MODES, dmm) ? BT.DM_MODES[dmm] : -1;
  const inb = get(p, 'inletBC', null) || BT.INLET_DEFAULT;
  s.inlet_bc = typeof inb === 'string' && has(BT.INLET_BCS, inb) ? BT.INLET_BCS[inb] : -1;
  s.Dm_custom = get(p, 'Dm_custom', null) !== null ? pyFloat(p.Dm_custom) : NaN;
  return s;
}
