#!/usr/bin/python3
"""Damaged cards, a card with a system on it and a built-in disk with games, in the small VM of ../../windows-on-a-built-in-disk/vm/run.py (E-875).

    sudo python3 -I run.py UNPACKED-BASE published | TREE exfat | vfat

There are two runs, one with the cards with exFAT and ext4 and the disk, one with those with FAT: without KVM, two of twelve cards at once were not mounted, with the base alone too.
The other arguments, the VM and what stands in for a login are those of that program. Only what is plugged in, and the program inside the VM (guest.sh beside this file), are others.
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("small_vm", HERE.parents[1] / "windows-on-a-built-in-disk/vm/run.py")
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)
from damaged_cards import card          # noqa: E402  (small_vm has added lab/ to the path)


def disks(work: Path) -> dict[str, tuple[str, Path]]:
    p = work / "parts"
    p.mkdir()
    cards = [("exfat", "PULLED", "orphan"), ("exfat", "SHORT", "short"), ("exfat", "ENTRY", "entry"), ("exfat", "GROWING", "growing"), ("exfat", "START", "start"),
             ("vfat", "PULLED", "orphan"), ("vfat", "SHORT", "short"), ("vfat", "REPAIR", "entry"), ("vfat", "GROWING", "growing"), ("vfat", "START", "start"), ("vfat", "TABLE", "table")]
    out = {}
    for kind, name, fault in (c for c in cards if c[0] == sys.argv[3]):
        file = f"{kind}-{name.lower()}"
        card(p / file, kind, ("X-" if kind == "exfat" else "F-") + name, fault)
        out[file] = ("mmc", p / file)
    for name, label, folders in (("another-system", "rootfs", ("etc", "usr", "bin", "home")), ("empty", "EMPTY", ()), ("sata", "steamgames", ("steamapps",))) if sys.argv[3] == "exfat" else ():
        (top := p / f"{name}.d").mkdir()
        for folder in folders:
            (top / folder).mkdir()
        if name == "sata":
            (top / "steamapps").chmod(0o777)
        vm.sh("mkfs.ext4", "-q", "-L", label, "-d", top, p / name, "60M")
        out[name] = ("ide-hd" if name == "sata" else "mmc", p / name)
    for name, (kind, part) in out.items():
        vm.disk(work / name, part, mib=64)
        out[name] = (kind, work / name)
    return out


vm.HERE, vm.disks = HERE, disks
sys.exit(vm.main())
