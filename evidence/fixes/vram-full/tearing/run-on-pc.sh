#!/usr/bin/env bash
# The whole experiment of KI-82 with tearing, on a PC with a Radeon card and KWin. Run as the desktop's user, from the repository's root:
#
#   bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT        OUT: a folder that does not exist yet
#
# From a remote shell, as a service of the desktop's user, so that it does not depend on that shell:
#   systemd-run --user --unit=tgos-ki82 --same-dir bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT
#
# There are two plans. PLAN=gentle is the default and the one to run. PLAN=heavy is the first plan; it is kept, and it is refused unless HEAVY_I_KNOW=yes is set too,
# because on 2026-12-22 its load disturbed other programs on the PC it ran on (see README.md in this folder).
#
# What both do, one thing after the other:
#   a  checks: vramfull.py check passes, "sudo -n" works, the session is not locked, a screen is on, and a kernel trace of one second can be made (OUT/raw/idle);
#      in the gentle plan also: sudo works without a terminal, and the list of the compositor's buffers can be read (OUT/gemwatch/idle.csv)
#   b  readings before (OUT/raw/before.txt, and the kernel's whole list of buffers OUT/raw/gem-info-before.txt)
#   c to e  the plan's runs, see below
#   f  readings after (OUT/raw/after.txt), the analysis of each trace (OUT/analysis) and OUT/SUMMARY.txt
#   g  OUT/publish: a copy of what may be published, with the account's name, the PC's name and home paths taken out and checked for
#
# PLAN=gentle (bench/vramgentle.py: a "balloon" that only holds the card's memory and never draws, and a fullscreen window):
#   c  "main": a kernel trace and gemwatch.py; vramgentle.py run with its own plan (tearing:A, tearing:B, tearing:A, tearing:B, vsync:A, vsync:B)
#      -> OUT/main, OUT/raw/main, OUT/gemwatch/main.csv
#   c2 "through": only if no turn of main has an alarm and main ran to its end, and THROUGH_MIB is not 0: two more turns, tearing:A and tearing:B, in which the
#      balloon grows THROUGH_MIB MiB further after the first sign before it holds (--after-sign-mib), or to its last level if that comes first. KWin's pictures are the last to leave the card, so little
#      growth may be left after the sign: vramgentle.py's report says how much it was. Repeated refusals are shown only if the counts show them
#      -> OUT/through, OUT/raw/through, OUT/gemwatch/through.csv
#   d  "debug": only if no turn before it has an alarm, both runs before it ran to their end, and "vramgentle.py cap OUT/main" prints a level: one more turn tearing:A up to that
#      level, with a trace and gemwatch.py; at its first sign the kernel writes its atomic debug lines for BURST seconds -> OUT/debug, OUT/raw/debug, OUT/gemwatch/debug.csv
#      The lines begin about half a second after the sign, when the refusals may be over: no such line does not mean that nothing was refused. The trace has every check
#   After each run every OUT/NAME/*/result.json is read. An alarm in one of them ends everything but f and g. Before each run and at the end the journal since this script's
#   begin is looked at too, so that harm between two runs counts.
#   At the very end the slice tgosvramtest.slice, in which the balloon runs, is stopped if it is still there.
#
# PLAN=heavy (bench/vramfull.py: a Vulkan load that fills the card beyond its size):
#   c  vramfull.py run --tearing, R turns of each setting, with a kernel trace         -> OUT/tearing, OUT/raw/tearing
#   d  vramfull.py run without --tearing, R2 turns of each setting, with a trace       -> OUT/vsync, OUT/raw/vsync
#   e  one more turn of setting A with --tearing and a trace; in its middle the kernel writes its atomic debug lines for BURST seconds -> OUT/debug, OUT/raw/debug
#
# OUT/raw is NOT for publication before somebody has looked at it: the kernel's traces, log lines and lists of buffers name every program that ran.
#
# Root is used for trace.sh, debugburst.sh and gemwatch.py (which only reads). Nothing is installed. Everything is put back at any end: vramgentle.py and vramfull.py
# put back dmem.low and end their programs, debugburst.sh puts back the kernel's debug value, and this script ends gemwatch.py, removes the tracing instance and
# stops the balloon's slice. It stops at once when Xwayland or KWin has ended.
#
# Variables, both plans: PLAN=gentle, TRACE_KIB=16384, BO_SIZE=33423360 (the bytes of one of KWin's pictures, for the analysis).
#   gentle: GENTLE_ARGS (empty; more arguments for "vramgentle.py run", in every run), THROUGH_MIB=96 (0: no "through" run; at most 192 with the driver's --hold 4), BURST=3 (at most 5), TRACE_BO_SIZE=0 (what trace.sh gets as BO_SIZE; 0: every
#           move of every buffer is recorded), GEMWATCH_SECONDS=900 (gemwatch.py ends by itself after this time).
#   heavy:  HEAVY_I_KNOW=yes, R=3 S=20 M=512 (turns, seconds of filling, MiB more than the card holds, as vramfull.py takes them), R2=2, BURST=1.5.
# For the tests only: VRAMFULL and VRAMGENTLE (the commands in place of "python3 bench/vramfull.py" and "python3 bench/vramgentle.py"), SYS (/sys), PROC (/proc),
# IDLE_SECONDS (1), GEMWATCH_WAIT (5; seconds gemwatch.py gets to end at its stop file), DRM_DEBUG_FILE.
#
# Exit codes: 0 all steps ran. 2 wrong call, or PLAN=heavy without HEAVY_I_KNOW=yes. 10 vramfull.py check failed. 11 no sudo. 12 the session is locked or the screen is
# off. 13 something else of this kind is running. 14 a kernel trace could not be made or written. 15 the list of the compositor's buffers could not be read.
# 20 Xwayland or KWin ended. 21 the gentle test raised an alarm, or the journal shows harm since the begin. 22 vramgentle.py did not run to its end, or a turn's result cannot be read. 130 somebody ended it.
set -u
trap '' TSTP                             # Ctrl+Z must not stop anything here: a stopped test would keep the card full. Every program started from here inherits this

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PLAN=${PLAN:-gentle}
R=${R:-3} S=${S:-20} M=${M:-512} R2=${R2:-2} TRACE_KIB=${TRACE_KIB:-16384} BO_SIZE=${BO_SIZE:-33423360}
if [ "$PLAN" = heavy ]; then
    BURST=${BURST:-1.5} TRACE_BO_SIZE=${TRACE_BO_SIZE:-$BO_SIZE}
else
    BURST=${BURST:-3} TRACE_BO_SIZE=${TRACE_BO_SIZE:-0}
fi
VRAMFULL=${VRAMFULL:-python3 bench/vramfull.py}
VRAMGENTLE=${VRAMGENTLE:-python3 bench/vramgentle.py}
GENTLE_ARGS=${GENTLE_ARGS:-}
THROUGH_MIB=${THROUGH_MIB:-96}
GEMWATCH_SECONDS=${GEMWATCH_SECONDS:-900}
GEMWATCH_WAIT=${GEMWATCH_WAIT:-5}
SYS=${SYS:-/sys}
PROC=${PROC:-/proc}
DRM_DEBUG=${DRM_DEBUG_FILE:-$SYS/module/drm/parameters/debug}
IDLE_SECONDS=${IDLE_SECONDS:-1}
SLICE=tgosvramtest.slice                # the balloon's slice, as vramgentle.py names it
OUT=${1:-}
CHILD=""
STOPPED=""
CODE=0
TOOL=vramfull.py                        # the program that a run of this plan is; for the words only
GEMWATCH="" GEMSTOP="" GEMFILE=""       # gemwatch.py while it runs: the process of its sudo, its stop file, its output
NO_DEBUG=""                             # gentle: why the debug turn was not run
SLICE_NOTE=""

die() { printf 'run-on-pc.sh: %s\n' "$2" >&2; exit "$1"; }
say() { printf '%s\n' "$*"; printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" >>"$OUT/log.txt"; }
vramfull() {
    # shellcheck disable=SC2086  # the command and its first arguments are words
    $VRAMFULL "$@"
}
vramgentle() {
    # shellcheck disable=SC2086  # the command and its first arguments are words
    $VRAMGENTLE "$@"
}
root_tool() { sudo -n env "BO_SIZE=$TRACE_BO_SIZE" bash "$HERE/$1" "${@:2}"; }
gemwatch() { sudo -n python3 -I "$HERE/gemwatch.py" "$@"; }                  # root; it only reads
pids_of() { pgrep -u "$(id -u)" -x "$1" | sort -n | tr '\n' ' ' | sed 's/ $//'; }
nap() { sleep "$1" & wait $!; }          # a sleep that a signal ends
# quoted WORD: the word in single quotes, for a command line that is split as a shell splits it. A quote inside it becomes '\''.
quoted() {
    local q="'"
    printf "'%s'" "${1//$q/$q\\$q$q}"
}

# outlast PID: wait until this program, which runs in the background, has ended, and give its exit code. A signal to this script is acted on at once (on_signal), and the
# wait goes on after it: the program is given the time to put its things back.
outlast() {
    local code=0 late=0
    while :; do
        wait "$1"
        code=$?
        kill -0 "$1" 2>/dev/null || break
    done
    wait "$1" 2>/dev/null                           # a wait that a signal ended has not taken the exit code yet; one that has taken it makes this one give 127
    late=$?
    [ "$late" -eq 127 ] || code=$late
    return "$code"
}
# ended PID: this child of the script has ended. It may be root's (sudo), so no signal can ask it; /proc can be read for every process.
ended() {
    local stat
    stat=$(cat "/proc/$1/stat" 2>/dev/null) || return 0
    case "${stat##*) }" in Z*) return 0 ;; esac
    return 1
}
# waited PID TENTHS: wait until it has ended, at most that long. Exit code 0: it has.
waited() {
    local n=0
    while ! ended "$1"; do
        [ "$n" -lt "$2" ] || return 1
        sleep 0.1
        n=$((n + 1))
    done
}

# gemwatch_start NAME [SECONDS]: write where the compositor's buffers lie into OUT/gemwatch/NAME.csv, in the background, until gemwatch_stop.
gemwatch_start() {
    mkdir -p "$OUT/gemwatch"
    GEMFILE="$OUT/gemwatch/$1.csv"
    GEMSTOP="$OUT/raw/gemwatch-$1.stop"
    rm -f "$GEMSTOP"
    # Not through the function above: GEMWATCH has to be sudo itself, which hands a signal on to its program.
    # shellcheck disable=SC2024  # the log is this account's file, and this account's shell writes it
    sudo -n python3 -I "$HERE/gemwatch.py" --pid "${KWIN%% *}" --out "$GEMFILE" --stop-file "$GEMSTOP" --seconds "${2:-$GEMWATCH_SECONDS}" --debugfs "$SYS/kernel/debug" >>"$OUT/log.txt" 2>&1 &
    GEMWATCH=$!
}
# End gemwatch.py: by its stop file; if it is not gone after GEMWATCH_WAIT seconds, by a signal through sudo; then by SIGKILL. Called at every end.
# shellcheck disable=SC2317  # called by the trap too
gemwatch_stop() {
    local own
    [ -n "$GEMWATCH" ] || return 0
    : >"$GEMSTOP"
    if ! waited "$GEMWATCH" $((GEMWATCH_WAIT * 10)); then
        say "gemwatch.py did not end at its stop file within $GEMWATCH_WAIT s; it is ended through sudo"
        sudo -n kill -TERM "$GEMWATCH" 2>>"$OUT/log.txt"
        if ! waited "$GEMWATCH" 20; then
            own=$(sed -n '1s/^# gemwatch.py, process \([0-9][0-9]*\):.*/\1/p' "$GEMFILE" 2>/dev/null)          # its own number, in the first line it wrote
            if [ -n "$own" ] && tr '\0' ' ' <"/proc/$own/cmdline" 2>/dev/null | grep -q 'gemwatch\.py'; then
                sudo -n kill -KILL "$own" 2>>"$OUT/log.txt"
            fi
            sudo -n kill -KILL "$GEMWATCH" 2>>"$OUT/log.txt"
            waited "$GEMWATCH" 20 || say "GEMWATCH.PY COULD NOT BE ENDED (process $GEMWATCH); it only reads, and ends by itself $GEMWATCH_SECONDS s after its start"
        fi
    fi
    ! ended "$GEMWATCH" || wait "$GEMWATCH" 2>/dev/null
    GEMWATCH=""
    rm -f "$GEMSTOP"
}

# shellcheck disable=SC2317  # called by the trap
on_signal() {
    if [ -z "$STOPPED" ]; then
        STOPPED="somebody ended the experiment"
        CODE=130
    fi
    [ -z "$CHILD" ] || kill -TERM "$CHILD" 2>/dev/null
}
# After the steps, and the last thing at any end: no program of this script, no tracing instance and no slice of the balloon stay behind.
# shellcheck disable=SC2317  # called by the trap too
cleanup() {
    if [ -n "$CHILD" ] && kill -0 "$CHILD" 2>/dev/null; then
        kill -TERM "$CHILD" 2>/dev/null
        outlast "$CHILD"
    fi
    [ ! -d "$OUT" ] || gemwatch_stop
    if [ -d "$OUT" ] && root_tool trace.sh status >/dev/null 2>&1; then
        say "a tracing instance was still there; it is stopped and removed"
        mkdir -p "$OUT/raw/left-over"
        root_tool trace.sh stop "$OUT/raw/left-over" >>"$OUT/log.txt" 2>&1 || say "THE TRACING INSTANCE COULD NOT BE REMOVED; see log.txt"
    fi
    if [ "$PLAN" = gentle ] && [ -d "$OUT" ] && systemctl --user is-active --quiet "$SLICE" 2>/dev/null; then          # only after vramgentle.py has ended
        if systemctl --user stop "$SLICE" >>"$OUT/log.txt" 2>&1; then
            SLICE_NOTE="the slice $SLICE was still there after the test; it was stopped"
        else
            SLICE_NOTE="THE SLICE $SLICE WAS STILL THERE AND COULD NOT BE STOPPED (see log.txt); try: systemctl --user stop $SLICE"
        fi
        say "$SLICE_NOTE"
    fi
}

# Is everything that must not end still there? If not, nothing more is started.
whole() {
    [ -z "$STOPPED" ] || return 1
    if [ "$(pids_of kwin_wayland)" != "$KWIN" ]; then
        STOPPED="KWin ended or was started again"
        CODE=20
    elif [ -n "$XWAYLAND" ] && [ "$(pids_of Xwayland)" != "$XWAYLAND" ]; then
        STOPPED="Xwayland ended, and every X11 program with it"
        CODE=20
    fi
    [ -z "$STOPPED" ]
}

# Why the picture of the desktop cannot be seen now, in words. Nothing: it can.
not_in_view() {
    local id found="" props connector on=""
    for id in $(loginctl list-sessions --no-legend 2>/dev/null | awk -v uid="$(id -u)" '$2 == uid { print $1 }'); do
        props=$(loginctl show-session "$id" -p Type -p Class -p Active -p LockedHint 2>/dev/null)
        printf '%s\n' "$props" | grep -qxE 'Type=(wayland|x11)' || continue
        printf '%s\n' "$props" | grep -qx 'Class=user' || continue
        found=$id
        printf '%s\n' "$props" | grep -qx 'LockedHint=no' || { echo "the session is locked (LockedHint of session $id is not 'no')"; return; }
        printf '%s\n' "$props" | grep -qx 'Active=yes' || { echo "the session is not the active one on its seat"; return; }
    done
    [ -n "$found" ] || { echo "this account has no graphical session (loginctl)"; return; }
    for connector in "$SYS"/class/drm/card*-*; do
        [ "$(cat "$connector/status" 2>/dev/null)" = connected ] && [ "$(cat "$connector/dpms" 2>/dev/null)" = On ] && on=yes
    done
    [ -n "$on" ] || echo "no connected screen is on (dpms in $SYS/class/drm)"
}

# readings before|after. The kernel's list of buffers is kept whole under raw/, with the names of the programs. The programs are also numbered without their names,
# and "after" says for each number of "before" whether the same process still runs.
readings() {
    local list="$OUT/raw/gem-info-$1.txt" names="$OUT/raw/programs-$1.txt"
    {
        echo "time (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"
        echo "kernel: $(uname -r)"
        echo "kwin_wayland: pids $(pids_of kwin_wayland)"
        echo "Xwayland: pids $(pids_of Xwayland)"
        echo "the kernel's debug value (drm.debug): $(cat "$DRM_DEBUG" 2>/dev/null || echo "could not be read")"
        echo "vramfull.py check (dmem.low of session.slice and app.slice, bytes in use on the card and off it):"
        vramfull check 2>&1 | sed 's/^/  /'
        echo "programs that hold memory of the card, and how many clients of each (amdgpu_gem_info; names only):"
        # The folder can be read by root alone. Each card's list is taken once, by its real path (the folder has links to it).
        if gemwatch dump --debugfs "$SYS/kernel/debug" >"$list" 2>>"$OUT/log.txt"; then
            awk '$1 == "pid" && $3 == "command" { name = $0; sub(/^pid +[0-9]+ command /, "", name); sub(/:$/, "", name); print name }' "$list" | sort | uniq -c | sed 's/^/  /'
            echo "buffers of 11010048 bytes without a place (NONE): $(awk '$2 == 11010048 && $4 == "NONE" { n++ } END { print n + 0 }' "$list")"
            echo "the programs with buffers, by number and without names (the names: raw/programs-$1.txt):"
            if [ "$1" = before ]; then
                python3 -I "$HERE/gemwatch.py" programs "$list" "$names" --proc "$PROC" 2>>"$OUT/log.txt"
            else
                python3 -I "$HERE/gemwatch.py" programs "$list" "$names" --proc "$PROC" --compare "$OUT/raw/programs-before.txt" 2>>"$OUT/log.txt"
            fi | sed 's/^/  /'
        else
            echo "  could not be read"
        fi
    } >"$OUT/raw/$1.txt"
}

# traced NAME vramfull-arguments...: one run of vramfull.py with a kernel trace of its own. With BURST_IN=yes the kernel's debug lines are taken in the middle of its first turn.
traced() {
    local name=$1 code watcher untraced=""
    shift
    whole || return 1
    mkdir -p "$OUT/raw/$name"                                # this account's folder; root's tools put their files into it and give them to this account
    say "== $name: the kernel trace starts"
    if ! root_tool trace.sh start "$TRACE_KIB" >>"$OUT/log.txt" 2>&1; then
        STOPPED="the kernel trace could not be started for $name (see log.txt)"
        CODE=14
        return 1
    fi
    say "== $name: vramfull.py run $* (its output: $name.log)"
    # Not through the function above: CHILD has to be vramfull.py itself, which a signal can ask to end, and not a shell around it.
    # shellcheck disable=SC2086  # the command and its first arguments are words
    $VRAMFULL run "$@" --out "$OUT/$name" >"$OUT/$name.log" 2>&1 &
    CHILD=$!
    BURST_IN=${BURST_IN:-no} keep_watch "$name" &
    watcher=$!
    outlast "$CHILD"
    code=$?
    CHILD=""
    outlast "$watcher"                                       # it ends by itself when vramfull.py has ended, and after its debug lines
    say "== $name: vramfull.py ended with $code"
    [ ! -d "$OUT/$name" ] || vramfull report "$OUT/$name" >"$OUT/$name/report.txt" 2>>"$OUT/log.txt"
    if ! root_tool trace.sh stop "$OUT/raw/$name" >>"$OUT/log.txt" 2>&1; then
        say "the trace of $name could not be written (see log.txt)"
        untraced="the kernel trace of $name could not be written"
    fi
    if [ -e "$OUT/$name.gone" ]; then
        STOPPED=$(cat "$OUT/$name.gone")
        CODE=20
        rm -f "$OUT/$name.gone"
    elif grep -qE '"xwayland_ended": [1-9]' "$OUT/$name"/[0-9][0-9]-[AB]/result.json 2>/dev/null; then          # as vramfull.py writes it: one key on each line
        STOPPED="KWin wrote that Xwayland ended, and every X11 program with it"
        CODE=20
    elif [ "$code" -eq 130 ] && [ -z "$STOPPED" ]; then
        STOPPED="vramfull.py was ended by somebody"
        CODE=130
    elif [ -n "$untraced" ] && [ -z "$STOPPED" ]; then                         # the traces are what this is for: without one, no further step
        STOPPED=$untraced
        CODE=14
    fi
    whole
}

# Beside a run of vramfull.py or vramgentle.py, which is CHILD: end it in its own orderly way as soon as Xwayland or KWin is gone, and in the heavy run "debug" take the
# kernel's debug lines once in the middle of the filling. This is a shell of its own: what it finds it writes into files.
keep_watch() {
    local name=$1 burst=$BURST_IN since=""
    while kill -0 "$CHILD" 2>/dev/null; do
        if ! whole; then
            printf '%s\n' "$STOPPED" >"$OUT/$name.gone"
            say "STOPPED: $STOPPED; $TOOL is asked to end"
            kill -TERM "$CHILD" 2>/dev/null
            return
        fi
        if [ "$burst" = yes ] && [ -e "$OUT/$name/00-A/load.csv" ]; then          # the filling program writes this file from its start; the card is full after a third of its time
            since=${since:-$(date +%s%N)}
            if [ $((($(date +%s%N) - since) / 1000000)) -ge $((S * 500)) ]; then                 # half of S, in milliseconds
                burst="done"
                say "== $name: the kernel's atomic debug lines for $BURST s"
                root_tool debugburst.sh "$OUT/raw/$name" "$BURST" >>"$OUT/log.txt" 2>&1 || say "debugburst.sh failed (see log.txt)"
            fi
        fi
        sleep 0.5
    done
    [ "$burst" != yes ] || say "the card was not filled long enough in this turn (see $name.log): no debug lines"
}

# alarms DIR: "ok" if every turn's folder of this run has a result.json that can be read and has no alarm. Otherwise the turns that have one, in words. Anything
# but "ok" stops the experiment: an answer that is missing is no good news.
alarms() {
    python3 -I - "$1" <<'ALARMS' 2>>"$OUT/log.txt"
import json, sys
from pathlib import Path
found = []
folder = Path(sys.argv[1])
for d in sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []:
    try:
        r = json.loads((d / "result.json").read_text())
    except FileNotFoundError:
        continue                                 # a turn that was cut off; the run's exit code says so
    except (OSError, ValueError):
        found.append(f"{d.name}: its result.json cannot be read")
        continue
    if not isinstance(r, dict) or "alarm" not in r:
        found.append(f"{d.name}: its result.json says nothing about an alarm")
    elif r["alarm"] is not None:
        found.append(f"{d.name}: {r['alarm']}")
print("; ".join(found) or "ok")
ALARMS
}

# The kernel's debug lines of the gentle plan are taken by a program that vramgentle.py starts and does not wait for (debugburst.sh). While it runs, its plain file
# is there. It puts the kernel's value back by itself; this only waits, so that its files are whole before they are read.
burst_over() {
    local n=0 raw="$OUT/raw/$1/atomic-debug.txt"
    while [ -e "$raw" ] && [ "$n" -lt 150 ]; do
        sleep 0.1
        n=$((n + 1))
    done
    [ ! -e "$raw" ] || say "debugburst.sh of $1 was not done after 15 s ($raw is still there); the kernel's debug value is now $(cat "$DRM_DEBUG" 2>/dev/null)"
}

# Did anything happen since this script began that must not? vramgentle.py looks only while it runs. "ok", or what it was; an answer that is missing counts as harm.
unharmed() {
    local bad
    [ -z "$STOPPED" ] || return 1
    # shellcheck disable=SC2086  # process ids are words
    bad=$(python3 -I -c 'import sys; sys.path.insert(0, "bench"); import vramgentle; print(vramgentle.harm_in_the_journal(float(sys.argv[1])) or "ok")' "$BEGAN" 2>>"$OUT/log.txt")
    [ "$bad" != ok ] || return 0
    STOPPED="harm since the experiment began: ${bad:-the journal could not be looked at}"
    CODE=21
    return 1
}

# gentle NAME vramgentle-arguments...: one run of vramgentle.py with a kernel trace and a watch of the compositor's buffers of its own.
gentle() {
    local name=$1 code watcher untraced="" bad
    shift
    whole || return 1
    unharmed || return 1
    mkdir -p "$OUT/raw/$name"
    say "== $name: the kernel trace and the watch of the compositor's buffers start"
    if ! root_tool trace.sh start "$TRACE_KIB" >>"$OUT/log.txt" 2>&1; then
        STOPPED="the kernel trace could not be started for $name (see log.txt)"
        CODE=14
        return 1
    fi
    gemwatch_start "$name"
    say "== $name: vramgentle.py run $* (its output: $name.log)"
    # Not through the function above: CHILD has to be vramgentle.py itself, which a signal can ask to end, and not a shell around it.
    # shellcheck disable=SC2086  # the command and its first arguments are words
    $VRAMGENTLE run "$@" --out "$OUT/$name" >"$OUT/$name.log" 2>&1 &
    CHILD=$!
    BURST_IN=no keep_watch "$name" &
    watcher=$!
    outlast "$CHILD"
    code=$?
    CHILD=""
    outlast "$watcher"
    say "== $name: vramgentle.py ended with $code"
    gemwatch_stop
    [ ! -d "$OUT/$name" ] || vramgentle report "$OUT/$name" >"$OUT/$name/report.txt" 2>>"$OUT/log.txt"
    burst_over "$name"
    if ! root_tool trace.sh stop "$OUT/raw/$name" >>"$OUT/log.txt" 2>&1; then
        say "the trace of $name could not be written (see log.txt)"
        untraced="the kernel trace of $name could not be written"
    fi
    bad=$(alarms "$OUT/$name")
    if [ "$bad" != ok ]; then                                                 # first of all: an alarm is the reason to run nothing more, whatever else happened
        STOPPED="the gentle test raised an alarm in $name (${bad:-the results could not be read})"
        CODE=21
    elif [ -e "$OUT/$name.gone" ]; then
        STOPPED=$(cat "$OUT/$name.gone")
        CODE=20
    elif [ "$code" -eq 130 ] && [ -z "$STOPPED" ]; then
        STOPPED="vramgentle.py was ended by somebody"
        CODE=130
    elif [ -n "$untraced" ] && [ -z "$STOPPED" ]; then
        STOPPED=$untraced
        CODE=14
    elif [ "$code" -ne 0 ] && [ -z "$STOPPED" ]; then                         # it could not start, could not go on, or a turn was void: no further run on such a ground
        STOPPED="vramgentle.py did not run $name to its end (exit code $code; see $name.log)"
        CODE=22
    fi
    rm -f "$OUT/$name.gone"
    whole
}

analysis() {
    local name=$1 trace
    local -a more=()
    [ ! -f "$OUT/gemwatch/$name.csv" ] || more+=(--gemwatch "$OUT/gemwatch/$name.csv")
    [ "$PLAN" != gentle ] || [ ! -d "$OUT/$name" ] || more+=(--turns "$OUT/$name")
    more+=(--task-names "$OUT/raw/task-names.txt" --own-threads "$OUT/raw/$name/trace-setup.txt")          # the analyses are published: other programs are numbered in them
    for trace in "$OUT/raw/$name"/trace.txt.*; do
        [ -e "$trace" ] || continue
        python3 -I "$HERE/analyze.py" "$trace" --bo-size "$BO_SIZE" --json "$OUT/analysis/$name.json" "${more[@]}" >"$OUT/analysis/$name.txt" 2>>"$OUT/log.txt" || say "the trace of $name could not be analyzed (see log.txt)"
    done
}

summary() {
    local name
    {
        if [ "$PLAN" = gentle ]; then
            echo "KI-82 with tearing, the gentle test: vramgentle.py (a balloon that only holds the card's memory) with kernel traces. $(date -u +%Y-%m-%d), kernel $(uname -r)."
            echo "Settings: PLAN=gentle GENTLE_ARGS='$GENTLE_ARGS' BURST=$BURST TRACE_KIB=$TRACE_KIB BO_SIZE=$BO_SIZE TRACE_BO_SIZE=$TRACE_BO_SIZE THROUGH_MIB=$THROUGH_MIB"
        else
            echo "KI-82 with tearing: vramfull.py with kernel traces. $(date -u +%Y-%m-%d), kernel $(uname -r)."
            echo "Settings: R=$R S=$S M=$M R2=$R2 BURST=$BURST TRACE_KIB=$TRACE_KIB BO_SIZE=$BO_SIZE"
        fi
        echo "End: ${STOPPED:-all steps ran}"
        [ -z "$NO_DEBUG" ] || echo "The debug turn was not run: $NO_DEBUG"
        [ "$PLAN" != gentle ] || echo "The balloon's slice: ${SLICE_NOTE:-$SLICE was not there when the programs of the test had ended}"
        echo
        echo "raw/ is NOT for publication before somebody has looked at it: the kernel traces (trace.txt.xz), the kernel's log lines (atomic-debug.txt.xz), the kernel's"
        echo "lists of buffers (gem-info-*.txt) and the lists of programs (before.txt, after.txt, programs-*.txt) name programs that ran on this PC. publish/ is a copy"
        echo "of everything else with the account's name, the PC's name and home folders taken out. In the analyses other programs are 'task N'; their names are in raw/task-names.txt only."
        echo
        echo "Buffers of 11010048 bytes (the size of Mesa's vertex-attribute rings here) that have no place: before $(sed -n 's/^buffers of 11010048 bytes .*: //p' "$OUT/raw/before.txt"), after $(sed -n 's/^buffers of 11010048 bytes .*: //p' "$OUT/raw/after.txt"). More after than before: such rings of idle programs were thrown away; they are made again at the program's next drawing."
        echo "KWin: pids before '$KWIN', after '$(pids_of kwin_wayland)'. Xwayland: pids before '$XWAYLAND', after '$(pids_of Xwayland)'."
        echo "The kernel's debug value (drm.debug) before: $(sed -n 's/^the kernel.s debug value (drm.debug): //p' "$OUT/raw/before.txt"); after: $(sed -n 's/^the kernel.s debug value (drm.debug): //p' "$OUT/raw/after.txt")"
        echo "Lines in the journal from the first step to the last (counted, not kept): $MESSAGES"
        echo "vramfull.py check before:"
        sed -n '/^vramfull.py check/,/^programs that hold/p' "$OUT/raw/before.txt" | sed '1d;$d'
        echo "vramfull.py check after:"
        sed -n '/^vramfull.py check/,/^programs that hold/p' "$OUT/raw/after.txt" | sed '1d;$d'
        echo "The programs that had buffers of the card's driver before the first run, by number (their names are in raw/ only), and whether each still ran after the last:"
        if grep -q '^the programs with buffers' "$OUT/raw/after.txt"; then
            sed -n '/^the programs with buffers/,$p' "$OUT/raw/before.txt" | sed '1d'
            sed -n '/^the programs with buffers/,$p' "$OUT/raw/after.txt" | sed '1d'
        else
            echo "  NOT KNOWN: the kernel's list of buffers could not be read after the test"
        fi
        for name in idle main through tearing vsync debug left-over; do
            [ -d "$OUT/raw/$name" ] || [ -d "$OUT/$name" ] || continue
            echo
            echo "======================================================================== $name"
            if [ -f "$OUT/$name/report.txt" ]; then
                echo "$TOOL report $name:"
                cat "$OUT/$name/report.txt"
            fi
            if [ -f "$OUT/raw/$name/trace-setup.txt" ]; then
                echo "kernel trace of $name: $(grep '^tracer:' "$OUT/raw/$name/trace-setup.txt"); $(tail -n 1 "$OUT/raw/$name/trace-setup.txt")"
            fi
            [ ! -f "$OUT/gemwatch/$name.csv" ] || echo "the compositor's buffers during $name (gemwatch/$name.csv): $(tail -n 1 "$OUT/gemwatch/$name.csv")"
            [ ! -f "$OUT/analysis/$name.txt" ] || cat "$OUT/analysis/$name.txt"
            [ ! -f "$OUT/raw/$name/atomic-debug-info.txt" ] || { echo "the kernel's atomic debug lines:"; sed 's/^/  /' "$OUT/raw/$name/atomic-debug-info.txt"; }
        done
    } >"$OUT/SUMMARY.txt"
}

# publish/: a copy without raw/, with the names taken out, and a check that none is left.
publish() {
    local file
    mkdir -p "$OUT/publish"
    (cd "$OUT" && find . -path ./raw -prune -o -path ./publish -prune -o -type f -print | while read -r file; do
        mkdir -p "publish/$(dirname "$file")" && cp "$file" "publish/$file"
    done)
    for file in "$OUT"/raw/*/trace-setup.txt "$OUT"/raw/*/atomic-debug-info.txt; do
        [ -e "$file" ] && mkdir -p "$OUT/publish/$(basename "$(dirname "$file")")" && cp "$file" "$OUT/publish/$(basename "$(dirname "$file")")/"
    done
    python3 -I - "$OUT/publish" "$(id -un)" "$(uname -n)" "$HOME" <<'SCRUB'
import re, sys
from pathlib import Path
sys.path.insert(0, "bench")
from tgosbench import setup_info                 # the project's own scrubber: home folders, the numbers of disks and network cards, the account's and the PC's name
folder, user, host, home = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4].rstrip("/")
names = [("<user>", user), ("<host>", host), ("<host>", host.split(".")[0])]
own = [(label, n) for label, n in dict.fromkeys(names) if len(n) >= 3]
# The names that this test's own files have in them. A name that lies wholly inside one of these says nothing about the PC it ran on: they are the same on every PC.
FIXED = ("tgosvramtest.slice", "tgos-ki82", "tgos-vramgentle-window", "tgos-vramfull", "tgos-wlframes", "org.tgos.vramfull", "tgosbench", "evidence/fixes/vram-full/tearing")
def left(text, n):
    """Is the name n anywhere in the text but inside a fixed name? A fixed name counts only where it is no part of a longer word itself; "-", "." or "/" may follow it."""
    spans = [m.span() for f in FIXED if n in f for m in re.finditer(rf"(?<![A-Za-z0-9_.-]){re.escape(f)}(?![A-Za-z0-9_])", text)]
    inside = {b + i for b, e in spans for i in range(e - b - len(n) + 1)}
    return any(m.start() not in inside for m in re.finditer(rf"(?={re.escape(n)})", text))
held = []
for p in sorted(x for x in folder.rglob("*") if x.is_file()):
    text = p.read_text(errors="replace")
    new = setup_info.scrub(text)
    for label, n in own:                         # the names as this script reads them, in case the scrubber reads others or passes them over as too common
        new = re.sub(rf"(?<![A-Za-z0-9_.-]){re.escape(n)}(?![A-Za-z0-9_-])", label, new)
    if any(left(new, n) for _, n in own) or len(home) > 1 and home in new:          # a name inside a longer word is not replaced, so the file is not published
        held.append(str(p.relative_to(folder)))
        p.unlink()
    elif new != text:
        p.write_text(new)
short = sorted({n for _, n in names if 0 < len(n) < 3})
print("publish/: home folders, the account's name and the PC's name were replaced by ~, <user> and <host>; no file has them any more."
      + (f" Held back, because a name was left inside a longer word: {', '.join(held)}." if held else "")
      + (" A NAME OF FEWER THAN 3 LETTERS WAS NOT LOOKED FOR; read publish/ before publishing it." if short else ""))
SCRUB
}

# ------------------------------------------------------------------------------------------------ a: the checks
if [ -z "$OUT" ] || [ $# -ne 1 ]; then
    die 2 "usage: bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT"
fi
case "$PLAN" in
gentle) TOOL=vramgentle.py ;;
heavy)
    [ "${HEAVY_I_KNOW:-}" = yes ] || die 2 "PLAN=heavy is refused unless HEAVY_I_KNOW=yes is set too, because on 2026-12-22 its load disturbed other programs on the PC it ran on (KWin lost its graphics context, and another program's graphics process ended; see README.md in this folder)."
    ;;
*) die 2 "PLAN is gentle or heavy, not '$PLAN'" ;;
esac
[ -f bench/vramfull.py ] || die 2 "run this from the repository's root (bench/vramfull.py is not here)"
[ ! -e "$OUT" ] || die 2 "$OUT exists already; give a folder that does not"
if [ "$PLAN" = gentle ]; then
    [ "$VRAMGENTLE" != "python3 bench/vramgentle.py" ] || [ -f bench/vramgentle.py ] || die 2 "bench/vramgentle.py is not here, and the gentle plan is that program"
    for number in "$TRACE_KIB" "$BO_SIZE" "$TRACE_BO_SIZE" "$GEMWATCH_SECONDS" "$GEMWATCH_WAIT" "$THROUGH_MIB"; do
        case "$number" in '' | *[!0-9]*) die 2 "TRACE_KIB, BO_SIZE, TRACE_BO_SIZE, GEMWATCH_SECONDS, GEMWATCH_WAIT and THROUGH_MIB have to be whole numbers, not '$number'" ;; esac
    done
    # debugburst.sh takes more than 0 and at most 5 seconds. A wrong time is refused here, and not by that tool in the middle of a turn.
    case "$BURST" in '' | *[!0-9.]* | *.*.* | .) die 2 "BURST has to be a number of seconds, not '$BURST'" ;; esac
    awk -v s="$BURST" 'BEGIN { exit !(s > 0 && s <= 5) }' || die 2 "BURST has to be more than 0 and at most 5 seconds (debugburst.sh's limit), not $BURST"
else
    for number in "$R" "$S" "$M" "$R2" "$TRACE_KIB" "$BO_SIZE"; do
        case "$number" in '' | *[!0-9]*) die 2 "R, S, M, R2, TRACE_KIB and BO_SIZE have to be whole numbers, not '$number'" ;; esac
    done
fi
case "$OUT" in /*) ;; *) OUT="$PWD/$OUT" ;; esac                           # root's tools get the whole path
exec 9>"${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/tgos-ki82-run.lock" || die 13 "the lock file in the user's runtime folder cannot be made"
flock -n 9 || die 13 "another run-on-pc.sh is running"
[ -z "$(pgrep -u "$(id -u)" -f 'vramfull\.py run' | head -n 1)" ] || die 13 "vramfull.py is running already"
[ "$PLAN" != gentle ] || [ -z "$(pgrep -u "$(id -u)" -f 'vramgentle\.py run' | head -n 1)" ] || die 13 "vramgentle.py is running already"
checked=$(vramfull check 2>&1) || die 10 "vramfull.py check does not pass: $checked"
sudo -n true 2>/dev/null || die 11 "'sudo -n true' does not work: this account cannot become root without a password"
if [ "$PLAN" = gentle ]; then
    # The options of every run are checked now, and not when the runs before them are over.
    # shellcheck disable=SC2086  # GENTLE_ARGS is words
    wrong=$(vramgentle run $GENTLE_ARGS --check-options --out "$OUT/main" 2>&1 >/dev/null) || die 2 "vramgentle.py does not take GENTLE_ARGS='$GENTLE_ARGS': $wrong"
    # shellcheck disable=SC2086  # GENTLE_ARGS is words
    wrong=$(vramgentle run $GENTLE_ARGS --check-options --after-sign-mib "$THROUGH_MIB" --out "$OUT/through" 2>&1 >/dev/null) || die 2 "THROUGH_MIB=$THROUGH_MIB is not possible with these options (at most 192 with the driver's --hold 4): $wrong"
    # The debug lines are started by vramgentle.py in a session of its own, without a terminal. A password that sudo remembers for this terminal does not count there.
    setsid -w sudo -n true </dev/null 2>/dev/null || die 11 "'sudo -n true' works here, but not without this terminal: sudo remembers a password for the terminal only. The test's tools need root without a password for its whole time."
fi
hidden=$(not_in_view)
[ -z "$hidden" ] || die 12 "$hidden. The test's window would not be shown. This script never unlocks or wakes a screen."
KWIN=$(pids_of kwin_wayland)
XWAYLAND=$(pids_of Xwayland)
[ -n "$KWIN" ] || die 12 "kwin_wayland does not run under this account"

mkdir -p "$OUT/raw" "$OUT/analysis" || die 2 "$OUT cannot be made"
trap cleanup EXIT
trap on_signal INT TERM HUP
BEGAN=$(date +%s)
say "preconditions passed; plan $PLAN; kwin_wayland $KWIN, Xwayland ${XWAYLAND:-does not run}"
if ! root_tool trace.sh start "$TRACE_KIB" >>"$OUT/log.txt" 2>&1; then
    say "no kernel trace can be made (see log.txt); nothing was run"
    exit 14
fi
[ "$PLAN" != gentle ] || gemwatch_start idle 60
nap "$IDLE_SECONDS"
gemwatch_stop
mkdir -p "$OUT/raw/idle"
root_tool trace.sh stop "$OUT/raw/idle" >>"$OUT/log.txt" 2>&1 || { say "the trace of the idle desktop could not be written (see log.txt); nothing was run"; exit 14; }
if [ "$PLAN" = gentle ] && ! grep -q '^[0-9.]*,sample,' "$OUT/gemwatch/idle.csv" 2>/dev/null; then
    say "the list of the compositor's buffers could not be read (gemwatch.py, see log.txt and gemwatch/idle.csv); nothing was run"
    exit 15
fi

# ------------------------------------------------------------------------------------------------ b to e
readings before
if [ "$PLAN" = gentle ]; then
    # shellcheck disable=SC2086  # GENTLE_ARGS is words
    gentle main $GENTLE_ARGS
    if [ -z "$STOPPED" ] && [ "$THROUGH_MIB" -gt 0 ]; then
        # The script's own options come last, so that they are the ones that count.
        # shellcheck disable=SC2086  # GENTLE_ARGS is words
        gentle through $GENTLE_ARGS --plan tearing:A,tearing:B --after-sign-mib "$THROUGH_MIB"
    fi
    if [ -z "$STOPPED" ]; then
        level=$(vramgentle cap "$OUT/main" 2>>"$OUT/log.txt")
        case "$level" in
        '') NO_DEBUG="no tearing:A turn of main saw a sign, so there is no level to stop the balloon at" ;;
        *[!0-9]*) NO_DEBUG="'vramgentle.py cap' printed '$level' and not a number of MiB" ;;
        *)
            mkdir -p "$OUT/raw/debug"                        # this account's folder; debugburst.sh puts its files into it
            # The script's own options come last, so that they are the ones that count.
            # shellcheck disable=SC2086  # GENTLE_ARGS is words
            gentle debug $GENTLE_ARGS --plan tearing:A --cap-mib "$level" \
                --at-first-sign "sudo -n env BO_SIZE=$TRACE_BO_SIZE bash $(quoted "$HERE/debugburst.sh") $(quoted "$OUT/raw/debug") $BURST"
            ;;
        esac
        [ -z "$NO_DEBUG" ] || say "the debug turn is not run: $NO_DEBUG"
    fi
else
    traced tearing --tearing --runs "$R" --seconds "$S" --over-mib "$M" &&
        traced vsync --runs "$R2" --seconds "$S" --over-mib "$M" &&
        BURST_IN=yes traced debug --tearing --only A --runs 1 --seconds "$S" --over-mib "$M"
fi
[ -z "$STOPPED" ] || say "STOPPED: $STOPPED"
cleanup

# ------------------------------------------------------------------------------------------------ f and g
readings after
[ "$PLAN" != gentle ] || unharmed || say "STOPPED: $STOPPED"
MESSAGES=$(python3 -I -c 'import json, sys; sys.path.insert(0, "bench"); import vramfull; print(json.dumps(vramfull.count_messages(float(sys.argv[1]), float(sys.argv[2]))))' "$BEGAN" "$(date +%s)" 2>>"$OUT/log.txt")
for name in idle main through tearing vsync debug left-over; do
    analysis "$name"
done
summary
note=$(publish)
printf '\n%s\n' "$note" | tee -a "$OUT/publish/SUMMARY.txt" >>"$OUT/SUMMARY.txt"
say "done: $OUT/SUMMARY.txt; end: ${STOPPED:-all steps ran}"
exit "$CODE"
