// Time play: scrubs / animates the result charts across the fixed x window; display only, no physics.
const TP = { t: Infinity, tEnd: 0, playing: false, speed: 1, raf: 0, last: 0, pending: false, built: false, mount: null };

/**
 * Whether the charts are currently truncated at the slider time.
 *
 * Inputs:
 *   none
 * Outputs:
 *   active : boolean - true when slider time is below the window end
 */
function tpActive() {
  return TP.built && isFinite(TP.t) && TP.t < TP.tEnd - 1e-9;
}

/**
 * Converts a time in seconds to the current chart x coordinate (seconds or tau).
 *
 * Inputs:
 *   t : number - time [s]
 * Outputs:
 *   x : number - x in chart units
 */
function tpToX(t) {
  return simData && typeof chartTimeDiv === "function" ? t / chartTimeDiv(simData.meta) : t;
}

/**
 * Linear interpolation of a series of simData.out at time t.
 *
 * Inputs:
 *   arr : number[] - values aligned with out.time
 *   t   : number - time [s]
 * Outputs:
 *   v : number - interpolated value, NaN when unavailable
 */
function tpInterp(arr, t) {
  const ts = simData && simData.out.time;
  if (!arr || !ts || !ts.length) return NaN;
  if (t <= ts[0]) return arr[0];
  const n = ts.length;
  if (t >= ts[n - 1]) return arr[n - 1];
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) {
    const m = (lo + hi) >> 1;
    if (ts[m] <= t) lo = m; else hi = m;
  }
  const f = (t - ts[lo]) / ((ts[hi] - ts[lo]) || 1);
  return arr[lo] + f * (arr[hi] - arr[lo]);
}

/**
 * Cuts a simulated point series at x, adding an interpolated end point.
 *
 * Inputs:
 *   pts : object[] - [{x,y}] sorted by x
 *   xc  : number - cut position
 * Outputs:
 *   cut : object[] - points with x <= xc plus the interpolated point at xc
 */
function tpTruncate(pts, xc) {
  const cut = [];
  for (let i = 0; i < pts.length; i++) {
    if (pts[i].x <= xc) { cut.push(pts[i]); continue; }
    const p = cut[cut.length - 1];
    if (p && isFinite(pts[i].y) && isFinite(p.y)) cut.push({ x: xc, y: p.y + (pts[i].y - p.y) * (xc - p.x) / ((pts[i].x - p.x) || 1) });
    break;
  }
  return cut;
}

/**
 * Whether a dataset is a simulated series (truncated) rather than a reference line or experimental overlay.
 *
 * Inputs:
 *   d : object - Chart.js-style dataset
 * Outputs:
 *   sim : boolean - true when it should be truncated
 */
function tpIsSim(d) {
  return d.showLine !== false && !d.hollow && (d.data || []).length > 2 && !/target|reference|feed ref|T_\{amb\}|\^\{\\?\*\}|experimental/i.test(d.label || "");
}

/**
 * mountChart replacement: draws a truncated copy with the full-window axis ranges while time play is active.
 *
 * Inputs:
 *   id : string - chart host id
 * Outputs:
 *   void - draws chart; chartSpecs left untouched
 */
function tpMountChart(id) {
  const c = chartSpecs[id];
  if (!tpActive() || !c || !RESULT_CHART_IDS.includes(id)) return TP.mount(id);
  const full = buildMpSpec(id, c.title, c.data, c.xLabel, c.yLabel);
  const xc = tpToX(TP.t);
  const datasets = c.data.datasets.map(d => tpIsSim(d) ? Object.assign({}, d, { data: tpTruncate(d.data, xc) }) : d);
  datasets.push(makeDS("", [ { x: xc, y: full.yr[0] }, { x: xc, y: full.yr[1] } ], "reference"));
  const saved = { data: c.data, opts: c.opts };
  c.data = { datasets };
  c.opts = Object.assign({}, c.opts, { xr: full.xr, yr: full.yr });
  try { TP.mount(id); } finally { c.data = saved.data; c.opts = saved.opts; }
}

/**
 * Updates slider, readout and play button from the state.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function tpSyncUi() {
  const s = document.getElementById("tpSlider"), r = document.getElementById("tpReadout"), b = document.getElementById("tpPlay");
  if (!s || !simData) return;
  const t = Math.min(TP.t, TP.tEnd), o = simData.out, f = (v, d) => isFinite(v) ? v.toFixed(d) : "n/a";
  s.max = String(TP.tEnd);
  s.step = String(TP.tEnd / 1000 || 1);
  s.value = String(t);
  b.textContent = TP.playing ? "Pause" : "Play";
  b.setAttribute("aria-pressed", TP.playing ? "true" : "false");
  r.textContent = `t = ${f(t, 0)} s | y1 out = ${f(tpInterp(o.y1out, t), 3)} | y2 out = ${f(tpInterp(o.y2out, t), 3)} | T out = ${f(tpInterp(o.Tout, t), 1)} °C | q1 last cell = ${f(tpInterp(o.q1out, t), 2)} mol/kg`;
}

/**
 * Schedules one chart redraw on the next animation frame.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - redraws all result charts once per frame
 */
function tpRedraw() {
  tpSyncUi();
  if (TP.pending) return;
  TP.pending = true;
  requestAnimationFrame(() => {
    TP.pending = false;
    RESULT_CHART_IDS.forEach(id => { const h = document.getElementById(id); if (h && h.offsetParent !== null) mountChart(id); });
  });
}

/**
 * Sets the slider time.
 *
 * Inputs:
 *   t : number - time [s], clamped to [0, tEnd]
 * Outputs:
 *   void - updates UI and redraws charts
 */
function tpSetTime(t) {
  TP.t = Math.max(0, Math.min(TP.tEnd, t));
  if (TP.t >= TP.tEnd) tpStop();
  tpRedraw();
}

/**
 * Animation frame step while playing.
 *
 * Inputs:
 *   now : number - frame timestamp [ms]
 * Outputs:
 *   void
 */
function tpTick(now) {
  if (!TP.playing) return;
  const dt = Math.min(now - TP.last, 100);
  TP.last = now;
  tpSetTime(TP.t + dt / 1000 * TP.tEnd * TP.speed / 10);
  if (TP.playing) TP.raf = requestAnimationFrame(tpTick);
}

/**
 * Starts playback; from the end it restarts at 0.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function tpPlay() {
  if (!TP.built || !simData) return;
  if (TP.t >= TP.tEnd) TP.t = 0;
  TP.playing = true;
  TP.last = performance.now();
  tpSyncUi();
  cancelAnimationFrame(TP.raf);
  TP.raf = requestAnimationFrame(tpTick);
}

/**
 * Stops playback.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function tpStop() {
  TP.playing = false;
  cancelAnimationFrame(TP.raf);
  const b = document.getElementById("tpPlay");
  if (b) { b.textContent = "Play"; b.setAttribute("aria-pressed", "false"); }
}

/**
 * Shows the whole run again (slider at the end).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function tpReset() {
  tpStop();
  tpSetTime(TP.tEnd);
}

/**
 * Builds the control inside #timePlay once.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - fills the container, binds events
 */
function tpBuild() {
  const box = document.getElementById("timePlay");
  if (!box || TP.built) return;
  box.innerHTML = `<button type="button" class="mtc-tab" id="tpPlay" aria-pressed="false">Play</button>
<input type="range" id="tpSlider" min="0" max="1" step="0.001" value="1" aria-label="Time cursor">
<select id="tpSpeed" aria-label="Playback speed"><option value="1">1x</option><option value="2">2x</option><option value="4">4x</option></select>
<button type="button" class="mtc-tab" id="tpReset" title="Show all">Reset</button>
<span class="tip tp-readout" id="tpReadout" aria-live="off"></span>`;
  const sl = document.getElementById("tpSlider");
  document.getElementById("tpPlay").addEventListener("click", () => TP.playing ? tpStop() : tpPlay());
  document.getElementById("tpReset").addEventListener("click", tpReset);
  document.getElementById("tpSpeed").addEventListener("change", e => { TP.speed = +e.target.value || 1; });
  sl.addEventListener("input", () => { tpStop(); tpSetTime(+sl.value); });
  sl.addEventListener("keydown", e => {
    if (e.key === " " || e.code === "Space") { e.preventDefault(); TP.playing ? tpStop() : tpPlay(); }
  });
  TP.built = true;
}

/**
 * Window end [s] of the current x window (Front view or full run).
 *
 * Inputs:
 *   res : object - {out, meta}
 * Outputs:
 *   t : number - end time [s]
 */
function tpWindowEnd(res) {
  const full = res.out.time[res.out.time.length - 1] || 1;
  if (!isFinite(window.chartXMax)) return full;
  const s = typeof chartTimeDiv === "function" ? window.chartXMax * chartTimeDiv(res.meta) : window.chartXMax;
  return Math.min(full, s);
}

/**
 * Wraps renderCharts and mountChart, once.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function tpHook() {
  if (typeof renderCharts !== "function" || typeof mountChart !== "function" || renderCharts.__tp) return;
  tpBuild();
  TP.mount = mountChart;
  window.mountChart = tpMountChart;
  const orig = renderCharts;
  const wrapped = function (result) {
    tpStop();
    TP.built = false;
    const out = orig.apply(this, arguments);
    TP.built = true;
    TP.tEnd = tpWindowEnd(result);
    TP.t = TP.tEnd;
    const box = document.getElementById("timePlay");
    if (box) box.style.display = "flex";
    tpSyncUi();
    return out;
  };
  wrapped.__tp = true;
  window.renderCharts = wrapped;
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", tpHook); else tpHook();
