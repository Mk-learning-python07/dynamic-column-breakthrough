/**
 * Application shell: two pages (inputs, results), a six-step input wizard with a
 * case rail, and the hooks that route existing validation and run events
 * to the right step or page. Input ids are a contract with the forms code, saved cases and the
 * report: they must not change.
 */
const V5 = { page: "inputs", step: 0, view: "guided", done: new Set(), ran: false };
const V5_STEPS = [ "Setup", "Isotherms", "Feed & column", "Heat transfer", "Mass transfer", "Run setup" ];
const V5_SECTION_STEP = [
  [ "Feed Gases", 0 ], [ "Isotherm", 1 ], [ "Feed", 2 ], [ "Column", 2 ],
  [ "Thermal", 3 ], [ "Reality", 3 ], [ "Mass Transfer", 4 ]
];

/**
 * Shows one page and hides the other; repaints charts when results open.
 *
 * Inputs:
 *   page : string - "inputs" | "results"
 * Outputs:
 *   void - toggles #v5Inputs / #v5Results and the page switch state
 */
function v5Go(page) {
  V5.page = page;
  const isIn = page === "inputs";
  document.getElementById("v5Inputs").hidden = !isIn;
  document.getElementById("v5Results").hidden = isIn;
  document.getElementById("pgIn").setAttribute("aria-current", isIn ? "page" : "false");
  document.getElementById("pgOut").setAttribute("aria-current", isIn ? "false" : "page");
  document.body.classList.toggle("v5-page-results", !isIn);
  if (!isIn && typeof simData !== "undefined" && simData) requestAnimationFrame(repaintCharts);
  window.scrollTo({ top: 0 });
}

/**
 * Opens a results tab by its showTab key, switching to the results page first.
 *
 * Inputs:
 *   name : string - showTab key (charts, results, expvalidation, params, data, reportlib, logs, howto)
 * Outputs:
 *   void
 */
function v5Tab(name) {
  v5Menu(false);
  if (name === "howto") return v5Help(true);
  v5Go("results");
  const el = document.querySelector(`.tab[onclick*="'${name}'"]`);
  if (el) showTab(name, el);
}

/**
 * Switches between one step at a time and all steps on one page.
 *
 * Inputs:
 *   view : string - "guided" | "all"
 * Outputs:
 *   void
 */
function v5View(view) {
  V5.view = view;
  document.body.classList.toggle("v5-all", view === "all");
  document.getElementById("vG").setAttribute("aria-pressed", String(view === "guided"));
  document.getElementById("vA").setAttribute("aria-pressed", String(view === "all"));
  v5Render();
}

/**
 * Moves to an input step (guided) or scrolls to it (all inputs).
 *
 * Inputs:
 *   i : number - step index 0..4
 * Outputs:
 *   void
 */
function v5GoStep(i) {
  if (V5.page !== "inputs") v5Go("inputs");
  if (V5.view === "all") {
    document.querySelector(`.v5-step[data-step="${i}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  V5.done.add(V5.step);
  V5.step = Math.max(0, Math.min(V5_STEPS.length - 1, i));
  v5Render();
  window.scrollTo({ top: 0 });
}

/**
 * Steps forward or back through the wizard.
 *
 * Inputs:
 *   d : number - +1 or -1
 * Outputs:
 *   void
 */
function v5StepBy(d) {
  const n = V5.step + d;
  if (d > 0 && V5.step === V5_STEPS.length - 1) return runSimulation();
  if (n >= 0 && n < V5_STEPS.length) v5GoStep(n);
}

/**
 * Redraws the stepper, the visible step and the navigation labels.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5Render() {
  document.getElementById("v5Stepper").innerHTML = V5_STEPS.map((t, i) => {
    const fl = V5_FLAGS.steps[i], clean = !fl || (!fl.err.length && !fl.warn.length);
    const cur = V5.view === "guided" && i === V5.step, done = V5.done.has(i) && !cur && clean;
    return `${i ? `<span class="link${V5.done.has(i - 1) ? " done" : ""}"></span>` : ""}<button type="button" class="step${cur ? " cur" : ""}${done ? " done" : ""}" onclick="v5GoStep(${i})"${cur ? ' aria-current="step"' : ""}><span class="dot">${done ? "✓" : i + 1}</span><span class="lbl">${t.replace("&", "&amp;")}</span>${v5Flag(i)}</button>`;
  }).join("");
  document.querySelectorAll(".v5-step").forEach(s => s.classList.toggle("on", +s.dataset.step === V5.step));
  const last = V5.step === V5_STEPS.length - 1;
  const next = last ? "" : "Next: " + V5_STEPS[V5.step + 1];
  const nb = document.getElementById("v5Next"), mb = document.getElementById("v5MNext");
  [ nb, mb ].forEach(b => {
    if (!b) return;
    b.textContent = last ? "Run simulation" : next;
    b.disabled = false;
    b.classList.toggle("run", last);
    b.classList.toggle("primary", !last);
  });
  document.getElementById("v5Back").disabled = V5.step === 0;
  v5Summary();
  document.body.dataset.step = V5.step;
  requestAnimationFrame(() => { v5Info(); v5IsoPreview(); v5SliderSync(); });
}

/**
 * Fills the case summary in the rail from the live inputs.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - writes #v5Summary
 */
function v5Summary() {
  const el = document.getElementById("v5Summary");
  if (!el) return;
  const sel = document.getElementById("presetSel");
  const preset = sel ? (sel.options[sel.selectedIndex]?.text || "").replace(/\s*\[default\]/, "").replace(/\s*\(.*\)\s*$/, "").replace(/\s+-\s+/, ", ") : "";
  const g1 = document.getElementById("gas1")?.value || "", g2 = document.getElementById("gas2")?.value || "";
  const mode = document.getElementById("simMode")?.value === "des" ? "desorption" : "adsorption";
  const mix = typeof isothermMode !== "undefined" && isothermMode === "IAST" ? "IAST" : "extended Langmuir";
  const flowQ = document.getElementById("flowInputMode")?.value !== "v0";
  const unit = typeof qUnitLabel === "function" && typeof qUnitKey === "function" ? qUnitLabel(qUnitKey()) : "SLPM";
  const tipOf = { y: "Feed mole fraction of Component 1", Q: "Feed flow rate", v: "Interstitial gas velocity at the feed", T: "Feed temperature", P: "Feed pressure at the column inlet", L: "Column (bed) length" };
  const row = (k, v) => `<dt data-tip="${tipOf[k.charAt(0)] || ""}">${k}</dt><dd>${v}</dd>`;
  const uv = (id, base) => { const px = document.getElementById(id + "__u"); return px ? `${px.value} ${px.dataset.unit}` : `${gv(id)} ${base}`; };
  el.innerHTML = `<div class="mat">${escapeHtml(preset)}</div><div class="sub">${g1} / ${g2}</div><div class="sub">${mode}, ${mix}</div>
    <dl class="kv">${row("y<sub>feed</sub>", gv("y_Feed"))}${flowQ ? row("Q<sub>feed</sub>", `${gv("Q_Feed")} ${unit}`) : row("v<sub>0</sub>", uv("v0_input", "m/s"))}${row("T<sub>feed</sub>", uv("T_Feed", "°C"))}${row("P<sub>feed</sub>", uv("P_Feed", "bar"))}${row("L", uv("L_column", "m"))}</dl>`;
}

/**
 * Opens or closes the Case menu.
 *
 * Inputs:
 *   force : boolean? - true open, false close, undefined toggle
 * Outputs:
 *   void
 */
function v5Menu(force) {
  const m = document.getElementById("caseMenu");
  if (!m) return;
  m.hidden = force === undefined ? !m.hidden : !force;
  document.getElementById("caseBtn").setAttribute("aria-expanded", String(!m.hidden));
}

/**
 * Routes a section title (as the forms code names it) to the input step that holds it.
 *
 * Inputs:
 *   substr : string - part of a section title
 * Outputs:
 *   void
 */
function openSectionByTitle(substr) {
  if (/Experimental/i.test(substr)) return v5Tab("expvalidation");
  if (/Report/i.test(substr)) return v5GoStep(5);
  const hit = V5_SECTION_STEP.find(([t]) => substr.toLowerCase().includes(t.toLowerCase()));
  if (hit) v5GoStep(hit[1]);
}

/**
 * Shows the step that holds a field and scrolls to it.
 *
 * Inputs:
 *   el : Element - the input to reveal
 * Outputs:
 *   void
 */
function openSectionByTitle_forField(el) {
  if (!el) return;
  const st = el.closest(".v5-step");
  if (st) {
    if (V5.page !== "inputs") v5Go("inputs");
    if (V5.view === "guided" && +st.dataset.step !== V5.step) v5GoStep(+st.dataset.step);
  } else if (el.closest("#v5Rail")) {
    v5Go("inputs");
  }
  requestAnimationFrame(() => el.scrollIntoView({ behavior: "smooth", block: "center" }));
}

/**
 * No-op: sections are always-open cards; kept because the forms code calls it.
 *
 * Inputs:
 *   hdr : Element - unused
 * Outputs:
 *   void
 */
function toggleSection(hdr) {}

/**
 * Shows or hides the "inputs changed" banner and dims the result tiles.
 *
 * Inputs:
 *   on : boolean - true when the displayed results no longer match the inputs
 * Outputs:
 *   void - sets window.v5Stale, toggles #v5StaleBanner and #v5Tiles.stale
 */
function v5SetStale(on) {
  on = !!on;
  window.v5Stale = on;
  const tiles = document.getElementById("v5Tiles");
  if (!tiles) return;
  let b = document.getElementById("v5StaleBanner");
  if (on && !b) {
    b = document.createElement("div");
    b.id = "v5StaleBanner";
    b.setAttribute("role", "status");
    b.textContent = "Inputs changed since this run - Run again to update the results";
    tiles.parentNode.insertBefore(b, tiles);
  }
  if (b) b.hidden = !on;
  tiles.classList.toggle("stale", on);
}

/**
 * Marks the results stale after an input edit, if results are on screen.
 *
 * Inputs:
 *   e : Event - input, change or click event
 * Outputs:
 *   void - calls v5SetStale(true) for edits inside the inputs page
 */
function v5StaleWatch(e) {
  if (typeof simData === "undefined" || !simData || window.v5Stale) return;
  const t = e.target;
  if (!t || !t.closest || !t.closest("#v5Inputs")) return;
  if (e.type === "click") {
    const tab = t.closest(".mtc-tab");
    if (!tab || tab.classList.contains("active")) return;
  } else if (!t.closest("input, select, textarea")) return;
  v5SetStale(true);
}

/**
 * Wraps renderResults so a finished run lands on the results page.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - replaces window.renderResults
 */
function v5HookResults() {
  if (typeof renderResults !== "function" || renderResults.__v5) return;
  const orig = renderResults;
  const wrapped = function (result) {
    const out = orig.apply(this, arguments);
    v5SetStale(false);
    try { v5Tiles(result); } catch (e) { console.warn("tiles", e); }
    V5.ran = true;
    V5_STEPS.forEach((_, i) => V5.done.add(i));
    document.getElementById("resBadge").textContent = "✓";
    v5Go("results");
    const t = document.querySelector('.tab[onclick*="\'charts\'"]');
    if (t) showTab("charts", t);
    requestAnimationFrame(() => { v5ChartBars(); v5Clamp(); });
    return out;
  };
  wrapped.__v5 = true;
  window.renderResults = wrapped;
  const grid = document.getElementById("chartGrid");
  if (grid && window.MutationObserver) {
    let q = null;
    new MutationObserver(() => { clearTimeout(q); q = setTimeout(v5ChartBars, 30); }).observe(grid, { childList: true, subtree: true });
  }
  const inp = document.getElementById("v5Inputs");
  if (inp && window.MutationObserver) {
    let q = null;
    new MutationObserver(() => { clearTimeout(q); q = setTimeout(() => { v5Info(); v5Tips(); }, 120); }).observe(inp, { childList: true, subtree: true });
  }
}

/**
 * One-time setup, after initApp has populated the inputs.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5Init() {
  v5HookResults();
  v5Render();
  let t = null;
  const refresh = () => { clearTimeout(t); t = setTimeout(() => { v5Summary(); v5Checks(); v5UnitSync(false); v5IsoPreview(); v5SliderSync(); v5MtcFields(); v5BedDerived(); v5DiamField(); v5Info(); v5AlsoUsed(); }, 200); };
  setTimeout(v5Checks, 600);
  document.addEventListener("input", refresh);
  document.addEventListener("change", refresh);
  ["input", "change"].forEach(n => document.addEventListener(n, v5StaleWatch));
  document.addEventListener("click", v5StaleWatch, true);
  document.addEventListener("click", e => { if (!e.target.closest(".menu")) v5Menu(false); });
  document.addEventListener("keydown", e => {
    if (e.altKey && V5.page === "inputs" && V5.view === "guided") {
      if (e.key === "ArrowRight") { e.preventDefault(); v5StepBy(1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); v5StepBy(-1); }
    }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      const rb = document.getElementById("runBtn");
      if (rb && !rb.disabled && rb.style.display !== "none") runSimulation();
    }
    if (e.key === "Escape") { v5Menu(false); v5Help(false); }
    if (v5TI >= 0 && (e.key === "ArrowRight" || e.key === "ArrowLeft") && !e.altKey) {
      e.preventDefault();
      v5TourGo(e.key === "ArrowRight" ? 1 : -1);
    }
  });
  addEventListener("resize", v5TourSync);
  addEventListener("scroll", v5TourSync, { passive: true });
  v5HelpInit();
  try { v5UnitInit(); v5GasChips(); } catch (e) { console.warn("units/chips", e); }
  try { v5Sliders(); v5TipInit(); v5Tips(); v5MtcFields(); v5BedDerived(); v5DiamField(); v5Info(); } catch (e) { console.warn("v5 widgets", e); }
  new MutationObserver(() => v5IsoPreview()).observe(document.documentElement, { attributes: true, attributeFilter: [ "data-theme" ] });
  const ver = document.getElementById("v5Ver");
  if (ver && typeof APP_VERSION !== "undefined") ver.textContent = APP_VERSION;
  v5UiModeInit();
}

// Tour steps. adv: Advanced only; basic: Basic only; bb: the text Basic shows instead of b; run: needs a result.
const V5_TOUR = [
  { sel: ".pageswitch", step: 0, t: "Two pages", b: "Inputs describe the case. Results fill in after a run, and the tick shows one is ready." },
  { sel: ".uimode", t: "Basic or Advanced",
    b: "Advanced shows every model input: diffusivity models, transport resistances, wall and heat-transfer coefficients, pressure drop, inlet condition, grid and checks.",
    bb: "Basic shows the inputs a breakthrough needs. Everything else keeps its preset value, is still used, and is listed under \"Also used in this step\". Switch to Advanced at any time to see or change it." },
  { sel: ".stepbar", t: "Six input steps", b: "Click any step to jump. Guided shows one step at a time; All inputs puts every step on one page. Alt + arrow keys also move between steps. A round i next to a title opens its notes, and hovering a dotted label says what the symbol means." },
  { sel: "#presetCard", step: 0, t: "Start from a preset",
    b: "A preset loads a published material: the mixing rule, both isotherms and heats of adsorption, and the bed and heat-transfer values where the paper gives them. A yellow line says which values are 13X defaults instead; the i note cites the source." },
  { sel: "#gasCard", step: 0, t: "Gas pair", b: "Component 1 is the strongly adsorbed gas. Changing a gas keeps the preset's isotherm parameters, so enter the new gas's isotherm in step 2; Checks warns until you do." },
  { sel: "#mixCard", step: 1, adv: true, t: "Mixing rule first", b: "It decides which isotherm models are allowed: competitive limits both components to SSL or DSL." },
  { sel: "#comp1Card", step: 1, t: "One card per component", b: "Model, basis, parameters and heat of adsorption. Parameter names and units follow the model and basis." },
  { sel: "#isoPrevCard", step: 1, t: "Isotherm preview", b: "Both pure-component isotherms at the feed temperature (solid) and a hotter one (dashed), with the mixture loadings at the feed below. Zoom, save a PNG or export the curves as CSV from its toolbar." },
  { sel: "#flowCard", step: 2, t: "Flow in your units",
    b: "Pick the unit your flow controller reads; the line underneath converts it and shows the interstitial velocity. Inlet holds: Velocity (Haghpanah 2013) or Molar flow (a mass-flow controller); they differ when the pressure drop is large.",
    bb: "Pick the unit your flow controller reads. The line underneath converts it and shows the interstitial velocity." },
  { sel: "#thermalCard", step: 3, t: "Thermal mode", b: "How the column exchanges heat: non-isothermal (bed, wall and ambient), insulated, ideal adiabatic or isothermal. The heat capacities and wall values come from the preset.", bb: "Basic starts isothermal, which needs no heat-transfer data; ideal adiabatic is the hot limit (no heat leaves the bed). A real column lies between the two." },
  { sel: "#rcCard", step: 3, adv: true, t: "Reality check", b: "Your heat-transfer coefficients against published correlations. Large differences are common; treat them as a prompt to check." },
  { sel: "#ldfCard", step: 4, t: "Mass-transfer rate",
    b: "Choose the rate-limiting resistance (film, macropore, micropore, combined) or a constant k fitted to a breakthrough. The preview gives the equilibrium loadings and rate constants at the feed.",
    bb: "Macropore computes k from the particle; Constant k takes a value fitted to a measured breakthrough, the same for both gases if you tick it. The preview gives the rate constants at the feed." },
  { sel: ".v5-step[data-step=\"4\"] .v5-also", step: 4, basic: true, t: "Also used", b: "Each step lists the values Basic does not show but the run still uses, with Change in Advanced to edit them." },
  { sel: "#trunCard", step: 5, t: "Run length",
    b: "Set t_run with the slider or the box (the shaded band is the suggested range for this mode), or tick Automatic run length. Next on this step runs; Ctrl + Enter runs from anywhere.",
    bb: "Name the case and run. The run length is automatic: the run continues until the outlet reaches the feed (adsorption) or the bed is clean (desorption) and the temperatures settle. Ctrl + Enter runs from anywhere." },
  { sel: "#v5ChecksCard", t: "Checks", b: "Inputs to fix, warnings and the run length, live. Click a line to jump to the input it is about." },
  { sel: "#caseCard", t: "Case summary", b: "The key inputs at a glance, and Back / Next through the steps." },
  { sel: "#v5Tiles", page: "results", run: true, t: "Results at a glance", b: "Breakthrough (or bed clearing) time, the amount captured per gram by breakthrough, the loadings against the isotherm at feed conditions, the temperature extreme, and the solver checks. They check the numerical solution, not whether the inputs describe your material." },
  { sel: "#chartXAxisToggle", page: "results", run: true, t: "Reading the charts", b: "Time or dimensionless time on the x-axis. Front shows the window where the outlet and temperatures change; Full run shows the whole run." },
  { sel: ".tab-bar", page: "results", t: "Result tabs", b: "Charts, mass balance, experimental validation, computed parameters, raw data, saved cases and logs." },
  { sel: "#caseBtn", t: "Case menu", b: "Load, save and export a case, or open the case library." },
  { sel: "#v5HowBtn", t: "How to", b: "Opens the full guide on its own page, over whatever you are working on: what the tool does, a quick start, reading the charts and the validation file format. Replay this tour with the Tour button next to it." }
];
let v5TI = -1;

/**
 * Starts the guided tour.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - shows the tour overlay at step 1
 */
function startTour() {
  v5Menu(false);
  if (!document.getElementById("v5Tour")) {
    const d = document.createElement("div");
    d.id = "v5Tour";
    d.hidden = true;
    d.innerHTML = '<div id="v5TourBlock"></div><div id="v5TourHole"></div><div id="v5TourPop" role="dialog" aria-modal="true" aria-labelledby="v5TourT" tabindex="-1"></div>';
    document.body.appendChild(d);
  }
  v5TI = 0;
  if (typeof tourActive !== "undefined") tourActive = true;
  document.getElementById("v5Tour").hidden = false;
  v5TourShow();
}

/**
 * Ends the guided tour.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function endTour() {
  v5TI = -1;
  if (typeof tourActive !== "undefined") tourActive = false;
  const t = document.getElementById("v5Tour");
  if (t) t.hidden = true;
}

/**
 * Moves the tour forward or back; finishing past the last step ends it.
 *
 * Inputs:
 *   d : number - +1 or -1
 * Outputs:
 *   void
 */
function v5TourGo(d) {
  if (v5TI < 0) return;
  let n = v5TI + d;
  while (n >= 0 && n < V5_TOUR.length && v5TourHidden(V5_TOUR[n])) n += d;
  if (n < 0) return;
  if (n >= V5_TOUR.length) return endTour();
  v5TI = n;
  v5TourShow();
}

/**
 * True when a tour step points at something Basic mode hides.
 *
 * Inputs:
 *   s : object - V5_TOUR entry
 * Outputs:
 *   boolean
 */
function v5TourHidden(s) {
  const basic = document.body.classList.contains("ui-basic");
  if ((s.adv && basic) || (s.basic && !basic)) return true;
  if (s.run && (typeof simData === "undefined" || !simData)) return true;
  const el = document.querySelector(s.sel);
  if (!el) return true;
  return basic && !!el.closest("[data-adv]");
}

/**
 * Brings the current tour target into view and renders the popover.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5TourShow() {
  const s = V5_TOUR[v5TI];
  if (s.page === "results") v5Go("results");
  else {
    if (V5.page !== "inputs") v5Go("inputs");
    if (s.step !== undefined && V5.view === "guided" && V5.step !== s.step) v5GoStep(s.step);
  }
  const el = document.querySelector(s.sel);
  if (el) el.scrollIntoView({ block: "center" });
  const txt = document.body.classList.contains("ui-basic") && s.bb ? s.bb : s.b;
  const body = escapeHtml(txt).replace(/t_run/g, "t<sub>run</sub>");
  const shown = V5_TOUR.filter(x => !v5TourHidden(x)), pos = shown.indexOf(s) + 1;
  const last = pos === shown.length, first = pos === 1;
  document.getElementById("v5TourPop").innerHTML = `<div class="tp-h"><span>${pos} / ${shown.length}</span><button type="button" class="btn ghostb" onclick="endTour()" aria-label="End tour">✕</button></div><h3 id="v5TourT">${s.t}</h3><p>${body}</p><div class="tp-f"><button type="button" class="btn" onclick="v5TourGo(-1)"${first ? " disabled" : ""}>Back</button><button type="button" class="btn primary" onclick="v5TourGo(1)">${last ? "Finish" : "Next"}</button></div>`;
  requestAnimationFrame(v5TourSync);
}

/**
 * Positions the highlight around the target and the popover next to it.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5TourSync() {
  if (v5TI < 0) return;
  const el = document.querySelector(V5_TOUR[v5TI].sel), hole = document.getElementById("v5TourHole"), pop = document.getElementById("v5TourPop");
  if (!el || !hole) return;
  const r = el.getBoundingClientRect(), pad = 6;
  Object.assign(hole.style, { left: r.left - pad + "px", top: r.top - pad + "px", width: r.width + pad * 2 + "px", height: r.height + pad * 2 + "px" });
  const pw = pop.offsetWidth, ph = pop.offsetHeight, vw = innerWidth, vh = innerHeight;
  let top = r.bottom + 14;
  if (top + ph > vh - 12) top = r.top - ph - 14;
  if (top < 12) top = Math.min(vh - ph - 12, Math.max(12, r.top + 12));
  pop.style.top = top + "px";
  pop.style.left = Math.min(Math.max(12, r.left), vw - pw - 12) + "px";
  pop.focus({ preventScroll: true });
}

document.addEventListener("DOMContentLoaded", () => setTimeout(v5Init, 0));

/**
 * Builds the How-to page once: moves the guide out of the results tabs into its own overlay with a section index.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - creates #v5Help, hides the How To Use tab
 */
function v5HelpInit() {
  const box = document.querySelector("#howtoArea .howto-box");
  if (!box || document.getElementById("v5Help")) return;
  const d = document.createElement("div");
  d.id = "v5Help";
  d.className = "v5-help";
  d.hidden = true;
  d.setAttribute("role", "dialog");
  d.setAttribute("aria-modal", "true");
  d.setAttribute("aria-labelledby", "v5HelpT");
  d.innerHTML = '<div class="v5-help-top"><div class="v5-help-in"><h2 id="v5HelpT">How to use</h2><nav class="v5-help-toc" aria-label="Guide sections"></nav><button type="button" class="btn" onclick="v5Help(false)">Close<span class="k">Esc</span></button></div></div><div class="v5-help-body"><div class="v5-help-in"></div></div>';
  const toc = d.querySelector(".v5-help-toc");
  box.querySelectorAll("h3").forEach((h, i) => {
    h.id = h.id || "v5h" + i;
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = h.textContent;
    b.onclick = () => h.scrollIntoView({ behavior: "smooth", block: "start" });
    toc.appendChild(b);
  });
  d.querySelector(".v5-help-body .v5-help-in").appendChild(box);
  document.body.appendChild(d);
  const tab = document.querySelector('.tab[onclick*="howto"]');
  if (tab) tab.style.display = "none";
}

/**
 * Opens or closes the How-to page; typesets its math on first open.
 *
 * Inputs:
 *   open : boolean - true to show
 * Outputs:
 *   void - toggles #v5Help and body scroll lock
 */
function v5Help(open) {
  const d = document.getElementById("v5Help");
  if (!d || d.hidden === !open) return;
  d.hidden = !open;
  document.body.classList.toggle("v5-help-open", !!open);
  if (open) {
    v5Menu(false);
    if (!d.dataset.math && typeof renderMath === "function") { renderMath(d); d.dataset.math = "1"; }
    d.querySelector(".v5-help-body").scrollTop = 0;
    d.querySelector(".v5-help-top .btn").focus();
  } else {
    const b = document.getElementById("v5HowBtn");
    if (b) b.focus();
  }
}

const V5_FLAGS = { steps: [], run: { err: [], warn: [] } };

/**
 * Live input check: runs the pre-flight rules without side effects, outlines
 * bad (red) and advisory (yellow) fields, and flags the step that holds them.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates V5_FLAGS, field classes, stepper and Run card badges
 */
function v5Checks() {
  if (typeof FIELD_RULES === "undefined") return;
  const bad = [], warn = [];
  try {
    for (const id of Object.keys(FIELD_RULES)) {
      if (!fieldApplies(id)) continue;
      const m = fieldProblem(id);
      if (m) bad.push([ id, m ]);
    }
    crossFieldProblems().forEach(p => bad.push(p));
    isothermProblems().concat(mtcProblems()).forEach(p => bad.push(p));
    advisoryProblems().forEach(p => warn.push(p));
    const tr = document.getElementById("t_run"), bc = tr ? tr.style.borderColor : "";
    const autoT = typeof autoRunActive === "function" && autoRunActive();   // t_run is not used when automatic
    if (!autoT && /red|orange/.test(bc)) { const B = trunBand(); warn.push([ "t_run", /red/.test(bc) ? "t_run is too short for the front to arrive" : `t_run is outside the suggested ${B.lo}–${B.hi}× range` ]); }
  } catch (e) { return; }
  V5_FLAGS.steps = V5_STEPS.map(() => ({ err: [], warn: [] }));
  V5_FLAGS.run = { err: [], warn: [] };
  document.querySelectorAll(".v5-live-bad,.v5-live-warn").forEach(el => {
    el.classList.remove("v5-live-bad", "v5-live-warn", "input-bad", "input-warn");
  });
  document.querySelectorAll(".v5-msg").forEach(m => m.remove());
  const msgs = new Map();
  const put = (list, kind) => list.forEach(([ id, msg ]) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.add(kind === "err" ? "input-bad" : "input-warn", kind === "err" ? "v5-live-bad" : "v5-live-warn");
    const px = document.getElementById(id + "__u");
    if (px) px.classList.add(kind === "err" ? "input-bad" : "input-warn", kind === "err" ? "v5-live-bad" : "v5-live-warn");
    const fld = el.closest(".field") || el.parentElement;
    if (fld && (kind === "err" || !msgs.has(fld))) msgs.set(fld, [ kind, String(msg).replace(/<[^>]+>/g, "") ]);
    const sec = el.closest(".v5-step");
    const bin = sec ? V5_FLAGS.steps[+sec.dataset.step] : el.closest("#v5Rail") ? V5_FLAGS.run : null;
    if (bin) bin[kind].push({ id, msg: String(msg).replace(/<[^>]+>/g, "") });
  });
  put(warn, "warn");
  put(bad, "err");
  msgs.forEach(([ kind, text ], fld) => {
    const d = document.createElement("div");
    d.className = "v5-msg " + kind;
    d.setAttribute("role", kind === "err" ? "alert" : "status");
    d.textContent = text;
    fld.appendChild(d);
  });
  v5Render();
  const rc = document.querySelector("#runCard h3");
  v5ChecksPanel();
  if (rc) {
    rc.querySelector(".flag")?.remove();
    const f = V5_FLAGS.run;
    if (f.err.length || f.warn.length) rc.insertAdjacentHTML("beforeend", v5FlagHtml(f, -1));
  }
}

/**
 * Badge HTML for one step: red count for improper inputs, yellow ! for warnings.
 *
 * Inputs:
 *   i : number - step index
 * Outputs:
 *   html : string - badge or ""
 */
function v5Flag(i) {
  const f = V5_FLAGS.steps[i];
  return f ? v5FlagHtml(f, i) : "";
}

/**
 * Renders a flag badge whose tooltip lists the messages; clicking it opens the
 * step and focuses the first flagged field.
 *
 * Inputs:
 *   f : {err:[], warn:[]} - flagged messages
 *   i : number - step index, -1 for the Run card
 * Outputs:
 *   html : string - badge or ""
 */
function v5FlagHtml(f, i) {
  const esc = s => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  if (f.err.length) {
    return `<span class="flag err" role="img" aria-label="${f.err.length} improper input${f.err.length > 1 ? "s" : ""}" title="${esc(f.err.map(x => x.msg).join("\n"))}" onclick="event.stopPropagation();v5FocusFlag(${i})">${f.err.length}</span>`;
  }
  if (f.warn.length) {
    return `<span class="flag warn" role="img" aria-label="${f.warn.length} warning${f.warn.length > 1 ? "s" : ""}" title="${esc(f.warn.map(x => x.msg).join("\n"))}" onclick="event.stopPropagation();v5FocusFlag(${i})">!</span>`;
  }
  return "";
}

/**
 * Opens the flagged step and focuses its first improper (else advisory) field.
 *
 * Inputs:
 *   i : number - step index, -1 for the Run card
 * Outputs:
 *   void - navigates and focuses
 */
function v5FocusFlag(i) {
  const f = i < 0 ? V5_FLAGS.run : V5_FLAGS.steps[i];
  if (!f) return;
  if (i >= 0) { v5Go("inputs"); v5GoStep(i); }
  const hit = f.err[0] || f.warn[0];
  const el = hit && (document.getElementById(hit.id + "__u") || document.getElementById(hit.id));
  // a flagged input that Basic hides: show it (Advanced) rather than scroll to nothing
  if (el && el.closest("[data-adv]") && document.body.classList.contains("ui-basic")) {
    setUiMode("advanced", true);
    if (typeof showToast === "function") showToast("Switched to Advanced to show the input this message is about.");
  }
  if (el) setTimeout(() => { el.scrollIntoView({ block: "center", behavior: "smooth" }); el.focus({ preventScroll: true }); }, 60);
}

/**
 * Collapses long help text to two lines with a More / Less toggle.
 *
 * Inputs:
 *   root : Element - subtree to scan (default: inputs page and results)
 * Outputs:
 *   void - adds .v5-clamp and a toggle button where text overflows
 */
function v5Clamp(root) {
  const scope = root || document;
  scope.querySelectorAll("#v5Results .mb-how, #v5Results .mb-read, #v5Results .tab-intro").forEach(el => {
    if (el.id === "trunSuggestion" || el.id === "qConvTip" || el.closest(".field-hint")) return;
    if (el.querySelector('[style*="--red"],[style*="--orange"]')) return;
    if (el.dataset.v5open === "1" || !el.offsetParent) return;
    el.classList.add("v5-clamp");
    if (el.matches(".citation-box, .tab-intro")) el.classList.add("v5-boxed");
    const over = el.scrollHeight > el.clientHeight + 4;
    let btn = el.nextElementSibling && el.nextElementSibling.classList.contains("v5-more") ? el.nextElementSibling : null;
    if (!over) {
      el.classList.remove("v5-clamp");
      if (btn) btn.remove();
      return;
    }
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "v5-more";
      btn.textContent = "More";
      btn.onclick = () => {
        const open = el.dataset.v5open !== "1";
        el.dataset.v5open = open ? "1" : "";
        el.classList.toggle("v5-clamp", !open);
        btn.textContent = open ? "Less" : "More";
      };
      el.after(btn);
    }
  });
}

/**
 * Time at which a series first crosses a level (linear interpolation).
 *
 * Inputs:
 *   t : number[] - time [s]
 *   y : number[] - series
 *   lvl : number - level
 *   up : boolean - true for a rising crossing
 * Outputs:
 *   tc : number - crossing time [s], NaN if never reached
 */
/**
 * Component 1 taken up by the adsorbent from t = 0 to tEnd, per kg (= mmol/g): feed in minus the
 * outlet integral minus the gas held in the bed voids (full bed at feed gas, an upper bound that
 * is a fraction of a percent for a strong adsorbent).
 *
 * Inputs:
 *   res  : object - {out, meta}
 *   tEnd : number - end time [s], e.g. t5
 * Outputs:
 *   q : number - mol/kg (NaN if not computable)
 */
function v5DynCapacity(res, tEnd) {
  const m = res && res.meta, o = res && res.out;
  if (!m || !o || !m.mb1 || !(m.mass_ads > 0) || !(m.flowConst > 0) || !isFinite(tEnd) || !o.vout || !o.Pout || !o.Tout) return NaN;
  const T = o.time, tLast = T[T.length - 1];
  if (!(tLast > 0)) return NaN;
  const fin = m.mb1.n_in / tLast;
  const f = i => m.flowConst * o.vout[i] * o.y1out[i] * (o.Pout[i] / m.P0) / ((o.Tout[i] + 273.15) / m.T0_K);
  let integ = 0;
  for (let i = 1; i < T.length && T[i - 1] < tEnd; i++) {
    const t1 = Math.min(T[i], tEnd), dt = T[i] - T[i - 1];
    const f1 = dt > 0 ? f(i - 1) + (f(i) - f(i - 1)) * (t1 - T[i - 1]) / dt : f(i);
    integ += 0.5 * (f(i - 1) + f1) * (t1 - T[i - 1]);
  }
  const inp = m.inputs || {}, eps = parseFloat(inp.epsilon), ep = parseFloat(inp.epsilon_p);
  const hold = m.flowConst * (m.Lv0 || 0) * m.y_Feed * (1 + (eps > 0 && ep >= 0 ? (1 - eps) * ep / eps : 0));
  return (fin * tEnd - integ - hold) / m.mass_ads;
}

function v5Cross(t, y, lvl, up) {
  for (let i = 1; i < y.length; i++) {
    const a = y[i - 1], b = y[i];
    if (up ? (a < lvl && b >= lvl) : (a > lvl && b <= lvl)) {
      const f = (lvl - a) / ((b - a) || 1e-30);
      return t[i - 1] + f * (t[i] - t[i - 1]);
    }
  }
  return NaN;
}

/**
 * Summary tiles and trust line at the top of Results.
 *
 * Inputs:
 *   res : object - {out, meta} simulation result
 * Outputs:
 *   void - fills #v5Tiles
 */
function v5Tiles(res) {
  const host = document.getElementById("v5Tiles");
  if (!host) return;
  if (!res || !res.out || !res.meta) { host.innerHTML = ""; return; }
  const m = res.meta, o = res.out, t = o.time, ads = m.mode === "ads";
  const yF = m.y_Feed, s = x => isFinite(x) ? Math.round(x) + " s" : "not reached";
  const chip = (cls, txt) => `<span class="v5chip ${cls}">${txt}</span>`;
  const t5 = v5Cross(t, o.y1out, 0.05 * yF, ads), t50 = v5Cross(t, o.y1out, 0.5 * yF, ads);
  const bt = `<div class="v5tile" onclick="v5Tab('charts')"><div class="th">${ads ? "Breakthrough" : "Bed clearing"}</div>
    <div class="big">${isFinite(t5) ? Math.round(t5) : "–"}<small> s</small></div>
    <div class="sub">${ads ? "outlet reaches 5 % of \\(y_{feed}\\)" : "outlet falls to 5 % of \\(y_{feed}\\)"}</div>
    <dl>${ads && isFinite(t5) && isFinite(v5DynCapacity(res, t5)) ? `<dt title="${m.gas1 || "Component 1"} taken up by the adsorbent before the outlet reaches 5 % of the feed, per gram; the share of the equilibrium loading at the feed is in brackets">captured by \\(t_5\\)</dt><dd>${v5DynCapacity(res, t5).toPrecision(3)} mmol/g${m.q1e > 0 ? ` (${Math.round(100 * v5DynCapacity(res, t5) / m.q1e)} %)` : ""}</dd>` : ""}<dt>\\(t_{50}\\)</dt><dd>${s(t50)}</dd><dt>front width</dt><dd>${isFinite(t5) && isFinite(t50) ? Math.round(Math.abs(t50 - t5)) + " s" : "–"}</dd><dt>\\(t_{bt}\\), equilibrium</dt><dd>${Math.round(m.bt1)} s</dd></dl></div>`;
  // Loadings are judged at feed conditions (feed y, P, T). Desorption: component 1 is
  // judged by how much left the bed against its initial (feed) loading; component 2 by its
  // final loading against pure gas 2 at feed P and T.
  const load = (i, mb, qs, qe, q0) => {
    if (!mb) return "";
    const flux = "q1_eq_end_actualT" in mb, g = i === 1 ? m.gas1 : m.gas2;
    // Adsorbed phase only (q_solid); q_bt also counts the gas held in the voids, which the isotherm does not.
    const dq = isFinite(mb.q_solid) ? mb.q_solid : mb.q_bt;
    let dev, reached, target, title = `${g} loading`, sub = "% from equilibrium", lab = "at feed";
    if (flux && !ads) {
      const sw = qs - qe;
      reached = -dq; target = qs;
      dev = Math.abs(reached - sw) * 100 / Math.max(Math.abs(sw), 1e-12);
      title = `${g} removed`; sub = "% from the initial loading"; lab = "at feed (initial loading)";
    } else if (flux) {
      const sw = qe - qs;
      dev = Math.abs(dq - sw) * 100 / Math.max(Math.abs(sw), 1e-12);
      reached = (q0 != null && isFinite(q0) ? q0 : qs) + dq; target = qe;
    } else {
      dev = mb.err_pct; reached = mb.q_breakthrough; target = mb.q_eq_target;
      if (!ads) lab = `at feed P and T, pure ${m.gas2}`;
    }
    // Above the feed-condition value: the bed ended cooler than the feed (wall or ambient below feed T).
    const over = isFinite(reached) && isFinite(target) && Math.abs(reached) > Math.abs(target);
    const c = mb.trace ? chip("note", "trace, not assessed") : dev < 5 ? chip("ok", ads ? "at equilibrium" : "bed clean")
      : over ? chip("warn", "above feed equilibrium") : dev < 20 ? chip("warn", "approaching") : chip("err", "well short");
    const c2 = !ads && i === 2 && !mb.trace ? (dev < 5 ? chip("ok", "at equilibrium") : c) : c;
    return `<div class="v5tile" onclick="v5Tab('results')"><div class="th"><span class="sw c${i}"></span>${title} ${c2}</div>
      <div class="big">${isFinite(reached) ? reached.toPrecision(3) : "–"}<small> mol/kg</small></div>
      <div class="sub">${mb.trace ? "" : dev.toFixed(1) + " " + sub}</div>
      <dl><dt>\\(q_${i}^{*}\\) ${lab}</dt><dd>${isFinite(target) ? target.toPrecision(3) : "–"} mol/kg</dd></dl></div>`;
  };
  const Tser = [ [ "25 %", o.T25 ], [ "50 %", o.T50 ], [ "75 %", o.T75 ] ].filter(x => x[1] && x[1].length);
  let ext = ads ? -Infinity : Infinity, where = "", when = NaN;
  Tser.forEach(([ lab, arr ]) => arr.forEach((v, k) => {
    if (ads ? v > ext : v < ext) { ext = v; where = lab; when = t[k]; }
  }));
  const Tf = m.T0_K - 273.15;
  const temp = m.thermalMode === "isothermal"
    ? `<div class="v5tile" onclick="v5Tab('charts')"><div class="th">Bed temperature</div>
    <div class="big">${isFinite(Tf) ? Tf.toFixed(1) : "–"}<small> °C</small></div>
    <div class="sub">Isothermal run: the bed is held at the feed temperature, so the heat of adsorption does not act.</div>
    <div class="sub">For the heat effect, run Ideal adiabatic or Non-isothermal.</div></div>`
    : `<div class="v5tile" onclick="v5Tab('charts')"><div class="th">${ads ? "Peak" : "Lowest"} bed temperature</div>
    <div class="big">${isFinite(ext) ? ext.toFixed(1) : "–"}<small> °C</small></div>
    <div class="sub">${isFinite(ext) ? (ext - Tf >= 0 ? "+" : "") + (ext - Tf).toFixed(1) + " °C from feed, at " + where + " of the bed" : ""}</div>
    <dl><dt>when</dt><dd>${isFinite(when) ? Math.round(when) + " s" : "–"}</dd><dt>final bed</dt><dd>${m.mb1 && isFinite(m.mb1.T_bed_final_C) ? m.mb1.T_bed_final_C.toFixed(1) + " °C" : "–"}</dd></dl></div>`;
  const cl = mb => mb ? (typeof mbClosurePct === "function" ? mbClosurePct(mb) : mb.err_pct) : NaN;
  const clChip = p => !isFinite(p) ? chip("note", "n/a") : p < 5 ? chip("ok", p.toFixed(2) + " %") : p < 10 ? chip("warn", p.toFixed(2) + " %") : chip("err", p.toFixed(2) + " %");
  // Outlet-cell loading vs the mixture isotherm, on the scale of the feed loading: a cleaned bed has
  // q1* near 0, where a relative difference of two tiny numbers reads as a large error.
  const icRef = ic => Math.max(Math.abs(ic.q1_iast), Math.abs(m.q1_eq_start || 0), Math.abs(m.q1_eq_end || 0));
  const ic = m.iastCheck, icP = ic && isFinite(ic.q1_iast) && icRef(ic) > 0 ? 100 * Math.abs(ic.q1_dynamic - ic.q1_iast) / icRef(ic) : NaN;
  const trust = `<div class="v5trust"><span class="lab" title="These check the numerical solution of the model. Whether the model matches a real column depends on the isotherm, mass-transfer and heat-transfer inputs.">Solver checks</span>
    <span>Mole balance error ${m.gas1} ${clChip(cl(m.mb1))}</span><span>${m.gas2} ${clChip(cl(m.mb2))}</span>
    ${isFinite(icP) ? `<span>Outlet cell vs mixture equilibrium ${icP < 2 ? chip("ok", icP.toFixed(2) + " %") : chip("warn", icP.toFixed(2) + " %")}</span>` : ""}
    <span class="v5trust-note">A model prediction from these inputs: check it against measured breakthrough data before using it for design.</span></div>`;
  host.innerHTML = `<div class="v5tiles">${bt}${load(1, m.mb1, m.q1_eq_start, m.q1_eq_end, m.q1_init)}${load(2, m.mb2, m.q2_eq_start, m.q2_eq_end, m.q2_init)}${temp}</div>${trust}`;
  if (typeof renderMath === "function") renderMath(host);
}

/**
 * Moves each chart's zoom toolbar into its title row and drops the duplicate
 * PNG / Expand buttons (the toolbar carries both).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - rearranges .chart-card headers
 */
function v5ChartBars() {
  document.querySelectorAll("#chartGrid .chart-card, #isoPrevCard").forEach(card => {
    const title = card.querySelector(".chart-title"), bar = card.querySelector(".chart-wrap .mp-bar, .iso-wrap .mp-bar");
    if (!title) return;
    title.querySelectorAll(".expand-btn, .dl-btn").forEach(b => { if (!/CSV/.test(b.textContent)) b.remove(); });
    if (bar) {
      title.querySelector(".mp-bar")?.remove();
      bar.classList.add("v5-bar");
      title.appendChild(bar);
    }
  });
}

/**
 * Side-panel checks list built from the live flags and run settings.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - fills #v5ChecksList
 */
function v5ChecksPanel() {
  const el = document.getElementById("v5ChecksList");
  if (!el) return;
  const chip = (cls, txt) => `<span class="v5chip ${cls}">${txt}</span>`;
  const errs = [], warns = [];
  V5_FLAGS.steps.forEach((f, i) => { f.err.forEach(() => errs.push(i)); f.warn.forEach(() => warns.push(i)); });
  const rows = [];
  rows.push([ "Inputs", errs.length ? chip("err", errs.length + " to fix") : chip("ok", "valid"), errs.length ? `v5FocusFlag(${errs[0]})` : "" ]);
  rows.push([ "Warnings", warns.length ? chip("warn", String(warns.length)) : chip("ok", "none"), warns.length ? `v5FocusFlag(${warns[0]})` : "" ]);
  const mix = typeof isothermMode !== "undefined" && isothermMode === "IAST";
  rows.push([ "Mixing rule", mix ? chip("ok", "IAST") : chip("note", "extended Langmuir"), "v5GoStep(1)", true ]);
  const sug = document.getElementById("trunSuggestion")?.textContent || "";
  const bt = +((sug.match(/=\s*(\d+)\s*s\./) || [])[1]), tr = +document.getElementById("t_run")?.value;
  const bc = document.getElementById("t_run")?.style.borderColor || "";
  if (typeof autoRunActive === "function" && autoRunActive()) {
    rows.push([ "Run length", chip("ok", "automatic"), "v5GoStep(5)" ]);
  } else if (isFinite(bt) && bt > 0 && isFinite(tr)) {
    const x = (tr / bt).toFixed(1) + "× \\(t_{bt}\\)";
    rows.push([ "Run length", /red|orange/.test(bc) ? chip("warn", x) : chip("ok", x), "v5GoStep(5)" ]);
  }
  const th = window.v5Therm, tmode = document.getElementById("thermalMode")?.value || "nonisothermal";
  if (tmode !== "nonisothermal")
    rows.push([ "Thermal mode", chip("note", { insulated: "insulated column", adiabatic: "ideal adiabatic", isothermal: "isothermal" }[tmode]), "v5GoStep(3)" ]);
  if (tmode !== "adiabatic" && tmode !== "isothermal" && th && [ th.hin, th.kz, th.hout ].every(isFinite)) {
    const w = tmode === "insulated" ? Math.max(th.hin, th.kz) : Math.max(th.hin, th.kz, th.hout);
    rows.push([ "Heat transfer vs correlations", w < 30 ? chip("ok", "within 30 %") : chip("note", "up to " + w.toFixed(0) + " % off"), "v5GoStep(3)", true ]);
  }
  const ex = typeof expData !== "undefined" && expData;
  rows.push([ "Validation data", ex ? chip("ok", ((ex.t || ex.time || []).length || "") + " rows") : chip("note", "none"), "v5Tab('expvalidation')" ]);
  el.innerHTML = rows.map(([ l, c, a, adv ]) => `<button type="button"${adv ? " data-adv" : ""} ${a ? `onclick="${a}"` : "disabled"}><span>${l}</span>${c}</button>`).join("");
  if (typeof renderMath === "function") renderMath(el);
}

const V5_UNITS = {
  len: { base: "m", u: { m: [ 1, 0 ], cm: [ 0.01, 0 ], mm: [ 0.001, 0 ], ft: [ 0.3048, 0 ], in: [ 0.0254, 0 ] } },
  rp: { base: "mm", u: { mm: [ 1, 0 ], "µm": [ 0.001, 0 ], in: [ 25.4, 0 ] } },
  rho: { base: "kg/m³", u: { "kg/m³": [ 1, 0 ], "g/cm³": [ 1000, 0 ], "lb/ft³": [ 16.01846, 0 ] } },
  temp: { base: "°C", u: { "°C": [ 1, 0 ], K: [ 1, -273.15 ], "°F": [ 5 / 9, -32 * 5 / 9 ] } },
  pbar: { base: "bar", u: { bar: [ 1, 0 ], atm: [ 1.01325, 0 ], kPa: [ 0.01, 0 ], psi: [ 0.0689476, 0 ] } },
  patm: { base: "atm", u: { atm: [ 1, 0 ], bar: [ 1 / 1.01325, 0 ], kPa: [ 1 / 101.325, 0 ], psi: [ 0.068046, 0 ] } },
  vel: { base: "m/s", u: { "m/s": [ 1, 0 ], "cm/s": [ 0.01, 0 ], "ft/s": [ 0.3048, 0 ] } }
};
const V5_UNIT_FIELDS = { L_column: "len", r_in: "len", r_out: "len", r_p: "rp", rho_s: "rho", T_Feed: "temp", T_ambient: "temp", Q_Tref: "temp", P_Feed: "pbar", Q_Pref: "patm", v0_input: "vel" };

/**
 * Converts between a field's base unit and a display unit (base = f*display + o).
 *
 * Inputs:
 *   fam : string - V5_UNITS family key
 *   u : string - display unit
 *   x : number - value
 *   toBase : boolean - direction
 * Outputs:
 *   y : number - converted value
 */
function v5Conv(fam, u, x, toBase) {
  const [ f, o ] = V5_UNITS[fam].u[u] || [ 1, 0 ];
  return toBase ? f * x + o : (x - o) / f;
}

/**
 * Adds a value box plus unit dropdown in front of each dimensional input; the
 * original input stays the source of truth (hidden) so saving, loading and the
 * solver keep base units.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - creates proxies once, then keeps them in sync
 */
function v5UnitInit() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("bt_units") || "{}"); } catch (e) {}
  Object.entries(V5_UNIT_FIELDS).forEach(([ id, fam ]) => {
    const el = document.getElementById(id);
    if (!el || document.getElementById(id + "__u")) return;
    const U = V5_UNITS[fam], unit = U.u[saved[id]] ? saved[id] : U.base;
    const box = document.createElement("div");
    box.className = "v5-ubox";
    box.innerHTML = `<input type="number" class="v5-proxy" id="${id}__u" step="any" aria-label="${(el.labels && el.labels[0] ? el.labels[0].textContent : id).replace(/\s+/g, " ").trim()}"><select class="v5-usel" aria-label="unit">${Object.keys(U.u).map(k => `<option${k === unit ? " selected" : ""}>${k}</option>`).join("")}</select>`;
    el.after(box);
    el.classList.add("v5-orig");
    const lab = document.querySelector(`label[for="${id}"]`);
    if (lab) {
      lab.htmlFor = id + "__u";
      const hide = () => [ ...lab.children ].forEach(ch => { if (/^\[.*\]$/.test(ch.textContent.trim())) ch.classList.add("v5-unit-hidden"); });
      hide();
      setTimeout(hide, 800);
    }
    const px = box.querySelector("input"), us = box.querySelector("select");
    px.dataset.unit = unit;
    px.addEventListener("input", () => {
      const v = parseFloat(px.value);
      el.value = isFinite(v) ? String(parseFloat(v5Conv(fam, px.dataset.unit, v, true).toPrecision(10))) : px.value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    });
    us.addEventListener("change", () => {
      px.dataset.unit = us.value;
      try { const s = JSON.parse(localStorage.getItem("bt_units") || "{}"); s[id] = us.value; localStorage.setItem("bt_units", JSON.stringify(s)); } catch (e) {}
      v5UnitSync(true);
    });
  });
  v5UnitSync(true);
  setInterval(() => { v5UnitSync(false); v5GasChips(); v5DiamSync(false); }, 500);
}

/**
 * Copies each hidden base-unit value into its proxy box (skips a box being edited).
 *
 * Inputs:
 *   force : boolean - also update a focused box
 * Outputs:
 *   void - updates .v5-proxy values
 */
function v5UnitSync(force) {
  Object.entries(V5_UNIT_FIELDS).forEach(([ id, fam ]) => {
    const el = document.getElementById(id), px = document.getElementById(id + "__u");
    if (!el || !px || (!force && document.activeElement === px)) return;
    const v = parseFloat(el.value);
    const s = isFinite(v) ? String(parseFloat(v5Conv(fam, px.dataset.unit, v, false).toPrecision(6))) : el.value;
    if (px.value !== s) px.value = s;
    px.placeholder = el.placeholder || "";
    px.disabled = el.disabled;
  });
}

/**
 * Gas pair as chips: one row per component, mirroring the hidden select's options.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - (re)renders .v5-chips after #gas1 / #gas2 when options or value change
 */
function v5GasChips() {
  [ "gas1", "gas2" ].forEach(id => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const sig = sel.value + "|" + [ ...sel.options ].map(o => o.value + (o.disabled ? "x" : "")).join(",");
    let box = sel.parentElement.querySelector(".v5-chips");
    if (box && box.dataset.sig === sig) return;
    if (!box) {
      box = document.createElement("div");
      box.className = "v5-chips";
      box.setAttribute("role", "group");
      box.setAttribute("aria-label", id === "gas1" ? "Component 1 gas" : "Component 2 gas");
      sel.after(box);
      sel.classList.add("v5-orig");
    }
    box.dataset.sig = sig;
    const pretty = t => t.replace(/(\d)/g, d => "₀₁₂₃₄₅₆₇₈₉"[+d]);
    box.innerHTML = [ ...sel.options ].map(o => {
      const inert = /^(He|Ar|Kr)$/.test(o.value);
      return `<button type="button" class="chip${inert ? " inert" : ""}" aria-pressed="${o.value === sel.value}"${o.disabled ? " disabled" : ""} data-v="${o.value}" title="${inert ? "Inert carrier, Component 2 only" : ""}">${pretty(o.textContent.trim())}</button>`;
    }).join("");
    box.querySelectorAll("button").forEach(b => b.onclick = () => {
      if (sel.value === b.dataset.v) return;
      sel.value = b.dataset.v;
      sel.dispatchEvent(new Event("change", { bubbles: true }));
      setTimeout(v5GasChips, 0);
    });
  });
}

/**
 * Isotherm preview drawn with the results plot engine: pure-component q*(P) for
 * both components at T_feed (solid) and T_feed + dT (dashed), feed partial
 * pressures marked, mixture q* and selectivity listed below.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - registers chart "chartIsoPrev", fills #isoPrev
 */
function v5IsoPreview() {
  const host = document.getElementById("chartIsoPrev"), kv = document.getElementById("isoPrev");
  if (!host || !host.offsetParent || typeof iastSolve !== "function" || typeof compParamsForCalc !== "function" || typeof registerChart !== "function") return;
  try {
    const T = gv("T_Feed") + T_std, P = gv("P_Feed"), y = typeof yFeedEff === "function" ? yFeedEff() : gv("y_Feed");
    const dT = Math.max(0, parseFloat(document.getElementById("isoDT")?.value) || 0);
    const c = [ compParamsForCalc(1), compParamsForCalc(2) ];
    const pure = (i, p, t) => { const r = iastSolve(c, i === 0 ? [ 1, 0 ] : [ 0, 1 ], Math.max(p, 1e-9), t); return r.qAds[i]; };
    const Pmax = Math.max(P, 1e-6), n = 80;
    const xs = [ ...Array(n + 1) ].map((_, k) => Pmax * k / n);
    const curve = (i, t) => xs.map(p => ({ x: p, y: pure(i, p, t) })).filter(q => isFinite(q.y));
    const g1 = document.getElementById("gas1")?.value || "C1", g2 = document.getElementById("gas2")?.value || "C2";
    const tc = t => (t - T_std).toFixed(0) + " °C";
    const pp = [ y * P, (1 - y) * P ], qp = [ pure(0, pp[0], T), pure(1, pp[1], T) ];
    const mark = (lab, x, yv, role) => ({ label: lab, data: [ { x, y: yv } ], borderColor: role, borderDash: [], showLine: false, pointRadius: 5, hollow: true });
    const ds = [
      makeDS(`${g1}, ${tc(T)}`, curve(0, T), "comp1"),
      makeDS(`${g2}, ${tc(T)}`, curve(1, T), "comp2")
    ];
    if (dT > 0) {
      ds.push(makeDS(`${g1}, ${tc(T + dT)}`, curve(0, T + dT), "comp1", [ 6, 4 ]));
      ds.push(makeDS(`${g2}, ${tc(T + dT)}`, curve(1, T + dT), "comp2", [ 6, 4 ]));
    }
    ds.push(mark(`p_{1,feed} = ${pp[0].toPrecision(3)} bar`, pp[0], qp[0], "comp1"));
    ds.push(mark(`p_{2,feed} = ${pp[1].toPrecision(3)} bar`, pp[1], qp[1], "comp2"));
    registerChart("chartIsoPrev", "Isotherm preview", "line", { datasets: ds }, "Partial pressure [bar]", "q^{*} [mol/kg]", { legendOut: "right" });
    v5ChartBars();
    const mix = mixtureSolve(c, [ y, 1 - y ], P, T), q = mix.qAds;
    const sel = q[1] > 0 ? (q[0] / y) / (q[1] / (1 - y)) : NaN;
    kv.innerHTML = `<dl class="iso-kv"><dt>\\(q_1^{*}\\) at feed, ${mix.rule}</dt><dd>${isFinite(q[0]) ? q[0].toPrecision(4) : "–"} mol/kg</dd><dt>\\(q_2^{*}\\) at feed, ${mix.rule}</dt><dd>${isFinite(q[1]) ? q[1].toPrecision(3) : "–"} mol/kg</dd><dt data-tip="(q1*/y1) / (q2*/y2) at the feed">Selectivity \\(\\alpha_{12}\\)</dt><dd>${isFinite(sel) ? sel.toPrecision(3) : "–"}</dd></dl>`;
    if (typeof renderMath === "function") renderMath(kv);
  } catch (e) {
    kv.innerHTML = `<p class="tip">Preview unavailable: ${String(e.message || e).replace(/</g, "&lt;")}</p>`;
  }
}

const V5_DESC = {
  simMode: "Adsorption fills a clean bed; desorption purges a saturated one",
  presetSel: "Loads published material data: isotherms, heats of adsorption and, where the paper gives them, adsorbent properties",
  modelSel1: "Pure-component isotherm model of Component 1", modelSel2: "Pure-component isotherm model of Component 2",
  basisKind1: "Whether the affinity constants are written on pressure or concentration", basisKind2: "Whether the affinity constants are written on pressure or concentration",
  basisUnit1: "Units the affinity constants are written in", basisUnit2: "Units the affinity constants are written in",
  heatModeSel1: "How the heat of adsorption fed to the energy balance is set", heatModeSel2: "How the heat of adsorption fed to the energy balance is set",
  heatConstVal1: "Constant heat of adsorption; negative for exothermic adsorption", heatConstVal2: "Constant heat of adsorption; negative for exothermic adsorption",
  heatLinM1: "Slope of the heat of adsorption against loading", heatLinM2: "Slope of the heat of adsorption against loading",
  heatLinC1: "Heat of adsorption at zero loading", heatLinC2: "Heat of adsorption at zero loading",
  Q_Feed: "Feed flow rate, in the unit your flow controller reads", Q_unit: "Unit of the feed flow rate",
  v0_input: "Interstitial gas velocity at the feed", Q_Tref: "Reference temperature of the standard flow unit", Q_Pref: "Reference pressure of the standard flow unit",
  y_Feed: "Feed mole fraction of Component 1", T_Feed: "Feed temperature; also the initial bed temperature", P_Feed: "Column pressure: the outlet is held here, the inlet sits above it by the bed pressure drop (Computed params)",
  L_column: "Column (bed) length", r_in: "Column inner radius", r_out: "Column outer radius, at the outside wall surface",
  tProbePct: "Axial position of an extra temperature probe", epsilon: "Bed void fraction between particles", epsilon_p: "Particle (macropore) porosity",
  r_p: "Adsorbent particle radius", tort: "Particle tortuosity", rho_s: "Adsorbent particle density", mu: "Gas dynamic viscosity",
  Cp_s: "Adsorbent heat capacity", Cp_gas: "Gas molar heat capacity", k_z: "Effective axial thermal conductivity of the bed",
  h_in: "Heat-transfer coefficient, bed to inner wall", h_out: "Heat-transfer coefficient, outer wall to ambient", T_ambient: "Ambient temperature around the column",
  rho_w: "Column wall density", Cp_w: "Column wall heat capacity", k_w: "Column wall thermal conductivity",
  k_gas: "Gas thermal conductivity", Kz0_ratio: "Static (no-flow) bed conductivity ratio", v_air: "External air velocity past the column",
  DL_custom: "Custom axial dispersion coefficient", Dm_custom: "Constant molecular diffusivity", kLDF1: "Fitted LDF rate constant, Component 1", kLDF2: "Fitted LDF rate constant, Component 2",
  r_pore: "Mean macropore radius, for Knudsen diffusion", Rc: "Crystal (micropore) radius", Dc1: "Micropore diffusivity of Component 1", Dc2: "Micropore diffusivity of Component 2",
  reportName: "Name used for the report and the saved case", t_run: "Simulated run time", N_grid: "Finite-volume cells along the bed",
  isoDT: "Temperature offset of the dashed preview curves above T_feed"
};
const V5_PDESC = {
  qs: "Saturation capacity", qsb: "Saturation capacity, site b", qsd: "Saturation capacity, site d", b0: "Affinity prefactor", d0: "Affinity prefactor, site d",
  dH: "Energy of adsorption", dHb: "Energy of adsorption, site b", dHd: "Energy of adsorption, site d", t: "Toth heterogeneity exponent",
  n: "Heterogeneity exponent", nb: "Heterogeneity exponent, site b", nd: "Heterogeneity exponent, site d", H: "Henry constant",
  c0: "Second affinity coefficient", dH2: "Energy for the second coefficient", Ps: "Saturation pressure", qsH: "Hill-step saturation capacity",
  kH: "Hill-step affinity", dHH: "Hill-step energy", nH: "Hill cooperativity", bS0: "Monolayer affinity, site b", bL0: "Multilayer affinity, site b",
  dS0: "Monolayer affinity, site d", dL0: "Multilayer affinity, site d", dHbS: "Monolayer energy, site b", dHbL: "Multilayer energy, site b",
  dHdS: "Monolayer energy, site d", dHdL: "Multilayer energy, site d"
};

/**
 * Attaches plain-language meanings (data-tip) to every symbol label on the inputs page.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - sets data-tip on labels; idempotent
 */
function v5Tips() {
  Object.entries(V5_DESC).forEach(([ id, d ]) => {
    const lab = document.querySelector(`label[for="${id}"], label[for="${id}__u"]`);
    if (lab && !lab.dataset.tip) lab.dataset.tip = d;
  });
  document.querySelectorAll('label[for^="p1_"], label[for^="p2_"]').forEach(l => {
    const k = l.htmlFor.replace(/^p[12]_/, "");
    if (V5_PDESC[k] && !l.dataset.tip) l.dataset.tip = V5_PDESC[k];
  });
}

/**
 * One floating tooltip for every [data-tip] element: shown on hover, and on
 * keyboard focus of the input a tipped label belongs to.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - creates #v5tip and its listeners once
 */
function v5TipInit() {
  if (document.getElementById("v5tip")) return;
  const tip = document.createElement("div");
  tip.id = "v5tip";
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  document.body.appendChild(tip);
  const show = (el, anchor) => {
    const t = el && el.dataset.tip;
    if (!t) return;
    tip.textContent = t;
    tip.hidden = false;
    const r = (anchor || el).getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    let top = r.top - h - 8;
    if (top < 60) top = r.bottom + 8;
    tip.style.top = top + "px";
    tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left)) + "px";
  };
  const hide = () => { tip.hidden = true; };
  document.addEventListener("mouseover", e => {
    const el = e.target.closest && e.target.closest("[data-tip]");
    if (el && !e.target.closest(".v5-i")) show(el); else hide();
  });
  document.addEventListener("focusin", e => {
    const t = e.target;
    if (!t || !t.id) return hide();
    const lab = document.querySelector(`label[for="${t.id}"][data-tip]`);
    lab ? show(lab, t) : hide();
  });
  document.addEventListener("focusout", hide);
  addEventListener("scroll", hide, { passive: true });
}

let v5InfoN = 0;

/**
 * Long help text on the inputs page folds behind an (i) button placed on the
 * label or card title it explains; short notes and warnings stay visible.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - marks tips .v5-note, adds .v5-i buttons, shows a button only while one of its notes can appear
 */
function v5Info() {
  const scope = document.getElementById("v5Inputs");
  if (!scope) return;
  scope.querySelectorAll(".card .tip, .card .field-hint, #presetCard .citation-box").forEach(el => {
    if (el.dataset.v5i) return;
    if (/^(trunSuggestion|qConvTip|mtcModeTip)$/.test(el.id)) return;
    if (/--(red|orange)/.test(el.getAttribute("style") || "") || el.querySelector('[style*="--red"],[style*="--orange"]')) return;
    const txt = el.textContent.trim();
    if (!txt) return;
    if (txt.length < 110 && !el.classList.contains("citation-box")) { el.dataset.v5i = "short"; return; }
    const anchor = v5InfoAnchor(el);
    if (!anchor) return;
    if (!el.id) el.id = "v5n" + (++v5InfoN);
    el.dataset.v5i = "1";
    el.classList.add("v5-note");
    const host = anchor.matches("h3") ? (anchor.firstElementChild || anchor) : anchor;
    let btn = host.querySelector(":scope > .v5-i");
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "v5-i";
      btn.textContent = "i";
      btn.setAttribute("aria-expanded", "false");
      btn.setAttribute("aria-label", "Show notes");
      btn.title = "Show notes";
      btn.onclick = e => { e.preventDefault(); e.stopPropagation(); v5InfoToggle(btn); };
      host.appendChild(btn);
    }
    const ids = (btn.getAttribute("aria-controls") || "").split(" ").filter(Boolean);
    if (!ids.includes(el.id)) ids.push(el.id);
    btn.setAttribute("aria-controls", ids.join(" "));
    if (btn.getAttribute("aria-expanded") === "true") el.classList.add("v5-open");
  });
  scope.querySelectorAll(".mtc-tabs").forEach(g => {
    if (!g.getAttribute("role")) g.setAttribute("role", "radiogroup");
    g.querySelectorAll(".mtc-tab").forEach(t => {
      if (!t.dataset.v5r) {
        t.dataset.v5r = "1";
        t.tabIndex = 0;
        t.setAttribute("role", "radio");
        t.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); t.click(); } });
        t.addEventListener("click", () => setTimeout(() => { v5MtcFields(); v5Info(); v5IsoPreview(); v5Summary(); v5Checks(); }, 0));
      }
      t.setAttribute("aria-checked", String(t.classList.contains("active")));
    });
  });
  scope.querySelectorAll(".v5-i").forEach(btn => {
    const els = (btn.getAttribute("aria-controls") || "").split(" ").map(id => document.getElementById(id)).filter(Boolean);
    btn.hidden = !els.some(el => el.style.display !== "none" && el.textContent.trim());
  });
}

/**
 * Picks where a note's (i) button goes: the label of the field it belongs to
 * (or data-for), else the card title.
 *
 * Inputs:
 *   el : Element - the note
 * Outputs:
 *   anchor : Element|null
 */
function v5InfoAnchor(el) {
  if (el.dataset.for) {
    const l = document.querySelector(`label[for="${el.dataset.for}"]`);
    if (l) return l;
  }
  let fld = el.parentElement && el.parentElement.closest(".field");
  if (!fld) {
    let p = el.previousElementSibling;
    while (p && (p.matches(".tip, .v5-more") || p.style.display === "none")) p = p.previousElementSibling;
    if (p && p.matches(".field")) fld = p;
  }
  const card = el.closest(".card");
  if (fld && card && card.contains(fld)) {
    const lab = fld.querySelector(":scope > label:not(.sr-only), :scope > .subh");
    if (lab) return lab;
  }
  return card ? card.querySelector(":scope > h3, :scope > .chart-title") : null;
}

/**
 * Opens or closes the notes an (i) button controls.
 *
 * Inputs:
 *   btn : HTMLButtonElement
 * Outputs:
 *   void
 */
function v5InfoToggle(btn) {
  const open = btn.getAttribute("aria-expanded") !== "true";
  btn.setAttribute("aria-expanded", String(open));
  btn.setAttribute("aria-label", open ? "Hide notes" : "Show notes");
  btn.title = open ? "Hide notes" : "Show notes";
  (btn.getAttribute("aria-controls") || "").split(" ").forEach(id => document.getElementById(id)?.classList.toggle("v5-open", open));
}

/**
 * Range sliders next to y_feed, t_run and N_grid; the number box stays the
 * source of truth and the slider mirrors it.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - wraps each input in .v5-range-box with an <input type=range>
 */
function v5Sliders() {
  [ [ "y_Feed", 0, 1, 0.01 ], [ "N_grid", 10, 100, 5 ], [ "t_run", 0, 1, 1 ] ].forEach(([ id, lo, hi, st ]) => {
    const inp = document.getElementById(id);
    if (!inp || document.getElementById(id + "__r")) return;
    const box = document.createElement("div");
    box.className = "v5-range-box" + (id === "t_run" ? " trun" : "");
    const r = document.createElement("input");
    r.type = "range";
    r.id = id + "__r";
    r.min = lo; r.max = hi; r.step = st;
    r.setAttribute("aria-label", (inp.labels && inp.labels[0] ? inp.labels[0].textContent.replace(/\s+/g, " ").trim() : id) + " slider");
    inp.before(box);
    box.append(r, inp);
    if (id === "t_run") {
      const sc = document.createElement("div");
      sc.className = "v5-scale";
      sc.id = "t_run__scale";
      box.after(sc);
    }
    r.addEventListener("input", () => {
      inp.value = r.value;
      inp.dispatchEvent(new Event("input", { bubbles: true }));
      inp.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });
  v5SliderSync();
}

/**
 * Mirrors number boxes into their sliders; the t_run slider spans 1-10x t_bt
 * with the suggested 4-6x band shaded.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5SliderSync() {
  const bt = window.v5Tbt;
  const tr = document.getElementById("t_run__r");
  if (tr) {
    const ok = isFinite(bt) && bt > 0;
    tr.disabled = !ok;
    if (ok) {
      const B = trunBand(), lo = Math.max(1, Math.round(bt)), hi = Math.round(B.max * bt);
      tr.min = lo; tr.max = hi; tr.step = Math.max(1, Math.round(bt / 50));
      const f = x => ((x * bt - lo) / (hi - lo) * 100).toFixed(1) + "%";
      tr.style.setProperty("--b0", f(B.lo));
      tr.style.setProperty("--b1", f(B.hi));
      const sc = document.getElementById("t_run__scale"), v = gv("t_run");
      if (sc) sc.innerHTML = `<span>1×</span><span class="band" style="left:${f(B.lo)};width:calc(${f(B.hi)} - ${f(B.lo)})">${B.lo}–${B.hi}× \\(t_{bt}\\)</span><span>${B.max}×</span><b>${isFinite(v) ? (v / bt).toFixed(1) + "×" : ""}</b>`;
      if (sc && typeof renderMath === "function") renderMath(sc);
    }
  }
  [ "y_Feed", "N_grid", "t_run" ].forEach(id => {
    const inp = document.getElementById(id), r = document.getElementById(id + "__r");
    if (!inp || !r || document.activeElement === r) return;
    const v = parseFloat(inp.value);
    if (isFinite(v) && r.value !== String(v)) r.value = v;
  });
}

/**
 * Shows only the mass-transfer inputs the selected resistance model uses
 * (the same set mtcProblems validates).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - toggles r_pore, r_c, D_c fields
 */
function v5MtcFields() {
  const box = document.getElementById("mtcFields");
  if (!box) return;
  const mode = typeof mtcMode !== "undefined" ? mtcMode : "macropore";
  const on = id => !!document.getElementById(id)?.checked;
  const micro = mode === "micropore" || (mode === "combined" && on("chkMicro"));
  const pore = (mode === "macropore" && on("chkKnudsenSolo")) || (mode === "combined" && on("chkKnudsen"));
  const vis = (id, v) => { const f = document.getElementById(id)?.closest(".field"); if (f) f.style.display = v ? "" : "none"; };
  vis("r_pore", pore); vis("Rc", micro); vis("Dc1", micro); vis("Dc2", micro);
  const tip = document.getElementById("rcTip");
  if (tip) tip.style.display = micro ? "" : "none";
  box.style.display = micro || pore ? "" : "none";
  const sep = box.previousElementSibling;
  if (sep && sep.classList.contains("separator")) sep.style.display = micro || pore ? "" : "none";
}

/**
 * Derived bed readout: adsorbent mass, as the solver computes it (rho_s (1 - eps) pi r_in^2 L).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - fills #bedDerived
 */
function v5BedDerived() {
  const el = document.getElementById("bedDerived");
  if (!el) return;
  if (!document.getElementById("bedMass")) {
    el.innerHTML = `<label for="bedMass" data-tip="Mass of adsorbent packed in the column, ρs (1 − εbed) π r_in² L. Type the mass you packed and ρs is worked out from it, with εbed, L and r_in held.">Mass of adsorbent</label><span style="display:inline-flex;align-items:center;gap:6px"><input type="number" id="bedMass" step="any"><span>g</span></span>`;
    document.getElementById("bedMass").addEventListener("input", e => {
      const m = parseFloat(e.target.value) / 1000, V = Math.PI * gv("r_in") ** 2 * gv("L_column") * (1 - gv("epsilon"));
      if (!(m > 0) || !(V > 0)) return;
      const rho = document.getElementById("rho_s");
      rho.value = String(parseFloat((m / V).toPrecision(6)));
      rho.dispatchEvent(new Event("input", { bubbles: true }));
      rho.dispatchEvent(new Event("change", { bubbles: true }));
      v5UnitSync(false);
    });
  }
  const box = document.getElementById("bedMass");
  if (document.activeElement === box) return;
  const m = gv("rho_s") * (1 - gv("epsilon")) * Math.PI * gv("r_in") ** 2 * gv("L_column");
  box.value = isFinite(m) && m > 0 ? String(parseFloat((m * 1000).toPrecision(4))) : "";
}

/**
 * Inner-diameter box beside r_in (both stay editable; r_in is the stored value).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - creates #dInField once, then mirrors 2 r_in into it
 */
const D_IN_UNITS = { mm: 0.001, cm: 0.01, in: 0.0254, m: 1 };
function v5DiamField() {
  const rin = document.getElementById("r_in");
  if (!rin) return;
  let px = document.getElementById("d_in__u");
  if (!px) {
    const fld = rin.closest(".field");
    if (!fld) return;
    let unit = "mm";
    try { unit = D_IN_UNITS[localStorage.getItem("bt_d_in_unit")] ? localStorage.getItem("bt_d_in_unit") : "mm"; } catch (e) {}
    const d = document.createElement("div");
    d.className = "field"; d.id = "dInField";
    d.innerHTML = `<label for="d_in__u" data-tip="Inner diameter of the column, 2 r_in. Edit either; they stay in step.">Inner diameter, \\(d_{in}\\)</label><div class="v5-ubox"><input type="number" class="v5-proxy" id="d_in__u" step="any"><select class="v5-usel" id="d_in__s" aria-label="unit">${Object.keys(D_IN_UNITS).map(k => `<option${k === unit ? " selected" : ""}>${k}</option>`).join("")}</select></div>`;
    fld.after(d);
    if (typeof renderMath === "function") renderMath(d);
    px = document.getElementById("d_in__u");
    const us = document.getElementById("d_in__s");
    px.addEventListener("input", () => {
      const v = parseFloat(px.value);
      if (!(v > 0)) return;
      rin.value = String(parseFloat((v * D_IN_UNITS[us.value] / 2).toPrecision(10)));
      rin.dispatchEvent(new Event("input", { bubbles: true }));
      rin.dispatchEvent(new Event("change", { bubbles: true }));
      v5UnitSync(false);
    });
    us.addEventListener("change", () => { try { localStorage.setItem("bt_d_in_unit", us.value); } catch (e) {} v5DiamSync(true); });
  }
  v5DiamSync(false);
}
function v5DiamSync(force) {
  const px = document.getElementById("d_in__u"), us = document.getElementById("d_in__s"), r = gv("r_in");
  if (!px || !us || (!force && document.activeElement === px)) return;
  const s = isFinite(r) ? String(parseFloat((2 * r / D_IN_UNITS[us.value]).toPrecision(6))) : "";
  if (px.value !== s) px.value = s;
}


/* ===== Basic / Advanced interface level ===== */
const UI_MODE_KEY = "bt.uiMode";

/**
 * Switches between Basic (inputs a breakthrough needs) and Advanced (every model input). Hidden inputs keep
 * their values, are still sent with every run and saved in case files; only their display changes.
 *
 * Inputs:
 *   mode : string - "basic" | "advanced"
 *   save : boolean - remember the choice for the next launch
 * Outputs:
 *   void
 */
function setUiMode(mode, save) {
  const basic = mode === "basic";
  document.body.classList.toggle("ui-basic", basic);
  const b = document.getElementById("uiBasicBtn"), a = document.getElementById("uiAdvBtn");
  if (b) b.setAttribute("aria-pressed", String(basic));
  if (a) a.setAttribute("aria-pressed", String(!basic));
  if (save) { try { localStorage.setItem(UI_MODE_KEY, basic ? "basic" : "advanced"); } catch (e) { /* storage off */ } }
  const ch = document.getElementById("uiModeChooser");
  if (ch) ch.remove();
  if (typeof populateModelSelects === "function" && typeof compState !== "undefined") { try { populateModelSelects(); } catch (e) { /* not ready */ } }
  if (typeof basicThermalDefault === "function") { try { basicThermalDefault(basic); } catch (e) { /* not ready */ } }
  if (typeof v5Render === "function") { try { v5Render(); } catch (e) { /* not ready */ } }
  if (typeof v5AlsoUsed === "function") { try { v5AlsoUsed(); } catch (e) { /* not ready */ } }
  if (typeof autoTrunSync === "function") autoTrunSync();
  if (typeof renderLogsTab === "function") { try { renderLogsTab(); } catch (e) { /* not ready */ } }
}

/**
 * Applies the remembered interface level, or asks once on the first launch.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5UiModeInit() {
  let m = null;
  try { m = localStorage.getItem(UI_MODE_KEY); } catch (e) { /* storage off */ }
  if (m === "basic" || m === "advanced") return setUiMode(m, false);
  setUiMode("advanced", false);
  const d = document.createElement("div");
  d.id = "uiModeChooser";
  d.setAttribute("role", "dialog");
  d.setAttribute("aria-modal", "true");
  d.setAttribute("aria-labelledby", "uiModeT");
  d.innerHTML = `<div class="uim-box"><h3 id="uiModeT">How would you like to work?</h3>
    <p>You can switch at any time with <b>Basic | Advanced</b> at the top. Inputs you do not see keep their preset values and are still used.</p>
    <div class="uim-opts">
      <button type="button" class="uim-opt" onclick="setUiMode('basic', true)"><b>Basic</b><span>Material, gases, feed, column, thermal mode, isotherms and the mass-transfer rate. For exploring how a breakthrough behaves.</span></button>
      <button type="button" class="uim-opt" onclick="setUiMode('advanced', true)"><b>Advanced</b><span>Every model input: diffusivity models, transport resistances, wall and heat-transfer coefficients, pressure drop, grid and checks.</span></button>
    </div></div>`;
  document.body.appendChild(d);
}

/**
 * Same k for both components: k2 follows k1 and is not editable.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function onSameKChange() {
  const on = document.getElementById("chkSameK").checked, k2 = document.getElementById("kLDF2");
  k2.disabled = on;
  if (on) k2.value = document.getElementById("kLDF1").value;
  updateMTCPreviewDebounced();
}

/**
 * k1 input: mirrors into k2 when the two are tied.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function onKLDF1Input() {
  const ch = document.getElementById("chkSameK");
  if (ch && ch.checked) document.getElementById("kLDF2").value = document.getElementById("kLDF1").value;
  updateMTCPreviewDebounced();
}

/**
 * Ties the k fields when they hold the same value (after a preset or case load, or entering Constant k).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function syncSameK() {
  const ch = document.getElementById("chkSameK");
  if (!ch) return;
  const k1 = document.getElementById("kLDF1").value, k2 = document.getElementById("kLDF2");
  ch.checked = k1 !== "" && k1 === k2.value;
  k2.disabled = ch.checked;
}

/* ===== Basic mode: "Also used" summary of the hidden inputs on each step ===== */
const V5_ALSO = {
  1: [ [ "@mix", "Mixing rule" ] ],
  2: [ [ "inletBC", "Inlet holds" ], [ "Q_Tref", "Flow reference temperature" ], [ "Q_Pref", "Flow reference pressure" ], [ "r_out", "Column outer radius" ],
       [ "epsilon_p", "Particle porosity" ], [ "tort", "Tortuosity" ], [ "mu", "Gas viscosity" ],
       [ "chkErgunInertial", "Ergun inertial term" ], [ "tProbePct", "Extra temperature probe" ] ],
  3: [ [ "Cp_s", "Solid heat capacity" ], [ "Cp_gas", "Gas heat capacity" ], [ "k_z", "Axial thermal conductivity" ],
       [ "h_in", "Bed-to-wall heat transfer" ], [ "h_out", "Wall-to-ambient heat transfer" ], [ "T_ambient", "Ambient temperature" ],
       [ "rho_w", "Wall density" ], [ "Cp_w", "Wall heat capacity" ], [ "k_w", "Wall conductivity" ] ],
  4: [ [ "@dm", "Molecular diffusivity" ], [ "@knudsen", "Knudsen diffusion in the macropores" ] ],
  5: [ [ "N_grid", "Grid cells" ] ]
};

/**
 * One hidden input as [name, value with unit], or null when it does not act in this run (thermal mode, empty
 * optional field, or a mass-transfer option the chosen rate model does not use).
 *
 * Inputs:
 *   id   : string - input id, or "@key" for a derived entry
 *   name : string - plain-language name
 * Outputs:
 *   [string, string] | null
 */
function v5AlsoEntry(id, name) {
  if (id === "@mix") return [ name, typeof isothermMode !== "undefined" && isothermMode === "IAST" ? "IAST" : "Extended Langmuir (competitive)" ];
  if (id === "@dm") {
    const m = document.getElementById("dmMode").value;
    const lab = typeof DM_LABELS !== "undefined" && DM_LABELS[m] ? DM_LABELS[m] : m;
    return [ name, m === "custom" ? `${lab}: ${document.getElementById("Dm_custom").value} m²/s` : lab ];
  }
  if (id === "@knudsen") {
    if (typeof mtcMode === "undefined" || mtcMode !== "macropore") return null;
    return [ name, document.getElementById("chkKnudsenSolo").checked ? "on" : "off" ];
  }
  const el = document.getElementById(id);
  if (!el) return null;
  const f = el.closest(".field");
  if (f && f.classList.contains("v5-off")) return null;
  if (el.type === "checkbox") return [ name, el.checked ? "on" : "off" ];
  const px = document.getElementById(id + "__u");
  let val = px ? px.value : el.value, unit = "";
  if (px) {
    const us = px.parentElement && px.parentElement.querySelector(".v5-usel");
    unit = us ? us.value : "";
  } else {
    const lab = document.querySelector(`label[for="${id}"]`);
    const sp = lab && [ ...lab.children ].reverse().find(ch => /^\[.*\]$/.test(ch.textContent.trim()));
    unit = sp ? sp.textContent.trim().slice(1, -1) : "";
    if (unit === "-") unit = "";
  }
  if (val === "" || val == null) return id === "tProbePct" ? null : [ name, "not set" ];
  return [ name, unit ? `${val} ${unit}` : val ];
}

/**
 * Renders, at the end of each input step, a collapsed list of the inputs Basic hides that still act in this run,
 * with a button to open them in Advanced. Shown in Basic only (CSS).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void
 */
function v5AlsoUsed() {
  Object.entries(V5_ALSO).forEach(([ step, list ]) => {
    const sec = document.querySelector(`.v5-step[data-step="${step}"]`);
    if (!sec) return;
    let box = sec.querySelector(".v5-also");
    if (!box) {
      box = document.createElement("details");
      box.className = "v5-also";
      sec.appendChild(box);
    }
    const rows = list.map(([ id, name ]) => v5AlsoEntry(id, name)).filter(Boolean);
    if (!rows.length) { box.hidden = true; return; }
    box.hidden = false;
    const open = box.open;
    box.innerHTML = `<summary>Also used in this step: ${rows.length} value${rows.length > 1 ? "s" : ""} from the preset or case</summary>`
      + `<div class="v5-also-b"><dl>${rows.map(([ n, v ]) => `<dt>${escapeHtml(n)}</dt><dd>${escapeHtml(String(v))}</dd>`).join("")}</dl>`
      + `<button type="button" class="btn ghostb" onclick="v5AlsoEdit(${step})">Change in Advanced</button></div>`;
    box.open = open;
  });
}

/**
 * Switches to Advanced and shows the step the summary belongs to.
 *
 * Inputs:
 *   step : number - input step index
 * Outputs:
 *   void
 */
function v5AlsoEdit(step) {
  setUiMode("advanced", true);
  if (V5.view === "guided" && typeof v5GoStep === "function") v5GoStep(step);
  const sec = document.querySelector(`.v5-step[data-step="${step}"]`);
  const first = sec && sec.querySelector(".card[data-adv]");
  if (first) first.scrollIntoView({ block: "start", behavior: "smooth" });
}
