#!/usr/bin/bash
# E-265's case 3 (VIRTUAL, dev's head cb3eb86, tgos-dev from cb3-ready): panic=5 on the command line for one start. The first try used
# `rpm-ostree kargs --append=panic=5`, which had not answered after 300 s. Here the new deployment's boot entry in /boot/loader/entries
# gets " panic=5" at the end of its options line (a lab edit; the snapshot takes it back), then a restart: kernel.panic stays 5, no note
# /run/tgos-panic-restart, tgos-panic-restart's condition line. Also, for case 1: whether 0.1.8 and cb3eb86 share the ostree objects
# behind libsystemd-shared and systemd (a move of one breaks both deployments).
export HOME=/root; set +e; set -u
SHA=cb3eb86bd1486941a28932ae2764c8dabb6aca62; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run
CX=$RUN/e231-collect10.sh; BT=$RUN/cb3-boot.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/audit; VM=tgos-dev
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
step "(p3) panic=5 on the new deployment's boot entry, for one start; and the shared objects"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert cb3-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo bash -s' <<'EOS' 2>&1 | tee $EV/p1-shared-objects.txt
for c in $(ostree admin status | sed -n 's/^.* \([0-9a-f]\{64\}\)\.[0-9]*.*/\1/p'); do
  for f in /usr/lib64/systemd/libsystemd-shared-262.2-1.fc45.so /usr/lib/systemd/systemd; do echo "$c $f: $(ostree ls -C $c $f 2>&1 | awk '{print $5}')"; done; done
EOS
E=$(vssh 'p=$(tr " " "\n" </proc/cmdline | grep "^ostree="); grep -lF "$p" /boot/loader/entries/*.conf | head -1'); echo "the running entry: $E" | tee $EV/p3-entry.txt
[[ $E == /boot/loader/entries/*.conf ]] || { echo "!! p3: no entry found"; exit 1; }
vssh "sudo mount -o remount,rw /boot; sudo sed -i '/^options /s/\$/ panic=5/' $E; grep '^options' $E | grep -o 'panic=5'" 2>&1 | tee -a $EV/p3-entry.txt
grep -qx 'panic=5' <(tail -1 $EV/p3-entry.txt) || { echo "!! p3: the entry was not changed"; exit 1; }
restart p3-panic5 || exit 1; vssh 'sudo bash -s' <$BT >$EV/p3-panic5-boot.txt 2>&1; early p3-panic5
vssh 'tr " " "\n" </proc/cmdline | grep -E "^panic="; echo "kernel.panic: $(cat /proc/sys/kernel/panic)"; ls -l /run/tgos-panic-restart 2>&1; sudo journalctl -b -o short-monotonic --no-pager | grep -E "tgos-panic-restart" | head -6; systemctl show -p ConditionResult,ActiveState tgos-panic-restart-end.service' >$EV/p3-panic5-facts.txt 2>&1; cat $EV/p3-panic5-facts.txt | cut -c1-200
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### cb3-p3 done $(date -u +%T)"
