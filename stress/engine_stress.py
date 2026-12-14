import os, sys, time, random, argparse, subprocess, traceback
import multiprocessing as mp
from multiprocessing.connection import wait
from collections import deque
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from common import ROOT, Logger, Progress, default_workers, redirect_std, say
RNGS = dict(y_Feed=(0.02, 0.98), P_Feed_bar=(0.5, 10), T_Feed_C=(0, 80), epsilon=(0.3, 0.5))
BAD = [dict(y_Feed=-0.1), dict(y_Feed=1.5), dict(P_Feed_bar=0), dict(epsilon=0), dict(epsilon=1.2), dict(L_column=-1), dict(r_in='abc'), dict(r_in=float('nan')), dict(T_Feed_C=float('inf')),
       dict(gas1='CO2', gas2='CO2'), dict(gas1='He', gas2='Ar'), dict(gas1='Xx'), dict(mtcMode='bogus'), dict(mtcMode='constant', kLDF1=0, kLDF2=1),
       dict(r_out=0.001, r_in=0.0077), dict(r_p=1.0, r_in=0.0077), dict(y_Feed=None, epsilon='x')]
_bt = None

def bt_mod():
    global _bt
    if _bt is None:
        sys.path.insert(0, ROOT); import bt_engine; _bt = bt_engine
    return _bt

def presets():
    bt = bt_mod()
    return dict(zeolite13x=bt.ZEOLITE13X_PRESET, carbon=bt.ACTIVATED_CARBON_PRESET, calf20=bt.CALF20_PRESET, haghpanah=bt.HAGHPANAH2013_PRESET)

def check(r, mode, yF):
    import numpy as np
    fin = lambda x: bool(np.all(np.isfinite(np.asarray(x, float))))
    st, d = 'PASS', {}
    if not (fin(r.y1_out) and fin(r.T_out)): st = 'FAIL'; d['nonfinite'] = True
    e1 = abs(r.mb1['err_pct']); d['mb1'] = round(e1, 4)
    if e1 >= 1: st = 'FAIL'; d['mb1_fail'] = e1
    elif e1 > 0.1 and st == 'PASS': st = 'WARN'
    c2 = r.mb2['closure_pct']; d['mb2'] = round(c2, 4)
    if abs(c2) >= 1: st = 'FAIL'; d['mb2_fail'] = c2
    y = float(r.y1_out[-1]); d['yfinal'] = round(y / yF, 4)
    if st == 'PASS' and ((mode == 'ads' and abs(y - yF) > 0.02 * yF) or (mode == 'des' and y > 0.02 * yF)): st = 'WARN'; d['end'] = 'not at steady/clean end'
    return st, d

def t_sweep(n, m, t, N):
    bt = bt_mod(); P = presets(); p = dict(P[n]); bt1 = bt.build_case(dict(p, mode='ads', N_grid=30, t_run=100)).bt1
    p['thermalMode'] = t
    # Start at 6x / 30x t_bt and double up to twice when the end state is not reached, as the app's
    # automatic run length does (an adiabatic bed holds a hot plateau until its thermal wave leaves).
    tr = (6 if m == 'ads' else 30) * bt1
    for ext in range(3):
        r = bt.run_case(m, p, N_grid=N, t_run=tr)
        st, d = check(r, m, p['y_Feed'])
        if 'end' not in d or ext == 2: break
        tr *= 2
    d['bt1'] = round(bt1, 1); d['t_run_x_bt1'] = round(tr / bt1, 1); return st, d

def t_fuzz(n, m, ch):
    import numpy as np
    bt = bt_mod(); p = dict(presets()[n]); p.update(ch)
    bt1 = bt.build_case(dict(p, mode='ads', N_grid=30, t_run=100)).bt1
    t0 = time.time(); r = bt.run_case(m, p, N_grid=30, t_run=(6 if m == 'ads' else 30) * bt1)
    d = dict(preset=n, mode=m, change=ch, runtime=round(time.time() - t0, 2), mb1=round(r.mb1['err_pct'], 3))
    ok = bool(np.all(np.isfinite(np.asarray(r.y1_out, float))) and np.all(np.isfinite(np.asarray(r.T_out, float))))
    return ('PASS' if ok else 'FAIL'), d

def t_validator():
    bt_mod(); import bt_server as s
    base = dict(bt_mod().ZEOLITE13X_PRESET); out = {}; st = 'PASS'
    for b in BAD:
        try:
            if not s._validate_body(dict(base, **b)): st = 'FAIL'; out[str(b)] = 'ACCEPTED (no problems)'
        except Exception as e:
            st = 'FAIL'; out[str(b)] = 'EXC %r' % e
    return st, out

def run_task(task):
    k, args = task[0], task[1:]
    return dict(sweep=t_sweep, fuzz=t_fuzz, validator=t_validator)[k](*args)

def worker_main(k, conn, engine, logdir):
    redirect_std(os.path.join(logdir, 'worker_%d.log' % k))
    os.environ['BT_ENGINE'] = engine
    try:
        sys.path.insert(0, ROOT); bt_mod()
    except BaseException:
        traceback.print_exc(); conn.send(('fatal', traceback.format_exc())); return
    conn.send(('ready', None))
    while True:
        try: task = conn.recv()
        except EOFError: return
        if task is None: return
        try: st, d = run_task(task)
        except Exception: st, d = 'FAIL', {'traceback': traceback.format_exc()}
        conn.send(('done', (st, d)))

def build_tasks(a):
    bt = bt_mod(); P = presets(); T = []
    combos = [(n, m, t, N) for n in P for m in ('ads', 'des') for t in bt.THERMAL_MODES for N in (10, 30, 60)]
    if a.quick: combos = [('zeolite13x', m, 'nonisothermal', 10) for m in ('ads', 'des')]
    for c in combos: T.append(('sweep/%s/%s/%s/N%d' % c, ('sweep',) + c))
    rng = random.Random(a.seed)
    for i in range(3 if a.quick else 40):
        n = rng.choice(list(P)); m = rng.choice(['ads', 'des']); ch = {}
        for k, (lo, hi) in RNGS.items():
            if k in P[n]: ch[k] = round(rng.uniform(lo, hi), 4)
        T.append(('fuzz/%02d' % i, ('fuzz', n, m, ch)))
    T.append(('validator_fuzz', ('validator',)))
    return T

def run_pool(a, lg, tasks):
    ctx = mp.get_context('spawn'); W = max(1, min(a.workers, len(tasks))); q = deque(tasks)
    slots = [dict(k=k, p=None, c=None, st='none', name=None, t0=0) for k in range(W)]
    def spawn(s):
        pc, cc = ctx.Pipe()
        s['p'] = ctx.Process(target=worker_main, args=(s['k'], cc, a.engine, lg.dir), daemon=True); s['p'].start(); cc.close()
        s['c'] = pc; s['st'] = 'starting'; s['t0'] = time.time()
    def kill(s):
        try: s['p'].terminate(); s['p'].join(5)
        except Exception: pass
        try: s['c'].close()
        except Exception: pass
        s['p'] = s['c'] = None; s['st'] = 'none'
    ndone = 0
    while ndone < len(tasks):
        for s in slots:
            if s['st'] == 'none' and q: spawn(s)
            if s['st'] == 'idle' and q:
                name, task = q.popleft(); s['name'] = name; s['t0'] = time.time(); s['c'].send(task); s['st'] = 'busy'
        live = [s for s in slots if s['st'] in ('starting', 'busy', 'idle')]
        if not live: break
        by = {}
        for s in live: by[s['c']] = s; by[s['p'].sentinel] = s
        for h in wait(list(by), timeout=1):
            s = by[h]
            if s['st'] == 'none': continue
            msg = None
            try:
                if h is s['c']: msg = s['c'].recv()
            except (EOFError, OSError): msg = None
            if msg is None:
                if h is not s['c'] and s['c'] is not None and s['c'].poll(0): continue
                name = s['name']; busy = s['st'] == 'busy'; kill(s)
                if busy:
                    lg.record(name, 'FAIL', time.time() - s['t0'], {'note': 'worker process died'}); ndone += 1
                else:
                    lg.log('worker %d died while starting; see worker_%d.log' % (s['k'], s['k']))
                    s['fails'] = s.get('fails', 0) + 1
                    if s['fails'] > 3: raise RuntimeError('worker keeps dying; see worker_%d.log' % s['k'])
                continue
            kind, val = msg
            if kind == 'ready': s['st'] = 'idle'
            elif kind == 'fatal': kill(s); raise RuntimeError('worker import failed:\n' + val)
            elif kind == 'done':
                st, d = val; lg.record(s['name'], st, time.time() - s['t0'], d); ndone += 1; s['st'] = 'idle'; s['name'] = None
        now = time.time()
        for s in slots:
            if s['st'] == 'busy' and now - s['t0'] > a.case_timeout:
                lg.record(s['name'], 'FAIL', now - s['t0'], {'timeout_s': a.case_timeout, 'note': 'case killed'}); ndone += 1; kill(s)
            elif s['st'] == 'starting' and now - s['t0'] > max(120, a.case_timeout): kill(s); raise RuntimeError('worker start timeout')
    for s in slots:
        if s['st'] in ('idle', 'busy', 'starting'):
            try: s['c'].send(None)
            except Exception: pass
            try: s['p'].join(5)
            except Exception: pass
            kill(s)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', default='both', choices=['c', 'py', 'both'])
    ap.add_argument('--quick', action='store_true'); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--child', action='store_true'); ap.add_argument('--case-timeout', type=float, default=None, help='s per case (default 300 for c, 900 for py: the Python engine takes ~270 s on the slowest sweep case even alone)')
    ap.add_argument('--workers', type=int, default=default_workers())
    a = ap.parse_args()
    if not a.child:
        rc = 0
        for e in (['c', 'py'] if a.engine == 'both' else [a.engine]):
            cmd = [sys.executable, os.path.abspath(__file__), '--engine', e, '--child', '--seed', str(a.seed), '--workers', str(a.workers)] + (['--case-timeout', str(a.case_timeout)] if a.case_timeout else []) + (['--quick'] if a.quick else [])
            rc |= subprocess.call(cmd, cwd=ROOT, env=dict(os.environ, BT_ENGINE=e)) != 0
        sys.exit(int(rc))
    os.environ['BT_ENGINE'] = a.engine
    if not a.case_timeout: a.case_timeout = 900.0 if a.engine == 'py' else 300.0
    lg = Logger('engine_' + a.engine)
    lg.log('engine', a.engine, 'quick', a.quick, 'workers', a.workers, 'case_timeout', a.case_timeout)
    tasks = build_tasks(a); lg.prog = Progress(len(tasks), 'engine ' + a.engine)
    try: run_pool(a, lg, tasks)
    except BaseException:
        lg.log(traceback.format_exc()); lg.finish(); raise
    sys.exit(lg.finish())

if __name__ == '__main__':
    mp.freeze_support(); main()
