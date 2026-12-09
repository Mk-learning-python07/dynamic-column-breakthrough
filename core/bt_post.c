/* bt_post.c - post-processing of a solved trajectory (bt_engine.run_case after _solve_states,
 * mole_accumulation_for, flux_balance, breakthrough_loading_check) with numpy/scipy's integration rules. */
#include <math.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "bt_core.h"

#define BT_T_STD 273.15

static double py_max(double a, double b) { return (b > a) ? b : a; }

/* numpy pairwise summation (contiguous float64): <8 plain loop; <=128 eight running sums; else split at
 * n/2 rounded down to a multiple of 8 and recurse. */
static double pw(const double *a, int n)
{
    int i;
    if (n < 8) {
        double res = 0.0;
        for (i = 0; i < n; i++) res += a[i];
        return res;
    }
    if (n <= 128) {
        double r[8];
        for (i = 0; i < 8; i++) r[i] = a[i];
        for (i = 8; i < n - (n % 8); i += 8) {
            r[0] += a[i]; r[1] += a[i + 1]; r[2] += a[i + 2]; r[3] += a[i + 3];
            r[4] += a[i + 4]; r[5] += a[i + 5]; r[6] += a[i + 6]; r[7] += a[i + 7];
        }
        double res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        for (; i < n; i++) res += a[i];
        return res;
    }
    int n2 = n / 2;
    n2 -= n2 % 8;
    return pw(a, n2) + pw(a + n2, n - n2);
}
double bt_np_sum(const double *a, int n) { return pw(a, n); }

/* np.linspace(start, stop, n): k*step + start, last point = stop */
void bt_linspace(double start, double stop, int n, double *out)
{
    double step = (stop - start) / (n - 1);
    for (int k = 0; k < n; k++) out[k] = (double)k * step + start;
    if (n > 1) out[n - 1] = stop;
}

/* np.trapezoid(y, x): sum(diff(x) * (y[1:] + y[:-1]) / 2.0) */
double bt_trapezoid(const double *y, const double *x, int n)
{
    if (n < 2) return 0.0;
    double *tmp = (double *)malloc(sizeof(double) * (n - 1));
    for (int k = 0; k < n - 1; k++) tmp[k] = (x[k + 1] - x[k]) * (y[k + 1] + y[k]) / 2.0;
    double r = pw(tmp, n - 1);
    free(tmp);
    return r;
}

static double safe_div(double a, double b) { return b != 0 ? a / b : 0.0; }

/* scipy _basic_simpson with x: groups k = start, start+2, ... < stop */
static double basic_simpson(const double *y, const double *x, int start, int stop)
{
    int m = 0;
    for (int k = start; k < stop; k += 2) m++;
    double *tmp = (double *)malloc(sizeof(double) * (m > 0 ? m : 1));
    int g = 0;
    for (int k = start; k < stop; k += 2, g++) {
        double h0 = x[k + 1] - x[k], h1 = x[k + 2] - x[k + 1];
        double hsum = h0 + h1, hprod = h0 * h1;
        double h0divh1 = safe_div(h0, h1);
        tmp[g] = hsum / 6.0 * (y[k] * (2.0 - safe_div(1.0, h0divh1))
                               + y[k + 1] * (hsum * safe_div(hsum, hprod))
                               + y[k + 2] * (2.0 - h0divh1));
    }
    double r = pw(tmp, m);
    free(tmp);
    return r;
}

/* scipy.integrate.simpson(y, x=x) (1.11+): odd n -> composite rule; even n -> rule on the first n-1 points plus
 * the Cartwright correction for the last interval. */
double bt_simpson(const double *y, const double *x, int n)
{
    if (n % 2 == 0) {
        if (n == 2) return 0.5 * (x[1] - x[0]) * (y[1] + y[0]);
        double result = basic_simpson(y, x, 0, n - 3);
        double h0 = x[n - 2] - x[n - 3], h1 = x[n - 1] - x[n - 2];
        double alpha = safe_div(2 * pow(h1, 2) + 3 * h0 * h1, 6 * (h1 + h0));
        double beta = safe_div(pow(h1, 2) + 3.0 * h0 * h1, 6 * h0);
        double eta = safe_div(1 * pow(h1, 3), 6 * h0 * (h0 + h1));
        result += alpha * y[n - 1] + beta * y[n - 2] - eta * y[n - 3];
        result += 0.0;
        return result;
    }
    return basic_simpson(y, x, 0, n - 2);
}

/* mole_accumulation_for */
static void mole_accum(const BtCaseFull *c, const double *yi, const double *yf, const double *xi, const double *xf,
                       const double *Pi, const double *Pf, const double *Ti, const double *Tf, double qsat,
                       const double *Z, double *work, BtMB *mb)
{
    int N = c->N;
    double common = c->P0 * c->eps * c->bed_csa / (BT_R_GAS * c->T0);
    double solid = qsat * c->rho_s * (1 - c->eps) * c->bed_csa;
    double *fi = work, *ff = work + N;
    for (int j = 0; j < N; j++) {
        ff[j] = common * (Pf[j] * yf[j] / Tf[j]) + solid * xf[j];
        fi[j] = common * (Pi[j] * yi[j] / Ti[j]) + solid * xi[j];
    }
    mb->mole_accum = bt_simpson(ff, Z, N) - bt_simpson(fi, Z, N);
    mb->q_bt = mb->mole_accum / c->mass_ads;
}

/* flux_balance (ref: BT_REF_N_ACC, BT_REF_N_IN or -1 = 'throughput') */
static void flux_bal(const BtCaseFull *c, BtMB *mb, const double *y_out, double y_in, const double *P5,
                     const double *T5, const double *v_out, const double *Pod, const double *Tod, const double *t,
                     int np, int ref, double *work)
{
    double common = c->P0 * c->eps * c->bed_csa / (BT_R_GAS * c->T0);
    double vin = c->vF_s;
    for (int k = 0; k < np; k++) work[k] = vin * y_in * P5[k] / T5[k];
    mb->n_in = common * c->v0 * bt_trapezoid(work, t, np);
    for (int k = 0; k < np; k++) work[k] = v_out[k] * y_out[k] * Pod[k] / Tod[k];
    mb->n_out = common * c->v0 * bt_trapezoid(work, t, np);
    double resid = fabs(mb->n_in - mb->n_out - mb->mole_accum);
    mb->err_pct = resid * 100 / py_max(fabs(mb->mole_accum), 1e-30);
    if (ref == -1) {
        double n_ref = py_max(fabs(mb->n_in), fabs(mb->n_out));
        mb->closure_ref = (fabs(mb->n_out) > fabs(mb->n_in)) ? BT_REF_N_OUT : BT_REF_N_IN;
        mb->closure_pct = resid * 100 / py_max(n_ref, 1e-30);
    } else if (ref == BT_REF_N_IN && fabs(mb->n_in) > 1e-30) {
        mb->closure_ref = BT_REF_N_IN;
        mb->closure_pct = resid * 100 / fabs(mb->n_in);
    } else {
        mb->closure_ref = BT_REF_N_ACC;
        mb->closure_pct = mb->err_pct;
    }
}

void bt_result_free(BtResult *r)
{
    if (!r) return;
    double **p[] = { &r->t, &r->tau, &r->y1_out, &r->x1_last, &r->P_out, &r->T_out, &r->Tw_out, &r->x2_last,
                     &r->q1_last, &r->q2_last, &r->v_out, &r->T25, &r->T50, &r->T75, &r->Tcustom };
    for (size_t k = 0; k < sizeof p / sizeof p[0]; k++) { free(*p[k]); *p[k] = NULL; }
}

int bt_postprocess(const BtCaseFull *c, int np, const double *tau, const double *Y, BtResult *r)
{
    memset(r, 0, sizeof *r);
    const int N = c->N, n = 6 * N;
    r->np = np; r->N = N; r->trace2 = c->trace2;
    double **arr[] = { &r->t, &r->tau, &r->y1_out, &r->x1_last, &r->P_out, &r->T_out, &r->Tw_out, &r->x2_last,
                       &r->q1_last, &r->q2_last, &r->v_out, &r->T25, &r->T50, &r->T75, &r->Tcustom };
    for (size_t k = 0; k < sizeof arr / sizeof arr[0]; k++) {
        *arr[k] = (double *)malloc(sizeof(double) * (np > 0 ? np : 1));
        if (!*arr[k]) { bt_result_free(r); return -1; }
    }
    double *P5 = malloc(sizeof(double) * np), *T5 = malloc(sizeof(double) * np), *work = malloc(sizeof(double) * (np > 2 * N ? np : 2 * N));
    double *Z = malloc(sizeof(double) * N), *y0 = malloc(sizeof(double) * n), *y2i = malloc(sizeof(double) * N);
    double *y2f = malloc(sizeof(double) * N), *y2o = malloc(sizeof(double) * np), *Pod = malloc(sizeof(double) * np);
    double *Tod = malloc(sizeof(double) * np);
    if (!P5 || !T5 || !work || !Z || !y0 || !y2i || !y2f || !y2o || !Pod || !Tod) {
        free(P5); free(T5); free(work); free(Z); free(y0); free(y2i); free(y2f); free(y2o); free(Pod); free(Tod);
        bt_result_free(r); return -1;
    }
    const BtCase *e = &c->rhs.erg;
    int idx25 = (int)(N * 0.25), idx50 = (int)(N * 0.50), idx75 = (int)(N * 0.75), idxc = -1;
    if (!isnan(c->tProbePct)) {
        double v = rint(c->tProbePct / 100 * (N - 1));            /* Python round(): half to even */
        idxc = (int)(v < 0 ? 0 : (v > N - 1 ? N - 1 : v));
    }
    for (int k = 0; k < np; k++) {
        const double *row = Y + (size_t)k * n;
        r->tau[k] = tau[k];
        r->t[k] = tau[k] * c->Lv0;
        r->y1_out[k] = row[N - 1];
        r->x1_last[k] = row[2 * N - 1];
        r->P_out[k] = row[3 * N - 1] * c->P0;
        r->T_out[k] = row[4 * N - 1] * c->T0 - BT_T_STD;
        r->Tw_out[k] = row[5 * N - 1] * c->T0 - BT_T_STD;
        r->x2_last[k] = row[6 * N - 1];
        r->q1_last[k] = r->x1_last[k] * c->qsat1;
        r->q2_last[k] = r->x2_last[k] * c->qsat2;
        double Pd = row[3 * N - 1], Td = row[4 * N - 1];
        r->v_out[k] = bt_clip_ergun_v(e, bt_ergun_V(e, 2 * (Pd - c->PF_s) / c->dZ, Pd, Td));
        r->T25[k] = row[3 * N + idx25] * c->T0 - BT_T_STD;
        r->T50[k] = row[3 * N + idx50] * c->T0 - BT_T_STD;
        r->T75[k] = row[3 * N + idx75] * c->T0 - BT_T_STD;
        r->Tcustom[k] = idxc < 0 ? NAN : row[3 * N + idxc] * c->T0 - BT_T_STD;
        double P0c = row[2 * N], T0c = row[3 * N];
        double Peh0 = bt_thermal_peclet(e, P0c, T0c);
        P5[k] = P0c + bt_ergun_DP(e, c->vF_s, P0c, T0c) * 0.5 * c->dZ;
        T5[k] = (T0c + c->TF_s * c->vF_s * 0.5 * Peh0 * c->dZ) / (1 + c->vF_s * Peh0 * 0.5 * c->dZ);
        Pod[k] = Pd; Tod[k] = Td;
        y2o[k] = 1.0 - r->y1_out[k];
    }
    bt_build_initial_condition(c, y0);
    const double *fin = Y + (size_t)(np - 1) * n;
    for (int j = 0; j < N; j++) { y2i[j] = 1 - y0[j]; y2f[j] = 1 - fin[j]; }
    bt_linspace(0, c->L, N, Z);
    mole_accum(c, y0, fin, y0 + N, fin + N, y0 + 2 * N, fin + 2 * N, y0 + 3 * N, fin + 3 * N, c->qsat1, Z, work, &r->mb1);
    mole_accum(c, y2i, y2f, y0 + 5 * N, fin + 5 * N, y0 + 2 * N, fin + 2 * N, y0 + 3 * N, fin + 3 * N, c->qsat2, Z, work,
               &r->mb2);
    flux_bal(c, &r->mb1, r->y1_out, c->y_f, P5, T5, r->v_out, Pod, Tod, r->t, np, BT_REF_N_ACC, work);
    r->mb1.q_breakthrough = NAN; r->mb1.q_eq_target = NAN;
    /* comp 2: loading check (breakthrough_loading_check) keeps err_pct; flux closure only closure fields */
    {
        double solid = c->qsat2 * c->rho_s * (1 - c->eps) * c->bed_csa;
        for (int j = 0; j < N; j++) work[j] = solid * fin[5 * N + j];
        double mole_final = bt_simpson(work, Z, N);
        double qb = mole_final / c->mass_ads, qt = c->q2_eq_end;
        double scale = py_max(py_max(fabs(qt), fabs(qb)), 1e-12);
        BtMB f2 = r->mb2;
        flux_bal(c, &f2, y2o, 1.0 - c->y_f, P5, T5, r->v_out, Pod, Tod, r->t, np, c->trace2 ? -1 : BT_REF_N_IN, work);
        r->mb2.n_in = f2.n_in; r->mb2.n_out = f2.n_out; r->mb2.closure_pct = f2.closure_pct; r->mb2.closure_ref = f2.closure_ref;
        r->mb2.q_breakthrough = qb; r->mb2.q_eq_target = qt;
        r->mb2.err_pct = fabs(qt - qb) * 100 / scale;
    }
    double Tbed = bt_simpson(fin + 3 * N, Z, N) / c->L * c->T0;
    double q1a, q2a;
    bt_eq_loading(c, c->y_f, Tbed, &q1a, &q2a);
    r->T_bed_final_C = Tbed - BT_T_STD;
    double swing1 = q1a - c->q1_eq_start;
    r->mb1.T_bed_final_C = r->T_bed_final_C;
    r->mb1.q_eq_actualT = q1a;
    r->mb1.err_pct_actualT = fabs(r->mb1.q_bt - swing1) * 100 / py_max(fabs(swing1), 1e-12);
    r->mb2.T_bed_final_C = r->T_bed_final_C;
    r->mb2.q_eq_actualT = q2a;
    r->mb2.err_pct_actualT = fabs(q2a - r->mb2.q_breakthrough) * 100 / py_max(fabs(q2a), 1e-12);
    double fy1 = r->y1_out[np - 1];
    bt_isotherm_solve_scalar(c->isotherm_mode, &c->comp[0], &c->comp[1], fy1, 1 - fy1, r->P_out[np - 1] / 1e5,
                             r->T_out[np - 1] + BT_T_STD, &r->q1_iast, &r->q2_iast);
    r->q1_dynamic = r->q1_last[np - 1];
    r->q2_dynamic = r->q2_last[np - 1];
    free(P5); free(T5); free(work); free(Z); free(y0); free(y2i); free(y2f); free(y2o); free(Pod); free(Tod);
    return 0;
}

/* bt_run = run_case (without the LSODA/BDF fallbacks: a CVODE failure is reported). */
/* clamp_reported_y1: y1 in (-1e-5, 0) -> 0 in every recorded row (var-major); returns the most negative y1 seen */
double bt_clamp_reported_y1(int N, int np, double *Y)
{
    double mn = 0.0;
    for (int k = 0; k < np; k++) {
        double *row = Y + (size_t)k * 6 * N;
        for (int i = 0; i < N; i++) {
            if (row[i] < mn) mn = row[i];
            if (row[i] < 0 && row[i] > -1e-5) row[i] = 0.0;
        }
    }
    return mn;
}

int bt_run(const BtParams *p, const BtSolveOpts *o, BtCaseFull *c, BtResult *res, BtSolveInfo *info,
           double **tau, double **Y)
{
    memset(res, 0, sizeof *res);
    memset(info, 0, sizeof *info);
    *tau = NULL; *Y = NULL;
    int rc = bt_build_case(p, c);
    if (rc != 0) {
        info->status = rc;
        snprintf(info->message, sizeof info->message, "%s", bt_last_error());
        return rc;
    }
    rc = bt_solve_cvode(c, o, tau, Y, info);
    if (rc != 0) return rc;
    double y1_min = bt_clamp_reported_y1(c->N, info->npoints, *Y);
    if (bt_postprocess(c, info->npoints, *tau, *Y, res) != 0) {
        info->status = -1000;
        snprintf(info->message, sizeof info->message, "post-processing: out of memory");
        return -1000;
    }
    res->y1_min = y1_min;
    return 0;
}
