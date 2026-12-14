/* bt_core.h - the C engine: a port of bt_engine.py (right-hand side, case builder, CVODE driver, post-processing).
 * Every function names the bt_engine.py function it mirrors. Floating-point operation order follows the Python
 * source, so per-function results agree to the last bits and whole runs agree to the solver's own scatter.
 */
#ifndef BT_CORE_H
#define BT_CORE_H

#ifdef _WIN32
#define BT_API __declspec(dllexport)
#else
#define BT_API
#endif

#define BT_R_GAS     8.314463
#define BT_R_BAR_M3  8.314e-5
#define BT_R_BAR_L   8.314e-2
#define BT_EPS_W     1e-10

/* aff_bar basis */
enum { BT_BASIS_BAR = 0, BT_BASIS_KPA = 1, BT_BASIS_CONCM3 = 2, BT_BASIS_CONCL = 3 };

/* axial_dispersion model */
enum { BT_DISP_R76 = 0, BT_DISP_WICKE78 = 1, BT_DISP_WAKAO711 = 2, BT_DISP_EDWARDS79 = 3, BT_DISP_CUSTOM = 4 };

/* Case fields used by the Ergun / thermal Peclet helpers. */
typedef struct {
    int    use_inertial;
    double ergA, ergB0, rho_g0, VMAX;
    double P0, T0, eps, v0, L, Cp_gas, k_z;
} BtCase;

/* Isotherm models (MODELS dict) */
enum { BT_ISO_DSL = 0, BT_ISO_SSL, BT_ISO_TOTH, BT_ISO_LINEAR, BT_ISO_ANTILANG, BT_ISO_QUAD, BT_ISO_SSLF,
       BT_ISO_DSLF, BT_ISO_DSBET, BT_ISO_FREUND, BT_ISO_BET, BT_ISO_TYPEV, BT_ISO_SIPSH, BT_ISO_COUNT };

#define BT_TOTH_PSI_N 80

/* One component's isotherm: model + every parameter any model reads.
 * A key missing from the Python params dict is stored as NaN (sat_cap applies its p.get defaults). */
typedef struct {
    int    model, basis;
    double qs, b0, dH, t, c0, dH2, n, Ps, kH, dHH, nH, qsH, H;
    double qsb, qsd, d0, dHb, dHd, nb, nd;
    double bS0, dHbS, bL0, dHbL, dS0, dHdS, dL0, dHdL;
} BtIso;

BT_API int    bt_abi_version(void);

/* Primitives */
BT_API double bt_aff_bar(double b0, double dH, int basis, double T, double n);
BT_API double bt_clamp_q(double v);
BT_API double bt_clamp_q0(double v);
BT_API double bt_clamp_psi(double v);
BT_API double bt_weno_edge(double um1, double u0, double up1);
BT_API double bt_weno_int(double um1, double u0, double up1);
BT_API double bt_compute_Dm(double T_K, double P_Pa, double M1, double M2, double v1, double v2);
BT_API double bt_knudsen_Dm(double T_K, double M, double r_pore_nm);
BT_API double bt_axial_dispersion(int model, double Dm, double v_int, double dp, double eps,
                                  double mu, double rho_g_mass, double DL_custom);
BT_API double bt_wakao_film_coeff(double Dm, double Rp, double mu_gas, double C1, double C2,
                                  double M1, double M2, double v_super);
BT_API double bt_ergun_B(const BtCase *c, double p_dim, double t_dim);
BT_API double bt_ergun_V(const BtCase *c, double G, double p_dim, double t_dim);
BT_API double bt_clip_ergun_v(const BtCase *c, double v);
BT_API double bt_thermal_peclet(const BtCase *c, double p_dim, double t_dim);
BT_API double bt_ergun_DP(const BtCase *c, double V, double p_dim, double t_dim);

/* Isotherms */
BT_API double bt_q(const BtIso *p, double P, double T);
BT_API double bt_psi(const BtIso *p, double P, double T);
BT_API double bt_sat_cap(const BtIso *p);

/* Mixture equilibria. Arrays have n cells; masks are 0/1 bytes. */
BT_API int  bt_competitive_solve(const BtIso *c0, const BtIso *c1, int n,
                                 const double *y0, const double *y1, const double *Pt, const double *T,
                                 double *q0, double *q1);
BT_API void bt_iast2_solve_vec(const BtIso *c0, const BtIso *c1, int n,
                               const double *y0, const double *y1, const double *Pt, const double *T,
                               const unsigned char *check_mask, double tol, int max_sweeps,
                               const double *w0_guess, const double *w1_guess, const unsigned char *guess_valid,
                               double *qAds0, double *qAds1, double *w0, double *w1, unsigned char *converged);
BT_API void bt_iast_solve_vec(const BtIso *c0, const BtIso *c1, int n,
                              const double *y0, const double *y1, const double *Pt, const double *T,
                              const double *w0_guess, const double *w1_guess, const unsigned char *guess_valid,
                              double *qAds0, double *qAds1, double *w0, double *w1,
                              unsigned char *both, unsigned char *mixed_converged);

/* Heat of adsorption + mass-transfer coefficients */
enum { BT_HEAT_AUTO = 0, BT_HEAT_CONST = 1, BT_HEAT_LINEARQ = 2, BT_HEAT_ISOSTERIC = 3 };
typedef struct { int mode; double value, m, c; } BtHeat;

enum { BT_MTC_CONSTANT = 0, BT_MTC_MACROPORE = 1, BT_MTC_FILM = 2, BT_MTC_MICROPORE = 3, BT_MTC_COMBINED = 4 };
typedef struct {
    int    mode, res_film, res_macro, res_knudsen, res_micro, use_knudsen_solo;
    double Rp, eps_p, tort, mu, v_super, rho_s, r_pore;
    double Dc1, Rc1, Dc2, Rc2, M1, M2, kLDF1, kLDF2;
} BtMtc;

BT_API double bt_isosteric_heat(const BtIso *p, const BtHeat *h, double P_bar, double T, double q_star);
BT_API void   bt_compute_MTC(const BtMtc *m, double Dm, double T_K, double Q1, double Q2,
                             double C1, double C2, double *K1, double *K2);

/* Full right-hand side (make_rhs). State layout: [y1, x1, P, T, Tw, x2], each N long (var-major). */
enum { BT_ISOMODE_IAST = 0, BT_ISOMODE_COMPETITIVE = 1 };
/* Heat-transfer mode (bt_engine THERMAL_MODES). 0 = full bed/wall/ambient model; the others switch rhs terms off:
   insulated: no wall-to-ambient loss, wall ends zero-flux; adiabatic: no bed-to-wall loss, wall held;
   isothermal: dT = 0 and dP = rP (pressure balance without the thermal coupling), wall held. */
enum { BT_THERMAL_NONISO = 0, BT_THERMAL_INSULATED = 1, BT_THERMAL_ADIABATIC = 2, BT_THERMAL_ISOTHERMAL = 3 };
/* Molecular diffusivity (bt_engine DM_MODES): Fuller at each cell's T,P; Fuller once at feed T,P; user constant. */
enum { BT_DM_LOCAL = 0, BT_DM_FEED = 1, BT_DM_CUSTOM = 2 };

typedef struct {
    BtCase erg;                       /* use_inertial, ergA, ergB0, rho_g0, VMAX, P0, T0, eps, v0, L, Cp_gas, k_z */
    BtIso  comp[2];
    BtHeat heat[2];
    BtMtc  mtc;
    int    N, isotherm_mode, disp_model, inert1, inert2, thermal_mode, dm_mode, inlet_bc;   /* BT_THERMAL_*, BT_DM_*, BT_INLET_* */
    double dZ, M1, M2, v1, v2, r_p, mu, DL_custom;
    double rho_s, Cp_s, Cp_ads, eps_fac, h_in, r_in, qs0, Lv0, psi;
    double pi1, pi2, pi3, Tamb_s, PF_s, TF_s, vF_s, y_f, Dm_const;   /* Dm_const: D_m when dm_mode != LOCAL */
} BtRhsCase;

typedef struct BtRhs BtRhs;

BT_API BtRhs *bt_rhs_create(const BtRhsCase *c, int *err);   /* err: 0 ok, 1 N<3, 2 competitive needs SSL/DSL, 3 no memory */
BT_API int    bt_rhs_eval(BtRhs *r, double t, const double *y, double *dydt);
BT_API double bt_rhs_peak_v(const BtRhs *r);
BT_API int    bt_rhs_ncells(const BtRhs *r);
/* Test-only: seed != 0 multiplies every rhs input by (1 + amp*u), u uniform in [-1, 1) (xorshift64). 0 = off. */
BT_API void   bt_rhs_set_jitter(BtRhs *r, unsigned long long seed, double amp);
BT_API void   bt_rhs_get_cache(const BtRhs *r, double *w0, double *w1, unsigned char *valid);
BT_API void   bt_rhs_free(BtRhs *r);
BT_API const double *bt_rhs_debug(const BtRhs *r, const char *name);   /* test-only: work array by name, NULL if unknown */

/* ===== Case builder (build_case) ===== */
enum { BT_MODE_ADS = 0, BT_MODE_DES = 1 };
enum { BT_FLOW_Q = 0, BT_FLOW_V0 = 1 };
/* Inlet face: VELOCITY fixes v = v_F (Haghpanah 2013 Table 2); MOLAR fixes the molar inflow rho_g v = rho_g,F v_F
 * (a mass-flow controller), solved by BT_INLET_PASSES fixed-point passes on v = v_F (P_F/T_F) T/P at the face. */
enum { BT_INLET_VELOCITY = 0, BT_INLET_MOLAR = 1 };
#define BT_INLET_PASSES 4

/* Flat inputs: the preset/override dict, resolved by the caller (Python or JS). NaN = key absent / None. */
typedef struct {
    int    mode, N_grid, flow_mode, use_inertial, disp_model, isotherm_mode;
    int    inert1, inert2, use_knudsen_solo, thermal_mode, dm_mode, inlet_bc;
    double t_run, y_Feed, T_Feed_C, P_Feed_bar, T_amb, Q_Feed, v0_input;
    double L_column, r_in, r_out, epsilon, epsilon_p, r_p, tort, mu;
    double rho_s, Cp_s, Cp_gas, k_z, h_in, h_out, rho_w, Cp_w, k_w;
    double M1, M2, v1, v2;                     /* GASES[gas1/2]: mw, dv */
    double r_pore, Dc1, Rc1, Dc2, Rc2, kLDF1, kLDF2;
    double DL_custom, tProbePct, Dm_custom;    /* NaN = None */
    BtIso  comp[2];
    BtHeat heat[2];
    BtMtc  mtc;                                /* mode + resistance flags; physical fields are filled by bt_build_case */
} BtParams;

/* Every numeric attribute bt_engine's Case gets (names match Python), plus the struct bt_rhs_create needs. */
typedef struct {
    int    N, inert1, inert2, use_knudsen_solo, use_inertial, trace2, mode, isotherm_mode, disp_model, thermal_mode, dm_mode, inlet_bc;
    double y_Feed_input, y_Feed, dZ, t_run, L, r_in, r_out, eps, eps_p, r_p, tort, mu;
    double rho_s, Cp_s, Cp_gas, Cp_ads, k_z, h_in, h_out, rho_w, Cp_w, k_w, M1, M2, v1, v2;
    double r_pore, Dc1, Rc1, Dc2, Rc2, kLDF1, kLDF2, tProbePct, T_Feed_C, P_Feed_bar, T_amb, P_Feed, T_Feed;
    double qs0, qsat1, qsat2, Q_Feed, v0, P0, T0, VMAX, Dm_feed, dp_part, kappa, ergA, ergB0, rho_g0;
    double DL_custom, Dl_feed, Pe_feed, Ar_num, Re_mf, u_mf, u_super, fluid_ratio, eps_fac, psi;
    double pi1, pi2, pi3, Lv0, bed_csa, mass_ads, P_bar_feed, q1e, q2e, bt1, bt2, beta1, tau_run;
    double Tamb_s, PF_s, TF_s, vF_s, y_f, y2_feed, y1_0, x1_0, x2_0, q1_init, q2_init, P_0dim, T_0dim, Tw_0;
    double q1_eq_start, q2_eq_start, q1_eq_end, q2_eq_end, q1_eq_swing, q2_eq_swing;
    double dP_cell_rel;                        /* |Ergun dP| over one cell at feed / P (warn below 1e-6) */
    double Dm_custom;                          /* NaN unless dm_mode == BT_DM_CUSTOM */
    BtIso  comp[2];                            /* after the inert replacement */
    BtRhsCase rhs;                             /* ready for bt_rhs_create */
} BtCaseFull;

/* 0 ok; else an error code with bt_last_error() describing it (same conditions as build_case raises). */
enum { BT_CASE_OK = 0, BT_CASE_ERR_PROBE = 1, BT_CASE_ERR_ZERO_CAPACITY = 2, BT_CASE_ERR_COMPETITIVE = 3,
       BT_CASE_ERR_DISP = 4, BT_CASE_ERR_ISOMODE = 5, BT_CASE_ERR_GRID = 6, BT_CASE_ERR_DL = 7,
       BT_CASE_ERR_THERMAL = 8, BT_CASE_ERR_DM = 9 };
BT_API int         bt_build_case(const BtParams *p, BtCaseFull *c);
BT_API const char *bt_last_error(void);
BT_API double      bt_compute_qs0(const BtIso *c1, const BtIso *c2, double T_ref);
BT_API void        bt_isotherm_solve_scalar(int isotherm_mode, const BtIso *c0, const BtIso *c1,
                                            double y0, double y1, double Ptotal, double T, double *q0, double *q1);
BT_API void        bt_eq_loading(const BtCaseFull *c, double y1, double T_K, double *q1, double *q2);
BT_API void        bt_build_initial_condition(const BtCaseFull *c, double *y0);

/* ===== Jacobian set-up (bt_engine build_uniform_stencil_jacobian_sparsity / build_constraints,
 *       scipy.optimize._numdiff.group_columns, sksundae's colored finite-difference Jacobian) ===== */
BT_API int  bt_jac_nnz(int N);
BT_API void bt_jac_pattern_csc(int N, int *colptr, int *rowind);                 /* stencil -2..2, all 6 variables */
BT_API int  bt_group_columns(int n, const int *colptr, const int *rowind, const int *order, int *groups);
BT_API void bt_constraints(int N, double *conj);                                 /* 1: y >= 0, 2: y > 0 */
/* J(:, group) = (f(y + inc) - fy) / inc for every column group; Jdata in CSC order. work: 2*6N doubles.
 * conj NULL = no constraints. Calls bt_rhs_eval ngroups times (in group order), exactly as sksundae does. */
BT_API int  bt_fd_jacobian(BtRhs *r, double t, const double *y, const double *fy, const double *conj,
                           int ngroups, const int *groups, const int *colptr, const int *rowind,
                           double *Jdata, double *work);

/* ===== Solver driver: SUNDIALS 7.9.0 CVODE (BDF) with the band linear solver ===== */
typedef struct {
    double rtol, atol, first_step, min_step, max_step;
    long   max_num_steps;
    int    max_order, max_nonlin_iters, max_conv_fails;
    unsigned long long jitter_seed;   /* test-only: 0 = off (see bt_rhs_set_jitter) */
    double jitter_amp;
    double max_record_mb;             /* memory budget for the recorded trajectory in MB; <=0 = none */
    double max_wall_s;                /* whole-run wall-clock budget in seconds; <=0 = none */
    int    stab_lim_det;              /* 1 (default) = CVODE BDF stability limit detection (CVodeSetStabLimDet) */
    int    stall_order;               /* on a stall (BT_STALL_STEPS steps advancing < BT_STALL_FRAC of the run) re-init
                                         CVODE at the current state with this max order, once; 0 = off; default 4 */
} BtSolveOpts;

typedef struct {
    int    status;            /* 0 ok, else the CVODE/IDA flag or -1000 (setup) / -1001 (stopped early) / -1002 (non-finite) / -1003 (memory or time budget) */
    char   message[384];
    int    npoints, ngroups;
    long   nsteps, nfev, njev, nfev_jac, nlinsetups, netf, nni, ncfn;
    double peak_v, t_last;
    double t_order_cap;               /* run time [s] where stall_order took over; -1 = never */
} BtSolveInfo;

/* Defaults identical to run_case/sksundae: rtol 1e-6, atol 1e-9, first_step 1e-5, max_num_steps 500000,
 * max_order 5, max_nonlin_iters 3, max_conv_fails 10, min/max step 0 (none). */
BT_API void bt_solve_default_opts(BtSolveOpts *o);
/* Integrate [0, tau_run] recording every internal step (as sksundae with tspan = [0, tau_run]).
 * On success *tau (npoints) and *y (npoints x 6N, var-major rows) are malloc'd: free with bt_free. */
BT_API int  bt_solve_cvode(const BtCaseFull *c, const BtSolveOpts *o, double **tau, double **y, BtSolveInfo *info);
BT_API void bt_free(void *p);

/* ===== Post-processing (run_case after the solve) ===== */
enum { BT_REF_N_ACC = 0, BT_REF_N_IN = 1, BT_REF_N_OUT = 2 };

typedef struct {
    double mole_accum, q_bt, n_in, n_out, err_pct, closure_pct;
    int    closure_ref;                     /* BT_REF_*; comp 1 is always n_acc */
    double q_breakthrough, q_eq_target;     /* comp 2 loading check (NaN for comp 1) */
    double err_pct_actualT, q_eq_actualT, T_bed_final_C;
    double q_solid;                         /* adsorbed-phase change only, mol/kg (q_bt less the gas inventory) */
} BtMB;

typedef struct {
    int    np, N;
    double *t, *tau, *y1_out, *x1_last, *P_out, *T_out, *Tw_out, *x2_last, *q1_last, *q2_last, *v_out;
    double *T25, *T50, *T75, *Tcustom;      /* Tcustom all NaN when no custom probe */
    BtMB   mb1, mb2;
    double T_bed_final_C, q1_dynamic, q1_iast, q2_dynamic, q2_iast;
    int    trace2;
    double y1_min;                    /* most negative y1 recorded before (-1e-5, 0) was reported as 0 */
} BtResult;

/* Y: np x 6N variable-major rows (bt_solve_cvode output). Allocates the series; free with bt_result_free. */
BT_API int  bt_postprocess(const BtCaseFull *c, int np, const double *tau, const double *Y, BtResult *res);
BT_API void bt_result_free(BtResult *res);
/* numpy/scipy integration rules, exposed for the tests */
BT_API double bt_np_sum(const double *a, int n);
BT_API double bt_trapezoid(const double *y, const double *x, int n);
BT_API double bt_simpson(const double *y, const double *x, int n);
BT_API void   bt_linspace(double start, double stop, int n, double *out);

/* ===== Whole run in one call ===== */
/* build_case -> CVODE -> post-processing. Returns 0 ok; > 0 input error (bt_last_error()); < 0 solver failure
 * (info->message). On success *tau, *Y (np x 6N, variable-major) are malloc'd (free with bt_free) and res holds the
 * results (free with bt_result_free). On solver failure *tau/*Y hold the partial trajectory (free them too). */
BT_API int bt_run(const BtParams *p, const BtSolveOpts *o, BtCaseFull *c, BtResult *res, BtSolveInfo *info,
                  double **tau, double **Y);

/* y1 < 0 handling (bt_engine Y1_NEG_REFLECT): rhs reflection and the clamp applied to recorded states in bt_run */
BT_API void   bt_reflect_negative_y1(const BtRhsCase *c, int N, const double *y1v, const double *Pbar, const double *Pj,
                                     const double *Tj, double *Q1, double *Q2, double *Qm1, double *Qm2, double *C1, double *C2);
BT_API double bt_clamp_reported_y1(int N, int np, double *Y);

#define BT_STALL_STEPS 5000
#define BT_STALL_FRAC  1e-3

/* @@NEXT@@ */

#endif
