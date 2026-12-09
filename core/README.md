# C core (bt_core)

C99 port of `bt_engine.py`: the right-hand side and everything it calls, the case builder, the CVODE driver and the
post-processing. Every function names the `bt_engine.py` function it mirrors; floating-point operation order follows
the Python source.

## Use it
The C engine is the default: `python bt_server.py` runs every case on it (case builder, CVODE, post-processing in C)
once the library is built. The `[env]` log line shows `engine=C bt_core.so|dll|dylib`; results carry
`solver['engine'] = 'C'`. If the library cannot be loaded the run falls back to the Python engine with a warning.

| Variable | Effect |
|---|---|
| `BT_ENGINE=py` | whole run on the Python engine (`run_case_py`; CVODE through scikit-sundae, LSODA/BDF fallbacks) |
| `BT_ENGINE=c` | C engine, and an error instead of the fallback if the library is missing |
| `BT_RHS=c` | Python engine with only the right-hand side in C (the S1-S6 gates) |

The C engine has no LSODA/BDF fallbacks: a CVODE failure is reported, after one restart at order 4 if the run stalls.

## Build
| Target | Command | Needs |
|---|---|---|
| Linux / macOS | `bash core/build.sh` | gcc or clang |
| Windows x64 DLL (Git Bash on Windows, or from Linux/macOS) | `bash core/build_windows.sh` | `pip install ziglang` |
| WebAssembly (web version) | `bash core/build_wasm.sh` | `pip install ziglang` |
| Linux release (glibc 2.28 floor) | `python -m ziglang cc -target x86_64-linux-gnu.2.28 ...` (flags as `build.sh`) | `pip install ziglang` |

Flags: `-std=c99 -O2 -ffp-contract=off -fno-fast-math` (no fused multiply-add, no reassociation).
`bt_core_bridge.py` loads `core/bt_core.{so,dll,dylib}` (or the same folder inside a PyInstaller bundle) and refuses a
library whose `bt_abi_version()` differs from `ABI_VERSION`.

## Full C pipeline (see tests/CHECKPOINTS.md)
- `bt_case.c` - build_case, scalar IAST/competitive, eq_loading, initial condition (P1)
- `bt_jac.c` - Jacobian pattern, constraints, column groups, colored finite-difference Jacobian (P2)
- `bt_solve.c` - CVODE (BDF) driver, SUNDIALS band LU, unknowns ordered cell by cell (half-bandwidth 17) (P3);
  stability limit detection on; stops with status -1003 past 200 MB of recorded steps or 900 s (BtSolveOpts)
- `third_party/sundials-7.9.0` - bundled SUNDIALS subset (BSD-3), see third_party/README.md

## Files
- `bt_core.h` - structs (`BtCase`, `BtIso`, `BtHeat`, `BtMtc`, `BtRhsCase`) and the exported functions
- `bt_core.c` - S1 primitives, S2 isotherms, S3 IAST/competitive, S4 heat + MTC, S5 rhs
- `../bt_core_bridge.py` - ctypes structs, Case -> BtRhsCase marshalling, `make_c_rhs(c)`
- `../tests/` - parity gates, see `tests/CHECKPOINTS.md`
