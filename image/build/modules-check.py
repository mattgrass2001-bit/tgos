#!/usr/bin/python3
"""Stop the build if a program can still make the kernel load a module that TGOS closes (D-220, KI-261).

A program without root can make the kernel load a module: it opens a socket of a family that no loaded module handles, or asks for a kind of network device in a network
namespace of its own, and the kernel starts `modprobe` with an alias, for example `net-pf-21` for RDS. A line `blacklist NAME` in modprobe.d takes NAME's aliases away. It does
not stop another module that needs NAME, so that one must be closed too. CLOSED below names the modules, and this check reads what the image has as `modprobe` does:
  * each closed module is a module of every kernel in the image. One that is built in cannot be closed by a file, and one that is gone was renamed or is no longer needed here;
  * no alias that a program can ask for loads a closed module, by itself or as another module's need;
  * nothing in modules-load.d loads one at the start of the PC.
An alias with a colon (pci:..., usb:...) stands for hardware. A driver that needs a closed module still loads it, or the network card would stop working; those are printed.
On the image itself (--root /) the real `modprobe` is asked as well, with the same aliases, and must answer the same.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

CLOSED = ("bonding", "tls", "sctp", "sctp_diag", "rds", "rxrpc", "kafs", "af_key")
CONFIG_DIRS = ("etc/modprobe.d", "run/modprobe.d", "usr/local/lib/modprobe.d", "usr/lib/modprobe.d", "lib/modprobe.d")       # kmod's order: the first file of a name wins
LOAD_DIRS = ("etc/modules-load.d", "run/modules-load.d", "usr/lib/modules-load.d")


def norm(name: str) -> str:
    return name.replace("-", "_")


def blacklisted(root: Path) -> set[str]:
    """The modules that the image's modprobe.d names in a `blacklist` line. A file hides the files of the same name in the later folders."""
    files: dict[str, Path] = {}
    for d in CONFIG_DIRS:
        for f in sorted((root / d).glob("*.conf")):
            files.setdefault(f.name, f)
    out = set()
    for f in files.values():
        for line in f.read_text(encoding="utf-8", errors="replace").replace("\\\n", " ").splitlines():
            words = line.split()
            if len(words) >= 2 and words[0] == "blacklist":
                out.add(norm(words[1]))
    return out


def module_name(path: str) -> str:
    return norm(path.rsplit("/", 1)[-1].split(".ko")[0])


class Kernel:
    def __init__(self, folder: Path):
        self.version = folder.name
        self.needs: dict[str, set[str]] = {}
        for line in (folder / "modules.dep").read_text().splitlines():
            path, _, needs = line.partition(":")
            self.needs[module_name(path)] = {module_name(p) for p in needs.split()}
        for line in (folder / "modules.softdep").read_text().splitlines() if (folder / "modules.softdep").exists() else []:
            words = line.split()                                                 # softdep NAME pre: A B post: C
            if len(words) > 2 and words[0] == "softdep":
                self.needs.setdefault(norm(words[1]), set()).update(norm(w) for w in words[2:] if not w.endswith(":"))
        self.builtin = {module_name(line) for line in (folder / "modules.builtin").read_text().splitlines()}
        self.aliases = [(w[1], norm(w[2])) for w in map(str.split, (folder / "modules.alias").read_text().splitlines()) if len(w) == 3 and w[0] == "alias"]

    def loads(self, module: str) -> set[str]:
        """`module` and everything that comes with it."""
        todo, out = [module], set()
        while todo:
            m = todo.pop()
            if m not in out:
                out.add(m)
                todo.extend(self.needs.get(m, ()))
        return out


def judge(root: Path) -> tuple[list[str], list[str]]:
    """(what is wrong, the drivers of hardware that still load a closed module)."""
    closed, listed, bad, drivers = set(CLOSED), blacklisted(root), [], set()
    kernels = [Kernel(d) for d in sorted((root / "usr/lib/modules").glob("*")) if (d / "modules.dep").exists()]
    if not kernels:
        bad.append("no kernel with a modules.dep in /usr/lib/modules")
    for k in kernels:
        for m in CLOSED:
            if m in k.builtin:
                bad.append(f"{k.version}: {m} is built into the kernel; no file can close it")
            elif m not in k.needs:
                bad.append(f"{k.version}: there is no module {m}; it was renamed, or the line can go")
        for alias, m in k.aliases:
            with_it = closed & k.loads(m)
            if with_it and ":" in alias:
                drivers.add(f"{m} ({', '.join(sorted(with_it))})")
            elif with_it and m not in listed:
                bad.append(f"{k.version}: a program that asks for {alias} makes the kernel load {m}, and with it {', '.join(sorted(with_it))}")
    for d in LOAD_DIRS:
        for f in sorted((root / d).glob("*.conf")):
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                if re.match(r"\s*[^#;\s]", line) and any(closed & k.loads(norm(line.strip())) for k in kernels):
                    bad.append(f"/{f.relative_to(root)} loads {line.strip()} at the start of the PC")
    return sorted(set(bad)), sorted(drivers)


def ask_modprobe(root: Path) -> list[str]:
    """What the image's own `modprobe` would load for each alias of a closed module: the call that the kernel makes, without loading anything (-D). A module that is not
    closed shows that the question works."""
    bad = []
    for d in sorted((root / "usr/lib/modules").glob("*")):
        if not (d / "modules.dep").exists():
            continue

        def ask(alias: str) -> str:
            r = subprocess.run(["modprobe", "-S", d.name, "-D", "--", alias], capture_output=True, text=True)
            return (r.stdout + r.stderr).strip()

        if "wireguard.ko" not in ask("rtnl-link-wireguard"):
            bad.append(f"{d.name}: modprobe does not find wireguard, so its answers prove nothing: {ask('rtnl-link-wireguard')[:200]!r}")
        for alias in sorted({a for a, m in Kernel(d).aliases if m in CLOSED and not re.search(r"[:*?\[]", a)}):
            if answer := ask(alias):
                bad.append(f"{d.name}: modprobe answers {alias} with {answer[:200]!r}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=Path("/"))
    a = ap.parse_args()
    bad, drivers = judge(a.root)
    if a.root.resolve() == Path("/"):
        bad += ask_modprobe(a.root)
    if bad:
        print("modules-check: a program can make the kernel load a module that TGOS closes (D-220):", *bad, sep="\n  ", file=sys.stderr)
        return 1
    print(f"modules-check: no program can make the kernel load {', '.join(CLOSED)}. Drivers of hardware that still do: {', '.join(drivers) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
