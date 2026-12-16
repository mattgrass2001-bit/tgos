#!/usr/bin/env bash
# The core dump test of E-117 (KI-77 a), as run on the development PC on 2026-12-16: vkcube as in E-128 (immediate present,
# MangoHud's limiter at 240 fps, the default 8 GB cap), and in each run a program of 3 GiB that crashes 12 s after vkcube starts.
# Variants: none (no crash), full (the whole core, as TGOS 0.1.7 to 0.1.8 dump it), cut (the process's core limit at 2 GiB, as
# D-052's file on dev would cut it). 5 rounds, alternating. About 11 minutes; five cores of about 0.6 GiB and five of about 0.4 GiB
# land in /var/lib/systemd/coredump.
# WARNING: systemd-coredump keeps at most 4 GiB of cores and deletes the oldest first (systemd 262, coredump-vacuum.c). These ten
# cores are more than that, so they push out every older core on the PC, also the owner's: that happened in the run of E-117,
# when this check did not exist yet (it was added afterwards). The script refuses to start while the store holds any core,
# unless ALLOW_EVICT=yes. usage: run-crash-test.sh OUTDIR BENCHDIR
set -u
STORE=/var/lib/systemd/coredump
if [ -n "$(ls -A "$STORE" 2>/dev/null)" ] && [ "${ALLOW_EVICT:-no}" != yes ]; then
    echo "refusing: $STORE holds cores that this test would push out (systemd-coredump keeps at most 4 GiB). Set ALLOW_EVICT=yes to go on." >&2
    exit 3
fi
OUT=${1:?output directory}; BENCH=${2:?bench directory}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT" && cd "$OUT" || exit 2
date -u +%FT%TZ > started.txt
python3 "$BENCH/gameperf.py" run --name crash-vkcube \
    --scene "vkcube 1280x720, immediate present, MangoHud limiter 240 fps, no monitor; a 3 GiB program crashes 12 s after start" \
    --runs 5 --seconds 30 --warmup 5 --launch-timeout 30 --fps-limit 240 \
    --setting monitor=none-connected --setting window=1280x720 --env CRASH_AFTER=12 --env CRASH_GIB=3 \
    --variant none:CRASH=none --variant full:CRASH=unlimited --variant cut:CRASH=2147483648 \
    -- "$HERE/vkcube-with-crash.sh" vkcube --gpu_number 0 --wsi wayland --width 1280 --height 720 --present_mode 0
echo "exit $?"
date -u +%FT%TZ > ended.txt
