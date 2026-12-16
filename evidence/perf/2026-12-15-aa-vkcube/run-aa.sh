#!/usr/bin/env bash
# The A/A check of E-128, as it was run on the development PC (TGOS 0.1.7, Radeon RX 9070 XT) on 2026-12-15.
# Two groups of the same configuration, 6 runs each, alternating; vkcube on the first Vulkan device (the Radeon on that
# PC: check `vulkaninfo --summary`), immediate presentation, MangoHud's limiter at 240 fps, the default 8 GB cap.
# usage: run-aa.sh OUTDIR     (about 8 minutes; opens a vkcube window 12 times, so run it when nobody is using the PC)
set -u
OUT=${1:?output directory}
HERE=$(cd "$(dirname "$0")" && pwd)
BENCH=$(cd "$HERE/../../../bench" && pwd)
mkdir -p "$OUT" && cd "$OUT" || exit 2
python3 "$BENCH/gameperf.py" run --name aa-vkcube \
    --scene "vkcube, spinning cube, 1280x720 window, immediate present, MangoHud limiter 240 fps; no monitor connected" \
    --runs 6 --seconds 30 --warmup 5 --launch-timeout 30 --fps-limit 240 \
    --setting monitor=none-connected --setting window=1280x720 \
    --variant A: --variant A2: \
    -- vkcube --gpu_number 0 --wsi wayland --width 1280 --height 720 --present_mode 0
echo "exit $?"
python3 "$BENCH/gameperf.py" compare gameperf-results/aa-vkcube/A gameperf-results/aa-vkcube/A2 \
    --variable "none: A/A, the same configuration twice" --write gameperf-results/aa-vkcube/compare-A-A2.md
echo "exit $?"
