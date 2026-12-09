// W3 helper: run request bodies through the web flow (prepare -> WebAssembly run -> assemble -> result JSON).
// node tests/wasm/w3_results.mjs IN.json OUT.json  ->  per body {payload, raw, p, body, dpWarn, solveDt} or {status, detail}
// Non-finite numbers are written as {"__nf": "NaN"|"Infinity"|"-Infinity"} so JSON can carry them.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadEngine } from '../../web/engine/bt_wasm.js';
import { simulate, HttpError } from '../../web/engine/bt_results.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const eng = await loadEngine(readFileSync(join(root, 'web/engine/bt_core.wasm')));
const enc = (v) => {
  if (typeof v === 'number' && !Number.isFinite(v)) return { __nf: String(v) };
  if (ArrayBuffer.isView(v)) return Array.from(v, enc);
  if (Array.isArray(v)) return v.map(enc);
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, enc(x)]));
  return v;
};
const bodies = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const out = bodies.map((b) => {
  const logs = [];
  try {
    const r = simulate(eng, b, { log: (l) => logs.push(l) });
    return enc({ payload: r.payload, raw: r.raw, p: r.p, body: r.prep.body, dpWarn: r.dpWarn, solveDt: r.solveDt, logs });
  } catch (e) {
    if (e instanceof HttpError) return { status: e.status, detail: e.detail, logs };
    return { crash: String(e.stack || e) };
  }
});
writeFileSync(process.argv[3], JSON.stringify(out));
