# job.py KIND: a copy job in the desktop's notices. done-file, done-folder, running-file, running-folder, failed; stays 20 s
import sys, time
from gi.repository import Gio, GLib
k = sys.argv[1]; H = "/var/home/player/Pictures"
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
V = lambda s, x: GLib.Variant(s, x)
r = bus.call_sync("org.kde.kuiserver", "/JobViewServer", "org.kde.JobViewServerV2", "requestView", V("(sia{sv})", ("org.kde.dolphin", 3, {})), None, 0, 5000, None).unpack()[0]
def call(m, a): bus.call_sync("org.kde.kuiserver", r, "org.kde.JobViewV3", m, a, None, 0, 5000, None)
one = k.endswith("file") or k == "failed"
dest = f"{H}/run.exe" if one else H
call("update", V("(a{sv})", ({"title": V("s", "Copying"), "infoMessage": V("s", "Copying"), "destUrl": V("s", "file://" + (H if k == "done-file" else dest)), "totalFiles": V("t", 1 if one else 5), "processedFiles": V("t", 0), "totalBytes": V("t", 1000), "processedBytes": V("t", 400), "percent": V("u", 40),
     "descriptionLabel1": V("s", "Source"), "descriptionValue1": V("s", "/etc/hosts"), "descriptionLabel2": V("s", "Destination"), "descriptionValue2": V("s", f"{H}/run.exe")},)))
time.sleep(1.2)
if k.startswith("done"): call("terminate", V("(usa{sv})", (0, "", {})))
if k == "failed": call("terminate", V("(usa{sv})", (150, "Disk full", {})))
time.sleep(9)
