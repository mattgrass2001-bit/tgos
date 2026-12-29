"""TGOS's initramfs as built (D-115, E-268): read its cpio archives and say whether the dracut module tgos-pin is in it whole.

dracut runs a module's install() and goes on when a file cannot be installed: `inst_simple` of a missing file, a `chmod` or
a `systemctl add-wants` that fails only write a line to its log. An initramfs without the pin's measurement, its IOMMU lock
or its crash restart would still boot, and nothing would say so before a lab run. The image build (image/build/build.sh
section 7c) reads the initramfs it has just made with `pin_problems` and stops on any problem.

The reader knows the cpio "newc" format that dracut writes (an uncompressed early part, then the main part, compressed with
zstd, xz or gzip, or not). It executes nothing from the archive and keeps only the files the check reads.
"""

from __future__ import annotations

import lzma
import os
import re
import subprocess
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable

MODULE = "usr/lib/dracut/modules.d/99tgos-pin"          # the module's own files, in the image
UNITS = "usr/lib/systemd/system"
_SCRIPTS = ("measure-deployment", "pin-config", "pcr-cap", "rawio-lock", "initrd-smart", "panic-restart", "read-settings", "keep-blacklist", "cannot-measure")
_SERVICES = ("measure-deployment", "pin-config", "rawio-lock", "memory-guard", "initrd-smart", "panic-restart",
             "keep-blacklist")

# What module-setup.sh's install() puts into the initramfs: path in the initramfs -> (the module's file, mode or None).
# tests/test_initramfs_contents.py reads module-setup.sh and fails when the two lists differ.
FILES: dict[str, tuple[str, int | None]] = {
    **{f"usr/libexec/tgos-{n}": (f"tgos-{n}.sh", 0o755) for n in _SCRIPTS},
    **{f"{UNITS}/tgos-{n}.service": (f"tgos-{n}.service", None) for n in _SERVICES},
    f"{UNITS}/systemd-pcrphase-initrd.service.d/tgos-protected.conf": ("tgos-pcrphase-initrd.conf", None),
    "usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf": ("tgos-crash-reboot.conf", None),
    **{f"{UNITS}/{u}.service.d/tgos-pcr-cap.conf": ("tgos-pcr-cap.conf", None)
       for u in ("emergency", "rescue", "dracut-emergency")},
    **{f"{UNITS}/{u}.device.d/tgos-wait.conf": ("tgos-tpm-wait.conf", None) for u in ("dev-tpm0", "dev-tpmrm0")},
    "usr/lib/ostree/prepare-root.conf": ("prepare-root-initrd.conf", 0o644),
    "etc/nsswitch.conf": ("tgos-nsswitch.conf", None),
}
# systemctl --root add-wants TARGET UNIT, as install() calls it.
WANTS: tuple[tuple[str, str], ...] = (
    ("initrd-root-fs.target", "tgos-pin-config.service"),
    ("initrd.target", "tgos-measure-deployment.service"),
    ("sysinit.target", "tgos-rawio-lock.service"),
    ("sysinit.target", "tgos-memory-guard.service"),
    ("sysinit.target", "tgos-initrd-smart.service"),
    ("sysinit.target", "tgos-panic-restart.service"),
    ("sysinit.target", "tgos-keep-blacklist.service"),
)
# The base's units that the module changes with a drop-in or needs: each must be the base's file under usr/lib, and no
# drop-in but the module's own may change them, nor the module's units (review RI8-1, RI8-2).
BASE_UNITS = ("emergency.service", "rescue.service", "dracut-emergency.service", "systemd-pcrphase-initrd.service",
              "ostree-prepare-root.service")
# The base's start links that the pin needs: systemd's barrier in PCR 11, and ostree's mount of the deployment.
BASE_WANTS: tuple[tuple[str, str], ...] = (
    ("initrd.target", "systemd-pcrphase-initrd.service"),
    ("initrd-root-fs.target", "ostree-prepare-root.service"),
)
# The targets that start them, kept like the base's units (second review, "not covered").
TARGETS = tuple(sorted({t for t, _ in WANTS + BASE_WANTS}))
# The programs the module's scripts run (its check() and inst_multiple), `false` through modprobe; their interpreters are read from the scripts.
PROGRAMS = ("sha256sum", "readlink", "lsattr", "sleep", "systemctl", "smartctl", "find", "timeout", "mount", "umount", "false",
            "blockdev", "plymouth", "systemd-pcrextend", "tgos-memory-guard")
# Programs the scripts run that the module leaves to dracut's base modules (review RI8-6).
BASE_PROGRAMS = ("mkdir", "cat", "mv", "rm")
_PROGRAM_DIRS = ("usr/bin", "usr/sbin", "bin", "sbin", "usr/lib/systemd", "usr/libexec/tgos")
# The base's /etc copy would win over the initrd's usr/lib file, and install() removes it.
ABSENT = ("etc/ostree/prepare-root.conf",)
# What tgos-crash-reboot.conf sets, and what the initrd's systemd must end up with (E-262). systemd v262 also reads the
# older CrashReboot= (a boolean) into CrashAction (review RI8-4).
MANAGER = {"CrashAction": "reboot", "CrashShell": "no"}
_CRASH_ACTIONS = ("freeze", "reboot", "poweroff")
_TRUE, _FALSE = ("1", "yes", "y", "true", "t", "on"), ("0", "no", "n", "false", "f", "off")
# Where systemd v262 reads unit files (src/shared/path-lookup.c, the system manager's list) and its own configuration,
# by priority: the first wins for one name. In the initrd only the module's and the base's directories hold files.
_UNIT_DIRS = ("etc/systemd/system.control", "run/systemd/system.control", "run/systemd/transient",
              "run/systemd/generator.early", "etc/systemd/system", "etc/systemd/system.attached", "run/systemd/system",
              "run/systemd/system.attached", "run/systemd/generator", "usr/local/lib/systemd/system", UNITS,
              "run/systemd/generator.late")
_CONF_DIRS = ("etc/systemd/system.conf.d", "run/systemd/system.conf.d", "usr/local/lib/systemd/system.conf.d",
              "usr/lib/systemd/system.conf.d")
_MAIN_CONF = ("etc/systemd/system.conf", "run/systemd/system.conf", "usr/local/lib/systemd/system.conf",
              "usr/lib/systemd/system.conf")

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


_LINK_HOPS = 16


def resolve(entries: dict[str, Entry], path: str) -> str | None:
    """`path` with every link in it followed inside the tree, as the initrd sees it (an absolute target from the tree's
    root, a relative one from the link's directory); None after too many links."""
    todo, done, hops = [x for x in path.strip("/").split("/") if x not in ("", ".")], [], 0
    while todo:
        part = todo.pop(0)
        if part == "..":
            if done:
                done.pop()
            continue
        here = "/".join(done + [part])
        e = entries.get(here)
        if e is not None and e.kind == "link" and e.data is not None:
            hops += 1
            if hops > _LINK_HOPS:
                return None
            target = e.data.decode("utf-8", "replace")
            if target.startswith("/"):
                done = []
            todo = [x for x in target.split("/") if x not in ("", ".")] + todo
            continue
        done.append(part)
    return "/".join(done)


def _read_exact(f: BinaryIO, n: int, what: str) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = f.read(n - len(out))
        if not chunk:
            raise ValueError(f"the archive ends inside {what}")
        out += chunk
    return bytes(out)


def _skip(f: BinaryIO, n: int, what: str) -> None:
    while n > 0:
        chunk = f.read(min(n, 1 << 20))
        if not chunk:
            raise ValueError(f"the archive ends inside {what}")
        n -= len(chunk)


def read_cpio(f: BinaryIO, entries: dict[str, Entry], keep: Callable[[str], bool] = wanted) -> int:
    """Read one newc archive from `f` into `entries` (a later entry of a name replaces an earlier one); return the bytes
    read, up to and with the trailer's padding."""
    pos = 0
    links: dict[int, tuple[int, list[str]]] = {}
    while True:
        head = _read_exact(f, 110, f"the header at byte {pos}")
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
        name = _read_exact(f, namesize + name_pad, f"the name at byte {pos}")[:namesize - 1].decode("utf-8", "replace")
        pos += 110 + namesize + name_pad
        data_pad = (-size) % 4
        if name == "TRAILER!!!":
            _skip(f, size + data_pad, "the trailer")
            for lmode, names in links.values():               # hard links whose last name never came with bytes
                for other in names:
                    entries[other] = Entry(lmode, b"" if keep(other) else None)
            return pos + size + data_pad
        name = name[2:] if name.startswith("./") else name.lstrip("/")
        kind = mode & _S_IFMT
        linked = links.get(ino, (mode, []))[1] if kind == _S_IFREG and nlink > 1 else []
        if kind == _S_IFLNK or (kind == _S_IFREG and size <= MAX_KEPT and any(map(keep, [name, *linked]))):
            data = _read_exact(f, size, "/" + name)
            _skip(f, data_pad, "/" + name)
        else:
            data = None
            _skip(f, size + data_pad, "/" + name)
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


def _zstd():
    """Python's own zstd module (3.14), or None: then the zstd program reads the part."""
    try:
        from compression import zstd
    except ImportError:
        return None
    return zstd


_MAGIC = {"gzip": b"\x1f\x8b", "xz": b"\xfd7zXZ\x00", "zstd": b"\x28\xb5\x2f\xfd"}


class _Part:
    """A compressed part, read with decompressor objects so that its end in the file is known. Streams of the same kind
    that follow each other directly are read as one (as gzip, xz and zstd do). After the last one, `rest()` reads what
    the file holds after the part: the kernel would unpack it too (second review N5)."""

    def __init__(self, f: BinaryIO, kind: str) -> None:
        self.f, self.kind, self.out, self.tail, self.moved = f, kind, b"", b"", False
        self.dec = self._new()

    def _new(self):
        if self.kind == "gzip":
            return zlib.decompressobj(31)
        if self.kind == "xz":
            return lzma.LZMADecompressor(lzma.FORMAT_XZ)
        return _zstd().ZstdDecompressor()

    def _input(self) -> bytes:
        data, self.tail = self.tail or self.f.read(1 << 16), b""
        if not data:
            raise EOFError("the file ends inside the compressed part")
        return data

    def _step(self, want: int) -> bytes:
        d = self.dec
        if d.eof:                                           # the stream ended: does another one of the same kind follow?
            if not self.moved:
                self.tail, self.moved = d.unused_data + self.tail, True
            if len(self.tail) < 6:
                self.tail += self.f.read(6)
            if not self.tail.startswith(_MAGIC[self.kind]):
                return b""
            self.dec, self.moved = self._new(), False
            d = self.dec
        if self.kind == "gzip":
            return d.decompress(d.unconsumed_tail or self._input(), want)
        return d.decompress(self._input() if d.needs_input else b"", want)

    def read(self, n: int) -> bytes:
        while len(self.out) < n:
            got = self._step(n - len(self.out))
            if not got and self.dec.eof and not self.tail.startswith(_MAGIC[self.kind]):
                break
            self.out += got
        out, self.out = self.out[:n], self.out[n:]
        return out

    def rest(self):
        """The file's bytes after the part, in pieces."""
        first = self.tail if self.moved else (self.dec.unused_data if self.dec.eof else b"") + self.tail
        if first:
            yield first
        while chunk := self.f.read(1 << 20):
            yield chunk


def _decompressed(magic: bytes, f: BinaryIO) -> tuple[str, BinaryIO, Callable[[], None], Callable[[], object]]:
    """A reader of the compressed part that starts at `f`'s position, what to call when it has been read, and the bytes
    of the file after the part (none where the zstd program reads it: it refuses anything but zstd data itself)."""
    kind = next((k for k, m in _MAGIC.items() if magic.startswith(m)), None)
    if kind is None:
        raise ValueError(f"unknown data: {magic[:6].hex()}")
    if kind != "zstd" or _zstd() is not None:
        part = _Part(f, kind)
        return kind, part, lambda: None, part.rest
    # The program reads the file descriptor itself: put its position where the part starts (a buffered seek may leave it
    # further on).
    os.lseek(f.fileno(), f.tell(), os.SEEK_SET)
    proc = subprocess.Popen(["zstd", "-dcq"], stdin=f.fileno(), stdout=subprocess.PIPE)

    def done() -> None:
        proc.stdout.close()
        if proc.wait() != 0:
            raise ValueError(f"zstd exited with {proc.returncode}")
    return kind, proc.stdout, done, lambda: ()


def read(path: Path, keep: Callable[[str], bool] = wanted) -> tuple[dict[str, Entry], list[str]]:
    """The initramfs at `path` as one tree (a later part's entry replaces an earlier one's, as the kernel unpacks them),
    and the parts it read, in order: dracut writes uncompressed parts first (the early microcode), then one part that
    may be compressed, and nothing after it."""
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
            kind, stream, done, rest = _decompressed(magic, f)
            try:
                read_cpio(stream, entries, keep)
                # The rest of the part, to its end: a damaged end is found, and the zstd program is not cut off while it
                # writes (review RI8-7). dracut pads the archive with zeros; the kernel would unpack anything else.
                while chunk := stream.read(1 << 20):
                    if chunk.strip(b"\0"):
                        raise ValueError(f"the {kind} part holds more than one archive")
                done()
                for chunk in rest():
                    if chunk.strip(b"\0"):
                        raise ValueError(f"the file holds more after the {kind} part")
            except ValueError:
                raise
            except Exception as exc:                            # EOFError, zlib.error, lzma.LZMAError, ZstdError ...
                raise ValueError(f"the {kind} part cannot be read: {type(exc).__name__}: {exc}") from None
            parts.append(kind)
            return entries, parts


def _manager_settings(text: str) -> list[tuple[str, str]]:
    """The [Manager] assignments of one file, in order, for MANAGER's keys, normalized as systemd v262 parses them;
    a value systemd would refuse is left out (it keeps the earlier setting)."""
    out, section, carried = [], None, ""
    for line in text.removeprefix("\ufeff").splitlines() + [""]:     # a continued last line counts too
        if line.lstrip()[:1] in ("#", ";"):                  # a comment, also inside a continued line
            continue
        escaped = False
        for c in line:
            escaped = not escaped if c == "\\" else False
        if escaped:                                          # a line that ends in one backslash goes on in the next
            carried += line[:-1] + " "
            continue
        s, carried = (carried + line).strip(), ""
        if not s:
            continue
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1]
            continue
        if section != "Manager" or "=" not in s:
            continue
        k, v = (x.strip() for x in s.split("=", 1))
        low = v.lower()
        if k == "CrashAction" and v in _CRASH_ACTIONS + ("",):           # names as written; empty is the default
            out.append(("CrashAction", v or "freeze"))
        elif k == "CrashReboot" and low in _TRUE + _FALSE + ("",):
            out.append(("CrashAction", "freeze" if low in _FALSE else "reboot"))
        elif k == "CrashShell" and low in _TRUE + _FALSE:
            out.append(("CrashShell", "no" if low in _FALSE else "yes"))
    return out


def manager_settings(entries: dict[str, Entry]) -> tuple[dict[str, str], list[str], list[str]]:
    """What the initrd's systemd reads for MANAGER's keys, in its order: the main file (the first directory of
    _MAIN_CONF that has one), then every system.conf.d file by its name (for one name the first directory of _CONF_DIRS
    wins, and a link to /dev/null hides it). Returns the result, the files that set the keys, and problems: a file the
    check could not read, which systemd would."""
    found: dict[str, str] = {}
    sources: list[str] = []
    problems: list[str] = []
    order = [p for p in _MAIN_CONF if p in entries][:1]
    names = sorted({n.rsplit("/", 1)[1] for n in entries for d in _CONF_DIRS
                    if n.startswith(d + "/") and n.endswith(".conf") and "/" not in n[len(d) + 1:]})
    order += [next(f"{d}/{name}" for d in _CONF_DIRS if f"{d}/{name}" in entries) for name in names]
    for path in order:
        real = resolve(entries, path)
        if real == "dev/null":
            # systemd v262 opens each file as a regular file before it reads any (conf-parser.c, CHASE_MUST_BE_REGULAR):
            # a masked one may stop it from reading all of them (second review N4).
            problems.append(f"/{path} leads to /dev/null: systemd may then read none of its configuration files")
            continue
        e = entries.get(real) if real is not None else None
        if e is None or e.kind != "file" or e.data is None:
            problems.append(f"/{path} leads to {('/' + real) if real else 'a loop of links'}, which systemd reads and this "
                            "check cannot")
            continue
        hit = _manager_settings(e.data.decode("utf-8", "replace"))
        if hit:
            found.update(hit)
            sources.append(path + ": " + ", ".join(f"{k}={v}" for k, v in hit))
    return found, sources, problems


def _dropin_dirs(unit: str) -> list[str]:
    """The drop-in directories systemd v262 reads for `unit`: its own, one per prefix ending in a dash, and its type's."""
    stem, suffix = unit.rsplit(".", 1)
    pieces = stem.split("-")
    return ([f"{unit}.d"] + [f"{'-'.join(pieces[:k])}-.{suffix}.d" for k in range(1, len(pieces))] + [f"{suffix}.d"])


def _start_link_problem(entries: dict[str, Entry], target: str, unit: str) -> str | None:
    """The link of the highest directory wins for one name (a link to /dev/null there hides a lower one)."""
    for d in _UNIT_DIRS:
        name = f"{d}/{target}.wants/{unit}"
        if name in entries:
            real = resolve(entries, name)
            if (entries[name].kind != "link" or real is None or real.rsplit("/", 1)[-1] != unit
                    or entries.get(real) is None):
                return f"/{name} does not lead to {unit}: {target} would not start it"
            return None
    return f"no link {target}.wants/{unit}: {target} would not start it"


def _program(entries: dict[str, Entry], path: str) -> bool:
    real = resolve(entries, path)
    return real is not None and entries.get(real) is not None and entries[real].kind == "file"


# What opens an encrypted disk with the TPM at the start (dracut's modules crypt and tpm2-tss, which the base always adds). systemd loads the libraries by name when it needs them, so nothing else
# misses them. Of the names in one group, systemd takes the first that is there (systemd 262, src/shared/crypto-util.c).
DISK_UNLOCK = (("usr/lib/systemd/systemd-cryptsetup",), ("usr/lib/systemd/system-generators/systemd-cryptsetup-generator",), ("usr/lib64/cryptsetup/libcryptsetup-token-systemd-tpm2.so",),
               ("usr/lib64/libcryptsetup.so.12",), ("usr/lib64/libcrypto.so.4", "usr/lib64/libcrypto.so.3"),
               ("usr/lib64/libtss2-esys.so.0",), ("usr/lib64/libtss2-mu.so.0",), ("usr/lib64/libtss2-rc.so.0",), ("usr/lib64/libtss2-tcti-device.so.0",))


def disk_unlock_problems(entries: dict[str, Entry]) -> list[str]:
    """What the initramfs lacks to open an encrypted disk with the TPM: `ujust setup-luks-tpm-unlock` counts on it and builds no initramfs of its own (D-269)."""
    return [f"/{' or /'.join(group)} is missing: an encrypted disk would not open with the TPM (D-269)" for group in DISK_UNLOCK if not any(_program(entries, path) for path in group)]


_MEASURE = "tgos-measure-deployment"
_STATE_WORD = re.compile(rb'^[^#]*"tgos-posture:v(?:[2-9]|[1-9][0-9]);lockdown=', re.M)      # a line that writes the word, no comment


def records_state(entries: dict[str, Entry]) -> bool:
    """Whether this initramfs holds TGOS's program that measures the PC's security state into PCR 11 (the posture word, version 2 or
    later, posture.py), and starts it. The base's own initramfs, which every release up to 0.1.8 booted, does not (D-331)."""
    program = entries.get(f"usr/libexec/{_MEASURE}")
    return (program is not None and program.kind == "file" and program.data is not None
            and _STATE_WORD.search(program.data) is not None
            and _start_link_problem(entries, "initrd.target", f"{_MEASURE}.service") is None)


def file_records_state(path: Path) -> bool:
    """records_state() of the initramfs at `path`. ValueError or OSError when this machine cannot read it: an error, not a no, because a
    list that says "records nothing" of a release's initrd refuses every PC that starts with it."""
    return records_state(read(path)[0])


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
    # Another name linked to a unit is an alias, and systemd reads the alias's drop-ins for the unit too.
    aliases: dict[str, list[str]] = {}
    for n, e in entries.items():
        d, _, name = n.rpartition("/")
        if d in _UNIT_DIRS and e.kind == "link":
            real = resolve(entries, n)
            if real and real.rsplit("/", 1)[-1] != name:
                aliases.setdefault(real.rsplit("/", 1)[-1], []).append(name)
    # A link where systemd looks for units, drop-ins, start links or its configuration: systemd follows it, and this
    # check reads names (second review N1). The published build has none.
    places = {"/".join(d.split("/")[:k]) for d in _UNIT_DIRS + _CONF_DIRS for k in range(1, d.count("/") + 2)}
    for n, e in sorted(entries.items()):
        d, _, name = n.rpartition("/")
        if e.kind == "link" and (n in places or (d in _UNIT_DIRS and name.endswith((".d", ".wants", ".requires")))):
            problems.append(f"/{n} is a link to {e.data.decode('utf-8', 'replace')}, where systemd reads a directory")
    for unit in ours + list(BASE_UNITS) + list(TARGETS):
        # A unit of the same name earlier in systemd's path, or a drop-in that is not the module's own, would change what
        # runs: a same-named /etc copy of the module's drop-in replaces it, a later one can reset ExecStartPre=.
        for d in _UNIT_DIRS[:_UNIT_DIRS.index(UNITS)]:
            if f"{d}/{unit}" in entries:
                problems.append(f"/{d}/{unit} replaces the unit {unit}")
        if unit not in ours:
            e = entries.get(f"{UNITS}/{unit}")
            if e is None or e.kind != "file" or e.data == b"":       # an empty unit file is a mask (second review N6)
                what = "missing" if e is None else "empty" if e.kind == "file" else "a " + e.kind
                problems.append(f"/{UNITS}/{unit} is {what}: the pin needs the base's unit")
        dirs = [f"{d}/{x}/" for d in _UNIT_DIRS for name in [unit, *aliases.get(unit, ())] for x in _dropin_dirs(name)]
        for n in sorted(entries):
            if any(n.startswith(x) for x in dirs) and n not in FILES and entries[n].kind != "dir":
                problems.append(f"/{n} changes the unit {unit}")
    for target, unit in WANTS + BASE_WANTS:
        p = _start_link_problem(entries, target, unit)
        if p:
            problems.append(p)
    for prog in PROGRAMS + BASE_PROGRAMS:
        if not any(_program(entries, f"{d}/{prog}") for d in _PROGRAM_DIRS):
            problems.append(f"the program {prog} is missing")
    for path, (src, mode) in sorted(FILES.items()):
        first = (module / src).read_bytes().split(b"\n", 1)[0]
        if mode == 0o755 and first.startswith(b"#!"):
            interp = first[2:].strip().split()[0].decode("utf-8", "replace")
            if not _program(entries, interp):
                problems.append(f"/{path} starts with {interp}, which is missing")
    for path in ABSENT:
        if path in entries:
            problems.append(f"/{path} is there: it would replace the initrd's own /usr/lib/ostree/prepare-root.conf")
    found, sources, unread = manager_settings(entries)
    problems += unread
    for key, want in MANAGER.items():
        if found.get(key) != want:
            problems.append(f"the initrd's systemd reads {key}={found.get(key, '(unset)')}, not {want}"
                            + (f" ({'; '.join(sources)})" if sources else ""))
    return problems
