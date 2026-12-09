/* WebAssembly entry points for the browser build (core/build_wasm.sh). Not used by the desktop library.
 * The JS loader (web/engine/bt_wasm.js) reads every struct through bt_wasm_layout_json(), so no offset is
 * written twice. One run = one BtWasmRun on the heap: inputs stay JS-owned, outputs are freed by
 * bt_wasm_run_free(). */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bt_core.h"

typedef struct {
    int         rc;          /* bt_run return: 0 ok, >0 input error (bt_last_error), <0 solver failure */
    int         case_rc;     /* bt_build_case return, for the warning shown before the solve */
    BtCaseFull  cs;
    BtResult    res;
    BtSolveInfo info;
    double     *tau, *Y;     /* recorded trajectory (np points, 6N per point, var-major) */
} BtWasmRun;

#define WX(name) __attribute__((export_name(#name)))

static char layout_buf[48000];

WX(bt_wasm_layout_json) const char *bt_wasm_layout_json(void)
{
    size_t n = 0;
    int first_s = 1, first_f = 1;
#define PUT(...) do { int k_ = snprintf(layout_buf + n, sizeof layout_buf - n, __VA_ARGS__); \
                      if (k_ > 0) n += (size_t)k_; if (n >= sizeof layout_buf) return NULL; } while (0)
#define S_BEGIN(S) PUT("%s\"%s\":{\"size\":%zu,\"fields\":{", first_s ? "" : ",", #S, sizeof(S)); \
                   first_s = 0; first_f = 1;
#define F(S, f, ty, cnt) PUT("%s\"%s\":[%zu,\"%s\",%d,%zu]", first_f ? "" : ",", #f, offsetof(S, f), ty, cnt, \
                             sizeof(((S *)0)->f)); first_f = 0;
#define S_END(S) PUT("}}");
    PUT("{");
#include "bt_wasm_layout.inc"
    S_BEGIN(BtWasmRun)
    F(BtWasmRun, rc, "i32", 1)
    F(BtWasmRun, case_rc, "i32", 1)
    F(BtWasmRun, cs, "BtCaseFull", 1)
    F(BtWasmRun, res, "BtResult", 1)
    F(BtWasmRun, info, "BtSolveInfo", 1)
    F(BtWasmRun, tau, "ptr", 1)
    F(BtWasmRun, Y, "ptr", 1)
    S_END(BtWasmRun)
    PUT(",\"abi\":%d,\"sizes\":{\"long\":%zu,\"ptr\":%zu}}", bt_abi_version(), sizeof(long), sizeof(void *));
#undef PUT
#undef S_BEGIN
#undef F
#undef S_END
    return layout_buf;
}

WX(bt_wasm_malloc) void *bt_wasm_malloc(int nbytes) { return calloc(1, (size_t)(nbytes > 0 ? nbytes : 1)); }
WX(bt_wasm_free) void bt_wasm_free(void *p) { free(p); }
WX(bt_wasm_abi) int bt_wasm_abi(void) { return bt_abi_version(); }
WX(bt_wasm_last_error) const char *bt_wasm_last_error(void) { return bt_last_error(); }
WX(bt_wasm_default_opts) void bt_wasm_default_opts(BtSolveOpts *o) { bt_solve_default_opts(o); }

/* Case only (no solve): fills run->cs so JS can warn about a low pressure drop before a long run. */
WX(bt_wasm_build_case) int bt_wasm_build_case(const BtParams *p, BtWasmRun *run)
{
    run->case_rc = bt_build_case(p, &run->cs);
    return run->case_rc;
}

WX(bt_wasm_new_run) BtWasmRun *bt_wasm_new_run(void) { return calloc(1, sizeof(BtWasmRun)); }

WX(bt_wasm_run) int bt_wasm_run(const BtParams *p, const BtSolveOpts *o, BtWasmRun *run)
{
    run->rc = bt_run(p, o, &run->cs, &run->res, &run->info, &run->tau, &run->Y);
    return run->rc;
}

WX(bt_wasm_run_free) void bt_wasm_run_free(BtWasmRun *run)
{
    if (!run) return;
    if (run->rc == 0) bt_result_free(&run->res);
    bt_free(run->tau);
    bt_free(run->Y);
    free(run);
}
