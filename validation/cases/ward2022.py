"""Ward & Pini (2022), Adsorption 28, 161-183, Fig. 2: pure CO2 into a He-filled activated-carbon bed at
50, 100 and 200 cm3/min. Inputs from Tables 1, 2, 6 and Eqs. 4-10 (evaluated in derived())."""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import read_xy, cross, nrmse, rmse, comparison, style, legend_handles, FIGURES

CASE = 'ward2022'
N_GRID = 60
T_RUN = 3000.0
R = 8.314

# Table 1 (Ward & Pini 2022; from their ref. [5])
L, R_IN, R_OUT = 0.286, 0.00945, 0.0127
EPS, EPS_P, TAU_P, R_P = 0.456, 0.59, 3.0, 1.5e-3
RHO_B, CP_S, CP_G_MASS, K_S, MU, D_M = 435.0, 1040.0, 840.0, 0.63, 1.72e-5, 0.605e-5
K_G = 9.38e-3 * 1.730735                       # 9.38e-3 Btu/(hr ft F) in W/(m K)
T_F, T_A_TABLE, P_F, W_CO2 = 293.0, 291.4, 1e5, 0.044
RHO_W, CP_W, K_W = 2700.0, 902.0, 205.0
CP_AIR, MU_AIR, K_AIR, W_AIR, U_AIR = 1012.0, 1.81e-5, 25.8e-3, 0.029, 0.5
# Table 2: dual-site Langmuir, concentration form (the table labels site 2's rows "1" by mistake)
DSL = dict(qsb=0.418, b0=2.05e-6, dHb=-29980.0, qsd=6.04, d0=3.32e-6, dHd=-20367.0)
H_IN = {50: 77.5, 100: 57.9, 200: 45.2}       # Table 6, fitted by the authors per flow
T_AMB = 293.0                                  # ambient and wall ends: see README ("Ambient temperature")
FLOWS = (50, 100, 200)


def derived(q_ccm):
    """The paper's per-flow quantities from Table 1: interstitial feed velocity, LDF coefficient (Eqs. 6-7),
    axial thermal conductivity (Eqs. 8-10), dispersion (Eq. 4 x 4) and outside coefficient (Eq. 5).

    Inputs:
        q_ccm : int - feed flow [cm3/min], taken at feed conditions
    Outputs:
        d : dict - vF [m/s], k1 [1/s], Kz [W/(m K)], DL [m2/s], hout [W/(m2 K)]
    """
    v_f = q_ccm * 1e-6 / 60 / (math.pi * R_IN ** 2 * EPS)
    rho = P_F * W_CO2 / (R * T_F)
    sc, re_p = MU / (D_M * rho), 2 * R_P * EPS * v_f * rho / MU
    k_f = (2 + 1.1 * sc ** (1 / 3) * re_p ** 0.6) * D_M / (2 * R_P)
    k1 = 1.0 / (R_P / (3 * k_f) + TAU_P * R_P ** 2 / (15 * EPS_P * D_M))
    n = 0.28 - 0.757 * math.log10(EPS) - 0.057 * math.log10(K_S / K_G)
    kz = K_G * (K_S / K_G) ** n + 0.75 * K_G * (CP_G_MASS * MU / K_G) * re_p
    d_l = 4.0 * (0.7 * D_M + v_f * R_P)
    rho_air = P_F * W_AIR / (R * T_A_TABLE)
    nu = 0.027 * (rho_air * U_AIR * 2 * R_OUT / MU_AIR) ** 0.8 * (CP_AIR * MU_AIR / K_AIR) ** (1 / 3)
    return dict(vF=v_f, k1=k1, Kz=kz, DL=d_l, hout=nu * K_AIR / (2 * R_OUT))


def case_params(q_ccm):
    """Engine inputs for one flow.

    Inputs:
        q_ccm : int - feed flow [cm3/min]
    Outputs:
        p : dict - run_case parameters
    """
    d = derived(q_ccm)
    return {
        'y_Feed': 1.0, 'T_Feed_C': T_F - 273.15, 'P_Feed_bar': P_F / 1e5, 'T_amb': T_AMB,
        'flowMode': 'v0', 'v0_input': d['vF'], 'Q_Feed': 0.0,
        'L_column': L, 'r_in': R_IN, 'r_out': R_OUT, 'epsilon': EPS, 'epsilon_p': EPS_P, 'r_p': R_P,
        'tort': TAU_P, 'mu': MU, 'rho_s': RHO_B / (1 - EPS), 'Cp_s': CP_S, 'Cp_gas': CP_G_MASS * W_CO2,
        'k_z': d['Kz'], 'h_in': H_IN[q_ccm], 'h_out': d['hout'], 'rho_w': RHO_W, 'Cp_w': CP_W, 'k_w': K_W,
        'gas1': 'CO2', 'gas2': 'He', 'isothermMode': 'competitive',
        'comp1': {'model': 'DSL', 'params': dict(DSL, _basis='concM3')},
        'comp2': {'model': 'SSL', 'params': {'qs': 0.0, 'b0': 0.0, 'dH': 0.0, '_basis': 'concM3'}},
        'heatCfg1': {'mode': 'const', 'value': DSL['dHb'] - R * T_F}, 'heatCfg2': {'mode': 'const', 'value': 0.0},
        'dispModel': 'custom', 'DL_custom': d['DL'], 'useErgunInertial': False,
        'mtcMode': 'constant', 'kLDF1': d['k1'], 'kLDF2': 1.0,
        'resFlags': {'film': False, 'macro': True, 'knudsen': False, 'micro': False},
        'useKnudsenSolo': False, 'r_pore': 1e-7, 'Dc1': 1e-11, 'Rc1': 1e-6, 'Dc2': 1e-11, 'Rc2': 1e-6,
        'thermalMode': 'nonisothermal', 'dmMode': 'custom', 'Dm_custom': D_M, 'tProbePct': 25.0,
    }



def simulate(q_ccm, n_grid):
    import bt_engine as E
    r = E.run_case('ads', case_params(q_ccm), N_grid=n_grid, t_run=T_RUN)
    v0 = derived(q_ccm)['vF']
    return dict(t=np.asarray(r.t), y=np.asarray(r.y1_out), T=np.asarray(r.Tcustom) + 273.15,
                f=np.asarray(r.v_out) * v0 * EPS * math.pi * R_IN ** 2 * 6e7)


def f(q, k, src):
    return read_xy(CASE, f'Ward2022_Fig2_Q{q}_{k}_{src}.csv')


def run(n_grid=None):
    n = n_grid or N_GRID
    sims, out = {}, []
    for q in FLOWS:
        s = sims[q] = simulate(q, n)
        c = f'{q} ccm'
        for src, ag in (('measured', 'experiment'), ('papermodel', 'paper model')):
            ty, yy = f(q, 'yCO2', src)
            tT, TT = f(q, 'Ttc', src)
            out.append(comparison(c, 'outlet y_CO2', ag, nrmse(ty, yy, s['t'], s['y'], 1.0), None, 'NRMSE'))
            t50r = cross(ty, yy, 0.5)
            if t50r == t50r:
                out.append(comparison(c, 'front time (y = 0.5)', ag, cross(s['t'], s['y'], 0.5), t50r, 'rel'))
            out.append(comparison(c, 'thermocouple T at L/4', ag, rmse(tT, TT, s['t'], s['T']), None, 'RMSE', 'K'))
            out.append(comparison(c, 'thermocouple peak', ag, float(s['T'].max()), float(np.max(TT)), 'abs', 'K'))
        tf, ff = f(q, 'flow', 'measured')                      # m3/s in the file
        out.append(comparison(c, 'outlet flow (/ feed flow)', 'experiment', nrmse(tf, ff * 6e7, s['t'], s['f'], q), None, 'NRMSE'))
    return {'comparisons': out, 'figures': [plot(sims)]}


def plot(sims):
    plt = style()
    col = {50: '#000000', 100: '#1F4FD1', 200: '#D62A1E'}
    fig, ax = plt.subplots(3, 1, figsize=(7.5, 10), sharex=True)
    for q, s in sims.items():
        for i, (k, sim) in enumerate((('yCO2', s['y']), ('Ttc', s['T']), ('flow', s['f']))):
            sc = 6e7 if k == 'flow' else 1.0
            tm, vm = f(q, k, 'measured'); tp, vp = f(q, k, 'papermodel')
            ax[i].plot(tm, vm * sc, 'o', ms=5, mfc='none', mec=col[q], mew=1.1)
            ax[i].plot(tp, vp * sc, '--', color=col[q], lw=1.2, alpha=0.85)
            ax[i].plot(s['t'], sim, '-', color=col[q], lw=2)
    ax[0].set(ylim=(0, 1.05), ylabel='outlet y$_{CO_2}$ [-]')
    ax[1].set(ylim=(290, 320), ylabel='T at z = L/4 [K]')
    ax[2].set(ylim=(0, 210), ylabel='outlet flow [cm$^3$/min]', xlabel='t [s]', xlim=(0, T_RUN))
    ax[1].legend(handles=legend_handles([(f'{q} cm$^3$/min', col[q]) for q in FLOWS]), loc='upper right',
                 frameon=False, fontsize=9, ncol=2)
    fig.suptitle('Ward & Pini (2022) Fig. 2: pure CO$_2$ on activated carbon, He-filled bed, 1 bar, 293 K', fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    path = f'{FIGURES}/{CASE}_fig2.png'; fig.savefig(path, dpi=130); plt.close(fig)
    return path
