. /run/kit/r-lib.sh
mkdir -p ~/Pictures; cp "$(ls /usr/share/icons/hicolor/64x64/apps/*.png | head -1)" ~/Pictures/shot.png; cp ~/Pictures/shot.png ~/Pictures/other.png
shot() { python3 - <<'P'
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify", GLib.Variant("(susssasa{sv}i)", ("Lab", 0, "", "A picture", "Words", [], {"x-kde-urls": GLib.Variant("as", ["file:///var/home/player/Pictures/shot.png"]), "desktop-entry": GLib.Variant("s", "org.kde.spectacle")}, 0)), None, 0, 5000, None)
P
sleep 2; }
shot; press 5; state "there"; cards; gone; pkill koko
shot; rm ~/Pictures/shot.png; press 5; state "deleted, title pressed"; cards; picture /run/out/r6-1; gone
cp ~/Pictures/other.png ~/Pictures/shot.png; shot; picture /run/out/r6-0; rm ~/Pictures/shot.png; AT="${PICAT:-1700 130}" press 5; state "deleted, its picture pressed"; cards; picture /run/out/r6-2; gone
rm -r ~/Pictures; shot; press 5; state "the folder is gone too"; picture /run/out/r6-3
