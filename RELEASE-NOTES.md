# 2026.09v6 — Basic mode for chemists, thermal modes, automatic run length; the last desktop release

Paste the text below into the GitHub release description.

---

> **Re-issued 15 December 2026** with two input fixes, a rebuilt Windows exe and a new Linux build.
> "Have b at a reference temperature" now keeps T_ref and the other boxes after each *Set*, so d, c and the
> other affinities are converted at the temperature you entered (before, the second one silently used 25 °C),
> and editing the energy afterwards re-derives b0. Switching an isotherm model away and back keeps the values
> you typed. Results of runs are unchanged. 2026.09v6 remains the last desktop release: from v7 the
> simulator moves to a hosted API behind the web interface.

This is the last desktop release. It adds a Basic mode for chemists, four thermal modes, an automatic run
length and a corrected mass balance report, and the app now says which papers it was checked against. The
next version moves to a hosted service behind the same web interface; the desktop builds stop at 2026.09v6.

**Results that change relative to `2026.09v5`:**
- **Activated carbon preset:** the bed voidage is now 0.52, the value in Dantas et al. (2011).
- **Presets that borrow values:** a preset that does not give a value now takes the page default instead of
  whatever the previous preset had set.
- **Molecular diffusivity:** it is now computed once at the feed temperature and pressure (new default), which
  moves fronts by fractions of a second. Cases saved with an earlier version keep the old per-cell method and
  reproduce their numbers.
- **Heat of adsorption *From isotherm*:** it is now evaluated at each gas's partial pressure. On CALF-20,
  temperature peaks rise by 0.3–0.4 K.
- **Mass balance reported:** the numbers shown are now the correct ones; the solution itself is unchanged.
  A Zeolite 13X case at N 30 that read a 1.2 % CO₂ error now reads below 0.05 %.
- **Edwards-Richardson axial dispersion** (an option, not the default) now follows Ruthven Eq. 7.9.
- **Basic mode starts isothermal and runs to the end state automatically,** so a Basic run differs from a
  non-isothermal run with a fixed run length.

### Downloads

| Where | What |
|---|---|
| **Any browser** | **[Open the web version](https://mk-learning-python07.github.io/dynamic-column-breakthrough/)** |
| Windows 10/11 x64 | `BreakthroughSimulator-windows.exe` |
| Linux x86_64, glibc 2.28+ | `BreakthroughSimulator-linux-x86_64.tar.gz` |

No installer, no account, no telemetry; every calculation runs on your own computer. Windows: double-click;
SmartScreen warns once (*More info → Run anyway*). Verify the download against `SHA256SUMS`:
`certutil -hashfile BreakthroughSimulator-windows.exe SHA256`. Linux: extract, run
`./run-breakthrough-simulator.sh`; verify with `sha256sum BreakthroughSimulator-linux-x86_64.tar.gz`.

## New

- **Basic and Advanced modes.** Basic shows what a breakthrough needs:
  - the material, the gases, the feed and the column;
  - the isotherms (Langmuir, Dual-Site Langmuir, Sips, Dual-Site Sips, Toth or Henry);
  - the thermal mode and the mass-transfer rate.

  Every other input keeps its value, is still used and is listed at the end of each step. Picking Sips,
  Dual-Site Sips or Toth switches the mixing rule to IAST. Advanced shows every input.
- **For a new material:**
  - energies in J/mol or kJ/mol, and loadings labelled mmol/g;
  - a helper that turns a paper's b at a reference temperature into b₀;
  - an inner-diameter box beside r_in;
  - the mass of adsorbent can be typed in, and the particle density follows from it.
- **Four thermal modes:** non-isothermal (bed, wall and ambient), insulated, ideal adiabatic and isothermal.
  Basic starts isothermal, which needs no heat-transfer data.
- **Automatic run length.** The run continues until the outlet is within 0.01 % of the feed and the
  temperatures have settled, so the final loading matches the isotherm and a desorbed bed is clean. It is
  always on in Basic and is a box in Advanced.
- **Captured by t₅:** the amount taken up before breakthrough, in mmol/g, shown in the results, the report and
  the session list. The charts can also plot **time per gram of adsorbent (min/g)**.
- **Charts open on the front**, with a *Front | Full run* switch, and **time play** steps the charts through
  the run.
- **This session's runs:** every completed run is listed with its inputs and summary, named from the inputs.
  The list is erased when the tab closes, and *Keep* copies a run to the Case library.
- **Inlet option** (Advanced): fixed velocity (default) or fixed molar flow, as a mass-flow controller gives.
- **Exact isosteric heat** as a second isotherm-based heat mode for Dual-Site Langmuir and Dual-Site Sips.
- **Report summary** at the top of the exported report; **Basic logs** in Basic.
- **Finer default grid:** 40 cells instead of 30, which smooths the small outlet-flow ripple seen before
  breakthrough on steep isotherms (13X, CALF-20).
- **Seven colour palettes**, including a colour-blind-safe one, with light and dark versions of each.

## How it was checked

The engine was compared with four published studies:
- Ward & Pini (2022);
- Nguyen et al. (2022);
- Vysyaraju et al. (2024);
- Zafanelli et al. (2023).

The *How to use* page gives the agreement for each one. The digitised data used for these comparisons are not
distributed: their copyright has not been cleared, and no decision on publishing them has been taken.

Before release, the test suite ran these checks on Windows, all passing:
- 170 engine checks on each engine;
- 137 engine stress cases;
- 129 interface stress cases;
- 114 automated interface checks;
- the manual release checklist.

## Fixed

- CO₂/He, CO₂/Ar and CO₂/Kr could not run.
- Changing a gas after picking a preset silently kept the preset's isotherm; the Checks panel now warns.
- Loading a case keeps its run length.
- A run whose inputs change afterwards is marked out of date.
- An experimental-data file without a time column was read with the wrong column as time.
- At phone width the page no longer scrolls sideways.
