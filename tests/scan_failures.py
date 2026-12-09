"""Randomized scan for inputs where the C engine's CVODE fails or runs very long (evidence for/against IDA, P3b).
Each case runs in its own process with a wall-clock limit. Writes one JSON line per case.
Run: python tests/scan_failures.py N_CASES SEED OUT.jsonl
"""
import json
import multiprocessing as mp
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
LIMIT_S = 60


def make_case(k, seed):
    import numpy as np
    import bt_engine as be
    rng = np.random.default_rng(seed * 100003 + k)
    name = ['ZEOLITE13X_PRESET', 'ACTIVATED_CARBON_PRESET', 'CALF20_PRESET'][int(rng.integers(3))]
    mode = ['ads', 'des'][int(rng.integers(2))]
    ov = {'T_Feed_C': float(rng.uniform(0, 100)), 'P_Feed_bar': float(np.exp(rng.uniform(np.log(0.3), np.log(8)))),
          'y_Feed': float(rng.uniform(0.02, 0.98)),
          'Q_Feed': float(getattr(be, name)['Q_Feed'] * np.exp(rng.uniform(np.log(0.2), np.log(5)))),
          'mtcMode': ['macropore', 'film', 'micropore', 'combined', 'constant'][int(rng.integers(5))],
          'dispModel': ['r76', 'wicke78', 'wakao711', 'edwards79'][int(rng.integers(4))],
          'useErgunInertial': bool(rng.uniform() < 0.8)}
    if ov['mtcMode'] == 'combined':
        ov['resFlags'] = {'film': True, 'macro': True, 'knudsen': bool(rng.uniform() < .5), 'micro': bool(rng.uniform() < .5)}
    if ov['mtcMode'] == 'micropore' or (ov['mtcMode'] == 'combined' and ov['resFlags']['micro']):
        # realistic micropore control, Rc = 1 um: Dc 1e-15..1e-12 m2/s -> Dc/Rc^2 1e-3..1 1/s (CMS O2/N2 to CO2-4A,
        # Ruthven 1984 Fig 6.13: CO2 in 4A 5-9e-13 m2/s). Faster micropores are not micropore-controlled.
        ov['Dc1'] = ov['Dc2'] = float(np.exp(rng.uniform(np.log(1e-15), np.log(1e-12))))
    if rng.uniform() < 0.15 and name != 'CALF20_PRESET':
        ov['gas2'] = 'He'
    N = int(rng.integers(10, 61))
    t_run = float(np.exp(rng.uniform(np.log(2000), np.log(20000))))
    return name, mode, N, t_run, ov


def worker(args, q):
    import io
    import contextlib
    os.environ['BT_ENGINE'] = 'c'
    import bt_engine as be
    import bt_core_bridge as br
    name, mode, N, t_run, ov = args
    t0 = time.perf_counter()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = br.run_case_c(mode, getattr(be, name), N_grid=N, t_run=t_run, overrides=ov)
        q.put({'status': 'ok', 'wall': time.perf_counter() - t0, 'mb1': r.mb1['err_pct'],
               'steps': r.solver['attempts'][0]['points']})
    except Exception as e:
        q.put({'status': 'fail', 'wall': time.perf_counter() - t0, 'error': f"{type(e).__name__}: {e}"[:300]})


if __name__ == '__main__':
    n, seed, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    with open(out, 'w') as fh:
        for k in range(n):
            args = make_case(k, seed)
            q = mp.Queue()
            p = mp.Process(target=worker, args=(args, q))
            p.start(); p.join(LIMIT_S)
            if p.is_alive():
                p.terminate(); p.join(); res = {'status': 'timeout', 'wall': LIMIT_S}
            else:
                res = q.get() if not q.empty() else {'status': 'crash', 'exitcode': p.exitcode}
            res.update({'k': k, 'preset': args[0], 'mode': args[1], 'N': args[2], 't_run': args[3], 'ov': args[4]})
            fh.write(json.dumps(res) + "\n"); fh.flush()
            print(f"case {k + 1}/{n}: {res['status']:<8} {res.get('wall', 0):6.1f}s  {args[0][:-7]} {args[1]} N={args[2]} "
                  f"{args[4].get('mtcMode')}", flush=True)
