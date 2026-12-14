// Shared UI helpers: unit conversion for the feed flow and validation uploads, theme, tabs, flow and momentum
// switches, logging, and the experimental-validation metrics and mass balance.
/**
 * Reads an input's value by id as a float.
 *
 * Inputs:
 *   id : string - input element id
 * Outputs:
 *   value : number - parseFloat of the value (NaN if blank)
 */
function gv(id) {
  return parseFloat(document.getElementById(id).value);
}

// Standard units carry ref [T_C, P_atm]; 'actual' units are at column P, T;
// 'mol' units are molar flows. All convert to SLPM at 0 C, 1 atm.
const Q_UNITS = {
  SLPM:    { label: "SLPM",     lpm: 1,                 ref: [ 0, 1 ] },
  SCCM:    { label: "SCCM",     lpm: 1e-3,              ref: [ 0, 1 ] },
  NLPM:    { label: "NLPM",     lpm: 1,                 ref: [ 25, 1 ] },
  NmLmin:  { label: "NmL/min",  lpm: 1e-3,              ref: [ 25, 1 ] },
  SCFH:    { label: "SCFH",     lpm: 28.316846592 / 60, ref: [ 15.556, 1 ] },
  SCFM:    { label: "SCFM",     lpm: 28.316846592,      ref: [ 15.556, 1 ] },
  LPM:     { label: "LPM",      lpm: 1,                 actual: true },
  mLmin:   { label: "mL/min",   lpm: 1e-3,              actual: true },
  m3h:     { label: "m³/h",     lpm: 1000 / 60,         actual: true },
  mols:    { label: "mol/s",    mol: 1 },
  mmolmin: { label: "mmol/min", mol: 1e-3 / 60 }
};

/**
 * Returns the selected feed-flow unit key, defaulting to SLPM if unknown.
 *
 * Inputs:
 *   none
 * Outputs:
 *   key : string - Q_UNITS key
 */
function qUnitKey() {
  const k = document.getElementById("Q_unit")?.value;
  return Q_UNITS[k] ? k : "SLPM";
}

/**
 * Returns the display label for a Q_UNITS key (SLPM label if unknown).
 *
 * Inputs:
 *   k : string - Q_UNITS key
 * Outputs:
 *   label : string - unit label
 */
function qUnitLabel(k) {
  return (Q_UNITS[k] || Q_UNITS.SLPM).label;
}

/**
 * Converts a flow in any Q_UNITS unit to SLPM (0 C, 1 atm): molar via ideal gas,
 * actual via column P, T, standard via the unit's reference T and P.
 *
 * Inputs:
 *   val      : number - flow in unit key
 *   key      : string - Q_UNITS key
 *   T_K      : number - column temperature, K
 *   P_Pa     : number - column pressure, Pa
 *   Tref_C   : number - reference temperature, C
 *   Pref_atm : number - reference pressure, atm
 * Outputs:
 *   Q_SLPM : number - flow in SLPM
 */
function toSLPM(val, key, T_K, P_Pa, Tref_C, Pref_atm) {
  const u = Q_UNITS[key] || Q_UNITS.SLPM;
  if (u.mol) return val * u.mol * R_gas * T_std / P_std * 1e3 * 60;
  const L = val * u.lpm;
  if (u.actual) return L * (P_Pa / P_std) * (T_std / T_K);
  return L * Pref_atm * (T_std / (Tref_C + T_std));
}

/**
 * Converts the #Q_Feed input to SLPM; T and P default to feed conditions.
 *
 * Inputs:
 *   T_K  : number - temperature, K (optional)
 *   P_Pa : number - pressure, Pa (optional)
 * Outputs:
 *   Q_SLPM : number - feed flow in SLPM
 */
function feedQ_SLPM(T_K, P_Pa) {
  if (T_K === undefined) T_K = gv("T_Feed") + T_std;
  if (P_Pa === undefined) P_Pa = gv("P_Feed") * 1e5;
  return toSLPM(gv("Q_Feed"), qUnitKey(), T_K, P_Pa, gv("Q_Tref"), gv("Q_Pref"));
}

/**
 * On flow-unit change, loads the unit's default reference T/P and refreshes previews.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - sets #Q_Tref/#Q_Pref, syncs unit UI, triggers debounced previews
 */
function onQUnitChange() {
  const u = Q_UNITS[qUnitKey()];
  if (u.ref) {
    document.getElementById("Q_Tref").value = u.ref[0];
    document.getElementById("Q_Pref").value = u.ref[1];
  }
  syncQUnitUI();
  updateMTCPreviewDebounced();
  updateThermalCheckDebounced();
  updateTrunSuggestionDebounced();
  updateDispPreviewDebounced();
  onExpUnitChangeDebounced();
}

const Q_UNIT_ALIAS = { "l/min": "LPM", "sl/min": "SLPM", "nl/min": "NLPM", "ml/min": "mLmin", "cm3/min": "mLmin", "ccm": "mLmin",
  "nml/min": "NmLmin", "ncm3/min": "NmLmin", "scm3/min": "SCCM", "m3/h": "m3h", "m3/hr": "m3h", "mol/s": "mols", "mmol/min": "mmolmin" };

/**
 * Normalises a unit string: lowercase, strips 'deg', spaces, dots, degree signs, ^3.
 *
 * Inputs:
 *   s : string - raw unit text
 * Outputs:
 *   norm : string - normalised unit tag
 */
function unitNorm(s) {
  return String(s).toLowerCase().replace(/deg(rees?)?/g, "").replace(/[\s.°º]/g, "").replace("³", "3");
}

/**
 * Extracts a unit from a CSV header ([..], (..) or last _/space token) and maps it
 * to a temperature unit (C/K/F) or a Q_UNITS key.
 *
 * Inputs:
 *   h    : string - CSV column header
 *   kind : string - 'T' for temperature, else flow
 * Outputs:
 *   unit : string|null - 'C'|'K'|'F' or Q_UNITS key, null if unknown
 */
function unitFromHeader(h, kind) {
  const str = String(h || "");
  const m = str.match(/[\[(]([^\])]+)[\])]/);
  const tag = unitNorm(m ? m[1] : str.split(/[_\s]/).pop());
  if (!tag) return null;
  if (kind === "T") return ({ c: "C", celsius: "C", k: "K", kelvin: "K", f: "F", fahrenheit: "F" })[tag] || null;
  if (Q_UNIT_ALIAS[tag]) return Q_UNIT_ALIAS[tag];
  const hit = Object.keys(Q_UNITS).find(k => k.toLowerCase() === tag || unitNorm(Q_UNITS[k].label) === tag);
  return hit || null;
}

/**
 * Converts a temperature from K or F to C (C passes through).
 *
 * Inputs:
 *   v : number - temperature value
 *   k : string - 'C', 'K' or 'F'
 * Outputs:
 *   T_C : number - temperature, C
 */
function toCelsius(v, k) {
  return k === "K" ? v - T_std : k === "F" ? (v - 32) * 5 / 9 : v;
}

/**
 * Fills #expQUnit with all Q_UNITS options once.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - adds <option>s to #expQUnit
 */
function populateExpUnitSelect() {
  const sel = document.getElementById("expQUnit");
  if (!sel || sel.options.length > 1) return;
  Object.entries(Q_UNITS).forEach(([k, u]) => sel.add(new Option(u.label, k)));
}

/**
 * Converts uploaded experimental q_out to SLPM and T columns to C using header
 * units first, then the selected units.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - sets expData.q, qUnit, qRef and each Tcols[].values/unit
 */
function applyExpUnits() {
  if (typeof expData === "undefined" || !expData || !expData.qRaw) return;
  const sel = document.getElementById("expQUnit").value;
  const qKey = expData.qHeaderUnit || (sel === "feed" || !Q_UNITS[sel] ? qUnitKey() : sel);
  const u = Q_UNITS[qKey];
  const ref = qKey === qUnitKey() ? [ gv("Q_Tref"), gv("Q_Pref") ] : (u.ref || [ 0, 1 ]);
  const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5;
  expData.qUnit = qKey;
  expData.qRef = u.ref ? ref : null;
  expData.q = expData.qRaw.map(v => v === null || !isFinite(v) ? v : toSLPM(v, qKey, T, P, ref[0], ref[1]));
  const tSel = document.getElementById("expTUnit").value;
  expData.Tcols.forEach(c => {
    c.unit = c.headerUnit || tSel;
    c.values = c.raw.map(v => v === null || !isFinite(v) ? v : toCelsius(v, c.unit));
  });
}

/**
 * Builds a summary of the units assumed for experimental q_out and T columns.
 *
 * Inputs:
 *   none
 * Outputs:
 *   note : string - '; '-joined unit descriptions, empty if no data
 */
function expUnitsNote() {
  if (!expData) return "";
  const parts = [];
  if (expData.hasQ) {
    const u = Q_UNITS[expData.qUnit];
    parts.push(`q_out ${u.label}${expData.qRef ? ` @ ${expData.qRef[0]} °C, ${expData.qRef[1]} atm` : ""}${expData.qHeaderUnit ? " (header)" : ""}${expData.qUnit === "SLPM" ? "" : " → SLPM"}`);
  }
  expData.Tcols.forEach(c => parts.push(`${c.header} ${c.unit === "C" ? "°C" : c.unit === "K" ? "K" : "°F"}${c.headerUnit ? " (header)" : ""}${c.unit === "C" ? "" : " → °C"}`));
  return parts.join("; ");
}

/**
 * Re-applies experimental unit conversion and redraws charts.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates expData, #expUnitsNote, re-renders charts
 */
function onExpUnitChange() {
  if (typeof expData === "undefined" || !expData) return;
  applyExpUnits();
  const n = document.getElementById("expUnitsNote");
  if (n) n.textContent = "Units: " + expUnitsNote();
  if (simData) renderCharts(simData);
}

const onExpUnitChangeDebounced = debounce(onExpUnitChange, 300);

/**
 * On reference T/P edit, refreshes the conversion tip and all dependent previews.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #qConvTip, triggers debounced previews
 */
function onQRefInput() {
  updateQConv();
  onExpUnitChangeDebounced();
  updateMTCPreviewDebounced();
  updateThermalCheckDebounced();
  updateTrunSuggestionDebounced();
  updateDispPreviewDebounced();
}

/**
 * Updates unit tag, 'same as feed' option text and reference-row visibility.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #qUnitTag, #expQUnit option, #qRefRow, #qConvTip
 */
function syncQUnitUI() {
  const qMode = document.getElementById("flowInputMode").value !== "v0";
  const u = Q_UNITS[qUnitKey()];
  document.getElementById("qUnitTag").textContent = `[${u.label}]`;
  const fo = document.querySelector('#expQUnit option[value="feed"]');
  if (fo) fo.textContent = `Same as Q_feed (${u.label})`;
  document.getElementById("qRefRow").style.display = qMode && u.ref ? "grid" : "none";
  updateQConv();
}

/**
 * Shows the feed flow converted to SLPM, its basis, and the resulting interstitial v0.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #qConvTip
 */
function updateQConv() {
  const el = document.getElementById("qConvTip");
  if (!el) return;
  const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5;
  const key = qUnitKey(), u = Q_UNITS[key];
  const qMode = document.getElementById("flowInputMode").value !== "v0";
  const Q = qMode ? feedQ_SLPM(T, P) : NaN;
  const v0 = currentV0(T, P);
  if (!isFinite(v0) || (qMode && !isFinite(Q))) { el.textContent = ""; return; }
  const basis = !qMode ? "" : u.mol ? "molar" : u.actual ? `actual at ${(T - T_std).toFixed(1)} °C, ${(P / 1e5).toFixed(3)} bar` : `ref ${gv("Q_Tref")} °C, ${gv("Q_Pref")} atm`;
  el.innerHTML = qMode
    ? `${key === "SLPM" ? "" : `= <b>${Q.toPrecision(5)}</b> SLPM (0 °C, 1 atm), `}${basis}. Interstitial <b>v<sub>0</sub> = ${v0.toPrecision(4)}</b> m/s`
    : `interstitial velocity at feed T, P: \\(v_0 = Q_{actual}/(\\pi r_{in}^2\\varepsilon)\\)`;
  if (!qMode) renderMath(el);
}

const Y_FEED_MAX = 1 - 1e-4;

/**
 * Returns feed mole fraction y_Feed capped at 1 - 1e-4.
 *
 * Inputs:
 *   none
 * Outputs:
 *   y : number - effective feed mole fraction of comp 1
 */
function yFeedEff() {
  return Math.min(gv("y_Feed"), Y_FEED_MAX);
}

/**
 * Returns interstitial velocity v0 = Q_actual / (pi r_in^2 eps), m/s, or the direct
 * v0 input when flow mode is 'v0'.
 *
 * Inputs:
 *   T_Feed_K  : number - feed temperature, K
 *   P_Feed_Pa : number - feed pressure, Pa
 * Outputs:
 *   v0 : number - interstitial velocity, m/s
 */
function currentV0(T_Feed_K, P_Feed_Pa) {
  const r_in = gv("r_in"), eps = gv("epsilon");
  if (document.getElementById("flowInputMode").value === "v0") return gv("v0_input");
  const Q_Feed = feedQ_SLPM(T_Feed_K, P_Feed_Pa);
  // SLPM -> actual m^3/s at column P, T (ideal gas), then v0 = Q / (pi r_in^2 eps).
  const Q_act = Q_Feed * (P_std / P_Feed_Pa) * (T_Feed_K / T_std) * 1e-3 / 60;
  return Q_act / (Math.PI * r_in * r_in * eps);
}


/**
 * Returns the active theme from <html data-theme>.
 *
 * Inputs:
 *   none
 * Outputs:
 *   theme : string - 'light' or 'dark'
 */
function currentThemeName() {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

/**
 * Sets <html data-theme>, updates toggle label/title, optionally persists, and
 * repaints canvas charts if a result is loaded.
 *
 * Inputs:
 *   t       : string - 'light' or anything else for dark
 *   persist : boolean - save to localStorage bt_theme
 * Outputs:
 *   void - updates theme attribute, toggle UI, charts
 */
function applyTheme(t, persist) {
  const theme = t === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", theme);
  const label = document.getElementById("themeToggleLabel");
  if (label) label.textContent = theme === "light" ? "Light" : "Dark";
  const btn = document.getElementById("themeToggle");
  if (btn) btn.title = theme === "light"
    ? "Light theme - click for dark"
    : "Dark theme - click for light";
  if (persist) {
    try { localStorage.setItem("bt_theme", theme); } catch (e) {}
  }
  // Theme is a CSS-token attribute on <html>; canvas charts are the only thing
  // needing an explicit redraw.
  if (typeof simData !== "undefined" && simData) requestAnimationFrame(repaintCharts);
}

const PALETTES = [ "slate", "monograph", "process", "crisp", "original", "greengold", "access" ];

/**
 * Sets the colour palette (data-palette on <html>), syncs the picker, and
 * repaints any drawn charts. Data and results are untouched.
 *
 * Inputs:
 *   p       : string  - one of PALETTES; anything else falls back to "original"
 *             (Ink and Indigo, the default)
 *   persist : boolean - store the choice in localStorage
 * Outputs:
 *   void
 */
function applyPalette(p, persist) {
  const pal = PALETTES.includes(p) ? p : "original";
  document.documentElement.setAttribute("data-palette", pal);
  const sel = document.getElementById("paletteSel");
  if (sel && sel.value !== pal) sel.value = pal;
  if (persist) {
    try { localStorage.setItem("bt_palette", pal); } catch (e) {}
  }
  if (typeof simData !== "undefined" && simData) requestAnimationFrame(repaintCharts);
}

document.addEventListener("DOMContentLoaded", () => {
  syncThermalModeTabs();
  applyPalette(document.documentElement.getAttribute("data-palette"), false);
});

/**
 * Switches between light and dark theme and persists the choice.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - applies and stores the other theme
 */
function toggleTheme() {
  applyTheme(currentThemeName() === "light" ? "dark" : "light", true);
}

/**
 * Applies the current theme and follows OS colour-scheme changes unless a theme
 * was saved by the user.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - applies theme, adds prefers-color-scheme listener
 */
function initTheme() {
  applyTheme(currentThemeName(), false);
  if (!window.matchMedia) return;
  const mq = window.matchMedia("(prefers-color-scheme: light)");
  const follow = e => {
    let saved = null;
    try { saved = localStorage.getItem("bt_theme"); } catch (err) {}
    if (saved === "light" || saved === "dark") return;
    applyTheme(e.matches ? "light" : "dark", false);
  };
  if (mq.addEventListener) mq.addEventListener("change", follow);
  else if (mq.addListener) mq.addListener(follow);
}

/**
 * Collapses/expands the sidebar and repaints charts after the transition.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - toggles .sidebar-collapsed on #appGrid
 */
function toggleSidebar() {
  document.getElementById("appGrid").classList.toggle("sidebar-collapsed");
  setTimeout(repaintCharts, 220);
}

/**
 * Toggles a collapsible sidebar section open/closed.
 *
 * Inputs:
 *   hdr : HTMLElement - section header element
 * Outputs:
 *   void - toggles .open on body and arrow
 */
function toggleSection(hdr) {
  const body = hdr.nextElementSibling, arrow = hdr.querySelector(".section-arrow");
  const open = body.classList.toggle("open");
  arrow.classList.toggle("open", open);
}

/**
 * Activates a main tab, shows its area and runs its render hook.
 *
 * Inputs:
 *   name : string - tab key, e.g. 'charts', 'logs'
 *   el   : HTMLElement - clicked tab element
 * Outputs:
 *   void - toggles area visibility, renders tab content
 */
function showTab(name, el) {
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  el.classList.add("active");
  document.getElementById("chartsArea").style.display = name === "charts" ? "block" : "none";
  document.getElementById("resultsArea").style.display = name === "results" ? "block" : "none";
  document.getElementById("expValidationArea").style.display = name === "expvalidation" ? "block" : "none";
  document.getElementById("paramsArea").style.display = name === "params" ? "block" : "none";
  document.getElementById("dataArea").style.display = name === "data" ? "block" : "none";
  document.getElementById("reportlibArea").style.display = name === "reportlib" ? "block" : "none";
  document.getElementById("logsArea").style.display = name === "logs" ? "block" : "none";
  document.getElementById("howtoArea").style.display = name === "howto" ? "block" : "none";
  if (name === "charts" && simData) requestAnimationFrame(repaintCharts);
  if (name === "expvalidation") renderExpValidationTab();
  if (name === "reportlib") { renderLibrary(); if (typeof sessionRender === "function") sessionRender(); }
  if (name === "logs") renderLogsTab();
  if (name === "howto") renderMath(document.getElementById("howtoArea"));
}

/**
 * Switches adsorption/desorption UI: tip, t_run label and t_run (trunBand().def x the equilibrium breakthrough time,
 * 5x adsorption / 10x desorption; 600/12000 s when that cannot be computed).
 *
 * Inputs:
 *   none
 *   keepTrun : boolean - true to leave #t_run as it is (case load)
 * Outputs:
 *   void - updates #desModeTip, #tRunLabel, #t_run, t_run suggestion
 */
function onModeChange(keepTrun) {
  keepTrun = keepTrun === true;
  const mode = document.getElementById("simMode").value;
  document.getElementById("desModeTip").style.display = mode === "des" ? "block" : "none";
  document.getElementById("tRunLabel").innerHTML = mode === "des" ? "\\(t_{run}\\) - desorption <span>[s]</span>" : "\\(t_{run}\\) - adsorption <span>[s]</span>";
  renderMath(document.getElementById("tRunLabel"));
  if (!keepTrun) document.getElementById("t_run").value = mode === "des" ? 600 : 12000;
  // start from the suggested 5x the equilibrium breakthrough time when the inputs allow it, so a mode switch
  // never leaves a run that ends before the front arrives (or before the bed clears)
  if (typeof updateTrunSuggestion === "function") {
    window.v5Tbt = NaN;
    updateTrunSuggestion();
    if (!keepTrun && isFinite(window.v5Tbt) && window.v5Tbt > 0) document.getElementById("t_run").value = Math.round(trunBand().def * window.v5Tbt);
  }
  updateTrunSuggestionDebounced();
}

/**
 * Sets the flow input mode and applies it.
 *
 * Inputs:
 *   mode : string - 'Q' or 'v0'
 * Outputs:
 *   void - sets #flowInputMode, calls onFlowInputModeChange
 */
function setFlowInputMode(mode) {
  document.getElementById("flowInputMode").value = mode;
  onFlowInputModeChange();
}

/**
 * Shows the Q or v0 field per mode, syncs tabs and refreshes previews.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - toggles #qFeedField/#v0Field, tab state, previews
 */
function onFlowInputModeChange() {
  const mode = document.getElementById("flowInputMode").value;
  document.getElementById("qFeedField").style.display = mode === "Q" ? "block" : "none";
  document.getElementById("v0Field").style.display = mode === "v0" ? "block" : "none";
  document.querySelectorAll("#flowModeTabs .mtc-tab").forEach(t => t.classList.toggle("active", t.dataset.flow === mode));
  syncQUnitUI();
  updateMTCPreviewDebounced();
  updateThermalCheckDebounced();
  updateTrunSuggestionDebounced();
}

/**
 * Selects Ergun (with inertial term) or Darcy pressure-drop equation.
 *
 * Inputs:
 *   eq : string - 'ergun' or 'darcy'
 * Outputs:
 *   void - sets #chkErgunInertial, syncs tabs
 */
function setDpEquation(eq) {
  document.getElementById("chkErgunInertial").checked = eq === "ergun";
  syncDpEquationTabs();
}

const THERMAL_MODE_LIST = [ "nonisothermal", "insulated", "adiabatic", "isothermal" ];

// Inputs each heat-transfer mode does not use (bt_engine THERMAL_MODES). Insulated keeps T_ambient: it is the
// wall's starting temperature. These fields are dimmed and skipped by the input checks, never cleared.
const THERMAL_UNUSED = {
  nonisothermal: [],
  insulated: [ "h_out" ],
  adiabatic: [ "h_in", "h_out", "T_ambient", "rho_w", "Cp_w", "k_w" ],
  isothermal: [ "h_in", "h_out", "T_ambient", "rho_w", "Cp_w", "k_w", "Cp_s", "Cp_gas", "k_z" ]
};

const THERMAL_TIPS = {
  nonisothermal: "Full model: the bed exchanges heat with the column wall (\\(h_{in}\\)), the wall with the surroundings (\\(h_{out}\\)) and, through its ends, with the fittings at \\(T_{amb}\\). Use it for a real laboratory column.",
  insulated: "No heat reaches the surroundings: the outer-wall term is off and the wall ends are closed. The bed still heats the wall, which stores that heat, so the peak depends on the wall's mass. \\(T_{amb}\\) is only the wall's starting temperature. Use it for a lagged column.",
  adiabatic: "No heat leaves the bed at all and the wall is not modelled: the textbook adiabatic limit (Ruthven, ch. 9). It gives the highest temperature peak and the earliest breakthrough for exothermic adsorption.",
  isothermal: "The bed is held at \\(T_{feed}\\): no energy balance, and the pressure balance drops its thermal term. Heats of adsorption, heat capacities and wall inputs are not used. The lower limit of the thermal effect, and the case equilibrium theory describes."
};

/**
 * Sets the heat-transfer mode (#thermalMode) and refreshes its tabs, note and the inputs it does not use.
 *
 * Inputs:
 *   mode : string - one of THERMAL_MODE_LIST; anything else falls back to "nonisothermal"
 * Outputs:
 *   void
 */
function setThermalMode(mode, user) {
  if (user) window.thermalAuto = false;
  document.getElementById("thermalMode").value = THERMAL_MODE_LIST.includes(mode) ? mode : "nonisothermal";
  syncThermalModeTabs();
  if (typeof updateThermalCheckDebounced === "function") updateThermalCheckDebounced();
}

/**
 * Highlights the tab matching #thermalMode, writes its note and dims the inputs that mode does not use.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
/**
 * Basic starts isothermal (no heat-transfer data needed) unless the user or a case chose a mode;
 * leaving Basic restores the preset's own mode if Basic had set it.
 *
 * Inputs:
 *   basic : boolean - entering Basic (true) or Advanced (false)
 * Outputs:
 *   void
 */
function basicThermalDefault(basic) {
  const el = document.getElementById("thermalMode");
  if (!el) return;
  const pr = typeof PRESETS !== "undefined" ? PRESETS[(document.getElementById("presetSel") || {}).value] : null;
  const own = (pr && pr.thermalMode) || "nonisothermal";
  if (basic && window.thermalAuto !== false && !(pr && pr.thermalMode) && el.value !== "isothermal") {
    setThermalMode("isothermal"); window.thermalAuto = true;
  } else if (!basic && window.thermalAuto === true && el.value === "isothermal") {
    setThermalMode(own); window.thermalAuto = undefined;
  }
}

function syncThermalModeTabs() {
  const el = document.getElementById("thermalMode");
  if (!el) return;
  const mode = THERMAL_MODE_LIST.includes(el.value) ? el.value : "nonisothermal";
  el.value = mode;
  document.querySelectorAll("#thermalModeTabs .mtc-tab").forEach(t => {
    t.classList.toggle("active", t.dataset.thermal === mode);
    t.setAttribute("aria-checked", String(t.dataset.thermal === mode));
  });
  const tip = document.getElementById("thermalModeTip");
  if (tip) {
    tip.innerHTML = THERMAL_TIPS[mode];
    if (typeof renderMath === "function") renderMath(tip);
  }
  const unused = THERMAL_UNUSED[mode];
  Object.values(THERMAL_UNUSED).flat().forEach(id => {
    const f = document.getElementById(id)?.closest(".field");
    if (!f) return;
    const off = unused.includes(id);
    f.classList.toggle("v5-off", off);
    f.title = off ? "Not used in this thermal mode" : "";
  });
  const rc = document.getElementById("rcCard");
  if (rc) rc.classList.toggle("v5-off", mode === "adiabatic" || mode === "isothermal");
  if (typeof v5AlsoUsed === "function") v5AlsoUsed();
}

const DM_MODE_LIST = [ "feed", "custom", "local" ];
const DM_LABELS = { local: "Fuller, local T and P", feed: "Fuller at feed T and P (constant)", custom: "Constant (user value)" };
const DM_TIPS = {
  local: "Fuller evaluated in every cell at its own \\(T\\) and \\(P\\), each time step. Follows the heat and pressure waves.",
  feed: "Fuller evaluated once at feed \\(T\\) and \\(P\\) and held along the bed. Matches models that state a constant \\(D_m\\) at feed conditions.",
  custom: "Your \\(D_m\\), held constant along the bed - e.g. a value stated in a paper you are reproducing. Feeds the film and macropore coefficients and \\(D_L\\)."
};

/**
 * Selects the molecular-diffusivity mode and refreshes the previews that use D_m.
 *
 * Inputs:
 *   mode : string - DM_MODE_LIST entry (anything else falls back to "feed")
 * Outputs:
 *   void
 */
function setDmMode(mode) {
  document.getElementById("dmMode").value = DM_MODE_LIST.includes(mode) ? mode : "feed";
  syncDmModeTabs();
  const dmc = document.getElementById("Dm_custom");
  if (mode === "custom" && dmc && !(parseFloat(dmc.value) > 0) && typeof feedDm === "function") {
    dmc.value = fullerFeedDm().toExponential(3);
  }
  onDmCustomInput();
}

/**
 * Refreshes everything downstream of D_m after the mode or the constant changes.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function onDmCustomInput() {
  if (typeof updateFullerPreview === "function") updateFullerPreview();
  if (typeof updateDispPreviewDebounced === "function") updateDispPreviewDebounced();
  if (typeof v5Checks === "function") setTimeout(v5Checks, 0);
}

/**
 * Highlights the tab matching #dmMode, writes its note and shows the constant field in 'custom'.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function syncDmModeTabs() {
  const el = document.getElementById("dmMode");
  if (!el) return;
  const mode = DM_MODE_LIST.includes(el.value) ? el.value : "feed";
  el.value = mode;
  document.querySelectorAll("#dmModeTabs .mtc-tab").forEach(t => {
    t.classList.toggle("active", t.dataset.dm === mode);
    t.setAttribute("aria-checked", String(t.dataset.dm === mode));
  });
  const f = document.getElementById("dmCustomField");
  if (f) f.style.display = mode === "custom" ? "" : "none";
  const tip = document.getElementById("dmModeTip");
  if (tip) {
    tip.innerHTML = DM_TIPS[mode];
    if (typeof renderMath === "function") renderMath(tip);
  }
}

/**
 * Display name of a molecular-diffusivity mode, with the constant when one was used.
 *
 * Inputs:
 *   m   : string|undefined - DM_MODE_LIST entry (undefined = a run from before the modes existed)
 *   val : number|null - Dm_custom for 'custom'
 * Outputs:
 *   label : string
 */
function dmModeLabel(m, val) {
  const k = m || "local";
  if (k === "custom" && Number.isFinite(val)) return `Constant, ${Number(val).toExponential(3)} m²/s`;
  return DM_LABELS[k] || String(m);
}

const THERMAL_LABELS = { nonisothermal: "Non-isothermal (bed, wall, ambient)", insulated: "Insulated column", adiabatic: "Ideal adiabatic", isothermal: "Isothermal at T_feed" };

/**
 * Display name of a heat-transfer mode.
 *
 * Inputs:
 *   m : string|undefined - THERMAL_MODE_LIST entry (undefined = a run from before the modes existed)
 * Outputs:
 *   label : string
 */
function thermalModeLabel(m) {
  return THERMAL_LABELS[m || "nonisothermal"] || String(m);
}

/**
 * True when the selected heat-transfer mode uses input `id` (see THERMAL_UNUSED).
 *
 * Inputs:
 *   id : string - input element id
 * Outputs:
 *   used : boolean
 */
function thermalUses(id) {
  const mode = document.getElementById("thermalMode")?.value || "nonisothermal";
  return !(THERMAL_UNUSED[mode] || []).includes(id);
}

/**
 * Highlights the pressure-drop tab matching #chkErgunInertial.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - toggles .active on #dpEqTabs tabs
 */
function syncDpEquationTabs() {
  const eq = document.getElementById("chkErgunInertial").checked ? "ergun" : "darcy";
  document.querySelectorAll("#dpEqTabs .mtc-tab").forEach(t => t.classList.toggle("active", t.dataset.dpeq === eq));
}


/**
 * Exports a chart's datasets as CSV on the union of x values (blank if missing).
 *
 * Inputs:
 *   id : string - chartSpecs key
 * Outputs:
 *   void - downloads <id>.csv
 */
function downloadChartCSV(id) {
  const c = chartSpecs[id];
  if (!c) return;
  const labels = c.data.datasets.map(d => d.label);
  const xSet = new Set;
  c.data.datasets.forEach(d => d.data.forEach(p => xSet.add(p.x)));
  const xs = Array.from(xSet).sort((a, b) => a - b);
  const rows = xs.map(x => [ x, ...c.data.datasets.map(d => {
    const pt = d.data.find(p => p.x === x);
    return pt ? pt.y : "";
  }) ].join(","));
  const csv = [ [ c.xLabel || "x", ...labels ].join(","), ...rows ].join("\n");
  const blob = new Blob([ csv ], {
    type: "text/csv"
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = id + ".csv";
  a.click();
}

let logHistory = [];

/**
 * Escapes & < > " ' for safe HTML insertion.
 *
 * Inputs:
 *   s : any - value to escape
 * Outputs:
 *   escaped : string - HTML-safe string
 */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[c]));
}

/**
 * Appends a timestamped entry to logHistory and shows it in the status bar.
 *
 * Inputs:
 *   msg : string - log message
 *   cls : string - 'err'|'warn'|'ok'|'info'|'' style class
 * Outputs:
 *   void - updates #lastLogMsg, re-renders logs tab if visible
 */
function log(msg, cls = "") {
  const entry = {
    t: new Date,
    msg,
    cls
  };
  logHistory.push(entry);
  const lastMsg = document.getElementById("lastLogMsg");
  if (lastMsg) {
    lastMsg.textContent = msg;
    lastMsg.style.color = cls === "err" ? "var(--red)" : cls === "warn" ? "var(--orange)" : cls === "ok" ? "var(--green)" : cls === "info" ? "var(--accent)" : "var(--faint)";
  }
  const logsTab = document.getElementById("logsArea");
  if (logsTab && logsTab.style.display !== "none") renderLogsTab();
}

/**
 * Linearly interpolates a simulated series onto experimental times (binary search),
 * clamping to end values outside the simulated range.
 *
 * Inputs:
 *   simT : number[] [n] - simulation times, ascending
 *   simY : number[] [n] - simulation values
 *   expT : number[] [m] - experimental times
 * Outputs:
 *   y : number[] [m] - interpolated values
 */
function interpSim(simT, simY, expT) {
  const n = simT.length;
  return expT.map(t => {
    if (t <= simT[0]) return simY[0];
    if (t >= simT[n - 1]) return simY[n - 1];
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) {
      const mid = lo + hi >> 1;
      if (simT[mid] <= t) lo = mid; else hi = mid;
    }
    const frac = (t - simT[lo]) / (simT[hi] - simT[lo]);
    return simY[lo] + frac * (simY[hi] - simY[lo]);
  });
}

/**
 * Computes RMSE, MAE and R^2 over finite (exp, sim) pairs.
 *
 * Inputs:
 *   expVals : number[] [m] - experimental values (null allowed)
 *   simVals : number[] [m] - simulated values at same times
 * Outputs:
 *   metrics : object|null - {rmse, mae, r2 (null if no variance), n}; null if <2 pairs
 */
function fitMetrics(expVals, simVals) {
  const pairs = expVals.map((v, i) => [ v, simVals[i] ]).filter(p => p[0] !== null && isFinite(p[0]) && isFinite(p[1]));
  if (pairs.length < 2) return null;
  const n = pairs.length;
  const meanExp = pairs.reduce((s, p) => s + p[0], 0) / n;
  let sse = 0, sae = 0, ssTot = 0;
  for (const [e, s] of pairs) {
    const d = s - e;
    sse += d * d;
    sae += Math.abs(d);
    ssTot += (e - meanExp) ** 2;
  }
  const rmse = Math.sqrt(sse / n), mae = sae / n;
  const r2 = ssTot > 1e-15 ? 1 - sse / ssTot : null;
  return {
    rmse,
    mae,
    r2,
    n
  };
}

/**
 * Computes fit metrics of simulation vs experiment for y1, temperature probes,
 * normalised molar flow F1,out/F1,feed and outlet velocity where data exist.
 *
 * Inputs:
 *   expData : object - parsed experimental data
 *   out     : object - simulation output series
 *   meta    : object - run metadata
 * Outputs:
 *   rows : [string,object][] - [quantity label, fitMetrics result] pairs
 */
function computeExpValidationRows(expData, out, meta) {
  const rows = [];
  {
    const simYInterp = interpSim(out.time, out.y1out, expData.t);
    const m = fitMetrics(expData.y, simYInterp);
    if (m) rows.push([ "Composition \\(y_1\\) [-]", m ]);
  }
  if (expData.hasT && out.T25) {
    const simProbes = [ out.T25, out.T50, out.T75, out.Tcustom ];
    expData.Tcols.forEach((col, i) => {
      if (i >= simProbes.length || !simProbes[i]) return;
      const simTInterp = interpSim(out.time, simProbes[i], expData.t);
      const m = fitMetrics(col.values, simTInterp);
      if (m) rows.push([ `Temperature (${col.header}) [°C]`, m ]);
    });
  }
  if (expData.hasQ && expData.hasY && meta.Q_Feed && out.vout) {
    const expF = expFRatio(expData, meta);
    const simFInterp = interpSim(out.time, computeFRatio(out, meta), expData.t);
    const m = fitMetrics(expF, simFInterp);
    if (m) rows.push([ "Normalised molar flow \\(F_{1,out}/F_{1,feed}\\) [-]", m ]);
  }
  if (expData.hasQ && meta.Q_Feed && out.vout) {
    const expV = expData.q.map(q => q !== null ? q / meta.Q_Feed * meta.v0 : null);
    const simVInterp = interpSim(out.time, out.vout, expData.t);
    const m = fitMetrics(expV, simVInterp);
    if (m) rows.push([ "Velocity [m/s] (from q_out)", m ]);
  }
  return rows;
}


let expMB = { tBlank: 0, rhoSk: null };

/**
 * Stores a user-entered mass-balance input (tBlank or rhoSk) and re-renders.
 *
 * Inputs:
 *   field : string - 'tBlank' or 'rhoSk'
 *   el    : HTMLInputElement - input holding the value
 * Outputs:
 *   void - updates expMB, re-renders validation tab
 */
function expMBSet(field, el) {
  const v = parseFloat(el.value);
  expMB[field] = isFinite(v) ? v : (field === "tBlank" ? 0 : null);
  renderExpValidationTab();
}


/**
 * Estimates skeletal density rho_sk = rho_s / (1 - eps_p), kg/m^3.
 *
 * Inputs:
 *   none
 * Outputs:
 *   rhoSk : number - skeletal density, kg/m^3, NaN if invalid
 */
function defaultRhoSk() {
  const rho = gv("rho_s"), epsP = gv("epsilon_p");
  if (!isFinite(rho) || !isFinite(epsP) || epsP >= 1) return NaN;
  // rho_s here is PARTICLE density; skeletal excludes particle pores, so
  // rho_sk = rho_s/(1-eps_p). Editable since He pycnometry measures it directly.
  return rho / (1 - epsP);
}


/**
 * Trapezoid integral of f over t, skipping non-finite segments; holds f[0]
 * back to t = 0 when the record starts later.
 *
 * Inputs:
 *   t : number[] [n] - sample times, s
 *   f : number[] [n] - integrand values
 * Outputs:
 *   area : number - integral, NaN if n < 2
 */
function trapz(t, f) {
  if (!t || t.length < 2) return NaN;
  // If record does not start at t=0, first sample is held back to origin;
  // matters on adsorption where integrand is 1 until the front arrives.
  let a = t[0] > 0 ? f[0] * t[0] : 0;
  for (let i = 1; i < t.length; i++) {
    if (!isFinite(f[i]) || !isFinite(f[i - 1])) continue;
    a += 0.5 * (f[i] + f[i - 1]) * (t[i] - t[i - 1]);
  }
  return a;
}

/**
 * Reduces the uploaded breakthrough trace to equilibrium loading q* for comp 1
 * (Wilkins et al. 2022): q* = y_in n_dot/m_ads (t_comp - t_blank + t_pync).
 *
 * Inputs:
 *   none
 * Outputs:
 *   result : object - q*, t_comp, t_pync, m_ads, notes; or {error} or {insufficient}
 */
function computeExpMassBalance() {
  const mode = document.getElementById("simMode").value;
  const isAds = mode !== "des";
  const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5;
  const yIn = yFeedEff();
  const rIn = gv("r_in"), L = gv("L_column"), eps = gv("epsilon"), rhoS = gv("rho_s");
  const notes = [];


  const v0 = currentV0(T, P);
  const area = Math.PI * rIn * rIn;
  // Inlet flow as actual volumetric flow at column P, T so (P y/RT) Q is exactly
  // the inlet molar flow regardless of how the feed was specified.
  const Qin = v0 * area * eps;
  const nDotTotal = P * Qin / (R_gas * T);
  const mAds = rhoS * (1 - eps) * area * L;
  const rhoSk = (expMB.rhoSk !== null && isFinite(expMB.rhoSk)) ? expMB.rhoSk : defaultRhoSk();

  if (![ T, P, yIn, Qin, mAds, rhoSk ].every(v => isFinite(v) && v > 0)) {
    return { error: "Feed, geometry and adsorbent inputs must all be positive and finite." };
  }

  const tPync = mAds / (rhoSk * Qin);
  const tBlank = isFinite(expMB.tBlank) ? expMB.tBlank : 0;


  const t = expData.t, y = expData.y;
  const QinSLPM = nDotTotal * SLPM_PER_MOL_PER_S;


  // Q(t) is required, never assumed constant: effluent flow drops through the
  // front, so holding Q at inlet biases q* low. No flow column -> no result.
  if (!expData.hasQ) {
    return { insufficient: true,
             reason: "no outlet-flow column in the uploaded file" };
  }
  const qRatio = expData.q.map(v => v / QinSLPM);
  const usable = t.map((_, i) => isFinite(qRatio[i]) && isFinite(y[i]));
  const nBad = usable.filter(v => !v).length;
  if (nBad > 0.02 * t.length) {
    return { insufficient: true,
             reason: `${nBad} of ${t.length} rows have no readable outlet flow or mole fraction` };
  }
  if (nBad > 0) {
    notes.push({ kind: "warn", text: `${nBad} row${nBad === 1 ? "" : "s"} had no readable outlet flow or `
      + "mole fraction and were left out of the integral, which is under the 2% rejection threshold. "
      + "The trapezoid rule spans each gap linearly, so consecutive missing rows bias the result." });
  }

  // In adsorption the outlet settles at the feed; a settled plateau away from y_feed or
  // Q_feed means the Inputs describe a different experiment.
  if (isAds) {
    const n = t.length, k0 = Math.max(0, Math.floor(n * 0.95));
    const med = a => { const f = a.filter(isFinite).sort((p, q) => p - q); return f.length ? f[f.length >> 1] : NaN; };
    const yEnd = med(y.slice(k0)), qEnd = med(expData.q.slice(k0));
    const k1 = Math.max(0, Math.floor(n * 0.9));
    const ySpan = Math.max(...y.slice(k1).filter(isFinite)) - Math.min(...y.slice(k1).filter(isFinite));
    const settled = isFinite(ySpan) && ySpan < 0.03 * yIn;
    const yOff = isFinite(yEnd) && (yEnd > 1.05 * yIn || (settled && yEnd < 0.95 * yIn));
    const qOff = isFinite(qEnd) && settled && Math.abs(qEnd / QinSLPM - 1) > 0.10;
    if (yOff || qOff) {
      return { insufficient: true, mismatch: true,
               reason: `the file ends at \\(y_{out}\\) = ${yEnd.toFixed(4)} and \\(Q_{out}\\) = ${qEnd.toFixed(3)} SLPM, `
                 + `but the Inputs set \\(y_{feed}\\) = ${yIn.toFixed(4)} and \\(Q_{feed}\\) = ${QinSLPM.toFixed(3)} SLPM` };
    }
  }

  const integrand = t.map((_, i) => {
    const r = qRatio[i] * y[i] / yIn;
    return isAds ? 1 - r : r;
  });
  const tComp = trapz(t, integrand);


  // Integral runs to t_inf; integrand still > 0.02 at last sample means the run
  // was cut short and q* is truncated low.
  const tail = Math.abs(integrand[integrand.length - 1]);
  if (tail > 0.02) {
    notes.push({ kind: "warn", text: `The integrand is still <b>${tail.toFixed(3)}</b> at the last sample `
      + `(\\(t = ${t[t.length - 1].toFixed(0)}\\) s), so the record ends before the column reached `
      + `${isAds ? "saturation" : "a fully cleared state"}. The integral is truncated and \\(q^{\\ast}\\) `
      + "is therefore an underestimate - extend the experiment until the effluent returns to the feed value." });
  }
  if (!tBlank) {
    notes.push({ kind: "warn", text: "Blank time is zero. The blank run removes the dead volume of the tubing, "
      + "fittings and detector, which on a short column can be a large fraction of the total retention time. "
      + "Until you enter a measured blank, \\(q^{\\ast}\\) below is an upper bound, not a result." });
  }

  const qStar = (yIn * nDotTotal / mAds) * (tComp - tBlank + tPync);

  return { isAds, mode, T, P, yIn, Qin, QinSLPM, nDotTotal, mAds, rhoSk, rhoSkAuto: defaultRhoSk(),
           tPync, tBlank, tComp, qStar, notes, tail };
}

/**
 * Renders the experimental mass-balance card: t_blank/rho_sk inputs, result,
 * caveat notes, table and comparison against the selected mixing rule (IAST as reference).
 *
 * Inputs:
 *   none
 * Outputs:
 *   html : string - card HTML
 */
function expMassBalanceHtml() {
  const r = computeExpMassBalance();
  if (!isFinite(r.rhoSkAuto)) r.rhoSkAuto = defaultRhoSk();
  const inputs = `
    <div class="mb-card" style="margin-bottom:16px">
      <div class="mb-card-head"><span class="mb-kicker">Equilibrium loading from the measured mass balance</span></div>
      <div class="mb-question">What loading does this experiment itself imply?</div>
      <div class="mb-how">Closes <b>input &minus; output = accumulation</b> over the run to get \\(q^{\\ast}\\)
        straight from the effluent trace, independent of the simulation and of any isotherm fit
        (Wilkins, Sawada &amp; Rajendran, <i>Ind. Eng. Chem. Res.</i> <b>61</b>, 7032&ndash;7051, 2022).
        Two numbers are not in the CSV and have to come from you.</div>
      <div class="two-col" style="max-width:560px;margin-bottom:6px">
        <div class="field">
          <label for="expTBlank">\\(\\bar{t}_{blank}\\) <span>[s]</span></label>
          <input type="number" id="expTBlank" step="any" min="0" value="${isFinite(expMB.tBlank) ? expMB.tBlank : 0}"
                 oninput="expMBSet('tBlank', this)">
        </div>
        <div class="field">
          <label for="expRhoSk">\\(\\rho_{sk}\\) skeletal <span>[kg/m³]</span></label>
          <input type="number" id="expRhoSk" step="any" min="0"
                 value="${(expMB.rhoSk !== null && isFinite(expMB.rhoSk)) ? expMB.rhoSk : (isFinite(r.rhoSkAuto) ? r.rhoSkAuto.toFixed(1) : "")}"
                 oninput="expMBSet('rhoSk', this)">
        </div>
      </div>
      <div class="tip" style="margin-bottom:0">\\(\\bar{t}_{blank}\\) is the same integral measured on a blank
        column and cannot be recovered from this file - run the blank and enter it here.
        \\(\\rho_{sk}\\) is pre-filled as \\(\\rho_s/(1-\\varepsilon_p)\\) =
        ${isFinite(r.rhoSkAuto) ? r.rhoSkAuto.toFixed(1) : "-"} kg/m³ from the inputs; overwrite it with your
        helium-pycnometry value if you have one.</div>
    </div>`;

  const isAdsMode = document.getElementById("simMode").value !== "des";
  const eqAds = "q^{\\ast}_{i,ads} = \\dfrac{P\\,y_{i,in}}{RT}\\dfrac{Q_{in}}{m_{ads}}"
    + "\\left[\\,\\bar{t}_{comp,ads} - \\bar{t}_{blank,ads} + \\bar{t}_{pync}\\,\\right]";
  const eqDes = "q^{\\ast}_{i,des} = \\dfrac{P\\,y_{i,init}}{RT}\\dfrac{Q_{init}}{m_{ads}}"
    + "\\left[\\,\\bar{t}_{comp,des} - \\bar{t}_{blank,des} + \\bar{t}_{pync}\\,\\right]";
  const eqComp = isAdsMode
    ? "\\bar{t}_{comp,ads} = \\int_0^{t_\\infty}\\left(1 - \\dfrac{Q(t)\\,y_i(t)}{Q_{in}\\,y_{i,in}}\\right)dt"
    : "\\bar{t}_{comp,des} = \\int_0^{t_\\infty}\\left(\\dfrac{Q(t)\\,y_i(t)}{Q_{init}\\,y_{i,init}}\\right)dt";
  const formulas = `<div class="mb-formula">$$${isAdsMode ? eqAds : eqDes}$$</div><div class="mb-formula">$$${eqComp}$$</div>`;

  if (r.insufficient && r.mismatch) {
    return inputs + `<div class="mb-card">
      <div class="mb-card-head"><span class="mb-kicker">Not computed: file and inputs describe different feeds</span></div>
      <div class="mb-question">No equilibrium loading from this file</div>
      ${formulas}
      <div class="mb-how"><b>The mass balance was not evaluated: ${r.reason}.</b><br><br>
        In adsorption the effluent ends at the feed, so a settled plateau away from \\(y_{feed}\\) or
        \\(Q_{feed}\\) means the Inputs belong to another experiment, and \\(\\bar{t}_{comp}\\) would be
        referenced to the wrong inlet. Set \\(y_{feed}\\), \\(Q_{feed}\\), \\(T_{feed}\\) and \\(P_{feed}\\) on the
        Inputs to the values of this run; the result updates here.</div>
    </div>`;
  }
  if (r.insufficient) {
    return inputs + `<div class="mb-card">
      <div class="mb-card-head"><span class="mb-kicker">Not computed: insufficient data</span></div>
      <div class="mb-question">No equilibrium loading from this file</div>
      ${formulas}
      <div class="mb-how"><b>The mass balance was not evaluated: ${r.reason}.</b><br><br>
        \\(\\bar{t}_{comp}\\) integrates \\(Q(t)\\,y_i(t)\\), so the measured effluent flow is part of the
        measurement. The effluent flow falls measurably across the front of anything strongly adsorbed,
        so holding \\(Q\\) at the inlet value biases \\(q^{\\ast}\\) low by an amount that depends on the
        quantity being measured. No figure is reported on that basis.<br><br>
        Add a <b>q_out</b> column in SLPM alongside <b>y_out</b> and re-upload. The template on this tab
        has both.</div>
    </div>`;
  }
  if (r.error) {
    return inputs + `<div class="mb-card"><div class="mb-how" style="color:var(--red)">${r.error}</div></div>`;
  }

  const rows = [
    [ "Mode", r.isAds ? "Adsorption" : "Desorption", "-" ],
    [ "\\(\\bar{t}_{comp}\\) - composite retention time, integrated from your trace", r.tComp.toFixed(2), "s", 1 ],
    [ "\\(\\bar{t}_{blank}\\) - blank column, entered above", r.tBlank.toFixed(2), "s" ],
    [ "\\(\\bar{t}_{pync}\\) - pycnometric correction, \\(m_{ads}/(\\rho_{sk}Q_{in})\\)", r.tPync.toFixed(2), "s" ],
    [ "Net retention, \\(\\bar{t}_{comp}-\\bar{t}_{blank}+\\bar{t}_{pync}\\)", (r.tComp - r.tBlank + r.tPync).toFixed(2), "s", 1 ],
    [ "\\(m_{ads}\\) - adsorbent in the column, \\(\\rho_s(1-\\varepsilon)\\pi r_{in}^2 L\\)", r.mAds.toFixed(5), "kg" ],
    [ "\\(\\rho_{sk}\\) - skeletal density used", r.rhoSk.toFixed(1), "kg/m³" ],
    [ "\\(Q_{in}\\) - inlet flow at column \\(P,T\\)", r.Qin.toExponential(4), "m³/s" ],
    [ "\\(Q_{in}\\) - same flow, standard basis", r.QinSLPM.toFixed(4), "SLPM" ],
    [ `Inlet molar flow of component 1, \\(P y_{i,${r.isAds ? "in" : "init"}}Q/RT\\)`, (r.yIn * r.nDotTotal).toExponential(4), "mol/s" ]
  ];


  let compare = "";
  try {
    const comps = [ compParamsForCalc(1), compParamsForCalc(2) ];
    const mix = mixtureSolve(comps, [ r.yIn, 1 - r.yIn ], r.P / 1e5, r.T);
    const qMix = mix.qAds[0];
    const dev = Math.abs(r.qStar - qMix) * 100 / Math.max(Math.abs(qMix), 1e-12);
    const cls = dev < 5 ? "ok" : dev < 15 ? "warn" : "bad";
    const verdict = dev < 5 ? "ISOTHERM AGREES" : dev < 15 ? "MODERATE GAP" : "ISOTHERM DISAGREES";
    let extra = "";
    if (mix.rule !== "IAST") {
      try {
        const qI = iastSolve(comps, [ r.yIn, 1 - r.yIn ], r.P / 1e5, r.T).qAds[0];
        extra = `<br>For reference, IAST on the same pure-component isotherms gives <b>${qI.toFixed(4)}</b> mol/kg
          (${(Math.abs(r.qStar - qI) * 100 / Math.max(Math.abs(qI), 1e-12)).toFixed(1)}% from the measurement).`;
      } catch (e) {}
    }
    compare = `<div class="mb-read"><b>Measured against the ${mix.rule} mixing rule this run uses.</b>
      It predicts \\(q_1^{\\ast}\\) = <b>${qMix.toFixed(4)}</b> mol/kg at ${(r.T - T_std).toFixed(1)} °C,
      ${(r.P / 1e5).toFixed(3)} bar, \\(y_1\\) = ${r.yIn}. This experiment implies
      <b>${r.qStar.toFixed(4)}</b> mol/kg, a difference of <b>${dev.toFixed(1)}%</b>
      <span class="mb-verdict ${cls}" style="margin-left:6px">${verdict}</span>${extra}<br><br>
      The predicted value comes only from the fitted isotherm parameters, the measured value only from the
      recorded flows and compositions. Neither depends on the column model or the solver, so a
      gap here means the isotherm does not describe this adsorbent at this condition. A longer run will
      not close it.</div>`;
  } catch (e) {
    compare = `<div class="mb-read">The mixture isotherm could not be evaluated at these conditions
      (${escapeHtml(e.message)}), so no comparison is shown.</div>`;
  }

  const noteHtml = r.notes.map(n =>
    `<div class="tip" style="border-left:2px solid var(--orange);padding-left:10px;margin-bottom:8px">${n.text}</div>`).join("");

  return inputs + `
    <div class="mb-card">
      <div class="mb-card-head"><span class="mb-kicker">Result: ${r.isAds ? "adsorption" : "desorption"}, component 1</span></div>
      <div class="mb-question">Measured equilibrium loading</div>
      ${formulas}
      <div class="mb-headline-row">
        <span class="mb-headline">${r.qStar.toFixed(4)}<span class="mb-unit">mol/kg</span></span>
        <span class="tip" style="margin:0">\\(q^{\\ast}_{1,${r.isAds ? "ads" : "des"}}\\) from the mass balance</span>
      </div>
      ${noteHtml}
      ${mbTableHtml(rows)}
      ${compare}
    </div>`;
}


/**
 * Renders the experimental mass balance as plain report HTML with a comparison against the selected mixing rule.
 *
 * Inputs:
 *   none
 * Outputs:
 *   html : string - report section HTML, empty if no y data
 */
function expMassBalanceReportHtml() {
  if (!expData || !expData.hasY) return "";
  const r = computeExpMassBalance();
  if (r.insufficient) {
    return `<h3>Equilibrium loading from the measured mass balance</h3>
      <p class="pnote"><b>Not computed - ${r.reason}.</b> The composite retention time integrates
      \\(Q(t)y_i(t)\\), so without the measured outlet flow there is no mass balance to report. Holding
      \\(Q\\) constant at the inlet value biases \\(q^{\\ast}\\) low, so no figure is reported on that
      basis.</p>`;
  }
  if (r.error) return `<p class="pnote">Mass balance not evaluated: ${r.error}</p>`;
  const eq = r.isAds
    ? "q^{\\ast}_{i,ads} = \\dfrac{P\\,y_{i,in}}{RT}\\dfrac{Q_{in}}{m_{ads}}\\left[\\,\\bar{t}_{comp,ads} - \\bar{t}_{blank,ads} + \\bar{t}_{pync}\\,\\right]"
    : "q^{\\ast}_{i,des} = \\dfrac{P\\,y_{i,init}}{RT}\\dfrac{Q_{init}}{m_{ads}}\\left[\\,\\bar{t}_{comp,des} - \\bar{t}_{blank,des} + \\bar{t}_{pync}\\,\\right]";
  const rows = [
    [ "\\(\\bar{t}_{comp}\\), integrated from the measured effluent trace", r.tComp.toFixed(2), "s" ],
    [ "\\(\\bar{t}_{blank}\\), measured on the blank column (user-supplied)", r.tBlank.toFixed(2), "s" ],
    [ "\\(\\bar{t}_{pync}\\), pycnometric correction \\(m_{ads}/(\\rho_{sk}Q_{in})\\)", r.tPync.toFixed(2), "s" ],
    [ "\\(m_{ads}\\)", r.mAds.toFixed(5), "kg" ],
    [ "\\(\\rho_{sk}\\)", r.rhoSk.toFixed(1), "kg/m³" ],
    [ "\\(Q_{in}\\) at column \\(P,T\\)", r.Qin.toExponential(4), "m³/s" ],
    [ `<b>\\(q^{\\ast}_{1,${r.isAds ? "ads" : "des"}}\\) from the mass balance</b>`, `<b>${r.qStar.toFixed(4)}</b>`, "mol/kg" ]
  ];
  const caveats = r.notes.length
    ? `<p class="pnote"><b>Caveats carried by this number:</b> ${r.notes.map(n => n.text).join(" ")}</p>` : "";
  let vs = "";
  try {
    const mix = mixtureSolve([ compParamsForCalc(1), compParamsForCalc(2) ],
                             [ r.yIn, 1 - r.yIn ], r.P / 1e5, r.T);
    const qIast = mix.qAds[0];
    const dev = Math.abs(r.qStar - qIast) * 100 / Math.max(Math.abs(qIast), 1e-12);
    vs = `<p class="pnote">The ${mix.rule} mixing rule on the fitted pure-component isotherms predicts \\(q_1^{\\ast}\\) =
      ${qIast.toFixed(4)} mol/kg at the same \\(P\\), \\(T\\) and feed composition, a difference of
      <b>${dev.toFixed(1)}%</b>. The mass-balance value uses no isotherm at all, so this difference is a
      measure of the isotherm fit rather than of the column model or the numerics.</p>`;
  } catch (e) {}
  return `<h3>Equilibrium loading from the measured mass balance</h3>
    <p class="pnote">Closing input &minus; output = accumulation over the run gives \\(q^{\\ast}\\) directly from
      the measured flows and compositions, independent of the isotherm and of the simulation
      (Wilkins, Sawada &amp; Rajendran 2022).</p>
    <div class="eqbox">$$${eq}$$</div>
    <div class="eqbox">$$${r.isAds ? "\\bar{t}_{comp,ads} = \\int_0^{t_\\infty}\\left(1 - \\dfrac{Q(t)\\,y_i(t)}{Q_{in}\\,y_{i,in}}\\right)dt" : "\\bar{t}_{comp,des} = \\int_0^{t_\\infty}\\left(\\dfrac{Q(t)\\,y_i(t)}{Q_{init}\\,y_{i,init}}\\right)dt"}$$</div>
    ${caveats}
    <table class="rt"><tr><th>Quantity</th><th>Value</th><th>Unit</th></tr>
    ${rows.map(x => `<tr><td>${x[0]}</td><td>${x[1]}</td><td>${x[2]}</td></tr>`).join("")}</table>
    ${vs}`;
}

/**
 * Renders the validation tab: mass balance always, plus fit metrics once a
 * simulation exists.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #expValidationContent, renders math
 */
function renderExpValidationTab() {
  const el = document.getElementById("expValidationContent");
  if (!expData || !expData.hasY) {
    el.innerHTML = '<p style="color:var(--muted);padding:20px">No experimental data with a y_out column loaded - upload a validation file with the button above to see fit metrics here.</p>';
    return;
  }
  if (!simData) {


    el.innerHTML = `<div style="padding:20px;max-width:900px">${expMassBalanceHtml()}
      <p style="color:var(--muted);margin-top:16px">Fit metrics (RMSE / MAE / R&sup2;) appear here once a simulation has been run to compare against.</p></div>`;
    renderMath(el);
    return;
  }
  const out = simData.out, meta = simData.meta;
  const rows = computeExpValidationRows(expData, out, meta);
  el.innerHTML = `\n    <div style="padding:20px;max-width:900px">\n      ${expMassBalanceHtml()}\n      <h3 style="margin-top:28px">Fit quality: "${escapeHtml(expData.fileName)}" vs. this simulation</h3>\n      <p style="font-size:13px;color:var(--muted)">RMSE and MAE are in the same units as the quantity itself (smaller = closer fit). R² of 1.0 is a perfect fit; 0 means the simulation explains no more of the experimental variation than its own mean would. Visual overlay is on the Charts tab.</p>\n      <table class="rt">\n        <tr><th>Quantity</th><th>RMSE</th><th>MAE</th><th>R²</th><th>N points</th></tr>\n        ${rows.map(([label, m]) => `<tr><td>${label}</td><td>${m.rmse.toFixed(4)}</td><td>${m.mae.toFixed(4)}</td><td>${m.r2 !== null ? m.r2.toFixed(4) : " - "}</td><td>${m.n}</td></tr>`).join("")}\n      </table>\n      ${rows.length === 0 ? '<p style="color:var(--red)">No overlapping, finite data points found between the simulation and the uploaded file - check that time ranges actually overlap.</p>' : ""}\n    </div>`;
  renderMath(el);
}

/**
 * Renders logHistory in the logs tab and refreshes the server log if enabled.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #logsFullList, scrolls to bottom
 */
function renderLogsTab() {
  const el = document.getElementById("logsFullList");
  if (!el) return;
  if (advancedLogsOn()) refreshServerLog();
  if (logHistory.length === 0) {
    el.innerHTML = '<div class="tip">No log entries yet - run a simulation to see solver progress here.</div>';
    return;
  }
  const basic = document.body.classList.contains("ui-basic") && !document.getElementById("chkLogAll")?.checked;
  const rows = basic ? logHistory.filter(basicLogKeep) : logHistory;
  const title = document.getElementById("logsTitle"), note = document.getElementById("logsNote");
  if (title) title.textContent = basic ? "RUN LOG" : "FULL SOLVER LOG";
  if (note) note.textContent = basic
    ? "What each run did: the input check, the run, its length, the result and any warning. Tick \"show every solver message\" for the full list of parameters and solver details."
    : "Every message the solver has posted this session, with timestamps - the status bar only shows the most recent one at a glance.";
  el.innerHTML = rows.map(e => `<div class="logline ${e.cls}"><span class="logtime">${e.t.toLocaleTimeString()}</span>${escapeHtml(basic ? basicLogText(e.msg) : e.msg)}</div>`).join("");
  el.scrollTop = el.scrollHeight;
}

/**
 * Basic-mode log filter: errors, warnings and the lines that say what the run did; the parameter
 * listing, separators and solver internals stay in the full log.
 *
 * Inputs:
 *   e : object - logHistory entry {t, msg, cls}
 * Outputs:
 *   keep : boolean
 */
function basicLogKeep(e) {
  if (e.cls === "err" || e.cls === "warn") return true;
  return /^(Pre-flight|RUN  |  Feed  |Run length chosen|Not finished|The run stopped|✓ Simulation complete|  Balances|Cancel|Simulation cancelled)/.test(e.msg);
}

/**
 * Plain wording for the Basic log of a few full-log lines.
 *
 * Inputs:
 *   msg : string - full-log message
 * Outputs:
 *   text : string - Basic wording
 */
function basicLogText(msg) {
  const m = String(msg);
  if (/^RUN  /.test(m)) {
    const parts = m.replace(/^RUN\s+/, "").split(/\s+\|\s+/);
    return `Run started: ${(parts[1] || "").toLowerCase()}, ${parts[0] || ""}`;
  }
  if (/^  Feed  /.test(m)) return "Feed: " + m.replace(/^\s*Feed\s+/, "").replace(/degC/g, "°C");
  if (/^  Balances/.test(m)) return "Mole balance error: " + m.replace(/^\s*Balances\s+mole closure\s*/, "").replace(/\s*\|.*$/, "");
  if (/^✓ Simulation complete/.test(m)) return m.replace(/ - see the .*$/, ".");
  return m;
}

const ADV_LOG_KEY = "bt.advancedLogs";
let advLogTimer = null;

/**
 * Reads whether the advanced (server) log view is enabled in localStorage.
 *
 * Inputs:
 *   none
 * Outputs:
 *   on : boolean - true if enabled
 */
function advancedLogsOn() {
  try {
    return localStorage.getItem(ADV_LOG_KEY) === "1";
  } catch (e) {
    return false;
  }
}

/**
 * Enables/disables the server log card; when on, polls every 4 s while the logs
 * tab is visible and auto-refresh is checked.
 *
 * Inputs:
 *   on    : boolean - enable advanced logs
 *   quiet : boolean - suppress toast
 * Outputs:
 *   void - persists flag, shows #advLogCard, manages poll timer
 */
function setAdvancedLogs(on, quiet) {
  try {
    if (on) localStorage.setItem(ADV_LOG_KEY, "1");
    else localStorage.removeItem(ADV_LOG_KEY);
  } catch (e) {}
  const card = document.getElementById("advLogCard");
  if (card) card.hidden = !on;
  if (advLogTimer) {
    clearInterval(advLogTimer);
    advLogTimer = null;
  }
  if (on) {
    refreshServerLog();
    advLogTimer = setInterval(() => {
      const card2 = document.getElementById("advLogCard");
      const tab = document.getElementById("logsArea");
      const auto = document.getElementById("advLogAuto");
      if (card2 && !card2.hidden && tab && tab.style.display !== "none" &&
          auto && auto.checked && document.visibilityState === "visible") {
        refreshServerLog();
      }
    }, 4000);
    if (!quiet) showToast("Advanced log view enabled");
  } else if (!quiet) {
    showToast("Advanced log view hidden");
  }
}

/**
 * Flips the advanced log view on/off.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - calls setAdvancedLogs
 */
function toggleAdvancedLogs() {
  setAdvancedLogs(!advancedLogsOn());
}

/**
 * Fetches the last 600 server log lines from /api/serverlog and renders them,
 * skipping unchanged content and keeping scroll at bottom if it was.
 *
 * Inputs:
 *   none
 * Outputs:
 *   Promise<void> - updates #advLogList and #advLogPath
 */
async function refreshServerLog() {
  const el = document.getElementById("advLogList");
  if (!el) return;
  try {
    const res = await fetch("/api/serverlog?lines=600");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    const pathEl = document.getElementById("advLogPath");
    if (pathEl) pathEl.textContent = data.path ? data.path : "";
    if (!data.available || !data.lines.length) {
      el.innerHTML = '<div class="tip">' + escapeHtml(data.note || "Nothing logged yet.") + "</div>";
      return;
    }
    const stamp = data.lines.length + "|" + data.lines[data.lines.length - 1];
    if (el.dataset.stamp === stamp) return;
    el.dataset.stamp = stamp;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
    el.innerHTML = data.lines.map(l => {
      const cls = /Traceback|Error|FATAL|Exception/i.test(l) ? "err"
        : /WARNING|warn/i.test(l) ? "warn" : "";
      return '<div class="logline ' + cls + '">' + escapeHtml(l) + "</div>";
    }).join("");
    if (atBottom) el.scrollTop = el.scrollHeight;
  } catch (e) {
    el.innerHTML = '<div class="tip">Could not read the server log: ' + escapeHtml(String(e.message || e)) + "</div>";
  }
}

/**
 * Copies the rendered server log text to the clipboard.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - writes clipboard, shows toast
 */
function copyServerLog() {
  const el = document.getElementById("advLogList");
  if (!el) return;
  navigator.clipboard?.writeText(el.innerText).then(() => {
    showToast("Server log copied to clipboard");
  }).catch(() => showToast("Could not access the clipboard", "err"));
}

/**
 * Clears logHistory and resets the status-bar message.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - resets #lastLogMsg, re-renders logs tab
 */
function clearLogs() {
  logHistory = [];
  document.getElementById("lastLogMsg").textContent = "Awaiting run - configure parameters and click Run Simulation.";
  document.getElementById("lastLogMsg").style.color = "var(--faint)";
  renderLogsTab();
}

/**
 * Copies timestamped client log entries to the clipboard.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - writes clipboard, logs and toasts result
 */
function copyLogs() {
  const text = logHistory.map(e => `[${e.t.toLocaleTimeString()}] ${e.msg}`).join("\n");
  navigator.clipboard?.writeText(text).then(() => {
    log("Logs copied to clipboard.", "ok");
    showToast("Logs copied to clipboard");
  }).catch(() => showToast("Could not access the clipboard", "err"));
}

/**
 * Sets the status dot state class and status text.
 *
 * Inputs:
 *   state : string - status-dot state class
 *   txt   : string - status text
 * Outputs:
 *   void - updates #statusDot, #statusTxt
 */
function setStatus(state, txt) {
  document.getElementById("statusDot").className = "status-dot " + state;
  document.getElementById("statusTxt").textContent = txt;
}

/**
 * Shows the progress bar at pct %, or hides it when pct <= 0.
 *
 * Inputs:
 *   pct : number - progress, %
 * Outputs:
 *   void - updates #progBar/#progFill
 */
function setProgress(pct) {
  const bar = document.getElementById("progBar"), fill = document.getElementById("progFill");
  if (pct <= 0) {
    bar.classList.remove("active");
    return;
  }
  bar.classList.add("active");
  fill.style.width = pct + "%";
}

/**
 * Stores header and status-bar heights as CSS variables.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - sets --header-h, --statusbar-h on <html>
 */
function measureShell() {
  const set = (name, el) => {
    if (el) document.documentElement.style.setProperty(name, Math.round(el.getBoundingClientRect().height) + "px");
  };
  set("--header-h", document.querySelector("header"));
  set("--statusbar-h", document.querySelector(".statusbar"));
}

/**
 * Locks body scroll while the drawer or credits modal is open.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - toggles .drawer-lock on body
 */
function syncScrollLock() {
  const drawerOpen = document.getElementById("appGrid")?.classList.contains("drawer-open");
  const creditsOpen = document.getElementById("creditsModal")?.hidden === false;
  document.body.classList.toggle("drawer-lock", !!(drawerOpen || creditsOpen));
}

/**
 * Opens/closes the mobile sidebar drawer.
 *
 * Inputs:
 *   force : boolean - explicit state; toggles if undefined
 * Outputs:
 *   void - toggles .drawer-open, aria-expanded, scroll lock
 */
function toggleDrawer(force) {
  const app = document.getElementById("appGrid");
  if (!app) return;
  const open = force === undefined ? !app.classList.contains("drawer-open") : !!force;
  app.classList.toggle("drawer-open", open);
  syncScrollLock();
  const btn = document.getElementById("sidebarToggle");
  if (btn) btn.setAttribute("aria-expanded", String(open));
}

/**
 * Shows a transient toast message that fades out after ms.
 *
 * Inputs:
 *   msg  : string - message text
 *   kind : string - 'ok'|'warn'|'err'
 *   ms   : number - display time, ms
 * Outputs:
 *   void - appends toast to #toastHost
 */
function showToast(msg, kind = "ok", ms = 3200) {
  const host = document.getElementById("toastHost");
  if (!host) return;
  const el = document.createElement("div");
  el.className = "toast" + (kind === "ok" ? "" : " " + kind);
  el.innerHTML = `<span class="tmark">${kind === "err" ? "✕" : kind === "warn" ? "⚠" : "✓"}</span><span>${escapeHtml(String(msg))}</span>`;
  host.appendChild(el);
  setTimeout(() => {
    el.classList.add("out");
    setTimeout(() => el.remove(), 260);
  }, ms);
}

/**
 * Shows/hides the credits modal and moves focus accordingly.
 *
 * Inputs:
 *   open : boolean - show the modal
 * Outputs:
 *   void - toggles #creditsModal, aria-expanded, focus, scroll lock
 */
function setCredits(open) {
  const m = document.getElementById("creditsModal");
  if (!m) return;
  m.hidden = !open;
  syncScrollLock();
  document.getElementById("creditsBtn")?.setAttribute("aria-expanded", String(open));
  if (open) m.querySelector(".modal-x")?.focus();
  else document.getElementById("creditsBtn")?.focus();
}

/**
 * Opens the credits modal.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - calls setCredits(true)
 */
function openCredits() {
  setCredits(true);
}

/**
 * Closes the credits modal.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - calls setCredits(false)
 */
function closeCredits() {
  setCredits(false);
}

/**
 * Toggles the credits modal.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - calls setCredits
 */
function toggleCredits() {
  const m = document.getElementById("creditsModal");
  setCredits(!!m && m.hidden);
}

/**
 * Opens the collapsed sidebar section containing a field.
 *
 * Inputs:
 *   el : HTMLElement - field inside a .section-body
 * Outputs:
 *   void - adds .open to section body and arrow
 */
function openSectionByTitle_forField(el) {
  const body = el.closest(".section-body");
  if (!body || body.classList.contains("open")) return;
  body.classList.add("open");
  const hdr = body.previousElementSibling;
  hdr?.querySelector(".section-arrow")?.classList.add("open");
}
