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
function populateModelSelects() {
  const allowedModels = isothermMode === "competitive" ? [ "SSL", "DSL" ] : Object.keys(MODELS);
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
 *   mode  : string - Heat mode: auto | const | linearQ
 * Outputs:
 *   ok : boolean - Whether the model supports this heat mode
 */
function heatModeAllowed(model, mode) {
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
function renderParamFields(idx) {
  const st = compState[idx];
  const schema = MODELS[st.model].schema;
  const div = document.getElementById("paramFields" + idx);
  const basisOptions = [ "bar", "kPa", "concM3", "concL" ].map(b => `<option value="${b}" ${b === st.basis ? "selected" : ""}>${b}</option>`).join("");
  const isConcB = st.basis === "concM3" || st.basis === "concL";
  const unitOpts = (isConcB ? [ [ "concM3", "mol/m³" ], [ "concL", "mol/L" ] ] : [ [ "bar", "bar" ], [ "kPa", "kPa" ] ])
    .map(([ v, l ]) => `<option value="${v}"${v === st.basis ? " selected" : ""}>${l}</option>`).join("");
  let html = `<div class="two-col basis-row"><div class="field"><label for="basisKind${idx}">Basis</label><select id="basisKind${idx}" onchange="onBasisPick(${idx},'kind')"><option value="p"${isConcB ? "" : " selected"}>Pressure</option><option value="c"${isConcB ? " selected" : ""}>Concentration</option></select></div>`
    + `<div class="field"><label for="basisUnit${idx}">Units</label><select id="basisUnit${idx}" onchange="onBasisPick(${idx},'unit')">${unitOpts}</select></div></div>`
    + `<select id="basis${idx}" class="v5-orig" aria-hidden="true" tabindex="-1" onchange="onBasisChange(${idx})">${basisOptions}</select>`;
  html += '<div class="two-col">';
  const affFields = AFF_FIELDS[st.model] || [];
  schema.forEach((f, i) => {
    const v = st.params[f.key] !== undefined ? st.params[f.key] : f.default;
    const affMatch = affFields.find(af => af.key === f.key);
    const unit = affMatch ? affUnitLabel(st.basis, affMatch.n) : f.unit;
    const flabel = /\\Delta H/.test(f.label) ? relabelHeat(f.label, st.basis) : f.label;
    html += `<div class="field"><label for="p${idx}_${f.key}">${flabel} <span>[${unit}]</span></label><input type="number" id="p${idx}_${f.key}" value="${v}" step="any" oninput="onParamInput(${idx})"></div>`;
  });
  html += "</div>";
  let hc = st.heatCfg || { mode: "auto" };


  // A case saved on DSL and reloaded onto a single-site model may keep an "auto" mode
  // it cannot supply; coerce to const here where the model is known.
  if (!heatModeAllowed(st.model, hc.mode)) {
    hc = { mode: "const", value: hc.value ?? -30000 };
    st.heatCfg = hc;
  }
  const allowBlend = BLEND_HEAT_MODELS.has(st.model);
  const isConst = hc.mode === "const", isLinQ = hc.mode === "linearQ";
  const H = heatSym(st.basis);
  const blendName = st.model === "DSBET" ? "From isotherm (Clausius-Clapeyron)" : `From isotherm (site-energy blend)`;
  const heatOpts = (allowBlend ? [ [ "auto", blendName ] ] : []).concat([ [ "linearQ", "Linear in q*" ], [ "const", "Constant" ] ])
    .map(([ v, l ]) => `<option value="${v}"${(v === "auto" ? !isConst && !isLinQ : v === hc.mode) ? " selected" : ""}>${l}</option>`).join("");
  const blendNote = allowBlend
    ? (!isConst && !isLinQ
        ? (st.model === "DSBET"
            ? `<div class="tip">Taken from the isotherm by Clausius-Clapeyron, \\(\\Delta H = RT^2(\\partial q/\\partial T)_P/[P(\\partial q/\\partial P)_T]\\), so all four constants act - the multilayer terms \\(b_L\\) and \\(d_L\\) shape the heat as strongly as the monolayer ones once \\(b_LP\\) is appreciable. The result varies with pressure and loading. Correct only if the fitted constants carry real energy information.</div>`
            : `<div class="tip">Occupancy-weighted blend of the two site energies \\(\\Delta ${H}_b\\) and \\(\\Delta ${H}_d\\) entered above. Correct only if those are calorimetric energies; parameters fitted to reproduce loading alone carry no heat information, so prefer Constant or Linear in \\(q^*\\) with a measured value.</div>`)
        : "")
    : `<div class="tip">${MODELS[st.model] ? MODELS[st.model].label : st.model} carries a single site energy, so there is no occupancy blend to form. Enter a constant, or a linear correlation in \\(q^*\\).</div>`;
  const basisNote = H === "U" && allowBlend && !isConst && !isLinQ
    ? `<div class="tip">On a concentration basis the site energies above are internal energies \\(\\Delta U\\) that set \\(b(T)\\); this blend passes them to the energy balance unchanged. Enter a measured \\(\\Delta H\\) under Constant or Linear in \\(q^*\\) if the difference matters.</div>`
    : "";
  html += `<div class="separator"></div>
    <div class="field heat-field"><div class="subh" id="heatModeLabel${idx}">Heat of adsorption, \\(\\Delta H\\)</div>
      <div class="field"><label for="heatModeSel${idx}">Mode</label><select id="heatModeSel${idx}" onchange="setHeatMode(${idx},this.value)">${heatOpts}</select></div>
      <div id="heatConstField${idx}" class="field" style="display:${isConst ? "block" : "none"}">
        <label for="heatConstVal${idx}">\\(\\Delta H\\) <span>[J/mol]</span></label>
        <input type="number" id="heatConstVal${idx}" value="${hc.value ?? -30000}" step="100" oninput="onHeatParamInput(${idx})">
        <div class="tip">A single fixed value, independent of loading. Negative for exothermic adsorption. Appropriate for a weakly adsorbed component whose heat of adsorption varies little with coverage over the run.</div>
      </div>
      <div id="heatLinQField${idx}" class="two-col" style="display:${isLinQ ? "grid" : "none"}">
        <div class="field"><label for="heatLinM${idx}">slope \\(m\\) <span>[J/mol per mol/kg]</span></label><input type="number" id="heatLinM${idx}" value="${hc.m ?? 0}" step="10" oninput="onHeatParamInput(${idx})"></div>
        <div class="field"><label for="heatLinC${idx}">intercept \\(c\\) <span>[J/mol]</span></label><input type="number" id="heatLinC${idx}" value="${hc.c ?? -30000}" step="100" oninput="onHeatParamInput(${idx})"></div>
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
  document.getElementById("presetSel").value = "custom";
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
    if (el) hc.value = parseFloat(el.value);
  }
  if (hc.mode === "linearQ") {
    const em = document.getElementById("heatLinM" + idx), ec = document.getElementById("heatLinC" + idx);
    if (em) hc.m = parseFloat(em.value);
    if (ec) hc.c = parseFloat(ec.value);
  }
  document.getElementById("presetSel").value = "custom";
}

/**
 * Apply a newly selected isotherm model: default params, bar basis, default heat mode.
 *
 * Inputs:
 *   idx : number - Component index 1 | 2
 * Outputs:
 *   void - resets compState[idx], re-renders, refreshes MTC/t_run previews
 */
function onModelChange(idx) {
  const model = document.getElementById("modelSel" + idx).value;
  compState[idx].model = model;
  compState[idx].params = defaultParamsFor(model);
  compState[idx].basis = "bar";
  compState[idx].heatCfg = BLEND_HEAT_MODELS.has(model)
    ? { mode: "auto" }
    : { mode: "const", value: -30000 };
  document.getElementById("presetSel").value = "custom";
  renderParamFields(idx);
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
  document.getElementById("presetSel").value = "custom";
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
  const schema = MODELS[compState[idx].model].schema;
  schema.forEach(f => {
    const el = document.getElementById(`p${idx}_${f.key}`);
    if (el) compState[idx].params[f.key] = parseFloat(el.value);
  });
  document.getElementById("presetSel").value = "custom";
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
  return pr.citation + (pr.matProps ? "" : " [No published physical or thermal properties for this material; this preset sets the isotherm only. Verify rho_s, Cp_s and the particle properties against your own material.]");
}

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
  if (pr.matProps) {
    for (const [id, val] of Object.entries(pr.matProps)) {
      const el = document.getElementById(id);
      if (el) el.value = val;
    }
  }
  // Mass-transfer mode per preset; presets without one use macropore, molecular only.
  const mt = pr.mtc || { mode: "macropore", knudsen: false };
  document.getElementById("chkKnudsenSolo").checked = !!mt.knudsen;
  setMTCMode(mt.mode, document.querySelector(`#mtcModeTabs .mtc-tab[data-mode="${mt.mode}"]`));
  document.getElementById("citationBox").textContent = presetCitation(pr);
  updateFullerPreview();
  updateMTCPreview();
  updateTrunSuggestionDebounced();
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
