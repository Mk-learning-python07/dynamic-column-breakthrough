#!/usr/bin/env bash
# Build the C core (Linux/macOS shared library): bt_* sources + the bundled SUNDIALS 7.9.0 subset (BSD-3).
# Writes to a temp file and renames it into place, so a process that already loaded the old library is not disturbed.
set -e
cd "$(dirname "$0")"
SUN=third_party/sundials-7.9.0
FLAGS="-std=c99 -D_POSIX_C_SOURCE=200112L -O2 -fPIC -ffp-contract=off -fno-fast-math"
WARN="-Wall -Wextra"
case "$(uname -s)" in
  Darwin) OUT=bt_core.dylib ;;
  *)      OUT=bt_core.so ;;
esac
SUN_SRC=$(sed "s#^#$SUN/#" $SUN/SOURCES.txt)
SUN_INC="-I$SUN/include -I$SUN/src -I$SUN/src/sundials"
${CC:-gcc} $FLAGS $WARN -shared -o "$OUT.tmp" bt_core.c bt_case.c bt_jac.c bt_post.c -x c $SUN_INC bt_solve.c \
    -w $SUN_SRC -lm -Wl,--no-undefined
mv -f "$OUT.tmp" "$OUT"
echo "built core/$OUT"
