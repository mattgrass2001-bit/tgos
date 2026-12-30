#!/usr/bin/python3 -I
"""Bluetooth for a VM, which has none: org.bluez on the system's bus as BlueZ shows it, with one adapter and six devices near it. It answers what KDE's parts and the window "Add Bluetooth Device" ask, and asks as devices do:
a phone wants its code compared, a keyboard wants one typed, an old GPS wants a PIN, one controller doesn't answer, and one was paired with this PC and with another one since. Every call is printed.

With the word "more" it is a PC with two adapters instead: a controller that only the second one hears, one that was paired with another PC since and gets the vague answer that BlueZ has for a low-energy
device, and headphones that pair and are busy with a phone when they are to connect for the first time.

Root starts it in the VM, with BlueZ's own service stopped: the bus lets root alone have that name. It is a stand-in for BlueZ's words and not for its radio: nothing here says how a real device pairs.
What only the lab calls: org.tgos.Lab.Ask NAME METHOD at /lab, and the device NAME asks the desktop METHOD (RequestConfirmation, RequestPinCode, RequestAuthorization) by itself."""
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

V = GLib.Variant
ADAPTER, DEVICE, OBJECTS, HCI, STICK = "org.bluez.Adapter1", "org.bluez.Device1", "org.freedesktop.DBus.ObjectManager", "/org/bluez/hci0", "/org/bluez/hci1"
FACES = {
    "org.bluez.AgentManager1": ("", {"RegisterAgent": ("os", ""), "UnregisterAgent": ("o", ""), "RequestDefaultAgent": ("o", "")}),
    "org.bluez.ProfileManager1": ("", {}),
    ADAPTER: ("Address:s AddressType:s Name:s Alias:s Class:u Powered:b PowerState:s Discoverable:b DiscoverableTimeout:u Pairable:b PairableTimeout:u Discovering:b UUIDs:as Modalias:s",
              {"StartDiscovery": ("", ""), "StopDiscovery": ("", ""), "RemoveDevice": ("o", ""), "SetDiscoveryFilter": ("a{sv}", "")}),
    DEVICE: ("Address:s AddressType:s Name:s Alias:s Class:u Icon:s Paired:b Bonded:b Trusted:b Blocked:b LegacyPairing:b RSSI:n Connected:b UUIDs:as Adapter:o ServicesResolved:b",
             {"Connect": ("", ""), "Disconnect": ("", ""), "Pair": ("", ""), "CancelPairing": ("", "")}),
    OBJECTS: ("", {"GetManagedObjects": ("", "a{oa{sa{sv}}}")}),
    "org.tgos.Lab": ("", {"Ask": ("ss", "s")}),
}
MOVED = "Pad from before"                                        # it was paired with this PC, and with another one since
NEAR = [("Harbor Headphones", "audio-headset", 0x240404), ("Lab Keyboard", "input-keyboard", 0x000540), ("Mara's Phone", "phone", 0x5A020C), ("Old GPS", "", 0),
        ("Harbor Pad", "input-gaming", 0x508), (MOVED, "input-gaming", 0x508)]
ADAPTERS, ANSWER, BUSY = [HCI], "br-connection-key-missing", set()    # who is busy at the first try
if sys.argv[1:] == ["more"]:
    ADAPTERS, ANSWER, BUSY = [HCI, STICK], "le-connection-abort-by-local", {"Busy Headphones"}
    NEAR = [("Far Pad", "input-gaming", 0x508), (MOVED, "input-gaming", 0x508), ("Busy Headphones", "audio-headset", 0x240404)]


def as_xml(name: str) -> str:
    fields, methods = FACES[name]
    takes = lambda types, way: "".join(f'<arg type="{t}" direction="{way}"/>' for t in ([types] if types.startswith("a") else types))
    return (f'<node><interface name="{name}">' + "".join(f'<property name="{n}" type="{t}" access="readwrite"/>' for n, t in (f.split(":") for f in fields.split()))
            + "".join(f'<method name="{m}">{takes(i, "in")}{takes(o, "out")}</method>' for m, (i, o) in methods.items()) + "</interface></node>")


bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
agents: list[tuple[str, str]] = []                               # who answers for a person: the desktop first, then a window that is open
things: dict[str, dict[str, dict]] = {}                          # path -> interface -> what it says
numbers: dict[str, list[int]] = {}
waiting: dict[str, Gio.DBusMethodInvocation] = {}                # who waits for the end of a pairing
met: set[str] = set()
searches: dict[tuple[str, str], int] = {}                         # (who searches, with which adapter) -> the number of the watch that hears when it has gone


def typed(face: str, values: dict) -> dict:
    return {n: V(t, values[n]) for n, t in (f.split(":") for f in FACES[face][0].split())}


def tell(path: str, face: str, **values) -> None:
    things[path][face].update(values)
    now = {n: x for n, x in typed(face, things[path][face]).items() if n in values}
    bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", V("(sa{sv}as)", (face, now, [])))


def add(path: str, **faces: dict) -> None:
    things[path] = {{"adapter": ADAPTER, "device": DEVICE}.get(k, f"org.bluez.{k}"): x for k, x in faces.items()}
    numbers[path] = [bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(as_xml(face)).interfaces[0], called, lambda b, s, p, f, n: typed(f, things[p][f])[n], put) for face in things[path]]
    bus.emit_signal(None, "/", OBJECTS, "InterfacesAdded", V("(oa{sa{sv}})", (path, {f: typed(f, x) for f, x in things[path].items()})))


def put(_bus, _from, path, face, name, value) -> bool:
    value = value.unpack()
    print("set", name, value, flush=True)
    tell(path, face, **{name: value}, **({"PowerState": "on" if value else "off"} if name == "Powered" else {}))
    return True


def comes(n: int) -> bool:
    """The device number N is heard."""
    name, icon, kind = NEAR[n]
    before = name == MOVED and name not in met
    met.add(name)
    adapter = STICK if name == "Far Pad" else HCI
    if f"{adapter}/dev_02_00_00_00_00_{n:02X}" in things:       # two searches right after each other
        return False
    add(f"{adapter}/dev_02_00_00_00_00_{n:02X}", device=dict(Address=f"02:00:00:00:00:{n:02X}", AddressType="public", Name=name, Alias=name, Class=kind, Icon=icon, Paired=before, Bonded=before, Trusted=False,
        Blocked=False, LegacyPairing=False, RSSI=-40 - 5 * n, Connected=False, UUIDs=["0000110b-0000-1000-8000-00805f9b34fb"], Adapter=adapter, ServicesResolved=False, forgets=before))
    return False


def ask(what: str, values, then, by: str = "") -> None:
    """The window that pairs is asked, or the desktop. THEN hears whether somebody said yes."""
    who, path = next((a for a in agents if a[0] == by), agents[0])

    def answered(bus, result):
        try:
            said, good = bus.call_finish(result).unpack(), True
        except GLib.Error as wrong:
            said, good = wrong.message, False
        print(what, "yes" if good else "no", said, flush=True)
        then(good)
    bus.call(who, path, "org.bluez.Agent1", what, values, None, 0, 120000, None, answered)


def pair(path: str, reply, by: str) -> None:
    name, waiting[path] = things[path][DEVICE]["Name"], reply

    def ends(good: bool, error: str = "AuthenticationFailed") -> bool:
        if waiting.pop(path, None) and good:
            tell(path, DEVICE, Paired=True, Bonded=True)
            reply.return_value(None)
        elif not good:
            reply.return_dbus_error(f"org.bluez.Error.{error}", error)
        return False
    if name == "Lab Keyboard":                                   # somebody types a digit there every 0.9 seconds
        for n in range(7):
            GLib.timeout_add(900 * n + 1, lambda n=n: ask("DisplayPasskey", V("(ouq)", (path, 482913, n)), lambda good: None, by))
        GLib.timeout_add(7500, ends, True)
    elif name == "Mara's Phone":
        ask("RequestConfirmation", V("(ou)", (path, 731604)), ends, by)
    elif name == "Old GPS":
        ask("RequestPinCode", V("(o)", (path,)), ends, by)
    else:
        GLib.timeout_add(2500, ends, name != "Harbor Pad", "ConnectionAttemptFailed")


def ends_its_search(sender: str, path: str, why: str = "") -> None:
    if (number := searches.pop((sender, path), None)) is None:
        return
    Gio.bus_unwatch_name(number)
    if why:
        print(path.rsplit("/", 1)[-1], why, flush=True)
    if not any(place == path for _, place in searches):
        tell(path, ADAPTER, Discovering=False)


def called(_bus, sender, path, face, method, values, reply) -> None:
    what = values.unpack()
    print(path.rsplit("/", 1)[-1] or "/", method, *what, flush=True)
    if method == "GetManagedObjects":
        return reply.return_value(V("(a{oa{sa{sv}}})", ({p: {f: typed(f, x) for f, x in faces.items()} for p, faces in things.items()},)))
    if method == "Pair":
        return pair(path, reply, sender)
    if method == "Connect" and things[path][DEVICE]["forgets"]:
        return reply.return_dbus_error("org.bluez.Error.Failed", ANSWER)
    if method == "Connect" and things[path][DEVICE]["Name"] in BUSY:
        BUSY.discard(things[path][DEVICE]["Name"])
        return reply.return_dbus_error("org.bluez.Error.Failed", "br-connection-busy")
    if method in ("Connect", "Disconnect"):
        GLib.timeout_add(1500, lambda: (tell(path, face, Connected=method == "Connect", ServicesResolved=method == "Connect"), reply.return_value(None)) and False)
        return None
    if method == "Ask":
        it = next(p for p, x in things.items() if x.get(DEVICE, {}).get("Name") == what[0])
        ask(what[1], V("(ou)", (it, 205817)) if what[1] == "RequestConfirmation" else V("(o)", (it,)), lambda good: reply.return_value(V("(s)", ("yes" if good else "no",))))
        return None
    if method == "RegisterAgent":
        agents.append((sender, what[0]))
    elif method == "StartDiscovery":
        tell(path, ADAPTER, Discovering=True)
        searches[sender, path] = Gio.bus_watch_name_on_connection(bus, sender, 0, None, lambda *_: ends_its_search(sender, path, "StopDiscovery: its program has gone"))      # BlueZ does the same
        for n in range(len(NEAR)):
            if path == (STICK if NEAR[n][0] == "Far Pad" else HCI) and f"{path}/dev_02_00_00_00_00_{n:02X}" not in things:
                GLib.timeout_add(700 * (n + 1), comes, n)
    elif method == "StopDiscovery":
        ends_its_search(sender, path)
    elif method == "CancelPairing" and path in waiting:
        waiting.pop(path).return_dbus_error("org.bluez.Error.AuthenticationCanceled", "Authentication Canceled")
    elif method == "RemoveDevice":
        del things[what[0]]
        for number in numbers.pop(what[0]):
            bus.unregister_object(number)
        bus.emit_signal(None, "/", OBJECTS, "InterfacesRemoved", V("(oas)", (what[0], [DEVICE])))
        GLib.timeout_add(2000, comes, int(what[0][-2:], 16))
    reply.return_value(None)


for place, face in ("/", OBJECTS), ("/lab", "org.tgos.Lab"):
    bus.register_object(place, Gio.DBusNodeInfo.new_for_xml(as_xml(face)).interfaces[0], called, None, None)
add("/org/bluez", AgentManager1={}, ProfileManager1={})
for number, place in enumerate(ADAPTERS):
    add(place, adapter=dict(Address=f"02:00:00:00:00:{255 - number:02X}", AddressType="public", Name="tgos", Alias="tgos", Class=0x10C, Powered=True, PowerState="on", Discoverable=False, DiscoverableTimeout=0, Pairable=True, PairableTimeout=0,
                            Discovering=False, UUIDs=[], Modalias="usb:v1D6Bp0246d0555"))
Gio.bus_own_name_on_connection(bus, "org.bluez", 0, lambda *_: print("ready", flush=True), lambda *_: sys.exit("the bus gives nobody else that name"))
GLib.MainLoop().run()
