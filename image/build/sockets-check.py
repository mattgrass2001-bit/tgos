#!/usr/bin/python3
"""Stop the build if a socket of the base lets every program ask a service, and nobody at TGOS has read what that service does for it, or if one that only root may ask is open again (KI-311, D-263).

systemd starts many services when somebody connects to their socket, and since version 257 more and more of its own services of root answer programs in this way (Varlink), besides the
system bus. dbus-check.py and polkit-check.py do not see that door. This check reads every .socket unit of the image with its drop-ins, as systemd does, and takes as open: a file that
everybody may write to, a name without a file ("@..."), and a port of the network. Each open one stands in open-sockets.txt, with "on" when the base starts it and "off" when it does not.
A new one stops the build until somebody has read it, and so does one that was off and is on now.

The units of ROOT_ONLY get the mode 0600 from TGOS's drop-in 50-tgos-root-only.conf. Their mode must be that, and they must listen where they did, or the drop-in is worth nothing.

What it does not see: sockets that a service makes itself when it runs, and what a folder's mode forbids (it errs towards finding too much).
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
LIST = Path(__file__).resolve().parent / "open-sockets.txt"


def text_of(unit: str, root: Path) -> str | None:
    """The unit's own file and its drop-ins, one after the other; None if it is masked."""
    own = next((p for d in FOLDERS if (p := root / d / unit).is_symlink() or p.exists()), None)
    if own is None or (own.is_symlink() and str(own.readlink()) == "/dev/null") or (own.is_file() and not own.stat().st_size):
        return None
    name = unit.removesuffix(".socket")
    dashes = [m.end() for m in re.finditer("-", name)]
    dropins = {}
    for folder in ("socket.d", *(f"{name[:end]}.socket.d" for end in dashes), f"{unit}.d"):                   # of two files with one name the more exact folder's counts, then the first of FOLDERS
        for d in reversed(FOLDERS):
            dropins |= {p.name: p for p in (root / d / folder).glob("*.conf")}
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") if p.exists() else "" for p in (own, *(dropins[n] for n in sorted(dropins))))


def socket(text: str) -> tuple[int, list[str]]:
    """(its mode, where it listens)"""
    mode, where, section = 0o666, [], ""
    for line in re.sub(r"\\\n", " ", text).splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line
        elif section == "[Socket]" and (m := re.fullmatch(r"(\w+)\s*=\s*(.*)", line)):
            key, value = m.groups()
            if key == "SocketMode":
                mode = int(value, 8) if re.fullmatch("[0-7]+", value) else 0o666
            elif key in ("ListenStream", "ListenDatagram", "ListenSequentialPacket", "ListenFIFO", "ListenMessageQueue"):
                where = [*where, value] if value else []
    return mode, where


def on(unit: str, root: Path) -> bool:
    return any(p.name == unit for d in FOLDERS for kind in ("wants", "requires", "upholds") for p in (root / d).glob(f"*.{kind}/*.socket"))


def check(root: Path, read: dict[str, str] | None = None) -> list[str]:
    read = known() if read is None else read
    found = []
    for unit in sorted({p.name for d in FOLDERS for p in (root / d).glob("*.socket")} | set(ROOT_ONLY)):
        text = text_of(unit, root)
        mode, where = socket(text or "")
        if unit in ROOT_ONLY:
            if text is None:
                found.append(f"{unit} is not there any more, or is switched off: read what took its place, then take it out of ROOT_ONLY and its drop-in out of the image")
            elif (mode, where) != (0o600, [ROOT_ONLY[unit]]):
                found.append(f"{unit} has the mode {mode:04o} and listens at {', '.join(where) or 'nothing'}: only root may ask it (50-tgos-root-only.conf), and it was at {ROOT_ONLY[unit]}")
            continue
        open_ones = [w for w in where if not w.startswith(("/", "%")) or mode & 0o002]
        state = "on" if on(unit, root) else "off"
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
        print(f"sockets-check: only root may ask {', '.join(u.removesuffix('.socket') for u in ROOT_ONLY)}, and every other socket of the base that is open to programs was read")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
