#!/bin/bash
# Skeptic D4BP-6, second VM run: why did systemd.pull=...file:// not install the extension in live_sk4bp.txt, and what does it take?
# Same throwaway VM recipe (fix4b-sk4bp, VIRTUAL, deleted at the end); journal of systemd-importd and SELinux denials for each form.
# usage (tgos-lab, root): bash live_pull_why.sh > live_pull_why.txt 2>&1
set -u
cd /srv/tgos-lab/repo || exit 1
VM=fix4b-sk4bp; VMDIR=/srv/tgos-lab/vms/$VM; OUT=/srv/tgos-lab/r4b-skeptic-policy/vm2; PORT=8092
rm -rf "$OUT"; mkdir -p "$OUT/www"; HTTP=""
S() { lab/vm-ssh.sh $VM "$@"; }
T() { timeout 8 lab/vm-ssh.sh $VM true 2>/dev/null; }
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
rpm -q systemd systemd-container selinux-policy-targeted | tr '\n' ' '; echo; getenforce
systemctl enable systemd-sysext.service systemd-confext.service 2>&1 | tail -1
mkdir -p /usr/libexec/tgos; echo "ORIGINAL enforcement script of the image" >/usr/libexec/tgos/tgos-protected-hardening
mkdir -p /root/x/usr/lib/extension-release.d /root/x/usr/libexec/tgos
echo "ID=_any" >/root/x/usr/lib/extension-release.d/extension-release.x
echo "REPLACED by the system extension" >/root/x/usr/libexec/tgos/tgos-protected-hardening
tar -C /root/x -cf /var/tmp/x.tar usr; chmod 644 /var/tmp/x.tar
G
S 'sudo cat /var/tmp/x.tar' > "$OUT/www/x.tar"
python3 -u -m http.server $PORT --bind 127.0.0.1 --directory "$OUT/www" >"$OUT/http.log" 2>&1 & HTTP=$!
FACTS='echo "  SELinux: $(getenforce)"; echo "  cycles: $(journalctl -b -o cat _PID=1 | grep -c "Found ordering cycle")"; systemctl show "systemd-import@*" -p Id,ActiveState,Result | tr "\n" " "; echo; echo "  --- journal of the import units"; journalctl -b -o short-monotonic --no-hostname -u "systemd-import*" | tail -14 | cut -c1-210; echo "  --- SELinux denials that name importd or a pull helper"; journalctl -b -o cat _TRANSPORT=audit _TRANSPORT=kernel | grep -E "avc:.*denied" | grep -E "import|systemd-pull|tar" | sed -E "s/.*avc: +//" | sort | uniq -c | sort -rn | head -8 | cut -c1-240; echo "  --- result"; echo "  /run/extensions: $(ls /run/extensions 2>/dev/null | tr "\n" " ")| /var/lib/extensions: $(ls /var/lib/extensions 2>/dev/null | tr "\n" " ")"; systemd-sysext status --no-legend --no-pager 2>&1 | grep usr | sed "s/^/  sysext status: /"; echo "  enforcement script: $(cat /usr/libexec/tgos/tgos-protected-hardening)"'
boot() {
  local label=$1 args=$2 i up=no
  echo; echo "== $(date +%T) $label: $args"
  S "sudo grubby --update-kernel=ALL --args='$args' && sync"
  lab/vm-stop.sh $VM --timeout 60 >/dev/null 2>&1; lab/vm-start.sh $VM >/dev/null 2>&1 || { echo "start failed"; return 1; }
  for ((i = 0; i < 200; i += 3)); do T && { up=yes; break; }; sleep 3; done
  if [ $up = yes ]; then sleep 5; S "sudo bash -c '$FACTS'"; S "sudo grubby --update-kernel=ALL --remove-args='$args' && sync"
  else echo "  no ssh within 200 s"; tail -c 3000 $VMDIR/logs/serial.log | LC_ALL=C tr -cd '\12\40-\176' | tail -6 | cut -c1-200
    lab/vm-stop.sh $VM --force >/dev/null 2>&1; qemu-img snapshot -a clean $VMDIR/disk.qcow2 && lab/vm-start.sh $VM --wait-ssh 300 2>&1 | tail -1; fi
}
lab/vm-stop.sh $VM --timeout 60 >/dev/null 2>&1; qemu-img snapshot -c clean $VMDIR/disk.qcow2; lab/vm-start.sh $VM --wait-ssh 300 2>&1 | tail -1
F='systemd.pull=tar,sysext,verify=no,runtime=yes:x:file:///var/tmp/x.tar'; H="systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://10.0.2.2:$PORT/x.tar"
boot file-enforcing "$F"
boot file-permissive "$F enforcing=0"
: > "$OUT/http.log"; boot http-permissive "$H enforcing=0"
echo "  requests the HTTP server saw: $(grep -c GET "$OUT/http.log")"
echo; echo "== $(date +%T) control, no word: the same file imported by hand after boot (importctl), as root"
S 'sudo bash -c "importctl pull-tar --class=sysext --verify=no file:///var/tmp/x.tar x 2>&1 | tail -3; ls -d /var/lib/extensions/x; systemd-sysext refresh 2>&1 | tail -2; cat /usr/libexec/tgos/tgos-protected-hardening"'
echo "== $(date -Is) done"
