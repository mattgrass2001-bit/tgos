#!/usr/bin/bash
# E-269 (case B) watcher, after E-231 step 11's (lab VM only; copied in over ssh and started with systemd-run; removed afterwards).
# Usage: e269-watch.sh MODE   (P: the probes: during the walk three timed power-profile switches, about 5 s, 25 s and 45 s into it, and
# every `mount` and `bootc` process timed; Q: quiet: only the timeline and Dirty/Writeback, for the paired runs' walk time and peak Dirty).
# Every 0.2 s (0.05 s during the walk) it writes each change of the timer, tgos-verity-migrate's state and phase, greenboot-healthcheck,
# tuned, tuned-ppd and is-system-running (timeline.log); every 2 s while the migration runs Dirty and Writeback from /proc/meminfo and,
# in mode P, the kernel stack of every task in D state (writeback.log); in mode P each mount and bootc process with its first and last
# sighting (calls.log). At the end the service's journal (its line "the walk synced its filesystem N times in S s").
# Records: /var/lib/e231-11/<n>-<boot id>/, synced; short lines on the console.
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
wb() {  # [WHY]: Dirty/Writeback and (mode P) the stacks of the tasks in D state
  [[ $MODE == Q ]] && { echo "# uptime $(up) ${1:-}: $(grep -E '^(Dirty|Writeback):' /proc/meminfo | tr -s ' ' | tr '\n' ' ')" >>$O/writeback.log; return; }
  { echo "# uptime $(up) ${1:-}: $(grep -E '^(Dirty|Writeback):' /proc/meminfo | tr -s ' ' | tr '\n' ' ')"
    ps -eLo pid=,tid=,stat=,comm= | awk '$3 ~ /^D/' | while read -r p t st c; do echo "  D $p/$t $c wchan $(cat /proc/$p/task/$t/wchan 2>/dev/null)"
      head -12 /proc/$p/task/$t/stack 2>/dev/null | sed 's/^/      /'; done; } >>$O/writeback.log 2>&1; }
readtest() {  # WHEN FILE: 200 MiB with O_DIRECT (falls back to a plain read if O_DIRECT is refused)
  local f=$2; [[ -r $f ]] || { f=$(find /usr/lib64 -xdev -type f -size +200M 2>/dev/null | head -1); act "dd-$1: $2 missing; $f instead"; }
  set -- $1 "$f"; wb "before dd-$1"
  timed dd-$1 dd if="$2" of=/dev/null bs=1M count=200 iflag=direct
  grep -q "Invalid argument" $O/dd-$1.out && { act "dd-$1: O_DIRECT refused; plain read"; timed dd-$1-plain dd if="$2" of=/dev/null bs=1M count=200; }; }
walk_actions() {  # mode P: three switches, about 5 s, 25 s and 45 s into the walk, each to performance and back (timeout 60 each)
  act "the walk's switches begin (the walk seen from uptime $walk_since0)"; cat /sys/block/*/queue/scheduler >$O/schedulers.txt 2>&1
  local k; for k in 1 2 3; do
    while (( $(now) - walk_since < (k == 1 ? 5 : (k == 2 ? 25 : 45)) )); do sleep 0.2; case $(phase) in post-copy|none) break 2 ;; esac; done
    wb "switch $k"; ppd_switch walk$k; done
  act "the walk's switches end"; }
phase() { if pgrep -f "(^|/)ostree admin post-copy" >/dev/null; then echo post-copy; elif pgrep -f "(^|/)ostree config" >/dev/null; then echo ostree-config
  elif [[ $(systemctl show -p ActiveState --value tgos-verity-migrate.service) == activ* ]]; then echo program; else echo none; fi; }
declare -A first last cmd
track() {  # mode P: every mount and bootc process, its first and last sighting
  local p c; while read -r p c; do [[ -z ${first[$p]:-} ]] && { first[$p]=$(up); cmd[$p]=$c; }; last[$p]=$(up); done < <(ps -eo pid=,args= | awk '$2 ~ /(^|\/)(mount|bootc)$/ || $2 ~ /^\/tmp\/\.tmp/ {print}'); }
say "begins (records in $O)"
last=""; phase=none; cfg=0; walk_since0=""; wdone=0; pdone=0; walk_since=""; wpid=""; ppid=""; seen=0; t0=$(now); lastwb=0; pc_first=""; pc_last=""; fast=0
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
  [[ $phase == ostree-config ]] && cfg=1   # the walk starts after the setting's `ostree config` (or 1 s into the service without one)
  if (( wdone == 0 )) && [[ -n $walk_since ]] && [[ $MODE == P ]] && { (( cfg )) || (( $(now) - walk_since >= 1 )); }; then
    wdone=1; walk_since0=$(up); export walk_since walk_since0; walk_actions & wpid=$!; fi
  [[ $MODE == P && $phase != none ]] && track
  if [[ $phase == none ]] && [[ $s != *"migrate active"* && $s != *"migrate activating"* ]] && { (( seen )) || [[ $s == "timer fired"*"migrate inactive"* || $s == "timer fired"*"migrate failed"* ]]; } \
     && [[ $(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-verity-migrate.service) != 0 ]] && [[ -z $(systemctl list-jobs --no-legend tgos-verity-migrate.service 2>/dev/null) ]]; then
    (( seen )) || act "the timer fired and the service is inactive without a phase seen: the migration had nothing to do, or ended between two samples"
    act "post-copy: $([[ -n $pc_first ]] && echo "first seen at uptime $pc_first, last seen at $pc_last" || echo "not seen"); the power-profile switch during it: $( (( pdone )) && echo started || echo not done)"
    [[ $MODE == P ]] && track; [[ $MODE == P ]] && for q in "${!first[@]}"; do echo "pid $q: ${cmd[$q]} | first $q seen at uptime ${first[$q]}, last at ${last[$q]}"; done | sort -t: -k2 >$O/calls.log
    [[ -n $ppid ]] && wait $ppid; [[ -n $wpid ]] && wait $wpid
    act "MemoryPeak: $(systemctl show -p MemoryPeak --value tgos-verity-migrate.service)"
    journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate -u tgos-verity-migrate.timer >$O/migrate-journal.txt 2>&1; systemctl status --no-pager -l tgos-verity-migrate.timer tgos-verity-migrate.service >$O/units-status.txt 2>&1
    sync $O/*; say "the migration has ended ($cur)"; exit 0
  fi
  if [[ $phase == program ]]; then sleep 0.05; else sleep 0.2; fi
done
say "30 minutes without the migration's end ($cur)"; sync $O/*
