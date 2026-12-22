#!/usr/bin/env bash
# Install-only compatibility test of Epic's Easy Anti-Cheat (EAC) Linux v2 system service on TGOS.
# VIRTUAL lab VM, Protected Gaming Mode, no Epic account, no game, no sign-in. Nothing is patched, wrapped or hidden:
# the VM is a VM, and whatever Epic's installer or service decides about it is recorded as is.
#
#   lab/eac-service-test.sh [VM]       (default tgos-iso: an ISO-installed TGOS)
#
# Steps: download Epic's installer from Epic's CDN inside the VM (URL from Epic's player guide), record size and
# SHA-256, run Epic's documented command `easyanticheat_eos_setup install standalone`, record exactly what changed
# (files, systemd units, SELinux denials, journal), how the service behaves, then uninstall with Epic's documented
# command and check that nothing is left. Evidence: evidence/M7/eac/eac-service-<VM>.txt.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
VM="${1:-tgos-iso}"
EV="$REPO/evidence/M7/eac"
mkdir -p "$EV"
URL=https://modules-cdn.eac-prod.on.epicgames.com/service/linux_x64/easyanticheat_eos_setup
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

{
step "boot $VM (default entry = Protected Gaming Mode; Secure Boot, vTPM, vIOMMU)"
pgrep -f "process=tgos-$VM" >/dev/null || "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600
gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; cat /sys/kernel/security/lockdown; systemd-detect-virt; grep CapBnd /proc/1/status' || true

step "download Epic's installer inside the VM over HTTPS ($URL)"
gssh "set -e; d=/var/tmp/eac; rm -rf \$d; mkdir -p \$d; cd \$d
  curl -fsS --proto '=https' --proto-redir '=https' --tlsv1.2 -D headers.txt -o easyanticheat_eos_setup '$URL'
  grep -i -E '^(HTTP|content-length|last-modified|etag)' headers.txt
  ls -la easyanticheat_eos_setup; sha256sum easyanticheat_eos_setup; file easyanticheat_eos_setup
  chmod 0755 easyanticheat_eos_setup" || { echo "download failed"; exit 1; }

step "installer usage (help output only)"
gssh 'cd /var/tmp/eac && (./easyanticheat_eos_setup --help 2>&1 || ./easyanticheat_eos_setup 2>&1) | head -40' || true

step "state before installation"
gssh 'set +e; sudo touch /var/tmp/eac/.before; sleep 1
  systemctl list-unit-files --no-legend 2>/dev/null | grep -i -E "eac|easy|epic|anticheat" || echo "(no EAC/Epic units)"
  ls -d /opt/* /usr/local/bin/* 2>/dev/null | head -20' || true

step "INSTALL with Epic's documented command: sudo ./easyanticheat_eos_setup install standalone"
gssh 'cd /var/tmp/eac && sudo ./easyanticheat_eos_setup install standalone 2>&1; echo "installer exit code: $?"' || true

step "what the installer changed (files newer than the marker; /proc /sys /run /tmp /var/tmp/eac excluded)"
gssh 'sudo find / -xdev \( -path /proc -o -path /sys -o -path /run -o -path /tmp -o -path /var/tmp/eac -o -path /var/log/journal -o -path /var/lib/systemd -o -path /var/cache \) -prune -o -newer /var/tmp/eac/.before -print 2>/dev/null | head -60' || true
gssh 'set +e; echo "--- units:"; systemctl list-unit-files --no-legend 2>/dev/null | grep -i -E "eac|easy|epic|anticheat"
  for u in $(systemctl list-unit-files --no-legend 2>/dev/null | grep -i -E "eac|easy|epic|anticheat" | cut -d" " -f1); do
    echo "=== systemctl cat $u"; systemctl cat "$u" 2>&1 | head -60
    echo "=== status $u"; systemctl status "$u" --no-pager 2>&1 | head -15
  done' || true

step "SELinux denials and journal since the installation"
gssh 'set +e; # through ssh ausearch reads its input unless it is told to read the logs
  sudo ausearch --input-logs -m AVC,USER_AVC -ts recent </dev/null 2>/dev/null | tail -25; sudo journalctl -b --no-pager -o cat | grep -i "avc:" | tail -25
  sudo journalctl -b --since "-10 min" --no-pager -o short-iso 2>/dev/null | grep -i -E "eac|easy|epic|anticheat" | tail -40' || true

step "service in Protected Gaming Mode: try starting it (it is meant to run only while a protected game runs)"
gssh 'set +e; for u in $(systemctl list-unit-files --no-legend 2>/dev/null | grep -i -E "eac|easy|epic|anticheat" | grep -E "\.(service|socket)" | cut -d" " -f1); do
    echo "=== start $u"; sudo systemctl start "$u" 2>&1; sleep 3; systemctl status "$u" --no-pager 2>&1 | head -20
    sudo journalctl -u "$u" -b --no-pager -o cat 2>&1 | tail -20
    pid=$(systemctl show -p MainPID --value "$u"); [ -n "$pid" ] && [ "$pid" != 0 ] && { echo "--- capabilities of PID $pid:"; grep -E "Cap(Inh|Prm|Eff|Bnd|Amb)" /proc/$pid/status; sudo ls -l /proc/$pid/exe; sudo cat /proc/$pid/attr/current; echo; }
    sudo systemctl stop "$u" 2>&1
  done' || true

step "UNINSTALL with Epic's documented command: sudo easyanticheat_eos_setup uninstall standalone"
gssh 'cd /var/tmp/eac && { command -v easyanticheat_eos_setup >/dev/null && sudo easyanticheat_eos_setup uninstall standalone 2>&1 || sudo ./easyanticheat_eos_setup uninstall standalone 2>&1; }; echo "uninstaller exit code: $?"
  systemctl list-unit-files --no-legend 2>/dev/null | grep -i -E "eac|easy|epic|anticheat" || echo "(no EAC/Epic units left)"
  sudo find / -xdev \( -path /proc -o -path /sys -o -path /run -o -path /tmp -o -path /var/tmp/eac -o -path /var/log/journal -o -path /var/lib/systemd -o -path /var/cache \) -prune -o -newer /var/tmp/eac/.before -print 2>/dev/null | head -30' || true
} 2>&1 | tee "$EV/eac-service-$VM.txt"
