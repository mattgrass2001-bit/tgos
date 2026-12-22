#!/usr/bin/bash
# E-231 step 11 (VIRTUAL, the lab VMs' software TPMs only): the first start's timing with E-263 (#177: the migration by a timer two
# minutes into the start, after greenboot and TuneD; the objects' fs-verity without ostree's lock; then a short post-copy).
# The build: dev's head e921e7f (#177's squash merge on 2a1f551, which is #174, E-273), localhost/tgos:pin-e921e7f (e231-11-build.sh).
#   Run A (PART=A): tgos-dev from m6-protected-0.1.8, switched to the build served signed by the lab registry; A1, its first start
#     (protected): the watcher (e231-watch.sh A1) records the timeline, and while the walk runs: bootc status and ostree admin status
#     (timeout 30, timed), a 200 MiB O_DIRECT read, a power-profile switch and back (timeout 60 each); then a clean reboot while the
#     walk still runs. A2: the migration to its end, with the power-profile switch during post-copy and the read test after it.
#     A3: a protected start: the word, verity=require, every object's and the .cfs's fs-verity, ostree admin status, bootc status.
#     Afterwards a snapshot (e231-11-after-a) for the E-273 case.
#   Run B (PART=B): the build's LAB unattended ISO (this checkout's lab/image-iso.sh, a new folder; never published; deleted at the
#     end), installed into a NEW VM (BVM, e231-fix; the second try e231-fix2); B1, its first start (after MokManager): the watcher (B1) as A1 and A2 together, without
#     a reboot (B1R: with the reboot, if A1's walk ended too early); B2: as A3, and kernel_check.py (PR 177's) in the VM.
#   Every start: the time from the start to the first ssh login, e231-collect10.sh (fast early, full at the end), the journal's
#   timeline (kernel start, greenboot's end and result, TuneD, the timer, bootc and rpm-ostree calls, timeouts, core dumps).
export HOME=/root; set +e; set -u
SHA=e921e7f66e462ca3298417724a9e2e508fadad8d; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/e263-src; TAG=localhost/tgos:pin-$S7
EV=/srv/tgos-lab/work/e231-evidence/step11; RUN=/srv/tgos-lab/run; CX=$RUN/e231-collect10.sh; VC=$RUN/e231-verity-count.py; WT=$RUN/e231-watch.sh
REG=registry.tgos.lab:5000; ADDR=$REG/tgos:e263; PART=${PART:-AB}; BMODE=${BMODE:-B1}
cd $SRC && source lab/lib.sh && set +e && set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
KEYS="$LAB_KEYS/image-signing"; OUT=$LAB_IMAGES/e231-step11-$S7; W=/srv/tgos-lab/work/e231-step11-tmp
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
vssh() { lab/vm-ssh.sh "$VM" "$@"; }
bootid() { timeout 20 lab/vm-ssh.sh "$VM" 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
mark() { stat -c %s "$SER"; }
console_since() { tail -c +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
shot() { python3 lab/vm-display.py "$VM" shot "$1" 2>&1 | tail -1; }
useVM() { VM=$1; SER="$(vm_dir $VM)/logs/serial.log"; }
first_login() {  # LABEL OLD-BOOT-ID: poll ssh every second from the moment the VM starts; the first login of a new boot: its uptime
  local t=$SECONDS o; while (( SECONDS - t < 900 )); do
    o=$(timeout 20 lab/vm-ssh.sh "$VM" 'echo "$(cat /proc/sys/kernel/random/boot_id) $(cut -d" " -f1 /proc/uptime)"' 2>/dev/null)
    [[ -n $o && ${o%% *} != "$2" ]] && { echo "$1: the first ssh login answered at uptime ${o##* } s (boot ${o%% *}; host $(date -u +%T))" | tee $EV/$1-first-login.txt; return 0; }; sleep 1; done
  echo "!! $1: no ssh login of a new boot within 15 minutes" | tee $EV/$1-first-login.txt; return 1; }
watch_start() {  # LABEL MODE
  vssh 'sudo install -d -m 0755 /var/lib/e231-11 && sudo tee /var/lib/e231-11/e231-watch.sh >/dev/null' <$WT
  vssh "sudo systemd-run --unit e231-watch --collect -p StandardOutput=journal bash /var/lib/e231-11/e231-watch.sh $2" 2>&1 | tail -1
  vssh 'sudo FAST=1 bash -s' <$CX >$EV/$1-collect-early.txt 2>&1; grep -qx 'tgos.mode=protected' $EV/$1-collect-early.txt || echo "!! $1: not the protected entry"; }
watch_wait() {  # LABEL MARK PATTERN SECONDS: the watcher's console line
  local t=$SECONDS L=""; while (( SECONDS - t < $4 )); do L=$(console_since $2 | grep -a "E231WATCH" | grep -E "$3" | tail -1); [[ -n $L ]] && break; sleep 0.25; done
  console_since $2 | grep -a "E231WATCH" >$EV/$1-watch-lines.txt; echo "$L"; }
shutdown_time() {  # LABEL MARK: from the watcher's 'reboot now' line to the kernel's 'reboot: Restarting system', as the host saw them
  local t0=$(date +%s.%N); for _ in $(seq 1200); do console_since $2 | sed -n '/E231WATCH .*reboot now/,$p' | grep -q "reboot: Restarting system" && break; sleep 0.25; done
  echo "$1: the watcher's 'reboot now' line to 'reboot: Restarting system' (seen on the lab host): $(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}") s" | tee $EV/$1-shutdown.txt; }
journal_of() {  # LABEL BOOT-ID: that start's timeline from its journal
  vssh "sudo bash -s" >$EV/$1-journal.txt 2>&1 <<EOS
B=${2//-/}
echo "## the start \$B: first and last line"; journalctl -b \$B -o short-iso-precise --no-pager | sed -n '1p;\$p'
echo "## the timeline (kernel, greenboot, TuneD, the timer and the migration, the first login, user sessions)"
journalctl -b \$B -o short-monotonic --no-pager | grep -E 'Linux version|Finished greenboot-healthcheck|health-check passed|health-check failed|greenboot.*(fail|FAIL)|Started tuned|Failed to start tuned|tuned.service: start operation timed out|Started tuned-ppd|Starting tgos-verity-migrate|Started tgos-verity-migrate|Stopping tgos-verity-migrate|Stopped tgos-verity-migrate|tgos-verity-migrate.service: (Deactivated|Failed|Main process)|tgos-verity-migrate.*Consumed|tgos-verity-migrate\\[|tgos-verity-migrate.timer|Accepted publickey|Finished systemd-user-sessions|Startup finished|Reached target (multi-user|graphical|boot-complete)' | grep -vE '^ +(Module|#)' | head -60
echo "## tgos-failed-updates (greenboot's green check)"; journalctl -b \$B -o short-monotonic --no-pager | grep -E 'tgos-failed-updates|unfinalized|green script' | head -10
echo "## bootc and rpm-ostree calls, timeouts, core dumps"; journalctl -b \$B -o short-monotonic --no-pager | grep -E 'bootc|rpm-ostree\\[|TimeoutExpired|timed out|dumped core|Killing process' | grep -vE '^ +(Module|#)' | head -40
EOS
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
cd $SRC && [[ "$(git rev-parse HEAD)" == "$SHA" && -z "$(git status --porcelain)" ]] || { echo "!! $SRC is not a clean $SHA"; exit 1; }
podman image exists $TAG || { echo "!! no $TAG"; exit 1; }
for x in $CX $VC $WT; do [[ -r $x ]] || { echo "!! no $x"; exit 1; }; done
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "${VM:-tgos-dev}" 2>&1 | tail -1; rm -rf "$OUT" $W' EXIT

if [[ $PART == *A* ]]; then
useVM tgos-dev
step "A0. $TAG served as $ADDR (signed with the lab's test key); tgos-dev from m6-protected-0.1.8 switched to it"
lab/image-update-test.sh registry >/dev/null 2>&1
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:$TAG" "docker://$ADDR" || { echo "!! publish failed"; exit 1; }
Dg=$(skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'); echo "$ADDR serves $Dg" | tee $EV/A0-served.txt
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert m6-protected-0.1.8 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM lab/image-update-test.sh guest-trust >/dev/null 2>&1
vssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
o=$(vssh "s=\$(date +%s); sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3; echo \"bootc switch took \$(( \$(date +%s) - s )) s\"" 2>&1); echo "$o" | tee -a $EV/A0-served.txt
grep -q 'Queued for next boot' <<<"$o" || { echo "!! the switch was not queued"; exit 1; }
vssh 'sudo bash -s' <$CX >$EV/A0-before.txt 2>&1; vssh 'sudo grub2-editenv list' >>$EV/A0-before.txt 2>&1

step "A1. the first start of the new deployment (protected, the default entry): the watcher, a reboot while the walk runs"
b0=$(bootid); m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
for _ in $(seq 1200); do console_since $m | grep -q "reboot: Restarting system" && break; sleep 0.25; done
first_login A1 "$b0" || exit 1
B_A1=$(bootid); watch_start A1 A1
L=$(watch_wait A1 $m "reboot now|ended before|has ended|30 minutes" 1200); echo "$L"
if [[ $L == *"reboot now"* ]]; then shutdown_time A1 $m; else echo "!! A1: no reboot during the walk: $L"; [[ $L == *"ended before"* ]] && { BMODE=B1R; echo "run B will reboot during its walk (B1R)"; }
  L=$(watch_wait A1 $m "has ended|30 minutes" 1800); echo "$L"; b=$(bootid); m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
  for _ in $(seq 1200); do console_since $m | grep -q "reboot: Restarting system" && break; sleep 0.25; done; fi
console_since $m >$EV/A1-console.txt; m=$(mark)

step "A2. the next start (protected): the migration to its end, the power-profile switch during post-copy"
first_login A2 "$B_A1" || exit 1
B_A2=$(bootid); watch_start A2 A2
vssh "sudo journalctl -b ${B_A1//-/} -o short-monotonic --no-pager -u tgos-verity-migrate -u tgos-verity-migrate.timer -u e231-watch" >$EV/A1-migrate-journal.txt 2>&1
L=$(watch_wait A2 $m "has ended|30 minutes" 1800); echo "$L"
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; vssh 'systemd-analyze; systemctl is-system-running' >$EV/A2-analyze.txt 2>&1
vssh 'sudo bash -s' <$CX >$EV/A2-collect.txt 2>&1
journal_of A1 $B_A1; journal_of A2 $B_A2
console_since $m >$EV/A2-console.txt; m=$(mark)

step "A3. a protected start after the migration"
b=$(bootid); vssh 'sudo systemctl reboot' >/dev/null 2>&1
for _ in $(seq 1200); do console_since $m | grep -q "reboot: Restarting system" && break; sleep 0.25; done
first_login A3 "$b" || exit 1
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo bash -s' <$CX >$EV/A3-collect.txt 2>&1; grep -qx 'tgos.mode=protected' $EV/A3-collect.txt && grep -q 'verity=require' $EV/A3-collect.txt || echo "!! A3: not protected with verity=require"
grep -q 'lsattr flags: .*V' $EV/A3-collect.txt && grep -q 'tgos-deployment:composefs-verity:' $EV/A3-collect.txt || echo "!! A3: no V flag on the .cfs, or no composefs-verity word"
vssh 'sudo python3 -I - /sysroot/ostree' <$VC >$EV/A3-every-object.txt 2>&1; cut -c1-300 $EV/A3-every-object.txt; grep -q "regular objects: .*ENODATA" $EV/A3-every-object.txt && echo "!! A3: objects without fs-verity"
vssh 'for c in "ostree admin status" "bootc status --format=json" "rpm-ostree status"; do echo "######## timeout 60 $c"; sudo timeout 60 $c; r=$?; echo; echo "rc=$r"; done' >$EV/A3-status-commands.txt 2>&1; grep -E "^(#|rc=)" $EV/A3-status-commands.txt
vssh 'sudo grub2-editenv list' >$EV/A3-grubenv.txt 2>&1
vssh 'sudo tar -C /var/lib/e231-11 -cf - .' | { rm -rf $EV/A-watch; mkdir -p $EV/A-watch && tar -C $EV/A-watch -xf -; }; ls $EV/A-watch
vssh 'sudo rm -rf /var/lib/e231-11; echo "the watcher removed: $(ls /var/lib/e231-11 2>&1)"' | tee $EV/A3-watch-removed.txt
console_since $m >$EV/A3-console.txt
lab/vm-stop.sh "$VM" 2>&1 | tail -1; lab/vm-snapshot.sh "$VM" create e231-11-after-a 2>&1 | tail -1
fi

if [[ $PART == *B* ]]; then
step "B0. the LAB unattended ISO of $TAG (this checkout's lab/image-iso.sh, --out $OUT); a new VM e231-fix; the install"
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); [[ $f -ge 100 ]] || { echo "!! less than 100 GB free"; exit 1; }
useVM ${BVM:-e231-fix}; [[ -e $OUT || -d "$(vm_dir $VM)" ]] && { echo "!! $OUT or the VM $VM exists"; exit 1; }
mkdir -p $OUT; cp $LAB_IMAGES/tgos/lab-console-password $OUT/ && chmod 600 $OUT/lab-console-password
s=$(date +%s); EVID=$EV/B-iso-evidence bash lab/image-iso.sh --iso-unattended --image $TAG --out $OUT >$EV/B-image-iso.log 2>&1; rc=$?
echo "image-iso exit $rc after $(( $(date +%s) - s )) s"; [[ $rc == 0 ]] || exit 1; ISO=$(ls $OUT/*-LAB-unattended.iso | head -1); echo "ISO: $(basename $ISO), $(stat -c %s $ISO) bytes"
lab/vm-create.sh "$VM" --size 64G --mem 6144 --cpus 4 2>&1 | tail -2; grep "Successfully created" "$(vm_dir $VM)/logs/swtpm_setup.log" >$EV/B-swtpm-setup-created.txt
t0=$SECONDS; lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --cdrom "$ISO" 2>&1 | tail -1
while pgrep -f "process=tgos-$VM" >/dev/null && (( SECONDS - t0 < 3600 )); do sleep 10; done
pgrep -f "process=tgos-$VM" >/dev/null && { echo "!! the installer still runs after 60 minutes"; lab/vm-stop.sh "$VM" --force; exit 1; }
echo "the installer powered the VM off after $(( SECONDS - t0 )) s"; rm -rf "$OUT"

step "B1. the first start (MokManager, then the default entry): the watcher ($BMODE)"
m=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
python3 lab/mokmanager-enroll.py "$VM" --timeout 600 --transcript $EV/B1-mokmanager.serial 2>&1 | tail -2
first_login B1 none || exit 1
B_B1=$(bootid); watch_start B1 $BMODE
L=$(watch_wait B1 $m "reboot now|ended before|has ended|30 minutes" 1800); echo "$L"
if [[ $L == *"reboot now"* ]]; then shutdown_time B1 $m; console_since $m >$EV/B1-console.txt; m=$(mark)
  first_login B1b "$B_B1" || exit 1; B_B1b=$(bootid); watch_start B1b A2
  L=$(watch_wait B1b $m "has ended|30 minutes" 1800); echo "$L"; journal_of B1 $B_B1; B_B1=$B_B1b; fi
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; vssh 'systemd-analyze; systemctl is-system-running' >$EV/B1-analyze.txt 2>&1
vssh 'sudo bash -s' <$CX >$EV/B1-collect.txt 2>&1; journal_of B1-last $B_B1
console_since $m >>$EV/B1-console.txt; m=$(mark)

step "B2. a protected start after the migration; kernel_check.py"
b=$(bootid); vssh 'sudo systemctl reboot' >/dev/null 2>&1
for _ in $(seq 1200); do console_since $m | grep -q "reboot: Restarting system" && break; sleep 0.25; done
first_login B2 "$b" || exit 1
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo bash -s' <$CX >$EV/B2-collect.txt 2>&1; grep -qx 'tgos.mode=protected' $EV/B2-collect.txt && grep -q 'verity=require' $EV/B2-collect.txt || echo "!! B2: not protected with verity=require"
grep -q 'lsattr flags: .*V' $EV/B2-collect.txt && grep -q 'tgos-deployment:composefs-verity:' $EV/B2-collect.txt || echo "!! B2: no V flag on the .cfs, or no composefs-verity word"
vssh 'sudo python3 -I - /sysroot/ostree' <$VC >$EV/B2-every-object.txt 2>&1; cut -c1-300 $EV/B2-every-object.txt; grep -q "regular objects: .*ENODATA" $EV/B2-every-object.txt && echo "!! B2: objects without fs-verity"
vssh 'for c in "ostree admin status" "bootc status --format=json" "rpm-ostree status"; do echo "######## timeout 60 $c"; sudo timeout 60 $c; r=$?; echo; echo "rc=$r"; done' >$EV/B2-status-commands.txt 2>&1; grep -E "^(#|rc=)" $EV/B2-status-commands.txt
vssh 'sudo tee /var/tmp/e231-kernel_check.py >/dev/null' <$SRC/evidence/fixes/verity-unlocked/tools/kernel_check.py
vssh 'cd /var/tmp && sudo truncate -s 64M e231-kc.img && sudo mkfs.ext4 -q -O verity -b 4096 e231-kc.img && sudo mkdir -p e231-kc && sudo mount -o loop e231-kc.img e231-kc \
  && { sudo python3 -I e231-kernel_check.py /usr/libexec/tgos/tgos-verity-migrate e231-kc; echo "kernel_check.py exit $?"; }; sudo umount e231-kc; sudo rm -rf e231-kc e231-kc.img e231-kernel_check.py; echo "scratch filesystem removed: $(ls /var/tmp | grep -c e231)"' 2>&1 | tee $EV/B2-kernel-check.txt
vssh 'sudo tar -C /var/lib/e231-11 -cf - .' | { rm -rf $EV/B-watch; mkdir -p $EV/B-watch && tar -C $EV/B-watch -xf -; }; ls $EV/B-watch
vssh 'sudo rm -rf /var/lib/e231-11; echo "the watcher removed: $(ls /var/lib/e231-11 2>&1)"' | tee $EV/B2-watch-removed.txt
console_since $m >$EV/B2-console.txt
lab/vm-stop.sh "$VM" 2>&1 | tail -1
fi
trap - EXIT; rm -rf "$OUT" $W
echo "##### e231-11 done $(date -u +%T)"
