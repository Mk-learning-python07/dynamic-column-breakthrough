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
