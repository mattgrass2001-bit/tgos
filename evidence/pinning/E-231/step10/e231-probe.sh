#!/usr/bin/bash
# E-231 step 10 probe (lab VM e231-mid2 only: put in offline before its first start by e231-10.sh, removed at the end of the run).
# It records what a start shows while tgos-verity-migrate's `ostree admin post-copy` runs, when no login is possible: every login,
# root's too, waits in pam_systemd for its session, which waits for systemd-user-sessions.service, which on such a start comes only
# after the migration (step 10, attempt 1). Started by e231-probe.service after tgos-verity-migrate.service has started.
#   start 1: bootc status, ostree admin status, rpm-ostree status and ostree config get (10 s timeouts) in parallel, the lock trace
#            about 3 s and 6 s in, the state, a sample of 200 objects, the fast collect; then, once they have ended and at least 15 s
#            into the migration (at the latest 30 s), "ready for the reset" on the console, where the lab host resets the VM
#   start 2: the fast collect and the sample; about 10 s into the migration (at the latest 16 s) a clean `systemctl reboot`
#   later:   the fast collect only
# Records: /var/lib/e231-probe/<n>-<boot id>/, synced (fsync) before each console line the lab host acts on.
set -u
P=/etc/e231; V=/var/lib/e231-probe; B=$(tr -d - </proc/sys/kernel/random/boot_id)
mkdir -p $V; N=$(( $(find $V -mindepth 1 -maxdepth 1 -type d | wc -l) + 1 )); O=$V/$N-$B; mkdir -p $O; sync $V
MODE=$(tr ' ' '\n' </proc/cmdline | grep '^tgos\.mode=' | head -1)
say() { local m="E231PROBE start $N (${MODE:-no tgos.mode}) uptime $(cut -d' ' -f1 /proc/uptime): $*"; echo "$m" >>$O/probe.log; sync $O/probe.log; echo "$m"; echo "$m" >/dev/console; }
mig() {  # "ActiveState seconds-into-the-migration post-copy|no-post-copy"
  local a m pc; a=$(systemctl show -p ActiveState --value tgos-verity-migrate.service); m=$(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-verity-migrate.service)
  pgrep -f "(^|/)ostree admin post-copy" >/dev/null && pc=post-copy || pc=no-post-copy
  awk -v a="$a" -v m="${m:-0}" -v pc="$pc" '{ printf "%s %s %s\n", a, (m > 0 ? sprintf("%.1f", $1 - m / 1e6) : "-"), pc }' /proc/uptime; }
flush() { sync $O/* $O $V 2>/dev/null; }
say "begins (records in $O)"
if (( N >= 3 )); then FAST=1 bash $P/e231-collect10.sh >$O/collect-early.txt 2>&1; flush; say "recorded the start; nothing else at this start"; exit 0; fi
s=""; for _ in $(seq 120); do s=$(mig); [[ $s == "active "*" post-copy" ]] && break; sleep 0.5; done
echo "$s" >$O/caught.txt; say "the migration: $s"
if [[ $s != "active "*" post-copy" ]]; then FAST=1 bash $P/e231-collect10.sh >$O/collect-early.txt 2>&1; flush; say "post-copy was not seen running; nothing done"; exit 0; fi
bg=(); bgn=()
if (( N == 1 )); then
  for nc in "bootc-status|bootc status --format=json" "ostree-admin-status|ostree admin status" "rpm-ostree-status|rpm-ostree status" "ostree-config-get|ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity"; do
    n=${nc%%|*}; c=${nc#*|}
    { echo "# $(date -u +%T.%3N), uptime $(cut -d' ' -f1 /proc/uptime): timeout -k 2 10 $c"; timeout -k 2 10 $c; echo "rc=$?"; echo "# $(date -u +%T.%3N), uptime $(cut -d' ' -f1 /proc/uptime): ended"; } >$O/$n.txt 2>&1 &
    bg+=($!); bgn+=($n)
  done
fi
python3 -I $P/e231-verity-count.py /sysroot/ostree --sample 200 >$O/sample200.txt 2>&1 & bg+=($!); bgn+=(sample200)
FAST=1 bash $P/e231-collect10.sh >$O/collect.txt 2>&1 & bg+=($!); bgn+=(collect)
if (( N == 1 )); then
  sleep 3; python3 -I $P/e231-locktrace.py >$O/lock-trace-a.txt 2>&1
  { echo "# $(date -u +%T.%3N), uptime $(cut -d' ' -f1 /proc/uptime)"; systemctl status --no-pager -l tgos-verity-migrate.service | head -20
    echo "## the config file"; grep -A2 '^\[ex-integrity\]' /sysroot/ostree/repo/config || echo "(no [ex-integrity] in /sysroot/ostree/repo/config)"
    t=$(tr ' ' '\n' </proc/cmdline | sed -n 's/^ostree=//p' | head -1); echo "## the booted deployment's .ostree.cfs"; lsattr $(readlink -f /sysroot$t)/.ostree.cfs; } >$O/state.txt 2>&1
  sleep 2; python3 -I $P/e231-locktrace.py >$O/lock-trace-b.txt 2>&1
  goal=15; cap=30
else goal=10; cap=16; fi
for _ in $(seq 120); do
  s=$(mig); [[ $s == "active "*" post-copy" ]] || break
  i=$(echo "$s" | awk '{ print int($2) }'); busy=0; for p in "${bg[@]}"; do kill -0 $p 2>/dev/null && busy=1; done
  (( i >= cap )) && break; (( i >= goal && busy == 0 )) && break; sleep 0.5
done
{ echo "# $(date -u +%T.%3N), uptime $(cut -d' ' -f1 /proc/uptime): $s"; journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | tail -4
  echo "## post-copy"; pgrep -af "(^|/)ostree admin post-copy"
  for k in "${!bg[@]}"; do kill -0 ${bg[$k]} 2>/dev/null && echo "still running: ${bgn[$k]}"; done; } >$O/before.txt 2>&1
flush
if [[ $s != "active "*" post-copy" ]]; then say "post-copy has ended ($s); nothing done"; exit 0; fi
if (( N == 1 )); then say "ready for the reset: $s"; sleep 3600
else say "reboot now: $s"; systemctl reboot; fi
