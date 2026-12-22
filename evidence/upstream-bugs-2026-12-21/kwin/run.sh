#!/bin/bash
# usage: run.sh WIDTH HEIGHT SCALE [client command]
W=$1 H=$2 S=$3; shift 3
export HOME=$(mktemp -d) XDG_RUNTIME_DIR=$(mktemp -d); chmod 700 $XDG_RUNTIME_DIR
export XDG_CONFIG_HOME=$HOME/.config; mkdir -p $XDG_CONFIG_HOME
printf '[Xwayland]\nScale=%s\n' "$S" > $XDG_CONFIG_HOME/kwinrc
export KWIN_XKB_DEFAULT_KEYMAP=1 LIBGL_ALWAYS_SOFTWARE=1 QT_LOGGING_RULES="kwin_core.debug=false"
mkdir -p -m 1777 /tmp/.X11-unix; chmod 1777 /tmp/.X11-unix; export KWIN_COMPOSE=Q QT_FORCE_STDERR_LOGGING=1
export KW_CMD="$*"
exec timeout 40 dbus-run-session bash -c '
${KWIN_BIN:-kwin_wayland} --virtual --width '$W' --height '$H' --scale '$S' --xwayland --no-lockscreen --socket wl-t >$HOME/kwin.log 2>&1 &
K=$!
for i in $(seq 100); do D=$(ls /tmp/.X11-unix 2>/dev/null | sed "s/X/:/" | head -1); [ -n "$D" ] && [ -S $XDG_RUNTIME_DIR/wl-t ] && break; sleep .1; done
export WAYLAND_DISPLAY=wl-t DISPLAY=$D XAUTHORITY=$(ls $XDG_RUNTIME_DIR/xauth* 2>/dev/null | head -1)
sleep 1.5
eval "$KW_CMD" 2>&1
kill $K; wait $K 2>/dev/null
[ -n "$SHOWLOG" ] && grep -v xkbcommon $HOME/kwin.log | tail -20 # $HOME/kwin.log
true'
