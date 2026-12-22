#!/usr/bin/env python3
"""Which published flaws does a kernel still have, and in which of its parts? For the choice of a base (docs/build-and-test.md, "Changing the base") and for a release that waits.

    git clone --depth 1 https://git.kernel.org/pub/scm/linux/security/vulns.git RECORDS
    python3 -I tools/kernel-flaws.py --records RECORDS --kernel ROOT/usr/lib/modules/VERSION [--closed ROOT/usr/lib/modprobe.d ...] [--other 7.3.10] [--version 7.3.6] [--all]

RECORDS are the kernel project's own CVE records, a JSON file for each. ROOT is an unpacked base (tools/unpack-base.py) or a mounted image; its lists of modules say which parts the kernel has.
A record counts when it says that this version is affected: a fix that Fedora or Bazzite took into the version early is not seen, and a flaw without a CVE neither.

Each flaw is put to a part of the kernel by the files that its fix changed:
  not built    no module of the kernel comes from there
  closed       every module that it can belong to is closed by TGOS (--closed: the folders with modprobe.d files; a line `blacklist NAME` counts, and it keeps programs, not root, from loading the module)
  a module     the module's name
  built in     the kernel itself, or a part of it that cannot be taken out
  unclear      a folder of many modules, and the file has none of their names
--other says for each whether a later version repairs it, or an earlier one did not have it yet. --version asks about another version than the folder's, with the folder's parts. The groups follow the folders, and "programs" means that programs without root can usually ask such a
part for something: it says where to begin to read, and not that a flaw can be reached. Reading is still a person's work.
The parts are found by folders, because the lists of modules name no source files: a file in a folder without modules is put to the nearest folder above it, unless that one only gathers drivers.

Exit status: 0 when the records were read, 2 when they were not.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

# The kernel itself, on a PC: a file under these folders is built in, unless a module has its name or the modules of a deeper folder take it (arch/x86/kvm)
KERNEL = re.compile(r"kernel|mm|ipc|init|lib|security|block|io_uring|virt|crypto|include|certs|rust|arch/x86|sound/core|net/(core|ethernet|ipv4|ipv6|unix|netlink|sched|xfrm|ethtool|packet|netfilter)|"
                    r"fs/(proc|sysfs|kernfs|notify|iomap|crypto|verity|quota|tracefs|debugfs|devpts|ramfs|hugetlbfs)")
# ... and the files that lie in these folders themselves; their subfolders are drivers
DIRECT = {"fs", "net", "drivers/pci", "drivers/tty", "drivers/input", "drivers/iommu", "drivers/acpi", "drivers/firmware", "drivers/firmware/efi", "drivers/char", "drivers/cpufreq", "drivers/dma-buf", "drivers/usb/core",
          "drivers/gpu/drm", "drivers/base", "drivers/base/power", "drivers/base/firmware_loader"}
TESTS = re.compile(r"(^|_)(kunit|test|tests|benchmark|inject|selftest)(_|$)")
PROGRAMS = re.compile(r"(kernel|mm|ipc|lib|security|block|io_uring|crypto|include|arch/x86|net|fs|sound/core|drivers/(gpu|tty|input|android|dma-buf|char|net/(tun|tap|ppp|macv|ipvl|vxlan|bond|veth|geneve|wireguard)))\b")
PLUGGED = re.compile(r"(drivers/(usb|hid|bluetooth|media|net/(usb|wireless)|input/(joystick|tablet)|thunderbolt|mmc|firewire)|sound/usb|net/(bluetooth|mac80211|wireless))\b")
GROUPS = ("programs", "devices that somebody plugs in, and radios", "other drivers")


def number(version: str) -> tuple[int, ...]:
    """7.3.9-ogc1.1.fc45.x86_64 -> (7, 3, 9)"""
    m = re.match(r"\d+(?:\.\d+)*", version)
    if not m:
        raise ValueError(f"no kernel version: {version!r}")
    return tuple(int(x) for x in m[0].split("."))


def affected(record: dict, version: tuple[int, ...]) -> bool | None:
    """What the record says about a version; None if it knows versions only as commits. (The records' form: CVE JSON 5, `versions` with the status of ranges, `defaultStatus` for the rest.)"""
    known = None
    pad = lambda v: (*v, 0, 0, 0)[:3]
    for product in record["containers"]["cna"].get("affected", ()):
        ranges = [v for v in product.get("versions", ()) if v.get("versionType") != "git"]
        if not ranges:
            continue
        status = product.get("defaultStatus", "unknown")
        for v in ranges:
            first, below, last = v["version"], v.get("lessThan"), v.get("lessThanOrEqual")
            if below:
                inside = pad(number(first)) <= pad(version) and (below == "*" or pad(version) < pad(number(below)))
            elif last:
                series = last.removesuffix("*").rstrip(".")
                inside = pad(number(first)) <= pad(version) and (last == "*" or (version[:len(number(series))] == number(series) if last.endswith("*") else pad(version) <= pad(number(last))))
            else:
                inside = pad(number(first)) == pad(version)
            if inside:
                status = v["status"]
        known = known or status == "affected"
    return known


class Parts:
    """The parts of one kernel, from modules.dep and modules.builtin in its folder."""

    def __init__(self, folder: Path, closed: set[str] = frozenset()):
        self.closed, self.of, self.fixed = closed, {}, set()
        for name, is_fixed in (("modules.builtin", True), ("modules.dep", False)):
            for line in (folder / name).read_text().splitlines():
                path = re.sub(r"\.ko(\.\w+)?$", "", line.split(":")[0]).removeprefix("kernel/")
                name = path.rsplit("/", 1)[-1].replace("-", "_")
                if TESTS.search(name):
                    continue
                self.of[path] = name
                if is_fixed:
                    self.fixed.add(path)
        self.below: dict[str, set[str]] = {}                                    # a folder: the modules in it and under it
        for path in self.of:
            parts = path.split("/")[:-1]
            for n in range(1, len(parts) + 1):
                self.below.setdefault("/".join(parts[:n]), set()).add(path)

    def many(self, folder: str) -> bool:
        """The folder holds the folders of separate drivers (drivers/gpu/drm), and is not one driver with parts (drivers/gpu/drm/amd)."""
        return len({p[len(folder) + 1:].split("/")[0] for p in self.below[folder] if "/" in p[len(folder) + 1:]}) > 2

    def part(self, file: str) -> tuple[str, str]:
        """(its state, its name) for one source file"""
        folder, _, name = file.rpartition("/")
        stem = name.rsplit(".", 1)[0].replace("-", "_")
        if file.startswith("arch/") and not file.startswith("arch/x86/"):
            return "not built", folder
        direct = lambda at: {p for p in self.below.get(at, ()) if p.rsplit("/", 1)[0] == at}
        kernel = KERNEL.match(file)
        found, at = {p for p in direct(folder) if self.of[p] == stem}, folder
        found = found or {p for p in direct(folder) if self.of[p] == f"{folder.rsplit('/', 1)[-1]}_{stem}".replace("-", "_")}      # net/can/bcm.c is can_bcm
        if not found and kernel:                                                    # a folder of modules between the file and the kernel's folder takes it: arch/x86/kvm, sound/core/seq
            while at != kernel[0] and not direct(at):
                at = at.rpartition("/")[0]
            if at == kernel[0]:
                return "built in", "the kernel itself"
        if not found and folder in DIRECT:
            return "built in", "the kernel itself"
        while not found and at:                                                     # the nearest folder with modules, unless it only holds the folders of other drivers
            if at in self.below:
                if at == folder or not self.many(at):
                    found = direct(at) or (set() if self.many(at) else self.below[at])
                break
            at = at.rpartition("/")[0]
        if not found:
            return "not built", folder
        names = sorted({self.of[p] for p in found})
        if all(n in self.closed for n in names):
            return "closed", ", ".join(names)
        if len(names) > 3:
            return "unclear", f"one of {len(names)} modules in {at}"
        return ("built in" if found & self.fixed else "a module"), ", ".join(n for n in names if n not in self.closed)

    def of_flaw(self, files: list[str]) -> tuple[str, str]:
        """The worst of its files counts, and a header only when there is nothing else."""
        order = ("built in", "a module", "unclear", "closed", "not built")
        parts = [self.part(f) for f in files if not f.endswith(".h")] or [self.part(f) for f in files]
        return min(parts, key=lambda p: order.index(p[0]), default=("unclear", "the record names no file"))


def closed_modules(folders: list[Path]) -> set[str]:
    return {m[1].replace("-", "_") for d in folders for p in sorted(d.glob("*.conf")) for m in re.finditer(r"^\s*blacklist\s+(\S+)", p.read_text(encoding="utf-8", errors="replace"), re.M)}


def group(files: list[str]) -> str:
    if any(PLUGGED.match(f) for f in files):
        return GROUPS[1]
    return GROUPS[0] if any(PROGRAMS.match(f) for f in files) else GROUPS[2]


def flaws(records: Path, version: tuple[int, ...], parts: Parts, other: tuple[int, ...] | None = None) -> tuple[list[dict], int]:
    """(the flaws of this version, how many records speak only of commits)"""
    found, silent = [], 0
    for path in sorted(records.glob("cve/published/*/CVE-*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        says = affected(record, version)
        silent += says is None
        if not says:
            continue
        cna = record["containers"]["cna"]
        files = sorted({f for p in cna["affected"] for f in p.get("programFiles", ())})
        state, name = parts.of_flaw(files)
        found.append({"id": path.stem, "title": " ".join(cna.get("title", "").split()), "state": state, "part": name, "group": group(files), "files": files, "other": other and bool(affected(record, other))})
    return found, silent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--kernel", type=Path, required=True, help="usr/lib/modules/VERSION of a base")
    ap.add_argument("--closed", type=Path, action="append", default=[], help="a folder with modprobe.d files")
    ap.add_argument("--other", help="another version of the kernel, to compare")
    ap.add_argument("--version", help="the version to ask about, if not the folder's")
    ap.add_argument("--all", action="store_true", help="also name what is not built or closed")
    a = ap.parse_args(argv)
    try:
        version, other = number(a.version or a.kernel.absolute().name), number(a.other) if a.other else None
        found, silent = flaws(a.records, version, Parts(a.kernel, closed_modules(a.closed)), other)
        if not any(a.records.glob("cve/published/*/CVE-*.json")):
            raise ValueError(f"{a.records} has no records (cve/published/YEAR/CVE-*.json)")
    except (OSError, ValueError, KeyError) as e:
        print(f"kernel-flaws: {e}", file=sys.stderr)
        return 2
    later = ".".join(map(str, other or ()))
    count = Counter(f["state"] for f in found)
    print(f"Linux {'.'.join(map(str, version))} has {len(found)} published flaws by the kernel's records: " + ", ".join(f"{count[s]} {s}" for s in ("built in", "a module", "unclear", "closed", "not built"))
          + (f". {silent} records speak only of commits" if silent else ""))
    if other:
        gone = [f for f in found if not f["other"]]
        print(f"{len(gone)} of them are not in {later}, {sum(f['state'] not in ('closed', 'not built') for f in gone)} of those in parts that this kernel has and TGOS does not close")
    for g in GROUPS:
        here = [f for f in found if f["group"] == g and (a.all or f["state"] not in ("closed", "not built"))]
        print(f"\n== {g}: {len(here)}")
        for f in sorted(here, key=lambda f: (f["part"], f["id"])):
            print(f"{f['id']}  [{f['part'] if f['state'] in ('a module', 'unclear') else f['state'] + ('' if f['part'] == 'the kernel itself' else ': ' + f['part'])}]  {f['title']}"
                  + ("" if f["other"] is None else f"  (in {later} too)" if f["other"] else f"  (not in {later})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
