"""Look inside archives for personal data, without ever changing them.

Used by tools/redact.py (which is given the names to look for) and by tests/test_archive_privacy.py (which looks for kinds of
data: other people's home paths, e-mail addresses, MAC addresses, disk ids, certificates, tar owner names).

What is read, with the standard library only: tar in every compression `tarfile` reads (gzip, xz, bz2) and uncompressed, zip,
and single-stream .gz, .xz and .bz2 files. A .zst file is read only if the Python in use has `compression.zstd` (3.14 and
later); else it is reported as "not read". The kind of a file comes from its first bytes, never from its name. Looked at:
member names, link targets, tar owner names (uname, gname) and numeric owners, pax header keys and values, zip comments, the
gzip header's name and comment, and the content of every member (and of a single stream). Content is also read as
UTF-16, the text that Windows tools write (Windows PowerShell 5.1's `>`, `.reg` exports, event logs, UEFI variable names), where
ASCII-only checks see a zero byte between letters: a file with a byte order mark whole, else every run of at least four
printable ASCII characters (`utf16_text`). Nested archives are read one level
deep: an archive inside an archive is read, an archive inside that is reported as "not read". Reading is bounded: at most
MAX_BYTES decompressed bytes and MAX_MEMBERS members per archive (nested ones count against the outer one); beyond that the
archive is reported as "not read: too large" so that a decompression bomb cannot hang the check.

Archives are only ever reported on, never rewritten (the reason is here and in E-157): a rewritten tar
has new checksums and times, and a rewrite hides what the owner has to learn, namely that the tool which made the archive wrote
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
import tarfile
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

# a path inside a tar or zip has lost its leading slash, so for names, link targets and header values the folder may start the string
_HOME_REL = re.compile(rb"^(?:\./)?(?:var/home/|home/|Users/)([A-Za-z0-9._-]+)")
_HOME = re.compile(rb"(?:/home/|/var/home/|/Users/|[A-Za-z]:\\Users\\)([A-Za-z0-9._-]+)")
GENERIC = [
    ("e-mail address", re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("MAC address", re.compile(rb"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])")),
    ("disk id", re.compile(rb"(?<![A-Za-z0-9])(?:ata-[A-Za-z0-9_]|wwn-0x|nvme-eui\.[0-9a-f]|usb-[^\s/\"']{4,}-0:0)")),
    ("certificate", re.compile(rb"BEGIN (?:TRUSTED )?CERTIFICATE")),
]
# e-mail addresses of these made-up domains are test values and placeholders, not people
_EMAIL_OK = re.compile(rb"@(?:example\.(?:org|com|net)|[A-Za-z0-9.-]*\.invalid|users\.noreply\.github\.com|anthropic\.com)$", re.I)


_U16LE_RUN = re.compile(rb"(?:[\t\n\r\x20-\x7e]\x00){4,}")
_U16BE_RUN = re.compile(rb"(?:\x00[\t\n\r\x20-\x7e]){4,}")


def utf16_text(data: bytes) -> bytes:
    """The UTF-16 text in data, as UTF-8 bytes; b"" if there is none.

    With a byte order mark the whole file is decoded. Else the runs of at least four printable ASCII characters, little and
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
            if any(m.group(1) != b"user" for m in found):
                out.append("home path of someone else")
            if text:
                for label, rx in GENERIC:
                    for m in rx.finditer(data):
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
    return None


def kind_of_file(path) -> str | None:
    try:
        with open(path, "rb") as f:
            return sniff(f.read(512))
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


def _gzip_header(where, raw_head: bytes, ctx):
    d = raw_head
    if len(d) < 10:
        return
    flags, pos = d[3], 10
    if flags & 4:
        if len(d) < pos + 2:
            return
        pos += 2 + int.from_bytes(d[pos:pos + 2], "little")
    for bit, what in ((8, "gzip header name"), (16, "gzip header comment")):
        if flags & bit:
            end = d.find(b"\0", pos)
            if end < 0:
                return
            ctx.check(where, what, d[pos:end], path=True)
            pos = end + 1


def _scan(open_raw, kind, where, ctx, depth):
    """open_raw() returns a fresh binary file of the raw bytes. Fills ctx.res."""
    if kind == "zip":
        return _scan_zip(open_raw, where, ctx, depth)
    if kind == "tar":
        with open_raw() as raw:
            return _scan_tar(raw, where, ctx, depth)
    # single compressed stream, maybe a tar inside
    with open_raw() as raw:
        head = raw.read(4096)
    if kind == "gz":
        _gzip_header(where, head, ctx)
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
    sub = sniff(data[:512])
    if sub is not None:
        if depth >= 1:
            ctx.res.not_read.append((where, "an archive nested deeper than one level"))
        else:
            _scan(lambda d=data: io.BytesIO(d), sub, where + " > nested archive", ctx, depth + 1)
        return
    ctx.check(where, kind, data, text=b"\0" not in data[:8000])
    u16 = utf16_text(data)
    if u16:
        ctx.check(where, kind + " read as UTF-16", u16)


def _scan_tar(fileobj, where, ctx, depth, mode="r:"):
    tf = tarfile.open(fileobj=fileobj, mode=mode)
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
    except (tarfile.TarError, zipfile.BadZipFile, EOFError, OSError, lzma.LZMAError, ValueError, NotImplementedError) as e:
        ctx.res.not_read.append((where, f"damaged or unreadable ({type(e).__name__})"))
    return ctx.res
