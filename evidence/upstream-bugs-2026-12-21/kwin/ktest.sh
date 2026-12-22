#!/bin/bash
# t.sh TEST [functions]: one of KWin's integration tests, headless
T=$1; shift; cd /work/kwin684/build
export HOME=$(mktemp -d) XDG_RUNTIME_DIR=$(mktemp -d); chmod 700 $XDG_RUNTIME_DIR; mkdir -p -m 1777 /tmp/.X11-unix; chmod 1777 /tmp/.X11-unix
export LIBGL_ALWAYS_SOFTWARE=1 QT_PLUGIN_PATH=$PWD/bin LD_LIBRARY_PATH=$PWD/bin QT_FORCE_STDERR_LOGGING=1 KWIN_XKB_DEFAULT_KEYMAP=1
timeout ${TO:-90} dbus-run-session bin/$T "$@" 2>&1; echo "exit $?"
