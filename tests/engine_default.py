"""C engine is the default: BT_ENGINE unset -> C; BT_ENGINE=py -> Python; C core missing with BT_ENGINE unset -> Python
with a warning on the result; C core missing with BT_ENGINE=c -> the load error is raised.
Run: python tests/engine_default.py
"""
import contextlib, io, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHILD = r'''
import sys, io, contextlib
sys.path.insert(0, ROOT)
import bt_core_bridge as br, bt_engine as be
if HIDE:
    br._libname = lambda: 'no_such_core.lib'
try:
    with contextlib.redirect_stdout(io.StringIO()):
        r = be.run_case('ads', be.ZEOLITE13X_PRESET, N_grid=10, t_run=1000.0)
    w = [x for x in r.warnings if 'C engine could not be loaded' in x]
    print(r.solver.get('engine'), len(w))
except OSError:
    print('raised', 0)
'''
fails = []
for label, env, hide, want in (('BT_ENGINE unset', None, False, 'C 0'), ('BT_ENGINE=py', 'py', False, 'python 0'),
                               ('BT_ENGINE=c', 'c', False, 'C 0'), ('core missing, unset', None, True, 'python 1'),
                               ('core missing, BT_ENGINE=c', 'c', True, 'raised 0')):
    e = {k: v for k, v in os.environ.items() if k != 'BT_ENGINE'}
    if env:
        e['BT_ENGINE'] = env
    code = f"ROOT = {ROOT!r}\nHIDE = {hide}\n" + CHILD
    out = subprocess.run([sys.executable, '-c', code], env=e, capture_output=True, text=True).stdout.strip().splitlines()
    got = out[-1] if out else '(no output)'
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} {label:<28} engine/warnings: {got}  (want {want})")
    if not ok:
        fails.append(label)
print(f"engine default: {'PASS' if not fails else 'FAIL'}")
sys.exit(1 if fails else 0)
