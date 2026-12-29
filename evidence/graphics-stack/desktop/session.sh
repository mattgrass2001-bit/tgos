# The session itself: a virtual KWin, Plasma's shell, and a few helpers for the case. Started by enter.sh.
cd ~
KWIN_COMPOSE=O2 KWIN_RENDER_NODES= KWIN_EFFECTS_FORCE_ANIMATIONS=1 KWIN_LOG_PERFORMANCE_DATA=1 LD_PRELOAD=/run/out/shim.so KWIN_WAYLAND_NO_PERMISSION_CHECKS=1 KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 \
 kwin_wayland --virtual --output-count $OUTPUTS --width $W --height $H --scale $SC --no-lockscreen --socket wl-lab >/run/out/kwin.log 2>&1 &
for i in $(seq 80); do [ -S $XDG_RUNTIME_DIR/wl-lab ] && break; sleep .1; done
export WAYLAND_DISPLAY=wl-lab QT_QPA_PLATFORM=wayland
dbus-update-activation-environment --all >/dev/null 2>&1
/usr/libexec/kactivitymanagerd >/dev/null 2>&1 &
held_back() { busctl --user get-property org.freedesktop.Notifications /org/freedesktop/Notifications org.freedesktop.Notifications Inhibited; }  # b true while Plasma holds notices back
shell() { plasmashell --no-respawn >>/run/out/shell.log 2>&1 & SHELL_PID=$!; for i in $(seq 60); do held_back >/dev/null 2>&1 && break; sleep .5; done; sleep 6; }
script() { local id; id=$(qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$1" x$RANDOM); qdbus-qt6 org.kde.KWin /Scripting/Script$id org.kde.kwin.Script.run >/dev/null; sleep .6; }  # runs a script inside KWin
windows() { local n; n=$(grep -ac TGWIN /run/out/kwin.log); cp /run/kit/dump.js /tmp/dump$RANDOM.js; script $(ls -t /tmp/dump*.js | head -1); grep -a TGWIN /run/out/kwin.log | tail -n +$((n + 1)) | sed 's/^.*TGWIN|//'; }  # every window, the lowest first
click() { python3 /run/kit/fake.py "$@"; }  # X Y, or: key CODE, sleep SECONDS, move X Y
picture() { python3 /run/kit/shot.py "$@"; }
shell
. /run/kit/$CASE >/run/out/case.log 2>&1
kill $(jobs -p) 2>/dev/null; sleep .5
