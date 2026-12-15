#!/usr/bin/bash
# E-170, case 7: greenboot's own lines in the start after the locked shutdown, read from tgos-dev's kept journal (the VM as the
# back test left it; it is not reverted). The case's boot before the shutdown: 8694231e-5513-4d57-972f-abf8cd4bedf8 (vm.txt).
set -u; cd /work/tgos; B=8694231e55134d57972fabf8cd4bedf8
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
step "tgos-dev started as the back test left it"
lab/vm-start.sh tgos-dev --wait-ssh 300 2>&1 | tail -1
lab/vm-ssh.sh tgos-dev 'timeout 300 systemctl is-system-running --wait; true'
lab/vm-ssh.sh tgos-dev 'sudo journalctl --list-boots --no-pager | tail -14'
N=$(lab/vm-ssh.sh tgos-dev "sudo journalctl --list-boots --no-pager" | awk -v b=$B 'f{print $2; exit} $2==b{f=1}')
step "the shutdown of case 7 (boot $B): greenboot's trigger and ostree's finalization"
lab/vm-ssh.sh tgos-dev "sudo journalctl -b $B -o short-iso --no-pager | grep -iE 'greenboot|rollback.trigger|finaliz|lock' | grep -v 'audit\[' | tail -40"
step "the first start after it (boot $N): greenboot"
lab/vm-ssh.sh tgos-dev "sudo journalctl -b $N -o short-iso --no-pager | grep -iE 'greenboot|grub kernel fallback|expected deployment|rollback|tgos-failed-updates|50-tgos' | grep -v 'audit\[' | head -60"
step "its grubenv now, and the deployments"
lab/vm-ssh.sh tgos-dev 'sudo grub2-editenv list; rpm-ostree status | grep -E "Version|Digest|^[ ●*]" | head -20; rpm -q greenboot'
lab/vm-stop.sh tgos-dev 2>&1 | tail -1
echo "##### greenboot-journal exit"
