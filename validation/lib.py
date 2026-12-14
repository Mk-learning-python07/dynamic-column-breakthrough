"""Shared helpers for the validation cases: paths, data reading, crossing times, error metrics, the
comparison record and the plot convention (solid = this app, open circles = experiment, dashed = the
paper's model)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIGURES = os.path.join(HERE, 'figures')
os.makedirs(FIGURES, exist_ok=True)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def data_path(case, name):
    """Absolute path of a data file of one case."""
    return os.path.join(HERE, 'data', case, name)


def read_xy(case, name, cols=(0, 1)):
    """Two columns of a data CSV, skipping its '#' header and the column-name row."""
    with open(data_path(case, name), encoding='utf-8') as f:
        rows = [ln for ln in f if not ln.startswith('#')]
    a = np.genfromtxt(rows, delimiter=',', skip_header=1)
    return a[:, cols[0]], a[:, cols[1]]


def cross(t, y, level, falling=False):
    """First time y reaches level (rising, or falling), linearly interpolated; nan if never."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    hit = (y <= level) if falling else (y >= level)
    if not hit.any():
        return float('nan')
    i = int(np.argmax(hit))
    if i == 0:
        return float('nan')
    return float(t[i - 1] + (level - y[i - 1]) * (t[i] - t[i - 1]) / (y[i] - y[i - 1]))


def nrmse(t_ref, y_ref, t_sim, y_sim, scale, window=None):
    """RMS difference of the simulated curve, interpolated onto the reference points, divided by scale
    (the feed mole fraction for an outlet composition, the feed flow for an outlet flow)."""
    t_ref, y_ref = np.asarray(t_ref, float), np.asarray(y_ref, float)
    m = np.isfinite(y_ref)
    if window is not None:
        m &= (t_ref >= window[0]) & (t_ref <= window[1])
    d = np.interp(t_ref[m], t_sim, y_sim) - y_ref[m]
    return float(np.sqrt(np.mean(d ** 2)) / scale)


def rmse(t_ref, y_ref, t_sim, y_sim, window=None):
    """RMS difference in the curve's own units (kelvin for a temperature)."""
    return nrmse(t_ref, y_ref, t_sim, y_sim, 1.0, window)


def comparison(case, quantity, against, simulated, reference, metric, unit='', kind='curve'):
    """One comparison record. metric: 'NRMSE' (fraction), 'RMSE' (in unit), 'rel' (relative error,
    fraction) or 'abs' (difference, in unit). The error is the value the tolerance is checked against.
    kind: 'loading' (adsorbed amount, listed first) or 'curve' (breakthrough curves, fronts, temperatures)."""
    if metric == 'rel':
        error = simulated / reference - 1.0
    elif metric == 'abs':
        error = simulated - reference
    else:
        error = simulated
    return {'case': case, 'quantity': quantity, 'against': against, 'simulated': simulated,
            'reference': reference, 'metric': metric, 'unit': unit, 'kind': kind, 'error': float(error)}



def adsorbed_loading(r, comp=1):
    """Change in the bed-averaged adsorbed loading over a run [mol/kg]: solid phase only, the gas held in the
    bed excluded, as breakthrough experiments report it (r.q1_bt includes the gas hold-up)."""
    import bt_engine as E
    c = r.case
    qsat = c.qsat1 if comp == 1 else c.qsat2
    def avg(state):
        n = E.bed_nodes(c, state)
        return qsat * np.trapezoid(n[f'x{comp}'], n['Z']) / (n['Z'][-1] - n['Z'][0])
    return float(avg(r.full_state[-1]) - avg(r.full_state[0]))


def style():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 10, 'xtick.direction': 'in', 'ytick.direction': 'in',
                         'axes.spines.top': True, 'axes.spines.right': True})
    os.makedirs(FIGURES, exist_ok=True)
    return plt


def legend_handles(series):
    """Legend entries: one coloured line per series label plus the three line-style meanings."""
    from matplotlib.lines import Line2D
    h = [Line2D([], [], color=c, lw=2, label=lab) for lab, c in series]
    h += [Line2D([], [], ls='-', color='k', lw=2, label='this app'),
          Line2D([], [], ls='', marker='o', mfc='none', mec='k', label='experiment'),
          Line2D([], [], ls='--', color='k', lw=1.2, label="paper's model")]
    return h
