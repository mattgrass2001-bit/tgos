#!/usr/bin/env bash
# Puts TGOS's own look into DESTDIR: colors, icons, the floating bar, wallpapers, the pictures of signing in and of the lock screen.
# The image build runs every packaging/*/install.sh. A version without the look is a build without this folder; nothing else refers to it.
#
# usage: packaging/look/install.sh DESTDIR        COMPILED=FOLDER is where build/run.sh has put the compiled parts, /compiled in the image build
set -euo pipefail

DESTDIR="${1:?usage: install.sh DESTDIR}"
DESTDIR="${DESTDIR%/}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOOKS="$DESTDIR/usr/share/plasma/look-and-feel"

python3 -I -B "$HERE/check.py" before "${DESTDIR:-/}"

# KDE's pages for the lock and for restarting stay beside ours, which take them when they can't show their own
kde="$DESTDIR/usr/share/plasma/shells/org.kde.plasma.desktop/contents"
for page in lockscreen/LockScreen logout/Logout; do
  [ ! -e "$kde/$page.qml" ] || grep -q 'tgos-' "$kde/$page.qml" || mv "$kde/$page.qml" "$kde/${page%/*}/KDE.qml"
done

# our window for a new Bluetooth device is made with the small window of packaging/apps, which comes first. In a build without that folder KDE's own stays
without=
[ -e "$DESTDIR/usr/libexec/tgos/small-window" ] || without='*bluedevil*wizard*'

# Bazzite's shape of the windows of programs made with GTK 4, whose place our colors take: tgos-look.sh gives it to accounts with another look
shape="$DESTDIR/etc/skel/.config/gtk-4.0/kde_window_geometry.css"
if [ -f "$shape" ] && ! head -n 1 "$shape" | grep -q "^/\* TGOS's look"; then
  install -D -m 0644 "$shape" "$DESTDIR/usr/share/tgos/bazzite-gtk-4.0.css"
fi

cd "$HERE/files"
while IFS= read -r -d '' file; do
  mode=0644
  case $file in ./usr/libexec/org/*) ;; ./usr/libexec/*) mode=0755 ;; esac
  install -D -m "$mode" "$file" "$DESTDIR/$file"
done < <(find . -name __pycache__ -prune -o -type f ! -name "$without" -print0)
while IFS= read -r -d '' link; do
  mkdir -p "$DESTDIR/${link%/*}"
  cp -P --remove-destination "$link" "$DESTDIR/$link"
done < <(find . -type l ! -name "$without" -print0)

# the compiled parts (build/, and the first stage of image/Containerfile). The image itself, which is "/", must have them. A folder may be without: the unit tests have no
# compiler, and neither has somebody who only looks at the rest
with=
if [ -d "${COMPILED:-/compiled}/usr" ]; then
  cp -rT "${COMPILED:-/compiled}/usr" "$DESTDIR/usr"
  with=compiled
elif [ -z "$DESTDIR" ] || [ -n "${COMPILED:-}" ]; then
  [ ! -e "$HERE/build/run.sh" ] || { echo "the look's compiled parts are missing: there is nothing in ${COMPILED:-/compiled} (packaging/look/README.md, \"The compiled parts\")" >&2; exit 1; }
else
  echo "the compiled parts are left out: there is no /compiled"
fi

# the icons are drawn here: about 700 pictures under 5,000 names, twice
rm -rf "$DESTDIR/usr/share/icons/TGOS" "$DESTDIR/usr/share/icons/TGOS-Dark"
python3 -I -B "$HERE/draw/icons.py" "$DESTDIR/usr/share/icons"
python3 -I -B "$HERE/draw/sounds.py" "$DESTDIR/usr/share/sounds"
install -D -m 0644 "$HERE/draw/LICENSE.lucide" "$DESTDIR/usr/share/licenses/tgos/LICENSE.lucide"

# the picture of the start and the question for a disk's password. The initramfs takes over what stands here (image/build/build-initramfs.sh runs later)
python3 -I -B "$HERE/draw/boot.py" "$DESTDIR/usr/share/plymouth/themes/tgos"
plymouth="$DESTDIR/usr/share/plymouth/plymouthd.defaults"
[ ! -e "$plymouth" ] || sed -i 's/^Theme=.*/Theme=tgos/' "$plymouth"

# the theme for programs made with GTK 3 stands in the place of KDE's, under its name (D-520)
python3 -I -B "$HERE/draw/gtk3.py" "${DESTDIR:-/}"
install -D -m 0644 "$HERE/draw/LICENSE.adw-gtk3" "$DESTDIR/usr/share/licenses/tgos/LICENSE.adw-gtk3"

# light and dark are one look in two sets of colors. Plasma does not follow links that lead out of a look, so the light one gets copies
for part in layouts plasmoidsetupscripts splash; do
  rm -rf "$LOOKS/org.tgos.light.desktop/contents/$part"
  cp -r "$LOOKS/org.tgos.dark.desktop/contents/$part" "$LOOKS/org.tgos.light.desktop/contents/$part"
done

# the start menu stands in the place of KDE's, under the same name: Plasma takes the compiled one as long as it is there. A panel names its start button, so with a
# new name an account would have none after a way back to a version without the look
# The status panel stands in the place of KDE's volume control in the same way. The tray's other items for what the panel shows go too: the tray leaves out what
# is not there, and takes it back by itself in a version that has it
for kde in kickoff volume networkmanagement bluetooth battery brightness; do
  rm -f "$DESTDIR/usr/lib64/qt6/plugins/plasma/applets/org.kde.plasma.$kde.so"
done

# The other parts of ours stand before KDE's, which stay in the image: a package with a second name (X-Plasma-RootPath) is taken first. Where KDE's program is needed behind
# it, files/ has a link to it under that name, and KDE then looks for its translations under that name too
for link in usr/lib64/qt6/plugins/plasma/applets/org.tgos.*.so; do
  kde="$(readlink "$link")" name="${link##*/}"
  for words in "$DESTDIR"/usr/share/locale/*/LC_MESSAGES/"plasma_applet_${kde%.so}.mo"; do
    [ ! -e "$words" ] || ln -sf "${words##*/}" "${words%/*}/plasma_applet_${name%.so}.mo"
  done
done

# Files of ours in one of KDE's modules, as the message for the volume, the small window beside the pointer and the keys of the on-screen keyboard: Qt takes the ones inside KDE's program as long as this line tells it to
while IFS= read -r -d '' module; do
  [ ! -e "$DESTDIR/$module/qmldir" ] || sed -i '/^prefer /d' "$DESTDIR/$module/qmldir"
done < <(find usr/lib64/qt6/qml/org/kde usr/lib64/qt6/qml/QtQuick -name '*.qml' -printf '%h\0' | sort -zu)

python3 -I -B "$HERE/names.py" "${DESTDIR:-/}"
# the buttons of the bar, out of KDE's program. Not where only the files are installed, for a test without the base
[ ! -e "$DESTDIR/usr/lib64/qt6/plugins/plasma/applets/org.kde.plasma.taskmanager.so" ] || python3 -I -B "$HERE/taskbar.py" "${DESTDIR:-/}"
# the menu of the desktop's empty space
[ ! -e "$DESTDIR/usr/share/plasma/plasmoids/org.kde.desktopcontainment" ] || python3 -I -B "$HERE/desktop.py" "${DESTDIR:-/}"

# the entry for choosing a graphics card is hidden now (names.py). The visible one, for a PC with more than one card (plasma-workspace/env/tgos-graphics-cards.sh)
card=share/applications/cardwire-gui.desktop
if [ -e "$DESTDIR/usr/$card" ]; then
  mkdir -p "$DESTDIR/usr/share/tgos/graphics-cards/applications"
  sed -e '/^NoDisplay=/d' -e 's/^Icon=.*/Icon=video-card-chooser/' -e 's/^Comment=.*/Comment=Choose which graphics card programs use/' "$DESTDIR/usr/$card" >"$DESTDIR/usr/share/tgos/graphics-cards/applications/cardwire-gui.desktop"
fi

# The first sign-in (usr/libexec/tgos/welcome): a new account gets Steam's autostart file at the end of the welcome, and Setup Portal opens from the menu only
skel="$DESTDIR/etc/skel/.config/autostart"
if [ -e "$skel/steam.desktop" ]; then
  install -D -m 0644 "$skel/steam.desktop" "$DESTDIR/usr/share/tgos/steam-at-sign-in.desktop"
  rm -f "$skel/steam.desktop"
fi
rm -f "$skel/bazzite-portal.desktop"

# Boxes of the base that open on the desktop. Steam's first start waited for a press on OK before it downloaded anything: a notice says it now, and goes by itself. The other
# two were GTK's boxes; KDialog's are those of every other program here. check.py knows each line, so a base that has it otherwise stops the build
change() {  # change FILE [SED-EXPRESSION...]: each expression must find something, and the file says that it was changed
  local file="$DESTDIR/$1" one; shift
  [ -e "$file" ] && ! grep -q '^# Changed by The TGOS Authors' "$file" || return 0
  for one in "$@"; do
    sed -E "$one" "$file" | cmp -s - "$file" && { echo "packaging/look/install.sh: $file has no line for $one" >&2; exit 1; }
    sed -E -i "$one" "$file"
  done
  sed -i '1a # Changed by The TGOS Authors on 2026-12-24: how it tells people something. The original: https://github.com/ublue-os/bazzite, Apache-2.0.' "$file"
}
change usr/bin/bazzite-steam-firstrun \
  's/kdialog --title=Steam --icon=steam --msgbox="\$info_text"/notify-send --app-name=Steam --icon=steam --hint=string:desktop-entry:steam --expire-time=20000 Steam "$info_text" \&/' \
  's/curl --http1\.1 -Ls /curl --http1.1 --max-time 10 -Ls /'
change usr/bin/bazzite-steam-bpm 's/zenity --error --icon=bazzite-logo --text="\$\*"/kdialog --title Steam --icon steam --error "$*"/'
change usr/libexec/bazzite-snapper-config 's/zenity --info --text=("[^"]*")/kdialog --title Snapshots --icon btrfs-assistant --msgbox \1/'

# the Store opens on its front page. Its own switches for updates go, because uupd updates the programs every day. The rest of the file stays Bazzite's
store="$DESTDIR/usr/share/ublue-os/bazaar/main.yaml"
if [ -e "$store" ] && ! grep -q '^start-on-curated:' "$store"; then printf '\nstart-on-curated: true\nhide-auto-update-options: true\n' >>"$store"; fi

# the base's own settings that name another look. /etc/xdg is what every account starts from
python3 -I - "$DESTDIR" <<'PY'
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] or "/")
written = []


def put(file, group, values):
    """Writes key=value lines into one group of a KDE settings file and leaves every other line as it is."""
    written.append((file, group, values))
    path = root / file
    lines = path.read_text().splitlines() if path.exists() else []
    head = f"[{group}]"
    if head not in lines:
        lines += ["", head] if lines else [head]
    for key, value in values.items():
        start = lines.index(head) + 1
        end = next((i for i in range(start, len(lines)) if lines[i].startswith("[")), len(lines))
        old = [i for i in range(start, end) if re.match(re.escape(key) + r"\s*(\[\$\w+\])?\s*=", lines[i])]
        if old:
            lines[old[0]] = f"{key}={value}"
        else:
            while end > start and not lines[end - 1].strip():
                end -= 1
            lines.insert(end, f"{key}={value}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def said(file, group, key):
    """What KDE and GTK read there: groups of one name count as one, and the last word counts. [$i] behind a group's name locks it, then the first words count."""
    now, found = None, None
    for line in (root / file).read_text().splitlines():
        if line.startswith("["):
            if now == f"[{group}][$i]":
                break
            now = line.strip()
        elif now in (f"[{group}]", f"[{group}][$i]") and (m := re.match(r"\s*([^=\[]+?)\s*(?:\[\$\w+\])?\s*=\s*(.*?)\s*$", line)) and m[1] == key:
            found = m[2]
    return found


sans = "Adwaita Sans,{},-1,5,{},0,0,0,0,0,0,0,0,0,0,1"
put("etc/xdg/kdeglobals", "KDE", {"LookAndFeelPackage": "org.tgos.dark.desktop", "DefaultDarkLookAndFeel": "org.tgos.dark.desktop", "DefaultLightLookAndFeel": "org.tgos.light.desktop"})
# letters and pointer stand here and not in the looks' defaults: Plasma deletes a person's own choice of all that a look names at each change between light and dark (UI-01)
put("etc/xdg/kdeglobals", "General", {"font": sans.format(10, 400), "menuFont": sans.format(10, 400), "toolBarFont": sans.format(10, 400), "smallestReadableFont": sans.format(9, 400),
                                      "fixed": "Fira Code,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"})
put("etc/xdg/kdeglobals", "WM", {"activeFont": sans.format(10, 600)})
# minimize, maximize, close at the end and nothing at the start. E and H show themselves only where they mean something: a window that is hidden from recordings, one with help
put("etc/xdg/kwinrc", "org.kde.kdecoration2", {"ButtonsOnLeft": "", "ButtonsOnRight": "EHIAX"})
# the frame of windows, in the one folder of settings that only a desktop reads which somebody has signed in to (etc/xdg/plasma-workspace/env/env.sh): a frame with a fault must
# not stop the sign-in screen too. Not in the looks' defaults, for the same reason as the letters. The page Window Decorations knows a frame by both, and calls its name a theme
put("usr/share/kde-settings/kde-profile/default/xdg/kwinrc", "org.kde.kdecoration2", {"library": "org.tgos.frame", "theme": "TGOS"})
# Alt+Tab lies over the open windows. KWin would hide all of them but the chosen one, and show the wallpaper in between
for keys in "TabBox", "TabBoxAlternative":
    put("etc/xdg/kwinrc", keys, {"HighlightWindows": "false"})
# somebody who shakes the mouse in a game would get a huge arrow over it, also where the game draws its own. The switch for it stays in the settings
put("etc/xdg/kwinrc", "Plugins", {"shakecursorEnabled": "false"})
# what opens from the bar goes back into it as fast as every other window goes
put("etc/xdg/kwinrc", "Effect-slidingpopups", {"SlideOutTime": "100"})
# no signs in menus and buttons, thin lines, and signs of 16 in side lists as in bars. Here and not in the looks' defaults, for the same reason
put("etc/xdg/kdeglobals", "KDE", {"ShowIconsInMenuItems": "false", "ShowIconsOnPushButtons": "false", "frameContrast": "0.1"})
put("etc/xdg/kdeglobals", "KFileDialog Settings", {"Places Icons Auto-resize": "false", "Places Icons Static Size": "16"})
put("etc/xdg/dolphinrc", "PlacesPanel", {"IconSize": "16"})
# the menu of a right click in Files without what few need. All of it stays in Files' settings, "Context Menu"
put("etc/xdg/dolphinrc", "ContextMenu", {"ShowOpenInSplitView": "false", "ShowCopyLocation": "false", "ShowDuplicateHere": "false"})
put("etc/xdg/kservicemenurc", "Show", {"filelight": "false", "kactivitymanagerd_fileitem_linking_plugin": "false", "tagsfileitemaction": "false", "movetonewfolderitemaction": "false"})
# the menu behind one button at the right instead of a menu bar. Ctrl+M shows the bar
for editor in ("katerc", "kwriterc"):
    put(f"etc/xdg/{editor}", "General", {"Show Menu Bar": "false"})
    put(f"etc/xdg/{editor}", "MainWindow", {"MenuBar": "Disabled"})
put("etc/xdg/katerc", "General", {"Icon size for left and right sidebar buttons": "22"})
put("etc/xdg/arkrc", "MainWindow", {"MenuBar": "Disabled"})
# Text Editor is for letters and lists. Line numbers, the small picture of the text and the words of programmers in the strip below it are in Code Editor. View > Show brings them back
put("etc/xdg/kwriterc", "KTextEditor View", {"Line Numbers": "false", "Scroll Bar MiniMap": "false", "Show Word Count": "true", **{f"Show {what}": "false" for what in (
    "Statusbar Dictionary", "Statusbar Input Mode", "Statusbar Highlighting Mode", "Statusbar Tab Settings", "File Encoding")}})
put("etc/xdg/katerc", "KTextEditor View", {"Show Statusbar Dictionary": "false", "Show Statusbar Input Mode": "false"})
put("etc/xdg/kcminputrc", "Mouse", {"cursorTheme": "breeze_cursors"})
put("etc/xdg/kdeglobals", "Desktop Entry", {"DefaultProfile": "TGOS.profile"})
dark = "/usr/share/wallpapers/TGOS/contents/images_dark/3840x2160.jxl"
put("etc/xdg/kscreenlockerrc", "Greeter][Wallpaper][org.kde.image][General", {"Image": dark, "PreviewImage": dark})
put("etc/xdg/kcm-about-distrorc", "General", {"LogoPath": "/usr/share/icons/hicolor/scalable/apps/org.tgos.Dashboard.svg"})
# where notices come, and without a line that runs out below them. Here and not in the looks' defaults, for the same reason
put("etc/xdg/plasmanotifyrc", "Notifications", {"PopupPosition": "TopRight", "ShowPopupTimeout": "false"})
# KDE keeps no notice of a script or a program that doesn't say which one it is: gone from the screen, nothing told that it had come. The settings page still turns it off
put("etc/xdg/plasmanotifyrc", "Applications][@other", {"ShowInHistory": "true"})
put("etc/xdg/kdeglobals", "Sounds", {"Theme": "tgos"})
put("etc/xdg/gtk-3.0/settings.ini", "Settings", {"gtk-theme-name": "Breeze"})
# what is pinned in the start menu of a new account: two rows of six. What is not in the system leaves no gap, and the browser's place shows the one that is there
put("usr/share/kde-settings/kde-profile/default/xdg/kicker-extra-favoritesrc", "General", {"IgnoreDefaults": "true", "Prepend": ";".join((
    "preferred://browser", "org.kde.dolphin.desktop", "steam.desktop", "net.lutris.Lutris.desktop", "io.github.kolunmi.Bazaar.desktop", "systemsettings.desktop",
    "org.kde.koko.desktop", "org.kde.haruna.desktop", "org.kde.elisa.desktop", "org.kde.kalk.desktop", "org.kde.spectacle.desktop", "org.tgos.Dashboard.desktop")) + ";"})
# System Updater shows the picture of the system above its button, and takes it from /etc/os-release, which the start's proof covers (KI-480)
updater = root / "usr/share/bazzite-updater/KAboutData_OS.json"
if updater.exists():
    text, count = re.subn(r'("programLogo"\s*:\s*)"[^"]*"', r'\1"org.tgos.Dashboard"', updater.read_text())
    if not count:
        sys.exit("usr/share/bazzite-updater/KAboutData_OS.json names its picture in another way than before: System Updater would show Bazzite's")
    updater.write_text(text)
# the first page of System Monitor has room for three lines about a network, and KDE wants four: the last one, a long number, was cut through the middle
overview = root / "usr/share/plasma-systemmonitor/overview.page"
if overview.exists():
    overview.write_text(re.sub(r',"network/[^"]*/ipv6address"', "", overview.read_text()))
gtk2 = root / "etc/xdg/gtk-2.0/gtkrc"
if gtk2.exists():
    text = re.sub(r'gtk-theme-name\s*=\s*"[^"]*"', 'gtk-theme-name="Breeze"', gtk2.read_text())
    gtk2.write_text(text)
    if 'gtk-theme-name="Breeze"' not in text:
        sys.exit("etc/xdg/gtk-2.0/gtkrc names its theme in another way than before: the look did not get into it")
# a base that writes one of these files in another way would leave the look half applied, and the build would not notice
wrong = [f"{file} [{group}] {key}: {now}, not {value}" for file, group, values in written for key, value in values.items() if (now := said(file, group, key)) != value]
if wrong:
    sys.exit("Settings that the look did not get:\n  " + "\n  ".join(wrong))
PY

# GTK 3 programs ask the desktop's own store for their theme, not the file above
if command -v glib-compile-schemas >/dev/null && [ -e "$DESTDIR/usr/share/glib-2.0/schemas/org.gnome.desktop.interface.gschema.xml" ]; then
  glib-compile-schemas "$DESTDIR/usr/share/glib-2.0/schemas"
fi

# KDE looks an icon up only in this list where there is one, and in an image it always counts as current (E-522)
if command -v gtk-update-icon-cache >/dev/null; then
  for theme in TGOS TGOS-Dark hicolor; do [ ! -e "$DESTDIR/usr/share/icons/$theme/index.theme" ] || gtk-update-icon-cache --force --quiet "$DESTDIR/usr/share/icons/$theme"; done
fi

python3 -I -B "$HERE/check.py" after "${DESTDIR:-/}" $with
# in the image itself the pages for signing in, for the lock and for restarting are started once, by KDE's programs
[ -n "$DESTDIR" ] || python3 -I -B "$HERE/check.py" pages /
# and the bar's buttons, the start menu and the panels are loaded once: a name that a new KDE no longer has would leave the bar without its programs
[ -n "$DESTDIR" ] || python3 -I -B "$HERE/check.py" desktop /
