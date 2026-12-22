#!/usr/bin/env bash
# The whole experiment of KI-82 with tearing, on a PC with a Radeon card and KWin. Run as the desktop's user, from the repository's root:
#
#   bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT        OUT: a folder that does not exist yet
#
# From a remote shell, as a service of the desktop's user, so that it does not depend on that shell:
#   systemd-run --user --unit=tgos-ki82 --same-dir bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT
#
# What it does, one thing after the other:
#   a  checks: vramfull.py check passes, "sudo -n" works, the session is not locked, a screen is on, and a kernel trace of one second can be made (OUT/raw/idle)
#   b  readings before (OUT/raw/before.txt)
#   c  vramfull.py run --tearing, R turns of each setting, with a kernel trace         -> OUT/tearing, OUT/raw/tearing
#   d  vramfull.py run without --tearing, R2 turns of each setting, with a trace       -> OUT/vsync, OUT/raw/vsync
#   e  one more turn of setting A with --tearing and a trace; in its middle the kernel writes its atomic debug lines for BURST seconds -> OUT/debug, OUT/raw/debug
#   f  readings after (OUT/raw/after.txt), the analysis of each trace (OUT/analysis) and OUT/SUMMARY.txt
#   g  OUT/publish: a copy of what may be published, with the account's name, the PC's name and home paths taken out and checked for
#
# OUT/raw is NOT for publication before somebody has looked at it: the kernel's traces and log lines name every program that ran.
#
# Root is used for trace.sh and debugburst.sh, and to read which programs hold the card's memory. Nothing is installed. Everything is put back at any end: vramfull.py puts
# back dmem.low, debugburst.sh the kernel's debug value, and this script removes the tracing instance. It stops at once when Xwayland or KWin has ended.
#
# Variables: R=3 S=20 M=512 (turns, seconds of filling, MiB more than the card holds, as vramfull.py takes them), R2=2, BURST=1.5, TRACE_KIB=16384, BO_SIZE=33423360.
# For the tests only: VRAMFULL (the command in place of "python3 bench/vramfull.py"), SYS (/sys), IDLE_SECONDS (1).
#
# Exit codes: 0 all steps ran. 2 wrong call. 10 vramfull.py check failed. 11 no sudo. 12 the session is locked or the screen is off. 13 something else of this kind is
# running. 14 a kernel trace could not be made or written. 20 Xwayland or KWin ended. 130 somebody ended it.
set -u

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
R=${R:-3} S=${S:-20} M=${M:-512} R2=${R2:-2} BURST=${BURST:-1.5} TRACE_KIB=${TRACE_KIB:-16384} BO_SIZE=${BO_SIZE:-33423360}
VRAMFULL=${VRAMFULL:-python3 bench/vramfull.py}
SYS=${SYS:-/sys}
IDLE_SECONDS=${IDLE_SECONDS:-1}
OUT=${1:-}
CHILD=""
STOPPED=""
CODE=0

die() { printf 'run-on-pc.sh: %s\n' "$2" >&2; exit "$1"; }
say() { printf '%s\n' "$*"; printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" >>"$OUT/log.txt"; }
vramfull() {
    # shellcheck disable=SC2086  # the command and its first arguments are words
    $VRAMFULL "$@"
}
root_tool() { sudo -n env "BO_SIZE=$BO_SIZE" bash "$HERE/$1" "${@:2}"; }
pids_of() { pgrep -u "$(id -u)" -x "$1" | sort -n | tr '\n' ' ' | sed 's/ $//'; }
nap() { sleep "$1" & wait $!; }          # a sleep that a signal ends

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
# shellcheck disable=SC2317  # called by the trap
on_signal() {
    if [ -z "$STOPPED" ]; then
        STOPPED="somebody ended the experiment"
        CODE=130
    fi
    [ -z "$CHILD" ] || kill -TERM "$CHILD" 2>/dev/null
}
# After the steps, and the last thing at any end: no program of this script and no tracing instance stay behind.
# shellcheck disable=SC2317  # called by the trap too
cleanup() {
    if [ -n "$CHILD" ] && kill -0 "$CHILD" 2>/dev/null; then
        kill -TERM "$CHILD" 2>/dev/null
        outlast "$CHILD"
    fi
    if [ -d "$OUT" ] && root_tool trace.sh status >/dev/null 2>&1; then
        say "a tracing instance was still there; it is stopped and removed"
        root_tool trace.sh stop "$OUT/raw/left-over" >>"$OUT/log.txt" 2>&1 || say "THE TRACING INSTANCE COULD NOT BE REMOVED; see log.txt"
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

readings() {
    local holders
    {
        echo "time (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"
        echo "kernel: $(uname -r)"
        echo "kwin_wayland: pids $(pids_of kwin_wayland)"
        echo "Xwayland: pids $(pids_of Xwayland)"
        echo "vramfull.py check (dmem.low of session.slice and app.slice, bytes in use on the card and off it):"
        vramfull check 2>&1 | sed 's/^/  /'
        echo "programs that hold memory of the card, and how many clients of each (amdgpu_gem_info; names only):"
        # The folder can be read by root alone, so root's shell has to find the files in it.
        # shellcheck disable=SC2016  # $1 is for that shell
        if holders=$(sudo -n sh -c 'cat "$1"/kernel/debug/dri/*/amdgpu_gem_info' sh "$SYS" 2>/dev/null); then
            printf '%s\n' "$holders" | awk '$1 == "pid" && $3 == "command" { name = $0; sub(/^pid +[0-9]+ command /, "", name); sub(/:$/, "", name); print name }' | sort | uniq -c | sed 's/^/  /'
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
    BURST_IN=${BURST_IN:-no} watch "$name" &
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

# Beside a run of vramfull.py, which is CHILD: end it in its own orderly way as soon as Xwayland or KWin is gone, and in the run "debug" take the kernel's debug lines
# once in the middle of the filling. This is a shell of its own: what it finds it writes into files.
watch() {
    local name=$1 burst=$BURST_IN since=""
    while kill -0 "$CHILD" 2>/dev/null; do
        if ! whole; then
            printf '%s\n' "$STOPPED" >"$OUT/$name.gone"
            say "STOPPED: $STOPPED; vramfull.py is asked to end"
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

analysis() {
    local name=$1 trace
    for trace in "$OUT/raw/$name"/trace.txt.*; do
        [ -e "$trace" ] || continue
        python3 -I "$HERE/analyze.py" "$trace" --bo-size "$BO_SIZE" --json "$OUT/analysis/$name.json" >"$OUT/analysis/$name.txt" 2>>"$OUT/log.txt" || say "the trace of $name could not be analyzed (see log.txt)"
    done
}

summary() {
    local name
    {
        echo "KI-82 with tearing: vramfull.py with kernel traces. $(date -u +%Y-%m-%d), kernel $(uname -r)."
        echo "Settings: R=$R S=$S M=$M R2=$R2 BURST=$BURST TRACE_KIB=$TRACE_KIB BO_SIZE=$BO_SIZE"
        echo "End: ${STOPPED:-all steps ran}"
        echo
        echo "raw/ is NOT for publication before somebody has looked at it: the kernel traces (trace.txt.xz), the kernel's log lines (atomic-debug.txt.xz) and the lists"
        echo "of programs (before.txt, after.txt) name programs that ran on this PC. publish/ is a copy of everything else with the account's name, the PC's name and"
        echo "home paths taken out. The analyses name the tasks that moved picture-sized buffers; look at those names too."
        echo
        echo "KWin: pids before '$KWIN', after '$(pids_of kwin_wayland)'. Xwayland: pids before '$XWAYLAND', after '$(pids_of Xwayland)'."
        echo "Lines in the journal from the first step to the last (counted, not kept): $MESSAGES"
        echo "vramfull.py check before:"
        sed -n '/^vramfull.py check/,/^programs that hold/p' "$OUT/raw/before.txt" | sed '1d;$d'
        echo "vramfull.py check after:"
        sed -n '/^vramfull.py check/,/^programs that hold/p' "$OUT/raw/after.txt" | sed '1d;$d'
        for name in idle tearing vsync debug left-over; do
            [ -d "$OUT/raw/$name" ] || [ -d "$OUT/$name" ] || continue
            echo
            echo "======================================================================== $name"
            if [ -f "$OUT/$name/report.txt" ]; then
                echo "vramfull.py report $name:"
                cat "$OUT/$name/report.txt"
            fi
            if [ -f "$OUT/raw/$name/trace-setup.txt" ]; then
                echo "kernel trace of $name: $(grep '^tracer:' "$OUT/raw/$name/trace-setup.txt"); $(tail -n 1 "$OUT/raw/$name/trace-setup.txt")"
            fi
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
folder, user, host, home = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4].rstrip("/")
names = {"USER": [user], "HOST": [host, host.split(".")[0]]}
word = {label: [re.compile(r"(?<![A-Za-z0-9_])" + re.escape(n) + r"(?![A-Za-z0-9_])") for n in dict.fromkeys(ns) if len(n) >= 3] for label, ns in names.items()}
paths = re.compile(r"/(?:var/)?home/[^/\s\"':]+")
held = []
for p in sorted(x for x in folder.rglob("*") if x.is_file()):
    text = p.read_text(errors="replace")
    new = text.replace(home, "/home/USER") if len(home) > 1 else text
    new = paths.sub("/home/USER", new)
    for label, patterns in word.items():
        for pattern in patterns:
            new = pattern.sub(label, new)
    left = [n for ns in names.values() for n in ns if len(n) >= 3 and n in new] + ([home] if len(home) > 1 and home in new else [])
    if left:                                    # inside a longer word: not replaced, so the file is not published
        held.append(str(p.relative_to(folder)))
        p.unlink()
    elif new != text:
        p.write_text(new)
short = [n for ns in names.values() for n in ns if len(n) < 3]
print("publish/: the account's name, the PC's name and home paths were replaced by USER, HOST and /home/USER; no file has them any more."
      + (f" Held back, because a name was left inside a longer word: {', '.join(held)}." if held else "")
      + (" A NAME OF FEWER THAN 3 LETTERS WAS NOT LOOKED FOR; read publish/ before publishing it." if short else ""))
SCRUB
}

# ------------------------------------------------------------------------------------------------ a: the checks
if [ -z "$OUT" ] || [ $# -ne 1 ]; then
    die 2 "usage: bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT"
fi
[ -f bench/vramfull.py ] || die 2 "run this from the repository's root (bench/vramfull.py is not here)"
[ ! -e "$OUT" ] || die 2 "$OUT exists already; give a folder that does not"
for number in "$R" "$S" "$M" "$R2" "$TRACE_KIB" "$BO_SIZE"; do
    case "$number" in '' | *[!0-9]*) die 2 "R, S, M, R2, TRACE_KIB and BO_SIZE have to be whole numbers, not '$number'" ;; esac
done
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/tgos-ki82-run.lock"
flock -n 9 || die 13 "another run-on-pc.sh is running"
[ -z "$(pgrep -u "$(id -u)" -f 'vramfull\.py run' | head -n 1)" ] || die 13 "vramfull.py is running already"
checked=$(vramfull check 2>&1) || die 10 "vramfull.py check does not pass: $checked"
sudo -n true 2>/dev/null || die 11 "'sudo -n true' does not work: this account cannot become root without a password"
hidden=$(not_in_view)
[ -z "$hidden" ] || die 12 "$hidden. The test's window would not be shown. This script never unlocks or wakes a screen."
KWIN=$(pids_of kwin_wayland)
XWAYLAND=$(pids_of Xwayland)
[ -n "$KWIN" ] || die 12 "kwin_wayland does not run under this account"

mkdir -p "$OUT/raw" "$OUT/analysis" || die 2 "$OUT cannot be made"
trap cleanup EXIT
trap on_signal INT TERM HUP
BEGAN=$(date +%s)
say "preconditions passed; kwin_wayland $KWIN, Xwayland ${XWAYLAND:-does not run}"
if ! root_tool trace.sh start "$TRACE_KIB" >>"$OUT/log.txt" 2>&1; then
    say "no kernel trace can be made (see log.txt); nothing was run"
    exit 14
fi
nap "$IDLE_SECONDS"
root_tool trace.sh stop "$OUT/raw/idle" >>"$OUT/log.txt" 2>&1 || { say "the trace of the idle desktop could not be written (see log.txt); nothing was run"; exit 14; }

# ------------------------------------------------------------------------------------------------ b to e
readings before
traced tearing --tearing --runs "$R" --seconds "$S" --over-mib "$M" &&
    traced vsync --runs "$R2" --seconds "$S" --over-mib "$M" &&
    BURST_IN=yes traced debug --tearing --only A --runs 1 --seconds "$S" --over-mib "$M"
[ -z "$STOPPED" ] || say "STOPPED: $STOPPED"
cleanup

# ------------------------------------------------------------------------------------------------ f and g
readings after
MESSAGES=$(python3 -I -c 'import json, sys; sys.path.insert(0, "bench"); import vramfull; print(json.dumps(vramfull.count_messages(float(sys.argv[1]), float(sys.argv[2]))))' "$BEGAN" "$(date +%s)" 2>>"$OUT/log.txt")
for name in idle tearing vsync debug left-over; do
    analysis "$name"
done
summary
note=$(publish)
printf '\n%s\n' "$note" | tee -a "$OUT/publish/SUMMARY.txt" >>"$OUT/SUMMARY.txt"
say "done: $OUT/SUMMARY.txt; end: ${STOPPED:-all steps ran}"
exit "$CODE"
