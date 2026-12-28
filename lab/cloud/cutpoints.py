#!/usr/bin/env python3
"""Every moment at which the power can go while an update is written: what is on /boot then, for GRUB and for Linux (cases 1.1 and 1.7).

  cutpoints.py BASE.raw LOG [--first-sector N --sectors N] [--out FILE]

BASE is the disk before, as a raw file; LOG holds every write that the VM sent to its disk since then, in order, with the flushes, as
QEMU's blklogwrites driver writes it (the format of Linux's dm-log-writes; lab/vm-start.sh with LAB_DISK_LOG=FILE).

A disk keeps what it was sent before the last flush. Of the writes after it, any may be lost. For each write to the /boot partition (the
second one, or --first-sector and --sectors) three disks are looked at:
  whole      all writes up to here are on the disk
  lost       as `whole`, but one write of this flush's group is missing (each one in turn)
  alone      only this one write of its group arrived
and each disk in two ways, because they differ: GRUB reads ext4 without its journal (mount -o ro,noload), Linux replays it.

GRUB's view must hold at least one entry whose kernel and initramfs are whole, in the menu that /boot/loader leads to, and a readable
environment. Otherwise a power loss at that moment leaves a PC that does not start.
"""
import argparse
import collections
import hashlib
import json
import mmap
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MAGIC, FLUSH, FUA, DISCARD, MARK = 0x6A736677736872, 1, 2, 4, 8
ENV_START = b"# GRUB Environment Block\n"


def read_log(path: Path):
    """(sector, sectors, flags, offset of the data in the file) in the order of the writes; sectors of 512 bytes."""
    with path.open("rb") as f:
        magic, version, entries, sectorsize = struct.unpack("<QQQI", f.read(28))
        if magic != MAGIC or version != 1:
            raise SystemExit(f"{path} is no log of writes")
        at, scale = sectorsize, sectorsize // 512
        for _ in range(entries):
            f.seek(at)
            sector, count, flags, length = struct.unpack("<QQQQ", f.read(32))
            at += sectorsize
            data = at
            if flags & MARK:
                at += (length + sectorsize - 1) // sectorsize * sectorsize
            elif not flags & DISCARD:
                at += count * sectorsize
            yield sector * scale, count * scale, flags, data


def sh(*cmd, check=True):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, check=check)


class Look:
    """One disk state in, what a start finds out."""

    def __init__(self, work: Path):
        self.work, self.known = work, {}
        self.mnt = work / "mnt"
        self.mnt.mkdir()

    def sum(self, p: Path) -> str:
        try:
            with p.open("rb") as f:
                return hashlib.file_digest(f, "sha256").hexdigest()[:12]
        except FileNotFoundError:
            return "MISSING"
        except OSError as exc:
            return f"UNREADABLE({exc.errno})"

    def seen(self) -> dict:
        b, out = self.mnt, {}
        try:
            out["loader"] = os.readlink(b / "loader")
        except OSError as exc:
            out["loader"] = f"none ({exc.strerror})"
        entries = {}
        try:
            names = sorted(os.listdir(b / "loader/entries"), reverse=True)
        except OSError as exc:
            names = []
            out["entries_error"] = exc.strerror
        for n in names:
            try:
                text = (b / "loader/entries" / n).read_text(errors="replace")
            except OSError as exc:
                entries[n] = {"error": exc.strerror}
                continue
            kv = dict(re.findall(r"^(\w+)\s+(.*)$", text, re.M))
            args = kv.get("options", "")
            entries[n] = {"title": kv.get("title", ""), "ostree": (re.search(r"ostree=(\S+)", args) or [None, "none"])[1],
                          "linux": self.sum(b / kv.get("linux", "?").lstrip("/")), "initrd": self.sum(b / kv.get("initrd", "?").lstrip("/")),
                          "whole": text.endswith("\n") and "options" in kv, "text": hashlib.sha256(text.encode()).hexdigest()[:8]}
        out["entries"] = entries
        try:
            env = (b / "grub2/grubenv").read_bytes()
            ok = env.startswith(ENV_START) and len(env) == 1024
            out["env"] = dict(l.split("=", 1) for l in env.decode(errors="replace").splitlines() if "=" in l and not l.startswith("#")) if ok else "DAMAGED"
        except OSError as exc:
            out["env"] = f"none ({exc.strerror})"
        try:
            out["cfg"] = hashlib.sha256((b / "grub2/grub.cfg").read_bytes()).hexdigest()[:8]
        except OSError as exc:
            out["cfg"] = f"none ({exc.strerror})"
        return out

    def at(self, image: Path, journal: bool) -> dict:
        """image: the /boot partition. With the journal it is changed, so that look comes last."""
        opts = "loop" if journal else "loop,ro,noload"
        p = sh("mount", "-t", "ext4", "-o", opts, image, self.mnt, check=False)
        if p.returncode:
            return {"mount": p.stderr.strip()[-150:]}
        try:
            return self.seen()
        finally:
            sh("umount", self.mnt)


def verdict(view: dict, good: set) -> str:
    """'' or why GRUB cannot start anything from it. good: (kernel, initramfs) pairs that are whole."""
    if "mount" in view:
        return f"/boot cannot be read: {view['mount']}"
    if not view["entries"]:
        return f"no entry in the boot menu (loader -> {view['loader']}, {view.get('entries_error', 'empty')})"
    if view["cfg"].startswith("none"):
        return "no grub.cfg"
    if view["env"] == "DAMAGED" or isinstance(view["env"], str):
        return f"GRUB's environment: {view['env']}"
    broken = [n for n, e in view["entries"].items() if (e.get("linux"), e.get("initrd")) not in good or not e.get("whole")]
    if len(broken) == len(view["entries"]):
        return f"no entry can start: {broken}"
    first = next(iter(view["entries"]))
    return f"the first entry {first} cannot start: {view['entries'][first]}" if first in broken else ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", type=Path)
    ap.add_argument("log", type=Path)
    ap.add_argument("--first-sector", type=int)
    ap.add_argument("--sectors", type=int)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--only-whole", action="store_true", help="leave out the disks with one write missing or alone")
    a = ap.parse_args()
    if a.first_sector is None:
        info = sh("sgdisk", "-i2", a.base).stdout
        a.first_sector = int(re.search(r"First sector: (\d+)", info)[1])
        a.sectors = int(re.search(r"Last sector: (\d+)", info)[1]) - a.first_sector + 1
    lo, hi = a.first_sector, a.first_sector + a.sectors
    work = Path(tempfile.mkdtemp(prefix="cut-", dir="/dev/shm"))
    data = mmap.mmap(a.log.open("rb").fileno(), 0, prot=mmap.PROT_READ)

    # the groups between two flushes, with only the writes that touch /boot
    groups, group, total = [], [], 0
    for sector, count, flags, at in read_log(a.log):
        total += 1
        if flags & MARK:
            continue
        if flags & FLUSH:                                  # everything before it is on the disk
            if group:
                groups.append(group)
            group = []
        if count and sector < hi and sector + count > lo:
            group.append((total, sector, count, flags, at))
    if group:
        groups.append(group)
    writes = [w for g in groups for w in g]
    print(f"{total} entries in the log, {len(writes)} of them to /boot, in {len(groups)} groups between flushes; "
          f"{sum(c for _, _, c, f, _ in writes if not f & DISCARD) >> 11} MiB")

    disk = work / "boot.img"
    sh("dd", f"if={a.base}", f"of={disk}", "bs=1M", f"skip={lo * 512}", f"count={(hi - lo) * 512}", "iflag=skip_bytes,count_bytes", "conv=sparse")
    look = Look(work)

    def put(f, w):
        _, sector, count, flags, at = w
        s, e = max(sector, lo), min(sector + count, hi)
        f.seek((s - lo) * 512)
        f.write(bytes((e - s) * 512) if flags & DISCARD else data[at + (s - sector) * 512:at + (e - sector) * 512])

    def views(path: Path) -> tuple[dict, dict]:
        grub = look.at(path, False)
        copy = work / "copy.img"
        sh("cp", "--sparse=always", path, copy)
        return grub, look.at(copy, True)

    # what a whole kernel and initramfs look like: before the first write and after the last one
    first = views(disk)
    end = work / "end.img"
    sh("cp", "--sparse=always", disk, end)
    with end.open("r+b") as f:
        for w in writes:
            put(f, w)
    last = views(end)
    end.unlink()
    good = {(e["linux"], e["initrd"]) for v in (*first, *last) for e in v.get("entries", {}).values()}
    good = {g for g in good if not any(x.startswith(("MISSING", "UNREADABLE")) for x in g)}

    faults, states, looked = [], collections.OrderedDict(), 0

    def judge(path: Path, how: str, order: int) -> None:
        nonlocal looked
        looked += 1
        for who, view in zip(("GRUB", "Linux"), views(path)):
            key = json.dumps([who, view], sort_keys=True)
            why = verdict(view, good)
            if key not in states:
                states[key] = {"who": who, "first": f"entry {order}, {how}", "times": 0, "why": why, **view}
            states[key]["times"] += 1
            if why:
                faults.append(f"entry {order}, {how}: {who}: {why}")

    for g in groups:
        if not a.only_whole and len(g) > 1:
            for i, w in enumerate(g):
                if w[3] & DISCARD:
                    continue
                part = work / "part.img"
                for how, rest in (("this write lost, the rest of its group there", [x for x in g if x is not w]), ("only this write of its group", [w])):
                    sh("cp", "--sparse=always", disk, part)
                    with part.open("r+b") as f:
                        for x in rest:
                            put(f, x)
                    judge(part, how, w[0])
        for w in g:
            with disk.open("r+b") as f:
                put(f, w)
            judge(disk, "all writes up to here", w[0])
    print(f"{looked} disks looked at, {len(states)} different views")
    for s in states.values():
        menu = "; ".join(f"{n}: {e.get('ostree', '?')[-3:]} kernel {e.get('linux')} initramfs {e.get('initrd')}" for n, e in s.get("entries", {}).items())
        print(f"{s['who']:5} from {s['first']} ({s['times']}x): loader={s.get('loader')} | {menu or s.get('mount', 'no entries')} | env={s.get('env')}"
              + (f" | FAULT: {s['why']}" if s["why"] else ""))
    print(f"RESULT: {'PASS' if not faults else 'FAIL'}: {len(faults)} of {2 * looked} views in which GRUB or Linux finds nothing whole to start")
    if a.out:
        a.out.write_text(json.dumps({"faults": faults, "states": list(states.values())}, indent=1))
    sh("rm", "-r", work)
    return bool(faults)


if __name__ == "__main__":
    sys.exit(main())
