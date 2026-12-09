#!/usr/bin/env bash
# Round 4b protocol engineer, DV-R07 LIVE on ONE throwaway VM, fix4b-protocol: Fedora-Cloud-Base-Generic-45-1.4 overlay
# (systemd 262 and plymouth 26.134.222 like the TGOS image), 2048 MiB, 2 vCPUs, OVMF Secure Boot, swtpm vTPM (VIRTUAL TPM:
# every verdict below is VIRTUAL), emulated VT-d. Method as in evidence/fixes/round4/verdict/live/live_verdict.sh: the tgos
# package and the image's protected-mode units, the protected entry from data/protected-kargs.conf - plus the dashboard
# packaging (packaging/dashboard/install.sh), whose tgos-status.service takes the boot snapshot. OLD = the unit of the
# pre-round-4b snapshot, NEW = the unit under test. Everything else is identical in both.
#   N0/N1  no plymouth installed, OLD/NEW unit, 4 boots each, alternating -> no wait, no delay, same verdict
#   P0/P1  plymouth installed and in the initrd, OLD/NEW, 3 boots each, alternating -> OLD reproduces DV-R07 (snapshot
#          not_met, PM-2), NEW takes the snapshot after plymouthd has quit (met_on_virtual_tpm)
#   D1     plymouth disabled on the kernel command line (plymouth.enable=0 rd.plymouth=0), NEW -> no wait
#   M1     plymouth-quit-wait.service masked (a known "faster boot" tip), NEW -> plymouth-quit.service still orders it
#   H1     plymouth-quit.service masked, so plymouthd never quits (a broken splash), NEW -> what waits, and what ends it
#   O1     on demand after boot: `systemctl start tgos-status.service`
# Touches no other VM, no verifier, not the podman storage. Deletes the VM at the end.
# Run inside tgos-lab as root: bash dvr07_live.sh > dvr07_live.txt 2>&1; python3 dvr07_summary.py dvr07_live.txt >> dvr07_live.txt
set -uo pipefail
TREE=/srv/tgos-lab/r4b-protocol/tree
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
L=$TREE/lab
D=/srv/tgos-lab/repo/evidence/fixes/round4b/protocol
W=/srv/tgos-lab/r4b-protocol/dvr07-live
VM=fix4b-protocol
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
case "$VM" in fix4b-*) ;; *) echo "REFUSING: $VM is not a fix4b-* VM"; exit 9;; esac
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  step "cleanup: stop + delete $VM"
  if [[ -d /srv/tgos-lab/vms/$VM ]]; then
    "$L/vm-stop.sh" "$VM" --timeout 60 2>&1 | tail -1
    rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed /srv/tgos-lab/vms/$VM"
  fi
  rm -rf "$W"; echo "VMs now: $(ls /srv/tgos-lab/vms | tr '\n' ' ')"
}
trap cleanup EXIT
STEM=""
boot() {   # boot LABEL [nowait]: one-shot boot of the protected entry; wait for a NEW boot_id and for the end of the boot jobs
  local label=$1 bid0 bid state=""
  bid0=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null)
  gssh "sudo grub2-reboot '$STEM'; sudo systemctl reboot" >/dev/null 2>&1 || true
  for _ in $(seq 100); do
    sleep 3
    bid=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null) || continue
    [[ -n "$bid" && "$bid" != "$bid0" ]] && break
  done
  [[ -n "$bid" && "$bid" != "$bid0" ]] || { echo "VM did not come back"; tail -20 "/srv/tgos-lab/vms/$VM/logs/serial.log"; return 1; }
  if [[ "${2:-}" == nowait ]]; then sleep 20; state="(not waited for)"; else state=$(gssh 'timeout 120 systemctl is-system-running --wait' 2>&1 | tail -1); fi
  echo "-- $label: boot $bid, system state: $state"
  gssh 'sudo python3 -B /var/tmp/r07/dvr07_guest_facts.py'
}
use_unit() {   # use_unit old|new
  gssh "sudo install -m 0644 /var/tmp/r07/tgos-status.service.$1 /usr/lib/systemd/system/tgos-status.service && sudo restorecon /usr/lib/systemd/system/tgos-status.service && sudo systemctl daemon-reload && echo \"unit $1: \$(grep '^After=' /usr/lib/systemd/system/tgos-status.service)\""
}

step "code under test"
(cd "$TREE" && sha256sum packaging/dashboard/tgos-status.service src/tgos/policy/checks.py src/tgos/status/collectors.py src/tgos/dashboard/helper.py image/files/usr/libexec/tgos/tgos-protected-hardening | cut -c1-16,65-)
echo "qemu processes now:"; pgrep -af qemu-system | grep -v pgrep | cut -c1-100 || echo "(none)"
rm -rf "$W"; mkdir -p "$W"
(cd "$TREE" && TGOS_BIN=/usr/local/bin/tgos bash packaging/dashboard/install.sh "$W/new" >/dev/null)
(cd "$SNAP" && TGOS_BIN=/usr/local/bin/tgos bash packaging/dashboard/install.sh "$W/old" >/dev/null)
diff "$W/old/usr/lib/systemd/system/tgos-status.service" "$W/new/usr/lib/systemd/system/tgos-status.service" | grep '^[<>] [A-Z]'

step "create + boot $VM"
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM already exists"; trap - EXIT; exit 3; }
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 2048 --cpus 2 --size 12G 2>&1 | tail -1
"$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -1 || exit 1
gssh 'grep PRETTY /etc/os-release; rpm -q systemd kernel-core plymouth'

step "deploy tgos, the image's protected-mode units and the dashboard packaging"
"$L/deploy-tgos.sh" $VM 2>&1 | tail -1
gssh 'mkdir -p /var/tmp/r07 && sudo install -d -m 0755 /usr/libexec/tgos /usr/lib/tgos /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn /usr/local/lib/tgos/src /usr/lib/tgos/src'
for f in tgos-protected-hardening tgos-protected-sysctl; do gssh "sudo tee /usr/libexec/tgos/$f >/dev/null" < "$TREE/image/files/usr/libexec/tgos/$f"; done
for u in tgos-protected-hardening.service tgos-protected-sysctl.service tgos-protected-selftest.service; do
  gssh "sudo tee /usr/lib/systemd/system/$u >/dev/null" < "$TREE/image/files/usr/lib/systemd/system/$u"; done
gssh 'sudo chmod 0755 /usr/libexec/tgos/tgos-protected-*; cd /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn ../tgos-protected-hardening.service . && sudo ln -sfn ../tgos-protected-sysctl.service .'
tar -C "$W/new" -cf - usr | gssh 'sudo tar -C / --no-same-owner --no-overwrite-dir -xf -'
for v in old new; do gssh "cat > /var/tmp/r07/tgos-status.service.$v" < "$W/$v/usr/lib/systemd/system/tgos-status.service"; done
gssh 'cat > /var/tmp/r07/dvr07_guest_facts.py' < "$D/dvr07_guest_facts.py"
gssh 'sudo restorecon -R /usr/libexec/tgos /usr/lib/systemd/system /usr/lib/tgos /usr/local/lib/tgos /usr/share/polkit-1 /usr/lib/tmpfiles.d >/dev/null 2>&1; sudo systemctl daemon-reload; systemctl is-enabled tgos-status.service; ls -l /usr/lib/systemd/system/multi-user.target.wants/ | grep -o "tgos.*"'
gssh 'cat > /var/tmp/r07/add-protected-entry-grubby.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'sudo bash /var/tmp/r07/add-protected-entry-grubby.sh' < "$TREE/data/protected-kargs.conf" >/dev/null 2>&1
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
[[ -n "$STEM" ]] || { echo "protected entry not found"; exit 6; }
echo "protected entry: $STEM"

step "N0 / N1: no plymouth, OLD / NEW unit, 4 boots each, alternating"
for i in 1 2 3 4; do use_unit old; boot "N0.$i" || exit 1; use_unit new; boot "N1.$i" || exit 1; done
gssh 'systemctl show -p LoadState,ActiveState plymouth-quit-wait.service | tr "\n" " "; echo "(plymouth-quit-wait.service without plymouth)"'

step "O1: on demand after boot (what the dashboard's Refresh does)"
gssh 'for i in 1 2; do s=$(date +%s.%N); sudo systemctl start tgos-status.service; rc=$?; e=$(date +%s.%N); echo "systemctl start tgos-status.service: exit $rc after $(python3 -c "print(round($e - $s, 2))") s"; done'

step "install plymouth and rebuild the initrd with it"
gssh 'sudo dnf -y -q install plymouth plymouth-plugin-two-step >/dev/null 2>&1; rpm -q plymouth; sudo dracut -f >/dev/null 2>&1; sudo lsinitrd 2>/dev/null | grep -E "bin/plymouthd$|plymouth-start.service$" | sed "s/.* usr/usr/" | sort -u'
gssh "sudo sed -i '/^options/ s/\$/ rhgb quiet/' /boot/loader/entries/$STEM.conf"

step "P0 / P1: plymouth, OLD unit (the DV-R07 repro) / NEW unit, 3 boots each, alternating"
for i in 1 2 3; do use_unit old; boot "P0.$i" || exit 1; use_unit new; boot "P1.$i" || exit 1; done

step "D1: plymouth disabled on the kernel command line, NEW unit"
gssh "sudo sed -i '/^options/ s/ rhgb quiet\$/ rhgb quiet plymouth.enable=0 rd.plymouth=0/' /boot/loader/entries/$STEM.conf"
boot D1 || exit 1
gssh "sudo sed -i '/^options/ s/ plymouth.enable=0 rd.plymouth=0\$//' /boot/loader/entries/$STEM.conf"

step "M1: plymouth-quit-wait.service masked, NEW unit (plymouth-quit.service still orders it)"
gssh 'sudo systemctl mask plymouth-quit-wait.service 2>&1'
boot M1 || exit 1
gssh 'sudo systemctl unmask plymouth-quit-wait.service 2>&1'

step "H1: plymouth-quit.service masked: nothing ends the splash, plymouthd runs for ever, NEW unit"
gssh 'sudo systemctl mask plymouth-quit.service 2>&1'
boot H1 nowait || exit 1
echo "-- now end the splash by hand (what a display manager or plymouth-quit.service does): plymouth quit"
gssh 'sudo plymouth quit; timeout 60 systemctl is-system-running --wait; sudo python3 -B /var/tmp/r07/dvr07_guest_facts.py'
gssh 'sudo systemctl unmask plymouth-quit.service 2>&1'
step "done"
