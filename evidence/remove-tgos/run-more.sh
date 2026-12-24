#!/bin/sh
cd "$(dirname "$0")"
SB="--sb --tpm"
T="./venv/bin/python3 -u drive.py"
r() { n=$1; shift; if "$T" 2>/dev/null; then :; fi; }
run() { name=$1; shift; if ./venv/bin/python3 -u drive.py "$name" "$@" >/dev/null 2>"logs/$name.err"; then echo "$name: ok"; else echo "$name: not all seen"; fi; }
mkdir -p logs
run q2-winfb-no-entries winfb none $SB 'expect:STAND-IN-END|TGOS-BOOT-PARTITION-FOUND|grub>@200' 'wait:10' 'snap:start' &
run q2-copyback-no-entries copyback none $SB 'wait:100' 'snap:after-100s' 'wait:60' 'snap:after-160s' &
run q3-copyback-windows-entry-first copyback windows-first $SB 'expect:STAND-IN-END|TGOS-BOOT-PARTITION-FOUND|grub>@200' 'wait:5' 'snap:start' &
wait
run g1-no-grubcfg nocfg tgos-first $SB 'wait:100' 'snap:after-100s' &
run g2-damaged-boot-fs badfs tgos-first $SB 'wait:100' 'snap:after-100s' &
run g3-no-esp-grubcfg noespcfg tgos-first $SB 'wait:100' 'snap:after-100s' &
wait
run g4-empty-grubcfg emptycfg tgos-first $SB 'wait:100' 'snap:after-100s' &
run g6-no-boot-entries noentries tgos-first $SB 'wait:100' 'snap:after-100s' &
run g7-kernel-gone nokernel tgos-first $SB 'wait:100' 'snap:after-100s' 'wait:30' 'snap:after-130s' &
wait
echo ALL-DONE
