// W1 helper: run web/engine/bt_core.wasm on a BtParams byte file for a list of jitter seeds (0 = no jitter).
// node tests/wasm/w1_runs.mjs PARAMS.bin SEED[,SEED...] OUT.json   -> [{seed, rc, t, y1_out, T_out, mb1, mb2, ...}]
// node tests/wasm/w1_runs.mjs --layout                              -> prints the layout JSON
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadEngine } from '../../web/engine/bt_wasm.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const eng = await loadEngine(readFileSync(join(root, 'web/engine/bt_core.wasm')), { log: () => {} });
if (process.argv[2] === '--layout') { console.log(JSON.stringify(eng.layout)); process.exit(0); }
const params = new Uint8Array(readFileSync(process.argv[2]));
const seeds = process.argv[3].split(',').map(Number);
const out = [];
for (const seed of seeds) {
  const o = seed ? { jitter_seed: seed, jitter_amp: 1e-15 } : {};
  const r = eng.run(params, o);
  const rec = { seed, rc: r.rc, seconds: r.seconds, message: r.info.message, y_f: r.cs.y_f, y1_0: r.cs.y1_0 };
  if (r.rc === 0) {
    rec.t = Array.from(r.series.t); rec.y1_out = Array.from(r.series.y1_out); rec.T_out = Array.from(r.series.T_out);
    rec.mb1 = r.res.mb1.err_pct; rec.mb2 = r.res.mb2.err_pct; rec.points = r.info.npoints;
  }
  out.push(rec);
}
writeFileSync(process.argv[4], JSON.stringify(out));
