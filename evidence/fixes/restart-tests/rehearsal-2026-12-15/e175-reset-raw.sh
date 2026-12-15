#!/usr/bin/bash
# E-175: the case reset once more, to see the raw folders (HANDOFF-restart-tests.md section 5 expects two raw folders for N-03b). Usage: e175-reset-raw.sh SNAPSHOT
set -u; cd /work/tgos; SNAP=$1
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
step "$SNAP: provoke_restarts.py reset, then the raw folders"
lab/vm-stop.sh rehearsal --force >/dev/null 2>&1 || true
lab/vm-snapshot.sh rehearsal revert "$SNAP" 2>&1 | tail -1
lab/vm-start.sh rehearsal --wait-ssh 300 2>&1 | tail -1
lab/vm-ssh.sh rehearsal 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
tar -C /srv/tgos-lab/swtpm-ca/state -cf - swtpm-localca-rootca-cert.pem issuercert.pem | lab/vm-ssh.sh rehearsal 'rm -rf ca; mkdir ca; tar -xf - -C ca; ls ca | tr "\n" " "'
timeout 900 python3 lab/suite/provoke_restarts.py reset 2>&1
lab/vm-ssh.sh rehearsal 'sudo find /var/lib/tgos-restart-tests/raw -maxdepth 1 -mindepth 1 | sort; sudo grep -E "^(PASS|FAIL)  N-03b" -A3 /var/lib/tgos-restart-tests/summary.txt | cut -c1-200' 2>&1
lab/vm-stop.sh rehearsal --force 2>&1 | tail -1
echo "##### e175-reset-raw $SNAP exit"
