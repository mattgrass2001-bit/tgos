#!/usr/bin/bash
# 0.1.9 (candidate 2) checks on the installed VM tgos-iso after the release run (HANDOFF-release-0.1.9.md step 6; VIRTUAL):
#   6.12 (installed half): the first start of the installation measured `composefs` (its journal, from the boot list); two to five minutes
#        into a start the running .ostree.cfs has `t`, tgos-verity-migrate says "marked", the path unit is active; the next protected start
#        measures `composefs-verity`
#   6.3  after a login: `systemctl --user status tgos-desktop-vram` (in a VM without a graphics card's memory: "Nothing to do")
#   6.6  after a login: `lsattr -d ~/.cache`, `sudo lsattr -d /var/lib/plasmalogin/.cache` show `C`; `sudo ausearch -m avc -ts boot`, whole
#   6.9  `ls -l /etc/motd.d/boot-status` -> /run/motd.d/boot-status, that file; `sudo ausearch -m avc -ts boot -i` and
#        `sudo journalctl -b -k --grep "avc:  denied"`, whole
#   the modules (the coordinator's note): `lsmod | grep -wE "tls|bonding|sctp|rds|rxrpc|af_key"` after a login, `modinfo -F depends bonding`
# The login checks are made after a desktop login: plasmalogin's autologin for the lab user, for the next (protected) start only
# (/etc/plasmalogin.conf.d/90-lab.conf, removed afterwards), as lab/edge-cases.py does it. tgos-desktop-vram and tgos-desktop-cache run only
# in a graphical session. An ssh login's result is kept as a side note. The review before the run (2026-12-22) is applied.
export HOME=/root; set +e; set -u
SRC=/srv/tgos-lab/work/rel019c2-lists-src; RUN=/srv/tgos-lab/run; VM=tgos-iso; EV=${EV:-/srv/tgos-lab/work/rel019c2-checks-iso}
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh; mkdir -p $EV
export LAB_MEM_RESERVE_MB=${LAB_MEM_RESERVE_MB:-17600}
pgrep -f "^qemu-system-x86_64 -name tgos-$VM," >/dev/null && { echo "!! $VM runs (the release run?)"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
late() { (( $(date -u +%s) < $(date -ud 'today 21:00' +%s) )) || { echo "!! 21:00 UTC: stopping"; exit 1; }; }
HEAD='echo "# tgos-iso, $(grep -E "^IMAGE_VERSION=" /etc/os-release), VIRTUAL (lab VM, virtual TPM), $(date -u +%FT%TZ)"'
rec() {  # LABEL
  late; vssh 'sudo bash -s' >$EV/$1.txt 2>&1 <<'EOS'
echo "# tgos-iso, $(grep -E '^IMAGE_VERSION=' /etc/os-release), VIRTUAL (lab VM, virtual TPM)"
echo "# $(date -u +%FT%TZ) boot $(tr -d - </proc/sys/kernel/random/boot_id) uptime $(cut -d' ' -f1 /proc/uptime) $(tr ' ' '\n' </proc/cmdline | grep -E '^tgos\.mode=')"
echo "## ostree admin status"; ostree admin status
echo "## tgos-measure-deployment (this start)"; journalctl -b -o short-monotonic --no-pager -u tgos-measure-deployment | grep -v '^-- '
d=$(ostree admin status | sed -n "s/^\* [^ ]* \([0-9a-f]\{64\}\.[0-9]*\).*/\1/p" | head -1); echo "## ls -l and stat the running deployment's .ostree.cfs (1644 / T: the sticky bit, D-214's mark)"; ls -l /sysroot/ostree/deploy/default/deploy/$d/.ostree.cfs; stat -c '%a %A %n' /sysroot/ostree/deploy/default/deploy/$d/.ostree.cfs
echo "## journalctl -b -u tgos-verity-migrate (this start)"; journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate.service
echo "## systemctl status tgos-verity-migrate.path"; systemctl status --no-pager tgos-verity-migrate.path 2>&1 | head -6
echo "## K-11, K-13 (tgos status --json)"; tgos status --json | python3 -I -c 'import json,sys
for c in json.load(sys.stdin)["checks"]:
    if c["id"] in ("K-10","K-11","K-13"): print(c["id"], c["status"], "::", c["detail"][:300])'
EOS
  grep -E "^# |measuring 'tgos-deployment|\.ostree\.cfs$|marked|Active:|^K-1[013] " $EV/$1.txt | cut -c1-220; }
step "I0. tgos-iso as the release run left it: the installation's first start"; late
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo bash -s' >$EV/I0-first-start.txt 2>&1 <<'EOS'
echo "## journalctl --list-boots"; journalctl --list-boots --no-pager
f=$(journalctl --list-boots --no-pager | awk 'NR==2{print $2}'); echo "## the first start ($f): tgos-measure-deployment"; journalctl -b "$f" -o short-monotonic --no-pager -u tgos-measure-deployment | grep -v '^-- '
echo "## every start: its mode, its deployment word, its tgos-verity-migrate journal, a KI-232 wait"
for b in $(journalctl --list-boots --no-pager | awk 'NR>1{print $2}'); do echo "######## $b $(journalctl -b $b -o cat --no-pager -u tgos-measure-deployment | grep -o "measuring 'tgos-deployment:[^']*'" | head -1) $(journalctl -b $b -o cat --no-pager -k | grep -o 'tgos.mode=[a-z]*' | head -1)"
  journalctl -b $b -o short-monotonic --no-pager -u tgos-verity-migrate.service | grep -v '^-- '
  if journalctl -b $b -o short-monotonic --no-pager | grep -m3 'dev-zram0.device/start running'; then journalctl -b $b -o short-monotonic --no-pager >/var/tmp/lab-ki232-$b.txt; echo "KI-232: kept /var/tmp/lab-ki232-$b.txt"; fi; done
EOS
grep -E "first start|measuring" $EV/I0-first-start.txt | head -6 | cut -c1-200
step "I1. this start: wait until it is five minutes old (the mark), then 6.12's records"; late
vssh 'u=$(cut -d. -f1 /proc/uptime); [ $u -lt 300 ] && sleep $((300 - u)); true' 2>/dev/null
for i in $(seq 1 90); do late; vssh 'c=$(readlink -f /sysroot$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"))/.ostree.cfs; [ -k "$c" ] && ! systemctl -q is-active tgos-verity-migrate.service' 2>/dev/null && break; sleep 10; done
rec I1
step "a side note: the same checks after an ssh login only"; late
cat >$EV/.login-checks.sh <<'EOS'
echo "# tgos-iso, $(grep -E '^IMAGE_VERSION=' /etc/os-release), VIRTUAL (lab VM, virtual TPM)"
echo "# $(date -u +%FT%TZ) as $(id -un); graphical-session.target: $(systemctl --user is-active graphical-session.target); plasma-kwin_wayland: $(systemctl --user is-active plasma-kwin_wayland.service)"
echo "## systemctl --user status tgos-desktop-vram"; systemctl --user status --no-pager tgos-desktop-vram 2>&1 | head -12
echo "## lsattr -d ~/.cache"; lsattr -d ~/.cache 2>&1
echo "## sudo lsattr -d /var/lib/plasmalogin/.cache"; sudo lsattr -d /var/lib/plasmalogin/.cache 2>&1
echo "## ls -l /etc/motd.d/boot-status"; ls -l /etc/motd.d/boot-status 2>&1; echo "## cat /run/motd.d/boot-status"; cat /run/motd.d/boot-status 2>&1
echo "## lsmod | grep -wE 'tls|bonding|sctp|rds|rxrpc|af_key'"; lsmod | grep -wE "tls|bonding|sctp|rds|rxrpc|af_key"; echo "rc=$?"
echo "## modinfo -F depends bonding"; modinfo -F depends bonding 2>&1; echo "rc=$?"
echo "## getenforce: $(getenforce); auditd: $(systemctl is-active auditd 2>&1)"
echo "## sudo ausearch --input-logs -m avc -ts boot (whole; --input-logs: without it ausearch reads its standard input, not the log)"; sudo ausearch --input-logs -m avc -ts boot </dev/null 2>&1; echo "rc=$?"
echo "## sudo ausearch --input-logs -m avc -ts boot -i (whole)"; sudo ausearch --input-logs -m avc -ts boot -i </dev/null 2>&1; echo "rc=$?"
echo "## sudo journalctl -b -k --grep 'avc:  denied' (whole)"; sudo journalctl -b -k --no-pager --grep "avc:  denied" 2>&1; echo "rc=$?"
EOS
vssh 'bash -s' <$EV/.login-checks.sh >$EV/I1-ssh-login-side-note.txt 2>&1
step "I2. the next protected start, after the mark, with the lab user's desktop login (autologin for this start)"; late
vssh "printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf" >$EV/I2-autologin.txt 2>&1
restart I2 || exit 1; rec I2
for i in $(seq 1 60); do late; vssh 'systemctl --user is-active -q graphical-session.target && systemctl --user is-active -q plasma-kwin_wayland.service && [ "$(systemctl --user show -P ActiveState tgos-desktop-vram.service)" != activating ] && [ -z "$(systemctl --user list-jobs --no-legend tgos-desktop-vram.service)" ]' 2>/dev/null && break; sleep 5; done; sleep 10
vssh 'bash -s' <$EV/.login-checks.sh >$EV/I2-desktop-login.txt 2>&1
grep -E "^# |^## |Active:|Nothing to do|-C|\.cache$|->|rc=" $EV/I2-desktop-login.txt | head -40 | cut -c1-200
vssh 'sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; ls /etc/plasmalogin.conf.d/' 2>&1 | tee -a $EV/I2-autologin.txt
vssh 'ls /var/tmp/lab-ki232-*.txt 2>/dev/null && sudo cat /var/tmp/lab-ki232-*.txt' >$EV/I0-ki232-journals.txt 2>&1
vssh 'sudo systemctl poweroff' >/dev/null 2>&1; for i in $(seq 1 60); do pgrep -f "^qemu-system-x86_64 -name tgos-$VM," >/dev/null || break; sleep 2; done
lab/vm-stop.sh "$VM" 2>&1 | tail -1; rm -f $EV/.login-checks.sh; trap - EXIT; echo "##### iso-checks done $(date -u +%T)"
