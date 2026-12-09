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
  const refresh = () => { clearTimeout(t); t = setTimeout(() => { v5Summary(); v5Checks(); v5UnitSync(false); v5IsoPreview(); v5SliderSync(); v5MtcFields(); v5BedDerived(); v5Info(); }, 200); };
  setTimeout(v5Checks, 600);
  document.addEventListener("input", refresh);
  document.addEventListener("change", refresh);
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
  try { v5Sliders(); v5TipInit(); v5Tips(); v5MtcFields(); v5BedDerived(); v5Info(); } catch (e) { console.warn("v5 widgets", e); }
  new MutationObserver(() => v5IsoPreview()).observe(document.documentElement, { attributes: true, attributeFilter: [ "data-theme" ] });
  const ver = document.getElementById("v5Ver");
  if (ver && typeof APP_VERSION !== "undefined") ver.textContent = APP_VERSION;
}

const V5_TOUR = [
  { sel: ".pageswitch", step: 0, t: "Two pages", b: "Inputs describe the case. Results fill in after a run, and the tick shows one is ready." },
  { sel: ".stepbar", t: "Six input steps", b: "Click any step to jump. Guided shows one step at a time; All inputs puts every step on one page. Alt + arrow keys also move between steps. A round i next to a title opens its notes, and hovering a dotted label says what the symbol means." },
  { sel: "#presetCard", step: 0, t: "Start from a preset", b: "A preset fills the mixing rule, both isotherms and heats of adsorption, and for some materials the adsorbent properties." },
  { sel: "#mixCard", step: 1, t: "Mixing rule first", b: "It decides which isotherm models are allowed: competitive limits both components to SSL or DSL." },
  { sel: "#comp1Card", step: 1, t: "One card per component", b: "Model, basis, parameters and heat of adsorption. Parameter names and units follow the model and basis." },
  { sel: "#isoPrevCard", step: 1, t: "Isotherm preview", b: "Both pure-component isotherms at the feed temperature (solid) and a hotter one (dashed), drawn like the results charts. Zoom, save a PNG or export the curves as CSV from its toolbar." },
  { sel: "#flowCard", step: 2, t: "Flow in your units", b: "Pick the unit your flow controller reads. The line underneath converts it and shows the interstitial velocity." },
  { sel: "#rcCard", step: 3, t: "Reality check", b: "Your heat-transfer coefficients against published correlations. Large differences are common; treat them as a prompt to check." },
  { sel: "#ldfCard", step: 4, t: "Mass-transfer model", b: "Choose the rate-limiting resistance. The preview below gives the equilibrium loadings and rate constants at the feed." },
  { sel: "#trunCard", step: 5, t: "Run setup", b: "Name the case, then set t_run with the slider or the box; the shaded band is 4 to 6 times the equilibrium breakthrough time, which covers the thermal front. Set the grid the same way. Next on this step runs; Ctrl + Enter runs from anywhere." },
  { sel: "#caseCard", t: "Case summary", b: "The key inputs at a glance, and Back / Next through the steps." },
  { sel: ".tab-bar", page: "results", t: "Results", b: "Charts, mass balance, experimental validation, computed parameters, raw data, saved cases and logs." },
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
  const n = v5TI + d;
  if (n < 0) return;
  if (n >= V5_TOUR.length) return endTour();
  v5TI = n;
  v5TourShow();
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
  const body = escapeHtml(s.b).replace(/t_run/g, "t<sub>run</sub>");
  document.getElementById("v5TourPop").innerHTML = `<div class="tp-h"><span>${v5TI + 1} / ${V5_TOUR.length}</span><button type="button" class="btn ghostb" onclick="endTour()" aria-label="End tour">✕</button></div><h3 id="v5TourT">${s.t}</h3><p>${body}</p><div class="tp-f"><button type="button" class="btn" onclick="v5TourGo(-1)"${v5TI ? "" : " disabled"}>Back</button><button type="button" class="btn primary" onclick="v5TourGo(1)">${v5TI === V5_TOUR.length - 1 ? "Finish" : "Next"}</button></div>`;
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
    if (/red|orange/.test(bc)) warn.push([ "t_run", /red/.test(bc) ? "t_run is too short for the front to arrive" : "t_run is outside the suggested 4–6× range" ]);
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
    <dl><dt>\\(t_{50}\\)</dt><dd>${s(t50)}</dd><dt>front width</dt><dd>${isFinite(t5) && isFinite(t50) ? Math.round(Math.abs(t50 - t5)) + " s" : "–"}</dd><dt>\\(t_{bt}\\), equilibrium</dt><dd>${Math.round(m.bt1)} s</dd></dl></div>`;
  const load = (i, mb, qs, qe, q0) => {
    if (!mb) return "";
    const flux = "q1_eq_end_actualT" in mb;
    let dev, reached, target;
    if (flux) {
      const sw = qe - qs, swA = mb.q1_eq_end_actualT - qs;
      dev = Math.min(Math.abs(mb.q_bt - sw) * 100 / Math.max(Math.abs(sw), 1e-12), Math.abs(mb.q_bt - swA) * 100 / Math.max(Math.abs(swA), 1e-12));
      reached = (q0 != null && isFinite(q0) ? q0 : qs) + mb.q_bt; target = qe;
    } else {
      dev = Math.min(mb.err_pct, mb.err_pct_actualT != null ? mb.err_pct_actualT : Infinity);
      reached = mb.q_breakthrough; target = mb.q_eq_target;
    }
    const g = i === 1 ? m.gas1 : m.gas2;
    const c = mb.trace ? chip("note", "trace, not assessed") : dev < 5 ? chip("ok", "at equilibrium") : dev < 20 ? chip("warn", "approaching") : chip("err", "well short");
    return `<div class="v5tile" onclick="v5Tab('results')"><div class="th"><span class="sw c${i}"></span>${g} loading ${c}</div>
      <div class="big">${isFinite(reached) ? reached.toPrecision(3) : "–"}<small> mol/kg</small></div>
      <div class="sub">${mb.trace ? "" : dev.toFixed(1) + " % from equilibrium"}</div>
      <dl><dt>\\(q_${i}^{*}\\) at feed</dt><dd>${isFinite(target) ? target.toPrecision(3) : "–"} mol/kg</dd></dl></div>`;
  };
  const Tser = [ [ "25 %", o.T25 ], [ "50 %", o.T50 ], [ "75 %", o.T75 ] ].filter(x => x[1] && x[1].length);
  let ext = ads ? -Infinity : Infinity, where = "", when = NaN;
  Tser.forEach(([ lab, arr ]) => arr.forEach((v, k) => {
    if (ads ? v > ext : v < ext) { ext = v; where = lab; when = t[k]; }
  }));
  const Tf = m.T0_K - 273.15;
  const temp = `<div class="v5tile" onclick="v5Tab('charts')"><div class="th">${ads ? "Peak" : "Lowest"} bed temperature</div>
    <div class="big">${isFinite(ext) ? ext.toFixed(1) : "–"}<small> °C</small></div>
    <div class="sub">${isFinite(ext) ? (ext - Tf >= 0 ? "+" : "") + (ext - Tf).toFixed(1) + " °C from feed, at " + where + " of the bed" : ""}</div>
    <dl><dt>when</dt><dd>${isFinite(when) ? Math.round(when) + " s" : "–"}</dd><dt>final bed</dt><dd>${m.mb1 && isFinite(m.mb1.T_bed_final_C) ? m.mb1.T_bed_final_C.toFixed(1) + " °C" : "–"}</dd></dl></div>`;
  const cl = mb => mb ? (typeof mbClosurePct === "function" ? mbClosurePct(mb) : mb.err_pct) : NaN;
  const clChip = p => !isFinite(p) ? chip("note", "n/a") : p < 5 ? chip("ok", p.toFixed(2) + " %") : p < 10 ? chip("warn", p.toFixed(2) + " %") : chip("err", p.toFixed(2) + " %");
  const ic = m.iastCheck, icP = ic && isFinite(ic.q1_iast) && ic.q1_iast ? 100 * Math.abs(ic.q1_dynamic - ic.q1_iast) / Math.abs(ic.q1_iast) : NaN;
  const trust = `<div class="v5trust"><span class="lab">Can I trust this run?</span>
    <span>Mole conservation ${m.gas1} ${clChip(cl(m.mb1))}</span><span>${m.gas2} ${clChip(cl(m.mb2))}</span>
    ${isFinite(icP) ? `<span>Outlet cell vs mixture equilibrium ${icP < 2 ? chip("ok", icP.toFixed(2) + " %") : chip("warn", icP.toFixed(2) + " %")}</span>` : ""}</div>`;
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
  rows.push([ "Mixing rule", mix ? chip("ok", "IAST") : chip("note", "extended Langmuir"), "v5GoStep(1)" ]);
  const sug = document.getElementById("trunSuggestion")?.textContent || "";
  const bt = +((sug.match(/=\s*(\d+)\s*s\./) || [])[1]), tr = +document.getElementById("t_run")?.value;
  const bc = document.getElementById("t_run")?.style.borderColor || "";
  if (isFinite(bt) && bt > 0 && isFinite(tr)) {
    const x = (tr / bt).toFixed(1) + "× \\(t_{bt}\\)";
    rows.push([ "Run length", /red|orange/.test(bc) ? chip("warn", x) : chip("ok", x), "v5GoStep(5)" ]);
  }
  const th = window.v5Therm;
  if (th && [ th.hin, th.kz, th.hout ].every(isFinite)) {
    const w = Math.max(th.hin, th.kz, th.hout);
    rows.push([ "Heat transfer vs correlations", w < 30 ? chip("ok", "within 30 %") : chip("note", "up to " + w.toFixed(0) + " % off"), "v5GoStep(3)" ]);
  }
  const ex = typeof expData !== "undefined" && expData;
  rows.push([ "Validation data", ex ? chip("ok", ((ex.t || ex.time || []).length || "") + " rows") : chip("note", "none"), "v5Tab('expvalidation')" ]);
  el.innerHTML = rows.map(([ l, c, a ]) => `<button type="button" ${a ? `onclick="${a}"` : "disabled"}><span>${l}</span>${c}</button>`).join("");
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
  setInterval(() => { v5UnitSync(false); v5GasChips(); }, 500);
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
  presetSel: "Loads a validated material: isotherms, heats of adsorption and adsorbent properties",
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
  DL_custom: "Custom axial dispersion coefficient", kLDF1: "Fitted LDF rate constant, Component 1", kLDF2: "Fitted LDF rate constant, Component 2",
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
      const lo = Math.max(1, Math.round(bt)), hi = Math.round(10 * bt);
      tr.min = lo; tr.max = hi; tr.step = Math.max(1, Math.round(bt / 50));
      const f = x => ((x * bt - lo) / (hi - lo) * 100).toFixed(1) + "%";
      tr.style.setProperty("--b0", f(4));
      tr.style.setProperty("--b1", f(6));
      const sc = document.getElementById("t_run__scale"), v = gv("t_run");
      if (sc) sc.innerHTML = `<span>1×</span><span class="band" style="left:${f(4)};width:calc(${f(6)} - ${f(4)})">4–6× \\(t_{bt}\\)</span><span>10×</span><b>${isFinite(v) ? (v / bt).toFixed(1) + "×" : ""}</b>`;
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
  const m = gv("rho_s") * (1 - gv("epsilon")) * Math.PI * gv("r_in") ** 2 * gv("L_column");
  el.innerHTML = isFinite(m) && m > 0
    ? `<span data-tip="Mass of adsorbent packed in the column, ρs (1 − εbed) π r_in² L">Mass of adsorbent</span><b>${m < 1 ? (m * 1000).toPrecision(4) + " g" : m.toPrecision(4) + " kg"}</b>`
    : "";
}
