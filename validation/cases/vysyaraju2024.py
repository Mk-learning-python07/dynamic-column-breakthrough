"""Vysyaraju et al. (2024) dynamic column breakthrough: N2 (+He) on binderless zeolite 5A, He-filled bed.
Inputs from Tables 1-2; Dm scaled 1/P at 11.2 bar (README)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import adsorbed_loading, read_xy, cross, nrmse, rmse, comparison, style, legend_handles, FIGURES
import bt_engine as E

CASE = 'vysyaraju2024'
N_GRID = 40
CP_N2, CP_HE = 1040 * 0.028013, 5193 * 0.0040026       # Table 1 (J/kg/K) -> J/mol/K
DM_1BAR = 6.75e-5                                        # Table 1, at the 0.95 bar runs; scaled 1/P at 11.2 bar


def case(yN2, sccm, P_bar, T, **over):
    p = dict(E.HAGHPANAH2013_PRESET)                     # same model equations as the paper (SI Eqs S5-S12)
    p.update({'gas1': 'N2', 'gas2': 'He', 'y_Feed': yN2, 'T_Feed_C': T - 273.15, 'T_amb': float(T),
              'P_Feed_bar': P_bar, 'flowMode': 'Q', 'Q_Feed': sccm / 1000.0,
              'L_column': 0.305, 'r_in': 0.017, 'r_out': 0.019, 'epsilon': 0.35, 'epsilon_p': 0.33, 'tort': 3.0,
              'r_p': 1.03e-3, 'rho_s': 1183.6, 'Cp_s': 960.0, 'Cp_gas': yN2 * CP_N2 + (1 - yN2) * CP_HE,
              'mu': 1.72e-5, 'k_z': 0.026, 'h_in': 15.0, 'h_out': 15.0, 'rho_w': 7800.0, 'Cp_w': 502.0, 'k_w': 16.0,
              'isothermMode': 'competitive',
              'comp1': {'model': 'DSL', 'params': {'qsb': 3.072, 'b0': 1.576e-6, 'dHb': -18090.0,
                                                   'qsd': 0.646, 'd0': 9.195e-6, 'dHd': -19360.0, '_basis': 'concM3'}},
              'comp2': {'model': 'SSL', 'params': {'qs': 1.0, 'b0': 0.0, 'dH': 0.0, '_basis': 'bar'}},
              'heatCfg1': {'mode': 'auto'}, 'heatCfg2': {'mode': 'auto'},
              'dispModel': 'r76', 'useErgunInertial': False,
              'mtcMode': 'macropore', 'resFlags': {'film': False, 'macro': True, 'knudsen': False, 'micro': False},
              'thermalMode': 'nonisothermal', 'dmMode': 'custom', 'Dm_custom': DM_1BAR * 0.95 / P_bar,
              'tProbePct': 50.0})
    p.update(over); return p


RUNS = {  # name: (file stem, mode, y_N2, sccm, P bar, T K, t_run s)
    'Fig4a 100 % N2, 500 sccm':       ('Fig4a_ads100', 'ads', 1.0, 500, 0.95, 295, 6000),
    'Fig4b desorption, He 500 sccm':  ('Fig4b_des100', 'des', 1.0, 500, 0.95, 295, 6000),
    'Fig5a 100 % N2, 118 sccm':       ('Fig5a_N2100_118sccm', 'ads', 1.0, 118, 0.95, 298, 6000),
    'Fig5a 74.5 % N2, 411 sccm':      ('Fig5a_N2745_411sccm', 'ads', 0.745, 411, 0.95, 298, 3000),
    'Fig5a 51.5 % N2, 430 sccm':      ('Fig5a_N2515_430sccm', 'ads', 0.515, 430, 0.95, 298, 3000),
    'Fig5b 100 % N2, 11.2 bar':       ('Fig5b_N2100_11bar', 'ads', 1.0, 116, 11.2, 303, 12000)}



def ld(stem, kind):
    return read_xy(CASE, f'Vysyaraju2024_{stem}_{kind}.csv')


def run(n_grid=None):
    n = n_grid or N_GRID
    sims, out = {}, []
    for name, (stem, mode, y, q, P, T, tr) in RUNS.items():
        over = {'Cp_gas': CP_HE} if mode == 'des' else {}
        r = E.run_case(mode, case(y, q, P, T, **over), N_grid=n, t_run=float(tr)); c = r.case
        tb, ya, Ta = r.t * c.v0 / c.L, np.asarray(r.y1_out), np.asarray(r.Tcustom) + 273.15
        sims[name] = (tb, ya, Ta)
        cname = name.split(' ', 1)[1]
        if stem == 'Fig4a_ads100':
            q_ads = adsorbed_loading(r)
            out.append(comparison(cname, 'N2 loading [mol/kg] (text: 0.56)', 'experiment', q_ads, 0.56, 'rel', kind='loading'))
        if stem == 'Fig4b_des100':
            out.append(comparison(cname, 'N2 desorbed [mol/kg] (text: 0.58)', 'experiment', -adsorbed_loading(r), 0.58, 'rel', kind='loading'))
        for kind, ag in (('measured', 'experiment'), ('papermodel', 'paper model')):
            tx, yx = ld(stem + '_y', kind)
            out.append(comparison(cname, 'outlet y_N2', ag, nrmse(tx, yx, tb, ya, y), None, 'NRMSE'))
            if mode == 'ads':
                out.append(comparison(cname, 'front time (y = y_F/2)', ag, cross(tb, ya, 0.5 * y), cross(tx, yx, 0.5 * y), 'rel'))
            else:
                out.append(comparison(cname, 'desorption time (y = 0.1)', ag, cross(tb, ya, 0.1, True), cross(tx, yx, 0.1, True), 'rel'))
            if stem.startswith('Fig4'):
                tT, TT = ld(stem + '_T', kind)
                out.append(comparison(cname, 'centre temperature', ag, rmse(tT, TT, tb, Ta), None, 'RMSE', 'K'))
                pk = (float(Ta.max()), float(TT.max())) if mode == 'ads' else (float(Ta.min()), float(TT.min()))
                out.append(comparison(cname, 'centre T peak' if mode == 'ads' else 'centre T minimum', ag, pk[0], pk[1], 'abs', 'K'))
    return {'comparisons': out, 'figures': plot(sims)}


def plot(sims):
    plt = style()
    PUR, RED, GRN, BRN = '#7300e6', '#e00000', '#009900', '#996600'
    f, ax = plt.subplots(2, 2, figsize=(10, 6.6), sharex='col')
    for j, (name, stem, xmax) in enumerate((('Fig4a 100 % N2, 500 sccm', 'Fig4a_ads100', 520),
                                            ('Fig4b desorption, He 500 sccm', 'Fig4b_des100', 550))):
        tb, ya, Ta = sims[name]
        for i, (q, yl, sim) in enumerate((('y', 'y$_{N_2}$ [-]', ya), ('T', 'T [K]', Ta))):
            a = ax[i, j]
            a.plot(*ld(f'{stem}_{q}', 'measured'), 'o', mfc='none', color=PUR, ms=4)
            a.plot(*ld(f'{stem}_{q}', 'papermodel'), '--', color=PUR, lw=1.1, alpha=0.8)
            a.plot(tb, sim, '-', color=PUR, lw=1.8)
            a.set(ylabel=yl, xlim=(0, xmax))
        ax[1, j].set_xlabel(r'$\bar t = t\,v_0/L$ [-]')
    ax[0, 0].set_title('(a) adsorption, 100 % N$_2$, 500 sccm'); ax[0, 1].set_title('(b) desorption with He')
    ax[0, 0].legend(handles=legend_handles([]), frameon=False, fontsize=8, loc='center right')
    f.suptitle('Vysyaraju et al. (2024) Fig. 4: N$_2$ on zeolite 5A, 0.95 bar, 295 K', fontsize=11)
    f.tight_layout(); p1 = f'{FIGURES}/{CASE}_fig4.png'; f.savefig(p1, dpi=130); plt.close(f)
    f, ax = plt.subplots(1, 2, figsize=(10, 4))
    ser = (('Fig5a 100 % N2, 118 sccm', 'Fig5a_N2100_118sccm', PUR), ('Fig5a 74.5 % N2, 411 sccm', 'Fig5a_N2745_411sccm', RED),
           ('Fig5a 51.5 % N2, 430 sccm', 'Fig5a_N2515_430sccm', GRN), ('Fig5b 100 % N2, 11.2 bar', 'Fig5b_N2100_11bar', BRN))
    for name, stem, col in ser:
        a = ax[1] if 'Fig5b' in name else ax[0]; tb, ya, _ = sims[name]
        a.plot(*ld(stem + '_y', 'measured'), 'o', mfc='none', color=col, ms=4)
        a.plot(*ld(stem + '_y', 'papermodel'), '--', color=col, lw=1.1, alpha=0.8)
        a.plot(tb, ya, '-', color=col, lw=1.6)
    ax[0].set(xlim=(0, 100), ylim=(0, 1.02), xlabel=r'$\bar t$ [-]', ylabel='y$_{N_2}$ [-]', title='(a) 0.95 bar, 298 K')
    ax[1].set(xlim=(0, 20), ylim=(0, 1.02), xlabel=r'$\bar t$ [-]', title='(b) 11.2 bar, 303 K')
    ax[0].legend(handles=legend_handles([(n.split(' ', 1)[1], c) for n, _, c in ser[:3]]), frameon=False, fontsize=7.5, loc='lower right')
    f.suptitle('Vysyaraju et al. (2024) Fig. 5: N$_2$ breakthrough on zeolite 5A', fontsize=11)
    f.tight_layout(); p2 = f'{FIGURES}/{CASE}_fig5.png'; f.savefig(p2, dpi=130); plt.close(f)
    return [p1, p2]
