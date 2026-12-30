#!/usr/bin/env bash
# Puts the console mode into DESTDIR: the screens, their program, its service on the session bus, and the entry in the start menu.
# The image build runs every packaging/*/install.sh. A version without console mode is a build without this folder: nothing else refers to it, and the code in
# src/tgos/console then lies there unused.
#
# usage: packaging/console/install.sh DESTDIR
set -euo pipefail

DESTDIR="${1:?usage: install.sh DESTDIR}"
DESTDIR="${DESTDIR%/}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-/usr/bin/python3}"
TGOS_PYTHONPATH="${TGOS_PYTHONPATH:-/usr/lib/tgos/src}"
LIBEXECDIR=/usr/libexec
for v in PYTHON TGOS_PYTHONPATH; do
  [[ "${!v}" =~ ^/[A-Za-z0-9._/+-]+$ ]] || { echo "install.sh: $v must be a plain absolute path (got '${!v}')" >&2; exit 2; }
done

# What the screens and their program take from the base. A base without one of these would give a console mode that doesn't start
"$PYTHON" -I -B "$HERE/check.py" "${DESTDIR:-/}" "$HERE/qml" "$HERE/../../src"

put() {  # put MODE SOURCE TARGET
  install -d -m 0755 "$(dirname "$DESTDIR$3")"
  sed -e "s|@PYTHON@|$PYTHON|g" -e "s|@TGOS_PYTHONPATH@|$TGOS_PYTHONPATH|g" -e "s|@LIBEXECDIR@|$LIBEXECDIR|g" -e "s|@MODULE@|${4:-}|g" "$HERE/$2" >"$DESTDIR$3"
  chmod "$1" "$DESTDIR$3"
}
rm -rf "$DESTDIR/usr/share/tgos/console"
for file in "$HERE"/qml/*; do install -D -m 0644 "$file" "$DESTDIR/usr/share/tgos/console/${file##*/}"; done
"${QSB:-/usr/bin/qsb-qt6}" --glsl "300 es,330" -o "$DESTDIR/usr/share/tgos/console/dial.frag.qsb" "$HERE/qml/dial.frag"          # the ring, for Vulkan and OpenGL
chmod 0644 "$DESTDIR/usr/share/tgos/console/dial.frag.qsb"
"$PYTHON" -I -B "$HERE/arrow.py" "$DESTDIR/usr/share/tgos/console/pointer/default/cursors/left_ptr"      # the mouse's arrow
chmod 0644 "$DESTDIR/usr/share/tgos/console/pointer/default/cursors/left_ptr"
"$PYTHON" -I -B "$HERE/controllers.py" "${DESTDIR:-/}" "$DESTDIR/usr/share/tgos/console/controllers.txt"      # where the buttons of a controller are; stops too
chmod 0644 "$DESTDIR/usr/share/tgos/console/controllers.txt"
# When the arrow of the mouse goes away while somebody plays with a controller (src/tgos/console/pointer.py): seconds after the mouse was last moved. Not at a key, which is no controller. Whoever switches the
# effect on for the desktop starts from the same, and the page Desktop Effects changes it
kwinrc="$DESTDIR/etc/xdg/kwinrc"
if ! grep -qsF '[Effect-hidecursor]' "$kwinrc"; then
  install -d -m 0755 "$(dirname "$kwinrc")"
  printf '%s\n' '' '[Effect-hidecursor]' InactivityDuration=3 HideOnTyping=false >>"$kwinrc"
  chmod 0644 "$kwinrc"
fi
put 0755 launcher.py.in /usr/bin/tgos-console tgos.console.app
put 0755 launcher.py.in $LIBEXECDIR/tgos/tgos-console-service tgos.console.service
put 0644 org.tgos.ConsoleService.service /usr/share/dbus-1/services/org.tgos.ConsoleService.service
put 0644 tgos-console.service /usr/lib/systemd/user/tgos-console.service
put 0755 launcher.py.in $LIBEXECDIR/tgos/tgos-console-shell tgos.console.shell
put 0644 tgos-console-mode.service /usr/lib/systemd/user/tgos-console-mode.service
put 0644 tgos-console-first.service /usr/lib/systemd/user/tgos-console-first.service
put 0644 tgos-console-again.service /usr/lib/systemd/user/tgos-console-again.service
put 0644 first.conf /usr/lib/systemd/user/plasma-plasmashell.service.d/tgos-console.conf
put 0644 sign-in.sh /etc/xdg/plasma-workspace/env/tgos-console.sh
install -d -m 0755 "$DESTDIR/usr/lib/systemd/user/plasma-core.target.wants"
ln -sfn ../tgos-console-first.service "$DESTDIR/usr/lib/systemd/user/plasma-core.target.wants/tgos-console-first.service"
put 0755 launcher.py.in $LIBEXECDIR/tgos/tgos-console-button tgos.console.button
put 0644 tgos-console-button.service /usr/lib/systemd/user/tgos-console-button.service
install -d -m 0755 "$DESTDIR/usr/lib/systemd/user/graphical-session.target.wants"
ln -sfn ../tgos-console-button.service "$DESTDIR/usr/lib/systemd/user/graphical-session.target.wants/tgos-console-button.service"

# Its page in Settings: compiled before, like the parts of the look (packaging/look/README.md, "The compiled parts"). Where nothing was compiled, as in the unit tests, there is none
put 0755 launcher.py.in $LIBEXECDIR/tgos/tgos-console-settings tgos.console.facts
page=$(<"$HERE/settings/makes.txt") compiled=${COMPILED:-/compiled}
if [[ -f $compiled/$page ]]; then
  install -D -m 0755 "$compiled/$page" "$DESTDIR/$page"
  put 0644 settings/kcm_tgos_console.desktop /usr/share/applications/kcm_tgos_console.desktop
elif [[ -d $compiled/usr ]]; then
  echo "console mode's page in Settings is missing: $compiled has no $page" >&2; exit 1
else
  echo "console mode's page in Settings is left out: nothing was compiled"
fi

put 0644 org.tgos.Console.desktop /usr/share/applications/org.tgos.Console.desktop
put 0644 org.tgos.Console.svg /usr/share/icons/hicolor/scalable/apps/org.tgos.Console.svg
put 0644 LICENSE.lucide /usr/share/licenses/tgos/LICENSE.console-lucide
put 0644 LICENSE.sdl /usr/share/licenses/tgos/LICENSE.console-sdl

echo "tgos-console: installed into ${DESTDIR:-/}"
