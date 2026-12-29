#!/usr/bin/python3 -I
"""A drive for a PC that has none: org.freedesktop.UDisks2 on the private system bus, as udisks shows an inserted stick. No device is touched: the names it gives (/dev/sdz) don't exist.
SIGUSR1 puts the stick in, SIGUSR2 takes it out. To mount takes SLOW seconds (default 1). Every call is printed."""
import os, signal, sys, time
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib
V = GLib.Variant
SLOW = float(os.environ.get("SLOW", "1"))
U = "org.freedesktop.UDisks2"; P = "/org/freedesktop/UDisks2"
DRIVE, BLOCK, FS, PART, TABLE = (f"{U}.{x}" for x in ("Drive", "Block", "Filesystem", "Partition", "PartitionTable"))
b = lambda s: V("ay", s.encode() + b"\0")
o = lambda s: V("o", s)
def block(dev, **more):
    d = dict(Device=b(f"/dev/{dev}"), PreferredDevice=b(f"/dev/{dev}"), Symlinks=V("aay", []), DeviceNumber=V("t", 65000), Id=V("s", dev), Size=V("t", 32 << 30), ReadOnly=V("b", False), Drive=o(f"{P}/drives/Lab_Stick"),
             IdUsage=V("s", ""), IdType=V("s", ""), IdVersion=V("s", ""), IdLabel=V("s", ""), IdUUID=V("s", ""), CryptoBackingDevice=o("/"), HintPartitionable=V("b", True), HintSystem=V("b", False), HintIgnore=V("b", False), HintAuto=V("b", True),
             HintName=V("s", ""), HintIconName=V("s", ""), HintSymbolicIconName=V("s", ""), UserspaceMountOptions=V("as", []))
    d.update(more); return d
now = int(time.time() * 1e6)
WORLD = {
    f"{P}/drives/Lab_Stick": {DRIVE: dict(Vendor=V("s", "Lab"), Model=V("s", "Stick"), Revision=V("s", "1"), Serial=V("s", "0"), WWN=V("s", ""), Id=V("s", "Lab-Stick"), Media=V("s", "thumb"), MediaCompatibility=V("as", ["thumb"]), MediaRemovable=V("b", True), MediaAvailable=V("b", True),
        MediaChangeDetected=V("b", True), Size=V("t", 32 << 30), TimeDetected=V("t", now), TimeMediaDetected=V("t", now), Optical=V("b", False), OpticalBlank=V("b", False), OpticalNumTracks=V("u", 0), OpticalNumAudioTracks=V("u", 0), OpticalNumDataTracks=V("u", 0),
        OpticalNumSessions=V("u", 0), RotationRate=V("i", 0), ConnectionBus=V("s", "usb"), Seat=V("s", "seat0"), Removable=V("b", True), Ejectable=V("b", True), SortKey=V("s", "01"), CanPowerOff=V("b", True), SiblingId=V("s", ""))},
    f"{P}/block_devices/sdz": {BLOCK: block("sdz"), TABLE: dict(Partitions=V("ao", [f"{P}/block_devices/sdz1"]), Type=V("s", "dos"))},
    f"{P}/block_devices/sdz1": {BLOCK: block("sdz1", IdUsage=V("s", "filesystem"), IdType=V("s", "exfat"), IdLabel=V("s", "HOLIDAY"), IdUUID=V("s", "1234-ABCD"), DeviceNumber=V("t", 65001)),
        PART: dict(Number=V("u", 1), Type=V("s", "0x07"), Flags=V("t", 0), Offset=V("t", 1 << 20), Size=V("t", 32 << 30), Name=V("s", ""), UUID=V("s", ""), Table=o(f"{P}/block_devices/sdz"), IsContainer=V("b", False), IsContained=V("b", False)),
        FS: dict(MountPoints=V("aay", []), Size=V("t", 0))},
}
if os.environ.get("TWO"):
    second = {k: dict(v) for k, v in WORLD[f"{P}/block_devices/sdz1"].items()}
    second[BLOCK] = block("sdz2", IdUsage=V("s", "filesystem"), IdType=V("s", "exfat"), IdLabel=V("s", "HOLIDAY" if os.environ.get("SAME") else "WORK"), IdUUID=V("s", "1234-ABCE"), DeviceNumber=V("t", 65002))
    second[PART]["Number"] = V("u", 2); WORLD[f"{P}/block_devices/sdz2"] = second
    WORLD[f"{P}/block_devices/sdz"][TABLE]["Partitions"] = V("ao", [f"{P}/block_devices/sdz1", f"{P}/block_devices/sdz2"])
METHODS = {DRIVE: '<method name="Eject"><arg type="a{sv}" direction="in"/></method><method name="PowerOff"><arg type="a{sv}" direction="in"/></method>', FS: '<method name="Mount"><arg type="a{sv}" direction="in"/><arg type="s" direction="out"/></method><method name="Unmount"><arg type="a{sv}" direction="in"/></method><method name="Check"><arg type="a{sv}" direction="in"/><arg type="b" direction="out"/></method><method name="Repair"><arg type="a{sv}" direction="in"/><arg type="b" direction="out"/></method>'}
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
there = False; ids = []
def called(_b, _s, path, face, name, args, inv):
    print(f"{time.monotonic():.2f}", path.rsplit("/", 1)[1], name, args.print_(False), flush=True)
    if name == "Mount" and os.path.exists("/tmp/fail"):
        inv.return_dbus_error("org.freedesktop.UDisks2.Error.Failed", "Error mounting /dev/sdz1: wrong fs type, bad option, bad superblock")
    elif name == "Mount":
        def done():
            at = "/run/media/player/" + WORLD[path][BLOCK]["IdLabel"].unpack(); WORLD[path][FS]["MountPoints"] = V("aay", [at.encode() + b"\0"])
            bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", V("(sa{sv}as)", (FS, {"MountPoints": WORLD[path][FS]["MountPoints"]}, [])))
            print(f"{time.monotonic():.2f} mounted", flush=True); inv.return_value(V("(s)", (at,))); return False
        GLib.timeout_add(int(SLOW * 1000), done)
    elif name == "Unmount" and os.path.exists("/tmp/busy"):
        inv.return_dbus_error("org.freedesktop.UDisks2.Error.DeviceBusy", "Error unmounting /dev/sdz1: target is busy")
    elif name == "Unmount" and os.path.exists("/tmp/slow"):
        def left():
            WORLD[path][FS]["MountPoints"] = V("aay", []); bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", V("(sa{sv}as)", (FS, {"MountPoints": V("aay", [])}, []))); inv.return_value(None); print("unmounted", flush=True); return False
        GLib.timeout_add(5000, left)
    elif name == "Unmount":
        WORLD[path][FS]["MountPoints"] = V("aay", []); bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", V("(sa{sv}as)", (FS, {"MountPoints": V("aay", [])}, []))); inv.return_value(None)
    elif name in ("Check", "Repair"): GLib.timeout_add(int(SLOW * 1000), lambda: inv.return_value(V("(b)", (True,))) or False)
    elif name in ("Eject", "PowerOff") and os.environ.get("EJECTS"):       # as a real stick: it has no power anymore, and is gone
        inv.return_value(None); GLib.timeout_add(100, lambda: unplug() and False)
    else: inv.return_value(None)
def manager(_b, _s, _p, _f, _n, _a, inv): inv.return_value(V("(a{oa{sa{sv}}})", (WORLD if there else {},)))
def plug():
    global there
    print(f"{time.monotonic():.2f} in", flush=True); there = True
    for path, faces in WORLD.items():
        for face, props in faces.items():
            xml = f'<node><interface name="{face}">' + "".join(f'<property name="{n}" type="{v.get_type_string()}" access="read"/>' for n, v in props.items()) + METHODS.get(face, "") + "</interface></node>"
            ids.append(bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], called, lambda _b, _s, p, f, n: WORLD[p][f][n], None))
        bus.emit_signal(None, P, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded", V("(oa{sa{sv}})", (path, faces)))
    return True
def unplug():
    global there
    print(f"{time.monotonic():.2f} out", flush=True); there = False
    for path, faces in reversed(WORLD.items()): bus.emit_signal(None, P, "org.freedesktop.DBus.ObjectManager", "InterfacesRemoved", V("(oas)", (path, list(faces))))
    while ids: bus.unregister_object(ids.pop())
    WORLD[f"{P}/block_devices/sdz1"][FS]["MountPoints"] = V("aay", [])
    return True
bus.register_object(P, Gio.DBusNodeInfo.new_for_xml('<node><interface name="org.freedesktop.DBus.ObjectManager"><method name="GetManagedObjects"><arg type="a{oa{sa{sv}}}" direction="out"/></method></interface></node>').interfaces[0], manager, None, None)
Gio.bus_own_name_on_connection(bus, U, Gio.BusNameOwnerFlags.NONE, lambda *a: print("ready", flush=True), None)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, plug); GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, unplug)
GLib.MainLoop().run()
