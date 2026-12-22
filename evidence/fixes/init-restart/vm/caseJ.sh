#!/usr/bin/bash
# Step J, KI-228 (PR 225; VIRTUAL): the first protected start of the build from SNAP: cardwired without restarts, tracefs mounted, debugfs
# and configfs not, the drop-in for sys-kernel-tracing.mount, CAP_SYS_RAWIO out of PID 1's bounding set, PM-2. Skipped when the image
# has no drop-in for sys-kernel-tracing.mount in /usr/lib (PR 225 not in the build).
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}
EV=/srv/tgos-lab/work/dev-$S7-evidence/caseJ
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
mkdir -p $EV
d=$(podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos:pin-$S7 -c 'ls /usr/lib/systemd/system/sys-kernel-tracing.mount.d/ 2>/dev/null')
[[ -n $d ]] || { echo "step J: the build has no drop-in for sys-kernel-tracing.mount (PR 225 not in it): skipped" | tee $EV/J.txt; exit 0; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
step "J. KI-228: the first protected start of the build (the drop-in: $d)"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
sleep 30   # cardwired's restarts came every few seconds (KI-228): give them time to show
vssh 'sudo bash -s' >$EV/J.txt 2>&1 <<'EOS'
echo "# boot $(tr -d - </proc/sys/kernel/random/boot_id), uptime $(cut -d' ' -f1 /proc/uptime), $(tr ' ' '\n' </proc/cmdline | grep '^tgos.mode=')"
echo "## NRestarts cardwired: $(systemctl show -P NRestarts cardwired)"
echo "## 'tracefs not found' in cardwired's journal: $(journalctl -b -u cardwired --no-pager | grep -c 'tracefs not found')"
echo "## findmnt /sys/kernel/tracing"; findmnt /sys/kernel/tracing; echo "rc=$?"
echo "## findmnt /sys/kernel/debug"; findmnt /sys/kernel/debug; echo "rc=$?"
echo "## findmnt /sys/kernel/config"; findmnt /sys/kernel/config; echo "rc=$?"
echo "## DropInPaths sys-kernel-tracing.mount: $(systemctl show -P DropInPaths sys-kernel-tracing.mount)"
b=$(grep CapBnd /proc/1/status | awk '{print $2}'); echo "## PID 1 CapBnd $b: CAP_SYS_RAWIO (bit 17) $(( (16#$b >> 17) & 1 ))"
echo "## tgos status"; tgos status | grep -E "PM-2|^verdict|verdict:" ; echo "exit ${PIPESTATUS[0]}"
EOS
cat $EV/J.txt | cut -c1-200
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseJ done $(date -u +%T)"
