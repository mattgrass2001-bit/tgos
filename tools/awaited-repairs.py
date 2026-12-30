#!/usr/bin/env python3
"""Has a base brought a repair that TGOS waits for? It looks for the marks of each awaited repair in the files of a base (KI-782, D-626).

    python3 -I tools/awaited-repairs.py --root FOLDER

FOLDER is a Bazzite base, unpacked (`python3 -I tools/unpack-base.py FOLDER`) or mounted (`podman image mount`). TGOS starts the base's signed kernel unchanged, so a repair of the kernel reaches
TGOS only with a new base. Until then a person may have set something on their own PC, and that setting can go when the repair is there. So that nobody has to remember to look, the comparison of
a new base runs this tool (lab/compare-bases/compare.sh, section `awaited`), and tools/new-base.py names its output. Only unpacked bases were read so far: a mounted image, and with it that
section of the comparison, is **[UNTESTED]**.

AWAITED below is the list. A mark is a run of bytes in a file: the name of a function in a kernel module, the name of an option in a library. For each repair the tool says one of:

    ARRIVED      every part is in the base. The page that the line names says what to do now.
    PARTLY       one part is there and another is not. One part alone repairs nothing for a game. (A part under other names than the marks is not seen, so the line says when the
                 kernel is of a newer series than `looked`.)
    NOT THERE    no mark is in the base, and its kernel is of no newer series than `looked`: the newest series of mainline Linux whose source was read and found without the repair.
    LOOK AGAIN   no mark is in the base, but its kernel is of a newer series than `looked`. The marks are the names of one form of the repair, and the kernel may bring it under other
                 names. Somebody has to read the source again, and then raise `looked` or change the marks.

Where it cannot tell, it says COULD NOT BE FOUND OUT and why, and that is no answer: somebody has to look at the base by hand.

It also prints the kernel version, each file that it read (its path below FOLDER, its size and SHA-256), how much of the kernel folder it listed, and the programs for which a drirc file of
the base sets the repair's option, so that the output can be kept as evidence. FOLDER's own path is not printed.

What it does not know: anything but its marks. A repair under other names in a kernel of a series up to `looked` is not seen (Bazzite's kernel is not mainline's), and no mark shows that a
repair works. It reads the 64-bit library only, at the one path in its list, and of the drirc files only those in usr/share/drirc.d (Mesa also reads /etc/drirc, /etc/drirc.d and a
person's own file). A base with two kernel folders, without the module or without the library gets no answer (exit status 2): the desktop base and the NVIDIA base of 0.1.10 both have one
kernel folder, the module and the library, so another base has them elsewhere and somebody has to look. The same holds when a second file has the module's name anywhere below the kernel
folder: depmod takes a module in updates/ before the kernel's own (depmod.d(5)), and a base can set another order, so the file in the kernel's own folder may not be the one that is loaded. A module behind a link to a folder is not seen, and the
answer does not change for it: the line `listed` names the links, so read it. And when no mark is found but a drirc file could not be read, there is no answer either, because an entry in it
could be the one sign of the repair.

The files of a base are other people's, and this may run as root on a mounted image. So it follows no symbolic link, not for the kernel folder, a file or a folder on the way to it. It reads
regular files only, starts and imports nothing from FOLDER, reads a file in pieces of 1 MiB, and gives up on a file that holds more than 1 GiB, packed or unpacked. Of drirc files it reads
4 MiB in all, and none that declares an entity, so nothing outside a file is ever fetched. A compressed module (.ko.xz, .ko.gz, .ko.zst) is unpacked in the forms that tools/kernelmodules.py
knows, piece by piece. For zstd that needs Python 3.14, the package `backports.zstd` or the program `zstd`. Below the kernel folder it lists at most 100,000 entries, 32 folders deep.

Exit status: 0 every repair is NOT THERE, 1 at least one is ARRIVED, PARTLY or LOOK AGAIN, 2 for at least one it could not be found out (its line says why), the call was wrong, or the
tool stopped with a fault of its own.
"""
import argparse
import gzip
import hashlib
import importlib
import lzma
import os
import re
import shutil
import stat
import subprocess
import sys
import traceback
import xml.parsers.expat
import zlib
from typing import NamedTuple


class Part(NamedTuple):
    name: str                  # as the lines call it
    kind: str                  # "module": PATH is below usr/lib/modules/<kernel>/, and may be compressed; "file": PATH is below FOLDER
    path: str
    mark: bytes                # the part is there when the file holds these bytes


class Repair(NamedTuple):
    id: str
    record: str                # the known issue that waits for it (docs/known-issues.md)
    what: str
    page: str                  # where a person reads on, and the section there that says what to do
    section: str
    parts: tuple[Part, ...]
    form: str                  # whose names the marks are
    option: str                # the drirc option that turns it on, or ""
    looked: tuple[int, int]    # the newest series of mainline Linux whose source was read and found without the repair under any name
    looked_on: str


# A new entry: the marks must be names that only the repair brings (look in a file that has it and in one that has not), and `looked` the series whose source you read yourself.
# `option` is read as an option of RADV: drirc() leaves out what a drirc file says for another driver.
AWAITED = (
    Repair(id="amdgpu-sparse-binding", record="KI-782", what="games that rebind sparse Vulkan memory at a high rate stutter on Radeon cards (recorded for Forza Horizon 6)",
           page="evidence/fixes/amdgpu-sparse-rebinds/README.md", section="When a base brings the repair",
           parts=(Part("the kernel part", "module", "kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko", b"amdgpu_gem_va2_ioctl"),
                  Part("the RADV part", "file", "usr/lib64/libvulkan_radeon.so", b"radv_vm_explicit_sync")),
           form="Valve's form of the repair, as SteamOS's kernel and Mesa have it", option="radv_vm_explicit_sync", looked=(7, 4), looked_on="2026-12-30"),
)

CHUNK = 1 << 20                # a file is read in pieces of this size
LIMIT = 1 << 30                # more than this in one file, packed or unpacked, is an error
XZ_MEMORY = 128 << 20          # what unpacking an xz file may take; the kernel's build asks for 1 MiB (scripts/Makefile.modinst of 7.3.9), plain `xz` for 8 MiB
DRIRC_LIMIT = 4 << 20          # of all drirc files together; the 27 of the base of 0.1.10 have 107 kB
MANY = 4096                    # more entries than this in a folder that is listed are an error
WALK = 100_000                 # more entries than this below a kernel folder are an error; that of 0.1.10 has 6,311 in 1,152 folders
DEEP = 32                      # and so are folders more than this deep below it; that of 0.1.10 goes 8 deep
NAMED = 100                    # more lines about drirc files than this are counted and not printed
COMPRESSED = ("", ".xz", ".zst", ".gz")
# by what a drirc entry names its programs (src/util/xmlconfig.c of Mesa 26.3.3; `sha1` is what older ones had for `blake3`)
MATCHERS = ("executable", "executable_regexp", "application_name_match", "application_versions", "engine_name_match", "engine_versions", "blake3", "sha1")


class Unknown(Exception):
    """It could not be found out. The text says why."""


class Missing(Unknown):
    """The file or folder is not there."""


def shown(text: str) -> str:
    """A name from the base, for a terminal and a log: what does not print becomes a question mark."""
    return "".join(c if c.isprintable() else "?" for c in text[:300])


def below(root: int, path: str, folder: bool = False) -> int:
    """Open PATH below the open folder ROOT, one part of the path after the other, and follow no symbolic link. The caller closes what it gets."""
    fd, parts = os.dup(root), path.split("/")
    try:
        for i, part in enumerate(parts):
            so_far, is_folder = shown("/".join(parts[:i + 1])), folder or i < len(parts) - 1
            if part in ("", ".", ".."):
                raise Unknown(f"{so_far} is no path below the base")
            try:
                kind = os.stat(part, dir_fd=fd, follow_symlinks=False).st_mode
                if stat.S_ISLNK(kind):
                    raise Unknown(f"{so_far} is a symbolic link (to {shown(os.readlink(part, dir_fd=fd))}); it was not followed")
                if not (stat.S_ISDIR(kind) if is_folder else stat.S_ISREG(kind)):
                    raise Unknown(f"{so_far} is not a {'folder' if is_folder else 'regular file'}")
                # O_NOFOLLOW: what is opened is what was looked at, also when somebody changes the folder meanwhile. O_NONBLOCK: a pipe with that name does not hold the tool.
                new = os.open(part, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | (os.O_DIRECTORY if is_folder else os.O_NONBLOCK), dir_fd=fd)
            except FileNotFoundError:
                raise Missing(f"{so_far} is not there") from None
            except OSError as e:
                raise Unknown(f"{so_far} could not be opened ({e.strerror})") from None
            os.close(fd)
            fd = new
        if not (stat.S_ISDIR if folder else stat.S_ISREG)(os.fstat(fd).st_mode):
            raise Unknown(f"{shown(path)} is not a {'folder' if folder else 'regular file'}")
        return fd
    except BaseException:
        os.close(fd)
        raise


def listed(root: int, path: str) -> tuple[list[str], list[str], list[str], list[str]]:
    """The names in the folder PATH, sorted: (folders, regular files, symbolic links, everything else)."""
    fd = below(root, path, folder=True)
    try:
        folders, files, links, others = [], [], [], []
        with os.scandir(fd) as entries:
            for n, entry in enumerate(entries):
                if n >= MANY:
                    raise Unknown(f"{shown(path)} has more than {MANY} entries")
                kind = entry.stat(follow_symlinks=False).st_mode
                (links if stat.S_ISLNK(kind) else folders if stat.S_ISDIR(kind) else files if stat.S_ISREG(kind) else others).append(entry.name)
        return sorted(folders), sorted(files), sorted(links), sorted(others)
    except OSError as e:
        raise Unknown(f"{shown(path)} could not be listed ({e.strerror})") from None
    finally:
        os.close(fd)


def kernel_folder(root: int) -> tuple[str, tuple[int, int]]:
    """The name of the base's one kernel folder, and its series: ("7.3.9-ogc1.1.fc45.x86_64", (7, 3))."""
    folders, _, links, _ = listed(root, "usr/lib/modules")
    not_followed = f" ({', '.join(map(shown, links))}: a symbolic link, which was not followed)" if links else ""
    if not folders:
        raise Unknown(f"usr/lib/modules has no kernel folder{not_followed}")
    if len(folders) > 1:
        raise Unknown(f"usr/lib/modules has {len(folders)} kernel folders, and which one the base starts was not found out: {', '.join(map(shown, folders))}")
    series = re.match(r"([0-9]{1,4})\.([0-9]{1,4})(?![^.+_~-])", folders[0])         # 7.3.9-ogc1.1.fc45.x86_64, 7.5-rc1, 7.4; not 7.33333.1 and not 7.4a
    if not series:
        raise Unknown(f"the name of the kernel folder, {shown(folders[0])}, does not begin with a version")
    return folders[0], (int(series[1]), int(series[2]))


def pieces(fd: int):
    while piece := os.read(fd, CHUNK):
        yield piece


def _unxz(packed):
    """An xz file, one stream after the other (zeros may stand between two), with a limit on the memory that a file can ask for."""
    decompressor, begun, streams = None, False, 0
    for piece in packed:
        while True:
            if not begun:
                piece = piece.lstrip(b"\0")
                if not piece:
                    break
                decompressor, begun = lzma.LZMADecompressor(lzma.FORMAT_XZ, memlimit=XZ_MEMORY), True
            out = decompressor.decompress(piece, CHUNK)
            piece = b""
            if out:
                yield out
            if decompressor.eof:
                piece, begun, streams = decompressor.unused_data, False, streams + 1
            elif decompressor.needs_input:
                break
    if begun or not streams:
        raise Unknown("holds xz data that ends in the middle, or none")


def _ungz(fd: int):
    with os.fdopen(os.dup(fd), "rb") as raw, gzip.GzipFile(fileobj=raw) as f:
        while piece := f.read(CHUNK):
            yield piece


def _zstd_module():
    """Python's zstd module (3.14), or the package that brings it to an older Python. None without both: then the program `zstd` does it."""
    for name in ("compression.zstd", "backports.zstd"):
        try:
            return importlib.import_module(name)
        except ImportError:
            continue
    return None


def _unzstd(fd: int):
    module = _zstd_module()
    if module is not None:
        try:
            with os.fdopen(os.dup(fd), "rb") as raw, module.open(raw) as f:
                while piece := f.read(CHUNK):
                    yield piece
        except module.ZstdError:
            raise Unknown("could not be unpacked (ZstdError)") from None
        return
    program = shutil.which("zstd")                                    # this machine's program, never one of the base
    if not program:
        raise Unknown("is a zstd file, and neither Python's zstd module nor the program `zstd` is here")
    process = subprocess.Popen([program, "-dcq"], stdin=fd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while piece := process.stdout.read(CHUNK):
            yield piece
        if process.wait() != 0:
            raise Unknown("the program `zstd` could not unpack it")
    finally:                                                          # also when the limit ends the reading early
        process.kill()
        process.wait()
        process.stdout.close()


def unpacked(name: str, fd: int):
    """What the open file holds, in pieces of at most CHUNK bytes; of a compressed module what the kernel gets (tools/kernelmodules.py, unpack)."""
    os.lseek(fd, 0, os.SEEK_SET)
    source, total = _unxz(pieces(fd)) if name.endswith(".xz") else _ungz(fd) if name.endswith(".gz") else _unzstd(fd) if name.endswith(".zst") else pieces(fd), 0
    try:
        for piece in source:
            total += len(piece)
            if total > LIMIT:
                raise Unknown(f"holds more than {LIMIT} bytes; it was not read to its end")
            yield piece
    except (OSError, EOFError, lzma.LZMAError, zlib.error, subprocess.SubprocessError) as e:
        raise Unknown(f"could not be read or unpacked ({type(e).__name__})") from None
    finally:
        source.close()


def has(stream, mark: bytes) -> tuple[bool, int]:
    """Whether MARK is in the stream, and how many bytes the stream had. The end of each piece is kept, so a mark that lies across two pieces is found too. The stream is read to
    its end also after a find: the limit and a broken file count for all of it."""
    found, kept, total = False, b"", 0
    for piece in stream:
        total += len(piece)
        found = found or mark in kept + piece
        kept = (kept + piece)[-(len(mark) - 1):] if len(mark) > 1 else b""
    return found, total


def look(root: int, path: str, mark: bytes) -> tuple[bool, str]:
    """Whether the regular file PATH of the base holds MARK, and what is to be said about the file."""
    fd = below(root, path)
    try:
        size, digest = os.fstat(fd).st_size, hashlib.sha256()
        if size > LIMIT:
            raise Unknown(f"{shown(path)} has {size} bytes, more than {LIMIT}; it was not read")
        if not size:
            raise Unknown(f"{shown(path)} is empty")
        try:
            for piece in pieces(fd):
                digest.update(piece)
        except OSError as e:
            raise Unknown(f"{shown(path)} could not be read ({e.strerror})") from None
        try:
            found, total = has(unpacked(path, fd), mark)
        except Unknown as e:
            raise Unknown(f"{shown(path)} {e}") from None
        return found, f"{shown(path)} ({size} bytes, SHA-256 {digest.hexdigest()}{f', unpacked {total} bytes' if total != size else ''})"
    finally:
        os.close(fd)


def module_path(root: int, kernel: str, path: str) -> tuple[str, str]:
    """The module file as the base has it, plain or compressed, and what was listed to find it. Every folder below the kernel folder is listed: with a second file of the module's name
    (in updates/, which depmod takes first, or in extra/ or weak-updates/) it is not found out here which one the kernel loads. Whatever has one of the names counts, also a link and
    what is no file: look() then says why it was not read. No link is followed, so a module behind a link to a folder is not seen; the line names the links."""
    top, name = f"usr/lib/modules/{kernel}", path.rpartition("/")[2]
    names, there, links_seen, todo, folders_seen, entries_seen = {name + suffix for suffix in COMPRESSED}, [], [], [top], 0, 0
    while todo:
        folder = todo.pop()
        folders, files, links, others = listed(root, folder)
        folders_seen, entries_seen = folders_seen + 1, entries_seen + len(folders) + len(files) + len(links) + len(others)
        if entries_seen > WALK:
            raise Unknown(f"{shown(top)} has more than {WALK} entries; not all of it was listed")
        if folders and folder.count("/") - top.count("/") >= DEEP:
            raise Unknown(f"{shown(top)} has folders more than {DEEP} deep; not all of it was listed")
        there += [f"{folder}/{n}" for n in (*folders, *files, *links, *others) if n in names]
        links_seen += [f"{folder}/{n}"[len(top) + 1:] for n in links if n not in names]
        todo += [f"{folder}/{n}" for n in folders if n not in names]
    expected = [f"{top}/{path}{suffix}" for suffix in COMPRESSED]
    if not there:
        try:
            os.close(below(root, f"{top}/{path}".rpartition("/")[0], folder=True))                # when a link or a file stands on the way to the module, this says which
        except Missing:
            pass
        raise Unknown(f"the base has no module {shown(top)}/{path} (also not as .xz, .zst or .gz, and in no other folder of that kernel)")
    if len(there) > 1:
        raise Unknown(f"the base has the module {len(there)} times, and which one the kernel loads was not found out: {', '.join(map(shown, sorted(there)[:5]))}{', ...' * (len(there) > 5)}")
    if there[0] not in expected:
        raise Unknown(f"the base has the module at {shown(there[0])}, and not at {shown(top)}/{path}, where it is looked for")
    links_said = f"; {len(links_seen)} symbolic link{'s' * (len(links_seen) != 1)} not followed: {', '.join(map(shown, sorted(links_seen)[:5]))}{', ...' * (len(links_seen) > 5)}" * bool(links_seen)
    return there[0], f"listed {shown(top)} ({folders_seen} folders with {entries_seen} entries{links_said}): no second file has the name {name}, also not with .xz, .zst or .gz"


def drirc(data: bytes, option: str) -> tuple[list[tuple[str, str]], str]:
    """(value, program) for each entry of a drirc file that gives OPTION a value for RADV, and what is wrong with the file, if something is. Mesa reads such a file up to the first fault
    and keeps what stood before it, so those entries are in the answer too. A file that declares an entity is refused, so nothing outside the file is ever read. As in Mesa
    (src/util/xmlconfig.c of 26.3.3), an option outside an entry holds for every program, and one in a <shader> is none of the driver's. What is open is counted and never searched,
    so that a file of many elements inside each other is read in one pass."""
    found, devices, entries, others, shaders = [], [], [], 0, 0             # devices: for each open <device>, whether it is for another driver; others: how many of those are open

    def refuse(*_):
        raise Unknown("declares an entity; such a file is not read")

    def start(name, attributes):
        nonlocal others, shaders
        if name == "device":
            devices.append(attributes.get("driver", "radv") != "radv")
            others += devices[-1]
        elif name in ("application", "engine"):
            entries.append(attributes)
        elif name == "shader":
            shaders += 1
        elif name == "option" and attributes.get("name") == option and not others and not shaders:
            if entries:
                by = ", ".join(f'{key} "{entries[-1][key]}"' for key in MATCHERS if key in entries[-1]) or "no program named: every program"
                who = f"{entries[-1].get('name', 'an entry without a name')} ({by})"
            else:
                who = "every program (the option stands outside an entry)"
            found.append((attributes.get("value", ""), shown(who)))

    def end(name):
        nonlocal others, shaders
        if name == "device":
            others -= devices.pop()
        elif name in ("application", "engine"):
            entries.pop()
        elif name == "shader":
            shaders -= 1

    parser = xml.parsers.expat.ParserCreate()
    parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.EntityDeclHandler = parser.ExternalEntityRefHandler = refuse
    parser.StartElementHandler, parser.EndElementHandler = start, end
    try:
        parser.Parse(data, True)
    except (LookupError, ValueError) as e:                            # a declared encoding that Python's reader does not take
        raise Unknown(f"was not read: Python's XML reader does not take its encoding ({type(e).__name__})") from None
    except xml.parsers.expat.ExpatError as e:
        return found, f"is not XML that can be read (line {e.lineno}: {xml.parsers.expat.errors.messages.get(e.code, e.code)}); Mesa keeps what stands before that"
    return found, ""


def programs(root: int, option: str) -> tuple[list[str], int, bool]:
    """The lines about the drirc files of the base, for how many programs they turn OPTION on, and whether every drirc file was read. Nothing here stops the tool: a file that cannot
    be read is named. (Mesa reads a drirc file behind a link too. This tool does not, so with such a link not every file was read.)"""
    folder, lines, read, on, left, all_read = "usr/share/drirc.d", [], [], 0, DRIRC_LIMIT, True
    try:
        _, files, links, others = listed(root, folder)
    except Unknown as e:
        return [f"drirc: {e}; for which programs {option} is on was not found out"], 0, False
    for name in links:
        lines.append(f"drirc: {folder}/{shown(name)} is a symbolic link; it was not followed")
    for name in (n for n in others if n.endswith(".conf")):
        lines.append(f"drirc: {folder}/{shown(name)} is not a regular file; it was not read")
    all_read = not any(n.endswith(".conf") for n in (*links, *others))
    for name in (n for n in files if n.endswith(".conf")):
        try:
            fd = below(root, f"{folder}/{name}")
            try:
                if (size := os.fstat(fd).st_size) > left:
                    raise Unknown(f"was not read: the drirc files have more than {DRIRC_LIMIT} bytes")
                left -= size
                entries, fault = drirc(b"".join(pieces(fd)), option)
            except OSError as e:
                raise Unknown(f"could not be read ({e.strerror})") from None
            finally:
                os.close(fd)
        except Unknown as e:
            lines.append(f"drirc: {folder}/{shown(name)} {str(e).removeprefix(f'{folder}/{shown(name)} ')}")
            all_read = False
            continue
        if fault:
            lines.append(f"drirc: {folder}/{shown(name)} {fault}")
        else:
            read.append(name)
        lines += [f"drirc: {folder}/{shown(name)} sets {option} to \"{shown(value)}\" for {who}" for value, who in entries]
        on += sum(value.lstrip(" \f\n\r\t\v") == "true" for value, _ in entries)   # Mesa passes over white space before a value (parseValue in src/util/xmlconfig.c)
    if len(lines) > NAMED:
        lines = [*lines[:NAMED], f"drirc: {len(lines) - NAMED} more lines like these are not shown"]
    return [f"read {len(read)} drirc file{'s' * (len(read) != 1)} in {folder}: {', '.join(map(shown, read)) or 'none'}", *lines, f"drirc: {option} is on for {on} program{'s' * (on != 1)}"], on, all_read


def judge(root: int, kernel: tuple[str, tuple[int, int]] | Unknown, repair: Repair) -> str:
    """Print what the base has of one repair, and give the answer."""
    where, found = f'{repair.page}, section "{repair.section}"', {}
    print(f"\n{repair.id} ({repair.record}): {repair.what}")
    try:
        if isinstance(kernel, Unknown):
            raise kernel
        for part in repair.parts:
            path, also = module_path(root, kernel[0], part.path) if part.kind == "module" else (part.path, "")
            there, said = look(root, path, part.mark)
            found[part] = there
            print(f"  read {said}: {part.mark.decode()} is {'' if there else 'not '}in it" + f"\n  {also}" * bool(also))
        lines, on, all_read = programs(root, repair.option) if repair.option else ([], 0, True)
        print("\n".join(f"  {line}" for line in lines), end="\n" * bool(lines))
    except Unknown as e:
        print(f"COULD NOT BE FOUND OUT: {repair.id} ({repair.record}), because {e}. Look at the base by hand: {where}.")
        return "COULD NOT BE FOUND OUT"
    there, missing = ([p.name for p in repair.parts if found[p] is have] for have in (True, False))
    series, looked = ".".join(map(str, kernel[1])), ".".join(map(str, repair.looked))
    if not missing:
        drirc_says = ("" if on or not repair.option else f"No drirc file in usr/share/drirc.d turns {repair.option} on: read in the source of the base's Mesa whether it is on without one. "
                      if all_read else f"Whether a drirc file turns {repair.option} on was not found out: not all of them could be read (above). ")
        answer, text = "ARRIVED", f"The base has {' and '.join(there)}. {drirc_says}What to do now: {where}."
    elif there or on:                                                 # a drirc entry alone is a sign too: the library that is read may not be the one that the base uses
        has_it = " and ".join(there) or f"a drirc entry that turns {repair.option} on"
        newer = (f", and the kernel's series {series} is newer than {looked}, the newest whose source was read ({repair.looked_on})"
                 if kernel[1] > repair.looked and any(part.kind == "module" and not found[part] for part in repair.parts) else "")
        answer, text = "PARTLY", (f"The base has {has_it}, and not {' and '.join(missing)}. One part alone repairs nothing for a game. The marks are the names of {repair.form}: a part under other "
                                  f"names is not seen{newer}. Read {where} before anything is changed.")
    elif kernel[1] > repair.looked:
        answer, text = "LOOK AGAIN", (f"No mark is in the base, but its kernel series {series} is newer than {looked}, the newest whose source was read ({repair.looked_on}). The marks are the names of "
                                      f"{repair.form}, and the kernel may bring the repair under other names. Read in {where} what would change the picture, then raise `looked` or change the "
                                      f"marks in tools/awaited-repairs.py.")
    elif not all_read:                                                # an entry in a file that was not read would be a sign of the repair, so "nothing to do" would say too much
        print(f"COULD NOT BE FOUND OUT: {repair.id} ({repair.record}), because no mark is in the module and the library, but not every drirc file could be read (above), and an entry there "
              f"that turns {repair.option} on would be a sign of the repair. Look at the base by hand: {where}.")
        return "COULD NOT BE FOUND OUT"
    else:
        answer, text = "NOT THERE", (f"No mark is in the base, and its kernel series {series} is not newer than {looked}, the newest series of mainline Linux whose source was read and found "
                                     f"without the repair ({repair.looked_on}). Nothing to do. The record: {where}.")
    print(f"{answer}: {repair.id} ({repair.record}). {text}")
    return answer


def answers(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", required=True, metavar="FOLDER", help="an unpacked or mounted base")
    try:
        root = os.open(parser.parse_args(argv).root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError as e:
        print(f"awaited-repairs: FOLDER could not be opened ({e.strerror})", file=sys.stderr)
        return 2
    try:
        try:
            kernel = kernel_folder(root)
            print(f"kernel: {shown(kernel[0])}, series {kernel[1][0]}.{kernel[1][1]} (the one folder in usr/lib/modules)")
        except Unknown as e:
            kernel = e
            print(f"kernel: not found out: {e}")
        if not AWAITED:
            print("\nTGOS waits for no repair: the list AWAITED of tools/awaited-repairs.py is empty.")
        given = [judge(root, kernel, repair) for repair in AWAITED]
    finally:
        os.close(root)
    return 2 if "COULD NOT BE FOUND OUT" in given else int(any(answer != "NOT THERE" for answer in given))


def main(argv: list[str] | None = None) -> int:
    """A fault of the tool itself must not look like an answer: Python ends with 1 after an error that nothing catches, and 1 is the exit status of ARRIVED, PARTLY and LOOK AGAIN."""
    try:
        return answers(argv)
    except Exception as e:
        try:
            sys.stdout.flush()                                        # what was printed up to the fault stands before it in a log that takes both
            traceback.print_exc()
            print(f"COULD NOT BE FOUND OUT: tools/awaited-repairs.py stopped with a fault of its own ({type(e).__name__}). Nothing above is an answer.", flush=True)
        except OSError:                                               # nobody reads the output anymore
            pass
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")                 # a name in the base that this terminal cannot show must not end the run
    sys.exit(main())
