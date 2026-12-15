#!/usr/bin/bash
# E-202: read the kept journal of tgos-dev (as the dev run of lab/rpmostree-shutdown-test.sh left it) at the step-4 shutdown, unfiltered by the test's cut.
export HOME=/root; set -u; cd /srv/tgos-lab/work/dev-checkout
lab/vm-start.sh tgos-dev --wait-ssh 300 2>&1 | tail -1
lab/vm-ssh.sh tgos-dev 'timeout 300 systemctl is-system-running --wait; true'
lab/vm-ssh.sh tgos-dev 'sudo journalctl --list-boots --no-pager | tail -8'
B=${1:?BOOT}
echo "##### the boot with the held updater: $B"
lab/vm-ssh.sh tgos-dev "sudo journalctl -b $B -o short-iso-precise --no-pager | grep -iE 'uupd|tgos-failed-updates|greenboot|rollback trigger|next_deployment|fallback|staged deployment|txn|cleanup|inaliz|rpm-ostreed|Stopping|systemd-shutdown|Reached target.*(shutdown|reboot)' | grep -vE '\"module\":\"(brew|flatpak|distrobox)\"|Fetching layer|\"output\":\"  ' | tail -90 | cut -c1-330"
echo "##### the start after it: greenboot"
N=${2:?NEXT}
lab/vm-ssh.sh tgos-dev "sudo journalctl -b $N -o short-iso-precise --no-pager | grep -iE 'greenboot|tgos-failed-updates|fallback|rollback' | cut -c1-330 | head -40"
lab/vm-stop.sh tgos-dev 2>&1 | tail -1
echo "##### e202-journal exit"
