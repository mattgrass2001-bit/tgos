#!/usr/bin/python3
"""Mounting the built-in drives at the start: one that can't be mounted does not stop the others, and a drive that a hibernated Linux still uses is left alone.

usage: built-in-drives.py [ROOT]

The base's ublue-os-media-automount.py mounts every built-in ext4 and btrfs partition that has a name, at each start, as root. It ended at the first one that `systemd-mount` refuses, so with two
drives of one name the second and all after it stayed away. And it mounted the drives of a second Linux that was hibernated, whose memory still holds what it had open there.
It also left out partitions with a number above 9, and took the second disk of a system that lies on two disks for a drive of its own.
This puts its pieces into the base's own script; which file systems it mounts, and with which options, stays the base's. The build stops when the script is no longer the one that was read (AS_READ).
Whoever stops here reads the new script, looks whether the pieces still belong there, and writes its new SHA-256 into AS_READ.
"""
import hashlib
import sys
from pathlib import Path

SCRIPT = "usr/libexec/ublue-os-media-automount.py"
AS_READ = "9763ba22b7322052caf9bb6e9c3129210a03bce34d806e61798aa0d82cd37bf9"         # Bazzite 45.20261221
SERVICE = "usr/lib/systemd/system/ublue-os-media-automount.service"                   # what starts it, and after what
SERVICE_AS_READ = "303d758d44172ff3ea944c0048fdf73104c314430fdf1105ed9e3b19c0020efd"

NEW_FUNCTIONS = '''
# From here to main(): TGOS (image/build/built-in-drives.py)
PLACES = "/var/lib/tgos/drive-places.json"
CARDS_RULE_OFF = "/etc/udev/rules.d/99-framework-steam-automount.rules"        # `ujust disable-framework-automount` puts a link there


def may_be_in_use(block_dev: dict) -> bool:
    """Whether a Linux that sleeps may still have this file system open. An ext4 says so itself, from the mount to the clean end: with a journal it "needs recovery", without one it is not "clean". A btrfs has no such mark."""
    if block_dev["fstype"] != "ext4":
        return True
    try:
        with open(block_dev["name"], "rb") as f:
            f.seek(1024)
            superblock = f.read(1024)
        return not superblock[0x3A] & 1 or bool(superblock[0x60] & 4)
    except (OSError, IndexError):
        return True


def with_places(blockdevices: list, taken: dict) -> list:
    """Each drive with the name of its folder in /run/media/system, or with None for the one that systemd-mount gives it. The first drive with a name gets that one, as before. Another drive with the
    same name gets a folder with a part of its UUID. PLACES keeps who has which: the kernel can find the drives in another order at the next start. A USB disk that lsblk calls built-in comes last and is
    not kept, so that it never takes a built-in drive's folder. TAKEN: the folders that are in use, each with the UUID of what is mounted there."""
    try:
        with open(PLACES) as f:
            known = dict(json.load(f))
    except (OSError, ValueError, TypeError):
        known = {}
    now, found = {}, []
    usb = {x["name"] for x in blockdevices if "usb" in (x["subsystems"] or "").split(":")}
    for dev in sorted(blockdevices, key=lambda x: (x["name"] in usb, x["uuid"] not in known)):
        if dev["fstype"] == "btrfs" and dev["uuid"] in taken.values():
            print(f"Skipping {dev['name']}: its btrfs file system has a folder already, from another disk")
            continue
        if dev["name"] in usb and dev["label"] == "steamgames" and not os.path.lexists(CARDS_RULE_OFF):
            print(f"Skipping {dev['name']}: a USB disk with this name opens after the login, where Steam's list has it")
            continue
        name = "_".join(dev["label"].split()) if dev["label"] else dev["partlabel"]
        plain = name if "/" not in (dev["label"] or "") and name not in (".", "..") else None      # systemd-mount finds no folder for such a name. In a partition's name udev writes the slash in another way
        own = re.sub(r"[^\\w.+-]", "_", name)[:50] + "-" + str(dev["uuid"])[:8]
        place = next((x for x in (known.get(dev["uuid"]), plain, own) if x and x in (plain, own) and x not in taken), None)
        if place is None:
            print(f"Skipping {dev['name']}: another drive has its name and its UUID")
            continue
        taken[place] = dev["uuid"]
        if dev["name"] not in usb:
            now.setdefault(dev["uuid"], place)
        found.append((dev, place if place != plain else None))
    if known | now != known and os.getenv("DRY_RUN") != "1":
        try:
            os.makedirs(os.path.dirname(PLACES), exist_ok=True)
            with open(PLACES + ".new", "w") as f:
                json.dump(known | now, f)
            os.replace(PLACES + ".new", PLACES)
        except OSError as e:
            print(f"{PLACES} was not written: {e}")
    return found


def main() -> None:
'''

PIECES = [                                                                     # (what stands there, how often, what comes in its place)
    ("import os\nimport subprocess\n", "import os\nimport re\nimport subprocess\nimport sys\n"),
    ("\ndef main() -> None:\n", NEW_FUNCTIONS),
    ('''            "--json",
        ],
        text=True,
''', '''            "--json",
        ],
        encoding="utf-8",
        errors="replace",  # TGOS: a FAT disk from a German Windows can have a name that is no UTF-8, and lsblk gives it out as it is
'''),
    ("LABEL,PARTLABEL,PARTUUID", "LABEL,PARTLABEL,PARTUUID,UUID,SUBSYSTEMS"),
    ("                fnmatch.fnmatch(block_dev[\"name\"].split(\"/\")[-1], pat)\n", "                re.fullmatch(pat, block_dev[\"name\"].split(\"/\")[-1])\n"),
    ('["sd[a-z][0-9]", "nvme[0-9]n[0-9]p[0-9]"]', '["sd[a-z]+[0-9]+", "nvme[0-9]+n[0-9]+p[0-9]+"]'),                 # partition 10 and higher, and the 27th disk, too (GL-64)
    ("    # Filter out anything that isnt a partition\n", '''    # TGOS: the swaps that hold a hibernated Linux, on any disk (lsblk says of built-in eMMC storage too that it can be unplugged), and the folders that are in use already
    asleep = [x["name"] for x in blockdevices if x["fstype"] == "swsuspend"]
    taken = {os.path.basename(m): x["uuid"] for x in blockdevices for m in x["mountpoints"] if m and os.path.dirname(m) == "/run/media/system"}
    # The btrfs of the running system. On a system over two disks the second one looks like a drive that nobody uses
    system = {x["uuid"] for x in blockdevices if x["fstype"] == "btrfs" and {"/", "/sysroot", "/var", "/var/home"} & set(x["mountpoints"])}

    # Filter out anything that isnt a partition
'''),
    ('''            print(f"Skipping {block_dev['name']}: no label or partlabel")
            return False
''', '''            print(f"Skipping {block_dev['name']}: no label or partlabel")
            return False

        if block_dev["uuid"] in system:
            print(f"Skipping {block_dev['name']}: it belongs to the file system of the running system")
            return False

        if asleep and may_be_in_use(block_dev):
            print(f"Skipping {block_dev['name']}: another Linux on this PC is hibernated ({', '.join(asleep)}) and may still use it. Start that Linux and shut it down.")
            return False
'''),
    ("    for dev in blockdevices:\n        _cmd = [", "    failed = False\n    for dev, place in with_places(blockdevices, taken):\n        _cmd = ["),
    ('''            dev["name"],
        ]
        subprocess.check_call(_cmd) if os.getenv("DRY_RUN") != "1" else print(
            "DRY_RUN", _cmd
        )
''', '''            dev["name"],
        ] + ([f"/run/media/system/{place}"] if place else [])
        if os.getenv("DRY_RUN") == "1":
            print("DRY_RUN", _cmd)
        elif subprocess.call(_cmd) != 0:
            print(f"{dev['name']} was not mounted. The other drives go on.")
            failed = True
    if failed:
        sys.exit(1)
'''),
]


def main(root: Path) -> str | None:
    """None, or why the build has to stop."""
    script = root / SCRIPT
    if not script.is_file():
        return f"/{SCRIPT} is not there: read how the base mounts the built-in drives now"
    if hashlib.sha256(script.read_bytes()).hexdigest() != AS_READ:
        return f"/{SCRIPT} has changed: read it again, and where TGOS's pieces belong in it"
    service = root / SERVICE
    if not service.is_file() or hashlib.sha256(service.read_bytes()).hexdigest() != SERVICE_AS_READ:
        return f"/{SERVICE} has changed or is gone: read when the base starts its script now"
    text = script.read_text()
    for old, new in PIECES:
        if text.count(old) != 1:
            return f"/{SCRIPT} has no single place for: {old.strip()}"
        text = text.replace(old, new)
    compile(text, SCRIPT, "exec")
    script.write_text(text)
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("each built-in drive is mounted for itself, and none that a hibernated Linux may use")
