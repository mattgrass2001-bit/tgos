#!/usr/bin/bash
# E-231 step 9 (VIRTUAL): an ISO install of the same pin build. The LAB unattended ISO of localhost/tgos:pin-c4ebea4, built with the
# c4ebea4 checkout's lab/image-iso.sh into a NEW folder (never published, deleted at the end), installed into a NEW lab VM (e231-iso) with
# an empty disk and a fresh software TPM (Secure Boot on). Before its first start the installed disk is read offline and read-only:
# the repository's [ex-integrity], FS_IOC_MEASURE_VERITY on EVERY regular object, the deployment's .ostree.cfs (flag and SHA-256,
# against step 8b's). Then the first start (MokManager confirmed as in lab/image-install-test.sh), tgos-verity-migrate to its end, and a
# protected start after it.
export HOME=/root; set +e; set -u
SRC=/srv/tgos-lab/work/e231c-src; TAG=localhost/tgos:pin-c4ebea4; VM=e231-iso
EV=/srv/tgos-lab/work/e231-evidence/step9; CB=/srv/tgos-lab/run/e231-collect8b.sh; W=/srv/tgos-lab/work/e231-step9-tmp
cd $SRC && source lab/lib.sh && set +e && set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
OUT=$LAB_IMAGES/e231-step9-c4ebea4; SER="$(vm_dir $VM)/logs/serial.log"
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() { local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
collect() { gssh 'sudo bash -s' <"$CB" >$EV/$1.txt 2>&1; echo "--- $1.txt:"; cut -c1-220 $EV/$1.txt; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 100 ]] || { echo "!! less than 100 GB free"; exit 1; }
[[ -e $OUT || -e $W || -d "$(vm_dir $VM)" ]] && { echo "!! $OUT, $W or the VM $VM exists"; exit 1; }
podman image exists $TAG || { echo "!! no $TAG (run step 8b first)"; exit 1; }
mkdir -p $EV $OUT $W
cleanup() { mountpoint -q $W/mnt && umount $W/mnt; lab/vm-stop.sh "$VM" >/dev/null 2>&1; rm -rf $W "$OUT"; echo "cleanup: $W and $OUT removed (the VM $VM is kept)"; }
trap 'echo "STOPPED EARLY"; cleanup' EXIT
cp $LAB_IMAGES/tgos/lab-console-password $OUT/ && chmod 600 $OUT/lab-console-password

step "1. the LAB unattended ISO of $TAG (c4ebea4's lab/image-iso.sh, --out $OUT)"
s=$(date +%s); EVID=$EV/iso-evidence bash lab/image-iso.sh --iso-unattended --image $TAG --out $OUT >$EV/image-iso.log 2>&1; rc=$?
echo "image-iso exit $rc after $(( $(date +%s) - s )) s"; tail -6 $EV/image-iso.log | cut -c1-200; [[ $rc == 0 ]] || exit 1
ISO=$(ls $OUT/*-LAB-unattended.iso | head -1); echo "ISO: $(basename $ISO), $(stat -c %s $ISO) bytes"

step "2. a new VM $VM (empty 64G disk, fresh software TPM), the unattended install (Secure Boot on)"
lab/vm-create.sh "$VM" --size 64G --mem 6144 --cpus 4 2>&1 | tail -2
t0=$SECONDS; lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --cdrom "$ISO" 2>&1 | tail -1
while pgrep -f "process=tgos-$VM" >/dev/null && (( SECONDS - t0 < 3600 )); do sleep 10; done
pgrep -f "process=tgos-$VM" >/dev/null && { echo "!! the installer still runs after 60 minutes"; lab/vm-stop.sh "$VM" --force; exit 1; }
echo "the installer powered the VM off after $(( SECONDS - t0 )) s"
sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' "$SER" | tr -d '\r' | grep -a -E -i 'TGOS:|kickstart|Installation complete|error|Traceback|verity' | tail -15 | cut -c1-200

step "3. the installed disk, offline and read-only, before its first start"
qemu-img convert -O raw "$(vm_dir $VM)/disk.qcow2" $W/disk.raw && echo "raw: $(du -h $W/disk.raw | cut -f1) used"
sfdisk -J $W/disk.raw | tee $EV/partitions.json | python3 -I -c 'import json,sys; [print(p["node"].split("/")[-1], p["start"], p["size"], p.get("type")) for p in json.load(sys.stdin)["partitiontable"]["partitions"]]'
read -r start size < <(sfdisk -J $W/disk.raw | python3 -I -c 'import json,sys; p=max(json.load(sys.stdin)["partitiontable"]["partitions"], key=lambda p: p["size"]); print(p["start"]*512, p["size"]*512)')
echo "root filesystem: $(blkid -p -O $start -o value -s TYPE $W/disk.raw 2>/dev/null)"
mkdir -p $W/mnt && mount -o ro,rescue=nologreplay,loop,offset=$start,sizelimit=$size $W/disk.raw $W/mnt && findmnt -no FSTYPE,OPTIONS $W/mnt
R=$(ls -d $W/mnt/*/ostree 2>/dev/null | head -1); R=${R:-$W/mnt/ostree}; echo "ostree at: ${R#$W/mnt}"
{ echo "## repository config"; cat $R/repo/config; echo "## deployments"; ls $R/deploy/default/deploy/ | grep -v origin
  python3 -I - $R <<'PY'
import fcntl, hashlib, os, stat, struct, sys
R = sys.argv[1]
def m(p):
    try: fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e: return "open:" + e.strerror
    try:
        b = bytearray(struct.pack("<HH", 0, 64) + bytes(64)); fcntl.ioctl(fd, 0xC0046686, b, True); return "fs-verity"
    except OSError as e: return "ENODATA" if e.errno == 61 else f"errno {e.errno}"
    finally: os.close(fd)
print("repo/config:", m(f"{R}/repo/config"))
by = {}; links = 0
for d, _, names in os.walk(f"{R}/repo/objects"):
    for n in names:
        p = os.path.join(d, n); mo = os.lstat(p).st_mode
        if stat.S_ISLNK(mo): links += 1; continue
        if not stat.S_ISREG(mo): continue
        k = os.path.splitext(n)[1]; r = m(p); by.setdefault(k, {}); by[k][r] = by[k].get(r, 0) + 1
print(f"every regular object, by kind: {by}; symlinks: {links}")
for dep in sorted(os.listdir(f"{R}/deploy/default/deploy")):
    if dep.endswith(".0"):
        c = f"{R}/deploy/default/deploy/{dep}/.ostree.cfs"
        print(f"deploy/{dep}/.ostree.cfs: {m(c)}, sha256 {hashlib.sha256(open(c,'rb').read()).hexdigest()}, {os.path.getsize(c)} bytes")
        try: print(open(f"{R}/deploy/default/deploy/{dep}.origin").read().strip())
        except OSError: pass
PY
} 2>&1 | tee $EV/3-installed-disk.txt
umount $W/mnt && rm -f $W/disk.raw && echo "unmounted; raw copy deleted"
a=$(grep -o 'sha256 [0-9a-f]\{64\}' $EV/3-installed-disk.txt | head -1 | cut -d' ' -f2); b=$(sed -n 's/^sha256: //p' /srv/tgos-lab/work/e231-evidence/step8b/3-first-protected.txt | head -1)
echo ".ostree.cfs: step 9 (ISO install) $a, step 8b (update) $b: $([[ -n $a && $a == "$b" ]] && echo same || echo different)" | tee -a $EV/3-installed-disk.txt

step "4. the first start (MokManager confirmed over the serial console)"
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
python3 lab/mokmanager-enroll.py "$VM" --timeout 600 --transcript $EV/4-mokmanager.serial 2>&1 | tail -3
for _ in $(seq 180); do gssh true >/dev/null 2>&1 && break; sleep 5; done
gssh true >/dev/null 2>&1 || { python3 lab/vm-display.py "$VM" shot $EV/4-screen.png 2>&1 | tail -1; tail -c 4000 "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' >$EV/4-console-end.txt; echo "!! 4: no ssh"; exit 1; }
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
collect 4-first-start
grep -qx 'tgos.mode=protected' $EV/4-first-start.txt || echo "!! 4: the first start is not the protected entry"
st=$(gssh 'systemctl show -p ActiveState --value tgos-verity-migrate.service' 2>/dev/null)
if [[ $st == active || $st == activating ]]; then
  step "4b. a protected start while the migration runs (the unit is '$st')"
  gssh 't=$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"); lsattr $(readlink -f /sysroot$t)/.ostree.cfs; sudo journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | tail -10' 2>&1 | tee $EV/4b-before-the-restart.txt
  b0=$(bootid); [[ -n $b0 ]] || { echo "!! 4b: no boot id before the restart"; exit 1; }
  m=$(stat -c %s "$SER"); gssh 'sudo systemctl reboot' >/dev/null 2>&1
  if wait_new_boot "$b0" 120; then gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; collect 4b-protected-during-migration
    gssh 'echo "## the interrupted run (the start before)"; sudo journalctl -b -1 -o short-monotonic --no-pager -u tgos-verity-migrate | tail -10; echo "## TRIED:"; sudo cat /var/lib/tgos/verity-migrate-tried 2>&1' 2>&1 | tee -a $EV/4b-protected-during-migration.txt
  else tail -c +$((m+1)) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' >$EV/4b-console.txt; python3 lab/vm-display.py "$VM" shot $EV/4b-screen.png 2>&1 | tail -1; echo "!! 4b: no new start within 10 minutes"; exit 1; fi
else echo "4b: not possible: the migration had already ended ($(gssh 'systemctl show -p ExecMainExitTimestamp --value tgos-verity-migrate.service' 2>/dev/null))" | tee $EV/4b-not-possible.txt; fi

step "5. tgos-verity-migrate to its end (up to 30 minutes)"
st=""; for _ in $(seq 360); do st=$(gssh 'systemctl show -p ActiveState --value tgos-verity-migrate.service' 2>/dev/null); [[ $st == inactive || $st == failed ]] && break; sleep 5; done
[[ $st == inactive ]] || echo "!! 5: the migration did not end, or failed (state '$st')"
gssh 'systemctl show -p ActiveState,Result,ExecMainStatus,ExecMainStartTimestamp,ExecMainExitTimestamp tgos-verity-migrate.service; sudo journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | tail -20; grep -A2 "^\[ex-integrity\]" /sysroot/ostree/repo/config; t=$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"); lsattr $(readlink -f /sysroot$t)/.ostree.cfs' 2>&1 | tee $EV/5-migration.txt

step "6. a protected start after the migration"
N=6-protected-after; [[ $st == inactive ]] && grep -qE '^[^ ]*V[^ ]* ' $EV/5-migration.txt || N=6-protected-unmigrated
b0=$(bootid); [[ -n $b0 ]] || { echo "!! 6: no boot id before the restart"; exit 1; }
m=$(stat -c %s "$SER"); gssh 'sudo systemctl reboot' >/dev/null 2>&1
if wait_new_boot "$b0" 120; then gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; collect $N
  grep -qx 'tgos.mode=protected' $EV/$N.txt || echo "!! 6: not the protected entry"
else tail -c +$((m+1)) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' >$EV/6-console.txt; python3 lab/vm-display.py "$VM" shot $EV/6-screen.png 2>&1 | tail -1; echo "!! 6: no new start within 10 minutes"; fi
trap - EXIT; cleanup
echo "##### e231-9 done $(date -u +%T)"
