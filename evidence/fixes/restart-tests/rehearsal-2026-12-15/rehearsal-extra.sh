#!/usr/bin/bash
# E-175, after the first rehearsal: (1) which files in /etc a restart and a whole series change (HANDOFF-restart-tests.md section 5:
# "a hash that differs is not harmless until the file that changed is found"); (2) the case hang again, with the reset fix in
# provoke_restarts.py (Serial.skip). Usage: rehearsal-extra.sh SNAPSHOT
set -u; cd /work/tgos; SNAP=$1; L=/srv/tgos-lab/logs/etc-$SNAP; mkdir -p $L
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
prepare() {
  lab/vm-stop.sh rehearsal --force >/dev/null 2>&1 || true
  lab/vm-snapshot.sh rehearsal revert "$SNAP" 2>&1 | tail -1
  lab/vm-start.sh rehearsal --wait-ssh 300 2>&1 | tail -1
  lab/vm-ssh.sh rehearsal 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  tar -C /srv/tgos-lab/swtpm-ca/state -cf - swtpm-localca-rootca-cert.pem issuercert.pem | lab/vm-ssh.sh rehearsal 'rm -rf ca; mkdir ca; tar -xf - -C ca; ls ca | tr "\n" " "'
}
manifest() {  # the same files as provoke_restarts.py's STATE hashes, one line each
  lab/vm-ssh.sh rehearsal "sudo find /etc -xdev \( -type f -o -type l \) -not -name '*.lock' -not -path '/etc/cups/*' -printf '%p %l %m %u ' -exec sh -c 'sha256sum < \"\$1\" 2>/dev/null' _ {} \; | sort" > $L/$1.txt
  echo "--- manifest $1: $(wc -l < $L/$1.txt) files, $(sha256sum < $L/$1.txt | cut -c1-16)"
}
up() { for i in $(seq 90); do sleep 5; lab/vm-ssh.sh rehearsal 'systemctl is-system-running --wait; true' >/dev/null 2>&1 && return 0; done; echo "!! not up"; }
step "$SNAP: /etc before and after an ordinary restart and after a whole series"
prepare; manifest a-start
lab/vm-ssh.sh rehearsal 'sudo systemctl reboot' >/dev/null 2>&1; sleep 20; up; manifest b-restart
bash lab/suite/sync-rehearsal-vm.sh
lab/vm-ssh.sh rehearsal 'sudo rm -rf /var/lib/tgos-restart-tests*; sudo python3 -B repo/lab/suite/physical_restarts.py --yes --rehearsal ca' 2>&1 | grep -E "^(PASS|FAIL)|restarts now" | cut -c1-80
for i in $(seq 120); do sleep 5; s=$(lab/vm-ssh.sh rehearsal 'test -e /var/lib/tgos-restart-tests/summary.txt && ! test -e /etc/systemd/system/tgos-restart-tests.service && head -1 /var/lib/tgos-restart-tests/summary.txt' 2>/dev/null) && break; done
echo "--- $s" | cut -c1-200; up; sleep 10; manifest c-series
lab/vm-ssh.sh rehearsal 'grep -c . /var/lib/tgos-restart-tests/summary.txt; grep -E "passed|failed" /var/lib/tgos-restart-tests/summary.txt | head -2' | cut -c1-200
echo "--- who started a session of root (user@0.service) in these starts, and who writes system.control (pam lines of sudo itself left out):"
lab/vm-ssh.sh rehearsal 'sudo journalctl --no-pager -o short-iso | grep -E "Started user@0.service|New session [0-9a-z]+ of user root|pam_unix\([a-z-]+:session\): session opened for user root" | grep -v "pam_unix(sudo:session)" | tail -30; rpm -q uresourced; systemctl is-enabled uresourced.service; sudo cat /etc/systemd/system.control/user-0.slice.d/50-CPUWeight.conf' 2>&1 | cut -c1-220
echo "--- restart only (a -> b):"; diff <(cut -d' ' -f1,2,3,4,5 $L/a-start.txt) <(cut -d' ' -f1,2,3,4,5 $L/b-restart.txt) | cut -c1-200
echo "--- the series (b -> c):"; diff <(cut -d' ' -f1,2,3,4,5 $L/b-restart.txt) <(cut -d' ' -f1,2,3,4,5 $L/c-series.txt) | cut -c1-200
step "$SNAP: provoke_restarts.py hang again, with the reset fix"
prepare
timeout 1500 python3 lab/suite/provoke_restarts.py hang 2>&1
step "$SNAP: provoke_restarts.py damaged again, then the restart service's journal of all starts and its folder"
prepare
timeout 900 python3 lab/suite/provoke_restarts.py damaged 2>&1
lab/vm-ssh.sh rehearsal 'sudo ls -la /var/lib/tgos-restart-tests 2>&1; sudo journalctl --no-pager -o short-iso -u tgos-restart-tests.service | grep -v "^-- " | tail -60; sudo journalctl --list-boots --no-pager | tail -6' 2>&1 | cut -c1-250
lab/vm-stop.sh rehearsal --force 2>&1 | tail -1
echo "##### rehearsal-extra $SNAP exit $?"
