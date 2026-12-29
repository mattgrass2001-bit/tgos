#!/usr/bin/bash
# What the check at the start of the PC says about the two units while the base's own systemd starts them in the image's own order: start.sh FOLDER (E-924). As root, on a throwaway
# machine that has been up for more than a minute: that is the PC whose passphrase was typed late. FOLDER is an unpacked image with the files of image/files/, src/ in
# /usr/lib/tgos-try/src, and a stand-in for tgos-kernel-guards that ends well. Not real: the login screen (`sleep`; WAIT stands for its `udevadm settle`), and the rest of the start.
set -euo pipefail
R=$1 HERE=$(dirname "$(readlink -f "$0")"); E=${R:?}/etc/systemd/system; inner=$(mktemp)
K=tgos-kernel-guards.service L=tgos-devices-while-locked.service ALL="$K plymouth-quit.service plymouth-quit-wait.service tgos-status.service"
trap 'rm -f "$inner" "$E"/*.d/99-tgos-*.conf "$E/stuck.service"' EXIT
drop() { mkdir -p "$E/$1.d"; printf "$3" >"$E/$1.d/99-tgos-$2.conf"; }
for u in $ALL $L plasmalogin.service; do drop $u alone '[Unit]\nDefaultDependencies=no\nConditionPathExists=\n'; done     # the kernel here knows no USB
drop plasmalogin.service login '[Service]\nExecStart=\nExecStart=/usr/bin/sleep 1000\n'
printf '[Service]\nType=oneshot\nExecStart=/usr/bin/sleep infinity\n[Unit]\nDefaultDependencies=no\n' >"$E/stuck.service"
run() {     # NAME WAIT UNITS SCRIPT [WORD ON THE KERNEL'S COMMAND LINE]
  drop plasmalogin.service wait "[Service]\nExecStartPre=\nExecStartPre=/usr/bin/sleep $2\n"; drop empty.target start "[Unit]\nWants=$3\n"
  cat >"$inner" <<'I'
say() { echo "  $1: the system is $(systemctl is-system-running || true)"; PYTHONPATH=/usr/lib/tgos-try/src python3 -c '
from tgos.status import guards
g = guards.read_linux(); print("\n".join("    " + x for x in guards.text_lines(g)) or "    tgos status: nothing")'; }
first() { while [[ ! -e /run/tgos/status.json ]]; do sleep 0.2; done; python3 -c '
import json; g = json.load(open("/run/tgos/status.json"))["guards"]; print("  the check at the start of the PC (tgos-status.service):")
for u, st in g["units"].items(): print("    systemd:", u, " ".join(f"{k}={v}" for k, v in st.items()))
print("\n".join("    [%s] %s" % (n["level"].upper(), n["text"]) for n in g["notes"]) or "    no note")'; }
I
  echo "$4" >>"$inner"; echo "== $1"; bash "$HERE/../real-systemd/boot.sh" "$R" "$inner" ${5:-}; }
for w in 0 0.5 3; do run "an honest PC; the login screen waits $w s" $w "$ALL display-manager.service $L" 'first; sleep 8; say "8 s later"'; done
run "a PC that starts without the desktop" 0 "$ALL" 'first; sleep 3; say "3 s later"'
run "systemd.mask= on the kernel's command line" 0 "$ALL display-manager.service $L" 'first; systemctl unmask tgos-kernel-guards.service 2>&1 || true; systemctl daemon-reload; say "after systemctl unmask"' systemd.mask=$K
hang() { drop $1 hang "[Service]\nExecStart=\nExecStart=/usr/bin/sleep 1000\n"; }; hang $K; hang $L
run "both programs hang, and another service keeps the start from ending" 0 "$ALL display-manager.service $L stuck.service" 'first; for t in 15 30 45 60 90 120; do while (( SECONDS + 3 < t )); do sleep 1; done; say "about $t s after the start"; done'
