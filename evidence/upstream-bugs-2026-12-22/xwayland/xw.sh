#!/bin/sh
# xw.sh WIDTH HEIGHT MILLIHERTZ COMMAND...: weston without a screen, with one output of that mode, and Xwayland; runs COMMAND as an X11 program.
W=$1 H=$2 R=$3; shift 3
export XDG_RUNTIME_DIR=$(mktemp -d); chmod 700 $XDG_RUNTIME_DIR
printf '[core]\nxwayland=true\n[xwayland]\npath=%s\n' "${XWAYLAND:-/usr/bin/Xwayland}" >$XDG_RUNTIME_DIR/weston.ini
weston --backend=headless --renderer=pixman --refresh-rate=$R --width=$W --height=$H --socket=w1 --idle-time=0 --config=$XDG_RUNTIME_DIR/weston.ini >$XDG_RUNTIME_DIR/log 2>&1 & p=$!
for i in 1 2 3 4 5 6 7 8 9 10; do d=$(sed -n 's/.*xserver listening on display \(:[0-9]*\).*/\1/p' $XDG_RUNTIME_DIR/log 2>/dev/null); [ -n "$d" ] && break; sleep .5; done
[ -n "$d" ] || { cat $XDG_RUNTIME_DIR/log; kill $p; exit 1; }
DISPLAY=$d timeout 20 "$@"; rc=$?; kill $p; wait $p 2>/dev/null; exit $rc
