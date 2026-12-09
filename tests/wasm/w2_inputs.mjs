// W2 helper: run the JS input path on cases from a JSON file and write the results.
// node tests/wasm/w2_inputs.mjs IN.json OUT.json
//   req case    -> {ok, params} or {status, detail}       (prepareRequest + runParams)
//   struct case -> {hex} BtParams bytes as written into wasm memory, or {err: [pyType, message]}
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadEngine } from '../../web/engine/bt_wasm.js';
import { prepareRequest, runParams, paramsToStruct, HttpError } from '../../web/engine/bt_inputs.js';
import { PyError } from '../../web/engine/bt_pyfmt.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const eng = await loadEngine(readFileSync(join(root, 'web/engine/bt_core.wasm')));
const X = eng.exports, size = eng.layout.BtParams.size;
const cases = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const out = cases.map((c) => {
  if (c.kind === 'req') {
    try { const prep = prepareRequest(c.body); return { ok: true, params: runParams(prep) }; }
    catch (e) { if (e instanceof HttpError) return { status: e.status, detail: e.detail }; return { crash: String(e) }; }
  }
  try {
    const s = paramsToStruct(c.p);
    const ptr = X.bt_wasm_malloc(size);
    eng.structs.write('BtParams', ptr, s);
    const hex = Buffer.from(new Uint8Array(X.memory.buffer, ptr, size)).toString('hex');
    X.bt_wasm_free(ptr);
    return { hex };
  } catch (e) {
    if (e instanceof PyError) return { err: [e.pyType, e.message] };
    return { crash: String(e.stack || e) };
  }
});
writeFileSync(process.argv[3], JSON.stringify(out));
