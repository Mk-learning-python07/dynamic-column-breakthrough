// Results rendering: chart specs for every result series, experimental overlays, the mass-balance and computed-
// parameter tables, and the CSV export.
const chartSpecs = {};

/**
 * Converts Chart.js-style datasets into plot-engine line objects.
 * Drops non-finite points and datasets left empty; maps dash/marker/hollow styling.
 *
 * Inputs:
 *   data : object - {datasets:[{label,data:[{x,y}],borderColor,borderDash,...}]}
 * Outputs:
 *   lines : object[] - [{x,y,color,label,dash,noLine,markers,hollow}] per non-empty set
 */
function toMpLines(data) {
  return (data.datasets || []).map(d => {
    const pts = (d.data || []).filter(p => p && isFinite(p.x) && p.y !== null && isFinite(p.y));
    return {
      x: pts.map(p => p.x),
      y: pts.map(p => p.y),
      color: d.borderColor,
      label: d.label,
      dash: d.borderDash && d.borderDash.length ? "dashed" : undefined,
      noLine: d.showLine === false,
      markers: d.showLine === false || d.pointRadius > 0,
      hollow: !!d.hollow
    };
  }).filter(l => l.x.length);
}

/**
 * Maximum of an array by explicit loop (safe for arrays too long for spread).
 *
 * Inputs:
 *   arr : number[] - values to scan
 * Outputs:
 *   m : number - largest value; -Infinity if empty
 */
function arrMax(arr) {
  let m = -Infinity;
  for (let i = 0; i < arr.length; i++) if (arr[i] > m) m = arr[i];
  return m;
}

/**
 * Minimum of an array by explicit loop (safe for arrays too long for spread).
 *
 * Inputs:
 *   arr : number[] - values to scan
 * Outputs:
 *   m : number - smallest value; Infinity if empty
 */
function arrMin(arr) {
  let m = Infinity;
  for (let i = 0; i < arr.length; i++) if (arr[i] < m) m = arr[i];
  return m;
}

/**
 * Replaces samples before cutoffSeconds with the first value at/after the cutoff.
 * Hides the start-up spike in outlet velocity/flow; returns a copy if nothing to cut.
 *
 * Inputs:
 *   time          : number[] [n_t] - sample times [s]
 *   values        : number[] [n_t] - series to clean
 *   cutoffSeconds : number - transient cutoff [s]
 * Outputs:
 *   out : number[] [n_t] - copy of values with the early transient held flat
 */
function flattenEarlyTransient(time, values, cutoffSeconds) {
  let j = 0;
  while (j < time.length && time[j] < cutoffSeconds) j++;
  if (j === 0 || j >= time.length) return values.slice();
  const settled = values[j];
  const out = values.slice();
  for (let i = 0; i < j; i++) out[i] = settled;
  return out;
}

// Samples before 3 s are held at the settled value: start-up spike in v and F ratio.
const TRANSIENT_CUTOFF_S = 3.0;

/**
 * Experimental Comp-1 outlet flow ratio F1,out/F1,feed = Q*y / (Q_Feed*y_Feed).
 *
 * Inputs:
 *   expData : object - experimental series {t,q,y} [n_exp]
 *   meta    : object - run metadata; uses Q_Feed, y_Feed
 * Outputs:
 *   ratio : (number|null)[] [n_exp] - flow ratio per point; null where q or y is missing
 */
function expFRatio(expData, meta) {
  const den = meta.Q_Feed * Math.max(meta.y_Feed, 1e-12);
  return expData.t.map((_, i) => {
    const q = expData.q[i], y = expData.y[i];
    return q !== null && y !== null && isFinite(q) && isFinite(y) ? q * y / den : null;
  });
}

/**
 * Simulated Comp-1 outlet flow ratio (v/v0)*y1,out / y_Feed.
 *
 * Inputs:
 *   out  : object - simulation output; uses vout, y1out [n_t]
 *   meta : object - run metadata; uses y_Feed
 * Outputs:
 *   ratio : number[] [n_t] - F1,out / F1,feed [-]
 */
function computeFRatio(out, meta) {
  return out.vout.map((v, i) => v * out.y1out[i] / Math.max(meta.y_Feed, 1e-12));
}

/**
 * Axis range from finite values, padded by pad*(span) (default 5%).
 * A flat series gets +-5% of its magnitude (or +-0.05) so the axis is never zero-width.
 *
 * Inputs:
 *   vals : number[] - values on the axis
 *   pad  : number - fractional padding of the span; default 0.05
 * Outputs:
 *   range : number[] [2] - [lo, hi]; [0, 1] when no finite values
 */
function mpRange(vals, pad) {
  const f = vals.filter(isFinite);
  if (!f.length) return [ 0, 1 ];
  let lo = arrMin(f), hi = arrMax(f);
  if (hi - lo < 1e-12) {
    const d = Math.abs(hi) || 1;
    lo -= d * 0.05;
    hi += d * 0.05;
  } else {
    const d = (hi - lo) * (pad === undefined ? 0.05 : pad);
    lo -= d;
    hi += d;
  }
  return [ lo, hi ];
}

/**
 * Builds a plot-engine spec from chart data: lines, labels and auto x/y ranges.
 * x range is unpadded; y range gets the default 5% padding.
 *
 * Inputs:
 *   id     : string - chart host id; also export file name and spec key
 *   title  : string - chart title
 *   data   : object - Chart.js-style {datasets}
 *   xLabel : string - x-axis label
 *   yLabel : string - y-axis label
 * Outputs:
 *   spec : object - {title,xlabel,ylabel,lines,file,xr,yr,specKey}
 */
function buildMpSpec(id, title, data, xLabel, yLabel) {
  const lines = toMpLines(data);
  const xs = [], ys = [];
  lines.forEach(l => {
    for (let i = 0; i < l.x.length; i++) xs.push(l.x[i]);
    for (let i = 0; i < l.y.length; i++) ys.push(l.y[i]);
  });
  return {
    title,
    xlabel: xLabel,
    ylabel: yLabel,
    lines,
    file: id,
    xr: mpRange(xs, 0),
    yr: mpRange(ys),
    specKey: id
  };
}

/**
 * Pixel height for a chart: host's height, else its parent's, else 220.
 *
 * Inputs:
 *   host : HTMLElement - chart container
 * Outputs:
 *   h : number - height [px]
 */
function hostHeight(host) {
  return host.clientHeight || host.parentElement && host.parentElement.clientHeight || 220;
}

const mpObservers = {};

/**
 * Draws the registered chart into its host and attaches a debounced ResizeObserver.
 * Redraws 60 ms after a width change of >= 1 px; one observer per chart id.
 *
 * Inputs:
 *   id : string - chart host element id (key in chartSpecs)
 * Outputs:
 *   void - renders chart into #id; registers mpObservers[id]
 */
function mountChart(id) {
  const host = document.getElementById(id), c = chartSpecs[id];
  if (!host || !c) return;
  const spec = buildMpSpec(id, c.title, c.data, c.xLabel, c.yLabel);
  if (c.opts) Object.assign(spec, c.opts);
  // Front view: the result charts open on the window where the front and temperatures change (reset returns here).
  if (RESULT_CHART_IDS.includes(id) && isFinite(window.chartXMax) && window.chartXMax < spec.xr[1]) spec.xr = [ spec.xr[0], window.chartXMax ];
  spec.height = hostHeight(host);
  mpMount(host, spec);
  if (!mpObservers[id] && typeof ResizeObserver !== "undefined") {
    let lastW = host.clientWidth, timer = null;
    mpObservers[id] = new ResizeObserver(entries => {
      const w = entries[0].contentRect.width;
      if (w < 40 || Math.abs(w - lastW) < 1) return;
      lastW = w;
      clearTimeout(timer);
      timer = setTimeout(() => mountChart(id), 60);
    });
    mpObservers[id].observe(host);
  }
}

/**
 * Stores a chart's definition in chartSpecs and mounts it.
 *
 * Inputs:
 *   id     : string - chart host element id
 *   title  : string - chart title
 *   type   : string - chart type (e.g. "line"); stored only
 *   data   : object - Chart.js-style {datasets}
 *   xLabel : string - x-axis label
 *   yLabel : string - y-axis label
 *   opts   : object - optional plot-spec overrides, e.g. {legendOut: "right"}
 * Outputs:
 *   void - updates chartSpecs[id] and draws the chart
 */
function registerChart(id, title, type, data, xLabel, yLabel, opts) {
  chartSpecs[id] = {
    title,
    type,
    data,
    xLabel,
    yLabel,
    opts
  };
  mountChart(id);
}

/**
 * Remounts every registered chart (e.g. after a theme or layout change).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - redraws all charts in chartSpecs
 */
function repaintCharts() {
  Object.keys(chartSpecs).forEach(mountChart);
}

/**
 * Opens the chart in the plot engine's pop-out view, if it has been drawn.
 *
 * Inputs:
 *   id : string - chart id
 * Outputs:
 *   void - opens pop-out for MP[id]
 */
function openChartModal(id) {
  if (MP[id]) mpPopout(id);
}

/**
 * Exports the chart as <id>.png via the plot engine.
 *
 * Inputs:
 *   id : string - chart id
 * Outputs:
 *   void - downloads <id>.png
 */
function downloadChart(id) {
  mpExport(id, id + ".png");
}

/**
 * Builds a simulated-curve dataset: solid (or dashed) 2 px line, no markers.
 *
 * Inputs:
 *   label : string - legend label
 *   data  : object[] - points [{x,y}]
 *   color : string - palette key or colour
 *   dash  : number[] - dash pattern; [] = solid
 * Outputs:
 *   ds : object - dataset object for registerChart
 */
function makeDS(label, data, color, dash = []) {
  return {
    label,
    data,
    borderColor: color,
    borderDash: dash,
    borderWidth: 2,
    pointRadius: 0
  };
}

/**
 * Builds an experimental dataset: hollow circle markers, no line.
 *
 * Inputs:
 *   label : string - legend label
 *   data  : object[] - points [{x,y}]
 *   color : string|null - palette key; default "exp"
 * Outputs:
 *   ds : object - dataset object for registerChart
 */
function makeExpDS(label, data, color = null) {
  const c = color || "exp";
  return {
    label,
    data,
    borderColor: c,
    backgroundColor: c,
    borderWidth: 0,
    pointRadius: 3,
    pointStyle: "circle",
    hollow: true,
    showLine: false
  };
}

let chartXAxisMode = "time";
let chartXView = "front";
const RESULT_CHART_IDS = [ "chartYout", "chartFlowRatio", "chartTemp", "chartP", "chartV", "chartQ", "chartTw" ];

/**
 * Time at which the run has done what the charts need to show: outlet y1 within 1 % of its final value
 * (relative to the feed) and outlet / mid-bed temperatures within 1 K of theirs, plus 25 %. The automatic run
 * length runs on to 0.01 % for the loadings, which can leave the front in the first few percent of the axis.
 *
 * Inputs:
 *   res : object - {out, meta} result
 * Outputs:
 *   t : number - window end [s], NaN when the whole run is needed
 */
function chartFrontTime(res) {
  const o = res && res.out, m = res && res.meta;
  if (!o || !o.time || !o.time.length || !m) return NaN;
  const t = o.time, n = t.length, yF = m.y_Feed, yEnd = o.y1out[n - 1];
  let k = 0;
  for (let i = n - 1; i >= 0; i--) if (Math.abs(o.y1out[i] - yEnd) > 0.01 * yF) { k = i + 1; break; }
  [ o.Tout, o.T50 ].forEach(a => {
    if (!a || !a.length) return;
    for (let i = n - 1; i >= k; i--) if (Math.abs(a[i] - a[n - 1]) > 1.0) { k = i + 1; break; }
  });
  const te = 1.25 * t[Math.min(k, n - 1)];
  return te > 0 && te < 0.8 * t[n - 1] ? te : NaN;
}

/**
 * Switches the result charts between the front window and the full run.
 *
 * Inputs:
 *   v : string - "front" or "full"
 * Outputs:
 *   void - sets chartXView, toggles the tabs, redraws the charts
 */
function setChartXView(v) {
  chartXView = v === "full" ? "full" : "front";
  document.querySelectorAll("#chartXAxisToggle [data-xview]").forEach(b => b.classList.toggle("active", b.dataset.xview === chartXView));
  if (simData) renderCharts(simData);
}

/**
 * Switches chart x-axis between time [s] and dimensionless tau; re-renders charts.
 *
 * Inputs:
 *   mode : string - "time" or "tau"
 *   el   : HTMLElement - clicked tab; found by mode if omitted
 * Outputs:
 *   void - sets chartXAxisMode, toggles #chartXAxisToggle tabs, redraws charts
 */
/**
 * Seconds per chart x unit: 1 (time), L/v0 (tau) or 60 x grams of adsorbent (min/g).
 *
 * Inputs:
 *   meta : object - simData.meta
 * Outputs:
 *   div : number - x = t / div
 */
function chartTimeDiv(meta) {
  if (chartXAxisMode === "tau" && meta && meta.Lv0 > 0) return meta.Lv0;
  if (chartXAxisMode === "pergram" && meta && meta.mass_ads > 0) return 60 * meta.mass_ads * 1000;
  return 1;
}

function setChartXAxis(mode, el) {
  chartXAxisMode = mode;
  document.querySelectorAll("#chartXAxisToggle [data-xaxis]").forEach(b => b.classList.remove("active"));
  if (el) el.classList.add("active"); else document.querySelector(`#chartXAxisToggle [data-xaxis="${mode}"]`)?.classList.add("active");
  if (simData) renderCharts(simData);
}

/**
 * Builds and registers all seven result charts (y_out, flow ratio, T, P, v, q, T_wall).
 * Overlays feed/equilibrium reference lines and any loaded experimental data.
 *
 * Inputs:
 *   result : object - {out, meta} simulation result
 * Outputs:
 *   void - shows #chartGrid and draws chartYout..chartTw
 */
function renderCharts(result) {
  if (typeof applyExpUnits === "function") applyExpUnits();
  const {out, meta} = result;
  document.getElementById("placeholder").style.display = "none";
  document.getElementById("chartGrid").style.display = "grid";
  document.getElementById("chartGrid").classList.remove("stale");
  document.getElementById("chartXAxisToggle").style.display = "flex";
  const xDiv = chartTimeDiv(meta);
  const t = out.time.map(v => v / xDiv);
  const tMax = t[t.length - 1] || 1;
  const tFront = chartFrontTime(result);
  window.chartXMax = chartXView === "front" && isFinite(tFront) ? tFront / xDiv : NaN;
  const vn = document.getElementById("chartXViewNote");
  if (vn) vn.textContent = isFinite(tFront)
    ? (chartXView === "front" ? `0 – ${Math.round(tFront)} s of the ${Math.round(out.time[out.time.length - 1])} s run` : `full ${Math.round(out.time[out.time.length - 1])} s run`)
    : "the whole run is shown";
  const xLabel = chartXAxisMode === "tau" ? "τ (dimensionless time) [-]" : chartXAxisMode === "pergram" ? "Time per gram of adsorbent [min/g]" : "Time [s]";
  const expX = tv => tv / xDiv;
  const youtDatasets = [ makeDS("y_1 (Comp 1)", t.map((_, i) => ({
    x: t[i],
    y: out.y1out[i]
  })), "comp1"), makeDS("y_2 (Comp 2)", t.map((_, i) => ({
    x: t[i],
    y: out.y2out[i]
  })), "comp2"), makeDS("y_{1,feed} (target)", [ {
    x: 0,
    y: meta.y_Feed
  }, {
    x: tMax,
    y: meta.y_Feed
  } ], "reference", [ 6, 4 ]) ];
  if (expData && expData.hasY) {
    const pts = expData.t.map((tv, i) => ({
      x: expX(tv),
      y: expData.y[i]
    })).filter(p => p.y !== null && isFinite(p.y));
    if (pts.length) youtDatasets.push(makeExpDS("Experimental y_{out}", pts));
  }
  registerChart("chartYout", "Outlet Mole Fraction - Comp 1 / Comp 2", "line", {
    datasets: youtDatasets
  }, xLabel, "Mole Fraction [-]");
  const fRatioClean = flattenEarlyTransient(out.time, computeFRatio(out, meta), TRANSIENT_CUTOFF_S);
  const flowRatioDatasets = [ makeDS("F_{1,out} / F_{1,feed}", t.map((_, i) => ({
    x: t[i],
    y: fRatioClean[i]
  })), "flow"), makeDS("Feed reference = 1", [ {
    x: 0,
    y: 1
  }, {
    x: tMax,
    y: 1
  } ], "reference", [ 6, 4 ]) ];
  if (expData && expData.hasQ && expData.hasY && meta.Q_Feed) {
    const fr = expFRatio(expData, meta);
    const pts = expData.t.map((tv, i) => ({ x: expX(tv), y: fr[i] })).filter(p => p.y !== null && isFinite(p.y));
    if (pts.length) flowRatioDatasets.push(makeExpDS("Experimental F_{1,out} / F_{1,feed}", pts));
  }
  registerChart("chartFlowRatio", "Normalised Outlet Molar Flow - Comp 1", "line", {
    datasets: flowRatioDatasets
  }, xLabel, "F_{1,out} / F_{1,feed} [-]");
  const tempDatasets = [ makeDS("z/L = 0.25", t.map((_, i) => ({
    x: t[i],
    y: out.T25[i]
  })), "probe1"), makeDS("z/L = 0.50", t.map((_, i) => ({
    x: t[i],
    y: out.T50[i]
  })), "probe2"), makeDS("z/L = 0.75", t.map((_, i) => ({
    x: t[i],
    y: out.T75[i]
  })), "probe3") ];
  if (meta.tProbePct !== null && meta.tProbePct !== undefined) {
    tempDatasets.push(makeDS(`z/L = ${(meta.tProbePct / 100).toFixed(2)} (probe)`, t.map((_, i) => ({
      x: t[i],
      y: out.Tcustom[i]
    })), "probe4", [ 4, 3 ]));
  }
  if (meta.inputs && meta.inputs.T_amb !== undefined) {
    const Tamb_C = meta.inputs.T_amb - T_std;
    tempDatasets.push(makeDS("T_{amb}", [ {
      x: 0,
      y: Tamb_C
    }, {
      x: tMax,
      y: Tamb_C
    } ], "ambient", [ 6, 4 ]));
  }
  if (expData && expData.hasT) {
    // A numbered thermocouple (T1..T4) wears its probe's colour; an unnumbered
    // column falls back to its position in the file.
    const probeColors = [ "probe1", "probe2", "probe3", "probe4" ];
    expData.Tcols.forEach((col, i) => {
      const key = col.probe ? probeColors[col.probe - 1] : probeColors[i % probeColors.length];
      const pts = expData.t.map((tv, j) => ({
        x: expX(tv),
        y: col.values[j]
      })).filter(p => p.y !== null && isFinite(p.y));
      if (pts.length) tempDatasets.push(makeExpDS(`Exp. ${col.header}`, pts, key));
    });
  }
  registerChart("chartTemp", "Column Temperature Profiles", "line", {
    datasets: tempDatasets
  }, xLabel, "Temperature [°C]");
  registerChart("chartP", "Outlet Pressure", "line", {
    datasets: [ makeDS("P_{out} [Pa]", t.map((_, i) => ({
      x: t[i],
      y: out.Pout[i]
    })), "pressure") ]
  }, xLabel, "Pressure [Pa]");
  const qFlows = computeOutletFlows(out, meta);
  const qOut = qFlows ? qFlows.f1.map((f, i) => f + qFlows.f2[i]) : out.vout.map(v => v * meta.Q_Feed);
  const qClean = flattenEarlyTransient(out.time, qOut, TRANSIENT_CUTOFF_S);
  const qDatasets = [ makeDS("Q_{out} [SLPM]", t.map((_, i) => ({
    x: t[i],
    y: qClean[i]
  })), "velocity"), makeDS("Q_{feed}", [ {
    x: 0,
    y: meta.Q_Feed
  }, {
    x: tMax,
    y: meta.Q_Feed
  } ], "reference", [ 6, 4 ]) ];
  if (expData && expData.hasQ) {
    const pts = expData.t.map((tv, i) => ({
      x: expX(tv),
      y: expData.q[i]
    })).filter(p => p.y !== null && isFinite(p.y));
    if (pts.length) qDatasets.push(makeExpDS("Experimental Q_{out}", pts));
  }
  registerChart("chartV", "Outlet Flow", "line", {
    datasets: qDatasets
  }, xLabel, "Q_{out} [SLPM]");
  registerChart("chartQ", "Adsorbed Loading - Last Cell", "line", {
    datasets: [ makeDS("q_1 [mol/kg]", t.map((_, i) => ({
      x: t[i],
      y: out.q1out[i]
    })), "comp1"), makeDS("q_2 [mol/kg]", t.map((_, i) => ({
      x: t[i],
      y: out.q2out[i]
    })), "comp2"), makeDS("q_1^{*} (y_{feed},T_{feed},P_{feed})", [ {
      x: 0,
      y: meta.q1e
    }, {
      x: tMax,
      y: meta.q1e
    } ], "comp1", [ 6, 4 ]), makeDS("q_2^{*} (y_{feed},T_{feed},P_{feed})", [ {
      x: 0,
      y: meta.q2e
    }, {
      x: tMax,
      y: meta.q2e
    } ], "comp2", [ 6, 4 ]) ]
  }, xLabel, "q [mol/kg]");
  const twDatasets = [ makeDS("T_{wall} [°C]", t.map((_, i) => ({
    x: t[i],
    y: out.Twout[i]
  })), "wall") ];
  if (meta.inputs && meta.inputs.T_amb !== undefined) {
    const Tamb_C = meta.inputs.T_amb - T_std;
    twDatasets.push(makeDS("T_{amb}", [ {
      x: 0,
      y: Tamb_C
    }, {
      x: tMax,
      y: Tamb_C
    } ], "ambient", [ 6, 4 ]));
  }
  const twHeld = simData && simData.meta && (simData.meta.thermalMode === "adiabatic" || simData.meta.thermalMode === "isothermal");
  registerChart("chartTw", twHeld ? "Wall Temperature (not modelled in this thermal mode)" : "Wall Temperature", "line", {
    datasets: twDatasets
  }, xLabel, "T_{wall} [°C]");
}


// Conservation is numerical (solver) and must be small; loading deviation is
// physical (did the bed reach equilibrium) and may legitimately be large.
const MB_CLOSURE_OK = 5, MB_CLOSURE_WARN = 10;
const MB_EQ_OK = 5, MB_EQ_WARN = 20;

/**
 * HTML badge for a mass-balance verdict.
 *
 * Inputs:
 *   cls  : string - "ok", "warn" or "bad"
 *   text : string - badge text
 * Outputs:
 *   html : string - <span class="mb-verdict ...">
 */
function mbVerdict(cls, text) {
  return `<span class="mb-verdict ${cls}">${text}</span>`;
}

/**
 * Verdict badge for mole-closure %: <5 conserved, <10 marginal, else not conserved.
 *
 * Inputs:
 *   pct : number - closure error [%]
 * Outputs:
 *   html : string - verdict badge
 */
function mbClosureVerdict(pct) {
  if (!isFinite(pct)) return mbVerdict("bad", "NOT AVAILABLE");
  if (pct < MB_CLOSURE_OK) return mbVerdict("ok", "CONSERVED");
  if (pct < MB_CLOSURE_WARN) return mbVerdict("warn", "MARGINAL");
  return mbVerdict("bad", "NOT CONSERVED");
}

/**
 * Verdict badge for loading deviation %: <5 at equilibrium, <20 approaching, else short.
 *
 * Inputs:
 *   pct : number - deviation from equilibrium target [%]
 * Outputs:
 *   html : string - verdict badge
 */
function mbEqVerdict(pct) {
  if (!isFinite(pct)) return mbVerdict("bad", "NOT AVAILABLE");
  if (pct < MB_EQ_OK) return mbVerdict("ok", "AT EQUILIBRIUM");
  if (pct < MB_EQ_WARN) return mbVerdict("warn", "STILL APPROACHING");
  return mbVerdict("bad", "RUN TOO SHORT");
}

/**
 * HTML for a card's headline number with its unit.
 *
 * Inputs:
 *   value : string - formatted value
 *   unit  : string - unit text
 * Outputs:
 *   html : string - headline span
 */
function mbHeadline(value, unit) {
  return `<span class="mb-headline">${value}<span class="mb-unit">${unit}</span></span>`;
}

/**
 * Renders [label, value, unit, isTotal] rows as a results table; isTotal rows bolded.
 *
 * Inputs:
 *   rows : any[][] - rows of [label, value, unit, isTotal?]
 * Outputs:
 *   html : string - <table class="res-table">
 */
function mbTableHtml(rows) {
  return `<table class="res-table"><tbody>${rows.map(r =>
    `<tr${r[3] ? ' class="mb-total"' : ""}><td>${r[0]}</td><td class="val">${r[1]}</td>` +
    `<td style="color:var(--muted)">${r[2]}</td></tr>`).join("")}</tbody></table>`;
}

/**
 * Assembles a mass-balance card: kicker, question, method, formula, headline, table.
 *
 * Inputs:
 *   kicker      : string - small heading
 *   question    : string - question the card answers
 *   how         : string - method HTML
 *   formula     : string - TeX formula; omitted if empty
 *   headlineRow : string - headline + verdict HTML
 *   tableHtml   : string - table HTML
 *   read        : string - acceptance/reading note; optional
 * Outputs:
 *   html : string - <div class="mb-card">
 */
function mbCard(kicker, question, how, formula, headlineRow, tableHtml, read) {
  return `<div class="mb-card">
    <div class="mb-card-head"><span class="mb-kicker">${kicker}</span></div>
    <div class="mb-question">${question}</div>
    <div class="mb-how">${how}</div>
    ${formula ? `<div class="mb-formula">${formula}</div>` : ""}
    <div class="mb-headline-row">${headlineRow}</div>
    ${tableHtml}
    ${read ? `<div class="mb-read">${read}</div>` : ""}
  </div>`;
}

/**
 * Closure % from a mass-balance record; falls back to err_pct for older cases.
 *
 * Inputs:
 *   mb : object - per-component mass balance
 * Outputs:
 *   pct : number - closure error [%]
 */
function mbClosurePct(mb) {
  return mb.closure_pct != null ? mb.closure_pct : mb.err_pct;
}

/**
 * Collapsible mole-conservation table (n_in, n_out, n_acc, n_ref, closure) per comp.
 * Opens by default when the worst closure >= 5%; rows without flux data show n/a.
 *
 * Inputs:
 *   mbs    : any[][] - [[label, mb], ...] per component
 *   solver : object - {label, fallback}; notes fallback solver
 * Outputs:
 *   html : string - <details class="mb-card mb-closure">
 */
function mbClosureTable(mbs, solver) {
  const f = v => v.toFixed(4);
  let worst = 0;
  const body = mbs.map(([label, mb]) => {
    if (!("n_in" in mb)) return `<tr><td>${label}</td><td class="val">-</td><td class="val">-</td><td class="val">-</td><td class="val">-</td><td class="val">-</td><td class="val">-</td><td><span class="mb-na">not in case file</span></td></tr>`;
    const pct = mbClosurePct(mb);
    worst = Math.max(worst, isFinite(pct) ? pct : Infinity);
    return `<tr><td>${label}</td><td class="val">${f(mb.n_in)}</td><td class="val">${f(mb.n_out)}</td>`
      + `<td class="val">${f(mb.n_in - mb.n_out)}</td><td class="val">${f(mb.mole_accum)}</td>`
      + `<td class="val">${mb.closure_ref === "n_in" ? "\\(n_{in}\\)" : mb.closure_ref === "n_out" ? "\\(n_{out}\\)" : "\\(|n_{acc}|\\)"}</td>`
      + `<td class="val"><b>${pct.toFixed(3)}</b> %</td><td>${mbClosureVerdict(pct)}</td></tr>`;
  }).join("");
  const noFlux = mbs.filter(([, mb]) => !("n_in" in mb)).map(([l]) => l);
  return `<details class="mb-card mb-closure"${worst >= MB_CLOSURE_OK ? " open" : ""}>
    <summary><span class="mb-kicker">Supporting check: mole balance error</span>${noFlux.length === mbs.length ? '<span class="mb-na">n/a</span>' : mbClosureVerdict(worst)}</summary>
    <div class="mb-how">Boundary flux \\(n_{in}-n_{out}\\) against bed inventory change \\(n_{acc}\\) (adsorbed + \\(\\varepsilon c\\); no macropore gas hold-up). Closure \\(=|n_{in}-n_{out}-n_{acc}|/n_{ref}\\): \\(n_{ref}=|n_{acc}|\\) for Component 1, which the bed retains; \\(n_{ref}=n_{in}\\) for Component 2, the balance gas, which passes through at many times its bed inventory with \\(n_{acc}\\to0\\). A <i>trace</i> Component 2 (feed \\(y_2<10^{-3}\\), e.g. \\(y_{feed}=1\\)) feeds almost nothing, so \\(n_{ref}=\\max(n_{in},n_{out})\\) - in practice the initial balance gas flushed out.</div>
    <table class="res-table mb-ctab"><thead><tr><th></th><th>\\(n_{in}\\) [mol]</th><th>\\(n_{out}\\) [mol]</th><th>\\(n_{in}-n_{out}\\) [mol]</th><th>\\(n_{acc}\\) [mol]</th><th>\\(n_{ref}\\)</th><th>Closure</th><th></th></tr></thead><tbody>${body}</tbody></table>
    <div class="mb-read"><b>Acceptance.</b> Below ${MB_CLOSURE_OK}%: conserved. `
    + `${MB_CLOSURE_OK}-${MB_CLOSURE_WARN}%: marginal; confirm the result against the loading check before using it`
    + (solver && solver.fallback ? ` (this run was integrated by ${solver.label}, a fallback solver without non-negativity constraints)` : "")
    + `. Above ${MB_CLOSURE_WARN}%: outside the expected envelope; save the case and <a href="https://github.com/Mk-learning-python07/dynamic-column-breakthrough/issues" target="_blank" rel="noopener">report it</a>. `
    + `The finite-volume discretisation is conservative, so the residual reflects the time integration and the quadrature of the reported output only.`
    + (noFlux.length ? ` ${noFlux.join(", ")}: case saved before per-component flux closure; re-run to compute it.` : "")
    + `</div>
  </details>`;
}


/**
 * Card comparing reached loading with the isotherm at feed conditions for one comp.
 * With flux data: swing vs isothermal and actual-T targets; else absolute bed loading.
 *
 * Inputs:
 *   label    : string - e.g. "Component 1"
 *   sub      : string - TeX subscript "1"/"2"
 *   mb       : object - mass-balance record for the component
 *   qEqStart : number - q* at initial composition [mol/kg]
 *   qEqEnd   : number - q* at feed composition, T_feed [mol/kg]
 *   hasFlux  : boolean - mb carries flux-based swing (q_bt)
 *   qInit    : number - bed loading at t=0 [mol/kg]; defaults to qEqStart
 * Outputs:
 *   html : string - mass-balance card HTML
 */
function mbEquilibriumCard(label, sub, mb, qEqStart, qEqEnd, hasFlux, qInit) {
  const qs = `\\(q_${sub}^{*}\\)`;


  // Direction is the CHANGE over the run, not the absolute loading: on adsorption
  // Component 2 starts high and is displaced downwards.
  const swingSign = hasFlux ? mb.q_bt : mb.q_breakthrough - qEqStart;
  const direction = swingSign >= 0 ? "net uptake" : "net release";
  let rows, devIso, devAct, headlineNote;

  if (hasFlux) {
    const swing = qEqEnd - qEqStart;
    const swingActualT = mb.q1_eq_end_actualT - qEqStart;
    // Adsorbed phase only: q_bt also carries the gas held in the voids (y P / RT per kg), which the
    // isotherm does not; q_solid is from the solid profiles (falls back to q_bt for an older engine).
    const dq = isFinite(mb.q_solid) ? mb.q_solid : mb.q_bt;
    devIso = Math.abs(dq - swing) * 100 / Math.max(Math.abs(swing), 1e-12);
    devAct = Math.abs(dq - swingActualT) * 100 / Math.max(Math.abs(swingActualT), 1e-12);
    const q0 = qInit != null && isFinite(qInit) ? qInit : qEqStart;
    rows = [
      [ `<b>Simulated: adsorbed-phase loading at the end of the run</b>`, `<b>${(q0 + dq).toFixed(4)}</b>`, "mol/kg", 1 ],
      [ `<b>${qs} at feed conditions</b> (mixture equilibrium, \\(T_{feed}\\))`, `<b>${qEqEnd.toFixed(4)}</b>`, "mol/kg", 1 ],
      [ "<b>Agreement</b>", `<b>${(100 * Math.abs((q0 + dq) - qEqEnd) / Math.max(Math.abs(qEqEnd), 1e-12)).toFixed(2)}</b>`, "%", 1 ],
      [ `\\(\\Delta q_${sub}\\) adsorbed over the run`, dq.toFixed(4), "mol/kg" ],
      [ `\\(\\Delta q_${sub}\\) incl. gas in the voids (moles accumulated ÷ \\(m_{ads}\\))`, mb.q_bt.toFixed(4), "mol/kg" ],
      [ `Bed loading at \\(t=0\\), \\(q_{${sub},init}\\)`, q0.toFixed(4), "mol/kg" ],
      [ `${qs} isothermal at \\(T_{feed}\\): start → end composition`, `${qEqStart.toFixed(4)} → ${qEqEnd.toFixed(4)}`, "mol/kg" ],
      [ `Target swing \\(\\Delta q_${sub}^{*}\\), isothermal at \\(T_{feed}\\)`, swing.toFixed(4), "mol/kg" ],
      [ "<b>Deviation from the isothermal target</b>", `<b>${devIso.toFixed(2)}</b>`, "%", 1 ],
      [ `${qs} at the bed's actual final \\(T\\) (${mb.T_bed_final_C.toFixed(2)} °C)`, mb.q1_eq_end_actualT.toFixed(4), "mol/kg" ],
      [ "<b>Deviation from the actual-\\(T\\) target</b>", `<b>${devAct.toFixed(2)}</b>`, "%", 1 ]
    ];
  } else {
    devIso = mb.err_pct;
    devAct = mb.err_pct_actualT;
    rows = [
      [ `<b>Simulated: bed-average loading, final state</b>`, `<b>${mb.q_breakthrough.toFixed(4)}</b>`, "mol/kg", 1 ],
      [ `<b>${qs} at feed conditions</b> (mixture equilibrium, \\(T_{feed}\\))`, `<b>${mb.q_eq_target.toFixed(4)}</b>`, "mol/kg", 1 ],
      [ "<b>Agreement</b>", `<b>${mb.err_pct.toFixed(2)}</b>`, "%", 1 ],
      [ "<b>Deviation from the isothermal target</b>", `<b>${devIso.toFixed(2)}</b>`, "%", 1 ],
      [ `${qs} target at the bed's actual final \\(T\\) (${mb.T_bed_final_C.toFixed(2)} °C)`, mb.q_eq_target_actualT.toFixed(4), "mol/kg" ],
      [ "<b>Deviation from the actual-\\(T\\) target</b>", `<b>${devAct.toFixed(2)}</b>`, "%", 1 ]
    ];
    headlineNote = "<b>No mole-conservation check for this component.</b> Its net accumulation is often "
      + "near zero - it is displaced about as fast as it adsorbs - so the \\(|n_{acc}|\\) denominator in "
      + "the closure ratio collapses and the ratio is no longer informative.";
  }

  // Headline verdict uses the closer of the isothermal and actual-T targets.
  const best = Math.min(devIso, devAct);
  if (mb.trace) {
    headlineNote = `<b>Trace component - not assessed.</b> The feed carries \\(y_2\\) = ${(1 - Y_FEED_MAX).toExponential(0)} `
      + "only so the mixture equilibrium stays two-component; the loading it reaches is of order "
      + `${Math.abs(qEqEnd).toExponential(1)} mol/kg, and a relative deviation on a number that small measures `
      + "solver tolerance, not the isotherm. The values are listed for completeness.";
  }
  return mbCard(
    `Primary result: loading of ${label}`,
    `Does the loading the run reached match the isotherm at feed conditions? <span style="color:var(--muted);font-weight:400">(${direction})</span>`,
    (headlineNote ? headlineNote + "<br><br>" : "")
    + "The simulated loading is the adsorbed amount in the bed at the end of the run divided by the mass of "
    + "adsorbent, and it is set against the mixture equilibrium loading at feed conditions. <b>This checks "
    + "that the run reached the equilibrium its own isotherm inputs define</b>; it says nothing about whether "
    + "those inputs describe your material. A second target at the bed's actual final "
    + "temperature is given below, because the two part company once the bed leaves \\(T_{feed}\\): "
    + "judge against the isothermal target around breakthrough and against the actual-\\(T\\) target "
    + "at the end of a run that has cooled.",
    `\\(\\text{deviation} = \\dfrac{\\left|\\,\\Delta q_${sub}-\\Delta q_${sub}^{*}\\,\\right|}{\\left|\\Delta q_${sub}^{*}\\right|}\\times 100\\%\\)`,
    mb.trace ? '<span class="mb-na">trace - not assessed</span>'
      : mbHeadline(best.toFixed(2), "%") + mbEqVerdict(best)
      + `<span class="tip" style="margin:0">closest of the two targets</span>`,
    mbTableHtml(rows),
    `<b>Acceptance.</b> Below ${MB_EQ_OK}%, the run reproduced the isotherm and the bed reached `
    + `equilibrium. ${MB_EQ_OK} - ${MB_EQ_WARN}%, the bed is still approaching it: run longer. `
    + `Above ${MB_EQ_WARN}%, the run ended well short of equilibrium and the loading does not give the `
    + "equilibrium capacity. A bed that has cooled off \\(T_{feed}\\) sits away from the isothermal "
    + "target by a real margin, which is what the actual-\\(T\\) target is for."
  );
}

/**
 * Fills the Mass Balance cards, computed-parameters table and data preview table.
 * Preview shows the first 100 rows; full series via CSV download.
 *
 * Inputs:
 *   result : object - {out, meta} simulation result
 * Outputs:
 *   void - updates #mbCards, #paramsTable, #dataTable, #dataNote
 */
/* Computed-params rows shown in Advanced only (Basic keeps flow, dispersion, pressure drop and equilibrium) */
const PARAMS_ADV = new Set([ "\\(\\kappa\\) (viscous conductance)", "Archimedes number, \\(Ar\\)", "\\(Re_{mf}\\)",
  "Minimum fluidization velocity, \\(u_{mf}\\)", "Operating superficial velocity, \\(u_s=\\varepsilon v_0\\)", "π₁", "π₂", "π₃",
  "\\(qsat_1\\) (normalisation constant)", "\\(qsat_2\\) (normalisation constant)" ]);

function renderResults(result) {
  const {meta} = result;
  const cards = document.getElementById("mbCards");
  if (cards) {
    const modeNote = meta.mode === "ads"
      ? `<b>Expect Component 2 to lose load on an adsorption run.</b> It starts near its own pure-component equilibrium and is progressively displaced as Component 1 adsorbs. A net <i>release</i> of Component 2 while the column adsorbs is the expected competitive behaviour.`
      : `<b>Expect Component 2 to gain load on a desorption run.</b> The bed starts at equilibrium with \\(y_{F,init}\\); the purge enters at the same flow, temperature and pressure with \\(y_1=0\\), so Component 2 fills the sites Component 1 vacates. The bed stays strongly non-uniform throughout, so the <b>bed average</b> is the quantity that balances - the last-cell value is one point on the profile.`;

    const setupRows = [
      [ "Mode", meta.mode === "ads" ? "Adsorption" : "Desorption", "-" ],
      [ "Isotherm mixing rule", meta.isothermMode || "IAST", "-" ],
      [ "Mass-transfer model", meta.mtcMode, "-" ],
      [ "Solver", meta.solver ? (meta.solver.label + (meta.solver.engine ? `, ${meta.solver.engine === "C" ? "C" : "Python"} engine` : "") + (meta.solver.fallback ? " — FALLBACK, unconstrained" : "")) : "-", "-" ],
      [ "Mass of adsorbent in the column", meta.mass_ads.toFixed(4), "kg" ],
      [ "Bed temperature, actual final state", meta.mb1.T_bed_final_C.toFixed(2), "°C" ],
      [ "\\(q_1^{*}\\) at feed conditions (mixture equilibrium)", meta.q1e.toFixed(4), "mol/kg" ],
      [ "\\(q_2^{*}\\) at feed conditions (mixture equilibrium)", meta.q2e.toFixed(4), "mol/kg" ],
      [ "\\(t_{bt,1}\\) equilibrium breakthrough time, Comp 1", meta.bt1.toFixed(1), "s" ],
      [ "\\(t_{bt,2}\\) equilibrium breakthrough time, Comp 2", meta.trace2 ? `n/a - trace (\\(y_2\\) = ${meta.y2_feed.toExponential(0)})` : meta.bt2.toFixed(1), meta.trace2 ? "-" : "s" ]
    ];

    const setupCard = `<div class="mb-card">
      <div class="mb-card-head"><span class="mb-kicker">Reference: what the two checks below are measured against</span></div>
      <div class="mb-question">The run, and the equilibrium state it is being judged against</div>
      <div class="mb-how">${modeNote}</div>
      ${mbTableHtml(setupRows)}
      <div class="mb-read"><b>On \\(t_{bt,i}\\).</b> <i>Equilibrium</i> breakthrough times: the stoichiometric front of local-equilibrium theory at feed conditions (Ruthven Eq. 8.13), \\(t_{bt}=\\dfrac{L}{v_0}\\left(1+\\dfrac{1-\\varepsilon}{\\varepsilon}\\dfrac{\\rho_s q_i^{*}}{C_i}\\right)\\). They assume infinitely fast mass transfer and no dispersion, so they locate the centre of mass of the front; dispersion and mass-transfer resistance spread the simulated curve either side of it. A weakly adsorbed component gives \\(t_{bt}\\) close to the empty-bed residence time \\(L/v_0\\).</div>
    </div>`;


    // Swing comparison needs the actual-T target, present only when mb carries flux data;
    // otherwise the component is compared on absolute bed loading.
    const hasFlux1 = "q1_eq_end_actualT" in meta.mb1, hasFlux2 = "q1_eq_end_actualT" in meta.mb2;


    // Loading cards first (the result); mole conservation follows as a numerical check.
    let html = setupCard;
    html += mbEquilibriumCard("Component 1", "1", meta.mb1, meta.q1_eq_start, meta.q1_eq_end, hasFlux1, meta.q1_init);
    html += mbEquilibriumCard("Component 2", "2", meta.mb2, meta.q2_eq_start, meta.q2_eq_end, hasFlux2, meta.q2_init);
    html += mbClosureTable([ [ "Component 1", meta.mb1 ], [ "Component 2", meta.mb2 ] ], meta.solver);
    cards.innerHTML = html;
    renderMath(cards);
  }
  const pt = document.getElementById("paramsTable");
  const prows = buildParamsRows(meta);
  pt.innerHTML = prows.map((r, i) => i === 0 ? `<tr>${r.map(c => `<th>${c}</th>`).join("")}</tr>` : `<tr${PARAMS_ADV.has(r[0]) ? " data-adv" : ""}><td>${r[0]}</td><td class="val">${r[1]}</td><td style="color:var(--muted)">${r[2]}</td><td style="color:var(--muted);font-size:11px">${r[3]}</td></tr>`).join("");
  renderMath(pt);
  const dt = document.getElementById("dataTable");
  const {out} = result;
  const hasCustomProbe = meta.tProbePct !== null && meta.tProbePct !== undefined;
  const headers = [ "\\(t\\) [s]", "\\(\\tau\\) [-]", "\\(y_1\\)", "\\(y_2\\)", "\\(P\\) [Pa]", "\\(v/v_0\\)", "\\(F_{1,out}/F_{1,feed}\\)", "\\(T_{out}\\) [°C]", "\\(T\\) @25%", "\\(T\\) @50%", "\\(T\\) @75%", ...hasCustomProbe ? [ `\\(T\\) @${meta.tProbePct}%` ] : [], "\\(T_w\\) [°C]", "\\(q_1\\) [mol/kg]", "\\(q_2\\) [mol/kg]" ];
  const PREVIEW_ROWS = 100;
  const shown = Math.min(out.time.length, PREVIEW_ROWS);
  const vRatioClean = flattenEarlyTransient(out.time, out.vout, TRANSIENT_CUTOFF_S);
  const fRatioClean = flattenEarlyTransient(out.time, computeFRatio(out, meta), TRANSIENT_CUTOFF_S);
  let tbl = `<tr>${headers.map(h => `<th>${h}</th>`).join("")}</tr>`;
  for (let i = 0; i < shown; i++) {
    tbl += `<tr><td class="val">${out.time[i].toFixed(1)}</td><td>${out.tau[i].toFixed(4)}</td><td>${out.y1out[i].toFixed(5)}</td><td>${out.y2out[i].toFixed(5)}</td>\n      <td>${out.Pout[i].toFixed(1)}</td><td>${vRatioClean[i].toFixed(4)}</td><td>${fRatioClean[i].toFixed(4)}</td><td>${out.Tout[i].toFixed(2)}</td>\n      <td>${out.T25[i].toFixed(2)}</td><td>${out.T50[i].toFixed(2)}</td><td>${out.T75[i].toFixed(2)}</td>${hasCustomProbe ? `<td>${out.Tcustom[i].toFixed(2)}</td>` : ""}\n      <td>${out.Twout[i].toFixed(2)}</td><td>${out.q1out[i].toFixed(4)}</td><td>${out.q2out[i].toFixed(4)}</td></tr>`;
  }
  dt.innerHTML = tbl;
  renderMath(dt);
  const dn = document.getElementById("dataNote");
  if (dn) dn.innerHTML = out.time.length > shown ? `Showing the first <b>${shown}</b> of <b>${out.time.length}</b> rows - use <b>&darr; CSV</b> for the full time series.` : `Showing all <b>${out.time.length}</b> rows.`;
}


// Ideal gas at 273.15 K, 101325 Pa: mol/s -> standard litres per minute.
const SLPM_PER_MOL_PER_S = 8.314463 * 273.15 / 101325 * 1000 * 60;


/**
 * Outlet molar flow per component in SLPM: K*v*(P/P0)/(T/T0)*y_i.
 * Same terms as the server's flux balance, comparable with the entered Q_Feed.
 *
 * Inputs:
 *   out  : object - simulation output; Pout [Pa], Tout [degC], vout, y1out, y2out
 *   meta : object - uses flowConst, T0_K, P0
 * Outputs:
 *   flows : object|null - {f1, f2} number[] [n_t] in SLPM; null if constants missing
 */
function computeOutletFlows(out, meta) {
  const K = meta.flowConst, T0K = meta.T0_K, P0 = meta.P0;
  if (!isFinite(K) || !isFinite(T0K) || !isFinite(P0)) return null;
  const f1 = [], f2 = [];
  for (let i = 0; i < out.time.length; i++) {
    const Pd = out.Pout[i] / P0;
    const Td = (out.Tout[i] + 273.15) / T0K;
    const base = K * out.vout[i] * Pd / Td * SLPM_PER_MOL_PER_S;
    f1.push(base * out.y1out[i]);
    f2.push(base * out.y2out[i]);
  }
  return { f1, f2 };
}

/**
 * Exports the full simulated time series as breakthrough_data.csv.
 * v and F ratios are transient-flattened; SLPM flows included when computable.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - downloads breakthrough_data.csv
 */
function downloadCSV() {
  if (!simData) return;
  const {out, meta} = simData;
  const hasCustomProbe = meta.tProbePct !== null && meta.tProbePct !== undefined;
  const flows = computeOutletFlows(out, meta);
  const hdr = "time [s],tau [-],y1 [-],y2 [-],Outlet P [Pa],"
    + "v_ratio [-],v_out [m/s],OutletComp1FlowRatio [-],"
    + (flows ? "OutletComp1Flow [SLPM],OutletComp2Flow [SLPM]," : "")
    + "Outlet T [degC],"
    + (hasCustomProbe ? `T @ ${meta.tProbePct}% [degC],` : "")
    + "Wall Temp [degC],q1 [mol/kg],q2 [mol/kg],"
    + "T @ 25% [degC],T @ 50% [degC],T @ 75% [degC]\n";
  const vRatioClean = flattenEarlyTransient(out.time, out.vout, TRANSIENT_CUTOFF_S);
  const fRatioClean = flattenEarlyTransient(out.time, computeFRatio(out, meta), TRANSIENT_CUTOFF_S);
  const vMsClean = vRatioClean.map(v => v * meta.v0);
  const rowsCsv = out.time.map((_, i) => [ out.time[i], out.tau[i], out.y1out[i], out.y2out[i], out.Pout[i], vRatioClean[i], vMsClean[i], fRatioClean[i], ...flows ? [ flows.f1[i], flows.f2[i] ] : [], out.Tout[i], ...hasCustomProbe ? [ out.Tcustom[i] ] : [], out.Twout[i], out.q1out[i], out.q2out[i], out.T25[i], out.T50[i], out.T75[i] ].join(",")).join("\n");
  const blob = new Blob([ hdr + rowsCsv ], {
    type: "text/csv"
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "breakthrough_data.csv";
  a.click();
}
