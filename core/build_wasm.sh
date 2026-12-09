#!/usr/bin/env bash
# Build web/engine/bt_core.wasm (browser / Node) with zig (pip install ziglang). Same C sources and flags as the
# desktop library plus core/bt_wasm.c (exports). Target wasm32-wasi "reactor": no main(); the JS loader supplies the
# few WASI calls libc needs (clock, stdout/stderr). Regenerates the struct layout table first.
set -e
cd "$(dirname "$0")"
PY=${BT_PYTHON:-python3}
"$PY" ../tools/gen_wasm_layout.py
SUN=third_party/sundials-7.9.0
FLAGS="-std=c99 -O2 -ffp-contract=off -fno-fast-math -D_POSIX_C_SOURCE=200112L"
SUN_SRC=$(sed "s#^#$SUN/#" $SUN/SOURCES.txt)
SUN_INC="-I$SUN/include -I$SUN/src -I$SUN/src/sundials"
OUT=../web/engine/bt_core.wasm
"$PY" -m ziglang cc -target wasm32-wasi -mexec-model=reactor $FLAGS -Wall -Wextra -o $OUT.tmp \
    bt_core.c bt_case.c bt_jac.c bt_post.c bt_wasm.c $SUN_INC bt_solve.c -w $SUN_SRC -Wl,--strip-all
mv -f $OUT.tmp $OUT
echo "built web/engine/bt_core.wasm ($(wc -c < $OUT) bytes)"
