. /run/kit/n-lib.sh
mkdir -p ~/Pictures; echo hello > ~/Pictures/run.exe; cp /usr/share/icons/hicolor/64x64/apps/*.png ~/Pictures/ 2>/dev/null; cp "$(ls ~/Pictures/*.png | head -1)" ~/Pictures/shot.png
WAIT=6
try display kn plasma_workspace deviceAdded video-display-add
try network kn networkmanagement ConnectionActivated
file() { python3 - "$1" <<'P'
import sys
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify", GLib.Variant("(susssasa{sv}i)", ("Lab", 0, "", "A file", "Words", [], {"x-kde-urls": GLib.Variant("as", [sys.argv[1]]), "desktop-entry": GLib.Variant("s", "org.kde.spectacle")}, 6000)), None, 0, 5000, None)
P
}
try picture file file:///var/home/player/Pictures/shot.png
try run.exe file file:///var/home/player/Pictures/run.exe
try unplugged kn plasma_workspace deviceRemoved
