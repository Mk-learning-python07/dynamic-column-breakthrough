/* bt_case.c - case builder, scalar equilibria and initial state (bt_engine.py build_case and helpers).
 * Every function names the bt_engine.py function it mirrors; operation order follows the Python source. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <stddef.h>
#include "bt_core.h"

#define BT_P_STD 101325.0
#define BT_T_STD 273.15
#define BT_Y_FEED_MAX (1.0 - 1e-4)
#define BT_Y2_TRACE 1e-3
#define BT_PI 3.141592653589793

static char g_err[512];
const char *bt_last_error(void) { return g_err; }
static int fail(int code, const char *msg) { snprintf(g_err, sizeof g_err, "%s", msg); return code; }

/* Python builtin max/min(a, b): a unless b > a (b < a). */
static double py_max(double a, double b) { return (b > a) ? b : a; }
static double py_min(double a, double b) { return (b < a) ? b : a; }
static int is_inert(const BtIso *p) { double cap = bt_sat_cap(p); return !isnan(cap) && cap < 1e-9; }

/* compute_qs0: largest saturation capacity; LINEAR has none; both LINEAR -> larger Henry constant at T_ref. */
double bt_compute_qs0(const BtIso *c1, const BtIso *c2, double T_ref)
{
    int none1 = (c1->model == BT_ISO_LINEAR), none2 = (c2->model == BT_ISO_LINEAR);
    double cand1 = none1 ? NAN : bt_sat_cap(c1), cand2 = none2 ? NAN : bt_sat_cap(c2);
    if (none1 && none2) {
        double K1 = bt_aff_bar(c1->b0, c1->dH, c1->basis, T_ref, 1);
        double K2 = bt_aff_bar(c2->b0, c2->dH, c2->basis, T_ref, 1);
        return py_max(K1, K2);
    }
    if (none1) return cand2;
    if (none2) return cand1;
    return py_max(cand1, cand2);
}

/* iast2_solve (scalar): exactly 25 Newton iterations in w = ln P*, no early stop. */
static void iast2_scalar(const BtIso *c0, const BtIso *c1, double y0, double y1, double Pt, double T,
                         double *q0, double *q1)
{
    double qP0 = bt_q(c0, Pt, T), qP1 = bt_q(c1, Pt, T);
    double qS = (qP0 + qP1) != 0 ? (qP0 + qP1) : 1e-12;
    double w0 = log(py_max(y0 * Pt / (qP0 / qS), 1e-10));
    double w1 = log(py_max(y1 * Pt / (qP1 / qS), 1e-10));
    for (int it = 0; it < 25; it++) {
        double Ps0 = exp(w0), Ps1 = exp(w1);
        double ps0 = bt_psi(c0, Ps0, T), ps1 = bt_psi(c1, Ps1, T);
        double qs0 = bt_q(c0, Ps0, T), qs1 = bt_q(c1, Ps1, T);
        double x0 = y0 * Pt * exp(-w0), x1 = y1 * Pt * exp(-w1);
        double F0 = ps1 - ps0, F1 = x0 + x1 - 1;
        double det = ((-qs0) * (-x1) - qs1 * (-x0));
        if (det == 0) det = 1e-14;
        double b0 = -F0, b1 = -F1;
        double dw0 = (b0 * (-x1) - b1 * qs1) / det;
        double dw1 = ((-qs0) * b1 - (-x0) * b0) / det;
        double ms = py_max(py_max(fabs(dw0), fabs(dw1)), 1e-12);
        double dm = ms > 2 ? 2 / ms : 1.0;
        w0 += dm * dw0;
        w1 += dm * dw1;
    }
    double Ps0 = exp(w0), Ps1 = exp(w1);
    double x0 = y0 * Pt * exp(-w0), x1 = y1 * Pt * exp(-w1);
    double qF0 = bt_q(c0, Ps0, T), qF1 = bt_q(c1, Ps1, T);
    double qTi = x0 / py_max(qF0, 1e-12) + x1 / py_max(qF1, 1e-12);
    double qT = qTi > 0 ? 1 / qTi : 0.0;
    *q0 = x0 * qT;
    *q1 = x1 * qT;
}

/* iast_solve (scalar, two components): pure / inert branches, else iast2_solve. */
static void iast_scalar(const BtIso *c0, const BtIso *c1, double y0, double y1, double Pt, double T,
                        double *q0, double *q1)
{
    const double Y_MIN = 1e-12;
    int p0 = y0 > Y_MIN, p1 = y1 > Y_MIN;
    if (p0 + p1 <= 1) {
        int k = p0 ? 0 : (p1 ? 1 : 0);
        const BtIso *ck = k ? c1 : c0;
        double v = bt_q(ck, Pt, T);
        double q = isfinite(v) ? py_max(v, 0.0) : 0.0;
        if (is_inert(ck)) q = 0.0;
        *q0 = (k == 0) ? q : 0.0;
        *q1 = (k == 1) ? q : 0.0;
        return;
    }
    int inert0 = is_inert(c0), inert1 = is_inert(c1);
    if (inert0 || inert1) {
        int k_real = inert0 ? 1 : 0;
        const BtIso *cr = k_real ? c1 : c0;
        double qr = bt_q(cr, (k_real ? y1 : y0) * Pt, T);
        qr = isfinite(qr) ? py_max(qr, 0.0) : 0.0;
        *q0 = (k_real == 0) ? qr : 0.0;
        *q1 = (k_real == 1) ? qr : 0.0;
        return;
    }
    iast2_scalar(c0, c1, y0, y1, Pt, T, q0, q1);
}

/* isotherm_solve (scalar): competitive or IAST. */
void bt_isotherm_solve_scalar(int isotherm_mode, const BtIso *c0, const BtIso *c1,
                              double y0, double y1, double Ptotal, double T, double *q0, double *q1)
{
    if (isotherm_mode == BT_ISOMODE_COMPETITIVE) {
        bt_competitive_solve(c0, c1, 1, &y0, &y1, &Ptotal, &T, q0, q1);
        return;
    }
    iast_scalar(c0, c1, y0, y1, Ptotal, T, q0, q1);
}

/* eq_loading: loadings at feed pressure for gas y1 (pure q at y1 <= 0 or >= 1; inert loads 0). T_K NaN = T_Feed. */
void bt_eq_loading(const BtCaseFull *c, double y1, double T_K, double *q1, double *q2)
{
    double T = isnan(T_K) ? c->T_Feed : T_K;
    if (y1 <= 0) {
        *q1 = 0.0;
        *q2 = is_inert(&c->comp[1]) ? 0.0 : bt_q(&c->comp[1], c->P_bar_feed, T);
        return;
    }
    if (y1 >= 1) {
        *q1 = is_inert(&c->comp[0]) ? 0.0 : bt_q(&c->comp[0], c->P_bar_feed, T);
        *q2 = 0.0;
        return;
    }
    bt_isotherm_solve_scalar(c->isotherm_mode, &c->comp[0], &c->comp[1], y1, 1 - y1, c->P_bar_feed, T, q1, q2);
}

/* build_initial_condition */
void bt_build_initial_condition(const BtCaseFull *c, double *y0)
{
    int N = c->N;
    for (int j = 0; j < N; j++) {
        y0[j] = c->y1_0;
        y0[N + j] = c->x1_0;
        y0[2 * N + j] = c->P_0dim;
        y0[3 * N + j] = c->T_0dim;
        y0[4 * N + j] = c->Tw_0;
        y0[5 * N + j] = c->x2_0;
    }
}

/* build_case */
int bt_build_case(const BtParams *p, BtCaseFull *c)
{
    memset(c, 0, sizeof *c);
    g_err[0] = 0;
    if (p->N_grid < 3) return fail(BT_CASE_ERR_GRID, "N_grid must be >= 3");

    c->mode = p->mode;
    c->y_Feed_input = p->y_Feed;
    c->y_Feed = py_min(c->y_Feed_input, BT_Y_FEED_MAX);
    c->N = p->N_grid;
    c->dZ = 1.0 / c->N;
    c->t_run = p->t_run;
    c->L = p->L_column; c->r_in = p->r_in; c->r_out = p->r_out; c->eps = p->epsilon;
    c->eps_p = p->epsilon_p; c->r_p = p->r_p; c->tort = p->tort; c->mu = p->mu;
    c->rho_s = p->rho_s; c->Cp_s = p->Cp_s; c->Cp_gas = p->Cp_gas;
    c->Cp_ads = c->Cp_gas;
    c->k_z = p->k_z; c->h_in = p->h_in; c->h_out = p->h_out;
    c->rho_w = p->rho_w; c->Cp_w = p->Cp_w; c->k_w = p->k_w;
    c->M1 = p->M1; c->M2 = p->M2; c->v1 = p->v1; c->v2 = p->v2;
    c->comp[0] = p->comp[0];
    c->comp[1] = p->comp[1];
    c->inert1 = p->inert1;
    c->inert2 = p->inert2;
    BtIso inert_iso;
    memset(&inert_iso, 0, sizeof inert_iso);
    {
        double *f = &inert_iso.qs;
        for (size_t k = 0; k < (sizeof(BtIso) - offsetof(BtIso, qs)) / sizeof(double); k++) f[k] = NAN;
    }
    inert_iso.model = BT_ISO_SSL; inert_iso.basis = BT_BASIS_BAR;
    inert_iso.qs = 0.0; inert_iso.b0 = 1e-10; inert_iso.dH = 0.0;
    if (c->inert1) c->comp[0] = inert_iso;
    if (c->inert2) c->comp[1] = inert_iso;
    c->r_pore = p->r_pore; c->Dc1 = p->Dc1; c->Rc1 = p->Rc1; c->Dc2 = p->Dc2; c->Rc2 = p->Rc2;
    c->kLDF1 = p->kLDF1; c->kLDF2 = p->kLDF2;
    c->use_knudsen_solo = p->use_knudsen_solo;
    c->tProbePct = p->tProbePct;
    if (!isnan(c->tProbePct) && !(0.0 <= c->tProbePct && c->tProbePct <= 100.0)) {
        snprintf(g_err, sizeof g_err, "tProbePct=%g is out of range [0, 100]. Leave the custom T probe field blank "
                 "to omit it.", c->tProbePct);
        return BT_CASE_ERR_PROBE;
    }
    c->T_Feed_C = p->T_Feed_C; c->P_Feed_bar = p->P_Feed_bar; c->T_amb = p->T_amb;
    c->P_Feed = c->P_Feed_bar * 1e5;
    c->T_Feed = c->T_Feed_C + BT_T_STD;
    c->qs0 = bt_compute_qs0(&c->comp[0], &c->comp[1], c->T_Feed);
    if (c->qs0 <= 0)
        return fail(BT_CASE_ERR_ZERO_CAPACITY, "Both components have zero adsorption capacity -- at least one component "
                    "must actually adsorb. If one of these is meant to be a noble-gas carrier, set the OTHER gas to a "
                    "real adsorbing species.");
    c->qsat1 = c->qsat2 = c->qs0;
    if (p->flow_mode == BT_FLOW_V0) {
        c->v0 = p->v0_input;
        double Q_act_eq = c->v0 * BT_PI * pow(c->r_in, 2) * c->eps;
        c->Q_Feed = Q_act_eq / ((BT_P_STD / c->P_Feed) * (c->T_Feed / BT_T_STD) * 1e-3 / 60);
    } else {
        c->Q_Feed = p->Q_Feed;
        double Q_act = c->Q_Feed * (BT_P_STD / c->P_Feed) * (c->T_Feed / BT_T_STD) * 1e-3 / 60;
        c->v0 = Q_act / (BT_PI * pow(c->r_in, 2) * c->eps);
    }
    c->P0 = c->P_Feed; c->T0 = c->T_Feed;
    c->VMAX = 100.0;
    c->Dm_feed = bt_compute_Dm(c->T_Feed, c->P_Feed, c->M1, c->M2, c->v1, c->v2);
    c->dm_mode = p->dm_mode;
    if (c->dm_mode < BT_DM_LOCAL || c->dm_mode > BT_DM_CUSTOM)
        return fail(BT_CASE_ERR_DM, "dmMode must be one of ['custom', 'feed', 'local']");
    c->Dm_custom = (c->dm_mode == BT_DM_CUSTOM) ? p->Dm_custom : NAN;
    if (c->dm_mode == BT_DM_CUSTOM) {
        if (isnan(c->Dm_custom) || !(1e-9 <= c->Dm_custom && c->Dm_custom <= 1e-2)) {
            snprintf(g_err, sizeof g_err, "dmMode 'custom' needs Dm_custom between 1e-09 and 0.01 m2/s, got %g", c->Dm_custom);
            return BT_CASE_ERR_DM;
        }
        c->Dm_feed = c->Dm_custom;
    }
    c->dp_part = 2 * c->r_p;
    c->kappa = (4.0 / 150) * pow(c->eps, 2) * pow(c->r_p, 2) * c->P0 / (c->mu * c->v0 * c->L * pow(1 - c->eps, 2));
    c->ergA = 1 / c->kappa;
    double eps_conv_sq = pow(c->eps, 2);
    double erg_visc_geom = 1.75 * (1 - c->eps) / (pow(c->eps, 3) * c->dp_part);
    c->ergB0 = erg_visc_geom * eps_conv_sq * pow(c->v0, 2) * c->L / c->P0;
    double M_mix_feed = (c->y_Feed * c->M1 + (1 - c->y_Feed) * c->M2) * 1e-3;
    c->rho_g0 = c->P0 * M_mix_feed / (BT_R_GAS * c->T0);
    c->use_inertial = p->use_inertial;
    c->thermal_mode = p->thermal_mode;
    c->inlet_bc = p->inlet_bc;
    if (c->inlet_bc < BT_INLET_VELOCITY || c->inlet_bc > BT_INLET_MOLAR)
        return fail(BT_CASE_ERR_THERMAL, "inletBC must be one of ['molar', 'velocity']");
    if (c->thermal_mode < BT_THERMAL_NONISO || c->thermal_mode > BT_THERMAL_ISOTHERMAL)
        return fail(BT_CASE_ERR_THERMAL, "thermalMode must be one of ['adiabatic', 'insulated', 'isothermal', 'nonisothermal']");

    c->disp_model = p->disp_model;
    if (c->disp_model < BT_DISP_R76 || c->disp_model > BT_DISP_CUSTOM)
        return fail(BT_CASE_ERR_DISP, "dispModel must be one of ['custom', 'edwards79', 'r76', 'wakao711', 'wicke78']");
    c->DL_custom = (c->disp_model == BT_DISP_CUSTOM) ? p->DL_custom : NAN;
    if (c->disp_model == BT_DISP_CUSTOM && (isnan(c->DL_custom) || !(0.0 < c->DL_custom && c->DL_custom <= 1.0))) {
        snprintf(g_err, sizeof g_err, "custom D_L must be in (0, 1] m2/s, got %g", c->DL_custom);
        return BT_CASE_ERR_DL;
    }
    c->Dl_feed = bt_axial_dispersion(c->disp_model, c->Dm_feed, c->v0, 2 * c->r_p, c->eps, c->mu, c->rho_g0,
                                     c->DL_custom);
    c->Pe_feed = c->v0 * c->L / c->Dl_feed;
    c->isotherm_mode = p->isotherm_mode;
    if (c->isotherm_mode != BT_ISOMODE_IAST && c->isotherm_mode != BT_ISOMODE_COMPETITIVE)
        return fail(BT_CASE_ERR_ISOMODE, "isothermMode must be 'IAST' or 'competitive'.");
    if (c->isotherm_mode == BT_ISOMODE_COMPETITIVE)
        for (int k = 0; k < 2; k++)
            if (c->comp[k].model != BT_ISO_SSL && c->comp[k].model != BT_ISO_DSL) {
                snprintf(g_err, sizeof g_err, "Competitive isotherm mode only supports SSL/DSL, but comp%d is not. "
                         "Switch comp%d to SSL/DSL, or use IAST mode.", k + 1, k + 1);
                return BT_CASE_ERR_COMPETITIVE;
            }
    c->Ar_num = pow(c->dp_part, 3) * c->rho_g0 * py_max(c->rho_s - c->rho_g0, 1e-9) * 9.80665 / pow(c->mu, 2);
    c->Re_mf = sqrt(pow(33.7, 2) + 0.0408 * c->Ar_num) - 33.7;
    c->u_mf = c->Re_mf * c->mu / (c->dp_part * c->rho_g0);
    c->u_super = c->eps * c->v0;
    c->fluid_ratio = c->u_super / py_max(c->u_mf, 1e-12);
    c->eps_fac = (1 - c->eps) / c->eps;
    c->psi = BT_R_GAS * c->T0 * c->rho_s * c->eps_fac / c->P0 * c->qs0;
    c->pi1 = c->k_w / (c->rho_w * c->Cp_w * c->v0 * c->L);
    c->pi2 = 2 * c->r_in * c->h_in * c->L / ((pow(c->r_out, 2) - pow(c->r_in, 2)) * c->rho_w * c->Cp_w * c->v0);
    c->pi3 = 2 * c->r_out * c->h_out * c->L / ((pow(c->r_out, 2) - pow(c->r_in, 2)) * c->rho_w * c->Cp_w * c->v0);
    c->Lv0 = c->L / c->v0;
    c->bed_csa = BT_PI * pow(c->r_in, 2);
    c->mass_ads = c->rho_s * (1 - c->eps) * c->bed_csa * c->L;
    c->P_bar_feed = c->P_Feed / 1e5;
    bt_isotherm_solve_scalar(c->isotherm_mode, &c->comp[0], &c->comp[1], c->y_Feed, 1 - c->y_Feed, c->P_bar_feed,
                             c->T_Feed, &c->q1e, &c->q2e);
    double C1e = c->P_Feed * c->y_Feed / (BT_R_GAS * c->T_Feed);
    double C2e = c->P_Feed * (1 - c->y_Feed) / (BT_R_GAS * c->T_Feed);
    c->bt1 = c->Lv0 * (1 + c->eps_fac * c->q1e * c->rho_s / C1e);
    c->bt2 = c->Lv0 * (1 + c->eps_fac * c->q2e * c->rho_s / C2e);
    double qs1 = bt_sat_cap(&c->comp[0]);
    c->beta1 = (!isnan(qs1) && qs1 != 0 && qs1 > 0) ? (1 - c->q1e / qs1) : NAN;
    c->tau_run = c->t_run / c->Lv0;
    c->Tamb_s = c->T_amb / c->T0;
    c->PF_s = 1.0; c->TF_s = 1.0; c->vF_s = 1.0;
    c->y_f = (c->mode == BT_MODE_ADS) ? c->y_Feed : 0.0;
    c->y2_feed = 1.0 - c->y_Feed;
    c->trace2 = (c->mode == BT_MODE_ADS) && (c->y2_feed < BT_Y2_TRACE);
    if (c->mode == BT_MODE_ADS) {
        double q1i, q2i;
        bt_eq_loading(c, 0.0, NAN, &q1i, &q2i);
        c->y1_0 = 0.0; c->x1_0 = q1i / c->qsat1; c->x2_0 = q2i / c->qsat2;
        c->q1_init = q1i; c->q2_init = q2i;
    } else {
        c->y1_0 = c->y_Feed;
        c->x1_0 = c->q1e / c->qsat1; c->x2_0 = c->q2e / c->qsat2;
        c->q1_init = c->q1e; c->q2_init = c->q2e;
    }
    c->P_0dim = 1.0; c->T_0dim = 1.0; c->Tw_0 = c->Tamb_s;
    bt_eq_loading(c, c->y1_0, NAN, &c->q1_eq_start, &c->q2_eq_start);
    bt_eq_loading(c, c->y_f, NAN, &c->q1_eq_end, &c->q2_eq_end);
    c->q1_eq_swing = c->q1_eq_end - c->q1_eq_start;
    c->q2_eq_swing = c->q2_eq_end - c->q2_eq_start;

    /* struct for bt_rhs_create (same fields bt_core_bridge.rhs_case_to_struct fills from a Python Case) */
    BtRhsCase *r = &c->rhs;
    r->erg.use_inertial = c->use_inertial; r->erg.ergA = c->ergA; r->erg.ergB0 = c->ergB0; r->erg.rho_g0 = c->rho_g0;
    r->erg.VMAX = c->VMAX; r->erg.P0 = c->P0; r->erg.T0 = c->T0; r->erg.eps = c->eps; r->erg.v0 = c->v0;
    r->erg.L = c->L; r->erg.Cp_gas = c->Cp_gas; r->erg.k_z = c->k_z;
    r->comp[0] = c->comp[0]; r->comp[1] = c->comp[1];
    r->heat[0] = p->heat[0]; r->heat[1] = p->heat[1];
    r->mtc = p->mtc;
    r->mtc.Rp = c->r_p; r->mtc.eps_p = c->eps_p; r->mtc.tort = c->tort; r->mtc.mu = c->mu;
    r->mtc.v_super = c->eps * c->v0; r->mtc.rho_s = c->rho_s; r->mtc.r_pore = c->r_pore;
    r->mtc.Dc1 = c->Dc1; r->mtc.Rc1 = c->Rc1; r->mtc.Dc2 = c->Dc2; r->mtc.Rc2 = c->Rc2;
    r->mtc.M1 = c->M1; r->mtc.M2 = c->M2; r->mtc.kLDF1 = c->kLDF1; r->mtc.kLDF2 = c->kLDF2;
    r->mtc.use_knudsen_solo = c->use_knudsen_solo;
    r->N = c->N; r->isotherm_mode = c->isotherm_mode; r->disp_model = c->disp_model;
    r->thermal_mode = c->thermal_mode;
    r->inlet_bc = c->inlet_bc;
    r->dm_mode = c->dm_mode; r->Dm_const = c->Dm_feed;
    r->inert1 = c->inert1; r->inert2 = c->inert2;
    r->dZ = c->dZ; r->M1 = c->M1; r->M2 = c->M2; r->v1 = c->v1; r->v2 = c->v2; r->r_p = c->r_p; r->mu = c->mu;
    r->DL_custom = c->DL_custom; r->rho_s = c->rho_s; r->Cp_s = c->Cp_s; r->Cp_ads = c->Cp_ads;
    r->eps_fac = c->eps_fac; r->h_in = c->h_in; r->r_in = c->r_in; r->qs0 = c->qs0; r->Lv0 = c->Lv0; r->psi = c->psi;
    r->pi1 = c->pi1; r->pi2 = c->pi2; r->pi3 = c->pi3; r->Tamb_s = c->Tamb_s; r->PF_s = c->PF_s; r->TF_s = c->TF_s;
    r->vF_s = c->vF_s; r->y_f = c->y_f;
    c->dP_cell_rel = fabs(bt_ergun_DP(&r->erg, c->vF_s, c->PF_s, c->TF_s)) * c->dZ / c->PF_s;
    return BT_CASE_OK;
}
