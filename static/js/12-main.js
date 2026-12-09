// Start-up (initApp) and the heartbeat that tells the desktop server a tab is still open.
const KATEX_CSS_HREF = "vendor/katex/katex.min.css";

window.KATEX_CSS = "";

fetch(KATEX_CSS_HREF).then(r => r.ok ? r.text() : "").then(t => {
  window.KATEX_CSS = t;
}).catch(() => {});

document.querySelectorAll(".foot-year").forEach(el => {
  el.textContent = (new Date).getFullYear();
});

/**
 * Initialises UI: selects, isotherm fields, default preset, modes and previews.
 * Wires debounced input listeners, resize handling and Esc / Ctrl+Shift+Alt+L keys.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - populates and wires the whole sidebar and shell
 */
function initApp() {
  initTheme();
  populateModelSelects();
  populateGasSelects();
  populateExpUnitSelect();
  document.getElementById("modelSel1").value = compState[1].model;
  document.getElementById("modelSel2").value = compState[2].model;
  renderParamFields(1);
  renderParamFields(2);
  document.getElementById("citationBox").textContent = PRESETS.zeolite13x_co2n2.citation;
  onModeChange();
  setMTCMode("macropore", document.querySelector('.mtc-tab[data-mode="macropore"]'));
  onFlowInputModeChange();
  syncDpEquationTabs();
  updateFullerPreview();
  updateMTCPreview();
  updateDispPreview();
  updateThermalCheck();
  updateTrunSuggestion();
  [ "Q_Feed", "v0_input", "y_Feed", "T_Feed", "P_Feed", "r_in", "epsilon", "epsilon_p", "r_p", "tort", "mu", "rho_s" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updateMTCPreviewDebounced);
  });
  [ "Q_Feed", "v0_input", "y_Feed", "T_Feed", "P_Feed", "r_in", "epsilon", "r_p", "mu", "L_column" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updateDispPreviewDebounced);
  });
  [ "Q_Feed", "v0_input", "y_Feed", "T_Feed", "P_Feed", "r_in", "r_out", "r_p", "epsilon", "mu", "Cp_gas", "h_in", "h_out", "k_z" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updateThermalCheckDebounced);
  });
  [ "Q_Feed", "v0_input", "y_Feed", "T_Feed", "P_Feed", "r_in", "epsilon", "L_column", "rho_s" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updateTrunSuggestionDebounced);
  });
  [ "T_Feed", "P_Feed", "r_in", "epsilon", "v0_input" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updateQConv);
  });
  [ "Q_unit", "Q_Tref", "Q_Pref", "DL_custom" ].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updateDispPreviewDebounced);
  });
  renderMath(document.body);
  document.addEventListener("input", e => {
    if (e.target.classList?.contains("input-bad") && !fieldProblem(e.target.id)) {
      e.target.classList.remove("input-bad");
    }
    if (e.target.classList?.contains("input-warn")) e.target.classList.remove("input-warn");
  });
  measureShell();
  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(measureShell);
    [ "header", ".statusbar" ].forEach(sel => {
      const el = document.querySelector(sel);
      if (el) ro.observe(el);
    });
  }
  window.addEventListener("resize", measureShell);
  document.addEventListener("keydown", e => {
    if (e.ctrlKey && e.shiftKey && e.altKey && (e.key === "L" || e.key === "l")) {
      e.preventDefault();
      toggleAdvancedLogs();
      showTab("logs", document.querySelector('.tab[onclick*="logs"]'));
      return;
    }
    if (e.key !== "Escape") return;
    if (document.getElementById("fmtModal")?.hidden === false) return closeFormatGate();
    if (document.getElementById("updateModal")?.hidden === false) return closeUpdateModal();
    if (document.getElementById("creditsModal")?.hidden === false) return closeCredits();
    if (typeof tourActive !== "undefined" && tourActive) return endTour();
    toggleDrawer(false);
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth > 1060) toggleDrawer(false);
  });
}

const BT_TAB_ID = Math.random().toString(36).slice(2) + Date.now().toString(36);
let btHeartbeatTimer = null;

let btDuplicateNoticeShown = false;

/**
 * POSTs this tab's id to /api/heartbeat; warns once if several tabs are open.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - keeps the server alive; may show a multi-tab toast
 */
function btHeartbeat() {
  fetch("/api/heartbeat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: BT_TAB_ID })
  }).then(r => r.ok ? r.json() : null).then(d => {


    // Duplicate tabs share one server and solve queue; warn once only.
    if (!d || btDuplicateNoticeShown || !(d.tabs > 1)) return;
    btDuplicateNoticeShown = true;
    if (typeof showToast === "function") {
      showToast(`This app is open in ${d.tabs} tabs. They share one server and one `
        + "solve queue - your runs and inputs are separate, but closing every tab "
        + "shuts the app down.", "warn", 6000);
    }
  }).catch(() => {});
}

/**
 * Starts a 5 s heartbeat, re-sends on visibility/focus/online/pageshow.
 * Sends /api/bye on pagehide so the server can see the tab close.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - starts timer and registers page lifecycle listeners
 */
function btStartHeartbeat() {
  btHeartbeat();
  if (btHeartbeatTimer) clearInterval(btHeartbeatTimer);
  // Heartbeat every 5 s keeps the server alive while any tab is open.
  btHeartbeatTimer = setInterval(btHeartbeat, 5000);


  // Hidden tabs have timers throttled or stopped: re-announce whenever the tab is live.
  [ "visibilitychange", "focus", "online", "pageshow" ].forEach(ev => {
    const t = ev === "visibilitychange" ? document : window;
    t.addEventListener(ev, () => {
      if (ev !== "visibilitychange" || document.visibilityState === "visible") btHeartbeat();
    });
  });
  window.addEventListener("pagehide", () => {
    const body = JSON.stringify({ id: BT_TAB_ID });
    try {
      // sendBeacon survives page unload; fetch keepalive is the fallback.
      if (navigator.sendBeacon) navigator.sendBeacon("/api/bye", new Blob([body], { type: "application/json" }));
      else fetch("/api/bye", { method: "POST", body, keepalive: true });
    } catch (e) {}
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initApp();
  btStartHeartbeat();
  initUpdateChecks();
  try {
    if (typeof advancedLogsOn === "function" && advancedLogsOn()) setAdvancedLogs(true, true);
  } catch (e) {}
});
