// Loader for web/engine/bt_core.wasm (the C engine built by core/build_wasm.sh). Works in a browser (Web Worker or
// page) and in Node. Struct offsets come from the module itself (bt_wasm_layout_json), never from this file.
//
//   const eng = await loadEngine(wasmBytes, { log: line => ... });
//   const out = eng.run(paramsBytesOrObject, { rtol: 1e-6 });   // { rc, cs, res, info, series, message }
//
// The C side is the same code as the desktop bt_core library; see core/README.md.

export const EXPECTED_ABI = 15;

// ---- minimal WASI preview1 imports: what wasi-libc needs for printf to stderr and time() ----------------------
function makeWasi(getMemory, log) {
  const ENOSYS = 52, EBADF = 8, SUCCESS = 0;
  const dec = new TextDecoder();
  const pending = { 1: '', 2: '' };
  const view = () => new DataView(getMemory().buffer);
  return {
    args_sizes_get: (pc, ps) => { view().setUint32(pc, 0, true); view().setUint32(ps, 0, true); return SUCCESS; },
    args_get: () => SUCCESS,
    environ_sizes_get: (pc, ps) => { view().setUint32(pc, 0, true); view().setUint32(ps, 0, true); return SUCCESS; },
    environ_get: () => SUCCESS,
    clock_time_get: (_id, _prec, out) => {
      const ns = BigInt(Math.round((typeof performance !== 'undefined' ? performance.timeOrigin + performance.now()
                                                                        : Date.now()) * 1e6));
      view().setBigUint64(out, ns, true);
      return SUCCESS;
    },
    fd_write: (fd, iovs, iovsLen, nwritten) => {
      const dv = view(); let total = 0;
      for (let i = 0; i < iovsLen; i++) {
        const ptr = dv.getUint32(iovs + 8 * i, true), len = dv.getUint32(iovs + 8 * i + 4, true);
        if (fd === 1 || fd === 2) pending[fd] += dec.decode(new Uint8Array(getMemory().buffer, ptr, len));
        total += len;
      }
      for (const f of [1, 2]) {
        let k;
        while ((k = pending[f].indexOf('\n')) >= 0) { log(pending[f].slice(0, k)); pending[f] = pending[f].slice(k + 1); }
      }
      dv.setUint32(nwritten, total, true);
      return (fd === 1 || fd === 2) ? SUCCESS : EBADF;
    },
    fd_close: () => EBADF, fd_fdstat_get: () => EBADF, fd_fdstat_set_flags: () => EBADF, fd_seek: () => EBADF,
    fd_read: () => EBADF, fd_prestat_get: () => EBADF, fd_prestat_dir_name: () => EBADF, path_open: () => ENOSYS,
    proc_exit: (code) => { throw new Error(`bt_core called exit(${code})`); },
  };
}

// ---- struct access through the layout table ---------------------------------------------------------------------
function makeStructs(layout, getMemory) {
  const PRIM = { i32: 4, f64: 8, u64: 8, char: 1 };
  const elSize = (f) => f[3] / f[2];
  function read(name, ptr) {
    const S = layout[name], dv = new DataView(getMemory().buffer), o = {};
    for (const [k, f] of Object.entries(S.fields)) {
      const [off, ty, n] = f, es = elSize(f), at = ptr + off;
      const one = (p) => {
        if (ty === 'i32') return dv.getInt32(p, true);
        if (ty === 'f64') return dv.getFloat64(p, true);
        if (ty === 'u64') return dv.getBigUint64(p, true);
        if (ty === 'long') return es === 8 ? Number(dv.getBigInt64(p, true)) : dv.getInt32(p, true);
        if (ty === 'ptr') return dv.getUint32(p, true);
        return read(ty, p);
      };
      if (ty === 'char') {
        const b = new Uint8Array(getMemory().buffer, at, n); const z = b.indexOf(0);
        o[k] = new TextDecoder().decode(b.subarray(0, z < 0 ? n : z));
      } else if (n === 1) o[k] = one(at);
      else o[k] = Array.from({ length: n }, (_, i) => one(at + i * es));
    }
    return o;
  }
  function write(name, ptr, obj) {
    const S = layout[name], dv = new DataView(getMemory().buffer);
    for (const [k, v] of Object.entries(obj)) {
      const f = S.fields[k];
      if (!f) throw new Error(`${name} has no field '${k}'`);
      const [off, ty, n] = f, es = elSize(f);
      const one = (p, x) => {
        if (ty === 'i32') dv.setInt32(p, x, true);
        else if (ty === 'f64') dv.setFloat64(p, x === null || x === undefined ? NaN : x, true);
        else if (ty === 'u64') dv.setBigUint64(p, BigInt(x), true);
        else if (ty === 'long') { if (es === 8) dv.setBigInt64(p, BigInt(x), true); else dv.setInt32(p, x, true); }
        else if (ty === 'ptr') dv.setUint32(p, x, true);
        else write(ty, p, x);
      };
      if (n === 1) one(ptr + off, v);
      else v.forEach((x, i) => one(ptr + off + i * es, x));
    }
  }
  void PRIM;
  return { read, write };
}

export async function loadEngine(source, { log = () => {} } = {}) {
  let memory = null;
  const getMemory = () => memory;
  const wasi = makeWasi(getMemory, log);
  const bytes = source instanceof ArrayBuffer || ArrayBuffer.isView(source) ? source : await source.arrayBuffer();
  const { instance } = await WebAssembly.instantiate(bytes, { wasi_snapshot_preview1: wasi });
  const X = instance.exports;
  memory = X.memory;
  X._initialize();
  const cstr = (p) => { const b = new Uint8Array(memory.buffer, p); return new TextDecoder().decode(b.subarray(0, b.indexOf(0))); };
  const layout = JSON.parse(cstr(X.bt_wasm_layout_json()));
  if (layout.abi !== EXPECTED_ABI || X.bt_wasm_abi() !== EXPECTED_ABI)
    throw new Error(`bt_core.wasm ABI ${layout.abi}, this loader expects ${EXPECTED_ABI}: rebuild with core/build_wasm.sh`);
  const st = makeStructs(layout, getMemory);
  const SERIES = ['t', 'tau', 'y1_out', 'x1_last', 'P_out', 'T_out', 'Tw_out', 'x2_last', 'q1_last', 'q2_last', 'v_out',
                  'T25', 'T50', 'T75', 'Tcustom'];

  function withParams(params, fn) {
    const pp = X.bt_wasm_malloc(layout.BtParams.size);
    try {
      if (params instanceof Uint8Array) {
        if (params.length !== layout.BtParams.size) throw new Error(`BtParams is ${layout.BtParams.size} bytes, got ${params.length}`);
        new Uint8Array(memory.buffer, pp, params.length).set(params);
      } else st.write('BtParams', pp, params);
      return fn(pp);
    } finally { X.bt_wasm_free(pp); }
  }

  function defaultOpts() {
    const po = X.bt_wasm_malloc(layout.BtSolveOpts.size);
    X.bt_wasm_default_opts(po);
    const o = st.read('BtSolveOpts', po);
    X.bt_wasm_free(po);
    return o;
  }

  // Case only: returns { rc, cs, error } (cs = BtCaseFull as an object).
  function buildCase(params) {
    return withParams(params, (pp) => {
      const run = X.bt_wasm_new_run();
      try {
        const rc = X.bt_wasm_build_case(pp, run);
        const r = st.read('BtWasmRun', run);
        return { rc, cs: r.cs, error: rc ? cstr(X.bt_wasm_last_error()) : '' };
      } finally { X.bt_wasm_run_free(run); }
    });
  }

  // Whole run: inputs -> case -> CVODE -> post-processing, all in C.
  function run(params, optsOverride = {}) {
    return withParams(params, (pp) => {
      const po = X.bt_wasm_malloc(layout.BtSolveOpts.size);
      const run = X.bt_wasm_new_run();
      try {
        X.bt_wasm_default_opts(po);
        if (Object.keys(optsOverride).length) st.write('BtSolveOpts', po, optsOverride);
        const t0 = (typeof performance !== 'undefined' ? performance : Date).now();
        const rc = X.bt_wasm_run(pp, po, run);
        const seconds = ((typeof performance !== 'undefined' ? performance : Date).now() - t0) / 1000;
        const r = st.read('BtWasmRun', run);
        const out = { rc, cs: r.cs, info: r.info, seconds, error: rc > 0 ? cstr(X.bt_wasm_last_error()) : '' };
        if (rc === 0) {
          const np = r.res.np, series = {};
          for (const k of SERIES) series[k] = new Float64Array(memory.buffer.slice(r.res[k], r.res[k] + 8 * np));
          out.res = r.res; out.series = series;
        }
        return out;
      } finally { X.bt_wasm_run_free(run); X.bt_wasm_free(po); }
    });
  }

  return { layout, abi: layout.abi, defaultOpts, buildCase, run, structs: st, exports: X };
}
