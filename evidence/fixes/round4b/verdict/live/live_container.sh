#!/usr/bin/env bash
# Round 4b verdict (DV-R04, environment half): does 'container=x' on the measured protected line reach PID 1's environment and
# switch ConditionKernelCommandLine=tgos.mode=protected off (systemd src/basic/virt.c detect_container(), proc-cmdline.c)?
# One throwaway VM fix4b-vd (Fedora-Cloud-Base-Generic-45-1.4, systemd 262, VIRTUAL TPM); the protected entry from
# data/protected-kargs.conf plus a marker unit with the same condition as image/.../tgos-protected-hardening.service.
#   step 1: the protected entry          -> the unit must run (control)
#   step 2: the same entry + container=x -> what PID 1 sees, whether the unit ran (or where the boot stopped: serial console)
# The VM is deleted at the end. Touches nothing else.
set -uo pipefail
REPO=/srv/tgos-lab/repo
L=$REPO/lab
D=$REPO/evidence/fixes/round4b/verdict/live
VM=fix4b-vd
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  step "cleanup: stop + delete $VM"
  if [[ -d /srv/tgos-lab/vms/$VM ]]; then
    tr -d '\r' < "/srv/tgos-lab/vms/$VM/logs/serial.log" | tail -c 60000 > "$D/serial-$VM.log" 2>/dev/null
    "$L/vm-stop.sh" "$VM" --timeout 30 2>&1 | tail -1
    pkill -f "qemu-system.*$VM" 2>/dev/null
    rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed /srv/tgos-lab/vms/$VM"
  fi
  echo "VMs now: $(ls /srv/tgos-lab/vms | tr '\n' ' ')"
}
trap cleanup EXIT
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM exists"; trap - EXIT; exit 3; }
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 2048 --cpus 2 --size 12G 2>&1 | tail -1
"$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -1 || exit 1
gssh 'rpm -q systemd kernel-core; mkdir -p /var/tmp/vd && cat > /var/tmp/vd/add.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'cat > /var/tmp/vd/set_options.py' < "$D/set_options.py"
COND=$(sed -n 's/^ConditionKernelCommandLine=//p' "$REPO/image/files/usr/lib/systemd/system/tgos-protected-hardening.service")
gssh "sudo tee /etc/systemd/system/vd-condition.service >/dev/null" <<UNIT
[Unit]
Description=marker with the condition of tgos-protected-hardening.service
ConditionKernelCommandLine=$COND
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/touch /run/vd-condition-ran
[Install]
WantedBy=multi-user.target
UNIT
gssh 'sudo systemctl daemon-reload; sudo systemctl enable vd-condition.service 2>&1 | tail -1'
gssh 'sudo bash /var/tmp/vd/add.sh' < "$REPO/data/protected-kargs.conf" 2>&1 | grep -E '^options' | cut -c1-120
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
ORIG=$(gssh "sudo sed -n 's/^options //p' /boot/loader/entries/$STEM.conf")
show() {
  gssh 'echo "cmdline: $(grep -oE "tgos.mode=[a-z]+|container=[a-z]+" /proc/cmdline | tr "\n" " ")";
        echo "PID 1 environment: $(sudo tr "\0" "\n" </proc/1/environ | grep -E "^container" || echo "(no container variable)")";
        echo "PID 1 arguments: $(tr "\0" " " </proc/1/cmdline)";
        echo "systemd-detect-virt --container: $(systemd-detect-virt --container)"; ls -l /run/systemd/container 2>&1;
        systemctl show vd-condition.service -p ConditionResult -p ActiveState -p SubState | tr "\n" " "; echo;
        test -e /run/vd-condition-ran && echo "marker unit RAN" || echo "marker unit DID NOT RUN"'
}
boot_with() {   # words: boot the protected entry with them once
  gssh "sudo python3 /var/tmp/vd/set_options.py /boot/loader/entries/$STEM.conf" <<<"$ORIG${1:+ $1}" | cut -c1-60
  before=$(wc -c < "/srv/tgos-lab/vms/$VM/logs/serial.log")
  old=$(gssh 'cat /proc/sys/kernel/random/boot_id')
  gssh "sudo grub2-reboot '$STEM'; sudo systemctl reboot" >/dev/null 2>&1 || true
  up=no
  for i in $(seq 50); do sleep 3; new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null); [[ -n "$new" && "$new" != "$old" ]] && { up=yes; break; }; done
  echo "ssh reachable on the new boot: $up"
  if [[ $up == yes ]]; then sleep 5; show; else
    tail -c +$((before + 1)) "/srv/tgos-lab/vms/$VM/logs/serial.log" | tr -d '\r' \
      | grep -a -E -i "passed to user space|container|virtualization|emergency|rescue|maintenance|Failed|Dependency|sysroot|initrd-switch|dracut" | cut -c1-200 | head -40
  fi
}
step "1. control: the protected entry"; boot_with ""
step "2. the protected entry + container=x"; boot_with "container=x"
step "done"
