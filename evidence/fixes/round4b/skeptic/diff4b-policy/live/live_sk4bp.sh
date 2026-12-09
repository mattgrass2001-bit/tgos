#!/bin/bash
# Skeptic diff4b-policy, live part for D4BP-6 (systemd.pull=) and D4BP-7 (noapic, page_poison=1). VIRTUAL: one throwaway VM fix4b-sk4bp
# (overlay on the verified Fedora 45 cloud base, 3072 MiB, 2 vCPUs, OVMF Secure Boot, swtpm, QEMU intel-iommu with interrupt remapping),
# deleted at the end. The guest kernel and systemd are Fedora's, not TGOS's (same systemd 262 generator, same NetworkManager); as in the TGOS
# image, systemd-sysext.service and systemd-confext.service are enabled. Nothing here concerns anti-cheat software.
# usage (tgos-lab, root): bash live_sk4bp.sh > live_sk4bp.txt 2>&1
set -u
cd /srv/tgos-lab/repo || exit 1
VM=fix4b-sk4bp; VMDIR=/srv/tgos-lab/vms/$VM; OUT=/srv/tgos-lab/r4b-skeptic-policy/vm; PORT=8092
rm -rf "$OUT"; mkdir -p "$OUT/www"
S() { lab/vm-ssh.sh $VM "$@"; }
T() { timeout 8 lab/vm-ssh.sh $VM true 2>/dev/null; }
HTTP=""
cleanup() {
  [ -n "$HTTP" ] && kill "$HTTP" 2>/dev/null
  [ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --timeout 30 2>/dev/null; rm -rf "$VMDIR"; }
  echo "== $(date -Is) cleaned up; VM directories left: $(ls /srv/tgos-lab/vms/ | tr '\n' ' '); qemu of $VM left: $(pgrep -f "tgos-$VM" | wc -l)"
}
trap cleanup EXIT
echo "== $(date -Is) other VMs running: $(pgrep -af qemu-system | grep -o 'name tgos-[a-z0-9-]*' | tr '\n' ' ')"
[ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --force; rm -rf "$VMDIR"; }
lab/vm-create.sh $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 3072 --cpus 2 2>&1 | tail -1
lab/vm-start.sh $VM --wait-ssh 300 2>&1 | tail -1
S 'sudo bash -s' <<'G'
dnf -q -y install systemd-container >/tmp/dnf.log 2>&1 || { echo "dnf failed"; tail -3 /tmp/dnf.log; }
rpm -q systemd systemd-container kernel-core NetworkManager selinux-policy-targeted | tr '\n' ' '; echo; getenforce
ls /usr/lib/systemd/system-generators/systemd-import-generator
systemctl enable systemd-sysext.service systemd-confext.service 2>&1 | tail -1
mkdir -p /usr/libexec/tgos; echo "ORIGINAL enforcement script of the image" >/usr/libexec/tgos/tgos-protected-hardening
mkdir -p /root/x/usr/lib/extension-release.d /root/x/usr/libexec/tgos
echo "ID=_any" >/root/x/usr/lib/extension-release.d/extension-release.x
echo "REPLACED by the system extension" >/root/x/usr/libexec/tgos/tgos-protected-hardening
tar -C /root/x -cf /var/tmp/x.tar usr; chmod 644 /var/tmp/x.tar; ls -l /var/tmp/x.tar
grubby --update-kernel=ALL --args='intel_iommu=on iommu.passthrough=0' && sync
G
S 'sudo cat /var/tmp/x.tar' > "$OUT/www/x.tar"; echo "copy for the HTTP server: $(stat -c %s "$OUT/www/x.tar") bytes"
python3 -u -m http.server $PORT --bind 127.0.0.1 --directory "$OUT/www" >"$OUT/http.log" 2>&1 & HTTP=$!
KFACTS='dmesg | grep -E "emapping|IO-APIC|DMAR: Intel|iommu: Default|mem auto-init|x2apic|smp: Brought" | cut -c1-170; echo "  IOMMU group types: $(cat /sys/kernel/iommu_groups/*/type 2>/dev/null | sort | uniq -c | tr -s " " | tr "\n" ";")"'
XFACTS='echo "  ordering cycles in this boot:"; journalctl -b -o cat _PID=1 | grep -E "ordering cycle|deleted to break" | cut -c1-230 | head -8; systemctl list-units --all --no-legend --plain "systemd-import@*" | sed "s/^/  /"; systemctl show "systemd-import@*" -p Id,Result,ExecMainStatus --value | tr "\n" " "; echo; echo "  importd says: $(journalctl -b -o cat -u "systemd-import*" | grep -vE "^(Starting|Started|Finished|Listening)" | tail -4 | tr "\n" "|" | cut -c1-420)"; echo "  extensions on disk: /run/extensions: $(ls /run/extensions 2>/dev/null | tr "\n" " ") /var/lib/extensions: $(ls /var/lib/extensions 2>/dev/null | tr "\n" " ")"; systemd-sysext status --no-legend --no-pager 2>&1 | sed "s/^/  sysext status: /"; echo "  /usr/libexec/tgos/tgos-protected-hardening: $(cat /usr/libexec/tgos/tgos-protected-hardening)"'
boot() {  # LABEL WAIT ARGS FACTS : the guest's own boot entry + ARGS
  local label=$1 wait=$2 args=$3 facts=$4 off i up=no
  echo; echo "== $(date +%T) $label: ${args:-(no extra word)}"
  [ -n "$args" ] && S "sudo grubby --update-kernel=ALL --args='$args' && sync"
  lab/vm-stop.sh $VM --timeout 60 >/dev/null 2>&1
  off=$(stat -c %s $VMDIR/logs/serial.log)
  lab/vm-start.sh $VM >/dev/null 2>&1 || { echo "start failed"; return 1; }
  for ((i = 0; i < wait; i += 3)); do T && { up=yes; break; }; sleep 3; done
  tail -c +$((off+1)) $VMDIR/logs/serial.log | LC_ALL=C sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | LC_ALL=C tr -cd '\11\12\15\40-\176' > "$OUT/$label.serial.txt"
  if [ $up = yes ]; then
    sleep 5; S "sudo bash -c '$facts'"
    [ -n "$args" ] && S "sudo grubby --update-kernel=ALL --remove-args='$args' && sync"
  else
    echo "  no ssh within ${wait}s; serial console:"
    grep -aE "emapping|IO-APIC|DMAR: Intel|ordering cycle|deleted to break|import|Kernel panic|emergency|login:" "$OUT/$label.serial.txt" | cut -c1-230 | head -14
    tail -3 "$OUT/$label.serial.txt" | cut -c1-200
    lab/vm-stop.sh $VM --force >/dev/null 2>&1; qemu-img snapshot -a clean $VMDIR/disk.qcow2 && lab/vm-start.sh $VM --wait-ssh 300 2>&1 | tail -1
  fi
}
lab/vm-stop.sh $VM --timeout 60 >/dev/null 2>&1; qemu-img snapshot -c clean $VMDIR/disk.qcow2; lab/vm-start.sh $VM --wait-ssh 300 2>&1 | tail -1
boot control 150 "" "$KFACTS"
boot noapic 150 "noapic" "$KFACTS"
boot page_poison 150 "page_poison=1" "$KFACTS"
boot pull-file 180 "systemd.pull=tar,sysext,verify=no,runtime=yes:x:file:///var/tmp/x.tar" "$XFACTS"
for n in 1 2 3; do
  : > "$OUT/http.log"
  boot pull-http-$n 200 "systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://10.0.2.2:$PORT/x.tar" "$XFACTS"
  echo "  requests the HTTP server saw: $(grep -c GET "$OUT/http.log"): $(grep GET "$OUT/http.log" | cut -c1-120 | tr '\n' ';')"
done
echo; echo "== no word at all: root unpacks the same tree into /var/lib/extensions/x"
S 'sudo bash -c "rm -rf /var/lib/extensions/x; mkdir -p /var/lib/extensions/x && tar -C /var/lib/extensions/x -xf /var/tmp/x.tar && restorecon -R /var/lib/extensions; sync"'
boot root-on-disk 180 "" "$XFACTS"
S 'cat /proc/cmdline' | cut -c1-300
echo "== $(date -Is) done"
