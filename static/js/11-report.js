// Cases and the formatted report: save/load (with schema checks and size limits), the in-browser case library,
// and generateFormattedReport(), which writes a self-contained HTML report with equations, figures and citations.
/**
 * TeX box for the LDF resistances-in-series equation (film, macropore, micropore).
 * Terms not in the active set are greyed; adds a note for constant-LDF or none active.
 *
 * Inputs:
 *   on       : Set<string>|null - active terms {film,macro,micro}; null = all shown active
 *   bypassed : boolean - constant-LDF mode bypasses every term
 * Outputs:
 *   html : string - eqbox div with optional note
 */
function ldfSeriesEqHtml(on, bypassed) {
  const t = (key, tex, lbl) => {
    const b = `\\underbrace{${tex}}_{\\text{${lbl}}}`;
    return !on || on.has(key) ? b : `\\textcolor{#babac6}{${b}}`;
  };
  const eq = `\\dfrac{1}{k} = ${t("film", "\\dfrac{R_p}{3k_f}\\cdot\\dfrac{q^{*}}{c}", "film")} + ${t("macro", "\\dfrac{R_p^2}{15\\varepsilon_p D_p}\\cdot\\dfrac{q^{*}}{c}", "macropore")} + ${t("micro", "\\dfrac{r_c^2}{15D_c}", "micropore")}`;
  const off = on ? [ "film", "macro", "micro" ].filter(k => !on.has(k)).length : 0;
  const note = bypassed ? "Shown for reference - constant-LDF mode bypasses every term."
    : off === 3 ? "No resistance is selected in this run, so \\(k_{LDF}\\) is set to a negligible value and the bed takes up no adsorbate."
    : off ? "Greyed terms are switched off in this run." : "";
  return `<div class="eqbox">$$${eq}$$</div>${note ? `<p style="font-size:11.5px;color:#666;margin-top:-6px">${note}</p>` : ""}`;
}

const LIB_KEY = "psa_reports_library_v1";

const INPUT_IDS = [ "simMode", "flowInputMode", "thermalMode", "Q_Feed", "Q_unit", "Q_Tref", "Q_Pref", "v0_input", "y_Feed", "T_Feed", "P_Feed", "T_ambient", "N_grid", "t_run", "L_column", "r_in", "r_out", "epsilon", "epsilon_p", "r_p", "tort", "rho_s", "Cp_s", "Cp_gas", "k_z", "h_in", "h_out", "rho_w", "Cp_w", "k_w", "mu", "tProbePct", "gas1", "gas2", "presetSel", "dispModel", "DL_custom", "dmMode", "Dm_custom", "inletBC", "r_pore", "Dc1", "Dc2", "Rc", "kLDF1", "kLDF2", "k_gas", "Kz0_ratio", "v_air", "expQUnit", "expTUnit", "reportName" ];


/**
 * Maps legacy per-component Rc1/Rc2 onto the single crystal radius input #Rc.
 * Takes Rc1 (else Rc2) and logs a warning if the two differed.
 *
 * Inputs:
 *   inputs : object - saved case inputs
 * Outputs:
 *   void - sets #Rc value; may log a warning
 */
function migrateLegacyRc(inputs) {
  if (!inputs || inputs.Rc !== undefined) return;
  const legacy1 = inputs.Rc1, legacy2 = inputs.Rc2;
  if (legacy1 === undefined && legacy2 === undefined) return;
  // r_c is a crystal property, so one radius applies to both comps; Rc1 wins.
  const pick = legacy1 !== undefined ? legacy1 : legacy2;
  const el = document.getElementById("Rc");
  if (el) el.value = pick;
  if (legacy1 !== undefined && legacy2 !== undefined
      && parseFloat(legacy1) !== parseFloat(legacy2)) {
    log(`This case stored two crystal radii (r_c,1 = ${legacy1} \u03bcm, r_c,2 = ${legacy2} \u03bcm). `
      + `A single crystal radius applies to both components, so ${pick} \u03bcm has been loaded. `
      + "Check it before running.", "warn");
  }
}

/**
 * Snapshots the current setup (inputs, checkboxes, modes, isotherm state) as a case.
 *
 * Inputs:
 *   none
 * Outputs:
 *   report : object - case object, schemaVersion 2, incl. results (simData or null)
 */
function gatherReport() {
  const inputs = {};
  INPUT_IDS.forEach(id => {
    const el = document.getElementById(id);
    if (el) inputs[id] = el.value;
  });
  const checks = {
    chkFilm: document.getElementById("chkFilm").checked,
    chkMacro: document.getElementById("chkMacro").checked,
    chkKnudsen: document.getElementById("chkKnudsen").checked,
    chkMicro: document.getElementById("chkMicro").checked,
    chkKnudsenSolo: document.getElementById("chkKnudsenSolo").checked,
    chkErgunInertial: document.getElementById("chkErgunInertial").checked
  };
  [ "chkAutoTrun", "chkSameK" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) checks[id] = el.checked;
  });
  const stale = typeof window.v5Stale !== "undefined" && window.v5Stale === true;
  if (stale && simData) showToast("Saved inputs only: they changed after the last run", "warn");
  return {
    schemaVersion: 2,
    savedAt: (new Date).toISOString(),
    name: document.getElementById("reportName").value || (typeof sessionRunName === "function" ? sessionRunName(inputs) : "run_" + Date.now()),
    inputs,
    checks,
    mtcMode,
    isothermMode,
    compState: JSON.parse(JSON.stringify(compState)),
    expMassBalance: typeof expMB !== "undefined" ? { ...expMB } : undefined,
    citation: document.getElementById("citationBox").textContent,
    results: simData && !stale ? simData : null
  };
}

const REPORT_SCHEMA = 2;

/**
 * Loads a case into the UI: inputs, checkboxes, modes, isotherms, citation, results.
 * Warns on schema mismatch; fills defaults for fields missing in older cases.
 *
 * Inputs:
 *   report : object - case object as saved by gatherReport
 * Outputs:
 *   void - updates the whole form; redraws or clears results
 */
function applyReport(report) {
  if (typeof clearModelMemo === "function") clearModelMemo();
  const sv = Number(report.schemaVersion);
  if (!isFinite(sv)) {
    log("This case file has no schema version - it predates the current format. "
      + "Check every input before running.", "warn");
  } else if (sv > REPORT_SCHEMA) {
    log(`This case file was saved by a newer version (schema ${sv}, this build reads `
      + `${REPORT_SCHEMA}). Fields it does not recognise are ignored - check the inputs `
      + "before running.", "warn");
    showToast("Case file is from a newer version - check the inputs", "err");
  } else if (sv < REPORT_SCHEMA) {
    log(`This case file uses an older format (schema ${sv}). Anything added since then `
      + "keeps its current value.", "warn");
  }
  Object.keys(report.inputs).forEach(id => {
    if (id === "gas1" || id === "gas2") return;
    const el = document.getElementById(id);
    if (el) el.value = report.inputs[id];
  });
  migrateLegacyRc(report.inputs);
  // Older cases lack flow units: default to SLPM at 0 degC, 1 bar.
  if (report.inputs && report.inputs.Q_unit === undefined) {
    document.getElementById("Q_unit").value = "SLPM";
    document.getElementById("Q_Tref").value = 0;
    document.getElementById("Q_Pref").value = 1;
  }
  // Cases saved before the heat-transfer and D_m modes ran the full non-isothermal model with local Fuller D_m;
  // they load that way so they reproduce their numbers (the new default for D_m is Fuller at feed).
  if (report.inputs && report.inputs.thermalMode === undefined) document.getElementById("thermalMode").value = "nonisothermal";
  window.thermalAuto = false;
  if (report.inputs && report.inputs.dmMode === undefined) document.getElementById("dmMode").value = "local";
  if (report.inputs && report.inputs.dispModel === undefined) {
    const el = document.getElementById("dispModel");
    if (el) el.value = "r76";
    log("This case carries no axial-dispersion selection, so the default, Ruthven Eq. 7.6, "
      + "has been applied and the case reproduces its original numbers.", "info");
  }
  setGasPair(report.inputs.gas1, report.inputs.gas2);
  if (report.checks) {
    document.getElementById("chkFilm").checked = report.checks.chkFilm;
    document.getElementById("chkMacro").checked = report.checks.chkMacro;
    document.getElementById("chkKnudsen").checked = report.checks.chkKnudsen;
    document.getElementById("chkMicro").checked = report.checks.chkMicro;
    document.getElementById("chkKnudsenSolo").checked = report.checks.chkKnudsenSolo;
    if (report.checks.chkErgunInertial !== undefined) document.getElementById("chkErgunInertial").checked = report.checks.chkErgunInertial;
  }
  [ "chkAutoTrun", "chkSameK" ].forEach(id => {
    const el = document.getElementById(id);
    if (el && report.checks && report.checks[id] !== undefined) el.checked = !!report.checks[id];
  });
  onModeChange(true);
  // Cases saved before the inlet option had the velocity inlet.
  if (typeof setInletBC === "function") setInletBC((report.inputs && report.inputs.inletBC) || "velocity");
  if (typeof autoTrunSync === "function") autoTrunSync();
  if (typeof syncSameK === "function" && typeof onSameKChange === "function") {
    const ck = document.getElementById("chkSameK");
    if (report.checks && report.checks.chkSameK !== undefined) onSameKChange();
    else if (ck) syncSameK();
  }
  onFlowInputModeChange();
  syncDpEquationTabs();
  if (typeof syncThermalModeTabs === "function") syncThermalModeTabs();
  if (typeof syncDmModeTabs === "function") syncDmModeTabs();
  if (report.compState) {
    compState = JSON.parse(JSON.stringify(report.compState));
    document.getElementById("modelSel1").value = compState[1].model;
    document.getElementById("modelSel2").value = compState[2].model;
    renderParamFields(1);
    renderParamFields(2);
  }
  if (report.expMassBalance && typeof expMB !== "undefined") {
    expMB = { tBlank: 0, rhoSk: null, ...report.expMassBalance };
  }
  if (report.mtcMode) {
    const tabEl = document.querySelector(`#mtcModeTabs .mtc-tab[data-mode="${report.mtcMode}"]`);
    if (tabEl) setMTCMode(report.mtcMode, tabEl);
  }
  {
    const mode = report.isothermMode || "IAST";
    const tabEl = document.querySelector(`#isothermModeTabs .mtc-tab[data-mode="${mode}"]`);
    if (tabEl) setIsothermMode(mode, tabEl);
  }
  {
    const savedPreset = report.inputs && typeof PRESETS !== "undefined" ? PRESETS[report.inputs.presetSel] : null;
    if (savedPreset) { document.getElementById("citationBox").textContent = presetCitation(savedPreset); if (typeof presetBorrowedNote === "function") presetBorrowedNote(savedPreset); }
    else if (report.citation) document.getElementById("citationBox").textContent = report.citation;
  }
  updateFullerPreview();
  updateMTCPreview();
  if (report.results) {
    simData = report.results;
    renderCharts(simData);
    renderResults(simData);
    setStatus("done", "Loaded from case file");
    log(`Loaded case "${report.name}" (saved ${new Date(report.savedAt).toLocaleString()}) - charts restored without re-running.`, "ok");
  } else {
    clearResultsDisplay();
    if (typeof expData !== "undefined" && expData && typeof clearExpData === "function") clearExpData();
    log(`Loaded case "${report.name}" - inputs only, no saved results. Click Run to simulate.`, "info");
  }
}

/**
 * Downloads the case as a JSON file through the browser.
 *
 * Inputs:
 *   report   : object - case object
 *   fileName : string - download file name
 * Outputs:
 *   void - triggers a browser download
 */
function downloadReportFallback(report, fileName) {
  const blob = new Blob([ JSON.stringify(report) ], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fileName;
  a.click();
}


/**
 * Downloads the current setup with results stripped as case_template.json.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - downloads case_template.json; logs a message
 */
function downloadCaseTemplate() {
  const report = gatherReport();
  // Template is a real case file with results stripped, so it cannot drift from the loader.
  report.results = null;
  report.name = "case_template";
  downloadReportFallback(report, "case_template.json");
  log("Case template downloaded - it holds the setup currently on screen, with no results. "
    + "Edit it in a text editor, or load it back and adjust the inputs on the Inputs page.", "ok");
}

/**
 * onclick wrapper for saveReportInner that logs and toasts any error.
 *
 * Inputs:
 *   none
 * Outputs:
 *   Promise<void> - saves the case; reports failure in Logs and a toast
 */
async function saveReport() {
  try {
    // Called from onclick: any throw would be an unhandled rejection with no visible effect.
    await saveReportInner();
  } catch (err) {


    log(`Save Case failed: ${err && err.message ? err.message : err}`, "err");
    showToast("Could not save the case - see the Logs tab", "err");
  }
}

/**
 * Saves the case via POST /api/savecase, falling back to a browser download.
 * Adds an inputs-only entry to the Case Library (max 25) and re-renders it.
 *
 * Inputs:
 *   none
 * Outputs:
 *   Promise<void> - writes case file; updates localStorage library and #libList
 */
async function saveReportInner() {
  const report = gatherReport();
  const fileName = (report.name.replace(/[^a-z0-9_\-]/gi, "_") || "psa_report") + ".json";
  let savedFile = fileName;
  let savedPath = null;
  try {
    const res = await fetch("/api/savecase", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: report.name, report })
    });
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.detail || res.statusText);
    }
    const info = await res.json();
    savedFile = info.name;
    savedPath = info.path;
  } catch (err) {
    log(`Could not save next to the application (${err.message}) - falling back to a `
      + "browser download.", "warn");
    downloadReportFallback(report, fileName);
    showToast(`Saved to your Downloads folder as ${fileName}`, "err");
    savedPath = null;
  }
  const lib = libRead();
  lib.unshift({
    id: "r" + Date.now(),
    name: report.name,
    savedAt: report.savedAt,
    mode: report.inputs.simMode,
    hasResults: !!report.results,
    file: savedFile,
    // Library stores inputs only (results null) so it cannot fill browser storage.
    data: Object.assign({}, report, { results: null })
  });
  while (lib.length > 25) lib.pop();
  const libOk = libWrite(lib);
  if (savedPath) {
    log(`Case saved: ${savedPath}`, "ok");
    showToast(`Saved to ${savedPath}`);
  }
  if (!libOk) {
    log("Saved to disk, but the Case library could not be updated - browser storage is "
      + "full or blocked. The .json file is unaffected.", "warn");
  }
  if (!libOk) showToast(`Saved ${savedFile} - not added to Case library`, "err");
  renderLibrary();
}

/**
 * Fixed-point format with d decimals (default 3); " - " for non-numbers.
 *
 * Inputs:
 *   v : number - value
 *   d : number - decimals; default 3
 * Outputs:
 *   s : string - formatted value
 */
function fmtNum(v, d) {
  return typeof v === "number" && isFinite(v) ? v.toFixed(d ?? 3) : " - ";
}

/**
 * Exponential format with d digits (default 3); " - " for non-numbers.
 *
 * Inputs:
 *   v : number - value
 *   d : number - fraction digits; default 3
 * Outputs:
 *   s : string - formatted value
 */
function fmtExp(v, d) {
  return typeof v === "number" && isFinite(v) ? v.toExponential(d ?? 3) : " - ";
}

/**
 * Text of the isotherm citation box, or "" if absent.
 *
 * Inputs:
 *   none
 * Outputs:
 *   text : string - #citationBox text
 */
function isothermCitationText() {
  const box = document.getElementById("citationBox");
  return box ? box.textContent : "";
}

/**
 * Generates per-figure explanatory HTML from run results for the report.
 * Finds 5%/50% crossing times of y1 by linear interpolation; peak T, dP, v deviation.
 *
 * Inputs:
 *   meta : object - run metadata (y_Feed, bt1, bt2, P0, mtcMode, iastCheck...)
 *   out  : object - simulation output series [n_t]
 *   mode : string - "Adsorption" or "Desorption"
 *   rep  : object - report state (isothermMode, compState) for the mixing-rule name
 * Outputs:
 *   I : object - {yout,flowRatio,temp,pressure,velocity,loading,wallTemp,summary} HTML
 */
function buildInsights(meta, out, mode, rep) {
  const g = v => !isFinite(v) ? " - " : Math.abs(v) >= 1e4 || Math.abs(v) < 1e-3 && v !== 0 ? v.toExponential(2) : +v.toPrecision(4);
  const I = {};
  const n = out.time.length;
  const crossTime = frac => {
    const target = mode === "Adsorption" ? frac * meta.y_Feed : (1 - frac) * meta.y_Feed;
    for (let i = 1; i < n; i++) {
      const rising = mode === "Adsorption";
      if (rising && out.y1out[i] >= target && out.y1out[i - 1] < target || !rising && out.y1out[i] <= target && out.y1out[i - 1] > target) {
        const t0 = out.time[i - 1], t1 = out.time[i], y0 = out.y1out[i - 1], y1 = out.y1out[i];
        return y1 !== y0 ? t0 + (target - y0) * (t1 - t0) / (y1 - y0) : t1;
      }
    }
    return null;
  };
  const t5 = crossTime(0.05), t50 = crossTime(0.50);
  const predictedBt = mode === "Adsorption" ? meta.bt1 : meta.bt2;
  const frontWidth = t5 !== null && t50 !== null ? Math.abs(t50 - t5) : null;
  I.yout = `<b>What this is.</b> Outlet mole fraction of Component 1 vs ${mode === "Adsorption" ? "time - the classic breakthrough curve" : "time - the decay toward zero as the bed clears"}.\n    <b>What to notice.</b> ${t5 !== null ? `The outlet first reaches 5% of \\(y_{feed}\\) at <b>${g(t5)} s</b>` : "The 5% threshold was not reached within the simulated window"}${t50 !== null ? `, and the ${mode === "Adsorption" ? "50% point" : "midpoint of decay"} at <b>${g(t50)} s</b>` : ""} - compare against the equilibrium-theory estimate of <b>${g(predictedBt)} s</b> (Ruthven Ch.8's shock-front approximation, which ignores dispersion and mass-transfer resistance). ${frontWidth !== null ? `The front spans roughly <b>${g(frontWidth)} s</b> between these two points; a narrower spread means a sharper front (fast mass transfer, low dispersion), while a broader one reflects real resistance in the ${meta.mtcMode} mass-transfer model selected.` : ""}\n    <b>Caveat.</b> Equilibrium theory assumes a shock front with no mass-transfer resistance and no dispersion, so real breakthrough is always later (or slower to clear). That gap is what the dynamic simulation captures.`;
  const finalRatio = out.vout[n - 1] * out.y1out[n - 1] / Math.max(meta.y_Feed, 1e-12);
  I.flowRatio = `<b>What this is.</b> The outlet molar flow of Component 1 relative to its feed molar flow, \\((Q_{out}y_{out})/(Q_{feed}y_{feed})\\) - a dimensionless read of how much of the feed component passes through unadsorbed (adsorption), or how much is still leaving the bed (desorption).\n    <b>What to notice.</b> By the end of this run the ratio reaches <b>${g(finalRatio)}</b>${mode === "Adsorption" ? " (a value near 1 means the bed has stopped taking up Component 1 - it is essentially saturated)." : " (a value near 0 means the bed has been substantially cleared of Component 1)."}\n    <b>Theory.</b> Integrating this curve over time is the mass balance reported in the Mass balance tab (in − out = accumulated); the curve and the table are two views of the same physics.`;
  const maxT = Math.max(arrMax(out.T25), arrMax(out.T50), arrMax(out.T75)), maxTIdx = null;
  const peakT25 = arrMax(out.T25), peakT50 = arrMax(out.T50), peakT75 = arrMax(out.T75);
  const tPeak25 = out.time[out.T25.indexOf(peakT25)], tPeak50 = out.time[out.T50.indexOf(peakT50)], tPeak75 = out.time[out.T75.indexOf(peakT75)];
  I.temp = `<b>What this is.</b> Temperature at 25/50/75% of the bed length${meta.tProbePct !== null && meta.tProbePct !== undefined ? ` (plus the custom \\(Z=${meta.tProbePct}\\%\\) probe)` : ""} - the ${mode === "Adsorption" ? "adsorption exotherm" : "desorption endotherm"} travelling down the column.\n    <b>What to notice.</b> The peak at \\(Z=25\\%\\) occurs at <b>${g(tPeak25)} s</b> (\\(\\Delta T\\approx${g(peakT25 - out.T25[0])}\\)°C), at \\(Z=50\\%\\) at <b>${g(tPeak50)} s</b>, and at \\(Z=75\\%\\) at <b>${g(tPeak75)} s</b> - the lag between them is the thermal wave speed, typically <i>slower</i> than the mass-transfer front. A \\(t_{run}\\) sized only for the concentration front cuts off the thermal tail before it relaxes.\n    <b>Caveat.</b> Non-isothermal LDF (Ruthven Ch.8): the exotherm magnitude follows directly from the heat of adsorption, so a mismatch here usually points at \\(\\Delta H\\) rather than the mass-transfer model.`;
  const pDropPct = 100 * (meta.P0 - arrMin(out.Pout)) / meta.P0;
  I.pressure = `<b>What this is.</b> Outlet pressure vs time, governed by the Darcy/Ergun-type conductance (\\(\\kappa\\)) in the column momentum balance.\n    <b>What to notice.</b> The pressure varies by about <b>${g(pDropPct)}%</b> of the feed pressure over the run - in a fixed bed this should be a small, slow drift, not a step. A large or erratic swing flags a numerically stressed run - try a simpler mass-transfer combination.\n    <b>Caveat.</b> \\(\\kappa\\) follows from particle size, voidage and viscosity (Computed params); nothing here is fitted.`;
  const qF_insight = computeOutletFlows(out, meta);
  const qRatio_insight = flattenEarlyTransient(out.time, qF_insight ? qF_insight.f1.map((f, i) => (f + qF_insight.f2[i]) / meta.Q_Feed) : out.vout, TRANSIENT_CUTOFF_S);
  const vDevPct = 100 * arrMax(qRatio_insight.map(v => Math.abs(v - 1)));
  I.velocity = `<b>What this is.</b> Total outlet flow \\(Q_{out}\\) in SLPM against the feed flow \\(Q_{feed}\\), reflecting the net molar flow change as Component 1 is ${mode === "Adsorption" ? "removed from" : "added back to"} the gas phase.\n    <b>What to notice.</b> The outlet flow deviates from \\(Q_{feed}\\) by up to <b>${g(vDevPct)}%</b> during the run - a larger deviation means a bigger fraction of the feed is being ${mode === "Adsorption" ? "adsorbed" : "desorbed"} at that instant, tracking the peak of the mass-transfer rate. A measured \\(q_{out}\\) column is overlaid on the same axis.\n    <b>Grid ripple.</b> A small regular ripple before breakthrough, one wiggle per grid cell the front crosses, comes from the grid (\\(N_{grid}\\) = ${g(+rep.inputs.N_grid)} here; 40 by default) and shrinks as \\(N_{grid}\\) rises.`;
  const ic = meta.iastCheck;
  I.loading = `<b>What this is.</b> Adsorbed-phase loading at the outlet (last) cell for both components, from the dynamic LDF simulation.\n    <b>What to notice.</b> By the end of the run, Comp 1 reaches <b>${g(ic.q1_dynamic)} mol/kg</b> against the ${mixRuleName(rep)} equilibrium prediction of <b>${g(ic.q1_iast)} mol/kg</b> at that same final pressure/temperature/composition - agreement within a percent or two confirms the dynamic solver and the equilibrium isotherm are numerically consistent. This is one cell, not the bed average; the bed-average comparison is in the mass balance above.\n    <b>Theory.</b> ${rep.isothermMode === "competitive" ? `Mixture loading is evaluated by ${mixRuleName(rep)} competitive mixing (section 2) in every cell at every time step, so this is that rule's own consistency test applied to the transient result.` : "Mixture loading is solved by IAST (Myers &amp; Prausnitz 1965; Ruthven 1984 §4.7) in every cell at every time step, so this is IAST's own consistency test applied to the transient result."}`;
  const peakTw = arrMax(out.Twout) - out.Twout[0], peakTbed = maxT - out.T50[0];
  I.wallTemp = `<b>What this is.</b> Wall temperature at the outlet, which lags and damps the bed temperature swing through the wall's own heat capacity and the bed-to-wall heat transfer coefficient \\(h_{in}\\).\n    <b>What to notice.</b> The wall rises by \\(\\Delta T\\approx${g(peakTw)}\\)°C, compared to \\(\\Delta T\\approx${g(peakTbed)}\\)°C for the bed itself at the mid-column probe - the ratio reads how well the column is insulated, or how large the wall's thermal mass is relative to the bed.`;
  I.summary = `This ${mode.toLowerCase()} run (${meta.mtcMode} mass-transfer model) reaches ${mode === "Adsorption" ? "a Component-1 breakthrough" : "substantial clearing of Component 1"}\n    ${t50 !== null ? `around <b>${g(t50)} s</b>` : "within the simulated window"}, against an equilibrium-theory estimate of <b>${g(predictedBt)} s</b> - the gap is the dispersion and mass-transfer resistance the dynamic model adds to ideal shock-wave theory (Ruthven Ch.8). Mole closure and\n    the equilibrium check are reported in the Mass balance tab - the two standard internal-consistency tests for a DCB simulation (Wilkins, Rajendran &amp; Farooq 2021).`;
  return I;
}


const BASIS_LABELS = {
  bar: "partial pressure, bar",
  kPa: "partial pressure, kPa",
  concM3: "gas-phase concentration, mol/m\u00b3",
  concL: "gas-phase concentration, mol/L"
};

/**
 * Human-readable name of an isotherm affinity basis key.
 *
 * Inputs:
 *   b : string - bar, kPa, concM3 or concL
 * Outputs:
 *   label : string - description, or b if unknown
 */
function basisLabel(b) {
  return BASIS_LABELS[b] || b;
}


/**
 * Formats an isotherm constant: exponential (x 10^) if |v|<1e-3 or >=1e5, else 6 s.f.
 *
 * Inputs:
 *   v : number|string - parameter value
 * Outputs:
 *   s : string - formatted value; String(v) if not numeric
 */
function fmtParam(v) {
  const n = typeof v === "number" ? v : parseFloat(v);
  if (!isFinite(n)) return String(v);
  if (n === 0) return "0";
  const a = Math.abs(n);
  // Affinity prefactors span ~10 decades: extremes go exponential, rest keeps 6 s.f.
  if (a < 1e-3 || a >= 1e5) return n.toExponential(4).replace("e", " \u00d7 10^").replace("^+", "^");
  return String(parseFloat(n.toPrecision(6)));
}

/**
 * Describes the heat-of-adsorption configuration for the report.
 *
 * Inputs:
 *   hc    : object - {mode: auto|isosteric|const|linearQ, value, m, c}
 *   basis : string - affinity basis for the heat symbol
 * Outputs:
 *   text : string - description (may contain TeX)
 */
function heatCfgLabel(hc, basis) {
  const H = typeof heatSym === "function" ? heatSym(basis) : "H";
  if (!hc || hc.mode === "auto" || hc.mode === undefined) {
    return "derived from the isotherm's own site energies, blended by each site's fractional occupancy";
  }
  if (hc.mode === "isosteric") {
    return "the exact isosteric heat of the isotherm (Clausius-Clapeyron, at each component's partial pressure)";
  }
  if (hc.mode === "const") {
    return `constant, \\(-\\Delta ${H} = ${fmtParam(-(hc.value ?? 0))}\\) J/mol (user-specified)`;
  }
  if (hc.mode === "linearQ") {
    return `linear in loading, \\(-\\Delta ${H}(q^{\\ast}) = ${fmtParam(-(hc.m ?? 0))}\\,q^{\\ast} + ${fmtParam(-(hc.c ?? 0))}\\) J/mol (user-specified)`;
  }
  return hc.mode;
}

/**
 * Short name of the binary (mixture) equilibrium rule a run used.
 *
 * Inputs:
 *   rep : object - report state (isothermMode, compState[1..2].model)
 * Outputs:
 *   name : string - e.g. "IAST", "extended dual-site Langmuir"
 */
function mixRuleName(rep) {
  if (rep.isothermMode !== "competitive") return "IAST";
  const m = [ 1, 2 ].map(i => rep.compState && rep.compState[i] ? rep.compState[i].model : "");
  if (m[0] === "DSL" && m[1] === "DSL") return "extended dual-site Langmuir";
  if (m[0] === "SSL" && m[1] === "SSL") return "extended Langmuir";
  return "extended Langmuir (single- and dual-site)";
}

/**
 * Report block for section 2: how the binary (mixture) loadings are computed from the two pure-component isotherms,
 * with the equations as the engine evaluates them (bt_engine.competitive_solve / iast_solve) and the values at feed.
 *
 * Inputs:
 *   rep  : object - report state (isothermMode, compState[1..2] {model, params})
 *   meta : object|null - run meta (q1e, q2e)
 *   inp  : object - inputs (y_Feed, T_Feed, P_Feed)
 *   mode : string - "Adsorption" | "Desorption"
 * Outputs:
 *   html : string - heading, equations and notes
 */
function mixingRuleHtml(rep, meta, inp, mode) {
  const name = mixRuleName(rep);
  const fmt = v => (typeof fmtParam === "function" ? fmtParam(v) : String(v));
  let atFeed = "";
  const y1 = parseFloat(inp.y_Feed), q1 = meta && meta.q1e, q2 = meta && meta.q2e;
  if (mode === "Adsorption" && isFinite(q1) && isFinite(q2) && y1 > 0 && y1 < 1) {
    const S = q2 > 0 ? (q1 / y1) / (q2 / (1 - y1)) : NaN;
    atFeed = ` At the feed (\\(y_1\\) = ${y1}, ${inp.T_Feed} °C, ${inp.P_Feed} bar) this gives \\(q_1^{\\ast}\\) = <b>${q1.toFixed(4)}</b> and \\(q_2^{\\ast}\\) = <b>${q2.toFixed(4)}</b> mol/kg${isFinite(S) ? `, a selectivity \\(S_{12}=(q_1^{\\ast}/y_1)/(q_2^{\\ast}/y_2)\\) = <b>${S.toPrecision(3)}</b>` : ""}.`;
  }
  if (rep.isothermMode !== "competitive") {
    return `<h3>Binary equilibrium: IAST</h3>
  <div class="eqbox">$$y_i\\,P = x_i\\,P_i^{0},\\qquad \\psi_1\\!\\left(P_1^{0}\\right)=\\psi_2\\!\\left(P_2^{0}\\right),\\qquad \\psi_i\\!\\left(P^{0}\\right)=\\int_0^{P^{0}}\\frac{q_i(P)}{P}\\,dP$$
  $$x_1+x_2=1,\\qquad \\frac{1}{q_t}=\\frac{x_1}{q_1\\!\\left(P_1^{0}\\right)}+\\frac{x_2}{q_2\\!\\left(P_2^{0}\\right)},\\qquad q_i^{\\ast}=x_i\\,q_t$$</div>
  <p class="pnote">Mixture loadings by Ideal Adsorbed Solution Theory (IAST) from the two pure-component isotherms above, following Myers &amp; Prausnitz (1965) as presented in Ruthven (1984), Ch. 4. \\(x_i\\) is the adsorbed-phase mole fraction and \\(P_i^{0}\\) the pure-component pressure giving the same reduced spreading pressure \\(\\psi\\); the spreading-pressure equality is solved by Newton iteration at the local temperature in every cell. IAST works with any pair of isotherm models.${atFeed}</p>`;
  }
  const cs = [ 1, 2 ].map(i => rep.compState[i]);
  const dsl = cs.map(c => c.model === "DSL");
  const den1 = "1+b_1P_1+b_2P_2";
  const den2 = "1+" + [ 1, 2 ].filter(i => dsl[i - 1]).map(i => `d_${i}P_${i}`).join("+");
  const eqs = [ 1, 2 ].map(i => `q_${i}^{\\ast}=\\frac{${dsl[i - 1] ? `q_{sb,${i}}` : `q_{s,${i}}`}\\,b_${i}P_${i}}{${den1}}`
    + (dsl[i - 1] ? `+\\frac{q_{sd,${i}}\\,d_${i}P_${i}}{${den2}}` : "")).join(",\\qquad ");
  const p = cs.map(c => c.params || {});
  const cap1 = cs.map((c, k) => dsl[k] ? p[k].qsb : p[k].qs);
  const eqCap = Math.abs(cap1[0] - cap1[1]) <= 1e-9 * Math.max(Math.abs(cap1[0]), Math.abs(cap1[1]))
    && (!(dsl[0] && dsl[1]) || Math.abs(p[0].qsd - p[1].qsd) <= 1e-9 * Math.max(Math.abs(p[0].qsd), Math.abs(p[1].qsd)));
  const siteNote = dsl[0] && dsl[1]
    ? "Each site competes only with the same-numbered site of the other component (site 1 with site 1, site 2 with site 2), so the prediction depends on which fitted site is labelled 1: swapping the two sites of one component leaves its pure isotherm unchanged but changes the mixture loadings."
    : dsl[0] || dsl[1]
      ? `The single-site component competes on site 1 only; site 2 of component ${dsl[0] ? 1 : 2} sees no competition.`
      : "";
  return `<h3>Binary equilibrium: ${name}</h3>
  <div class="eqbox">$$${eqs},\\qquad P_i=y_i\\,P$$</div>
  <p class="pnote">Mixture loadings by ${name} competitive mixing, evaluated directly (no iteration) from the pure-component parameters above at the local pressure, composition and temperature in every cell; \\(b_i\\)${dsl[0] || dsl[1] ? " and \\(d_i\\)" : ""} carry their van't Hoff temperature dependence. ${siteNote} Each equation reduces to the pure-component isotherm when the other partial pressure is zero. The rule is thermodynamically consistent only when the saturation capacities of competing sites are equal (Ruthven 1984, Ch. 4); ${eqCap
    ? `here they are equal${!dsl[0] && !dsl[1] ? ", so for this pair the rule coincides with IAST" : (dsl[0] && dsl[1] ? ", so the rule is consistent; it is still not IAST, which treats each component's dual-site isotherm as a whole" : "")}.`
    : `here they are not (${dsl[0] || dsl[1] ? "site 1: " : ""}${fmt(cap1[0])} vs ${fmt(cap1[1])} mol/kg${dsl[0] && dsl[1] ? `; site 2: ${fmt(p[0].qsd)} vs ${fmt(p[1].qsd)} mol/kg` : ""}), so the loading of the weaker-adsorbing component can differ appreciably from IAST.`} Valid for single- and dual-site Langmuir components only.${atFeed}</p>`;
}

/**
 * Summary-table crossing time of the outlet y1 at frac of y_Feed (rising for adsorption, falling for desorption).
 *
 * Inputs:
 *   meta : object - run metadata (y_Feed)
 *   out  : object - output series (time, y1out)
 *   mode : string - "Adsorption" or "Desorption"
 *   frac : number - fraction of y_Feed (0.05, 0.5)
 * Outputs:
 *   t : number|null - interpolated time [s], null if not crossed
 */
function summaryCrossTime(meta, out, mode, frac) {
  const rising = mode === "Adsorption";
  // t5: adsorption, the outlet reaches 5 % of y_feed; desorption, it falls to 5 % (as the results tiles)
  const target = frac * meta.y_Feed;
  for (let i = 1; i < out.time.length; i++) {
    const a = out.y1out[i - 1], b = out.y1out[i];
    if (rising ? b >= target && a < target : b <= target && a > target) {
      return b !== a ? out.time[i - 1] + (target - a) * (out.time[i] - out.time[i - 1]) / (b - a) : out.time[i];
    }
  }
  return null;
}

/**
 * Provenance sentence for the material inputs: preset source, page defaults, user-entered.
 *
 * Inputs:
 *   inp : object - saved inputs (presetSel and PRESET_MAT_KEYS values)
 * Outputs:
 *   html : string - one paragraph of HTML
 */
function summaryProvenanceHtml(inp) {
  const pr = typeof PRESETS !== "undefined" ? PRESETS[inp.presetSel] : null;
  if (!pr || !pr.matProps || typeof PRESET_MAT_KEYS === "undefined") {
    return "<b>Where the inputs come from.</b> All material inputs are user-entered (no bundled preset is selected).";
  }
  const src = [], def = [], ent = [];
  PRESET_MAT_KEYS.forEach(k => {
    const el = document.getElementById(k);
    const v = parseFloat(inp[k]), dv = el ? parseFloat(el.defaultValue) : NaN;
    const inSrc = k in pr.matProps;
    const base = inSrc ? pr.matProps[k] : dv;
    const same = x => isFinite(x) && isFinite(v) && Math.abs(v - x) <= 1e-9 * Math.max(1, Math.abs(x));
    if (!same(base) && !same(dv)) ent.push(k);
    else (inSrc ? src : def).push(k);
  });
  const lst = a => a.length ? a.join(", ") : "none";
  return `<b>Where the inputs come from.</b> Isotherm and material source: <b>${escapeHtml(pr.label)}</b>. `
    + `Material values from that source: ${lst(src)}. `
    + `Page defaults (13X pellet values, Haghpanah 2013 Table 3) unless you changed them: ${lst(def)}. `
    + `Entered by you (differ from both): ${lst(ent)}.`;
}

/**
 * Plain-language "Summary" section of the report, same for Basic and Advanced mode.
 *
 * Inputs:
 *   rep  : object - report state from gatherReport (inputs, checks)
 *   meta : object|null - simData.meta
 *   out  : object|null - simData.out
 *   mode : string - "Adsorption" or "Desorption"
 * Outputs:
 *   html : string - section HTML, placed before "1. Operating Conditions"
 */
function buildSummaryHtml(rep, meta, out, mode) {
  const inp = rep.inputs;
  const g = v => typeof v !== "number" || !isFinite(v) ? " - " : Math.abs(v) >= 1e4 || Math.abs(v) < 1e-3 && v !== 0 ? v.toExponential(2) : String(+v.toPrecision(4));
  const ads = mode === "Adsorption";
  // "Zeolite 13X - CO₂/N₂ (Wilkins & Rajendran 2019) [default]" -> "Zeolite 13X (preset: Wilkins & Rajendran 2019)"
  const presetLabel = typeof PRESETS !== "undefined" && PRESETS[inp.presetSel] ? PRESETS[inp.presetSel].label : "";
  const src = (presetLabel.match(/\(([^)]+)\)/) || [])[1];
  const preset = !presetLabel ? "a user-entered material"
    : /^Validation:/.test(presetLabel) ? presetLabel.replace(/^Validation:\s*/, "the validation case ")
    : presetLabel.split(" - ")[0] + (src ? ` (preset: ${src})` : "");
  const thermal = thermalModeLabel(meta && meta.thermalMode ? meta.thermalMode : inp.thermalMode);
  const dia = 2 * parseFloat(inp.r_in);
  const sentence = `This run simulated ${ads ? "adsorption" : "desorption (purge)"} of ${escapeHtml(String(inp.gas1))} / ${escapeHtml(String(inp.gas2))} on `
    + `${escapeHtml(preset)}: feed ${escapeHtml(String(inp.gas1))} mole fraction ${escapeHtml(String(inp.y_Feed))}, ${escapeHtml(String(inp.T_Feed))} °C, `
    + `${escapeHtml(String(inp.P_Feed))} bar, ${inp.flowInputMode === "v0" ? `v0 = ${escapeHtml(String(inp.v0_input))} m/s` : `${escapeHtml(String(inp.Q_Feed))} ${escapeHtml(qUnitLabel(inp.Q_unit || "SLPM"))}`}, `
    + `in a column ${escapeHtml(String(inp.L_column))} m long and ${isFinite(dia) ? g(dia * 1000) : " - "} mm inner diameter, thermal mode: ${escapeHtml(thermal)}.`;
  let tableHtml = '<p style="color:#475569">No results yet: run a simulation and regenerate the report for the numbers.</p>';
  if (meta && out) {
    const t5 = summaryCrossTime(meta, out, mode, 0.05), t50 = summaryCrossTime(meta, out, mode, 0.5);
    const s = t => t === null ? "not reached in the run" : g(t) + " s";
    const mb1 = meta.mb1 || {}, mb2 = meta.mb2 || {};
    const dq = isFinite(mb1.q_solid) ? mb1.q_solid : mb1.q_bt;
    const q1End = ads ? meta.q1_init + dq : -dq;
    const q1Ref = ads ? meta.q1_eq_end : meta.q1_eq_start;
    const pk = [ out.T25, out.T50, out.T75 ].filter(a => a && a.length).map(a => ads ? arrMax(a) : arrMin(a));
    const tPk = pk.length ? (ads ? Math.max(...pk) : Math.min(...pk)) : NaN;
    const tFeed = parseFloat(inp.T_Feed);
    const last = out.time[out.time.length - 1];
    // How the run that produced these results was set up (stored on the result), not the current mode.
    const live = typeof simData !== "undefined" && simData && simData.meta === meta && window.simRunInfo;
    const auto = live ? !!window.simRunInfo.autoRun
      : typeof autoRunActive === "function" ? autoRunActive() : rep.checks && "chkAutoTrun" in rep.checks ? rep.checks.chkAutoTrun : null;
    const cl = mb => { const p = mb && typeof mbClosurePct === "function" && ("closure_pct" in mb || "err_pct" in mb) ? mbClosurePct(mb) : NaN; return !isFinite(p) ? "not available" : p < 0.001 ? "&lt; 0.001 %" : p.toFixed(3) + " %"; };
    const fb = meta.solver && meta.solver.fallback;
    const row = (a, b, c) => `<tr><td>${a}</td><td>${b}</td><td>${c || ""}</td></tr>`;
    tableHtml = `<table class="rt">\n    <tr><th>Quantity</th><th>Value</th><th>Meaning</th></tr>\n    `
      + [
        row(ads ? "Breakthrough time, t5" : "Bed clearing time, t5", s(t5), `outlet ${ads ? "reaches" : "falls to"} 5 % of the feed ${escapeHtml(String(inp.gas1))} fraction${t5 !== null && meta.mass_ads > 0 ? `; ${g(t5 / 60 / (meta.mass_ads * 1000))} min per gram of adsorbent` : ""}`),
        ...(ads && t5 !== null && typeof v5DynCapacity === "function" && isFinite(v5DynCapacity({ meta, out }, t5))
          ? [ row("Captured by t5 (dynamic capacity)", `${g(v5DynCapacity({ meta, out }, t5))} mmol/g`, `${escapeHtml(String(inp.gas1))} taken up before breakthrough${meta.q1e > 0 ? `, ${Math.round(100 * v5DynCapacity({ meta, out }, t5) / meta.q1e)} % of the equilibrium loading at the feed` : ""}`) ] : []),
        row("Midpoint time, t50", s(t50), "outlet at 50 % of the way"),
        row("Equilibrium breakthrough time, t_bt", g(meta.bt1) + " s", "ideal shock-front estimate (no dispersion, no mass-transfer resistance)"),
        row(`Component 1 loading ${ads ? "reached" : "removed"}`, `${g(q1End)} mol/kg`, `${ads ? "equilibrium at feed" : "initial loading"}: ${g(q1Ref)} mol/kg`),
        row("Component 2 loading", `${g(mb2.q_breakthrough)} mol/kg`, `equilibrium target: ${g(mb2.q_eq_target)} mol/kg`),
        (meta.thermalMode === "isothermal" ? row("Bed temperature", `${g(tFeed)} °C`, "isothermal run: held at the feed temperature, so the heat of adsorption does not act") :
        row(ads ? "Peak bed temperature" : "Lowest bed temperature", isFinite(tPk) ? `${g(tPk)} °C` : " - ", isFinite(tPk) && isFinite(tFeed) ? `${g(Math.abs(tPk - tFeed))} °C ${tPk - tFeed >= 0 ? "above" : "below"} the feed temperature` : "of the 25/50/75 % probes")),
        row("Run length", `${isFinite(last) ? Math.round(last) : " - "} s`, auto === null ? "" : (auto ? "set automatically" : "set by you")),
        row("Mole balance error, component 1 / 2", `${cl(mb1)} / ${cl(mb2)}`, "closure of inlet - outlet = accumulated; small means conserved"),
        row("Solver", escapeHtml(meta.solver && meta.solver.label ? meta.solver.label : "SUNDIALS CVODE") + (fb ? " <b>(fallback: unconstrained run, read the mass balance)</b>" : ""), "")
      ].join("\n    ") + "\n  </table>";
  }
  return `<h2>Summary</h2>\n  <div class="insight-summary">${sentence}</div>\n  ${tableHtml}\n  <p class="pnote">${summaryProvenanceHtml(inp)}</p>\n`
    + `  <div style="border:2px solid ${cssVar("--report-accent", "#1E3A8A")};background:#f3f3f9;border-radius:4px;padding:10px 14px;margin:14px 0 8px;font-size:13px;font-weight:700">`
    + "This is a model prediction from the inputs listed in this report. It checks that the solution is numerically sound (mole balance, equilibrium at the end), not that the inputs describe your material. Compare with measured breakthrough data before using it for design.</div>\n\n  ";
}

/**
 * Builds the full HTML run report (setup, models, equations, results, figures, refs).
 * Renders charts at 3x to PNG, inlines KaTeX CSS/markup, opens it in a new tab.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - opens the report in a new browser tab; logs and toasts
 */
function generateFormattedReport() {
  const rep = gatherReport();
  const meta = simData ? simData.meta : null;
  const out = simData ? simData.out : null;
  const now = new Date;
  const dateStr = now.toLocaleString();
  const caseName = escapeHtml(rep.name);
  const chartImgs = {};
  // Report colours follow the selected palette's light values (palettes.css).
  const RC = {
    accent: cssVar("--report-accent", "#1E3A8A"),
    ink: cssVar("--report-ink", "#1E293B"),
    wash: cssVar("--report-wash", "#EFF6FF")
  };
  const FIG_W = 900, FIG_H = 460;
  [ "chartYout", "chartFlowRatio", "chartTemp", "chartP", "chartV", "chartQ", "chartTw" ].forEach(id => {
    const inst = MP[id];
    if (!inst) return;
    try {
      const k = 3, cv = document.createElement("canvas");
      cv.width = Math.round(FIG_W * k);
      cv.height = Math.round(FIG_H * k);
      const c = cv.getContext("2d");
      c.setTransform(k, 0, 0, k, 0, 0);
      mpDraw(c, FIG_W, FIG_H, inst.spec, inst.home, {
        print: true,
        big: true
      });
      chartImgs[id] = cv.toDataURL("image/png");
    } catch (e) {}
  });
  const inp = rep.inputs;
  const mode = inp.simMode === "des" ? "Desorption" : "Adsorption";
  const IN = meta && out ? buildInsights(meta, out, mode, rep) : null;
  let resultsHtml = '<p style="color:#475569">No simulation has been run yet for this configuration - this report covers the input setup only. Run a simulation and regenerate to include results.</p>';
  if (meta && out) {
    const mbRows1 = mkRow("Comp 1", "1", meta.mb1, meta.q1_eq_start, meta.q1_eq_end, meta.q1_init);
    const mbRows2 = mkRow(meta.trace2 ? "Comp 2 (trace feed - equilibrium deviation not assessed)" : "Comp 2", "2", meta.mb2, meta.q2_eq_start, meta.q2_eq_end, meta.q2_init);
    const mbNoteText = mode === "Adsorption" ? "Component 2 starts near its own pure-component equilibrium and is progressively displaced as Component 1 adsorbs, so a net release of Component 2 during an adsorption run is expected. All loadings below are bed averages, from the same spatial integral as the balance itself." : "The bed starts at equilibrium with the initial feed composition; the purge enters at the same flow, temperature and pressure with y1 = 0. Component 1 is released and Component 2 fills the sites it vacates - both are expected. The bed stays strongly non-uniform throughout, so the bed-average loading is what balances; the last-cell value is one point on the profile.";
    resultsHtml = `\n      <div class="insight-summary">${IN.summary}</div>\n      <p style="font-size:12px;color:#666">${mbNoteText}</p>\n      <table class="rt">\n        <tr><th>Quantity</th><th>Value</th><th>Unit</th></tr>\n        <tr><td>Predicted breakthrough time (Comp 1, equilibrium theory)</td><td>${fmtNum(meta.bt1, 0)}</td><td>s</td></tr>\n        <tr><td>Predicted breakthrough time (Comp 2, equilibrium theory)</td><td>${fmtNum(meta.bt2, 0)}</td><td>s</td></tr>\n        <tr><td>Equilibrium loading at feed - Comp 1 (${mixRuleName(rep)})</td><td>${fmtNum(meta.q1e, 4)}</td><td>mol/kg</td></tr>\n        <tr><td>Equilibrium loading at feed - Comp 2 (${mixRuleName(rep)})</td><td>${fmtNum(meta.q2e, 4)}</td><td>mol/kg</td></tr>\n        <tr><td>Bed temperature, actual final state</td><td>${fmtNum(meta.mb1.T_bed_final_C, 2)}</td><td>°C</td></tr>\n        ${mbRows1.map(r => r.length === 1 ? `<tr><td colspan="3" style="background:#f0f0f0;font-weight:700;font-size:12px">${r[0]}</td></tr>` : `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}\n        ${mbRows2.map(r => r.length === 1 ? `<tr><td colspan="3" style="background:#f0f0f0;font-weight:700;font-size:12px">${r[0]}</td></tr>` : `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}\n      </table>\n      ${mbNotesHtml('font-size:12px;color:#666')}\n      <div class="insight-note">${IN.loading}</div>`;
  }


  // Figures numbered over those actually captured, so text can cite them.
  let figNo = 0;
  const fig = (imgKey, title, insightKey) => {
    if (!chartImgs[imgKey]) return "";
    figNo += 1;
    return `<div class="chartcell"><img src="${chartImgs[imgKey]}" width="${FIG_W}" height="${FIG_H}">`
      + `<div class="cap"><b>Figure ${figNo}.</b> ${title}</div>`
      + `${IN ? `<div class="insight-note">${IN[insightKey]}</div>` : ""}</div>`;
  };


  const chartsHtml = Object.keys(chartImgs).length ? `\n    <h2>7. Figures</h2>\n    <div class="chartgrid">\n      ${fig("chartYout", "Outlet mole fraction", "yout")}\n      ${fig("chartFlowRatio", "Normalised outlet molar flow - Comp 1", "flowRatio")}\n      ${fig("chartTemp", "Column temperature profiles", "temp")}\n      ${fig("chartP", "Outlet pressure", "pressure")}\n      ${fig("chartV", "Outlet flow", "velocity")}\n      ${fig("chartQ", "Adsorbed loading - last cell", "loading")}\n      ${fig("chartTw", "Wall temperature", "wallTemp")}\n    </div>` : `\n    <h2>7. Figures</h2>\n    <p class="pnote">No figures were captured for this case - the charts are drawn once a simulation has been run.</p>`;
  const isoCitation = isothermCitationText();

  const presetObj = typeof PRESETS !== "undefined" ? PRESETS[inp.presetSel] : null;
  const refIds = [ "R01", "R02", "R03" ];
  if (presetObj && presetObj.refs) refIds.push(...presetObj.refs);
  const MODEL_REFS = { DSBET: "M03" };
  [ rep.compState[1].model, rep.compState[2].model ].forEach(m => { if (MODEL_REFS[m]) refIds.push(MODEL_REFS[m]); });
  if (rep.isothermMode !== "competitive") refIds.push("C01");
  refIds.push("C13", "C02", "C03", "C05");
  const DISP_REFS = { edwards79: "C04", wicke78: "C12" };
  if (DISP_REFS[inp.dispModel]) refIds.push(DISP_REFS[inp.dispModel]);
  refIds.push("C06", "N01");
  if (meta && meta.solver && meta.solver.fallback) {
    refIds.push("N05", ...(meta.solver.used === "scipy_lsoda" ? [ "F01", "F02" ] : [ "F03", "F04" ]));
  }
  const extraCitation = !presetObj && isoCitation && !isoCitation.includes("Custom")
    ? `\n    <li>${escapeHtml(isoCitation)}</li>` : "";
  const refsList = [ ...new Set(refIds) ].map(id => `<li>${refHtml(id)}</li>`).join("\n    ") + extraCitation;
  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Dynamic Column Breakthrough Report - ${caseName}</title>\n  <style>{{KATEX_CSS_PLACEHOLDER}}</style>\n<style>\n  .noteref { color:${RC.accent}; text-decoration:none; font-weight:700; }
  .noteref:hover { text-decoration:underline; }
  .mb-note { scroll-margin-top:12px; }
  .mb-note:target { background:${RC.wash}; border-left:3px solid ${RC.accent}; padding:6px 10px; }
  body { font-family: Georgia, 'Times New Roman', serif; max-width: 980px; margin: 40px auto; padding: 0 24px; color:#1a1a1a; line-height:1.6; }\n  h1 { font-size: 24px; border-bottom: 3px solid ${RC.accent}; padding-bottom: 10px; letter-spacing:-0.2px; }\n  h2 { font-size: 17px; color: ${RC.ink}; margin-top: 32px; border-bottom: 1px solid #dcdce6; padding-bottom: 4px; }\n  h3 { font-size: 14px; margin-top: 22px; color:#16161d; }\n  .pnote { font-size: 12px; color: #555; margin: 6px 0 10px; line-height:1.6; }\n  .eqbox { background:#f8f8fb; border:1px solid #e4e4ec; border-left:3px solid ${RC.accent}; border-radius:4px; padding:4px 14px; margin:10px 0 12px; overflow-x:auto; }\n  .meta { color: #666; font-size: 13px; margin-bottom: 24px; }\n  table.rt { width:100%; border-collapse: collapse; margin: 10px 0 20px; font-size: 13px; }\n  table.rt th, table.rt td { border: 1px solid #ddd; padding: 6px 10px; text-align: left; }\n  table.rt th { background: #efeff5; color:${RC.ink}; }\n  table.rt td:nth-child(2), table.rt td:nth-child(3) { font-family: 'Courier New', monospace; }\n  .chartgrid { display: block; margin: 18px 0; }\n  .chartcell { margin-bottom: 24px; }\n  .chartcell img { width: 100%; height: auto; display: block; border: 1px solid #ddd; border-radius: 4px; }\n  .chartcell .cap { font-size: 12px; color: #666; text-align: center; margin-top: 4px; }\n  .refs { font-size: 12.5px; }\n  .refs li { margin-bottom: 8px; }\n  .insight-note { font-size: 11.5px; color: #3a3a48; margin-top: 9px; line-height: 1.55; border-top: 1px dashed #dadae4; padding-top: 8px; text-align: justify; }\n  .insight-note b { color: ${RC.ink}; }\n  .insight-summary { font-size: 13px; color: #1a1a1a; background: #f3f3f9; border-left: 3px solid ${RC.accent}; padding: 10px 14px; margin: 12px 0 20px; line-height: 1.6; }\n  .insight-summary b { color: ${RC.ink}; }\n  .footer-note { margin-top: 40px; padding-top: 16px; border-top: 1px solid #ccc; font-size: 11px; color: #888; }\n  @media print { .no-print { display: none !important; } }\n  .katex { font-size: 1em; }\n  @media print { body { margin: 0.5in; max-width: none; padding: 0; }  h2 { break-after: avoid; } .chartcell { break-inside: avoid; } }\n</style></head>\n<body>\n  <div style="text-align:right" class="no-print"><button onclick="window.print()" style="padding:8px 16px;background:${RC.accent};color:#fff;border:none;border-radius:6px;font-size:13px;cursor:pointer;box-shadow:0 2px 6px rgba(0,0,0,0.2)">💾 Save as PDF</button></div>\n  <h1>Dynamic Column Breakthrough Simulation Report</h1>\n  <div class="meta">Case: <b>${caseName}</b>; generated ${dateStr}; mode: ${mode}</div>\n\n  ${buildSummaryHtml(rep, meta, out, mode)}<h2>1. Operating Conditions</h2>\n  <table class="rt">\n    <tr><th>Parameter</th><th>Value</th><th>Unit</th></tr>\n    <tr><td>Feed flow rate, \\(Q_{feed}\\)</td><td>${inp.flowInputMode === "v0" ? `set by \\(v_0\\) = ${inp.v0_input} m/s` : inp.Q_Feed}${meta && meta.Q_Feed && (inp.Q_unit || "SLPM") !== "SLPM" ? ` (= ${meta.Q_Feed.toPrecision(5)} SLPM)` : ""}</td><td>${inp.flowInputMode === "v0" ? "-" : qUnitLabel(inp.Q_unit || "SLPM") + (inp.Q_unit && Q_UNITS[inp.Q_unit] && Q_UNITS[inp.Q_unit].ref ? ` @ ${inp.Q_Tref} °C, ${inp.Q_Pref} atm` : "")}</td></tr>\n    <tr><td>Feed mole fraction, Comp 1</td><td>${inp.y_Feed}</td><td>-</td></tr>\n    <tr><td>Feed temperature</td><td>${inp.T_Feed}</td><td>°C</td></tr>\n    <tr><td>Feed pressure</td><td>${inp.P_Feed}</td><td>bar</td></tr>\n    <tr><td>Ambient temperature</td><td>${inp.T_ambient}</td><td>°C</td></tr>\n    <tr><td>Grid resolution, \\(N_{grid}\\)</td><td>${inp.N_grid}</td><td>-</td></tr>\n    <tr><td>Simulated duration</td><td>${inp.t_run}</td><td>s</td></tr>\n    <tr><td>Integrator</td><td>${meta && meta.solver ? meta.solver.label : "SUNDIALS CVODE"}${meta && meta.solver && meta.solver.fallback ? " <b>(fallback - the primary solver did not converge; this run is unconstrained, read the mass balance)</b>" : ""}</td><td>-</td></tr>\n    <tr><td>Inlet boundary</td><td>${(meta && meta.inletBC ? meta.inletBC : inp.inletBC) === "molar" ? "molar flow fixed (mass-flow controller)" : "velocity fixed (Haghpanah 2013)"}</td><td>-</td></tr>\n    <tr><td>Thermal mode</td><td>${thermalModeLabel(meta && meta.thermalMode ? meta.thermalMode : inp.thermalMode)}</td><td>-</td></tr>\n  </table>\n\n  <h3>Column geometry &amp; thermal properties</h3>\n  <table class="rt">\n    <tr><th>Parameter</th><th>Value</th><th>Unit</th></tr>\n    <tr><td>Column length</td><td>${inp.L_column}</td><td>m</td></tr>\n    <tr><td>Column inner / outer radius</td><td>${inp.r_in} / ${inp.r_out}</td><td>m</td></tr>\n    <tr><td>Bed voidage / particle porosity</td><td>${inp.epsilon} / ${inp.epsilon_p}</td><td>-</td></tr>\n    <tr><td>Particle radius</td><td>${inp.r_p}</td><td>mm</td></tr>\n    <tr><td>Tortuosity</td><td>${inp.tort}</td><td>-</td></tr>\n    <tr><td>Particle density / adsorbent heat capacity</td><td>${inp.rho_s} / ${inp.Cp_s}</td><td>kg/m³ / J/(kg·K)</td></tr>\n    <tr><td>Gas heat capacity</td><td>${inp.Cp_gas}</td><td>J/(mol·K)</td></tr>\n    <tr><td>Gas viscosity</td><td>${inp.mu}</td><td>Pa·s</td></tr>\n    <tr><td>Effective gas thermal conductivity, \\(k_z\\)</td><td>${inp.k_z}</td><td>W/(m·K)</td></tr>\n    <tr><td>Heat transfer coeff., \\(h_{in}\\) / \\(h_{out}\\)</td><td>${inp.h_in} / ${inp.h_out}</td><td>W/(m²·K)</td></tr>\n    <tr><td>Wall density / heat capacity / conductivity</td><td>${inp.rho_w} / ${inp.Cp_w} / ${inp.k_w}</td><td>kg/m³, J/(kg·K), W/(m·K)</td></tr>\n    <tr><td>Gas pair (Fuller-Schettler-Giddings diffusivity)</td><td>${inp.gas1} / ${inp.gas2}</td><td>-</td></tr>\n    <tr><td>Molecular diffusivity \\(D_m\\)</td><td>${dmModeLabel(meta && meta.dmMode ? meta.dmMode : inp.dmMode, parseFloat(meta && meta.dmMode ? meta.Dm_custom : inp.Dm_custom))}</td><td>-</td></tr>\n    <tr><td>Axial dispersion correlation</td><td>${typeof DISP_MODELS !== "undefined" && DISP_MODELS[inp.dispModel] ? dispLabel(inp.dispModel, parseFloat(inp.DL_custom)) : (inp.dispModel || "-")}</td><td>-</td></tr>\n  </table>\n\n  <h2>2. Isotherm Model</h2>\n  <p style="font-size:13px">Parameter source: <b>${typeof PRESETS !== "undefined" && PRESETS[inp.presetSel] ? PRESETS[inp.presetSel].label : "user-entered (not a bundled preset)"}</b>${isoCitation ? " - " + isoCitation : ""}</p>\n  ${[ 1, 2 ].map(i => {
    const st = rep.compState[i];
    const schema = typeof MODELS !== "undefined" && MODELS[st.model] ? MODELS[st.model].schema : null;
    const rows = schema ? schema.map(f => {
      const affMatch = typeof AFF_FIELDS !== "undefined" && AFF_FIELDS[st.model] ? AFF_FIELDS[st.model].find(af => af.key === f.key) : null;
      const unit = affMatch && typeof affUnitLabel === "function" ? affUnitLabel(st.basis, affMatch.n) : f.unit;
      const val = st.params[f.key] !== undefined ? st.params[f.key] : f.default;
      return `<tr><td>${f.label}</td><td>${fmtParam(val)}</td><td>${unit}</td></tr>`;
    }).join("") : `<tr><td colspan="3">${JSON.stringify(st.params)}</td></tr>`;
    const eq = typeof MODEL_EQ !== "undefined" ? MODEL_EQ[st.model] : null;
    const note = typeof MODEL_NOTE !== "undefined" ? MODEL_NOTE[st.model] : null;
    return `<h3>Component ${i}: ${schema && typeof MODELS !== "undefined" ? MODELS[st.model].label : st.model}</h3>\n    ${eq ? `<div class="eqbox">$$${eq}$$</div>` : ""}\n    <p class="pnote">Affinity basis: <b>${basisLabel(st.basis)}</b>. Affinity constants carry the van't Hoff temperature dependence \\(b(T)=b_0\\exp\\left(-\\Delta ${heatSym(st.basis)}/RT\\right)\\), with \\(\\Delta ${heatSym(st.basis)}\\) as tabulated.${heatSym(st.basis) === "U" ? " On a concentration basis every energy is an internal energy and is used as such by the energy balance; none is converted to an enthalpy." : ""}${note ? " " + note : ""}</p>\n    <table class="rt"><tr><th>Parameter</th><th>Value</th><th>Unit</th></tr>${rows}</table>\n    <p class="pnote">Isosteric ${heatSym(st.basis) === "U" ? "internal energy" : "heat"} of adsorption: <b>${heatCfgLabel(st.heatCfg, st.basis)}</b></p>`;
  }).join("")}\n  ${mixingRuleHtml(rep, meta, inp, mode)}\n\n  <h2>3. Mass Transfer Model</h2>\n  ${(() => {
    let mtcHtml = "";
    try {
      const y_Feed = yFeedEff(), T_Feed = gv("T_Feed") + T_std, P_Feed = gv("P_Feed") * 1e5;
      const comp1 = compParamsForCalc(1), comp2 = compParamsForCalc(2);
      const P_bar = P_Feed / 1e5;
      const iast = iastSolve([ comp1, comp2 ], [ y_Feed, 1 - y_Feed ], P_bar, T_Feed);
      const Q1 = iast.qAds[0], Q2 = iast.qAds[1];
      const C1 = P_Feed * y_Feed / (R_gas * T_Feed), C2 = P_Feed * (1 - y_Feed) / (R_gas * T_Feed);
      const g1 = document.getElementById("gas1").value, g2 = document.getElementById("gas2").value;
      const M1 = GASES[g1].mw, M2 = GASES[g2].mw;
      const Dm = feedDm(T_Feed, P_Feed, M1, M2, GASES[g1].dv, GASES[g2].dv);
      const rho_s = gv("rho_s"), Rp = gv("r_p") * 1e-3, eps_p = gv("epsilon_p"), tort = gv("tort"), mu = gv("mu");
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
      const mtcArgs = [ Dm, T_Feed, P_Feed, Rp, eps_p, tort, mu, v0, Q1, Q2, C1, C2, rho_s, r_pore, Dc1, Rc1, Dc2, Rc2, useKnudsenSolo, M1, M2, kLDF1, kLDF2, INERT_GASES.has(g1), INERT_GASES.has(g2) ];
      const {K1, K2} = computeMTC(mtcMode, resFlags, ...mtcArgs);
      const modeLabels = {
        macropore: "Macropore diffusion only",
        film: "External film only",
        micropore: "Micropore (crystal) diffusion only",
        combined: "Combined resistances-in-series",
        constant: "Constant LDF (user-specified, bypasses all diffusivity estimates)"
      };
      let chosenHtml = `<p style="font-size:13px">Mode: <b>${modeLabels[mtcMode] || mtcMode}</b></p>`;
      if (mtcMode === "constant") {
        chosenHtml += `<table class="rt"><tr><th>Component</th><th>\\(k_{LDF}\\)</th><th>Unit</th></tr>\n          <tr><td>Comp 1</td><td>${fmtExp(K1, 3)}</td><td>1/s</td></tr>\n          <tr><td>Comp 2</td><td>${fmtExp(K2, 3)}</td><td>1/s</td></tr></table>\n          <p style="font-size:12px;color:#666">Directly entered per component - no diffusivity, particle-size, or film-coefficient estimate is used.</p>`;
      } else {
        const active = mtcMode === "combined" ? Object.entries(resFlags).filter(([k, v]) => v).map(([k]) => k).filter(k => k !== "knudsen") : [ mtcMode === "macropore" ? "macro" : mtcMode ];
        chosenHtml += `<p style="font-size:12.5px;color:#666">Active resistance(s): <b>${active.map(a => ({
          film: "film",
          macro: "macropore",
          micro: "micropore"
        }[a] || a)).join(", ")}</b>${(mtcMode === "combined" ? resFlags.knudsen && resFlags.macro : mtcMode === "macropore" && useKnudsenSolo) ? " (macropore diffusion: molecular and Knudsen in series, Bosanquet)" : ""}</p>\n        <table class="rt">\n          <tr><th>Component</th><th>\\(q^{*}\\) at feed (${mixRuleName(rep)})</th><th>Combined \\(k_{LDF}\\)</th></tr>\n          <tr><td>Comp 1</td><td>${Q1.toFixed(4)} mol/kg</td><td>${fmtExp(K1, 3)} 1/s</td></tr>\n          <tr><td>Comp 2</td><td>${Q2.toFixed(4)} mol/kg</td><td>${fmtExp(K2, 3)} 1/s</td></tr>\n        </table>`;
        if (mtcMode === "combined") {
          const only = flag => computeMTC("combined", {
            film: false,
            macro: false,
            knudsen: false,
            micro: false,
            [flag]: true,
            ...flag === "macro" ? {
              knudsen: resFlags.knudsen
            } : {}
          }, ...mtcArgs);
          const rows = [];
          if (resFlags.film) rows.push([ "Film", only("film") ]);
          if (resFlags.macro) rows.push([ `Macropore${resFlags.knudsen ? " (+Knudsen)" : ""}`, only("macro") ]);
          if (resFlags.micro) rows.push([ "Micropore", only("micro") ]);
          chosenHtml += `\n        <h3>Individual resistance breakdown (isolated, as if acting alone)</h3>\n        <table class="rt">\n          <tr><th>Resistance</th><th>Comp 1 \\(k\\) alone</th><th>Comp 2 \\(k\\) alone</th></tr>\n          ${rows.map(([label, r]) => `<tr><td>${label}</td><td>${fmtExp(r.K1, 3)} 1/s</td><td>${fmtExp(r.K2, 3)} 1/s</td></tr>`).join("")}\n        </table>\n        <p style="font-size:12px;color:#666">In series, the <b>smallest</b> individual \\(k\\) - the largest resistance - controls the combined rate above. Comparing these rows identifies the rate-limiting transport step for this material at these conditions, rather than inferring it from the model selection.</p>`;
        }
      }
      const eqOn = mtcMode === "constant" ? null : new Set(mtcMode === "combined" ? Object.keys(resFlags).filter(k => resFlags[k] && k !== "knudsen") : [ mtcMode === "macropore" ? "macro" : mtcMode === "micropore" ? "micro" : mtcMode ]);
      mtcHtml = chosenHtml + ldfSeriesEqHtml(eqOn, mtcMode === "constant");
    } catch (e) {
      mtcHtml = `<p style="color:#475569">Mass transfer coefficient detail unavailable (${e.message}).</p>` + ldfSeriesEqHtml(null, false);
    }
    return mtcHtml;
  })()}\n  <p style="font-size:12.5px;color:#333">The overall LDF rate constant follows the resistances-in-series (Glueckauf) approximation shown above, where each term is the mass-transfer resistance of one transport step (external film around the\n    particle, diffusion through the macropores between crystals, and diffusion within the crystal\n    micropores), added in series because gas must cross all three in sequence to reach an adsorption\n    site. \\(q^*/c\\) converts the fluid-phase driving force the film and macropore steps see into the\n    equivalent adsorbed-phase driving force the LDF model tracks, since \\(q^*\\) (mol/kg adsorbent) is\n    normally far larger than \\(c\\) (mol/m³ gas) - this ratio weights the film and macropore\n    terms against the micropore term. \\(k_f\\) is the external film coefficient, \\(\\mathrm{Sh} = 2.0 + 1.1\\,\\mathrm{Sc}^{1/3}\\mathrm{Re}^{0.6}\\) for\n    \\(3 \\lt \\mathrm{Re} \\lt 10^4\\) (Wakao &amp; Funazkri 1978; Ruthven Eq. 7.16), whose calibration presumes \\(D_L\\)\n    is estimated consistently - Ruthven Eq. 7.11 for a strongly favourable isotherm, which is this app's default; \\(D_p\\) is the effective macropore diffusivity (molecular, optionally combined with\n    Knudsen diffusion via the Bosanquet equation); \\(D_c\\) is the micropore (intracrystalline)\n    diffusivity, entered directly per component since it is not predictable from first principles.</p>\n  <p style="font-size:12px;color:#666">Linear driving force (LDF) formulation per Ruthven (1984), Ch. 8 (Glueckauf approximation), with film/macropore/micropore resistance correlations as compiled in Wilkins, Rajendran &amp; Farooq (2021).</p>\n\n  <h2>4. Governing Equations</h2>
  <p style="font-size:12.5px;color:#333">Solved in dimensionless form, with \\(Z=z/L\\), \\(\\tau=t/(L/v_0)\\), \\(P\\equiv P/P_0\\), \\(T\\equiv T/T_0\\), \\(v\\equiv v/v_0\\) and \\(x_i=q_i/q_{s,0}\\). The equations as implemented. The discretisation is finite volume with WENO reconstruction at the cell faces, and the resulting \\(6N\\) coupled ODEs are integrated in time by ${meta && meta.solver ? meta.solver.label : "SUNDIALS CVODE"}${meta && meta.solver && meta.solver.fallback ? " - a FALLBACK tier. The primary integrator did not converge on this case, and the fallback tiers do not enforce the non-negativity constraints on loadings and mole fractions that SUNDIALS CVODE applies as a solver constraint, so read section 6 before quoting these numbers." : " (implicit BDF, sparse SuperLU_MT), which applies non-negativity of the loadings and mole fractions as a solver constraint."}</p>
  <table class="rt">
    <tr><th style="width:26%">Balance</th><th>Equation</th></tr>
    <tr><td>Component 1, gas phase</td><td>$$\\frac{\\partial y_1}{\\partial\\tau}=\\frac{T}{Pe_a P}\\frac{\\partial}{\\partial Z}\\!\\left(\\frac{P}{T}\\frac{\\partial y_1}{\\partial Z}\\right)-\\frac{T}{P}\\frac{\\partial}{\\partial Z}\\!\\left(\\frac{y_1 P v}{T}\\right)-\\psi\\frac{T}{P}\\frac{\\partial x_1}{\\partial\\tau}-\\frac{y_1}{P}\\frac{\\partial P}{\\partial\\tau}+\\frac{y_1}{T}\\frac{\\partial T}{\\partial\\tau}$$</td></tr>
    <tr><td>Overall mass (total pressure)</td><td>$$\\mathcal{R}_P=-T\\frac{\\partial}{\\partial Z}\\!\\left(\\frac{Pv}{T}\\right)-\\psi T\\left(\\frac{\\partial x_1}{\\partial\\tau}+\\frac{\\partial x_2}{\\partial\\tau}\\right)$$</td></tr>
    <tr><td>Column energy</td><td>$$\\mathcal{R}_T=\\omega_1\\frac{\\partial^2 T}{\\partial Z^2}-\\omega_2\\frac{\\partial (Pv)}{\\partial Z}-\\omega_3 T\\left(\\frac{\\partial x_1}{\\partial\\tau}+\\frac{\\partial x_2}{\\partial\\tau}\\right)+\\sigma_1\\frac{\\partial x_1}{\\partial\\tau}+\\sigma_2\\frac{\\partial x_2}{\\partial\\tau}-\\omega_4\\left(T-T_w\\right)$$</td></tr>
    <tr><td>\\(P\\) and \\(T\\) decoupling</td><td>$$\\frac{\\partial P}{\\partial\\tau}=\\frac{\\mathcal{R}_P+(P/T)\\mathcal{R}_T}{1+P\\omega_2/T},\\qquad \\frac{\\partial T}{\\partial\\tau}=\\frac{\\mathcal{R}_T-\\omega_2\\mathcal{R}_P}{1+P\\omega_2/T}$$</td></tr>
    <tr><td>Wall energy</td><td>$$\\frac{\\partial T_w}{\\partial\\tau}=\\pi_1\\frac{\\partial^2 T_w}{\\partial Z^2}+\\pi_2\\left(T-T_w\\right)-\\pi_3\\left(T_w-T_{amb}\\right)$$</td></tr>
    <tr><td>Mass transfer (LDF)</td><td>$$\\frac{\\partial x_i}{\\partial\\tau}=K_i\\frac{L}{v_0}\\left(x_i^{*}-x_i\\right),\\qquad \\frac{1}{K_i}=\\frac{R_p}{3k_f}\\frac{q_i^{*}}{c_i}+\\frac{R_p^2}{15\\varepsilon_p D_p}\\frac{q_i^{*}}{c_i}+\\frac{r_c^2}{15D_c}$$</td></tr>
    <tr><td>Momentum (Ergun)</td><td>$$A\\,v+B\\,v\\left|v\\right|=-\\frac{\\partial P}{\\partial Z}$$ <span style="font-size:11.5px;color:#666">Viscous (Blake-Kozeny) plus inertial (Burke-Plummer). With the inertial term disabled this reduces to Darcy, \\(v=-A^{-1}\\partial P/\\partial Z\\).</span></td></tr>
    <tr><td>Equilibrium \\(x_i^{*}\\)</td><td><span style="font-size:12px">This run: ${rep.isothermMode === "competitive" ? `${mixRuleName(rep)} competitive mixing` : "IAST (Myers &amp; Prausnitz) over the selected pure-component isotherms"}. Equations in section 2.</span></td></tr>
  </table>
  <h3>Dimensionless groups</h3>
  <p style="font-size:12.5px;color:#333">Every group below is formed from the run's own inputs; the numerical values for this run are in section 5. \\(\\Lambda\\) is the shared volumetric heat-capacity denominator of the column energy balance, written once here rather than repeated in four rows:</p>
  $$\\Lambda=\\rho_s C_{p,s}+\\rho_s C_{p,ads}\\,q_{s,0}\\left(x_1+x_2\\right)$$
  <table class="rt">
    <tr><th style="width:12%">Group</th><th style="width:44%">Definition</th><th>Meaning</th></tr>
    <tr><td>\\(\\psi\\)</td><td>\\(\\dfrac{R T_0\\rho_s q_{s,0}}{P_0}\\dfrac{1-\\varepsilon}{\\varepsilon}\\)</td><td>Adsorbed-phase coupling: converts solid-phase uptake into the equivalent gas-phase mole change.</td></tr>
    <tr><td>\\(Pe_a\\)</td><td>\\(\\dfrac{v_0 L}{D_L}\\), &nbsp; \\(D_L=\\gamma_1 D_m+\\tfrac{1}{2}d_p v_0\\)</td><td>Axial mass Péclet number; sets the strength of the dispersion term and is evaluated per cell from the local \\(D_m\\). \\(\\gamma_1\\) comes from the correlation selected for this run (section 1); the eddy term is \\(\\gamma_2=0.5\\).</td></tr>
    <tr><td>\\(Pe_h\\)</td><td>\\(\\dfrac{\\varepsilon v_0 L C_{p,gas}}{k_z}\\dfrac{P}{T}\\)</td><td>Axial thermal Péclet number, used in the inlet half-cell temperature boundary condition.</td></tr>
    <tr><td>\\(\\omega_1\\)</td><td>\\(\\dfrac{k_z}{(1-\\varepsilon)v_0 L\\,\\Lambda}\\)</td><td>Axial conduction through the bed.</td></tr>
    <tr><td>\\(\\omega_2\\)</td><td>\\(\\dfrac{C_{p,gas}P_0}{R T_0}\\dfrac{\\varepsilon}{1-\\varepsilon}\\dfrac{1}{\\Lambda}\\)</td><td>Compression / convective enthalpy work carried by the flowing gas.</td></tr>
    <tr><td>\\(\\omega_3\\)</td><td>\\(\\dfrac{C_{p,ads}q_{s,0}\\rho_s}{\\Lambda}\\)</td><td>Sensible heat of the adsorbed phase as loading changes.</td></tr>
    <tr><td>\\(\\omega_4\\)</td><td>\\(\\dfrac{2h_{in}L}{r_{in}v_0(1-\\varepsilon)\\Lambda}\\)</td><td>Bed-to-wall heat transfer.</td></tr>
    <tr><td>\\(\\sigma_i\\)</td><td>\\(-\\dfrac{\\Delta H_i\\,q_{s,0}\\rho_s}{T_0\\,\\Lambda}\\)</td><td>Heat of adsorption released (or absorbed) by component \\(i\\). Negative \\(\\Delta H_i\\) gives \\(\\sigma_i>0\\), i.e. an exotherm on adsorption.</td></tr>
    <tr><td>\\(\\pi_1\\)</td><td>\\(\\dfrac{k_w}{\\rho_w C_{p,w}v_0 L}\\)</td><td>Axial conduction along the wall.</td></tr>
    <tr><td>\\(\\pi_2\\)</td><td>\\(\\dfrac{2r_{in}h_{in}L}{(r_{out}^2-r_{in}^2)\\rho_w C_{p,w}v_0}\\)</td><td>Bed-to-wall transfer, as seen by the wall.</td></tr>
    <tr><td>\\(\\pi_3\\)</td><td>\\(\\dfrac{2r_{out}h_{out}L}{(r_{out}^2-r_{in}^2)\\rho_w C_{p,w}v_0}\\)</td><td>Wall-to-ambient loss. With \\(\\pi_2\\) and the wall heat capacity, this sets the thermal time constant that outlasts the concentration front.</td></tr>
    <tr><td>\\(A\\)</td><td>\\(\\kappa^{-1}\\), &nbsp; \\(\\kappa=\\dfrac{4}{150}\\dfrac{\\varepsilon^2 r_p^2 P_0}{\\mu v_0 L(1-\\varepsilon)^2}\\)</td><td>Viscous (Blake-Kozeny) coefficient of the momentum balance.</td></tr>
    <tr><td>\\(B\\)</td><td>\\(B_0\\rho_{g,0}\\dfrac{P}{T}\\), &nbsp; \\(B_0=\\dfrac{1.75(1-\\varepsilon)}{\\varepsilon^3 d_p}\\varepsilon^2\\dfrac{v_0^2L}{P_0}\\)</td><td>Inertial (Burke-Plummer) coefficient. The \\(\\varepsilon^2\\) converts the standard superficial-velocity form to this code's interstitial convention. \\(B=0\\) selects pure Darcy.</td></tr>
  </table>

  <h3>Nomenclature</h3>
  <table class="rt">
    <tr><th style="width:16%">Symbol</th><th style="width:52%">Meaning</th><th>Unit</th></tr>
    <tr><td>\\(z,\\;Z=z/L\\)</td><td>Axial position; dimensionless axial position</td><td>m; -</td></tr>
    <tr><td>\\(t,\\;\\tau=t/(L/v_0)\\)</td><td>Time; dimensionless time</td><td>s; -</td></tr>
    <tr><td>\\(L,\\;N\\)</td><td>Bed length; number of finite-volume cells</td><td>m; -</td></tr>
    <tr><td>\\(v,\\;v_0\\)</td><td>Interstitial velocity (reported as \\(v/v_0\\)); feed reference velocity</td><td>-; m/s</td></tr>
    <tr><td>\\(P,\\;P_0\\)</td><td>Total pressure as \\(P/P_0\\); feed pressure reference</td><td>-; Pa</td></tr>
    <tr><td>\\(T,\\;T_0\\)</td><td>Gas/solid temperature as \\(T/T_0\\); feed temperature reference</td><td>-; K</td></tr>
    <tr><td>\\(T_w,\\;T_{amb}\\)</td><td>Wall temperature; ambient temperature (both scaled by \\(T_0\\))</td><td>-</td></tr>
    <tr><td>\\(y_1,\\;y_2=1-y_1\\)</td><td>Gas-phase mole fractions of components 1 and 2</td><td>-</td></tr>
    <tr><td>\\(q_i,\\;q_i^{*}\\)</td><td>Adsorbed loading; its equilibrium value at the local \\(P,T,y\\)</td><td>mol/kg</td></tr>
    <tr><td>\\(x_i=q_i/q_{s,0}\\)</td><td>Normalised loading (the integrated LDF state)</td><td>-</td></tr>
    <tr><td>\\(q_{s,0}\\)</td><td>Shared normalisation capacity - the larger of the two components' saturation capacities. A pure rescaling: results are identical for any positive choice.</td><td>mol/kg</td></tr>
    <tr><td>\\(c_i\\)</td><td>Gas-phase concentration of component \\(i\\), used in the LDF resistance ratios</td><td>mol/m&#179;</td></tr>
    <tr><td>\\(\\varepsilon,\\;\\varepsilon_p\\)</td><td>Bed voidage; particle (macropore) porosity</td><td>-</td></tr>
    <tr><td>\\(\\rho_s,\\;\\rho_w,\\;\\rho_{g,0}\\)</td><td>Particle (adsorbent), wall and feed-condition gas density</td><td>kg/m&#179;</td></tr>
    <tr><td>\\(C_{p,s},\\;C_{p,w}\\)</td><td>Adsorbent and wall heat capacity</td><td>J/(kg&#183;K)</td></tr>
    <tr><td>\\(C_{p,gas},\\;C_{p,ads}\\)</td><td>Gas and adsorbed-phase heat capacity, <b>molar basis</b>. The model sets \\(C_{p,ads}=C_{p,gas}\\); the energy balance divides by \\(R\\), so both must be molar.</td><td>J/(mol&#183;K)</td></tr>
    <tr><td>\\(k_z,\\;k_w\\)</td><td>Effective axial conductivity of the bed; wall conductivity</td><td>W/(m&#183;K)</td></tr>
    <tr><td>\\(h_{in},\\;h_{out}\\)</td><td>Bed-to-wall and wall-to-ambient heat transfer coefficients</td><td>W/(m&#178;&#183;K)</td></tr>
    <tr><td>\\(r_{in},\\;r_{out}\\)</td><td>Column inner and outer radius</td><td>m</td></tr>
    <tr><td>\\(r_p,\\;d_p=2r_p\\)</td><td>Particle radius; particle diameter</td><td>m</td></tr>
    <tr><td>\\(R_p,\\;r_c\\)</td><td>Macropore (pellet) radius and microporous crystal radius in the LDF resistances</td><td>m</td></tr>
    <tr><td>\\(\\mu\\)</td><td>Gas viscosity</td><td>Pa&#183;s</td></tr>
    <tr><td>\\(D_m,\\;D_L\\)</td><td>Molecular diffusivity (Fuller-Schettler-Giddings); axial dispersion coefficient</td><td>m&#178;/s</td></tr>
    <tr><td>\\(D_p,\\;D_c\\)</td><td>Macropore and micropore (crystal) diffusivity</td><td>m&#178;/s</td></tr>
    <tr><td>\\(k_f\\)</td><td>External film mass-transfer coefficient (Wakao-Funazkri)</td><td>m/s</td></tr>
    <tr><td>\\(K_i\\)</td><td>Overall LDF rate constant for component \\(i\\)</td><td>1/s</td></tr>
    <tr><td>\\(\\Delta H_i\\)</td><td>Heat of adsorption of component \\(i\\), as entered (negative = exothermic)</td><td>J/mol</td></tr>
    <tr><td>\\(R\\)</td><td>Universal gas constant, 8.314</td><td>J/(mol&#183;K)</td></tr>
    <tr><td>\\(\\mathcal{R}_P,\\;\\mathcal{R}_T\\)</td><td>Right-hand sides of the coupled pressure and energy balances, before the algebraic decoupling</td><td>-</td></tr>
  </table>

  <p style="font-size:12px;color:#666"><b>Boundary conditions.</b> Inlet: Danckwerts flux condition on \\(y_1\\) and \\(T\\) evaluated at a half-cell, with the feed velocity fixed at \\(v/v_0=1\\); the half-cell composition is \\(y_{1,1/2}=\\left(y_{1,1}+y_F v\\,Pe_a\\,\\Delta Z/2\\right)/\\left(1+v\\,Pe_a\\,\\Delta Z/2\\right)\\), which returns \\(y_F\\) exactly at steady state. Outlet: zero gradient on \\(y_1\\) and \\(T\\), pressure fixed at the exit reference. The wall is <b>anchored to ambient</b> at both ends through a half-cell, \\(T_{w,1/2}=T_{w,N+1/2}=T_{amb}\\), not insulated - so a short column loses a measurable amount of heat axially through its own end caps, not only radially.</p>

  ${meta ? `<h2>5. Computed Parameters</h2>\n  <table class="rt">\n    <tr><th>Parameter</th><th>Value</th><th>Unit</th><th>Definition</th></tr>\n    ${buildParamsRows(meta).slice(1).map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td><td style="font-size:11px;color:#666">${r[3]}</td></tr>`).join("")}\n  </table>` : ""}\n\n  <h2>6. Results</h2>\n  ${resultsHtml}\n  ${chartsHtml}\n\n  ${expData && expData.hasY && meta && out ? (() => {
    const rows = computeExpValidationRows(expData, out, meta);
    return `\n  <h2>8. Experimental validation</h2>\n  <p class="pnote">Units as read, converted to SLPM and °C: ${escapeHtml(expUnitsNote())}</p>\n  ${expMassBalanceReportHtml()}\n  <h3>Fit against the simulated curves</h3>\n  <p style="font-size:13px">Comparison against uploaded file: <b>${escapeHtml(expData.fileName)}</b> (${expData.t.length} rows), overlaid on the charts above.</p>\n  <table class="rt">\n    <tr><th>Quantity</th><th>RMSE</th><th>MAE</th><th>R²</th><th>N points</th></tr>\n    ${rows.map(([label, m]) => `<tr><td>${label}</td><td>${m.rmse.toFixed(4)}</td><td>${m.mae.toFixed(4)}</td><td>${m.r2 !== null ? m.r2.toFixed(4) : " - "}</td><td>${m.n}</td></tr>`).join("")}\n  </table>\n  <p style="font-size:12px;color:#666">RMSE and MAE are in the same units as the quantity itself (smaller = closer fit). R² of 1.0 is a perfect fit; 0 means the simulation explains no more of the experimental variation than its own mean would. ${rows.length === 0 ? "No overlapping, finite data points were found between the simulation and the uploaded file." : ""}</p>`;
  })() : `\n  <h2>8. Experimental validation</h2>\n  ${expData && expData.hasY ? expMassBalanceReportHtml() : ""}\n  <p class="pnote">${expData && expData.hasY ? `Experimental data ("${escapeHtml(expData.fileName)}") is loaded, but no simulation has been run yet - fit metrics need both.` : "No experimental data was supplied for this case, so no measured-vs-simulated comparison is reported. Upload a measured breakthrough curve on the <b>Experimental validation</b> tab to have RMSE, MAE and R&sup2; reported here."}</p>`}\n\n  <h2>9. References</h2>\n  <ol class="refs">\n    ${refsList}\n  </ol>\n\n  <div class="footer-note">\n    Generated by the Dynamic Column Breakthrough Simulator, built by Muthukrishnan Anand and Claude. Software MIT-licensed; documentation CC BY 4.0.\n    For educational use - outputs should always be validated against your own data and reviewed with engineering judgement\n    before use in any design or decision-making context.\n  </div>\n</body></html>`;
  /**
   * Returns cached KaTeX CSS with relative url() paths made absolute.
   *
   * Inputs:
   *   none
   * Outputs:
   *   css : string - KaTeX stylesheet text
   */
  function extractKatexCss() {
    const cssBase = new URL(KATEX_CSS_HREF, document.baseURI);
    return (window.KATEX_CSS || "").replace(/url\((?!['"]?data:)['"]?([^'")]+)['"]?\)/g, (m, path) => `url('${new URL(path, cssBase).href}')`);
  }
  /**
   * Pre-renders $$...$$ and \(...\) TeX in a string with KaTeX.
   * Leaves the source unchanged if KaTeX is missing or an expression fails.
   *
   * Inputs:
   *   str : string - HTML containing TeX delimiters
   * Outputs:
   *   html : string - HTML with rendered math
   */
  function renderLatexToHtml(str) {
    if (typeof katex === "undefined") return str;
    const render = (expr, display) => {
      try {
        return katex.renderToString(expr, { throwOnError: false, displayMode: display });
      } catch (e) {
        return null;
      }
    };
    return str
      .replace(/\$\$([\s\S]+?)\$\$/g, (m, e) => render(e, true) || m)
      .replace(/\\\((.+?)\\\)/g, (m, e) => render(e, false) || m);
  }
  let finalHtml = html.replace("{{KATEX_CSS_PLACEHOLDER}}", extractKatexCss());
  finalHtml = renderLatexToHtml(finalHtml);
  const blob = new Blob([ finalHtml ], {
    type: "text/html"
  });
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank");
  log("Formatted report generated in a new tab - use your browser's Print (Ctrl/Cmd+P) to save as PDF.", "ok");
  showToast("Report opened in a new tab - use Print to save as PDF");
}

const CASE_MAX_BYTES = 100 * 1024 * 1024;

/**
 * Reports a failed case load in the log and a toast.
 *
 * Inputs:
 *   msg : string - error message
 * Outputs:
 *   void - logs error and shows toast
 */
function caseFileFail(msg) {
  log("Load Case failed: " + msg, "err");
  showToast(msg, "err");
}

/**
 * Checks that parsed JSON is a case from this app (object with >=3 known inputs).
 *
 * Inputs:
 *   report : any - parsed JSON
 * Outputs:
 *   problem : string|null - reason it is not a case; null if OK
 */
function looksLikeCaseFile(report) {
  if (!report || typeof report !== "object" || Array.isArray(report)) {
    return "that file is not a saved case (the JSON is not an object)";
  }
  if (!report.inputs || typeof report.inputs !== "object" || Array.isArray(report.inputs)) {
    return "that JSON has no \"inputs\" section, so it is not a case saved by this app";
  }
  const known = ["Q_Feed", "y_Feed", "T_Feed", "P_Feed", "L_column", "N_grid", "t_run"];
  const hits = known.filter(k => report.inputs[k] !== undefined).length;
  if (hits < 3) {
    return "that file has an \"inputs\" section, but none of the fields this app uses - "
      + "it was probably saved by something else";
  }
  return null;
}

/**
 * File-input handler: size-checks (100 MB), reads, parses, validates, applies a case.
 *
 * Inputs:
 *   evt : Event - change event of the file input
 * Outputs:
 *   void - applies the case to the UI; clears the input
 */
function loadReportFile(evt) {
  const input = evt.target;
  const file = input.files[0];
  if (!file) return;


  // Clearing the input lets the same file be re-picked; done only after the read has
  // been handed the File; clearing first can invalidate the handle.
  const release = () => { try { input.value = ""; } catch (e) {} };
  if (file.size > CASE_MAX_BYTES) {
    release();
    return caseFileFail(`That file is ${(file.size / 1048576).toFixed(0)} MB, well beyond `
      + `any saved case (limit ${CASE_MAX_BYTES / 1048576} MB).`);
  }
  const reader = new FileReader;
  reader.onerror = () => {
    release();
    caseFileFail("The file could not be read. It may be open in another program, or on a "
      + "drive that is no longer available.");
  };
  reader.onload = () => {
    release();
    let report;
    try {
      report = JSON.parse(reader.result);
    } catch (e) {
      return caseFileFail(`That file is not valid JSON (${e.message}). Nothing was changed.`);
    }
    const wrong = looksLikeCaseFile(report);
    if (wrong) return caseFileFail(wrong + ". Nothing was changed.");
    try {
      applyReport(report);
    } catch (e) {
      log(`The case file was readable but could not be applied in full: ${e.message}. `
        + "Some inputs may have changed - check them before running.", "err");
      showToast("Case file only partly applied - check the inputs", "err");
    }
  };
  reader.readAsText(file);
}

/**
 * Reads the Case Library array from localStorage; [] on error or bad data.
 *
 * Inputs:
 *   none
 * Outputs:
 *   lib : object[] - library entries
 */
function libRead() {
  try {
    const v = JSON.parse(localStorage.getItem(LIB_KEY) || "[]");
    return Array.isArray(v) ? v : [];
  } catch (e) {
    return [];
  }
}

/**
 * Writes the Case Library array to localStorage.
 *
 * Inputs:
 *   lib : object[] - library entries
 * Outputs:
 *   ok : boolean - false if storage is full/blocked
 */
function libWrite(lib) {
  try {
    localStorage.setItem(LIB_KEY, JSON.stringify(lib));
    return true;
  } catch (e) {
    console.warn("Case library write failed", e);
    return false;
  }
}

/**
 * Deletes the Case Library from localStorage and re-renders it.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - clears library, updates #libList, toasts
 */
function clearLibrary() {
  try {
    localStorage.removeItem(LIB_KEY);
  } catch (e) {}
  renderLibrary();
  showToast("Case library cleared");
}

/**
 * Renders the Case Library entries (or an empty-state tip) into #libList.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #libList
 */
function renderLibrary() {
  const el = document.getElementById("libList");
  const lib = libRead();
  if (lib.length === 0) {
    el.innerHTML = '<div class="tip">No saved cases yet. Use "Save Case (.json)" in the header.</div>';
    return;
  }
  el.innerHTML = lib.map(item => `\n    <div class="lib-item">\n      <div>\n        <div>${escapeHtml(item.name)}</div>\n        <div class="lib-meta">${item.mode === "des" ? "Desorption" : "Adsorption"}, saved ${new Date(item.savedAt).toLocaleString()}; ${item.hasResults ? "results in " + escapeHtml(item.file || "the saved .json") : "inputs only"}</div>\n      </div>\n      <div class="lib-actions">\n        <button class="lib-btn" onclick='loadFromLibrary("${item.id}")'>Load</button>\n        <button class="lib-btn del" onclick='deleteFromLibrary("${item.id}")'>Delete</button>\n      </div>\n    </div>`).join("")
    + `\n    <div class="tip" style="margin-top:8px">The library keeps inputs only, so it cannot fill your browser storage. Charts live in the .json file each entry names - reopen it with <b>Load Case</b>.\n      <button class="lib-btn del" style="margin-left:8px" onclick="clearLibrary()">Clear library</button>\n    </div>`;
}

/**
 * Applies a library entry's inputs; tells the user to reload the .json for charts.
 *
 * Inputs:
 *   id : string - library entry id
 * Outputs:
 *   void - applies case inputs; toasts/logs
 */
function loadFromLibrary(id) {
  const item = libRead().find(x => x.id === id);
  if (!item) {
    showToast("That entry is no longer in the library", "err");
    return renderLibrary();
  }
  applyReport(item.data);
  if (item.hasResults && item.file) {
    log(`Inputs restored from "${item.name}". The library stores inputs only - open `
      + `${item.file} with Load Case to bring the saved charts back without re-running.`, "info");
    showToast(`Inputs restored - click Run, or Load Case "${item.file}" for the saved charts`);
  } else {
    showToast("Inputs restored - click Run to simulate");
  }
}

/**
 * Removes one entry from the Case Library and re-renders it.
 *
 * Inputs:
 *   id : string - library entry id
 * Outputs:
 *   void - updates localStorage and #libList
 */
function deleteFromLibrary(id) {
  libWrite(libRead().filter(x => x.id !== id));
  renderLibrary();
}
