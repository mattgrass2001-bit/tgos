#!/usr/bin/bash
# The audit's case (e), second try (VIRTUAL, dev's head cb3eb86, tgos-dev from cb3-ready). The first try (cb3-audit.sh) showed that the
# protected start with the ostree object behind /usr/lib/systemd/systemd moved aside stops at systemd's fallback shell on the console
# ("Failed to execute /sbin/init", then "sh-5.3#"), and does not restart: no start answered, so the object was not put back. Here:
#   1. a General start (next_entry=tgos-general-0); /boot's device noted; the object moved aside (in a mount namespace with /sysroot
#      writable), then a reboot into the default (protected) entry
#   2. at the fallback shell on the serial console (sx.py): who it is, PID 1's sets, the command line, the PCR 11 log's last records,
#      kernel.panic; then /boot mounted, next_entry=tgos-general-0 set, and a restart (sysrq b)
#   3. the General start: the object put back; then a protected start: pinned again?
export HOME=/root; set +e; set -u
SHA=cb3eb86bd1486941a28932ae2764c8dabb6aca62; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run
CX=$RUN/e231-collect10.sh; BT=$RUN/cb3-boot.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/audit; VM=tgos-dev
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
boot() { vssh 'sudo bash -s' <$BT >$EV/$1-boot.txt 2>&1; }
obj() { vssh "c=\$(sudo ostree admin status | sed -n 's/^\* [^ ]* \([0-9a-f]\{64\}\)\.[0-9]*.*/\1/p' | head -1); s=\$(sudo ostree ls -C \$c '$1' | awk '{print \$5}'); echo /sysroot/ostree/repo/objects/\${s:0:2}/\${s:2}.file"; }
move() { vssh "sudo unshare -m sh -c 'mount -o remount,rw /sysroot && mv \"$1\" \"$2\" && sync' && ls -l \"$2\" && echo moved" 2>&1; }
SX() { python3 -I $RUN/sx.py "$(vm_dir $VM)/run/serial.sock" "$@"; }

step "(e2) 1. a General start; the object behind /usr/lib/systemd/systemd moved aside"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert cb3-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
restart e2-general tgos-general-0 || exit 1
grep -qx 'tgos.mode=general' <(vssh 'tr " " "\n" </proc/cmdline') || { echo "!! e2: not the General entry"; exit 1; }
BOOTDEV=$(vssh 'findmnt -no SOURCE /boot'); echo "/boot: $BOOTDEV" | tee $EV/e2-move.txt
O=$(obj /usr/lib/systemd/systemd); echo "the object: $O" | tee -a $EV/e2-move.txt
[[ $O == /sysroot/ostree/repo/objects/??/*.file && $BOOTDEV == /dev/* ]] || { echo "!! e2: no object or no /boot device"; exit 1; }
move "$O" /sysroot/ostree/lab-e-systemd.file | tee -a $EV/e2-move.txt; grep -q moved $EV/e2-move.txt || { echo "!! e2: the move failed"; exit 1; }

step "(e2) 2. the protected start; systemd's fallback shell on the serial console"
m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
for _ in $(seq 600); do console_since $m | sed -n '/BdsDxe: starting/,$p' | grep -aqE "sh-[0-9.]+# *$|reboot: Restarting system" && break; sleep 0.5; done   # after the new start's firmware only
console_since $m >$EV/e2-protected-console.txt; tail -5 $EV/e2-protected-console.txt | cut -c1-160
if ! tail -3 $EV/e2-protected-console.txt | grep -aqE "sh-[0-9.]+#"; then echo "!! e2: no shell on the console (see e2-protected-console.txt)"; exit 1; fi
SX send:'\r' sleep:1 mark \
  send:'echo LAB-SHELL; id; echo "pid $$"; cat /proc/1/comm; grep -E "^Cap(Inh|Prm|Eff|Bnd)" /proc/1/status; cat /proc/cmdline; echo "panic $(cat /proc/sys/kernel/panic)"; ls -l /run/tgos-panic-restart; grep -ao "tgos-deployment:[a-z0-9:-]*" /run/log/systemd/tpm2-measure.log; grep -aoE "enter-initrd|leave-initrd" /run/log/systemd/tpm2-measure.log\r' sleep:4 \
  send:"mount $BOOTDEV /boot && grub2-editenv /boot/grub2/grubenv set next_entry=tgos-general-0 && grub2-editenv /boot/grub2/grubenv list; sync; echo LAB-DONE\r" sleep:5 >$EV/e2-shell.txt 2>&1
cut -c1-200 $EV/e2-shell.txt | tail -30
grep -aq "next_entry=tgos-general-0" $EV/e2-shell.txt || { echo "!! e2: next_entry not set from the shell"; exit 1; }
m=$(mark); SX send:'echo b > /proc/sysrq-trigger\r' sleep:2 >>$EV/e2-shell.txt 2>&1

step "(e2) 3. the General start: the object put back; then a protected start"
if n=$(new_boot none 600); then echo "e2: a start answered: $n"; else echo "!! e2: no start after the shell's restart"; exit 1; fi
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; console_since $m >$EV/e2-general-again-console.txt
grep -qx 'tgos.mode=general' <(vssh 'tr " " "\n" </proc/cmdline') || echo "!! e2: the start after the shell is not the General entry"
move /sysroot/ostree/lab-e-systemd.file "$O" | tee $EV/e2-restore.txt
restart e2-protected-again || exit 1; boot e2-protected-again; collect e2-protected-again
grep -q 'tgos-deployment:composefs-verity:' $EV/e2-protected-again.txt && grep -q 'verity=require' $EV/e2-protected-again.txt && echo "e2: pinned again" || echo "!! e2: not pinned again"
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### cb3-e2 done $(date -u +%T)"
