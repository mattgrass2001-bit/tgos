#!/usr/bin/bash
# E-231 step 10 (VIRTUAL, the lab VM's software TPM only): a restart while tgos-verity-migrate runs, and why bootc hangs meanwhile.
# The pin build of steps 8b and 9 (localhost/tgos:pin-c4ebea4, PR 167's head c4ebea4) and its LAB unattended ISO (c4ebea4's
# lab/image-iso.sh, into a NEW folder; never published; deleted at the end), installed into a NEW lab VM (empty 64 GB disk, fresh
# software TPM, Secure Boot on), as in step 9. Attempt 1 (VM e231-mid) showed that no login, root's neither, answers while the
# migration runs at a start: pam_systemd waits for the session, which waits for systemd-user-sessions.service, which waits for
# bazzite-hardware-setup, which waits for tuned, which waits for bootc. So attempt 2 (VM e231-mid2) records from inside the VM:
#   3. Offline, before the first start: every object's fs-verity (as step 9), and the lab's changes to the installed system: root gets
#      the lab user's key file (/etc/ssh/authorized_keys.d/root); the probe (/etc/e231/: e231-probe.sh, the collect, the lock trace,
#      the fs-verity count; /etc/systemd/system/e231-probe.service, enabled), each with the SELinux label of its neighbours. Then a
#      snapshot (e231-10-ready), so that start 1 can be tried again without a new install.
#   4. Start 1 (the install's default entry, protected; MokManager first): the probe records while post-copy runs (e231-probe.sh) and
#      writes "ready for the reset" to the serial console about 15 s into the migration; then QMP system_reset (the hard reset) and
#      at once QMP stop, before the firmware runs: the disk as the reset left it, read offline (every object's fs-verity, the probe's
#      records); QMP cont.
#   5. Start 2 (the default entry): the probe records the start and, about 10 s into the migration, runs `systemctl reboot`; the time
#      from its console line to the kernel's "reboot: Restarting system".
#   6. Start 3: the word; the journals of starts 1 and 2; the migration to its end; the start's end; the full collect (root's ssh).
#   7. Start 4 (clean restart): the full collect, every object's and every .ostree.cfs's fs-verity, ostree/bootc/rpm-ostree status;
#      the probe's records copied out, then the probe removed (root's key file stays). The VM is stopped at the end and kept.
#   Every start: e231-collect10.sh (greenboot, tgos-failed-updates, TuneD, is-system-running, systemd-analyze, coredumpctl, the TPM's
#   persistent handles and NV indexes, PCR 11).
export HOME=/root; set +e; set -u
SRC=/srv/tgos-lab/work/e231c-src; TAG=localhost/tgos:pin-c4ebea4; VM=e231-mid2; RUN=/srv/tgos-lab/run
EV=/srv/tgos-lab/work/e231-evidence/step10/attempt2; CX=$RUN/e231-collect10.sh; PR=$RUN/e231-probe.sh; PU=$RUN/e231-probe.service; LT=$RUN/e231-locktrace.py; VC=$RUN/e231-verity-count.py
W=/srv/tgos-lab/work/e231-step10-tmp
cd $SRC && source lab/lib.sh && set +e && set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
OUT=$LAB_IMAGES/e231-step10-c4ebea4; VD="$(vm_dir $VM)"; SER="$VD/logs/serial.log"; QMPS="$VD/run/qmp.sock"; LOOP=""
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
rssh() { ssh $(ssh_opts) root@127.0.0.1 "$@"; }      # SSH_PORT from load_vm
bootid() { rssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
mark() { stat -c %s "$SER"; }
console_since() { tail -c +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
shot() { python3 lab/vm-display.py "$VM" shot "$1" 2>&1 | tail -1; }
qmp() { python3 -I - "$QMPS" "$@" <<'PY'
import json, socket, sys
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); f = s.makefile("rw"); f.readline()
def cmd(c):
    f.write(json.dumps({"execute": c}) + "\n"); f.flush()
    while True:
        r = json.loads(f.readline())
        if "return" in r or "error" in r: return r
        print("  event:", r.get("event"))
cmd("qmp_capabilities")
for c in sys.argv[2:]: print(f"{c}: {json.dumps(cmd(c))[:100]}")
PY
}
wait_root_ssh() { local t=$SECONDS; while (( SECONDS - t < $1 )); do rssh true >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
mig() {  # "ActiveState seconds-into-the-migration post-copy|no-post-copy" (the guest's monotonic clock)
  rssh 'a=$(systemctl show -p ActiveState --value tgos-verity-migrate.service); m=$(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-verity-migrate.service)
    pgrep -f "(^|/)ostree admin post-copy" >/dev/null && pc=post-copy || pc=no-post-copy
    awk -v a="$a" -v m="${m:-0}" -v pc="$pc" "{ printf \"%s %s %s\n\", a, (m > 0 ? sprintf(\"%.1f\", \$1 - m / 1e6) : \"-\"), pc }" /proc/uptime' 2>/dev/null; }
offline() {  # RO|RW: the VM's disk as a raw copy, its btrfs root mounted at $W/mnt (on a writable loop device, so btrfs may replay
  # its log there, as the next start would); sets R to the ostree folder
  qemu-img convert -U -O raw "$VD/disk.qcow2" $W/disk.raw || return 1
  local start size; read -r start size < <(sfdisk -J $W/disk.raw | python3 -I -c 'import json,sys; p=max(json.load(sys.stdin)["partitiontable"]["partitions"], key=lambda p: p["size"]); print(p["start"]*512, p["size"]*512)')
  LOOP=$(losetup --find --show --offset $start --sizelimit $size $W/disk.raw) || return 1
  mkdir -p $W/mnt; if [[ $1 == RO ]]; then mount -o ro $LOOP $W/mnt; else mount $LOOP $W/mnt; fi || return 1
  R=$(ls -d $W/mnt/*/ostree 2>/dev/null | head -1); R=${R:-$W/mnt/ostree}; [[ -d $R/repo/objects ]]
}
offline_end() {  # [writeback]: unmount; with writeback the raw copy replaces the VM's disk (as qcow2)
  umount $W/mnt && losetup -d $LOOP && LOOP="" || return 1
  if [[ ${1:-} == writeback ]]; then qemu-img convert -O qcow2 $W/disk.raw "$VD/disk.qcow2.new" && mv -f "$VD/disk.qcow2.new" "$VD/disk.qcow2" || return 1; fi
  rm -f $W/disk.raw
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 100 ]] || { echo "!! less than 100 GB free"; exit 1; }
FROM=${FROM:-1}   # FROM=3: the ISO and the install of an earlier run are kept; FROM=4: start 1 again from the snapshot e231-10-ready
if [[ $FROM == 4 ]]; then
  [[ -e $OUT || -e $W || ! -f $VD/vm.conf ]] && { echo "!! FROM=4: $OUT or $W exists, or no VM $VM"; exit 1; }
elif [[ $FROM == 3 ]]; then
  [[ -e $OUT || -e $W || ! -f $VD/vm.conf || ! -s $EV/swtpm-setup-created.txt ]] && { echo "!! FROM=3: $OUT or $W exists, or no VM $VM or no earlier record"; exit 1; }
  [[ $(grep -c " start " $VD/logs/boots.log) == 1 ]] && grep -q " start .*cdrom=" $VD/logs/boots.log || { echo "!! FROM=3: $VM has started other than from the installer"; exit 1; }
else [[ -e $OUT || -e $W || -d $VD ]] && { echo "!! $OUT, $W or the VM $VM exists"; exit 1; }; fi
podman image exists $TAG || { echo "!! no $TAG"; exit 1; }
for x in $CX $LT $VC $PR $PU; do [[ -r $x ]] || { echo "!! no $x"; exit 1; }; done
mkdir -p $EV $OUT $W
cleanup() { mountpoint -q $W/mnt && umount $W/mnt; [[ -n $LOOP ]] && losetup -d $LOOP; lab/vm-stop.sh "$VM" >/dev/null 2>&1; rm -rf $W "$OUT"; echo "cleanup: $W and $OUT removed (the VM $VM is kept, stopped)"; }
trap 'echo "STOPPED EARLY"; cleanup' EXIT
cp $LAB_IMAGES/tgos/lab-console-password $OUT/ && chmod 600 $OUT/lab-console-password
if [[ $FROM == 1 ]]; then

step "1. the LAB unattended ISO of $TAG (c4ebea4's lab/image-iso.sh, --out $OUT)"
s=$(date +%s); EVID=$EV/iso-evidence bash lab/image-iso.sh --iso-unattended --image $TAG --out $OUT >$EV/image-iso.log 2>&1; rc=$?
echo "image-iso exit $rc after $(( $(date +%s) - s )) s"; tail -4 $EV/image-iso.log | cut -c1-200; [[ $rc == 0 ]] || exit 1
ISO=$(ls $OUT/*-LAB-unattended.iso | head -1); echo "ISO: $(basename $ISO), $(stat -c %s $ISO) bytes"

step "2. a new VM $VM (empty 64G disk, fresh software TPM), the unattended install (Secure Boot on)"
lab/vm-create.sh "$VM" --size 64G --mem 6144 --cpus 4 2>&1 | tail -2; load_vm "$VM"
grep "Successfully created" "$VD/logs/swtpm_setup.log" | tee $EV/swtpm-setup-created.txt
t0=$SECONDS; lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --cdrom "$ISO" 2>&1 | tail -1
while pgrep -f "process=tgos-$VM" >/dev/null && (( SECONDS - t0 < 3600 )); do sleep 10; done
pgrep -f "process=tgos-$VM" >/dev/null && { echo "!! the installer still runs after 60 minutes"; lab/vm-stop.sh "$VM" --force; exit 1; }
echo "the installer powered the VM off after $(( SECONDS - t0 )) s"
[[ ${STOP_AFTER_INSTALL:-} == 1 ]] && { trap - EXIT; cleanup; echo "##### stopped after the install, as asked (go on with FROM=3)"; exit 0; }
else step "1, 2: kept from an earlier run (the ISO, deleted then, and the install into $VM: $(cat $VD/logs/boots.log | tr '\n' ' '))"; load_vm "$VM"; fi

if [[ $FROM != 4 ]]; then
step "3. offline, before the first start: every object's fs-verity; root's key file and the probe (the lab's changes)"
offline RW || { echo "!! 3: the disk could not be mounted"; exit 1; }; findmnt -no FSTYPE,OPTIONS $W/mnt; echo "ostree at: ${R#$W/mnt}"
python3 -I $VC $R 2>&1 | tee $EV/3-installed-disk.txt
DEP=$(find $R/deploy/default/deploy -mindepth 1 -maxdepth 1 -type d | head -1); K=$DEP/etc/ssh/authorized_keys.d; S=$DEP/etc/systemd/system
[[ -f $K/tgos && ! -e $K/root && ! -e $DEP/etc/e231 && ! -e $S/e231-probe.service && -d $S/multi-user.target.wants ]] || { echo "!! 3: an unexpected /etc in $DEP"; exit 1; }
{ echo "## the deployment: $(basename $DEP)"
  echo "## sshd's settings that decide root's login (sshd_config and sshd_config.d)"
  grep -rHiE "^\s*(PermitRootLogin|UsePAM|AuthorizedKeysFile|PubkeyAuthentication|AllowUsers|DenyUsers)" $DEP/etc/ssh/sshd_config $DEP/etc/ssh/sshd_config.d/ 2>&1 | sed "s|$DEP||"
  echo "## root's password field (its first character and length only)"; awk -F: '$1=="root"{print "root: \"" substr($2,1,1) "\", " length($2) " characters"}' $DEP/etc/shadow
  cp -a $K/tgos $K/root && echo "root's key file: a copy of the lab user's (cp -a)"
  install -d -m 0755 $DEP/etc/e231 && install -m 0644 $PR $CX $LT $VC $DEP/etc/e231/ && install -m 0644 $PU $S/e231-probe.service \
    && ln -s ../e231-probe.service $S/multi-user.target.wants/e231-probe.service && echo "the probe: /etc/e231/ ($(ls $DEP/etc/e231 | tr '\n' ' ')), /etc/systemd/system/e231-probe.service, enabled"
  python3 -I - $DEP <<'PY'
import os, sys
d = sys.argv[1]; S = f"{d}/etc/systemd/system"; W = f"{S}/multi-user.target.wants"
get = lambda p: os.getxattr(p, "security.selinux", follow_symlinks=False)
etc = get(f"{d}/etc/ssh/authorized_keys.d/tgos"); unit = get(S)
link = next((get(f"{W}/{n}") for n in sorted(os.listdir(W)) if os.path.islink(f"{W}/{n}") and n != "e231-probe.service"), unit)
want = {f"{d}/etc/ssh/authorized_keys.d/root": etc, f"{d}/etc/e231": etc, f"{S}/e231-probe.service": unit, f"{W}/e231-probe.service": link}
want.update({f"{d}/etc/e231/{n}": etc for n in os.listdir(f"{d}/etc/e231")})
bad = 0
for p, l in sorted(want.items()):
    if get(p) != l:
        os.setxattr(p, "security.selinux", l, follow_symlinks=False)
    s = os.lstat(p); ok = get(p) == l and s.st_uid == 0 and s.st_gid == 0
    bad += not ok
    print(p[len(d):], oct(s.st_mode), f"{s.st_uid}:{s.st_gid}", get(p).decode().rstrip("\0"), "" if ok else "  <-- WRONG")
r = f"{d}/etc/ssh/authorized_keys.d"
bad += open(f"{r}/root", "rb").read() != open(f"{r}/tgos", "rb").read()
sys.exit(1 if bad else 0)
PY
  echo "label check exit $?"
} 2>&1 | tee $EV/3-lab-changes.txt
grep -q "^label check exit 0$" $EV/3-lab-changes.txt || { echo "!! 3: a lab change is not a labelled root-owned file"; exit 1; }
grep -qiE "PermitRootLogin\s+no" $EV/3-lab-changes.txt && { echo "!! 3: PermitRootLogin no"; exit 1; }
sync; s=$(date +%s); offline_end writeback || { echo "!! 3: the disk could not be written back"; exit 1; }
echo "the changed disk written back as qcow2 in $(( $(date +%s) - s )) s: $(qemu-img info "$VD/disk.qcow2" | grep -E 'disk size|backing' | tr '\n' ' ')"
lab/vm-snapshot.sh "$VM" create e231-10-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || { echo "!! 3: the snapshot failed"; exit 1; }
else
step "3: kept; start 1 again from the snapshot e231-10-ready"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert e231-10-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
fi

step "4. start 1 (MokManager over the serial console, then the default entry): the probe records while post-copy runs"
m1=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
python3 lab/mokmanager-enroll.py "$VM" --timeout 600 --transcript $EV/4-mokmanager.serial 2>&1 | tail -3
L=""; t1=$SECONDS; while (( SECONDS - t1 < 900 )); do L=$(console_since $m1 | grep -a "E231PROBE start 1 " | grep -E "ready for the reset|nothing done" | tail -1); [[ -n $L ]] && break; sleep 0.25; done
console_since $m1 | grep -a "E231PROBE" | tee $EV/1-probe-lines.txt
if [[ $L != *"ready for the reset"* ]]; then console_since $m1 >$EV/1-console.txt; shot $EV/1-screen.png; echo "!! 1: the probe did not signal 'ready for the reset' within 15 minutes: $L"; exit 1; fi
[[ $L == *"(tgos.mode=protected)"* ]] || { console_since $m1 >$EV/1-console.txt; echo "!! 1: start 1 is not the protected entry: $L"; exit 1; }

step "4b. the hard reset (QMP system_reset), then at once QMP stop: the VM paused before its firmware runs"
q=$(qmp system_reset stop query-status 2>&1); { echo "[$(date -u +%T.%3N)] on the probe's line: $L"; echo "$q"; } | tee $EV/1-reset.txt
[[ $q == *'"running": false'* && $q != *'"error"'* ]] || { echo "!! 1: the reset or the pause failed"; exit 1; }
console_since $m1 >$EV/1-console.txt; m2=$(mark)

step "4c. the disk as the reset left it, read offline (the VM paused): every object, the probe's records"
offline RO || { echo "!! 4c: the disk could not be mounted"; exit 1; }
python3 -I $VC $R 2>&1 | tee $EV/1-after-reset-disk.txt
rm -rf $EV/probe-at-reset; mkdir -p $EV/probe-at-reset && cp -a $R/deploy/default/var/lib/e231-probe/. $EV/probe-at-reset/ && ls -l $EV/probe-at-reset/*/ | tee $EV/1-probe-files.txt
offline_end || { echo "!! 4c: unmount"; exit 1; }
q=$(qmp cont query-status 2>&1); echo "$q" | tee -a $EV/1-reset.txt; [[ $q == *'"running": true'* ]] || { echo "!! 4c: the VM did not continue"; exit 1; }

step "5. start 2 (the default entry): the probe records and, about 10 s into the migration, runs systemctl reboot"
L=""; t1=$SECONDS; while (( SECONDS - t1 < 900 )); do L=$(console_since $m2 | grep -a "E231PROBE start 2 " | grep -E "reboot now|nothing done" | tail -1); [[ -n $L ]] && break; sleep 0.25; done; t0=$(date +%s.%N)
[[ -z $L || $L == *"(tgos.mode=protected)"* ]] || echo "!! 2: start 2 is not the protected entry: $L"
if [[ $L == *"reboot now"* ]]; then
  for _ in $(seq 1200); do console_since $m2 | sed -n '/E231PROBE start 2 .*reboot now/,$p' | grep -q "reboot: Restarting system" && break; sleep 0.25; done; t1=$(date +%s.%N)
  console_since $m2 | sed -n '/E231PROBE start 2 .*reboot now/,$p' | grep -q "reboot: Restarting system" \
    && echo "the probe's 'reboot now' line to the kernel's 'reboot: Restarting system' (seen on the lab host): $(awk "BEGIN{printf \"%.1f\", $t1 - $t0}") s" | tee $EV/2-shutdown.txt \
    || echo "!! 2: no 'reboot: Restarting system' within 5 minutes" | tee $EV/2-shutdown.txt
  console_since $m2 | grep -a "E231PROBE" | tee $EV/2-probe-lines.txt; console_since $m2 >$EV/2-console.txt; m4=$(mark)
else
  console_since $m2 | grep -a "E231PROBE" | tee $EV/2-probe-lines.txt; echo "!! 2: the probe did not reboot during the migration: $L" | tee $EV/2-shutdown.txt
  wait_root_ssh 900 || { echo "!! 2: root's ssh did not answer"; exit 1; }
  console_since $m2 >$EV/2-console.txt; m4=$(mark); b=$(bootid); rssh 'systemctl reboot' >/dev/null 2>&1
  for _ in $(seq 1200); do console_since $m4 | grep -q "reboot: Restarting system" && break; sleep 0.25; done
fi

step "6. start 3"
if ! wait_root_ssh 900; then console_since $m4 >$EV/3-console.txt; shot $EV/3-screen.png; echo "!! 3: root's ssh did not answer"; exit 1; fi
echo "[$(date -u +%T)] root's ssh answers: $(mig)"
rssh 'tar -C /var/lib/e231-probe -cf - .' | { rm -rf $EV/probe; mkdir -p $EV/probe && tar -C $EV/probe -xf -; }; ls $EV/probe | tee $EV/3-probe-dirs.txt
d3=$(ls $EV/probe | grep '^3-' | tail -1); [[ -n $d3 ]] || echo "!! 3: no probe record of start 3"
B1=$(ls $EV/probe | sed -n 's/^1-//p'); B2=$(ls $EV/probe | sed -n 's/^2-//p'); B3=${d3#3-}; echo "boot ids: 1 $B1, 2 $B2, 3 $B3"
[[ -n $B1 && -n $B2 && -n $B3 && $B1 != "$B2" && $B2 != "$B3" ]] || echo "!! 3: the starts' boot ids are missing or equal"
grep -qx 'tgos.mode=protected' $EV/probe/$d3/collect-early.txt 2>/dev/null || echo "!! 3: not the protected entry"
rssh "journalctl --list-boots --no-pager | tail -5
  for b in $B1 $B2; do echo; echo \"######## the start \$b\"; journalctl -b \$b -o short-iso-precise --no-pager 2>&1 | sed -n '1p;\$p'
    echo '## tgos-verity-migrate, e231-probe, tuned, tuned-ppd, greenboot-healthcheck, bazzite-hardware-setup, systemd-user-sessions'
    journalctl -b \$b -o short-monotonic --no-pager -u tgos-verity-migrate -u e231-probe -u tuned -u tuned-ppd -u greenboot-healthcheck -u bazzite-hardware-setup -u systemd-user-sessions 2>&1 | grep -vE '^-- |^ +(Module |#[0-9]|Stack trace)|^ *\$|Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVEPING|MAGICCLOSE|SETTIMEOUT' | tail -60
    echo '## its last 60 lines'; journalctl -b \$b -o short-monotonic --no-pager 2>&1 | grep -vE '^ +(Module |#[0-9])' | tail -60; done" >$EV/3-journal-of-starts-1-2.txt 2>&1
st=""; for _ in $(seq 360); do st=$(rssh 'systemctl show -p ActiveState --value tgos-verity-migrate.service' 2>/dev/null); [[ $st == inactive || $st == failed ]] && break; sleep 5; done
rssh 'systemctl show -p ActiveState,Result,ExecMainStatus tgos-verity-migrate.service; journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | grep -v "^-- "' >$EV/3-migration.txt 2>&1; cat $EV/3-migration.txt
rssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
rssh 'bash -s' <$CX >$EV/3-collect.txt 2>&1
console_since $m4 >$EV/3-console.txt

step "7. start 4 (a clean restart)"
b3=$(bootid); m5=$(mark); rssh 'systemctl reboot' >/dev/null 2>&1
for _ in $(seq 1200); do console_since $m5 | grep -q "reboot: Restarting system" && break; sleep 0.25; done
b=""; t5=$SECONDS; while (( SECONDS - t5 < 600 )); do b=$(bootid); [[ -n $b && $b != "$b3" ]] && break; sleep 2; done
if [[ -z $b || $b == "$b3" ]]; then console_since $m5 >$EV/4-console.txt; shot $EV/4-screen.png; echo "!! 4: no new start"; exit 1; fi
rssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
rssh 'bash -s' <$CX >$EV/4-collect.txt 2>&1; grep -qx 'tgos.mode=protected' $EV/4-collect.txt || echo "!! 4: not the protected entry"
rssh 'python3 -I - /sysroot/ostree' <$VC >$EV/4-every-object.txt 2>&1; cat $EV/4-every-object.txt | cut -c1-300
rssh 'for c in "ostree admin status" "bootc status --format=json" "rpm-ostree status"; do echo "######## timeout 60 $c"; timeout 60 $c; echo "rc=$?"; done' >$EV/4-status-commands.txt 2>&1; grep -E "^(#|rc=)" $EV/4-status-commands.txt
rssh 'tar -C /var/lib/e231-probe -cf - .' | { rm -rf $EV/probe && mkdir -p $EV/probe && tar -C $EV/probe -xf -; }
rssh 'rm -f /etc/systemd/system/multi-user.target.wants/e231-probe.service /etc/systemd/system/e231-probe.service && rm -rf /etc/e231 /var/lib/e231-probe && systemctl daemon-reload
  echo "probe removed: $(ls /etc/e231 /etc/systemd/system/e231-probe.service /var/lib/e231-probe 2>&1 | tr "\n" " ")"; echo "root'"'"'s key file stays: $(ls -l /etc/ssh/authorized_keys.d/root)"' 2>&1 | tee $EV/4-probe-removed.txt
console_since $m5 >$EV/4-console.txt
trap - EXIT; cleanup
echo "##### e231-10 done $(date -u +%T)"
