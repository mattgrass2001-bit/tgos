#!/usr/bin/bash
# Case F, E-372 (PR 210; VIRTUAL): the audit's case (e) again. tgos-dev from SNAP (the build SHA first, 0.1.8 second, migrated, pinned).
#   F1. a General start; the ostree object behind /usr/lib/systemd/systemd moved aside (as in (e))
#   F2. a restart into the protected (default) entry: every start on the serial console (the lab host's clock at each kernel line of
#       tgos-measure-deployment, each "reboot: Restarting system", "Forcibly rebooting", a "sh-5.3#" prompt); a screenshot of the VM's
#       screen when the measurement's line appears; until the previous version (0.1.8, which shares the object and has no E-372)
#       ends at its shell prompt, or 20 minutes
#   F3. the object put back by the snapshot; a protected start: pinned again?
export HOME=/root; set +e; set -u
/srv/tgos-lab/run/caseJ.sh   # step J (KI-228, PR 225) on the first protected start of this build, before F; it skips itself without PR 225
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}
CX=$RUN/e231-collect10.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/caseF
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
obj() { vssh "c=\$(sudo ostree admin status | sed -n 's/^\* [^ ]* \([0-9a-f]\{64\}\)\.[0-9]*.*/\1/p' | head -1); s=\$(sudo ostree ls -C \$c '$1' | awk '{print \$5}'); echo /sysroot/ostree/repo/objects/\${s:0:2}/\${s:2}.file"; }
step "F1. a General start; the object behind /usr/lib/systemd/systemd moved aside"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
o=$(vssh 'grep -c "then restarting" /usr/lib/dracut/modules.d/99tgos-pin/tgos-measure-deployment.sh' | tail -1); echo "E-372 lines in the module: $o" | tee $EV/F1.txt
[[ ${o:-0} -ge 1 ]] || { echo "!! F1: no E-372 in this image"; exit 1; }
restart F1-general tgos-general-0 || exit 1; grep -qx 'tgos.mode=general' <(vssh 'tr " " "\n" </proc/cmdline') || { echo "!! F1: not General"; exit 1; }
vssh 'sudo grub2-editenv list' | tee -a $EV/F1.txt
O=$(obj /usr/lib/systemd/systemd); echo "the object: $O" | tee -a $EV/F1.txt; [[ $O == /sysroot/ostree/repo/objects/??/*.file ]] || { echo "!! F1: no object"; exit 1; }
vssh "sudo unshare -m sh -c 'mount -o remount,rw /sysroot && mv \"$O\" /sysroot/ostree/lab-f-systemd.file && sync' && echo moved" 2>&1 | tee -a $EV/F1.txt; grep -q moved $EV/F1.txt || exit 1
step "F2. the restart into the protected entry; every start on the serial console"
m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1; t=$SECONDS; shotn=0
( lv=0; rs=0; ms=0; sh=0; while (( SECONDS - t < 1200 )); do c=$(console_since $m | sed -n '/BdsDxe: starting/,$p')
    l=$(grep -ac "BdsDxe: starting" <<<"$c"); r=$(grep -ac "reboot: Restarting system" <<<"$c"); n=$(grep -ac "does not open; measuring" <<<"$c"); s=$(grep -acE "sh-[0-9.]+# *$" <<<"$c")
    (( l > lv )) && { echo "$(date -u +%T.%3N) firmware start #$l"; lv=$l; }; (( n > ms )) && { echo "$(date -u +%T.%3N) the measurement's line #$n"; ms=$n; }
    (( r > rs )) && { echo "$(date -u +%T.%3N) restart #$r"; rs=$r; }; (( s > sh )) && { echo "$(date -u +%T.%3N) a shell prompt"; sh=$s; break; }
    sleep 0.5; done ) >$EV/F2-times.txt 2>&1 &
tp=$!
while kill -0 $tp 2>/dev/null; do
  if (( shotn < 2 )) && (( $(grep -c "the measurement's line" $EV/F2-times.txt) > shotn )); then shotn=$((shotn+1)); shot $EV/F2-screen-$shotn.png >/dev/null; fi; sleep 0.5; done
console_since $m >$EV/F2-console.txt; cat $EV/F2-times.txt
grep -aE "tgos-measure-deployment|Forcibly rebooting|reboot: Restarting system|Failed to execute|sh-[0-9.]+#|GRUB|Booting|ostree:|Linux version|Command line|BOOT_IMAGE|ostree=|BdsDxe: starting" $EV/F2-console.txt | cut -c1-220 >$EV/F2-lines.txt; cat $EV/F2-lines.txt | tail -60
lab/vm-stop.sh "$VM" --force 2>&1 | tail -1
# grubenv and the boot entries as the starts left them: read offline from a raw copy of the stopped VM's disk, its /boot read-only
W=/srv/tgos-lab/work/caseF-tmp; mkdir -p $W/mnt; qemu-img convert -U -O raw "$(vm_dir $VM)/disk.qcow2" $W/disk.raw
read -r st sz < <(sfdisk -J $W/disk.raw | python3 -I -c 'import json,sys; ps=json.load(sys.stdin)["partitiontable"]["partitions"]; p=[x for x in ps if x["node"].endswith("3")][0]; print(p["start"]*512, p["size"]*512)')
LOOP=$(losetup -r --find --show --offset $st --sizelimit $sz $W/disk.raw) && mount -o ro $LOOP $W/mnt && { echo "## grubenv"; cat $W/mnt/grub2/grubenv | tr -d '#'; echo "## entries"; grep -h "^title" $W/mnt/loader/entries/*.conf; } 2>&1 | tee $EV/F2-grubenv-offline.txt
umount $W/mnt 2>/dev/null; [[ -n ${LOOP:-} ]] && losetup -d $LOOP; rm -rf $W
step "F3. the object back (the snapshot); a protected start: pinned again?"
lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1; lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; collect F3-protected
grep -q 'tgos-deployment:composefs-verity:' $EV/F3-protected.txt && grep -q 'verity=require' $EV/F3-protected.txt && echo "F3: pinned again" | tee -a $EV/F3-protected.txt || echo "!! F3: not pinned again"
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseF done $(date -u +%T)"
