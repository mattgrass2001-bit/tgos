#!/usr/bin/bash
# E-207 (VIRTUAL): Fedora's grub-boot-success.timer with and without PR 123's drop-in (E-227, D-113, KI-117), one run per case, in the lab VM
# tgos-dev (snapshot m6-protected-0.1.8, whose /boot is writable: E-204's greenboot said "already rw"). The images are served signed with the
# lab's update key at the lab registry, as lab/count-starts-test.sh does, and the VM follows them with bootc switch.
#   A  localhost/tgos:pr123-587ee61 (the drop-in)       B  localhost/tgos:dev-bca03ec (no drop-in, the control)
# Each case: as root `grub2-editenv - set boot_success=0`; end every login of the lab user and wait until its user manager has stopped; log in
# over ssh and stay 200 s; then, in that same login, the timer's and the service's state, `journalctl --user -u grub-boot-success.service` and
# `grub2-editenv list`; then boot_success is set back to what greenboot left.
# Run 2 (after run 1, e207-run1.sh): the VM's /boot is mounted read-only (its /etc/fstab says `ro`, as bootc install writes it), so run 1
# could not write boot_success=0. Each case now remounts /boot read-write as root for the setting (as greenboot does for its own writes)
# and leaves it so (rw), or puts it back to read-only before the login (ro); afterwards /boot is read-only again, as the VM had it.
#   A (drop-in, /boot rw)   B (no drop-in, /boot rw)   B-ro (no drop-in, /boot read-only as installed)
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u   # lib.sh sets -e; this script judges each step itself
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144   # vm-start.sh: the VM may take 6 GB of the lab's 8 GB, no more (review F7)
VM=tgos-dev; FROM=m6-protected-0.1.8; REG=registry.tgos.lab:5000; KEYS="$LAB_KEYS/image-signing"   # case A at $REG/tgos:e207-a, B at $REG/tgos:e207-b (review F0)
trap 'echo; echo "RESULT: FAIL (the run stopped early)"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
DROPIN=/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
pass=0; fail=0; ok() { echo "+++ ok: $*"; pass=$((pass+1)); }; bad() { echo "+++ FAILED: $*"; fail=$((fail+1)); }
wait_ssh() { for _ in $(seq 60); do gssh true >/dev/null 2>&1 && return 0; sleep 5; done; return 1; }
publish() {  # IMAGE ADDR: serve IMAGE at ADDR, signed with the lab update key; prints the digest
  local ADDR=$2
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:$1" "docker://$ADDR" >&2 || return 1
  skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'
}
follow() {  # IMAGE ADDR: publish it at ADDR, switch the VM to ADDR, restart, wait until the start has ended (greenboot's check included)
  local ADDR=$2 d; d=$(publish "$1" "$ADDR") || { bad "$1 cannot be published"; return 1; }; echo "--- $ADDR serves $1: $d"
  gssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -2" 2>&1 || true
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true; sleep 20; wait_ssh || { bad "no ssh after the restart"; return 1; }
  gssh 'echo "system: $(timeout 300 systemctl is-system-running --wait)"; sudo bootc status --format=json | python3 -I -c "import json, sys; b = json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"]; print(\"booted:\", b[\"image\"][\"image\"], b[\"imageDigest\"])"; systemctl show -p ActiveState -p Result greenboot-healthcheck.service | tr "\n" " "; echo' 2>&1
  local r; r=$(gssh "sudo bootc status --format=json" 2>/dev/null | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["imageDigest"])' 2>/dev/null)
  if [[ "$r" == "$d" ]]; then ok "the VM runs $1 ($d)"; else bad "the VM runs ${r:-?}, not $1 ($d)"; return 1; fi
}
run_case() {  # NAME EXPECT(0|1) BOOT(rw|ro)
  step "case $1: boot_success=0, then a login of the lab user that stays 200 s"
  local o; o=$(gssh 'sudo grub2-editenv list | grep -E "^boot_(success|counter|indeterminate)="; echo "user manager: $(systemctl is-active user@$(id -u).service)"' 2>&1); echo "--- before: $o"
  ORIG=$(sed -n 's/^.*boot_success=\([0-9]*\).*$/\1/p' <<<"$o" | head -1); echo "--- greenboot left boot_success=${ORIG:-(not set)}"
  gssh "sudo mount -o remount,rw /boot && sudo grub2-editenv - set boot_success=0 && sudo grub2-editenv list | grep -E '^boot_'; [ $3 = ro ] && sudo mount -o remount,ro /boot; echo \"/boot for the login: \$(findmnt -no OPTIONS /boot)\"" 2>&1
  echo "--- no login for 40 s, so that the lab user's manager stops (logind's UserStopDelaySec is 10 s)"; sleep 40
  echo "--- the login (its first lines show that its user manager is new):"
  o=$(gssh 'T0=$(date +%s); echo "login epoch $T0 ($(date -u +%T))"
    echo "user manager started: $(systemctl show -p ActiveEnterTimestampMonotonic --value user@$(id -u).service) us after boot; now: $(cut -d" " -f1 /proc/uptime) s"
    echo "timer at login: ActiveState=$(systemctl --user show -p ActiveState --value grub-boot-success.timer) LastTrigger=[$(systemctl --user show -p LastTriggerUSec --value grub-boot-success.timer)]"
    echo "grubenv at login: $(sudo grub2-editenv list | grep -E "^boot_success=")"; echo "/boot at login: $(findmnt -no OPTIONS /boot)"
    sleep 200
    echo "after 200 s, at $(date -u +%T):"
    echo "timer: LastTrigger=[$(systemctl --user show -p LastTriggerUSec --value grub-boot-success.timer)]"
    systemctl --user show grub-boot-success.service -p ActiveState -p Result -p ConditionResult -p ConditionTimestamp -p ExecMainStartTimestamp -p ExecMainStatus | sed "s/^/service: /"
    echo "/boot after: $(findmnt -no OPTIONS /boot)"
    echo "--- journalctl --user -u grub-boot-success.service --since @$T0:"; journalctl --user -u grub-boot-success.service --since "@$T0" --no-pager -o short-iso
    echo "--- grub2-editenv list:"; sudo grub2-editenv list | grep -E "^boot_"' 2>&1); echo "$o"
  grep -q "^timer at login: ActiveState=active LastTrigger=\[\]" <<<"$o" && ok "$1: at the login the timer was waiting and had not run" || bad "$1: the timer was not fresh at the login"
  grep -qx "grubenv at login: boot_success=0" <<<"$o" && ok "$1: boot_success=0 when the login began" || bad "$1: boot_success was not 0 when the login began"
  grep -q "^timer: LastTrigger=\[[A-Z][a-z][a-z] " <<<"$o" && ok "$1: the timer fired during the login" || bad "$1: the timer did not fire during the login"
  local J; J=$(sed -n '/^--- journalctl --user/,/^--- grub2-editenv list:/p' <<<"$o"); local G; G=$(sed -n '/^--- grub2-editenv list:/,$p' <<<"$o")
  if [[ $3 == ro ]]; then
    grep -qE "^service: ExecMainStartTimestamp=[A-Z]" <<<"$o" && ok "$1: the service started (no drop-in)" || bad "$1: the service did not start"
    grep -qx "boot_success=0" <<<"$G" && ok "$1: boot_success=0 after the login: with /boot read-only the service could not write it" || bad "$1: boot_success is not 0 after the login"
  elif [[ $2 == 0 ]]; then
    grep -qF -e "skipped, unmet condition check ConditionPathExists=!/usr/libexec/greenboot/greenboot" -e "skipped because of an unmet condition check (ConditionPathExists=!/usr/libexec/greenboot/greenboot)" <<<"$J" \
      && ok "$1: this login's journal says the service was skipped (ConditionPathExists=!/usr/libexec/greenboot/greenboot)" || bad "$1: no skip line in this login's journal"
    grep -q "^service: ConditionResult=no" <<<"$o" && grep -qE "^service: ConditionTimestamp=[A-Z]" <<<"$o" && ok "$1: systemd checked the condition (ConditionResult=no, with a time)" || bad "$1: no condition check with a time"
    grep -qx "boot_success=0" <<<"$G" && ok "$1: boot_success=0 after the login" || bad "$1: boot_success is not 0 after the login"
  else
    grep -q "Finished grub-boot-success.service" <<<"$J" && ok "$1: this login's journal says the service ran" || bad "$1: no 'Finished grub-boot-success.service' in this login's journal"
    grep -qE "^service: ExecMainStartTimestamp=[A-Z]" <<<"$o" && grep -q "^service: Result=success" <<<"$o" && ok "$1: the service started and succeeded" || bad "$1: the service did not start or did not succeed"
    grep -qx "boot_success=1" <<<"$G" && ok "$1: boot_success=1 after the login (the timer wrote it)" || bad "$1: boot_success is not 1 after the login"
  fi
  if [[ -n "$ORIG" ]]; then gssh "sudo mount -o remount,rw /boot && sudo grub2-editenv - set boot_success=$ORIG && sudo grub2-editenv list | grep -E '^boot_'; sudo mount -o remount,ro /boot; findmnt -no OPTIONS /boot" 2>&1
  else gssh 'sudo mount -o remount,rw /boot && sudo grub2-editenv - unset boot_success; sudo grub2-editenv list | grep -E "^boot_"; sudo mount -o remount,ro /boot; findmnt -no OPTIONS /boot' 2>&1; fi
  echo "--- boot_success set back to ${ORIG:-(not set)}, /boot read-only again"
}

step "the images"
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs: one VM at a time"; exit 1; }
for t in pr123-587ee61 dev-bca03ec; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{.Created.UTC}}') drop-in: $(podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos:$t -c "test -f $DROPIN && echo yes || echo no")"; done
lab/image-update-test.sh registry >/dev/null

step "tgos-dev from the snapshot $FROM, with the lab's rule for $REG/tgos and without its daily timer"
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert "$FROM" 2>&1 | tail -1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM lab/image-update-test.sh guest-trust
gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'

step "case A's image: localhost/tgos:pr123-587ee61"
follow localhost/tgos:pr123-587ee61 "$REG/tgos:e207-a" || exit 1
o=$(gssh "cat $DROPIN 2>&1 | grep -v '^#'; ls -l /usr/libexec/greenboot/greenboot; rpm -q greenboot grub2-tools; echo '--- /boot:'; grep -E '[[:space:]]/boot[[:space:]]' /etc/fstab; findmnt -no SOURCE,FSTYPE,OPTIONS /boot; echo '--- linger:'; loginctl show-user \$(id -un) -p Linger 2>&1; systemctl --global is-enabled grub-boot-success.timer" 2>&1); echo "$o"
grep -q "^ConditionPathExists=!/usr/libexec/greenboot/greenboot" <<<"$o" && ok "A: the running image has the drop-in" || bad "A: no drop-in in the running image"
echo "--- /boot as the VM mounts it: $(sed -n '/^--- \/boot:/,/^--- linger:/p' <<<"$o" | sed -n 3p)"
run_case A 0 rw

step "case B's image: localhost/tgos:dev-bca03ec (the control)"
follow localhost/tgos:dev-bca03ec "$REG/tgos:e207-b" || exit 1
o=$(gssh "ls $DROPIN 2>&1; findmnt -no SOURCE,FSTYPE,OPTIONS /boot" 2>&1); echo "$o"
grep -q "No such file" <<<"$o" && ok "B: the running image has no drop-in" || bad "B: the drop-in is there"
run_case B 1 rw
run_case B-ro 1 ro

trap - EXIT
echo; echo "RESULT: $( ((fail == 0)) && echo PASS || echo FAIL) ($pass passed, $fail failed)"
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e207 done $(date -u +%T)"
