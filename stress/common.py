import os, sys, json, time, socket, subprocess, threading, traceback, re, datetime, atexit, functools, http.server
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))

def free_port(start=8600):
    for p in range(start, start + 400):
        with socket.socket() as s:
            try: s.bind(('127.0.0.1', p)); return p
            except OSError: pass
    raise RuntimeError('no free port')

def default_workers():
    return max(1, (os.cpu_count() or 2) - 1)

def say(s):
    try: print(s, flush=True)
    except UnicodeEncodeError: print(s.encode('ascii', 'replace').decode(), flush=True)

def redirect_std(path):
    """Send this process's stdout/stderr (incl. C-level fds) to path. Call first thing in a worker."""
    f = open(path, 'a', encoding='utf-8', errors='replace', buffering=1)
    try:
        f.flush(); os.dup2(f.fileno(), 1); os.dup2(f.fileno(), 2)
    except Exception: pass
    sys.stdout = sys.stderr = f
    return f

class Progress:
    """tqdm bar when installed, else one compact line per finished case."""
    def __init__(self, total, desc=''):
        self.total = total; self.n = 0; self.c = dict(PASS=0, WARN=0, FAIL=0); self.t0 = time.time(); self.bar = None
        try:
            from tqdm import tqdm
            self.bar = tqdm(total=total, desc=desc, unit='case', dynamic_ncols=True, file=sys.stdout)
            self.bar.set_postfix_str(self._post())
        except ImportError:
            say('(progress bar: pip install tqdm)')
    def _post(self): return 'PASS %d WARN %d FAIL %d' % (self.c['PASS'], self.c['WARN'], self.c['FAIL'])
    def update(self, status):
        self.n += 1; self.c[status] = self.c.get(status, 0) + 1
        if self.bar is not None:
            self.bar.set_postfix_str(self._post()); self.bar.update(1)
        else:
            el = time.time() - self.t0; rem = el / self.n * (self.total - self.n)
            say('[%d/%d] %s eta %s' % (self.n, self.total, self._post(), ('%dm' % round(rem / 60)) if rem >= 90 else ('%ds' % round(rem))))
    def close(self):
        if self.bar is not None: self.bar.close()

class Logger:
    """All detail goes to run.log only; the console shows the progress bar and the final summary."""
    def __init__(self, name):
        self.dir = os.path.join(HERE, 'logs', datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '_' + name)
        os.makedirs(os.path.join(self.dir, 'shots'), exist_ok=True)
        self.f = open(os.path.join(self.dir, 'run.log'), 'a', encoding='utf-8')
        self.r = open(os.path.join(self.dir, 'results.jsonl'), 'a', encoding='utf-8')
        self.res = []; self.lock = threading.Lock(); self.prog = None
    def log(self, *a):
        s = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a)
        with self.lock:
            self.f.write(s + '\n'); self.f.flush()
    def raw(self, s):
        with self.lock:
            self.f.write(s + '\n'); self.f.flush()
    def record(self, name, status, secs, details=None):
        rec = dict(name=name, status=status, seconds=round(secs, 2), details=details)
        with self.lock:
            self.res.append(rec)
            self.r.write(json.dumps(rec, default=str) + '\n'); self.r.flush()
        d = json.dumps(details, default=str) if details else ''
        self.log(f'[{status}] {name} ({secs:.1f}s) {d[:300]}')
        if details and isinstance(details, dict) and details.get('traceback'): self.log(details['traceback'])
        if self.prog: self.prog.update(status)
    def finish(self):
        if self.prog: self.prog.close()
        self.res.sort(key=lambda r: r['name'])
        c = {k: sum(1 for r in self.res if r['status'] == k) for k in ('PASS', 'WARN', 'FAIL')}
        lines = [f"total={len(self.res)} PASS={c['PASS']} WARN={c['WARN']} FAIL={c['FAIL']}"]
        lines += [f"{r['status']}: {r['name']}  {json.dumps(r['details'], default=str)[:200] if r['details'] else ''}" for r in self.res if r['status'] != 'PASS']
        txt = '\n'.join(lines)
        p = os.path.join(self.dir, 'summary.txt')
        open(p, 'w', encoding='utf-8').write(txt + '\n')
        self.log('SUMMARY ' + lines[0])
        say('SUMMARY ' + lines[0]); say('summary: ' + p)
        for l in lines[1:]: say('  ' + l[:230])
        return 1 if c['FAIL'] else 0

class QLog:
    """Worker-side logger: forwards lines to the parent's run.log through a queue."""
    def __init__(self, q, k, d): self.q = q; self.k = k; self.dir = d
    def log(self, *a): self.q.put(('log', self.k, time.strftime('%H:%M:%S ') + 'w%d ' % self.k + ' '.join(str(x) for x in a)))

_procs = []
def _killall():
    for p in _procs:
        try: p.kill()
        except Exception: pass
atexit.register(_killall)

def server_alive(url, timeout=5):
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r: return r.status == 200
    except Exception:
        return False

def start_server(lg, log_name='server.log', port_start=8600):
    port = free_port(port_start)
    env = dict(os.environ, BT_PORT=str(port), BT_PORT_TRIES='1', PYTHONUNBUFFERED='1', BT_NO_BROWSER='1',
               BT_NO_AUTOEXIT='1', BT_STARTUP_GRACE='100000')  # a stalled or sleeping PC must not let the server exit mid-suite
    py = os.environ.get('BT_STRESS_PY') or sys.executable
    p = subprocess.Popen([py, 'bt_server.py'], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    _procs.append(p); found = {}; ev = threading.Event()
    sl = open(os.path.join(lg.dir, log_name), 'a', encoding='utf-8')
    def rd():
        for line in p.stdout:
            sl.write(line); sl.flush()
            m = re.search(r'Open (http://127\.0\.0\.1:\d+)', line)
            if m and not ev.is_set(): found['url'] = m.group(1); ev.set()
    threading.Thread(target=rd, daemon=True).start()
    if not ev.wait(60): raise RuntimeError('server did not print Open http://... within 60 s; see ' + log_name)
    lg.log('server up', found['url']); return found['url']

class _Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def start_web(lg):
    r = subprocess.run([sys.executable, 'tools/build_web.py'], cwd=ROOT, capture_output=True, text=True)
    lg.log('build_web rc=%d' % r.returncode, (r.stdout + r.stderr)[-300:])
    d = os.path.join(ROOT, 'dist-web')
    if not os.path.exists(os.path.join(d, 'index.html')): raise RuntimeError('dist-web missing after build_web')
    port = free_port()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), functools.partial(_Q, directory=d))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{port}/'; lg.log('web up', url); return url

def start_target(lg, target):
    return start_web(lg) if target == 'web' else start_server(lg)
