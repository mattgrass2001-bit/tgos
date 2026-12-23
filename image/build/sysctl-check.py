#!/usr/bin/python3
"""Stop the build if a file of the base takes back a kernel setting of TGOS (D-221, D-222, D-244, D-270).

systemd-sysctl(8) reads the *.conf files of the folders in DIRS in the order of their names. A file hides those of the same name in the folders behind
it, and the last line for a setting wins. TGOS's files are usr/lib/sysctl.d/60-tgos-*.conf, so a new file of the base with a later name could set the
other value and nobody would notice. systemd takes a whole name before a pattern (`net.ipv4.conf.*.accept_redirects`), whatever the names of the files are.
So a line for a name, or for a pattern, that can mean the same card as a pattern of TGOS stops the build too, unless it sets the same value. Which file comes
first is not looked at there: a pattern in an earlier file, which TGOS's would overrule, stops the build as well, and a person reads it.
Without any file of the base the build stops too: then nothing was compared (E-734).
"""
import argparse
import functools
import re
import sys
from pathlib import Path

DIRS = ("etc/sysctl.d", "run/sysctl.d", "usr/local/lib/sysctl.d", "usr/lib/sysctl.d")


def settings(path: Path) -> list[tuple[str, str]]:
    """(name, value) in the file's order; systemd takes kernel/x/y for kernel.x.y and a '-' in front for "go on if this fails". A link that leads nowhere is an empty file."""
    if not path.exists():
        return []
    found = []
    for line in map(str.strip, path.read_text(encoding="utf-8", errors="replace").splitlines()):
        if line and line[0] not in "#;":
            name, _, value = line.partition("=")
            name = name.strip().removeprefix("-").strip().lstrip("/")
            if "/" in name and (name + ".").index("/") < (name + ".").index("."):
                name = name.replace(".", "\0").replace("/", ".").replace("\0", "/")
            found.append((name, " ".join(value.split())))
    return found


@functools.cache
def meet(a: str, b: str) -> bool:
    """Is there a word that both patterns match?"""
    if not a or not b:
        return not (a + b).strip("*")
    if a[0] == "*" or b[0] == "*":
        return meet(a[1:], b) or meet(a, b[1:]) if a[0] == "*" else meet(b, a)
    return (a[0] == b[0] or "?" in (a[0], b[0])) and meet(a[1:], b[1:])


def both(a: str, b: str) -> bool:
    """Is there a setting that both names mean? A star stays within one part of the name, and [...] counts as any one character."""
    one, other = (re.sub(r"\[[^]]+\]", "?", name).split(".") for name in (a, b))
    return len(one) == len(other) and all(map(meet, one, other))


def problems(root: Path) -> list[str]:
    files: dict[str, Path] = {}
    for folder in DIRS:
        for path in (root / folder).glob("*.conf"):
            files.setdefault(path.name, path)
    last = {name: (value, files[file]) for file in sorted(files) for name, value in settings(files[file])}
    ours = sorted((root / DIRS[-1]).glob("60-tgos-*.conf"))
    bad = [] if ours else [f"/{DIRS[-1]} has no file of TGOS"]
    if all(path in ours for path in files.values()):
        bad.append(f"none of the base's settings is in /{DIRS[-1]} or the other folders: where does the base keep them now?")
    for path in ours:
        if not (own := settings(path)):
            bad.append(f"/{path.relative_to(root)} sets nothing")
        for name, value in own:
            now, where = last.get(name, (None, None))
            if now != value or where != path:
                bad.append(f"/{path.relative_to(root)} sets {name} = {value}, and " + (f"/{where.relative_to(root)} sets {now} after it" if where else "another file hides it"))
            if "*" in name:
                bad += [f"/{path.relative_to(root)} sets {name} = {value}, and /{file.relative_to(root)} sets {other} = {this or 'nothing'}"
                        for other, (this, file) in last.items() if file not in ours and this != value and both(name, other)]
    return bad


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=Path("/"))
    found = problems(parser.parse_args().root)
    print("\n".join(found) if found else "sysctl-check: TGOS's kernel settings are the last ones", file=sys.stderr if found else sys.stdout)
    sys.exit(bool(found))
