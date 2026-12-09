# 2026.09v5 — runs in your browser, on a compiled engine 7–31× faster

Paste the text below into the GitHub release description.

---

The simulator now runs in your web browser, with nothing to install, and the
desktop app solves on a new compiled engine that is 7–31× faster than before.
The same engine runs in both. The equations, presets and interface are
unchanged, and so are the results: on the reference cases the new engine
reproduces 2026.09v4 to within 0.01 % in breakthrough time.

**One preset changes results relative to `2026.09v4`:** CALF-20 now uses
extended-Langmuir mixing and molecular diffusion only, as in its source paper
(see *Changed*). Every other preset gives the same results as before.

### Downloads

| Where | What |
|---|---|
| **Any browser** | **[Open the web version](https://mk-learning-python07.github.io/dynamic-column-breakthrough/)** — Chrome, Edge, Firefox or Safari, on Windows, macOS, Linux or ChromeOS |
| Windows 10/11 x64 | `BreakthroughSimulator-windows.exe` |
| Linux x86_64, glibc 2.28 or newer | `BreakthroughSimulator-linux-x86_64.tar.gz` |

No installer, no account, no telemetry. Both versions do every calculation on
your own computer.

**Web** — open the link. The page loads once (about 3 MB) and then runs inside
the tab; nothing you enter or upload is sent anywhere.

**Windows** — double-click. SmartScreen will warn once: *More info → Run
anyway*.

**Linux** — a folder, not a single file. Keep the extracted layout intact; the
launcher needs `BreakthroughSimulator/_internal/` beside it.

```
tar -xzf BreakthroughSimulator-linux-x86_64.tar.gz
cd BreakthroughSimulator-linux-x86_64
./run-breakthrough-simulator.sh                   # starts it, your browser opens
./install.sh --copy-to "$HOME/Applications"       # optional: menu entry
```

The Linux build now runs on any x86_64 distribution with glibc 2.28 or newer:
Ubuntu 20.04, Debian 10, RHEL / Rocky / AlmaLinux 8, Fedora 29 and later. To
upgrade, close the app, extract the new tarball and run its `install.sh`; it
replaces the previous installation and keeps your logs.

**Verify your download** against `SHA256SUMS`:

```
certutil -hashfile BreakthroughSimulator-windows.exe SHA256      Windows
sha256sum -c SHA256SUMS --ignore-missing                         Linux
```

There is still no macOS download, but the web version runs on a Mac.

## New

- **The source code is published,** under the MIT License: the Python and C
  engines, the web version, the interface, the tests and the build scripts are
  in the repository, with instructions to run and build from source in the
  README. The documentation stays CC BY 4.0.
- **A web version.** The whole simulator runs in the browser: the same
  interface, every preset, chart, tab and export, case save and load, and the
  experimental-validation upload. The solver is the desktop app's engine
  compiled to WebAssembly and runs in a background thread, so the page stays
  responsive and **Stop** ends a run at once. A typical run takes under two
  seconds. Cases are saved to your Downloads folder, and the case library is
  kept in your browser. A **Desktop app** button in the header links to this
  page.
- **A compiled engine.** The column model, isotherms, mixture equilibrium,
  Jacobian, integrator and post-processing now run in C, with SUNDIALS CVODE
  built in. On Windows, runs are 7–31× faster than in 2026.09v4: the default
  Zeolite 13X adsorption run takes 0.4 s instead of 11.1 s. The Logs tab and
  Computed params name the engine that ran.
- **Low pressure-drop warning before the run.** When the pressure drop across
  one grid cell is smaller than the solver can resolve, the app says so before
  solving and names the inputs that raise it: a higher feed flow, smaller
  particles or a longer column. Below one tenth of that threshold the run is
  likely to stall, and the warning says that too. **Computed params** now lists
  the bed pressure drop at feed conditions.
- **Warnings shown where you see them.** Notes about a run, such as the
  pressure-drop warning or a mass balance too small to judge, appear as a
  notification and in the Logs tab, and are kept with the saved case.
- **The report states how the mixture is computed.** Section 2 of the exported
  report now has a *Binary equilibrium* block that names the rule the run used
  and gives its equations. For extended dual-site Langmuir it also explains the
  site-by-site pairing, checks whether the two components' saturation capacities
  are equal (the condition for thermodynamic consistency) with the numbers, and
  gives both loadings and the selectivity at feed. Labels that always read
  "IAST" now name the rule the run actually used.

## Fixed

- **Runs that stalled on a hot feed.** Some cases with a feed hotter than the
  bed slowed to a crawl as the solver chased a grid-scale pressure oscillation.
  The integrator now limits its own order where that oscillation appears, and a
  run that still makes no progress is restarted from where it is at a lower
  order. In tests on 600 randomly generated cases, 598 finish; the remaining two
  have a pressure drop far below the solver's resolution and receive the
  warning above.
- **Repeated solver failures near a fresh front.** The solver's trial steps can
  push the mole fraction slightly below zero just ahead of the front, where the
  equilibrium loading had a kink; the solver then failed to converge on almost
  every step. The loading is now continued smoothly below zero. Mole fractions
  between −0.00001 and 0 are reported as 0; anything lower is reported as
  computed and flagged.
- **Mass-balance error on runs with very little uptake.** When the bed takes up
  only a small fraction of what flows through it, the relative closure error
  can read several percent while the absolute residual is within the accuracy
  of integrating the flows. Such runs now say so instead of looking failed.

## Changed

- **CALF-20 uses extended-Langmuir (competitive) mixing,** as in Nguyen et al.
  (2022). Its CO₂ loadings match the paper's measured binary loadings within
  1.5 % from 5 to 80 % CO₂ (IAST agreed within 1.2 %).
- **CALF-20 mass transfer is back to molecular diffusion only,** as in the
  paper, with no Knudsen term and no preset pore radius. Knudsen diffusion moved
  the mid-point breakthrough time by less than 1 % in every validation run.
- **No automatic fallback solver in the desktop app.** The C engine uses
  SUNDIALS CVODE only; its stall recovery replaces the SciPy LSODA and BDF
  fallbacks for the cases those were rescuing. The previous Python engine, with
  its fallbacks, is still in the desktop app: start it with the environment
  variable `BT_ENGINE=py` set. It gives the same results, more slowly.
- **Every run has a time and memory budget:** 900 s of wall-clock time, as
  before, and 200 MB of recorded solution, so a run that would exhaust memory
  stops with a message instead.
- The engine self-test suite has grown from 139 to 144 checks, and passes on
  both engines.

---

# 2026.09v4 — a redesigned interface, a more robust solver, and native units

Paste the text below into the GitHub release description.

---

Version 2026.09v4 introduces a redesigned two-page interface that retains every
capability of v3, a solver hardened for the most demanding cases, and support
for entering flows and experimental data in the units of your own apparatus. The
Zeolite 13X preset now uses the mixing rule for which its isotherm constants were
fitted.

**Four changes affect results relative to `2026.09v3`:** the Zeolite 13X preset
adopts extended-Langmuir (competitive) mixing; the CALF-20 preset now includes
Knudsen diffusion in its mass-transfer settings; competitive runs no longer carry
a spurious 1e-8 loading floor; and the axial thermal Péclet number has been
corrected. See *Fixed* and *Changed* for details.

## Redesigned interface

- **Two focused pages.** Inputs are organised as a guided six-step workflow
  ending in Run setup; Results open automatically when a run completes, with
  every analysis tab in one place.
- **Live input validation.** Each step flags invalid inputs in red and warnings
  in yellow as you type, and links directly to the field concerned.
- **Full continuity.** All inputs, tabs, dialogs, saved cases and reports carry
  over from v3 unchanged.
- **Live isotherm preview.** Both pure-component isotherms are plotted at
  $`T_{feed}`$ and at a chosen temperature offset, with the feed partial
  pressures marked, and update as parameters are edited.
- **Context on demand.** Explanatory notes sit behind (i) buttons and field
  descriptions appear on hover, keeping each step clear and uncluttered.
- **Sliders** for the feed composition, $`N_{grid}`$ and $`t_{run}`$.
- **Results at a glance.** Summary tiles report the breakthrough time, the
  loading of each component against equilibrium and the peak bed temperature,
  followed by a *Can I trust this run?* panel with mole conservation for each
  component and the outlet state against mixture equilibrium.
- **Cleaner charts.** Legends are placed automatically where they cover the
  least data, in the manner of matplotlib's `loc="best"`; the isotherm preview
  keeps its legend beside the plot.
- **Streamlined navigation.** How to and Tour are available from the header;
  loading, saving, export and credits are grouped in the **Case** menu.
  Colour-blind-safe light and dark themes; the layout adapts to any laptop or
  desktop window.
- **Fully offline.** Fonts and equation rendering are bundled with the
  application; the only network request is the optional update check.

## Fixed

- **Solver robustness.** Demanding cases that previously ran for many minutes or
  terminated early now complete in seconds to about a minute across every
  preset. Cases that already solved reliably reproduce their previous results.
- **Competitive runs without breakthrough.** The extended-Langmuir loading was
  bounded below at 1e-8 rather than zero; ahead of the front this reduced the
  macropore rate constant by four orders of magnitude and stalled the front
  (CALF-20 and UTSA-16 in competitive mode). Loadings are now exactly zero at
  zero partial pressure, consistent with IAST.
- **Axial thermal Péclet number.** A formula error in $`Pe_h`$, which sets the
  inlet temperature boundary condition, has been corrected. The inlet
  temperature and outlet flow during start-up are most affected; breakthrough
  times shift slightly.
- **Validation file encoding.** CSV files are read as UTF-8, so headers such as
  `T1 [°C]` are recognised correctly.
- **Knudsen option wording.** The macropore Knudsen option has always combined
  molecular and Knudsen diffusion in series (Bosanquet); its label and the
  exported report now state this correctly.

## Added

- **Full feed-composition range.** The feed mole fraction can be set anywhere
  across its physical range.
- **Feed flow in your units.** SLPM, SCCM, NLPM, NmL/min, SCFH, SCFM (with
  editable reference temperature and pressure), LPM, mL/min, m³/h, mol/s and
  mmol/min, or the interstitial velocity $`v_0`$ directly. The Flow card reports
  the SLPM equivalent and the resulting $`v_0`$.
- **User-defined axial dispersion.** Specify $`D_L`$ in m²/s as an alternative to
  the four Ruthven correlations.
- **Validation data in your units.** Outlet flow in any feed-flow unit (by
  default that of $`Q_{feed}`$) and thermocouple readings in °C, K or °F, set on
  the Experimental validation tab, in the upload dialog, or in the column header
  (`q_out [SCCM]`, `T1 [K]`). Templates are generated in the chosen units and
  values are converted on upload.
- **Measured normalised molar flow.** When both `y_out` and `q_out` are
  uploaded, the normalised outlet molar flow chart overlays and scores the
  measured data.
- **Transparent equilibrium loading from experiment.** Each card of the
  experimental mass balance displays its governing equation. The measured
  $`q^{\ast}`$ is compared against the mixing rule used by the run, with IAST
  shown alongside for reference, and any mismatch between the uploaded file and
  the case feed conditions is flagged before a loading is reported.

## Changed

- **Zeolite 13X adopts competitive (extended-Langmuir) mixing,** as its
  dual-site constants share a single pair of site capacities across both gases.
  Each preset now defines its own mixing rule; the remaining presets use IAST.
  Saved cases without a recorded rule load as IAST.
- **CALF-20 preset mass transfer.** The preset now sets macropore LDF with
  molecular and Knudsen diffusion in series (Bosanquet) and a mean pore radius of
  71.9 nm. Every preset now defines its mass-transfer model; the others use
  macropore diffusion with molecular diffusion only.
- **Outlet flow chart.** The outlet velocity chart is replaced by the total
  outlet flow $`Q_{out}`$ in SLPM, with $`Q_{feed}`$ as a reference line and
  measured `q_out` overlaid when available.
- The recommendation to refine the grid has been retired, as it is no longer
  required.
- The engine self-test suite has grown from 120 to 139 checks.

---

# 2026.09v3 — two new isotherms, light mode, and experimental data reduction

Paste the text below into the GitHub release description.

---

Adds the dual-site BET and dual-site Langmuir-Freundlich isotherms, selectable
axial dispersion, reduction of a measured breakthrough run to an equilibrium
loading, and a light theme, and rewrites the Mass Balance tab and the exported
report. A failed integration is retried on SciPy instead of ending the run.
**One change moves results relative to `2026.09v2`:** the Toth spreading
pressure is corrected (see *Changed*). The default axial dispersion is still
Ruthven's basic correlation, Eq. 7.6.

> **Re-issued 2026-09-23.** The first upload of 2026.09v3 defaulted the axial
> dispersion to Wakao (Ruthven Eq. 7.11) by oversight, and several citations in
> the Credits, the exported report and the wiki were wrong (among them the SciPy
> DOI and a CALF-20 source). Both binaries have been rebuilt from corrected
> source. If you downloaded before this date, download again; see *Re-issue*
> below.

### Downloads

| Platform | Asset |
|---|---|
| Windows 10/11 x64 | `BreakthroughSimulator-windows.exe` |
| Linux x86_64 | `BreakthroughSimulator-linux-x86_64.tar.gz` |

No installer, no account, no telemetry. The app runs entirely on your own
machine and opens in your browser.

**Windows** — double-click. SmartScreen will warn once: *More info → Run
anyway*.

**Linux** — a folder, not a single file. Keep the extracted layout intact; the
launcher needs `BreakthroughSimulator/_internal/` beside it.

```
tar -xzf BreakthroughSimulator-linux-x86_64.tar.gz
cd BreakthroughSimulator-linux-x86_64
./run-breakthrough-simulator.sh                   # starts it, your browser opens
./install.sh --copy-to "$HOME/Applications"       # optional: menu entry
```

**Upgrading on Linux.** Close the app, extract the new tarball, and run the
new `install.sh` as above. It finds the previous installation through its menu
entry, or at the `--copy-to` destination, and replaces it — asking first; add
`--yes` to skip the prompt. Run logs are kept. If you only ever ran the old
version from its extracted folder, without `install.sh`, delete that folder.

Built against the glibc of the build distribution: a newer distribution is
fine, an older one is not.

There is no macOS build in this release. To run on a Mac, use the source:
`pip install -r requirements.txt` then `python bt_server.py`.

### New

- **Dual-site BET (DSBET)**, after Wilkins et al., *Ind. Eng. Chem. Res.*
  (2025), doi:10.1021/acs.iecr.5c02627. Each site carries a monolayer and a
  multilayer affinity constant, so the model spans type-1, type-2 and type-3
  shapes and   reduces exactly to dual-site Langmuir when the multilayer
  constants go to zero. Its *From isotherm* heat of adsorption is the exact
  isosteric enthalpy from its own *q*(*P*,*T*) by Clausius–Clapeyron, so the
  multilayer constants enter the energy balance. Intended for systems where a rectangular type-1
  component coadsorbs with a type-2 or type-3 one — CO₂ with H₂O on an
  amine-functionalised sorbent being the case it was derived for. The reduced
  spreading pressure is analytic, so IAST costs no more than for the Langmuir
  forms.
- **Dual-site Langmuir-Freundlich (DSLF)**, with an independent heterogeneity
  exponent on each site; reduces to dual-site Langmuir at *n* = 1.

  Thirteen isotherm models are now available per component. Both new models
  work with IAST, which is isotherm-independent; competitive (extended
  Langmuir) mixing remains defined for SSL and DSL only.

- **Equilibrium loading straight from a measured run.** Upload a breakthrough
  CSV and the **Experimental Validation** tab closes the mass balance on it —
  input − output = accumulation — to give *q\** without using an isotherm at
  all, following Wilkins, Sawada & Rajendran, *Ind. Eng. Chem. Res.* **61**,
  7032–7051 (2022). Enter the blank-column retention time; the pycnometric
  correction *m*<sub>ads</sub>/(ρ<sub>sk</sub>*Q*<sub>in</sub>) is computed for
  you, with the skeletal density pre-filled as ρ<sub>s</sub>/(1−ε<sub>p</sub>)
  and editable if you have a helium-pycnometry value. Adsorption and desorption
  use their own composite-retention-time integrals and are selected from the
  operating mode.

  The result is reported against IAST evaluated on your fitted pure-component
  isotherms at the same *P*, *T* and feed composition. Neither number depends
  on the column model or the solver, so the difference between them
  measures the isotherm fit and nothing else.

  Three conditions that bias the result are called out rather than left
  implicit: a missing `q_out` column (flagged at upload, because the effluent
  flow is integrated and assuming it constant biases *q\** low), a record that
  ends before the effluent returns to the feed value (the integral is truncated
  and *q\** is an underestimate), and a blank time left at zero (the answer is
  an upper bound, not a result).

- **Light theme**, following the operating system on first launch and
  remembered per browser after that. Both themes are a single token set: all
  text clears WCAG AA 4.5:1 on every surface it appears on, and the outline of
  every interactive control clears the 3:1 required for UI components. Status
  colours are now a separate channel from the accent — a PASS verdict and a
  link are no longer the same colour — and the three status hues are separated
  in lightness as well as hue, so they survive greyscale printing and
  red-green colour vision deficiency. Charts follow the theme and repaint on
  the switch.

- **The solver recovers instead of giving up.** SUNDIALS CVODE remains the
  integrator for every run. If it cannot converge, the same equations are
  retried with SciPy LSODA and then SciPy BDF rather than the run ending in an
  error. A run that needed a fallback says so — in the notification, the Logs
  tab, Computed Params and the exported report — because the fallbacks do not
  enforce the non-negativity constraints CVODE does. Check the mass balance
  before using such a result. Across the cases tested — the Zeolite 13X and
  Activated Carbon presets, adsorption and desorption, N_grid 30 and 60 — the
  fallback reproduced CVODE to within 0.01 % of the feed mole fraction and
  0.01 K.

- **Outlet molar flows in the CSV export**: `OutletComp1Flow [SLPM]`,
  `OutletComp2Flow [SLPM]` and `v_out [m/s]`, computed from the same flux term
  the mass balance integrates, so they agree with the reported balance by
  construction rather than as a separate estimate.

- **Every run is bracketed in the log** by a header giving the feed, column,
  adsorbent, isotherms, mass-transfer model and numerics, and a closing summary
  with the integrator used, the equilibrium loadings, the final state and the
  balance errors. A copied log now describes the run it came from without the
  case file beside it.

### Changed

- **Axial dispersion is selectable.** Four correlations of the form
  *D*<sub>L</sub> = γ<sub>1</sub>*D*<sub>m</sub> + ½*d*<sub>p</sub>*v*<sub>0</sub>
  (Ruthven Eqs. 7.6, 7.8, 7.9, 7.11) are listed with their values at the
  operating point. The default is Ruthven's basic correlation, Eq. 7.6,
  *D*<sub>L</sub> = 0.7*D*<sub>m</sub> + 0.5*v*<sub>0</sub>*d*<sub>p</sub> — the
  same fixed correlation as 2026.09v2, so default runs match. Wakao, Eq. 7.11
  (γ<sub>1</sub> = 20/ε, for a porous particle on a strongly favourable
  isotherm), gives *D*<sub>L</sub> about 2.6 times larger at typical conditions
  and is there to select deliberately. Cases saved without a dispersion
  selection load with Eq. 7.6.
- **Toth spreading pressure corrected.** The 40-panel uniform quadrature of
  ψ was in error by 1 % at 1 bar and 2.5 % at 2 bar, and IAST carried the error into
  every mixture loading involving Toth, including the Activated Carbon preset.
  ψ is now integrated on a geometric grid in pressure with an analytic Henry
  tail, to about 10<sup>−6</sup>.
- **The Mass Balance tab has been rewritten.** It was one flat table that mixed
  two unrelated questions. It now leads with the result — one card per
  component setting the loading the bed accumulated against the mixture
  equilibrium loading at feed conditions, with a second target at the bed's
  actual final temperature — and states acceptance bands rather than
  explanatory prose: below 5 % at equilibrium, 5–20 % still approaching, above
  20 % the run ended short. Mole conservation follows as a supporting check, in
  one compact table covering both components (*n*<sub>in</sub>,
  *n*<sub>out</sub>, *n*<sub>acc</sub>, closure), collapsed unless either
  component reaches 5 %. Component 2 now has its own flux closure, taken
  against the moles fed because it passes through at many times its bed
  inventory. Above 10 % the table links straight to the issue
  tracker. Computed Params and Raw Data gained a one-line statement of what
  they contain.

- **The exported report now describes the run it came from.** Section 4 named
  SUNDIALS CVODE unconditionally, so a fallback run produced a document that
  contradicted itself; it now names the integrator used and, on a
  fallback, says the constraints were not enforced. Section 2 asserted IAST
  even when the run used extended-Langmuir mixing. Section 2 also listed
  isotherm parameters with no equation, so the report could not be used to
  reproduce *q*(*P*,*T*) — every model now prints its own expression, the
  van't Hoff relation, the affinity basis in words, validity limits, and the
  isosteric-heat configuration, which was previously omitted entirely.
  Figures are numbered, sections 7 and 8 are always present rather than leaving
  a gap in the numbering, fitted constants are formatted to consistent
  precision, and a model whose derivation is not in Ruthven cites its own
  source.

- **One crystal radius, not two.** *r*<sub>c</sub> is a property of the
  adsorbent crystal, not of the gas, so the micropore block now has a single
  field. Only the micropore diffusivity *D*<sub>c</sub> is per-component. Cases
  saved with two different radii load using the first and say so.

- **Selecting "Custom" now clears what a preset owns.** It previously changed
  only the citation text, so you kept running the previous preset's ρ<sub>s</sub>,
  *C*<sub>p,s</sub>, ε, μ, *k*<sub>z</sub> and *h* while the panel told you the
  case was not tied to any dataset. It now resets both isotherms and the
  adsorbent and thermal properties to neutral defaults, and leaves your column
  geometry, feed conditions, grid and run time alone — those are your
  experiment, not the material.

- Closing the last browser tab shuts the application down after a short grace
  period, so reloading a tab does not stop it.
- Opening the app's address in a second tab says so once. Tabs share one server
  and one solve queue; closing all of them stops the application.
- Environment overrides, for unusual setups:
  `BT_PORT`, `BT_SOLVER` (`auto`, `cvode`, `scipy`), `BT_FALLBACK_BUDGET`,
  `BT_EXIT_GRACE`, `BT_SHUTDOWN_LIMIT`, `BT_CLIENT_TIMEOUT`, `BT_NO_BROWSER`.

### Fixed

- **Upgrading on Linux left the previous version behind.** `install.sh
  --copy-to` copied over an existing installation, keeping any file the new
  version no longer ships, and an installation elsewhere stayed on disk after
  the menu entry moved. The new version's `install.sh` now replaces the previous
  installation, refuses to run while the app is open, and never deletes a
  folder that is not an installation.

- **The application could shut itself down under an open tab.** Browsers
  throttle timers in a background tab to about once a minute and can freeze
  them for minutes under memory-saver policies, so a tab left behind another
  window stopped reporting in and the server took it for closed. A tab now
  announces its own departure when it closes, re-announces itself the moment it
  is visible, focused or back online, and the server waits 15 minutes for a
  silent tab (`BT_CLIENT_TIMEOUT`) instead of 20 seconds. The grace period
  after the last tab closes is now 20 s.
- **A stopped backend was reported as a solver fault.** Pressing Run after the
  application process had exited produced a generic error that pointed at the
  inputs. It now says the backend has stopped, that the inputs are still on
  screen, and to restart and reload.
- **Heat of adsorption on a concentration basis is labelled for what it is.**
  With `concM3` or `concL` affinities the app divides by (*RT*)<sup>*n*</sup>,
  so the constant entered is Δ*U*, with Δ*H* = Δ*U* − *nRT*; the field was
  labelled Δ*H*. A case saved with *From isotherm* heat and reloaded onto a
  single-site model is switched to a mode that model supports.
- **The report's resistances-in-series equation** sat inline in a paragraph,
  where its height broke the text. It is now set on its own, with the
  resistances the run does not use greyed out.

- **Both file uploads now state their format first.** Choosing a file for
  **Experimental Validation** or **Load Case** opens a short panel giving the
  exact layout — required and optional columns, units, how the time column is
  read — with a template, before the file picker. It can be
  switched off per upload once the format is familiar. A `.json` handed to the
  data upload, or any extension the spreadsheet reader cannot open, is now
  refused by name instead of failing on the file's internals, and an outlet mole
  fraction outside 0–1 or a negative flow is reported as a warning.
- **The report had two tables answering the same question.** The equilibrium
  cross-check against IAST at the run's *final* conditions has been folded into
  the mass-balance table, which already compares the accumulated loading against
  the isotherm at *feed* conditions. The absolute bed-average loading
  (*q*<sub>init</sub> + Δ*q*) is now given alongside the swing in both the report
  and the Mass Balance tab.
- **Explanatory text throughout has been cut back.** Computed Params
  definitions, the Mass Balance cards and notes, the figure captions in the
  report and the sidebar tips had accumulated paragraph-length prose during the
  audit rounds. The derivations now live in the wiki and the *How To Use* tab;
  what is on screen states the quantity, its equation and how to read it.
- **Exporting a report before running a simulation crashed** on a null
  dereference, even though the rest of that path was written to handle the
  no-run case.
- **Competitive mixture mode with an incompatible isotherm ended in a server
  error.** Competitive (extended Langmuir) is defined only for SSL and DSL;
  selecting a preset that uses another model — Activated Carbon is Toth — now
  switches the app to IAST and explains why, and choosing the combination by
  hand is refused before the solver with a message naming both ways out.
- **Tabs could be pushed out of reach.** Loading experimental data adds a tab;
  the tab strip scrolled horizontally with no visible scrollbar, so *How To
  Use* became unreachable with an ordinary mouse. The strip now wraps.
- **Save Case and Run Simulation could appear to do nothing** if an internal
  error occurred. Both paths now report the failure and point at the Logs tab.
- **Experimental data with a few unreadable time values now loads**, reporting
  how many rows were skipped, instead of failing as a whole.
- **A run far longer than its breakthrough time is flagged.** When the
  simulated duration greatly exceeds the equilibrium breakthrough time the
  whole front is drawn against the left-hand axis, which reads as a failure and
  is not. The field now says so, and gives the range worth using.

### Not included yet

No macOS build. Water vapour and humidity co-adsorption are not modelled; the
app is dry-basis only. Worked example cases do not ship with the application —
a measured breakthrough run is kept in the source repository for anyone running
from source, and packaged example scenarios are planned for a future release.
In the meantime, load your own measurements through **Experimental Validation**
to compare a run against data and to reduce it to an equilibrium loading.

### Re-issue (2026-09-23)

- **Default axial dispersion restored to Ruthven Eq. 7.6.** The first
  2026.09v3 upload defaulted to Wakao, Eq. 7.11, which gave broader fronts than
  intended on every default run. Cases that selected a correlation explicitly
  are unaffected.
- **Citations corrected and consolidated.** Every citation — Credits, the
  preset source line, the exported report and the wiki — now comes from one
  checked list in APA 7 style. Fixed: the SciPy DOI
  (`10.1038/s41592-019-0686-2`), the CALF-20 source (Nguyen, Lin, Shimizu &
  Rajendran 2022, *Chem. Eng. J.* 442, 136263), SuperLU_MT (now the SIAM
  paper its authors ask for), and the external heat-transfer correlation
  (Sieder & Tate 1936). Added the correlations the app uses but did not
  credit: Glueckauf & Coates (1947), Wakao & Funazkri (1978), Wicke (1973),
  Fuller et al. (1966), Ergun (1952), Wen & Yu (1966), Leva & Grummer (1948),
  Yagi & Kunii (1957), and the NIST Chemistry WebBook for the Shomate
  coefficients. The report's reference list now names the correlations the
  run used.
- Loading a case saved with a bundled preset rebuilds its source citation from
  the corrected list.

### Unchanged

The column model, the presets and their sources are unchanged. With an
isotherm other than Toth and CVODE converging, results at identical inputs match
`2026.09v2`.

### Verifying your download

```
shasum -a 256 -c SHA256SUMS            # Linux
certutil -hashfile <file> SHA256       # Windows
```

### Notes

Documentation is in the [wiki](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki);
[Troubleshooting](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Troubleshooting)
covers the messages above in more detail.

GitHub attaches two "Source code" archives to every release automatically. This
repository holds documentation only, so those are not the application source;
the assets listed above are the release.
