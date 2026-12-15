#!/usr/bin/env bash
# /dev/uhid in a lab VM with each of the three rules, a restart before each: uhid-vm.sh REPO VM "none base tgos" (the VM's /root/rules holds the files, see uhid-guest.sh)
REPO=${1:?}; VM=${2:?}; bad=0
s() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
boot() { s cat /proc/sys/kernel/random/boot_id 2>/dev/null; }
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: lab VM $VM ($(s systemd-detect-virt)), made from the 0.1.7 disk image"
for who in $3; do
  s sudo bash /root/rules/uhid-guest.sh put "$who"; old=$(boot); s sudo systemctl reboot >/dev/null 2>&1
  for _ in $(seq 150); do sleep 4; new=$(boot); [[ -n "$new" && "$new" != "$old" ]] && break; done
  [[ -n "$new" && "$new" != "$old" ]] || { echo "the VM did not come back"; bad=1; break; }
  echo; s sudo bash /root/rules/uhid-guest.sh try "$who" || bad=1
done
echo; [[ $bad == 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
