#!/usr/bin/bash
# ki60.sh N 'WORDS' 'CHECK COMMANDS (guest, root)' : one boot of tgos-dev (from snapshot m6-protected-0.1.8) with the General line plus WORDS
set -u; cd /work/tgos
N=$1; WORDS=$2; CHECKS=$3; VM=tgos-dev; S=/srv/tgos-lab/vms/$VM/run/serial.sock
g() { lab/vm-ssh.sh $VM "$@"; }
echo "===== KI-60 case $N: words [$WORDS] $(date -u +%FT%TZ)"
lab/vm-stop.sh $VM --force >/dev/null 2>&1 || true
lab/vm-snapshot.sh $VM revert m6-protected-0.1.8 2>&1 | tail -1
lab/vm-start.sh $VM --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
g 'timeout 300 systemctl is-system-running --wait' >/dev/null 2>&1 || true
echo "--- running before: $(g 'tgos --version; grep -o "tgos.mode=[a-z]*" /proc/cmdline' 2>&1 | tr '\n' ' ')"
g 'sudo bash -s' "$N" "$(printf %s "$WORDS" | base64 -w0)" < /srv/tgos-lab/run/ki60-guest.sh 2>&1
OLD=$(g 'cat /proc/sys/kernel/random/boot_id')
from=$(stat -c %s /srv/tgos-lab/vms/$VM/logs/serial.log)
g 'sudo systemctl reboot' >/dev/null 2>&1 || true
up=""; for i in $(seq 1 60); do sleep 5; NEW=$(g 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true); [[ -n "$NEW" && "$NEW" != "$OLD" ]] && { up=1; break; }; done
if [[ -n "$up" ]]; then
  echo "--- the boot with the words came up (ssh, after $((i*5)) s)"
  g "sudo bash -c $(printf %q "set +e; echo '--- /proc/cmdline'; cat /proc/cmdline; echo '--- measured (PCR 8, kernel_cmdline events)'; tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements 2>/dev/null | grep -o 'kernel_cmdline: .*' ; echo '--- checks'; $CHECKS; echo '--- tgos status (K-6, verdict)'; tgos status --json > /run/st.json; python3 -c 'import json; d=json.load(open(\"/run/st.json\")); print(\"verdict:\", d[\"verdict\"][\"state\"], \"failing:\", d[\"verdict\"][\"failing\"]); [print(c[\"id\"], c[\"status\"], c[\"detail\"]) for c in d[\"checks\"] if c[\"id\"] in (\"K-6\",\"PM-1\",\"MB-3\")]'")" 2>&1
  [[ -n "${SHOT:-}" ]] && { echo "--- the screen: $SHOT"; python3 lab/vm-display.py $VM $SHOT 2>&1 | tail -3; }
else
  echo "--- no ssh within 300 s: the serial console"
  python3 /srv/tgos-lab/run/serial-cmd.py $S 120 'cat /proc/cmdline' 'echo PID1=$(readlink /proc/1/exe) SHELL_PID=$$ ROOT=$(stat -c %m / 2>/dev/null)' 'ls /sysroot 2>/dev/null | head -3; findmnt -n -o SOURCE,TARGET / /sysroot 2>/dev/null' 'systemctl --no-pager is-system-running 2>&1 | head -1' 2>&1
  echo "--- serial log of this boot (the end)"; tail -c +$((from+1)) /srv/tgos-lab/vms/$VM/logs/serial.log | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x07]*\x07//g' | tr -d '\r' | grep -a -E "Kernel command line|dracut|Breakpoint|emergency|switch|init=|sh-|#" | tail -25
fi
lab/vm-stop.sh $VM --force 2>&1 | tail -1
echo "===== end of case $N $(date -u +%FT%TZ)"
