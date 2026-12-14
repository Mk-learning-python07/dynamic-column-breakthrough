#!/usr/bin/env bash
# Cross-compile core/bt_core.dll (Windows x64) from Linux/macOS with zig (pip install ziglang). No compiler needed on
# Windows. Includes the bundled SUNDIALS 7.9.0 subset (BSD-3); SUNDIALS uses Windows timers there (see sundials_config.h).
set -e
cd "$(dirname "$0")"
SUN=third_party/sundials-7.9.0
FLAGS="-std=c99 -O2 -ffp-contract=off -fno-fast-math"
SUN_SRC=$(sed "s#^#$SUN/#" $SUN/SOURCES.txt)
SUN_INC="-I$SUN/include -I$SUN/src -I$SUN/src/sundials"
"${BT_PYTHON:-python3}" -m ziglang cc -target x86_64-windows-gnu $FLAGS -Wall -Wextra -shared -o bt_core.dll.tmp \
    bt_core.c bt_case.c bt_jac.c bt_post.c $SUN_INC bt_solve.c -w $SUN_SRC
mv -f bt_core.dll.tmp bt_core.dll
rm -f bt_core.lib bt_core.pdb bt_core.dll.pdb
echo "built core/bt_core.dll"
