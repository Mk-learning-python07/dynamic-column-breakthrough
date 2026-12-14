// Transport properties shown before a run: gas pair and Fuller diffusivity, Knudsen diffusion, axial dispersion
// correlations, the Wakao film coefficient and the LDF mass-transfer constants. Each mirrors its bt_engine.py
// counterpart so the preview matches what the solver will use.
// Ch.7 dispersion: D_L = gamma1*Dm + 0.5*dp*v0, only gamma1 differs.
// Mirrors axial_dispersion() in bt_engine.py - keep the two in step.
const DISP_MODELS = {
  r76:       { name: "Basic correlation", eqno: "Ruthven Eq. 7.6", rec: true,
               label: "Basic correlation, Ruthven Eq. 7.6",
               eq: "\\(\\gamma_1 = 0.70\\)" },
  wakao711:  { name: "Wakao",              eqno: "Ruthven Eq. 7.11",
               label: "Wakao, Ruthven Eq. 7.11 (porous particle)",
               eq: "\\(\\gamma_1 = 20/\\varepsilon\\)" },
  edwards79: { name: "Edwards-Richardson", eqno: "Ruthven Eq. 7.9",
               label: "Edwards-Richardson, Ruthven Eq. 7.9",
               eq: "\\(D_L = 0.73D_m + \\dfrac{0.5\\,v d_p}{1 + 9.49\\,D_m/(v d_p)}\\)" },
  wicke78:   { name: "Wicke",              eqno: "Ruthven Eq. 7.8",
               label: "Wicke, Ruthven Eq. 7.8",
               eq: "\\(\\gamma_1 = 0.45+0.55\\varepsilon\\)" },
  custom:    { name: "Custom",             eqno: "user value",
               label: "Custom D_L (user value)",
               eq: "\\(D_L\\) fixed, uniform along the bed" }
};

/**
 * Display label for a dispersion model; custom shows the D_L value in m²/s.
 *
 * Inputs:
 *   model : string - DISP_MODELS key
 *   DLc   : number - Custom D_L [m²/s]
 * Outputs:
 *   label : string - Human-readable label
 */
function dispLabel(model, DLc) {
  const m = DISP_MODELS[model];
  if (!m) return model || "-";
  return model === "custom" && isFinite(DLc) ? `Custom D_L = ${Number(DLc).toExponential(3)} m²/s` : m.label;
}

/**
 * Axial dispersion D_L [m²/s] = gamma1*Dm + 0.5*dp*v_int per Ruthven Ch.7 model;
 * Edwards-Richardson resolves 1/Pe' from Re*Sc. Throws on unknown model.
 *
 * Inputs:
 *   model      : string - DISP_MODELS key
 *   Dm         : number - Molecular diffusivity [m²/s]
 *   v_int      : number - Interstitial velocity [m/s]
 *   dp         : number - Particle diameter [m]
 *   eps        : number - Bed voidage [-]
 *   mu         : number - Gas viscosity [Pa s]
 *   rho_g_mass : number - Gas density [kg/m³]
 * Outputs:
 *   DL : number - Axial dispersion coefficient [m²/s]
 */
function axialDispersion(model, Dm, v_int, dp, eps, mu, rho_g_mass) {
  if (model === "custom") return gv("DL_custom");
  const eddy = 0.5 * v_int * dp;
  if (model === "r76") return 0.7 * Dm + eddy;
  if (model === "wicke78") return (0.45 + 0.55 * eps) * Dm + eddy;
  if (model === "wakao711") return 20 / eps * Dm + eddy;
  if (model === "edwards79") {
    // Ruthven Eq. 7.9: gamma1 0.73, beta 13, Pe_inf 2; tends to 0.73*Dm as v -> 0.
    const vd = Math.abs(v_int) * dp;
    return 0.73 * Dm + 0.5 * vd * vd / (vd + 13 * 0.73 * Dm + 1e-300);
  }
  throw new Error(`Unknown dispModel '${model}'`);
}

/**
 * Initialise the two gas dropdowns with CO2 / N2 as defaults.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - fills #gas1, #gas2
 */
function populateGasSelects() {
  rebuildGasOptions("gas1");
  document.getElementById("gas1").value = "CO2";
  rebuildGasOptions("gas2");
  document.getElementById("gas2").value = "N2";
}

/**
 * Rebuild one gas dropdown excluding H2O and the other gas's choice;
 * gas1 also excludes inert noble gases.
 *
 * Inputs:
 *   id : string - "gas1" | "gas2"
 * Outputs:
 *   void - rewrites options of the select, keeps value if allowed
 */
function rebuildGasOptions(id) {
  const otherId = id === "gas1" ? "gas2" : "gas1";
  const otherVal = document.getElementById(otherId).value;
  const excludeInert = id === "gas1";
  // H2O never offered; the other slot's gas excluded so the pair stays distinct.
  const options = Object.keys(GASES).filter(g => g !== "H2O" && g !== otherVal && !(excludeInert && INERT_GASES.has(g)));
  const sel = document.getElementById(id);
  const keep = sel.value;
  sel.innerHTML = options.map(g => `<option value="${g}">${g}</option>`).join("");
  if (options.includes(keep)) sel.value = keep;
}

/**
 * On gas select change, rebuild the other dropdown and refresh the Fuller preview.
 *
 * Inputs:
 *   changedId : string - "gas1" | "gas2"
 * Outputs:
 *   void - updates other gas select, preview panels
 */
function onGasChange(changedId) {
  const otherId = changedId === "gas1" ? "gas2" : "gas1";
  rebuildGasOptions(otherId);
  updateFullerPreview();
}

/**
 * Set both gas selects to a pair, falling back to CO2/N2 for invalid choices.
 *
 * Inputs:
 *   gasA : string - GASES key for gas 1 (non-inert)
 *   gasB : string - GASES key for gas 2
 * Outputs:
 *   void - rewrites #gas1, #gas2
 */
function setGasPair(gasA, gasB) {
  const fullExceptInert = Object.keys(GASES).filter(g => g !== "H2O" && !INERT_GASES.has(g));
  const fullAll = Object.keys(GASES).filter(g => g !== "H2O");
  const gas1El = document.getElementById("gas1"), gas2El = document.getElementById("gas2");
  gas1El.innerHTML = fullExceptInert.map(g => `<option value="${g}">${g}</option>`).join("");
  gas1El.value = gasA in GASES && !INERT_GASES.has(gasA) ? gasA : "CO2";
  gas2El.innerHTML = fullAll.map(g => `<option value="${g}">${g}</option>`).join("");
  gas2El.value = gasB in GASES ? gasB : "N2";
  rebuildGasOptions("gas1");
  rebuildGasOptions("gas2");
}

/**
 * Fuller-Schettler-Giddings binary molecular diffusivity.
 *
 * Inputs:
 *   T_K  : number - Temperature [K]
 *   P_Pa : number - Pressure [Pa]
 *   M1   : number - Molar mass 1 [g/mol]
 *   M2   : number - Molar mass 2 [g/mol]
 *   v1   : number - Diffusion volume 1 [-]
 *   v2   : number - Diffusion volume 2 [-]
 * Outputs:
 *   Dm : number - Molecular diffusivity [m²/s]
 */
function computeDm(T_K, P_Pa, M1, M2, v1, v2) {
  const C = 1.013e-2 * Math.sqrt(1 / M1 + 1 / M2) / Math.pow(Math.cbrt(v1) + Math.cbrt(v2), 2);
  return C * Math.pow(T_K, 1.75) / P_Pa;
}

/**
 * Knudsen diffusivity D_K = 9700 r sqrt(T/M) (r in cm, cm²/s) converted to m²/s.
 *
 * Inputs:
 *   T_K         : number - Temperature [K]
 *   M_g_per_mol : number - Molar mass [g/mol]
 *   r_pore_nm   : number - Pore radius [nm]
 * Outputs:
 *   Dk : number - Knudsen diffusivity [m²/s]
 */
/**
 * D_m the solver uses at feed conditions: Fuller, or the constant in dmMode 'custom' when it is valid.
 * 'local' and 'feed' agree at feed T and P, so previews evaluated there need no other case.
 *
 * Inputs:
 *   T_K, P_Pa, M1, M2, v1, v2 : as computeDm
 * Outputs:
 *   Dm : number - [m2/s]
 */
function feedDm(T_K, P_Pa, M1, M2, v1, v2) {
  if (document.getElementById("dmMode")?.value === "custom") {
    const v = parseFloat(document.getElementById("Dm_custom")?.value);
    if (v >= 1e-9 && v <= 1e-2) return v;
  }
  return computeDm(T_K, P_Pa, M1, M2, v1, v2);
}

/**
 * Fuller D_m at the feed T and P currently entered, ignoring dmMode (used to pre-fill the constant).
 *
 * Inputs:
 *   none
 * Outputs:
 *   Dm : number - [m2/s]
 */
function fullerFeedDm() {
  const g1 = GASES[document.getElementById("gas1").value], g2 = GASES[document.getElementById("gas2").value];
  return computeDm(gv("T_Feed") + 273.15, gv("P_Feed") * 1e5, g1.mw, g2.mw, g1.dv, g2.dv);
}

function knudsenDm(T_K, M_g_per_mol, r_pore_nm) {
  const r_cm = r_pore_nm * 1e-7;
  return 9700 * r_cm * Math.sqrt(T_K / M_g_per_mol) * 1e-4;
}

/**
 * Force inert noble gases to a zero-capacity SSL isotherm, then show Fuller C, M, v
 * and Dm at feed conditions; chains to the MTC preview.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - may reset compState[idx]; updates #inertGasNote, #fullerPreview
 */
function updateFullerPreview() {
  const g1 = document.getElementById("gas1").value, g2 = document.getElementById("gas2").value;
  let forced = [];
  [ [ 1, g1 ], [ 2, g2 ] ].forEach(([idx, gas]) => {
    // Inert gas forces a zero-capacity SSL (qs=0) and zero heat, overriding any preset.
    if (INERT_GASES.has(gas)) {
      compState[idx].model = "SSL";
      compState[idx].basis = "bar";
      compState[idx].params = {
        qs: 0,
        b0: 1e-10,
        dH: 0
      };
      compState[idx].heatCfg = {
        mode: "const",
        value: 0
      };
      const modelSel = document.getElementById("modelSel" + idx);
      if (modelSel) modelSel.value = "SSL";
      renderParamFields(idx);
      forced.push(`Gas ${idx} (${gas})`);
    }
  });
  const noteEl = document.getElementById("inertGasNote");
  if (noteEl) {
    if (forced.length) {
      noteEl.style.display = "";
      noteEl.textContent = `⚠ ${forced.join(" and ")} treated as non-adsorbing (isotherm forced to zero capacity) - noble gases don't adsorb appreciably on the sorbents this app targets. The simulation reduces to single-component behaviour for the other gas.`;
      const presetSelEl = document.getElementById("presetSel");
      if (presetSelEl) presetSelEl.value = "custom";
    } else {
      noteEl.style.display = "none";
    }
  }
  const M1 = GASES[g1].mw, M2 = GASES[g2].mw, v1 = GASES[g1].dv, v2 = GASES[g2].dv;
  const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5;
  const DmF = computeDm(T, P, M1, M2, v1, v2);
  const Dm = feedDm(T, P, M1, M2, v1, v2);
  const dmm = document.getElementById("dmMode")?.value || "local";
  const C = 1.013e-2 * Math.sqrt(1 / M1 + 1 / M2) / Math.pow(Math.cbrt(v1) + Math.cbrt(v2), 2);
  document.getElementById("fullerPreview").innerHTML = `\n    <div class="pv-row"><span>Fuller-Schettler-Giddings constant \\(C\\)</span><span>${C.toExponential(4)}</span></div>\n    <div class="pv-row"><span>\\(M_1\\) / \\(M_2\\) [g/mol]</span><span>${M1.toFixed(3)} / ${M2.toFixed(3)}</span></div>\n    <div class="pv-row"><span>\\(v_1\\) / \\(v_2\\) [-]</span><span>${v1} / ${v2}</span></div>\n    <div class="pv-row"><span>Fuller \\(D_m\\) @ feed</span><span>${DmF.toExponential(3)} m²/s</span></div>` + (dmm === "custom" ? `\n    <div class="pv-row"><span>\\(D_m\\) used (constant)</span><span>${Dm.toExponential(3)} m²/s</span></div>` : "");
  renderMath(document.getElementById("fullerPreview"));
  updateMTCPreview();
}

let mtcMode = "macropore";

let isothermMode = "competitive";

const MTC_TIPS = {
  macropore: "Pure macropore-diffusion-controlled LDF: \\(k = \\dfrac{15\\varepsilon_p D_p}{R_p^2}\\cdot\\dfrac{c}{q\\rho_s}\\).",
  film: "Pure external-film-controlled LDF (Wakao-Funazkri): \\(k = \\dfrac{3k_f}{R_p}\\cdot\\dfrac{c}{q\\rho_s}\\).",
  micropore: "Pure micropore(crystal)-diffusion-controlled LDF: \\(k = \\dfrac{15D_c}{r_c^2}\\).",
  combined: "Resistances-in-series combined LDF - tick any combination to compare.",
  constant: "Directly-specified LDF constant k (1/s) per component - bypasses all diffusivity estimates, e.g. when k has been fitted independently from a measured breakthrough curve (Ruthven §5.5)."
};

/**
 * Select the LDF mass-transfer mode and toggle the related option panels.
 *
 * Inputs:
 *   mode : string - macropore | film | micropore | combined | constant
 *   el   : HTMLElement - Tab to mark active, or null
 * Outputs:
 *   void - sets mtcMode, updates #mtcModeTip and panel visibility
 */
function setMTCMode(mode, el) {
  mtcMode = mode;
  document.querySelectorAll("#mtcModeTabs .mtc-tab[data-mode]").forEach(t => t.classList.remove("active"));
  if (el) el.classList.add("active");
  document.getElementById("mtcModeTip").textContent = MTC_TIPS[mode];
  renderMath(document.getElementById("mtcModeTip"));
  document.getElementById("combinedChecks").style.display = mode === "combined" ? "block" : "none";
  document.getElementById("knudsenToggleSolo").style.display = mode === "macropore" ? "block" : "none";
  document.getElementById("constantKLDF").style.display = mode === "constant" ? "block" : "none";
  document.getElementById("mtcResistanceParams").style.display = mode === "constant" ? "none" : "block";
  if (mode === "constant" && typeof syncSameK === "function") syncSameK();
  updateMTCPreview();
  if (typeof v5AlsoUsed === "function") v5AlsoUsed();
}


/**
 * External film coefficient k_f from Wakao-Funazkri Sh = 2 + 1.1 Re^0.6 Sc^(1/3).
 * Re on superficial velocity; gas density from C1*M1 + C2*M2.
 *
 * Inputs:
 *   Dm      : number - Molecular diffusivity [m²/s]
 *   Rp      : number - Particle radius [m]
 *   mu_gas  : number - Viscosity [Pa s]
 *   C1      : number - Conc. component 1 [mol/m³]
 *   C2      : number - Conc. component 2 [mol/m³]
 *   M1      : number - Molar mass 1 [g/mol]
 *   M2      : number - Molar mass 2 [g/mol]
 *   v_super : number - Superficial velocity [m/s]
 * Outputs:
 *   kf : number - Film mass-transfer coefficient [m/s]
 */
function wakaoFilmCoeff(Dm, Rp, mu_gas, C1, C2, M1, M2, v_super) {
  const rho_g_mass = (C1 * M1 + C2 * M2) * 1e-3;
  const Sc = mu_gas / (rho_g_mass * Dm + 1e-15);
  // Re in Wakao-Funazkri (Ruthven Eq. 7.16) is on SUPERFICIAL velocity - see bt_engine.py.
  const Re = 2 * Rp * rho_g_mass * Math.abs(v_super) / mu_gas;
  const Sh = 2 + 1.1 * Math.pow(Math.max(Re, 0.01), 0.6) * Math.pow(Sc, 1 / 3);
  return Sh * Dm / (2 * Rp);
}

/**
 * LDF rate constants per component for the chosen mode (macropore, film, micropore,
 * resistances-in-series, or constant); inert components get 0, others floor at 1e-10.
 *
 * Inputs:
 *   mode           : string - MTC mode
 *   resFlags       : object - {film, macro, micro, knudsen} for combined mode
 *   Dm             : number - Molecular diffusivity [m²/s]
 *   T_K            : number - Temperature [K]
 *   P_Pa           : number - Pressure [Pa]
 *   Rp             : number - Particle radius [m]
 *   eps_p          : number - Particle porosity [-]
 *   tort           : number - Tortuosity [-]
 *   mu_gas         : number - Viscosity [Pa s]
 *   v_super        : number - Superficial velocity [m/s]
 *   Q1             : number - Equilibrium loading 1 [mol/kg]
 *   Q2             : number - Equilibrium loading 2 [mol/kg]
 *   C1             : number - Gas conc. 1 [mol/m³]
 *   C2             : number - Gas conc. 2 [mol/m³]
 *   rho_s          : number - Solid density [kg/m³]
 *   r_pore_nm      : number - Pore radius [nm]
 *   Dc1            : number - Crystal diffusivity 1 [m²/s]
 *   Rc1            : number - Crystal radius 1 [m]
 *   Dc2            : number - Crystal diffusivity 2 [m²/s]
 *   Rc2            : number - Crystal radius 2 [m]
 *   useKnudsenSolo : boolean - Bosanquet Knudsen term in pure macropore mode
 *   M1             : number - Molar mass 1 [g/mol]
 *   M2             : number - Molar mass 2 [g/mol]
 *   kLDF1          : number - User LDF constant 1 [1/s]
 *   kLDF2          : number - User LDF constant 2 [1/s]
 *   inert1         : boolean - Component 1 non-adsorbing
 *   inert2         : boolean - Component 2 non-adsorbing
 * Outputs:
 *   K : object - {K1, K2} LDF constants [1/s]
 */
function computeMTC(mode, resFlags, Dm, T_K, P_Pa, Rp, eps_p, tort, mu_gas, v_super, Q1, Q2, C1, C2, rho_s, r_pore_nm, Dc1, Rc1, Dc2, Rc2, useKnudsenSolo, M1, M2, kLDF1, kLDF2, inert1, inert2) {
  if (mode === "constant") return {
    K1: inert1 ? 0 : Math.max(kLDF1, 1e-10),
    K2: inert2 ? 0 : Math.max(kLDF2, 1e-10)
  };
  const Dk1 = knudsenDm(T_K, M1, r_pore_nm);
  const Dk2 = knudsenDm(T_K, M2, r_pore_nm);
  /**
   * Macropore diffusivity: Bosanquet 1/(tort(1/Dm+1/Dk)) or Dm/tort.
   *
   * Inputs:
   *   includeKnudsen : boolean - Include Knudsen resistance
   *   Dk             : number - Knudsen diffusivity [m²/s]
   * Outputs:
   *   Dp : number - Pore diffusivity [m²/s]
   */
  function macroDp(includeKnudsen, Dk) {
    // Bosanquet: macropore and Knudsen resistances in series, divided by tortuosity.
    if (includeKnudsen) return 1 / (tort * (1 / Dm + 1 / Dk));
    return Dm / tort;
  }
  /**
   * Dimensionless capacity factor q*rho_s/c, both terms floored at 1e-12.
   *
   * Inputs:
   *   Q : number - Loading [mol/kg]
   *   C : number - Gas conc. [mol/m³]
   * Outputs:
   *   qc : number - q*rho_s/c [-]
   */
  function ratio(Q, C) {
    return Math.max(Q, 1e-12) * rho_s / Math.max(C, 1e-12);
  }
  const kf = wakaoFilmCoeff(Dm, Rp, mu_gas, C1, C2, M1, M2, v_super);
  /**
   * LDF constant for one component in the active mode; combined mode sums the
   * enabled resistances (1e10 if none) and inverts.
   *
   * Inputs:
   *   Q  : number - Loading [mol/kg]
   *   C  : number - Gas conc. [mol/m³]
   *   Dc : number - Crystal diffusivity [m²/s]
   *   Rc : number - Crystal radius [m]
   *   Dk : number - Knudsen diffusivity [m²/s]
   * Outputs:
   *   k : number - LDF rate constant [1/s]
   */
  function kFor(Q, C, Dc, Rc, Dk) {
    const qc = ratio(Q, C);
    if (mode === "macropore") {
      const Dp = macroDp(useKnudsenSolo, Dk);
      return 15 * eps_p * Dp / (Rp * Rp) / qc;
    }
    if (mode === "film") {
      return 3 * kf / Rp / qc;
    }
    if (mode === "micropore") {
      return 15 * Dc / (Rc * Rc);
    }
    let inv = 0;
    if (resFlags.film) inv += Rp / (3 * kf) * qc;
    if (resFlags.macro) {
      const Dp = macroDp(resFlags.knudsen, Dk);
      inv += Rp * Rp / (15 * eps_p * Dp) * qc;
    }
    if (resFlags.micro) inv += Rc * Rc / (15 * Dc);
    // No resistance ticked: huge inverse gives near-zero k rather than division by zero.
    if (inv <= 0) inv = 1e10;
    return 1 / inv;
  }
  return {
    K1: inert1 ? 0 : Math.max(kFor(Q1, C1, Dc1, Rc1, Dk1), 1e-10),
    K2: inert2 ? 0 : Math.max(kFor(Q2, C2, Dc2, Rc2, Dk2), 1e-10)
  };
}

/**
 * Reality-check correlations: predicted wall h_in, bed conductivity K_z, and
 * outer air-side h_out (Dittus-Boelter style, fixed air properties).
 *
 * Inputs:
 *   inp : object - {dp,d_ci,d_co,u_super,rho_g,mu_g,k_g,Cp_g_mass,v_air,Kz0_ratio}
 * Outputs:
 *   checks : object - {Rep, Pr_g, h_in_pred, Kz_pred, Re_air, Pr_air, h_out_pred}
 */
function computeThermalChecks(inp) {
  const {dp, d_ci, d_co, u_super, rho_g, mu_g, k_g, Cp_g_mass, v_air, Kz0_ratio} = inp;
  const Rep = dp * u_super * rho_g / mu_g;
  const Pr_g = Cp_g_mass * mu_g / k_g;
  const h_in_pred = k_g / d_ci * 0.813 * Math.exp(-6 * dp / d_ci) * Math.pow(Rep, 0.9);
  const delta = 0.75;
  const Kz_pred = k_g * (Kz0_ratio + delta * Pr_g * Rep);
  const rho_air = 1.184, mu_air = 1.81e-5, k_air = 0.026, Cp_air = 1007;
  const Re_air = d_co * v_air * rho_air / mu_air;
  const Pr_air = Cp_air * mu_air / k_air;
  const h_out_pred = k_air / d_co * 0.027 * Math.pow(Re_air, 0.8) * Math.pow(Pr_air, 1 / 3);
  return {
    Rep,
    Pr_g,
    h_in_pred,
    Kz_pred,
    Re_air,
    Pr_air,
    h_out_pred
  };
}

/**
 * Selects the inlet boundary condition: 'velocity' fixes v = v0 at the inlet face (Haghpanah et al. 2013),
 * 'molar' fixes the molar inflow at Q_feed (mass-flow controller).
 *
 * Inputs:
 *   bc : string - 'velocity' or 'molar'
 * Outputs:
 *   void
 */
function setInletBC(bc) {
  const v = bc === "molar" ? "molar" : "velocity";
  const el = document.getElementById("inletBC");
  if (el) el.value = v;
  document.querySelectorAll("#inletBCTabs .mtc-tab").forEach(t => t.classList.toggle("active", t.dataset.inlet === v));
  if (typeof v5AlsoUsed === "function") { try { v5AlsoUsed(); } catch (e) { /* not ready */ } }
}
