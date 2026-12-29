. /run/kit/r-lib.sh
mkdir -p ~/Pictures ~/Music; echo a > ~/Pictures/run.exe; dolphin ~/Pictures >/dev/null 2>&1 & sleep 5
f() { python3 - $1 <<'P'
import sys
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify", GLib.Variant("(susssasa{sv}i)", ("Lab", 0, "", "A file", "Words", [], {"x-kde-urls": GLib.Variant("as", ["file:///var/home/player/" + sys.argv[1]]), "desktop-entry": GLib.Variant("s", "org.kde.spectacle")}, 0)), None, 0, 5000, None)
P
sleep 1.5; }
mini org.kde.dolphin; f Pictures/run.exe; press 4; state "Files was minimized"; front framecase Seed; f Pictures/run.exe; press 4; state "Files was covered"
dolphin --new-window ~/Music >/dev/null 2>&1 & sleep 4; state "two windows"; front framecase Seed; f Pictures/run.exe; press 4; state "two windows, the file is in the older one"
echo b > ~/b.exe; front framecase Seed; f b.exe; press 4; state "two windows, a folder that is in none"; picture /run/out/r7
kwriteconfig6 --file dolphinrc --group General --key OpenExternallyCalledFolderInNewTab false; echo c > /tmp/c.exe; ln -s /tmp/c.exe ~/Music/c.exe; front framecase Seed; mkdir ~/New; echo d > ~/New/d.exe; f New/d.exe; press 4; state "new windows instead of tabs"
