/* bt_jac.c - Jacobian sparsity (CSC), CVODE constraints, column grouping and the colored finite-difference
 * Jacobian, mirroring bt_engine.py and sksundae 1.2.0 (_cy_cvode.pyx, the FD class used when only a sparsity
 * pattern is given). */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "bt_core.h"

/* build_uniform_stencil_jacobian_sparsity(N, 6, (-2,-1,0,1,2)): cell i of every variable depends on cells i-2..i+2
 * of every variable. Column (dep_var, j) holds rows (eq_var, i) with |i - j| <= 2, ascending (as scipy's CSC). */
int bt_jac_nnz(int N)
{
    int per = 0;
    for (int j = 0; j < N; j++)
        for (int off = -2; off <= 2; off++)
            if (j - off >= 0 && j - off < N) per++;
    return 36 * per;
}

void bt_jac_pattern_csc(int N, int *colptr, int *rowind)
{
    int k = 0, col = 0;
    for (int dep = 0; dep < 6; dep++)
        for (int j = 0; j < N; j++, col++) {
            colptr[col] = k;
            for (int eq = 0; eq < 6; eq++)
                for (int i = j - 2; i <= j + 2; i++)
                    if (i >= 0 && i < N) rowind[k++] = eq * N + i;
        }
    colptr[col] = k;
}

/* build_constraints: y1, x1, x2 >= 0 (1); P, T, Tw > 0 (2). */
void bt_constraints(int N, double *conj)
{
    for (int j = 0; j < N; j++) {
        conj[j] = 1; conj[N + j] = 1; conj[2 * N + j] = 2;
        conj[3 * N + j] = 2; conj[4 * N + j] = 2; conj[5 * N + j] = 1;
    }
}

/* scipy group_columns(A, order): columns permuted by order, then group_sparse (greedy, Curtis-Powell-Reid):
 * the first ungrouped column opens a group; every later ungrouped column whose rows miss the group's rows joins it.
 * groups[c] is the group of ORIGINAL column c. Returns the number of groups. */
int bt_group_columns(int n, const int *colptr, const int *rowind, const int *order, int *groups)
{
    int m = n, ng = 0;
    int *g = (int *)malloc((size_t)n * sizeof(int));
    unsigned char *uni = (unsigned char *)malloc((size_t)m);
    if (!g || !uni) { free(g); free(uni); return -1; }
    for (int i = 0; i < n; i++) g[i] = -1;
    for (int i = 0; i < n; i++) {
        if (g[i] >= 0) continue;
        g[i] = ng;
        int all_grouped = 1;
        memset(uni, 0, (size_t)m);
        int ci = order ? order[i] : i;
        for (int k = colptr[ci]; k < colptr[ci + 1]; k++) uni[rowind[k]] = 1;
        for (int j = 0; j < n; j++) {
            if (g[j] < 0) all_grouped = 0; else continue;
            int cj = order ? order[j] : j, hit = 0;
            for (int k = colptr[cj]; k < colptr[cj + 1]; k++)
                if (uni[rowind[k]]) { hit = 1; break; }
            if (!hit) {
                for (int k = colptr[cj]; k < colptr[cj + 1]; k++) uni[rowind[k]] = 1;
                g[j] = ng;
            }
        }
        if (all_grouped) break;
        ng++;
    }
    int maxg = -1;
    for (int i = 0; i < n; i++) {
        int ci = order ? order[i] : i;
        groups[ci] = g[i];
        if (g[i] > maxg) maxg = g[i];
    }
    free(g); free(uni);
    return maxg + 1;
}

/* sksundae FD Jacobian:
 *   inc = sqrt(eps) * sign(y) * max(sqrt(eps), |y|), sign = +1 for y >= 0
 *   constraints: |c| == 1 and (y+inc)*c <  0 -> inc = -inc;  |c| == 2 and (y+inc)*c <= 0 -> inc = -inc
 *   per group: y_tmp[cols] += inc; f(y_tmp); J[rows, col] = (1/inc[col]) * (f(y_tmp) - fy)[rows]; restore. */
int bt_fd_jacobian(BtRhs *r, double t, const double *y, const double *fy, const double *conj,
                   int ngroups, const int *groups, const int *colptr, const int *rowind,
                   double *Jdata, double *work)
{
    const int n = 6 * bt_rhs_ncells(r);
    double *ytmp = work, *ftmp = work + n;
    const double srur = sqrt(DBL_EPSILON);
    double *inc = (double *)malloc((size_t)n * sizeof(double));
    if (!inc) return -1;
    for (int i = 0; i < n; i++) {
        double a = fabs(y[i]);
        double mx = isnan(a) ? a : (srur > a ? srur : a);      /* np.maximum(srur, |y|) */
        double sign = (y[i] >= 0) ? 1.0 : -1.0;
        inc[i] = srur * sign * mx;
        if (conj) {
            double cj = conj[i];
            if (fabs(cj) == 1 && (y[i] + inc[i]) * cj < 0) inc[i] *= -1;
            else if (fabs(cj) == 2 && (y[i] + inc[i]) * cj <= 0) inc[i] *= -1;
        }
        ytmp[i] = y[i];
    }
    for (int gidx = 0; gidx < ngroups; gidx++) {
        for (int c = 0; c < n; c++)
            if (groups[c] == gidx) ytmp[c] += inc[c];
        bt_rhs_eval(r, t, ytmp, ftmp);
        for (int c = 0; c < n; c++) {
            if (groups[c] != gidx) continue;
            double inv = 1. / inc[c];
            for (int k = colptr[c]; k < colptr[c + 1]; k++) Jdata[k] = inv * (ftmp[rowind[k]] - fy[rowind[k]]);
            ytmp[c] = y[c];
        }
    }
    free(inc);
    return 0;
}
