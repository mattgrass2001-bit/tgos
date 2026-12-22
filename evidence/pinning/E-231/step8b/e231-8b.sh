#!/usr/bin/bash
# E-231 step 8b (VIRTUAL, the lab VM's software TPM only): PR 167's head c4ebea4 (the D-115 change as built: systemd's measured-OS mode off,
# PCR 11 barriers forced on protected starts, the pin only once the deployment's .ostree.cfs has fs-verity, tgos-verity-migrate).
#   1. the image built with podman build --network=none (the base's signature checked against ghcr.io first, lab/bases.sh) from the lab clone's worktree at c4ebea4 (that commit's lab/image-build.sh), tagged localhost/tgos:pin-c4ebea4
#   2. served signed as registry.tgos.lab:5000/tgos:e231c4; tgos-dev from m6-protected-0.1.8 switched to it; before the first start of the
#      new deployment: the TPM's persistent handles and NV indexes
#   3. the first start, protected, before any migration: does it come up, PCR 11, the handles, tgos-verity-migrate
#   4. the migration finishing (the unit's end, its time), ex-integrity.fsverity, the V flag on .ostree.cfs
#   5. a protected start after it: verity=require, PCR 11 and PCR 0-7, 9 replays, the measured-OS units skipped, the handles
#   6. a General start: PCR 11 and the units
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
SRC=/srv/tgos-lab/work/e231c-src; SHA=c4ebea402c5678a32bb330fcb064937e771ced20; TAG=localhost/tgos:pin-c4ebea4
VM=tgos-dev; REG=registry.tgos.lab:5000; ADDR=$REG/tgos:e231c4; KEYS="$LAB_KEYS/image-signing"
EV=/srv/tgos-lab/work/e231-evidence/step8b; CB=/srv/tgos-lab/run/e231-collect8b.sh; SER=$LAB_VMS/$VM/logs/serial.log
mkdir -p $EV/build
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() { local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
mark() { stat -c %s "$SER"; }
console_since() { tail -c +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
collect() { gssh 'sudo bash -s' <"$CB" >$EV/$1.txt 2>&1; echo "--- $1.txt:"; cat $EV/$1.txt | cut -c1-220; }
restart() {  # LABEL [next_entry]: a restart (into next_entry if given); 0 if a new start answers within 10 minutes
  local b0 m; b0=$(bootid); m=$(mark)
  [[ $# -gt 1 ]] && gssh "sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=$2; sudo mount -o remount,ro /boot" >/dev/null 2>&1
  gssh 'sudo systemctl reboot' >/dev/null 2>&1
  if wait_new_boot "$b0" 120; then gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; console_since $m >$EV/$1-console.txt; return 0; fi
  console_since $m >$EV/$1-console.txt; python3 lab/vm-display.py "$VM" shot $EV/$1-screen.png 2>&1 | tail -1
  echo "!! $1: no new start within 10 minutes; the console's end:"; tail -25 $EV/$1-console.txt; return 1
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "1. the build of $SHA"
cd $SRC && [[ "$(git rev-parse HEAD)" == "$SHA" && -z "$(git status --porcelain)" ]] || { echo "!! $SRC is not a clean $SHA"; exit 1; }
s=$(date +%s); bash lab/image-build.sh --tag $TAG --evidence $EV/build >$EV/build/build.log 2>&1; rc=$?
echo "image-build exit $rc after $(( $(date +%s) - s )) s"; tail -4 $EV/build/build.log | cut -c1-200; [[ $rc == 0 ]] || exit 1
podman run --rm --network=none --entrypoint /usr/bin/sh $TAG -c 'echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img; cat /usr/lib/ostree/prepare-root.conf; grep -rh "tpm2_measured_os\|tgos.mode" /usr/lib/bootc/kargs.d/ | head -5; ls /usr/share/tgos/build/' 2>&1 | tee $EV/build/image-facts.txt
cd /srv/tgos-lab/work/dev-checkout

step "2. served as $ADDR; tgos-dev from m6-protected-0.1.8 switched to it"
lab/image-update-test.sh registry >/dev/null 2>&1
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:$TAG" "docker://$ADDR" || { echo "!! publish failed"; exit 1; }
D=$(skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'); echo "$ADDR serves $D"
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert m6-protected-0.1.8 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM lab/image-update-test.sh guest-trust >/dev/null 2>&1
gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
o=$(gssh "s=\$(date +%s); sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3; echo \"bootc switch took \$(( \$(date +%s) - s )) s\"" 2>&1); echo "$o"
grep -q 'Queued for next boot' <<<"$o" || { echo "!! the switch was not queued"; exit 1; }
collect 2-before-the-first-start

step "3. the first start of the new deployment, protected (the default entry), before any migration"
restart 3-first-protected || exit 1
collect 3-first-protected
b=$(gssh 'sudo bootc status --format=json' | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["imageDigest"])'); echo "booted: $b" | tee -a $EV/3-first-protected.txt
[[ $b == "$D" ]] || { echo "!! 3: booted $b, not $D"; exit 1; }
grep -q 'tgos.mode=protected' $EV/3-first-protected.txt || { echo "!! 3: not the protected entry"; exit 1; }

step "4. the migration: tgos-verity-migrate.service to its end (up to 30 minutes)"
t0=$(date +%s)
st=""; for _ in $(seq 360); do st=$(gssh 'systemctl show -p ActiveState --value tgos-verity-migrate.service' 2>/dev/null); [[ $st == inactive || $st == failed ]] && break; sleep 5; done
gssh 'systemctl show -p ActiveState,Result,ExecMainStatus,ExecMainStartTimestamp,ExecMainExitTimestamp tgos-verity-migrate.service; sudo journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | tail -20; grep -A2 "^\[ex-integrity\]" /sysroot/ostree/repo/config; t=$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"); lsattr $(readlink -f /sysroot$t)/.ostree.cfs' 2>&1 | tee $EV/4-migration.txt
echo "waited $(( $(date +%s) - t0 )) s after the first start's collect; the unit's state: '$st'"
[[ $st == inactive ]] && grep -qE '^[^ ]*V[^ ]* ' $EV/4-migration.txt || { echo "!! 4: the migration did not finish (state '$st', or no V flag on .ostree.cfs); no step 5"; exit 1; }

step "5. a protected start after the migration"
restart 5-protected-after || exit 1
collect 5-protected-after
grep -q 'tgos.mode=protected' $EV/5-protected-after.txt && grep -q 'verity=require' $EV/5-protected-after.txt || echo "!! 5: not a protected start with verity=require"

step "6. a General start"
restart 6-general tgos-general-0 || exit 1
collect 6-general
grep -q 'tgos.mode=general' $EV/6-general.txt || echo "!! 6: not the General entry"
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e231-8b done $(date -u +%T)"
