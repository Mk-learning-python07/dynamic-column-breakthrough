# Validation: CALF-20, CO₂/N₂ breakthrough

The simulator against measured adsorption breakthrough on structured CALF-20 from

> Nguyen, T. T. T., Lin, J.-B., Shimizu, G. K. H., & Rajendran, A. (2022). Separation of CO₂ and N₂ on
> a hydrophobic metal organic framework CALF-20. *Chemical Engineering Journal*, 442, 136263.
> https://doi.org/10.1016/j.cej.2022.136263

The measured data are taken from the paper's supporting-information workbook and belong to its
authors. They are included here, with this citation, so the comparison can be reproduced; please cite
the paper if you use them.

## Files

| File | What it is |
|---|---|
| `CALF20_{05,15,30}pct_adsorption.csv` | The Fig. 5 adsorption runs: `tau [-]` (= t v₀/L), outlet `y_CO2`, `y_N2`, and `T [°C]` at z = 0.75 L |
| `CALF20_competitive_equilibrium.csv` | Fig. 7: measured competitive loadings `q_CO2`, `q_N2` [mol/kg] at 22 °C and 0.97 bar, y_CO2 0.05–0.80 |
| `CALF20_validation_comparison.png` | Measured against simulated: outlet CO₂ and the z = 0.75 L temperature (written by the script) |
| `CALF20_Fig5_exp_vs_app.png` | The three runs in the layout of the paper's Fig. S4: markers measured, lines simulated |
| `analysis/validate_calf20.py` | Simulates the three runs and the Fig. 7 points and checks them against acceptance bands |

```
python validation-calf20/analysis/validate_calf20.py      # from the repository root; needs pandas and matplotlib
```

## How the workbook was read

- Sheet `Fig.5`: the 5 % and 30 % runs share one time column per run; the 15 % run has separate time
  columns for y_N2, y_CO2 and T, so it is put on the y_CO2 time base (sorted; 108 duplicate or
  out-of-order rows dropped) with y_N2 and T interpolated onto it.
- Time is dimensionless, tau = t v₀/L, and the comparison is made in tau.
- Temperature is the thermocouple at z = 0.75 L.
- Sheet `Fig.7`: the seven competitive loadings, sorted by y_CO2.
- Operating conditions from Table S1: 100 ccm for every run; T 23.4 / 20.3 / 21.8 °C and P 0.97 / 0.97 /
  0.98 bar for 5 / 15 / 30 % CO₂.

## Model inputs

The CALF-20 preset: CO₂ dual-site Langmuir, N₂ single-site Langmuir, concentration basis,
extended-Langmuir (competitive) mixing as in the paper, heat of adsorption from the isotherm, macropore
LDF with molecular diffusion only, N_grid 40. Column from the paper's Table 2: L 0.0786 m, d_in 0.0282 m,
d_out 0.0318 m, ε 0.4, ε_p 0.35, τ 3, ρ_s 570 kg/m³ (adsorbent mass 16.8 g against 16.7 g measured),
C_p,s 1371 J/(kg·K), wall 7800 kg/m³, 502 J/(kg·K), 16 W/(m·K), μ 1.812e-5 Pa·s, K_z 0.4 W/(m·K),
h_in 6.963 and h_out 14 W/(m²·K). C_p,gas from the table's mass-basis values (CO₂ 841, N₂ 1040 J/(kg·K))
as a molar mixture value. Feed 100 sccm at the Table S1 pressure and temperature (feed and initial bed);
ambient temperature = the run's settled end temperature (22.4 / 21.1 / 22.1 °C).

## Result

| Run | tau5 meas. / sim. | tau50 meas. / sim. | tau95 meas. / sim. | R² of y/y_feed | q_CO2 Fig. 7 / sim. [mol/kg] | Peak T meas. / sim. [°C] | T RMSE [K] |
|---|---|---|---|---|---|---|---|
| 5 % | 486 / 558 | 666 / 633 | 801 / 886 | 0.974 | 1.514 / 1.519 | 26.8 / 26.8 | 0.7 |
| 15 % | 234 / 268 | 258 / 289 | 364 / 436 | 0.892 | 2.100 / 2.145 | 37.5 / 34.0 | 1.7 |
| 30 % | 141 / 149 | 158 / 157 | 255 / 267 | 0.996 | 2.392 / 2.430 | 50.7 / 44.4 | 3.2 |

Competitive CO₂ loadings match Fig. 7 within 1.5 % at all seven compositions (IAST: within 1.2 %).
N₂ co-adsorption is under-predicted by both rules (competitive 47–93 %, IAST 27–72 % low).

Knudsen diffusion (pore radius 71.9 nm) changes tau50 by less than 1 % in every run: at these
conditions the fronts are set by equilibrium, dispersion and heat, not by macropore diffusion.

The 15 % front arrives 12 % late. Integrating the measured 15 % curve gives q_CO2 = 1.75–1.99 mol/kg,
below the 2.10 reported for that composition in Fig. 7, while the same integral reproduces Fig. 7 for
5 % (1.52) and 30 % (2.41–2.46). The model follows the Fig. 7 loading, so the offset lies in that run's
record rather than in the isotherm.

Peak temperatures at 15 % and 30 % are 3.5 and 6.3 K low. The early bump at tau ≈ 10–20 in the
measured temperature is N₂ adsorbing into a bed that started under helium; the model starts under N₂,
so peaks are taken after tau > 0.5 tau50.
