/* bt_core.c - C port of the bt_engine.py rhs call tree. See bt_core.h. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "bt_core.h"

/* numpy np.maximum / np.minimum: a NaN in either argument gives NaN (C fmax would drop it). */
static double np_max(double a, double b) { if (isnan(a)) return a; if (isnan(b)) return b; return a > b ? a : b; }
static double np_min(double a, double b) { if (isnan(a)) return a; if (isnan(b)) return b; return a < b ? a : b; }

int bt_abi_version(void) { return 18; }

/* aff_bar: b0*exp(-dH/(R T)), rescaled to a bar^-n basis */
double bt_aff_bar(double b0, double dH, int basis, double T, double n)
{
    double bt = b0 * exp(-dH / (BT_R_GAS * T));
    switch (basis) {
    case BT_BASIS_KPA:    return bt * pow(100.0, n);
    case BT_BASIS_CONCM3: return bt / pow(BT_R_BAR_M3 * T, n);
    case BT_BASIS_CONCL:  return bt / pow(BT_R_BAR_L * T, n);
    default:              return bt;
    }
}

/* _clamp_q: non-finite or <= 0 -> 1e-8 */
double bt_clamp_q(double v) { return (isfinite(v) && v > 0) ? v : 1e-8; }

/* _clamp_q0: non-finite -> 0, else max(v, 0) */
double bt_clamp_q0(double v) { return isfinite(v) ? np_max(v, 0.0) : 0.0; }

/* _clamp_psi: non-finite -> 1e-8 */
double bt_clamp_psi(double v) { return isfinite(v) ? v : 1e-8; }

/* weno_edge: inlet face, ghost value um1 */
double bt_weno_edge(double um1, double u0, double up1)
{
    double a0 = (2.0 / 3.0) / pow(fabs(up1 - u0) + BT_EPS_W, 4);
    double a1 = (1.0 / 3.0) / pow(fabs(2 * (u0 - um1)) + BT_EPS_W, 4);
    double d  = 1 / (2 * (a0 + a1));
    return (a0 * (u0 + up1) + a1 * (4 * u0 - 2 * um1)) * d;
}

/* weno_int: interior face */
double bt_weno_int(double um1, double u0, double up1)
{
    double a0 = (2.0 / 3.0) / pow(fabs(up1 - u0) + BT_EPS_W, 4);
    double a1 = (1.0 / 3.0) / pow(fabs(u0 - um1) + BT_EPS_W, 4);
    double d  = 1 / (2 * (a0 + a1));
    return (a0 * (u0 + up1) + a1 * (3 * u0 - um1)) * d;
}

/* compute_Dm: Fuller binary molecular diffusivity [m2/s] */
double bt_compute_Dm(double T_K, double P_Pa, double M1, double M2, double v1, double v2)
{
    double s = pow(v1, 1.0 / 3.0) + pow(v2, 1.0 / 3.0);
    return 1.013e-2 * pow(T_K, 1.75) * sqrt((1 / M1) + (1 / M2)) / (P_Pa * pow(s, 2));
}

/* knudsen_Dm */
double bt_knudsen_Dm(double T_K, double M, double r_pore_nm)
{
    double r_cm = r_pore_nm * 1e-7;
    return 9700 * r_cm * sqrt(T_K / M) * 1e-4;
}

/* axial_dispersion. 'custom' range is checked in Python before the call. */
double bt_axial_dispersion(int model, double Dm, double v_int, double dp, double eps,
                           double mu, double rho_g_mass, double DL_custom)
{
    if (model == BT_DISP_CUSTOM) return DL_custom;
    double eddy = 0.5 * v_int * dp;
    switch (model) {
    case BT_DISP_R76:      return 0.7 * Dm + eddy;
    case BT_DISP_WICKE78:  return (0.45 + 0.55 * eps) * Dm + eddy;
    case BT_DISP_WAKAO711: return (20.0 / eps) * Dm + eddy;
    case BT_DISP_EDWARDS79: {   /* Ruthven Eq. 7.9, g1 0.73, beta 13, Pe_inf 2 */
        double vd = fabs(v_int) * dp;
        return 0.73 * Dm + 0.5 * vd * vd / (vd + 13.0 * 0.73 * Dm + 1e-300);
    }
    default: return NAN;
    }
}

/* wakao_film_coeff: Wakao-Funazkri film coefficient, Re on superficial velocity */
double bt_wakao_film_coeff(double Dm, double Rp, double mu_gas, double C1, double C2,
                           double M1, double M2, double v_super)
{
    double rho_g_mass = (C1 * M1 + C2 * M2) * 1e-3;
    double Sc = mu_gas / (rho_g_mass * Dm + 1e-15);
    double Re = 2 * Rp * rho_g_mass * fabs(v_super) / mu_gas;
    double Sh = 2 + 1.1 * pow(np_max(Re, 1E-6), 0.6) * pow(Sc, 1.0 / 3.0);
    return Sh * Dm / (2 * Rp);
}

/* ergun_B: inertial coefficient, 0 when the inertial term is off */
double bt_ergun_B(const BtCase *c, double p_dim, double t_dim)
{
    if (!c->use_inertial) return 0.0;
    return c->ergB0 * c->rho_g0 * np_max(p_dim, 1e-9) / np_max(t_dim, 1e-9);
}

/* ergun_V: solve A V + B V|V| = G for V */
double bt_ergun_V(const BtCase *c, double G, double p_dim, double t_dim)
{
    double B = bt_ergun_B(c, p_dim, t_dim);
    double g = fabs(G);
    double B_safe = (B > 1e-30) ? B : 1.0;
    double V_nl = (sqrt(pow(c->ergA, 2) + 4 * B_safe * g) - c->ergA) / (2 * B_safe);
    double V_lin = g / c->ergA;
    double V_mag = (B > 1e-30) ? V_nl : V_lin;
    return (G < 0) ? -V_mag : V_mag;
}

/* clip_ergun_v: clip to +-VMAX only when the inertial term is on (NaN passes through) */
double bt_clip_ergun_v(const BtCase *c, double v)
{
    if (!c->use_inertial) return v;
    return np_min(np_max(v, -c->VMAX), c->VMAX);
}

/* thermal_peclet */
double bt_thermal_peclet(const BtCase *c, double p_dim, double t_dim)
{
    double rho_g = p_dim * c->P0 / (BT_R_GAS * t_dim * c->T0);
    return c->eps * c->v0 * c->L * rho_g * c->Cp_gas / c->k_z;
}

/* ergun_DP */
double bt_ergun_DP(const BtCase *c, double V, double p_dim, double t_dim)
{
    return c->ergA * V + bt_ergun_B(c, p_dim, t_dim) * V * fabs(V);
}

/* ===================== Isotherms ===================== */

/* numpy np.sum over a contiguous row (n <= 128): 8 running sums, then the tail. Matches numpy bit for bit. */
static double np_pairwise_sum(const double *a, int n)
{
    int i;
    if (n < 8) {
        double res = 0.0;
        for (i = 0; i < n; i++) res += a[i];
        return res;
    }
    double r[8];
    for (i = 0; i < 8; i++) r[i] = a[i];
    for (i = 8; i < n - (n % 8); i += 8) {
        r[0] += a[i + 0]; r[1] += a[i + 1]; r[2] += a[i + 2]; r[3] += a[i + 3];
        r[4] += a[i + 4]; r[5] += a[i + 5]; r[6] += a[i + 6]; r[7] += a[i + 7];
    }
    double res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
    for (; i < n; i++) res += a[i];
    return res;
}

static double aff(const BtIso *p, double b0, double dH, double T, double n) { return bt_aff_bar(b0, dH, p->basis, T, n); }

/* q_DSL / psi_DSL */
static double q_dsl(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dHb, T, 1), d = aff(p, p->d0, p->dHd, T, 1);
    return bt_clamp_q(p->qsb * b * P / (1 + b * P) + p->qsd * d * P / (1 + d * P));
}
static double psi_dsl(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dHb, T, 1), d = aff(p, p->d0, p->dHd, T, 1);
    return bt_clamp_psi(p->qsb * log(1 + b * P) + p->qsd * log(1 + d * P));
}

/* q_SSL / psi_SSL */
static double q_ssl(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, 1);
    return bt_clamp_q(p->qs * b * P / (1 + b * P));
}
static double psi_ssl(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, 1);
    return bt_clamp_psi(p->qs * log(1 + b * P));
}

/* q_LINEAR / psi_LINEAR */
static double q_linear(const BtIso *p, double P, double T) { return bt_clamp_q(aff(p, p->b0, p->dH, T, 1) * P); }
static double psi_linear(const BtIso *p, double P, double T) { return bt_clamp_psi(aff(p, p->b0, p->dH, T, 1) * P); }

/* q_TOTH */
static double q_toth(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, 1);
    return bt_clamp_q(p->qs * b * P / pow(1 + pow(b * P, p->t), 1 / p->t));
}

/* psi_TOTH: Simpson (n=80) on P' = P exp(-x), x in [0, X], plus the Henry tail q(P exp(-X)).
 * Same grid, weights, clamps and pairwise sum as Python. Node values are built by recurrence instead of exp/pow per node:
 *   z_k = bP e_k,  e_k = r^k,  r = exp(-X/n);   (z_k)^t = (bP)^t (e_k)^t,  (e_k)^t = rt^k,  rt = exp(-t X/n)
 * so each node costs one pow instead of exp + 2 pow (2.8x faster). Differs from per-node evaluation by <= 3.4e-15 relative
 * (tests/toth_variants.md); the Simpson rule itself is 5.2e-6 from the exact integral. */
static double psi_toth(const BtIso *p, double P, double T)
{
    enum { NN = BT_TOTH_PSI_N };
    double b = aff(p, p->b0, p->dH, T, 1);
    double Pf = np_max(P, 0.0), z = b * Pf;
    double X = np_max(14.0, log(np_max(z, 1.0)) + 14.0);
    double r = exp(-X / NN), rt = exp(-p->t * X / NN), zt = pow(z, p->t), it = 1 / p->t;
    double e = 1.0, et = 1.0, wf[NN + 1];
    int k;
    for (k = 0; k <= NN; k++) {
        double w = (k == 0 || k == NN) ? 1.0 : ((k % 2) ? 4.0 : 2.0);
        wf[k] = w * bt_clamp_q(p->qs * z * e / pow(1 + zt * et, it));
        e *= r;
        et *= rt;
    }
    double integral = (X / NN) / 3.0 * np_pairwise_sum(wf, NN + 1);
    double tail = bt_clamp_q(p->qs * z * exp(-X) / pow(1 + zt * exp(-p->t * X), it));
    return bt_clamp_psi(integral + tail);
}

/* q_ANTILANG / psi_ANTILANG */
static double q_antilang(const BtIso *p, double P, double T)
{
    double bp = aff(p, p->b0, p->dH, T, 1) * P;
    return bt_clamp_q(bp >= 1 ? 0.0 : p->qs * bp / (1 - bp));
}
static double psi_antilang(const BtIso *p, double P, double T)
{
    double bp = aff(p, p->b0, p->dH, T, 1) * P;
    return bt_clamp_psi(bp >= 1 ? 0.0 : -p->qs * log(1 - bp));
}

/* q_QUAD / psi_QUAD */
static double q_quad(const BtIso *p, double P, double T)
{
    double b1 = aff(p, p->b0, p->dH, T, 1), b2 = aff(p, p->c0, p->dH2, T, 2);
    return bt_clamp_q(p->qs * (b1 * P + 2 * b2 * P * P) / (1 + b1 * P + b2 * P * P));
}
static double psi_quad(const BtIso *p, double P, double T)
{
    double b1 = aff(p, p->b0, p->dH, T, 1), b2 = aff(p, p->c0, p->dH2, T, 2);
    return bt_clamp_psi(p->qs * log(1 + b1 * P + b2 * P * P));
}

/* q_SSLF / psi_SSLF */
static double q_sslf(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, p->n), Pn = pow(P, p->n);
    return bt_clamp_q(p->qs * b * Pn / (1 + b * Pn));
}
static double psi_sslf(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, p->n), Pn = pow(P, p->n);
    return bt_clamp_psi((p->qs / p->n) * log(1 + b * Pn));
}

/* q_FREUND / psi_FREUND */
static double q_freund(const BtIso *p, double P, double T)
{
    double k = aff(p, p->b0, p->dH, T, p->n);
    return bt_clamp_q(k * pow(P, p->n));
}
static double psi_freund(const BtIso *p, double P, double T)
{
    double k = aff(p, p->b0, p->dH, T, p->n);
    return bt_clamp_psi((k / p->n) * pow(P, p->n));
}

/* q_BET / psi_BET (no temperature dependence) */
static double q_bet(const BtIso *p, double P, double T)
{
    (void)T;
    double C = p->b0, x = P / p->Ps;
    double den = (1 - x) * (1 - x + C * x);
    double v = p->qs * C * x / den;
    int bad = (x >= 1) || (x < 0) || (den <= 1e-12);
    return bt_clamp_q(bad ? 0.0 : v);
}
static double psi_bet(const BtIso *p, double P, double T)
{
    (void)T;
    double C = p->b0, x = P / p->Ps;
    double v = p->qs * log((1 - x + C * x) / (1 - x));
    int bad = (x >= 1) || (x < 0);
    return bt_clamp_psi(bad ? 0.0 : v);
}

/* q_TYPEV / psi_TYPEV */
static double q_typev(const BtIso *p, double P, double T)
{
    double bL = aff(p, p->b0, p->dH, T, 1), kH = aff(p, p->kH, p->dHH, T, p->nH), Pn = pow(P, p->nH);
    return bt_clamp_q(p->qs * bL * P / (1 + bL * P) + p->qsH * kH * Pn / (1 + kH * Pn));
}
static double psi_typev(const BtIso *p, double P, double T)
{
    double bL = aff(p, p->b0, p->dH, T, 1), kH = aff(p, p->kH, p->dHH, T, p->nH), Pn = pow(P, p->nH);
    return bt_clamp_psi(p->qs * log(1 + bL * P) + (p->qsH / p->nH) * log(1 + kH * Pn));
}

/* q_SIPSH / psi_SIPSH */
static double q_sipsh(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, p->n), Pn = pow(P, p->n);
    return bt_clamp_q(p->H * P + p->qs * b * Pn / (1 + b * Pn));
}
static double psi_sipsh(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dH, T, p->n), Pn = pow(P, p->n);
    return bt_clamp_psi(p->H * P + (p->qs / p->n) * log(1 + b * Pn));
}

/* q_DSLF / psi_DSLF */
static double q_dslf(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dHb, T, p->nb), d = aff(p, p->d0, p->dHd, T, p->nd);
    double Pb = pow(P, p->nb), Pd = pow(P, p->nd);
    return bt_clamp_q(p->qsb * b * Pb / (1 + b * Pb) + p->qsd * d * Pd / (1 + d * Pd));
}
static double psi_dslf(const BtIso *p, double P, double T)
{
    double b = aff(p, p->b0, p->dHb, T, p->nb), d = aff(p, p->d0, p->dHd, T, p->nd);
    double Pb = pow(P, p->nb), Pd = pow(P, p->nd);
    return bt_clamp_psi((p->qsb / p->nb) * log(1 + b * Pb) + (p->qsd / p->nd) * log(1 + d * Pd));
}

/* _dsbet_site_q / _dsbet_site_psi */
static double dsbet_site_q(double qsat, double S, double L, double P)
{
    double LP = L * P, SP = S * P;
    double den = (1 - LP) * (1 - LP + SP);
    double v = qsat * SP / den;
    return ((LP >= 1) || (den <= 1e-12)) ? 0.0 : v;
}
static double dsbet_site_psi(double qsat, double S, double L, double P)
{
    double LP = L * P, SP = S * P;
    double v = qsat * log((1 - LP + SP) / (1 - LP));
    return (LP >= 1) ? 0.0 : v;
}

/* q_DSBET / psi_DSBET */
static double q_dsbet(const BtIso *p, double P, double T)
{
    double bS = aff(p, p->bS0, p->dHbS, T, 1), bL = aff(p, p->bL0, p->dHbL, T, 1);
    double dS = aff(p, p->dS0, p->dHdS, T, 1), dL = aff(p, p->dL0, p->dHdL, T, 1);
    return bt_clamp_q(dsbet_site_q(p->qsb, bS, bL, P) + dsbet_site_q(p->qsd, dS, dL, P));
}
static double psi_dsbet(const BtIso *p, double P, double T)
{
    double bS = aff(p, p->bS0, p->dHbS, T, 1), bL = aff(p, p->bL0, p->dHbL, T, 1);
    double dS = aff(p, p->dS0, p->dHdS, T, 1), dL = aff(p, p->dL0, p->dHdL, T, 1);
    return bt_clamp_psi(dsbet_site_psi(p->qsb, bS, bL, P) + dsbet_site_psi(p->qsd, dS, dL, P));
}

/* MODELS dict: q and psi dispatch */
double bt_q(const BtIso *p, double P, double T)
{
    switch (p->model) {
    case BT_ISO_DSL:      return q_dsl(p, P, T);
    case BT_ISO_SSL:      return q_ssl(p, P, T);
    case BT_ISO_TOTH:     return q_toth(p, P, T);
    case BT_ISO_LINEAR:   return q_linear(p, P, T);
    case BT_ISO_ANTILANG: return q_antilang(p, P, T);
    case BT_ISO_QUAD:     return q_quad(p, P, T);
    case BT_ISO_SSLF:     return q_sslf(p, P, T);
    case BT_ISO_DSLF:     return q_dslf(p, P, T);
    case BT_ISO_DSBET:    return q_dsbet(p, P, T);
    case BT_ISO_FREUND:   return q_freund(p, P, T);
    case BT_ISO_BET:      return q_bet(p, P, T);
    case BT_ISO_TYPEV:    return q_typev(p, P, T);
    case BT_ISO_SIPSH:    return q_sipsh(p, P, T);
    default:              return NAN;
    }
}

double bt_psi(const BtIso *p, double P, double T)
{
    switch (p->model) {
    case BT_ISO_DSL:      return psi_dsl(p, P, T);
    case BT_ISO_SSL:      return psi_ssl(p, P, T);
    case BT_ISO_TOTH:     return psi_toth(p, P, T);
    case BT_ISO_LINEAR:   return psi_linear(p, P, T);
    case BT_ISO_ANTILANG: return psi_antilang(p, P, T);
    case BT_ISO_QUAD:     return psi_quad(p, P, T);
    case BT_ISO_SSLF:     return psi_sslf(p, P, T);
    case BT_ISO_DSLF:     return psi_dslf(p, P, T);
    case BT_ISO_DSBET:    return psi_dsbet(p, P, T);
    case BT_ISO_FREUND:   return psi_freund(p, P, T);
    case BT_ISO_BET:      return psi_bet(p, P, T);
    case BT_ISO_TYPEV:    return psi_typev(p, P, T);
    case BT_ISO_SIPSH:    return psi_sipsh(p, P, T);
    default:              return NAN;
    }
}

/* sat_cap. NaN = Python None (LINEAR). Missing keys (NaN) take the p.get defaults. */
static double get_or(double v, double dflt) { return isnan(v) ? dflt : v; }
double bt_sat_cap(const BtIso *p)
{
    switch (p->model) {
    case BT_ISO_DSL: case BT_ISO_DSLF: case BT_ISO_DSBET:
        return get_or(p->qsb, 0) + get_or(p->qsd, 0);
    case BT_ISO_TYPEV:
        return get_or(p->qs, 0) + get_or(p->qsH, 0);
    case BT_ISO_QUAD:
        return 2 * get_or(p->qs, 0);
    case BT_ISO_SSL: case BT_ISO_TOTH: case BT_ISO_ANTILANG: case BT_ISO_SSLF: case BT_ISO_BET: case BT_ISO_SIPSH:
        return get_or(p->qs, 30.0);
    case BT_ISO_LINEAR:
        return NAN;
    default:
        return 30.0;
    }
}

/* ===================== Mixture equilibria ===================== */

/* competitive_solve site_params: (qsb, b, qsd, d); SSL has qsd = d = 0. Returns 0, or -1 for other models. */
static int site_params(const BtIso *p, double T, double *qsb, double *b, double *qsd, double *d)
{
    if (p->model == BT_ISO_SSL) {
        *qsb = p->qs; *b = aff(p, p->b0, p->dH, T, 1); *qsd = 0.0; *d = 0.0;
        return 0;
    }
    if (p->model == BT_ISO_DSL) {
        *qsb = p->qsb; *b = aff(p, p->b0, p->dHb, T, 1);
        *qsd = p->qsd; *d = aff(p, p->d0, p->dHd, T, 1);
        return 0;
    }
    return -1;
}

/* competitive_solve: extended Langmuir sharing each site's denominator; loadings clamped to >= 0.
 * Python also returns w0 = w1 = 0 and mixed_converged = True; the caller sets those. */
int bt_competitive_solve(const BtIso *c0, const BtIso *c1, int n,
                         const double *y0, const double *y1, const double *Pt, const double *T,
                         double *q0, double *q1)
{
    if ((c0->model != BT_ISO_SSL && c0->model != BT_ISO_DSL) ||
        (c1->model != BT_ISO_SSL && c1->model != BT_ISO_DSL)) return -1;
    for (int j = 0; j < n; j++) {
        double qsb0, b0, qsd0, d0, qsb1, b1, qsd1, d1;
        site_params(c0, T[j], &qsb0, &b0, &qsd0, &d0);
        site_params(c1, T[j], &qsb1, &b1, &qsd1, &d1);
        double P0 = y0[j] * Pt[j], P1 = y1[j] * Pt[j];
        double denom_b = 1 + b0 * P0 + b1 * P1;
        double denom_d = 1 + d0 * P0 + d1 * P1;
        q0[j] = bt_clamp_q0(qsb0 * b0 * P0 / denom_b + qsd0 * d0 * P0 / denom_d);
        q1[j] = bt_clamp_q0(qsb1 * b1 * P1 / denom_b + qsd1 * d1 * P1 / denom_d);
    }
    return 0;
}

/* iast2_solve_vec: binary IAST Newton in w = ln P*.
 * ONE shared sweep loop: every cell keeps iterating until ALL check_mask cells take a step < tol
 * (or max_sweeps). converged[] is the last sweep's step test. guess arrays may be NULL. */
static void iast2_core(const BtIso *c0, const BtIso *c1, int n,
                       const double *y0, const double *y1, const double *Pt, const double *T,
                       const unsigned char *check_mask, double tol, int max_sweeps,
                       const double *w0_guess, const double *w1_guess, const unsigned char *guess_valid,
                       double *qAds0, double *qAds1, double *w0, double *w1, unsigned char *converged,
                       int skip_unmasked)
{
    int j, sweep;
    for (j = 0; j < n; j++) {
        double qP0 = bt_q(c0, Pt[j], T[j]), qP1 = bt_q(c1, Pt[j], T[j]);
        double qS = ((qP0 + qP1) != 0) ? qP0 + qP1 : 1e-12;
        double wa0 = log(np_max(y0[j] * Pt[j] / (qP0 / qS), 1e-10));
        double wa1 = log(np_max(y1[j] * Pt[j] / (qP1 / qS), 1e-10));
        int use_guess = (w0_guess && w1_guess) && (guess_valid ? guess_valid[j] : 1);
        w0[j] = use_guess ? w0_guess[j] : wa0;
        w1[j] = use_guess ? w1_guess[j] : wa1;
        converged[j] = 0;
    }
    for (sweep = 0; sweep < max_sweeps; sweep++) {
        int all_done = 1;
        for (j = 0; j < n; j++) {
            if (skip_unmasked && !check_mask[j]) continue;
            double Ps0 = exp(w0[j]), Ps1 = exp(w1[j]);
            double ps0 = bt_psi(c0, Ps0, T[j]), ps1 = bt_psi(c1, Ps1, T[j]);
            double qs0 = bt_q(c0, Ps0, T[j]), qs1 = bt_q(c1, Ps1, T[j]);
            double x0 = y0[j] * Pt[j] * exp(-w0[j]), x1 = y1[j] * Pt[j] * exp(-w1[j]);
            double F0 = ps1 - ps0, F1 = x0 + x1 - 1;
            double det_raw = (-qs0) * (-x1) - qs1 * (-x0);
            double det = (det_raw != 0) ? det_raw : 1e-14;
            double b0 = -F0, b1 = -F1;
            double dw0 = (b0 * (-x1) - b1 * qs1) / det;
            double dw1 = ((-qs0) * b1 - (-x0) * b0) / det;
            double ms = np_max(np_max(fabs(dw0), fabs(dw1)), 1e-12);
            double dm = (ms > 2) ? 2 / ms : 1.0;
            double step0 = dm * dw0, step1 = dm * dw1;
            w0[j] = w0[j] + step0;
            w1[j] = w1[j] + step1;
            converged[j] = (fabs(step0) < tol) && (fabs(step1) < tol);
            if (check_mask[j] && !converged[j]) all_done = 0;
        }
        if (all_done) break;
    }
    for (j = 0; j < n; j++) {
        double Ps0 = exp(w0[j]), Ps1 = exp(w1[j]);
        double x0 = y0[j] * Pt[j] * exp(-w0[j]), x1 = y1[j] * Pt[j] * exp(-w1[j]);
        double qF0 = bt_q(c0, Ps0, T[j]), qF1 = bt_q(c1, Ps1, T[j]);
        double qTi = x0 / np_max(qF0, 1e-12) + x1 / np_max(qF1, 1e-12);
        double qT = (qTi > 0) ? 1 / qTi : 0.0;
        qAds0[j] = x0 * qT;
        qAds1[j] = x1 * qT;
    }
}

void bt_iast2_solve_vec(const BtIso *c0, const BtIso *c1, int n,
                        const double *y0, const double *y1, const double *Pt, const double *T,
                        const unsigned char *check_mask, double tol, int max_sweeps,
                        const double *w0_guess, const double *w1_guess, const unsigned char *guess_valid,
                        double *qAds0, double *qAds1, double *w0, double *w1, unsigned char *converged)
{
    iast2_core(c0, c1, n, y0, y1, Pt, T, check_mask, tol, max_sweeps, w0_guess, w1_guess, guess_valid,
               qAds0, qAds1, w0, w1, converged, 0);
}

/* iast_solve_vec: inert component (sat_cap < 1e-9) -> pure loading of the other, no Newton;
 * else IAST where both are present (y > 1e-12), pure q where only one is. */
void bt_iast_solve_vec(const BtIso *c0, const BtIso *c1, int n,
                       const double *y0, const double *y1, const double *Pt, const double *T,
                       const double *w0_guess, const double *w1_guess, const unsigned char *guess_valid,
                       double *qAds0, double *qAds1, double *w0, double *w1,
                       unsigned char *both, unsigned char *mixed_converged)
{
    const double CAP_ZERO = 1e-9, Y_MIN = 1e-12;
    int j;
    double cap0 = bt_sat_cap(c0), cap1 = bt_sat_cap(c1);
    int inert0 = !isnan(cap0) && cap0 < CAP_ZERO;
    int inert1 = !isnan(cap1) && cap1 < CAP_ZERO;
    if (inert0 || inert1) {
        int k_real = inert0 ? 1 : 0;
        const BtIso *cr = k_real ? c1 : c0;
        for (j = 0; j < n; j++) {
            double y_real = k_real ? y1[j] : y0[j];
            /* absent component -> 0 (bt_engine fix c_rhs_fix2: the 1e-8 model floor jammed fronts with inert carriers) */
            double q_real = (y_real > Y_MIN) ? bt_q(cr, y_real * Pt[j], T[j]) : 0.0;
            qAds0[j] = (k_real == 0) ? q_real : 0.0;
            qAds1[j] = (k_real == 1) ? q_real : 0.0;
            w0[j] = 0.0; w1[j] = 0.0;
            both[j] = 0; mixed_converged[j] = 0;
        }
        return;
    }
    for (j = 0; j < n; j++) both[j] = (y0[j] > Y_MIN) && (y1[j] > Y_MIN);
    /* Cells that are not 'both' are skipped in the Newton sweeps: Python iterates them too but discards the result
     * (their loadings are replaced below and mixed_converged is forced 0, so they never reach the warm-start cache).
     * For 'both' cells the arithmetic is unchanged; the shared stop test only ever looked at 'both' cells. */
    iast2_core(c0, c1, n, y0, y1, Pt, T, both, 1e-10, 25, w0_guess, w1_guess, guess_valid,
               qAds0, qAds1, w0, w1, mixed_converged, 1);
    for (j = 0; j < n; j++) {
        int only1 = (y1[j] > Y_MIN) && !(y0[j] > Y_MIN);
        if (!both[j]) {
            qAds0[j] = only1 ? 0.0 : bt_q(c0, Pt[j], T[j]);
            qAds1[j] = only1 ? bt_q(c1, Pt[j], T[j]) : 0.0;
        }
        mixed_converged[j] = mixed_converged[j] && both[j];
    }
}

/* ===================== Heat of adsorption + mass transfer ===================== */

/* Python builtin max(a, b): returns a unless b > a (so a NaN in a is kept, a NaN in b is ignored). */
static double py_max(double a, double b) { return (b > a) ? b : a; }

/* _isosteric_numeric for one cell: dH = R T^2 (dq/dT)_P / [P (dq/dP)_T] by central differences; NaN if |den| <= 1e-14.
 * dT = max(T*1e-5, 1e-3) per cell (bt_engine uses np.maximum since c_rhs_fix1; builtin max() raised on T arrays). */
static double isosteric_numeric(const BtIso *p, double P_bar, double T)
{
    double P = (P_bar > 1e-12) ? P_bar : 1e-12;
    double dT = py_max(T * 1e-5, 1e-3);
    double dP = P * 1e-5;
    double dqdT = (bt_q(p, P, T + dT) - bt_q(p, P, T - dT)) / (2 * dT);
    double dqdP = (bt_q(p, P + dP, T) - bt_q(p, P - dP, T)) / (2 * dP);
    double den = P * dqdP;
    return (fabs(den) > 1e-14) ? BT_R_GAS * T * T * dqdT / ((den == 0) ? 1e-14 : den) : NAN;
}

/* _isosteric_dual_site: exact isosteric heat of a DSL/DSLF in closed form (sites weighted by qs theta (1 - theta),
 * minus n RT per site on a concentration basis). Same operation order as bt_engine. */
static double isosteric_dual_site(const BtIso *p, double P_bar, double T)
{
    double cb = (p->basis == BT_BASIS_CONCM3 || p->basis == BT_BASIS_CONCL) ? 1.0 : 0.0;
    double nb = (p->model == BT_ISO_DSL) ? 1.0 : p->nb, nd = (p->model == BT_ISO_DSL) ? 1.0 : p->nd;
    double b = aff(p, p->b0, p->dHb, T, nb), d = aff(p, p->d0, p->dHd, T, nd);
    double Xb = pow(P_bar, nb), Xd = pow(P_bar, nd);
    double tb = b * Xb / (1 + b * Xb);
    double td = d * Xd / (1 + d * Xd);
    double wb = p->qsb * tb * (1 - tb);
    double wd = p->qsd * td * (1 - td);
    double RT = BT_R_GAS * T;
    double hb = p->dHb - cb * nb * RT;
    double hd = p->dHd - cb * nd * RT;
    double den = wb * nb + wd * nd;
    double dlim = p->qsb * nb + p->qsd * nd;
    double lim = (p->qsb * hb + p->qsd * hd) / ((dlim > 1e-300) ? dlim : 1e-300);
    return (den > 0) ? (wb * hb + wd * hd) / den : lim;
}

/* isosteric_heat: user const / linearQ; 'isosteric' = exact heat of a DSL/DSLF; else occupancy-weighted site dH (DSL, DSLF),
 * numeric for DSBET, else p['dH'] (default -30000 when the key is missing). */
double bt_isosteric_heat(const BtIso *p, const BtHeat *h, double P_bar, double T, double q_star)
{
    if (h->mode == BT_HEAT_CONST) return h->value * 1.0;
    if (h->mode == BT_HEAT_LINEARQ) return h->m * q_star + h->c * 1.0;
    if (h->mode == BT_HEAT_ISOSTERIC && (p->model == BT_ISO_DSL || p->model == BT_ISO_DSLF))
        return isosteric_dual_site(p, P_bar, T) * 1.0;
    if (p->model == BT_ISO_DSL) {
        double b = aff(p, p->b0, p->dHb, T, 1), d = aff(p, p->d0, p->dHd, T, 1);
        double qb = p->qsb * b * P_bar / (1 + b * P_bar);
        double qd = p->qsd * d * P_bar / (1 + d * P_bar);
        double qt = ((qb + qd) != 0) ? qb + qd : 1e-12;
        return (qb * p->dHb + qd * p->dHd) / qt;
    }
    if (p->model == BT_ISO_DSLF) {
        double b = aff(p, p->b0, p->dHb, T, p->nb), d = aff(p, p->d0, p->dHd, T, p->nd);
        double Pb = pow(P_bar, p->nb), Pd = pow(P_bar, p->nd);
        double qb = p->qsb * b * Pb / (1 + b * Pb);
        double qd = p->qsd * d * Pd / (1 + d * Pd);
        double qt = ((qb + qd) != 0) ? qb + qd : 1e-12;
        return (qb * p->dHb + qd * p->dHd) / qt;
    }
    if (p->model == BT_ISO_DSBET) {
        double hv = isosteric_numeric(p, P_bar, T);
        double qb0 = p->qsb * p->dHbS, qd0 = p->qsd * p->dHdS;
        double fallback = (qb0 + qd0) / py_max(p->qsb + p->qsd, 1e-12);
        return (isfinite(hv) ? hv : fallback) * 1.0;
    }
    return get_or(p->dH, -30000.0) * 1.0;
}

/* compute_MTC for one cell: LDF constants K1, K2 [1/s], floored at 1e-10. */
void bt_compute_MTC(const BtMtc *m, double Dm, double T_K, double Q1, double Q2,
                    double C1, double C2, double *K1, double *K2)
{
    if (m->mode == BT_MTC_CONSTANT) {
        *K1 = np_max(m->kLDF1, 1e-10) * 1.0;
        *K2 = np_max(m->kLDF2, 1e-10) * 1.0;
        return;
    }
    double Dk[2] = { bt_knudsen_Dm(T_K, m->M1, m->r_pore), bt_knudsen_Dm(T_K, m->M2, m->r_pore) };
    double kf = bt_wakao_film_coeff(Dm, m->Rp, m->mu, C1, C2, m->M1, m->M2, m->v_super);
    double Q[2] = { Q1, Q2 }, Cc[2] = { C1, C2 }, Dc[2] = { m->Dc1, m->Dc2 }, Rc[2] = { m->Rc1, m->Rc2 }, K[2];
    for (int i = 0; i < 2; i++) {
        double qc = np_max(Q[i], 1e-12) * m->rho_s / np_max(Cc[i], 1e-12);
        double k;
        if (m->mode == BT_MTC_MACROPORE) {
            double Dp = m->use_knudsen_solo ? 1 / (m->tort * (1 / Dm + 1 / Dk[i])) : Dm / m->tort;
            k = 15 * m->eps_p * Dp / (m->Rp * m->Rp) / qc;
        } else if (m->mode == BT_MTC_FILM) {
            k = 3 * kf / m->Rp / qc;
        } else if (m->mode == BT_MTC_MICROPORE) {
            k = 15 * Dc[i] / (Rc[i] * Rc[i]) * 1.0;
        } else {
            double inv = 0.0;
            if (m->res_film) inv = inv + (m->Rp / (3 * kf)) * qc;
            if (m->res_macro) {
                double Dp = m->res_knudsen ? 1 / (m->tort * (1 / Dm + 1 / Dk[i])) : Dm / m->tort;
                inv = inv + (m->Rp * m->Rp / (15 * m->eps_p * Dp)) * qc;
            }
            if (m->res_micro) inv = inv + (Rc[i] * Rc[i]) / (15 * Dc[i]);
            inv = (inv <= 0) ? 1e10 : inv;
            k = 1 / inv;
        }
        K[i] = np_max(k, 1e-10);
    }
    *K1 = K[0];
    *K2 = K[1];
}

/* ===================== Full right-hand side (make_rhs) ===================== */

#define BT_Y1_ISO_MAX (1.0 - 1e-6)
#define BT_Y1_NEG_REFLECT 1e-5

struct BtRhs {
    BtRhsCase c;
    int N;
    double peak_v_abs;
    double *block;                                       /* one allocation for every work array */
    double *Tsafe, *Tj, *Pj, *Pbar, *Dm, *Pea, *Peh, *y1c, *y2c, *C1, *C2;
    int any_neg;
    double *Q01, *Q02, *C01, *C02;
    double *Q1, *Q2, *Qm1, *Qm2, *w0n, *w1n, *dH1, *dH2, *K1, *K2;
    double *fy1, *fP, *fT, *fv, *dx1, *dx2, *om1, *om2, *om3, *om4, *sig1, *sig2;
    double *rP, *rT, *dP, *dT, *dy1, *dTw, *w0c, *w1c;
    unsigned char *both, *mconv, *valid;
    unsigned long long jit_state;
    double jit_amp, *yj;
};

BtRhs *bt_rhs_create(const BtRhsCase *c, int *err)
{
    enum { NARR = 43 };
    int N = c->N;
    if (err) *err = 0;
    if (N < 3) { if (err) *err = 1; return NULL; }
    if (c->isotherm_mode == BT_ISOMODE_COMPETITIVE)
        for (int k = 0; k < 2; k++)
            if (c->comp[k].model != BT_ISO_SSL && c->comp[k].model != BT_ISO_DSL) { if (err) *err = 2; return NULL; }
    BtRhs *r = (BtRhs *)calloc(1, sizeof(BtRhs));
    if (!r) { if (err) *err = 3; return NULL; }
    r->block = (double *)calloc((size_t)NARR * N, sizeof(double));
    r->both = (unsigned char *)calloc((size_t)3 * N, 1);
    if (!r->block || !r->both) { free(r->block); free(r->both); free(r); if (err) *err = 3; return NULL; }
    r->c = *c;
    r->N = N;
    r->peak_v_abs = 0.0;
    double **slots[NARR] = { &r->Tsafe, &r->Tj, &r->Pj, &r->Pbar, &r->Dm, &r->Pea, &r->Peh, &r->y1c, &r->y2c,
                             &r->C1, &r->C2, &r->Q1, &r->Q2, &r->Qm1, &r->Qm2, &r->Q01, &r->Q02, &r->C01, &r->C02, &r->w0n, &r->w1n, &r->dH1, &r->dH2, &r->K1, &r->K2,
                             &r->fy1, &r->fP, &r->fT, &r->fv, &r->dx1, &r->dx2, &r->om1, &r->om2, &r->om3, &r->om4,
                             &r->sig1, &r->sig2, &r->rP, &r->rT, &r->dP, &r->dT, &r->dy1, &r->dTw };
    for (int k = 0; k < NARR; k++) *slots[k] = r->block + (size_t)k * N;
    r->w0c = (double *)calloc((size_t)2 * N, sizeof(double));
    if (!r->w0c) { bt_rhs_free(r); if (err) *err = 3; return NULL; }
    r->w1c = r->w0c + N;
    r->mconv = r->both + N;
    r->valid = r->both + 2 * N;
    return r;
}

void bt_rhs_free(BtRhs *r)
{
    if (!r) return;
    free(r->block); free(r->both); free(r->w0c); free(r->yj); free(r);
}

double bt_rhs_peak_v(const BtRhs *r) { return r->peak_v_abs; }
int bt_rhs_ncells(const BtRhs *r) { return r->N; }

void bt_rhs_set_jitter(BtRhs *r, unsigned long long seed, double amp)
{
    r->jit_state = seed;
    r->jit_amp = amp;
    if (seed && !r->yj) r->yj = (double *)malloc(sizeof(double) * 6 * (size_t)r->N);
}

void bt_rhs_get_cache(const BtRhs *r, double *w0, double *w1, unsigned char *valid)
{
    memcpy(w0, r->w0c, (size_t)r->N * sizeof(double));
    memcpy(w1, r->w1c, (size_t)r->N * sizeof(double));
    memcpy(valid, r->valid, (size_t)r->N);
}

/* reflect_negative_y1: for y1 < 0, q(-a) = 2 q(0) - q(a) up to a = BT_Y1_NEG_REFLECT, then a straight line with
 * the secant slope over [0, BT_Y1_NEG_REFLECT]. Q1/Q2 hold q(0) on entry for those cells (y1 was clipped to 0).
 * Qm1/Qm2 (heat, LDF) and C1/C2 (LDF) are set to the mirror point a for those cells. */
void bt_reflect_negative_y1(const BtRhsCase *c, int N, const double *y1v, const double *Pbar, const double *Pj,
                            const double *Tj, double *Q1, double *Q2, double *Qm1, double *Qm2, double *C1, double *C2)
{
    int m = 0, j;
    for (j = 0; j < N; j++) m += y1v[j] < 0;
    double *b = calloc((size_t)m * 12 + 1, sizeof(double));
    unsigned char *vb = calloc((size_t)m * 3 + 1, 1);
    int *ix = malloc(sizeof(int) * (size_t)(m + 1));
    if (!b || !vb || !ix) { free(b); free(vb); free(ix); return; }
    double *a = b, *a2 = b + m, *P = b + 2 * m, *T = b + 3 * m, *qa1 = b + 4 * m, *qa2 = b + 5 * m,
           *w0 = b + 6 * m, *w1 = b + 7 * m, *wn0 = b + 8 * m, *wn1 = b + 9 * m;
    int k = 0;
    for (j = 0; j < N; j++) if (y1v[j] < 0) {
        ix[k] = j; a[k] = np_min(-y1v[j], BT_Y1_NEG_REFLECT); a2[k] = 1 - a[k]; P[k] = Pbar[j]; T[k] = Tj[j]; k++;
    }
    if (c->isotherm_mode == BT_ISOMODE_COMPETITIVE)
        bt_competitive_solve(&c->comp[0], &c->comp[1], m, a, a2, P, T, qa1, qa2);
    else
        bt_iast_solve_vec(&c->comp[0], &c->comp[1], m, a, a2, P, T, w0, w1, vb, qa1, qa2, wn0, wn1, vb + m, vb + 2 * m);
    for (k = 0; k < m; k++) {
        j = ix[k];
        double beyond = np_max(-y1v[j] - BT_Y1_NEG_REFLECT, 0.0), q10 = Q1[j], q20 = Q2[j];
        Q1[j] = 2 * q10 - qa1[k] - beyond * ((qa1[k] - q10) / BT_Y1_NEG_REFLECT);
        Q2[j] = 2 * q20 - qa2[k] - beyond * ((qa2[k] - q20) / BT_Y1_NEG_REFLECT);
        Qm1[j] = qa1[k]; Qm2[j] = qa2[k];
        C1[j] = Pj[j] * a[k] / (BT_R_GAS * Tj[j]);
        C2[j] = Pj[j] * (1 - a[k]) / (BT_R_GAS * Tj[j]);
    }
    free(b); free(vb); free(ix);
}

int bt_rhs_eval(BtRhs *r, double t, const double *y, double *dydt)
{
    (void)t;
    if (r->jit_state && r->yj) {
        for (int k = 0; k < 6 * r->N; k++) {
            unsigned long long x = r->jit_state;
            x ^= x << 13; x ^= x >> 7; x ^= x << 17;
            r->jit_state = x;
            double u = (double)(x >> 11) / 9007199254740992.0 * 2.0 - 1.0;
            r->yj[k] = y[k] * (1 + r->jit_amp * u);
        }
        y = r->yj;
    }
    const BtRhsCase *c = &r->c;
    const BtCase *e = &c->erg;
    const int N = r->N;
    const double dZ = c->dZ, dZ2 = pow(dZ, 2);
    const double *y1v = y, *x1v = y + N, *Pv = y + 2 * N, *Tv = y + 3 * N, *Twv = y + 4 * N, *x2v = y + 5 * N;
    int j;

    /* cell properties */
    const double T_FLOOR = 50.0 / e->T0;
    for (j = 0; j < N; j++) {
        r->Tsafe[j] = np_max(Tv[j], T_FLOOR);
        r->Tj[j] = r->Tsafe[j] * e->T0;
        r->Pj[j] = Pv[j] * e->P0;
        r->Pbar[j] = np_max(r->Pj[j], 1.0) / 1e5;
        r->Dm[j] = c->dm_mode == BT_DM_LOCAL ? bt_compute_Dm(r->Tj[j], r->Pj[j], c->M1, c->M2, c->v1, c->v2) : c->Dm_const;
        double Dl = bt_axial_dispersion(c->disp_model, r->Dm[j], e->v0, 2 * c->r_p, e->eps, c->mu, e->rho_g0, c->DL_custom);
        r->Pea[j] = e->v0 * e->L / Dl;
        r->Peh[j] = bt_thermal_peclet(e, Pv[j], r->Tsafe[j]);
        r->y1c[j] = np_min(np_max(y1v[j], 0.0), BT_Y1_ISO_MAX);
        r->y2c[j] = 1 - r->y1c[j];
        r->C1[j] = r->Pj[j] * r->y1c[j] / (BT_R_GAS * r->Tj[j]);
        r->C2[j] = r->Pj[j] * (1 - r->y1c[j]) / (BT_R_GAS * r->Tj[j]);
    }

    /* mixture equilibrium + warm-start cache (updated only where the mixed IAST converged) */
    if (c->isotherm_mode == BT_ISOMODE_COMPETITIVE) {
        bt_competitive_solve(&c->comp[0], &c->comp[1], N, r->y1c, r->y2c, r->Pbar, r->Tj, r->Q1, r->Q2);
        for (j = 0; j < N; j++) { r->w0n[j] = 0.0; r->w1n[j] = 0.0; r->mconv[j] = 1; }
    } else {
        bt_iast_solve_vec(&c->comp[0], &c->comp[1], N, r->y1c, r->y2c, r->Pbar, r->Tj,
                          r->w0c, r->w1c, r->valid, r->Q1, r->Q2, r->w0n, r->w1n, r->both, r->mconv);
    }
    for (j = 0; j < N; j++) {
        if (r->mconv[j]) { r->w0c[j] = r->w0n[j]; r->w1c[j] = r->w1n[j]; r->valid[j] = 1; }
    }
    {   /* y1 < 0 (Newton trial values): reflect_negative_y1 */
        int nn = 0;
        for (j = 0; j < N; j++) nn += y1v[j] < 0;
        for (j = 0; j < N; j++) { r->Qm1[j] = r->Q1[j]; r->Qm2[j] = r->Q2[j]; }
        if (nn) {
            for (j = 0; j < N; j++) { r->Q01[j] = r->Q1[j]; r->Q02[j] = r->Q2[j]; r->C01[j] = r->C1[j]; r->C02[j] = r->C2[j]; }
            bt_reflect_negative_y1(c, N, y1v, r->Pbar, r->Pj, r->Tj, r->Q1, r->Q2, r->Qm1, r->Qm2, r->C1, r->C2);
        }
        r->any_neg = nn > 0;
    }

    for (j = 0; j < N; j++) {
        /* heat of adsorption at each component's partial pressure (bt_engine: P_HEAT_MIN_BAR floor) */
        r->dH1[j] = bt_isosteric_heat(&c->comp[0], &c->heat[0], np_max(r->Pbar[j] * r->y1c[j], 1e-12), r->Tj[j], r->Qm1[j]);
        r->dH2[j] = bt_isosteric_heat(&c->comp[1], &c->heat[1], np_max(r->Pbar[j] * (1 - r->y1c[j]), 1e-12), r->Tj[j], r->Qm2[j]);
        bt_compute_MTC(&c->mtc, r->Dm[j], r->Tj[j], r->Qm1[j], r->Qm2[j], r->C1[j], r->C2[j], &r->K1[j], &r->K2[j]);
        if (r->any_neg && y1v[j] < 0) {   /* comp-2 LDF constant: K2(-a) = 2 K2(0) - K2(a), then straight line */
            double K1z, K2z;
            bt_compute_MTC(&c->mtc, r->Dm[j], r->Tj[j], r->Q01[j], r->Q02[j], r->C01[j], r->C02[j], &K1z, &K2z);
            double beyond = np_max(-y1v[j] - BT_Y1_NEG_REFLECT, 0.0), K2m = r->K2[j];
            r->K2[j] = 2 * K2z - K2m - beyond * ((K2m - K2z) / BT_Y1_NEG_REFLECT);
        }
        if (c->inert1) r->K1[j] = 0.0;
        if (c->inert2) r->K2[j] = 0.0;
    }

    /* inlet face: velocity fixed at the feed value (Haghpanah et al. 2013, Table 2), or molar inflow fixed
     * (BT_INLET_MOLAR: v = vF (PF/TF) T/P at the face, BT_INLET_PASSES fixed-point passes) */
    double v_0p5 = c->vF_s, P_0p5, T_0p5;
    for (int it = 0;; it++) {
        P_0p5 = Pv[0] + bt_ergun_DP(e, v_0p5, Pv[0], Tv[0]) * 0.5 * dZ;
        T_0p5 = (Tv[0] + c->TF_s * v_0p5 * 0.5 * r->Peh[0] * dZ) / (1 + v_0p5 * r->Peh[0] * 0.5 * dZ);
        if (c->inlet_bc != BT_INLET_MOLAR || it == BT_INLET_PASSES) break;
        v_0p5 = c->vF_s * (c->PF_s / c->TF_s) * T_0p5 / P_0p5;
    }
    const double y1_0p5 = (y1v[0] + c->y_f * v_0p5 * r->Pea[0] * dZ * 0.5) / (1 + v_0p5 * r->Pea[0] * dZ * 0.5);

    double *fy1 = r->fy1, *fP = r->fP, *fT = r->fT, *fv = r->fv;
    fy1[0] = bt_weno_edge(y1_0p5, y1v[0], y1v[1]);
    fP[0] = bt_weno_edge(P_0p5, Pv[0], Pv[1]);
    fT[0] = bt_weno_edge(T_0p5, Tv[0], Tv[1]);
    fv[0] = bt_clip_ergun_v(e, bt_ergun_V(e, (Pv[0] - Pv[1]) / dZ, Pv[0], Tv[0]));
    for (j = 1; j <= N - 2; j++) {
        fy1[j] = bt_weno_int(y1v[j - 1], y1v[j], y1v[j + 1]);
        fP[j] = bt_weno_int(Pv[j - 1], Pv[j], Pv[j + 1]);
        fT[j] = bt_weno_int(Tv[j - 1], Tv[j], Tv[j + 1]);
        fv[j] = bt_clip_ergun_v(e, bt_ergun_V(e, (Pv[j] - Pv[j + 1]) / dZ, Pv[j], Tv[j]));
    }

    /* faces 0..N-2 with reversed flow (fv < 0): mirrored stencil W(u[j+2], u[j+1], u[j]), u[N] := u[N-1] */
    for (j = 0; j <= N - 2; j++) {
        if (fv[j] < 0) {
            int jp2 = (j + 2 <= N - 1) ? j + 2 : N - 1;
            fy1[j] = bt_weno_int(y1v[jp2], y1v[j + 1], y1v[j]);
            fP[j] = bt_weno_int(Pv[jp2], Pv[j + 1], Pv[j]);
            fT[j] = bt_weno_int(Tv[jp2], Tv[j + 1], Tv[j]);
        }
    }

    /* outlet face */
    fy1[N - 1] = y1v[N - 1];
    fP[N - 1] = c->PF_s;
    fT[N - 1] = Tv[N - 1];
    fv[N - 1] = bt_clip_ergun_v(e, bt_ergun_V(e, 2 * (Pv[N - 1] - c->PF_s) / dZ, Pv[N - 1], Tv[N - 1]));
    const double Tw_Np5 = c->Tamb_s;

    /* np.max(np.abs(fv)): a NaN gives NaN, and NaN > peak is false, so the peak is kept */
    double mx = fabs(fv[0]);
    for (j = 1; j < N; j++) mx = np_max(mx, fabs(fv[j]));
    if (mx > r->peak_v_abs) r->peak_v_abs = mx;

    /* LDF uptake and energy-balance groups */
    for (j = 0; j < N; j++) {
        double x1s = r->Q1[j] / c->qs0, x2s = r->Q2[j] / c->qs0;
        r->dx1[j] = r->K1[j] * c->Lv0 * (x1s - x1v[j]);
        r->dx2[j] = r->K2[j] * c->Lv0 * (x2s - x2v[j]);
        double denom = c->rho_s * c->Cp_s + c->rho_s * c->Cp_ads * c->qs0 * (x1v[j] + x2v[j]);
        r->om1[j] = e->k_z / ((1 - e->eps) * e->v0 * e->L * denom);
        r->om2[j] = e->Cp_gas * e->P0 / (BT_R_GAS * e->T0 * c->eps_fac * denom);
        r->om3[j] = c->Cp_ads * c->qs0 * c->rho_s / denom;
        r->om4[j] = 2 * c->h_in * e->L / (c->r_in * e->v0 * (1 - e->eps) * denom);
        if (c->thermal_mode >= BT_THERMAL_ADIABATIC) r->om4[j] = r->om4[j] * 0.0;
        r->sig1[j] = -r->dH1[j] * c->qs0 * c->rho_s / (e->T0 * denom);
        r->sig2[j] = -r->dH2[j] * c->qs0 * c->rho_s / (e->T0 * denom);
    }

    double *dx1 = r->dx1, *dx2 = r->dx2, *om1 = r->om1, *om2 = r->om2, *om3 = r->om3, *om4 = r->om4;
    double *sig1 = r->sig1, *sig2 = r->sig2, *rP = r->rP, *rT = r->rT;
    const double psi = c->psi;

    /* pressure and temperature balances: first cell, interior, last cell */
    rP[0] = (-Tv[0] / dZ) * (fP[0] * fv[0] / fT[0] - P_0p5 * v_0p5 / T_0p5)
            - (psi * Tv[0] * (dx1[0] + dx2[0]));
    rT[0] = (om1[0] / dZ2) * (Tv[1] - Tv[0] - 2 * (Tv[0] - T_0p5))
            - (om2[0] / dZ) * (fP[0] * fv[0] - P_0p5 * v_0p5)
            - (om3[0] * Tv[0] * (dx1[0] + dx2[0])) + sig1[0] * dx1[0] + sig2[0] * dx2[0]
            - om4[0] * (Tv[0] - Twv[0]);
    for (j = 1; j <= N - 2; j++) {
        rP[j] = (-Tv[j] / dZ) * (fP[j] * fv[j] / fT[j] - fP[j - 1] * fv[j - 1] / fT[j - 1])
                - (psi * Tv[j] * (dx1[j] + dx2[j]));
        rT[j] = (om1[j] / dZ2) * (Tv[j + 1] - 2 * Tv[j] + Tv[j - 1])
                - (om2[j] / dZ) * (fP[j] * fv[j] - fP[j - 1] * fv[j - 1])
                - (om3[j] * Tv[j] * (dx1[j] + dx2[j]))
                + sig1[j] * dx1[j] + sig2[j] * dx2[j]
                - om4[j] * (Tv[j] - Twv[j]);
    }
    j = N - 1;
    rP[j] = (-Tv[j] / dZ) * (fP[j] * fv[j] / fT[j] - fP[j - 1] * fv[j - 1] / fT[j - 1])
            - (psi * Tv[j] * (dx1[j] + dx2[j]));
    rT[j] = (om1[j] / dZ2) * (2 * (fT[j] - Tv[j]) - (Tv[j] - Tv[j - 1]))
            - (om2[j] / dZ) * (fP[j] * fv[j] - fP[j - 1] * fv[j - 1])
            - (om3[j] * Tv[j] * (dx1[j] + dx2[j])) + sig1[j] * dx1[j] + sig2[j] * dx2[j]
            - om4[j] * (Tv[j] - Twv[j]);

    double *dP = r->dP, *dT = r->dT, *dy1 = r->dy1, *dTw = r->dTw;
    for (j = 0; j < N; j++) {
        if (c->thermal_mode == BT_THERMAL_ISOTHERMAL) {
            dP[j] = rP[j];
            dT[j] = 0.0;
        } else {
            double rdenom = 1 + Pv[j] * om2[j] / Tv[j];
            dP[j] = (rP[j] + (Pv[j] / Tv[j]) * rT[j]) / rdenom;
            dT[j] = (rT[j] - om2[j] * rP[j]) / rdenom;
        }
    }

    /* component 1 balance: first cell, interior, last cell (Python's product order differs per block) */
    dy1[0] = (Tv[0] / (r->Pea[0] * Pv[0] * dZ2)) * (fP[0] * (y1v[1] - y1v[0]) / fT[0]
              - P_0p5 * (2 * (y1v[0] - y1_0p5)) / T_0p5)
             - (Tv[0] / (Pv[0] * dZ)) * (fy1[0] * fP[0] * fv[0] / fT[0]
              - y1_0p5 * P_0p5 * v_0p5 / T_0p5)
             - (psi * dx1[0] * Tv[0] / Pv[0]) - (y1v[0] * dP[0] / Pv[0])
             + (y1v[0] * dT[0] / Tv[0]);
    for (j = 1; j <= N - 2; j++) {
        dy1[j] = (Tv[j] / (r->Pea[j] * Pv[j] * dZ2)) * (
                     fP[j] * (y1v[j + 1] - y1v[j]) / fT[j]
                     - fP[j - 1] * (y1v[j] - y1v[j - 1]) / fT[j - 1])
                 - ((Tv[j] / (Pv[j] * dZ)) * (
                     fy1[j] * fP[j] * fv[j] / fT[j]
                     - fy1[j - 1] * fP[j - 1] * fv[j - 1] / fT[j - 1]))
                 - (psi * dx1[j] * Tv[j] / Pv[j])
                 - (y1v[j] * dP[j] / Pv[j]) + (y1v[j] * dT[j] / Tv[j]);
    }
    j = N - 1;
    dy1[j] = (Tv[j] / (r->Pea[j] * Pv[j] * dZ2)) * (fP[j] * (2 * (fy1[j] - y1v[j])) / fT[j]
              - fP[j - 1] * (y1v[j] - y1v[j - 1]) / fT[j - 1])
             - (Tv[j] / (Pv[j] * dZ)) * (fP[j] * fv[j] * fy1[j] / fT[j]
              - fP[j - 1] * fv[j - 1] * fy1[j - 1] / fT[j - 1])
             - (psi * Tv[j] * dx1[j] / Pv[j]) - (y1v[j] * dP[j] / Pv[j])
             + (y1v[j] * dT[j] / Tv[j]);

    /* wall energy balance */
    if (c->thermal_mode >= BT_THERMAL_ADIABATIC) {
        for (j = 0; j < N; j++) dTw[j] = 0.0;
    } else if (c->thermal_mode == BT_THERMAL_INSULATED) {
        dTw[0] = (c->pi1 / dZ2) * (Twv[1] - Twv[0]) + c->pi2 * (Tv[0] - Twv[0]);
        for (j = 1; j <= N - 2; j++)
            dTw[j] = (c->pi1 / dZ2) * (Twv[j + 1] - 2 * Twv[j] + Twv[j - 1]) + c->pi2 * (Tv[j] - Twv[j]);
        j = N - 1;
        dTw[j] = (c->pi1 / dZ2) * (-(Twv[j] - Twv[j - 1])) + c->pi2 * (Tv[j] - Twv[j]);
    } else {
        dTw[0] = (c->pi1 / dZ2) * (Twv[1] - Twv[0] - 2 * (Twv[0] - c->Tamb_s))
                 + c->pi2 * (Tv[0] - Twv[0]) - c->pi3 * (Twv[0] - c->Tamb_s);
        for (j = 1; j <= N - 2; j++)
            dTw[j] = (c->pi1 / dZ2) * (Twv[j + 1] - 2 * Twv[j] + Twv[j - 1])
                     + c->pi2 * (Tv[j] - Twv[j]) - c->pi3 * (Twv[j] - c->Tamb_s);
        j = N - 1;
        dTw[j] = (c->pi1 / dZ2) * (2 * (Tw_Np5 - Twv[j]) - (Twv[j] - Twv[j - 1]))
                 + c->pi2 * (Tv[j] - Twv[j]) - c->pi3 * (Twv[j] - c->Tamb_s);
    }

    memcpy(dydt + 0 * N, dy1, (size_t)N * sizeof(double));
    memcpy(dydt + 1 * N, dx1, (size_t)N * sizeof(double));
    memcpy(dydt + 2 * N, dP, (size_t)N * sizeof(double));
    memcpy(dydt + 3 * N, dT, (size_t)N * sizeof(double));
    memcpy(dydt + 4 * N, dTw, (size_t)N * sizeof(double));
    memcpy(dydt + 5 * N, dx2, (size_t)N * sizeof(double));
    return 0;
}

/* Test-only: expose a work array of the last bt_rhs_eval by its Python variable name. */
const double *bt_rhs_debug(const BtRhs *r, const char *name)
{
    static const char *names[] = { "Pea", "Peh", "Dm_j", "C1j", "C2j", "Q1a", "Q2a", "dH1", "dH2", "K1a", "K2a",
                                   "fy1", "fP", "fT", "fv", "dx1", "dx2", "om1", "om2", "om3", "om4", "sig1", "sig2",
                                   "rP", "rT", "dP", "dT", "dy1", "dTw", NULL };
    const double *ptrs[] = { r->Pea, r->Peh, r->Dm, r->C1, r->C2, r->Q1, r->Q2, r->dH1, r->dH2, r->K1, r->K2,
                             r->fy1, r->fP, r->fT, r->fv, r->dx1, r->dx2, r->om1, r->om2, r->om3, r->om4, r->sig1, r->sig2,
                             r->rP, r->rT, r->dP, r->dT, r->dy1, r->dTw };
    for (int k = 0; names[k]; k++)
        if (strcmp(names[k], name) == 0) return ptrs[k];
    return NULL;
}
