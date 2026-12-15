// Adsorbent presets and the isotherm panel: model and basis selection, heat-of-adsorption modes, parameter fields,
// and applyPreset(), which sets only the fields a preset owns (PRESET_OWNED_FIELDS) and leaves the rest as entered.
// Presets own the material and isotherms only; basis applies to both components.
const PRESETS = {
  zeolite13x_co2n2: {
    label: "Zeolite 13X - CO₂/N₂",
    isothermMode: "competitive",
    gasA: "CO2",
    gasB: "N2",
    basis: "concM3",
    refs: ["M02", "M01"],
    get citation() { return refText(this.refs); },
    modelA: "DSL",
    paramsA: {
      qsb: 3.257,
      b0: 2.09e-7,
      dHb: -42670,
      qsd: 3.24,
      d0: 1.06e-7,
      dHd: -32210
    },
    modelB: "DSL",
    paramsB: {
      qsb: 3.257,
      b0: 7.96e-7,
      dHb: -18860,
      qsd: 3.24,
      d0: 6.94e-7,
      dHd: -17760
    },
    heatA: {
      mode: "linearQ",
      m: 5156,
      c: -50907
    },
    heatB: {
      mode: "const",
      value: -19000
    },
    matProps: {
      rho_s: 1130,
      Cp_s: 1070,
      Cp_gas: 30.7,
      epsilon: 0.37,
      epsilon_p: 0.35,
      r_p: 1.0,
      tort: 3.0,
      mu: 1.72e-5,
      k_z: 0.09,
      h_in: 25,
      h_out: 4
    }
  },
  mgmof74_co2n2: {
    label: "Mg-MOF-74 - CO₂/N₂",
    gasA: "CO2",
    gasB: "N2",
    basis: "concM3",
    refs: ["M05"],
    get citation() { return refText(this.refs); },
    modelA: "DSL",
    paramsA: {
      qsb: 6.8,
      b0: 1.81e-7,
      dHb: -39300,
      qsd: 9.9,
      d0: 1.06e-6,
      dHd: -21200
    },
    modelB: "SSL",
    paramsB: {
      qs: 14.0,
      b0: 3.45e-6,
      dH: -15500
    }
  },
  csac_co2n2: {
    label: "Activated Carbon - CO₂/N₂",
    gasA: "CO2",
    gasB: "N2",
    basis: "bar",
    refs: ["M04"],
    get citation() { return refText(this.refs); },
    modelA: "TOTH",
    paramsA: {
      qs: 10.05,
      b0: 7.62e-5,
      dH: -21840,
      t: 0.678
    },
    modelB: "TOTH",
    paramsB: {
      qs: 9.74,
      b0: 6.91e-5,
      dH: -16310,
      t: 0.518
    },
    matProps: {
      rho_s: 1138,
      Cp_s: 880,
      Cp_gas: 30.323,
      epsilon: 0.52,
      epsilon_p: 0.46,
      r_p: 1.9,
      tort: 2.2
    }
  },
  utsa16_co2n2: {
    label: "UTSA-16 - CO₂/N₂",
    gasA: "CO2",
    gasB: "N2",
    basis: "concM3",
    refs: ["M05"],
    get citation() { return refText(this.refs); },
    modelA: "DSL",
    paramsA: {
      qsb: 5.0,
      b0: 6.24e-7,
      dHb: -30600,
      qsd: 3.0,
      d0: 1.87e-23,
      dHd: -44700
    },
    modelB: "SSL",
    paramsB: {
      qs: 12.7,
      b0: 2.96e-6,
      dH: -9770
    }
  },
  calf20_co2n2: {
    label: "CALF-20 (pellet) - CO₂/N₂",
    isothermMode: "competitive",
    gasA: "CO2",
    gasB: "N2",
    basis: "concM3",
    refs: ["M06"],
    get citation() { return refText(this.refs); },
    modelA: "DSL",
    paramsA: {
      qsb: 2.387,
      b0: 5.519e-7,
      dHb: -35060,
      qsd: 3.2711,
      d0: 5.187e-8,
      dHd: -28950
    },
    modelB: "SSL",
    paramsB: {
      qs: 5.658,
      b0: 8.143e-7,
      dH: -17960
    },
    matProps: {
      rho_s: 570,
      Cp_s: 1371,
      Cp_gas: 30.32,
      epsilon: 0.4,
      epsilon_p: 0.35,
      r_p: 1.0,
      tort: 3.0,
      mu: 1.812e-5,
      k_z: 0.4,
      h_in: 6.963,
      h_out: 14
    }
  },
  // Validation case (validation/data/haghpanah2013/): the paper's adiabatic breakthrough, section 5 / Fig. 4.
  // Unlike the material presets it also sets the operating point, the column and the model options.
  haghpanah2013_13x: {
    label: "Zeolite 13X - Haghpanah 2013 adiabatic breakthrough",
    isothermMode: "competitive",
    gasA: "CO2",
    gasB: "N2",
    basis: "concM3",
    refs: ["M01"],
    get citation() { return refText(this.refs); },
    modelA: "DSL",
    paramsA: {
      qsb: 3.09,
      b0: 8.65e-7,
      dHb: -36641.21,
      qsd: 2.54,
      d0: 2.63e-8,
      dHd: -35690.66
    },
    modelB: "SSL",
    paramsB: {
      qs: 5.84,
      b0: 2.5e-6,
      dH: -15800
    },
    matProps: {
      rho_s: 1130,
      Cp_s: 1070,
      Cp_gas: 30.7,
      epsilon: 0.37,
      epsilon_p: 0.35,
      r_p: 1.0,
      tort: 3.0,
      mu: 1.72e-5,
      k_z: 0.09,
      h_in: 8.6,
      h_out: 2.5
    },
    operating: {
      y_Feed: 0.15, T_Feed: 25, P_Feed: 1.0, T_ambient: 25, v0_input: 1.0, t_run: 5000, N_grid: 100,
      L_column: 1.0, r_in: 0.1445, r_out: 0.162, rho_w: 7800, Cp_w: 502, k_w: 16
    },
    flowInputMode: "v0",
    thermalMode: "adiabatic",
    inletBC: "velocity",
    dispModel: "r76",
    ergunInertial: false,
    dm: { mode: "custom", value: "1.6e-5" }
  }
};

let compState = {
  1: {
    model: "DSL",
    basis: "concM3",
    params: {
      ...PRESETS.zeolite13x_co2n2.paramsA
    },
    heatCfg: {
      ...PRESETS.zeolite13x_co2n2.heatA
    }
  },
  2: {
    model: "DSL",
    basis: "concM3",
    params: {
      ...PRESETS.zeolite13x_co2n2.paramsB
    },
    heatCfg: {
      ...PRESETS.zeolite13x_co2n2.heatB
    }
  }
};

/**
 * Fill #modelSel1/#modelSel2 with allowed models (SSL/DSL only in competitive mode).
 * Keeps the current selection if still allowed.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - rebuilds <option> lists of both model selects
 */
// Basic offers the models chemists fit; a non-Langmuir pick switches the mixing rule to IAST.
const BASIC_MODELS = [ "SSL", "DSL", "SSLF", "DSLF", "TOTH", "LINEAR" ];
const isBasicUi = () => document.body.classList.contains("ui-basic");
function populateModelSelects() {
  let allowedModels = isBasicUi() ? BASIC_MODELS.slice() : isothermMode === "competitive" ? [ "SSL", "DSL" ] : Object.keys(MODELS);
  if (isBasicUi()) [ 1, 2 ].forEach(i => { const m = compState[i] && compState[i].model; if (m && !allowedModels.includes(m)) allowedModels.push(m); });
  [ "modelSel1", "modelSel2" ].forEach(id => {
    const sel = document.getElementById(id);
    const keep = sel.value;
    sel.innerHTML = allowedModels.map(k => `<option value="${k}">${MODELS[k].label}</option>`).join("");
    if (allowedModels.includes(keep)) sel.value = keep;
  });
}

/**
 * Switch global isothermMode (IAST/competitive), update tabs and model dropdowns;
 * re-defaults any component whose model is no longer offered.
 *
 * Inputs:
 *   mode : string - "IAST" | "competitive"
 *   el   : HTMLElement - Tab to mark active, or null
 * Outputs:
 *   void - sets isothermMode, updates #isothermModeTabs, #isothermModeTip
 */
function setIsothermMode(mode, el) {
  isothermMode = mode;
  document.querySelectorAll("#isothermModeTabs .mtc-tab").forEach(b => b.classList.remove("active"));
  if (el) el.classList.add("active");
  populateModelSelects();
  [ 1, 2 ].forEach(idx => {
    const sel = document.getElementById("modelSel" + idx);
    if (sel.value !== compState[idx].model) onModelChange(idx);
  });
  document.getElementById("isothermModeTip").style.display = mode === "competitive" ? "block" : "none";
  if (simData) updateFullerPreview();
  if (typeof updateMTCPreview === "function") updateMTCPreview();
  if (typeof updateTrunSuggestionDebounced === "function") updateTrunSuggestionDebounced();
}


// Models with >1 site energy, so heat can come from the isotherm: DSL/DSLF blend by
// occupancy; DSBET uses exact Clausius-Clapeyron derivative of its own q(P,T).
const BLEND_HEAT_MODELS = new Set([ "DSL", "DSLF", "DSBET" ]);
/**
 * True unless mode is "auto" on a model lacking two site energies to blend.
 *
 * Inputs:
 *   model : string - MODELS key
 *   mode  : string - Heat mode: auto | isosteric | const | linearQ
 * Outputs:
 *   ok : boolean - Whether the model supports this heat mode
 */
const EXACT_HEAT_MODELS = new Set([ "DSL", "DSLF" ]);
function heatModeAllowed(model, mode) {
  if (mode === "isosteric") return EXACT_HEAT_MODELS.has(model);
  return mode !== "auto" || BLEND_HEAT_MODELS.has(model);
}


/**
 * Energy symbol for a basis: "U" (internal energy) on conc bases, else "H".
 *
 * Inputs:
 *   basis : string - Affinity basis
 * Outputs:
 *   sym : string - "U" | "H"
 */
function heatSym(basis) {
  // On conc basis the (RT)^n division adds nRT to the T dependence: entered energy is
  // dU, with dH = dU - nRT. Pressure basis: dH.
  return (basis === "concM3" || basis === "concL") ? "U" : "H";
}
/**
 * Rewrite a TeX label's \Delta H to \Delta U when the basis is concentration.
 *
 * Inputs:
 *   label : string - TeX field label
 *   basis : string - Affinity basis
 * Outputs:
 *   label : string - Possibly relabelled string
 */
function relabelHeat(label, basis) {
  return heatSym(basis) === "U" ? label.split("\\Delta H").join("\\Delta U") : label;
}

/**
 * Unit string for an affinity constant with pressure exponent n on the given basis.
 *
 * Inputs:
 *   basis : string - bar | kPa | concM3 | concL
 *   n     : number|string - Pressure exponent
 * Outputs:
 *   unit : string - e.g. "bar^-1", "(m³/mol)^n"; empty if unknown
 */
function affUnitLabel(basis, n) {
  const nSuffix = n === 1 ? "" : `^${n}`;
  if (basis === "bar") return `bar^-${n === 1 ? "1" : n}`;
  if (basis === "kPa") return `kPa^-${n === 1 ? "1" : n}`;
  if (basis === "concM3") return n === 1 ? "m³/mol" : `(m³/mol)${nSuffix}`;
  if (basis === "concL") return n === 1 ? "L/mol" : `(L/mol)${nSuffix}`;
  return "";
}

/**
 * Render basis select, isotherm parameter inputs and heat-of-adsorption panel
 * for one component; coerces an unsupported heat mode to const first.
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   void - rewrites #paramFields{idx}, may set compState[idx].heatCfg
 */
let energyUnit = (() => { try { return localStorage.getItem("bt_energy_unit") === "kJ" ? "kJ" : "J"; } catch (e) { return "J"; } })();
const eScale = () => energyUnit === "kJ" ? 1000 : 1;
const eShow = v => energyUnit === "kJ" && isFinite(v) ? String(parseFloat((v / 1000).toPrecision(10))) : String(v);
const eRead = el => parseFloat(el.value) * (parseFloat(el.dataset.escale) || 1);

/** Display energies (ΔU, ΔH, heat slope and intercept) in J/mol or kJ/mol; stored values stay in J/mol. */
function setEnergyUnit(u) {
  energyUnit = u === "kJ" ? "kJ" : "J";
  try { localStorage.setItem("bt_energy_unit", energyUnit); } catch (e) {}
  [ 1, 2 ].forEach(renderParamFields);
}

/** b at a reference temperature -> b0 of b(T) = b0 exp(-ΔU/RT), same basis and units, using the energy entered beside it. */
function applyBref(idx, affKey, eKey) {
  const st = compState[idx];
  const ui = brefKeep(idx);
  const bref = parseFloat(ui.v[affKey]);
  const TrC = parseFloat(ui.T);
  const dE = st.params[eKey];
  if (!(bref > 0) || !isFinite(TrC) || !isFinite(dE)) { showToast("Enter b at T_ref (above 0), T_ref and the energy first", "err"); return; }
  st.params[affKey] = parseFloat((bref * Math.exp(dE / (R_gas * (TrC + T_std)))).toPrecision(6));
  ui.done[affKey] = { T: TrC, b: bref, e: eKey, set: st.params[affKey] };
  if (window.isoSource) window.isoSource["edited" + idx] = true;
  markPresetCustom();
  renderParamFields(idx);
  updateMTCPreview();
  updateTrunSuggestionDebounced();
  showToast(`Component ${idx}: ${affKey} set from its value at ${TrC} °C`);
}

const BREF_UI = {};
function brefUI(idx) {
  const k = idx + ":" + compState[idx].model;
  return BREF_UI[k] || (BREF_UI[k] = { T: "25", open: false, v: {}, done: {} });
}

/** Keep the b-at-T_ref panel's entries across re-renders (not saved with the case). */
function brefKeep(idx) {
  const ui = brefUI(idx);
  const d = document.querySelector(`#paramFields${idx} details.bref`);
  if (!d) return ui;
  ui.open = d.open;
  const t = document.getElementById(`brefT${idx}`);
  if (t) ui.T = t.value;
  d.querySelectorAll(`input[id^="bref${idx}_"]`).forEach(i => { ui.v[i.id.slice(`bref${idx}_`.length)] = i.value; });
  return ui;
}

/** After a field edit: a b0 typed over by hand drops its link; an edited energy re-derives b0 from the stored b(T_ref). */
function brefRelink(idx) {
  const st = compState[idx], ui = brefUI(idx);
  Object.entries(ui.done).forEach(([ k, L ]) => {
    if (st.params[k] !== L.set) {
      delete ui.done[k];
      document.querySelector(`label[for="bref${idx}_${k}"] .bref-done`)?.remove();
      return;
    }
    const dE = st.params[L.e];
    if (!isFinite(dE)) return;
    const b0 = parseFloat((L.b * Math.exp(dE / (R_gas * (L.T + T_std)))).toPrecision(6));
    if (b0 === L.set) return;
    st.params[k] = L.set = b0;
    const el = document.getElementById(`p${idx}_${k}`);
    if (el) el.value = b0;
  });
}

function renderParamFields(idx) {
  const st = compState[idx];
  const schema = MODELS[st.model].schema;
  const div = document.getElementById("paramFields" + idx);
  const basisOptions = [ "bar", "kPa", "concM3", "concL" ].map(b => `<option value="${b}" ${b === st.basis ? "selected" : ""}>${b}</option>`).join("");
  const isConcB = st.basis === "concM3" || st.basis === "concL";
  const unitOpts = (isConcB ? [ [ "concM3", "mol/m³" ], [ "concL", "mol/L" ] ] : [ [ "bar", "bar" ], [ "kPa", "kPa" ] ])
    .map(([ v, l ]) => `<option value="${v}"${v === st.basis ? " selected" : ""}>${l}</option>`).join("");
  let html = `<div class="two-col basis-row"><div class="field"><label for="basisKind${idx}">Basis</label><select id="basisKind${idx}" onchange="onBasisPick(${idx},'kind')"><option value="p"${isConcB ? "" : " selected"}>Pressure</option><option value="c"${isConcB ? " selected" : ""}>Concentration</option></select></div>`
    + `<div class="field"><label for="basisUnit${idx}">Units</label><select id="basisUnit${idx}" onchange="onBasisPick(${idx},'unit')">${unitOpts}</select></div>`
    + `<div class="field"><label for="energyUnit${idx}">Energy</label><select id="energyUnit${idx}" onchange="setEnergyUnit(this.value)"><option value="J"${energyUnit === "J" ? " selected" : ""}>J/mol</option><option value="kJ"${energyUnit === "kJ" ? " selected" : ""}>kJ/mol</option></select></div></div>`
    + `<select id="basis${idx}" class="v5-orig" aria-hidden="true" tabindex="-1" onchange="onBasisChange(${idx})">${basisOptions}</select>`;
  html += '<div class="two-col">';
  const affFields = AFF_FIELDS[st.model] || [];
  schema.forEach((f, i) => {
    const v = st.params[f.key] !== undefined ? st.params[f.key] : f.default;
    const affMatch = affFields.find(af => af.key === f.key);
    const unit = affMatch ? affUnitLabel(st.basis, affMatch.n) : f.unit;
    const flabel = /\\Delta H/.test(f.label) ? relabelHeat(f.label, st.basis) : f.label;
    const isE = f.unit === "J/mol";
    const shown = isE ? (energyUnit === "kJ" ? "kJ/mol" : "J/mol") : unit === "mol/kg" ? "mol/kg = mmol/g" : unit;
    html += `<div class="field"><label for="p${idx}_${f.key}">${flabel} <span>[${shown}]</span></label><input type="number" id="p${idx}_${f.key}" value="${isE ? eShow(v) : v}"${isE ? ` data-escale="${eScale()}"` : ""} step="any" oninput="onParamInput(${idx})"></div>`;
  });
  html += "</div>";
  const brefPairs = affFields.map(af => {
    const i = schema.findIndex(f => f.key === af.key);
    const e = schema.slice(i + 1).find(f => f.unit === "J/mol");
    return i >= 0 && e ? [ af, e ] : null;
  }).filter(Boolean);
  if (brefPairs.length) {
    const texOf = k => ((schema.find(f => f.key === k) || {}).label || k).match(/\\\((.*?)\\\)/)?.[1] || k;
    const sym = (k, zero) => {
      const t = texOf(k);
      return zero ? t : t.replace(/_0$/, "").replace(/,0\}$/, "}");
    };
    const lab = f => `\\(${sym(f.key, false)}\\)`;
    const list = xs => xs.length < 3 ? xs.join(" and ") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1];
    const refList = list(brefPairs.map(([ af ]) => `\\(${sym(af.key, false)}\\)`));
    const has0 = brefPairs.every(([ af ]) => sym(af.key, true) !== sym(af.key, false));
    const preList = has0 ? list(brefPairs.map(([ af ]) => `\\(${sym(af.key, true)}\\)`))
      : brefPairs.length > 1 ? "their pre-exponential factors" : "the pre-exponential factor";
    const ui = brefUI(idx);
    const esc = v => String(v ?? "").replace(/"/g, "&quot;");
    html += `<details class="bref"${ui.open ? " open" : ""} ontoggle="brefKeep(${idx})"><summary>Have ${refList} at a reference temperature instead of ${preList}?</summary>
      <div class="tip">Many papers give the affinity at one temperature with a heat of adsorption. Enter it in the units above (${affUnitLabel(st.basis, 1)} for a single-site term); \\(b_0 = b(T_{ref})\\,e^{\\Delta E/RT_{ref}}\\) is filled in with the energy entered beside it (\\(\\Delta E\\) = \\(\\Delta H\\) or \\(\\Delta U\\), as labelled), so that \\(b(T) = b_0 e^{-\\Delta E/RT}\\).${brefPairs.some(([ af ]) => af.n !== 1) ? ` Here the affinity multiplies \\(P^n\\). If the paper writes \\((bP)^n\\), enter \\(b^n\\) and use \\(n\\Delta E\\) as the energy.` : ""}</div>
      <div class="two-col"><div class="field"><label for="brefT${idx}">\\(T_{ref}\\) <span>[°C]</span></label><input type="number" id="brefT${idx}" value="${esc(ui.T)}" step="any" oninput="brefKeep(${idx})"></div><span></span>
      ${brefPairs.map(([ af, e ]) => `<div class="field"><label for="bref${idx}_${af.key}">${lab(schema.find(f => f.key === af.key))} at \\(T_{ref}\\)${ui.done[af.key] ? ` <span class="bref-done">linked: \\(${sym(af.key, true)}\\) follows the energy, from \\(${sym(af.key, false)}\\) at ${ui.done[af.key].T} °C</span>` : ""}</label><div class="v5-ubox"><input type="number" id="bref${idx}_${af.key}" value="${esc(ui.v[af.key])}" step="any" placeholder="value at T_ref" oninput="brefKeep(${idx})"><button type="button" class="btn secondary" onclick="applyBref(${idx},'${af.key}','${e.key}')">Set \\(${sym(af.key, true)}\\)</button></div></div>`).join("")}</div>
    </details>`;
  }
  let hc = st.heatCfg || { mode: "auto" };


  // A case saved on DSL and reloaded onto a single-site model may keep an "auto" mode
  // it cannot supply; coerce to const here where the model is known.
  if (!heatModeAllowed(st.model, hc.mode)) {
    hc = { mode: "const", value: hc.value ?? -30000 };
    st.heatCfg = hc;
  }
  const allowBlend = BLEND_HEAT_MODELS.has(st.model);
  const isConst = hc.mode === "const", isLinQ = hc.mode === "linearQ", isIso = hc.mode === "isosteric";
  const H = heatSym(st.basis);
  const blendName = st.model === "DSBET" ? "From isotherm (Clausius-Clapeyron)" : `From isotherm (site-energy blend)`;
  const heatOpts = (allowBlend ? [ [ "auto", blendName ] ] : [])
    .concat(EXACT_HEAT_MODELS.has(st.model) ? [ [ "isosteric", "From isotherm (exact isosteric)" ] ] : [])
    .concat([ [ "linearQ", "Linear in q*" ], [ "const", "Constant" ] ])
    .map(([ v, l ]) => `<option value="${v}"${(v === "auto" ? !isConst && !isLinQ && !isIso : v === hc.mode) ? " selected" : ""}>${l}</option>`).join("");
  const blendNote = allowBlend
    ? (isIso
        ? `<div class="tip">Exact isosteric heat of this isotherm, \\(\\Delta H = RT^2(\\partial q/\\partial T)_P/[P(\\partial q/\\partial P)_T]\\), at this component's partial pressure \\(y_iP\\) in each cell: each site weighted by \\(q_{s,k}\\theta_k(1-\\theta_k)\\), so a nearly full site contributes little, and on a concentration basis \\(\\Delta ${H}_k - n_kRT\\) per site. It is the heat the isotherm itself implies; the blend above is the simpler occupancy average. Both are only as good as the site energies (the <b>How to use</b> tab compares them).</div>`
        : !isConst && !isLinQ
        ? (st.model === "DSBET"
            ? `<div class="tip">Taken from the isotherm by Clausius-Clapeyron, \\(\\Delta H = RT^2(\\partial q/\\partial T)_P/[P(\\partial q/\\partial P)_T]\\), so all four constants act - the multilayer terms \\(b_L\\) and \\(d_L\\) shape the heat as strongly as the monolayer ones once \\(b_LP\\) is appreciable. The result varies with pressure and loading. Correct only if the fitted constants carry real energy information.</div>`
            : `<div class="tip">Occupancy-weighted blend of the two site energies \\(\\Delta ${H}_b\\) and \\(\\Delta ${H}_d\\) entered above. Each site is weighted by its loading at this component's partial pressure \\(y_iP\\) in each cell (the <b>How to use</b> tab explains why). Correct only if those are calorimetric energies; parameters fitted to reproduce loading alone carry no heat information, so prefer Constant or Linear in \\(q^*\\) with a measured value.</div>`)
        : "")
    : `<div class="tip">${MODELS[st.model] ? MODELS[st.model].label : st.model} carries a single site energy, so there is no occupancy blend to form. Enter a constant, or a linear correlation in \\(q^*\\).</div>`;
  const basisNote = H === "U" && allowBlend && !isConst && !isLinQ && !isIso
    ? `<div class="tip">On a concentration basis the site energies above are internal energies \\(\\Delta U\\) that set \\(b(T)\\); this blend passes them to the energy balance unchanged. Enter a measured \\(\\Delta H\\) under Constant or Linear in \\(q^*\\) if the difference matters.</div>`
    : "";
  html += `<div class="separator"></div>
    <div class="field heat-field"><div class="subh" id="heatModeLabel${idx}">Heat of adsorption, \\(\\Delta H\\)</div>
      <div class="field"><label for="heatModeSel${idx}">Mode</label><select id="heatModeSel${idx}" onchange="setHeatMode(${idx},this.value)">${heatOpts}</select></div>
      <div id="heatConstField${idx}" class="field" style="display:${isConst ? "block" : "none"}">
        <label for="heatConstVal${idx}">\\(\\Delta H\\) <span>[${energyUnit === "kJ" ? "kJ/mol" : "J/mol"}]</span></label>
        <input type="number" id="heatConstVal${idx}" value="${eShow(hc.value ?? -30000)}" data-escale="${eScale()}" step="any" oninput="onHeatParamInput(${idx})">
        <div class="tip">A single fixed value, independent of loading. Negative for exothermic adsorption. Appropriate for a weakly adsorbed component whose heat of adsorption varies little with coverage over the run.</div>
      </div>
      <div id="heatLinQField${idx}" class="two-col" style="display:${isLinQ ? "grid" : "none"}">
        <div class="field"><label for="heatLinM${idx}">slope \\(m\\) <span>[${energyUnit === "kJ" ? "kJ/mol" : "J/mol"} per mol/kg]</span></label><input type="number" id="heatLinM${idx}" value="${eShow(hc.m ?? 0)}" data-escale="${eScale()}" step="any" oninput="onHeatParamInput(${idx})"></div>
        <div class="field"><label for="heatLinC${idx}">intercept \\(c\\) <span>[${energyUnit === "kJ" ? "kJ/mol" : "J/mol"}]</span></label><input type="number" id="heatLinC${idx}" value="${eShow(hc.c ?? -30000)}" data-escale="${eScale()}" step="any" oninput="onHeatParamInput(${idx})"></div>
      </div>
      ${isLinQ ? `<div class="heat-eq">\\(\\Delta H(q^*) = m\\,q^* + c\\)</div><div class="tip">Fitted to calorimetry or to multi-temperature isotherm data. Use it for a strongly adsorbed component whose heat of adsorption changes measurably as sites fill.</div>` : ""}
      ${blendNote}
      ${basisNote}
    </div>`;
  div.innerHTML = html;
  renderMath(div);
}

/**
 * Set a component's heat mode, seeding default values, mark preset Custom, re-render.
 *
 * Inputs:
 *   idx  : number - Component index 1 | 2
 *   mode : string - auto | const | linearQ
 * Outputs:
 *   void - updates compState[idx].heatCfg, #presetSel, re-renders fields
 */
function setHeatMode(idx, mode) {
  const st = compState[idx];
  if (!st.heatCfg) st.heatCfg = {};
  st.heatCfg.mode = mode;
  if (mode === "const" && st.heatCfg.value === undefined) st.heatCfg.value = -30000;
  if (mode === "linearQ" && st.heatCfg.m === undefined) {
    st.heatCfg.m = 0;
    st.heatCfg.c = -30000;
  }
  markPresetCustom();
  renderParamFields(idx);
}

/**
 * Read constant or linear-in-q* heat inputs into heatCfg; mark preset Custom.
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   void - updates compState[idx].heatCfg, sets #presetSel to custom
 */
function onHeatParamInput(idx) {
  const st = compState[idx], hc = st.heatCfg;
  if (hc.mode === "const") {
    const el = document.getElementById("heatConstVal" + idx);
    if (el) hc.value = eRead(el);
  }
  if (hc.mode === "linearQ") {
    const em = document.getElementById("heatLinM" + idx), ec = document.getElementById("heatLinC" + idx);
    if (em) hc.m = eRead(em);
    if (ec) hc.c = eRead(ec);
  }
  markPresetCustom();
}

/**
 * Apply a newly selected isotherm model: default params, bar basis, default heat mode.
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   void - resets compState[idx], re-renders, refreshes MTC/t_run previews
 */
// Values typed under a model this session, per component, so switching away and back keeps them.
// Cleared by a preset or a loaded case so stale values never come back over them.
const MODEL_MEMO = {};
function clearModelMemo() { Object.keys(MODEL_MEMO).forEach(k => delete MODEL_MEMO[k]); Object.keys(BREF_UI).forEach(k => delete BREF_UI[k]); }

function onModelChange(idx) {
  if (window.isoSource) window.isoSource["edited" + idx] = true;
  const model = document.getElementById("modelSel" + idx).value;
  const st = compState[idx];
  if (st.model && st.model !== model) MODEL_MEMO[idx + ":" + st.model] = JSON.parse(JSON.stringify({ params: st.params, basis: st.basis, heatCfg: st.heatCfg }));
  const memo = MODEL_MEMO[idx + ":" + model];
  st.model = model;
  if (memo) {
    Object.assign(st, JSON.parse(JSON.stringify(memo)));
    if (typeof showToast === "function") showToast(`Component ${idx}: your earlier ${MODELS[model].label} values are back`);
  } else {
    st.params = defaultParamsFor(model);
    st.basis = "bar";
    st.heatCfg = BLEND_HEAT_MODELS.has(model)
      ? { mode: "auto" }
      : { mode: "const", value: -30000 };
  }
  markPresetCustom();
  renderParamFields(idx);
  if (isothermMode === "competitive" && model !== "SSL" && model !== "DSL") {
    setIsothermMode("IAST", document.querySelector('#isothermModeTabs .mtc-tab[data-mode="IAST"]'));
    const msg = `Mixing rule set to IAST: extended Langmuir handles only Langmuir and Dual-Site Langmuir, and component ${idx} now uses ${MODELS[model].label}.`;
    if (typeof showToast === "function") showToast(msg);
    if (typeof log === "function") log(msg, "info");
  }
  updateMTCPreview();
  updateTrunSuggestionDebounced();
}

/**
 * Maps the Basis and Units dropdowns onto the hidden four-way basis select.
 *
 * Inputs:
 *   idx   : number - Component index 1 | 2
 *   which : string - "kind" (Pressure/Concentration changed) | "unit"
 * Outputs:
 *   void - sets #basis{idx} and runs onBasisChange
 */
function onBasisPick(idx, which) {
  const kind = document.getElementById("basisKind" + idx).value;
  let unit = document.getElementById("basisUnit" + idx).value;
  if (which === "kind") unit = kind === "c" ? "concM3" : "bar";
  const sel = document.getElementById("basis" + idx);
  sel.value = unit;
  onBasisChange(idx);
}

/**
 * Convert affinity prefactors to the new basis at the feed temperature;
 * warns in log when switching between pressure and conc (energy constants not converted).
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   void - updates compState[idx].params/basis, re-renders, logs
 */
function onBasisChange(idx) {
  const newBasis = document.getElementById("basis" + idx).value;
  const oldBasis = compState[idx].basis;
  if (newBasis !== oldBasis) {
    const T_ref = gv("T_Feed") + T_std;
    compState[idx].params = convertParamsBasis(compState[idx].model, compState[idx].params, oldBasis, newBasis, T_ref);
  }
  compState[idx].basis = newBasis;


  // Only affinity prefactors are converted; energy constants never are - each basis
  // has its own energy (dU conc, dH pressure) and the energy balance uses what was entered.
  const wasConc = oldBasis === "concM3" || oldBasis === "concL";
  const isConc = newBasis === "concM3" || newBasis === "concL";
  if (wasConc !== isConc && typeof log === "function") {
    log(`Component ${idx}: affinity basis ${oldBasis} to ${newBasis}. The prefactors were `
      + `converted. The energy constants are now read as `
      + `${isConc ? "internal energies, dU" : "enthalpies, dH"} - re-enter them on that basis.`, "warn");
  }
  markPresetCustom();
  renderParamFields(idx);
  updateMTCPreview();
  updateTrunSuggestionDebounced();
}

/**
 * Read all schema inputs of a component into compState; mark preset Custom.
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   void - updates compState[idx].params, debounced previews
 */
function onParamInput(idx) {
  if (window.isoSource) window.isoSource["edited" + idx] = true;
  const schema = MODELS[compState[idx].model].schema;
  schema.forEach(f => {
    const el = document.getElementById(`p${idx}_${f.key}`);
    if (el) compState[idx].params[f.key] = eRead(el);
  });
  brefRelink(idx);
  markPresetCustom();
  updateMTCPreviewDebounced();
  updateTrunSuggestionDebounced();
}


// Fields a preset owns; Custom clears exactly these. Column, feed and numerics are
// the user's experiment and never touched.
const PRESET_OWNED_FIELDS = [
  "rho_s", "Cp_s", "Cp_gas", "epsilon", "epsilon_p", "r_p", "tort", "mu",
  "k_z", "h_in", "h_out"
];


const CUSTOM_BLANK_MODEL = "SSL";

/**
 * Custom preset: restore PRESET_OWNED_FIELDS to HTML defaults, both isotherms to
 * blank SSL on bar basis, gas pair CO2/N2; column, feed and numerics untouched.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - resets compState, inputs, #citationBox; logs and toasts
 */
function resetToCustomBlank() {
  const restored = [];
  PRESET_OWNED_FIELDS.forEach(id => {
    const el = document.getElementById(id);
    // Neutral values come from each input's HTML defaultValue, the single source of truth.
    if (!el || el.defaultValue === undefined || el.defaultValue === "") return;
    if (el.value !== el.defaultValue) restored.push(id);
    el.value = el.defaultValue;
  });


  [ 1, 2 ].forEach(idx => {
    compState[idx] = {
      model: CUSTOM_BLANK_MODEL,
      basis: "bar",
      params: defaultParamsFor(CUSTOM_BLANK_MODEL),
      heatCfg: { mode: "auto" }
    };
    const sel = document.getElementById("modelSel" + idx);
    if (sel) sel.value = CUSTOM_BLANK_MODEL;
    renderParamFields(idx);
  });

  setGasPair("CO2", "N2");

  document.getElementById("citationBox").textContent =
    "Custom parameters - not tied to any published dataset. Every value a preset "
    + "controls (both isotherms and the adsorbent/thermal properties) has been reset "
    + "to a neutral starting point; enter your own below. Your column geometry, feed "
    + "conditions, grid and run time were left untouched.";

  updateFullerPreview();
  updateMTCPreview();
  updateThermalCheckDebounced();
  updateTrunSuggestionDebounced();

  if (typeof log === "function") {
    log("Switched to Custom - reset both isotherms to " + CUSTOM_BLANK_MODEL
      + " (bar basis, auto heat of adsorption), the gas pair to CO2/N2, and "
      + (restored.length ? restored.length : "no")
      + " adsorbent/thermal propert" + (restored.length === 1 ? "y" : "ies")
      + " to their defaults. Column geometry, feed conditions, N_grid and t_run "
      + "are unchanged.", "warn");
  }
  if (typeof showToast === "function") {
    showToast("Custom: isotherms and adsorbent properties reset to neutral defaults. "
      + "Column and feed kept.", "warn", 5200);
  }
}

/**
 * Preset citation text, with a warning appended when it has no matProps.
 *
 * Inputs:
 *   pr : object - PRESETS entry
 * Outputs:
 *   text : string - Citation for #citationBox
 */
function presetCitation(pr) {
  const gen = PRESET_MAT_KEYS.filter(k => !(pr.matProps && k in pr.matProps));
  const names = { rho_s: "rho_s", Cp_s: "Cp_s", Cp_gas: "Cp_gas", epsilon: "bed voidage", epsilon_p: "particle porosity",
                  r_p: "r_p", tort: "tortuosity", mu: "gas viscosity", k_z: "k_z", h_in: "h_in", h_out: "h_out" };
  if (!gen.length) return pr.citation;
  return pr.citation + (pr.matProps ? "" : " [No published physical or thermal properties for this material; this preset sets the isotherm only.]")
    + ` [Not given by the source, so set to the default 13X pellet values (Haghpanah et al. 2013, Table 3): ${gen.map(k => names[k]).join(", ")}. `
    + "Replace them with your own material's values where you have them.]";
}

/**
 * One visible line under the preset when it borrows values the source does not give (the full list sits in
 * the collapsed citation note, which Basic users rarely open).
 *
 * Inputs:
 *   pr : object - PRESETS entry
 * Outputs:
 *   void - fills or hides #presetBorrowed
 */
function presetBorrowedNote(pr) {
  let el = document.getElementById("presetBorrowed");
  const box = document.getElementById("citationBox");
  if (!el && box) {
    el = document.createElement("div");
    el.id = "presetBorrowed";
    el.className = "preset-borrowed";
    (box.closest(".field") || box.parentElement).appendChild(el);
  }
  if (!el) return;
  const gen = PRESET_MAT_KEYS.filter(k => !(pr && pr.matProps && k in pr.matProps));
  if (!pr || !gen.length || !pr.citation) { el.hidden = true; el.textContent = ""; return; }
  el.hidden = false;
  el.textContent = pr.matProps
    ? `The source gives the isotherms and some bed values; ${gen.length} of ${PRESET_MAT_KEYS.length} bed and heat values are 13X defaults (see the note).`
    : "The source gives the isotherms only: the bed, particle and heat-transfer values are 13X defaults, not this material's.";
}

/**
 * Marks the case as edited away from its preset: the selector reads Custom, and the borrowed-values note (still
 * true for the values that stayed) says which preset the case started from.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - sets #presetSel to custom, updates #presetBorrowed
 */
function markPresetCustom() {
  const sel = document.getElementById("presetSel");
  if (!sel) return;
  const was = sel.value;
  sel.value = "custom";
  const el = document.getElementById("presetBorrowed");
  if (!el || el.hidden || was === "custom" || typeof PRESETS === "undefined" || !PRESETS[was]) return;
  el.textContent = `Edited from the ${PRESETS[was].label.split(" - ")[0]} preset. ` + el.textContent;
}

/* Material inputs every preset sets: a value the preset does not give returns to the page default (13X pellet,
 * Haghpanah 2013 Table 3) instead of keeping whatever the previously selected preset left there. */
const PRESET_MAT_KEYS = [ "rho_s", "Cp_s", "Cp_gas", "epsilon", "epsilon_p", "r_p", "tort", "mu", "k_z", "h_in", "h_out" ];

/**
 * Load a preset: set its isotherm mode first, then models, params, heat config,
 * gas pair and material properties; "custom" delegates to resetToCustomBlank.
 *
 * Inputs:
 *   key : string - PRESETS key or "custom"
 * Outputs:
 *   void - updates compState, form inputs, #citationBox, previews
 */
function applyPreset(key) {
  clearModelMemo();
  if (key === "custom") {
    resetToCustomBlank();
    return;
  }
  const pr = PRESETS[key];


  // Set mixing rule BEFORE models: competitive narrows the dropdown to SSL/DSL and a
  // Toth value assigned to a <select> without that option silently fails.
  const presetMode = pr.isothermMode || "IAST";
  if (isothermMode !== presetMode) {
    setIsothermMode(presetMode, document.querySelector(`#isothermModeTabs .mtc-tab[data-mode="${presetMode}"]`));
  }
  compState[1] = {
    model: pr.modelA,
    basis: pr.basis,
    params: {
      ...pr.paramsA
    },
    heatCfg: pr.heatA ? {
      ...pr.heatA
    } : {
      mode: "auto"
    }
  };
  compState[2] = {
    model: pr.modelB,
    basis: pr.basis,
    params: {
      ...pr.paramsB
    },
    heatCfg: pr.heatB ? {
      ...pr.heatB
    } : {
      mode: "auto"
    }
  };
  document.getElementById("modelSel1").value = pr.modelA;
  document.getElementById("modelSel2").value = pr.modelB;
  renderParamFields(1);
  renderParamFields(2);
  setGasPair(pr.gasA, pr.gasB);
  // The isotherm parameters belong to these gases; a gas changed later keeps them (advisoryProblems warns).
  window.isoSource = { 1: pr.gasA, 2: pr.gasB, edited1: false, edited2: false, label: pr.label || "" };
  for (const id of PRESET_MAT_KEYS) {
    const el = document.getElementById(id);
    if (el) el.value = pr.matProps && id in pr.matProps ? pr.matProps[id] : el.defaultValue;
  }
  // Leaving a validation preset returns the operating point it set (column, wall, feed, run) to the page defaults.
  const resetTrun = !pr.operating && !!applyPreset.ownedOperating && applyPreset.ownedOperating.includes("t_run");
  if (!pr.operating && applyPreset.ownedOperating) {
    for (const id of applyPreset.ownedOperating) {
      const el = document.getElementById(id);
      if (el) el.value = el.defaultValue;
    }
  }
  applyPreset.ownedOperating = pr.operating ? Object.keys(pr.operating) : null;
  // Validation presets also carry the operating point and model options. Leaving one restores the defaults
  // it changed, so its adiabatic / constant-D_m / v0 settings do not leak into a material preset.
  if (pr.operating) {
    for (const [id, val] of Object.entries(pr.operating)) {
      const el = document.getElementById(id);
      if (el) el.value = val;
    }
  }
  const owns = !!pr.operating, prevOwned = applyPreset.ownedModes;
  if (owns || prevOwned) {
    if (typeof setFlowInputMode === "function") setFlowInputMode(pr.flowInputMode || "Q");
    if (typeof setThermalMode === "function") {
      const basicIso = !pr.thermalMode && isBasicUi() && window.thermalAuto !== false;
      setThermalMode(pr.thermalMode || (basicIso ? "isothermal" : "nonisothermal"));
      window.thermalAuto = basicIso ? true : undefined;
    }
    const ds = document.getElementById("dispModel");
    if (ds) { ds.value = pr.dispModel || "r76"; if (typeof onDispModelChange === "function") onDispModelChange(); }
    const ei = document.getElementById("chkErgunInertial");
    if (ei) ei.checked = pr.ergunInertial !== undefined ? pr.ergunInertial : true;
    if (typeof syncDpEquationTabs === "function") syncDpEquationTabs();
    // Haghpanah 2013 fixes the inlet velocity; a validation preset sets it, leaving one returns the default.
    if (typeof setInletBC === "function") setInletBC(pr.inletBC || "velocity");
  }
  if (pr.dm && pr.dm.value != null) document.getElementById("Dm_custom").value = pr.dm.value;
  if (typeof setDmMode === "function") setDmMode(pr.dm ? pr.dm.mode : "feed");
  applyPreset.ownedModes = owns;
  // Mass-transfer mode per preset; presets without one use macropore, molecular only.
  const mt = pr.mtc || { mode: "macropore", knudsen: false };
  document.getElementById("chkKnudsenSolo").checked = !!mt.knudsen;
  setMTCMode(mt.mode, document.querySelector(`#mtcModeTabs .mtc-tab[data-mode="${mt.mode}"]`));
  document.getElementById("citationBox").textContent = presetCitation(pr);
  presetBorrowedNote(pr);
  updateFullerPreview();
  updateMTCPreview();
  if (resetTrun) {
    const tr = document.getElementById("t_run");
    if (tr) tr.value = document.getElementById("simMode").value === "des" ? 600 : 12000;
    if (typeof updateTrunSuggestion === "function") {
      window.v5Tbt = NaN;
      updateTrunSuggestion();
      if (tr && isFinite(window.v5Tbt) && window.v5Tbt > 0) tr.value = Math.round(trunBand().def * window.v5Tbt);
    }
  }
  updateTrunSuggestionDebounced();
  if (typeof v5AlsoUsed === "function") v5AlsoUsed();
}

/**
 * Package a component's model and params with _basis attached for isotherm calls.
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   comp : object - {model, params:{...params, _basis}}
 */
function compParamsForCalc(idx) {
  const st = compState[idx];
  return {
    model: st.model,
    params: {
      ...st.params,
      _basis: st.basis
    }
  };
}
