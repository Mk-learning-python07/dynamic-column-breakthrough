# Using the app

## Quick start

1. On first launch choose **Basic** or **Advanced** (the switch in the header
   changes it at any time and only changes what you see; hidden inputs keep their
   values and are still used).
2. Leave the default preset **Zeolite 13X — CO₂/N₂** selected (isotherm
   parameters measured by Wilkins & Rajendran 2019), or load another literature
   preset, and choose **Adsorption** or **Desorption** in the **Setup** step.
3. Click **▶ Run Simulation** (header, or Next on **Run setup**; Ctrl + Enter
   works from anywhere).
4. The solve runs in the background — a separate process in the desktop app, a
   background thread in the web version — so the page stays responsive: edit
   fields while it works, or click **✕ Cancel** to stop it.
5. When it finishes the **Results** page opens on the summary tiles and charts.

The feed flow can be entered in SLPM, SCCM, NLPM, NmL/min, SCFH, SCFM (with an
editable reference temperature and pressure), LPM, mL/min, m³/h, mol/s or
mmol/min, or directly as the interstitial velocity $`v_0`$; the Flow card shows
the SLPM equivalent and the resulting $`v_0`$.

The app follows your operating system's light or dark setting on first launch
and remembers a manual choice after that. Seven colour palettes, one of them
colour-blind safe with its own line style and marker for every series, are
chosen beside the light/dark toggle; reports and chart exports use the selected
palette's light colours.

## Basic and Advanced

**Basic** shows what a breakthrough needs: the material, the gas pair, the feed,
the column, the isotherms, the thermal mode and the mass-transfer rate.

- **Isotherms:** Langmuir, Dual-Site Langmuir, Sips, Dual-Site Sips (DSLF), Toth
  and Henry. Picking Sips, DSLF or Toth on a preset that uses extended-Langmuir
  mixing switches the mixing rule to IAST and says so. Energies can be shown in
  J/mol or kJ/mol (they are stored in J/mol), loadings are mol/kg (= mmol/g), and
  *Have b at a reference temperature?* turns a paper's $`b(T_{ref})`$ into $`b_0`$.
- **Column:** an inner-diameter box sits beside $`r_{in}`$, and the **mass of
  adsorbent** can be typed in: the particle density is worked out from it with
  $`\varepsilon_{bed}`$, $`L`$ and $`r_{in}`$ held. The default column (30.5 cm
  long, 34.8 mm bore, about 200 g of 13X pellets) stays until you change it; lab
  columns for a new material are usually smaller and run at 5–50 SCCM.
- **Thermal mode:** Basic starts **isothermal**, which needs no heat-transfer
  data; ideal adiabatic is the hot limit (no heat leaves the bed). A real column
  lies between the two.
- **Mass transfer:** Macropore (the preset's estimate) or a constant $`k`$,
  optionally the same for both components.
- **Run length:** automatic (see below).

Each step ends with *Also used in this step: n values*, a collapsed list of the
hidden inputs that act in this run, with **Change in Advanced**. **Advanced**
shows every input. A case saved in one mode loads in the other with every value.

**Automatic run length** (always in Basic, a box in Advanced). The app estimates
a length from the isotherms, runs, and checks the end state: the outlet within
0.01 % of the feed (adsorption) or below 0.01 % of it (desorption), with the
temperatures steady to 0.5 K over the last tenth of the run. If the run has not
finished it is repeated at twice the length (up to four times), and the length
used is written back to $`t_{run}`$. The final loading then matches the isotherm,
and a desorbed bed is clean.

## The layout

- **Header:** Inputs / Results, theme, How to, Tour, Case menu, Run.
- **Inputs:** Setup, Isotherms, Feed & column, Heat transfer, Mass transfer,
  Run setup (case name, $`t_{run}`$, $`N_{grid}`$, 40 cells by default). The feed
  composition, $`t_{run}`$ and $`N_{grid}`$ also have sliders. Back / Next or Alt + ← / →;
  Next on Run setup runs. Guided shows one step, All inputs shows every step.
- **Checks:** a step shows a red count for improper inputs and a yellow ! for
  warnings; click it to jump to the field.
- **Isotherm preview:** the Isotherms step plots both pure-component isotherms
  at $`T_{feed}`$ (solid) and at a chosen offset above it (dashed), with the feed
  partial pressures marked, and redraws as you edit.
- **Notes:** an (i) button opens the explanation for a card; hovering a field
  shows what it means.
- **How to** opens the guide on its own page; **Esc** closes it.
- **Case menu:** load, save, export, case library, credits.
- **Tour:** a guided walk through the page, with the steps of the mode you are in.

## Results at a glance

The top of the Results page summarises the run:

- **Breakthrough** (desorption: **bed clearing**) time $`t_5`$, with $`t_{50}`$, the
  front width, the equilibrium breakthrough time and, in adsorption, the amount
  **captured by $`t_5`$** in mmol/g with its share of the equilibrium loading at
  the feed.
- **Loading** of each component against its equilibrium value at feed
  conditions (desorption: the CO₂ removed against the initial loading).
- **Peak** (desorption: lowest) **bed temperature**; an isothermal run says so.

Each tile opens the tab behind it. Below them, **Solver checks** reports the
mole balance error for each component, marked green below 5 %, amber to 10 % and
red above, and the outlet cell against mixture equilibrium, with the line *A
model prediction from these inputs: check it against measured breakthrough data
before using it for design.* These check the numerical solution, not whether the
inputs describe your material.

## The tabs

**Charts.** Outlet mole fraction (the breakthrough curve itself), normalised
outlet molar flow, column temperature profiles at three fixed axial positions (25 / 50 / 75 % of
the bed) plus an optional custom probe, outlet
pressure, total outlet flow $`Q_{out}`$ in SLPM (with $`Q_{feed}`$ as a reference
line), adsorbed loading in the last cell, and wall
temperature. Every chart plots against real time, dimensionless $`\tau`$ or time
per gram of adsorbent (**min/g**, as most adsorbent papers plot breakthrough).
Charts open on **Front**, the run up to just after the outlet settles, and
**Full run** shows all of it. **Time play** (Play, 1×/2×/4×, Reset, or drag the
slider) draws every chart up to a chosen time with a cursor and reads out
$`y_1`$, $`y_2`$, $`T`$ and $`q_1`$ there. Legends are placed automatically where
they cover the least data. A small regular ripple in the outlet flow before
breakthrough comes from the grid; see [The Model](The-Model#numerics).

**Mass Balance.** Three blocks, in order of importance.

- **Reference** — the run and the equilibrium state it is judged against:
  mode, mixing rule, mass-transfer model, the integrator used,
  adsorbent mass, final bed temperature, $`q_i^{\ast}`$ at feed conditions and the
  equilibrium breakthrough times $`t_{bt,i}`$.
- **Loading, one card per component (the result).** The change in the adsorbed
  phase divided by the mass of adsorbent ($`q_{solid}`$; the card also lists
  $`q_{bt}`$, which counts the gas held in the voids too), against the mixture equilibrium
  loading at feed conditions. This is the comparison that says whether the run
  reproduced the isotherm. It is a completeness measure, not an error: large on
  a short run, and the fix is a longer $`t_{run}`$ or the automatic run length. Two targets
  are given — isothermal at $`T_{feed}`$ and at the bed's actual final
  temperature — because they part company once wall heat loss has moved the bed
  off feed temperature. Below 5 % the bed reached equilibrium; 5–20 % it is still
  approaching; above 20 % the run ended well short.
- **Mole balance error (supporting check).** One compact table for both
  components: $`n_{in}`$, $`n_{out}`$, $`n_{in}-n_{out}`$, the bed inventory change
  $`n_{acc}`$ (adsorbed phase plus interparticle gas $`\varepsilon c`$), and the
  closure $`|n_{in}-n_{out}-n_{acc}|/n_{ref}`$. For Component 1, which the bed
  retains, $`n_{ref}=|n_{acc}|`$. Component 2 is the balance gas: it passes
  through at many times its bed inventory with $`n_{acc}\to0`$, so
  $`n_{ref}=n_{in}`$. It is collapsed by default and
  opens itself when either component reaches 5 %. Below 5 %, conserved;
  5–10 %, marginal — confirm the result against the loading check before using
  it; above 10 %, outside the expected envelope — save the case and report it.
  The finite-volume discretisation is conservative, so the residual reflects
  the time integration and the quadrature of the reported output only. A case saved before this release carries no
  Component 2 flux data; re-run it to fill the row.

**Computed params.** Every dimensionless group, the feed-condition diffusivities,
Péclet numbers, minimum fluidisation velocity and Archimedes number, the
equilibrium factor $`\beta`$, equilibrium loadings, and the equilibrium
breakthrough times $`t_{bt,i}`$ — the stoichiometric
time of local-equilibrium theory, which assumes infinitely fast mass transfer
and no dispersion. Dispersion and mass-transfer resistance spread the simulated
front either side of it; $`t_{bt,i}`$ locates the front's centre of mass, not its
first appearance.

**Raw Data.** The full time series, copyable and exportable.

**Save / Load Case** (Case menu). **Save case** writes a self-contained `.json`
with every input, the isotherm and mass-transfer configuration, and — if a run has
completed — the complete output time series. **Load case** restores all of it
and redraws the charts without re-solving; it first states what a case file is
and offers a template built from the setup currently on screen. Keep these in
your own folder to
build a library of validation cases; the **Case library** tab also keeps a
quick-access copy in the browser.

**This session's runs** (Case library tab). Every completed run is listed with
its inputs and a summary ($`t_5`$, the amount captured, $`t_{50}`$, the
temperature extreme, mole balance errors, run length), named from its inputs,
for example `zeolite13x_ads_yF0.25_QF2SLPM_T22C_P0.95bar_noniso_N40_1405`. The
curves are not stored: **Re-run** solves again. The list stays on your computer
and the browser erases it when the tab closes; **Keep** copies a run's inputs to
the Case library. Running the same inputs again moves the entry to the top.

**Export Report** (Case menu). Produces a formatted document — a **summary** first
(what was run in one sentence, $`t_5`$ with min/g, the amount captured, loadings,
temperature, run length and whether it was set automatically, mole balance
errors, where every input came from, and the model-prediction note), then operating conditions,
isotherm setup with a *Binary equilibrium* block that names the mixing rule the
run used and gives its equations, mass-transfer setup, mass balance, the
equilibrium check, governing equations,
embedded chart images with an automatic reading of each figure, and full
citations — which opens in a new tab. Use the browser's Print dialog to save it
as PDF.

**Logs.** A timestamped record of the run, including the engine that solved it
and any warnings. In Basic it lists what each run did in a few lines; *show
every solver message* gives the full record. An advanced view shows the full
engine output for diagnosis.

**Warnings.** Some inputs are legal but hard for the solver or the checks. The
app tells you, as a notification and in the Logs tab, and keeps the note with
the saved case. The most important is the **low pressure drop** warning, given
before the run when the pressure drop between neighbouring grid cells is smaller
than the solver can resolve; it names the inputs that raise it (a higher feed
flow, smaller particles or a longer column). **Computed params** lists the bed
pressure drop at feed for every run. The column outlet is held at $`P_{feed}`$;
the inlet sits above it by that pressure drop.

## The web version

The [web version](https://mk-learning-python07.github.io/dynamic-column-breakthrough/) is the same application: the same inputs,
presets, charts, tabs, exports and validation upload, solved by the same engine
compiled to WebAssembly. A few things follow from running in a browser tab:

- **Saving.** *Save case*, CSV exports and chart images are downloads, so they go
  to your browser's download folder. The **Case library** tab keeps its
  quick-access copies in the browser's own storage on your computer; clearing
  your browser data removes them, so keep the downloaded `.json` files as your
  real library.
- **Loading.** *Load case* and the validation upload read a file you pick; the
  file stays on your computer.
- **Connection.** The page needs the internet to open. Once open, runs need no
  connection.
- **Updates.** There is no update check: the page is always the latest version.
  The **Desktop app** button in the header opens the download page.
- **Logs.** The Logs tab shows the engine's output for the session; it is not
  written to a file.

## Experimental validation

The **Experimental validation** tab on the Results page is always there; upload
from it before or after a run. Upload measured breakthrough data as `.csv`, `.xls` or `.xlsx`. The upload
button first states the expected layout and offers a **template CSV** to paste
your data into — start there rather than guessing at the headers.

Columns are matched by header name: a time column, plus any of outlet mole
fraction, outlet flow rate, and temperature. Up to four thermocouples named
`T1`…`T4` are supported and paired in order with the four simulated axial
temperature traces.

Units are chosen on the same tab (**q_out unit**, **T unit**) or in the upload
window, and the template is written in them. Outlet flow defaults to the same
unit as $`Q_{feed}`$ — SLPM, SCCM, NLPM, LPM, mol/s and the rest, with the feed's
reference $`T`$, $`P`$ — and temperature may be °C, K or °F. A unit in the header,
such as `q_out [SCCM]` or `T1 [K]`, overrides the setting. Values are converted to
SLPM and °C on upload; the status line, the log and the report state the units
read.

Supply the outlet flow column as well as the mole fraction. It is essential:
the composite retention time integrates $`Q(t)y(t)`$, so without it no
$`q^{\ast}`$ is reported at all — a constant outlet flow is not a safe
assumption. The app says so at upload.

Once uploaded, the points overlay on the corresponding charts — with both
`y_out` and `q_out` present, the normalised outlet molar flow chart as well — and the
**Experimental validation** tab reports RMSE, MAE and $`R^2`$ against your
measurements. **Clear Validation Data** removes the overlay.

### Equilibrium loading from the measured run

The same tab closes the mass balance on your uploaded trace to get
$`q^{\ast}`$ directly from the measured flows and compositions — no isotherm, no
simulation (Wilkins, Sawada & Rajendran 2022):

```math
q^{\ast}_{i,ads}=\frac{Py_{i,in}}{RT}\frac{Q_{in}}{m_{ads}}\left[\bar{t}_{comp,ads}-\bar{t}_{blank,ads}+\bar{t}_{pync}\right]
```

with the composite retention time integrated from your own effluent trace,
$`\bar{t}_{comp,ads}=\int_0^{t_\infty}\left(1-Q(t)y_i(t)/Q_{in}y_{i,in}\right)\mathrm{d}t`$,
and the desorption forms of both used automatically when the operating mode is
desorption.

Two numbers are not in the CSV and you supply them: the **blank-column retention
time** $`\bar{t}_{blank}`$, which cannot be recovered from this file and has to be
measured on a blank run, and the **skeletal density** $`\rho_{sk}`$, pre-filled as
$`\rho_s/(1-\varepsilon_p)`$ and overwritable with a helium-pycnometry value. The
pycnometric correction $`\bar{t}_{pync}=m_{ads}/(\rho_{sk}Q_{in})`$ is computed
for you.

Each card shows the equation behind its number. The result is reported against
the **mixing rule the run uses** (IAST or extended Langmuir), evaluated on your
fitted pure-component isotherms at the same $`P`$, $`T`$ and feed composition;
with extended Langmuir, the IAST value is shown alongside for reference. Neither
number depends on the column model or the solver, so the difference between them
measures the isotherm fit and nothing else. If the feed inputs do not match the
uploaded run, no loading is reported until $`y_{feed}`$, $`Q_{feed}`$, $`T_{feed}`$
and $`P_{feed}`$ are set to the run's values. Three further conditions that bias
the result are flagged rather than left implicit: a missing flow column, a record that ends before the
effluent returns to the feed value (the integral is truncated, so $`q^{\ast}`$ is
an underestimate), and a blank time left at zero (the answer is an upper bound,
not a result).
