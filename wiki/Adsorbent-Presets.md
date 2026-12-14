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
