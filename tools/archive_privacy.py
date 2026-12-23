"""Look inside archives for personal data, without ever changing them.

Used by tools/redact.py (which is given the names to look for) and by tests/test_archive_privacy.py (which looks for kinds of
data: other people's home paths, e-mail addresses, MAC addresses, disk ids, certificates, tar owner names).

What is read, with the standard library only: tar in every compression `tarfile` reads (gzip, xz, bz2) and uncompressed, also
several tars one after another; zip, also behind a stub (a self-extracting zip); and single-stream .gz, .xz and .bz2 files. A
.zst file is read only if the Python in use has `compression.zstd` (3.14 and later); else it is reported as "not read", as are
7z, rar, cpio, ar, lz4, lzo and cab files. The kind of a file comes from its contents, never from its name. Looked at: member
names, link targets, tar owner names (uname, gname) and numeric owners, pax header keys and values, zip comments and extra
fields, the name and comment in the header of every gzip member, and the content of every member (and of a single stream); in
a binary member the kinds of data are looked for in its runs of printable ASCII. Content is also read as UTF-16, the text that
Windows tools write (Windows PowerShell 5.1's `>`, `.reg` exports, event logs, UEFI variable names), where ASCII-only checks see
a zero byte between letters: a file with a byte order mark whole, else every run of at least three printable ASCII characters
(`utf16_text`). Nested archives are read one level deep: an archive inside an archive is read, an archive inside that is
reported as "not read", and so is a damaged inner archive, whose own bytes are then read as content. Reading is bounded: at
most MAX_BYTES decompressed bytes and MAX_MEMBERS members per archive (nested ones count against the outer one); beyond that
the archive is reported as "not read: too large" so that a decompression bomb cannot hang the check. The patterns are bounded
too, so a long run of letters costs linear time.

Archives are only ever reported on, never rewritten (the reason is here and in E-157): a rewritten tar
has new checksums and times, and a rewrite hides what the PC's user has to learn, namely that the tool which made the archive wrote
names into it. The fix is to redact the files and make the archive again:
`tar --owner=0 --group=0 --numeric-owner -cJf NAME.tar.xz ...` (or `--owner=user --group=user`).

A report names a place (archive, member number, kind of place) and the kind of hit, never the matched text.
"""
import bz2
import gzip
import io
import lzma
import os
import re
import stat
import tarfile
import zlib
import zipfile
from dataclasses import dataclass, field

MAX_BYTES = 256 * 1024 * 1024
MAX_MEMBERS = 100_000
FIX_HINT = ("fix: redact the files, then make the archive again with `tar --owner=0 --group=0 --numeric-owner -c...` "
            "(or `--owner=user --group=user`); archives are never rewritten by this tool")

# tar owner policy (generic mode). Names: "" (none), "root" and "user" (the project's placeholder). "nobody" is refused: it is
# a real account name on the machine that made the archive and nothing in the project needs it. A numeric id is judged only
# when there is no name: then it must be 0 or 1000 (root, or the first ordinary account that the placeholder stands for).
OWNER_NAMES = {"", "root", "user"}
OWNER_IDS = {0, 1000}

# A person's folder: Linux and macOS homes, the folder where a desktop mounts a person's drives, and Windows' Users folder with
# or without a drive letter (event logs write \Device\HarddiskVolume3\Users\...), with / or \ or JSON's \\, in any case.
# The name is everything up to the next separator, so a name that starts outside ASCII is found too (review AP-5).
_NAME = rb"([^\s/\\\x00\"'<>:;,|*?]+)"
_HOME = re.compile(rb"(?:/var/home/|/home/|/run/media/|/Users/|(?:[A-Za-z]:)?(?:\\{1,2}|/)Users(?:\\{1,2}|/))" + _NAME, re.I)
# a path inside a tar or zip has lost its leading slash, so for names, link targets and header values the folder may start the string
_HOME_REL = re.compile(rb"^(?:\./)?(?:var/home/|home/|run/media/|Users/)" + _NAME, re.I)
# names that are not a person: the project's placeholder, Windows' and macOS's own folders, and variables or placeholders
_HOME_OK = {b"user", b"public", b"default", b"default user", b"all users", b"shared", b"defaultapppool",
            b"linuxbrew"}  # Homebrew's own fixed place on Linux, /home/linuxbrew/.linuxbrew; Bazzite's files name it
_HOME_OK_START = (b"$", b"%", b"<", b"{", b"*")
# Every repetition is bounded so that a long run of letters costs linear time (review AP-4: 100,000 letters took 7.9 s).
# The kernel's NVMe modules and Fedora's package nvme-cli are in every list of modules or packages. Only the whole word is let
# through, so the name of a disk that begins with one of them is still found.
_NVME_WORDS = rb"(?:(?:fabrics|fc|fcloop|loop|rdma|tcp)\.ko|cli)(?![A-Za-z0-9_-])"
GENERIC = [
    ("e-mail address", re.compile(rb"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,8}\.[A-Za-z]{2,24}(?![A-Za-z])")),
    ("MAC address", re.compile(rb"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])")),
    # by-id names that carry a serial number; QEMU's own disks (scsi-0QEMU_...) are not a person's
    ("disk id", re.compile(rb"(?<![A-Za-z0-9])(?:ata-[A-Za-z0-9_]|wwn-0x|nvme-eui\.[0-9a-f]|nvme-(?!eui|" + _NVME_WORDS + rb")[A-Za-z][A-Za-z0-9]|"
                           rb"scsi-(?:[0-9](?!QEMU_)|SATA_)[A-Za-z0-9]|usb-[^\s/\"']{4,128}-0:0)")),
    ("certificate", re.compile(rb"BEGIN (?:TRUSTED )?CERTIFICATE")),
    ("private key or PGP block", re.compile(rb"BEGIN (?:[A-Z0-9]{1,16} ){0,3}PRIVATE KEY|BEGIN PGP ")),
]
_ASCII_RUN = re.compile(rb"[\t\n\r\x20-\x7e]{4,}")
# e-mail addresses of these made-up domains are test values and placeholders, not people
_EMAIL_OK = re.compile(rb"@(?:example\.(?:org|com|net)|[A-Za-z0-9.-]*\.invalid|users\.noreply\.github\.com|anthropic\.com)$|"
                       rb"^secalert@redhat\.com$", re.I)  # Red Hat's address in its Secure Boot certificates, in every event log


# three characters, because tools/redact.py accepts names of three letters (review AP-9)
_U16LE_RUN = re.compile(rb"(?:[\t\n\r\x20-\x7e]\x00){3,}")
_U16BE_RUN = re.compile(rb"(?:\x00[\t\n\r\x20-\x7e]){3,}")


def utf16_text(data: bytes) -> bytes:
    """The UTF-16 text in data, as UTF-8 bytes; b"" if there is none.

    With a byte order mark the whole file is decoded. Else the runs of at least three printable ASCII characters, little and
    big endian, are joined by newlines: that finds a name in a UTF-16 file without a mark and in the strings of a binary file
    (a UEFI event log, a crash dump). A letter outside ASCII ends a run there, so a name with one is found only up to it.
    """
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        enc = "utf-16-le" if data[:2] == b"\xff\xfe" else "utf-16-be"
        return data[2:].decode(enc, "replace").encode("utf-8")
    if b"\0" not in data:
        return b""
    runs = [m.group(0).decode("utf-16-le") for m in _U16LE_RUN.finditer(data)]
    runs += [m.group(0).decode("utf-16-be") for m in _U16BE_RUN.finditer(data)]
    return "\n".join(runs).encode("ascii")


class TooLarge(Exception):
    pass


UNREADABLE = (tarfile.TarError, zipfile.BadZipFile, EOFError, OSError, lzma.LZMAError, zlib.error, ValueError,
              NotImplementedError)


class Rules:
    """What counts as a hit. `names`: compiled byte patterns (redact mode). `generic`: look for kinds of data (test mode)."""

    def __init__(self, names=(), generic=False):
        self.names = list(names)
        self.generic = generic

    def hits(self, data: bytes, text: bool = True, path: bool = False) -> list[str]:
        out = []
        if self.names and any(r.search(data) for r in self.names):
            out.append("listed name")
        if self.generic:
            found = list(_HOME.finditer(data)) + (list(_HOME_REL.finditer(data)) if path else [])
            if any(m.group(1).lower() not in _HOME_OK and not m.group(1).startswith(_HOME_OK_START) for m in found):
                out.append("home path of someone else")
            # a binary file's text is its runs of printable ASCII (review AP-6: before, a binary member was not looked at)
            strings = data if text else b"\n".join(_ASCII_RUN.findall(data))
            if strings:
                for label, rx in GENERIC:
                    for m in rx.finditer(strings):
                        if label == "e-mail address" and _EMAIL_OK.search(m.group(0)):
                            continue
                        out.append(label)
                        break
        return out


@dataclass
class Result:
    hits: list = field(default_factory=list)      # (where, kind)
    not_read: list = field(default_factory=list)  # (where, reason)


class _Ctx:
    def __init__(self, rules, max_bytes, max_members):
        self.rules, self.max_bytes, self.max_members = rules, max_bytes, max_members
        self.used = self.members = 0
        self.res = Result()

    def spend(self, n):
        self.used += n
        if self.used > self.max_bytes:
            raise TooLarge("decompressed data over the limit")

    def member(self):
        self.members += 1
        if self.members > self.max_members:
            raise TooLarge("more members than the limit")

    def check(self, where, kind, data, text=True, path=False):
        for label in self.rules.hits(data, text, path):
            self.res.hits.append((where, f"{kind}: {label}"))


class _Counting(io.RawIOBase):
    """Reads from a decompressor and charges every byte against the budget."""

    def __init__(self, f, ctx):
        self.f, self.ctx = f, ctx

    def readable(self):
        return True

    def readinto(self, b):
        d = self.f.read(len(b))
        self.ctx.spend(len(d))
        b[:len(d)] = d
        return len(d)


def sniff(head: bytes) -> str | None:
    if head[:2] == b"\x1f\x8b":
        return "gz"
    if head[:6] == b"\xfd7zXZ\x00":
        return "xz"
    if head[:3] == b"BZh":
        return "bz2"
    if head[:4] == b"\x28\xb5\x2f\xfd":
        return "zst"
    if head[:2] == b"PK" and head[2:4] in (b"\x03\x04", b"\x05\x06", b"\x07\x08"):
        return "zip"
    if len(head) >= 262 and head[257:262] == b"ustar":
        return "tar"
    for magic, kind in _FOREIGN:
        if head.startswith(magic):
            return kind
    return None


# archive kinds that the standard library cannot read: reported as "not read", never passed as a plain file (review AP-2)
_FOREIGN = ((b"7z\xbc\xaf\x27\x1c", "7z"), (b"Rar!\x1a\x07", "rar"), (b"070701", "cpio"), (b"070702", "cpio"),
            (b"070707", "cpio"), (b"\xc7\x71", "cpio"), (b"!<arch>\n", "ar"), (b"\x04\x22\x4d\x18", "lz4"),
            (b"MSCF\0\0\0\0", "cab"), (b"\x89LZO\0", "lzo"))
FOREIGN = {k for _, k in _FOREIGN}


def _is_zip(f) -> bool:
    """A zip that does not start with its first entry (a self-extracting stub before it) is found by its end record."""
    try:
        return zipfile.is_zipfile(f)
    except (OSError, ValueError):
        return False


def kind_of_file(path) -> str | None:
    """None for a plain file. Never opens anything but a regular file (a FIFO would block the read)."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None
        with open(path, "rb") as f:
            return sniff(f.read(512)) or ("zip" if _is_zip(f) else None)
    except OSError:
        return None


def _decompressor(kind, raw):
    if kind == "gz":
        return gzip.GzipFile(fileobj=raw)
    if kind == "xz":
        return lzma.LZMAFile(raw)
    if kind == "bz2":
        return bz2.BZ2File(raw)
    if kind == "zst":
        try:
            from compression import zstd  # Python 3.14
        except ImportError:
            return None
        return zstd.ZstdFile(raw)
    raise ValueError(kind)


def _gzip_headers(open_raw, where, ctx):
    """Check the name and comment in the header of every member of a gzip file (review AP-10: only the first member's, and
    only within its first 4096 bytes, were read). Decompresses each member to find the next one, within the byte budget."""
    with open_raw() as raw:
        d = raw.read(ctx.max_bytes + 1)
    pos, out, member = 0, 0, 0
    while d[pos:pos + 3] == b"\x1f\x8b\x08" and len(d) >= pos + 10:
        member += 1
        w = where if member == 1 else f"{where}: gzip member {member}"
        flags, p = d[pos + 3], pos + 10
        if flags & 4:
            p += 2 + int.from_bytes(d[p:p + 2], "little")
        for bit, what in ((8, "gzip header name"), (16, "gzip header comment")):
            if flags & bit:
                e = d.find(b"\0", p)
                if e < 0:
                    return
                ctx.check(w, what, d[p:e], path=True)
                p = e + 1
        if flags & 2:
            p += 2
        z = zlib.decompressobj(-15)
        rest = memoryview(d)[p:]
        while not z.eof and rest:
            take, rest = rest[:1 << 20], rest[1 << 20:]
            out += len(z.decompress(take, 1 << 20))
            while z.unconsumed_tail and not z.eof and out <= ctx.max_bytes:
                out += len(z.decompress(z.unconsumed_tail, 1 << 20))
            if out > ctx.max_bytes:
                return  # the content pass reports the file as too large
        if not z.eof:
            return
        pos = len(d) - len(z.unused_data) - len(rest) + 8
        while pos < len(d) and d[pos] == 0:  # zero padding after a member is allowed
            pos += 1


def _scan(open_raw, kind, where, ctx, depth):
    """open_raw() returns a fresh binary file of the raw bytes. Fills ctx.res."""
    if kind in FOREIGN:
        ctx.res.not_read.append((where, f"a {kind} archive, which this tool cannot read"))
        return
    if kind == "zip":
        return _scan_zip(open_raw, where, ctx, depth)
    if kind == "tar":
        with open_raw() as raw:
            return _scan_tar(raw, where, ctx, depth)
    # single compressed stream, maybe a tar inside
    if kind == "gz":
        _gzip_headers(open_raw, where, ctx)
    with open_raw() as raw:
        d = _decompressor(kind, raw)
        if d is None:
            ctx.res.not_read.append((where, "this Python cannot read .zst"))
            return
        inner = d.read(512)
        ctx.spend(len(inner))
    is_tar = sniff(inner) == "tar"
    with open_raw() as raw:
        d = _decompressor(kind, raw)
        stream = io.BufferedReader(_Counting(d, ctx), buffer_size=1 << 16)
        if is_tar:
            return _scan_tar(stream, where, ctx, depth, mode="r|")
        data = stream.read()
    _content(where, "content of the decompressed file", data, ctx, depth)


def _content(where, kind, data, ctx, depth):
    sub = sniff(data[:512]) or ("zip" if _is_zip(io.BytesIO(data)) else None)
    if sub is not None:
        if depth >= 1:
            ctx.res.not_read.append((where, "an archive nested deeper than one level"))
            return
        try:
            _scan(lambda d=data: io.BytesIO(d), sub, where + " > nested archive", ctx, depth + 1)
            return
        except UNREADABLE as e:
            # one damaged inner archive must not end the scan of the outer one (review AP-3); its own bytes are read below
            ctx.res.not_read.append((where + " > nested archive", f"damaged or unreadable ({type(e).__name__})"))
    ctx.check(where, kind, data, text=b"\0" not in data[:8000])
    u16 = utf16_text(data)
    if u16:
        ctx.check(where, kind + " read as UTF-16", u16)


def _scan_tar(fileobj, where, ctx, depth, mode="r:"):
    # ignore_zeros: read on past the two zero blocks that end a tar, so `cat a.tar b.tar` is read whole (review AP-1)
    tf = tarfile.open(fileobj=fileobj, mode=mode, ignore_zeros=True)
    n = 0
    for m in tf:
        n += 1
        ctx.member()
        w = f"{where}: member {n}"
        ctx.check(w, "member name", m.name.encode("utf-8", "surrogateescape"), path=True)
        if m.linkname:
            ctx.check(w, "link target", m.linkname.encode("utf-8", "surrogateescape"), path=True)
        ctx.check(w, "tar uname", m.uname.encode("utf-8", "surrogateescape"))
        ctx.check(w, "tar gname", m.gname.encode("utf-8", "surrogateescape"))
        if ctx.rules.generic:
            for what, val in (("uname", m.uname), ("gname", m.gname)):
                if val not in OWNER_NAMES:
                    ctx.res.hits.append((w, f"tar {what}: not one of {sorted(OWNER_NAMES)}"))
            for what, name, num in (("uid", m.uname, m.uid), ("gid", m.gname, m.gid)):
                if not name and num not in OWNER_IDS:
                    ctx.res.hits.append((w, f"tar {what}: nameless owner id not one of {sorted(OWNER_IDS)}"))
        for k, v in m.pax_headers.items():
            ctx.check(w, "pax header key", str(k).encode("utf-8", "surrogateescape"))
            ctx.check(w, "pax header value", str(v).encode("utf-8", "surrogateescape"), path=True)
        if m.isreg() and m.size:
            if m.size > ctx.max_bytes - ctx.used:
                raise TooLarge("member over the limit")
            data = tf.extractfile(m).read()
            if mode == "r:":
                ctx.spend(len(data))
            _content(w, "member content", data, ctx, depth)


def _scan_zip(open_raw, where, ctx, depth):
    with open_raw() as raw, zipfile.ZipFile(raw) as zf:
        ctx.check(where, "zip comment", zf.comment)
        for n, zi in enumerate(zf.infolist(), 1):
            ctx.member()
            w = f"{where}: member {n}"
            ctx.check(w, "member name", zi.filename.encode("utf-8", "surrogateescape"), path=True)
            ctx.check(w, "member comment", zi.comment)
            ctx.check(w, "zip extra field", zi.extra, text=False)  # Info-ZIP keeps a member's Unicode name here (AP-11)
            if zi.is_dir() or not zi.file_size:
                continue
            if zi.file_size > ctx.max_bytes - ctx.used:
                raise TooLarge("member over the limit")
            try:
                with zf.open(zi) as f:
                    data = f.read(ctx.max_bytes - ctx.used + 1)
            except RuntimeError:
                ctx.res.not_read.append((w, "encrypted member"))
                continue
            ctx.spend(len(data))
            _content(w, "member content", data, ctx, depth)


def scan_archive(path, rules, max_bytes=MAX_BYTES, max_members=MAX_MEMBERS, name=None) -> Result:
    """Scan one archive file. Returns a Result; never raises for a damaged or oversized archive and never writes."""
    path = str(path)
    where = name or os.path.basename(path)
    ctx = _Ctx(rules, max_bytes, max_members)
    kind = kind_of_file(path)
    if kind is None:
        return ctx.res
    try:
        _scan(lambda: open(path, "rb"), kind, where, ctx, 0)
    except TooLarge as e:
        ctx.res.not_read.append((where, f"too large, not read ({e})"))
    except UNREADABLE as e:
        ctx.res.not_read.append((where, f"damaged or unreadable ({type(e).__name__})"))
    return ctx.res
