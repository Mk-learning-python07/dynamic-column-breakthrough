# Source notes
Every explanatory comment and docstring that used to live in the code, extracted
verbatim before the sources were stripped. Most of these record a specific failure
that was hit and measured -- they are here so the reasoning survives the cleanup.
Line numbers refer to the source at the time of extraction.

---

# Python

## `bt_engine.py`

**L0**

> bt_engine.py -- breakthrough/desorption column simulator (sksundae CVODE backend).
> 
> CHANGELOG: see log.md for bug-fix history and design-decision reasoning.
> 
> STATE VECTOR LAYOUT (NST = 6*N):
>     y[0      : N]   = y1   (Component 1 gas mole fraction, dimensionless)
>     y[N      : 2N]  = x1   (Component 1 solid loading / qsat1, dimensionless)
>     y[2N     : 3N]  = P    (pressure / P0, dimensionless)
>     y[3N     : 4N]  = T    (temperature / T0, dimensionless)
>     y[4N     : 5N]  = Tw   (wall temperature / T0, dimensionless)
>     y[5N     : 6N]  = x2   (Component 2 solid loading / qsat2, dimensionless)
> 
> NON-DIMENSIONALIZATION:
>     Z   = z / L                     (axial position, 0..1)
>     tau = t / (L/v0)                 (dimensionless time)
>     P0 = P_feed, T0 = T_feed, v0 = interstitial feed velocity
> 
> ISOTHERM MODELS: DSL, SSL, LINEAR, ANTILANG, QUAD, SSLF, TOTH, FREUND, BET, TYPEV, SIPSH
> (see MODELS dict below).
> 
> USAGE
> -----
>     pip install sksundae numpy scipy --break-system-packages
> 
>     python bt_engine.py                 # runs the zeolite13X default case, ADS and DES
>     python bt_engine.py --verify all    # runs the full verification suite
> 
>     from bt_engine import run_case, ZEOLITE13X_PRESET
>     result = run_case(mode='ads', preset=ZEOLITE13X_PRESET, N_grid=30, t_run=12000)
>     # result.t, result.y1_out, result.T_out, result.P_out, result.v_out, ...

**L48**

> =============================================================================
> CONSTANTS
> =============================================================================

**L75**

> Of the selectable gases above, He and Ar are the ones we're confident don't adsorb
> appreciably on the sorbents this app targets (zeolites, activated carbon, MOFs) at typical
> near-ambient PSA/TSA temperatures -- Kr adsorbs more than He/Ar (used at cryogenic 77K for
> low-surface-area BET measurements specifically because it's weakly but measurably
> adsorbing there) but is still negligible relative to CO2/N2 at the temperatures this app
> runs at, so it's included too. Xe does adsorb appreciably and is deliberately NOT in this
> set (it also isn't in GASES above). If a component's gas identity is in this set, its
> isotherm is forced to zero capacity in build_case() regardless of whatever isotherm model
> or parameters were otherwise configured for it -- see build_case()'s own comment.

**L86**

> The mass-transfer modes compute_MTC() accepts, matching MTC_TIPS in
> static/js/04-transport.js. Anything else is rejected rather than silently treated as
> 'combined'.

**L91**

> The isotherm models the UI offers (static/js/02-isotherms.js MODELS) and this engine
> implements. Used by bt_server to reject a hand-edited case naming something else, before a
> solve process is spawned for it.

**L98**

> NIST-JANAF Shomate coefficients (Chase, 1998; NIST Chemistry WebBook, SRD 69) for
> Cp(T) = A + B*t + C*t^2 + D*t^3 + E/t^2 [J/(mol.K)], t = T[K]/1000, valid over the listed
> range. CO2's row was fetch-verified directly against the live NIST WebBook during
> development; the rest are from the same standard, widely-published Chase 1998 tables but
> were not individually re-fetched in that session (the WebBook's session-based caching made
> per-gas fetches unreliable) -- spot-check against webbook.nist.gov if a specific value is
> safety- or publication-critical. Air is not a NIST-JANAF species; its row is the standard
> 79%N2/21%O2-by-mole blend of the N2 and O2 rows below. Monatomic gases (Ar, He, Kr) have no
> rotational/vibrational modes, so Cp = 5/2*R = 20.786 J/(mol.K) is exact and temperature-
> independent over any range relevant here.

**L109**

> A,        B,         C,         D,         E,         T_min, T_max (K)

**L127 · shomate_cp()**

> Ideal-gas molar heat capacity [J/(mol.K)] from the NIST Shomate equation.
> 
> Parameters
> ----------
> gas : str
>     Key into GAS_SHOMATE (must be one of GASES' keys).
> T_K : float
>     Temperature [K]. Clamped to the fitted range internally rather than raising, since a
>     feed condition a few degrees outside a fit's nominal range is a minor extrapolation,
>     not an error -- callers that need to know if clamping happened should compare T_K
>     against GAS_SHOMATE[gas][5:7] themselves.
> 
> Returns
> -------
> float
>     Cp [J/(mol.K)].

**L150 · cp_gas_mixture()**

> Mole-fraction-weighted mixture Cp [J/(mol.K)] -- the same combination rule the
> Shomate equation itself is meant to be used with for ideal-gas mixtures.
> 
> Parameters
> ----------
> y1 : float
>     Mole fraction of gas1 (gas2 gets 1-y1).
> gas1, gas2 : str
>     Keys into GAS_SHOMATE.
> T_K : float
>     Temperature [K].
> 
> Returns
> -------
> float
>     Mixture Cp [J/(mol.K)] -- this is what the UI's molar Cp_gas field expects.

**L171**

> NIST WebBook Antoine coefficients for water (log10(P[bar]) = A - B/(T[K]+C)), fetch-verified
> against the live NIST WebBook during development. Four non-overlapping Bridgeman & Aldrich
> (1964) ranges cover 273-373K (the practically relevant range for this application) more
> precisely than NIST's own single wide-range fits; Liu & Lindsay (1970) covers 373-573K.
> NIST also lists two additional, overlapping fits (Gubkov et al. 1964; Stull 1947) not used
> here since the four Bridgeman & Aldrich ranges already cover 273-373K without gaps.

**L185 · get_psat_water()**

> Water's saturation vapor pressure via the NIST Antoine equation (Bridgeman & Aldrich
> 1964 below 379K, Liu & Lindsay 1970 above -- see WATER_ANTOINE_RANGES). Prepared ahead of
> a future humid-feed capability; not yet used by build_case()/run_case().
> 
> Parameters
> ----------
> T_K : float
>     Temperature [K]. Clamped to [273, 573] internally (liquid-water range only -- below
>     273K is ice sublimation, a different physical process this Antoine fit does not
>     cover) rather than raising, for the same reason shomate_cp() clamps.
> 
> Returns
> -------
> float
>     Psat [Pa].

**L209**

> =============================================================================
> ISOTHERM MODELS
> =============================================================================

**L213 · aff_bar()**

> Convert a stored affinity constant to an effective bar-basis affinity.
> 
> Parameters
> ----------
> b0 : float
> dH : float
>     Enthalpy of adsorption [J/mol].
> basis : {'bar', 'kPa', 'concM3', 'concL'}
> T : float or ndarray, shape (N,) or scalar
>     Temperature [K].
> n : float
>     Basis-conversion exponent (1 for single-site terms; Freundlich/Sips
>     exponent otherwise).
> 
> Returns
> -------
> float or ndarray, same shape as T
>     Affinity [bar^-1].

**L245 · _clamp_q()**

> Clamp an isotherm q() result to >=0, zeroing non-finite values.
> 
> Parameters
> ----------
> v : float or ndarray
> 
> Returns
> -------
> float or ndarray
>     Same type/shape as v.

**L262 · _clamp_psi()**

> Clamp an isotherm psi() result, zeroing non-finite values.
> 
> Parameters
> ----------
> v : float or ndarray
> 
> Returns
> -------
> float or ndarray
>     Same type/shape as v.

**L279**

> Isotherm models: every q_*(P, T, p) returns loading [mol/kg]; every psi_*(P, T, p) returns
> the reduced spreading pressure used by IAST. Common signature for all:
> P, T : float or ndarray -- pressure [bar], temperature [K]
> p    : dict of model-specific parameters (listed per function), optional '_basis' key
> (default 'bar') for aff_bar()'s basis conversion
> returns : float or ndarray, same shape as P/T, clamped via _clamp_q/_clamp_psi

**L285 · q_DSL()**

> Dual-Site Langmuir loading. p keys: qsb, b0, dHb, qsd, d0, dHd, _basis.

**L294 · psi_DSL()**

> Dual-Site Langmuir reduced spreading pressure (closed form). Same p keys as q_DSL.

**L311 · psi_SSL()**

> Single-Site Langmuir reduced spreading pressure. Same p keys as q_SSL.

**L327 · psi_LINEAR()**

> Henry's law reduced spreading pressure. Same p keys as q_LINEAR.

**L335 · q_TOTH()**

> Toth isotherm loading. p keys: qs, b0, dH, t (heterogeneity), _basis.

**L343 · psi_TOTH()**

> Toth reduced spreading pressure -- no closed form; numerically integrated
> q(P')/P' dP' from ~0 to P via a vectorized 2D Simpson's rule (40 intervals, each
> array element gets its own integration range, batched as one (n_cells, n_nodes)
> grid rather than a per-cell loop). Same p keys as q_TOTH.

**L379 · q_ANTILANG()**

> Anti-Langmuir loading. p keys: qs, b0, dH, _basis. 0 where b*P >= 1 (outside domain).

**L389 · psi_ANTILANG()**

> Anti-Langmuir reduced spreading pressure. Same p keys/domain as q_ANTILANG.

**L399 · q_QUAD()**

> Quadratic (Deranleau) loading. p keys: qs, b0, dH, c0, dH2, _basis.
> True saturation capacity is 2*qs as P->inf (see sat_cap()'s QUAD case).

**L409 · psi_QUAD()**

> Quadratic reduced spreading pressure. Same p keys as q_QUAD.

**L418 · q_SSLF()**

> Sips / Langmuir-Freundlich loading. p keys: qs, b0, dH, n, _basis.

**L427 · psi_SSLF()**

> Sips / Langmuir-Freundlich reduced spreading pressure. Same p keys as q_SSLF.

**L436 · q_FREUND()**

> Freundlich loading. p keys: b0, dH, n, _basis. No finite saturation capacity
> (genuinely unbounded as P->inf); see sat_cap()'s fallback for this model.

**L445 · psi_FREUND()**

> Freundlich reduced spreading pressure. Same p keys as q_FREUND.

**L453 · q_BET()**

> BET multilayer loading. p keys: qs, b0 (=C, dimensionless BET constant, read directly
> with no affinity/temperature conversion), dH (unused), Ps (saturation pressure), _basis.
> 0 outside the model's valid domain (x>=1, x<0, or a near-zero denominator).

**L466 · psi_BET()**

> BET reduced spreading pressure. Same p keys/domain as q_BET.

**L476 · q_TYPEV()**

> Type V (Langmuir + Hill step) loading. p keys: qs, b0, dH, qsH, kH, dHH, nH, _basis.
> Saturation capacity is qs+qsH (see sat_cap()'s TYPEV case).

**L497 · q_SIPSH()**

> Sips + Henry (low-pressure correction) loading. p keys: H, qs, b0, dH, n, _basis.

**L506 · psi_SIPSH()**

> Sips + Henry reduced spreading pressure. Same p keys as q_SIPSH.

**L530 · sat_cap()**

> Per-component saturation capacity; normalizes the dimensionless ODE state.
> 
> Parameters
> ----------
> model : str
> p : dict
> 
> Returns
> -------
> float or None
>     Capacity [mol/kg]. None for LINEAR (special-cased in compute_qs0()).

**L556 · compute_qs0()**

> Shared normalization constant qs0 for both components' dimensionless state.
> 
> Parameters
> ----------
> comp1, comp2 : dict
>     {'model': str, 'params': dict}.
> T_ref : float
>     Reference temperature [K] (Henry's-law-only fallback).
> 
> Returns
> -------
> float
>     qs0 [mol/kg], or bar^-1 in the Henry's-law-only fallback.

**L592**

> =============================================================================
> ISOSTERIC HEAT OF ADSORPTION
> =============================================================================

**L596 · isosteric_heat()**

> Isosteric heat of adsorption, -dH.
> 
> Parameters
> ----------
> model : str
>     Used only for the 'auto' fallback.
> p : dict
> P_bar : float or ndarray, shape (N,) or scalar
>     Pressure [bar].
> T : float or ndarray, shape (N,) or scalar
>     Temperature [K] (unused directly; interface symmetry).
> hcfg : dict or None
>     {'mode': 'const', 'value': ...} | {'mode': 'linearQ', 'm': ..., 'c': ...} |
>     None/{'mode': 'auto'} (DSL site-occupancy-weighted fallback).
> q_star : float or ndarray or None
>     Current loading [mol/kg] ('linearQ' mode only).
> 
> Returns
> -------
> float or ndarray, same shape as P_bar
>     -dH [J/mol].

**L640**

> =============================================================================
> IAST SOLVER
> =============================================================================
> Rigorous 25-sweep Newton IAST, run once per cell per RHS evaluation -- no closed-form
> shortcut (an explicit competitive-DSL formula was tried and found >100% wrong on the light
> component for dual-site Langmuir).

**L647 · iast2_solve()**

> Scalar 2-component IAST via 25 fixed Newton sweeps, closed-form 2x2 Jacobian.
> 
> Parameters
> ----------
> comps : list of 2 dicts, each {'model': str, 'params': dict}
> y : sequence of 2 floats
>     Mole fractions.
> Ptotal : float
>     Total pressure [bar].
> T : float
>     Temperature [K].
> 
> Returns
> -------
> dict with keys 'x', 'Pstar', 'qT', 'qAds' (qAds = [q1, q2] [mol/kg]).

**L681**

> J = [[-qs0, qs1], [-x0, -x1]]; solve J*dw = -F by Cramer's rule.

**L699 · _iast2_solve_lm_EXPERIMENTAL_NOT_USED()**

> Not called anywhere -- kept as a tested reference (scipy.optimize.root, method='lm').
> iast2_solve() is the active implementation. Parameters/Returns: same as iast2_solve().

**L728**

> imported here, not at module level, since this function
> is not on the active call path

**L740 · competitive_solve()**

> Extended (multi-site competitive) Langmuir -- a direct, closed-form alternative to
> IAST, added alongside it as a selectable isotherm-combination mode ('isothermMode':
> 'competitive' vs the default 'IAST'). Works unchanged for both scalar and array
> y0/y1/Ptotal/T (same broadcasting pattern as q_SSL/q_DSL/etc.), so this one function
> covers both the scalar call sites that use iast_solve() and the vectorized RHS hot path
> that uses iast_solve_vec() -- unlike IAST, competitive loading needs no iteration and no
> scalar/vector split.
> 
> Formula, for component i's site s (b or d): q_i = qs_i,s * k_i,s * P_i / (1 + sum_j
> k_j,s * P_j), summed over sites -- the standard multi-site extended Langmuir mixture
> rule. SSL is treated as DSL with its second site's capacity at 0 (qsd=0), so one formula
> covers both models uniformly; this is exact, not an approximation, since a zero-capacity
> site contributes nothing regardless of its own affinity. Only SSL/DSL are supported
> (raises ValueError otherwise) -- validated again in build_case() so a bad preset/report
> fails fast with a clear message rather than silently doing the wrong thing.
> 
> Unlike IAST's Newton solve (singular Jacobian at y->0, needing the pure/near-pure guard
> and the inert-component shortcut documented in iast_solve()'s own docstring), this
> formula is continuous and well-defined at every y in [0, 1] and needs none of that
> special-casing: at y_other=0 it reduces exactly to the pure-component Langmuir/DSL
> isotherm (the other term's contribution to the shared denominator vanishes), and an
> inert component (its own b=d=0, e.g. a noble-gas carrier) naturally drops out of both
> its own loading AND the other component's denominator without any explicit guard.
> 
> Parameters
> ----------
> comps : list of 2 dicts, each {'model': str, 'params': dict}, model in {'SSL', 'DSL'}
> y0, y1 : float or ndarray, shape (N,)
>     Mole fractions of components 0 and 1.
> Ptotal : float or ndarray, shape (N,)
>     Total pressure [bar].
> T : float or ndarray, shape (N,)
>     Temperature [K].
> 
> Returns
> -------
> dict with keys 'qAds' ([qAds0, qAds1]), 'w0', 'w1' (zeros -- no Newton state to cache;
> kept only so this is a drop-in return shape for iast_solve_vec()'s warm-start-cache
> callers), 'both', 'mixed_converged' (both all-True -- always "converged" since there's
> no iteration to fail). Shapes match the inputs (scalar in, scalar out; array in, array
> out), matching iast_solve()/iast_solve_vec()'s own scalar/vector call sites respectively.

**L800**

> qsd=0 for an SSL component makes this term vanish
> regardless of denom_d's own value -- safe even though
> d0/d1 are just 0.0 (no divide-by-zero: denom_d>=1).

**L813 · isotherm_solve()**

> Scalar dispatch between iast_solve() and competitive_solve(), based on
> c.isotherm_mode. Matches iast_solve()'s own (comps, y, Ptotal, T) signature exactly
> (y as a [y0, y1] list) so every existing call site only needs `iast_solve(...)`
> replaced with `isotherm_solve(c, ...)` -- no other change at the call site.

**L824 · isotherm_solve_vec()**

> Vector dispatch between iast_solve_vec() and competitive_solve(), based on
> c.isotherm_mode. Matches iast_solve_vec()'s own signature exactly -- the warm-start
> kwargs are accepted here but simply unused for 'competitive', which has no Newton
> iteration to warm-start -- so the RHS hot path only needs `iast_solve_vec(...)`
> replaced with `isotherm_solve_vec(c, ...)`, no other change at the call site.

**L838 · iast_solve()**

> Scalar IAST with the pure/near-pure guard (avoids the singular Jacobian at y~0), and
> an inert-component shortcut (avoids the Newton solve becoming numerically stiff --
> seconds-per-call slow in testing -- when one component's own saturation capacity is
> ~zero, e.g. a noble gas carrier like He/Ne/Ar/Kr that doesn't adsorb at all. In that
> limit the mixture problem isn't really competitive adsorption anymore: the correct IAST
> answer (confirmed numerically against the full Newton solve before adding this
> shortcut -- agreement to 7 significant figures) is just the OTHER component's own
> single-component isotherm evaluated at ITS OWN PARTIAL PRESSURE, with the inert
> component's loading exactly 0. This shortcut computes that directly instead of running
> Newton iterations toward a solution that a near-singular Jacobian makes slow and
> numerically fragile to reach.
> 
> Parameters
> ----------
> comps : list of dicts, each {'model': str, 'params': dict}
> y : sequence of floats, same length as comps
>     Mole fractions.
> Ptotal : float
>     Total pressure [bar].
> T : float
>     Temperature [K].
> 
> Returns
> -------
> dict with keys 'x', 'Pstar', 'qT', 'qAds' (list of loadings [mol/kg]).
> Only n=2 components implemented.

**L879**

> mol/kg -- below this, treat as "doesn't adsorb" (LINEAR has no cap; skip)

**L899 · iast2_solve_vec()**

> Array-valued 2-component IAST. Same Newton algorithm as iast2_solve(), elementwise
> over arrays instead of scalars, with an early exit once all relevant cells converge.
> 
> Parameters
> ----------
> comps : list of 2 dicts, each {'model': str, 'params': dict}
> y0, y1 : ndarray, shape (N,)
>     Mole fractions of components 0 and 1.
> Ptotal : ndarray, shape (N,)
>     Total pressure [bar].
> T : ndarray, shape (N,)
>     Temperature [K].
> check_mask : ndarray of bool, shape (N,), optional
>     Cells whose convergence gates the early exit. Default: all cells. Pass the "both
>     components present" mask from iast_solve_vec() to ignore cells whose Newton
>     iteration is genuinely non-convergent (singular Jacobian at a pure composition) and
>     whose result gets discarded there anyway.
> tol : float
>     Convergence tolerance on the Newton step size.
> max_sweeps : int
>     Sweep cap (fallback if check_mask cells never converge).
> w0_guess, w1_guess : ndarray, shape (N,), optional
>     Candidate starting w0/w1 (e.g. a warm start from the previous RHS call). Cells are
>     only seeded from these where guess_valid is True; elsewhere the standard analytic
>     guess is used regardless.
> guess_valid : ndarray of bool, shape (N,), optional
>     Which cells' w0_guess/w1_guess are trustworthy. Required if w0_guess/w1_guess are
>     given; ignored (treated as all-True) if they are None.
> 
> Returns
> -------
> dict with keys 'x0', 'x1', 'Ps0', 'Ps1', 'qT', 'qAds0', 'qAds1', 'w0', 'w1', 'converged',
> each ndarray shape (N,). 'converged' reflects whether each cell's last Newton step was
> below tol -- meaningful only where check_mask is True (see iast_solve_vec()).
> 
> Notes
> -----
> May return nan/inf at genuinely-pure cells (singular Jacobian there) -- use
> iast_solve_vec() instead, which blends this with the pure-component result.

**L991 · iast_solve_vec()**

> Array-valued IAST with the pure-component guard, and the same inert-component
> shortcut as iast_solve() (see its docstring) -- critical here since this is the function
> actually called every RHS evaluation during time integration: without it, a noble-gas
> carrier component drove the Newton solve into a near-singular Jacobian at every single
> cell, every single call, measured at ~20ms/rhsfn-call and 66s total for a 15-cell case
> that should take a few seconds.
> 
> Parameters
> ----------
> comps : list of 2 dicts, each {'model': str, 'params': dict}
> y0, y1 : ndarray, shape (N,)
>     Mole fractions of components 0 and 1.
> Ptotal : ndarray, shape (N,)
>     Total pressure [bar].
> T : ndarray, shape (N,)
>     Temperature [K].
> w0_guess, w1_guess : ndarray, shape (N,), optional
>     Candidate warm-start values (e.g. cached from the previous RHS call). Only used
>     where guess_valid is True; the analytic guess is used everywhere else (including
>     automatically for pure cells, which never use the Newton solve at all).
> guess_valid : ndarray of bool, shape (N,), optional
>     Which cells' w0_guess/w1_guess are trustworthy.
> 
> Returns
> -------
> dict with keys 'qAds' ([qAds0, qAds1], each ndarray shape (N,)), 'w0', 'w1' (converged
> Newton state, ndarray shape (N,), meaningful only where 'both' is True), 'both' (ndarray
> of bool shape (N,), cells where both components are present), 'mixed_converged' (ndarray
> of bool shape (N,), True where 'both' is True AND the Newton solve actually converged).

**L1061**

> =============================================================================
> TRANSPORT PROPERTIES
> =============================================================================

**L1065 · compute_Dm()**

> Fuller correlation, molecular diffusivity.
> 
> Parameters
> ----------
> T_K : float or ndarray, shape (N,) or scalar
>     Temperature [K].
> P_Pa : float or ndarray, shape (N,) or scalar
>     Pressure [Pa].
> M1, M2 : float
>     Molar masses [g/mol].
> v1, v2 : float
>     Fuller diffusion volumes.
> 
> Returns
> -------
> float or ndarray, same shape as T_K
>     Molecular diffusivity [m^2/s].

**L1088 · knudsen_Dm()**

> Knudsen diffusivity.
> 
> Parameters
> ----------
> T_K : float or ndarray, shape (N,) or scalar
>     Temperature [K].
> M_g_per_mol : float
>     Molar mass [g/mol].
> r_pore_nm : float
>     Pore radius [nm].
> 
> Returns
> -------
> float or ndarray, same shape as T_K
>     Knudsen diffusivity [m^2/s].

**L1109 · wakao_film_coeff()**

> External film mass-transfer coefficient (Wakao-Funazkri correlation).
> 
> Parameters
> ----------
> Dm : float or ndarray, shape (N,) or scalar
>     Molecular diffusivity [m^2/s].
> Rp : float
>     Particle radius [m].
> mu_gas : float
>     Gas viscosity [Pa.s].
> C1, C2 : float or ndarray, shape (N,) or scalar
>     Local molar concentrations [mol/m^3].
> M1, M2 : float
>     Molar masses [g/mol].
> v_char : float or ndarray, shape (N,) or scalar
>     Characteristic (interstitial) velocity [m/s]; magnitude used regardless of sign.
> 
> Returns
> -------
> float or ndarray, same shape as Dm
>     Film mass-transfer coefficient [m/s].

**L1139 · compute_MTC()**

> Linear driving force mass-transfer coefficients.
> 
> Parameters
> ----------
> mode : {'constant', 'macropore', 'film', 'micropore', 'combined'}
> res_flags : dict
>     {'film': bool, 'macro': bool, 'knudsen': bool, 'micro': bool} -- only used when
>     mode='combined'.
> Dm, T_K, P_Pa, Q1, Q2, C1, C2, v_char : float or ndarray, shape (N,) or scalar
>     Local transport/equilibrium state -- diffusivity [m^2/s], temperature [K],
>     pressure [Pa], loadings [mol/kg], concentrations [mol/m^3], velocity [m/s].
> Rp, eps_p, tort, mu_gas, rho_s, r_pore_nm, Dc1, Rc1, Dc2, Rc2 : float
>     Particle/pore properties.
> use_knudsen_solo : bool
>     Include Knudsen diffusion in the 'macropore' mode.
> M1, M2 : float
>     Molar masses [g/mol].
> kLDF1, kLDF2 : float
>     Fixed LDF coefficients, used only when mode='constant'.
> 
> Returns
> -------
> (K1, K2) : float or ndarray, same shape as Dm
>     LDF coefficients [1/s].

**L1167**

> An unrecognised mode used to fall through to the resistances-in-series branch below and
> silently compute a DIFFERENT mass-transfer model than the one asked for -- no error, no
> warning, a plausible-looking breakthrough curve. The UI only ever sends these five, but a
> hand-edited or older saved case loaded through Load Case does not go through the UI.
> An unknown isotherm model already raises; this now matches it.

**L1201**

> Constant regardless of Q/C (matches the original scalar behaviour exactly) --
> broadcast to qc's shape so the array path returns a properly-shaped array too.

**L1221**

> =============================================================================
> WENO RECONSTRUCTION
> =============================================================================

**L1225**

> The smoothness weights use |delta|, not the signed delta. With the signed form a face where
> up1 - u0 == -_EPS_W makes the denominator exactly zero: a0 -> inf, d -> 0, and the product is
> NaN. That is not a corner case -- in ADS mode y1 starts at 0 and the cells ahead of the front
> sit at 1e-12..1e-9 for most of the run, so the front sweeps a band of values right through
> +/-_EPS_W on every solve. For |delta| >> _EPS_W the two forms are identical.

**L1233 · weno_edge()**

> WENO face reconstruction at the inlet half-cell (boundary-adjacent).
> 
> Parameters
> ----------
> um1, u0, up1 : float or ndarray, shape (N,) or scalar
>     Values at the half-cell, current cell, and next cell.
> 
> Returns
> -------
> float or ndarray, same shape as u0

**L1251 · weno_int()**

> WENO face reconstruction at an interior cell face.
> 
> Parameters
> ----------
> um1, u0, up1 : float or ndarray, shape (N,) or scalar
>     Values at the previous, current, and next cell.
> 
> Returns
> -------
> float or ndarray, same shape as u0

**L1269**

> =============================================================================
> CASE SETUP
> =============================================================================

**L1273 · Case()**

> Container for every derived, non-dimensional constant the RHS needs. Populated by
> build_case(); attributes documented there.

**L1279 · eq_loading()**

> Equilibrium loading at P_feed and a given temperature, for a given gas-phase mole
> fraction.
> 
> Parameters
> ----------
> case : Case
> y1 : float
>     Mole fraction of component 1.
> T_K : float, optional
>     Temperature [K]. Defaults to case.T_Feed (the isothermal reference mass-balance
>     validation normally uses). Pass the bed's actual final T instead to check
>     convergence against what the run itself settled to.
> 
> Returns
> -------
> (q1, q2) : float
>     Loadings [mol/kg]. Uses the pure-component isotherm directly at y1<=0 or y1>=1
>     (IAST is degenerate there), IAST otherwise.

**L1309 · build_case()**

> Build a Case from a preset/parameter dict: unpacks inputs, non-dimensionalizes, and
> derives every constant the RHS and post-processing need.
> 
> Parameters
> ----------
> p : dict
>     Keys: mode, y_Feed, T_Feed_C, P_Feed_bar, T_amb, N_grid, t_run, flowMode,
>     Q_Feed/v0_input, L_column, r_in, r_out, epsilon, epsilon_p, r_p, tort, mu, rho_s,
>     Cp_s, Cp_gas, k_z, h_in, h_out, rho_w, Cp_w, k_w, gas1, gas2, comp1, comp2, r_pore,
>     Dc1, Rc1, Dc2, Rc2, kLDF1, kLDF2, useKnudsenSolo, mtcMode, resFlags, heatCfg1,
>     heatCfg2, useErgunInertial (default True), tProbePct (optional; None = no custom probe).
> 
> Returns
> -------
> Case

**L1343**

> If either gas is a known-non-adsorbing noble gas (see INERT_GASES above the GASES
> dict), force that component's isotherm to exactly zero capacity, regardless of
> whatever isotherm model/parameters were otherwise configured for it. This makes the
> "noble gas -> single-component behavior" simplification automatic and guaranteed by
> gas identity, rather than depending on the user having manually zeroed out that
> component's isotherm themselves. iast_solve()/iast_solve_vec() detect this zero
> capacity (via sat_cap()) and skip the 2-component Newton solve entirely, computing the
> other component's own single-component isotherm at its own partial pressure directly.

**L1364**

> Optional custom axial temperature probe, % of bed length. The UI sends the key with a
> null value when the field is left blank, so p.get('tProbePct', 60) returned None rather
> than the default -- which then crashed run_case()'s index formula. None is the real
> "no probe requested" signal and is carried through to result_to_json()'s meta, where
> bt.html uses it to decide whether to draw the 4th trace at all.

**L1382**

> qs0: shared normalization constant for both components' dimensionless ODE state.

**L1385**

> Only reachable if BOTH components are forced to zero capacity -- both gases are
> noble (the UI itself prevents this: Comp 1 never offers noble gases, so this needs
> a direct API call or an old/hand-edited saved case). Left unguarded, qsat1=qsat2=0
> below causes a bare ZeroDivisionError a few lines later (q1i/c.qsat1) -- found
> during a bug-audit pass by testing this exact edge case directly. A breakthrough
> simulation with nothing adsorbing is physically meaningless for this app's
> purpose, so raise a clear, actionable error instead of crashing opaquely or
> silently returning a degenerate (all-zero) result.

**L1402**

> Feed flow: Q_Feed [SLPM] <-> v0 [m/s] (interstitial), same both ways.

**L1423**

> ergB0: the Ergun inertial-term prefactor, in this code's INTERSTITIAL-velocity convention.
> The standard Ergun equation is stated for SUPERFICIAL velocity u_s = eps*v_interstitial:
> -dP/dz|_inertial = 1.75*rho*(1-eps)/(eps^3*dp) * u_s*|u_s|
> Substituting u_s*|u_s| = eps^2 * v*|v| (v = interstitial) and non-dimensionalizing:
> ergB0 = 1.75*(1-eps)/(eps^3*dp) * eps^2 * v0^2*L/P0
> = 1.75*(1-eps)/(eps*dp)   * v0^2*L/P0      <- eps^2/eps^3 = 1/eps
> Written UNsimplified below (both forms are numerically identical -- verified) so the
> eps^2 factor's origin (superficial-to-interstitial conversion) stays visible in the code
> instead of silently disappearing into a single eps^1, which reads like a typo on sight.
> (u_s/v)^2 -- from substituting superficial for interstitial
> standard Ergun geometry factor

**L1439**

> Isotherm combination mode: 'IAST' (default, works with any of the 12 single-component
> models) or 'competitive' (direct extended-Langmuir mixture rule -- see
> competitive_solve()'s own docstring for the formula and why it needs no iteration).
> Validated here, not just left to fail inside competitive_solve() on first call, so a
> bad preset/report/API request gets a clear error immediately at case-build time rather
> than partway into a solve.

**L1464**

> CONSOLIDATED: was two separate psi1_const/psi2_const (each qsat1/qsat2-scaled), always
> numerically identical since CORE-1 made qsat1==qsat2==qs0 -- redundant, and structurally
> misleading (implies two potentially-different values where the reference has exactly
> one). Matches main_file_2comp.py's psi = R*T0*qs0*rho_s*epsilon_factor/P0 exactly.

**L1492**

> Bed starts pre-equilibrated with pure Component 2 (the less-adsorbing species) at
> feed pressure/temperature, y1=0 exactly -- the standard breakthrough-experiment
> convention: column purged/conditioned with the carrier gas before the feed mixture
> (now containing the strongly-adsorbing species too) starts flowing at t=0.
> (An "empty bed" alternative was tried and removed: it produced a substantially
> stiffer initial transient -- both components relaxing from far-from-equilibrium
> simultaneously, instead of just one -- that could not be verified as
> well-behaved against the real production solver in this environment. Not worth
> the risk for a rarely-needed option; reintroduce only with real-solver testing.)

**L1519 · build_initial_condition()**

> Assemble the initial state vector.
> 
> Parameters
> ----------
> c : Case
> 
> Returns
> -------
> ndarray, shape (6*c.N,)
>     [y1, x1, P, T, Tw, x2] concatenated, each length N.

**L1542**

> =============================================================================
> ERGUN MOMENTUM
> =============================================================================

**L1546 · ergun_B()**

> Ergun inertial (Burke-Plummer) coefficient, DIMENSIONLESS -- despite the parameter
> names (kept for historical/porting-lineage reasons; not changed here to avoid touching
> every call site over a naming issue alone), p_dim/t_dim are P/P0 and T/T0 (values near
> 1.0 at typical operating conditions), NOT dimensional Pa/K. Confirmed by dimensional
> analysis: c.ergB0 is built from v0^2*L/P0 specifically so that
> ergB0*rho_g0*(P/P0)/(T/T0) reconstructs the LOCAL dimensionless inertial coefficient via
> the ideal-gas density-scaling relation rho_local/rho_g0 = (P/P0)/(T/T0) -- this only
> comes out right if p_dim/t_dim are already dimensionless. Every call site in this file
> passes the dimensionless state (Pv/Tv from the RHS, or the raw dimensionless solver
> output in post-processing) -- confirmed by checking each one directly, not assumed.
> Found this docstring/parameter-name mismatch while investigating a separate reported
> issue (pure-Darcy running far slower/less reliably than Ergun); it had already caused
> one wrong conclusion earlier in that same investigation (a "94x" inertial-vs-viscous
> ratio, from a diagnostic script that mistakenly called this function with dimensional
> c.P0/c.T0 instead of dimensionless 1.0/1.0, trusting these names) -- worth fixing this
> documentation on its own even though the actual RHS code itself was never affected.
> 
> Parameters
> ----------
> c : Case
> p_dim, t_dim : float or ndarray, shape (N,) or scalar
>     P/P0 and T/T0 (dimensionless), despite the parameter names.
> 
> Returns
> -------
> float or ndarray, same shape as p_dim
>     Dimensionless. 0 if c.use_inertial is False (pure Darcy).

**L1581 · ergun_V()**

> Invert A*V + B*V*|V| = G for V (positive root, sign-preserving). Every quantity here
> is DIMENSIONLESS -- see ergun_B()'s own docstring for why p_dim/t_dim's names are
> misleading (P/P0, T/T0, not Pa/K), and the same applies to this function's other
> quantities: G is a dimensionless pressure gradient (-d(P/P0)/d(Z/L)), c.ergA is
> dimensionless (built with the same v0/L/P0 reference scales as ergB0), and the returned
> velocity is V/v0, NOT physical m/s despite the docstring this replaced having claimed
> that. Confirmed by tracing every call site: all of them pass Pv/Tv-style dimensionless
> state, and the result feeds directly into equations (e.g. rP's convective flux terms)
> alongside other already-dimensionless quantities (fP, fT, c.vF_s=1.0) -- consistent
> only if this is dimensionless throughout, which it is.
> 
> Parameters
> ----------
> c : Case
> G : float or ndarray, shape (N,) or scalar
>     Dimensionless -d(P/P0)/d(Z/L), the pressure gradient driving the flow.
> p_dim, t_dim : float or ndarray, shape (N,) or scalar
>     P/P0 and T/T0 (dimensionless), despite the parameter names.
> 
> Returns
> -------
> float or ndarray, same shape as G
>     Dimensionless velocity V/v0, same sign as G.

**L1618 · clip_ergun_v()**

> Applies the VMAX safety clip to a velocity from ergun_V() -- but ONLY when the full
> Ergun equation is active (c.use_inertial=True). For pure Darcy (c.use_inertial=False),
> returns v unclipped.
> 
> Why the distinction: VMAX=100.0 is a dimensionless multiplier of v0 (100x the reference
> velocity), not a literal "100 m/s" physical cap despite its bare name -- confirmed via
> ergun_V()'s own docstring investigation. For Ergun, the self-limiting sqrt(A^2+4Bg)
> response keeps velocity comfortably clear of 100x v0 for any realistic pressure
> gradient, so this clip is a true, rarely-if-ever-engaged safety net there. For Darcy,
> the linear, unbounded V=G/A response can exceed 100x v0 at quite modest, plausible
> pressure differences (confirmed by direct calculation for the Zeolite 13X base case:
> a 1% of P0 difference between adjacent cells already gives ~271x v0, well past VMAX) --
> a real, reported failure (SUNDIALS' CV_CONSTR_FAIL) and severe slowdown (up to ~7x)
> were traced to this case, and the hard clip is a plausible mechanism: it introduces a
> non-differentiable kink in the RHS exactly at the clip boundary, which can degrade an
> implicit solver's Newton convergence if the trajectory sits at or crosses it -- unlike
> Ergun, where the clip essentially never engages, so removing it changes nothing there.
> 
> Removing the clip does not remove all protection: build_constraints() already places
> hard inequality constraints on the six state variables themselves (y1, x1, P, T, Tw,
> x2 all have >=0 or >0 bounds) at the SUNDIALS level, which is a mechanism designed to
> work WITH an implicit solver's own step-rejection logic (retry with a smaller step)
> rather than a discontinuity baked directly into the RHS function. If velocity genuinely
> needs to grow very large to satisfy those constraints, it now can, smoothly; if the
> underlying trajectory is genuinely unphysical, the existing constraints still catch it.
> max_num_steps (500,000) also still bounds how long a truly runaway case can spend trying.
> 
> Not yet confirmed this resolves the reported issue -- this is a direct response to a
> specific request to try it, following a hypothesis built on the peak-velocity
> diagnostic added earlier in the same investigation, not a verified fix (this sandbox
> cannot install the real solver to test against). Ergun's behavior is unchanged by
> construction (this function is a no-op whenever c.use_inertial is True), confirmed
> against the full verification suite below.

**L1660 · ergun_DP()**

> Forward direction: pressure gradient produced by a known velocity. Dimensionless
> throughout -- see ergun_B()'s docstring for why p_dim/t_dim's names are misleading.
> 
> Parameters
> ----------
> c : Case
> V : float
>     Dimensionless velocity V/v0.
> p_dim, t_dim : float
>     P/P0 and T/T0 (dimensionless), despite the parameter names.
> 
> Returns
> -------
> float
>     Dimensionless pressure gradient -d(P/P0)/d(Z/L).

**L1680**

> =============================================================================
> THE RHS
> =============================================================================

**L1684 · make_rhs()**

> Build the ODE right-hand side function for a Case.
> 
> Parameters
> ----------
> c : Case
> 
> Returns
> -------
> callable
>     rhs(t, y) -> dydt, y and dydt are ndarrays shape (6*c.N,)
>     ([y1, x1, P, T, Tw, x2], each length N).
> 
> Notes
> -----
> Per-cell work buffers (Pea, Peh, fy1, fP, fT, fv, rP, rT, dy1, dTw, dydt) are allocated
> once here and reused via closure across every rhs() call, instead of np.empty(N) inside
> rhs() itself -- avoids reallocating on every one of the many thousands of calls a solve
> makes. Safe since every buffer is fully overwritten before being read each call, and the
> returned dydt is copied by the caller (`ydot[:] = rhs(t, y)`), never retained.
> 
> Also maintains a persistent per-cell warm-start cache (w0, w1) for the IAST Newton solve,
> seeded from the previous call's converged values where both components are present and
> the solve converged, falling back to the analytic guess elsewhere. Only changes sweep
> count, never the converged answer (IAST's solution doesn't depend on the starting point).

**L1729**

> Diagnostic-only, added to investigate a real, reported issue (pure-Darcy,
> useErgunInertial=False, hitting SUNDIALS' CV_CONSTR_FAIL or running 7-14x slower than
> Ergun on the Zeolite 13X base case -- see run_case()'s own comment on this). Tracks the
> single largest |velocity| magnitude ergun_V() computes across every rhs() call in the
> whole solve, exposed as rhs.peak_v_abs so run_case() can report it regardless of
> whether the solve succeeds or fails -- doesn't touch any computational path, purely an
> extra assignment after fv is already computed, so it cannot change results or introduce
> a new failure mode. Confirming or ruling out an unexpectedly large Darcy velocity is the
> next concrete piece of evidence needed; a hunch (unbounded-until-VMAX linear velocity
> response outrunning the discretization) isn't a diagnosis without a number behind it.

**L1750**

> per-cell equilibrium / transport properties (vectorized)
> T floored to avoid aff_bar's exp(-dH/(R*T)) overflow for near-zero/negative trial T
> (CVODE's exploratory Newton steps can probe unphysical states); floored in
> dimensionless space first so this is a no-op under normal conditions.

**L1771**

> Update the warm-start cache: only for cells where both components are present AND
> the Newton solve actually converged there (pure/near-pure cells never converge --
> singular Jacobian -- so their w0/w1 would be garbage; leave those slots untouched).

**L1785**

> Force K to exactly 0 for a noble-gas (non-adsorbing) component: with its loading
> already forced to exactly 0 upstream (iast_solve_vec's inert guard), compute_MTC's
> ratio() floor (max(Q, 1e-12)) would otherwise divide by the tiny leftover Q against
> a real, non-tiny concentration C, driving K toward ~1e12 -- numerically meaningless
> (there's no real mass-transfer process to rate-limit for a species that never
> adsorbs) and a stiffness risk for the LDF ODE. K=0 makes dq/dt = K*(q*-q) = 0
> identically, which is exactly right: q stays at its initialized value (0) forever.

**L1797**

> ---- inlet half-cell (weighted / Robin-type BC, same for ADS and DES) ----

**L1803**

> ---- WENO reconstruction: vectorized interior (array slicing), matching the reference's
> OWN style (discretization_2comp.py vectorizes cells 2..N_grid-1 via alpha0_y1[1:-1]=...,
> keeping j=0 and j=N_grid-1 as separate explicit blocks) -- not a for-loop over all N,
> and not the ghost-cell reformulation used earlier in this file's history. weno_edge/
> weno_int are pure arithmetic and already work elementwise on arrays with no changes.

**L1820**

> ---- outlet half-cell (zero-gradient exit for y,T; fixed reference exit pressure) ----

**L1827**

> See peak_v_abs's own comment above (diagnostic only, doesn't affect any result).

**L1832**

> ---- solid-phase LDF rates and energy-balance groups: vectorized, no j-dependence in
> the FORMULA itself (only rP/rT/dy1/dTw below reference neighboring cells, which is
> where the boundary-vs-interior distinction actually matters) ----

**L1924**

> =============================================================================
> DRIVER  (sksundae CVODE, same call pattern as your reference main_file_2comp.py)
> =============================================================================

**L1928 · Result()**

> Container for post-processed solve output. Attributes set by run_case(); see
> result_to_json() for the full list.

**L1934 · result_to_json()**

> Serialize a Result into a JSON-safe dict for the FastAPI server / browser UI.
> 
> Parameters
> ----------
> r : Result
> input_params : dict, optional
>     Original request dict; echoed into meta for fields Case doesn't store (gas1/gas2
>     name strings).
> 
> Returns
> -------
> dict
>     {'out': {...}, 'meta': {...}}. out holds per-timestep arrays, each shape (n_out,):
>     time, tau, y1out, y2out, Pout, Tout, Twout, vout, q1out, q2out, T25, T50, T75, Tcustom.
>     meta holds scalar diagnostics: mode, mtcMode, gas1, gas2, comp1, comp2, Q_Feed, P0,
>     Lv0, mass_ads, v0, rho_g0, qsat1, qsat2, y_Feed, tProbePct, Dm_feed, Dl_feed, Pe_feed,
>     kappa, u_mf, u_super, fluidRatio, Ar_num, Re_mf, pi1, pi2, pi3, bt1, bt2, q1e, q2e,
>     q1_eq_start/end/swing, q2_eq_start/end/swing, mb1, mb2, mole_accum_1/2, q1_bt, q2_bt,
>     iastCheck, inputs.

**L1966**

> null, not NaN, when no probe was requested: json.dumps emits a bare NaN token that
> JSON.parse rejects outright. Same length as every other 'out' array either way.

**L2003**

> =============================================================================
> MASS BALANCE
> =============================================================================

**L2007 · mole_accumulation_for()**

> Bed-wide mole accumulation of one component (final minus initial).
> 
> Parameters
> ----------
> y_i_arr, y_f_arr : ndarray, shape (N,)
>     Initial/final gas-phase mole fraction profiles.
> x_i_arr, x_f_arr : ndarray, shape (N,)
>     Initial/final dimensionless solid-phase state profiles (q/qsat).
> P_i, P_f, T_i, T_f : ndarray, shape (N,)
>     Initial/final dimensionless pressure and temperature profiles.
> qsat : float
>     Saturation capacity [mol/kg] used to normalize x.
> c : Case
> 
> Returns
> -------
> dict with keys 'mole_accum' [mol], 'q_bt' [mol/kg].

**L2035 · flux_balance()**

> Rigorous inlet/outlet flux mass balance for the primary (large-net-change) component.
> 
> Parameters
> ----------
> mb : dict
>     Output of mole_accumulation_for() for this component.
> y_out_arr : ndarray, shape (n_out,)
>     Outlet mole fraction time series.
> y_in : float
>     Inlet (feed) mole fraction.
> P_0p5_t, T_0p5_t : ndarray, shape (n_out,)
>     Dimensionless inlet half-cell pressure/temperature time series.
> v_out, P_out_dimless, T_out_dimless : ndarray, shape (n_out,)
>     Dimensionless outlet velocity/pressure/temperature time series.
> t : ndarray, shape (n_out,)
>     Time [s].
> c : Case
> 
> Returns
> -------
> dict
>     mb's keys plus 'n_in', 'n_out' [mol], 'err_pct'.

**L2073 · breakthrough_loading_check()**

> Convergence-to-equilibrium check for the secondary (small-net-change) component:
> compares final bed-average loading against the isotherm's equilibrium prediction.
> 
> Parameters
> ----------
> x_f_arr : ndarray, shape (N,)
>     Final dimensionless solid-phase state profile.
> qsat : float
>     Saturation capacity [mol/kg].
> q_eq_target : float
>     Equilibrium loading [mol/kg] at the composition the run is trending toward
>     (c.q1_eq_end or c.q2_eq_end).
> c : Case
> 
> Returns
> -------
> dict with keys 'q_breakthrough', 'q_eq_target' [mol/kg], 'err_pct'.

**L2096**

> In des mode the target can legitimately be 0 (the component is driven off completely),
> and a bare /abs(q_eq_target) then puts Infinity into the Mass Balance table.

**L2103 · build_uniform_stencil_jacobian_sparsity()**

> Build a Jacobian sparsity pattern for a uniform axial stencil applied to all variables.
> 
> Parameters
> ----------
> N_grid : int
>     Number of axial grid cells.
> n_vars : int
>     Number of state variables per cell.
> stencil : tuple of int
>     Axial offsets a cell's equations depend on.
> 
> Returns
> -------
> scipy.sparse.csr_matrix, shape (n_vars*N_grid, n_vars*N_grid)
>     Boolean sparsity pattern.

**L2139 · build_constraints()**

> Build CVODE constraints_idx/constraints_type for the state layout
> [y1 | x1 | P | T | Tw | x2], each block length N_grid.
> 
> Parameters
> ----------
> N_grid : int
>     Number of axial grid cells.
> 
> Returns
> -------
> constraints_idx : ndarray[int32], shape (6*N_grid,)
> constraints_type : ndarray[int32], shape (6*N_grid,)
>     Codes: 1 -> y[i]>=0, 2 -> y[i]>0 (sksundae convention).

**L2167 · run_case()**

> Build a Case, solve it via sksundae CVODE, and return post-processed results.
> 
> Parameters
> ----------
> mode : {'ads', 'des'}
> preset : dict
>     Base parameter dict, e.g. ZEOLITE13X_PRESET.
> N_grid : int
> t_run : float
>     Run duration [s].
> rtol, atol : float
>     CVODE tolerances.
> overrides : dict, optional
>     Any build_case() input to override, e.g. {'r_p': 5e-4, 'Q_Feed': 4.0}.
> 
> Returns
> -------
> Result
> 
> Notes
> -----
> Prints a timestamped stage log (sim started / sim ended / graph data acquired / full
> complete) to stdout so a long-running request's progress is visible in the server console.
> The "sim ended" line includes nfev/njev (CVODE's own RHS/Jacobian evaluation counts) and
> average time per rhsfn call, for diagnosing whether a slow solve is due to a high step/
> evaluation count (stiffness/conditioning) or high per-call cost.

**L2209**

> some solvers mutate the array passed to solve() in place; keep a
> pristine copy for the mass-balance initial-state profile below

**L2216**

> len==2: sksundae saves output at its own internally-chosen adaptive steps, not at
> fixed points -- do not change to np.linspace(...).

**L2224**

> Raised from 5000: that ceiling is a function of how many internal steps the whole
> integration needs, which scales with t_run, so a long run could exhaust it partway
> and return a solution covering only part of the requested span -- charts, Raw Data
> and the CSV export would then all silently stop early at whatever time it reached,
> with no error anywhere. The completeness check after solve() below now catches that
> case regardless; this makes it far less likely to be hit in the first place. It is
> a ceiling, not a target -- a well-behaved run never approaches it, so raising it
> costs nothing and does not loosen any accuracy control (rtol/atol are unchanged).

**L2233**

> Investigated as a candidate fix for a real, reported failure (pure-Darcy,
> useErgunInertial=False, on the Zeolite 13X base case: SUNDIALS' CV_CONSTR_FAIL,
> "unable to satisfy inequality constraints", at t=0.1165 dimensionless tau; even
> runs that didn't outright fail took 7-14x longer than the equivalent Ergun run).
> Hypothesis was that 1e-5 is fine for Ergun's self-limiting sqrt(pressure-gradient)
> velocity response but too large for Darcy's unbounded-until-VMAX linear one.
> DISPROVEN: the user had already been running with 1e-7 (not the original 1e-5)
> when the failures above were observed, so this was never actually the cause.
> Left at the original 1e-5 -- lowering it demonstrably doesn't help, and a smaller
> value with no evidence behind it isn't worth the (small) extra conservatism cost
> on every other run.

**L2251**

> SUNDIALS' own inequality-constraint enforcement (build_constraints(): y1/x1/x2>=0,
> P/T/Tw>0) was the actual, confirmed cause of the pure-Darcy slowdown/failure above --
> NOT the VMAX clip (a separate, already-applied change: see clip_ergun_v()'s docstring)
> and NOT first_step (already disproven above). Confirmed directly by the user disabling
> constraints entirely and re-running the same Darcy base case: 284.09s with constraints
> (nfev=85215, njev=1922) vs 84.26s without (nfev=13909, njev=1029) -- peak velocity
> identical (26.11 m/s, itself well under VMAX=100, confirming the earlier VMAX theory
> was never the actual mechanism, just a harmless change) either way, so removing
> constraints changes how CVODE navigates the same trajectory, not the trajectory
> itself. CVODE's own constraint mechanism repeatedly rejects and retries with a smaller
> step whenever a proposed step would (even momentarily, even for a state variable that
> would self-correct on the next step) cross a >=0/>0 boundary -- exactly this kind of
> rejection cascade is consistent with nfev jumping 6x and njev nearly doubling with no
> change in the underlying answer (y1_out final: 0.249186 vs 0.249187, i.e. the same to
> 5 decimal places). Only applied for pure Darcy (c.use_inertial=False) -- Ergun was
> never reported to have this problem, so its behavior (constraints still enforced) is
> left untouched rather than changing something that wasn't broken. Safety consideration:
> removing this SUNDIALS-level check does not remove all protection against a state
> variable actually going meaningfully negative -- make_rhs() already clips y1 to [0,1]
> internally (np.clip(y1v, 0.0, 1.0)), and the isotherm/IAST/MTC code floors its own
> inputs independently throughout (np.maximum(..., 1e-10) and similar, confirmed by
> reading it directly) -- SUNDIALS' constraints were an ADDITIONAL layer on top of
> these, not the only one, so removing them for Darcy is not removing all safety nets.

**L2306**

> shape (n_out, 6N) or (6N, n_out) depending on sksundae version

**L2308**

> Completeness check. success=True only means the solver did not report an error -- it
> does not promise the solution actually spans the requested interval. A solver that
> stops early (max_num_steps exhausted being the realistic way) returns a SHORT but
> otherwise valid array, and every consumer downstream -- charts, Raw Data table, CSV
> export, mass balance -- would treat that truncated span as the whole run and show a
> simulation that silently ends before t_run with nothing flagged. Fail loudly instead.

**L2340**

> Outlet velocity ratio v/v0, from the exit-face Ergun relation (same as JS post-processing).

**L2347**

> Axial temperature probes at fixed 25/50/75% bed positions plus a UI-configurable custom
> position -- matches the JS tool's out.T25/T50/T75/Tcustom exactly (same index formulas),
> needed for the "Reading the charts" thermal-wave-lag visualization. This was entirely
> missing from the port until the FastAPI server needed to reproduce the full UI response.

**L2366**

> ---- Mass balance: calls the standalone, independently-testable functions above ----
> Matches main_file_2comp.py's mass-balance code exactly (see the CORE-3 log.md entry).

**L2374**

> Inlet half-cell time series P_0.5(t)/T_0.5(t) -- genuinely time-varying (NOT the constant
> shortcut the previous version of this code used). Same half-cell BC formula make_rhs uses
> internally (see P_0p5/T_0p5 there), applied here to the SAVED cell-0 values across every
> output time point, matching main_file_2comp.py's own P_0p5/T_0p5 arrays exactly.

**L2384**

> Raw DIMENSIONLESS outlet time series (P/P0, T/T0) -- NOT r.P_out/r.T_out, which are
> already converted to Pa/Celsius for display and would double-count P0/T0 if reused here.

**L2392**

> Component 1 (the strongly-changing species either mode): full flux-balance, matching
> main_file_2comp.py's CO2 treatment.

**L2397**

> Component 2 (starts already saturated at the old composition, only shifts as Component 1
> vacates/occupies sites): convergence-to-equilibrium check instead, matching
> main_file_2comp.py's N2 treatment -- flux-balance's mole_accum-only denominator blows up
> here (50%+ "error" with nothing physically wrong) since Component 2's net change is small.

**L2408**

> Second reference point: equilibrium at the bed's actual final T, not just isothermal
> T_feed. These differ whenever T_amb != T_feed (wall heat loss continues after
> breakthrough) -- kept alongside the isothermal metric above since both are meaningful,
> just at different points in the run's timeline.

**L2427**

> IAST cross-check: dynamic (LDF) loading in the last cell at t_run, vs. the IAST equilibrium
> loading at that cell's own final P, T, y. Not an error metric by itself -- it measures how
> far the solid is from equilibrium when the run ends (zero for a saturated ADS run, non-zero
> for an incomplete DES run where the LDF is still chasing a moving target).

**L2446**

> =============================================================================
> PRESETS
> =============================================================================

**L2455**

> Cp_gas is MOLAR [J/(mol.K)] everywhere in this engine (Cp_ads is set equal to it at
> build_case, and the omega-2 group divides by R*T, which only balances on a molar
> basis). 1010 is air's MASS-basis Cp in J/(kg.K) -- ~33x too large here, and outside
> the (0, 1000] range bt_server enforces on the same field, so this preset could not
> be POSTed to the server it ships with. The same slip was already caught and fixed in
> ACTIVATED_CARBON_PRESET and CALF20_PRESET, which inherited it from this line; this is
> the original. 30.7 J/(mol.K) matches the UI's own Zeolite 13X preset
> (static/js/03-presets.js, zeolite13x.matProps.Cp_gas), which is what every
> interactive run has actually been using.

**L2476**

> These match isotherm_2comp.py's actual delH1/delH2 formulas -- see isosteric_heat() docstring.

**L2486**

> rho_s, Cp_s, epsilon_p, tort, r_p (=dp/2): Table 1 ("Properties of the adsorbent"),
> Dantas et al. (2011), Chem. Eng. J. 169, 11-19, doi:10.1016/j.cej.2010.08.026 -- the
> same paper the comp1/comp2 Toth parameters below are from (its Table 8). Previously
> silently inherited Zeolite 13X's values via the dict comprehension above, which is
> physically wrong -- activated carbon and zeolite are different materials with
> different density/heat capacity/pore structure.

**L2493**

> Cp_gas: also was silently inherited from Zeolite13X_PRESET's own Cp_gas=1010 above
> (itself a known, separately-flagged mass-basis-not-molar issue) rather than being
> computed for this preset's own y_Feed=0.15 -- a 33x error, found during a later bug
> audit pass. Computed via cp_gas_mixture(0.15, 'CO2', 'N2', T_Feed) at this preset's
> own (inherited) T_Feed=23.1C.

**L2503**

> TOTH's own dH IS already a constant per the isotherm fit (isostericHeat's
> default branch for non-DSL/TYPEV models just returns p['dH']), so
> 'const' with the same value reproduces the JS tool's 'auto' mode exactly
> for this preset -- see the isostericHeat() JS source comment on this.

**L2511**

> CALF-20 (a hydrophobic, commercialized MOF), from Nguyen, T.T.T., Lin, J.-B., Shimizu,
> G.K.H., Rajendran, A. (2022), "Separation of CO2 and N2 on a hydrophobic metal organic
> framework CALF-20," Chem. Eng. J. 442, 136263, doi:10.1016/j.cej.2022.136263 -- its own
> Table 2 ("Dynamic column breakthrough parameters for CALF-20"), material properties only.
> Column geometry (L, d_in, d_out, adsorbent mass) from that table deliberately NOT used here
> -- this preset keeps Zeolite 13X's column geometry/operating conditions, swapping in only
> CALF-20's own material/transport properties, same pattern as ACTIVATED_CARBON_PRESET above.

**L2522**

> matches the paper's own "15% CO2 : 85% N2" run (Fig. 5/6)
> rho_s "measured", Cp_s "fitted": Table 2. epsilon (bed voidage) "measured", epsilon_p
> "assumed", tort "assumed": Table 2. mu, k_z (fitted), h_in/h_out (fitted): Table 2.

**L2527**

> Cp_gas: Table 2 gives NIST-sourced Cp per species in MASS basis [J/(kg.K)] --
> CO2=841, N2=1040 -- but bt_engine.py's own energy balance needs MOLAR (see om2's
> division by the universal gas constant R_GAS, which is inherently molar; this is the
> same Cp_gas/Cp_ads unit issue extensively debugged elsewhere in this codebase's history
> -- see log.md). Converted here to molar (x M) and mole-fraction-mixed at y_Feed=0.15:
> 0.15*(841*44.0095/1000) + 0.85*(1040*28.0134/1000) = 30.32 J/(mol.K). Cross-checked
> against shomate_cp(): CO2 841->37.01 vs NIST-Shomate 37.12; N2 1040->29.13 vs 29.12 --
> both agree to within 0.3%, confirming both this table and shomate_cp() independently.

**L2536**

> Isotherm (comp1=CO2, comp2=N2): the same parameters bt.html's own "calf20_co2n2" preset
> already uses (per your own confirmation this is the same material/fit, not re-derived
> here). Cited there to Nguyen et al. (2022), Chem. Eng. J. 452, 139550 -- a companion
> paper by the same group, not the 136263 paper this preset's other properties and the
> validation dataset come from. basis='concM3' (mol/m^3) matches that preset exactly --
> b0/d0 are NOT directly comparable to a 'bar'-basis fit without this being set correctly.

**L2552**

> =============================================================================
> VERIFICATION SUITE -- each subsystem checked independently, in isolation
> =============================================================================
> python bt_engine.py --verify inputs           # build_case()'s derived quantities
> python bt_engine.py --verify isotherms        # all 11 MODELS: q/psi sanity
> python bt_engine.py --verify heat             # isosteric_heat's 3 modes
> python bt_engine.py --verify iast             # 2-component IAST vs pure endpoints
> python bt_engine.py --verify discretization   # WENO reconstruction
> python bt_engine.py --verify transport        # compute_Dm vs an external literature value
> python bt_engine.py --verify rhs              # RHS finiteness + pure-guard regression check
> python bt_engine.py --verify mass_balance     # <- the one that was never actually checked
> python bt_engine.py --verify all              # everything above (no full sksundae solve)
> python bt_engine.py                           # full ADS+DES smoke test (needs sksundae)
> 
> Each verify_*() function is self-contained: it builds whatever inputs it needs and does not
> depend on any other verify_*() having run first, so a failure points at exactly one subsystem.

**L2579 · verify_inputs()**

> Check build_case()'s derived quantities for internal self-consistency.

**L2605 · verify_isotherms()**

> Check all 11 isotherm models: q/psi finite, non-negative, monotone non-decreasing in P.

**L2639 · verify_heat_of_adsorption()**

> Check isosteric_heat()'s three modes (const, linearQ, auto) against their definitions.

**L2664 · verify_iast()**

> Check IAST reduces exactly to the pure-component isotherm at y1=0/1, sane in between.

**L2693 · verify_enumerations()**

> Enumerated fields select a physical model by name, so a typo is worse than a bad number:
> it silently computes something else. These assert the accepted sets, and that the engine's
> sets still match what the UI can produce.

**L2718**

> The engine's isotherm set must still equal what the UI offers, or a model a user can pick
> in the browser is one the server will reject.

**L2731**

> Every declared isotherm must actually build a Case and produce a finite RHS.

**L2751**

> Every server-side bound must name a field that actually appears in a payload, or the rule
> is dead and that field has no server-side check at all. The preset is the authority on
> payload spelling: build_case() reads exactly these keys. This caught 'L', 'eps' and
> 'eps_p' -- three rules that could never fire against 'L_column', 'epsilon', 'epsilon_p'.

**L2770**

> Inert carriers must not adsorb, whatever isotherm the case carries.

**L2781 · verify_discretization()**

> Check WENO reconstruction against analytically-known cases (constant, linear input).

**L2792**

> Regression: the smoothness weights once used the signed difference, so a face where
> up1 - u0 == -_EPS_W divided by exactly zero and returned NaN. ADS mode starts with
> y1 == 0 and the cells ahead of the front pass through that band on every solve.

**L2806**

> And the weights must not flip sign or leave the local range there either.

**L2813 · verify_transport()**

> Check compute_Dm against an external literature reference value (CO2/N2 diffusivity).

**L2824 · verify_rhs()**

> Check the RHS returns a finite vector of correct length at the ADS initial condition,
> and that the pure-component IAST guard is exercised there (y1=0 in every cell).

**L2842 · verify_mass_balance()**

> Check mole_accumulation_for() against a hand-built analytic case, then run a real
> scipy BDF solve (both modes, two grid sizes) and check flux_balance()'s closure error.

**L2857**

> Every preset ships a MOLAR Cp_gas and must survive the server's own bounds, or the
> engine's presets and the server that serves them disagree about what the field means.

**L2878**

> The C2 check asks whether the bed reached equilibrium, so the run has to be long
> enough to get there. 300 s is ample for ads (the front clears in ~150 s) but des
> is still 60% short of the target at 300 s -- that was a too-short run being read
> as a failed mass balance, not a physics error.

**L2888**

> flux_balance integrates the outlet flux by trapezoid over whatever samples it
> is handed, so too coarse a grid shows up as a mass-balance 'error' that is
> really a quadrature artifact: on the 8000 s des case this term alone reads
> 3.2% at 400 samples, 0.78% at 2000 and 0.17% at 20000. Production does not
> have this problem -- CVODE returns its own adaptive steps, which cluster
> where the solution moves -- but a uniform reference grid has to be dense
> enough that quadrature is not what the check is measuring.

**L2896**

> LSODA, not BDF. BDF's dense finite-difference Jacobian cannot get off t=0 on this
> system -- the inlet pressure transient is ~8 dimensionless units in the first cell,
> and BDF drives the step below machine spacing before it completes one. LSODA starts
> non-stiff and switches, and walks straight through. That is a property of this
> stand-in integrator only; the shipped solver is CVODE with a sparse Jacobian.

**L2938**

> Compare against equilibrium at the bed's ACTUAL final temperature, which is what
> result_to_json reports as err_pct_actualT. c.q2_eq_end is the isothermal-at-T_feed
> target, and while the thermal wave is still relaxing the bed is nowhere near T_feed
> -- reading that gap as a mass-balance failure measures the heat of adsorption, not
> the numerics.

**L2985**

> =============================================================================
> SMOKE TEST / EXAMPLE  (full ADS+DES solve -- requires a real sksundae install)
> =============================================================================

## `bt_server.py`

**L0**

> bt_server.py -- local FastAPI server for the breakthrough simulator's offline viewer.
> 
> Runs the actual solve (bt_engine.py, via sksundae/SUNDIALS) as a real Python process on
> this machine. bt.html is a thin client: it POSTs input parameters as JSON, this computes
> the result and returns it for charting. No physics runs in the browser.
> 
> Usage:
>     pip install fastapi uvicorn numpy scipy --break-system-packages
>     pip install sksundae --break-system-packages   # the real solver, required for a solve
>     python bt_server.py
>     # open http://localhost:8000
> 
> bt_engine.py and bt.html must be in the same directory as this script.
> 
> No scipy fallback: bt_engine.py imports sksundae at module level and fails fast if it's
> missing. This server doesn't catch that and silently substitute scipy -- a user should
> know they don't have the real solver, not get a confusing failure on first simulate.
> 
> Packaged (.exe) mode: bt.html is read from PyInstaller's temp extraction dir (sys._MEIPASS)
> instead of the script's own directory -- see resource_path(). Auto-opens the browser on
> startup in that mode, waits for the port before opening the browser, and runs WINDOWED --
> no console window. Because a windowed build has no stdout, stderr or stdin at all, everything
> that used to go to the console is redirected to a log file (see _init_frozen_streams) and a
> startup crash is reported in a dialog instead of a console pause.
> 
> HARDENING (see CHANGELOG.md for the reasoning and how each was verified): input bounds on
> N_grid/t_run, a concurrency limit and a wall-clock timeout on solves, a parent-liveness
> watchdog in the solve subprocess so it can't outlive a forcibly-killed main app, a global
> crash handler so a packaged .exe never just flashes and vanishes on any startup failure, and
> friendly already-running detection instead of a raw port-bind traceback.

**L38 · _TimestampedStream()**

> Line-prefixing wrapper around the log file.
> 
> print() writes its text and its newline as separate calls, and tracebacks arrive as one
> multi-line blob, so the stamp is applied per line at a real line start rather than per
> write(). Unknown attributes delegate to the wrapped file: uvicorn's logging and anything
> else handed this stream can still ask it for isatty(), fileno(), encoding and so on.

**L80 · _write_run_banner()**

> One unmistakable separator per launch, so a support log can be read back to the run
> that matters instead of guessing where the previous one ended.

**L97 · _TeeStream()**

> Writes to a real console AND to the log file. A windowed build has no console and the
> file is the only sink; a normal `python bt_server.py` run has both, and the Advanced log
> view in the app reads the file either way. isatty/fileno delegate to the console so
> uvicorn's colour detection still sees a terminal when there is one.

**L130 · _init_frozen_streams()**

> In a windowed (--noconsole) PyInstaller build there is no console, so sys.stdout,
> sys.stderr and sys.stdin are all None. Python's print() silently no-ops against a None
> stdout, but uvicorn's logging attaches a StreamHandler to sys.stderr and third-party code
> is entitled to assume a real stream exists -- so rather than lose the output (and risk a
> handler blowing up on None), point both at a log file.
> 
> Returns the log path, or None when running with a console (a normal `python bt_server.py`
> run, or a --console build), where this does nothing at all.
> 
> Runs at import, which means the multiprocessing 'spawn' children re-run it too -- so a
> solve worker's traceback lands in the same log rather than vanishing.

**L146**

> Log beside the executable, in logs/ -- findable without knowing any platform's
> conventional log location, and it travels with the app when the folder is copied.
> Second candidate is the per-user location the platform expects, for when the install
> directory is read-only (Program Files, /Applications, /opt).
> Frozen: beside the executable. Source run: beside this script -- same relative place,
> so "the logs/ folder next to the thing you launched" is true in both cases, and the
> Advanced log view has a file to read whether or not the app is packaged.

**L155**

> macOS .app bundle: sys.executable is Foo.app/Contents/MacOS/Foo, so "beside the exe"
> would put logs INSIDE the bundle -- unwritable on a signed or quarantined app, and
> invisible to the user either way. Walk out to the folder containing the .app.

**L176**

> Bound the file rather than letting it grow for the life of the install.

**L188**

> Nowhere writable: a null sink still beats None, which is what breaks uvicorn.

**L190**

> A log that accumulates across runs is unusable without times and run boundaries: every
> print() in this app is bare text, so the raw file is one undifferentiated blob. Stamp
> each line as it is written rather than rewriting every call site.

**L197**

> Keep the console output exactly as it was and tee a copy into the file.

**L212 · _crash_handler()**

> Global safety net, installed before any other import. Without this, an uncaught
> exception ANYWHERE in this script -- including a failure importing fastapi/uvicorn
> themselves, before bt_engine's own import guard below even runs -- closes a packaged
> .exe's console window instantly: there's no terminal history to scroll back through, so
> the error is gone before anyone can read it and the app just looks broken. Print it and
> pause instead. Deliberately does nothing different for a normal `python bt_server.py`
> run (no frozen console to protect) beyond the default traceback that always printed.

**L225**

> A windowed build has no console to pause and no stdin to read, so the old
> input("press Enter") both showed nothing and raised. Report it where the user is
> actually looking: a dialog, naming the log file that has the full traceback.

**L280**

> Explicit 'spawn' on every platform, not the OS default ('fork' on Linux/Mac) -- 'fork' would
> inherit this process's open sockets/uvicorn state into the child; 'spawn' starts clean,
> matching Windows everywhere so it's tested the way it ships.

**L285**

> Input bounds -- matches the UI's own <input min="10" max="100"> on N_grid (bt.html), which
> is only a client-side hint: a direct API call, a hand-edited saved report, or a tampered
> request bypasses it entirely, so the server enforces it too. N_grid's floor is lower than
> the UI's (5 vs 10) to stay strictly permissive of anything the UI itself would ever send;
> t_run's ceiling (1e6 s, ~11.5 days of SIMULATED time -- not wall-clock) is far beyond any
> realistic breakthrough/desorption run, generous on purpose since simulated time and
> wall-clock solve time aren't the same thing and this is just a sanity ceiling.

**L295**

> Mirrors FIELD_RULES in static/js/05-ui-forms.js. The UI validates the same things, but it
> cannot be the only guard: a saved .json can be hand-edited, and /api/simulate is an open
> endpoint on this machine. Bounds here are deliberately a touch wider than the UI's, so
> anything the UI itself would send always passes.
> name: (min, max, label, exclusive_min, exclusive_max)

**L301**

> Keys are the names the CLIENT PUTS IN THE PAYLOAD, which are not always the DOM ids the
> browser-side rules use: the form's #L_column / #epsilon / #epsilon_p / #T_ambient become
> L_column / epsilon / epsilon_p / T_amb on the wire. This table previously read 'L', 'eps'
> and 'eps_p', none of which a payload ever contains, so column length, bed voidage and
> particle porosity had NO server-side bound at all -- a direct POST or a hand-edited case
> with epsilon=3 went straight into a solve. Mirrors FIELD_RULES in static/js/05-ui-forms.js;
> verify_enumerations() checks the two stay in step.

**L334 · _validate_body()**

> Every problem at once, not just the first: a caller fixing a hand-edited case should
> not have to discover its faults one round trip at a time.

**L340**

> absent means "use the preset's value", which is a legitimate request

**L368**

> Enumerated fields. A typo here does not fail -- it quietly selects a different physical
> model -- so it is checked by name, not just by range. Values come from bt_engine so the
> two cannot drift apart.

**L396**

> Concurrency limit -- without one, opening several browser tabs (or a buggy/scripted
> client) and clicking Run in each spawns that many simultaneous CVODE subprocesses with no
> ceiling, which can genuinely stress a modest machine (each solve is single-threaded but
> CPU- and memory-heavy). 2 is generous for normal single-user use (this app was never meant
> for concurrent multi-user load -- it binds to 127.0.0.1 only) while still bounding worst case.

**L404**

> Wall-clock ceiling on a single solve, independent of and in addition to the input bounds
> above and CVODE's own internal max_num_steps -- this is the real backstop: it catches ANY
> combination of inputs that ends up slow for a reason neither the bounds above nor CVODE's
> own step cap anticipated (stiff isotherm parameters, an unfortunate resistance-model
> combination, etc.), not just the specific cases already known to be risky. 15 minutes is
> far beyond what any legitimate case here should need.

**L413 · _parent_watchdog()**

> Runs in a background daemon thread INSIDE the solve subprocess. daemon=True on the
> Process object itself only guarantees cleanup if the PARENT exits normally (Python
> registers an atexit hook for that) -- it does nothing if the parent is killed outright
> (Task Manager "End Task", a crash, a BSOD). Without this, that leaves an orphaned Python
> process running a CVODE solve with nothing left to report the result to, consuming
> CPU/RAM indefinitely until the user notices it in Task Manager themselves.
> 
> multiprocessing.parent_process() is a portable, OS-level liveness check (not a message
> or signal the parent has to send) -- it keeps working even if the parent died before it
> could clean up anything. os._exit(), not sys.exit(), because a normal Python-level exit
> can't interrupt CVODE's blocking C solve loop, but killing the whole process from a
> separate thread can. Verified directly (spawn a child with this watchdog, SIGKILL the
> parent, confirm the child disappears within a few seconds) before relying on it -- and
> separately confirmed it does NOT self-terminate spuriously while the parent stays alive.

**L438 · _run_case_worker()**

> Runs the solve in a separate OS process so it can be killed outright -- CVODE's solve
> loop is C code with no Python-level cancellation flag, so only terminating the process
> can stop it mid-solve. Serializes to a plain JSON-safe dict here so the parent never
> needs to pickle bt_engine's own Result object across the process boundary.

**L453 · resource_path()**

> Bundled-resource path, whether running as a script or a frozen .exe (PyInstaller
> extracts --add-data files to sys._MEIPASS at runtime).

**L460**

> bt.html is markup only; its CSS/JS and the vendored KaTeX/SheetJS bundles are served from
> disk instead of being inlined (1.8MB -> 60KB). Mounted rather than routed one file at a time
> so adding a module needs no server change. html=False: a missing asset must 404 loudly, not
> silently fall back to an index page that then fails with an opaque JS error.

**L486 · _terminate_proc()**

> Escalating terminate -> timeout -> kill -> join. Shared by every path that needs to
> stop a solve subprocess early (client disconnect, wall-clock timeout, or the `finally`
> cleanup after either) so the same careful sequence doesn't get duplicated three times.

**L500 · simulate()**

> Runs run_case() with body as build_case() overrides on top of the named preset, and
> returns result_to_json()'s {out, meta} dict.
> 
> Runs the solve in a child process rather than calling run_case() directly on this
> coroutine: a synchronous, CPU-bound call inside an async def blocks the event loop
> entirely, which both defeats cancellation (the client's AbortController closes its side
> of the connection, but the server never gets a chance to notice) and freezes the whole
> server for every other request until the solve finishes. Polling request.is_disconnected()
> needs the event loop free to run periodically, which moving the compute off it provides.

**L522**

> Bounds checked before spawning anything, and before waiting on the concurrency
> semaphore below -- cheap, immediate rejection of an obviously-bad request rather than
> making it wait in line first. See the constants' own comments for why these numbers.

**L546**

> Drain every iteration, not just after the process exits: Queue.put() blocks
> if the payload doesn't fit the OS pipe buffer in one write (a modest run's
> JSON can be ~170KB, over the usual 64KB) -- waiting for is_alive()==False
> first deadlocks the child against a parent that's the only thing that can
> unblock it.

**L557**

> exited with nothing queued -- a real crash, not a caught exception

**L589 · _DropServerLogAccess()**

> Keep the Advanced log view from filling the log it is displaying.
> 
> The panel polls /api/serverlog every few seconds, and uvicorn writes an access line for
> every request -- so within minutes the file is mostly the panel reading the file, and the
> 600-line window the panel shows pushes the actual solver output off the top. Measured on a
> real run: 23 of 68 lines (34%) were the poll itself, growing ~15 lines/minute for as long
> as the panel stayed open. Filter those access records out; everything else is untouched.

**L614**

> uvicorn configures its loggers as it boots, so attach after that rather than at import.

**L618**

> =============================================================================
> BROWSER-LIFETIME TRACKING
> =============================================================================
> The app has no window of its own: the browser tab IS the app. Leaving a headless server
> running after the user closes that tab means an invisible process holding port 8000, its
> log file and ~200 MB of unpacked payload, which the user then has to find in Task Manager
> -- and which silently blocks the next launch and any attempt to rebuild.
> 
> HTTP cannot tell us "the browser closed", so the page proves it is alive instead:
> 
> page open   -> POST /api/heartbeat every HEARTBEAT_SECONDS with a per-tab id
> tab closing -> navigator.sendBeacon('/api/bye') removes that id immediately
> watchdog    -> when no id has been seen for CLIENT_TIMEOUT, and none has come back
> within EXIT_GRACE, ask uvicorn to shut down
> 
> The grace period is what makes a RELOAD safe: F5 fires the same "bye" as a close, and the
> reloaded page reconnects a second later with a fresh id, which cancels the pending exit.
> Several tabs are fine -- the last one to go triggers it. A browser that crashes never sends
> "bye" at all, which is exactly why the timeout, not the beacon, is the authority.
> 
> Set BT_NO_AUTOEXIT=1 to disable (useful when driving the server from a test harness).

**L640**

> how often the page checks in
> a tab unheard from this long is treated as gone
> ... and this much longer for a reload to reconnect
> never exit before the first tab has had a chance to connect

**L664 · bye()**

> sendBeacon target. Beacons arrive as a plain body, sometimes with no JSON content
> type, so parse defensively -- and never fail: the page is already gone and cannot react.

**L695**

> Browser never showed up (failed to launch, or opened on another machine).
> Don't linger forever as an invisible process.

**L713 · server_log()**

> Tail of the process log -- the output that a console build prints to the terminal.
> 
> Feeds the app's Advanced log view. The server binds 127.0.0.1 only, so this is reachable
> from this machine and nowhere else, and it exposes nothing the user could not read by
> opening logs/app.log in a text editor. Every solve worker appends to the same file
> (multiprocessing 'spawn' re-imports this module in the child), so the solver's own
> timings, step counts and tracebacks are all here, not just the parent's.

**L743 · validate_cp_gas()**

> Feed-condition mixture Cp [J/(mol.K)] via NIST Shomate data, for the UI's Cp_gas
> validator -- lets a person cross-check their entered value against a computed one rather
> than trust an unverified default. Fast, pure computation; runs directly on this
> coroutine's thread rather than needing the subprocess treatment /api/simulate requires.

**L762 · _port_in_use()**

> True if something is already listening on (host, port). Used to detect a second copy
> of this app being launched (e.g. double-clicking the .exe twice, or clicking a desktop
> shortcut while it's already running) BEFORE calling uvicorn.run(), so that case gets a
> friendly "already running, opening it" message and a clean exit instead of an
> OSError/traceback that looks like the app is broken.

**L777 · _wait_for_server_ready()**

> Polls via a real TCP connect attempt until (host, port) accepts connections or
> timeout elapses. Replaces guessing a fixed sleep before opening the browser / closing
> the browser -- a fixed sleep is either too short (opens the browser before
> uvicorn's actually ready, showing a connection-refused page the user has to manually
> refresh) or wastefully long, and either way doesn't adapt to how long startup actually
> takes on a given machine. Returns True if it became ready, False if it timed out.

**L797**

> Required before any multiprocessing use once frozen into a Windows .exe: 'spawn'
> re-launches the executable itself for each worker, and without this it re-runs the
> whole program from the top instead of just the worker function -- an infinite spawn
> loop. No-op on a normal `python bt_server.py` run.

**L820**

> Packaged build: no window of our own. The browser is the app's only surface, and it
> is opened as soon as the port actually accepts a connection rather than after a
> guessed sleep -- so the first page load always succeeds. There used to be a tkinter
> splash here to cover the unpack-and-boot gap; it was removed because a second window
> appearing and vanishing reads as a glitch, and the OS already shows its own
> launch feedback. tkinter is still bundled for the startup-failure dialog below,
> which is the one case where there would otherwise be no way to tell the user
> anything at all.

**L839**

> uvicorn.run() hides the Server instance, and the watchdog needs it to request a
> graceful shutdown (rather than killing the process out from under an in-flight
> response). Same defaults, just constructed explicitly.

## `build_exe.py`

**L0**

> build_exe.py -- preflight-checked PyInstaller build for the Breakthrough Simulator.
> 
>     python build_exe.py --check     verify everything, build nothing
>     python build_exe.py             verify, then build
>     python build_exe.py --onedir    build a folder instead of a single .exe (faster startup)
>     python build_exe.py --clean     delete build/, dist/, the .spec and __pycache__ first
>                                     (combine with --check to just clean and verify)
> 
> The preflight exists because the failure modes here are silent: a bundle that is missing
> static/js/07-tour.js still builds, still launches, still serves a page -- and that page is
> blank with a console error the end user will never look at. Every check below has either
> already happened to this project or is one line away from happening.

**L31**

> Window/taskbar/Explorer icon. Optional: a missing icon is a warning, not a failure --
> PyInstaller just falls back to its own default and the app still works.
> Windows wants .ico; macOS wants .icns. PyInstaller will try to convert one to the other,
> but only if Pillow is installed -- and it errors out if it is not, which would fail a Mac
> build for no good reason. Ship both and pick by platform. PyInstaller ignores --icon on
> Linux entirely, so it is not passed there.

**L40**

> Windows version resource. An executable with no CompanyName/ProductName is "Unknown
> publisher" in the SmartScreen dialog and scores worse with heuristic scanners, which weigh
> "anonymous binary" as a signal. Costs nothing and is not a substitute for signing.

**L45**

> Directories bundled wholesale. Each must exist and contain at least one file.

**L48**

> Third-party imports the packaged app needs at runtime. sksundae is not optional:
> bt_engine imports it at module level and fails fast without it, so an exe built in an
> environment that lacks it is dead on first Run.

**L53**

> uvicorn resolves its loop/protocol implementations by string at runtime, which PyInstaller's
> static analysis does not follow. Each is added only if it actually imports in this
> environment, so a version that renames or drops one cannot break the build.

**L66**

> Confirmed absent from every import in bt_engine.py / bt_server.py. Excluding them is
> harmless if they are not installed and saves real size if they are.

**L127 · check_asset_manifest()**

> Every /static and /vendor path bt.html references must exist on disk.
> 
> This is the check that matters most. bt.html is markup only; its twelve script modules
> and stylesheet are loaded by URL, so a renamed or forgotten file produces a bundle that
> builds and launches cleanly and renders an empty page.

**L158 · check_server_mounts()**

> bt_server.py must serve the asset directories, or bundling them achieves nothing.

**L171 · check_not_running()**

> A previous instance still running will block the build: PyInstaller cannot overwrite
> dist/BreakthroughSimulator.exe while it is executing, and on Windows it also keeps
> logs/app.log open. Closing the browser tab does not stop it -- the packaged build is a
> windowless server process.

**L193 · _icon_for_platform()**

> The icon PyInstaller should embed here, or None when this platform has no use for one.

**L225**

> Windows picks a different entry for the taskbar, Explorer's views and Alt-Tab. If
> the small ones are missing it downsamples 256 and the result looks muddy.

**L264 · check_engine_imports()**

> Import bt_engine for real. A syntax error or a missing constant surfaces here in two
> seconds instead of after a ten-minute build.

**L326 · clean()**

> Delete everything a build regenerates. Nothing here is a source file.
> 
> build/ alone reaches ~240 MB (it holds the collected scipy/sksundae payload), and a stale
> .spec is worse than large: PyInstaller writes it on every run, but if anyone later runs
> `pyinstaller BreakthroughSimulator.spec` directly they get whatever console/windowed setting
> was captured the LAST time -- which is how a windowed build quietly turns back into one with
> a console window. __pycache__ is included because a .pyc from a previous engine version sits
> next to the source and is the kind of thing people wonder about.

**L338**

> dist/ is expanded entry by entry so that dist/logs/ survives. That directory is runtime
> data, not a build artifact: it is written by RUNNING the app, last run's log is often the
> reason someone is rebuilding, and on Windows it is held open by any instance still
> running -- which used to abort this whole script with a PermissionError partway through,
> after build/ had already been deleted.

**L363**

> rmtree with an onerror handler leaves the tree partially removed rather than
> raising, so report what actually went.

**L398 · _note_locked()**

> shutil.rmtree onerror hook: record what was locked and keep going, instead of raising
> and leaving the clean half-done.

**L411**

> ';' on Windows, ':' elsewhere -- PyInstaller's --add-data separator

**L416**

> Windowed by default: an end user should not get a stray console window behind the
> app. bt_server.py redirects stdout/stderr to a log file when frozen without a
> console, so nothing is lost -- and --console is one flag away when debugging.
> PyInstaller only honours --windowed on Windows and macOS; on Linux it is a no-op
> and the binary is launched from a terminal anyway, so ask for --console there and
> avoid the warning.

**L428**

> UPX compression is one of the strongest antivirus false-positive triggers there is:
> a self-extracting compressed binary is what a packed dropper looks like. PyInstaller
> applies it silently whenever upx happens to be on PATH, so the same source can build
> clean on one machine and get quarantined from another. Turn it off explicitly --
> the size saving is small next to a 200 MB scipy payload and not worth the risk.

**L459**

> macOS --windowed also produces a .app next to the plain binary, and that bundle is what
> a Mac user actually double-clicks, so report it rather than only the raw executable.

**L508**

> --clean runs before the --check early-return, so `--clean --check` actually cleans.
> It used to be checked after, which made that combination silently do nothing.

## `verify_install.py`

**L0**

> Cross-platform install check for the Breakthrough Simulator.
> 
> Run this FIRST on any machine before trying to build or ship:
> 
>     python verify_install.py
> 
> It checks the interpreter, the dependencies, the source tree and the asset wiring, then
> actually boots the server on a spare port and exercises the real routes. Everything it
> reports is measured on this machine, not assumed. Exit status is 0 when the app is ready to
> run here, 1 otherwise, so it also works as a CI gate.
> 
> Nothing here is Windows-specific. The only platform differences it knows about are where a
> packaged build puts its log file and whether PyInstaller's --windowed flag does anything,
> both of which it reports rather than enforces.

**L229**

> Validation must reject a bad payload without running a solve.

---

# JavaScript

## `static/js/01-constants.js`

**L1**

> Global error net. Registered in the FIRST module so it is armed before anything else runs.
> In a packaged windowed build there is no console and no devtools: without this, an uncaught
> exception or a rejected promise is completely silent and the app just looks stuck. Capped so
> a fault inside a render loop reports once instead of burying the page in toasts.

## `static/js/05-ui-forms.js`

**L165**

> ── Input validation ────────────────────────────────────────────────────────────────────
> One rule per numeric field. gv() is a bare parseFloat, so an empty or malformed field
> yields NaN and used to travel all the way to the solver -- the tProbePct TypeError was
> exactly that. These rules are mirrored server-side in bt_server.py's FIELD_RULES: the UI
> cannot be the only guard, because a saved .json can be hand-edited and the API is open.
> [min, max, label, opts]  opts: {int, optional, exclusiveMin, exclusiveMax}

**L200**

> Q and v0 are alternatives; only the one the flow-mode toggle selects is part of this run.

**L210**

> Deliberately NOT gated on visibility: almost every field lives in a collapsed sidebar
> section, so an offsetParent check silently skipped most of the form and let a bad value
> through to the solver. Relevance is decided by fieldApplies(), not by what is on screen.

**L225**

> Relationships no single-field rule can express. Each would otherwise reach the solver as a
> geometrically impossible column and fail somewhere far less obvious.

**L232**

> r_p is entered in mm, r_in in m -- gatherSimParams does the 1e-3 conversion, so the
> comparison has to do it too or it compares millimetres against metres.

**L253**

> h = 0 is the single most misread setting in this form: it reads as "isothermal" and is in
> fact ADIABATIC -- the exotherm has nowhere to go, so the bed runs hotter, not flatter.
> Measured on the Zeolite 13X base case, N=30, t_run=12000 s:
> h [W/m2.K]      0      20     100     500    2000    1e4     1e5
> peak T [C]  103.9    93.6    72.9    41.1    28.0   23.3   solver fails
> so a near-isothermal run is h -> large, not h -> 0, and 1e5 is past what CVODE will take.

**L261**

> h_in = 0 decouples the wall entirely, so the bed is genuinely adiabatic and h_out stops
> mattering. h_out = 0 alone is a different, milder case: the wall still absorbs the
> exotherm into its own thermal mass, it just cannot shed it. The measured peaks differ
> accordingly (103.9 vs 93.5 C), so the two are not described with the same words.

## `static/js/06-ui-helpers.js`

**L227**

> ---------------------------------------------------------------------------------------
> Advanced (server process) log. Deliberately undiscoverable: no button, no menu entry, no
> mention in How To Use. Ctrl+Shift+Alt+L inside the app toggles it, and the choice is
> remembered per browser. It exists so that a support question ("it did nothing") can be
> answered with the solver's real output -- step counts, timings, tracebacks -- without
> shipping a console window to every user.
> ---------------------------------------------------------------------------------------

**L262**

> Only poll when there is actually someone looking: panel open, Logs tab showing,
> auto-refresh ticked, and the window not in a background tab. Each poll is a request
> the server would otherwise log, so an unattended one is pure noise.

**L293**

> Skip the rebuild when nothing changed: it would reset the user's scroll position and
> any text they were part-way through selecting.

**L356**

> The drawer and the credits modal both want the page behind them frozen. Each toggling the
> same class independently meant closing one released the lock while the other was still open,
> so the page scrolled behind an open drawer. Derive the lock from actual state instead.

**L411**

> A bad field is useless to point at if it sits inside a collapsed sidebar section.

## `static/js/07-tour.js`

**L89**

> The tour overlay sits below the credits modal, so starting one over the other would
> highlight steps the user cannot see. They are mutually exclusive modes.

## `static/js/08-sim.js`

**L98**

> The status line lives inside a sidebar section that is collapsed by default, so on its
> own it is invisible feedback: a bad upload looked like nothing happened at all. Say so
> where the user is looking, and open the section holding the detail.

**L255**

> Validate BEFORE touching any UI state: a rejected run should leave the previous results
> and the Run button exactly as they were, not blank the page and flip to "Running...".

**L265**

> Below 1060px the sidebar is an off-canvas drawer, so without this the user gets a
> toast naming a field that is translated off screen and cannot be reached.

## `static/js/12-main.js`

**L43**

> A field stays flagged until the next Run otherwise, which reads as "still wrong" while
> the user is typing the fix.

**L59**

> Escape dismisses the TOPMOST layer only. Closing everything at once meant dismissing the
> credits also collapsed the drawer the user had opened underneath them.

**L62**

> Undocumented: Ctrl+Shift+Alt+L reveals the raw server process log in the Logs tab.
> Checked before the Escape guard so it works with any layer open.

**L80**

> ---------------------------------------------------------------------------------------
> Tell the local server this tab is alive, so it can exit when the tab closes. The app has
> no window of its own -- without this the packaged build leaves an invisible process
> holding port 8000 and its log file, which the user then has to hunt down in Task Manager.
> The beacon makes closing instant; the heartbeat is what actually decides, so a browser
> that crashes without sending the beacon is still handled.
> ---------------------------------------------------------------------------------------

**L102**

> A backgrounded tab gets its timers throttled, so check in again the moment it returns.

**L106**

> pagehide covers the back/forward cache too, which beforeunload does not.

**L119**

> Restore the advanced log panel if this browser had it on. Wrapped: storage can throw.

---

# CSS

## `static/css/app.css`

**L10**

> The [hidden] attribute only sets display:none through the UA stylesheet, so ANY author
> display rule silently beats it. .modal-scrim{display:flex} did exactly that and left the
> credits modal rendered over the whole app. Make the attribute authoritative.

**L112**

> One chart per row. Two-up halved the plot width for no benefit: these are time series
> read along the x axis, so horizontal room is the whole point.

**L341**

> Chart sizing by viewport: the plot area is what the reader is actually looking at, so it
> takes the extra room a wider screen provides instead of leaving it as card padding.

**L380**

> A field rejected by validateInputs(): colour alone is not the only signal, the Logs tab
> and the toast both name the field and what is wrong with it.

**L395**

> Long citations and DOI URLs are unbreakable tokens; without this the credits table forces
> the modal body to scroll sideways.

**L407**

> Advanced log panel: the log file path shown next to the description, and a slightly
> denser line height than the app log because these lines are long and numerous.
