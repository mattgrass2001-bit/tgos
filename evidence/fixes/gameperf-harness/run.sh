#!/usr/bin/env bash
# Reruns the evidence of E-114 in a cloud container (no GPU). usage: run.sh [all|tests|crosscheck|captures|mutants]
# tests: the unit tests of the harness (13 s). crosscheck: the real MangoHud log against MangoHud's own summary.
# captures: the harness driving real MangoHud and vkcube under Xvfb (needs mangohud vulkan-tools xvfb mesa-vulkan-drivers; 6 min).
# mutants: the planted faults (three shards side by side, about 10 min). Output of each goes to the screen; the committed copies are in this folder.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
what=${1:-all}
if [ "$what" = all ] || [ "$what" = tests ]; then
    (cd "$REPO" && PYTHONPATH=src:bench python3 -m pytest -q -p no:cacheprovider bench/tests/test_gameperf.py)
fi
if [ "$what" = all ] || [ "$what" = crosscheck ]; then python3 "$HERE/crosscheck.py"; fi
if [ "$what" = all ] || [ "$what" = captures ]; then "$HERE/run-captures.sh" "${CAPTURES_OUT:-/tmp/gameperf-captures}"; fi
if [ "$what" = all ] || [ "$what" = mutants ]; then
    d=$(mktemp -d)
    for k in 0 1 2; do python3 "$HERE/mutants.py" --shard "$k/3" > "$d/$k.txt" & done
    wait
    cat "$d"/0.txt "$d"/1.txt "$d"/2.txt | grep -v '^# unchanged' | grep -v '^# [0-9]* killed' | sort -V
    echo "# $(cat "$d"/*.txt | grep -c $'\tkilled\t') killed, $(cat "$d"/*.txt | grep -c SURVIVED) survived, $(cat "$d"/*.txt | grep -c 'NOT APPLIED') not applied, of $(cat "$d"/*.txt | grep -cE $'\t(killed|SURVIVED|NOT APPLIED)')"
    grep -h '^# unchanged' "$d"/*.txt | sort -u
    rm -rf "$d"
fi
