exec 3>&1 >/out/session.log 2>&1
QT_QUICK_BACKEND= QT_FORCE_STDERR_LOGGING=1 KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 QT_LOGGING_RULES="kwin_scripting.debug=true;js.debug=true;qml.debug=true" kwin_wayland --virtual --output-count "$OUTPUTS" --width ${WIDTH:-1280} --height ${HEIGHT:-720} --socket wayland-9 --no-lockscreen $KWINMORE >/out/kwin.log 2>&1 & k=$!
for i in $(seq 100); do [ -S /run/user/1000/wayland-9 ] && break; sleep .1; done
[ -z "$KWINMORE" ] || for i in $(seq 50); do ls /tmp/.X11-unix/X* >/dev/null 2>&1 && break; sleep .2; done; export DISPLAY=:$(ls /tmp/.X11-unix | head -1 | tr -d X)
export WAYLAND_DISPLAY=wayland-9 QT_QPA_PLATFORM=wayland GDK_BACKEND=wayland GSK_RENDERER=cairo
dbus-update-activation-environment WAYLAND_DISPLAY QT_QPA_PLATFORM XDG_CURRENT_DESKTOP 2>/dev/null
say() { grep -v "dbus-daemon\|unknown child\|^$" ; }
kbuildsycoca6 >/dev/null 2>&1
if [ -z "$NOSHELL" ]; then
  plasmashell --no-respawn >/out/shell.log 2>&1 & s=$!
  for i in $(seq 60); do [ "$(busctl --user call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell evaluateScript s "print(panels().length)" 2>/dev/null)" = "s \"1\"" ] && break; sleep .5; done; sleep 4; echo "shell answers after $((i/2)) s"
fi
case $(head -1 /t/script) in *python*) x=python3;; *) x=bash;; esac
timeout ${LIMIT:-150} $x /t/script "$@" >&3 2>&3; r=$?
kill $s $k 2>/dev/null; exit $r
