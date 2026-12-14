"""Haghpanah et al. (2013), Ind. Eng. Chem. Res. 52, 4249, Fig. 4: adiabatic CO2/N2 breakthrough on Zeochem
13X, the paper's own simulation (WENO, N = 2000). A code-to-code check, run but not shown (cases.json).
Inputs: HAGHPANAH2013_PRESET (Table 2 isotherm, Table 3 column, Darcy flow, macropore LDF with constant
D_m = 1.6e-5 m2/s, D_L = 0.7 D_m + 0.5 v0 dp, ideal adiabatic column)."""
import os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import data_path, comparison, FIGURES

CASE = 'haghpanah2013'
N_GRID = 100
T_RUN = 8000.0
Y_FEED = 0.15


def read(name):
    """Read one digitised Fig. 4 curve.

    Inputs:
        name : str - CSV file name in the data folder
    Outputs:
        t, v : ndarray - time [s] and the curve's value
    """
    with open(data_path(CASE, name), encoding='utf-8') as f:
        rows = [ln for ln in f if not ln.startswith('#')]
    d = np.genfromtxt(rows, delimiter=',', names=True)
    return d[d.dtype.names[0]], d[d.dtype.names[1]]


def first_cross(t, y, level):
    """Time at which y first reaches `level`, interpolated linearly.

    Inputs:
        t, y  : ndarray - rising curve
        level : float
    Outputs:
        t_level : float [s] (nan if never reached)
    """
    i = int(np.argmax(y >= level))
    if y[i] < level or i == 0:
        return float('nan')
    return float(t[i - 1] + (level - y[i - 1]) * (t[i] - t[i - 1]) / (y[i] - y[i - 1]))


def front(t, y, lo, hi):
    """10 / 50 / 90 % crossing times of a front rising from lo to hi.

    Inputs:
        t, y   : ndarray - curve
        lo, hi : float - levels before and after the front
    Outputs:
        (t10, t50, t90) : tuple of float [s]
    """
    return tuple(first_cross(t, y, lo + f * (hi - lo)) for f in (0.1, 0.5, 0.9))


def level(t, y, t0, t1):
    """Median of y over t0 < t < t1.

    Inputs:
        t, y   : ndarray
        t0, t1 : float [s]
    Outputs:
        value : float
    """
    return float(np.median(y[(t > t0) & (t < t1)]))


def paper_metrics():
    """Fronts, plateau and the Fig. 4a levels read from the digitised curves.

    Outputs:
        m : dict - f1, f2 (10/50/90 % times), y_plateau, T_plateau, v (before, plateau, end), curves
    """
    t1, y1 = read('Haghpanah2013_Fig4b_front1_y_CO2.csv')
    t2, y2 = read('Haghpanah2013_Fig4c_front2_y_CO2.csv')
    tT, T = read('Haghpanah2013_Fig4a_T_over_T0.csv')
    tv, v = read('Haghpanah2013_Fig4a_v_over_v0.csv')
    plat = float(np.median(y2[:20]))
    return dict(f1=front(t1, y1, 0.0, plat), f2=front(t2, y2, plat, Y_FEED), y_plateau=plat,
                T_plateau=level(tT, T, 800, 3000), v=(level(tv, v, 50, 450), level(tv, v, 800, 3000), level(tv, v, 4500, 5000)),
                curves=dict(f1=(t1, y1), f2=(t2, y2), T=(tT, T), v=(tv, v)))


def simulate():
    """Run the preset on the app's engine.

    Outputs:
        s : dict - t [s], y (outlet CO2), T (outlet T / T0), v (outlet v / v0), mb1 [%], solver label
    """
    import bt_engine as E
    r = E.run_case('ads', E.HAGHPANAH2013_PRESET, N_grid=N_GRID, t_run=T_RUN)
    T0 = E.HAGHPANAH2013_PRESET['T_Feed_C'] + 273.15
    return dict(t=np.asarray(r.t), y=np.asarray(r.y1_out), T=(np.asarray(r.T_out) + 273.15) / T0,
                v=np.asarray(r.v_out), mb1=float(r.mb1['err_pct']), solver=r.solver.get('label', '?')
                if isinstance(getattr(r, 'solver', None), dict) else '?')


def metrics(s):
    """The paper_metrics quantities for a simulated run.

    Inputs:
        s : dict - from simulate
    Outputs:
        m : dict - as paper_metrics (without curves)
    """
    t, y = s['t'], s['y']
    plat = level(t, y, 800, 3000)
    return dict(f1=front(t, y, 0.0, plat), f2=front(t, y, plat, Y_FEED), y_plateau=plat,
                T_plateau=level(t, s['T'], 800, 3000),
                v=(level(t, s['v'], 50, 450), level(t, s['v'], 800, 3000), level(t, s['v'], 4500, 5000)))


def run(n_grid=None):
    """Code-to-code check against the paper's own simulation (Fig. 4, WENO N = 2000)."""
    global N_GRID
    if n_grid: N_GRID = n_grid
    p = paper_metrics(); s = simulate(); a = metrics(s); out = []
    for key, name in (('f1', 'front 1 midpoint'), ('f2', 'front 2 midpoint')):
        out.append(comparison('Fig. 4', name, 'paper model', a[key][1], p[key][1], 'rel'))
        out.append(comparison('Fig. 4', name.replace('midpoint', '10-90 % width'), 'paper model',
                              a[key][2] - a[key][0], p[key][2] - p[key][0], 'rel'))
    out.append(comparison('Fig. 4', 'CO2 plateau between fronts', 'paper model', a['y_plateau'], p['y_plateau'], 'abs'))
    out.append(comparison('Fig. 4', 'outlet T/T0 on the plateau', 'paper model', a['T_plateau'], p['T_plateau'], 'abs'))
    for name, av, pv in zip(('before front 1', 'on the plateau', 'after front 2'), a['v'], p['v']):
        out.append(comparison('Fig. 4', f'outlet v/v0 {name}', 'paper model', av, pv, 'abs'))
    plot(p, s)
    return {'comparisons': out, 'figures': [f'{FIGURES}/{CASE}_fig4.png']}


def plot(p, s):
    """Write Haghpanah2013_validation_comparison.png in the layout of the paper's Fig. 4: (a) outlet v/v0,
    T/T0 and y_CO2 over the run, stacked; (b) and (c) the two fronts.

    Inputs:
        p : dict - paper_metrics (with curves)
        s : dict - simulate
    Outputs:
        None - writes the PNG next to the CSVs
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec
    plt.rcParams.update({'font.size': 10, 'xtick.direction': 'in', 'ytick.direction': 'in'})
    c = dict(p['curves'], y=read('Haghpanah2013_Fig4a_y_CO2.csv'))
    col = {'v': '#1F4FD1', 'T': '#1A9E3A', 'y': '#D62A1E'}
    fig = plt.figure(figsize=(12, 12.5))
    gs = GridSpec(5, 2, height_ratios=[1, 1, 1, 0.35, 2.1], hspace=0.08, wspace=0.28,
                  left=0.08, right=0.97, top=0.93, bottom=0.05)
    for i, (key, lim, lab) in enumerate((('v', (0.8, 1.4), 'v/v$_0$ [-]'), ('T', (0.8, 1.4), 'T/T$_0$ [-]'),
                                         ('y', (0.0, 0.16), 'y$_{CO_2}$ [-]'))):
        ax = fig.add_subplot(gs[i, :])
        ax.plot(*c[key], 'o', ms=2.6, mfc='none', mec='k', mew=0.7,
                label='Haghpanah et al. 2013, Fig. 4a (WENO N = 2000, digitised)')
        ax.plot(s['t'], s[key], color=col[key], lw=2, label=f'this app, N = {N_GRID}')
        ax.set(xlim=(0, T_RUN), ylim=lim, ylabel=lab)
        ax.tick_params(top=True, right=True)
        if i == 0:
            ax.set_title('(a)  outlet velocity, temperature and CO$_2$ mole fraction', loc='left', fontsize=11)
            ax.legend(loc='lower right', frameon=False, fontsize=9)
        if i < 2:
            ax.set_xticklabels([])
        else:
            ax.set_xlabel('t [s]')
    for i, (key, lim, ylim, title) in enumerate((('f1', (490, 580), (0.0, 0.14), '(b)  first front'),
                                                 ('f2', (3000, 4400), (0.12, 0.16), '(c)  second front'))):
        ax = fig.add_subplot(gs[4, i])
        ax.plot(*c[key], '-', color='k', lw=2.2, label='Haghpanah et al. 2013 (WENO N = 2000)')
        m = (s['t'] >= lim[0]) & (s['t'] <= lim[1])
        ax.plot(s['t'][m], s['y'][m], color=col['y'], lw=2, label=f'this app, N = {N_GRID}')
        ax.set(xlim=lim, ylim=ylim, xlabel='t [s]', ylabel='y$_{CO_2}$ [-]')
        ax.set_title(title, loc='left', fontsize=11)
        ax.tick_params(top=True, right=True)
        ax.legend(loc='lower right', frameon=False, fontsize=9)
    fig.suptitle('Zeochem 13X, 15 % CO$_2$ in N$_2$, adiabatic column: Haghpanah et al. (2013) Fig. 4 vs this app',
                 fontsize=12.5, y=0.985)
    fig.savefig(f'{FIGURES}/{CASE}_fig4.png', dpi=130)


