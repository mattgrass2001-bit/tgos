#!/usr/bin/env python3
"""Which published flaws does a kernel still have, and in which of its parts? For the choice of a base (docs/build-and-test.md, "Changing the base") and for a release that waits.

    git clone --depth 1 https://git.kernel.org/pub/scm/linux/security/vulns.git RECORDS
    python3 -I tools/kernel-flaws.py --records RECORDS --base ROOT [--closed image/files/usr/lib/modprobe.d ...] [--other 7.3.10] [--version 7.3.6] [--all]

RECORDS are the kernel project's own CVE records, a JSON file for each. ROOT is an unpacked base (tools/unpack-base.py) or a mounted image, with one kernel.
A record counts when it says that this version is affected: a fix that Fedora or Bazzite took into the version early is not seen, and a flaw without a CVE neither. A few records contradict themselves;
then the flaw counts.

Each flaw is put to a part of the kernel by the files that its fix changed, with the kernel's build files (usr/src/kernels/VERSION in the base) and its configuration:
  built in     the kernel itself, always there
  a module     the modules' names
  unclear      no build file names the file: another file includes it, or only headers changed (then those are named). What its folder is built into is named
  closed       only modules with a line `blacklist NAME` in the base's or the given (--closed) modprobe.d folders. That keeps programs, not root, from loading them by
               asking for something. A driver that needs such a module still brings it in; the open modules that need it are named, and whether a PC has one is for the reader
  not built    a build file names it, and this kernel's configuration leaves it out
--other says for each whether a later version repairs it, or an earlier one did not have it yet. --version asks about another version than the base's, with the base's parts. The groups follow the
folders, and "programs" means that programs without root can usually ask such a part for something: it says where to begin to read, and not that a flaw can be reached. Reading is still a person's work.

Exit status: 0 when the records were read, 2 when they were not.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

PROGRAMS = re.compile(r"(kernel|mm|ipc|lib|security|block|io_uring|crypto|virt|arch/x86|net|fs|sound/core|drivers/(gpu|tty|input|android|dma-buf|char))/|"
                      r"drivers/net/(tun|tap|ppp|macv|macsec|ipvl|vxlan|bond|team|veth|vrf|geneve|bareudp|wireguard|gtp|amt|pfcp|dummy|ifb|netkit|nlmon|vsockmon)")
PLUGGED = re.compile(r"(drivers/(usb|hid|bluetooth|media|net/(usb|wireless)|input/(joystick|tablet)|thunderbolt|mmc|firewire)|sound/usb|net/(bluetooth|mac80211|wireless))/")
GROUPS = ("programs", "devices that somebody plugs in, and radios", "other drivers")


def number(version: str) -> tuple[int, ...]:
    """7.3.9-ogc1.1.fc45.x86_64 -> (7, 3, 9)"""
    m = re.match(r"\d+(?:\.\d+)*", version)
    if not m or "rc" in version:
        raise ValueError(f"no version of a finished kernel: {version!r}")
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


class Makefile:
    """Just enough of make to read the kernel's build files as data: variables, conditions, includes and the functions that they use to build lists of names. Nothing is run; $(shell) is empty."""

    def __init__(self, source: Path, folder: str, config: dict[str, str]):
        self.source, self.config = source, config
        self.vars = {"src": folder, "obj": folder, "srctree": str(source), "objtree": str(source), "srcroot": str(source), "SRCARCH": "x86", "ARCH": "x86", "BITS": "64", "comma": ",", "CC_IS_GCC": "y"}
        self.read(next((source / folder / n for n in ("Kbuild", "Makefile") if (source / folder / n).is_file()), None))

    def read(self, path: Path | None, depth: int = 0) -> None:
        if path is None or depth > 8 or not path.is_file():
            return
        self.lines(path.read_text(errors="replace"), depth)

    def lines(self, text: str, depth: int = 0) -> None:
        state, macro = [], None                                                 # one [this branch counts, a branch has counted] for each open condition; the `define` that is being read
        for raw in re.sub(r"\\\n[ \t]*", " ", text).split("\n"):
            if macro is not None:
                macro = None if raw.strip() == "endef" else macro
                if macro is not None:
                    self.vars[macro] += raw + "\n"
                continue
            line = raw
            line = re.sub(r"(?<!\\)#.*", "", line).strip()
            word, _, rest = line.partition(" ")
            rest = rest.strip()
            m = re.match(r"(ifn?eq|ifn?def|else|endif)\b\s*(.*)", line)
            if m and m[1] == "endif":
                state.pop()
            elif m and m[1] == "else":
                had = state[-1][1]
                now = not had and (not m[2] or self.holds(*re.match(r"(\w+)\s*(.*)", m[2]).groups()))
                state[-1] = [now, had or now]
            elif m:
                now = all(s[0] for s in state) and self.holds(m[1], m[2])
                state.append([now, now])
            elif not all(s[0] for s in state):
                continue
            elif word == "define":
                macro = rest.split()[0]
                self.vars[macro] = ""
            elif word in ("include", "-include"):
                for p in self.expand(rest).split():
                    self.read(self.source / p, depth + 1)                       # an absolute path stays as it is
            elif m := re.match(r"((?:[\w./-]|\$[({](?:[^(){}]|[({][^(){}]*[)}])*[)}])+)\s*(::?=|\+=|\?=|=)\s*(.*)", line):
                name = self.expand(m[1])
                if m[2] == "+=":
                    self.vars[name] = f"{self.vars.get(name, '')} {self.expand(m[3])}"
                elif m[2] != "?=" or name not in self.vars:
                    self.vars[name] = m[3] if m[2] == "=" else self.expand(m[3])
            elif line.startswith("$(") and not raw.startswith("\t"):
                self.expand(line)                                               # $(foreach ..., $(eval ...))

    def holds(self, kind: str, what: str) -> bool:
        if kind.endswith("def"):
            return bool(self.value(self.expand(what)).strip()) == (kind == "ifdef")
        sides = self.split(what[1:what.rindex(")")]) if what.startswith("(") else [a or b for a, b in re.findall(r"\"([^\"]*)\"|'([^']*)'", what)]
        first, second = ([self.expand(s).strip() for s in sides] + ["", ""])[:2]
        return (first == second) == (kind == "ifeq")

    def value(self, name: str, depth: int = 0) -> str:
        return self.expand(self.vars[name], depth + 1) if name in self.vars else self.config.get(name, "")

    @staticmethod
    def split(text: str) -> list[str]:
        parts, level = [""], 0
        for c in text:
            level += (c in "({") - (c in ")}")
            if c == "," and not level:
                parts.append("")
            else:
                parts[-1] += c
        return parts

    def expand(self, text: str, depth: int = 0) -> str:
        out, i = "", 0
        while depth < 20 and i < len(text):
            if text[i] != "$" or i + 1 == len(text):
                out, i = out + text[i], i + 1
            elif text[i + 1] not in "({":
                out, i = out + ("$" if text[i + 1] == "$" else self.value(text[i + 1], depth)), i + 2
            else:
                level, end = 0, i + 1
                while end < len(text):
                    level += (text[end] in "({") - (text[end] in ")}")
                    if not level:
                        break
                    end += 1
                out, i = out + self.call(text[i + 2:end], depth + 1), end + 1
        return out

    def call(self, inside: str, depth: int) -> str:
        name, _, rest = inside.partition(" ")
        parts = self.split(rest)
        if name == "if":
            return self.expand(parts[1] if self.expand(parts[0], depth).strip() else ",".join(parts[2:]), depth)
        if name in ("or", "and"):
            values = [self.expand(p, depth).strip() for p in parts]
            return next((v for v in values if v), "") if name == "or" else values[-1] if all(values) else ""
        if name == "foreach":
            variable, words, out = self.expand(parts[0], depth).strip(), self.expand(parts[1], depth).split(), []
            for w in words:
                self.vars[variable] = w
                out.append(self.expand(",".join(parts[2:]), depth))
            self.vars.pop(variable, None)
            return " ".join(out)
        if name == "eval" and depth < 12:
            self.lines(self.expand(rest, depth))
            return ""
        if name == "call":
            name, *given = [self.expand(p, depth).strip() for p in parts]
            self.vars.update({str(n): g for n, g in enumerate(given, 1)})
            return self.expand(self.vars.get(name, ""), depth)
        match = lambda pattern, w: re.fullmatch(re.escape(pattern).replace("%", "(.*)", 1), w)
        swap = lambda pattern, new, w: w if not (m := match(pattern, w)) else new.replace("%", m[1], 1) if "%" in pattern else new
        if rest:
            a = [self.expand(p, depth) for p in parts]
            first, last = a[0].strip(), a[-1].split()
            known = {"addprefix": lambda: [first + w for w in last], "addsuffix": lambda: [w + first for w in last], "strip": lambda: last, "sort": lambda: sorted(set(last)), "subst": lambda: [a[2].replace(a[0], a[1])],
                     "patsubst": lambda: [swap(first, a[1].strip(), w) for w in last], "filter": lambda: [w for w in last if any(match(p, w) for p in first.split())],
                     "filter-out": lambda: [w for w in last if not any(match(p, w) for p in first.split())], "findstring": lambda: [a[0] if a[0] in a[1] else ""], "notdir": lambda: [w.rsplit("/", 1)[-1] for w in last],
                     "basename": lambda: [re.sub(r"\.\w+$", "", w) for w in last]}
            if name in known:
                return " ".join(known[name]())
        if m := re.fullmatch(r"([^:]+):([^=]*)=(.*)", inside, re.S):            # $(names:.o=-y)
            old, new = (m[2], m[3]) if "%" in m[2] else ("%" + m[2], "%" + m[3])
            return " ".join(swap(old, self.expand(new, depth), w) for w in self.value(self.expand(m[1], depth), depth).split())
        return "" if rest else self.value(self.expand(inside, depth), depth)


STATES = ("built in", "a module", "unclear", "closed", "not built")
TOP = "init usr arch/x86 kernel certs mm fs ipc security crypto block io_uring rust lib drivers sound net virt".split()           # from the kernel's own Kbuild


class Parts:
    """Which source files of a kernel are built, and into what: from the build files in the base's usr/src/kernels/VERSION (Fedora's kernel-devel) and the kernel's configuration; `closed`: names of modules."""

    def __init__(self, source: Path, modules: Path, closed: set[str] = frozenset()):
        self.source, self.closed = source, closed
        if not (source / "kernel/Makefile").is_file():
            raise ValueError(f"{source} does not hold the kernel's build files")
        self.config = {m[1]: m[2].strip('"') for m in re.finditer(r"^(CONFIG_\w+)=(.*)$", (modules / "config").read_text(), re.M)}
        self.built: dict[str, set[tuple[str, str]]] = {}                        # drivers/net/tun: {("m", "tun")}
        self.read: set[str] = set()
        for folder in (*TOP, *sorted(p.parent.relative_to(source).as_posix() for p in source.glob("arch/x86/*/Makefile") if p.parent.name != "um")):    # arch/x86/Kbuild, which names the folders there, is not in kernel-devel
            self.folder(folder)
        found = {module for made in self.built.values() for kind, module in made if kind == "m"}
        self.lost: dict[str, set[str]] = {}                                     # a folder: its modules that no build file gave (kernel-devel leaves out files named Kbuild: nouveau)
        self.needed_by: dict[str, set[str]] = {}
        dependencies = (modules / "modules.dep").read_text()
        for line in dependencies.splitlines():
            name, *needs = (re.sub(r".*/|\.ko.*", "", p).replace("-", "_") for p in line.split())
            for need in needs if name not in closed else ():
                self.needed_by.setdefault(need, set()).add(name)
        for path in re.findall(r"^kernel/(\S+)\.ko[.\w]*:", dependencies, re.M):
            folder, _, name = path.rpartition("/")
            if (name := name.replace("-", "_")) not in found:
                self.lost.setdefault(folder, set()).add(name)

    def folder(self, folder: str) -> None:
        if folder in self.read:
            return
        self.read.add(folder)
        make = Makefile(self.source, folder, self.config)
        for names, kind in (("obj-y", "y"), ("lib-y", "y"), ("obj-m", "m")):
            for name in make.value(names).split():
                self.object(make, folder, name, kind, name.removesuffix(".o").rsplit("/", 1)[-1].replace("-", "_"))

    def object(self, make: Makefile, folder: str, name: str, kind: str, module: str, above: tuple = ()) -> None:
        path = os.path.normpath(f"{folder}/{name}")
        if name.endswith("/"):
            return self.folder(path)
        stem = name.removesuffix(".o")
        parts = [p for s in ("-objs", "-y", *(["-m"] if kind == "m" else [])) for p in make.value(stem + s).split()] if stem not in above else []
        for p in parts:
            self.object(make, folder, p, kind, module, (*above, stem))
        if not parts and name.endswith(".o"):
            self.built.setdefault(path.removesuffix(".o"), set()).add((kind, module))

    def part(self, file: str) -> tuple[str, set[str]]:
        """(its state, the modules) for one source file"""
        if file.startswith("arch/") and not file.startswith("arch/x86/"):
            return "not built", set()
        path = file.rsplit(".", 1)[0]
        above = [p for n in range(file.count("/"), 0, -1) if (p := file.rsplit("/", n)[0])][::-1]                      # its folder, the folder above, ...
        lost = next((self.lost[p] for p in above if p in self.lost), None)
        made = self.built.get(path) or lost and {("m", name) for name in lost}
        if made:
            names = {module for kind, module in made if kind == "m"}
            if any(kind == "y" for kind, _ in made):
                return "built in", names - self.closed
            return ("a module", names - self.closed) if names - self.closed else ("closed", names)
        for folder in above:                                                    # the nearest build file: does it name the file, or the folder that leads to it?
            build = next((self.source / folder / n for n in ("Kbuild", "Makefile") if (self.source / folder / n).is_file()), None)
            if build:
                steps = path[len(folder) + 1:].split("/")
                names = ["/".join(steps) + ".o", *("/".join(steps[:n]) + "/" for n in range(1, len(steps)))]
                text = re.sub(r"#.*", "", build.read_text(errors="replace"))
                if any(re.search(rf"(?<![\w./-]){re.escape(n)}(?![\w.-])", text) for n in names):
                    return "not built", set()
                break
        return "unclear", {module if kind == "m" else "the kernel itself" for at, made in self.built.items() if at.rpartition("/")[0] == file.rpartition("/")[0] for kind, module in made}

    def of_flaw(self, files: list[str]) -> tuple[str, str]:
        """The most open of its files counts; headers say nothing, except in a flaw that changed nothing else."""
        code = [f for f in files if not f.endswith(".h") and not f.startswith(("Documentation/", "tools/", "samples/", "scripts/"))]
        parts = [self.part(f) for f in code]
        if not code:
            return "unclear", "only " + ", ".join(files or ["the title is known"])
        state = min((p[0] for p in parts), key=STATES.index)
        few = lambda names: ", ".join(names if len(names) < 9 else [*names[:8], f"{len(names) - 8} more"])
        names = sorted(set().union(*(names for s, names in parts if s == state or state == "built in" and s == "a module")))
        needed_by = sorted(set().union(*(self.needed_by.get(n, ()) for n in names)) - set(names)) if state == "closed" else []
        return state, few(names) + (f", needed by {few(needed_by)}" if needed_by else "")


def closed_modules(folders: list[Path]) -> set[str]:
    return {m[1].replace("-", "_") for d in folders for p in sorted(d.glob("*.conf")) for m in re.finditer(r"^\s*blacklist\s+(\S+)", p.read_text(encoding="utf-8", errors="replace"), re.M)}


def group(files: list[str]) -> str:
    files = [f for f in files if not f.endswith(".h")] or files
    if any(PLUGGED.match(f) for f in files):
        return GROUPS[1]
    return GROUPS[0] if any(PROGRAMS.match(f) for f in files) else GROUPS[2]


def flaws(records: Path, version: tuple[int, ...], parts: Parts, other: tuple[int, ...] | None = None) -> tuple[list[dict], int, int]:
    """(the flaws of this version, how many records there are, how many of them speak only of commits)"""
    found, read, silent = [], 0, 0
    for path in sorted(records.glob("cve/published/*/CVE-*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        says = affected(record, version)
        read, silent = read + 1, silent + (says is None)
        if not says:
            continue
        cna = record["containers"]["cna"]
        files = sorted({f for p in cna["affected"] for f in p.get("programFiles", ())})
        state, names = parts.of_flaw(files)
        found.append({"id": path.stem, "title": " ".join(cna.get("title", "").split()), "state": state, "part": names, "group": group(files), "other": other and bool(affected(record, other))})
    if not read:
        raise ValueError(f"{records} has no records (cve/published/YEAR/CVE-*.json)")
    return found, read, silent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--base", type=Path, required=True, help="the root of an unpacked base or a mounted image")
    ap.add_argument("--closed", type=Path, action="append", default=[], help="a folder with modprobe.d files, besides the base's own")
    ap.add_argument("--other", help="another version of the kernel, to compare")
    ap.add_argument("--version", help="the version to ask about, if not the base's")
    ap.add_argument("--all", action="store_true", help="also name what is not built or closed")
    a = ap.parse_args(argv)
    try:
        kernels = sorted(p.parent for p in a.base.glob("usr/lib/modules/*/modules.dep"))
        if len(kernels) != 1:
            raise ValueError(f"{a.base} has {len(kernels)} kernels in usr/lib/modules, not one")
        version, other = number(a.version or kernels[0].name), number(a.other) if a.other else None
        parts = Parts(a.base / "usr/src/kernels" / kernels[0].name, kernels[0], closed_modules([a.base / "usr/lib/modprobe.d", a.base / "etc/modprobe.d", *a.closed]))
        found, read, silent = flaws(a.records, version, parts, other)
    except (OSError, ValueError, KeyError) as e:
        print(f"kernel-flaws: {e}", file=sys.stderr)
        return 2
    count, later, hidden = Counter(f["state"] for f in found), ".".join(map(str, other or ())), ("closed", "not built")
    print(f"Linux {'.'.join(map(str, version))} has {len(found)} published flaws, by {read} records of the kernel project: " + ", ".join(f"{count[s]} {s}" for s in STATES)
          + (f". {silent} records speak only of commits" if silent else ""))
    if other:
        gone = [f for f in found if not f["other"]]
        print(f"{len(gone)} of them are not in {later}, {sum(f['state'] not in hidden for f in gone)} of those in parts that this kernel has and that are not closed")
    for g in GROUPS:
        here = [f for f in found if f["group"] == g and (a.all or f["state"] not in hidden)]
        print(f"\n== {g}: {len(here)}")
        for f in sorted(here, key=lambda f: (STATES.index(f["state"]), f["part"], f["id"])):
            print(f"{f['id']}  [{f['part'] if f['state'] == 'a module' else f['state'] + (': ' + f['part'] if f['part'] else '')}]  {f['title']}"
                  + ("" if f["other"] is None else f"  (in {later} too)" if f["other"] else f"  (not in {later})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
