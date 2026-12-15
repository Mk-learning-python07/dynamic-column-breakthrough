#!/usr/bin/env bash
# Publishes the documentation wiki for the Dynamic Column Breakthrough Simulator.
#
#   bash publish-wiki.sh            clone (or pull), write every page, push
#   BT_WIKI_DIR=/path bash publish-wiki.sh     clone somewhere specific
#   BT_WIKI_MSG="..." bash publish-wiki.sh     custom commit message
#
# Safe to re-run: it rewrites every page from this script and pushes only if
# something actually changed. The pages are generated, so edit them in the
# repository's wiki/ folder and regenerate this file -- an edit made in the
# GitHub web UI will be overwritten the next time this runs.
#
# Works in a Codespace, on a laptop, anywhere git can authenticate to GitHub.
# macOS ships bash 3.2, so nothing here needs bash 4.
set -euo pipefail

REPO="Mk-learning-python07/dynamic-column-breakthrough"
VERSION="2026.09v6"

# Where to keep the wiki clone: an explicit override, the Codespace path when
# it exists, otherwise a temporary directory.
if [ -n "${BT_WIKI_DIR:-}" ]; then
  WIKI_DIR=$BT_WIKI_DIR
elif [ -d /workspaces ]; then
  WIKI_DIR=/workspaces/dynamic-column-breakthrough.wiki
else
  WIKI_DIR="${TMPDIR:-/tmp}/dynamic-column-breakthrough.wiki"
fi

command -v git >/dev/null 2>&1 || { echo "git is not installed."; exit 1; }

echo "==> 1/4  wiki repository"
echo "    $WIKI_DIR"
if [ -d "$WIKI_DIR/.git" ]; then
  echo "    already cloned - pulling"
  git -C "$WIKI_DIR" pull --quiet
else
  mkdir -p -- "$(dirname -- "$WIKI_DIR")"
  if ! git clone --quiet "https://github.com/$REPO.wiki.git" "$WIKI_DIR" 2>/dev/null; then
    echo
    echo "    CLONE FAILED. Two usual reasons:"
    echo "    1. The wiki does not exist yet. Open"
    echo "         https://github.com/$REPO/wiki"
    echo "       click 'Create the first page', save anything, then re-run this."
    echo "    2. git cannot authenticate to GitHub from here. Check your"
    echo "       credentials (gh auth login, or an SSH key / token)."
    exit 1
  fi
fi

cd "$WIKI_DIR"
echo "==> 2/4  writing 12 pages"

cat > 'Adsorbent-Presets.md' <<'WIKIEOF'
# Adsorbent presets

| Preset | System | Isotherm | Mixing | Properties from |
|---|---|---|---|---|
| **Zeolite 13X** (default) | CO₂/N₂ | DSL both | Competitive | Haghpanah et al. (2013), Table 3; isotherm from Wilkins & Rajendran (2019) |
| **Activated Carbon** | CO₂/N₂ | Toth both | IAST | Dantas et al. (2011), Tables 1–3 and 8 (bed voidage 0.52); other bed and heat-transfer values are 13X defaults |
| **CALF-20 (pellet)** | CO₂/N₂ | DSL (CO₂) / SSL (N₂) | Competitive | Nguyen et al. (2022), Table 2 |
| **Mg-MOF-74** | CO₂/N₂ | — | IAST | Rajagopalan et al. (2016) — **isotherm parameters only** |
| **UTSA-16** | CO₂/N₂ | — | IAST | Rajagopalan et al. (2016) — **isotherm parameters only** |
| **Validation: 13X adiabatic** | CO₂/N₂ | DSL both | Competitive | Haghpanah et al. (2013), section 5: its own column, feed, adiabatic, Darcy, $`N_{grid}`$ 100, constant $`D_m`$ |
| **Custom** | any | any | kept as set | Everything entered by you |

For Zeolite 13X and CALF-20, bed and particle properties are taken directly from
the cited paper. **Mg-MOF-74 and UTSA-16 are supplied with published isotherm
parameters only**: no published source for their $`\rho_s`$, $`C_{p,s}`$ or
particle properties has been confirmed. Every material value a preset does not
give returns to the page default — the 13X pellet values of Haghpanah et al.
(2013), Table 3 — rather than keeping whatever the previous preset set, and a
yellow line under the preset names the borrowed values. For these presets, and
for Custom, check the bed, particle and heat-transfer fields against your own
material before relying on a run.

Presets change the material, not the column: the default column (30.5 cm long,
34.8 mm bore, about 200 g of 13X pellets), the feed and the grid stay as they are.
Only the Haghpanah validation case sets its own column and operating point, and
leaving it returns them to the defaults.

Changing a gas after choosing a preset keeps the preset's isotherm parameters;
the Checks panel warns until that component's isotherm is edited. Editing an
isotherm value switches the preset picker to *Custom* and the note reads
*Edited from the … preset*.

Each preset also sets the mixture equilibrium rule. Zeolite 13X uses
extended-Langmuir (competitive) mixing, because its dual-site constants share a
single pair of site capacities across CO₂ and N₂, the condition under which the
extended-Langmuir rule is thermodynamically consistent. CALF-20 also uses
competitive mixing, as in its source paper; its CO₂ loadings then match the
measured binary loadings within 1.5 % from 5 to 80 % CO₂. The remaining presets
use IAST. Either rule can be changed manually (in Basic, picking Sips, DSLF or
Toth switches it to IAST), and saved cases without a recorded rule load as IAST,
so earlier cases reproduce their original results.

Presets do not set the thermal mode, except the Haghpanah validation case
(adiabatic): Advanced starts non-isothermal and Basic starts isothermal.

Each preset also sets the mass-transfer model: all five materials use macropore diffusion
with molecular diffusion only, as in their source papers. Knudsen diffusion
(molecular and Knudsen in series, Bosanquet) can be added in the Mass transfer
step.
WIKIEOF
echo "    Adsorbent-Presets.md"

cat > 'Home.md' <<'WIKIEOF'
# Dynamic Column Breakthrough Simulator — Documentation

The Dynamic Column Breakthrough Simulator models two-component, non-isothermal
breakthrough in a packed adsorption column. It runs in your web browser or as a
desktop app, with the same engine and the same results in both. This wiki is its
complete reference, from first launch to the governing equations.

[**Open the web version**](https://mk-learning-python07.github.io/dynamic-column-breakthrough/) — nothing to install — or
[**download the desktop app**](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/releases/latest)
for Windows or Linux (2026.09v6 is the last desktop release; v7 moves to a hosted API). Installation and first launch are covered in the
[README](https://github.com/Mk-learning-python07/dynamic-column-breakthrough).

## Getting started

| Page | Contents |
|---|---|
| **[Using the App](Using-the-App)** | Quick start, a guide to every tab, saving cases, exporting reports and overlaying experimental data |
| **[Troubleshooting](Troubleshooting)** | The web version, Windows SmartScreen and antivirus, solver warnings and grid ripple, download verification, startup diagnostics and log locations |

## Scientific basis

| Page | Contents |
|---|---|
| **[The Model](The-Model)** | Governing equations as implemented, dimensionless groups, momentum balance, numerical method and verification |
| **[Isotherm Models](Isotherm-Models)** | Thirteen pure-component models, with IAST and extended-Langmuir mixture equilibrium |
| **[Mass Transfer](Mass-Transfer)** | Linear-driving-force formulation, resistances in series and the five selectable modes |
| **[Adsorbent Presets](Adsorbent-Presets)** | The five material presets, the Haghpanah validation case and the published source of every property |
| **[Limitations](Limitations)** | The scope of the model; please read before quoting results |

## Reference

| Page | Contents |
|---|---|
| **[Privacy and Security](Privacy-and-Security)** | What the web version and the desktop app do on your machine, the desktop app's single optional network request, and source-code availability |
| **[References](References)** | All sources, and how to cite the simulator |

---

Questions and bug reports are welcome via
[GitHub issues](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/issues).
WIKIEOF
echo "    Home.md"

cat > 'Isotherm-Models.md' <<'WIKIEOF'
# Isotherm models and mixture equilibrium

Thirteen pure-component models are available, assignable independently to each
component. The equations below are exactly as implemented.

Two quantities matter for every model: the loading $`q(P,T)`$, and the **reduced
spreading pressure** $`\psi(P,T)=\int_0^P \frac{q}{P'}\,\mathrm{d}P'`$, which is
what IAST solves with. Both are listed because a model with no
closed-form $`\psi`$ costs more to run.

| Model | Loading $`q`$ [mol/kg] | Reduced spreading pressure $`\psi`$ |
|---|---|---|
| **Linear (Henry)** | $`HP`$ | $`HP`$ |
| **Langmuir, single-site (SSL)** | $`\dfrac{q_s bP}{1+bP}`$ | $`q_s\ln(1+bP)`$ |
| **Dual-Site Langmuir (DSL)** | $`\dfrac{q_{s,b} bP}{1+bP}+\dfrac{q_{s,d} dP}{1+dP}`$ | $`q_{s,b}\ln(1+bP)+q_{s,d}\ln(1+dP)`$ |
| **Dual-Site Langmuir-Freundlich (DSLF)** | $`\dfrac{q_{s,b} bP^{n_b}}{1+bP^{n_b}}+\dfrac{q_{s,d} dP^{n_d}}{1+dP^{n_d}}`$ | $`\dfrac{q_{s,b}}{n_b}\ln\left(1+bP^{n_b}\right)+\dfrac{q_{s,d}}{n_d}\ln\left(1+dP^{n_d}\right)`$ |
| **Dual-Site BET (DSBET)** | $`\dfrac{q_b^{sat} b_S P}{(1-b_LP)(1-b_LP+b_SP)}+\dfrac{q_d^{sat} d_S P}{(1-d_LP)(1-d_LP+d_SP)}`$ | $`q_b^{sat}\ln\dfrac{1-b_LP+b_SP}{1-b_LP}+q_d^{sat}\ln\dfrac{1-d_LP+d_SP}{1-d_LP}`$ |
| **Toth** | $`\dfrac{q_s bP}{\left[1+(bP)^t\right]^{1/t}}`$ | no closed form — integrated numerically |
| **Sips / Hill (SSLF)** | $`\dfrac{q_s bP^n}{1+bP^n}`$ | $`\dfrac{q_s}{n}\ln(1+bP^n)`$ |
| **Freundlich** | $`kP^n`$ | $`\dfrac{k}{n}P^n`$ |
| **Anti-Langmuir** | $`\dfrac{q_s bP}{1-bP}`$ | $`-q_s\ln(1-bP)`$ |
| **Quadratic** | $`q_s\dfrac{b_1P+2b_2P^2}{1+b_1P+b_2P^2}`$ | $`q_s\ln\left(1+b_1P+b_2P^2\right)`$ |
| **BET (multilayer)** | $`\dfrac{q_s Cx}{(1-x)(1-x+Cx)}`$ | $`q_s\ln\dfrac{1-x+Cx}{1-x}`$ |
| **Type V (Langmuir + Hill step)** | $`\dfrac{q_s b_L P}{1+b_L P}+\dfrac{q_{s,H} k_H P^{n_H}}{1+k_H P^{n_H}}`$ | $`q_s\ln(1+b_LP)+\dfrac{q_{s,H}}{n_H}\ln\left(1+k_HP^{n_H}\right)`$ |
| **Sips + Henry (SIPSH)** | $`HP+\dfrac{q_s bP^n}{1+bP^n}`$ | $`HP+\dfrac{q_s}{n}\ln(1+bP^n)`$ |

$`x=P/P_{sat}`$ for BET, with $`P_{sat}`$ entered per component.

## Notes on individual models

**Linear (Henry)** has no saturation capacity. It is the correct choice for a
weakly held species far from saturation, and it is what makes IAST degenerate
gracefully rather than fail.

**Toth** is the one model with no analytic spreading pressure, so $`\psi`$ is
quadratured. The integrand $`q/P'`$ is finite at $`P'=0`$ (it tends to $`q_sb`$) but
falls by more than an order of magnitude across the first few percent of the
interval once $`bP`$ is large, so a uniform grid spends nearly every panel where
the integrand is flat and nearly none where it moves. Substituting
$`P'=P\mathrm{e}^{-x}`$ makes the grid geometric in $`P'`$ and puts the panels where
the variation is:

```math
\psi=\int_0^X q\!\left(P\mathrm{e}^{-x}\right)\mathrm{d}x\;+\;q\!\left(P\mathrm{e}^{-X}\right)
```

evaluated by Simpson's rule over 80 panels, with $`X`$ set to clear the saturation
knee $`\ln(bP)`$ by about 14 e-folds. The trailing term is the analytic Henry-law
tail: beyond $`x=X`$ the loading is linear in pressure, so what is left of the
integral is $`q`$ at that point. Checked against adaptive quadrature, the
worst relative error is about $`10^{-6}`$ over $`t\in[0.35,0.9]`$, $`b\in[10^{-6},5]`$
and $`P`$ up to 5 bar.

Versions before `2026.09v3` used a uniform grid, which was in error by 1 % at
1 bar and 2.5 % at 2 bar; because IAST equates spreading pressures, that error propagated
into every mixture loading involving Toth — the Activated Carbon preset among
them. A Toth/Toth pair remains the slowest combination the solver handles.

**Anti-Langmuir** rises with loading rather than saturating, so it diverges as
$`bP\to1`$. Both $`q`$ and $`\psi`$ are forced to zero for $`bP\ge1`$ rather than
returning infinity — if a run reports zero loading where you expected a large
one, that is the guard, and the affinity or the pressure range is wrong.

**BET** is only defined below saturation. For $`x\ge1`$ or $`x<0`$, and where the
denominator collapses, $`q`$ and $`\psi`$ are set to zero by the same kind of guard.

**Quadratic** reaches $`2q_s`$, not $`q_s`$ — the two-molecule term saturates at
twice the site capacity. This matters because saturation capacity is what
decides whether IAST is bypassed.

**Dual-Site Langmuir-Freundlich (DSLF)** puts an independent heterogeneity
exponent on each site. It reduces exactly to DSL at $`n_b=n_d=1`$, which is the
quickest way to check a parameter set has been entered correctly.

**Dual-Site BET (DSBET)** gives each site a monolayer constant $`b_S`$ and a
multilayer constant $`b_L`$, so one model spans type-1, type-2 and type-3 shapes.
It reduces exactly to DSL when $`b_L,d_L\to0`$. It is intended for systems where a
rectangular type-1 component coadsorbs with a type-2 or type-3 one — CO₂ with
H₂O on an amine-functionalised sorbent is the case it was derived for. Both
$`\psi`$ terms are closed-form, so DSBET costs IAST no more than the Langmuir
forms. Each site requires $`b_LP<1`$; above that $`q`$ and $`\psi`$ are guarded to
zero as for Anti-Langmuir. Source: Wilkins et al. (2025), listed in
[References](References).

## Temperature dependence

Every affinity constant is corrected by van 't Hoff:

```math
b(T) = b_0\exp\left(-\frac{\Delta H}{RT}\right)
```

$`\Delta H`$ is negative for physisorption, so affinity falls as temperature
rises. On a concentration basis (`concM3`, `concL`) the app divides by
$`(RT)^n`$, which adds $`nRT`$ to the temperature dependence, so the constant
entered there is the internal energy: the field is labelled $`\Delta U`$, and
$`\Delta H=\Delta U-nRT`$.

Heat of adsorption per component is one of:

| Mode | Available for | What it uses |
|---|---|---|
| **Constant** | every model | one value you enter |
| **Linear in $`q^{\ast}`$** | every model | $`\Delta H = m\,q^{\ast} + c`$ |
| **From isotherm (site-energy blend)** | DSL, DSLF, DSBET | DSL and DSLF: blend of the two site energies, each weighted by its site's loading at the component's partial pressure $`y_iP`$ in the cell. DSBET: the exact isosteric enthalpy from its own $`q(P,T)`$ by Clausius–Clapeyron, $`\Delta H = RT^2\,(\partial q/\partial T)_P\,/\,[P\,(\partial q/\partial P)_T]`$, which carries the multilayer constants as well |
| **From isotherm (exact isosteric)** | DSL, DSLF | The isotherm's own isosteric heat at $`y_iP`$, in closed form: each site weighted by $`q_{s,k}\theta_k(1-\theta_k)`$, and on a concentration basis $`\Delta U_k - n_kRT`$ per site |

Both isotherm modes take the site loadings at the partial pressure, which matters where a component is
dilute, for example at the leading edge of a front. The exact form is the heat the isotherm implies; the
blend is simpler and matches models that pass $`\Delta U`$ straight to the energy balance (Haghpanah 2013).
Neither counts the other gas's share of the sites in a mixture. Both are correct only if the site energies are
real (calorimetric, or fitted across temperatures); parameters
fitted to loading alone carry no heat information, so prefer a measured value.
A case saved with *From isotherm* and reloaded onto a single-site model is
switched to a mode that model supports.

**Units of $`b_0`$ follow the basis you select**, and the conversion depends on
the exponent $`n`$ of the model:

| Basis | Conversion applied |
|---|---|
| `bar` | none — used as entered |
| `kPa` | $`\times 100^n`$ |
| `concM3` (m³/mol) | $`\div\left(\bar{R}_{m^3}T\right)^n`$ |
| `concL` (L/mol) | $`\div\left(\bar{R}_{L}T\right)^n`$ |

Getting this wrong is the single most common way to produce a plausible-looking
but badly wrong breakthrough curve, because an affinity off by orders of
magnitude still integrates to a smooth curve. The preset citations record which
basis each published parameter set uses.

**Entering published values.** Loadings are in mol/kg, which is mmol/g. Energies
can be shown in J/mol or kJ/mol (the *Energy* dropdown beside the basis; values
are stored in J/mol either way), and the heat of adsorption is negative for
exothermic adsorption: a positive value is refused. Many papers give the affinity
at one temperature rather than $`b_0`$; *Have b at a reference temperature?*
under each component fills $`b_0 = b(T_{ref})\exp(\Delta E/RT_{ref})`$ from it,
using the energy entered beside that affinity ($`\Delta H`$ or $`\Delta U`$, as
labelled), in the basis and units shown.

## Saturation capacity

Used to decide whether IAST can be bypassed:

| Model | $`q_{sat}`$ |
|---|---|
| DSL, DSLF, DSBET | $`q_{s,b}+q_{s,d}`$ |
| Type V | $`q_s+q_{s,H}`$ |
| Quadratic | $`2q_s`$ |
| SSL, Toth, Anti-Langmuir, SSLF, BET, SIPSH | $`q_s`$ |
| Linear | none — unbounded |

When either component's saturation capacity is effectively zero, IAST is
bypassed and the run reduces to single-component behaviour.

## Mixture equilibrium

- **IAST** (Myers & Prausnitz). Works with any of the thirteen models and is
  solved by a vectorised reduced-spreading-pressure iteration. The default for
  every preset except Zeolite 13X and CALF-20. Basic mode offers Langmuir,
  Dual-Site Langmuir, Sips, Dual-Site Sips (DSLF), Toth and Henry on every preset
  and hides the mixing rule; picking Sips, DSLF or Toth switches it to IAST.
- **Extended-Langmuir competitive** mixing, available for SSL and DSL only.
  Non-iterative, and it can differ noticeably from IAST for the weaker-adsorbing
  component, particularly when the two isotherm shapes differ. The Zeolite 13X
  preset uses it, since its DSL constants share one pair of site capacities across
  both gases, and so does CALF-20, following its source paper. At zero partial pressure a component's loading is exactly zero, as in
  IAST.

  For two dual-site components each site competes only with the same-numbered
  site of the other gas:

  ```math
  q_i^{\ast}=\frac{q_{sb,i}\,b_iP_i}{1+b_1P_1+b_2P_2}+\frac{q_{sd,i}\,d_iP_i}{1+d_1P_1+d_2P_2},\qquad P_i=y_iP
  ```

  so the mixture prediction depends on which fitted site is labelled 1, even
  though swapping them leaves each pure isotherm unchanged. A single-site
  component competes on site 1 only. The rule is thermodynamically consistent
  only when competing sites have equal saturation capacities. The exported
  report shows these equations for the run, checks the capacities with their
  values, and gives both loadings and the selectivity at feed.

IAST is bypassed automatically when either component's saturation capacity is
effectively zero.

## Consistency check

Every model's $`\psi`$ must differentiate back to its own $`q`$ — the Gibbs
adsorption isotherm, $`\mathrm{d}\psi/\mathrm{d}P=q/P`$. Because IAST equates
spreading pressures, a $`\psi`$ inconsistent with its $`q`$ silently biases every
mixture loading without any obvious symptom. The engine's built-in self-test
asserts this for all thirteen models at three pressures: the twelve closed-form
models agree to about $`10^{-11}`$, and Toth to $`10^{-6}`$, limited by its
quadrature.
WIKIEOF
echo "    Isotherm-Models.md"

cat > 'Limitations.md' <<'WIKIEOF'
# Limitations

The simulator is built for a clearly defined scope. Please review the points
below before quoting results.

- **Dry basis only.** Water vapour and humidity co-adsorption are not modelled;
  the feed is treated as dry. Support for humid feeds is planned for a future
  version.
- **Binary mixtures.** The model handles exactly two components, the second of
  which also acts as the carrier gas.
- **Single column, single step.** Each run simulates one adsorption or one
  desorption step. Cycle scheduling, pressure equalisation and multi-column
  PSA/TSA sequences are outside the current scope.
- **Radially lumped.** The model is one-dimensional along the bed, with a
  separate wall energy balance; radial profiles are not resolved.
- **Correlation validity ranges.** The film, dispersion and heat-transfer
  correlations hold within the ranges over which they were fitted. Small
  particles at high flow rates can fall outside those ranges; review the
  Computed params tab, including the minimum fluidisation velocity, before
  relying on such a run.
- **Validity of the LDF approximation.** The single linear-driving-force
  coefficient, and the series addition of film, macropore and micropore
  resistances that defines it, are accurate for $`1>\beta>0.5`$ and degrade
  below that range (Ruthven Ch. 8), where $`\beta=1-q^{\ast}/q_s`$ is reported on
  the Computed params tab. Several bundled presets lie below 0.5; Zeolite 13X,
  for example, sits at 0.34. A fitted $`k`$ absorbs this effect, so at low
  $`\beta`$ the breakthrough *time* and capacity are less affected, while the front
  *width* carries the greater uncertainty, because a linear driving force
  represents a self-sharpening front as somewhat too broad.
- **Platforms.** The web version runs in any current browser, including on
  Linux, macOS and ChromeOS. The 2026.09v6 desktop build is for Windows and 64-bit
  Linux (glibc 2.28 or newer); there is no macOS build. 2026.09v6 is
  the last desktop release: later versions move to a hosted API with the web
  interface.
- **No bundled worked examples.** Presets supply isotherm parameters and, for
  some materials, bed and heat-transfer properties; where a source gives none,
  the 13X pellet values of Haghpanah et al. (2013) are used and the preset says
  so. Complete validated scenarios are not included.
- **Validation.** The engine has been compared with the published breakthrough
  data of Ward & Pini (2022), Nguyen et al. (2022, CALF-20), Vysyaraju et al.
  (2024) and Zafanelli et al. (2023); the How to page in the app lists the
  results. The digitised data behind those comparisons are not distributed:
  copyright in the published figures and data has not been cleared, and no
  decision on sharing them has been taken.
- **Intended use.** The simulator is intended for education and exploratory
  analysis. Validate outputs against your own data and apply engineering
  judgement before using them to inform design or decisions. The author accepts
  no liability for results applied beyond that purpose.
WIKIEOF
echo "    Limitations.md"

cat > 'Mass-Transfer.md' <<'WIKIEOF'
# Mass transfer

Mass transfer is described by a linear driving force throughout, with the
overall coefficient assembled from resistances in series (Glueckauf
approximation):

```math
\frac{1}{K}=\underbrace{\frac{R_p}{3k_f}\frac{q^{\ast}}{c}}_{\text{film}}+\underbrace{\frac{R_p^2}{15\varepsilon_p D_p}\frac{q^{\ast}}{c}}_{\text{macropore}}+\underbrace{\frac{r_c^2}{15D_c}}_{\text{micropore}}
```

Five modes are available:

| Mode | Basis |
|---|---|
| **Macropore** | Macropore diffusion alone, with molecular diffusion or, optionally, molecular and Knudsen diffusion in series (Bosanquet equation) using the mean pore radius $`r_{pore}`$ |
| **Film** | External film resistance alone, with $`k_f`$ from Wakao & Funazkri (1978) |
| **Micropore** | Intracrystalline diffusion alone, with $`D_c`$ specified per component |
| **Combined** | Any combination of film, macropore (with optional Knudsen) and micropore resistances, each selected individually |
| **Constant k** | A previously fitted LDF constant entered directly, bypassing all diffusivity estimates. A value is required for both components; *Same k for both components* copies Component 1's |

Basic mode offers Macropore (the preset's estimate) and Constant k; the other
modes are in Advanced.

The crystal radius $`r_c`$ is a property of the adsorbent rather than of the gas,
so a single value applies to both components; only the micropore diffusivity
$`D_c`$ is specified per component.

As in every packed-bed correlation in Ruthven Ch. 7, the Reynolds number in the
Wakao & Funazkri correlation is based on the **superficial** velocity,
$`Re=\rho\,(\varepsilon v_0)\,d_p/\mu`$. The correlation is stated for
$`3<Re<10^4`$; outside that range the film coefficient is an extrapolation.

The molecular diffusivity is estimated for the selected gas pair with the
Fuller–Schettler–Giddings correlation and previewed live in the Mass transfer
step: by default once at the feed temperature and pressure, or as a constant you
enter, or per cell at the local conditions (see [The Model](The-Model#axial-dispersion)).
A **Reality Check** panel (Advanced, Heat transfer step) compares your $`h_{in}`$, $`h_{out}`$ and $`k_z`$ with
three published correlations (Leva & Grummer 1948; Yagi & Kunii 1957; Sieder &
Tate 1936), providing an independent check on fitted heat-transfer
coefficients.
WIKIEOF
echo "    Mass-Transfer.md"

cat > 'Privacy-and-Security.md' <<'WIKIEOF'
# Privacy and security

Both versions do all their work on your computer. There are no accounts,
analytics or tracking, and no information about you or your simulations leaves
your machine.

## The web version

The [web version](https://mk-learning-python07.github.io/dynamic-column-breakthrough/) is a set of static files served by GitHub
Pages over HTTPS. Opening it downloads those files, so GitHub sees your IP
address, as with any website, and keeps it under its own privacy policy. Those file requests, all to GitHub Pages,
are the only requests the page makes. After that every calculation runs inside the
browser tab: there is no server behind the page, so your inputs, data files and
results have nowhere to be sent. Saved files are downloads to your computer; the
case library, theme and unit choices are kept in your browser's local storage; the list of
this session's runs is in the tab's session storage and is erased when the tab closes.
The page runs in the browser's sandbox: it reads only the files you pick, and it
has no update check.

## The desktop app

The desktop app runs a local backend bound exclusively to `127.0.0.1`, so it
cannot be reached from your network or the internet.

### The single optional network request

If, and only if, you enable update checks, the application asks
`api.github.com` once a week for the latest published version number, so that it
can tell you when a new release is available. The request carries no
identifier, account, usage data or simulation content. As with any web request,
GitHub can see the originating IP address; that record is held by GitHub, and
neither the application nor its author receives it. Update checks are off until
you opt in, your choice is remembered, and it can be changed at any time under
**Credits** (footer, or the **Case** menu).

**The application never downloads or executes code on its own.** When a new
version is available it shows a link, and the decision is yours. Software that
can silently replace its own executable is an attractive route for malware if a
publisher is ever compromised; this application cannot do so, even if the
release page itself were taken over.

Further detail is given in
[PRIVACY.md](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/blob/main/PRIVACY.md)
and
[SECURITY.md](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/blob/main/SECURITY.md);
the latter also covers Host-header validation against DNS rebinding, the
security headers set on every response, input range checking, and the escaping
of release notes.

## Source code

The complete source is published in the
[repository](https://github.com/Mk-learning-python07/dynamic-column-breakthrough)
under the MIT License: the Python and C engines, the web version, the interface,
the tests and the build scripts. The following can also be checked without
reading any code:

- **SHA-256 fingerprints** confirm that the file you received is exactly the
  file that was published.
- **`requirements-lock.txt`** records the
  exact library versions the Windows build was produced from.
- **Network behaviour** can be confirmed with any network monitor: the desktop
  app makes no connections at all unless update checks are enabled, and a single
  weekly request to `api.github.com` if they are.
WIKIEOF
echo "    Privacy-and-Security.md"

cat > 'References.md' <<'WIKIEOF'
# References

## How to cite

> Anand, M. (2026). *Dynamic Column Breakthrough Simulator* (Version 2026.09v6)
> [Computer software]. https://github.com/Mk-learning-python07/dynamic-column-breakthrough

Please also cite the underlying sources for whichever preset and theory your
result depends on — they are listed below, and the preset and model sources a run
used are repeated in its exported report.

## Sources

<!-- REFS:BEGIN -->
Every entry follows APA 7th edition. "Accessed" is the date the entry was last checked against the publisher.

### Theory

| Reference | Used for | Accessed |
|---|---|---|
| Ruthven, D. M. (1984). *Principles of adsorption and adsorption processes*. Wiley. | Column mass/energy/momentum balances; all 'Ruthven Eq.' numbers; default axial dispersion D_L = 0.7D_m + 0.5v_0d_p (Eq 7.6) and Eqs 7.8/7.10; Knudsen + Bosanquet; LDF validity 1>β>0.5; equilibrium breakthrough time t_bt (Eq 8.13); automatic run length: desorption characteristic speed at y1 = 0.01 % y_feed (Eq 8.10) | 2026-09-22 |
| Wilkins, N. S., Rajendran, A., & Farooq, S. (2021). Dynamic column breakthrough experiments for measurement of adsorption equilibrium and kinetics. *Adsorption, 27*(3), 397–422. https://doi.org/10.1007/s10450-020-00269-6 | DCB framing; compilation of the thermal Reality Check correlations (Eqs 25–28) | 2026-09-22 |
| Wilkins, N. S., Sawada, J. A., & Rajendran, A. (2022). Quantitative microscale dynamic column breakthrough apparatus for measurement of unary and binary adsorption equilibria on milligram quantities of adsorbents. *Industrial & Engineering Chemistry Research, 61*(20), 7032–7051. https://doi.org/10.1021/acs.iecr.2c00115 | Measured q* mass balance in Experimental validation | 2026-09-22 |

### Correlations and mixture equilibrium

| Reference | Used for | Accessed |
|---|---|---|
| Myers, A. L., & Prausnitz, J. M. (1965). Thermodynamics of mixed-gas adsorption. *AIChE Journal, 11*(1), 121–127. https://doi.org/10.1002/aic.690110125 | IAST mixture equilibrium | 2026-09-22 |
| Glueckauf, E., & Coates, J. I. (1947). Theory of chromatography. Part IV. The influence of incomplete equilibrium on the front boundary of chromatograms and on the effectiveness of separation. *Journal of the Chemical Society*, 1315–1321. https://doi.org/10.1039/jr9470001315 | Linear driving force (LDF) rate law | 2026-09-23 |
| Glueckauf, E. (1955). Theory of chromatography. Part 10: Formulae for diffusion into spheres and their application to chromatography. *Transactions of the Faraday Society, 51*, 1540–1551. https://doi.org/10.1039/TF9555101540 | LDF coefficient 15D/R² for spherical particles | 2026-09-22 |
| Wakao, N., & Funazkri, T. (1978). Effect of fluid dispersion coefficients on particle-to-fluid mass transfer coefficients in packed beds: Correlation of Sherwood numbers. *Chemical Engineering Science, 33*(10), 1375–1384. https://doi.org/10.1016/0009-2509(78)85120-3 | Film coefficient Sh = 2 + 1.1 Sc^1/3 Re^0.6; Wakao axial dispersion option γ1 = 20/ε (Ruthven Eq 7.11) | 2026-09-22 |
| Edwards, M. F., & Richardson, J. F. (1968). Gas dispersion in packed beds. *Chemical Engineering Science, 23*(2), 109–123. https://doi.org/10.1016/0009-2509(68)87056-3 | Edwards–Richardson dispersion option (Ruthven Eq 7.9) | 2026-09-22 |
| Wicke, E. (1973). Bedeutung der molekularen Diffusion für chromatographische Verfahren [Significance of molecular diffusion for chromatographic processes]. *Berichte der Bunsengesellschaft für physikalische Chemie, 77*(3), 160–171. https://doi.org/10.1002/bbpc.19730770305 | Wicke axial dispersion option, γ1 = 0.45 + 0.55ε (Ruthven Eq 7.8) | 2026-09-23 |
| Fuller, E. N., Schettler, P. D., & Giddings, J. C. (1966). A new method for prediction of binary gas-phase diffusion coefficients. *Industrial & Engineering Chemistry, 58*(5), 18–27. https://doi.org/10.1021/ie50677a007 | Molecular diffusivity D_m | 2026-09-22 |
| Ergun, S. (1952). Fluid flow through packed columns. *Chemical Engineering Progress, 48*(2), 89–94. | Pressure drop (momentum balance) | 2026-09-22 |
| Wen, C. Y., & Yu, Y. H. (1966). A generalized method for predicting the minimum fluidization velocity. *AIChE Journal, 12*(3), 610–612. https://doi.org/10.1002/aic.690120343 | u_mf and fluidization margin (Computed params) | 2026-09-22 |
| Leva, M., & Grummer, M. (1948). Heat transfer to gases through packed tubes: Effect of particle characteristics. *Industrial & Engineering Chemistry, 40*(3), 415–419. https://doi.org/10.1021/ie50459a012 | h_in in thermal Reality Check (Eq 27) | — |
| Yagi, S., & Kunii, D. (1957). Studies on effective thermal conductivities in packed beds. *AIChE Journal, 3*(3), 373–381. https://doi.org/10.1002/aic.690030317 | k_z in thermal Reality Check (Eq 28) | 2026-09-22 |
| Sieder, E. N., & Tate, G. E. (1936). Heat transfer and pressure drop of liquids in tubes. *Industrial & Engineering Chemistry, 28*(12), 1429–1435. https://doi.org/10.1021/ie50324a027 | External wall coefficient h_out = 0.027 Re^0.8 Pr^1/3 in the thermal Reality Check (Eq 26) | 2026-09-22 |

### Physical property data

| Reference | Used for | Accessed |
|---|---|---|
| Linstrom, P. J., & Mallard, W. G. (Eds.). (n.d.). *NIST Chemistry WebBook, NIST Standard Reference Database Number 69*. National Institute of Standards and Technology. Retrieved September 23, 2026, from https://doi.org/10.18434/T4D303 | Shomate coefficients for the gas heat capacity C_p,gas (Check vs NIST) | 2026-09-23 |

### Materials and isotherms

| Reference | Used for | Accessed |
|---|---|---|
| Haghpanah, R., Majumder, A., Nilam, R., Rajendran, A., Farooq, S., Karimi, I. A., & Amanullah, M. (2013). Multiobjective optimization of a four-step adsorption process for postcombustion CO₂ capture via finite volume simulation. *Industrial & Engineering Chemistry Research, 52*(11), 4249–4265. https://doi.org/10.1021/ie302658y | Zeolite 13X preset: bed/particle properties (Table 3), also the defaults for any value a preset's source does not give; velocity inlet boundary (Table 2, the 'Velocity' inlet option); 13X adiabatic validation case | 2026-09-22 |
| Wilkins, N. S., & Rajendran, A. (2019). Measurement of competitive CO₂ and N₂ adsorption on Zeolite 13X for post-combustion CO₂ capture. *Adsorption, 25*(2), 115–133. https://doi.org/10.1007/s10450-018-00004-2 | Zeolite 13X preset: CO₂/N₂ DSL isotherms | 2026-09-22 |
| Wilkins, N. S., McKinnon, D. M., Nguyen, T. T. T., Pai, K. N., Chachra, G., Song, P., Lotfollahzade Moghaddam, A., Toy, R., & Rezaei, S. (2025). An explicit dual-site BET isotherm model for the prediction of nonideal competitive and cooperative adsorption equilibrium. *Industrial & Engineering Chemistry Research, 64*(51), 24808–[end page]. https://doi.org/10.1021/acs.iecr.5c02627 | DSBET isotherm model | 2026-09-22 |
| Dantas, T. L. P., Luna, F. M. T., Silva, I. J., Jr., Torres, A. E. B., de Azevedo, D. C. S., Rodrigues, A. E., & Moreira, R. F. P. M. (2011). Carbon dioxide–nitrogen separation through adsorption on activated carbon in a fixed bed. *Chemical Engineering Journal, 169*(1–3), 11–19. https://doi.org/10.1016/j.cej.2010.08.026 | Activated Carbon preset: Toth isotherms + bed properties (Tables 1, 8); k_z, h_in, h_out not given, 13X defaults used | 2026-09-22 |
| Rajagopalan, A. K., Avila, A. M., & Rajendran, A. (2016). Do adsorbent screening metrics predict process performance? A process optimisation based study for post-combustion capture of CO₂. *International Journal of Greenhouse Gas Control, 46*, 76–85. https://doi.org/10.1016/j.ijggc.2015.12.033 | Mg-MOF-74 and UTSA-16 presets: isotherm parameters only; bed, particle and heat-transfer values are 13X defaults | 2026-09-22 |
| Nguyen, T. T. T., Lin, J.-B., Shimizu, G. K. H., & Rajendran, A. (2022). Separation of CO₂ and N₂ on a hydrophobic metal organic framework CALF-20. *Chemical Engineering Journal, 442*(Part 1), Article 136263. https://doi.org/10.1016/j.cej.2022.136263 | CALF-20 (pellet) preset: isotherms and properties (Table 2) | 2026-09-22 |

### Numerics

| Reference | Used for | Accessed |
|---|---|---|
| Hindmarsh, A. C., Brown, P. N., Grant, K. E., Lee, S. L., Serban, R., Shumaker, D. E., & Woodward, C. S. (2005). SUNDIALS: Suite of nonlinear and differential/algebraic equation solvers. *ACM Transactions on Mathematical Software, 31*(3), 363–396. https://doi.org/10.1145/1089014.1089020 | SUNDIALS CVODE (the integrator of both engines); stability-limit detection on the C engine; stall restart with a capped BDF order on both | 2026-09-22 |
| Gardner, D. J., Reynolds, D. R., Woodward, C. S., & Balos, C. J. (2022). Enabling new flexibility in the SUNDIALS suite of nonlinear and differential/algebraic equation solvers. *ACM Transactions on Mathematical Software, 48*(3), Article 31. https://doi.org/10.1145/3539801 | SUNDIALS CVODE (current release) | 2026-09-22 |
| Demmel, J. W., Gilbert, J. R., & Li, X. S. (1999). An asynchronous parallel supernodal algorithm for sparse Gaussian elimination. *SIAM Journal on Matrix Analysis and Applications, 20*(4), 915–952. https://doi.org/10.1137/S0895479897317685 | SuperLU_MT sparse linear solver inside CVODE (Python engine) | 2026-09-22 |
| Randall, C. R. (2024). *scikit-SUNDAE: Python bindings to SUNDIALS differential algebraic equation solvers* [Computer software] (SWR-24-137). https://github.com/NatLabRockies/scikit-sundae https://pypi.org/project/scikit-sundae/ | Python bindings to CVODE | 2026-09-22 |
| Virtanen, P., Gommers, R., Oliphant, T. E., Haberland, M., Reddy, T., Cournapeau, D., Burovski, E., Peterson, P., Weckesser, W., Bright, J., van der Walt, S. J., Brett, M., Wilson, J., Millman, K. J., Mayorov, N., Nelson, A. R. J., Jones, E., Kern, R., Larson, E., . . . van Mulbregt, P. (2020). SciPy 1.0: Fundamental algorithms for scientific computing in Python. *Nature Methods, 17*(3), 261–272. https://doi.org/10.1038/s41592-019-0686-2 | Fallback integrators (solve_ivp LSODA/BDF), root finding | 2026-09-22 |
| Harris, C. R., Millman, K. J., van der Walt, S. J., Gommers, R., Virtanen, P., Cournapeau, D., Wieser, E., Taylor, J., Berg, S., Smith, N. J., Kern, R., Picus, M., Hoyer, S., van Kerkwijk, M. H., Brett, M., Haldane, A., Fernández del Río, J., Wiebe, M., Peterson, P., . . . Oliphant, T. E. (2020). Array programming with NumPy. *Nature, 585*(7825), 357–362. https://doi.org/10.1038/s41586-020-2649-2 | Array computation throughout the engine | 2026-09-22 |

### Fallback integrators (Python engine)

| Reference | Used for | Accessed |
|---|---|---|
| Petzold, L. (1983). Automatic selection of methods for solving stiff and nonstiff systems of ordinary differential equations. *SIAM Journal on Scientific and Statistical Computing, 4*(1), 136–148. https://doi.org/10.1137/0904010 | Adams/BDF switching in LSODA | 2026-09-22 |
| Hindmarsh, A. C. (1983). ODEPACK, a systematized collection of ODE solvers. In R. S. Stepleman et al. (Eds.), *Scientific computing* (IMACS Transactions on Scientific Computation, Vol. 1, pp. 55–64). North-Holland. | ODEPACK, source of LSODA | 2026-09-22 |
| Byrne, G. D., & Hindmarsh, A. C. (1975). A polyalgorithm for the numerical solution of ordinary differential equations. *ACM Transactions on Mathematical Software, 1*(1), 71–96. https://doi.org/10.1145/355626.355636 | Variable-order multistep basis of LSODA; cited for BDF fallback | 2026-09-22 |
| Shampine, L. F., & Reichelt, M. W. (1997). The MATLAB ODE suite. *SIAM Journal on Scientific Computing, 18*(1), 1–22. https://doi.org/10.1137/S1064827594276424 | Variable-order BDF formulation of SciPy BDF | 2026-09-22 |
<!-- REFS:END -->

---

Developed by **Muthukrishnan Anand**, with the assistance of Claude (Anthropic).

Bug reports and questions: please open an
[issue](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/issues).
WIKIEOF
echo "    References.md"

cat > 'The-Model.md' <<'WIKIEOF'
# The model

The balances follow Ruthven (1984), and the equation numbers cited on this page
(Ruthven Eq. 7.11 and so on) refer to that book; the dynamic-column-breakthrough framing
follows Wilkins, Rajendran & Farooq (2021). The equations below are what the
solver integrates, in dimensionless form, with

```math
Z = z/L, \quad \tau = t\,v_0/L, \quad P \equiv P/P_0, \quad T \equiv T/T_0, \quad v \equiv v/v_0, \quad x_i = q_i/q_{s,0}
```

## Governing equations

**Component 1, gas phase**

```math
\frac{\partial y_1}{\partial\tau}=\frac{T}{Pe_a P}\frac{\partial}{\partial Z}\left(\frac{P}{T}\frac{\partial y_1}{\partial Z}\right)-\frac{T}{P}\frac{\partial}{\partial Z}\left(\frac{y_1 P v}{T}\right)-\psi\frac{T}{P}\frac{\partial x_1}{\partial\tau}-\frac{y_1}{P}\frac{\partial P}{\partial\tau}+\frac{y_1}{T}\frac{\partial T}{\partial\tau}
```

**Overall mass (total pressure)**

```math
\mathcal{R}_P=-T\frac{\partial}{\partial Z}\left(\frac{Pv}{T}\right)-\psi T\left(\frac{\partial x_1}{\partial\tau}+\frac{\partial x_2}{\partial\tau}\right)
```

**Column energy**

```math
\mathcal{R}_T=\omega_1\frac{\partial^2 T}{\partial Z^2}-\omega_2\frac{\partial (Pv)}{\partial Z}-\omega_3 T\left(\frac{\partial x_1}{\partial\tau}+\frac{\partial x_2}{\partial\tau}\right)+\sigma_1\frac{\partial x_1}{\partial\tau}+\sigma_2\frac{\partial x_2}{\partial\tau}-\omega_4\left(T-T_w\right)
```

**Pressure–temperature decoupling.** The two balances above share the same
time derivatives, so they are solved simultaneously at each step:

```math
\frac{\partial P}{\partial\tau}=\frac{\mathcal{R}_P+(P/T)\mathcal{R}_T}{1+P\omega_2/T},\qquad \frac{\partial T}{\partial\tau}=\frac{\mathcal{R}_T-\omega_2\mathcal{R}_P}{1+P\omega_2/T}
```

**Wall energy**

```math
\frac{\partial T_w}{\partial\tau}=\pi_1\frac{\partial^2 T_w}{\partial Z^2}+\pi_2\left(T-T_w\right)-\pi_3\left(T_w-T_{amb}\right)
```

**Thermal modes.** The equations above are the **non-isothermal** mode (bed,
wall and ambient), the default in Advanced. Three other modes change only the
heat terms:

| Mode | What changes |
|---|---|
| Insulated column | The wall stores heat and exchanges it with the bed, but loses none to the ambient ($`\pi_3=0`$, wall ends closed) |
| Ideal adiabatic | No heat leaves the bed ($`\omega_4=0`$) and the wall is not modelled: the textbook adiabatic limit, with the hottest bed and the earliest breakthrough |
| Isothermal | The bed is held at $`T_{feed}`$ ($`\partial T/\partial\tau=\partial T_w/\partial\tau=0`$); the heat of adsorption does not act. Basic starts in this mode, which needs no heat-transfer data |

Energy closes to 0.02–0.04 % in all four modes.

**Mass transfer (linear driving force)**

```math
\frac{\partial x_i}{\partial\tau}=K_i\frac{L}{v_0}\left(x_i^{\ast}-x_i\right)
```

**Momentum (Ergun)**

```math
A\,v+B\,v\left|v\right|=-\frac{\partial P}{\partial Z}
```

## Dimensionless groups

Every group is formed from the run's own inputs and reported per run in the
**Computed params** tab. $`\Lambda`$ is the shared volumetric heat capacity of the
column energy balance:

```math
\Lambda=\rho_s C_{p,s}+\rho_s C_{p,ads}\,q_{s,0}\left(x_1+x_2\right)
```

| Group | Definition | Meaning |
|---|---|---|
| $`\psi`$ | $`\dfrac{R T_0\rho_s q_{s,0}}{P_0}\dfrac{1-\varepsilon}{\varepsilon}`$ | Adsorbed-phase coupling: converts solid uptake into the equivalent gas-phase mole change |
| $`Pe_a`$ | $`\dfrac{v_0 L}{D_L}`$, $`D_L=\gamma_1 D_m+\tfrac{1}{2}d_p v_0`$ | Axial mass Péclet number; strength of the dispersion term, evaluated per cell. $`\gamma_1`$ depends on the selected correlation — see below |
| $`Pe_h`$ | $`\dfrac{\varepsilon v_0 L\,\rho_g C_{p,gas}}{k_z}`$, $`\rho_g=\dfrac{P}{RT}`$ | Axial thermal Péclet number, evaluated at the local pressure and temperature; used in the inlet half-cell temperature boundary condition |
| $`\omega_1`$ | $`\dfrac{k_z}{(1-\varepsilon)v_0 L\,\Lambda}`$ | Axial conduction through the bed |
| $`\omega_2`$ | $`\dfrac{C_{p,gas}P_0}{R T_0}\dfrac{\varepsilon}{1-\varepsilon}\dfrac{1}{\Lambda}`$ | Compression and convective enthalpy carried by the flowing gas |
| $`\omega_3`$ | $`\dfrac{C_{p,ads}q_{s,0}\rho_s}{\Lambda}`$ | Sensible heat of the adsorbed phase as loading changes |
| $`\omega_4`$ | $`\dfrac{2h_{in}L}{r_{in}v_0(1-\varepsilon)\Lambda}`$ | Bed-to-wall heat transfer |
| $`\sigma_i`$ | $`-\dfrac{\Delta H_i\,q_{s,0}\rho_s}{T_0\,\Lambda}`$ | Heat of adsorption of component $`i`$; negative $`\Delta H_i`$ gives an exotherm on adsorption |
| $`\pi_1`$ | $`\dfrac{k_w}{\rho_w C_{p,w}v_0 L}`$ | Axial conduction along the wall |
| $`\pi_2`$ | $`\dfrac{2r_{in}h_{in}L}{(r_{out}^2-r_{in}^2)\rho_w C_{p,w}v_0}`$ | Bed-to-wall transfer as seen by the wall |
| $`\pi_3`$ | $`\dfrac{2r_{out}h_{out}L}{(r_{out}^2-r_{in}^2)\rho_w C_{p,w}v_0}`$ | Wall-to-ambient loss; with $`\pi_2`$ this sets the thermal time constant |

Gas heat capacities use Shomate polynomials per species. **All heat capacities
are on a molar basis** ($`C_{p,gas}`$, $`C_{p,ads}`$ in J/mol·K). A mass-basis value
entered in these fields gives a wrong thermal response.

## Axial dispersion

Every available correlation has the same form,
$`D_L=\gamma_1 D_m+\tfrac{1}{2}d_p v_0`$, and differs only in $`\gamma_1`$. The
correlations are listed in the **Mass transfer** step, each evaluated at the
current operating point, and selected by clicking one (Basic shows the basic
correlation and Custom).

| Correlation | $`\gamma_1`$ | When it applies |
|---|---|---|
| **Basic correlation, Ruthven Eq. 7.6** *(default)* | $`0.70`$ | $`D_L=0.7D_m+0.5\,v_0d_p`$, the book's basic correlation; a lower bound for a porous, strongly adsorbing system |
| Wakao, Ruthven Eq. 7.11 | $`20/\varepsilon`$ | Porous particle carrying a strongly favourable isotherm. Ruthven is explicit that dispersion here is far larger than the nonporous correlations give |
| Edwards–Richardson, Ruthven Eq. 7.9 | $`D_L=0.73D_m+\dfrac{0.5\,v_0d_p}{1+9.49\,D_m/(v_0d_p)}`$ | Intermediate $`Re_p`$, where Ruthven Eq. 7.6 under-predicts dispersion. Corrected in 2026.09v6: the earlier form tended to $`0.58\,v_0d_p`$ instead of $`0.73D_m`$ at low velocity |
| Wicke, Ruthven Eq. 7.8 | $`0.45+0.55\varepsilon`$ | Voidage-corrected form of Ruthven Eq. 7.6 |
| Custom $`D_L`$ | — | Your own value in m²/s, e.g. fitted to a tracer pulse, held constant along the bed; prefilled with the selected correlation's value |

Ruthven's basic correlation is the default. Wakao (Ruthven Eq. 7.11) is derived
for a porous particle with a strongly favourable isotherm in laminar flow, the
regime the bundled presets are in; at typical conditions it gives $`D_L`$ about
2.6 times Ruthven Eq. 7.6, so the front is correspondingly broader. Select it
deliberately, on a case you are prepared to re-fit.

**Cases saved before `2026.09v3` carry no dispersion selection and load with the
default, Ruthven Eq. 7.6** — the only correlation available then — so an old case
reproduces its original numbers. The Logs tab records it.

**Molecular diffusivity $`D_m`$.** Three modes: **Fuller at feed** (the
Fuller–Schettler–Giddings value once at the feed temperature and pressure, held
along the bed; the default since 2026.09v6), **constant** (your own value, for
example a paper's), and **Fuller local** (re-evaluated in every cell at the local
temperature and pressure, the method before 2026.09v6). Cases saved before
2026.09v6 load as Fuller local and reproduce their numbers.

One caveat the book attaches to the eddy term rather than to $`\gamma_1`$: by
Ruthven Eq. 7.10, below $`R_p<0.15`$ cm the limiting Péclet number is particle-size
dependent rather than 2.0, so $`\gamma_2=0.5`$ is itself outside its stated range
for millimetre pellets.

## Momentum balance

Ergun by default — viscous (Blake–Kozeny) plus inertial (Burke–Plummer). The
inertial term can be switched off to give pure Darcy, $`v = -A^{-1}\partial P/\partial Z`$.

The column outlet is held at $`P_{feed}`$, so the inlet pressure sits above it by
the bed pressure drop, reported in Computed params. When that drop is very
small — below about $`10^{-6}`$ of the pressure between neighbouring grid
cells — the velocities become too small for the solver to resolve and a run can
stall; the app warns before the run and names the inputs that raise it.

**Inlet boundary** (Advanced, Feed card, *Inlet holds*). **Velocity** (the
default, Haghpanah et al. 2013, Table 2) fixes $`v=v_0`$ at the inlet face, so the
bed takes in slightly more than $`Q_{feed}`$, by about the pressure-drop fraction.
**Molar flow** fixes the face's molar flow to the feed's, as a mass-flow
controller does: $`v=v_F(P_F/T_F)\,T/P`$, solved by four fixed-point passes. Both
use the same face in the solver and in the reported inflow.

**Ergun is the default.** Darcy is appropriate where $`Re_p`$ (Computed params)
is small; when you use it, compare against Ergun before trusting the result.
Where the inertial term is negligible the two agree closely; a significant
difference shows that the inertial term matters for your case.

## Numerics

- **Discretisation:** finite volume, $`N`$ cells, WENO reconstruction at cell faces,
  upwinded by the sign of the local face velocity. Where $`v_{j+1/2}\ge0`$ the
  face value is $`W(u_{j-1},u_j,u_{j+1})`$ as usual; where the flow reverses it is
  the mirrored $`W(u_{j+2},u_{j+1},u_j)`$. Some runs briefly reverse the flow near
  the start, and direction-aware upwinding keeps such runs fast and stable.
  Where the flow never reverses, the result is identical to forward-only WENO.
- **System:** $`6N`$ coupled ODEs.
- **Integrator:** SUNDIALS CVODE (implicit BDF, variable order up to 5), in a
  compiled C engine with a banded LU linear solver (cells ordered so the
  Jacobian is banded, half-bandwidth 17) and stability-limit detection, which
  lowers the order where a grid-scale oscillation would otherwise build up. If
  a run advances less than 0.1 % of its length in 5000 steps, CVODE is
  restarted from the current state with the order capped at 4; the time is
  reported in the log. The Python engine has the same safeguard: a run that
  advances less than 0.1 % in 20 000 right-hand-side calls is re-run from the
  start with the order capped at 3, then 2, before its fallbacks are tried. The same engine runs in the desktop app and, compiled to
  WebAssembly, in the browser.
- **Python engine:** the earlier implementation of the same equations (CVODE
  through `scikit-sundae` with SuperLU_MT, and SciPy LSODA then BDF as
  fallbacks) remains in the desktop app, selected with `BT_ENGINE=py`. The two
  engines agree to the solver's own run-to-run scatter, and both pass the same
  self-test.
- **Negative mole fractions in trial steps:** the solver's Newton iterations can
  try a slightly negative $`y_1`$ just ahead of a front. The equilibrium loading
  is continued smoothly there (point reflection, $`q(-a)=2q(0)-q(a)`$ for
  $`a<10^{-5}`$, then linear) instead of being clipped, which would leave a kink
  the Newton iteration cannot converge through. Reported values of $`y_1`$
  between $`-10^{-5}`$ and 0 are set to 0; anything lower is reported as computed
  and flagged.
- **Limits:** $`N_{grid} \in [5, 100]`$, $`t_{run} \in [1, 10^6]`$ s, 900 s
  wall-clock time and 200 MB of recorded solution per solve; the desktop app
  runs two solves at once.

The finite-volume scheme is conservative: what leaves one cell enters the next,
so moles are conserved at any cell count, and the mole-conservation check
measures the time integration rather than the discretisation. The default is
$`N=40`$ (30 before 2026.09v6). It is not grid-converged for the front shape: on
the default column $`t_{5\%}`$ moves by under 2 % between 30 and 100 cells
(numerical dispersion makes a coarse grid early). Use a finer grid when fitting
to measurements.

On a coarse grid the outlet flow also shows a small periodic ripple before
breakthrough, with a period equal to the time the front takes to cross one cell:
each cell takes up most of its adsorbate, and releases its heat, as the front
passes through it. On the default case the ripple is about 0.9 % of the flow at
$`N=30`$, 0.3 % at $`N=60`$ and 0.05 % at $`N=100`$, and it is the same size with
the bed held isothermal, so it is not a thermal effect; solver tolerance has no
effect on it. It is largest on steep isotherms (13X, CALF-20), whose fronts are
sharpest, and it does not affect the mass balance. Skarstrom, another
finite-volume code, shows the same ripple at 30 cells.

## How results are checked

The engine includes a built-in self-test of 170 checks covering isotherm
limiting behaviour, IAST consistency, heat-of-adsorption signs, dimensionless
group formation, and mass and energy closure; all pass, on both engines, for
every published build.

In addition, every run reports two checks. The bed inventory behind both is
integrated by the trapezoid rule over the inlet face, the cell centres and the
outlet face with their true values (Haghpanah et al. 2013, Eqs 43–46); before
2026.09v6 the report placed the cell centres one cell too wide apart, and showed
a CO₂ error of about 1 % for a solution that conserves mass to about 0.001 %. The loading the bed accumulated is set
against the mixture equilibrium loading the isotherm gives at feed conditions,
and, separately, the integrated inlet-minus-outlet flow is set against the
change in bed inventory, per component. A discretisation or integration error
would have to shift both by the same amount to go unnoticed. These are
consistency checks on the numerics; they do not establish that the model is
appropriate for your system.

The default Zeolite 13X case uses the isotherm parameters measured by Wilkins &
Rajendran (2019). The engine has been compared with the published breakthrough
data of Ward & Pini (2022), Nguyen et al. (2022), Vysyaraju et al. (2024) and
Zafanelli et al. (2023), and with the published simulation of Haghpanah et al.
(2013); the How to page in the app gives the agreement. The digitised data are
not distributed (see [Limitations](Limitations)). To compare a run against your
own measurement, load the data through **Experimental validation**; the app
reports RMSE, MAE and R².
WIKIEOF
echo "    The-Model.md"

cat > 'Troubleshooting.md' <<'WIKIEOF'
# Troubleshooting

## Web version

**The page does not load, or stays blank.**
Use a current Chrome, Edge, Firefox or Safari (2023 or later): the engine needs
WebAssembly and module workers. Content blockers that block scripts on
`github.io` stop it too. If a previous version is cached, reload with
**Ctrl + Shift + R** (**Cmd + Shift + R** on a Mac).

**I saved the HTML page and opened the file, and nothing runs.**
Browsers do not start the engine from a file opened from disk. Use the
[web address](https://mk-learning-python07.github.io/dynamic-column-breakthrough/), or the desktop app for offline use.

**My case library is empty.**
The library lives in the browser's own storage, per browser and per computer,
and clearing browsing data removes it. The `.json` files you saved with
**Save case** are unaffected: load them with **Load case**.

**A run is slower than expected.**
The web engine runs at nearly desktop speed, but a laptop on battery saver, or
a browser tab in the background, can be throttled. Keep the tab in front while
it runs. **Stop** ends a run at once.


## Windows

**"Windows protected your PC" on first run.**
This is expected: the build is not code-signed, as a signing certificate is a
recurring cost not yet justified for a free tool. Click **More info → Run
anyway**. Signing establishes who published a file, not that the file is safe;
the published SHA-256 fingerprint provides the same integrity guarantee, so
please verify that instead.

**Antivirus flags the download.**
This can happen. PyInstaller single-file executables unpack themselves at
runtime, which structurally resembles a packed dropper, and a newly published
file has no reputation yet. UPX compression is disabled and full version
information is embedded to minimise this. Verify the SHA-256, then report the
detection to your vendor as a false positive; it also helps to mention in an
issue which scanner flagged it.

**The icon looks generic in Explorer.**
This is the Windows icon cache rather than the build; the icon is embedded at
seven sizes. Run
`ie4uinit.exe -show`, or copy the file to a new name to confirm. A fresh
download never shows this.

## Desktop app

**"This app is open in N tabs."**
Information, not a fault. Opening the address again by hand gives you another
view of the same server: the tabs keep their own inputs and results, but they
share one solve queue, and closing every one of them shuts the application down
after about 20 seconds. A tab left in the background keeps the application
alive: browsers throttle hidden tabs to about one timer a minute, and the server
waits 15 minutes (`BT_CLIENT_TIMEOUT`, seconds) before treating a silent tab as
gone. Launching the executable a second time does not start a second copy; it
opens a tab against the running one.

**"The application backend has stopped - restart it and reload this tab".**
The page is still open but the process behind it is not running, so the run was
never sent. Your inputs are still on screen: save the case, start the
Breakthrough Simulator again, and reload the tab.

**The browser opens but the page is unstyled black text.**
The bundled assets did not unpack. Re-download and verify the checksum.

**It will not start at all.**
Read the log. It is written to `logs/app.log`:

| Build | Log location |
|---|---|
| Windows | next to the `.exe`, falling back to `%LOCALAPPDATA%\BreakthroughSimulator\logs` |

The first line of every run records the exact environment — Python, NumPy,
SciPy, scikit-sundae, BLAS, the thread limits and the engine (`engine=C`) — and
each solve appends its CVODE statistics. Include those lines when reporting a problem. The same text is
visible in the app under **Advanced Logs**.

**"N solves are already running or queued (limit 6)."**
Expected, and a guard rather than a fault. The app runs **2 solves at once**
and lets **4 more wait**; anything beyond that is refused immediately instead
of queueing without limit. A request that waits more than 15 minutes for a
slot is also given up on. Close a tab you are not using, or wait for a run to
finish. Each browser tab can start its own solve, so the quickest way to reach
the limit is to leave several tabs open and press Run in each.

**"Component 1 uses the TOTH isotherm, which the Competitive (extended
Langmuir) mode cannot solve."**
Competitive mode is an extended-Langmuir mixture rule, so it is defined only for
the SSL and DSL isotherms. Everything else — Toth, Sips, BET, Freundlich and the
rest — needs **IAST**, which computes the mixture from the pure-component
isotherms without assuming a Langmuir form. Presets carrying such a model
(Activated Carbon is Toth/Toth) switch the app to IAST for you and say so; if you
change the model by hand the pre-flight check refuses the run and names the two
ways out.

**A run took many minutes or stopped early.**
Solver robustness was improved in `2026.09v5` (a compiled engine, 7–31× faster)
and again in `2026.09v6` (stall detection on the Python engine); please update to
the latest release.

**"Low pressure drop" or "Very low pressure drop".**
The pressure drop between neighbouring grid cells is below what the solver can
resolve (about $`10^{-6}`$ of the pressure), so the gas velocities become
numerical noise and the solver can stall. *Low* means the run may be slow;
*very low* (below $`10^{-7}`$) means it is likely to stall or fail. Raise the
pressure drop: a higher feed flow, smaller particles or a longer column. A
higher feed pressure does not help, because it lowers the relative drop. The
bed pressure drop at feed is listed in **Computed params** for every run.

**"Mass balance check not meaningful for this run".**
The bed took up so little of what flowed through it that the closure error,
relative to that small uptake, reads several percent although the absolute
residual is within the accuracy of integrating the flows. The run is fine; a
longer run, or a feed the bed retains more strongly, gives a meaningful check.

**"y1 went to … (below −1e-05)".**
The computed outlet mole fraction went measurably negative somewhere. Values
between −0.00001 and 0 are rounding and are reported as 0; this message means
the solution was further off than that, so treat the run with suspicion and
try a finer grid or check the inputs.

**The breakthrough is a vertical line against the left-hand axis.**
The run is correct; the simulated time window is long compared with the front.
Charts open on **Front**, which shows the run up to just after the outlet
settles; **Full run** shows all of it. With **Automatic run length** (always on in
Basic, a box in Advanced) the run continues until the outlet is within 0.01 % of
the feed and the temperatures have settled, which can be many times the
breakthrough time. With a fixed $`t_{run}`$, the suggestion under it gives the
range worth using and warns above 100× the equilibrium breakthrough time.

**The outlet flow ripples before breakthrough.**
A small regular ripple, one wiggle per grid cell the front crosses, comes from
the grid, not from the column: a sharp front is narrower than one cell, so each
cell takes up the adsorbate in turn. It is most visible on steep isotherms
(13X, CALF-20) and shrinks as $`N_{grid}`$ rises (default 40); see
[The Model](The-Model#numerics).

**"This run was finished by the FALLBACK solver."**
Only with the Python engine (`BT_ENGINE=py`, desktop app); the default C engine
has no fallback, because its own stall recovery covers the cases the fallback
used to rescue. Not a fault; read the mass balance before using the result.
With the Python engine every run starts on **SUNDIALS CVODE**, the only one of the three integrators that enforces the
non-negativity constraints and the one every validated case was produced with.
If CVODE does not converge, the same right-hand side is passed to **SciPy
LSODA**, then **SciPy BDF**. LSODA goes first because BDF cannot clear the inlet
pressure transient at $`t=0`$ on this system. The fallbacks are unconstrained, so
a state may dip slightly negative where CVODE would have rejected the step.

Each fallback chooses its own steps and reports at them; nothing is interpolated
afterwards. On the default Zeolite 13X case the fallback reproduces CVODE to
**0.005 % of the feed mole fraction** and **0.004 K**, with the mass-balance
error moving from 0.2129 % to 0.2138 %. Across adsorption and desorption, both
presets and `N_grid` 30 and 60, the worst disagreement is 0.009 % of feed and
0.007 K. The test suite re-checks these on every build. The integrator used is
named in **Computed params**, the exported report, and the log
(`[run_case] solver -- used=...`).

`BT_SOLVER=cvode` disables the fallback, `BT_SOLVER=scipy` skips CVODE, and
`BT_FALLBACK_BUDGET` (default 420 s) caps the total time the fallbacks may take.

**A solve fails with "Solve failed: Every available solver failed on this case".**
The C engine's CVODE, with its restart at a lower order, could not complete the
run (with `BT_ENGINE=py`, all three of the Python engine's integrators refused
it). If the message ends with a *low pressure drop* note, that is the cause;
change the inputs it names. Otherwise, in the desktop app, the Python engine is
worth one try: start the app with `BT_ENGINE=py` set (Command Prompt: `set
BT_ENGINE=py`, then start the `.exe` from that window; PowerShell:
`$env:BT_ENGINE="py"; .\BreakthroughSimulator-windows.exe`, since `set` does not
set an environment variable in PowerShell). The response carries the full run configuration — isotherm models and basis,
heat-of-adsorption mode, mass-transfer mode, momentum equation, gas pair, feed
condition — and the same line is written to the log as `[simulate] config --`.
Quote it when reporting the problem; the preset name alone does not identify a
run, because the page sends every field individually. What to try, in this
order: shorten `t_run`; check that the isotherm parameters suit the temperature
and pressure you are running at, since a set fitted far from those conditions
can put the bed somewhere the model cannot follow.

**A solve stops with "Solve did not finish within 900s", or on its memory budget.**
The limits per solve are 900 s of wall-clock time and 200 MB of recorded
solution. Shorten `t_run`, which sets how much is
simulated. A run that reaches the limit is usually stiff rather than long — the
log's `njev` count rising against `nfev` is the sign — and the stiffness comes
from the physics of the case.

**The time column in my data file is not in seconds.**
It does not have to be. State the unit in the header (`time [min]`,
`t_hours`, `t_ms`) and it is converted. `hh:mm:ss` durations, `90 min`,
`1h 30m`, and wall-clock timestamps (ISO or Excel dates, converted to seconds
elapsed from the first row) are all read directly. With a bare `time` header
and plain numbers the app assumes seconds, and warns if the span looks far
shorter or longer than your `t_run` — the usual sign of a file in minutes.

**Port 8000 is already in use.**
The app handles this itself. It probes the busy port: if the occupant is another
copy of this application it opens that one instead of starting a second, and if
it is any other program it steps to 8001, 8002, and so on, up to ten ports. The
address it used is printed at startup and written to the log. `BT_PORT` and
`BT_PORT_TRIES` move the search. A closed copy holds its port for up to 30 s
after the last tab closes: 20 s of grace in case the tab was only reloading,
then shutdown with a 10 s hard limit (`BT_EXIT_GRACE`, `BT_SHUTDOWN_LIMIT`).

## Linux and macOS

2026.09v6 has a Linux download, `BreakthroughSimulator-linux-x86_64.tar.gz`, for 64-bit
Linux with glibc 2.28 or newer (Ubuntu 20.04, Debian 10, RHEL 8 and later). Extract it and run
`./run-breakthrough-simulator.sh`. A `GLIBC_2.xx not found` error means the distribution is older
than that: use the [web version](https://mk-learning-python07.github.io/dynamic-column-breakthrough/),
which runs the same engine. There is no macOS download.

## Verifying your download

Every release ships a `SHA256SUMS` file. Check the file you received against it
before running:

```
certutil -hashfile BreakthroughSimulator-windows.exe SHA256
```

Compare the result with the line for your file in `SHA256SUMS`. They must match
exactly. If they do not, the file is not the one that was published — delete it.

Each release also ships `requirements-lock.txt`, the exact library versions the
Windows build was made from.
WIKIEOF
echo "    Troubleshooting.md"

cat > 'Using-the-App.md' <<'WIKIEOF'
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
WIKIEOF
echo "    Using-the-App.md"

cat > '_Footer.md' <<'WIKIEOF'
Dynamic Column Breakthrough Simulator ·
[Latest release](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/releases/latest) ·
CC BY 4.0 · Documentation for `2026.09v6`.
Cite it as given on the [References](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/References) page.
WIKIEOF
echo "    _Footer.md"

cat > '_Sidebar.md' <<'WIKIEOF'
### Dynamic Column Breakthrough Simulator

**[Home](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki)**

**Theory**
- [The Model](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/The-Model)
- [Isotherm Models](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Isotherm-Models)
- [Mass Transfer](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Mass-Transfer)
- [Adsorbent Presets](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Adsorbent-Presets)

**Using it**
- [Using the App](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Using-the-App)
- [Troubleshooting](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Troubleshooting)
- [Limitations](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Limitations)

**Reference**
- [References & citation](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/References)
- [Privacy & Security](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Privacy-and-Security)

---
[Download](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/releases/latest)
· [Repository](https://github.com/Mk-learning-python07/dynamic-column-breakthrough)
· [Report an issue](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/issues)
WIKIEOF
echo "    _Sidebar.md"


echo "==> 3/4  committing"
git add -A
if git diff --cached --quiet; then
  echo "    no changes - the wiki is already up to date"
  exit 0
fi
git -c user.name="${GIT_AUTHOR_NAME:-$(git config user.name || echo 'wiki publisher')}" \
    -c user.email="${GIT_AUTHOR_EMAIL:-$(git config user.email || echo 'noreply@users.noreply.github.com')}" \
    commit --quiet -m "${BT_WIKI_MSG:-Documentation for $VERSION}"
git --no-pager log --oneline -1

echo "==> 4/4  pushing"
git push --quiet
echo
echo "Done. https://github.com/$REPO/wiki"
echo "Pages are generated: edit wiki/*.md in the source repository and"
echo "regenerate this script, never the web UI."
