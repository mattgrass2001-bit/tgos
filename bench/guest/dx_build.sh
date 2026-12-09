#!/usr/bin/env bash
# Build the Direct3D functional tests with mingw-w64 (Fedora: mingw64-gcc, mingw64-headers, mingw64-crt).
# usage: dx_build.sh SRC_DIR OUT_DIR      -> OUT_DIR/{d3d9_tri,d3d10_tri,d3d11_tri,d3d12_tri,xproc_mem}.exe
set -euo pipefail
SRC="${1:?src dir}"; OUT="${2:?out dir}"
CC="${MINGW_CC:-x86_64-w64-mingw32-gcc}"
command -v "$CC" >/dev/null || { echo "missing $CC (install mingw64-gcc mingw64-headers mingw64-crt)" >&2; exit 2; }
mkdir -p "$OUT"
CFLAGS=(-O2 -Wall -Wno-unused-variable -Wno-missing-braces -std=gnu11 -I"$SRC")
declare -A LIBS=(
  [d3d9_tri]="-ld3d9 -lgdi32 -luser32"
  [d3d10_tri]="-ld3d10 -ldxgi -lgdi32 -luser32"
  [d3d11_tri]="-ld3d11 -ldxgi -lgdi32 -luser32"
  [d3d12_tri]="-ld3d12 -ldxgi -lgdi32 -luser32"
  [xproc_mem]="-luser32"
)
"$CC" --version | head -1
rc=0
for t in d3d9_tri d3d10_tri d3d11_tri d3d12_tri xproc_mem; do
  # shellcheck disable=SC2086
  if "$CC" "${CFLAGS[@]}" -o "$OUT/$t.exe" "$SRC/$t.c" ${LIBS[$t]} 2>"$OUT/$t.build.log"; then
    echo "built $t.exe ($(stat -c %s "$OUT/$t.exe") bytes, sha256 $(sha256sum "$OUT/$t.exe" | cut -c1-16))"
  else
    echo "FAILED $t (see $OUT/$t.build.log)"; sed 's/^/  /' "$OUT/$t.build.log" | head -20; rc=1
  fi
done
exit $rc
