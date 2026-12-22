#!/usr/bin/env bash
# For a moment, let the kernel write into its log what it does with every atomic commit, and keep those lines (KI-82). Run as root.
#
#   debugburst.sh OUTDIR [seconds, default 1.5, at most 5]
#
# It sets /sys/module/drm/parameters/debug to 0x10 (the category "atomic" of drm.debug) for that time and puts the old value back: at the end, at Ctrl+C, at a
# closed terminal and at a kill. A second program of its own, in a session of its own, puts the value back 3 seconds after the time is over even when this one was
# killed with SIGKILL. With the value set, the kernel writes some ten lines per commit, so thousands per second; that is why 5 seconds are the limit.
#
# The lines are read by "dmesg --follow-new", started before the value is set and stopped after it is back, into a plain file that is packed afterwards:
# OUTDIR/atomic-debug.txt.xz. dmesg takes each line from the kernel as soon as it is there. Lines are lost only when the kernel's own buffer is overwritten before dmesg
# has read it, and dmesg does not say so; journald reads the same lines by itself, so the journal of that second is a second copy to compare with.
# OUTDIR/atomic-debug-info.txt says how many lines were kept. The reader runs under "timeout", so it ends by itself even when this program was killed.
#
# Called through sudo, it gives the files it wrote to the one who called it (SUDO_UID). Variable for the tests only: DRM_DEBUG_FILE.
set -u

DRM_DEBUG_FILE=${DRM_DEBUG_FILE:-/sys/module/drm/parameters/debug}
ATOMIC=0x10
LONGEST=5

say() { printf 'debugburst.sh: %s\n' "$*"; }
fail() { printf 'debugburst.sh: %s\n' "$2" >&2; exit "$1"; }

out=${1:-}
seconds=${2:-1.5}
[ -n "$out" ] || fail 2 "usage: debugburst.sh OUTDIR [seconds, at most $LONGEST]"
case "$seconds" in '' | *[!0-9.]* | *.*.* | .) fail 2 "the time has to be a number of seconds, not '$seconds'" ;; esac
awk -v s="$seconds" -v most="$LONGEST" 'BEGIN { exit !(s > 0 && s <= most) }' || fail 2 "the time has to be more than 0 and at most $LONGEST seconds, not $seconds"
if [ ! -f "$DRM_DEBUG_FILE" ] || [ ! -w "$DRM_DEBUG_FILE" ]; then
    fail 3 "$DRM_DEBUG_FILE cannot be written: run this as root on a kernel with DRM"
fi
command -v dmesg >/dev/null 2>&1 || fail 3 "there is no dmesg"
command -v timeout >/dev/null 2>&1 || fail 3 "there is no timeout (coreutils)"
old=$(cat "$DRM_DEBUG_FILE") || fail 3 "$DRM_DEBUG_FILE cannot be read"
[ -n "$old" ] || fail 3 "$DRM_DEBUG_FILE is empty; its old value is not known, so nothing is changed"
made=no
[ -e "$out" ] || made=yes
mkdir -p "$out" || fail 2 "$out cannot be made"
give() {
    [ -n "${SUDO_UID:-}" ] || return 0
    chown "$SUDO_UID:${SUDO_GID:-$SUDO_UID}" "$@" 2>/dev/null || say "could not give $* to the user $SUDO_UID"
}
[ "$made" = no ] || give "$out"
raw="$out/atomic-debug.txt"
: >"$raw" || fail 2 "$raw cannot be written"

# The reader first: if it does not run, nothing is changed.
timeout "$(awk -v s="$seconds" 'BEGIN { print s + 5 }')" dmesg --follow-new >"$raw" 2>"$out/atomic-debug-reader.txt" &
reader=$!
sleep 0.3
if ! kill -0 "$reader" 2>/dev/null; then
    why=$(head -c 300 "$out/atomic-debug-reader.txt")
    rm -f "$raw" "$out/atomic-debug-reader.txt"
    [ "$made" = no ] || rmdir "$out" 2>/dev/null
    fail 3 "dmesg --follow-new did not stay: $why"
fi

guard=""
nap=""
changed=no
put_back() {
    [ "$changed" = yes ] || return 0
    printf '%s\n' "$old" >"$DRM_DEBUG_FILE"
    changed=no
    if [ "$(cat "$DRM_DEBUG_FILE")" = "$old" ]; then
        say "$DRM_DEBUG_FILE is $old again, as before"
    else
        say "THE OLD VALUE COULD NOT BE PUT BACK: $DRM_DEBUG_FILE is $(cat "$DRM_DEBUG_FILE"), it was $old. Put it back with: echo $old > $DRM_DEBUG_FILE"
        back=no
    fi
}
finish() {
    put_back
    kill "$reader" 2>/dev/null
    [ -z "$nap" ] || kill "$nap" 2>/dev/null
    if [ -n "$guard" ] && [ "$back" = yes ]; then              # a value that is not back is left to the guard, which tries once more
        kill -- "-$guard" 2>/dev/null
    fi
}
back=yes
trap finish EXIT
trap 'exit 130' INT TERM HUP

# The guard: in a session of its own, so that what stops this program and its family does not stop it.
# shellcheck disable=SC2016  # the guard's own shell expands these
setsid bash -c 'sleep "$1"; printf "%s\n" "$2" >"$3"' guard "$(awk -v s="$seconds" 'BEGIN { print s + 3 }')" "$old" "$DRM_DEBUG_FILE" </dev/null >/dev/null 2>&1 &
guard=$!

changed=yes
printf '%s\n' "$ATOMIC" >"$DRM_DEBUG_FILE" || fail 4 "$ATOMIC could not be written to $DRM_DEBUG_FILE"
began=$(date +%s.%N)
# In the background: a signal is acted on at once, not after the sleep. Without this program's output: a signal between the next two lines leaves the sleep running, and
# whoever reads the output through a pipe would wait for its end.
sleep "$seconds" >/dev/null 2>&1 &
nap=$!
wait "$nap"
nap=""
put_back
ended=$(date +%s.%N)
sleep 0.3                                # what the kernel wrote last is read too
kill "$reader" 2>/dev/null
wait "$reader" 2>/dev/null
if [ "$back" = yes ]; then
    kill -- "-$guard" 2>/dev/null && guard=""
fi

lines=$(wc -l <"$raw")
{
    echo "seconds asked: $seconds"
    echo "seconds with the value set: $(awk -v a="$began" -v b="$ended" 'BEGIN { printf "%.3f", b - a }')"
    echo "value set: $ATOMIC; value before and after: $old"
    echo "put back: $back"
    echo "read by: dmesg --follow-new, from 0.3 s before to 0.3 s after"
    echo "lines kept: $lines"
    echo "lines of the atomic category among them (with '[drm:'): $(grep -c '\[drm:' "$raw")"
    echo "what the reader said: $(head -c 300 "$out/atomic-debug-reader.txt")"
} >"$out/atomic-debug-info.txt"
rm -f "$out/atomic-debug-reader.txt"
if command -v xz >/dev/null 2>&1; then
    xz -T0 -3 -f "$raw" && packed="$raw.xz"
else
    gzip -f "$raw" && packed="$raw.gz"
fi
give "${packed:-$raw}" "$out/atomic-debug-info.txt"
say "$lines lines kept in ${packed:-$raw}"
[ "$back" = yes ] || exit 7
