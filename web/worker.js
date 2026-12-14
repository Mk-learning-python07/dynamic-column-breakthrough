// Web Worker for the browser build: runs the C engine (WebAssembly) off the page thread, so the page stays live
// during a solve and Stop can terminate it at once. Messages:
//   in : {id, type: 'simulate', body}
//   out: {type: 'log', line} ... then {id, type: 'result', payload} | {id, type: 'error', status, detail}
import { loadEngine } from './engine/bt_wasm.js?v=bcb4abacb5';
import { simulate, HttpError } from './engine/bt_results.js?v=bcb4abacb5';

const ready = fetch(new URL('./engine/bt_core.wasm?v=bcb4abacb5', import.meta.url))
  .then((r) => { if (!r.ok) throw new Error(`bt_core.wasm: HTTP ${r.status}`); return r.arrayBuffer(); })
  .then((b) => loadEngine(b, { log: (line) => postMessage({ type: 'log', line: `[c] ${line}` }) }));

self.onmessage = async (ev) => {
  const { id, type, body } = ev.data || {};
  const log = (line) => postMessage({ type: 'log', line });
  if (type !== 'simulate') return;
  try {
    const eng = await ready;
    const { payload } = simulate(eng, body, { log });
    postMessage({ id, type: 'result', payload });
  } catch (e) {
    if (e instanceof HttpError) postMessage({ id, type: 'error', status: e.status, detail: e.detail });
    else { log(`[worker] ${e && e.stack ? e.stack : e}`); postMessage({ id, type: 'error', status: 500, detail: `The engine failed: ${e && e.message ? e.message : e}` }); }
  }
};
