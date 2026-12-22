#!/usr/bin/bash
# E-231 step 11 watcher (lab VM only; copied in over ssh and started with systemd-run by e231-11.sh; removed after the run).
# Usage: e231-watch.sh MODE   (A1: the walk's checks, then a clean reboot while the walk runs; A2: the power-profile switch during
# post-copy, the read test after; B1: all of them, no reboot; B1R: as A1 (if A1's walk ended too early)).
# Every 0.2 s it writes each change of: the timer's trigger, tgos-verity-migrate's state and phase (an `ostree config` child, an
# `ostree admin post-copy` child, or neither: the program's own walk), greenboot-healthcheck, tuned, tuned-ppd, is-system-running.
# While the migration runs (and at each check) it samples write-back every 2 s: Dirty and Writeback from /proc/meminfo, and the kernel
# stack of every task in D state (writeback.log).
# Records: /var/lib/e231-11/<n>-<boot id>/ (timeline.log, actions.log, writeback.log, the commands' output), synced; short lines on the
# console.
set -u
MODE=$1; V=/var/lib/e231-11; B=$(tr -d - </proc/sys/kernel/random/boot_id)
N=$(( $(find $V -mindepth 1 -maxdepth 1 -type d | wc -l) + 1 )); O=$V/$N-$B; mkdir -p $O; sync $V
up() { cut -d' ' -f1 /proc/uptime; }
now() { cut -d. -f1 /proc/uptime; }   # whole seconds of uptime: not bash's SECONDS, which follows the wall clock (a fresh install's clock is set forward by an hour during its first start, step 9)
say() { local m="E231WATCH $MODE start $N uptime $(up): $*"; echo "$m" >>$O/timeline.log; sync $O/timeline.log; echo "$m" >/dev/console; [[ -c /dev/ttyS0 ]] && echo "$m" >/dev/ttyS0 2>/dev/null; }
act() { echo "uptime $(up): $*" >>$O/actions.log; sync $O/actions.log; }
timed() {  # NAME CMD...: runs CMD, writes its output to NAME.out and "NAME: rc, seconds" to actions.log
  local n=$1; shift; local s=$(date +%s.%N) u=$(up); "$@" >$O/$n.out 2>&1; local rc=$?
  act "$n: rc=$rc, $(awk "BEGIN{printf \"%.2f\", $(date +%s.%N) - $s}") s (began at uptime $u)"; sync $O/$n.out; }
ppd_get() { if command -v powerprofilesctl >/dev/null; then powerprofilesctl get
  else busctl get-property org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile | awk '{print $2}' | tr -d '"'; fi; }
ppd_set() { if command -v powerprofilesctl >/dev/null; then timeout 60 powerprofilesctl set "$1"
  else timeout 60 busctl set-property org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile s "$1"; fi; }
ppd_switch() {  # WHEN: to performance (or balanced, if it is performance) and back, each under timeout 60; the journal around it
  local w=$1 e=$(date +%s) o t; o=$(ppd_get 2>&1); t=performance; [[ $o == performance ]] && t=balanced
  act "power profile ($w): it is '$o'; via $(command -v powerprofilesctl || echo 'busctl (no powerprofilesctl in the image)')"
  timed ppd-$w-to-$t ppd_set $t; act "power profile now '$(ppd_get 2>&1)'"
  timed ppd-$w-back-to-$o ppd_set "$o"; act "power profile now '$(ppd_get 2>&1)'"
  journalctl -o short-monotonic --no-pager --since "@$((e - 2))" -u tuned -u tuned-ppd -u rpm-ostreed >$O/ppd-$w-journal.txt 2>&1
  journalctl -o short-monotonic --no-pager --since "@$((e - 2))" | grep -E 'bootc|rpm-ostree|tuned' | grep -vE '^ +(Module|#)' >>$O/ppd-$w-journal.txt 2>&1; sync $O/ppd-$w-journal.txt; }
wb() {  # [WHY]: Dirty/Writeback and the stacks of the tasks in D state
  { echo "# uptime $(up) ${1:-}: $(grep -E '^(Dirty|Writeback):' /proc/meminfo | tr -s ' ' | tr '\n' ' ')"
    ps -eLo pid=,tid=,stat=,comm= | awk '$3 ~ /^D/' | while read -r p t st c; do echo "  D $p/$t $c wchan $(cat /proc/$p/task/$t/wchan 2>/dev/null)"
      head -12 /proc/$p/task/$t/stack 2>/dev/null | sed 's/^/      /'; done; } >>$O/writeback.log 2>&1; }
readtest() {  # WHEN FILE: 200 MiB with O_DIRECT (falls back to a plain read if O_DIRECT is refused)
  local f=$2; [[ -r $f ]] || { f=$(find /usr/lib64 -xdev -type f -size +200M 2>/dev/null | head -1); act "dd-$1: $2 missing; $f instead"; }
  set -- $1 "$f"; wb "before dd-$1"
  timed dd-$1 dd if="$2" of=/dev/null bs=1M count=200 iflag=direct
  grep -q "Invalid argument" $O/dd-$1.out && { act "dd-$1: O_DIRECT refused; plain read"; timed dd-$1-plain dd if="$2" of=/dev/null bs=1M count=200; }; }
walk_actions() {
  act "the walk's checks begin"; cat /sys/block/*/queue/scheduler >$O/schedulers.txt 2>&1; for f in /sys/block/*/queue/scheduler; do echo "$f: $(cat $f)"; done >>$O/schedulers.txt
  wb "the walk's checks"; timed walk-bootc-status timeout 30 bootc status --format=json &
  timed walk-ostree-admin-status timeout 30 ostree admin status &
  readtest walk /usr/lib64/libQt6WebEngineCore.so.6.11.2 &
  wait; [[ $MODE == A1 || $MODE == B1 || $MODE == B1R ]] && ppd_switch walk; act "the walk's checks end"; }
say "begins (records in $O)"
last=""; phase=none; wdone=0; pdone=0; walk_since=""; wpid=""; ppid=""; seen=0; t0=$(now); lastwb=0; pc_first=""; pc_last=""; fast=0
while (( $(now) - t0 < 1800 )); do
  s=$(systemctl show -p Id,ActiveState,Result,LastTriggerUSecMonotonic tgos-verity-migrate.timer tgos-verity-migrate.service greenboot-healthcheck.service tuned.service tuned-ppd.service 2>/dev/null \
      | awk -F= '/^Id=/{id=$2} /^ActiveState=/{a[id]=$2} /^Result=/{r[id]=$2} /^LastTriggerUSecMonotonic=/{if ($2 != "0") tr=$2}
        END{printf "timer %s; migrate %s/%s; greenboot %s/%s; tuned %s; tuned-ppd %s", (tr ? "fired" : "waiting"), a["tgos-verity-migrate.service"], r["tgos-verity-migrate.service"], a["greenboot-healthcheck.service"], r["greenboot-healthcheck.service"], a["tuned.service"], a["tuned-ppd.service"]}')
  if pgrep -f "(^|/)ostree admin post-copy" >/dev/null; then phase=post-copy
  elif pgrep -f "(^|/)ostree config" >/dev/null; then phase=ostree-config
  elif [[ $s == *"migrate active"* || $s == *"migrate activating"* ]]; then phase=program; else phase=none; fi
  cur="$s; phase $phase; system $(systemctl is-system-running 2>/dev/null)"
  [[ $cur != "$last" ]] && { echo "uptime $(up): $cur" >>$O/timeline.log; sync $O/timeline.log; last=$cur; }
  [[ $phase != none ]] && { seen=1; (( $(now) - lastwb >= 2 )) && { wb "$phase"; lastwb=$(now); }; }
  [[ $phase == post-copy ]] && { [[ -z $pc_first ]] && pc_first=$(up); pc_last=$(up); }
  if [[ $phase == program ]]; then [[ -z $walk_since ]] && walk_since=$(now); else walk_since=""; fi
  if (( wdone == 0 )) && [[ -n $walk_since ]] && (( $(now) - walk_since >= 3 )) && [[ $MODE != A2 ]]; then wdone=1; walk_actions & wpid=$!; fi
  if [[ $phase == post-copy ]] && (( pdone == 0 )) && [[ $MODE == A2 || $MODE == B1 ]]; then pdone=1; say "post-copy is running: the power profile switch"; ppd_switch post-copy & ppid=$!; fi
  if [[ $MODE == A1 || $MODE == B1R ]] && [[ -n $wpid ]] && ! kill -0 $wpid 2>/dev/null; then
    if [[ $phase == program ]]; then
      systemctl status --no-pager -l tgos-verity-migrate.timer tgos-verity-migrate.service >$O/units-status.txt 2>&1
      journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate -u tgos-verity-migrate.timer >$O/migrate-journal.txt 2>&1; wb "reboot"; sync $O/*
      say "reboot now: the walk is running ($cur)"; sync; systemctl reboot || act "systemctl reboot failed: rc=$?"; sleep 600; exit 1; fi
    say "the walk ended before its checks did; no reboot at this start ($cur)"; wpid=""
  fi
  if [[ $phase == none ]] && [[ $s != *"migrate active"* && $s != *"migrate activating"* ]] && { (( seen )) || [[ $s == "timer fired"*"migrate inactive"* || $s == "timer fired"*"migrate failed"* ]]; } \
     && [[ $(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-verity-migrate.service) != 0 ]] && [[ -z $(systemctl list-jobs --no-legend tgos-verity-migrate.service 2>/dev/null) ]]; then
    (( seen )) || act "the timer fired and the service is inactive without a phase seen: the migration had nothing to do, or ended between two samples"
    act "post-copy: $([[ -n $pc_first ]] && echo "first seen at uptime $pc_first, last seen at $pc_last" || echo "not seen"); the power-profile switch during it: $( (( pdone )) && echo started || echo not done)"
    [[ $MODE == A2 || $MODE == B1 ]] && (( pdone == 0 )) && say "post-copy was not caught: no power-profile switch during it"
    [[ -n $ppid ]] && wait $ppid; [[ -n $wpid ]] && wait $wpid
    if [[ $s == *"migrate inactive/success"* ]] && [[ $MODE != A1 ]]; then
      act "MemoryPeak: $(systemctl show -p MemoryPeak --value tgos-verity-migrate.service)"; readtest after /usr/lib/locale/locale-archive.real; fi
    journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate -u tgos-verity-migrate.timer >$O/migrate-journal.txt 2>&1; systemctl status --no-pager -l tgos-verity-migrate.timer tgos-verity-migrate.service >$O/units-status.txt 2>&1
    sync $O/*; say "the migration has ended ($cur)"; exit 0
  fi
  if [[ $phase == program ]]; then sleep 0.05; else sleep 0.2; fi
done
say "30 minutes without the migration's end ($cur)"; sync $O/*
