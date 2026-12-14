// Input previews and pre-flight validation: field rules, cross-field and isotherm checks, the t_run suggestion, and
// the dispersion / MTC / thermal previews. validateInputs() is the gate a run must pass before anything is sent.
/**
 * Mixture equilibrium at the feed with the selected mixing rule, as the solver uses it.
 *
 * Inputs:
 *   comps : object[] - [comp1, comp2] from compParamsForCalc
 *   y     : number[] - gas mole fractions
 *   P     : number - total pressure [bar]
 *   T     : number - temperature [K]
 * Outputs:
 *   r : {qAds:number[], rule:string} - loadings [mol/kg] and "IAST" | "extended Langmuir"
 */
function mixtureSolve(comps, y, P, T) {
  const comp = typeof isothermMode !== "undefined" && isothermMode === "competitive" && typeof competitiveSolve === "function";
  const r = (comp ? competitiveSolve : iastSolve)(comps, y, P, T);
  return { qAds: r.qAds, rule: comp ? "extended Langmuir" : "IAST" };
}

/**
 * Solves the mixture (IAST or extended Langmuir) at feed P, T, y and evaluates LDF coefficients K1, K2 via computeMTC
 * for the current MTC mode and resistance flags; shows q1* /q2* and K at feed.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #mtcPreview (error row on failure), renders math
 */
function updateMTCPreview() {
  try {
    const y_Feed = yFeedEff(), T_Feed = gv("T_Feed") + T_std, P_Feed = gv("P_Feed") * 1e5;
    const comp1 = compParamsForCalc(1), comp2 = compParamsForCalc(2);
    const P_bar = P_Feed / 1e5;
    const iast = mixtureSolve([ comp1, comp2 ], [ y_Feed, 1 - y_Feed ], P_bar, T_Feed);
    const Q1 = iast.qAds[0], Q2 = iast.qAds[1];
    const C1 = P_Feed * y_Feed / (R_gas * T_Feed), C2 = P_Feed * (1 - y_Feed) / (R_gas * T_Feed);
    const g1 = document.getElementById("gas1").value, g2 = document.getElementById("gas2").value;
    const M1 = GASES[g1].mw, M2 = GASES[g2].mw;
    const Dm = feedDm(T_Feed, P_Feed, M1, M2, GASES[g1].dv, GASES[g2].dv);
    const rho_s = gv("rho_s"), Rp = gv("r_p") * 1e-3, eps_p = gv("epsilon_p"), tort = gv("tort"), mu = gv("mu");
    const eps = gv("epsilon");
    const v0 = currentV0(T_Feed, P_Feed);
    const r_pore = gv("r_pore");
    const Rc_m = gv("Rc") * 1e-6;
    const Dc1 = gv("Dc1"), Rc1 = Rc_m, Dc2 = gv("Dc2"), Rc2 = Rc_m;
    const useKnudsenSolo = document.getElementById("chkKnudsenSolo").checked;
    const resFlags = {
      film: document.getElementById("chkFilm").checked,
      macro: document.getElementById("chkMacro").checked,
      knudsen: document.getElementById("chkKnudsen").checked,
      micro: document.getElementById("chkMicro").checked
    };
    const kLDF1 = gv("kLDF1"), kLDF2 = gv("kLDF2");
    const {K1, K2} = computeMTC(mtcMode, resFlags, Dm, T_Feed, P_Feed, Rp, eps_p, tort, mu, eps * v0, Q1, Q2, C1, C2, rho_s, r_pore, Dc1, Rc1, Dc2, Rc2, useKnudsenSolo, M1, M2, kLDF1, kLDF2, INERT_GASES.has(g1), INERT_GASES.has(g2));
    document.getElementById("mtcPreview").innerHTML = `\n      <div class="pv-row"><span>\\(q_1^*\\) / \\(q_2^*\\) (${iast.rule})</span><span>${Q1.toFixed(3)} / ${Q2.toFixed(3)} mol/kg</span></div>\n      <div class="pv-row"><span>\\(K_1\\) (Comp1) @ feed</span><span>${K1.toExponential(3)} 1/s</span></div>\n      <div class="pv-row"><span>\\(K_2\\) (Comp2) @ feed</span><span>${K2.toExponential(3)} 1/s</span></div>`;
    renderMath(document.getElementById("mtcPreview"));
  } catch (e) {
    document.getElementById("mtcPreview").innerHTML = `<div class="pv-row"><span style="color:var(--red)">Preview error</span><span>${e.message}</span></div>`;
  }
}

/**
 * Estimates equilibrium breakthrough time t_bt from the mixture q1* (selected mixing rule) and suggests
 * t_run = 4-6x t_bt; flags t_run below 1.5x, below 4x, or above 100x t_bt.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #trunSuggestion and colours #t_run border
 */
/**
 * Suggested run length as multiples of the equilibrium breakthrough time t_bt. Desorption takes longer than
 * adsorption: an isotherm favourable for adsorption is unfavourable for desorption, so the outlet front spreads as
 * it moves and the bed clears over several t_bt (about 3x on 13X, 7x on CALF-20).
 *
 * Inputs:
 *   none (reads #simMode)
 * Outputs:
 *   object - {lo, hi, def, max, short} multiples of t_bt; short = below it the run ends too early
 */
function trunBand() {
  if (document.getElementById("simMode").value !== "des") return { lo: 4, hi: 6, def: 5, max: 10, short: 1.5, des: false };
  // Desorption scales with the isotherm's low-loading slope, not t_bt: 2-3x t_bt on a
  // near-linear carbon, 15-25x on 13X or Mg-MOF-74 (strongly favourable for adsorption).
  let r = 10;
  try {
    const bt = window.v5Tbt, est = autoTrunEstimate();
    if (isFinite(bt) && bt > 0 && isFinite(est)) r = Math.max(3, est / bt);
  } catch (e) { /* inputs not usable yet */ }
  const k = x => Math.max(1, Math.round(x));
  return { lo: k(0.75 * r), hi: k(1.25 * r), def: k(r), max: k(2 * r), short: Math.max(1.5, 0.3 * r), des: true };
}

/**
 * True when the run length is chosen by the app: always in Basic, and in
 * Advanced when "Automatic run length" is ticked.
 *
 * Inputs:
 *   none
 * Outputs:
 *   on : boolean
 */
function autoRunActive() {
  return document.body.classList.contains("ui-basic") || !!document.getElementById("chkAutoTrun")?.checked;
}

/**
 * Shows the automatic-run note in place of the t_run input when automatic.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function autoTrunSync() {
  document.getElementById("trunCard")?.classList.toggle("auto", autoRunActive());
  if (typeof v5Render === "function") { try { v5Render(); } catch (e) { /* not ready */ } }
  if (typeof v5Checks === "function") { try { v5Checks(); } catch (e) { /* not ready */ } }
}

/**
 * First guess at a run long enough to finish, from equilibrium theory.
 * Adsorption: 8 t_bt (front at 99 % and the thermal wave out).
 * Desorption: the bed is clean when the y1 = 0.01 % y_feed characteristic leaves
 * the column (Ruthven Eq. 8.10, speed v / (1 + (1-eps)/eps rho_s dq1/dC1)),
 * doubled for dispersion and the LDF tail, plus 3 t_bt.
 *
 * Inputs:
 *   none
 * Outputs:
 *   t : number - run length [s], NaN when the inputs are not usable
 */
function autoTrunEstimate() {
  const y_Feed = yFeedEff(), T_Feed = gv("T_Feed") + T_std, P_Feed = gv("P_Feed") * 1e5, P_bar = P_Feed / 1e5;
  const comps = [ compParamsForCalc(1), compParamsForCalc(2) ];
  const eps = gv("epsilon"), rho_s = gv("rho_s"), L = gv("L_column");
  const Lv0 = L / currentV0(T_Feed, P_Feed), eps_fac = (1 - eps) / eps;
  const C = P_Feed / (R_gas * T_Feed);
  const q1 = y => mixtureSolve(comps, [ y, 1 - y ], P_bar, T_Feed).qAds[0];
  const bt1 = Lv0 * (1 + eps_fac * rho_s * q1(y_Feed) / Math.max(C * y_Feed, 1e-12));
  const iso = document.getElementById("thermalMode")?.value === "isothermal";
  let t = (iso ? 3 : 8) * bt1;
  if (document.getElementById("simMode").value === "des") {
    const y = 1e-4 * y_Feed, d = 1e-3 * y;
    const slope = (q1(y + d) - q1(y - d)) / (2 * d * C);
    const tEq = Lv0 * (1 + eps_fac * rho_s * Math.max(slope, 0));
    t = 2 * tEq + 3 * bt1;
  }
  return isFinite(t) && t > 0 ? Math.min(1e6, Math.max(10, Math.round(t))) : NaN;
}

/**
 * When a finished run reached its end state: the time after which outlet y1
 * stays within 0.01 % of the feed (adsorption) or below 0.01 % of it (desorption, so the bed is clean and the CO2 removed matches the feed loading),
 * and the outlet and mid-bed temperatures stay within 0.5 K of their final
 * values. The run counts as finished when that holds for its last tenth.
 *
 * Inputs:
 *   res : object - {out, meta} result
 * Outputs:
 *   end : {t: number, done: boolean} - end-state time [s] and whether reached
 */
function runEndTime(res) {
  const o = res && res.out, m = res && res.meta;
  if (!o || !m || !o.time || !o.time.length) return { t: NaN, done: true };
  const t = o.time, n = t.length, yF = m.y_Feed, ads = m.mode === "ads";
  let k = 0;
  for (let i = n - 1; i >= 0; i--) {
    const y = o.y1out[i];
    if (ads ? y < (1 - 1e-4) * yF : y > 1e-4 * yF) { k = i + 1; break; }
  }
  [ o.Tout, o.T50 ].forEach(a => {
    if (!a || !a.length) return;
    const f = a[n - 1];
    for (let i = n - 1; i >= k; i--) if (Math.abs(a[i] - f) > 0.5) { k = i + 1; break; }
  });
  const tEnd = t[Math.min(k, n - 1)];
  return { t: tEnd, done: k < n && tEnd <= t[0] + 0.9 * (t[n - 1] - t[0]) };
}

/**
 * Whether a finished run reached its end state (runEndTime).
 *
 * Inputs:
 *   res : object - {out, meta} result
 * Outputs:
 *   done : boolean
 */
function runIsComplete(res) {
  return runEndTime(res).done;
}

function updateTrunSuggestion() {
  const box = document.getElementById("trunSuggestion");
  if (!box) return;
  try {
    const y_Feed = yFeedEff(), T_Feed = gv("T_Feed") + T_std, P_Feed = gv("P_Feed") * 1e5;
    const comp1 = compParamsForCalc(1), comp2 = compParamsForCalc(2);
    const P_bar = P_Feed / 1e5;
    const iast = mixtureSolve([ comp1, comp2 ], [ y_Feed, 1 - y_Feed ], P_bar, T_Feed);
    const q1e = iast.qAds[0];
    const C1e = P_Feed * y_Feed / (R_gas * T_Feed);
    const r_in = gv("r_in"), eps = gv("epsilon"), L = gv("L_column"), rho_s = gv("rho_s");
    const v0 = currentV0(T_Feed, P_Feed);
    const Lv0 = L / v0, eps_fac = (1 - eps) / eps;


  // Ruthven Eq. 8.13 two-term t_bt, mirrors c.bt1 in bt_engine.py;
  // intraparticle holdup deliberately excluded.
  const bt1 = Lv0 * (1 + eps_fac * q1e * rho_s / Math.max(C1e, 1e-12));
    window.v5Tbt = bt1;
    if (!isFinite(bt1) || bt1 <= 0) {
      box.textContent = "Fix the flagged inputs to see the suggested run time.";
      document.getElementById("t_run").style.borderColor = "";
      return;
    }
    const B = trunBand(), des = B.des;
    const mtcMin = B.short * bt1, mtcMax = (des ? 0.7 * B.def : 2.0) * bt1;
    // Thermal wave lags the front on slow bed/wall time constant, so 4-6x t_bt
    // (not 1.5-2x) is suggested whenever temperature matters; desorption 8-12x (trunBand).
    const thMin = B.lo * bt1, thMax = B.hi * bt1;
    const tRun = gv("t_run");
    const r0 = x => Math.round(x), t5 = r0(B.def * bt1);
    let html = `Suggested <b style="color:var(--accent)">${r0(thMin)} – ${r0(thMax)} s</b>, ${B.lo}–${B.hi}× the equilibrium breakthrough time \\(t_{bt}\\) = ${r0(bt1)} s. `
      + (des ? `Desorption is slower than adsorption: the tail of the outlet front moves at a speed set by the isotherm's slope at low loading, so the bed takes ${r0(mtcMin)} – ${r0(mtcMax)} s or more to clear. `
             : `The concentration front alone needs ${r0(mtcMin)} – ${r0(mtcMax)} s; the temperature takes longer to settle. `)
      + `<button type="button" class="linkbtn" onclick="setTrunValue(${t5})">Use ${B.def}× (${t5} s)</button>`;
    const tr = document.getElementById("t_run");
    if (!isFinite(tRun) || tRun < mtcMin * 0.999) {
      html += `<br><span style="color:var(--red)">Too short: the run ends before the front arrives (or, on desorption, before the bed clears).</span>`;
      tr.style.borderColor = "var(--red)";
    } else if (tRun < thMin * 0.999) {
      html += des ? `<br><span style="color:var(--orange)">Below ${B.lo}×: the bed may not have cleared when the run ends.</span>`
                  : `<br><span style="color:var(--orange)">Below 4×: the temperature will still be settling when the run ends.</span>`;
      tr.style.borderColor = "var(--orange)";
    } else if (tRun > 100 * bt1) {
      html += `<br><span style="color:var(--orange)">${(tRun / bt1).toFixed(0)}× \\(t_{bt}\\): the front will look like a vertical step at the start of the chart.</span>`;
      tr.style.borderColor = "var(--orange)";
    } else {
      tr.style.borderColor = "";
    }
    box.innerHTML = html;
    renderMath(box);
    if (typeof v5Checks === "function") setTimeout(v5Checks, 0);
  } catch (e) {
    box.innerHTML = "";
  }
}

/**
 * Sets t_run from the suggestion link and refreshes the suggestion.
 *
 * Inputs:
 *   v : number - run length [s]
 * Outputs:
 *   void - updates #t_run
 */
function setTrunValue(v) {
  const el = document.getElementById("t_run");
  if (!el || !isFinite(v)) return;
  el.value = String(v);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  updateTrunSuggestion();
}

const updateTrunSuggestionDebounced = debounce(updateTrunSuggestion, 180);

/**
 * Predicts h_in (Leva), k_z (Yagi) and h_out (Sieder-Tate) at feed conditions
 * and compares them with the entered values as % deviation badges.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #thermalCheckPreview, renders math
 */
function updateThermalCheck() {
  try {
    const y_Feed = yFeedEff(), T_Feed = gv("T_Feed") + T_std, P_Feed = gv("P_Feed") * 1e5;
    const g1 = document.getElementById("gas1").value, g2 = document.getElementById("gas2").value;
    const M1 = GASES[g1].mw, M2 = GASES[g2].mw;
    const M_avg = (y_Feed * M1 + (1 - y_Feed) * M2) / 1000;
    const Cp_gas_molar = gv("Cp_gas");
    const Cp_g_mass = Cp_gas_molar / M_avg;
    const mu_g = gv("mu"), rho_g = P_Feed / (R_gas * T_Feed);
    const r_p = gv("r_p") * 1e-3, r_in = gv("r_in"), r_out = gv("r_out"), eps = gv("epsilon");
    const dp = 2 * r_p, d_ci = 2 * r_in, d_co = 2 * r_out;
    const v0 = currentV0(T_Feed, P_Feed);
    const u_super = v0 * eps;
    const k_g = gv("k_gas"), Kz0_ratio = gv("Kz0_ratio"), v_air = gv("v_air");
    const r = computeThermalChecks({
      dp,
      d_ci,
      d_co,
      u_super,
      rho_g,
      mu_g,
      k_g,
      Cp_g_mass,
      v_air,
      Kz0_ratio
    });
    const h_in_entered = gv("h_in"), h_out_entered = gv("h_out"), kz_entered = gv("k_z");
    const pct = (a, b) => b > 1e-12 ? Math.abs(a - b) * 100 / b : 0;
    window.v5Therm = { hin: pct(h_in_entered, r.h_in_pred), kz: pct(kz_entered, r.Kz_pred), hout: pct(h_out_entered, r.h_out_pred) };
    const badge = (entered, pred) => {
      const p = pct(entered, pred);
      const color = p < 30 ? "var(--green)" : p < 100 ? "var(--orange)" : "var(--red)";
      return `<span style="color:${color}">${p.toFixed(0)}% off</span>`;
    };
    document.getElementById("thermalCheckPreview").innerHTML = `\n      <div class="pv-row"><span>\\(Re_p\\) (process gas, Eq.25/27)</span><span>${r.Rep.toFixed(1)}</span></div>\n      <div class="pv-row"><span>\\(Pr\\) (process gas)</span><span>${r.Pr_g.toFixed(3)}</span></div>\n      <div class="pv-row"><span>\\(h_{in}\\) - Leva Eq.27 predicts</span><span>${r.h_in_pred.toFixed(2)} W/(m²·K)</span></div>\n      <div class="pv-row"><span>\\(h_{in}\\) entered vs. predicted</span><span>${h_in_entered.toFixed(1)} → ${badge(h_in_entered, r.h_in_pred)}</span></div>\n      <div class="pv-row"><span>\\(k_z\\) - Yagi Eq.28 predicts</span><span>${r.Kz_pred.toFixed(3)} W/(m·K)</span></div>\n      <div class="pv-row"><span>\\(k_z\\) entered vs. predicted</span><span>${kz_entered.toFixed(3)} → ${badge(kz_entered, r.Kz_pred)}</span></div>\n      <div class="pv-row"><span>\\(Re_{air}\\) / \\(Pr_{air}\\) (external, Eq.26)</span><span>${r.Re_air.toFixed(0)} / ${r.Pr_air.toFixed(3)}</span></div>\n      <div class="pv-row"><span>\\(h_{out}\\) - Sieder-Tate Eq.26 predicts</span><span>${r.h_out_pred.toFixed(2)} W/(m²·K)</span></div>\n      <div class="pv-row"><span>\\(h_{out}\\) entered vs. predicted</span><span>${h_out_entered.toFixed(1)} → ${badge(h_out_entered, r.h_out_pred)}</span></div>${thermalModeNote(h_in_entered, h_out_entered)}`;
    renderMath(document.getElementById("thermalCheckPreview"));
  } catch (e) {
    document.getElementById("thermalCheckPreview").innerHTML = `<div class="pv-row"><span style="color:var(--red)">Check error</span><span>${e.message}</span></div>`;
  }
}

const updateThermalCheckDebounced = debounce(updateThermalCheck, 180);

/**
 * Returns a wrapper that delays calling fn until ms have passed since the last call.
 *
 * Inputs:
 *   fn : function - function to debounce
 *   ms : number - delay, ms
 * Outputs:
 *   debounced : function - wrapper forwarding its arguments to fn
 */
function debounce(fn, ms) {
  let t;
  return (...a) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...a), ms);
  };
}


/**
 * Evaluates every DISP_MODELS axial-dispersion correlation at the feed point
 * (D_L in m^2/s and Pe = v0 L / D_L) and renders them as selectable buttons.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #dispPreview, toggles #dlCustomField
 */
function updateDispPreview() {
  const el = document.getElementById("dispPreview");
  if (!el) return;
  try {
    const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5;
    const eps = gv("epsilon"), dp = 2 * gv("r_p") * 1e-3, L = gv("L_column"), mu = gv("mu");
    const y = yFeedEff();
    const g1 = document.getElementById("gas1").value, g2 = document.getElementById("gas2").value;
    const M1 = GASES[g1].mw, M2 = GASES[g2].mw;
    const Dm = feedDm(T, P, M1, M2, GASES[g1].dv, GASES[g2].dv);
    const v0 = currentV0(T, P);
    const C1 = P * y / (R_gas * T), C2 = P * (1 - y) / (R_gas * T);
    const rho = (C1 * M1 + C2 * M2) * 1e-3;
    const Re = dp * rho * eps * v0 / mu, Sc = mu / (rho * Dm);
    const chosen = document.getElementById("dispModel").value;
    let html = `<div class="disp-ctx">Re<sub>p</sub> ${Re.toFixed(1)}, Sc ${Sc.toFixed(3)}, `
      + `superficial basis</div>`;
    document.getElementById("dlCustomField").style.display = chosen === "custom" ? "block" : "none";
    Object.entries(DISP_MODELS).forEach(([k, m]) => {
      const DL = axialDispersion(k, Dm, v0, dp, eps, mu, rho);
      const Pe = v0 * L / DL;
      const on = k === chosen;
      html += `<button type="button" class="disp-opt${on ? " on" : ""}"${k === "r76" || k === "custom" ? "" : " data-adv"} `
        + `aria-pressed="${on}" onclick="setDispModel('${k}')">`
        + `<span class="disp-opt-head"><span class="disp-opt-name">${m.name}`
        + `${m.rec ? '<span class="disp-rec">default</span>' : ""}</span>`
        + `<span class="disp-opt-eq">${m.eqno}</span></span>`
        + (isFinite(DL) && DL > 0
          ? `<span class="disp-opt-vals"><span>D<sub>L</sub> <b>${DL.toExponential(3)}</b> m\u00b2/s</span><span>Pe <b>${Pe.toFixed(1)}</b></span></span>`
          : `<span class="disp-opt-vals"><span>custom D<sub>L</sub> not set</span></span>`)
        + `</button>`;
    });
    el.innerHTML = html;
  } catch (e) {
    el.innerHTML = `<div class="disp-ctx" style="color:var(--red)">Dispersion preview unavailable - ${e.message}</div>`;
  }
}

const updateDispPreviewDebounced = debounce(updateDispPreview, 180);

/**
 * Selects a dispersion model; when switching to custom with no valid D_L,
 * pre-fills #DL_custom with the previous model's D_L at feed conditions.
 *
 * Inputs:
 *   key : string - DISP_MODELS key or 'custom'
 * Outputs:
 *   void - sets #dispModel (and maybe #DL_custom), calls onDispModelChange
 */
function setDispModel(key) {
  const sel = document.getElementById("dispModel");
  if (!sel || sel.value === key) return;
  const dlc = document.getElementById("DL_custom");
  // Switching to custom D_L seeds it from the previously selected correlation.
  if (key === "custom" && dlc && !(parseFloat(dlc.value) > 0)) {
    try {
      const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5, y = yFeedEff(), eps = gv("epsilon");
      const g1 = GASES[document.getElementById("gas1").value], g2 = GASES[document.getElementById("gas2").value];
      const Dm = feedDm(T, P, g1.mw, g2.mw, g1.dv, g2.dv);
      const rho = (P * y * g1.mw + P * (1 - y) * g2.mw) / (R_gas * T) * 1e-3;
      const DL = axialDispersion(sel.value, Dm, currentV0(T, P), 2 * gv("r_p") * 1e-3, eps, gv("mu"), rho);
      if (isFinite(DL) && DL > 0) dlc.value = Number(DL.toPrecision(4));
    } catch (e) {}
  }
  sel.value = key;
  onDispModelChange();
}

/**
 * Refreshes the dispersion preview and marks the preset as custom.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - re-renders #dispPreview, sets #presetSel to 'custom'
 */
function onDispModelChange() {
  updateDispPreview();
  markPresetCustom();
}


/**
 * Builds the mass-balance table rows for one component: flux closure (if n_in present)
 * and equilibrium agreement vs isothermal and actual-final-T targets.
 *
 * Inputs:
 *   label    : string - component heading text
 *   sub      : string|number - subscript used in q labels
 *   mb       : object - per-component mass-balance result from the solver
 *   qEqStart : number - q* at start composition, mol/kg
 *   qEqEnd   : number - q* at end composition, mol/kg
 *   qInit    : number - initial bed loading, mol/kg (optional)
 * Outputs:
 *   rows : string[][] - [label] headers or [label, value, unit] rows
 */
function mkRow(label, sub, mb, qEqStart, qEqEnd, qInit) {
  const swing = qEqEnd - qEqStart;
  const q = `\\(q_${sub}\\)`, qs = `\\(q_${sub}^{*}\\)`;
  if ("q1_eq_end_actualT" in mb) {
    const dev = Math.abs((isFinite(mb.q_solid) ? mb.q_solid : mb.q_bt) - swing) * 100 / Math.max(Math.abs(swing), 1e-12);
    const swingActualT = mb.q1_eq_end_actualT - qEqStart;
    const devActualT = Math.abs((isFinite(mb.q_solid) ? mb.q_solid : mb.q_bt) - swingActualT) * 100 / Math.max(Math.abs(swingActualT), 1e-12);
    const retained = mb.n_in - mb.n_out;
    const q0 = qInit != null && isFinite(qInit) ? qInit : qEqStart;
    return [ [ `${label} - mass conservation (flux closure)` ], [ "Fed in, time-integrated inlet flux", mb.n_in.toFixed(4), "mol" ], [ "Left, time-integrated outlet flux", mb.n_out.toFixed(4), "mol" ], [ "Net retained (in − out)", retained.toFixed(4), "mol" ], [ "Accumulated in bed (final − initial state)", mb.mole_accum.toFixed(4), "mol" ], [ "<b>Closure error</b> - see note <a class='noteref' href='#mbNote1'>[1]</a>", `<b>${mbClosurePct(mb).toFixed(3)}</b>`, "%" ], [ `${label} - equilibrium agreement (${mb.q_bt >= 0 ? "net uptake" : "net release"})` ], [ `\\(\\Delta q_${sub}\\) reached, dynamic (accumulated / mass adsorbent)`, mb.q_bt.toFixed(4), "mol/kg" ], [ `Bed loading at \\(t=0\\), \\(q_{${sub},init}\\)`, q0.toFixed(4), "mol/kg" ], [ `Bed-average final \\(q_${sub}\\) = \\(q_{${sub},init}+\\Delta q_${sub}\\)`, (q0 + mb.q_bt).toFixed(4), "mol/kg" ], [ `${qs} isothermal at \\(T_{feed}\\), start \\(\\to\\) end composition`, `${qEqStart.toFixed(4)} → ${qEqEnd.toFixed(4)}`, "mol/kg" ], [ `\\(\\Delta q_${sub}^{*}\\) target swing, isothermal at \\(T_{feed}\\)`, swing.toFixed(4), "mol/kg" ], [ "<b>Deviation</b> from the isothermal target - see note <a class='noteref' href='#mbNote2'>[2]</a>", `<b>${dev.toFixed(2)}</b>`, "%" ], [ `${qs} at the bed's actual final \\(T\\) (${mb.T_bed_final_C.toFixed(2)} °C)`, mb.q1_eq_end_actualT.toFixed(4), "mol/kg" ], [ "<b>Deviation</b> from the actual-\\(T\\) target - see note <a class='noteref' href='#mbNote2'>[2]</a>", `<b>${devActualT.toFixed(2)}</b>`, "%" ] ];
  }
  const flux = "n_in" in mb ? [ [ `${label} - mass conservation (flux closure)` ], [ "Fed in, time-integrated inlet flux", mb.n_in.toFixed(4), "mol" ], [ "Left, time-integrated outlet flux", mb.n_out.toFixed(4), "mol" ], [ "Net retained (in − out)", (mb.n_in - mb.n_out).toFixed(4), "mol" ], [ "Accumulated in bed (final − initial state)", mb.mole_accum.toFixed(4), "mol" ], [ `<b>Closure error</b>${mb.closure_ref === "n_in" ? ", against \\(n_{in}\\)" : mb.closure_ref === "n_out" ? ", against \\(n_{out}\\)" : ""} - see notes <a class='noteref' href='#mbNote1'>[1]</a>, <a class='noteref' href='#mbNote3'>[3]</a>`, `<b>${mbClosurePct(mb).toFixed(3)}</b>`, "%" ] ] : [];
  return [ ...flux, [ `${label} - equilibrium agreement (${mb.q_bt >= 0 ? "net uptake" : "net release"})` ], [ `${q} reached, dynamic (bed-average, final state)`, mb.q_breakthrough.toFixed(4), "mol/kg" ], [ `${qs} target, isothermal at \\(T_{feed}\\)`, mb.q_eq_target.toFixed(4), "mol/kg" ], [ "<b>Deviation</b> from the isothermal target - see note <a class='noteref' href='#mbNote2'>[2]</a>", `<b>${mb.err_pct.toFixed(2)}</b>`, "%" ], [ `${qs} target at the bed's actual final \\(T\\) (${mb.T_bed_final_C.toFixed(2)} °C)`, mb.q_eq_target_actualT.toFixed(4), "mol/kg" ], [ "<b>Deviation</b> from the actual-\\(T\\) target - see note <a class='noteref' href='#mbNote2'>[2]</a>", `<b>${mb.err_pct_actualT.toFixed(2)}</b>`, "%" ] ];
}

const MB_NOTES = [ "<b>[1] Closure error</b> \\(=|n_{in}-n_{out}-n_{acc}|/n_{ref}\\) (\\(n_{ref}\\): note [3]) - whether the run conserved moles of each component. A numerical-quality metric: below 5% conserved; 5-10% marginal, confirm against the loading check; above 10% outside the expected envelope, report the case. It reflects the time integration, not the physics.", "<b>[2] Deviation</b> \\(=|\\Delta q-\\Delta q^{*}|/|\\Delta q^{*}|\\) - how far the solid ended from equilibrium. A completeness metric, not an error: legitimately large when \\(t_{run}\\) is too short for the bed to finish saturating (or clearing). Two targets are given because they differ once the bed leaves \\(T_{feed}\\) - judge against the isothermal target around breakthrough and against the actual-final-\\(T\\) target at the end of the run.", "<b>[3] Closure reference.</b> \\(n_{ref}=|n_{acc}|\\) for Component 1, which the bed retains. Component 2 is the balance gas: it passes through at many times its bed inventory and \\(n_{acc}\\to0\\), so its residual is taken against the moles fed, \\(n_{ref}=n_{in}\\)." ];

/**
 * Builds the derived-parameters table (v0, D_m, D_L, Pe, Ergun kappa, fluidization,
 * pi groups, beta, qsat, L/v0, isotherm models) with values and definitions.
 *
 * Inputs:
 *   meta : object - run metadata returned by the solver
 * Outputs:
 *   rows : string[][] - [parameter, value, unit, definition] rows incl. header
 */
function buildParamsRows(meta) {
  return [ [ "Parameter", "Value", "Unit", "Definition" ], [ "v₀ (interstitial)", meta.v0.toFixed(5), "m/s", "\\(v_0 = \\dfrac{Q_{actual}}{\\pi r_{in}^2 \\varepsilon}\\), ideal-gas corrected to column \\(P,T\\)" ], [ meta.dmMode === "custom" ? "\\(D_{mol}\\) (constant, user)" : "\\(D_{mol}\\) (Fuller, feed)", meta.Dm_feed.toExponential(3), "m²/s", (meta.dmMode === "custom" ? "User-specified and held constant along the bed; Fuller is not used. " : meta.dmMode === "local" ? "Evaluated per cell at local \\(T,P\\) during the run; this is the feed value. " : meta.dmMode ? "Held at this feed value along the bed. " : "Evaluated per cell at local \\(T,P\\) during the run; this is the feed value. ") + "Fuller-Schettler-Giddings: \\(D_m = 1.013\\times10^{-2}\\dfrac{\\sqrt{1/M_1+1/M_2}\\,T^{1.75}}{P_{atm}(\\sqrt[3]{v_1}+\\sqrt[3]{v_2})^2}\\), from tabulated atomic diffusion volumes \\(v_i\\). Feeds the film and macropore correlations." ], [ "\\(D_{axial}\\)", meta.Dl_feed.toExponential(3), "m²/s", meta.dispModel === "custom" ? dispLabel("custom", meta.DL_custom) + ", user-specified and uniform along the bed; no correlation applied." : (typeof DISP_MODELS !== "undefined" && DISP_MODELS[meta.dispModel] ? DISP_MODELS[meta.dispModel].label + " - " + DISP_MODELS[meta.dispModel].eq : "correlation not recorded") + ". \\(D_L=\\gamma_1 D_m+\\tfrac{1}{2}d_p v_0\\); the correlations differ only in \\(\\gamma_1\\), and the Axial dispersion card evaluates each at this operating point. For a porous particle on a strongly favourable isotherm in laminar flow \\(\\gamma_1=20/\\varepsilon\\approx 50\\) against \\(\\approx 0.7\\) for nonporous packing (Ruthven §7.2)." ], [ "\\(Pe\\) (mass)", meta.Pe_feed.toFixed(3), "-", "\\(Pe = v_0 L / D_L\\), over the bed length" ], [ "\\(\\kappa\\) (viscous conductance)", meta.kappa.toExponential(3), "-", "Viscous (Blake-Kozeny) conductance of the Ergun equation, \\(\\kappa = \\dfrac{4}{150}\\dfrac{\\varepsilon^2 r_p^2 P_0}{\\mu v_0 L (1-\\varepsilon)^2}\\). The inertial (Burke-Plummer) term enters the momentum balance separately." ], [ "Bed pressure drop at feed", meta.dP_bed_Pa != null ? meta.dP_bed_Pa.toPrecision(4) : "-", "Pa", "Ergun pressure drop across the bed at feed flow, pressure and temperature. The outlet is held at \\(P_{feed}\\); the inlet sits this much above it." + (meta.dP_cell_rel != null ? ` Per grid cell this is ${meta.dP_cell_rel.toExponential(1)} of the pressure` + (meta.dP_cell_rel < 1e-6 ? ", <b style='color:var(--orange)'>below the solver's pressure resolution (1e-6)</b>: see the warning in the Logs tab." : ".") : "") ], [ "Gas density at feed", meta.rho_g0.toFixed(4), "kg/m³", "Ideal-gas mixture density at feed conditions; sets the Ergun inertial term and \\(Ar\\)." ], [ "Archimedes number, \\(Ar\\)", meta.Ar_num.toExponential(3), "-", "\\(Ar = d_p^3\\rho_g(\\rho_p-\\rho_g)g/\\mu^2\\), the buoyancy-to-viscous ratio that sets \\(Re_{mf}\\)." ], [ "\\(Re_{mf}\\)", meta.Re_mf.toFixed(4), "-", "Wen &amp; Yu correlation, \\(Re_{mf}=\\sqrt{33.7^2+0.0408\\,Ar}-33.7\\)." ], [ "Minimum fluidization velocity, \\(u_{mf}\\)", meta.u_mf.toFixed(4), "m/s", "Superficial velocity at which drag balances bed weight. An upflow bed above \\(u_{mf}\\) fluidizes, and the fixed-bed momentum balance no longer applies." ], [ "Operating superficial velocity, \\(u_s=\\varepsilon v_0\\)", meta.u_super.toFixed(4), "m/s", "Compare against \\(u_{mf}\\) above." ], [ "\\(u_s/u_{mf}\\) fluidization margin", (meta.fluidRatio * 100).toFixed(1), "%", meta.fluidRatio >= 1 ? "Above minimum fluidization - an upflow bed would fluidize. Reduce the flow or use larger particles." : meta.fluidRatio >= 0.7 ? "Within 30% of fluidization - little margin." : "Comfortably fixed-bed." ], [ "π₁", meta.pi1.toExponential(3), "-", "\\(\\pi_1 = \\dfrac{k_w}{\\rho_w Cp_w v_0 L}\\), wall axial conduction" ], [ "π₂", meta.pi2.toExponential(3), "-", "\\(\\pi_2 = \\dfrac{2r_{in}h_{in}L}{(r_{out}^2-r_{in}^2)\\rho_w Cp_w v_0}\\), bed-to-wall heat transfer" ], [ "π₃", meta.pi3.toExponential(3), "-", "\\(\\pi_3 = \\dfrac{2r_{out}h_{out}L}{(r_{out}^2-r_{in}^2)\\rho_w Cp_w v_0}\\), wall-to-ambient heat loss" ], [ "Thermal mode", thermalModeLabel(meta.thermalMode), "-", { insulated: "No heat to the surroundings: \\(\\pi_3\\) term off and the wall ends closed; the wall still exchanges heat with the bed (\\(\\pi_2\\)) and stores it.", adiabatic: "No heat leaves the bed: the bed-to-wall term is off and the wall is not modelled, so \\(\\pi_1\\)-\\(\\pi_3\\) above do not act.", isothermal: "Bed held at \\(T_{feed}\\): \\(dT/dt = 0\\), the pressure balance without its thermal term; \\(\\pi_1\\)-\\(\\pi_3\\) and the heats of adsorption do not act." }[meta.thermalMode] || "Full model: bed to wall (\\(\\pi_2\\)), wall to ambient (\\(\\pi_3\\)) and wall conduction to the column ends (\\(\\pi_1\\))." ], [ "\\(\\beta\\) equilibrium factor (Comp 1)", meta.beta1 != null ? meta.beta1.toFixed(4) : "-", "-", meta.beta1 == null ? "Not defined for a Henry-law isotherm (no saturation capacity)." : "\\(\\beta = 1 - q_1^{*}/q_{s,1}\\) at feed conditions (Ruthven Eq. 8.3/8.6): how far along its isotherm the heavy component sits, and how self-sharpening the front is. Lumping the resistances into one LDF coefficient holds for \\(1>\\beta>0.5\\) and degrades below it, more so on adsorption than desorption (Ruthven Ch. 8). " + (meta.beta1 < 0.5 ? "<b style='color:var(--orange)'>This run is below 0.5</b>, where a quadratic driving force represents the front better than the linear one. Breakthrough time and capacity are less sensitive to this; the front width is the uncertain quantity." : "This run is inside the range where LDF is well founded.") ], [ "\\(qsat_1\\) (normalisation constant)", meta.qsat1.toFixed(3), "mol/kg", "Scaling constant, not a fitted parameter: the larger of the two saturation capacities, summed over sites. Normalises the LDF states to \\(x_i=q_i/qsat_i\\sim O(1)\\); the physical solution is invariant to the choice." ], [ "\\(qsat_2\\) (normalisation constant)", meta.qsat2.toFixed(3), "mol/kg", "The same reference capacity, applied to Component 2." ], [ "L/v0", meta.Lv0.toFixed(3), "s", "Characteristic residence time; converts \\(\\tau\\) to real time, \\(t=\\tau\\,(L/v_0)\\)" ], [ "Isotherm Comp1", meta.comp1.model, "-", "Pure-component isotherm for Component 1; mixture loading from the selected mixing rule" ], [ "Isotherm Comp2", meta.comp2.model, "-", "Pure-component isotherm for Component 2; mixture loading from the selected mixing rule" ], [ "Gas1 / Gas2", `${meta.gas1} / ${meta.gas2}`, "-", "Sets the diffusion volumes and molecular weights used for \\(D_m\\)" ] ];
}

/**
 * Runs KaTeX auto-render on an element for \( \) and $$ $$ delimiters, if loaded.
 *
 * Inputs:
 *   el : HTMLElement - element to typeset
 * Outputs:
 *   void - typesets math in el; errors swallowed
 */
function renderMath(el) {
  if (!el || typeof renderMathInElement === "undefined") return;
  try {
    renderMathInElement(el, {
      delimiters: [ {
        left: "\\(",
        right: "\\)",
        display: false
      }, {
        left: "$$",
        right: "$$",
        display: true
      } ],
      throwOnError: false
    });
  } catch (e) {}
}

const updateMTCPreviewDebounced = debounce(updateMTCPreview, 180);


/**
 * Renders MB_NOTES as <p class="mb-note" id="mbNoteN"> paragraphs.
 *
 * Inputs:
 *   pStyle : string - optional inline style for each paragraph
 * Outputs:
 *   html : string - concatenated note paragraphs
 */
function mbNotesHtml(pStyle) {
  const attr = pStyle ? ` style="${pStyle}"` : '';
  return MB_NOTES.map((n, i) => `<p class="mb-note" id="mbNote${i + 1}"${attr}>${n}</p>`).join('');
}

// Per-field bounds: [min, max, label, {exclusiveMin, exclusiveMax, int, optional}].
const FIELD_RULES = {
  Q_Feed:    [0, 1e6, 'Feed flow Q', { exclusiveMin: true }],
  v0_input:  [0, 1e3, 'Feed velocity v0', { exclusiveMin: true }],
  y_Feed:    [0, 1, 'Feed mole fraction y_Feed', { exclusiveMin: true }],
  T_Feed:    [-273.15, 1000, 'Feed temperature', { exclusiveMin: true }],
  P_Feed:    [0, 500, 'Feed pressure', { exclusiveMin: true }],
  T_ambient: [-273.15, 1000, 'Ambient temperature', { exclusiveMin: true }],
  N_grid:    [10, 100, 'Grid cells N', { int: true }],
  t_run:     [1, 1e6, 'Run time t_run'],
  L_column:  [0, 100, 'Column length L', { exclusiveMin: true }],
  r_in:      [0, 10, 'Column inner radius', { exclusiveMin: true }],
  r_out:     [0, 10, 'Column outer radius', { exclusiveMin: true }],
  epsilon:   [0, 1, 'Bed voidage', { exclusiveMin: true, exclusiveMax: true }],
  epsilon_p: [0, 1, 'Particle porosity', { exclusiveMin: true, exclusiveMax: true }],
  r_p:       [0, 500, 'Particle radius', { exclusiveMin: true }],
  tort:      [1, 100, 'Tortuosity'],
  rho_s:     [0, 1e5, 'Adsorbent density', { exclusiveMin: true }],
  Cp_s:      [0, 1e5, 'Adsorbent heat capacity', { exclusiveMin: true }],
  Cp_gas:    [0, 1000, 'Gas heat capacity (molar)', { exclusiveMin: true }],
  k_z:       [0, 1e4, 'Axial conductivity', { exclusiveMin: true }],
  h_in:      [0, 1e5, 'Bed-to-wall h'],
  h_out:     [0, 1e5, 'Wall-to-ambient h'],
  rho_w:     [0, 1e5, 'Wall density', { exclusiveMin: true }],
  Cp_w:      [0, 1e5, 'Wall heat capacity', { exclusiveMin: true }],
  k_w:       [0, 1e4, 'Wall conductivity', { exclusiveMin: true }],
  mu:        [0, 1, 'Gas viscosity', { exclusiveMin: true }],
  Q_Tref:    [-273.15, 1000, 'Flow reference temperature', { exclusiveMin: true }],
  Q_Pref:    [0, 500, 'Flow reference pressure', { exclusiveMin: true }],
  DL_custom: [0, 1, 'Custom axial dispersion D_L', { exclusiveMin: true }],
  Dm_custom: [1e-9, 1e-2, 'Constant molecular diffusivity D_m'],
  tProbePct: [0, 100, 'Custom T probe location', { optional: true }],
};

/**
 * Tells whether a FIELD_RULES input is active given dispersion model, flow input
 * mode (Q vs v0) and whether the flow unit needs reference T/P.
 *
 * Inputs:
 *   id : string - input element id
 * Outputs:
 *   applies : boolean - true if the field should be validated
 */
function fieldApplies(id) {
  if (typeof thermalUses === 'function' && !thermalUses(id)) return false;
  if (id === 'DL_custom') return document.getElementById('dispModel')?.value === 'custom';
  if (id === 'Dm_custom') return document.getElementById('dmMode')?.value === 'custom';
  if (id === 'Q_Tref' || id === 'Q_Pref') return document.getElementById('flowInputMode')?.value !== 'v0' && !!(Q_UNITS[qUnitKey()] || {}).ref;
  if (id !== 'Q_Feed' && id !== 'v0_input') return true;
  const mode = document.getElementById('flowInputMode')?.value;
  return id === 'v0_input' ? mode === 'v0' : mode !== 'v0';
}

/**
 * Validates one FIELD_RULES input: empty, non-numeric, integer and min/max bounds.
 *
 * Inputs:
 *   id : string - input element id
 * Outputs:
 *   msg : string|null - problem message, or null if valid / not applicable
 */
function fieldProblem(id) {
  const rule = FIELD_RULES[id];
  const el = document.getElementById(id);
  if (!rule || !el || !fieldApplies(id)) return null;
  const [min, max, label, opt = {}] = rule;
  const raw = el.value.trim();
  if (raw === '') return opt.optional ? null : `${label} is empty`;
  const v = Number(raw);
  if (!isFinite(v)) return `${label} is not a number`;
  if (opt.int && !Number.isInteger(v)) return `${label} must be a whole number`;
  if (opt.exclusiveMin ? v <= min : v < min) return `${label} must be ${opt.exclusiveMin ? 'greater than' : 'at least'} ${min}`;
  if (opt.exclusiveMax ? v >= max : v > max) return `${label} must be ${opt.exclusiveMax ? 'less than' : 'at most'} ${max}`;
  return null;
}

/**
 * Checks relations between fields: r_out > r_in, r_p (mm) < r_in (m), eps_p <= 0.95,
 * distinct gases, and not both components inert.
 *
 * Inputs:
 *   none
 * Outputs:
 *   problems : [string,string][] - [fieldId, message] pairs
 */
function crossFieldProblems() {
  const out = [];
  const g = id => Number(document.getElementById(id)?.value);
  if (isFinite(g('r_out')) && isFinite(g('r_in')) && g('r_out') <= g('r_in'))
    out.push(['r_out', 'Outer radius must be larger than the inner radius']);
  if (isFinite(g('r_p')) && isFinite(g('r_in')) && g('r_p') * 1e-3 >= g('r_in'))
    out.push(['r_p', 'Particle radius (mm) must be smaller than the column inner radius (m)']);
  if (isFinite(g('epsilon_p')) && isFinite(g('epsilon')) && g('epsilon_p') > 0.95)
    out.push(['epsilon_p', 'Particle porosity above 0.95 is not physical']);
  const gas1 = document.getElementById('gas1')?.value;
  const gas2 = document.getElementById('gas2')?.value;
  if (gas1 && gas2 && gas1 === gas2) {
    out.push(['gas2', `Both components are set to ${gas1}. This is a two-component `
      + 'simulation - pick a different gas for component 2']);
  } else if (gas1 && gas2 && typeof INERT_GASES !== 'undefined'
      && INERT_GASES.has(gas1) && INERT_GASES.has(gas2)) {
    out.push(['gas1', `${gas1} and ${gas2} are both treated as inert (K is forced to zero), `
      + 'so nothing would adsorb. At least one component must be adsorbing']);
  }
  return out;
}

const PARAM_RULES = {
  qs:   [0, 1e3, 'saturation capacity', { exclusiveMin: true }],
  qsb:  [0, 1e3, 'site-b capacity', { exclusiveMin: true }],
  qsd:  [0, 1e3, 'site-d capacity', { exclusiveMin: true }],
  qsH:  [0, 1e3, 'high-energy capacity', { exclusiveMin: true }],
  b0:   [0, 1e12, 'affinity pre-factor', { exclusiveMin: true }],
  d0:   [0, 1e12, 'affinity pre-factor', { exclusiveMin: true }],
  c0:   [0, 1e12, 'affinity pre-factor', { exclusiveMin: true }],
  kH:   [0, 1e12, 'affinity pre-factor', { exclusiveMin: true }],
  Ps:   [0, 1e4, 'saturation pressure', { exclusiveMin: true }],
  H:    [0, 1e6, 'Henry slope'],
  dH:   [-5e5, 0, 'heat of adsorption'],
  dHb:  [-5e5, 0, 'heat of adsorption'],
  dHd:  [-5e5, 0, 'heat of adsorption'],
  dH2:  [-5e5, 0, 'heat of adsorption'],
  dHH:  [-5e5, 0, 'heat of adsorption'],
  n:    [0, 20, 'exponent', { exclusiveMin: true }],
  nH:   [0, 20, 'exponent', { exclusiveMin: true }],
  t:    [0, 1, 'Toth exponent', { exclusiveMin: true }],
};

// Kz0_ratio and v_air only feed updateThermalCheck() suggestions; never reach solver,
// so they are advisory (see advisoryProblems()), not blocking.
const MTC_RULES = {
  kLDF1: [0, 1e4, 'Component 1 LDF constant k', { exclusiveMin: true }],
  kLDF2: [0, 1e4, 'Component 2 LDF constant k', { exclusiveMin: true }],
  Dc1:   [0, 1, 'Component 1 micropore diffusivity Dc', { exclusiveMin: true }],
  Dc2:   [0, 1, 'Component 2 micropore diffusivity Dc', { exclusiveMin: true }],
  Rc:    [0, 1, 'Adsorbent crystal radius r_c', { exclusiveMin: true }],
  r_pore: [0, 1e5, 'Macropore radius', { exclusiveMin: true }],
  Kz0_ratio: [0, 1e3, 'Axial conductivity ratio', { exclusiveMin: true }],
  v_air: [0, 1e3, 'Ambient air velocity'],
};

/**
 * Checks v against a rule's [min, max] with optional exclusive bounds.
 *
 * Inputs:
 *   v    : number - value to check
 *   rule : array - [min, max, label, opts]
 * Outputs:
 *   msg : string|null - bound violation text, or null
 */
function boundProblem(v, rule) {
  const [min, max, , opt = {}] = rule;
  if (opt.exclusiveMin ? v <= min : v < min)
    return `must be ${opt.exclusiveMin ? 'greater than' : 'at least'} ${min}`;
  if (opt.exclusiveMax ? v >= max : v > max)
    return `must be ${opt.exclusiveMax ? 'less than' : 'at most'} ${max}`;
  return null;
}

/**
 * Validates an input by id: non-empty, numeric, then optional bounds rule.
 *
 * Inputs:
 *   id    : string - input element id
 *   label : string - name used in the message
 *   rule  : array|null - [min, max, label, opts] or null
 * Outputs:
 *   hit : [string,string]|null - [id, message] or null if valid/missing
 */
function numericFieldProblem(id, label, rule) {
  const el = document.getElementById(id);
  if (!el) return null;
  const raw = String(el.value).trim();
  if (raw === '') return [id, `${label} is empty`];
  const v = Number(raw);
  if (!isFinite(v)) return [id, `${label} is not a number`];
  if (!rule) return null;
  const sc = parseFloat(el.dataset.escale) || 1;
  const msg = boundProblem(v, sc === 1 ? rule : [rule[0] / sc, rule[1] / sc].concat(rule.slice(2)));
  return msg ? [id, `${label} ${msg}`] : null;
}

/**
 * Validates isotherm parameter fields of both components against PARAM_RULES,
 * competitive-mode model support (SSL/DSL only), BET Ps > P_feed, and heat settings.
 *
 * Inputs:
 *   none
 * Outputs:
 *   problems : [string,string][] - [fieldId, message] pairs
 */
function isothermProblems() {
  const out = [];
  if (typeof compState === 'undefined' || typeof MODELS === 'undefined') return out;
  for (const idx of [1, 2]) {
    const st = compState[idx];
    if (!st || !MODELS[st.model]) continue;
    // A noble gas is forced to a zero-capacity SSL (updateFullerPreview); qs = 0 is intended there.
    const gas = document.getElementById(`gas${idx}`)?.value;
    if (typeof INERT_GASES !== 'undefined' && INERT_GASES.has(gas)) continue;
    const schema = MODELS[st.model].schema || [];
    for (const f of schema) {
      const hit = numericFieldProblem(`p${idx}_${f.key}`,
        `Component ${idx} ${f.label}`, PARAM_RULES[f.key]);
      if (hit) out.push(hit);
    }
    if (isothermMode === 'competitive' && st.model !== 'SSL' && st.model !== 'DSL') {
      out.push([`modelSel${idx}`, `Component ${idx} uses the ${st.model} isotherm, which `
        + `Competitive (extended Langmuir) mode cannot solve - it handles SSL and DSL only. `
        + `Switch the isotherm mode to IAST, or choose an SSL/DSL model.`]);
    }
    if (st.model === 'BET') {
      const ps = Number(document.getElementById(`p${idx}_Ps`)?.value);
      const pf = Number(document.getElementById('P_Feed')?.value);
      if (isFinite(ps) && isFinite(pf) && ps <= pf) {
        out.push([`p${idx}_Ps`, `Component ${idx} BET saturation pressure (${ps}) must be `
          + `above the feed pressure (${pf} bar) - at or above Ps the model returns zero loading`]);
      }
    }
    const hc = st.heatCfg || { mode: 'auto' };
    if (hc.mode === 'const') {
      const hit = numericFieldProblem(`heatConstVal${idx}`,
        `Component ${idx} heat of adsorption`, PARAM_RULES.dH);
      if (hit) out.push(hit);
    } else if (hc.mode === 'linearQ') {
      const m = numericFieldProblem(`heatLinM${idx}`, `Component ${idx} heat slope m`, null);
      if (m) out.push(m);
      const c = numericFieldProblem(`heatLinC${idx}`,
        `Component ${idx} heat intercept c`, PARAM_RULES.dH);
      if (c) out.push(c);
    }
  }
  return out;
}

/**
 * Validates only the MTC fields the current mtcMode and checkboxes actually use.
 *
 * Inputs:
 *   none
 * Outputs:
 *   problems : [string,string][] - [fieldId, message] pairs
 */
function mtcProblems() {
  const out = [];
  const mode = typeof mtcMode !== 'undefined' ? mtcMode : 'macropore';
  const on = id => !!document.getElementById(id)?.checked;


  // Only fields consumed by the active mtcMode/checkboxes are validated.
  const need = new Set();
  if (mode === 'constant') {
    need.add('kLDF1');
    need.add('kLDF2');
  } else {
    if (mode === 'micropore' || (mode === 'combined' && on('chkMicro'))) {
      ['Dc1', 'Dc2', 'Rc'].forEach(k => need.add(k));
    }
    if ((mode === 'macropore' && on('chkKnudsenSolo'))
        || (mode === 'combined' && on('chkKnudsen'))) {
      need.add('r_pore');
    }
  }
  for (const id of need) {
    const rule = MTC_RULES[id];
    const hit = numericFieldProblem(id, rule[2], rule);
    if (hit) out.push(hit);
  }
  return out;
}

/**
 * Rounds a non-integer t_run up to the next whole second in place.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - may rewrite #t_run value
 */
function normaliseTrun() {
  const el = document.getElementById('t_run');
  if (!el) return;
  const raw = el.value.trim();
  if (raw === '') return;
  const v = Number(raw);
  if (!isFinite(v) || Number.isInteger(v)) return;
  el.value = String(Math.ceil(v));
}

let lastPreflightCount = 0;
let lastAdvisories = [];

/**
 * Runs all blocking pre-flight checks, marks bad inputs, counts checked fields,
 * and records non-blocking advisories separately.
 *
 * Inputs:
 *   none
 * Outputs:
 *   problems : [string,string][] - blocking [fieldId, message] pairs; sets .input-bad/.input-warn
 */
function validateInputs() {
  normaliseTrun();
  document.querySelectorAll('.input-bad').forEach(el => el.classList.remove('input-bad'));
  const problems = [];
  let checked = 0;
  for (const id of Object.keys(FIELD_RULES)) {
    if (!fieldApplies(id)) continue;
    checked++;
    const msg = fieldProblem(id);
    if (msg) problems.push([id, msg]);
  }
  for (const [id, msg] of crossFieldProblems()) problems.push([id, msg]);
  const extra = isothermProblems().concat(mtcProblems());
  for (const hit of extra) problems.push(hit);
  checked += countIsothermFields() + mtcFieldCount();
  lastPreflightCount = checked;
  problems.forEach(([id]) => document.getElementById(id)?.classList.add('input-bad'));

  // Advisories mark .input-warn but are not returned as blocking problems.
  lastAdvisories = advisoryProblems();
  lastAdvisories.forEach(([id]) => document.getElementById(id)?.classList.add('input-warn'));
  return problems;
}

/**
 * Counts isotherm schema fields plus heat-of-adsorption fields for both components.
 *
 * Inputs:
 *   none
 * Outputs:
 *   n : number - number of isotherm-related fields checked
 */
function countIsothermFields() {
  let n = 0;
  if (typeof compState === 'undefined' || typeof MODELS === 'undefined') return 0;
  for (const idx of [1, 2]) {
    const st = compState[idx];
    if (!st || !MODELS[st.model]) continue;
    n += (MODELS[st.model].schema || []).length;
    const hc = st.heatCfg || { mode: 'auto' };
    if (hc.mode === 'const') n += 1;
    else if (hc.mode === 'linearQ') n += 2;
  }
  return n;
}

/**
 * Checks advisory-only inputs Kz0_ratio and v_air against MTC_RULES.
 *
 * Inputs:
 *   none
 * Outputs:
 *   advisories : [string,string][] - [fieldId, message] pairs; never block a run
 */
function advisoryProblems() {
  const out = [];
  // A gas changed after the preset keeps the preset's isotherm parameters: the run would label CO2
  // adsorption with the new gas's name. Warn until that component's isotherm is edited.
  const src = window.isoSource;
  if (src) [ 1, 2 ].forEach(i => {
    const g = document.getElementById(`gas${i}`)?.value;
    if (!g || g === src[i] || src["edited" + i] || (i === 2 && typeof INERT_GASES !== "undefined" && INERT_GASES.has(g))) return;
    out.push([ `gas${i}`, `Component ${i} is ${g}, but its isotherm parameters are still the preset's ${src[i]} values. `
      + `Enter ${g} isotherm parameters in Isotherms, or the run uses ${src[i]} adsorption under the name ${g}.` ]);
  });
  for (const id of ['Kz0_ratio', 'v_air']) {
    const rule = MTC_RULES[id];
    const hit = numericFieldProblem(id, rule[2], rule);
    if (hit) out.push(hit);
  }
  return out;
}

/**
 * Counts MTC fields validated for the current mtcMode and checkbox state.
 *
 * Inputs:
 *   none
 * Outputs:
 *   n : number - number of MTC fields checked
 */
function mtcFieldCount() {
  const mode = typeof mtcMode !== 'undefined' ? mtcMode : 'macropore';
  const on = id => !!document.getElementById(id)?.checked;
  let n = 0;
  if (mode === 'constant') return n + 2;
  if (mode === 'micropore' || (mode === 'combined' && on('chkMicro'))) n += 3;
  if ((mode === 'macropore' && on('chkKnudsenSolo'))
      || (mode === 'combined' && on('chkKnudsen'))) n += 1;
  return n;
}

/**
 * Returns a warning note for h_in = 0 (adiabatic), h_out = 0 (insulated) or
 * both >= 2e3 W/m^2.K (near-isothermal, stiff), else empty.
 *
 * Inputs:
 *   h_in  : number - bed-to-wall coefficient, W/m^2.K
 *   h_out : number - wall-to-ambient coefficient, W/m^2.K
 * Outputs:
 *   html : string - note HTML or empty string
 */
function thermalModeNote(h_in, h_out) {
  const big = 2e3;
  if (h_in === 0) {
    return `<div class="pv-note warn"><b>\\(h_{in}=0\\) makes the column adiabatic, not isothermal.</b>
      With no bed-to-wall path the wall is fully decoupled and \\(h_{out}\\) has no effect either. The heat of
      adsorption has nowhere to go, so the bed runs <i>hotter</i>: on the default case the peak rises from 93 to
      104 °C and the bed is still about 3 °C above ambient at \\(t_{run}\\), which also holds \\(y_{out}\\)
      roughly 5% below \\(y_{feed}\\). For a near-isothermal run set both coefficients <b>high</b>
      (\\(10^3\\)-\\(10^4\\) W/(m²·K)), not zero.</div>`;
  }
  if (h_out === 0) {
    return `<div class="pv-note warn"><b>\\(h_{out}=0\\) insulates the column from ambient.</b>
      The wall still takes heat from the bed, so the peak temperature is barely affected, but that heat can only
      accumulate: the bed settles about 1.5 °C warmer than with the default \\(h_{out}\\) and never returns to
      \\(T_{amb}\\). This is an insulated column, not an isothermal one.</div>`;
  }
  if (h_in >= big && h_out >= big) {
    return `<div class="pv-note">Large \\(h\\) on both sides - the bed is strongly coupled to the wall, which
      approximates an <b>isothermal</b> column (peak rise of order 1-5 °C). Beyond about \\(10^4\\) W/(m²·K) the
      energy balance gets stiff and the solver may fail to converge.</div>`;
  }
  return "";
}
