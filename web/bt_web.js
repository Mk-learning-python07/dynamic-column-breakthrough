// Browser build only (inserted first in bt.html by tools/build_web.py). Stands in for the desktop server: answers the
// page's fetch("/api/...") calls from a Web Worker that runs the C engine as WebAssembly, so the UI code is the same
// in both builds. Nothing leaves the browser.
(function () {
  'use strict';
  const realFetch = window.fetch.bind(window);
  const LOG_MAX = 5000;
  const logLines = [];
  const stamp = () => new Date().toISOString().replace('T', ' ').slice(0, 19);
  const addLog = (line) => { logLines.push(`${stamp()} ${line}`); if (logLines.length > LOG_MAX) logLines.splice(0, logLines.length - LOG_MAX); };
  window.BT_WEB = { mode: 'webassembly', logLines };
  let gasModule = null;
  const gas = () => (gasModule ||= import(new URL('web/engine/bt_gas.js?v=bcb4abacb5', document.baseURI).href));

  let worker = null, seq = 0;
  const pending = new Map();
  function getWorker() {
    if (worker) return worker;
    worker = new Worker(new URL('web/worker.js?v=bcb4abacb5', document.baseURI), { type: 'module' });
    worker.onmessage = (ev) => {
      const m = ev.data;
      if (m.type === 'log') { addLog(m.line); return; }
      const p = pending.get(m.id);
      if (!p) return;
      pending.delete(m.id);
      p.resolve(m);
    };
    worker.onerror = (ev) => {
      addLog(`[worker] failed: ${ev.message || ev}`);
      for (const [, p] of pending) p.resolve({ type: 'error', status: 500, detail: `The engine worker failed to start: ${ev.message || 'unknown error'}` });
      pending.clear();
      worker = null;
    };
    return worker;
  }
  const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json' } });
  const abortError = () => new DOMException('The run was stopped.', 'AbortError');

  function simulateViaWorker(body, signal) {
    return new Promise((resolve, reject) => {
      if (signal && signal.aborted) { reject(abortError()); return; }
      const id = ++seq, w = getWorker();
      const timer = setTimeout(() => {
        pending.delete(id); w.terminate(); worker = null;
        resolve(json({ detail: 'Solve did not finish within 900s and was stopped. Shorten t_run, which sets the simulated duration.' }, 504));
      }, 900 * 1000 + 5000);
      pending.set(id, { resolve: (m) => {
        clearTimeout(timer);
        resolve(m.type === 'result' ? json(m.payload) : json({ detail: m.detail }, m.status));
      } });
      if (signal) signal.addEventListener('abort', () => {
        if (!pending.has(id)) return;
        pending.delete(id); clearTimeout(timer);
        w.terminate(); worker = null;                    // Stop: the solve dies with its worker
        addLog('[simulate] stopped by the user -- engine worker terminated.');
        reject(abortError());
      }, { once: true });
      w.postMessage({ id, type: 'simulate', body });
    });
  }

  function saveCase(body) {
    const raw = String((body && body.name) || 'case');
    const safe = raw.replace(/[^A-Za-z0-9_\-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 80) || 'case';
    if (!body || typeof body.report !== 'object' || body.report === null || Array.isArray(body.report))
      return json({ detail: 'No case data was sent.' }, 400);
    const blob = new Blob([JSON.stringify(body.report)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${safe}.json`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    addLog(`[savecase] downloaded ${safe}.json`);
    return json({ path: `your Downloads folder as ${safe}.json`, dir: 'Downloads', name: `${safe}.json` });
  }

  window.fetch = async function (input, init = {}) {
    const url = new URL(typeof input === 'string' ? input : input.url, document.baseURI);
    if (url.origin !== location.origin || !url.pathname.includes('/api/'))
      return realFetch(input, init);
    const route = url.pathname.slice(url.pathname.indexOf('/api/') + 5);
    const body = () => { try { return init.body ? JSON.parse(init.body) : {}; } catch (e) { return null; } };
    switch (route) {
      case 'simulate': {
        const b = body();
        if (b === null) return json({ detail: [{ msg: 'JSON decode error' }] }, 422);
        return simulateViaWorker(b, init.signal);
      }
      case 'cp_gas': {
        try { const { cpGasRequest } = await gas(); return json(cpGasRequest(body() || {})); }
        catch (e) { return json({ detail: e.detail || 'Internal Server Error' }, e.status || 500); }
      }
      case 'savecase': return saveCase(body());
      case 'heartbeat': return json({ ok: true, tabs: 1 });
      case 'bye': return json({ ok: true });
      case 'whoami': return json({ app: 'BreakthroughSimulator', port: null, tabs: 1, web: true });
      case 'presets': return json({ presets: ['zeolite13x', 'activated_carbon'] });
      case 'serverlog': {
        const n = Math.max(1, Math.min(Number(url.searchParams.get('lines')) || 400, 5000));
        const lines = logLines.slice(-n);
        return json({ path: 'this browser tab (WebAssembly engine)', lines, available: lines.length > 0,
                      note: 'Nothing logged yet. Engine messages appear here once a run starts.' });
      }
      default: return json({ detail: 'Not Found' }, 404);
    }
  };
  const realBeacon = navigator.sendBeacon ? navigator.sendBeacon.bind(navigator) : null;
  if (realBeacon) navigator.sendBeacon = (u, d) => (String(u).includes('/api/') ? true : realBeacon(u, d));
  addLog('[web] Breakthrough Simulator, browser build: the C engine runs here as WebAssembly; no server, nothing is uploaded.');
  // Web version: a header link to the desktop app downloads (GitHub Releases) next to "How to".
  document.addEventListener('DOMContentLoaded', () => {
    const how = document.getElementById('v5HowBtn');
    if (!how || document.getElementById('v5AppBtn')) return;
    const a = document.createElement('a');
    a.id = 'v5AppBtn';
    a.className = 'btn ghostb';
    a.href = 'https://github.com/Mk-learning-python07/dynamic-column-breakthrough/releases/latest';
    a.target = '_blank';
    a.rel = 'noopener';
    a.style.textDecoration = 'none';
    a.title = 'Download the desktop app (Windows): the same simulator, fully offline';
    a.innerHTML = '<svg fill="none" height="15" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" viewBox="0 0 24 24" width="15"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"></path></svg><span class="lbl">Desktop app</span>';
    how.parentNode.insertBefore(a, how);
  });
})();
