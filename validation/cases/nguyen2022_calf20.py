"""Nguyen, Lin, Shimizu & Rajendran (2022), Chem. Eng. J. 442, 136263: CALF-20. Fig. 5 CO2/N2 adsorption at
5 / 15 / 30 % CO2 and Fig. 7 competitive loadings (supporting-information workbook); Fig. 4 CO2/He into a
He-filled bed (digitised by the Skarstrom project). Column from Table 2, runs from Table S1."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import adsorbed_loading, data_path, cross, nrmse, rmse, comparison, style, legend_handles, FIGURES

CASE = 'nguyen2022_calf20'
P_FEED_BAR = 0.97
Q_FEED_SLPM = 0.1
N_GRID = 40
COLUMN = {'L_column': 0.0786, 'r_in': 0.0141, 'r_out': 0.0159, 'epsilon': 0.4, 'epsilon_p': 0.35,
          'tort': 3.0, 'rho_s': 570.0, 'Cp_s': 1371.0, 'rho_w': 7800.0, 'Cp_w': 502.0, 'k_w': 16.0,
          'mu': 1.812e-5, 'k_z': 0.4, 'h_in': 6.963, 'h_out': 14.0}
CP_MASS = {'CO2': (841.0, 0.04401), 'N2': (1040.0, 0.028013)}
# Table S1: y_feed, T_feed [degC] (feed and initial bed), P_feed [bar]; T_amb [degC] = the run's settled
# end temperature; run length in tau
RUNS = {'05': dict(y=0.05, T=23.4, P=0.97, Tamb=22.4, tau=1000),
        '15': dict(y=0.15, T=20.3, P=0.97, Tamb=21.1, tau=650),
        '30': dict(y=0.30, T=21.8, P=0.98, Tamb=22.1, tau=450)}


def load(k):
    d = pd.read_csv(data_path(CASE, f'CALF20_{k}pct_adsorption.csv'), encoding='utf-8', comment='#')
    return dict(tau=d['tau [-]'].values, y=d['y_CO2'].values, T=d['T [°C]'].values)


def case_params(E, y, T_C, P_bar=P_FEED_BAR, Tamb_C=None):
    """Engine inputs for one run: CALF-20 preset, Table 2 column, competitive mixing.

    Inputs:
        E      : module - bt_engine
        y      : float - feed CO2 mole fraction
        T_C    : float - feed and initial bed temperature [degC]
        P_bar  : float - feed pressure [bar]
        Tamb_C : float|None - ambient temperature [degC]; None = T_C
    Outputs:
        p : dict - run_case parameters
    """
    p = dict(E.CALF20_PRESET)
    p.update(COLUMN)
    cp = y * CP_MASS['CO2'][0] * CP_MASS['CO2'][1] + (1 - y) * CP_MASS['N2'][0] * CP_MASS['N2'][1]
    p.update({'isothermMode': 'competitive', 'y_Feed': y, 'Q_Feed': Q_FEED_SLPM, 'flowMode': 'Q',
              'T_Feed_C': T_C, 'T_amb': (T_C if Tamb_C is None else Tamb_C) + 273.15, 'P_Feed_bar': P_bar, 'Cp_gas': cp})
    return p


def simulate(k, n=N_GRID):
    """Simulate one run and express time as tau = t v0/L.

    Inputs:
        k : str - run key
    Outputs:
        s : dict - tau [-], y (outlet CO2 fraction), T (z = 0.75L) [degC], q (CO2 loading [mol/kg])
    """
    import bt_engine as E
    r = RUNS[k]
    p = case_params(E, r['y'], r['T'], r['P'], r['Tamb'])
    c = E.build_case(dict(p, mode='ads', N_grid=N_GRID, t_run=10))
    Lv = c.L / c.v0
    s = E.run_case('ads', p, N_grid=n, t_run=r['tau'] * Lv)
    return dict(tau=s.t / Lv, y=s.y1_out, T=s.T75, q=adsorbed_loading(s))


def equilibrium():
    """Competitive CO2/N2 loadings of the preset at 22 degC, 0.97 bar against Fig. 7.

    Inputs:
        none
    Outputs:
        rows : list[(float, float, float, float, float)] - (y_CO2, q_CO2 exp, q_CO2 sim, q_N2 exp, q_N2 sim) [mol/kg]
    """
    import bt_engine as E
    c = E.build_case(dict(case_params(E, 0.3, 22.0), mode='ads', N_grid=10, t_run=10))
    d = pd.read_csv(data_path(CASE, 'CALF20_competitive_equilibrium.csv'), comment='#')
    rows = []
    for y, q1, q2 in d.values:
        q = E.isotherm_solve(c, [c.comp1, c.comp2], [y, 1 - y], P_FEED_BAR, 295.15)['qAds']
        rows.append((y, q1, q[0], q2, q[1]))
    return rows


# Fig. 4: CO2 in helium at 50 cm3/min into a helium-filled bed (Table A2.1 of the first author's thesis:
# feed and initial temperature [degC], 0.97 bar). Data digitised by the Skarstrom project, in seconds
# with L/v = FIG4_LV; the paper plots tau. Bands: |tau50 error| against the paper's model and against
# the measurement [-], |thermocouple peak - paper model peak| [K].
FIG4 = {100: 22.4, 70: 22.3, 50: 22.4}
FIG4_Q_SLPM = 0.05
FIG4_LV = 0.0786 / (50e-6 / 60 / (0.4 * np.pi * 0.0282 ** 2 / 4))
CP_HE = (5200.0, 0.004002602)


def fig4_load(pct, kind, src):
    """One Fig. 4 series in tau.

    Inputs:
        pct  : int - feed CO2 [%]
        kind : str - 'yCO2' or 'T'
        src  : str - 'measured' or 'papermodel'
    Outputs:
        tau, v : ndarray - dimensionless time and value (T in K)
    """
    d = pd.read_csv(data_path(CASE, f'CALF20_Fig4_{pct:03d}pct_{kind}_{src}.csv'), comment='#')
    return d.iloc[:, 0].to_numpy() / FIG4_LV, d.iloc[:, 1].to_numpy()


def fig4_simulate(pct, n=N_GRID):
    """Simulate one Fig. 4 run (CO2 in He) and express time in tau.

    Inputs:
        pct : int - feed CO2 [%]
    Outputs:
        s : dict - tau, y (outlet CO2), T (z = 0.75 L) [K]
    """
    import bt_engine as E
    y, T_C = pct / 100, FIG4[pct]
    p = case_params(E, y, T_C, 0.97, T_C)
    p.update({'gas2': 'He', 'Q_Feed': FIG4_Q_SLPM,
              'Cp_gas': y * CP_MASS['CO2'][0] * CP_MASS['CO2'][1] + (1 - y) * CP_HE[0] * CP_HE[1]})
    c = E.build_case(dict(p, mode='ads', N_grid=N_GRID, t_run=10))
    Lv = c.L / c.v0
    s = E.run_case('ads', p, N_grid=n, t_run=300 * Lv)
    return dict(tau=np.asarray(s.t) / Lv, y=np.asarray(s.y1_out), T=np.asarray(s.T75) + 273.15)




def run(n_grid=None):
    n = n_grid or N_GRID
    out, S5, S4 = [], {}, {}
    for y, q1e, q1s, q2e, q2s in equilibrium():
        out.append(comparison(f'Fig. 7, y_CO2 {y:.2f}', 'competitive CO2 loading, 22 C, 0.97 bar', 'experiment', q1s, q1e, 'rel', kind='loading'))
    eq = pd.read_csv(data_path(CASE, 'CALF20_competitive_equilibrium.csv'), comment='#')
    for k, r in RUNS.items():
        e, s = load(k), simulate(k, n); S5[k] = (e, s); yf = r['y']; c = f'Fig. 5, {int(yf * 100)} % CO2/N2'
        ok = e['tau'] <= s['tau'][-1]
        ys = pd.Series(e['y'] / yf).rolling(5, center=True, min_periods=1).median().values
        out.append(comparison(c, 'outlet y_CO2', 'experiment', nrmse(e['tau'][ok], e['y'][ok], s['tau'], s['y'], yf), None, 'NRMSE'))
        out.append(comparison(c, 'front time (y = y_F/2)', 'experiment', cross(s['tau'], s['y'] / yf, 0.5), cross(e['tau'], ys, 0.5), 'rel'))
        out.append(comparison(c, 'T at 0.75 L', 'experiment', rmse(e['tau'][ok], e['T'][ok], s['tau'], s['T']), None, 'RMSE', 'K'))
        late, ls = e['tau'] > 50, s['tau'] > 50
        out.append(comparison(c, 'T peak at 0.75 L', 'experiment', float(np.max(s['T'][ls])), float(np.max(e['T'][late])), 'abs', 'K'))
        q_e = float(eq.loc[np.isclose(eq['y_CO2'], yf), 'q_CO2 [mol/kg]'].iloc[0])
        out.append(comparison(c, 'CO2 loading at the end of the run vs Fig. 7', 'experiment', s['q'], q_e, 'rel', kind='loading'))
    for pct in FIG4:
        s = S4[pct] = fig4_simulate(pct, n); c = f'Fig. 4, {pct} % CO2/He'; lvl = 0.5 * pct / 100
        for src, ag in (('measured', 'experiment'), ('papermodel', 'paper model')):
            ty, yy = fig4_load(pct, 'yCO2', src); tT, TT = fig4_load(pct, 'T', src)
            out.append(comparison(c, 'outlet y_CO2', ag, nrmse(ty, yy, s['tau'], s['y'], pct / 100), None, 'NRMSE'))
            out.append(comparison(c, 'front time (y = y_F/2)', ag, cross(s['tau'], s['y'], lvl), cross(ty, yy, lvl), 'rel'))
            out.append(comparison(c, 'T at 0.75 L', ag, rmse(tT, TT, s['tau'], s['T']), None, 'RMSE', 'K'))
            out.append(comparison(c, 'T peak at 0.75 L', ag, float(s['T'].max()), float(TT.max()), 'abs', 'K'))
    return {'comparisons': out, 'figures': [plot5(S5), plot4(S4)]}


def plot5(S5):
    plt = style()
    col = {'05': '#0072B2', '15': '#D55E00', '30': '#009E73'}
    fig, ax = plt.subplots(2, 1, figsize=(7.5, 8.5), sharex=True)
    for k, (e, s) in S5.items():
        st = max(1, len(e['tau']) // 150)
        ax[0].plot(e['tau'][::st], e['y'][::st], 'o', ms=4, mfc='none', mec=col[k])
        ax[0].plot(s['tau'], s['y'], '-', color=col[k], lw=1.8)
        ax[1].plot(e['tau'][::st], e['T'][::st], 'o', ms=4, mfc='none', mec=col[k])
        ax[1].plot(s['tau'], s['T'], '-', color=col[k], lw=1.8)
    ax[0].set(xlim=(0, 1000), ylim=(0, 0.35), ylabel='outlet y$_{CO_2}$ [-]')
    ax[1].set(xlabel=r'$\tau = t\,v_0/L$ [-]', ylabel='T at z = 0.75 L [°C]')
    ax[0].legend(handles=legend_handles([(f'{int(RUNS[k]["y"] * 100)} % CO$_2$ in N$_2$', col[k]) for k in RUNS])[:-1],
                 frameon=False, fontsize=8.5, loc='upper left')
    fig.suptitle('Nguyen et al. (2022) Fig. 5: CO$_2$/N$_2$ on CALF-20, 100 sccm, N$_2$-filled bed', fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.97)); p = f'{FIGURES}/{CASE}_fig5.png'; fig.savefig(p, dpi=130); plt.close(fig)
    return p


def plot4(S4):
    plt = style()
    col = {100: '#D62A1E', 70: '#1F4FD1', 50: '#1A9E3A'}
    fig, ax = plt.subplots(2, 1, figsize=(7.5, 8.5), sharex=True)
    for pct, s in S4.items():
        for i, (k, sim) in enumerate((('yCO2', s['y']), ('T', s['T'] - 273.15))):
            off = 273.15 if k == 'T' else 0
            t, v = fig4_load(pct, k, 'measured'); ax[i].plot(t, v - off, 'o', ms=4, mfc='none', mec=col[pct])
            t, v = fig4_load(pct, k, 'papermodel'); ax[i].plot(t, v - off, '--', color=col[pct], lw=1.2, alpha=0.85)
            ax[i].plot(s['tau'], sim, '-', color=col[pct], lw=1.8)
    ax[0].set(ylim=(0, 1.05), ylabel='outlet y$_{CO_2}$ [-]')
    ax[1].set(xlim=(0, 300), ylim=(20, 60), ylabel='T at z = 0.75 L [°C]', xlabel=r'$\tau = t\,v_0/L$ [-]')
    ax[1].legend(handles=legend_handles([(f'{p} % CO$_2$ in He', col[p]) for p in FIG4]), loc='upper right', frameon=False, fontsize=8.5, ncol=2)
    fig.suptitle('Nguyen et al. (2022) Fig. 4: CO$_2$/He on CALF-20, He-filled bed, 50 cm$^3$/min', fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.97)); p = f'{FIGURES}/{CASE}_fig4.png'; fig.savefig(p, dpi=130); plt.close(fig)
    return p
