#!/usr/bin/bash
# The audit's cases (b) to (e) for E-262/E-264/KI-152 (#178) and the E-265 case (#180), VIRTUAL, on dev's head cb3eb86, tgos-dev from
# the snapshot cb3-ready (cb3-base.sh; the lab probe records each start's early facts: every process's capability sets before
# greenboot's check, kernel.panic and the panic note before and after it). CASES picks them: b c d e p1 p3 (p2 and p4 are recorded in b
# and d by the probe; E-273's step 3 recorded p2's failing check).
#   b  a protected start with a scratch disk on an AHCI controller: tgos-rawio-lock (CapBnd before and after, the re-exec), plymouth
#      (screenshots, plymouthd's sets), K-11's word, tgos-initrd-smart (the disks it found, its time, /run/tgos-initrd-smart),
#      tgos status's disk part
#   c  tgos-protected-hardening masked in /etc, then a protected start: PID 1's CapBnd, PM-2, the word; unmasked afterwards
#   d  a General start: RAWIO in PID 1's CapBnd; tgos-rawio-lock and tgos-initrd-smart not run (their conditions)
#   e  from that General start the ostree object behind /usr/lib/systemd/systemd moved aside, then a protected start: the word
#      unpinned:init, then what the console shows; the object put back from the next start that answers (or offline), then a
#      protected start: pinned again
#   p1 from a start, the object behind libsystemd-shared moved aside, then a General start: the panic, the restart after 30 s, the
#      count, the previous version after four starts; the object put back afterwards
#   p3 panic=5 on the command line for one start (rpm-ostree kargs): kernel.panic stays 5, no note
export HOME=/root; set +e; set -u
SHA=cb3eb86bd1486941a28932ae2764c8dabb6aca62; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run
CX=$RUN/e231-collect10.sh; BT=$RUN/cb3-boot.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/audit; VM=tgos-dev; CASES=${CASES:-b c d e p1 p3}
AHCI="-device ich9-ahci,id=ahci -drive if=none,id=lab-sata0,file=/srv/tgos-lab/images/ahci-scratch-1g.qcow2,format=qcow2 -device ide-hd,bus=ahci.0,drive=lab-sata0"
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
boot() { vssh 'sudo bash -s' <$BT >$EV/$1-boot.txt 2>&1; }
fresh() {  # LABEL [EXTRA]: the VM from cb3-ready, started protected; screenshots 3, 6 and 9 s after the kernel starts
  lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert cb3-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || return 1
  local m; m=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on ${2:+--extra "$2"} 2>&1 | tail -1
  for _ in $(seq 240); do console_since $m | grep -q "Linux version" && break; sleep 0.25; done
  for s in 3 6 9; do sleep 3; shot $EV/$1-screen-${s}s.png; done
  new_boot none 600 >/dev/null || { echo "!! $1: no ssh"; return 1; }
  vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; console_since $m >$EV/$1-console.txt; }
# obj PATH: the ostree object behind PATH in the booted deployment (as root in the VM); prints its path
obj() { vssh "c=\$(sudo ostree admin status | sed -n 's/^\* [^ ]* \([0-9a-f]\{64\}\)\.[0-9]*.*/\1/p' | head -1); s=\$(sudo ostree ls -C \$c '$1' | awk '{print \$5}'); echo /sysroot/ostree/repo/objects/\${s:0:2}/\${s:2}.file"; }
move() {  # FROM TO: mv as root with /sysroot writable in a mount namespace of its own
  vssh "sudo unshare -m sh -c 'mount -o remount,rw /sysroot && mv \"$1\" \"$2\" && sync' && ls -l \"$2\" && echo moved" 2>&1; }

if [[ " $CASES " == *" b "* ]]; then
step "(b) a protected start with a scratch disk on an AHCI controller (ich9-ahci, ide-hd)"
fresh b "$AHCI" || exit 1; boot b; early b; collect b
grep -E "^## (entry|PID 1|processes with|kernel.panic)|tgos-rawio-lock|tgos-initrd-smart|Reexecuting|^K-11|disks:|source" $EV/b-boot.txt | cut -c1-220
fi

if [[ " $CASES " == *" c "* ]]; then
step "(c) tgos-protected-hardening masked in /etc, then a protected start"
fresh c-S1 || exit 1
vssh 'sudo systemctl mask tgos-protected-hardening.service; systemctl is-enabled tgos-protected-hardening.service' 2>&1 | tee $EV/c-mask.txt
restart c-masked || exit 1; boot c-masked; early c-masked; collect c-masked
vssh 'systemctl is-enabled tgos-protected-hardening.service; systemctl show -p ActiveState,LoadState tgos-protected-hardening.service' >>$EV/c-masked-boot.txt 2>&1
vssh 'sudo systemctl unmask tgos-protected-hardening.service; systemctl is-enabled tgos-protected-hardening.service' 2>&1 | tee -a $EV/c-mask.txt
grep -E "^## PID 1|^PM-2|^K-11|tgos-deployment:" $EV/c-masked-boot.txt $EV/c-masked.txt | cut -c1-220
fi

if [[ " $CASES " == *" d "* || " $CASES " == *" e "* ]]; then
step "(d) a General start"
fresh d-S1 || exit 1
restart d-general tgos-general-0 || exit 1; boot d-general; early d-general; collect d-general
grep -qx 'tgos.mode=general' <(vssh 'tr " " "\n" </proc/cmdline') || echo "!! d: not the General entry"
grep -E "^## (entry|PID 1)|skipped|Condition check|^K-11" $EV/d-general-boot.txt | cut -c1-220
fi

if [[ " $CASES " == *" e "* ]]; then
step "(e) from the General start: the object behind /usr/lib/systemd/systemd moved aside; then a protected start"
O=$(obj /usr/lib/systemd/systemd); echo "the object: $O" | tee $EV/e-move.txt
[[ $O == /sysroot/ostree/repo/objects/??/*.file ]] || { echo "!! e: no object found"; exit 1; }
NEWC=$(vssh 'rpm-ostree status --json | python3 -I -c "import json,sys; print([d for d in json.load(sys.stdin)[\"deployments\"] if d.get(\"booted\")][0][\"checksum\"])"'); echo "the new deployment: $NEWC" | tee -a $EV/e-move.txt
move "$O" /sysroot/ostree/lab-e-systemd.file | tee -a $EV/e-move.txt; grep -q moved $EV/e-move.txt || { echo "!! e: the move failed"; exit 1; }
b0=$(bootid); m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
if n=$(new_boot "$b0" 900); then echo "e: a start answered after the protected one(s): $n" | tee $EV/e-after.txt; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  starts_after $m >$EV/e-starts.txt; console_since $m >$EV/e-console.txt; boot e-answered
  move /sysroot/ostree/lab-e-systemd.file "$O" | tee -a $EV/e-restore.txt
  # the next start must be the new deployment: when rpm-ostree's first (default) deployment is another one, roll back to it
  vssh "d=\$(rpm-ostree status --json | python3 -I -c 'import json,sys; print(json.load(sys.stdin)[\"deployments\"][0][\"checksum\"])'); echo \"default: \$d; the new one: $NEWC\"; [ \"\$d\" = '$NEWC' ] || sudo rpm-ostree rollback 2>&1 | tail -2" 2>&1 | tee -a $EV/e-restore.txt
else echo "!! e: no start answered within 15 minutes; the VM is stopped and the case ends here (the snapshot cb3-ready is untouched)" | tee $EV/e-after.txt
  starts_after $m >$EV/e-starts.txt; console_since $m >$EV/e-console.txt; shot $EV/e-screen.png; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1; exit 1; fi
grep -aE "tgos-deployment:unpinned|Failed to execute|emergency|Restarting|Kernel panic" $EV/e-console.txt | head -10 | cut -c1-200
restart e-protected-again || exit 1; boot e-protected-again; collect e-protected-again
grep -q 'tgos-deployment:composefs-verity:' $EV/e-protected-again.txt && echo "e: pinned again" || echo "!! e: not pinned again"
fi

if [[ " $CASES " == *" p1 "* ]]; then
step "(p1) the object behind libsystemd-shared moved aside, then a General start"
fresh p1-S1 || exit 1
LIB=$(vssh 'ls /usr/lib64/systemd/libsystemd-shared-*.so | head -1'); O=$(obj "$LIB"); echo "$LIB: $O" | tee $EV/p1-move.txt
[[ $O == /sysroot/ostree/repo/objects/??/*.file ]] || { echo "!! p1: no object found"; exit 1; }
NEWP=$(vssh 'tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"')
move "$O" /sysroot/ostree/lab-p1-libsystemd-shared.file | tee -a $EV/p1-move.txt; grep -q moved $EV/p1-move.txt || { echo "!! p1: the move failed"; exit 1; }
vssh 'sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=tgos-general-0; sudo mount -o remount,ro /boot' >/dev/null 2>&1
b0=$(bootid); m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
( kp=0; lv=0; t0=$SECONDS; while (( SECONDS - t0 < 1500 )); do c=$(console_since $m)   # the lab host's clock at each panic and kernel start
    k=$(grep -ac "Kernel panic" <<<"$c"); l=$(grep -ac "Linux version" <<<"$c")
    (( k > kp )) && { echo "$(date -u +%T.%3N) Kernel panic #$k"; kp=$k; }; (( l > lv )) && { echo "$(date -u +%T.%3N) Linux version #$l"; lv=$l; }
    sleep 1; done ) >$EV/p1-times.txt 2>&1 & tp=$!
if n=$(new_boot "$b0" 1500); then kill $tp 2>/dev/null; echo "p1: a start answered: $n" | tee $EV/p1-after.txt; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  starts_after $m >$EV/p1-starts.txt; console_since $m >$EV/p1-console.txt; boot p1-answered
  vssh 'sudo bash -s' <$RUN/cb3-state.sh >$EV/p1-answered-state.txt 2>&1
  move /sysroot/ostree/lab-p1-libsystemd-shared.file "$O" | tee $EV/p1-restore.txt
else kill $tp 2>/dev/null; echo "!! p1: no start answered within 25 minutes" | tee $EV/p1-after.txt; starts_after $m >$EV/p1-starts.txt; console_since $m >$EV/p1-console.txt; shot $EV/p1-screen.png; fi
grep -aE "Kernel panic|Rebooting in|Restarting|Linux version|Attempted to kill init" $EV/p1-console.txt | head -16 | cut -c1-200
fi

if [[ " $CASES " == *" p3 "* ]]; then
step "(p3) panic=5 on the command line for one start (rpm-ostree kargs)"
fresh p3-S1 || exit 1
vssh 'sudo rpm-ostree kargs --append=panic=5 2>&1 | tail -3' 2>&1 | tee $EV/p3-kargs.txt
restart p3-panic5 || exit 1; boot p3-panic5; early p3-panic5
vssh 'sudo journalctl -b -o short-monotonic --no-pager | grep -E "tgos-panic-restart" | head -5; systemctl show -p ConditionResult,ActiveState tgos-panic-restart-end.service' >>$EV/p3-panic5-boot.txt 2>&1
grep -E "^## (entry|kernel.panic)|tgos-panic-restart" $EV/p3-panic5-boot.txt | cut -c1-200
fi
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### cb3-audit done $(date -u +%T)"
