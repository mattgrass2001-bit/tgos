#!/bin/bash
# FF3-4 genuine vector: a Fedora 45 cloud boot (shim-x64 16.1-7, OVMF Secure Boot, swtpm) on which shim runs MokManager
# because a MOK request is pending, and the MokManager countdown expires ("Continue boot" path, no change).
# Throwaway VM fix4-bp-mokmgr (overlay on the verified Fedora cloud base; 4096 MiB, 2 vCPUs), deleted at the end.
set -u
cd /srv/tgos-lab/repo
VM=fix4-bp-mokmgr
OUT=/srv/tgos-lab/r4-bootpath-b/vec-fc45-mokmanager
EV=/srv/tgos-lab/repo/evidence/fixes/round4/bootpath/r4b
mkdir -p "$OUT"
echo "== $(date -Is) running qemu before start:"; pgrep -af qemu-system | cut -c1-120
[ -d /srv/tgos-lab/vms/$VM ] && { lab/vm-stop.sh $VM --force; rm -rf /srv/tgos-lab/vms/$VM; }
lab/vm-create.sh $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 || exit 1
lab/vm-start.sh $VM --wait-ssh 420 || { tail -30 /srv/tgos-lab/vms/$VM/logs/serial.log; exit 1; }
S() { lab/vm-ssh.sh $VM "$@"; }
echo "== guest facts before the request"
S 'sudo bash -c "rpm -q shim-x64 grub2-efi-x64 kernel-core mokutil 2>&1; mokutil --sb-state; ls -l /boot/efi/EFI/fedora/; sha256sum /boot/efi/EFI/fedora/mmx64.efi /boot/efi/EFI/fedora/shimx64.efi /boot/efi/EFI/fedora/grubx64.efi"'
S 'sudo bash -c "command -v mokutil >/dev/null || dnf -y -q install mokutil >/dev/null; rpm -q mokutil"'
echo "== create a pending MOK request (throwaway self-signed key; password hash file, no prompt)"
S 'sudo bash -c "cd /root && openssl req -new -x509 -newkey rsa:2048 -nodes -keyout mok.key -outform DER -out mok.der -subj \"/CN=TGOS lab fix4 throwaway MOK request (never enrolled)/\" -days 2 2>/dev/null && mokutil --generate-hash=tgos-lab-throwaway > mok.hash && mokutil --import mok.der --hash-file mok.hash && mokutil --list-new | head -5; ls /sys/firmware/efi/efivars/ | grep -E \"^Mok(New|Auth)\""'
echo "== reboot: shim must start MokManager; nobody presses a key, the countdown expires and the boot continues"
: > /srv/tgos-lab/vms/$VM/logs/serial.mm.mark; wc -c < /srv/tgos-lab/vms/$VM/logs/serial.log > /srv/tgos-lab/vms/$VM/logs/serial.mm.mark
S 'sudo systemctl reboot' || true
sleep 20
for i in $(seq 1 100); do lab/vm-ssh.sh $VM true 2>/dev/null && break; sleep 3; done
lab/vm-ssh.sh $VM true || { echo "ssh did not come back"; tail -c 3000 /srv/tgos-lab/vms/$VM/logs/serial.log; }
off=$(cat /srv/tgos-lab/vms/$VM/logs/serial.mm.mark)
tail -c +$((off+1)) /srv/tgos-lab/vms/$VM/logs/serial.log | LC_ALL=C sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -cd '\11\12\15\40-\176' > "$OUT/serial-after-request.txt"
echo "== serial (MokManager screen text, ANSI stripped):"; grep -a -o -E "Perform MOK management|Press any key[^.]*|Continue boot|Booting in [0-9]+ seconds|MokManager[^ ]*" "$OUT/serial-after-request.txt" | sort | uniq -c | head
echo "== guest after the MokManager boot"
S 'sudo bash -c "mokutil --list-new 2>&1 | head -2; ls /sys/firmware/efi/efivars/ | grep -E \"^Mok(New|Auth)\" || echo no MokNew/MokAuth left; uname -r; cat /proc/cmdline"'
echo "== capture the genuine vector (lab/guest/capture-vectors.sh, tpm2-tools only)"
lab/vm-ssh.sh $VM 'sudo bash -s' < lab/guest/capture-vectors.sh > "$OUT/capture.log" 2>&1; tail -3 "$OUT/capture.log"
lab/vm-ssh.sh $VM 'sudo tar -C /tmp -cf - tgos-vectors' | tar -C "$OUT" -xf - && ls "$OUT/tgos-vectors" | tr '\n' ' '; echo
echo "== stop and delete $VM"
lab/vm-stop.sh $VM --timeout 60; rm -rf /srv/tgos-lab/vms/$VM; ls /srv/tgos-lab/vms/ | tr '\n' ' '; echo
echo "== $(date -Is) done"
