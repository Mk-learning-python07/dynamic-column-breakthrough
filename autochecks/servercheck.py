"""Server part of the autochecks: boots bt_server.py on a spare port and exercises routes, validation and the
solve queue."""
import json, os, sys, threading, time, urllib.request, urllib.error, subprocess

PORT = int(os.environ.get('BT_PORT', '8123'))
BASE = f'http://127.0.0.1:{PORT}'
passed = failed = 0
def ok(name, cond, detail=''):
    """Print a PASS/FAIL line and update the global pass/fail counters.

    Inputs:
        name   : str - check label
        cond   : bool - True if the check passed
        detail : str - optional detail shown in parentheses
    Outputs:
        None - increments passed or failed
    """
    global passed, failed
    if cond: passed += 1; print(f'  PASS  {name}' + (f'  ({detail})' if detail else ''))
    else:    failed += 1; print(f'  FAIL  {name}' + (f'  ({detail})' if detail else ''))

def post(path, body, timeout=900):
    """POST a JSON body to the server under test.

    Inputs:
        path    : str - API path, e.g. '/api/simulate'
        body    : dict - JSON-serialisable request body
        timeout : float - socket timeout [s]
    Outputs:
        (status, data) : (int, dict) - HTTP status and decoded JSON ({'raw': text} if an error body is not JSON)
    """
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try: return e.code, json.loads(raw or '{}')
        except Exception: return e.code, {'raw': raw}

def get(path, timeout=30):
    """GET a JSON endpoint on the server under test.

    Inputs:
        path    : str - API path
        timeout : float - socket timeout [s]
    Outputs:
        (status, data) : (int, dict) - HTTP status and decoded JSON ({} on an HTTP error)
    """
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        return e.code, {}

# keep one "tab" alive so the lifetime watchdog does not shut us down mid-test
stop = threading.Event()
def beat():
    """Send a heartbeat every 3 s until stop is set, so the server does not auto-exit.

    Inputs:
        none
    Outputs:
        None - runs until the stop event is set
    """
    while not stop.is_set():
        try: post('/api/heartbeat', {'id': 'autocheck-tab'}, timeout=10)
        except Exception: pass
        stop.wait(3)
threading.Thread(target=beat, daemon=True).start()

for _ in range(60):
    try:
        if get('/api/whoami')[0] == 200: break
    except Exception: pass
    time.sleep(1)

print('\n== server: identity and log ==')
s, w = get('/api/whoami')
ok('/api/whoami answers with app/port/tabs', s == 200 and w.get('port') == PORT and 'tabs' in w, json.dumps(w))
ok('/api/serverlog returns lines', get('/api/serverlog?lines=20')[0] == 200)

print('\n== 8/D. input validation is enforced server-side ==')
base = {'presetName': 'zeolite13x', 'mode': 'ads', 'N_grid': 30, 't_run': 600}
for name, body, code, frag in [
    ('unknown preset -> 400',        {**base, 'presetName': 'nope'},        400, 'Unknown presetName'),
    ('N_grid out of range -> 400',   {**base, 'N_grid': 5000},              400, 'out of range'),
    ('N_grid not a number -> 400',   {**base, 'N_grid': 'abc'},             400, 'whole number'),
    ('t_run NaN -> 400',             {**base, 't_run': float('inf')},       400, 'finite'),
    ('t_run out of range -> 400',    {**base, 't_run': 1e12},               400, 'out of range'),
    ('bad isotherm param -> 400',    {**base, 'y_Feed': 5.0},               400, 'Invalid input'),
]:
    st, bd = post('/api/simulate', body, timeout=60)
    d = str(bd.get('detail', ''))
    ok(name, st == code and frag.lower() in d.lower() and len(d) > 10, f'{st}: {d[:90]}')

print('\n== 8b. isotherm mode vs model (the Activated Carbon trap) ==')
TOTH = {'model': 'TOTH', 'params': {'qs': 10.05, 'b0': 7.62e-5, 'dH': -21840,
                                    't': 0.678, '_basis': 'bar'}}
st, bd = post('/api/simulate', {**base, 'isothermMode': 'competitive',
                                'comp1': TOTH, 'comp2': TOTH}, timeout=60)
d = str(bd.get('detail', ''))
ok('competitive + TOTH refused before the solver',
   st == 400 and 'Competitive' in d and 'IAST' in d, f'{st}: {d[:100]}')
st, bd = post('/api/simulate', {**base, 'isothermMode': 'IAST',
                                'comp1': TOTH, 'comp2': TOTH, 't_run': 200}, timeout=300)
ok('IAST + TOTH still runs', st == 200, str(st))

print('\n== 7. queue cap: 2 running, 4 queued, rest refused ==')
long_body = {'presetName': 'zeolite13x', 'mode': 'ads', 'N_grid': 30, 't_run': 30000}
res = [None] * 8
def fire(i):
    """Submit the long simulation request for concurrency slot i.

    Inputs:
        i : int - index into res
    Outputs:
        None - stores (status, data) in res[i]
    """
    res[i] = post('/api/simulate', long_body, timeout=1200)
ts = [threading.Thread(target=fire, args=(i,)) for i in range(8)]
for t in ts: t.start(); time.sleep(0.4)
time.sleep(6)
codes = [r[0] if r else 'running' for r in res]
refused = [r for r in res if r and r[0] == 429]
ok('excess requests refused with 429', len(refused) >= 1, f'codes so far: {codes}')
if refused:
    d = str(refused[0][1].get('detail', ''))
    ok('429 names the limit and what to do', 'limit 6' in d and 'try again' in d.lower(), d[:110])
    ok('no bare/empty error body', len(d) > 20)
for t in ts: t.join(timeout=1200)
codes = [r[0] for r in res]
ok('accepted solves all completed 200', codes.count(200) == 6, f'final codes: {codes}')
ok('exactly 2 refused (cap of 6)', codes.count(429) == 2, f'{codes.count(429)} refused')
ok('server still alive after the burst', get('/api/whoami')[0] == 200)

print('\n== 9. Save Case (server side) ==')
st, bd = post('/api/savecase', {'name': 'autocheck case', 'report': {'schema': 2, 'x': 1}})
ok('valid save -> 200 with a path', st == 200 and bd.get('path', '').endswith('.json'), bd.get('path', ''))
first = bd.get('path')
ok('name sanitised (space -> _)', os.path.basename(first or '') == 'autocheck_case.json')
st2, bd2 = post('/api/savecase', {'name': 'autocheck case', 'report': {'schema': 2}})
ok('same name again -> _2, no overwrite', bd2.get('path', '').endswith('autocheck_case_2.json'), bd2.get('path', ''))
st3, bd3 = post('/api/savecase', {'name': 'x'})
ok('missing report -> 400 with a message', st3 == 400 and 'No case data' in str(bd3.get('detail')), str(bd3.get('detail')))
st4, bd4 = post('/api/savecase', {'name': '../../evil', 'report': {}})
ok('path traversal in the name is neutralised',
   st4 == 200 and '..' not in os.path.basename(bd4.get('path', '')), bd4.get('path', ''))
ok('saved file is readable JSON',
   json.load(open(first)) == {'schema': 2, 'x': 1} if first else False)

stop.set()
print(f'\n{passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
