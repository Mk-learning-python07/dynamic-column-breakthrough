/* This session's runs: every completed run's inputs and summary, kept in sessionStorage
   (erased by the browser when the tab closes). Curves are not stored; Re-run solves again. */
const SESSION_KEY = "bt_session_runs";
const SESSION_MAX = 50;
const THERMAL_SHORT = { nonisothermal: "noniso", insulated: "insul", adiabatic: "adiab", isothermal: "iso" };

function sessionRead() {
  try {
    const v = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "[]");
    return Array.isArray(v) ? v : [];
  } catch (e) {
    return [];
  }
}

function sessionWrite(list) {
  for (;;) {
    try {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(list));
      return true;
    } catch (e) {
      if (list.length <= 1) return false;
      list.pop();
    }
  }
}

function sessionNum(v) {
  const x = parseFloat(v);
  if (!isFinite(x)) return String(v || "");
  return String(+x.toPrecision(4)).replace("e+", "e");
}

/* custom_ads_yF0.15_QF1SLPM_T25C_P1bar_noniso_N30_2205 */
function sessionRunName(inputs, when) {
  const g = k => inputs && inputs[k] != null ? inputs[k] : "";
  const pre = g("presetSel") && g("presetSel") !== "custom" ? String(g("presetSel")).split("_")[0] : "custom";
  const flow = g("flowInputMode") === "v0" ? `v0${sessionNum(g("v0_input"))}ms` : `QF${sessionNum(g("Q_Feed"))}${g("Q_unit")}`;
  const d = when || new Date;
  const hhmm = String(d.getHours()).padStart(2, "0") + String(d.getMinutes()).padStart(2, "0");
  const parts = [ pre, g("simMode") === "des" ? "des" : "ads", `yF${sessionNum(g("y_Feed"))}`, flow,
    `T${sessionNum(g("T_Feed"))}C`, `P${sessionNum(g("P_Feed"))}bar`, THERMAL_SHORT[g("thermalMode")] || g("thermalMode"),
    `N${g("N_grid")}`, hhmm ];
  return parts.filter(Boolean).join("_").replace(/[^A-Za-z0-9._-]/g, "");
}

function sessionSummary(res) {
  const m = res.meta || {}, o = res.out || {}, t = o.time || [], ads = m.mode === "ads", yF = m.y_Feed;
  const cross = f => typeof v5Cross === "function" && o.y1out ? v5Cross(t, o.y1out, f * yF, ads) : NaN;
  const cl = mb => mb ? (typeof mbClosurePct === "function" ? mbClosurePct(mb) : mb.err_pct) : NaN;
  let ext = ads ? -Infinity : Infinity;
  [ o.T25, o.T50, o.T75 ].forEach(a => (a || []).forEach(v => { if (ads ? v > ext : v < ext) ext = v; }));
  const fin = x => isFinite(x) ? x : null;
  return {
    mode: ads ? "ads" : "des", gas1: m.gas1, gas2: m.gas2,
    t5: fin(cross(0.05)), t50: fin(cross(0.5)), bt1: fin(m.bt1),
    qdyn: ads && typeof v5DynCapacity === "function" ? fin(v5DynCapacity(res, cross(0.05))) : null,
    Text_C: fin(ext), Text_kind: ads ? "peak" : "lowest",
    mb1: fin(cl(m.mb1)), mb2: fin(cl(m.mb2)), thermal: m.thermalMode,
    t_end: fin(t.length ? t[t.length - 1] : NaN),
    fallback: !!(m.solver && m.solver.fallback)
  };
}

/* Called once per completed run (08-sim.js). Same inputs as an earlier entry: that entry moves to the top. */
function sessionRecord(res) {
  if (!res || !res.meta || typeof gatherReport !== "function") return null;
  let rep;
  try {
    rep = Object.assign(gatherReport(), { results: null });
  } catch (e) {
    return null;
  }
  const inp = Object.assign({}, rep.inputs); delete inp.reportName;
  const key = JSON.stringify([ inp, rep.checks, rep.mtcMode, rep.isothermMode, rep.compState ]);
  const list = sessionRead();
  const old = list.findIndex(x => x.key === key);
  const now = new Date;
  let name = old >= 0 ? list[old].name : sessionRunName(rep.inputs, now);
  if (old >= 0) list.splice(old, 1);
  else {
    const base = name;
    for (let k = 2; list.some(x => x.name === name); k++) name = `${base}-${k}`;
  }
  const entry = { id: "s" + now.getTime(), name, key, at: now.toISOString(), summary: sessionSummary(res),
    data: Object.assign(rep, { name }) };
  list.unshift(entry);
  while (list.length > SESSION_MAX) list.pop();
  const ok = sessionWrite(list);
  if (!ok) log("This run could not be kept in this session's runs: browser storage is full or blocked.", "warn");
  sessionRender();
  return ok ? name : null;
}

function sessionFmtT(x) {
  return x == null ? "–" : Math.round(x) + " s";
}

function sessionRender() {
  const el = document.getElementById("sessionList");
  if (!el) return;
  const list = sessionRead();
  const cnt = document.getElementById("sessionCount");
  if (cnt) cnt.textContent = list.length ? `(${list.length})` : "";
  if (!list.length) {
    el.innerHTML = '<div class="tip">No runs yet in this tab. Every completed run is listed here.</div>';
    return;
  }
  const e = s => typeof escapeHtml === "function" ? escapeHtml(String(s)) : String(s);
  el.innerHTML = list.map(x => {
    const s = x.summary || {};
    const mb = [ s.mb1, s.mb2 ].map(v => v == null ? "–" : v.toFixed(3) + " %").join(" / ");
    const T = s.Text_C == null ? "–" : s.Text_C.toFixed(1) + " °C";
    const Tpart = s.thermal === "isothermal" ? "isothermal" : `${s.Text_kind || "peak"} T ${T}`;
    return `<div class="lib-item">
      <div>
        <div style="font-family:var(--mono)">${e(x.name)}</div>
        <div class="lib-meta">${s.mode === "des" ? "Desorption" : "Adsorption"} ${e(s.gas1 || "")}/${e(s.gas2 || "")}, ${new Date(x.at).toLocaleTimeString()}:
          t<sub>5</sub> ${sessionFmtT(s.t5)}${s.qdyn != null ? ` (${s.qdyn.toPrecision(3)} mmol/g captured)` : ""}, t<sub>50</sub> ${sessionFmtT(s.t50)}, ${Tpart},
          mole balance error ${mb}, run ${sessionFmtT(s.t_end)}${s.fallback ? ", <b>fallback solver</b>" : ""}</div>
      </div>
      <div class="lib-actions">
        <button class="lib-btn" onclick='sessionLoad("${x.id}", false)' title="Restore the inputs only">Load</button>
        <button class="lib-btn" onclick='sessionLoad("${x.id}", true)' title="Restore the inputs and solve again for the curves">Re-run</button>
        <button class="lib-btn" onclick='sessionSaveToLibrary("${x.id}")' title="Keep the inputs after the tab closes">Keep</button>
        <button class="lib-btn del" onclick='sessionDelete("${x.id}")'>Delete</button>
      </div>
    </div>`;
  }).join("") + `<div class="tip" style="margin-top:8px">Inputs and summary only; the curves come back with Re-run.
    <button class="lib-btn del" style="margin-left:8px" onclick="sessionClear()">Clear list</button></div>`;
}

function sessionLoad(id, rerun) {
  const x = sessionRead().find(r => r.id === id);
  if (!x) {
    showToast("That run is no longer in this session's list", "err");
    return sessionRender();
  }
  applyReport(x.data);
  if (rerun && typeof runSimulation === "function") {
    showToast(`Re-running ${x.name}`);
    runSimulation();
  } else {
    showToast("Inputs restored - click Run for the curves");
  }
}

function sessionSaveToLibrary(id) {
  const x = sessionRead().find(r => r.id === id);
  if (!x || typeof libRead !== "function") return;
  const lib = libRead();
  lib.unshift({ id: "r" + Date.now(), name: x.name, savedAt: x.at, mode: x.data.inputs.simMode, hasResults: false,
    file: null, data: Object.assign({}, x.data, { results: null }) });
  while (lib.length > 25) lib.pop();
  if (libWrite(lib)) showToast(`${x.name} kept in the Case library`);
  else showToast("Case library is full or blocked", "err");
  if (typeof renderLibrary === "function") renderLibrary();
}

function sessionDelete(id) {
  sessionWrite(sessionRead().filter(x => x.id !== id));
  sessionRender();
}

function sessionClear() {
  try {
    sessionStorage.removeItem(SESSION_KEY);
  } catch (e) {}
  sessionRender();
  showToast("This session's runs cleared");
}

document.addEventListener("DOMContentLoaded", sessionRender);
