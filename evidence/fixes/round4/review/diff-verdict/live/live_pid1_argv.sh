#!/usr/bin/env bash
# diff-verdict review: does the initrd's systemd (PID 1) honour '--unit <word>' that the kernel hands it as an init
# ARGUMENT (a protected-line word without '.' or '=')? One throwaway VM fix4-dv2 (Fedora-Cloud-Base-Generic-45-1.4,
# systemd 262, root locked as on TGOS), no tgos needed: the protected entry from data/protected-kargs.conf + '--unit x'.
# Evidence: the serial console log. The VM is deleted at the end. Touches nothing else.
set -uo pipefail
REPO=/srv/tgos-lab/repo
L=$REPO/lab
D=$REPO/evidence/fixes/round4/review/diff-verdict/live
VM=fix4-dv2
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  step "cleanup: stop + delete $VM"
  if [[ -d /srv/tgos-lab/vms/$VM ]]; then
    cp "/srv/tgos-lab/vms/$VM/logs/serial.log" "$D/serial-fix4-dv2.log" 2>/dev/null
    "$L/vm-stop.sh" "$VM" --timeout 30 2>&1 | tail -1
    pkill -f "qemu-system.*$VM" 2>/dev/null
    rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed /srv/tgos-lab/vms/$VM"
  fi
  echo "VMs now: $(ls /srv/tgos-lab/vms | tr '\n' ' ')"
}
trap cleanup EXIT
step "qemu processes now:"; pgrep -af qemu-system | grep -v pgrep | cut -c1-120 || echo "(none)"
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM exists"; trap - EXIT; exit 3; }
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 --size 12G 2>&1 | tail -1
"$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -1 || exit 1
gssh 'rpm -q systemd dracut kernel-core; sudo passwd -S root 2>&1; sudo lsinitrd 2>/dev/null | grep -E "rescue.(service|target)|emergency.service|dracut-emergency|systemd-sulogin-shell" | head -8'
gssh 'mkdir -p /var/tmp/dv && cat > /var/tmp/dv/add.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'cat > /var/tmp/dv/set_options.py' < "$D/set_options.py"
gssh 'sudo bash /var/tmp/dv/add.sh' < "$REPO/data/protected-kargs.conf" 2>&1 | grep -E '^options'
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
ORIG=$(gssh "sudo sed -n 's/^options //p' /boot/loader/entries/$STEM.conf")
gssh "sudo python3 /var/tmp/dv/set_options.py /boot/loader/entries/$STEM.conf" <<<"$ORIG --unit x"
step "boot the protected entry + '--unit x' once; watch the serial console"
: > "/srv/tgos-lab/vms/$VM/logs/serial.log.mark" 2>/dev/null
before=$(wc -c < "/srv/tgos-lab/vms/$VM/logs/serial.log")
gssh "sudo grub2-reboot '$STEM'; sudo systemctl reboot" >/dev/null 2>&1 || true
up=no
for i in $(seq 40); do sleep 3; gssh true >/dev/null 2>&1 && { up=yes; break; }; done
echo "ssh reachable after the '--unit x' boot: $up"
tail -c +$((before + 1)) "/srv/tgos-lab/vms/$VM/logs/serial.log" | tr -d '\r' | grep -a -E -i "unit x|falling back|rescue|emergency|sulogin|root account|maintenance|Give root|Cannot open|Reached target|initrd|Kernel command line" | head -40
if [[ $up == yes ]]; then
  gssh 'cat /proc/cmdline; systemctl get-default; systemctl is-system-running; sudo journalctl -b -o short-monotonic --no-pager | grep -E -i "unit x|falling back|rescue|sulogin|default unit" | head -20'
fi
step "done"
