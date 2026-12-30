#!/usr/bin/python3 -I
"""Made-up drives for a desktop session without a VM: org.freedesktop.UDisks2 on the bus $DBUS_SYSTEM_BUS_ADDRESS, as the real one shows it, with the drives of a PC as people have it.
It answers what KDE and tgos-drives ask. Mounting only notes it down: the folders are there before the session starts (drives.pre). Every call that would change a drive is printed.
As the real one (2.12) it erases nothing that is mounted, wants an administrator for "tear-down", and takes a drive out of the list of mounted ones before everything is written.

usage: udisks.py [NAME...]      the drives that are there from the start, of DRIVES below (default: the two that are built into an ordinary PC)
What only a test calls: org.tgos.Lab.Do WORD NAME at /lab: plug NAME, pull NAME, unlock NAME (an encrypted partition, and it is mounted), lock NAME, fail METHOD:TEXT (the next call of it ends with that error), or
slow METHOD:SECONDS (the next one takes that long)."""
import contextlib
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

V = GLib.Variant
TOP, NAME = "/org/freedesktop/UDisks2", "org.freedesktop.UDisks2"
OBJECTS = "org.freedesktop.DBus.ObjectManager"
GB, MB = 10**9, 2**20
EFI, DATA, LINUX = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", "0fc63daf-8483-4772-8e79-3d69d8477de4"
# name: (bus, size, turns, [(part, size, file system, label, UUID, partition type, mounted at, hidden)])
DRIVES = {
    "nvme0n1": ("", 2000398934016, 0, [(1, 100 * MB, "vfat", "", "E", EFI, "/boot/efi", True), (2, 16 * MB, "", "", "", "e3c9e316-0b5c-4db8-817d-f92df00215ae", "", True),
                                       (5, 2048 * MB, "ext4", "", "B", LINUX, "/boot", None), (6, 1990 * GB, "btrfs", "tgos_fedora", "R", LINUX, "/etc", None)]),
    "sda": ("", 1000204886016, 7200, [(1, 128 * MB, "", "", "", "e3c9e316-0b5c-4db8-817d-f92df00215ae", "", True), (2, 1000 * GB, "ntfs", "Archive", "T", DATA, "/run/media/player/Archive", None)]),
    "sdb": ("usb", 31042043904, 0, [(1, 1024 * MB, "vfat", "GPARTED", "G", EFI, "", True)]),
    "sdc": ("usb", 31042043904, 0, [(1, 31041000000, "exfat", "", "X", DATA, "", None)]),
    "sdd": ("usb", 61530439680, 0, []),                                                                                         # nothing on it that opens
    "mmcblk0": ("sdio", 127865454592, 0, [(1, 127864000000, "ext4", "steamgames", "S", LINUX, "", None)]),
    "sde": ("usb", 4000787030016, 5400, [(1, 4000786000000, "ntfs", "My Passport", "P", DATA, "", None)]),
    "sdf": ("usb", 31042043904, 0, [(1, 31041000000, "crypto_LUKS", "", "L", LINUX, "", None)]),
    "sdg": ("", 500107862016, 0, [(1, 100 * MB, "vfat", "", "EG", EFI, "", True), (2, 16 * MB, "", "", "", "e3c9e316-0b5c-4db8-817d-f92df00215ae", "", True), (3, 499 * GB, "ntfs", "", "WG", DATA, "", None)]),
    "sdh": ("", 500107862016, 0, [(1, 100 * MB, "vfat", "", "EH", EFI, "", True), (2, 16 * MB, "", "", "", "e3c9e316-0b5c-4db8-817d-f92df00215ae", "", True), (3, 499 * GB, "ntfs", "", "WH", DATA, "", None)]),
    "nvme1n1": ("", 2000398934016, 0, [(1, 2000 * GB, "btrfs", "tgos_fedora", "R", LINUX, "", None)]),                           # the other half of nvme0n1p6
    "sdi": ("", 1000204886016, 7200, [(1, 1000 * GB, "ext4", "", "N", LINUX, "/var/home/anna/Games", None)]),                    # in a folder that only another account may look into
    "md126": ("", 4000 * GB, 0, [(1, 3999 * GB, "ext4", "", "M", LINUX, "", None)]),
}
MODELS = {"sdg": ("", "Samsung SSD 870 EVO 500GB"), "sdh": ("", "CT500MX500SSD1")}
INSIDE = {"sdf1": ("dm_2d0", "ext4", "Backup", "I")}                 # what is in an encrypted partition: /dev/dm-0, as udisks writes it in a path
AT = {"T": "/run/media/player/Archive", "G": "/run/media/player/GPARTED", "X": "/run/media/player/X", "S": "/run/media/player/steamgames", "P": "/run/media/player/My Passport", "I": "/run/media/player/Backup"}
FIELDS = {
    "Block": "Device:ay PreferredDevice:ay Symlinks:aay DeviceNumber:t Id:s Size:t ReadOnly:b Drive:o MDRaid:o MDRaidMember:o IdUsage:s IdType:s IdVersion:s IdLabel:s IdUUID:s Configuration:a(sa{sv}) "
             "CryptoBackingDevice:o HintPartitionable:b HintSystem:b HintIgnore:b HintAuto:b HintName:s HintIconName:s HintSymbolicIconName:s UserspaceMountOptions:as",
    "Partition": "Number:u Type:s Flags:t Offset:t Size:t Name:s UUID:s Table:o IsContainer:b IsContained:b", "PartitionTable": "Type:s Partitions:ao", "Filesystem": "MountPoints:aay Size:t",
    "Encrypted": "HintEncryptionType:s MetadataSize:t CleartextDevice:o",
    "Drive": "Vendor:s Model:s Revision:s Serial:s WWN:s Id:s Media:s MediaCompatibility:as MediaRemovable:b MediaAvailable:b MediaChangeDetected:b Size:t TimeDetected:t TimeMediaDetected:t Optical:b "
             "OpticalBlank:b RotationRate:i ConnectionBus:s Seat:s Removable:b Ejectable:b SortKey:s CanPowerOff:b SiblingId:s",
    "Manager": "Version:s SupportedFilesystems:as", "Job": "Operation:s Objects:ao Progress:d ProgressValid:b Cancelable:b",
}
METHODS = {"Block": {"Format": ("sa{sv}", ""), "Rescan": ("a{sv}", "")}, "Filesystem": {"Mount": ("a{sv}", "s"), "Unmount": ("a{sv}", "")}, "Encrypted": {"Unlock": ("sa{sv}", "o"), "Lock": ("a{sv}", "")}, "Drive": {"Eject": ("a{sv}", ""), "PowerOff": ("a{sv}", "")},
           "PartitionTable": {"CreatePartitionAndFormat": ("ttssa{sv}sa{sv}", "o")}, "Manager": {"CanCheck": ("s", "(bs)"), "CanFormat": ("s", "(bs)"), "CanRepair": ("s", "(bs)")}}


def single(types: str) -> list[str]:
    out = []
    while types:
        out.append(next(types[:n] for n in range(1, len(types) + 1) if GLib.VariantType.string_is_valid(types[:n])))
        types = types[len(out[-1]):]
    return out


def as_xml(face: str, fields: str = "", methods: dict | None = None) -> str:
    args = "".join(f'<method name="{m}">' + "".join(f'<arg type="{t}" direction="in"/>' for t in single(i)) + "".join(f'<arg type="{t}" direction="out"/>' for t in single(o)) + "</method>"
                   for m, (i, o) in (methods or {}).items())
    return f'<node><interface name="{face}">' + "".join(f'<property name="{n}" type="{t}" access="read"/>' for n, t in (f.split(":", 1) for f in fields.split())) + args + "</interface></node>"


bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
things: dict[str, dict[str, dict]] = {}
numbers: dict[str, list[int]] = {}
fails: dict[str, str] = {}
slow: dict[str, str] = {}
turns = [100]


def raw(text: str) -> bytes:
    return text.encode() + b"\0"


def typed(face: str, values: dict) -> dict:
    return {n: V(t, values[n]) for n, t in (f.split(":", 1) for f in FIELDS[face].split())}


def value_of(_bus, _sender, path, face, field):
    face = face.rsplit(".", 1)[1]
    return typed(face, things[path][face])[field]


def add(path: str, **faces: dict) -> None:
    things[path] = faces
    numbers[path] = [bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(as_xml(f"{NAME}.{face}", FIELDS[face], METHODS.get(face))).interfaces[0], called, value_of, None) for face in faces]
    bus.emit_signal(None, TOP, OBJECTS, "InterfacesAdded", V("(oa{sa{sv}})", (path, {f"{NAME}.{f}": typed(f, x) for f, x in faces.items()})))


def remove(path: str) -> None:
    faces = [f"{NAME}.{f}" for f in things.pop(path)]
    for number in numbers.pop(path):
        bus.unregister_object(number)
    bus.emit_signal(None, TOP, OBJECTS, "InterfacesRemoved", V("(oas)", (path, faces)))


def tell(path: str, face: str, **values) -> None:
    things[path][face].update(values)
    now = {n: x for n, x in typed(face, things[path][face]).items() if n in values}
    bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", V("(sa{sv}as)", (f"{NAME}.{face}", now, [])))


def number_of(name: str) -> int:
    if name.startswith("dm-"):
        return (253 << 8) + int(name[3:])
    disk = next(d for d in DRIVES if name.startswith(d))
    return (8 << 8) + 16 * list(DRIVES).index(disk) + int(name[len(disk):].lstrip("p") or 0)


def notes(name: str) -> dict:
    """What tgos-drive-names said of it, from the made-up notes of udev."""
    try:
        with open(f"/run/udev/data/b{number_of(name) >> 8}:{number_of(name) & 255}") as f:
            return dict(line[2:].rstrip("\n").split("=", 1) for line in f if line.startswith("E:"))
    except OSError:
        return {}


def block(name: str, drive: str, size: int, fs: str = "", label: str = "", uuid: str = "", hidden: bool | None = None, internal: bool = False) -> dict:
    said = notes(name)
    ignore = said["UDISKS_IGNORE"] == "1" if "UDISKS_IGNORE" in said else bool(hidden)
    return {"Device": raw(f"/dev/{name}"), "PreferredDevice": raw(f"/dev/{name}"), "Symlinks": [], "DeviceNumber": number_of(name), "Id": f"by-uuid-{uuid}" if uuid else "", "Size": size, "ReadOnly": False,
            "Drive": f"{TOP}/drives/{drive}", "MDRaid": "/", "MDRaidMember": "/", "IdUsage": "crypto" if fs.startswith("crypto") else "filesystem" if fs else "", "IdType": fs, "IdVersion": "", "IdLabel": label, "IdUUID": uuid, "Configuration": [],
            "CryptoBackingDevice": "/", "HintPartitionable": True, "HintSystem": internal, "HintIgnore": ignore, "HintAuto": not internal, "HintName": said.get("UDISKS_NAME", ""), "HintIconName": "",
            "HintSymbolicIconName": "", "UserspaceMountOptions": []}


def plug(name: str) -> None:
    how, size, spins, parts = DRIVES[name]
    turns[0] += 1                                                    # the kernel's count of what was plugged in
    with contextlib.suppress(OSError):
        Path(f"/tmp/fakesys/class/block/{name}/diskseq").write_text(f"{turns[0]}\n")
    out = bool(how)
    add(f"{TOP}/drives/{name}", Drive={
        "Vendor": MODELS.get(name, ("Lab",))[0], "Model": MODELS.get(name, ("", f"Drive {name}"))[1], "Revision": "1", "Serial": "", "WWN": "", "Id": f"Lab-{name}", "Media": "flash_sd" if how == "sdio" else "", "MediaCompatibility": [], "MediaRemovable": out and not spins,
        "MediaAvailable": True, "MediaChangeDetected": True, "Size": size, "TimeDetected": 0, "TimeMediaDetected": 0, "Optical": False, "OpticalBlank": False, "RotationRate": spins, "ConnectionBus": how,
        "Seat": "seat0", "Removable": out, "Ejectable": out and not spins, "SortKey": name, "CanPowerOff": how == "usb", "SiblingId": ""})
    names = [(name + ("p" if name[-1].isdigit() else "") + str(p[0]), p) for p in parts]
    table = {"PartitionTable": {"Type": "gpt", "Partitions": [f"{TOP}/block_devices/{n}" for n, _ in names]}} if parts else {}
    add(f"{TOP}/block_devices/{name}", Block=block(name, name, size, internal=not out), **table)
    for n, part in names:
        partition(n, name, part, not out)


def partition(n: str, disk: str, part: tuple, internal: bool) -> None:
    number, length, fs, label, uuid, kind, at, hidden = part
    faces = {"Block": block(n, disk, length, fs, label, uuid, hidden, internal),
             "Partition": {"Number": number, "Type": kind, "Flags": 0, "Offset": MB, "Size": length, "Name": "", "UUID": f"u{n}", "Table": f"{TOP}/block_devices/{disk}", "IsContainer": False, "IsContained": False}}
    if fs.startswith("crypto"):
        faces["Encrypted"] = {"HintEncryptionType": "luks2", "MetadataSize": 16 * MB, "CleartextDevice": "/"}
    elif fs:
        faces["Filesystem"] = {"MountPoints": [raw(at)] if at else [], "Size": length}
    add(f"{TOP}/block_devices/{n}", **faces)


def unlock(name: str) -> str:
    inside, fs, label, uuid = INSIDE[name]
    path, outside = f"{TOP}/block_devices/{inside}", f"{TOP}/block_devices/{name}"
    add(path, Block=block(inside.replace("_2d", "-"), "", things[outside]["Block"]["Size"] - 16 * MB, fs, label, uuid, True) | {"Drive": "/", "CryptoBackingDevice": outside}, Filesystem={"MountPoints": [], "Size": 0})
    tell(outside, "Encrypted", CleartextDevice=path)
    return path


def lock(name: str) -> None:
    tell(f"{TOP}/block_devices/{name}", "Encrypted", CleartextDevice="/")
    remove(f"{TOP}/block_devices/{INSIDE[name][0]}")


def pull(name: str) -> None:
    for part in [x for x in INSIDE if x.startswith(name) and f"{TOP}/block_devices/{INSIDE[x][0]}" in things]:
        lock(part)
    for path in [p for p in things if p.rsplit("/", 1)[1].startswith(name)]:
        remove(path)


def called(_bus, _sender, path, face, method, args, call) -> None:
    given, name = args.unpack(), path.rsplit("/", 1)[1]
    if method not in ("GetManagedObjects", "CanCheck", "CanRepair", "CanFormat"):
        print(method, name, *given, flush=True)
    if method not in slow:
        answered(path, face, method, given, call)
        return
    job = f"{TOP}/jobs/{method}{name}"
    add(job, Job={"Operation": {"Unmount": "filesystem-unmount", "Mount": "filesystem-mount", "Format": "format-erase"}.get(method, method.lower()), "Objects": [path], "Progress": 0.0, "ProgressValid": False,
                  "Cancelable": True})
    if method == "Unmount":                                          # the kernel's list has it no more, and it still writes
        tell(path, "Filesystem", MountPoints=[])
    GLib.timeout_add(int(float(slow.pop(method)) * 1000), lambda: (remove(job), answered(path, face, method, given, call)) and False)


def answered(path, face, method, given, call) -> None:
    face, name, block_ = face.rsplit(".", 1)[1], path.rsplit("/", 1)[1], things.get(path, {}).get("Block", {})
    if method in fails:
        text = fails.pop(method)
        call.return_dbus_error(f"{NAME}.Error." + ("DeviceBusy" if "busy" in text else "Failed"), text)
        return
    answer = None
    if method == "GetManagedObjects":
        answer = V("(a{oa{sa{sv}}})", ({p: {f"{NAME}.{f}": typed(f, x) for f, x in faces.items()} for p, faces in things.items()},))
    elif method.startswith("Can"):
        answer = V("((bs))", ((True, ""),))
    elif method == "Do":
        {"plug": plug, "pull": pull, "lock": lock, "unlock": lambda x: tell(unlock(x), "Filesystem", MountPoints=[raw(AT[INSIDE[x][3]])]), "fail": lambda x: fails.update([x.split(":", 1)]), "slow": lambda x: slow.update([x.split(":", 1)])}[given[0]](given[1])
    elif method == "Mount":
        at = AT[block_["IdUUID"].rstrip("0123456789")]
        tell(path, face, MountPoints=[raw(at)])
        answer = V("(s)", (at,))
    elif method == "Unmount":
        tell(path, face, MountPoints=[])
    elif method == "Unlock":
        if given[0] != "right":                                      # the words of the real one
            call.return_dbus_error(f"{NAME}.Error.Failed", f"Error unlocking /dev/{name}: Failed to activate device: Incorrect passphrase.")
            return
        answer = V("(o)", (unlock(name),))
    elif method == "Lock":
        lock(name)
    elif method in ("Eject", "PowerOff"):
        GLib.idle_add(lambda: pull(name) and False)
    elif method == "Format" and given[1].get("tear-down"):
        call.return_dbus_error(f"{NAME}.Error.NotAuthorizedCanObtain", "Not authorized to perform operation")
        return
    elif method == "Format" and any(things[p].get("Filesystem", {}).get("MountPoints") for p in things if p.startswith(path)):
        call.return_dbus_error(f"{NAME}.Error.Failed", f"Error wiping device: Failed to open the device '/dev/{name}': Device or resource busy")
        return
    elif method == "Format":
        for part in [p for p in things if p.startswith(path) and p != path]:
            remove(part)
        old = {f: x for f, x in things[path].items() if f != "PartitionTable"}
        remove(path)
        add(path, **old, PartitionTable={"Type": given[0], "Partitions": []})
    elif method == "CreatePartitionAndFormat":
        n, uuid = name + ("p1" if name[-1].isdigit() else "1"), f"X{len(done)}"
        done.append(n)
        said = subprocess.run(["bash", "/usr/libexec/tgos/tgos-drive-names", n], capture_output=True, text=True, check=True, env={
            "PATH": "/usr/bin", "SYS": "/tmp/fakesys", "ETC": "/tmp/fakeetc", "ID_FS_USAGE": "filesystem", "ID_FS_TYPE": given[5], "ID_FS_UUID": uuid, "ID_PART_ENTRY_TYPE": "0x7"}).stdout
        with open(f"/run/udev/data/b{number_of(n) >> 8}:{number_of(n) & 255}", "w") as f:
            f.write("".join(f"E:{line}\n" for line in said.splitlines()))
        DRIVES[name][3][:] = [(1, block_["Size"] - MB, given[5], given[6].get("label", ""), uuid, "0x07", "", None)]
        partition(n, name, DRIVES[name][3][0], False)
        answer = V("(o)", (f"{TOP}/block_devices/{n}",))
    call.return_value(answer)


done: list[str] = []
add(f"{TOP}/Manager", Manager={"Version": "2.11.0", "SupportedFilesystems": ["exfat", "vfat", "ext4", "ntfs"]})
for drive_name in sys.argv[1:] or ["nvme0n1", "sda"]:
    plug(drive_name)
bus.register_object(TOP, Gio.DBusNodeInfo.new_for_xml(as_xml(OBJECTS, methods={"GetManagedObjects": ("", "a{oa{sa{sv}}}")})).interfaces[0], called, None, None)
bus.register_object("/lab", Gio.DBusNodeInfo.new_for_xml(as_xml("org.tgos.Lab", methods={"Do": ("ss", "")})).interfaces[0], called, None, None)
Gio.bus_own_name_on_connection(bus, NAME, 0, None, None)
print("ready", flush=True)
GLib.MainLoop().run()
