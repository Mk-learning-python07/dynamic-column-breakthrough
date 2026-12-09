"""Validation against measured breakthrough: CALF-20, CO2/N2 adsorption at 5, 15 and 30 % CO2.

Data: Nguyen, Lin, Shimizu & Rajendran (2022), Chem. Eng. J. 442, 136263, supporting-information
workbook (Fig. 5 adsorption runs, Fig. 7 competitive loadings), in the CSVs one folder up.
Run from the repository root with the app's environment (plus pandas and matplotlib):
    python validation-calf20/analysis/validate_calf20.py
Simulates each run with the CALF-20 preset isotherms, competitive (extended-Langmuir) mixing and the
column of the paper's Table 2, prints the comparison with PASS/FAIL against the acceptance bands in
RUNS below, and redraws CALF20_validation_comparison.png. Exit status 1 if a band fails.
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.dirname(HERE)
ROOT = os.path.dirname(DATA)

P_FEED_BAR = 0.97
Q_FEED_SLPM = 0.1
N_GRID = 40
COLUMN = {'L_column': 0.0786, 'r_in': 0.0141, 'r_out': 0.0159, 'epsilon': 0.4, 'epsilon_p': 0.35,
          'tort': 3.0, 'rho_s': 570.0, 'Cp_s': 1371.0, 'rho_w': 7800.0, 'Cp_w': 502.0, 'k_w': 16.0,
          'mu': 1.812e-5, 'k_z': 0.4, 'h_in': 6.963, 'h_out': 14.0}
CP_MASS = {'CO2': (841.0, 0.04401), 'N2': (1040.0, 0.028013)}
# From Table S1: y_feed, T_feed [degC] (feed and initial bed), P_feed [bar]; T_amb [degC] = the
# run's settled end temperature; run length in tau;
# bands: min R2 of y/y_feed, max |tau50 error| [-], max |q_CO2 error| [-] against Table S1 / Fig. 7
RUNS = {
    '05': dict(y=0.05, T=23.4, P=0.97, Tamb=22.4, tau=1000, r2=0.95, t50=0.08, q=0.05),
    '15': dict(y=0.15, T=20.3, P=0.97, Tamb=21.1, tau=650, r2=0.85, t50=0.15, q=0.06),
    '30': dict(y=0.30, T=21.8, P=0.98, Tamb=22.1, tau=450, r2=0.98, t50=0.05, q=0.06),
}
EQ_TOL = 0.03


def load(k):
    """Read one parsed experimental run.

    Inputs:
        k : str - run key ('05', '15', '30')
    Outputs:
        e : dict - tau [-], y (outlet CO2 fraction), T (z = 0.75L) [degC]
    """
    d = pd.read_csv(os.path.join(DATA, f'CALF20_{k}pct_adsorption.csv'), encoding='utf-8')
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


def simulate(k):
    """Simulate one run and express time as tau = t v0/L.

    Inputs:
        k : str - run key
    Outputs:
        s : dict - tau [-], y (outlet CO2 fraction), T (z = 0.75L) [degC], q (CO2 loading [mol/kg])
    """
    sys.path.insert(0, ROOT)
    import bt_engine as E
    r = RUNS[k]
    p = case_params(E, r['y'], r['T'], r['P'], r['Tamb'])
    c = E.build_case(dict(p, mode='ads', N_grid=N_GRID, t_run=10))
    Lv = c.L / c.v0
    s = E.run_case('ads', p, N_grid=N_GRID, t_run=r['tau'] * Lv)
    return dict(tau=s.t / Lv, y=s.y1_out, T=s.T75, q=float(s.q1_bt))


def equilibrium():
    """Competitive CO2/N2 loadings of the preset at 22 degC, 0.97 bar against Fig. 7.

    Inputs:
        none
    Outputs:
        rows : list[(float, float, float, float, float)] - (y_CO2, q_CO2 exp, q_CO2 sim, q_N2 exp, q_N2 sim) [mol/kg]
    """
    sys.path.insert(0, ROOT)
    import bt_engine as E
    c = E.build_case(dict(case_params(E, 0.3, 22.0), mode='ads', N_grid=10, t_run=10))
    d = pd.read_csv(os.path.join(DATA, 'CALF20_competitive_equilibrium.csv'))
    rows = []
    for y, q1, q2 in d.values:
        q = E.isotherm_solve(c, [c.comp1, c.comp2], [y, 1 - y], P_FEED_BAR, 295.15)['qAds']
        rows.append((y, q1, q[0], q2, q[1]))
    return rows


def cross(t, y, lvl):
    """Time at which y first reaches lvl, linearly interpolated.

    Inputs:
        t   : ndarray - time [-]
        y   : ndarray - normalised outlet fraction
        lvl : float - crossing level
    Outputs:
        tc : float - crossing time, NaN if y starts at or above lvl or never reaches it
    """
    i = int(np.argmax(y >= lvl))
    if i == 0:
        return float('nan')
    return float(t[i - 1] + (lvl - y[i - 1]) * (t[i] - t[i - 1]) / (y[i] - y[i - 1]))


def compare(k, e, s):
    """Breakthrough times, R2/RMSE of y/y_feed, CO2 loading and thermocouple fit for one run.

    Inputs:
        k : str - run key
        e : dict - experiment from load
        s : dict - simulation from simulate
    Outputs:
        m : dict - tau5/tau50/tau95 and q as (exp, sim), rmse_y, r2_y, T peak/tau_peak (exp, sim), T rmse
    """
    run = RUNS[k]
    yf = run['y']
    yn_e, yn_s = e['y'] / yf, s['y'] / yf
    ys = pd.Series(yn_e).rolling(5, center=True, min_periods=1).median().values
    m = {f'tau{int(l * 100)}': (cross(e['tau'], ys, l), cross(s['tau'], yn_s, l)) for l in (0.05, 0.5, 0.95)}
    eq = pd.read_csv(os.path.join(DATA, 'CALF20_competitive_equilibrium.csv'))
    m['q'] = (float(eq.loc[np.isclose(eq['y_CO2'], yf), 'q_CO2 [mol/kg]'].iloc[0]), s['q'])
    ok = e['tau'] <= s['tau'][-1]
    si = np.interp(e['tau'][ok], s['tau'], yn_s)
    m['rmse_y'] = float(np.sqrt(np.mean((si - yn_e[ok]) ** 2)))
    m['r2_y'] = float(1 - np.sum((si - yn_e[ok]) ** 2) / np.sum((yn_e[ok] - yn_e[ok].mean()) ** 2))
    late = e['tau'] > 0.5 * m['tau50'][0]
    ls = s['tau'] > 0.5 * m['tau50'][0]
    m['T_peak'] = (float(np.max(e['T'][late])), float(np.max(s['T'][ls])))
    m['tau_Tpeak'] = (float(e['tau'][late][np.argmax(e['T'][late])]), float(s['tau'][ls][np.argmax(s['T'][ls])]))
    m['T_rmse'] = float(np.sqrt(np.mean((np.interp(e['tau'][ok], s['tau'], s['T']) - e['T'][ok]) ** 2)))
    return m


def verdict(k, m):
    """Compare one run's metrics with its PASS/FAIL bands.

    Inputs:
        k : str - run key
        m : dict - metrics from compare
    Outputs:
        checks : list[(str, bool, str)] - (name, passed, detail)
    """
    run = RUNS[k]
    te, ts = m['tau50']
    qe, qs = m['q']
    return [('R2 y/y_feed', m['r2_y'] >= run['r2'], f"{m['r2_y']:.3f} (>= {run['r2']})"),
            ('tau50 error', abs(ts - te) / te <= run['t50'], f"{100 * (ts - te) / te:+.1f} % (<= {100 * run['t50']:.0f} %)"),
            ('q_CO2 error', abs(qs - qe) / qe <= run['q'], f"{100 * (qs - qe) / qe:+.1f} % (<= {100 * run['q']:.0f} %)")]


def plot(E_, S_, M_):
    """Draw outlet CO2 and z = 0.75L temperature for all runs to CALF20_validation_comparison.png.

    Inputs:
        E_ : dict - experiments by run key
        S_ : dict - simulations by run key
        M_ : dict - metrics by run key
    Outputs:
        None - writes the PNG
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9.5, 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.edgecolor': '#7F8F83', 'xtick.color': '#46564B', 'ytick.color': '#46564B',
                         'axes.grid': True, 'grid.color': '#E3E8E3', 'grid.linewidth': 0.8})
    col = {'05': '#0072B2', '15': '#D55E00', '30': '#009E73'}
    fig, ax = plt.subplots(1, 2, figsize=(13, 5))
    for k in RUNS:
        e, s, yf = E_[k], S_[k], RUNS[k]['y']
        st = max(1, len(e['tau']) // 300)
        lab = f"{int(yf * 100)} % CO$_2$"
        ax[0].plot(e['tau'][::st], e['y'][::st], 'o', ms=3, mfc='none', mec=col[k], mew=0.8)
        ax[0].plot(s['tau'], s['y'], color=col[k], lw=2, label=lab)
        ax[1].plot(e['tau'][::st], e['T'][::st], 'o', ms=3, mfc='none', mec=col[k], mew=0.8)
        ax[1].plot(s['tau'], s['T'], color=col[k], lw=2, label=lab)
    ax[0].set(xlim=(0, 1000), ylim=(0, 0.35), xlabel='Dimensionless time $tv_0/L$ [-]', ylabel='Outlet y$_{CO_2}$ [-]')
    ax[1].set(xlim=(0, 1000), xlabel='Dimensionless time $tv_0/L$ [-]', ylabel='Temperature at z = 0.75L [°C]')
    for a in ax:
        a.legend(frameon=False, title='lines: simulation, circles: experiment', title_fontsize=8.5)
    fig.suptitle('CALF-20, CO₂/N₂ adsorption breakthrough: experiment vs simulation (competitive)', x=0.01,
                 ha='left', fontsize=13, fontweight='bold', color='#15201A')
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(DATA, 'CALF20_validation_comparison.png'), dpi=150)


def main():
    """Validate all runs and the Fig. 7 loadings, print the report and redraw the figure.

    Inputs:
        none
    Outputs:
        None - exits 1 if any band fails
    """
    E_, S_, M_, fail = {}, {}, {}, False
    for k in RUNS:
        E_[k], S_[k] = load(k), simulate(k)
        M_[k] = compare(k, E_[k], S_[k])
    print('\n==== CALF-20 validation ====')
    print('\nCompetitive loadings at 22 °C, 0.97 bar (Fig. 7 exp / sim, mol/kg):')
    for y, q1e, q1s, q2e, q2s in equilibrium():
        ok = abs(q1s - q1e) / q1e <= EQ_TOL
        fail |= not ok
        print(f"  {'PASS' if ok else 'FAIL'}  y_CO2 {y:.2f}: q_CO2 {q1e:.3f} / {q1s:.3f} ({100 * (q1s - q1e) / q1e:+.1f} %, <= {100 * EQ_TOL:.0f} %)"
              f"   q_N2 {q2e:.4f} / {q2s:.4f} (reported only)")
    for k, m in M_.items():
        print(f"\n{int(RUNS[k]['y'] * 100)} % CO2, {Q_FEED_SLPM * 1000:g} sccm, {RUNS[k]['P']} bar, T_feed {RUNS[k]['T']} °C, T_amb {RUNS[k]['Tamb']} °C")
        print('  tau5 / tau50 / tau95 exp:  ' + ' / '.join(f"{m[x][0]:.0f}" for x in ('tau5', 'tau50', 'tau95')))
        print('  tau5 / tau50 / tau95 sim:  ' + ' / '.join(f"{m[x][1]:.0f}" for x in ('tau5', 'tau50', 'tau95')))
        print(f"  q_CO2 Fig. 7 / sim: {m['q'][0]:.3f} / {m['q'][1]:.3f} mol/kg   RMSE y/yF {m['rmse_y']:.4f}")
        print(f"  T peak exp / sim: {m['T_peak'][0]:.1f} / {m['T_peak'][1]:.1f} °C at tau {m['tau_Tpeak'][0]:.0f} / {m['tau_Tpeak'][1]:.0f}   T RMSE {m['T_rmse']:.1f} K")
        for name, ok, txt in verdict(k, m):
            fail |= not ok
            print(f"  {'PASS' if ok else 'FAIL'}  {name}: {txt}")
    plot(E_, S_, M_)
    print('\nplot:', os.path.join(DATA, 'CALF20_validation_comparison.png'))
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    main()
