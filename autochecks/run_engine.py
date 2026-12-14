"""Engine part of the autochecks: runs bt_engine cases headless and prints a PASS/FAIL line per check."""
import json, sys, os, math, time
sys.path.insert(0, os.environ['BTDIR'])
import bt_engine as bt
OUT = sys.argv[1]
fails = []
def ok(name, cond, detail=''):
    """Print a PASS/FAIL line and record the name of a failed check.

    Inputs:
        name   : str - check label
        cond   : bool - True if the check passed
        detail : str - optional detail shown in parentheses
    Outputs:
        None - appends name to fails when cond is False
    """
    print(('  PASS  ' if cond else '  FAIL  ') + name + (f'  ({detail})' if detail else ''))
    if not cond: fails.append(name)

def run(tag, **kw):
    """Solve one Zeolite 13X adsorption case and print its wall time to stderr.

    Inputs:
        tag  : str - label for the timing line
        **kw : run_case keyword overrides
    Outputs:
        d : dict - result_to_json payload
    """
    t0 = time.perf_counter()
    r = bt.run_case(mode='ads', preset=bt.ZEOLITE13X_PRESET, **kw)
    d = bt.result_to_json(r)
    print(f'[{tag}] {time.perf_counter()-t0:.1f}s', file=sys.stderr)
    return d

print('\n== 6. base case, no custom probe ==')
d = run('base', N_grid=30, t_run=12000.0)
json.dump(d, open(OUT, 'w'))
m = d['meta']
ok('meta carries flowConst and T0_K', isinstance(m.get('flowConst'), float) and isinstance(m.get('T0_K'), float),
   f"flowConst={m.get('flowConst'):.6e} T0_K={m.get('T0_K')}")
SLPM = 8.314463 * 273.15 / 101325 * 1000 * 60
ok('flowConst x SLPM factor = Q_Feed', abs(m['flowConst'] * SLPM - m['Q_Feed']) < 1e-6 * m['Q_Feed'],
   f"{m['flowConst']*SLPM:.6f} vs {m['Q_Feed']}")
ok('no custom probe in this case', m.get('tProbePct') in (None,), repr(m.get('tProbePct')))

print('\n== 6b. custom temperature probe -> 18 columns ==')
dp = run('probe', N_grid=30, t_run=12000.0, overrides={'tProbePct': 40})
json.dump(dp, open(OUT.replace('.json', '-probe.json'), 'w'))
ok('tProbePct echoed in meta', dp['meta'].get('tProbePct') == 40, str(dp['meta'].get('tProbePct')))
ok('Tcustom series present and same length as time',
   len(dp['out'].get('Tcustom') or []) == len(dp['out']['time']))

print('\n== 10. high grid / long run regression ==')
for N, T in ((90, 12000.0), (100, 12000.0), (100, 1e6)):
    dd = run(f'N{N}_t{T:g}', N_grid=N, t_run=T)
    out = dd['out']
    skip = set() if dd['meta'].get('tProbePct') else {'Tcustom'}
    nbad = sum(1 for k, ser in out.items() if isinstance(ser, list) and k not in skip
               for v in ser if v is None or (isinstance(v, float) and not math.isfinite(v)))
    ok(f'N_grid {N}, t_run {T:g} -> completes, no null/NaN in any series', nbad == 0,
       f"{len(out['time'])} points" + ('' if nbad == 0 else f', {nbad} bad'))
    e1 = dd['meta']['mb1']['err_pct']; e2 = dd['meta']['mb2']['err_pct']
    ok(f'N_grid {N}, t_run {T:g} -> mass-balance error reported and finite',
       math.isfinite(e1) and math.isfinite(e2), f'err_pct comp1 {e1:.4f}%, comp2 {e2:.4f}%')
    if N == 100 and T == 12000.0:
        ok('N_grid 100, t_run 12000: mass balance under 0.1%', max(abs(e1), abs(e2)) < 0.1,
           f'max {max(abs(e1), abs(e2)):.4f}%')
    ok(f'N_grid {N}, t_run {T:g} -> y1 ends at the feed value',
       abs(out['y1out'][-1] - dd['meta']['y_Feed']) < 0.02 or T < 12000,
       f"y1_end = {out['y1out'][-1]:.4f}")

print('\n== 11. SOLVER FALLBACK ==')
# The whole point of the fallback is that it must produce the SAME physics.
# Force it on (BT_SOLVER=scipy skips CVODE) and compare curve for curve.
import subprocess, json as _json
cmp_src = """
import os, sys, json
sys.path.insert(0, os.environ['BTDIR'])
import bt_engine as bt
r = bt.run_case(mode='ads', preset=bt.ZEOLITE13X_PRESET, N_grid=30, t_run=12000.0)
d = bt.result_to_json(r)
json.dump({'t': d['out']['time'], 'y': d['out']['y1out'], 'T': d['out']['Tout'],
           'solver': d['meta']['solver'], 'mb1': d['meta']['mb1']['err_pct'],
           'mb2': d['meta']['mb2']['err_pct'], 'yf': d['meta']['y_Feed']},
          open(sys.argv[1], 'w'))
"""
env = dict(os.environ, BTDIR=os.environ['BTDIR'], BT_SOLVER='scipy', BT_ENGINE='py')   # BT_SOLVER acts on the Python engine only (the C engine has no fallback)
pth = OUT.replace('.json', '-fallback.json')
proc = subprocess.run([sys.executable, '-c', cmp_src, pth], env=env,
                      capture_output=True, text=True)
ok('forced fallback run completes', proc.returncode == 0,
   (proc.stderr or '').strip().split('\n')[-1][:120])
if proc.returncode == 0:
    fb = json.load(open(pth))
    ok('fallback reports itself as a fallback',
       fb['solver']['fallback'] is True and fb['solver']['used'].startswith('scipy'),
       fb['solver']['label'])
    ok('every attempt is recorded with a reason',
       all(('error' in a) or a['ok'] for a in fb['solver']['attempts']),
       '; '.join(f"{a['solver']}:{'ok' if a['ok'] else 'failed'}" for a in fb['solver']['attempts']))
    import numpy as _np
    ta, ya = _np.array(d['out']['time']), _np.array(d['out']['y1out'])
    tb, yb = _np.array(fb['t']), _np.array(fb['y'])
    dev = float(_np.max(_np.abs(_np.interp(ta, tb, yb) - ya))) / fb['yf']
    ok('fallback y1 curve matches CVODE within 0.5% of feed', dev < 5e-3,
       f'max deviation {100 * dev:.3f}% of y_Feed')
    Ta, Tb = _np.array(d['out']['Tout']), _np.array(fb['T'])
    dT = float(_np.max(_np.abs(_np.interp(ta, tb, Tb) - Ta)))
    ok('fallback temperature matches CVODE within 0.5 K', dT < 0.5, f'max |dT| {dT:.3f} K')
    ok('fallback mass balance is no worse than 2x CVODE',
       abs(fb['mb1']) < max(2 * abs(d['meta']['mb1']['err_pct']), 0.5),
       f"err_pct {fb['mb1']:.4f} vs {d['meta']['mb1']['err_pct']:.4f}")
    ok('CVODE run is NOT flagged as a fallback',
       d['meta']['solver']['fallback'] is False and d['meta']['solver']['used'] == 'cvode')

print(('\nENGINE: all passed' if not fails else '\nENGINE FAILURES: ' + '; '.join(fails)))
sys.exit(1 if fails else 0)
