#!/usr/bin/bash
# E-231 step 10 (VIRTUAL, the lab VM's software TPM only): a restart while tgos-verity-migrate runs, and why bootc hangs meanwhile.
# The pin build of steps 8b and 9 (localhost/tgos:pin-c4ebea4, PR 167's head c4ebea4) and its LAB unattended ISO (c4ebea4's
# lab/image-iso.sh, into a NEW folder; never published; deleted at the end), installed into a NEW lab VM e231-mid (empty 64 GB disk,
# fresh software TPM, Secure Boot on), as in step 9.
#   3. Offline, before the first start: every object's fs-verity (as step 9), and ONE change to the installed system: root gets the lab
#      user's key file (/etc/ssh/authorized_keys.d/root, a copy with its SELinux label). Why: until systemd-user-sessions.service has
#      run, pam_nologin lets only root log in, and on a start with the migration that is after the migration (steps 8b and 9: TuneD
#      waits for bootc, bazzite-hardware-setup waits for TuneD, systemd-user-sessions for bazzite-hardware-setup). root's password stays locked.
#   4. Start 1 (the install's default entry, protected; MokManager first): root's ssh from the moment it answers; once
#      `ostree admin post-copy` runs: bootc status, ostree admin status, rpm-ostree status and ostree config get, each with a 10 s
#      timeout (not 20 s: they must end before the reset), in parallel; the lock trace about 3 s and 7 s into them; the unit, the
#      setting, the V flags (.ostree.cfs, 200 objects); then, about 15 s into the migration (once the four have ended; at the latest
#      30 s in), QMP system_reset (the hard reset) and at once QMP stop, before the firmware runs: the disk as the reset left it, read
#      offline (every object's fs-verity); QMP cont.
#   5. Start 2 (the default entry): the word, the mount, the migration again, a sample of 200 objects (these two in the background);
#      about 10 s into the migration (at the latest 16 s) a clean `systemctl reboot`: the time to the kernel's "reboot: Restarting
#      system", the console.
#   6. Start 3: the word; the journals of starts 1 and 2; the migration to its end; the start's end; the full collect.
#   7. Start 4 (clean restart): the full collect, every object's and every .ostree.cfs's fs-verity, ostree/bootc/rpm-ostree status.
#   Every start: e231-collect10.sh (greenboot, tgos-failed-updates, TuneD, is-system-running, systemd-analyze, coredumpctl, the TPM's
#   persistent handles and NV indexes, PCR 11). The VM is stopped at the end and kept.
export HOME=/root; set +e; set -u
SRC=/srv/tgos-lab/work/e231c-src; TAG=localhost/tgos:pin-c4ebea4; VM=e231-mid; RUN=/srv/tgos-lab/run
EV=/srv/tgos-lab/work/e231-evidence/step10; CX=$RUN/e231-collect10.sh; LT=$RUN/e231-locktrace.py; VC=$RUN/e231-verity-count.py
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
[[ -e $OUT || -e $W || -d $VD ]] && { echo "!! $OUT, $W or the VM $VM exists"; exit 1; }
podman image exists $TAG || { echo "!! no $TAG"; exit 1; }
for x in $CX $LT $VC; do [[ -r $x ]] || { echo "!! no $x"; exit 1; }; done
mkdir -p $EV $OUT $W
cleanup() { mountpoint -q $W/mnt && umount $W/mnt; [[ -n $LOOP ]] && losetup -d $LOOP; lab/vm-stop.sh "$VM" >/dev/null 2>&1; rm -rf $W "$OUT"; echo "cleanup: $W and $OUT removed (the VM $VM is kept, stopped)"; }
trap 'echo "STOPPED EARLY"; cleanup' EXIT
cp $LAB_IMAGES/tgos/lab-console-password $OUT/ && chmod 600 $OUT/lab-console-password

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

step "3. offline, before the first start: every object's fs-verity; root's key file (the one change)"
offline RW || { echo "!! 3: the disk could not be mounted"; exit 1; }; findmnt -no FSTYPE,OPTIONS $W/mnt; echo "ostree at: ${R#$W/mnt}"
python3 -I $VC $R 2>&1 | tee $EV/3-installed-disk.txt
DEP=$(find $R/deploy/default/deploy -mindepth 1 -maxdepth 1 -type d | head -1); K=$DEP/etc/ssh/authorized_keys.d
[[ -f $K/tgos && ! -e $K/root ]] || { echo "!! 3: no $K/tgos, or $K/root exists"; exit 1; }
{ echo "## the deployment: $(basename $DEP)"
  echo "## sshd's settings that decide root's login (sshd_config and sshd_config.d)"
  grep -rHiE "^\s*(PermitRootLogin|UsePAM|AuthorizedKeysFile|PubkeyAuthentication|AllowUsers|DenyUsers)" $DEP/etc/ssh/sshd_config $DEP/etc/ssh/sshd_config.d/ 2>&1 | sed "s|$DEP||"
  echo "## root's password field (its first character and length only)"; awk -F: '$1=="root"{print "root: \"" substr($2,1,1) "\", " length($2) " characters"}' $DEP/etc/shadow
  echo "## pam_nologin in sshd's PAM stack"; grep -n nologin $DEP/etc/pam.d/sshd
  cp -a $K/tgos $K/root && cmp $K/tgos $K/root && echo "root's key file: a copy of the lab user's (cp -a)"
  python3 -I - $K/tgos $K/root <<'PY'
import os, sys
a, b = sys.argv[1:]
la = os.getxattr(a, "security.selinux")
if os.getxattr(b, "security.selinux") != la:
    os.setxattr(b, "security.selinux", la); print("SELinux label copied")
for p in (a, b):
    s = os.stat(p); print(os.path.basename(p), s.st_uid, s.st_gid, oct(s.st_mode), os.getxattr(p, "security.selinux").decode().rstrip("\0"))
PY
} 2>&1 | tee $EV/3-root-key.txt
grep -qiE "PermitRootLogin\s+no" $EV/3-root-key.txt && { echo "!! 3: PermitRootLogin no"; exit 1; }
[[ -f $K/root ]] && cmp -s $K/tgos $K/root && [[ $(stat -c %u:%g $K/root) == 0:0 ]] \
  && [[ "$(getfattr --absolute-names -n security.selinux --only-values $K/root 2>/dev/null)" == "$(getfattr --absolute-names -n security.selinux --only-values $K/tgos 2>/dev/null)" ]] \
  && [[ -n "$(getfattr --absolute-names -n security.selinux --only-values $K/root 2>/dev/null)" ]] || { echo "!! 3: root's key file is not a labelled copy owned by root"; exit 1; }
sync; s=$(date +%s); offline_end writeback || { echo "!! 3: the disk could not be written back"; exit 1; }
echo "the changed disk written back as qcow2 in $(( $(date +%s) - s )) s: $(qemu-img info "$VD/disk.qcow2" | grep -E 'disk size|backing' | tr '\n' ' ')"

step "4. start 1 (MokManager over the serial console, then the default entry); root's ssh from the moment it answers"
m1=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
python3 lab/mokmanager-enroll.py "$VM" --timeout 600 --transcript $EV/4-mokmanager.serial 2>&1 | tail -3
if ! wait_root_ssh 600; then console_since $m1 >$EV/1-console.txt; shot $EV/1-screen.png; echo "!! 1: root's ssh did not answer"; rssh true 2>&1 | tail -2; exit 1; fi
echo "[$(date -u +%T)] root's ssh answers, uptime $(rssh 'cut -d" " -f1 /proc/uptime')"
rssh 'tr " " "\n" </proc/cmdline | grep -qx tgos.mode=protected' || { console_since $m1 >$EV/1-console.txt; echo "!! 1: start 1 is not the protected entry"; exit 1; }
s=""; for _ in $(seq 240); do s=$(mig); [[ $s == active*post-copy && $s != *no-post-copy ]] && break; sleep 0.5; done
echo "[$(date -u +%T)] the migration: $s" | tee $EV/1-caught.txt
if [[ $s != active*post-copy || $s == *no-post-copy ]]; then rssh 'journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate' >>$EV/1-caught.txt 2>&1; console_since $m1 >$EV/1-console.txt; echo "!! 1: post-copy was not seen running"; exit 1; fi

step "4a. while post-copy runs: four commands with 10 s timeouts, the sample and the collect, in parallel; the lock trace; the state"
pids=()
for nc in "bootc-status|bootc status --format=json" "ostree-admin-status|ostree admin status" "rpm-ostree-status|rpm-ostree status" "ostree-config-get|ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity"; do
  n=${nc%%|*}; c=${nc#*|}
  rssh "echo \"# \$(date -u +%T.%3N), uptime \$(cut -d' ' -f1 /proc/uptime): timeout -k 2 10 $c\"; timeout -k 2 10 $c; echo \"rc=\$?\"; echo \"# \$(date -u +%T.%3N), uptime \$(cut -d' ' -f1 /proc/uptime): ended\"" >$EV/1-$n.txt 2>&1 &
  pids+=($!)
done
spids=("${pids[@]}")
rssh 'python3 -I - /sysroot/ostree --sample 200' <$VC >$EV/1-sample200.txt 2>&1 & pids+=($!)
rssh 'FAST=1 bash -s' <$CX >$EV/1-collect.txt 2>&1 & pids+=($!)
sleep 3; rssh 'python3 -I -' <$LT >$EV/1-lock-trace-a.txt 2>&1; echo "lock trace a: $(sed -n 2p $EV/1-lock-trace-a.txt)"
rssh 'echo "# $(date -u +%T.%3N), uptime $(cut -d" " -f1 /proc/uptime)"; systemctl status --no-pager -l tgos-verity-migrate.service | head -20
  echo "## the config file"; grep -A2 "^\[ex-integrity\]" /sysroot/ostree/repo/config || echo "(no [ex-integrity] in /sysroot/ostree/repo/config)"
  t=$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p" | head -1); echo "## the booted deployment'"'"'s .ostree.cfs"; lsattr $(readlink -f /sysroot$t)/.ostree.cfs' >$EV/1-state.txt 2>&1
sleep 2; rssh 'python3 -I -' <$LT >$EV/1-lock-trace-b.txt 2>&1; echo "lock trace b: $(sed -n 2p $EV/1-lock-trace-b.txt)"
s=""; for _ in $(seq 120); do
  s=$(mig); read -r a into pc <<<"$s"; [[ $a != active || $pc != post-copy || $into == - ]] && break
  busy=0; for p in "${spids[@]}"; do kill -0 $p 2>/dev/null && busy=1; done
  (( ${into%.*} >= 30 )) && break; (( ${into%.*} >= 15 && busy == 0 )) && break; sleep 0.5
done
for n in bootc-status ostree-admin-status rpm-ostree-status ostree-config-get; do echo "$n: $(grep -E '^rc=' $EV/1-$n.txt || echo 'no rc yet') ($(grep -c . $EV/1-$n.txt) lines)"; done
echo "sample: $(head -1 $EV/1-sample200.txt | cut -c1-200)"

step "4b. the hard reset (QMP system_reset), then at once QMP stop: the VM paused before its firmware runs"
{ echo "[$(date -u +%T.%3N)] before the reset: $s"; rssh 'journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | tail -4; pgrep -af "(^|/)ostree admin post-copy"'; } 2>&1 | tee $EV/1-before-reset.txt
if [[ $s != active*post-copy || $s == *no-post-copy ]]; then echo "!! 1: post-copy has ended before the reset"; console_since $m1 >$EV/1-console.txt; exit 1; fi
q=$(qmp system_reset stop query-status 2>&1); echo "$q" | tee -a $EV/1-before-reset.txt; echo "[$(date -u +%T.%3N)] after the QMP commands" | tee -a $EV/1-before-reset.txt
[[ $q == *'"running": false'* && $q != *'"error"'* ]] || { echo "!! 1: the reset or the pause failed"; exit 1; }
for p in "${pids[@]}"; do kill -0 $p 2>/dev/null && { kill $p 2>/dev/null; echo "a record's ssh was still open at the reset and was stopped (pid $p)"; }; done | tee -a $EV/1-before-reset.txt
console_since $m1 >$EV/1-console.txt; m2=$(mark)

step "4c. the disk as the reset left it, read offline (the VM paused)"
offline RO || { echo "!! 4c: the disk could not be mounted"; exit 1; }
python3 -I $VC $R 2>&1 | tee $EV/1-after-reset-disk.txt
offline_end || { echo "!! 4c: unmount"; exit 1; }
q=$(qmp cont query-status 2>&1); echo "$q" | tee -a $EV/1-before-reset.txt; [[ $q == *'"running": true'* ]] || { echo "!! 4c: the VM did not continue"; exit 1; }

step "5. start 2 (the default entry)"
if ! wait_root_ssh 600; then console_since $m2 >$EV/2-console.txt; shot $EV/2-screen.png; echo "!! 2: root's ssh did not answer"; exit 1; fi
echo "[$(date -u +%T)] root's ssh answers: $(mig)"
rssh 'FAST=1 bash -s' <$CX >$EV/2-collect-early.txt 2>&1 & c2=$!
rssh 'python3 -I - /sysroot/ostree --sample 200' <$VC >$EV/2-sample200.txt 2>&1 & s2=$!
s=""; for _ in $(seq 120); do
  s=$(mig); read -r a into pc <<<"$s"; [[ $a != active || $pc != post-copy || $into == - ]] && break
  (( ${into%.*} >= 16 )) && break; (( ${into%.*} >= 10 )) && ! kill -0 $c2 2>/dev/null && ! kill -0 $s2 2>/dev/null && break; sleep 0.5
done
{ echo "[$(date -u +%T.%3N)] before the reboot: $s"; rssh 'journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | tail -4; pgrep -af "(^|/)ostree admin post-copy"'; } 2>&1 | tee $EV/2-before-reboot.txt
[[ $s == active*post-copy && $s != *no-post-copy ]] || echo "!! 2: post-copy was not running at the reboot: the reboot below does not interrupt it" | tee -a $EV/2-before-reboot.txt
for p in $c2 $s2; do kill -0 $p 2>/dev/null && echo "the early collect or the sample was still running at the reboot (pid $p)"; done | tee -a $EV/2-before-reboot.txt
b2=$(bootid); m3=$(mark); t0=$(date +%s.%N); rssh 'systemctl reboot' >/dev/null 2>&1
for _ in $(seq 1200); do console_since $m3 | grep -q "reboot: Restarting system" && break; sleep 0.25; done; t1=$(date +%s.%N)
console_since $m3 | grep -q "reboot: Restarting system" && echo "systemctl reboot to the kernel's 'reboot: Restarting system': $(awk "BEGIN{printf \"%.1f\", $t1 - $t0}") s" | tee -a $EV/2-before-reboot.txt || echo "!! 2: no 'reboot: Restarting system' within 5 minutes" | tee -a $EV/2-before-reboot.txt
console_since $m2 >$EV/2-console.txt; m4=$(mark); kill $c2 $s2 2>/dev/null; wait $c2 $s2 2>/dev/null
grep -qx 'tgos.mode=protected' $EV/2-collect-early.txt || echo "!! 2: not the protected entry"
B1=$(sed -n 's/^boot id: //p' $EV/1-collect.txt); B2=$(sed -n 's/^boot id: //p' $EV/2-collect-early.txt)
[[ -n $B2 && $B2 != "$B1" ]] || echo "!! 2: start 2's boot id ($B2) is empty or start 1's ($B1)"

step "6. start 3"
if ! wait_root_ssh 600; then console_since $m4 >$EV/3-console.txt; shot $EV/3-screen.png; echo "!! 3: root's ssh did not answer"; exit 1; fi
echo "[$(date -u +%T)] root's ssh answers: $(mig)"; [[ $(bootid) != "$b2" ]] || echo "!! 3: the same boot id as start 2"
rssh 'FAST=1 bash -s' <$CX >$EV/3-collect-early.txt 2>&1; grep -qx 'tgos.mode=protected' $EV/3-collect-early.txt || echo "!! 3: not the protected entry"
B1=${B1//-/}; B2=${B2//-/}
rssh "journalctl --list-boots --no-pager | tail -5
  for b in $B1 $B2; do echo; echo \"######## the start \$b\"; journalctl -b \$b -o short-iso-precise --no-pager 2>&1 | sed -n '1p;\$p'
    echo '## tgos-verity-migrate, tuned, tuned-ppd, greenboot-healthcheck, bazzite-hardware-setup, systemd-user-sessions'
    journalctl -b \$b -o short-monotonic --no-pager -u tgos-verity-migrate -u tuned -u tuned-ppd -u greenboot-healthcheck -u bazzite-hardware-setup -u systemd-user-sessions 2>&1 | grep -vE '^-- |^ +(Module |#[0-9]|Stack trace)|^ *\$|Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVEPING|MAGICCLOSE|SETTIMEOUT' | tail -40
    echo '## its last 40 lines'; journalctl -b \$b -o short-monotonic --no-pager 2>&1 | grep -vE '^ +(Module |#[0-9])' | tail -40; done" >$EV/3-journal-of-starts-1-2.txt 2>&1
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
console_since $m5 >$EV/4-console.txt
trap - EXIT; cleanup
echo "##### e231-10 done $(date -u +%T)"
