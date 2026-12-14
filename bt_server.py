#!/usr/bin/env python3
"""Local server of the desktop app: FastAPI on 127.0.0.1 only.

Serves bt.html, static/ and vendor/, validates each request (prepare_request), runs solves in worker
processes (two at a time, a short queue, 900 s per solve) and shuts down after the last browser tab has
gone. The browser build has no server: web/bt_web.js answers the same /api/ calls in the page, and the
JS twins of the request and result code are gated against this module by tests/parity_w2.py and _w3.py.
"""

import sys


class _TimestampedStream:
    """Text-stream wrapper that prefixes each new non-blank line with a local timestamp.
    Used for the app.log file stream.

    Inputs:
        none
    Outputs:
        None - class definition
    """
    def __init__(self, stream):
        """Wrap a stream; start in the at-line-start state.

        Inputs:
            stream : TextIO - underlying stream to write to
        Outputs:
            None - stores stream
        """
        self._s = stream
        self._at_line_start = True

    def write(self, data):
        """Write data, stamping 'YYYY-mm-dd HH:MM:SS ' before lines that begin fresh.
        Tracks whether the last chunk ended in newline/CR across calls.

        Inputs:
            data : str - text to write
        Outputs:
            n : int - len(data); 0 for empty input
        """
        if not data:
            return 0
        import time as _t
        stamp = _t.strftime('%Y-%m-%d %H:%M:%S ')
        out = []
        for part in data.splitlines(keepends=True):
            out.append(stamp + part if (self._at_line_start and part.strip()) else part)
            self._at_line_start = part.endswith(('\n', '\r'))
        self._s.write(''.join(out))
        return len(data)

    def writelines(self, lines):
        """Write each line through write() so every line gets stamped.

        Inputs:
            lines : Iterable[str] - lines to write
        Outputs:
            None - writes to stream
        """
        for line in lines:
            self.write(line)

    def flush(self):
        """Flush the underlying stream, swallowing any error.

        Inputs:
            none
        Outputs:
            None - flushes stream
        """
        try:
            self._s.flush()
        except Exception:
            pass

    def isatty(self):
        """Always report not-a-TTY (log file target).

        Inputs:
            none
        Outputs:
            tty : bool - False
        """
        return False

    def __getattr__(self, name):
        """Delegate any other attribute to the wrapped stream.

        Inputs:
            name : str - attribute name
        Outputs:
            attr : Any - wrapped stream's attribute
        """
        return getattr(self._s, name)


def _write_run_banner(stream, path):
    """Write a '=' ruled banner with start time, pid, OS, Python version and log path.
    Errors are ignored.

    Inputs:
        stream : TextIO - log stream
        path   : str|None - log file path shown in banner
    Outputs:
        None - writes banner to stream
    """
    import platform as _p
    import time as _t
    import os as _o
    try:
        stream.write(
            "\n" + "=" * 78 + "\n"
            f"RUN STARTED {_t.strftime('%Y-%m-%d %H:%M:%S')}  pid={_o.getpid()}  "
            f"{_p.system()} {_p.release()}  python {_p.python_version()}\n"
            f"log: {path}\n" + "=" * 78 + "\n")
        stream.flush()
    except Exception:
        pass


class _TeeStream:
    """Stream that duplicates writes to the console and to the log file.

    Inputs:
        none
    Outputs:
        None - class definition
    """
    def __init__(self, console, logfile):
        """Store console and log-file streams.

        Inputs:
            console : TextIO - original stdout/stderr
            logfile : TextIO - log stream
        Outputs:
            None - stores streams
        """
        self._console, self._log = console, logfile

    def write(self, data):
        """Write data to console and log independently; a failure in one is ignored.

        Inputs:
            data : str - text to write
        Outputs:
            n : int - console write count, else len(data)
        """
        n = 0
        try:
            n = self._console.write(data)
        except Exception:
            pass
        try:
            self._log.write(data)
        except Exception:
            pass
        return n if n else len(data)

    def flush(self):
        """Flush both console and log streams, ignoring errors.

        Inputs:
            none
        Outputs:
            None - flushes both streams
        """
        for st in (self._console, self._log):
            try:
                st.flush()
            except Exception:
                pass

    def __getattr__(self, name):
        """Delegate other attributes to the console stream.

        Inputs:
            name : str - attribute name
        Outputs:
            attr : Any - console stream's attribute
        """
        return getattr(self._console, name)


def _init_frozen_streams():
    """Open app.log (beside app, else per-OS user log dir), rotate at >2 MB to .1,
    and redirect stdout/stderr: replaced if windowed frozen build, else tee'd.
    Falls back to devnull; also gives a None stdin a devnull handle.

    Inputs:
        none
    Outputs:
        path : str|None - log file path, or None if no dir writable
    """
    import os as _os
    _windowed = getattr(sys, 'frozen', False) and sys.stdout is None

    _d = _os.path.dirname(_os.path.abspath(sys.executable if getattr(sys, 'frozen', False)
                                           else __file__))
    if _d.endswith(_os.path.join('Contents', 'MacOS')):
        _app = _os.path.dirname(_os.path.dirname(_d))
        if _app.endswith('.app'):
            _d = _os.path.dirname(_app)
    if (getattr(sys, 'frozen', False)
            and _os.path.isdir(_os.path.join(_d, '_internal'))
            and _os.path.basename(_d) == 'BreakthroughSimulator'):
        _parent = _os.path.dirname(_d)
        if _parent and _os.path.isdir(_parent):
            _d = _parent
    candidates = [_os.path.join(_d, 'logs')]
    if sys.platform == 'darwin':
        candidates.append(_os.path.expanduser('~/Library/Logs/BreakthroughSimulator'))
    elif _os.name == 'nt':
        _base = _os.environ.get('LOCALAPPDATA') or _os.path.expanduser('~')
        candidates.append(_os.path.join(_base, 'BreakthroughSimulator', 'logs'))
    else:
        candidates.append(_os.path.expanduser('~/.local/state/BreakthroughSimulator'))

    path = stream = None
    for log_dir in candidates:
        try:
            _os.makedirs(log_dir, exist_ok=True)
            candidate = _os.path.join(log_dir, 'app.log')
            try:
                if _os.path.getsize(candidate) > 2_000_000:
                    _os.replace(candidate, candidate + '.1')
            except OSError:
                pass
            stream = open(candidate, 'a', encoding='utf-8', errors='replace', buffering=1)
            path = candidate
            break
        except Exception:
            continue
    if stream is None:
        path, stream = None, open(_os.devnull, 'w')
    stream = _TimestampedStream(stream)
    if _windowed:
        sys.stdout = sys.stderr = stream
    else:
        sys.stdout = _TeeStream(sys.stdout, stream)
        sys.stderr = _TeeStream(sys.stderr, stream)
    _write_run_banner(stream, path)
    if sys.stdin is None:
        try:
            sys.stdin = open(_os.devnull, 'r')
        except Exception:
            pass
    return path


LOG_PATH = _init_frozen_streams()


def _crash_handler(exc_type, exc_value, exc_tb):
    """sys.excepthook: print traceback; in a frozen build also show a Tk error
    dialog with the exception and the log path.

    Inputs:
        exc_type  : type - exception class
        exc_value : BaseException - exception instance
        exc_tb    : traceback - traceback object
    Outputs:
        None - prints traceback / shows dialog
    """
    import traceback
    traceback.print_exception(exc_type, exc_value, exc_tb)
    if not getattr(sys, 'frozen', False):
        return
    detail = ''.join(traceback.format_exception_only(exc_type, exc_value)).strip()
    where = f"\n\nFull details were written to:\n{LOG_PATH}" if LOG_PATH else ""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Breakthrough Simulator failed to start",
                             f"{detail}{where}")
        root.destroy()
    except Exception:
        pass


sys.excepthook = _crash_handler

import asyncio
import contextlib
import errno
import json
import multiprocessing as mp
import os
import socket
import threading
import time
import re
import shutil
import subprocess
import traceback
import webbrowser
import logging
from collections import deque
from queue import Empty

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

try:
    import bt_engine as bt
except ImportError as e:
    print(f"\nFATAL: could not import bt_engine.py ({e})")
    print("Make sure bt_engine.py is in the same directory as bt_server.py, and that its")
    print("own dependencies are installed: pip install sksundae numpy scipy --break-system-packages")
    if getattr(sys, 'frozen', False) and sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Press Enter to close this window...")
        except (EOFError, OSError):
            pass
    sys.exit(1)

@contextlib.asynccontextmanager
async def _lifespan(_app):
    """FastAPI lifespan: install the uvicorn access-log filter at startup.

    Inputs:
        _app : FastAPI - application (unused)
    Outputs:
        AsyncIterator - yields once for app lifetime
    """
    _install_access_log_filter()
    yield


app = FastAPI(title="Breakthrough Simulator (offline)", lifespan=_lifespan)

PRESETS = {
    'zeolite13x': bt.ZEOLITE13X_PRESET,
    'activated_carbon': bt.ACTIVATED_CARBON_PRESET,
}

def _pick_mp_context():
    """Choose multiprocessing start method: BT_MP_START env, else fork then spawn
    on Linux, spawn elsewhere; logs the chosen method.

    Inputs:
        none
    Outputs:
        ctx : BaseContext - multiprocessing context
    """
    want = os.environ.get('BT_MP_START', '').strip().lower()
    if want:
        order = [want]
    elif sys.platform.startswith('linux'):
        order = ['fork', 'spawn']
    else:
        order = ['spawn']
    for method in order:
        try:
            ctx = mp.get_context(method)
        except ValueError:
            continue
        print(f"[mp] worker start method: {method}", flush=True)
        return ctx
    return mp.get_context('spawn')


_mp_ctx = _pick_mp_context()

N_GRID_MIN, N_GRID_MAX = 5, 100
T_RUN_MIN, T_RUN_MAX = 1.0, 1.0e6

FIELD_RULES = {
    'Q_Feed':    (0.0, 1e6, 'Feed flow Q', True, False),
    'v0_input':  (0.0, 1e3, 'Feed velocity v0', True, False),
    'y_Feed':    (0.0, 1.0, 'Feed mole fraction y1', True, False),
    'T_Feed_C':  (-273.15, 1000.0, 'Feed temperature [C]', True, False),
    'P_Feed_bar': (0.0, 500.0, 'Feed pressure [bar]', True, False),
    'T_amb':     (0.0, 1273.15, 'Ambient temperature [K]', True, False),
    'L_column':  (0.0, 100.0, 'Column length [m]', True, False),
    'r_in':      (0.0, 10.0, 'Column inner radius [m]', True, False),
    'r_out':     (0.0, 10.0, 'Column outer radius [m]', True, False),
    'epsilon':   (0.0, 1.0, 'Bed voidage', True, True),
    'epsilon_p': (0.0, 1.0, 'Particle porosity', True, True),
    'r_p':       (0.0, 1.0, 'Particle radius [m]', True, False),
    'tort':      (1.0, 100.0, 'Tortuosity', False, False),
    'rho_s':     (0.0, 1e5, 'Adsorbent density', True, False),
    'Cp_s':      (0.0, 1e5, 'Adsorbent heat capacity', True, False),
    'Cp_gas':    (0.0, 1000.0, 'Gas heat capacity (molar)', True, False),
    'k_z':       (0.0, 1e4, 'Axial conductivity', True, False),
    'h_in':      (0.0, 1e5, 'Bed-to-wall h', False, False),
    'h_out':     (0.0, 1e5, 'Wall-to-ambient h', False, False),
    'rho_w':     (0.0, 1e5, 'Wall density', True, False),
    'Cp_w':      (0.0, 1e5, 'Wall heat capacity', True, False),
    'k_w':       (0.0, 1e4, 'Wall conductivity', True, False),
    'mu':        (0.0, 1.0, 'Gas viscosity', True, False),
    'DL_custom': (0.0, 1.0, 'Custom axial dispersion D_L [m2/s]', True, False),
    'Dm_custom': (1e-9, 1e-2, 'Constant molecular diffusivity D_m [m2/s]', False, False),
}


def _validate_body(body):
    """Check a simulate request: FIELD_RULES ranges/finiteness, radius ordering,
    enum fields, gas pair, isotherm params, competitive/BET constraints, tProbePct.

    Inputs:
        body : dict - request JSON from the UI
    Outputs:
        problems : list[str] - human-readable errors; empty if valid
    """
    problems = []
    for key, (lo, hi, label, ex_lo, ex_hi) in FIELD_RULES.items():
        if key not in body or body[key] is None:
            continue
        try:
            v = float(body[key])
        except (TypeError, ValueError):
            problems.append(f"{label} ({key}) is not a number: {body[key]!r}")
            continue
        if v != v or v in (float('inf'), float('-inf')):
            problems.append(f"{label} ({key}) is not finite")
            continue
        if (v <= lo) if ex_lo else (v < lo):
            problems.append(f"{label} ({key}) = {v:g} must be "
                            f"{'greater than' if ex_lo else 'at least'} {lo:g}")
        elif (v >= hi) if ex_hi else (v > hi):
            problems.append(f"{label} ({key}) = {v:g} must be "
                            f"{'less than' if ex_hi else 'at most'} {hi:g}")

    def num(k):
        """Read body[k] as float, None if missing or non-numeric.

        Inputs:
            k : str - body key
        Outputs:
            v : float|None - parsed value
        """
        try:
            return float(body[k])
        except (KeyError, TypeError, ValueError):
            return None

    r_in, r_out, r_p = num('r_in'), num('r_out'), num('r_p')
    if r_in is not None and r_out is not None and r_out <= r_in:
        problems.append(f"r_out ({r_out:g}) must be larger than r_in ({r_in:g})")
    if r_in is not None and r_p is not None and r_p >= r_in:
        problems.append(f"r_p ({r_p:g}) must be smaller than r_in ({r_in:g})")

    mtc = body.get('mtcMode')
    if mtc is not None and mtc not in bt.MTC_MODES:
        problems.append(f"mtcMode ({mtc!r}) must be one of: " + ", ".join(sorted(bt.MTC_MODES)))

    if mtc == 'constant':
        for _i, _k in ((1, 'kLDF1'), (2, 'kLDF2')):
            _v = num(_k)
            if _v is None or _v != _v or _v in (float('inf'), float('-inf')):
                problems.append(f"mtcMode 'constant' needs {_k} [1/s] for component {_i}")
            elif not (0.0 < _v <= 1e4):
                problems.append(f"Component {_i} LDF constant k ({_k}) = {_v:g} must be greater than 0 and at most 10000")

    g1, g2 = body.get('gas1'), body.get('gas2')
    for _label, _g in (('gas1', g1), ('gas2', g2)):
        if _g is not None and _g not in bt.GASES:
            problems.append(f"{_label} ({_g!r}) is not a known gas: "
                            + ", ".join(sorted(bt.GASES)))
    if g1 is not None and g1 == g2:
        problems.append(f"gas1 and gas2 are both {g1!r}; this is a two-component simulation")
    elif (g1 in bt.INERT_GASES and g2 in bt.INERT_GASES):
        problems.append(f"gas1 ({g1}) and gas2 ({g2}) are both inert (K forced to zero), "
                        "so nothing would adsorb; at least one must be an adsorbing gas")

    mode_v = body.get('mode')
    if mode_v is not None and mode_v not in ('ads', 'des'):
        problems.append(f"mode ({mode_v!r}) must be 'ads' or 'des'")

    thermal_v = body.get('thermalMode')
    if thermal_v is not None and thermal_v not in bt.THERMAL_MODES:
        problems.append(f"thermalMode ({thermal_v!r}) must be one of: "
                        + ", ".join(sorted(bt.THERMAL_MODES)))

    disp_v = body.get('dispModel')
    if disp_v is not None and disp_v not in bt.DISP_MODELS:
        problems.append(f"dispModel ({disp_v!r}) must be one of: "
                        + ", ".join(sorted(bt.DISP_MODELS)))
    if disp_v == 'custom' and num('DL_custom') is None:
        problems.append("dispModel 'custom' needs DL_custom [m2/s]")

    in_v = body.get('inletBC')
    if in_v is not None and in_v not in bt.INLET_BCS:
        problems.append(f"inletBC ({in_v!r}) must be one of: " + ", ".join(sorted(bt.INLET_BCS)))
    dm_v = body.get('dmMode')
    if dm_v is not None and dm_v not in bt.DM_MODES:
        problems.append(f"dmMode ({dm_v!r}) must be one of: " + ", ".join(sorted(bt.DM_MODES)))
    if dm_v == 'custom' and num('Dm_custom') is None:
        problems.append("dmMode 'custom' needs Dm_custom [m2/s]")

    for _n, _ck in ((1, 'comp1'), (2, 'comp2')):
        _c = body.get(_ck)
        if not isinstance(_c, dict):
            if _c is not None:
                problems.append(f"{_ck} must be an object, got {type(_c).__name__}")
            continue
        if _c.get('model') is not None and _c['model'] not in bt.ISOTHERM_MODELS:
            problems.append(f"{_ck}.model ({_c['model']!r}) is not a known isotherm model: "
                            + ", ".join(sorted(bt.ISOTHERM_MODELS)))
        _pars = _c.get('params')
        if _pars is None:
            continue
        # A noble gas is a zero-capacity SSL (qs = 0, K forced to zero): its parameters are not ranged.
        if (g1, g2)[_n - 1] in bt.INERT_GASES:
            continue
        if not isinstance(_pars, dict):
            problems.append(f"{_ck}.params must be an object, got {type(_pars).__name__}")
            continue
        for _k, _v in _pars.items():
            rule = ISOTHERM_PARAM_RULES.get(_k)
            if rule is None:
                continue
            lo, hi, label, ex_lo, ex_hi = rule
            try:
                fv = float(_v)
            except (TypeError, ValueError):
                problems.append(f"Component {_n} {label} ({_k}) is not a number: {_v!r}")
                continue
            if fv != fv or fv in (float('inf'), float('-inf')):
                problems.append(f"Component {_n} {label} ({_k}) is not finite")
                continue
            if (fv <= lo) if ex_lo else (fv < lo):
                problems.append(f"Component {_n} {label} ({_k}) = {fv:g} must be "
                                f"{'greater than' if ex_lo else 'at least'} {lo:g}")
            elif (fv >= hi) if ex_hi else (fv > hi):
                problems.append(f"Component {_n} {label} ({_k}) = {fv:g} must be "
                                f"{'less than' if ex_hi else 'at most'} {hi:g}")
        if (str(body.get('isothermMode', 'IAST')) == 'competitive'
                and _c.get('model') not in COMPETITIVE_MODELS):
            problems.append(
                f"Component {_n} uses the {_c.get('model')} isotherm, but "
                "Competitive (extended-Langmuir) mixing is defined only for SSL "
                "and DSL parameter sets. Switch the mixing rule to IAST, or "
                "assign an SSL or DSL isotherm to this component.")
        if _c.get('model') == 'BET':
            try:
                _ps = float(_pars.get('Ps'))
                _pf = float(body.get('P_Feed_bar'))
            except (TypeError, ValueError):
                _ps = _pf = None
            if _ps is not None and _pf is not None and _ps <= _pf:
                problems.append(
                    f"Component {_n} BET saturation pressure Ps = {_ps:g} must be above the "
                    f"feed pressure ({_pf:g} bar); at or above Ps the BET expression returns "
                    "zero loading, so the component would silently not adsorb")

    probe = body.get('tProbePct')
    if probe is not None and str(probe).strip() != '':
        try:
            pv = float(probe)
            if not (0.0 <= pv <= 100.0):
                problems.append(f"tProbePct ({pv:g}) must be between 0 and 100, or omitted")
        except (TypeError, ValueError):
            problems.append(f"tProbePct is not a number: {probe!r}")
    return problems

ENGINE_KEYS = frozenset({
    'Cp_gas', 'Cp_s', 'Cp_w', 'Dc1', 'Dc2', 'L_column', 'N_grid', 'P_Feed_bar',
    'Q_Feed', 'Rc1', 'Rc2', 'T_Feed_C', 'T_amb', 'comp1', 'comp2', 'epsilon',
    'epsilon_p', 'gas1', 'gas2', 'h_in', 'h_out', 'kLDF1', 'kLDF2', 'k_w', 'k_z',
    'mode', 'mtcMode', 'mu', 'r_in', 'r_out', 'r_p', 'r_pore', 'resFlags',
    'rho_s', 'rho_w', 't_run', 'tort', 'useKnudsenSolo', 'v0_input', 'y_Feed',
    'flowMode', 'heatCfg1', 'heatCfg2', 'isothermMode', 'dispModel', 'tProbePct',
    'useErgunInertial', 'DL_custom', 'thermalMode', 'dmMode', 'Dm_custom', 'inletBC',
})

ISOTHERM_PARAM_RULES = {
    'qs':  (0.0, 1e3, 'saturation capacity', True, False),
    'qsb': (0.0, 1e3, 'site-b capacity', True, False),
    'qsd': (0.0, 1e3, 'site-d capacity', True, False),
    'qsH': (0.0, 1e3, 'high-energy capacity', True, False),
    'b0':  (0.0, 1e12, 'affinity pre-factor b0', True, False),
    'd0':  (0.0, 1e12, 'affinity pre-factor d0', True, False),
    'c0':  (0.0, 1e12, 'affinity pre-factor c0', True, False),
    'kH':  (0.0, 1e12, 'affinity pre-factor kH', True, False),
    'Ps':  (0.0, 1e4, 'saturation pressure Ps', True, False),
    'H':   (0.0, 1e6, 'Henry slope H', False, False),
    'dH':  (-5e5, 0.0, 'heat of adsorption dH', False, False),
    'dHb': (-5e5, 0.0, 'heat of adsorption dHb', False, False),
    'dHd': (-5e5, 0.0, 'heat of adsorption dHd', False, False),
    'dH2': (-5e5, 0.0, 'heat of adsorption dH2', False, False),
    'dHH': (-5e5, 0.0, 'heat of adsorption dHH', False, False),
    'n':   (0.0, 20.0, 'exponent n', True, False),
    'nH':  (0.0, 20.0, 'exponent nH', True, False),
    't':   (0.0, 1.0, 'Toth exponent t', True, False),
}

MAX_CONCURRENT_SOLVES = 2
_solve_semaphore = asyncio.Semaphore(MAX_CONCURRENT_SOLVES)

MAX_QUEUED_SOLVES = 4
QUEUE_WAIT_SECONDS = 900

_solve_backlog = 0

SOLVE_TIMEOUT_SECONDS = 900

_live_procs = set()
_live_procs_lock = threading.Lock()


def _register_proc(proc):
    """Add a solve worker to the live-process set under lock.

    Inputs:
        proc : Process - worker process
    Outputs:
        None - mutates _live_procs
    """
    with _live_procs_lock:
        _live_procs.add(proc)


def _forget_proc(proc):
    """Remove a solve worker from the live-process set under lock.

    Inputs:
        proc : Process - worker process
    Outputs:
        None - mutates _live_procs
    """
    with _live_procs_lock:
        _live_procs.discard(proc)


def _stop_live_solves():
    """Terminate every still-alive solve worker (3 s grace each) before shutdown.

    Inputs:
        none
    Outputs:
        n : int - number of workers that were alive
    """
    with _live_procs_lock:
        procs = list(_live_procs)
    alive = [p for p in procs if p.is_alive()]
    if alive:
        print(f"[lifetime] stopping {len(alive)} solve(s) still running.", flush=True)
    for p in alive:
        try:
            _terminate_proc(p, timeout=3)
        except Exception:
            pass
    return len(alive)


def _parent_watchdog():
    """Worker-side loop: every 0.5 s check the parent; hard-exit if it has died,
    so orphaned solves never outlive the server.

    Inputs:
        none
    Outputs:
        None - os._exit(1) when parent gone; never returns otherwise
    """
    parent = mp.parent_process()
    if parent is None:
        return
    while True:
        time.sleep(0.5)
        if not parent.is_alive():
            # Orphan guard: hard-exit the solve worker as soon as the server process dies.
            os._exit(1)


def _arm_worker_selfkill():
    """Arm SIGALRM for SOLVE_TIMEOUT_SECONDS+60 s as a last-resort worker self-kill.
    Covers a forked child wedged on a lock inherited from a parent thread.

    Inputs:
        none
    Outputs:
        None - sets process alarm (POSIX only)
    """
    try:
        import signal
        if hasattr(signal, 'SIGALRM'):
            # Worker self-kills after timeout+60 s: a forked child can deadlock on a lock held
            # by a parent thread at fork time, before any module code runs.
            signal.alarm(int(SOLVE_TIMEOUT_SECONDS) + 60)
    except Exception:
        pass


def _run_case_worker(mode, base_preset, N_grid, t_run, body, result_queue):
    """Worker-process entry: start parent watchdog, arm self-kill, run bt.run_case
    and put ('ok', json) or ('error', msg, traceback) on the queue.

    Inputs:
        mode         : str - 'ads' or 'des'
        base_preset  : dict - merged preset + accepted body fields
        N_grid       : int - number of finite-volume cells
        t_run        : float - simulated duration [s]
        body         : dict - original request body, echoed into result
        result_queue : Queue - channel back to the server
    Outputs:
        None - puts result tuple on result_queue
    """
    threading.Thread(target=_parent_watchdog, daemon=True).start()
    _arm_worker_selfkill()
    try:
        print(f"[worker] pid={os.getpid()} starting -- mode={mode} "
              f"N_grid={N_grid} t_run={t_run:g}s", flush=True)
    except Exception:
        pass
    try:
        result = bt.run_case(mode=mode, preset=base_preset, N_grid=N_grid, t_run=t_run)
        payload = bt.result_to_json(result, input_params=body)
        result_queue.put(('ok', payload))
    except Exception as e:
        result_queue.put(('error', str(e), traceback.format_exc()))


def resource_path(filename):
    """Resolve a bundled file: PyInstaller _MEIPASS dir if frozen, else script dir.

    Inputs:
        filename : str - relative resource name
    Outputs:
        path : str - absolute path
    """
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


for _mount in ("static", "vendor"):
    _dir = resource_path(_mount)
    if os.path.isdir(_dir):
        app.mount(f"/{_mount}", StaticFiles(directory=_dir, html=False), name=_mount)
    else:
        print(f"WARNING: {_mount}/ not found next to bt_server.py -- the UI will not load.",
              flush=True)


APP_MARKER = "BreakthroughSimulator"


def _app_dir():
    """Folder the user thinks of as where the app is: exe/script dir, above a
    macOS .app bundle, or the parent of a frozen BreakthroughSimulator/_internal dir.

    Inputs:
        none
    Outputs:
        d : str - directory path
    """
    d = os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, 'frozen', False) else __file__))
    if d.endswith(os.path.join('Contents', 'MacOS')):
        app = os.path.dirname(os.path.dirname(d))
        if app.endswith('.app'):
            d = os.path.dirname(app)
    if (getattr(sys, 'frozen', False)
            and os.path.isdir(os.path.join(d, '_internal'))
            and os.path.basename(d) == APP_MARKER):
        parent = os.path.dirname(d)
        if parent and os.path.isdir(parent):
            d = parent
    return d


def _cases_dir():
    """Pick the Save Case folder: <app>/cases, else a per-user OS data folder.
    Each candidate is created and write-probed.

    Inputs:
        none
    Outputs:
        d : str|None - writable cases dir, or None
    """
    candidates = [os.path.join(_app_dir(), 'cases')]
    if os.name == 'nt':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
        candidates.append(os.path.join(base, APP_MARKER, 'cases'))
    elif sys.platform == 'darwin':
        candidates.append(os.path.expanduser(f'~/Documents/{APP_MARKER}/cases'))
    else:
        candidates.append(os.path.expanduser(f'~/.local/share/{APP_MARKER}/cases'))
    for d in candidates:
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, '.writable')
            with open(probe, 'w') as fh:
                fh.write('')
            os.remove(probe)
            return d
        except Exception:
            continue
    return None
BT_PORT = int(os.environ.get('BT_PORT', '8000') or 8000)
PORT_SCAN_TRIES = int(os.environ.get('BT_PORT_TRIES', '10') or 10)

ALLOWED_HOSTS = set()


def _set_allowed_hosts(port):
    """Rebuild ALLOWED_HOSTS to loopback names (with and without :port).

    Inputs:
        port : int - server port
    Outputs:
        None - sets global ALLOWED_HOSTS
    """
    global ALLOWED_HOSTS
    ALLOWED_HOSTS = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}",
                     "127.0.0.1", "localhost", "[::1]"}


_set_allowed_hosts(BT_PORT)


@app.middleware("http")
async def _guard_host(request: Request, call_next):
    """HTTP middleware: reject non-loopback Host headers with 421 (DNS-rebinding
    guard) and add nosniff / DENY frame / no-referrer / no-store headers.

    Inputs:
        request   : Request - incoming request
        call_next : Callable - next ASGI handler
    Outputs:
        response : Response - handler response, or 421 JSON
    """
    host = (request.headers.get("host") or "").lower()
    # Only loopback Host headers pass; blocks DNS-rebinding access from web pages.
    if host not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "Invalid Host header."}, status_code=421)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/", response_class=HTMLResponse)
def index():
    """GET /: serve bt.html, or a 500 HTML page if it is missing.

    Inputs:
        none
    Outputs:
        html : str|HTMLResponse - page contents
    """
    try:
        with open(resource_path("bt.html"), "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return HTMLResponse(
            "<h1>bt.html not found</h1>"
            "<p>Make sure bt.html is in the same directory as bt_server.py.</p>",
            status_code=500,
        )


def _terminate_proc(proc, timeout=5):
    """Stop a process: terminate, wait up to timeout, then kill and join.

    Inputs:
        proc    : Process - process to stop
        timeout : float - seconds to wait after SIGTERM (default 5)
    Outputs:
        None - terminates process
    """
    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=timeout)
        if proc.is_alive():
            proc.kill()
            proc.join()


def _config_line(body):
    """Build a one-line summary of every setting that shapes the curve
    (isotherms, heat, mixing, MTC, resistances, gases, feed) for log diagnosis.

    Inputs:
        body : dict - request body
    Outputs:
        line : str - space-separated key=value summary
    """
    def _m(key):
        """Format a component as 'model/_basis', '?' if absent.

        Inputs:
            key : str - 'comp1' or 'comp2'
        Outputs:
            s : str - model/basis label
        """
        c = body.get(key)
        if not isinstance(c, dict):
            return "?"
        return f"{c.get('model', '?')}/{(c.get('params') or {}).get('_basis', '?')}"

    def _h(key):
        """Return a heat-config dict's 'mode', '?' if absent.

        Inputs:
            key : str - 'heatCfg1' or 'heatCfg2'
        Outputs:
            s : str - heat mode label
        """
        c = body.get(key)
        return (c or {}).get('mode', '?') if isinstance(c, dict) else '?'

    def _momentum(b):
        """Map useErgunInertial to 'ergun', 'darcy' or '?'.

        Inputs:
            b : dict - request body
        Outputs:
            s : str - momentum model label
        """
        v = b.get('useErgunInertial')
        return '?' if v is None else ('ergun' if v else 'darcy')

    flags = body.get('resFlags') or {}
    on = ",".join(k for k in ('film', 'macro', 'knudsen', 'micro') if flags.get(k)) or "none"
    flow = body.get('flowMode', '?')
    flow_val = body.get('Q_Feed') if flow == 'Q' else body.get('v0_input')
    return (f"comp1={_m('comp1')} comp2={_m('comp2')} "
            f"heat={_h('heatCfg1')}/{_h('heatCfg2')} "
            f"isotherm={body.get('isothermMode', '?')} mtc={body.get('mtcMode', '?')} "
            f"res[{on}] momentum={_momentum(body)} "
            f"gases={body.get('gas1', '?')}/{body.get('gas2', '?')} "
            f"y_Feed={body.get('y_Feed', '?')} flow={flow}:{flow_val} "
            f"T={body.get('T_Feed_C', '?')}C P={body.get('P_Feed_bar', '?')}bar "
            f"r_p={body.get('r_p', '?')} rho_s={body.get('rho_s', '?')}")


COMPETITIVE_MODELS = ('SSL', 'DSL')


def prepare_request(body):
    """Pure part of POST /api/simulate: merge body into the chosen preset and check N_grid, t_run and fields.
    The web build has a JS twin (web/engine/bt_inputs.js prepareRequest), gated by tests/parity_w2.py.

    Inputs:
        body : dict - simulation inputs from the UI
    Outputs:
        (preset_name, mode, base_preset, N_grid, t_run) - or raises HTTPException(400) with the message the UI shows
    """
    preset_name = body.get('presetName', 'zeolite13x')
    if preset_name not in PRESETS:
        raise HTTPException(400, f"Unknown presetName '{preset_name}'. "
                                  f"Choose from: {', '.join(PRESETS)}")
    base_preset = dict(PRESETS[preset_name])
    accepted = {k: v for k, v in body.items() if k in ENGINE_KEYS}
    base_preset.update(accepted)
    ignored = sorted(set(body) - ENGINE_KEYS - {'presetName'})
    if ignored:
        print(f"[simulate] ignored {len(ignored)} key(s) the engine does not read: "
              + ", ".join(ignored[:12]) + (" ..." if len(ignored) > 12 else ""), flush=True)

    mode = body.get('mode', 'ads')
    try:
        N_grid = int(body.get('N_grid', 40))
    except (TypeError, ValueError):
        raise HTTPException(400, f"N_grid must be a whole number, got {body.get('N_grid')!r}.")
    try:
        t_run = float(body.get('t_run', 12000.0))
    except (TypeError, ValueError):
        raise HTTPException(400, f"t_run must be a number, got {body.get('t_run')!r}.")
    if t_run != t_run or t_run in (float('inf'), float('-inf')):
        raise HTTPException(400, "t_run must be a finite number.")

    if not (N_GRID_MIN <= N_grid <= N_GRID_MAX):
        raise HTTPException(400, f"N_grid={N_grid} is out of range "
                                  f"[{N_GRID_MIN}, {N_GRID_MAX}].")
    if not (T_RUN_MIN <= t_run <= T_RUN_MAX):
        raise HTTPException(400, f"t_run={t_run} is out of range "
                                  f"[{T_RUN_MIN}, {T_RUN_MAX}] seconds.")

    problems = _validate_body(body)
    if problems:
        raise HTTPException(400, "Invalid input: " + "; ".join(problems))

    return preset_name, mode, base_preset, N_grid, t_run


@app.post("/api/simulate")
async def simulate(request: Request, body: dict):
    """POST /api/simulate: merge body into chosen preset, validate N_grid, t_run
    and fields (400), cap backlog (429), wait for a solver slot (503 after
    QUEUE_WAIT_SECONDS), then run the solve in a worker.

    Inputs:
        request : Request - used for disconnect detection
        body    : dict - simulation inputs from the UI
    Outputs:
        result : JSONResponse - result_to_json payload, or error/cancel response
    """
    preset_name, mode, base_preset, N_grid, t_run = prepare_request(body)

    print(f"[simulate] case queued -- preset={preset_name} mode={mode} "
          f"N_grid={N_grid} t_run={t_run:g}s start={_mp_ctx.get_start_method()}",
          flush=True)
    print("[simulate] config -- " + _config_line(body), flush=True)

    global _solve_backlog
    if _solve_backlog >= MAX_CONCURRENT_SOLVES + MAX_QUEUED_SOLVES:
        raise HTTPException(
            429, f"{_solve_backlog} solves are already running or queued "
                 f"(limit {MAX_CONCURRENT_SOLVES + MAX_QUEUED_SOLVES}). Wait for one to "
                 "finish, or stop a run you no longer need, and try again.")
    _solve_backlog += 1
    try:
        try:
            await asyncio.wait_for(_solve_semaphore.acquire(), timeout=QUEUE_WAIT_SECONDS)
        except asyncio.TimeoutError:
            raise HTTPException(
                503, f"Waited {QUEUE_WAIT_SECONDS}s for a free solver slot and gave up. "
                     "Another run is still going -- try again once it finishes.")
        try:
            return await _run_solve(request, mode, base_preset, N_grid, t_run, body)
        finally:
            _solve_semaphore.release()
    finally:
        _solve_backlog -= 1


async def _run_solve(request, mode, base_preset, N_grid, t_run, body):
    """Spawn a worker process and poll its queue every 0.2 s; kill it on client
    disconnect (499) or SOLVE_TIMEOUT_SECONDS (504). Worker error -> 422.

    Inputs:
        request     : Request - request to watch for disconnect
        mode        : str - 'ads' or 'des'
        base_preset : dict - merged engine parameters
        N_grid      : int - finite-volume cells
        t_run       : float - simulated duration [s]
        body        : dict - original body, for logging and result echo
    Outputs:
        result : JSONResponse - solve payload or {'cancelled': True}
    """
    result_queue = _mp_ctx.Queue()
    proc = _mp_ctx.Process(target=_run_case_worker,
                            args=(mode, base_preset, N_grid, t_run, body, result_queue),
                            daemon=True)
    proc.start()
    _register_proc(proc)
    start_time = time.monotonic()
    try:
        result_tuple = None
        while True:
            try:
                result_tuple = result_queue.get_nowait()
                break
            except Empty:
                pass
            if not proc.is_alive():
                break
            # Client disconnect (tab closed / Stop) kills the solve worker; returns 499.
            if await request.is_disconnected():
                _terminate_proc(proc)
                print("[simulate] client disconnected -- solve process terminated.",
                      flush=True)
                return JSONResponse({"cancelled": True}, status_code=499)
            if time.monotonic() - start_time > SOLVE_TIMEOUT_SECONDS:
                _terminate_proc(proc)
                print(f"[simulate] solve exceeded {SOLVE_TIMEOUT_SECONDS}s -- terminated.",
                      flush=True)
                raise HTTPException(
                    504, f"Solve did not finish within {SOLVE_TIMEOUT_SECONDS}s and was "
                         "stopped. Shorten t_run, which sets the simulated duration.")
            await asyncio.sleep(0.2)

        if result_tuple is None:
            raise HTTPException(500, "Solve process exited without producing a result "
                                      "(it may have crashed -- check this console's output).")
        status, payload = result_tuple[0], result_tuple[1]
        if status == 'error':
            tb_str = result_tuple[2] if len(result_tuple) > 2 else ''
            print(f"[simulate] worker process raised:\n{tb_str}", flush=True)
            print("[simulate] the failing run was -- " + _config_line(body), flush=True)
            # 422, not 500: these failures are mostly user-fixable from the form; a 5xx
            # reads as 'the app is broken' in the page toast.
            raise HTTPException(422, f"Solve failed: {payload}\n\nThe run that failed: "
                                      + _config_line(body))
        try:
            return JSONResponse(payload)
        except ValueError as e:
            print(f"[simulate] result could not be serialized: {e}", flush=True)
            raise HTTPException(
                500, "The solve finished but its result could not be encoded as JSON "
                     f"({e}). Please report this with the Advanced Logs output, which "
                     "names the affected series.")
    finally:
        _forget_proc(proc)
        _terminate_proc(proc)
        try:
            proc.close()
        except Exception:
            pass


class _DropServerLogAccess(logging.Filter):
    """Logging filter that hides access-log lines for polling endpoints.

    Inputs:
        none
    Outputs:
        None - class definition
    """
    def filter(self, record):
        """Drop records mentioning /api/serverlog, /api/heartbeat or /api/bye.

        Inputs:
            record : LogRecord - log record
        Outputs:
            keep : bool - False to suppress the record
        """
        try:
            msg = record.getMessage()
            return not any(p in msg for p in
                           ('/api/serverlog', '/api/heartbeat', '/api/bye'))
        except Exception:
            return True


def _install_access_log_filter():
    """Attach _DropServerLogAccess to the uvicorn.access logger.

    Inputs:
        none
    Outputs:
        None - adds logging filter
    """
    logging.getLogger('uvicorn.access').addFilter(_DropServerLogAccess())


HEARTBEAT_SECONDS = 5
MAX_TRACKED_CLIENTS = 64
CLIENT_TIMEOUT = float(os.environ.get('BT_CLIENT_TIMEOUT', '900') or 900)
EXIT_GRACE = float(os.environ.get('BT_EXIT_GRACE', '20') or 20)
SHUTDOWN_HARD_LIMIT = float(os.environ.get('BT_SHUTDOWN_LIMIT', '10') or 10)
STARTUP_GRACE = float(os.environ.get('BT_STARTUP_GRACE', '300') or 300)

_clients = {}
_clients_lock = threading.Lock()
_ever_connected = False
_server_ref = {}
AUTOEXIT = os.environ.get('BT_NO_AUTOEXIT', '') not in ('1', 'true', 'True')


@app.post("/api/heartbeat")
def heartbeat(body: dict):
    """POST /api/heartbeat: record tab id (<=64 chars) with monotonic time;
    evict oldest when MAX_TRACKED_CLIENTS reached; mark a client ever connected.

    Inputs:
        body : dict - {'id': tab id}
    Outputs:
        resp : dict - {ok, interval [s], tabs}
    """
    global _ever_connected
    cid = str(body.get('id', ''))[:64]
    if cid:
        with _clients_lock:
            if cid not in _clients and len(_clients) >= MAX_TRACKED_CLIENTS:
                oldest = min(_clients, key=_clients.get)
                del _clients[oldest]
            _clients[cid] = time.monotonic()
            _ever_connected = True
    with _clients_lock:
        tabs = len(_clients)
    return {"ok": True, "interval": HEARTBEAT_SECONDS, "tabs": tabs}


@app.post("/api/bye")
async def bye(request: Request):
    """POST /api/bye: remove a closing tab from the client table (sent on pagehide).

    Inputs:
        request : Request - raw body is JSON {'id': tab id}
    Outputs:
        resp : dict - {ok: True}
    """
    try:
        raw = await request.body()
        cid = json.loads(raw.decode('utf-8') or '{}').get('id', '')
    except Exception:
        cid = ''
    with _clients_lock:
        _clients.pop(str(cid)[:64], None)
        left = len(_clients)
    print(f"[lifetime] tab closed; {left} still open", flush=True)
    return {"ok": True}


def _watchdog():
    """Auto-exit thread: prune stale clients; stop when no tab within STARTUP_GRACE
    or none for EXIT_GRACE. Stops solves, asks uvicorn to exit, hard-exits later.

    Inputs:
        none
    Outputs:
        None - shuts server down; os._exit(0)
    """
    last_populated = time.monotonic()
    started = time.monotonic()
    while True:
        time.sleep(1.0)
        now = time.monotonic()
        with _clients_lock:
            # Heartbeat timeout only catches silently dead browsers; must out-wait
            # background-tab timer throttling (default 900 s) or open tabs get dropped.
            for cid in [c for c, t in _clients.items() if now - t > CLIENT_TIMEOUT]:
                del _clients[cid]
            alive = len(_clients)
        if alive:
            last_populated = now
            continue
        if not _ever_connected:
            if now - started > STARTUP_GRACE:
                print("[lifetime] no browser connected within "
                      f"{STARTUP_GRACE:.0f}s -- shutting down.", flush=True)
                break
            continue
        if now - last_populated > EXIT_GRACE:
            print("[lifetime] all tabs closed -- shutting down.", flush=True)
            break
    _stop_live_solves()
    srv = _server_ref.get('server')
    if srv is None:
        os._exit(0)
    srv.should_exit = True
    deadline = time.monotonic() + SHUTDOWN_HARD_LIMIT
    while time.monotonic() < deadline:
        time.sleep(0.5)
    print(f"[lifetime] still alive {SHUTDOWN_HARD_LIMIT:.0f}s after asking uvicorn to stop "
          "-- exiting hard so the port is released.", flush=True)
    os._exit(0)


@app.get("/api/serverlog")
def server_log(lines: int = 400):
    """GET /api/serverlog: return the last `lines` (1..5000) lines of app.log.

    Inputs:
        lines : int - tail length (default 400)
    Outputs:
        resp : dict - {path, lines, available[, note]}
    """
    lines = max(1, min(int(lines), 5000))
    if not LOG_PATH:
        return {"path": None, "lines": [], "available": False,
                "note": "No log file for this process."}
    try:
        with open(LOG_PATH, 'r', encoding='utf-8', errors='replace') as fh:
            tail = deque(fh, maxlen=lines)
    except FileNotFoundError:
        return {"path": LOG_PATH, "lines": [], "available": False,
                "note": "The log file has not been created yet."}
    except OSError as e:
        raise HTTPException(500, f"Could not read the log file: {e}")
    return {"path": LOG_PATH, "lines": [ln.rstrip('\n') for ln in tail], "available": True}


@app.get("/api/whoami")
def whoami():
    """GET /api/whoami: identity probe so a second copy can recognise this server.

    Inputs:
        none
    Outputs:
        resp : dict - {app: APP_MARKER, port, tabs}
    """
    with _clients_lock:
        tabs = len(_clients)
    return {"app": APP_MARKER, "port": BT_PORT, "tabs": tabs}


@app.post("/api/savecase")
def save_case(body: dict):
    """POST /api/savecase: write body['report'] JSON into the cases folder with a
    sanitised, de-duplicated (_2, _3...) name. 400 no data, 507 unwritable.

    Inputs:
        body : dict - {name, report: dict}
    Outputs:
        resp : dict - {path, dir, name} of written file
    """
    raw_name = str(body.get("name") or "case")
    safe = re.sub(r"[^A-Za-z0-9_\-]+", "_", raw_name).strip("_")[:80] or "case"
    payload = body.get("report")
    if not isinstance(payload, dict):
        raise HTTPException(400, "No case data was sent.")
    target_dir = _cases_dir()
    if target_dir is None:
        raise HTTPException(507, "No writable folder for saved cases: tried next to the "
                                 "application and your per-user data folder.")
    path = os.path.join(target_dir, safe + ".json")
    stem, n = path[:-5], 2
    while os.path.exists(path):
        path = f"{stem}_{n}.json"
        n += 1
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
    except OSError as e:
        raise HTTPException(507, f"Could not write {path}: {e}")
    print(f"[savecase] wrote {path}", flush=True)
    return {"path": path, "dir": target_dir, "name": os.path.basename(path)}


@app.get("/api/presets")
def list_presets():
    """GET /api/presets: list available adsorbent preset names.

    Inputs:
        none
    Outputs:
        resp : dict - {presets: list[str]}
    """
    return {"presets": list(PRESETS.keys())}


@app.post("/api/cp_gas")
def validate_cp_gas(body: dict):
    """POST /api/cp_gas: molar gas-mixture Cp from Shomate data at feed T.
    400 for missing fields or gases without Shomate data.

    Inputs:
        body : dict - {y_Feed, gas1, gas2, T_Feed_C}
    Outputs:
        resp : dict - {Cp_gas, T_K}
    """
    try:
        y1 = float(body['y_Feed'])
        gas1, gas2 = body['gas1'], body['gas2']
        T_K = float(body['T_Feed_C']) + 273.15
        if gas1 not in bt.GAS_SHOMATE or gas2 not in bt.GAS_SHOMATE:
            raise HTTPException(400, f"No Shomate data for '{gas1}' or '{gas2}'. "
                                      f"Available: {', '.join(bt.GAS_SHOMATE)}")
        cp = bt.cp_gas_mixture(y1, gas1, gas2, T_K)
        return {"Cp_gas": cp, "T_K": T_K}
    except KeyError as e:
        raise HTTPException(400, f"Missing required field: {e}")


def _port_in_use(host, port, timeout=0.35):
    """True if anything listens on port on IPv4 or IPv6 loopback (connect test),
    or a bind fails with EADDRINUSE (bound-but-not-listening fallback).

    Inputs:
        host    : str - unused; loopback addrs are probed
        port    : int - port to test
        timeout : float - connect timeout [s] (default 0.35)
    Outputs:
        busy : bool - True if port occupied
    """
    families = [(socket.AF_INET, '127.0.0.1')]
    if socket.has_ipv6:
        families.append((socket.AF_INET6, '::1'))
    for family, addr in families:
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                # Connect, not bind: Windows allows binding 127.0.0.1:P while 0.0.0.0:P is held,
                # so only a completed TCP connection reliably detects a busy port.
                if s.connect_ex((addr, port)) == 0:
                    return True
        except OSError:
            continue
    for family, addr in families:
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.bind((addr, port))
        except OSError as e:
            if e.errno in (errno.EADDRINUSE, getattr(errno, 'WSAEADDRINUSE', errno.EADDRINUSE)):
                return True
        except Exception:
            continue
    return False


def _probe_is_ours(host, port, timeout=1.5):
    """GET /api/whoami on host:port and check app == APP_MARKER.

    Inputs:
        host    : str - host to query
        port    : int - port to query
        timeout : float - request timeout [s] (default 1.5)
    Outputs:
        ours : bool - True if this app runs there
    """
    import urllib.request
    url = f"http://{host}:{port}/api/whoami"
    try:
        req = urllib.request.Request(url, headers={"Host": f"127.0.0.1:{port}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if getattr(r, 'status', r.getcode()) != 200:
                return False
            data = json.loads(r.read(4096).decode('utf-8', 'replace'))
            return data.get('app') == APP_MARKER
    except Exception:
        return False


def _running_tab_count(host, port, timeout=1.5):
    """Ask the copy on port how many browser tabs it has open (0 on any error).

    Inputs:
        host    : str - host to query
        port    : int - port to query
        timeout : float - request timeout [s] (default 1.5)
    Outputs:
        tabs : int - open tab count
    """
    import urllib.request
    try:
        req = urllib.request.Request(f"http://{host}:{port}/api/whoami",
                                     headers={"Host": f"127.0.0.1:{port}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return int(json.loads(r.read(4096).decode('utf-8', 'replace')).get('tabs', 0))
    except Exception:
        return 0


def _choose_port(host, base, tries):
    """Scan base..base+tries-1: return first free port, or the port of a running
    copy of this app so it is joined; other occupants are recorded and skipped.

    Inputs:
        host  : str - host to probe
        base  : int - first port to try
        tries : int - number of ports to scan (>=1)
    Outputs:
        result : tuple - (free_port|None, foreign_ports list, our_port|None)
    """
    foreign = []
    for port in range(base, base + max(1, tries)):
        if not _port_in_use(host, port):
            return port, foreign, None
        if _probe_is_ours(host, port):
            return None, foreign, port
        foreign.append(port)
    return None, foreign, None


def _wait_for_server_ready(host, port, timeout=45, interval=0.15):
    """Poll a TCP connect until it succeeds or timeout expires.

    Inputs:
        host     : str - server host
        port     : int - server port
        timeout  : float - max wait [s] (default 45)
        interval : float - retry sleep [s] (default 0.15)
    Outputs:
        ready : bool - True if server accepted a connection
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(interval)
    return False


def _clean_child_env():
    """Copy os.environ with loader vars restored from <VAR>_ORIG (or dropped when
    frozen) and PyInstaller vars removed, so spawned browsers use system libs.

    Inputs:
        none
    Outputs:
        env : dict - environment for child processes
    """
    env = dict(os.environ)
    for var in ('LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH', 'DYLD_INSERT_LIBRARIES',
                'LD_PRELOAD', 'LD_LIBRARY_PATH_64', 'LIBPATH', 'SHLIB_PATH'):
        # Restore loader vars from PyInstaller <VAR>_ORIG; bundled LD_LIBRARY_PATH
        # makes external browsers die silently against the wrong libs.
        orig = env.pop(var + '_ORIG', None)
        if orig:
            env[var] = orig
        elif getattr(sys, 'frozen', False):
            env.pop(var, None)
    env.pop('_MEIPASS2', None)
    env.pop('_PYI_APPLICATION_HOME_DIR', None)
    return env


def _open_url(url):
    """Open url in a browser with a clean env: $BROWSER / xdg-open etc. on Linux,
    /usr/bin/open on macOS, else webbrowser. Skipped if BT_NO_BROWSER set.

    Inputs:
        url : str - address to open
    Outputs:
        opened : bool - True if a launcher started
    """
    if os.environ.get('BT_NO_BROWSER', '').strip().lower() in ('1', 'true', 'yes'):
        print("[browser] BT_NO_BROWSER is set -- not opening one.", flush=True)
        return False
    env = _clean_child_env()
    if sys.platform.startswith('linux'):
        cmds = []
        browser = env.get('BROWSER', '').strip()
        if browser:
            cmds.append([browser, url])
        for opener in ('xdg-open', 'gio', 'gnome-open', 'kde-open5', 'kde-open',
                       'x-www-browser', 'firefox', 'google-chrome', 'chromium'):
            exe = shutil.which(opener, path=env.get('PATH'))
            if exe:
                cmds.append([exe, 'open', url] if opener == 'gio' else [exe, url])
        for cmd in cmds:
            try:
                subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                 start_new_session=True)
                print(f"[browser] launched {cmd[0]}", flush=True)
                return True
            except Exception as e:
                print(f"[browser] {cmd[0]} failed: {e}", flush=True)
    elif sys.platform == 'darwin':
        try:
            subprocess.Popen(['/usr/bin/open', url], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            print("[browser] launched /usr/bin/open", flush=True)
            return True
        except Exception as e:
            print(f"[browser] open failed: {e}", flush=True)
    try:
        return bool(webbrowser.open(url))
    except Exception as e:
        print(f"[browser] webbrowser.open raised: {e}", flush=True)
        return False


if __name__ == "__main__":
    mp.freeze_support()

    _free, _foreign, _ours = _choose_port("127.0.0.1", BT_PORT, PORT_SCAN_TRIES)

    if _ours is not None:
        _tabs = _running_tab_count("127.0.0.1", _ours)
        if _tabs:
            print(f"Breakthrough Simulator is already running on port {_ours} with {_tabs} "
                  f"tab(s) open.")
            print("Switch to that window; no new tab was opened.")
        else:
            print(f"Breakthrough Simulator is already running on port {_ours} with no tab "
                  "open -- opening one.")
            _open_url(f"http://127.0.0.1:{_ours}")
        sys.exit(0)

    if _free is None:
        print("=" * 78)
        print(f"Could not start: ports {BT_PORT}-{BT_PORT + PORT_SCAN_TRIES - 1} are all in "
              "use by other programs,")
        print("and none of them belongs to this application.")
        print("Close whatever is using them, or pick a different range:")
        print("    BT_PORT=9000 (and optionally BT_PORT_TRIES) then start again.")
        print("=" * 78)
        sys.exit(1)

    if _foreign:
        print(f"Port(s) {', '.join(str(p) for p in _foreign)} are held by other programs; "
              "continuing on the next free port.")

    BT_PORT = _free
    _set_allowed_hosts(BT_PORT)

    print("=" * 78)
    print("Breakthrough Simulator -- offline viewer")
    print("=" * 78)
    print(f"Open http://127.0.0.1:{BT_PORT} in your browser.", flush=True)
    print(f"No browser within {STARTUP_GRACE:.0f}s and this process exits "
          "(BT_STARTUP_GRACE overrides; BT_NO_AUTOEXIT=1 disables).")
    print("The simulation runs entirely on this machine. The only outbound request\n"
          "the app can make is the weekly update check, off unless you enable it.")
    if LOG_PATH:
        _also = "" if (getattr(sys, 'frozen', False) and sys.stdout is None) else "also "
        print(f"This output is {_also}being written to {LOG_PATH}")
    print("=" * 78)

    if getattr(sys, 'frozen', False):
        def _open_browser():
            """Frozen-build thread: wait up to 45 s for the server, then open the UI;
            on failure print instructions and show a Tk info dialog with the URL.

            Inputs:
                none
            Outputs:
                None - launches browser or shows dialog
            """
            url = f"http://127.0.0.1:{BT_PORT}"
            if not _wait_for_server_ready("127.0.0.1", BT_PORT, timeout=45):
                print("[browser] server did not come up within 45s -- not opening a browser.",
                      flush=True)
                return
            opened = _open_url(url)
            if opened:
                print(f"[browser] opened {url}", flush=True)
                return
            print("=" * 78, flush=True)
            print(f"[browser] COULD NOT OPEN A BROWSER AUTOMATICALLY. Open {url} yourself.",
                  flush=True)
            print("[browser] On Linux this needs xdg-open (xdg-utils) or $BROWSER set.",
                  flush=True)
            print("=" * 78, flush=True)
            try:
                import tkinter as tk
                from tkinter import messagebox
                root = tk.Tk()
                root.withdraw()
                messagebox.showinfo(
                    "Breakthrough Simulator is running",
                    f"The server is running, but no browser could be opened "
                    f"automatically.\n\nOpen this address yourself:\n\n{url}\n\n"
                    f"(Install xdg-utils or set $BROWSER to fix this permanently.)")
                root.destroy()
            except Exception:
                pass
        threading.Thread(target=_open_browser, daemon=True).start()

    if AUTOEXIT:
        threading.Thread(target=_watchdog, daemon=True).start()
    else:
        print("BT_NO_AUTOEXIT set -- the server will keep running after the browser closes.")

    try:
        _uv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=BT_PORT))
        _server_ref['server'] = _uv
        _uv.run()
    except Exception:
        traceback.print_exc()
        if getattr(sys, 'frozen', False) and sys.stdin is not None and sys.stdin.isatty():
            try:
                input("\nServer stopped (see error above). Press Enter to close this window...")
            except (EOFError, OSError):
                pass
        raise
