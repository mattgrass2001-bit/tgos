#!/usr/bin/env bash
# The harness driving real MangoHud and a real Vulkan program (vkcube, drawn by Mesa's software renderer lavapipe) under
# a virtual X server, in a cloud container: VIRTUAL, SOFTWARE-RENDERED. No GPU, so the frame times say nothing about a
# player's PC; they show that the harness works on a real MangoHud log from start to finish.
# Needs: mangohud vkcube xvfb-run mesa-vulkan-drivers (Ubuntu: apt install mangohud vulkan-tools xvfb mesa-vulkan-drivers).
# usage: run-captures.sh OUTDIR     (about 6 minutes)
set -u
OUT=${1:?output directory}
HERE=$(cd "$(dirname "$0")" && pwd)
BENCH=$(cd "$HERE/../../../bench" && pwd)
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
game=(vkcube --width 1280 --height 720 --present_mode 0)
common=(--runs 5 --seconds 4 --warmup 1 --launch-timeout 40 --memory-max none --out "$OUT" --scene "vkcube 1280x720, immediate present, software renderer")
xv() { xvfb-run -a -s "-screen 0 1280x720x24" "$@"; }

echo "== A/B: llvmpipe with 1 thread against 4 (a variable with a known direction)"
xv python3 "$BENCH/gameperf.py" run --name ab "${common[@]}" --variant A:LP_NUM_THREADS=1 --variant B:LP_NUM_THREADS=4 -- "${game[@]}"
(cd "$OUT" && python3 "$BENCH/gameperf.py" compare ab/A ab/B --vary env:LP_NUM_THREADS \
    --variable "LP_NUM_THREADS 1 (A) against 4 (B)" --write ab/compare-A-B.md; echo "exit $?")

echo "== A/A: the same setup twice (must not show a difference)"
xv python3 "$BENCH/gameperf.py" run --name aa "${common[@]}" --variant A:LP_NUM_THREADS=2 --variant A2:LP_NUM_THREADS=2 -- "${game[@]}"
(cd "$OUT" && python3 "$BENCH/gameperf.py" compare aa/A aa/A2 --write aa/compare-A-A2.md; echo "exit $?")

echo "== cold shader cache against warm"
xv python3 "$BENCH/gameperf.py" run --name stalls "${common[@]}" --env LP_NUM_THREADS=4 --cache cold+warm -- "${game[@]}"
(cd "$OUT" && python3 "$BENCH/gameperf.py" stalls stalls/main-cold stalls/main-warm --write stalls/compare-cold-warm.md; echo "exit $?")
