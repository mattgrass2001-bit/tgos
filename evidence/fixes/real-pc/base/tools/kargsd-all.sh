#!/usr/bin/env bash
# Runs every flow of kargsd-harness.sh, one container after the other, then judges the lines: kargsd-all.sh REPO KARGS.D-FOLDER-OF-THE-NEW-IMAGE OUT
# Two ways to install (iso: Anaconda's line starts with "rhgb quiet"; disk: the line of the qcow2 image has neither word), the update from 0.1.7, a later version without the file, and
# the ways from and to Bazzite. Every image has the bootc of TGOS 0.1.7, the program that does the first update.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=${1:?}; KD=${2:?}; OUT=${3:?}
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: containers of localhost/tgos:0.1.7 ($(podman image inspect localhost/tgos:0.1.7 --format '{{.Id}}' | cut -c1-12)); Bazzite's file: $(grep '^kargs' "$KD/10-bazzite-plymouth.toml")" >"$OUT"
while read -r flow line; do
  podman run --rm -i --network=none --memory=300m --cap-add=SYS_ADMIN --tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp -v "$KD/10-bazzite-plymouth.toml:/x/plymouth.toml:ro" \
    localhost/tgos:0.1.7 bash -s "$flow" "$line" <"$HERE/kargsd-harness.sh" 2>&1 | grep -v '^Bootloader updated' >>"$OUT"
done <<'FLOWS'
A,K,L iso
A,K,L disk
A,R,L iso
A,R,L disk
B,>K iso
B,>R iso
B,>K disk
B,>R disk
K,>B iso
R,>B iso
R,>B disk
FLOWS
python3 -B "$HERE/kargsd-judge.py" "$REPO" "$OUT"
