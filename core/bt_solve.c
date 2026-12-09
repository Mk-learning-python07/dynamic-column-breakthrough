/* bt_solve.c - CVODE driver (bt_engine._solve_states, CVODE tier, as configured by sksundae 1.2.0).
 * Linear solver: SUNDIALS band LU (BSD-3). The solver sees the unknowns cell by cell (index 6*i + v), where the
 * Jacobian has half-bandwidth 17 at any N; rhs and the FD Jacobian keep bt_engine's variable-major layout (v*N + i).
 * Jacobian: the P2 colored finite difference (sksundae's increments), groups in natural column order. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <cvode/cvode.h>
#include <nvector/nvector_serial.h>
#include <sunlinsol/sunlinsol_band.h>
#include <sunmatrix/sunmatrix_band.h>
#include "bt_core.h"

#define BT_BW 17

typedef struct {
    BtRhs *r;
    int N, n, nnz, ngroups;
    double *yv, *fv, *fyv, *conj_v, *Jdata, *work;
    int *colptr, *rowind, *groups;
    long nfev_jac;
} Ud;

/* variable-major index k = v*N + i  <->  cell-major m = 6*i + v */
static int cm(int k, int N) { return 6 * (k % N) + k / N; }

static void to_var_major(const double *cmv, double *vm, int N)
{
    for (int i = 0; i < N; i++)
        for (int v = 0; v < 6; v++) vm[v * N + i] = cmv[6 * i + v];
}

static void to_cell_major(const double *vm, double *cmv, int N)
{
    for (int i = 0; i < N; i++)
        for (int v = 0; v < 6; v++) cmv[6 * i + v] = vm[v * N + i];
}

static int f_rhs(sunrealtype t, N_Vector y, N_Vector ydot, void *ud_)
{
    Ud *u = (Ud *)ud_;
    to_var_major(N_VGetArrayPointer(y), u->yv, u->N);
    bt_rhs_eval(u->r, t, u->yv, u->fv);
    to_cell_major(u->fv, N_VGetArrayPointer(ydot), u->N);
    return 0;
}

static int f_jac(sunrealtype t, N_Vector y, N_Vector fy, SUNMatrix J, void *ud_, N_Vector t1, N_Vector t2, N_Vector t3)
{
    (void)t1; (void)t2; (void)t3;
    Ud *u = (Ud *)ud_;
    to_var_major(N_VGetArrayPointer(y), u->yv, u->N);
    to_var_major(N_VGetArrayPointer(fy), u->fyv, u->N);
    if (bt_fd_jacobian(u->r, t, u->yv, u->fyv, u->conj_v, u->ngroups, u->groups, u->colptr, u->rowind,
                       u->Jdata, u->work) != 0) return -1;
    u->nfev_jac += u->ngroups;
    SUNMatZero(J);
    for (int col = 0; col < u->n; col++) {
        int mc = cm(col, u->N);
        for (int k = u->colptr[col]; k < u->colptr[col + 1]; k++)
            SM_ELEMENT_B(J, cm(u->rowind[k], u->N), mc) = u->Jdata[k];
    }
    return 0;
}

void bt_solve_default_opts(BtSolveOpts *o)
{
    o->rtol = 1e-6; o->atol = 1e-9; o->first_step = 1e-5; o->min_step = 0.0; o->max_step = 0.0;
    o->max_num_steps = 500000; o->max_order = 5; o->max_nonlin_iters = 3; o->max_conv_fails = 10;
    o->jitter_seed = 0; o->jitter_amp = 0.0;
    o->max_record_mb = 200.0; o->max_wall_s = 900.0; o->stab_lim_det = 1; o->stall_order = 4;
}

void bt_free(void *p) { free(p); }

static void set_msg(BtSolveInfo *info, int status, const char *msg)
{
    info->status = status;
    snprintf(info->message, sizeof info->message, "%s", msg);
}

int bt_solve_cvode(const BtCaseFull *c, const BtSolveOpts *o, double **tau_out, double **y_out, BtSolveInfo *info)
{
    memset(info, 0, sizeof *info);
    *tau_out = NULL; *y_out = NULL;
    const int N = c->N, n = 6 * N;
    int err = 0;
    Ud u;
    memset(&u, 0, sizeof u);
    u.N = N; u.n = n;
    u.r = bt_rhs_create(&c->rhs, &err);
    if (!u.r) { set_msg(info, -1000, "bt_rhs_create failed"); return info->status; }
    if (o->jitter_seed) bt_rhs_set_jitter(u.r, o->jitter_seed, o->jitter_amp);
    u.nnz = bt_jac_nnz(N);
    u.yv = malloc(sizeof(double) * n); u.fv = malloc(sizeof(double) * n); u.fyv = malloc(sizeof(double) * n);
    u.Jdata = malloc(sizeof(double) * u.nnz); u.work = malloc(sizeof(double) * 2 * n);
    u.colptr = malloc(sizeof(int) * (n + 1)); u.rowind = malloc(sizeof(int) * u.nnz); u.groups = malloc(sizeof(int) * n);
    u.conj_v = c->use_inertial ? malloc(sizeof(double) * n) : NULL;
    double *y0v = malloc(sizeof(double) * n);
    long cap = 4096, np = 0;
    double *T = malloc(sizeof(double) * cap), *Y = malloc(sizeof(double) * cap * n);
    SUNContext ctx = NULL; void *mem = NULL; N_Vector y = NULL, cons = NULL; SUNMatrix A = NULL; SUNLinearSolver LS = NULL;
    if (!u.yv || !u.fv || !u.fyv || !u.Jdata || !u.work || !u.colptr || !u.rowind || !u.groups || !y0v || !T || !Y ||
        (c->use_inertial && !u.conj_v)) { set_msg(info, -1000, "out of memory"); goto done; }
    bt_jac_pattern_csc(N, u.colptr, u.rowind);
    u.ngroups = bt_group_columns(n, u.colptr, u.rowind, NULL, u.groups);
    info->ngroups = u.ngroups;
    if (u.conj_v) bt_constraints(N, u.conj_v);
    bt_build_initial_condition(c, y0v);

    if (SUNContext_Create(SUN_COMM_NULL, &ctx) != 0) { set_msg(info, -1000, "SUNContext_Create failed"); goto done; }
    y = N_VNew_Serial(n, ctx);
    to_cell_major(y0v, N_VGetArrayPointer(y), N);
    mem = CVodeCreate(CV_BDF, ctx);
    int flag = CVodeInit(mem, f_rhs, 0.0, y);
    if (!flag) flag = CVodeSetUserData(mem, &u);
    if (!flag) flag = CVodeSStolerances(mem, o->rtol, o->atol);
    A = SUNBandMatrix(n, BT_BW, BT_BW, ctx);
    LS = SUNLinSol_Band(y, A, ctx);
    if (!flag) flag = CVodeSetLinearSolver(mem, LS, A);
    if (!flag) flag = CVodeSetJacFn(mem, f_jac);
    if (!flag) flag = CVodeSetMaxNonlinIters(mem, o->max_nonlin_iters);
    if (!flag) flag = CVodeSetMaxConvFails(mem, o->max_conv_fails);
    if (!flag) flag = CVodeSetInitStep(mem, o->first_step);
    if (!flag) flag = CVodeSetMinStep(mem, o->min_step);
    if (!flag) flag = CVodeSetMaxStep(mem, o->max_step);
    if (!flag) flag = CVodeSetMaxOrd(mem, o->max_order);
    if (!flag) flag = CVodeSetMaxNumSteps(mem, o->max_num_steps);
    if (!flag && o->stab_lim_det) flag = CVodeSetStabLimDet(mem, SUNTRUE);
    if (!flag && u.conj_v) {
        cons = N_VNew_Serial(n, ctx);
        to_cell_major(u.conj_v, N_VGetArrayPointer(cons), N);
        flag = CVodeSetConstraints(mem, cons);
    }
    if (!flag) flag = CVodeSetStopTime(mem, c->tau_run);
    if (flag) { snprintf(info->message, sizeof info->message, "CVODE setup failed: %s", CVodeGetReturnFlagName(flag));
                info->status = -1000; goto done; }

    T[0] = 0.0;
    memcpy(Y, y0v, sizeof(double) * n);
    np = 1;
    time_t wall0 = time(NULL);
    long acc[7] = { 0, 0, 0, 0, 0, 0, 0 };
    info->t_order_cap = -1.0;
    for (;;) {
        if (o->max_record_mb > 0 && (double)np * (n + 1) * sizeof(double) > o->max_record_mb * 1048576.0) {
            snprintf(info->message, sizeof info->message, "memory budget of %.0f MB for the recorded trajectory used up "
                     "at t=%.4gs of the requested %.4gs after %ld steps", o->max_record_mb, T[np - 1] * c->Lv0,
                     c->t_run, np - 1);
            info->status = -1003; break;
        }
        if (o->max_wall_s > 0 && difftime(time(NULL), wall0) > o->max_wall_s) {
            snprintf(info->message, sizeof info->message, "time budget of %.0f s used up at t=%.4gs of the requested "
                     "%.4gs after %ld steps", o->max_wall_s, T[np - 1] * c->Lv0, c->t_run, np - 1);
            info->status = -1003; break;
        }
        sunrealtype tt;
        flag = CVode(mem, c->tau_run, y, &tt, CV_ONE_STEP);
        if (np == cap) {
            cap *= 2;
            if (o->max_record_mb > 0 && (double)cap * (n + 1) * sizeof(double) > o->max_record_mb * 1048576.0)
                cap = (long)(o->max_record_mb * 1048576.0 / ((n + 1) * sizeof(double))) + 2;
            double *T2 = realloc(T, sizeof(double) * cap), *Y2 = realloc(Y, sizeof(double) * cap * n);
            if (!T2 || !Y2) { if (T2) T = T2; if (Y2) Y = Y2; set_msg(info, -1000, "out of memory"); goto done; }
            T = T2; Y = Y2;
        }
        T[np] = tt;
        to_var_major(N_VGetArrayPointer(y), Y + (size_t)np * n, N);
        np++;
        if (flag < 0) {
            snprintf(info->message, sizeof info->message, "%s", CVodeGetReturnFlagName(flag));
            info->status = flag;
            break;
        }
        if (flag == CV_TSTOP_RETURN) break;
        if (o->stall_order > 0 && info->t_order_cap < 0 && np > BT_STALL_STEPS &&
            T[np - 1] - T[np - 1 - BT_STALL_STEPS] < BT_STALL_FRAC * c->tau_run) {
            /* stalled: restart from the current state with the order capped (CVodeSetMaxOrd alone is unsafe while
               the current order is above the new cap, so re-initialise) */
            long v;
            if (!CVodeGetNumSteps(mem, &v)) acc[0] += v;
            if (!CVodeGetNumRhsEvals(mem, &v)) acc[1] += v;
            if (!CVodeGetNumJacEvals(mem, &v)) acc[2] += v;
            if (!CVodeGetNumLinSolvSetups(mem, &v)) acc[3] += v;
            if (!CVodeGetNumErrTestFails(mem, &v)) acc[4] += v;
            if (!CVodeGetNumNonlinSolvIters(mem, &v)) acc[5] += v;
            if (!CVodeGetNumNonlinSolvConvFails(mem, &v)) acc[6] += v;
            info->t_order_cap = tt * c->Lv0;
            flag = CVodeSetMaxOrd(mem, o->stall_order);
            if (!flag) flag = CVodeReInit(mem, tt, y);
            if (!flag) flag = CVodeSetInitStep(mem, 0.0);
            if (flag) { snprintf(info->message, sizeof info->message, "CVODE re-init after a stall failed: %s",
                                 CVodeGetReturnFlagName(flag)); info->status = -1000; break; }
        }
    }
    info->t_last = T[np - 1];
    if (!info->status && (np < 2 || T[np - 1] < c->tau_run * (1 - 1e-6))) {
        snprintf(info->message, sizeof info->message, "stopped at t=%.1fs of the requested %.1fs without reporting an "
                 "error (usually max_num_steps)", T[np - 1] * c->Lv0, c->t_run);
        info->status = -1001;
    }
    if (!info->status) {
        long bad = 0;
        for (size_t k = 0; k < (size_t)np * n; k++) bad += !isfinite(Y[k]);
        if (bad) { snprintf(info->message, sizeof info->message, "%ld non-finite value(s) in the state vector", bad);
                   info->status = -1002; }
    }
done:
    info->npoints = (int)np;
    info->peak_v = u.r ? bt_rhs_peak_v(u.r) : 0.0;
    info->nfev_jac = u.nfev_jac;
    if (mem) {
        long v;
        if (!CVodeGetNumSteps(mem, &v)) info->nsteps = v + acc[0];
        if (!CVodeGetNumRhsEvals(mem, &v)) info->nfev = v + acc[1];
        if (!CVodeGetNumJacEvals(mem, &v)) info->njev = v + acc[2];
        if (!CVodeGetNumLinSolvSetups(mem, &v)) info->nlinsetups = v + acc[3];
        if (!CVodeGetNumErrTestFails(mem, &v)) info->netf = v + acc[4];
        if (!CVodeGetNumNonlinSolvIters(mem, &v)) info->nni = v + acc[5];
        if (!CVodeGetNumNonlinSolvConvFails(mem, &v)) info->ncfn = v + acc[6];
        CVodeFree(&mem);
    }
    if (LS) SUNLinSolFree(LS);
    if (A) SUNMatDestroy(A);
    if (y) N_VDestroy(y);
    if (cons) N_VDestroy(cons);
    if (ctx) SUNContext_Free(&ctx);
    bt_rhs_free(u.r);
    free(u.yv); free(u.fv); free(u.fyv); free(u.Jdata); free(u.work); free(u.colptr); free(u.rowind);
    free(u.groups); free(u.conj_v); free(y0v);
    if (info->status == 0) { *tau_out = T; *y_out = Y; }
    else { *tau_out = T; *y_out = Y; }   /* partial trajectory kept for diagnostics; caller frees either way */
    return info->status;
}
