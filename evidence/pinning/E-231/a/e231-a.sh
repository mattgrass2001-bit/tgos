#!/usr/bin/bash
# E-231 A (VIRTUAL): a protected boot of the pinning prototype's deployment WITHOUT the fs-verity migration, as a PC would meet it after
# this update. tgos-dev from m6-protected-0.1.8 switches to registry.tgos.lab:5000/tgos:e231 (pin-d1476ef, signed with the lab key), with
# GRUB's next_entry set to the new General entry; the shutdown finalizes; an offline snapshot e231-switched is taken (B starts from it).
# Then: the start from the snapshot is General (next_entry); from there an ordinary restart takes the default entry, the new protected one.
# The console (serial.log) is kept; if ssh does not come up within 10 minutes, the screen is pictured and the way back is tried.
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; FROM=m6-protected-0.1.8; REG=registry.tgos.lab:5000; ADDR=$REG/tgos:e231; KEYS="$LAB_KEYS/image-signing"
EV=/srv/tgos-lab/work/e231-evidence; CB=$EV/../e231-collect-boot.sh; IMAGE=localhost/tgos:pin-d1476ef; SER=$LAB_VMS/$VM/logs/serial.log
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
wait_ssh() { local n=${1:-60}; for _ in $(seq $n); do gssh true >/dev/null 2>&1 && return 0; sleep 5; done; return 1; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() {  # OLD-BOOT-ID [TRIES]: ssh answers from a boot other than OLD (a stale answer of the shutting-down boot does not count)
  local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
collect() { gssh 'sudo bash -s' <"$CB" >"$EV/$1.txt" 2>&1; echo "--- collect-boot.sh -> $1.txt:"; cat "$EV/$1.txt"; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs: one VM at a time"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
mkdir -p $EV/a
# the registry runs inside a job's unit and stops with it: start it for this job (its store keeps the tag e231 of steps 2-4)
lab/image-update-test.sh registry >/dev/null 2>&1

step "the VM from $FROM; the switch to $ADDR"
D=$(skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'); echo "$ADDR serves: $D (pin-d1476ef, published in steps 2-4)"
[[ $D == sha256:* ]] || { echo "!! $ADDR is not served: nothing was switched"; exit 1; }
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" delete e231-switched 2>/dev/null | tail -1
lab/vm-snapshot.sh "$VM" revert "$FROM" 2>&1 | tail -1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM lab/image-update-test.sh guest-trust >/dev/null 2>&1
gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
o=$(gssh "s=\$(date +%s); sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3; echo \"bootc switch took \$(( \$(date +%s) - s )) s\"" 2>&1); echo "$o"
grep -q 'Queued for next boot' <<<"$o" || { echo "!! the switch did not queue $ADDR: no snapshot is taken"; exit 1; }
gssh 'sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=tgos-general-0 && sudo grub2-editenv list | grep -E "^(next_entry|boot_)"; sudo mount -o remount,ro /boot' 2>&1
lab/vm-stop.sh "$VM" 2>&1 | tail -1
lab/vm-snapshot.sh "$VM" create e231-switched 2>&1 | tail -1

step "A: the start from the snapshot (General, next_entry), then an ordinary restart into the default entry"
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
o=$(gssh 'timeout 300 systemctl is-system-running --wait; cat /proc/cmdline | grep -o "tgos.mode=[a-z]*"; sudo grub2-editenv list | grep -E "^(next_entry|boot_|saved)"; sudo bootc status --format=json | python3 -I -c "import json,sys; print(\"booted image:\", json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"][\"imageDigest\"])"' 2>&1); echo "$o"
grep -q 'tgos.mode=general' <<<"$o" && grep -q "booted image: $D" <<<"$o" || { echo "!! the start from the snapshot is not the General entry of $D"; exit 1; }
gssh 'sudo sh -c "for f in /boot/loader/entries/*.conf; do echo \"## \$f: \$(grep ^title \$f | cut -c7-)\"; grep -o \"systemd.tpm2_measured_os=[0-9]\|tgos.mode=[a-z]*\" \$f | tr \"\\n\" \" \"; echo; done"' 2>&1
B0=$(bootid); L0=$(wc -l <"$SER"); t0=$(date +%s)
gssh 'sudo systemctl reboot' >/dev/null 2>&1
echo "--- the restart began at $(date -u +%T); waiting up to 10 minutes for ssh"
if wait_new_boot "$B0" 120; then
  echo "A: ssh is up after $(( $(date +%s) - t0 )) s, boot id changed"
  gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; echo "A: running after $(( $(date +%s) - t0 )) s"
  collect a/protected-first-boot
  gssh 'cat /proc/cmdline; echo; systemd-analyze 2>&1 | head -2; sudo journalctl -b -o short-monotonic --no-pager | grep -iE "verity|composefs|tgos-pin|tgos-measure|prepare-root|pcrextend|pcrphase|emergency|greenboot" | head -60; echo "--- grubenv:"; sudo grub2-editenv list | grep -E "^(boot_|next_entry|saved)"; echo "--- failed units:"; systemctl --failed --no-legend' 2>&1 | tee $EV/a/journal-excerpt.txt
else
  echo "A: no ssh within 10 minutes ($(( $(date +%s) - t0 )) s): the console's last 120 lines:"
  tail -n +$((L0+1)) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' | tail -120
  python3 lab/vm-display.py "$VM" shot $EV/a/screen-after-10-minutes.png 2>&1 | tail -1
fi
tail -n +$((L0+1)) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' >$EV/a/serial-of-the-protected-boot.txt
echo "--- the console of this boot: $(wc -l <$EV/a/serial-of-the-protected-boot.txt) lines; lines about verity, composefs, the pin, emergency:"
grep -iE "verity|composefs|tgos-pin|tgos-measure|prepare-root|emergency|Failed|pcrphase|tgos-deployment" $EV/a/serial-of-the-protected-boot.txt | head -60
trap - EXIT
if [[ $(bootid) && $(bootid) != "$B0" ]]; then lab/vm-stop.sh "$VM" 2>&1 | tail -1
else echo "A: the VM is LEFT RUNNING for the way back by hand (boot menu, older entry); the unit runs with KillMode=process, so it outlives this script"; fi
echo "##### e231-a done $(date -u +%T)"
