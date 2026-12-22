#!/usr/bin/python3
"""Stop the build if a socket of the base lets every program ask a service, and nobody at TGOS has read what that service does for it, or if one that only root may ask is open again (KI-311, D-263).

systemd starts many services when somebody connects to their socket, and since version 257 more and more of its own services of root answer programs in this way (Varlink), besides the
system bus. dbus-check.py and polkit-check.py do not see that door. This check reads every .socket unit of the image with its drop-ins, as systemd does, and takes as open: a file that
everybody may write to, a name without a file ("@..."), and a port of the network. Each open one stands in open-sockets.txt, with "on" when the base starts it and "off" when it does not.
A new one stops the build until somebody has read it, and so does one that was off and is on now.

The units of ROOT_ONLY get the mode 0600 from TGOS's drop-in 50-tgos-root-only.conf. Their mode must be that, and they must listen where they did, or the drop-in is worth nothing.

sshd-unix-local.socket is one of them that no file of the image holds: systemd-ssh-generator writes it at each start, for sshd, also while sshd.service is off (GENERATED).

What it does not see: other units that a program writes at the start (of the base's generators only that one makes sockets, and inside a virtual machine one more, for its host), sockets
that a service makes itself when it runs, and what a folder's mode forbids (it errs towards finding too much). An account's programs reach a socket of any group that somebody puts the
account into; here only the groups of a person from the start count, wheel and users. "on" is what a start of the PC brings, not what a service brings along that somebody starts later.
"""
import argparse
import re
import sys
from pathlib import Path

FOLDERS = ("etc/systemd/system", "usr/local/lib/systemd/system", "usr/lib/systemd/system")          # the first one that has a file of a name wins
ROOT_ONLY = {"systemd-importd.socket": "/run/systemd/io.systemd.Import", "systemd-machined.socket": "/run/systemd/machine/io.systemd.Machine", "systemd-mountfsd.socket": "/run/systemd/io.systemd.MountFileSystem",
             "systemd-nsresourced.socket": "/run/systemd/io.systemd.NamespaceResource", "systemd-storage-block.socket": "/run/systemd/io.systemd.StorageProvider/block",
             "systemd-storage-fs.socket": "/run/systemd/io.systemd.StorageProvider/fs", "systemd-sysext.socket": "/run/systemd/io.systemd.sysext", "systemd-sysinstall.socket": "/run/systemd/io.systemd.SysInstall",
             "systemd-sysupdate.socket": "/run/systemd/io.systemd.SysUpdate"}
GENERATED = {"sshd-unix-local.socket": "/run/ssh-unix-local/socket"}
PEOPLE = {"wheel", "10", "users", "100"}
LISTENS = ("ListenStream", "ListenDatagram", "ListenSequentialPacket", "ListenFIFO", "ListenMessageQueue")
LIST = Path(__file__).resolve().parent / "open-sockets.txt"


def files_of(unit: str, root: Path) -> tuple[Path | None, list[Path]]:
    """The unit's own file, None if it has none or is masked, and its drop-ins in the order in which systemd reads them."""
    own = next((p for d in FOLDERS if (p := root / d / unit).is_symlink() or p.exists()), None)
    if own is None or (own.is_symlink() and str(own.readlink()) == "/dev/null") or (own.is_file() and not own.stat().st_size):
        own = None
    if own is None and "@" in unit:
        own = next((p for d in FOLDERS if (p := root / d / re.sub("@.*\\.", "@.", unit)).exists()), None)
    if own is not None and own.is_symlink() and own.readlink().is_absolute():
        own = root / str(own.readlink()).lstrip("/")
    name, kind = unit.rsplit(".", 1)
    dashes = [m.end() for m in re.finditer("-(?=.)", name)]
    dropins = {}                                                        # of two files with one name the first of FOLDERS counts, in it the more exact name, and the kind's own folder last (unit_file_find_dropin_paths())
    for folder, d in [(f"{kind}.d", d) for d in reversed(FOLDERS)] + [(x, d) for d in reversed(FOLDERS) for x in (*(f"{name[:end]}.{kind}.d" for end in dashes), f"{unit}.d")]:
        dropins |= {p.name: p for p in (root / d / folder).glob("*.conf")}
    return own, [dropins[n] for n in sorted(dropins)]


def settings(path: Path, of: str = "[Socket]") -> list[tuple[str, str]]:
    """What stands in one section of one file, as systemd's config_parse() reads it: comments go first, then a line that ends in a backslash takes the next one."""
    found, section, whole = [], "", ""
    for line in [*(path.read_text(encoding="utf-8", errors="replace") if path.exists() else "").removeprefix("\ufeff").split("\n"), None]:
        if line is not None:
            if line.lstrip().startswith(("#", ";")):
                continue
            whole += line
            if (len(whole) - len(whole.rstrip("\\"))) % 2:
                whole = whole[:-1] + " "
                continue
        line, whole = whole.strip(), ""
        if line.startswith("["):
            section = line
        elif section == of and "=" in line:
            found.append(tuple(x.strip() for x in line.split("=", 1)))
    return found


def socket(paths: list[Path]) -> tuple[int, list[str], str, str]:
    """(its mode, where it listens, its owner, its group)"""
    mode, where, owner = 0o666, [], {"SocketUser": "", "SocketGroup": ""}
    for key, value in (x for p in paths for x in settings(p)):
        if key == "SocketMode" and re.fullmatch("[0-7]+", value) and int(value, 8) <= 0o7777:                # (systemd passes over any other value)
            mode = int(value, 8)
        elif key in owner:
            owner[key] = value
        elif key in LISTENS:
            where = [*where, value] if value else []
    return mode, where, owner["SocketUser"], owner["SocketGroup"]


def started(root: Path) -> set[str]:
    """The units that a start of the PC brings: from the desktop's target on, along the links and lines by which one unit starts another. A template's instance counts for the template, too."""
    found, new = set(), ["graphical.target", "basic.target"]
    while new:
        unit = new.pop()
        if unit in found:
            continue
        found.add(unit)
        own, dropins = files_of(unit, root)
        for path in [own, *dropins] if own else []:
            for key, value in [*settings(path, "[Unit]"), *settings(path, "[Service]")]:
                if key in ("Wants", "Requires", "BindsTo", "Upholds", "Sockets"):
                    new += value.split()
        names = {unit, re.sub("@.*\\.", "@.", unit), *([own.resolve().name] if own else [])}
        found |= names
        new += [p.name for d in FOLDERS for name in names for kind in ("wants", "requires", "upholds") for p in (root / d / f"{name}.{kind}").glob("*.*")]
    return found


def check(root: Path, read: dict[str, str] | None = None) -> list[str]:
    read = known() if read is None else read
    found, up = [], started(root)
    for unit in sorted({p.name for d in FOLDERS for p in (root / d).glob("*.socket")} | set(ROOT_ONLY) | set(GENERATED)):
        own, dropins = files_of(unit, root)
        mode, where, user, group = socket([own, *dropins] if own else dropins if unit in GENERATED else [])
        if unit in GENERATED and not own:
            where = [GENERATED[unit], *where]
        if place := (ROOT_ONLY | GENERATED).get(unit):
            if own is None and unit in ROOT_ONLY:
                found.append(f"{unit} is not there any more, or is switched off: read what took its place, then take it out of ROOT_ONLY and its drop-in out of the image")
            elif (mode, where) != (0o600, [place]) or user not in ("", "root", "0"):
                found.append(f"{unit} has the mode {mode:04o}, belongs to {user or 'root'} and listens at {', '.join(where) or 'nothing'}: only root may ask it (50-tgos-root-only.conf), and it was at {place}")
            continue
        open_ones = [w for w in where if not w.startswith(("/", "%")) or mode & 0o002 or (mode & 0o020 and group in PEOPLE)]
        state = "on" if unit in up else "off"
        if open_ones and (unit not in read or (state, read[unit]) == ("on", "off")):
            found.append(f"every program can connect to {', '.join(open_ones)} ({unit}, {state}), and nobody has read what it does for them: read it, then add the unit to {LIST.name} or close it")
    return found


def known(path: Path = LIST) -> dict[str, str]:
    return {line.split()[0]: line.split()[1] for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    found = check(ap.parse_args().root)
    for line in found:
        print("sockets-check:", line, file=sys.stderr)
    if not found:
        print(f"sockets-check: only root may ask {', '.join(u.removesuffix('.socket') for u in ROOT_ONLY | GENERATED)}, and every other socket among the base's units that is open to programs was read")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
