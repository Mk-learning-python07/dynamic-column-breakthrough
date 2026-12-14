"""Zafanelli et al. (2023) binary runs B1-B3: CH4/H2 80/20 on binder-free 13X at 273 / 231 / 195 K, bed saturated
with H2. Inputs from Tables 2, 4 and SI Tables S2, S5."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import adsorbed_loading, read_xy, cross, nrmse, comparison, style, legend_handles, FIGURES
import bt_engine as E

CASE = 'zafanelli2023'
N_GRID = 40
R, T_REF = 8.314, 195.0                                   # Table 2 affinities are given at 195 K
RUNS = {  # Table S5 (T, P, mLn/min at 273.15 K and 1 bar) + Table 4 (k_LDF CH4, D_ax, K_ax, Cp_g)
    'B1': dict(T=273.15, P=18.0, Qn=19.2, kCH4=1.30e-2, Dax=4.08e-6, Kax=1.00, Cpg=33.5),
    'B2': dict(T=231.15, P=15.0, Qn=18.7, kCH4=1.15e-2, Dax=3.11e-6, Kax=0.95, Cpg=32.6),
    'B3': dict(T=195.15, P=12.0, Qn=18.4, kCH4=1.02e-2, Dax=3.67e-6, Kax=0.92, Cpg=31.9)}
Q_CH4_S5 = {'B1': 4.63, 'B2': 5.97, 'B3': 6.79}         # Table S5: CH4 loading from the breakthrough [mol/kg]


def b_inf(b_ref, dH):
    """Affinity pre-factor [1/bar] at infinite T from the value at T_REF: b = b_inf exp(-dH/RT)."""
    return b_ref * np.exp(dH / (R * T_REF))


def case(run, **over):
    d = RUNS[run]; p = dict(E.HAGHPANAH2013_PRESET)
    p.update({'gas1': 'CH4', 'gas2': 'H2', 'y_Feed': 0.80, 'T_Feed_C': d['T'] - 273.15, 'T_amb': d['T'],
              'P_Feed_bar': d['P'], 'flowMode': 'Q', 'Q_Feed': d['Qn'] / 1000.0 * 1e5 / E.P_STD,
              'L_column': 0.10, 'r_in': 0.0023, 'r_out': 0.003175, 'epsilon': 0.40, 'epsilon_p': 0.39,
              'r_p': 1.0e-3, 'rho_s': 1085.0, 'Cp_s': 1100.0, 'Cp_gas': d['Cpg'], 'mu': 1.0e-5,
              'k_z': d['Kax'], 'h_in': 40.0, 'h_out': 1000.0, 'rho_w': 8000.0, 'Cp_w': 500.0, 'k_w': 16.0,
              'isothermMode': 'competitive',
              'comp1': {'model': 'DSL', 'params': {'qsb': 2.13, 'b0': b_inf(0.41, -16100.0), 'dHb': -16100.0,
                                                   'qsd': 5.12, 'd0': b_inf(8.04, -18000.0), 'dHd': -18000.0,
                                                   '_basis': 'bar'}},
              'comp2': {'model': 'SSL', 'params': {'qs': 12.65, 'b0': b_inf(0.016, -7000.0), 'dH': -7000.0,
                                                   '_basis': 'bar'}},
              'heatCfg1': {'mode': 'auto'}, 'heatCfg2': {'mode': 'auto'},
              'mtcMode': 'constant', 'kLDF1': d['kCH4'], 'kLDF2': 1.0,
              'dispModel': 'custom', 'DL_custom': d['Dax'], 'useErgunInertial': False,
              'thermalMode': 'nonisothermal'})
    p.update(over); return p



def ld(run_, gas):
    return read_xy(CASE, f'Zafanelli2023_Fig6_{run_}_{gas}_measured.csv')


def run(n_grid=None):
    n = n_grid or N_GRID
    sims, out = {}, []
    for k in RUNS:
        r = E.run_case('ads', case(k), N_grid=n, t_run=1800.0)
        t, yc = r.t / 60, np.asarray(r.y1_out); sims[k] = (t, yc)
        (tc, mc), (th, mh) = ld(k, 'CH4'), ld(k, 'H2')
        c = f"{k} ({RUNS[k]['T']:.0f} K, {RUNS[k]['P']:.0f} bar)"
        out.append(comparison(c, 'CH4 loading [mol/kg] vs Table S5', 'experiment', adsorbed_loading(r), Q_CH4_S5[k], 'rel', kind='loading'))
        out.append(comparison(c, 'outlet y_CH4', 'experiment', nrmse(tc, mc, t, yc, 0.8), None, 'NRMSE'))
        out.append(comparison(c, 'outlet y_H2', 'experiment', nrmse(th, mh, t, 1 - yc, 1.0), None, 'NRMSE'))
        out.append(comparison(c, 'CH4 front time (y = 0.4)', 'experiment', cross(t, yc, 0.4), cross(tc, mc, 0.4), 'rel'))
        out.append(comparison(c, 'H2 drop time (y = 0.6)', 'experiment', cross(t, 1 - yc, 0.6, True), cross(th, mh, 0.6, True), 'rel'))
    return {'comparisons': out, 'figures': [plot(sims)]}


def plot(sims):
    plt = style()
    f, ax = plt.subplots(1, 3, figsize=(13, 4), sharey=True)
    for a, (k, (t, yc)) in zip(ax, sims.items()):
        a.plot(*ld(k, 'H2'), 'o', mfc='none', color='0.25', ms=4)
        a.plot(*ld(k, 'CH4'), 'o', mfc='none', color='#ee3333', ms=4)
        a.plot(t, 1 - yc, '-', color='0.25', lw=1.6); a.plot(t, yc, '-', color='#ee3333', lw=1.6)
        a.set(xlim=(0, 25), ylim=(0, 1.02), xlabel='Time (min)', title=f"Run {k} ({RUNS[k]['T']:.0f} K, {RUNS[k]['P']:.0f} bar)")
    ax[0].set_ylabel('outlet mole fraction (-)')
    ax[0].legend(handles=legend_handles([('H$_2$', '0.25'), ('CH$_4$', '#ee3333')])[:-1], frameon=False, fontsize=8, loc='center right')
    f.suptitle('Zafanelli et al. (2023) Fig. 6: CH$_4$/H$_2$ 80/20 on binder-free 13X, bed saturated with H$_2$', fontsize=11)
    f.tight_layout(); p = f'{FIGURES}/{CASE}_fig6.png'; f.savefig(p, dpi=130); plt.close(f)
    return p
