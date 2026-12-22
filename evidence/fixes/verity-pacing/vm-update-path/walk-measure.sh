#!/usr/bin/bash
# The fs-verity walk of an updated (unmarked) deployment and what it does to the VM (VIRTUAL): tgos-dev from m6-protected-0.1.9 (candidate 4,
# updated from 0.1.8, not marked), started as the release test starts it.
#   B  from 90 s after the start until 60 s after tgos-verity-migrate.service has ended: a fresh ssh login running `true` every 3 s, each its
#      own process, timed (ConnectTimeout 60, no ServerAlive); inside, a root logger (started before 90 s, writing to /run every 2 s):
#      uptime, /proc/pressure/{io,cpu,memory}, Dirty and Writeback, each D-state task's name and stack; on the host /proc/pressure/io every 2 s
#   C1 40 s into the walk: `systemctl reboot`; the serial console with the lab host's time per line until "Restarting system"
#   C2 the same after the walk has ended
export HOME=/root; set +e; set -u
SRC=/srv/tgos-lab/work/rel019c4-run-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=m6-protected-0.1.9; EV=/srv/tgos-lab/work/walk-measure
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh; mkdir -p $EV; load_vm $VM
export LAB_MEM_RESERVE_MB=${LAB_MEM_RESERVE_MB:-17600}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; pgrep -af "^qemu-system" | cut -c1-80; exit 1; }
trap 'echo; echo "STOPPED EARLY"; kill $(jobs -p) 2>/dev/null; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
now() { date -u +%T.%3N; }
SSH=(ssh -i "$LAB_KEYS/lab_ed25519" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=60 -o BatchMode=yes -p "$SSH_PORT" "$VM_USER@127.0.0.1")
cat >$EV/.walklog.sh <<'EOS'
#!/bin/bash
while :; do
  echo "# $(cut -d' ' -f1 /proc/uptime) io: $(head -1 /proc/pressure/io) | $(sed -n 2p /proc/pressure/io) cpu: $(head -1 /proc/pressure/cpu) mem: $(head -1 /proc/pressure/memory) $(grep -E '^(Dirty|Writeback):' /proc/meminfo | tr -s ' ' | tr '\n' ' ')"
  for p in /proc/[0-9]*; do s=$(cut -d' ' -f3 $p/stat 2>/dev/null); [ "$s" = D ] && { echo "  D ${p#/proc/} $(cat $p/comm 2>/dev/null)"; sed 's/^/    /' $p/stack 2>/dev/null; }; done
  sleep 2
done >>/run/lab-walklog.txt 2>&1
EOS
start_vm() {  # LABEL: revert, start, the logger as early as ssh answers
  lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1
  t0=$(date +%s.%N); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
  vssh 'sudo tee /run/lab-walklog.sh >/dev/null && sudo chmod 755 /run/lab-walklog.sh && sudo systemd-run --unit lab-walklog --collect /run/lab-walklog.sh >/dev/null 2>&1; cut -d" " -f1 /proc/uptime' <$EV/.walklog.sh 2>&1 | tail -1 | sed "s/^/$1: logger started at uptime /"; }
walk_state() { vssh 'echo "$(cut -d" " -f1 /proc/uptime) $(systemctl show -P ActiveState tgos-verity-migrate.service) $(systemctl show -P ExecMainExitTimestampMonotonic tgos-verity-migrate.service)"' 2>/dev/null; }
step "B. logins every 3 s during the walk"
start_vm B
( while :; do echo "$(now) $(head -1 /proc/pressure/io) | $(sed -n 2p /proc/pressure/io)"; sleep 2; done ) >$EV/B-host-pressure.txt 2>&1 & hp=$!
while :; do u=$(vssh 'cut -d. -f1 /proc/uptime' 2>/dev/null); [[ ${u:-0} -ge 90 ]] && break; sleep 1; done
echo "logins from uptime $u"; seen_active=""; ended=""; t=$SECONDS
( while :; do s=$(date +%s.%N); ( "${SSH[@]}" true; rc=$?; e=$(date +%s.%N); echo "$(date -u -d @${s%.*} +%T) start $s took $(echo "$e - $s" | bc) s rc=$rc" ) >>$EV/B-logins.txt 2>&1 & sleep 3; done ) & lp=$!
while (( SECONDS - t < 1800 )); do st=$(walk_state); echo "$(now) $st" >>$EV/B-walk-state.txt
  [[ $st == *" active "* || $st == *" activating "* ]] && seen_active=1
  if [[ -n $seen_active && $st == *" inactive "* ]] && [[ -z $ended ]]; then ended=$SECONDS; echo "the walk's unit ended (lab clock $(now))"; fi
  [[ -n $ended ]] && (( SECONDS - ended >= 60 )) && break; sleep 10; done
kill $lp $hp 2>/dev/null; sleep 65
vssh 'sudo cat /run/lab-walklog.txt' >$EV/B-guest-log.txt 2>&1
vssh 'sudo journalctl -b -o short-monotonic --no-pager' >$EV/B-journal.txt 2>&1
vssh 'systemctl show tgos-verity-migrate.service; echo "## the unit"; sudo journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate.service' >$EV/B-unit.txt 2>&1
grep -E "walk|synced|marked|post-copy|done" $EV/B-unit.txt | cut -c1-200 | tail -8
lab/vm-stop.sh "$VM" 2>&1 | tail -1
shutdown_rec() {  # LABEL: systemctl reboot now; the console with the host's time per line until "Restarting system"
  local m; m=$(mark); local s=$(now); vssh 'sudo systemctl reboot' >/dev/null 2>&1 &
  ( tail -c +$((m + 1)) -F "$(serial)" 2>/dev/null | while IFS= read -r l; do echo "$(now) $l"; case "$l" in *"Restarting system"*) break ;; esac; done ) >$EV/$1-console.txt &
  local tp=$!; local t=$SECONDS; while kill -0 $tp 2>/dev/null && (( SECONDS - t < 900 )); do sleep 1; done; kill $tp 2>/dev/null; pkill -f "tail -c +$((m + 1)) -F" 2>/dev/null
  echo "$1: reboot asked at $s; Restarting system at $(grep -a "Restarting system" $EV/$1-console.txt | head -1 | cut -c1-12)"; }
step "C1. a restart 40 s into the walk"
start_vm C1
while :; do st=$(walk_state); [[ $st == *" active "* ]] && break; sleep 2; done; ws=$(now); echo "C1: the walk active at $ws ($st)"; sleep 40
shutdown_rec C1
lab/vm-stop.sh "$VM" --force 2>&1 | tail -1
step "C2. a restart after the walk has ended"
start_vm C2
seen=""; t=$SECONDS; while (( SECONDS - t < 1800 )); do st=$(walk_state); [[ $st == *" active "* ]] && seen=1; [[ -n $seen && $st == *" inactive "* ]] && break; sleep 5; done; echo "C2: the walk ended ($st)"; sleep 20
shutdown_rec C2
lab/vm-stop.sh "$VM" --force 2>&1 | tail -1; trap - EXIT; echo "##### walk-measure done $(date -u +%T)"
