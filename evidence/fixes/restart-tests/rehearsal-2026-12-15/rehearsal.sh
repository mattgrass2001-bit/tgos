#!/usr/bin/bash
# E-175: the rehearsal of lab/suite/physical_restarts.py in the VM "rehearsal" (VIRTUAL), as HANDOFF-restart-tests.md section 5 says, from /work/tgos (dev).
#   rehearsal.sh SNAPSHOT   (m6-protected-0.1.7 or m6-protected-0.1.8): one whole series, then provoke_restarts.py whole limit hang reset damaged, then hang_old_name
set -u; cd /work/tgos; SNAP=$1; V=/srv/tgos-lab/vms/rehearsal
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
if [[ ! -e $V ]]; then
  step "the VM rehearsal made anew from tgos-dev (its snapshots m6-protected-0.1.7 and -0.1.8; the lab's new software-TPM authority)"
  lab/vm-stop.sh tgos-dev >/dev/null 2>&1 || true
  cp -a --sparse=always /srv/tgos-lab/vms/tgos-dev $V && rm -rf $V/run/* $V/logs/*
  sed -i "s/^NAME=.*/NAME=rehearsal/; s/^SSH_PORT=.*/SSH_PORT=2246/; s/^MEM=.*/MEM=4096/" $V/vm.conf
  grep -E "^(NAME|SSH_PORT|MEM|BASE_IMAGE)=" $V/vm.conf
fi
prepare() {
  lab/vm-stop.sh rehearsal --force >/dev/null 2>&1 || true
  lab/vm-snapshot.sh rehearsal revert "$SNAP" 2>&1 | tail -1
  lab/vm-start.sh rehearsal --wait-ssh 300 2>&1 | tail -1
  lab/vm-ssh.sh rehearsal 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  tar -C /srv/tgos-lab/swtpm-ca/state -cf - swtpm-localca-rootca-cert.pem issuercert.pem | lab/vm-ssh.sh rehearsal 'rm -rf ca; mkdir ca; tar -xf - -C ca; ls ca | tr "\n" " "'
  echo "running: $(lab/vm-ssh.sh rehearsal 'grep ^IMAGE_VERSION= /etc/os-release; grep -o "tgos.mode=[a-z]*" /proc/cmdline' 2>&1 | tr '\n' ' ')"
}
step "$SNAP: one whole series (HANDOFF section 5, 'One series')"
prepare
bash lab/suite/sync-rehearsal-vm.sh
lab/vm-ssh.sh rehearsal 'sudo rm -rf /var/lib/tgos-restart-tests*; sudo python3 -B repo/lab/suite/physical_restarts.py --yes --rehearsal ca' 2>&1 | tail -20
for i in $(seq 120); do sleep 5; s=$(lab/vm-ssh.sh rehearsal 'cat /var/lib/tgos-restart-tests/summary.txt 2>/dev/null' 2>/dev/null); [[ -n "$s" ]] && break; done
echo "--- summary.txt:"; echo "$s"
step "$SNAP: the bad cases, provoke_restarts.py whole limit hang reset damaged"
prepare
python3 lab/suite/provoke_restarts.py whole limit hang reset damaged 2>&1
step "$SNAP: provoke_restarts.py hang_old_name (the counter-check; the VM is left in a loop and stopped)"
prepare
timeout 1800 python3 lab/suite/provoke_restarts.py hang_old_name 2>&1
lab/vm-stop.sh rehearsal --force 2>&1 | tail -1
