#!/usr/bin/bash
# vectors.sh OUT : genuine attestation vectors of tgos-dev at its snapshot m6-protected-0.1.8, in Protected Gaming Mode and in General mode
# (lab/guest/capture-vectors.sh, as lab/image-validate.sh's capture() does), into OUT/tgos-dev-protected and OUT/tgos-dev-general. VIRTUAL.
set -u; cd /work/tgos; OUT=$1; VM=tgos-dev; g() { lab/vm-ssh.sh $VM "$@"; }
cap() { local d="$OUT/tgos-dev-$1"; rm -rf "$d"; mkdir -p "$d"
  g "sudo bash -s" < lab/guest/capture-vectors.sh > "$OUT/capture-$1.txt" 2>&1 || { echo "capture $1 failed"; tail -5 "$OUT/capture-$1.txt"; return 1; }
  g "sudo tar -C /tmp/tgos-vectors -cf - ." | tar -C "$d" -xf -
  echo "vectors ($1): $(ls "$d" | wc -l) files (checkquote: $(cat "$d/checkquote.result" 2>/dev/null)); /proc/cmdline mode: $(g 'grep -o "tgos.mode=[a-z]*" /proc/cmdline'); kernel $(g 'uname -r'); image $(g 'sudo bootc status --format=json' | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["version"])')"; }
lab/vm-stop.sh $VM --force >/dev/null 2>&1 || true
lab/vm-snapshot.sh $VM revert m6-protected-0.1.8 2>&1 | tail -1
lab/vm-start.sh $VM --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
g 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
g "ls -l /usr/lib/greenboot/green.d/50-tgos-failed-updates; echo \"--- greenboot in this start:\"; journalctl -b -o short-iso --no-pager | grep -iE \"50-tgos-failed-updates|green.d|Running Green|greenboot.*(health|success)\" | tail -8" 2>&1
cap protected
OLD=$(g 'cat /proc/sys/kernel/random/boot_id'); g 'sudo tgos mode general --reboot' >/dev/null 2>&1 || true
for i in $(seq 90); do sleep 5; NEW=$(g 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true); [[ -n "$NEW" && "$NEW" != "$OLD" ]] && break; done
g 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
cap general
lab/vm-stop.sh $VM 2>&1 | tail -1
