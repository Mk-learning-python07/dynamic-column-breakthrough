// Guided-tour step content and a generic tour renderer. 14-v5-shell.js loads later and redefines
// startTour/endTour for the two-page layout; the section lookup here is shared.
const TOUR_STEPS = [ {
  sel: "#tourBtn",
  title: "Welcome",
  body: "A short tour of the Dynamic Column Breakthrough Simulator: a two-component, non-isothermal, single-column breakthrough model. Click Next to walk through each section."
}, {
  sel: ".section-header",
  title: "1. Feed Gases",
  body: "Select the two gas species first. The isotherm, feed composition and diffusivity fields below are all defined in terms of Component 1 and Component 2.",
  section: "Feed Gases",
  before: () => openSectionByTitle("Feed Gases")
}, {
  sel: ".section-header",
  title: "2. Isotherm Model",
  body: "Pick a literature preset or set each component's isotherm model independently. The Zeolite 13X default uses the extended-Langmuir (competitive) mixture rule; the other presets use IAST, which works with all 13 models. Competitive mixing is non-iterative but defined only for SSL and DSL.",
  section: "Isotherm Model",
  before: () => openSectionByTitle("Isotherm Model")
}, {
  sel: ".section-header",
  title: "3. Feed & Operating Mode",
  body: "Set the feed flow, composition, temperature and pressure here, and choose Adsorption or Desorption mode. This section is open by default.",
  section: "Feed & Operating Mode",
  before: () => openSectionByTitle("Feed & Operating Mode")
}, {
  sel: ".section-header",
  title: "4. Thermal & Transport",
  body: "Solid and gas heat capacities (molar), wall properties, and the axial dispersion correlation. All four dispersion correlations are listed with their \\(D_L\\) and \\(Pe\\) at the current operating point; click one to select it. The default is Ruthven's basic correlation (Ruthven Eq. 7.6), \\(D_L=0.7D_m+0.5\\,v_0d_p\\).",
  section: "Thermal & Transport"
}, {
  sel: ".section-header",
  title: "5. Mass Transfer Coefficient",
  body: "Molecular diffusivity (Fuller-Schettler-Giddings) sets the film and macropore correlations below. Combined adds the film, macropore and micropore resistances in series; Constant k takes an already-fitted value.",
  section: "Mass Transfer Coefficient",
  before: () => openSectionByTitle("Mass Transfer Coefficient")
}, {
  sel: ".section-header",
  title: "6. Reality Check",
  body: "Cross-checks your \\(h_{in}\\)/\\(h_{out}\\)/\\(k_z\\) inputs against three published correlations (Leva-Grummer, Yagi-Kunii, Sieder-Tate), as compiled in Wilkins, Rajendran & Farooq (2021).",
  section: "Reality Check",
  before: () => openSectionByTitle("Reality Check")
}, {
  sel: ".section-header",
  title: "7. Experimental Validation",
  body: "Upload measured breakthrough data (.csv/.xlsx) to overlay on the charts and score the fit with RMSE, MAE and R-squared. The tab also closes the mass balance on your own trace to get the equilibrium loading straight from the measurement - no isotherm, no simulation - and sets it against the IAST prediction from your fitted isotherms. Include the outlet flow column, and have a blank-run retention time to hand.",
  section: "Experimental Validation",
  before: () => openSectionByTitle("Experimental Validation")
}, {
  sel: "#runBtn",
  title: "8. Run",
  body: "The solve runs in the backend and the page stays responsive throughout. Progress appears in the status bar; the Logs tab carries the full timestamped record."
}, {
  sel: ".tab-bar",
  title: "9. Explore results",
  body: "Charts, Mass Balance, Computed Params, Raw Data and Logs. Check Mass Balance first: it asks two separate questions - whether the solver conserved moles (must be near zero) and whether the bed reached equilibrium in the time you gave it (legitimately large on a short run). Each card says which is which and how to read it."
}, {
  sel: 'button[onclick="generateFormattedReport()"]',
  title: "10. Export Report",
  body: "Produces a formatted document - setup, results, embedded figures with a reading of each, and full citations - which opens in a new tab for printing or saving as PDF."
}, {
  sel: ".tab[onclick*=howto]",
  title: "Finished",
  body: "The How To Use tab carries the full written guide, with diagrams of the model and the breakthrough curve."
} ];

let tourIndex = 0, tourActive = false;

/**
 * Expands every sidebar section whose title contains substr (adds .open to body
 * and arrow); already-open sections are left as they are.
 *
 * Inputs:
 *   substr : string - Substring matched against .section-title text
 * Outputs:
 *   void - opens matching .section-header bodies
 */
function openSectionByTitle(substr) {
  document.querySelectorAll(".section-header").forEach(h => {
    const title = h.querySelector(".section-title");
    if (title && title.textContent.includes(substr)) {
      const body = h.nextElementSibling, arrow = h.querySelector(".section-arrow");
      if (!body.classList.contains("open")) {
        body.classList.add("open");
        arrow.classList.add("open");
      }
    }
  });
}

/**
 * Returns the first .section-header whose .section-title text contains substr.
 *
 * Inputs:
 *   substr : string - Substring matched against .section-title text
 * Outputs:
 *   header : HTMLElement|null - Matching section header, or null if none
 */
function sectionHeaderByTitle(substr) {
  return Array.from(document.querySelectorAll(".section-header")).find(h => {
    const t = h.querySelector(".section-title");
    return t && t.textContent.includes(substr);
  }) || null;
}

/**
 * Resolves the element a tour step highlights: the named section header when
 * step.section is set (falling back to the first header), otherwise step.sel.
 *
 * Inputs:
 *   step : object - TOUR_STEPS entry {sel, title, body, section?, before?}
 * Outputs:
 *   target : HTMLElement|null - Element to highlight, or null if not in the DOM
 */
function findTourTarget(step) {
  if (step.section) return sectionHeaderByTitle(step.section) || document.querySelector(".section-header");
  return document.querySelector(step.sel);
}

/**
 * Starts the guided tour at step 0: closes credits, opens the drawer on narrow
 * screens (<=1060 px), switches to the Charts tab, builds the overlay, renders step 1.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - sets tourIndex/tourActive, shows the tour overlay
 */
function startTour() {
  tourIndex = 0;
  tourActive = true;
  if (typeof closeCredits === "function") closeCredits();
  if (window.innerWidth <= 1060 && typeof toggleDrawer === "function") toggleDrawer(true);
  showTab("charts", document.querySelector('.tab[onclick*="charts"]'));
  buildTourOverlay();
  renderTourStep();
}

/**
 * Creates the #tourOverlay (dim layer, highlight box, card) once; clicking the
 * dim layer ends the tour. No-op if the overlay already exists.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - appends #tourOverlay to document.body
 */
function buildTourOverlay() {
  if (document.getElementById("tourOverlay")) return;
  const ov = document.createElement("div");
  ov.className = "tour-overlay";
  ov.id = "tourOverlay";
  ov.innerHTML = `<div class="tour-dim" id="tourDim"></div><div class="tour-highlight" id="tourHighlight"></div><div class="tour-card" id="tourCard"></div>`;
  document.body.appendChild(ov);
  document.getElementById("tourDim").addEventListener("click", endTour);
}

/**
 * Stops the tour, closes the drawer on narrow screens and removes the overlay.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - clears tourActive, removes #tourOverlay
 */
function endTour() {
  tourActive = false;
  if (window.innerWidth <= 1060 && typeof toggleDrawer === "function") toggleDrawer(false);
  const ov = document.getElementById("tourOverlay");
  if (ov) ov.remove();
}

/**
 * Runs the current step's before() hook, scrolls its target into view, then on
 * the next frame fills #tourCard and places #tourHighlight and the card beside the
 * target (below if it fits, else above; centred when there is no target).
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #tourCard and #tourHighlight
 */
function renderTourStep() {
  const step = TOUR_STEPS[tourIndex];
  if (step.before) {
    try {
      step.before();
    } catch (e) {}
  }
  // Two frames: the first lets before() open the section and scroll the target;
  // the second measures its rect after layout has settled.
  requestAnimationFrame(() => {
    if (!tourActive) return;
    const target = findTourTarget(step);
    if (target && target.scrollIntoView) target.scrollIntoView({
      block: "center",
      behavior: "instant"
    });
    requestAnimationFrame(() => {
      const hl = document.getElementById("tourHighlight");
      const card = document.getElementById("tourCard");
      if (!tourActive || !hl || !card) return;


      // Fill the card BEFORE positioning it: its height depends on the body, and the
      // longest step is taller than any fixed guess (it pushed Next below the fold).
      card.innerHTML = `\n      <div class="tour-step-label">Step ${tourIndex + 1} of ${TOUR_STEPS.length}</div>\n      <div class="tour-title">${step.title}</div>\n      <div class="tour-body">${step.body}</div>\n      <div class="tour-controls">\n        <div class="tour-dots">${TOUR_STEPS.map((_, i) => `<span class="tour-dot ${i === tourIndex ? "active" : ""}"></span>`).join("")}</div>\n        <div class="tour-btns">\n          ${tourIndex > 0 ? '<button class="tour-btn" onclick="tourPrev()">← Back</button>' : ""}\n          ${tourIndex < TOUR_STEPS.length - 1 ? '<button class="tour-btn primary" onclick="tourNext()">Next →</button>' : '<button class="tour-btn primary" onclick="endTour()">Done ✓</button>'}\n        </div>\n      </div>\n      <div style="text-align:right;margin-top:8px"><button class="tour-skip" onclick="endTour()">Skip tour</button></div>`;
      renderMath(card);
      card.style.transform = "";
      const ch = card.offsetHeight || 240;
      if (target) {
        const r = target.getBoundingClientRect();
        const hlEl = document.getElementById("tourHighlight");
        hlEl.style.left = r.left - 4 + "px";
        hlEl.style.top = r.top - 4 + "px";
        hlEl.style.width = r.width + 8 + "px";
        hlEl.style.height = r.height + 8 + "px";
        hlEl.style.display = "block";
        const margin = 14, edge = 16;
        let cardTop = r.bottom + margin;
        // Card goes below the target unless it would overflow the viewport, then above;
        // finally clamped to 16 px from the window edges.
        if (cardTop + ch > window.innerHeight - edge) cardTop = r.top - ch - margin;
        cardTop = Math.max(edge, Math.min(cardTop, window.innerHeight - ch - edge));
        card.style.top = cardTop + "px";
        card.style.left = Math.min(Math.max(r.left, edge), Math.max(edge, window.innerWidth - card.offsetWidth - edge)) + "px";
      } else {
        hl.style.display = "none";
        card.style.top = Math.max(16, (window.innerHeight - ch) / 2) + "px";
        card.style.left = Math.max(16, (window.innerWidth - card.offsetWidth) / 2) + "px";
      }

    });
  });
}

/**
 * Advances to the next tour step and re-renders; no-op on the last step.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - increments tourIndex, re-renders the card
 */
function tourNext() {
  if (tourIndex < TOUR_STEPS.length - 1) {
    tourIndex++;
    renderTourStep();
  }
}

/**
 * Goes back one tour step and re-renders; no-op on the first step.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - decrements tourIndex, re-renders the card
 */
function tourPrev() {
  if (tourIndex > 0) {
    tourIndex--;
    renderTourStep();
  }
}

window.addEventListener("resize", () => {
  if (tourActive) renderTourStep();
});
