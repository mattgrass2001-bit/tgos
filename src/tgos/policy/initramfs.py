"""TGOS's initramfs as built (D-115, E-268): read its cpio archives and say whether the dracut module tgos-pin is in it whole.

dracut runs a module's install() and goes on when a file cannot be installed: `inst_simple` of a missing file, a `chmod` or
a `systemctl add-wants` that fails only write a line to its log. An initramfs without the pin's measurement, its IOMMU lock
or its crash restart would still boot, and nothing would say so before a lab run. The image build (image/build/build.sh
section 7c) reads the initramfs it has just made with `pin_problems` and stops on any problem.

The reader knows the cpio "newc" format that dracut writes (an uncompressed early part, then the main part, compressed with
zstd, xz or gzip, or not). It executes nothing from the archive and keeps only the files the check reads.
"""

from __future__ import annotations

import gzip
import lzma
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable

MODULE = "usr/lib/dracut/modules.d/99tgos-pin"          # the module's own files, in the image
UNITS = "usr/lib/systemd/system"
_SCRIPTS = ("measure-deployment", "pin-config", "pcr-cap", "rawio-lock", "initrd-smart", "panic-restart")
_SERVICES = ("measure-deployment", "pin-config", "rawio-lock", "initrd-smart", "panic-restart")

# What module-setup.sh's install() puts into the initramfs: path in the initramfs -> (the module's file, mode or None).
# tests/test_initramfs_contents.py reads module-setup.sh and fails when the two lists differ.
FILES: dict[str, tuple[str, int | None]] = {
    **{f"usr/libexec/tgos-{n}": (f"tgos-{n}.sh", 0o755) for n in _SCRIPTS},
    **{f"{UNITS}/tgos-{n}.service": (f"tgos-{n}.service", None) for n in _SERVICES},
    f"{UNITS}/systemd-pcrphase-initrd.service.d/tgos-protected.conf": ("tgos-pcrphase-initrd.conf", None),
    "usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf": ("tgos-crash-reboot.conf", None),
    **{f"{UNITS}/{u}.service.d/tgos-pcr-cap.conf": ("tgos-pcr-cap.conf", None)
       for u in ("emergency", "rescue", "dracut-emergency")},
    "usr/lib/ostree/prepare-root.conf": ("prepare-root-initrd.conf", 0o644),
}
# systemctl --root add-wants TARGET UNIT, as install() calls it.
WANTS: tuple[tuple[str, str], ...] = (
    ("initrd-root-fs.target", "tgos-pin-config.service"),
    ("initrd.target", "tgos-measure-deployment.service"),
    ("sysinit.target", "tgos-rawio-lock.service"),
    ("sysinit.target", "tgos-initrd-smart.service"),
    ("sysinit.target", "tgos-panic-restart.service"),
)
# The programs the module's scripts run (its check() and inst_multiple).
PROGRAMS = ("sha256sum", "readlink", "lsattr", "sleep", "systemctl", "smartctl", "systemd-pcrextend")
_PROGRAM_DIRS = ("usr/bin", "usr/sbin", "bin", "sbin", "usr/lib/systemd")
# The base's /etc copy would win over the initrd's usr/lib file, and install() removes it.
ABSENT = ("etc/ostree/prepare-root.conf",)
# What tgos-crash-reboot.conf sets, and what the initrd's systemd must end up with (E-262).
MANAGER = {"CrashAction": "reboot", "CrashShell": "no"}
# Where systemd reads unit files and its own configuration, by priority (the first wins for one name).
_UNIT_DIRS = ("etc/systemd/system", "run/systemd/system", "usr/local/lib/systemd/system", "usr/lib/systemd/system")
_CONF_DIRS = ("etc/systemd/system.conf.d", "run/systemd/system.conf.d", "usr/local/lib/systemd/system.conf.d",
              "usr/lib/systemd/system.conf.d")
_MAIN_CONF = ("etc/systemd/system.conf", "usr/lib/systemd/system.conf")

MAX_ENTRIES = 500_000
MAX_KEPT = 4 << 20                                       # bytes of one file the check reads
_NEWC = (b"070701", b"070702")
_S_IFMT, _S_IFREG, _S_IFLNK, _S_IFDIR = 0o170000, 0o100000, 0o120000, 0o040000


@dataclass(frozen=True)
class Entry:
    mode: int
    data: bytes | None          # a kept file's bytes or a link's target; None for a file the check does not read

    @property
    def kind(self) -> str:
        t = self.mode & _S_IFMT
        return {_S_IFREG: "file", _S_IFLNK: "link", _S_IFDIR: "dir"}.get(t, "other")


def wanted(name: str) -> bool:
    """The entries whose bytes the check reads: the module's files, units and their drop-ins, systemd's configuration."""
    return (name in FILES or name in ABSENT or name in _MAIN_CONF
            or name.startswith(("usr/libexec/tgos-", "etc/ostree/"))
            or any(name.startswith(d + "/") for d in _UNIT_DIRS + _CONF_DIRS))


def _read_exact(f: BinaryIO, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = f.read(n - len(out))
        if not chunk:
            raise ValueError("the archive ends in the middle of an entry")
        out += chunk
    return bytes(out)


def _skip(f: BinaryIO, n: int) -> None:
    while n > 0:
        chunk = f.read(min(n, 1 << 20))
        if not chunk:
            raise ValueError("the archive ends in the middle of an entry")
        n -= len(chunk)


def read_cpio(f: BinaryIO, entries: dict[str, Entry], keep: Callable[[str], bool] = wanted) -> int:
    """Read one newc archive from `f` into `entries` (a later entry of a name replaces an earlier one); return the bytes
    read, up to and with the trailer's padding."""
    pos = 0
    links: dict[int, tuple[int, list[str]]] = {}
    while True:
        head = _read_exact(f, 110)
        if head[:6] not in _NEWC:
            raise ValueError(f"no cpio header at byte {pos} of the archive")
        try:
            fields = [int(head[6 + 8 * k:14 + 8 * k], 16) for k in range(13)]
        except ValueError:
            raise ValueError(f"a cpio header at byte {pos} is not hexadecimal") from None
        ino, mode, nlink, size, namesize = fields[0], fields[1], fields[4], fields[6], fields[11]
        if namesize < 1 or namesize > 4096:
            raise ValueError(f"a cpio name at byte {pos} is {namesize} bytes long")
        name_pad = (-(110 + namesize)) % 4
        name = _read_exact(f, namesize + name_pad)[:namesize - 1].decode("utf-8", "replace")
        pos += 110 + namesize + name_pad
        data_pad = (-size) % 4
        if name == "TRAILER!!!":
            _skip(f, size + data_pad)
            for lmode, names in links.values():               # hard links whose last name never came with bytes
                for other in names:
                    entries[other] = Entry(lmode, b"" if keep(other) else None)
            return pos + size + data_pad
        name = name[2:] if name.startswith("./") else name.lstrip("/")
        kind = mode & _S_IFMT
        linked = links.get(ino, (mode, []))[1] if kind == _S_IFREG and nlink > 1 else []
        if kind == _S_IFLNK or (kind == _S_IFREG and size <= MAX_KEPT and any(map(keep, [name, *linked]))):
            data = _read_exact(f, size)
            _skip(f, data_pad)
        else:
            data = None
            _skip(f, size + data_pad)
        pos += size + data_pad
        if kind == _S_IFREG and nlink > 1:
            # newc keeps a hard-linked file's bytes on its last name only: the earlier names get them then.
            if not size:
                links[ino] = (mode, [*linked, name])
                continue
            links.pop(ino, None)
            for other in [*linked, name]:
                entries[other] = Entry(mode, data if keep(other) else None)
        else:
            entries[name] = Entry(mode, data)
        if len(entries) > MAX_ENTRIES:
            raise ValueError(f"more than {MAX_ENTRIES} entries")


def _decompressed(magic: bytes, f: BinaryIO) -> tuple[str, BinaryIO, Callable[[], None]]:
    """A reader of the compressed part that starts at `f`'s position."""
    if magic.startswith(b"\x1f\x8b"):
        g = gzip.GzipFile(fileobj=f)
        return "gzip", g, g.close
    if magic.startswith(b"\xfd7zXZ\x00"):
        x = lzma.LZMAFile(f)
        return "xz", x, x.close
    if magic.startswith(b"\x28\xb5\x2f\xfd"):
        try:
            from compression import zstd                      # Python 3.14
        except ImportError:
            # The program reads the file descriptor itself: put its position where the part starts (a buffered
            # seek may leave it further on).
            os.lseek(f.fileno(), f.tell(), os.SEEK_SET)
            proc = subprocess.Popen(["zstd", "-dcq"], stdin=f.fileno(), stdout=subprocess.PIPE)

            def done() -> None:
                proc.stdout.close()
                if proc.wait() != 0:
                    raise ValueError(f"zstd exited with {proc.returncode}")
            return "zstd", proc.stdout, done
        z = zstd.ZstdFile(f)
        return "zstd", z, z.close
    raise ValueError(f"unknown data: {magic[:6].hex()}")


def read(path: Path, keep: Callable[[str], bool] = wanted) -> tuple[dict[str, Entry], list[str]]:
    """The initramfs at `path` as one tree (a later part's entry replaces an earlier one's, as the kernel unpacks them),
    and the parts it read, in order: dracut writes uncompressed parts first (the early microcode), then one part that
    may be compressed."""
    entries: dict[str, Entry] = {}
    parts: list[str] = []
    with open(path, "rb") as f:
        offset = 0
        while True:
            f.seek(offset)
            chunk = f.read(4096)
            while chunk and not chunk.strip(b"\0"):
                offset += len(chunk)
                chunk = f.read(4096)
            if not chunk:
                return entries, parts
            offset += len(chunk) - len(chunk.lstrip(b"\0"))
            f.seek(offset)
            magic = f.read(6)
            f.seek(offset)
            if magic in _NEWC:
                offset += read_cpio(f, entries, keep)
                parts.append("plain")
                continue
            kind, stream, done = _decompressed(magic, f)
            try:
                read_cpio(stream, entries, keep)
            finally:
                done()
            parts.append(kind)
            return entries, parts


def _effective(entries: dict[str, Entry], dirs: tuple[str, ...], rel: str) -> tuple[str, Entry] | None:
    for d in dirs:
        e = entries.get(f"{d}/{rel}")
        if e is not None:
            return f"{d}/{rel}", e
    return None


def _manager_settings(text: str) -> dict[str, str]:
    out, section = {}, None
    for line in text.splitlines():
        s = line.strip()
        if not s or s[0] in "#;":
            continue
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1]
        elif section == "Manager" and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def manager_settings(entries: dict[str, Entry]) -> tuple[dict[str, str], list[str]]:
    """What the initrd's systemd reads for MANAGER's keys, in its order: the main file, then every system.conf.d file by
    its name (for one name the first directory of _CONF_DIRS wins); and the files that set them."""
    found: dict[str, str] = {}
    sources: list[str] = []
    order: list[tuple[str, Entry]] = []
    main = _effective(entries, ("etc/systemd", "usr/lib/systemd"), "system.conf")
    if main:
        order.append(main)
    names = sorted({n.rsplit("/", 1)[1] for n in entries for d in _CONF_DIRS
                    if n.startswith(d + "/") and n.endswith(".conf") and "/" not in n[len(d) + 1:]})
    for name in names:
        got = _effective(entries, _CONF_DIRS, name)
        if got:
            order.append(got)
    for path, e in order:
        if e.kind != "file" or e.data is None:
            continue
        s = _manager_settings(e.data.decode("utf-8", "replace"))
        hit = {k: s[k] for k in MANAGER if k in s}
        if hit:
            found.update(hit)
            sources.append(path + ": " + ", ".join(f"{k}={v}" for k, v in hit.items()))
    return found, sources


def pin_problems(entries: dict[str, Entry], module: Path) -> list[str]:
    """Why the initramfs read into `entries` does not hold the dracut module tgos-pin whole, as the module's files at
    `module` (the image's MODULE directory) have it. Empty when it does."""
    problems = []
    for path, (src, mode) in sorted(FILES.items()):
        e = entries.get(path)
        if e is None:
            problems.append(f"/{path} is missing")
        elif e.kind != "file":
            problems.append(f"/{path} is a {e.kind}, not the module's file {src}")
        elif e.data is None:
            problems.append(f"/{path} is larger than {MAX_KEPT} bytes, not the module's file {src}")
        elif e.data != (module / src).read_bytes():
            problems.append(f"/{path} differs from the module's file {src}")
        elif mode is not None and e.mode & 0o7777 != mode:
            problems.append(f"/{path} has mode {e.mode & 0o7777:04o}, not {mode:04o}")
    ours = sorted({u for _, u in WANTS} | {p.rsplit("/", 1)[1] for p in FILES if p.startswith(UNITS + "/tgos-")})
    for unit in ours:
        # A unit of the same name earlier in systemd's path, or a drop-in for it, would change what runs.
        for d in _UNIT_DIRS[:-1]:
            if f"{d}/{unit}" in entries:
                problems.append(f"/{d}/{unit} replaces the module's unit")
        stem, suffix = unit.rsplit(".", 1)
        dropins = [f"{unit}.d/"] + [f"{'-'.join(stem.split('-')[:k])}-.{suffix}.d/" for k in range(1, stem.count("-") + 1)]
        for n in entries:
            if any(n.startswith(f"{d}/{x}") for d in _UNIT_DIRS for x in dropins):
                problems.append(f"/{n} changes the module's unit")
    for target, unit in WANTS:
        links = [n for d in _UNIT_DIRS for n in [f"{d}/{target}.wants/{unit}"] if n in entries]
        good = [n for n in links if entries[n].kind == "link" and entries[n].data is not None
                and entries[n].data.decode("utf-8", "replace").rsplit("/", 1)[-1] == unit]
        if not good:
            problems.append(f"no link {target}.wants/{unit}: {target} would not start it")
    for prog in PROGRAMS:
        if not any(entries.get(f"{d}/{prog}") is not None and entries[f"{d}/{prog}"].kind == "file" for d in _PROGRAM_DIRS):
            problems.append(f"the program {prog} is missing")
    for path in ABSENT:
        if path in entries:
            problems.append(f"/{path} is there: it would replace the initrd's own /usr/lib/ostree/prepare-root.conf")
    found, sources = manager_settings(entries)
    for key, want in MANAGER.items():
        if found.get(key) != want:
            problems.append(f"the initrd's systemd reads {key}={found.get(key, '(unset)')}, not {want}"
                            + (f" ({'; '.join(sources)})" if sources else ""))
    return problems
