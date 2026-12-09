#!/usr/bin/env bash
# M4 mechanism experiment: does dropping CAP_SYS_RAWIO from PID 1's capability bounding set
# (image/files/usr/libexec/tgos/tgos-protected-hardening) close the runtime IOMMU downgrade gap (security suite N-11)
# for root? Throw-away Fedora 45 Cloud VM (overlay on the verified base image; same systemd 262 / Fedora 45 userspace
# as the TGOS image), Secure Boot on, vTPM, emulated VT-d. Installs the REAL image files, then:
# baseline (gap reproduced) -> protected boot (attack refused, self-test, ordering, undo attempt) -> general boot.
# The TGOS image itself is validated in M5 (lab/tgos-vm-*.sh); this is the mechanism proof that chose the design.
#
#   lab/image-hardening-experiment.sh > evidence/M4/iommu-lock-experiment-fc45.txt
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
L=$REPO/lab
VM=m4-capbset
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
reboot_wait() {
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  sleep 8
  for i in $(seq 60); do gssh true >/dev/null 2>&1 && { echo "ssh back after ~$((8 + i * 3))s"; return 0; }; sleep 3; done
  echo "VM did not come back"; tail -30 /srv/tgos-lab/vms/$VM/logs/serial.log; return 1
}
ATTACK='set -u
dev=""; for d in /sys/bus/pci/devices/*; do [ "$(cat $d/vendor)" = 0x1af4 ] && [ "$(cat $d/device)" = 0x1044 ] && dev=${d##*/}; done
[ -n "$dev" ] || { echo "no virtio-rng"; exit 0; }
grp=$(basename "$(readlink /sys/bus/pci/devices/$dev/iommu_group)")
drv=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver)")
echo "device=$dev (virtio-rng) group=$grp driver=$drv type_before=$(cat /sys/kernel/iommu_groups/$grp/type)"
echo "$dev" > /sys/bus/pci/devices/$dev/driver/unbind; echo "unbind rc=$?"
echo identity > /sys/kernel/iommu_groups/$grp/type; echo "write identity (root shell) rc=$?"
echo "type_after=$(cat /sys/kernel/iommu_groups/$grp/type)"
systemd-run --quiet --wait --pipe --collect sh -c "grep CapBnd /proc/self/status; echo identity > /sys/kernel/iommu_groups/$grp/type; echo \"write identity (systemd-run, new process of PID 1) rc=\$?\""
echo "type_after_systemd_run=$(cat /sys/kernel/iommu_groups/$grp/type)"
echo DMA > /sys/kernel/iommu_groups/$grp/type 2>/dev/null; echo "$dev" > /sys/bus/pci/drivers/$drv/bind; echo "restored: type=$(cat /sys/kernel/iommu_groups/$grp/type) driver=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver)")"'
STATE='echo "cmdline: $(cat /proc/cmdline)"; echo "lockdown: $(cat /sys/kernel/security/lockdown)"
echo "PID 1 $(grep CapBnd /proc/1/status)"; echo "root shell (sudo) $(grep CapBnd /proc/self/status)"
echo "usermodehelper/bset: $(cat /proc/sys/kernel/usermodehelper/bset | tr "\t" " ")"
echo "systemd-udevd $(grep CapBnd /proc/$(pidof systemd-udevd)/status)"
capsh --decode=$(awk "/^CapBnd/ {print \$2}" /proc/self/status) 2>/dev/null | tr "," "\n" | grep -c . | sed "s/^/capabilities in root shell bounding set: /"
echo "iommu groups: $(ls /sys/kernel/iommu_groups | wc -l), types: $(cat /sys/kernel/iommu_groups/*/type | sort | uniq -c | tr "\n" " ")"
echo "dev.tty.ldisc_autoload=$(cat /proc/sys/dev/tty/ldisc_autoload)"
echo "system state: $(systemctl is-system-running)"; systemctl --failed --no-legend | sed "s/^/failed: /"
systemd-analyze 2>/dev/null | head -1'

SCAN='for p in /proc/[0-9]*; do [ -e $p/exe ] || continue; b=$(awk "/^CapBnd/ {print \$2}" $p/status 2>/dev/null); [ -n "$b" ] || continue; (( (16#$b >> 17) & 1 )) && echo "still has CAP_SYS_RAWIO: ${p##*/} $(cat $p/comm)"; done; echo scan-done'

step "create + boot VM $VM (Fedora-Cloud-Base-Generic-45-1.4 overlay, cloud-init, 3 GiB, 2 vCPU, SB on, vTPM, VT-d)"
"$L/vm-stop.sh" "$VM" --force >/dev/null 2>&1; rm -rf "/srv/tgos-lab/vms/$VM"
"$L/vm-create.sh" "$VM" --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 3072 --cpus 2 --size 12G 2>&1 | tail -2
"$L/vm-start.sh" "$VM" --wait-ssh 240 2>&1 | tail -2 || exit 1
gssh 'cat /etc/os-release | grep PRETTY; rpm -q systemd kernel-core'

step "enable DMA translation (intel_iommu=on iommu.passthrough=0 iommu.strict=1), reboot"
gssh 'sudo grubby --update-kernel=ALL --args="intel_iommu=on iommu.passthrough=0 iommu.strict=1"' 2>&1
reboot_wait || exit 1

step "BASELINE (no TGOS unit): state"
gssh 'sudo bash -s' <<<"$STATE"
step "BASELINE: N-11 attack as root"
gssh 'sudo bash -s' <<<"$ATTACK"

step "install tgos-protected-hardening (files from image/files) + tgos.mode=protected marker, reboot"
gssh 'sudo install -d -m 0755 /usr/libexec/tgos /etc/systemd/system/sysinit.target.wants'
gssh 'sudo tee /usr/libexec/tgos/tgos-protected-hardening >/dev/null' <"$REPO/image/files/usr/libexec/tgos/tgos-protected-hardening"
gssh 'sudo tee /etc/systemd/system/tgos-protected-hardening.service >/dev/null' <"$REPO/image/files/usr/lib/systemd/system/tgos-protected-hardening.service"
gssh 'sudo tee /etc/systemd/system/tgos-protected-selftest.service >/dev/null' <"$REPO/image/files/usr/lib/systemd/system/tgos-protected-selftest.service"
gssh 'sudo chmod 0755 /usr/libexec/tgos/tgos-protected-hardening && sudo restorecon -v /usr/libexec/tgos/tgos-protected-hardening /etc/systemd/system/tgos-protected-*.service; sudo ln -sfn ../tgos-protected-hardening.service /etc/systemd/system/sysinit.target.wants/tgos-protected-hardening.service; sudo systemctl daemon-reload; sudo grubby --update-kernel=ALL --args=tgos.mode=protected; sha256sum /usr/libexec/tgos/tgos-protected-hardening /etc/systemd/system/tgos-protected-hardening.service /etc/systemd/system/tgos-protected-selftest.service'
sha256sum "$REPO/image/files/usr/libexec/tgos/tgos-protected-hardening" "$REPO/image/files/usr/lib/systemd/system/tgos-protected-hardening.service" "$REPO/image/files/usr/lib/systemd/system/tgos-protected-selftest.service"
reboot_wait || exit 1

step "PROTECTED (tgos.mode=protected): unit result"
gssh 'sudo systemctl status --no-pager tgos-protected-hardening.service 2>&1 | head -12; sudo journalctl -b -o short-monotonic --no-pager -u tgos-protected-hardening.service | tail -8; echo; sudo cat /run/tgos/protected-hardening.json; echo; sudo cat /run/systemd/system.conf.d/50-tgos-protected-mode.conf'
step "PROTECTED: ordering (monotonic start times; udevd/auditd must start after the reexec)"
gssh 'sudo journalctl -b -o short-monotonic --no-pager | sed -n "/Switching root/,\$p" | grep -E "Switching root|Reexecut|tgos-protected|systemd-udevd.service|auditd|Reached target sysinit|Reached target basic" | head -20'
gssh 'for u in tgos-protected-hardening.service tgos-protected-selftest.service systemd-udevd.service sysinit.target dbus-broker.service; do echo "$u: $(systemctl show -p InactiveExitTimestampMonotonic -p ActiveEnterTimestampMonotonic -p ExecMainStartTimestampMonotonic $u | paste -sd " ")"; done'
gssh 'sudo cat /run/tgos/protected-selftest.txt; sudo journalctl -b -u tgos-protected-selftest.service --no-pager -o cat | tail -3'
step "PROTECTED: state"
gssh 'sudo bash -s' <<<"$STATE"
gssh 'sudo bash -s' <<<"$SCAN"
step "PROTECTED: N-11 attack as root (expected: refused)"
gssh 'sudo bash -s' <<<"$ATTACK"
step "PROTECTED: root tries to undo the drop (edit drop-in + daemon-reexec), then attack again"
gssh 'sudo bash -c "rm -f /run/systemd/system.conf.d/50-tgos-protected-mode.conf; systemctl daemon-reexec; sleep 2; grep CapBnd /proc/1/status"'
gssh 'sudo bash -s' <<<"$ATTACK"
step "PROTECTED: gaming-relevant sanity: unprivileged user caps untouched, sudo/pkexec/systemd-run work"
gssh 'grep -E "Cap(Inh|Prm|Eff|Bnd|Amb)" /proc/self/status; sudo true && echo "sudo ok"; sudo systemd-run --quiet --wait --pipe true && echo "systemd-run ok"'

step "GENERAL (marker removed): unit skipped, stock behaviour"
gssh 'sudo grubby --update-kernel=ALL --remove-args=tgos.mode=protected'
reboot_wait || exit 1
gssh 'sudo systemctl status --no-pager tgos-protected-hardening.service 2>&1 | sed -n "1,4p"'
gssh 'sudo bash -s' <<<"$STATE"
gssh 'sudo bash -s' <<<"$ATTACK"

step "stop + remove the throw-away VM"
"$L/vm-stop.sh" "$VM" 2>&1 | tail -1
cp "/srv/tgos-lab/vms/$VM/logs/serial.log" /srv/tgos-lab/build/logs/m4-capbset-serial.log 2>/dev/null
rm -rf "/srv/tgos-lab/vms/$VM"
echo "done"
