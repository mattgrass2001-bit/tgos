"""tools/awaited-repairs.py: has a base brought a repair that TGOS waits for (KI-782, D-626)? The bases here are made up. What the tool says about the two real bases and about real compiled
files is in evidence/fixes/amdgpu-sparse-rebinds/awaited/."""
import errno
import gzip
import hashlib
import importlib.util
import lzma
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "tools/awaited-repairs.py"
spec = importlib.util.spec_from_file_location("awaited_repairs", TOOL)
ar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ar)

REPAIR = ar.AWAITED[0]
KERNEL_MARK, RADV_MARK = (part.mark for part in REPAIR.parts)
OLD, LOOKED, NEWER = "7.3.9-ogc1.1.fc45.x86_64", "7.4.2-ogc1.1.fc46.x86_64", "7.5.0-ogc1.1.fc46.x86_64"
MODULE, LIBRARY, DRIRC = "kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko", "usr/lib64/libvulkan_radeon.so", "usr/share/drirc.d"
WHERE = 'evidence/fixes/amdgpu-sparse-rebinds/README.md, section "When a base brings the repair"'
# what a file without the repair holds: the names next to the marks, and each mark without its last letter
WITHOUT = b"\x7fELF\2\1\1" + b"\0amdgpu_gem_va_ioctl\0" + KERNEL_MARK[:-1] + b"\0radv_vm_explicit\0" + RADV_MARK[:-1] + b"\0" * 9


def zst(data: bytes, zeros: int = 0) -> bytes:
    """A zstd frame made by hand, so that no program is needed for it: DATA in blocks that are not compressed, then ZEROS zero bytes in blocks that hold one byte and how often it repeats."""
    blocks = [(0, data[i:i + 4096]) for i in range(0, len(data), 4096)] + [(min(65536, zeros - i), b"\0") for i in range(0, zeros, 65536)] or [(0, b"")]
    frame = b"\x28\xb5\x2f\xfd\xa0" + (len(data) + zeros).to_bytes(4, "little")
    for n, (repeats, content) in enumerate(blocks):
        frame += (((repeats or len(content)) << 3) | (bool(repeats) << 1) | (n == len(blocks) - 1)).to_bytes(3, "little") + content
    return frame


PACK = {"": bytes, ".xz": lzma.compress, ".gz": gzip.compress, ".zst": zst}
CAN_UNZSTD = ar._zstd_module() is not None or shutil.which("zstd") is not None                 # GitHub's machine and the lab have the program


def base(root: Path, kernel: str = OLD, module: bool = False, library: bool = False, suffix: str = "", drirc: dict | None = None) -> Path:
    """A made-up base: one kernel folder with the driver's module, RADV's library and drirc files. `module` and `library` say whether the file holds its mark."""
    (root / "usr/lib/modules" / kernel / MODULE).parent.mkdir(parents=True)
    (root / "usr/lib/modules" / kernel / (MODULE + suffix)).write_bytes(PACK[suffix](WITHOUT + (KERNEL_MARK + b"\0") * module))
    (root / LIBRARY).parent.mkdir(parents=True)
    (root / LIBRARY).write_bytes(WITHOUT + (RADV_MARK + b"\0") * library)
    (root / DRIRC).mkdir(parents=True)
    for name, text in (drirc or {}).items():
        (root / DRIRC / name).write_bytes(text if isinstance(text, bytes) else text.encode())
    return root


def said(root: Path, capsys) -> tuple[int, str, list[str]]:
    """The exit status, everything that was printed, and the lines that are answers."""
    code = ar.main(["--root", str(root)])
    out = capsys.readouterr().out
    return code, out, [line for line in out.splitlines() if re.match(r"[A-Z][A-Z ]+: ", line)]


# ----------------------------------------------------------------------------------------------------------------------------------------------- the four answers
@pytest.mark.parametrize("kernel, module, library, code, answer", [
    (OLD, True, True, 1, "ARRIVED"), (NEWER, True, True, 1, "ARRIVED"), (OLD, True, False, 1, "PARTLY"), (OLD, False, True, 1, "PARTLY"), (NEWER, False, True, 1, "PARTLY"),
    (OLD, False, False, 0, "NOT THERE"), (LOOKED, False, False, 0, "NOT THERE"), ("6.19.8-300.fc44.x86_64", False, False, 0, "NOT THERE"),
    (NEWER, False, False, 1, "LOOK AGAIN"), ("8.0.0-1.fc47.x86_64", False, False, 1, "LOOK AGAIN"), ("7.10.1-ogc1.1.fc46.x86_64", False, False, 1, "LOOK AGAIN")],
    ids=["both parts", "both parts, newer kernel", "kernel only", "RADV only", "RADV only, newer kernel", "nothing", "nothing, the series that was read", "nothing, an older series",
         "nothing, a newer series", "nothing, the next major", "nothing, 7.10 is after 7.4"])
def test_each_answer_and_its_exit_status(tmp_path, capsys, kernel, module, library, code, answer):
    got, out, answers = said(base(tmp_path, kernel, module, library), capsys)
    assert got == code and len(answers) == 1 and answers[0].startswith(f"{answer}: amdgpu-sparse-binding (KI-782). ") and WHERE in answers[0], out
    assert f"kernel: {kernel}, series {'.'.join(kernel.split('.')[:2])} " in out
    assert f"{KERNEL_MARK.decode()} is {'' if module else 'not '}in it" in out and f"{RADV_MARK.decode()} is {'' if library else 'not '}in it" in out


def test_partly_names_the_part_that_is_there_and_the_one_that_is_not(tmp_path, capsys):
    _, _, kernel_only = said(base(tmp_path / "a", module=True), capsys)
    _, _, radv_only = said(base(tmp_path / "b", library=True), capsys)
    assert "The base has the kernel part, and not the RADV part. One part alone repairs nothing for a game." in kernel_only[0]
    assert "The base has the RADV part, and not the kernel part. One part alone repairs nothing for a game." in radv_only[0]


def test_partly_does_not_say_more_than_the_marks_show(tmp_path, capsys):
    """The marks are the names of one form of the repair. A base with RADV's part and a kernel of a series that nobody has read may have the kernel's part under other names, so "not the
    kernel part" alone would say too much. With an old kernel, and where the kernel's part is the one that was found, the series does not matter."""
    other_names = "One part alone repairs nothing for a game. The marks are the names of Valve's form of the repair, as SteamOS's kernel and Mesa have it: a part under other names is not seen"
    newer = ", and the kernel's series 7.5 is newer than 7.4, the newest whose source was read (2026-12-30). Read "
    for name, more, says_newer in (("a", {"kernel": NEWER, "library": True}, True), ("b", {"kernel": OLD, "library": True}, False), ("c", {"kernel": LOOKED, "library": True}, False),
                                   ("d", {"kernel": NEWER, "module": True}, False), ("e", {"kernel": NEWER, "drirc": {"00-radv-defaults.conf": FORZA}}, True)):
        code, out, answers = said(base(tmp_path / name, **more), capsys)
        assert code == 1 and answers[0].startswith("PARTLY: ") and (other_names + newer in answers[0]) == says_newer and (other_names + ". Read " in answers[0]) != says_newer, out


def test_what_the_other_answers_tell_a_person(tmp_path, capsys):
    _, _, again = said(base(tmp_path / "a", NEWER), capsys)
    assert "its kernel series 7.5 is newer than 7.4, the newest whose source was read (2026-12-30)" in again[0] and "Valve's form of the repair" in again[0]
    assert "what would change the picture, then raise `looked` or change the marks in tools/awaited-repairs.py" in again[0]
    _, _, nothing = said(base(tmp_path / "b", OLD), capsys)
    assert "its kernel series 7.3 is not newer than 7.4, the newest series of mainline Linux whose source was read and found without the repair (2026-12-30). Nothing to do." in nothing[0]
    _, _, there = said(base(tmp_path / "c", module=True, library=True), capsys)
    assert "The base has the kernel part and the RADV part." in there[0] and f"What to do now: {WHERE}." in there[0]


def test_the_lines_are_evidence_and_do_not_name_the_folder(tmp_path, capsys):
    root = base(tmp_path / "a-private-name", module=True, suffix=".xz")
    _, out, _ = said(root, capsys)
    module, library = root / "usr/lib/modules" / OLD / (MODULE + ".xz"), root / LIBRARY
    assert f"  read usr/lib/modules/{OLD}/{MODULE}.xz ({module.stat().st_size} bytes, SHA-256 {hashlib.sha256(module.read_bytes()).hexdigest()}, unpacked {len(WITHOUT) + 21} bytes): " in out
    assert f"  read {LIBRARY} ({library.stat().st_size} bytes, SHA-256 {hashlib.sha256(library.read_bytes()).hexdigest()}): " in out
    assert "a-private-name" not in out and str(tmp_path) not in out


def test_the_list_itself():
    assert len({r.id for r in ar.AWAITED}) == len(ar.AWAITED)
    for repair in ar.AWAITED:
        assert re.fullmatch(r"KI-[0-9]+", repair.record) and (REPO / repair.page).is_file() and repair.parts and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", repair.looked_on)
        assert re.search(rf"^#+ {re.escape(repair.section)}$", (REPO / repair.page).read_text(), re.M), "every answer sends a person to this section"
        for part in repair.parts:
            assert part.kind in ("module", "file") and len(part.mark) >= 12 and part.mark.isascii() and not part.path.startswith("/"), "a short mark is found where the repair is not"


# ------------------------------------------------------------------------------------------------------------------------------------------ how a file is read
@pytest.mark.parametrize("suffix", ["", ".xz", ".gz", ".zst"])
@pytest.mark.parametrize("module", [True, False], ids=["with the mark", "without"])
def test_the_module_in_each_form_that_a_kernel_ships(tmp_path, capsys, suffix, module):
    """The base of 0.1.10 has the kernel's own modules plain and the added drivers as .ko.xz. Other kernels compress with zstd or gzip."""
    assert suffix != ".zst" or CAN_UNZSTD, "the zstd program, or Python's zstd module"
    code, out, answers = said(base(tmp_path, module=module, library=True, suffix=suffix), capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: " if module else "PARTLY: "), out
    assert f"/amdgpu.ko{suffix} (" in out and (", unpacked " in out) == bool(suffix)


def test_zstd_by_the_program_where_python_has_no_module(tmp_path, capsys, monkeypatch):
    assert shutil.which("zstd"), "the zstd program"
    monkeypatch.setattr(ar, "_zstd_module", lambda: None)
    code, out, answers = said(base(tmp_path / "a", module=True, library=True, suffix=".zst"), capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: "), out
    (broken := base(tmp_path / "b", module=True, library=True, suffix=".zst") / "usr/lib/modules" / OLD / (MODULE + ".zst")).write_bytes(broken.read_bytes()[:-9])
    code, out, answers = said(tmp_path / "b", capsys)
    assert code == 2 and "the program `zstd` could not unpack it" in answers[0], out
    monkeypatch.setattr(ar.shutil, "which", lambda name: None)
    code, out, answers = said(tmp_path / "a", capsys)
    assert code == 2 and "neither Python's zstd module nor the program `zstd` is here" in answers[0], out


@pytest.mark.parametrize("suffix", ["", ".xz", ".gz", ".zst"])
@pytest.mark.parametrize("size", [1, 5, 19, 20, 21, 64])
def test_a_mark_that_lies_across_pieces_is_found(tmp_path, capsys, monkeypatch, suffix, size):
    """A file is read in pieces. With pieces of 5 bytes every mark lies across four borders."""
    monkeypatch.setattr(ar, "CHUNK", size)
    code, out, answers = said(base(tmp_path, module=True, library=True, suffix=suffix), capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: "), out


@pytest.mark.parametrize("before", [1, 10, 19, 20])
def test_a_mark_across_the_border_of_a_real_piece(tmp_path, capsys, before):
    """With the size that the tool uses: BEFORE letters of the mark end the first piece of the library."""
    root = base(tmp_path, module=True)
    (root / LIBRARY).write_bytes(b"\1" * (ar.CHUNK - before) + RADV_MARK + b"\1" * 50)
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: "), out


def test_the_search_however_the_stream_is_cut():
    data = b"x" * 7 + KERNEL_MARK + b"y" * 7
    for size in range(1, len(data) + 1):
        cut = [data[i:i + size] for i in range(0, len(data), size)]
        assert ar.has(iter(cut), KERNEL_MARK) == (True, len(data)) and ar.has(iter(cut), KERNEL_MARK + b"!") == (False, len(data))
    assert ar.has(iter([KERNEL_MARK[:12], KERNEL_MARK[9:]]), KERNEL_MARK) == (False, 23), "the end of one piece and the start of the next, with letters twice"
    assert ar.has(iter([]), KERNEL_MARK) == (False, 0) and ar.has(iter([b"a", b"b"]), b"b") == (True, 2)


@pytest.mark.parametrize("suffix", ["", ".xz", ".gz", ".zst"])
def test_a_file_that_holds_more_than_the_limit(tmp_path, capsys, monkeypatch, suffix):
    """A small compressed file can hold very much. The mark at its start must not count when the rest is too much to read."""
    monkeypatch.setattr(ar, "LIMIT", 100_000)
    root = base(tmp_path, library=True)
    module = root / "usr/lib/modules" / OLD / MODULE
    module.unlink()
    pack = (lambda zeros: zst(KERNEL_MARK, zeros)) if suffix == ".zst" else (lambda zeros: PACK[suffix](KERNEL_MARK + b"\0" * zeros))
    (packed := module.with_name("amdgpu.ko" + suffix)).write_bytes(pack(100_001 - len(KERNEL_MARK)))
    assert not suffix or packed.stat().st_size < 1000
    code, out, answers = said(root, capsys)
    assert code == 2 and answers[0].startswith("COULD NOT BE FOUND OUT: amdgpu-sparse-binding (KI-782), because ") and "100000" in answers[0] and WHERE in answers[0], out
    assert "is in it" not in out
    packed.write_bytes(pack(100_000 - len(KERNEL_MARK)))
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and (", unpacked 100000 bytes" in out) == bool(suffix), out


def test_an_xz_file_may_not_ask_for_much_memory(tmp_path, capsys, monkeypatch):
    """The file says how much memory unpacking takes, up to 4 GiB. (Here the limit is lowered instead of a file made that asks for more.)"""
    root = base(tmp_path, module=True, library=True, suffix=".xz")
    assert said(root, capsys)[0] == 1
    monkeypatch.setattr(ar, "XZ_MEMORY", 1 << 16)
    code, out, answers = said(root, capsys)
    assert code == 2 and "could not be read or unpacked (LZMAError)" in answers[0], out


@pytest.mark.parametrize("suffix", [".xz", ".gz", ".zst"])
@pytest.mark.parametrize("how", ["cut off", "not that format"])
def test_a_compressed_module_that_is_broken(tmp_path, capsys, suffix, how):
    """The mark stands at the start, and the file is read to its end all the same."""
    assert suffix != ".zst" or CAN_UNZSTD, "the zstd program, or Python's zstd module"
    root = base(tmp_path, module=True, library=True, suffix=suffix)
    module = root / "usr/lib/modules" / OLD / (MODULE + suffix)
    module.write_bytes(PACK[suffix](KERNEL_MARK + os.urandom(3000))[:-700] if how == "cut off" else KERNEL_MARK + b"\0" * 64)
    code, out, answers = said(root, capsys)
    assert code == 2 and answers[0].startswith("COULD NOT BE FOUND OUT: ") and f"amdgpu.ko{suffix} " in answers[0] and "ARRIVED" not in out and "PARTLY" not in out, out


def test_two_streams_in_one_xz_file(tmp_path, capsys):
    root = base(tmp_path, library=True, suffix=".xz")
    (root / "usr/lib/modules" / OLD / (MODULE + ".xz")).write_bytes(lzma.compress(WITHOUT) + b"\0" * 8 + lzma.compress(b"\0" + KERNEL_MARK + b"\0"))
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and f", unpacked {len(WITHOUT) + 22} bytes" in out, out


# ------------------------------------------------------------------------------------------------------------------------------- links and other things in the way
@pytest.mark.parametrize("target", ["outside the base", "inside the base"])
@pytest.mark.parametrize("what", [f"usr/lib/modules/{OLD}/{MODULE}", LIBRARY, f"usr/lib/modules/{OLD}", "usr/lib64", f"usr/lib/modules/{OLD}/kernel/drivers/gpu", "usr/lib/modules", "usr"],
                         ids=["the module", "the library", "the kernel folder", "the library's folder", "a folder above the module", "the folder of the kernels", "usr"])
def test_no_symbolic_link_is_followed(tmp_path, capsys, what, target):
    """Each link leads to what was there, and that has both marks: followed, the answer would be ARRIVED."""
    root = base(tmp_path / "base", module=True, library=True)
    assert said(root, capsys)[0] == 1
    moved = (tmp_path / "outside" if target == "outside the base" else root / "kept") / "it"
    moved.parent.mkdir()
    (root / what).rename(moved)
    (root / what).symlink_to(moved if target == "outside the base" else os.path.relpath(moved, (root / what).parent))
    assert (root / what).resolve() == moved and (root / "usr/lib/modules" / OLD / MODULE).read_bytes().count(KERNEL_MARK) == 1
    code, out, answers = said(root, capsys)
    assert code == 2 and len(answers) == 1 and answers[0].startswith("COULD NOT BE FOUND OUT: amdgpu-sparse-binding (KI-782), because ") and WHERE in answers[0], out
    assert "symbolic link" in out and "not followed" in out and "ARRIVED" not in out and str(tmp_path) not in out.replace(f"(to {moved})", "")
    in_the_way = KERNEL_MARK if "modules" in what or what == "usr" else RADV_MARK
    assert f"{in_the_way.decode()} is in it" not in out


def test_a_link_next_to_the_kernel_folder_is_no_second_kernel(tmp_path, capsys):
    root = base(tmp_path, module=True, library=True)
    (root / "usr/lib/modules/7.9.9-other").symlink_to(OLD)
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and f"kernel: {OLD}, series 7.3 " in out, out


@pytest.mark.parametrize("folders, says", [((), "usr/lib/modules has no kernel folder"), ((OLD, NEWER), f"usr/lib/modules has 2 kernel folders, and which one the base starts was not found out: {OLD}, {NEWER}"),
                                           (("ogc-7.3.9",), "the name of the kernel folder, ogc-7.3.9, does not begin with a version"),
                                           (("7.33333.1-ogc1",), "the name of the kernel folder, 7.33333.1-ogc1, does not begin with a version"),
                                           (("7.3a",), "the name of the kernel folder, 7.3a, does not begin with a version")],
                         ids=["none", "two", "no version", "a number too long for a series", "a letter after the series"])
def test_the_kernel_folder_must_be_one_and_have_a_version(tmp_path, capsys, folders, says):
    root = base(tmp_path, NEWER, module=True, library=True)
    shutil.rmtree(root / "usr/lib/modules" / NEWER)
    for name in folders:
        shutil.copytree(base(tmp_path / "other" / name, name, module=True) / "usr/lib/modules" / name, root / "usr/lib/modules" / name)
    code, out, answers = said(root, capsys)
    assert code == 2 and f"kernel: not found out: {says}\n" in out and answers == [f"COULD NOT BE FOUND OUT: amdgpu-sparse-binding (KI-782), because {says}. Look at the base by hand: {WHERE}."], out


def test_a_base_without_the_folder_of_the_kernels(tmp_path, capsys):
    root = base(tmp_path, module=True, library=True)
    shutil.rmtree(root / "usr/lib/modules")
    code, out, answers = said(root, capsys)
    assert code == 2 and ", because usr/lib/modules is not there. " in answers[0], out


@pytest.mark.parametrize("change, says", [
    (lambda module, library: module.unlink(), f"because the base has no module usr/lib/modules/{NEWER}/{MODULE} (also not as .xz, .zst or .gz, and in no other folder of that kernel). "),
    (lambda module, library: shutil.rmtree(module.parent), f"because the base has no module usr/lib/modules/{NEWER}/{MODULE} (also not as .xz, .zst or .gz, and in no other folder of that kernel). "),
    (lambda module, library: module.with_name("amdgpu.ko.xz").write_bytes(lzma.compress(WITHOUT)), "because the base has the module 2 times, and which one the kernel loads was not found out: "),
    (lambda module, library: (module.unlink(), module.mkdir()), "amdgpu.ko is not a regular file. "),
    (lambda module, library: (module.unlink(), os.mkfifo(module)), "amdgpu.ko is not a regular file. "),
    (lambda module, library: module.write_bytes(b""), "amdgpu.ko is empty. "),
    (lambda module, library: (module.unlink(), module.with_name("amdgpu.ko.xz").write_bytes(b"\0" * 64)), "amdgpu.ko.xz holds xz data that ends in the middle, or none. "),
    (lambda module, library: library.unlink(), f"because {LIBRARY} is not there. "),
    (lambda module, library: (library.unlink(), os.mkfifo(library)), "libvulkan_radeon.so is not a regular file. "),
    (lambda module, library: (library.unlink(), library.mkdir()), "libvulkan_radeon.so is not a regular file. "),
], ids=["no module", "no folder of the driver", "the module twice", "a folder as the module", "a pipe as the module", "an empty module", "an xz module of zeros", "no library", "a pipe as the library",
        "a folder as the library"])
def test_what_cannot_be_read_is_not_an_answer(tmp_path, capsys, change, says):
    """Both real bases, the desktop's and the NVIDIA edition's, have the module and the library (evidence/fixes/amdgpu-sparse-rebinds/awaited/). So a base without one of them has it
    somewhere else, and somebody has to look. A pipe must not hold the tool either."""
    root = base(tmp_path, NEWER, module=True, library=True)
    change(root / "usr/lib/modules" / NEWER / MODULE, root / LIBRARY)
    code, out, answers = said(root, capsys)
    assert code == 2 and len(answers) == 1 and answers[0].startswith("COULD NOT BE FOUND OUT: amdgpu-sparse-binding (KI-782), because ") and says in answers[0] and WHERE in answers[0], out
    assert "ARRIVED" not in out and "PARTLY" not in out


@pytest.mark.parametrize("which", ["the second one has the repair", "the kernel's own has the repair"])
@pytest.mark.parametrize("where", ["extra/amdgpu/amdgpu.ko.xz", "updates/amdgpu.ko", "updates/dkms/amdgpu.ko.zst", "weak-updates/amdgpu.ko.gz", "kernel/drivers/gpu/drm/amdgpu.ko"])
def test_a_second_module_of_the_name_anywhere_below_the_kernel_folder(tmp_path, capsys, where, which):
    """depmod takes a module in updates/ before the kernel's own (depmod.d(5)), and a file in /etc/depmod.d can set another order (the base of 0.1.10 has none). So with two files of the
    name, the one in the kernel's own folder may not be the one that is loaded, and either answer would be a guess: NOT THERE while the loaded driver has the repair, or ARRIVED while it
    has not."""
    second = which == "the second one has the repair"
    root = base(tmp_path, module=not second, library=True)
    other = root / "usr/lib/modules" / OLD / where
    other.parent.mkdir(parents=True, exist_ok=True)
    other.write_bytes(WITHOUT + (KERNEL_MARK + b"\0") * second)
    code, out, answers = said(root, capsys)
    assert code == 2 and len(answers) == 1 and ", because the base has the module 2 times, and which one the kernel loads was not found out: " in answers[0] and WHERE in answers[0], out
    assert f"usr/lib/modules/{OLD}/{where}" in answers[0] and f"usr/lib/modules/{OLD}/{MODULE}" in answers[0] and "ARRIVED" not in out and "PARTLY" not in out and "NOT THERE" not in out
    other.rename(other.with_name("amdgpu-old.ko"))                                             # another name is another module
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("PARTLY: " if second else "ARRIVED: "), out


@pytest.mark.parametrize("kind", ["a link", "a folder", "a pipe"])
def test_whatever_has_the_name_of_the_module_counts_as_a_second_one(tmp_path, capsys, kind):
    """A link in weak-updates/ is how a module of another kernel is taken over. It is not followed, and it is not passed over either."""
    root = base(tmp_path / "base", module=True, library=True)
    (tmp_path / "outside.ko").write_bytes(WITHOUT)
    other = root / "usr/lib/modules" / OLD / "weak-updates/amdgpu.ko"
    other.parent.mkdir()
    other.symlink_to(tmp_path / "outside.ko") if kind == "a link" else other.mkdir() if kind == "a folder" else os.mkfifo(other)
    code, out, answers = said(root, capsys)
    assert code == 2 and ", because the base has the module 2 times, " in answers[0] and f", usr/lib/modules/{OLD}/weak-updates/amdgpu.ko. " in answers[0] and str(tmp_path) not in out, out


def test_a_module_that_is_only_in_another_folder_is_not_read(tmp_path, capsys):
    root = base(tmp_path, module=True, library=True)
    there = root / "usr/lib/modules" / OLD / MODULE
    (root / "usr/lib/modules" / OLD / "extra/amdgpu").mkdir(parents=True)
    there.rename(root / "usr/lib/modules" / OLD / "extra/amdgpu/amdgpu.ko")
    code, out, answers = said(root, capsys)
    assert code == 2 and (f", because the base has the module at usr/lib/modules/{OLD}/extra/amdgpu/amdgpu.ko, and not at usr/lib/modules/{OLD}/{MODULE}, where it is looked for. "
                          in answers[0]) and "is in it" not in out, out


def test_the_kernel_folder_is_listed_within_limits(tmp_path, capsys, monkeypatch):
    """The made-up kernel folder has kernel/drivers/gpu/drm/amd/amdgpu: six folders below it, one in the other. Here the last one has three modules."""
    root = base(tmp_path / "base", module=True, library=True)
    for name in ("amdxcp.ko", "another.ko.xz"):
        (root / "usr/lib/modules" / OLD / MODULE).with_name(name).write_bytes(WITHOUT + KERNEL_MARK)
    listed = f"  listed usr/lib/modules/{OLD} (7 folders with 9 entries): no second file has the name amdgpu.ko, also not with .xz, .zst or .gz\n"
    assert listed in said(root, capsys)[1]
    for name, limit, says in (("WALK", 8, f"usr/lib/modules/{OLD} has more than 8 entries; not all of it was listed"), ("DEEP", 5, f"usr/lib/modules/{OLD} has folders more than 5 deep; not all of it was listed"),
                              ("MANY", 2, f"usr/lib/modules/{OLD}/kernel/drivers/gpu/drm/amd/amdgpu has more than 2 entries")):
        monkeypatch.setattr(ar, name, limit + 1)
        code, out, answers = said(root, capsys)
        assert code == 1 and answers[0].startswith("ARRIVED: ") and listed in out, out
        monkeypatch.setattr(ar, name, limit)
        code, out, answers = said(root, capsys)
        assert code == 2 and f", because {says}. " in answers[0] and "  listed " not in out and "is in it" not in out, out
        monkeypatch.undo()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere/amdgpu.ko").write_bytes(WITHOUT)
    (root / "usr/lib/modules" / OLD / "updates").symlink_to(tmp_path / "elsewhere")             # depmod would follow it. This tool does not, and says that it did not.
    (root / "usr/lib/modules" / OLD / "kernel/build").symlink_to("/usr/src")
    code, out, answers = said(root, capsys)
    assert code == 1 and f"  listed usr/lib/modules/{OLD} (7 folders with 11 entries; 2 symbolic links not followed: kernel/build, updates): no second file has the name amdgpu.ko, " in out, out


def test_many_entries_in_a_folder_are_not_listed(tmp_path, capsys, monkeypatch):
    root = base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": FORZA, "10.conf": "<driconf/>", "20.conf": "<driconf/>"})
    monkeypatch.setattr(ar, "MANY", 3)
    assert "is on for 3 programs" in said(root, capsys)[1]
    monkeypatch.setattr(ar, "MANY", 2)
    code, out, answers = said(root, capsys)
    assert code == 1 and "  drirc: usr/share/drirc.d has more than 2 entries; for which programs radv_vm_explicit_sync is on was not found out\n" in out and "ForzaHorizon" not in out, out
    monkeypatch.setattr(ar, "MANY", 1)
    (root / "usr/lib/modules/a-file").write_bytes(b"")
    code, out, answers = said(root, capsys)
    assert code == 2 and "kernel: not found out: usr/lib/modules has more than 1 entries\n" in out, out


@pytest.mark.parametrize("nth, says", [(1, f"{MODULE} could not be read (Input/output error). "), (2, f"{MODULE} could not be read or unpacked (OSError). "),
                                       (3, f"{LIBRARY} could not be read (Input/output error). "), (4, f"{LIBRARY} could not be read or unpacked (OSError). "), (5, None)],
                         ids=["the module, when its SHA-256 is taken", "the module, when it is searched", "the library, when its SHA-256 is taken", "the library, when it is searched", "the drirc file"])
def test_a_file_that_cannot_be_read_to_its_end_is_not_an_answer(tmp_path, capsys, monkeypatch, nth, says):
    """A damaged disk or image gives an error in the middle of a file. Python ends with 1 after an error that nothing catches, and 1 is the exit status of ARRIVED."""
    root = base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": FORZA})
    real, calls = ar.pieces, []

    def pieces(fd):
        calls.append(fd)
        if len(calls) == nth:
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        yield from real(fd)

    monkeypatch.setattr(ar, "pieces", pieces)
    code, out, answers = said(root, capsys)
    assert len(calls) == (5 if nth > 4 else nth) and len(answers) == 1, out
    if says:
        assert code == 2 and answers[0].startswith("COULD NOT BE FOUND OUT: amdgpu-sparse-binding (KI-782), because usr/") and says in answers[0] and "ARRIVED" not in out, out
    else:
        assert code == 1 and "  drirc: usr/share/drirc.d/00-radv-defaults.conf could not be read (Input/output error)\n" in out and "ForzaHorizon" not in out, out
        assert answers[0].startswith("ARRIVED: ") and "Whether a drirc file turns radv_vm_explicit_sync on was not found out: not all of them could be read (above). What to do now: " in answers[0]


def test_a_fault_of_the_tool_itself_is_not_an_answer(tmp_path, capsys, monkeypatch):
    root = base(tmp_path, module=True, library=True)
    monkeypatch.setattr(ar, "programs", lambda root, option: 1 / 0)
    code = ar.main(["--root", str(root)])
    said_, errors = capsys.readouterr()
    assert code == 2 and said_.endswith("\nCOULD NOT BE FOUND OUT: tools/awaited-repairs.py stopped with a fault of its own (ZeroDivisionError). Nothing above is an answer.\n"), said_
    assert "ARRIVED" not in said_ and "ZeroDivisionError: division by zero" in errors and "Traceback" in errors


def test_a_list_without_an_entry(tmp_path, capsys, monkeypatch):
    """An entry leaves the list when its repair has arrived (D-626). With none left, the tool says so."""
    monkeypatch.setattr(ar, "AWAITED", ())
    code, out, answers = said(base(tmp_path), capsys)
    assert code == 0 and answers == [] and out == f"kernel: {OLD}, series 7.3 (the one folder in usr/lib/modules)\n\nTGOS waits for no repair: the list AWAITED of tools/awaited-repairs.py is empty.\n"


def test_a_file_larger_than_the_limit_is_not_read(tmp_path, capsys, monkeypatch):
    root = base(tmp_path, module=True, library=True)
    path = f"usr/lib/modules/{OLD}/{MODULE}"
    monkeypatch.setattr(ar, "LIMIT", max((root / path).stat().st_size, (root / LIBRARY).stat().st_size))
    assert said(root, capsys)[0] == 1
    monkeypatch.setattr(ar, "LIMIT", (size := (root / path).stat().st_size) - 1)
    monkeypatch.setattr(ar, "pieces", lambda fd: pytest.fail("it began to read"))
    code, out, answers = said(root, capsys)
    assert code == 2 and f", because {path} has {size} bytes, more than {size - 1}; it was not read. " in answers[0], out


def test_a_name_that_does_not_print_reaches_no_terminal(tmp_path, capsys):
    root = base(tmp_path, "7.3.9-\x1b[31mred\n\u202e", module=True, library=True, drirc={"10-\x1b[2J.conf": "<driconf/>"})
    code, out, answers = said(root, capsys)
    assert code == 1 and "\x1b" not in out and "\u202e" not in out and "kernel: 7.3.9-?[31mred??, series 7.3 " in out and "10-?[2J.conf" in out, out
    (root / LIBRARY).unlink()
    (root / LIBRARY).symlink_to("somewhere\nNOT THERE: amdgpu-sparse-binding (KI-782). \x1b[2J")   # the target of a link is a name of the base too, and may not write a line of its own
    code, out, answers = said(root, capsys)
    assert code == 2 and "\x1b" not in out and len(answers) == 1 and "is a symbolic link (to somewhere?NOT THERE: amdgpu-sparse-binding (KI-782). ?[2J); it was not followed" in answers[0], out


# ------------------------------------------------------------------------------------------------------------------------------------------------- the drirc files
FORZA = """<?xml version="1.0"?>
<!-- as SteamOS's Mesa has it -->
<driconf>
    <device driver="radv">
        <engine engine_name_match="vkd3d">
            <option name="radv_disable_trunc_coord" value="true" />
        </engine>
        <application name="Forza Horizon 4" application_name_match="ForzaHorizon4.exe">
            <!-- Use explicit sync to mitigate stutters in gameplay -->
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
        <application name="Forza Horizon 5" application_name_match="ForzaHorizon5.exe">
            <option name="radv_wait_for_vm_map_updates" value="true" />
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
        <application name="Forza Horizon 6" application_name_match="forzahorizon6.exe">
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
        <application name="Another game" executable="other.exe">
            <option name="radv_zero_vram" value="true" />
        </application>
    </device>
</driconf>
"""
MORE = """<driconf>
    <device>
        <application name="A game by its file" executable="game.exe" sha1="0123">
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
        <engine engine_name_match="An engine">
            <option name="radv_vm_explicit_sync" value="false" />
        </engine>
        <application name="Everything">
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
    </device>
    <device driver="radeonsi">
        <application name="For another driver" executable="gl.exe">
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
    </device>
</driconf>
"""


def test_the_programs_for_which_the_option_is_on(tmp_path, capsys):
    root = base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": FORZA, "50-more.conf": MORE, "00-mesa-defaults.conf": "<driconf><device/></driconf>", "notes.txt": "not a drirc file"})
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and "No drirc file" not in answers[0], out
    assert "  read 3 drirc files in usr/share/drirc.d: 00-mesa-defaults.conf, 00-radv-defaults.conf, 50-more.conf\n" in out
    for number, name in ((4, "ForzaHorizon4.exe"), (5, "ForzaHorizon5.exe"), (6, "forzahorizon6.exe")):
        assert f'  drirc: usr/share/drirc.d/00-radv-defaults.conf sets radv_vm_explicit_sync to "true" for Forza Horizon {number} (application_name_match "{name}")\n' in out
    assert '50-more.conf sets radv_vm_explicit_sync to "true" for A game by its file (executable "game.exe", sha1 "0123")\n' in out
    assert '50-more.conf sets radv_vm_explicit_sync to "false" for an entry without a name (engine_name_match "An engine")\n' in out
    assert '50-more.conf sets radv_vm_explicit_sync to "true" for Everything (no program named: every program)\n' in out
    assert "  drirc: radv_vm_explicit_sync is on for 5 programs\n" in out and "gl.exe" not in out and "other.exe" not in out and "vkd3d" not in out


RULES = """<driconf>
    <option name="radv_vm_explicit_sync" value="true" />
    <device driver="radv">
        <application name="By its hash" blake3="ab12" application_versions="1:3">
            <option name="radv_vm_explicit_sync" value="true" />
        </application>
        <engine engine_name_match="An engine" engine_versions="2:2">
            <option name="radv_vm_explicit_sync" value="true" />
        </engine>
        <application name="For one shader" executable="shader.exe">
            <shader blake3="cd34"><option name="radv_vm_explicit_sync" value="true" /></shader>
        </application>
    </device>
    <device driver="radeonsi">
        <device>
            <application name="Inside another driver's part" executable="inside.exe">
                <option name="radv_vm_explicit_sync" value="true" />
            </application>
        </device>
    </device>
    <device driver="radv">
        <option name="radv_vm_explicit_sync" value="true" />
    </device>
</driconf>
"""


def test_the_drirc_rules_as_mesa_has_them(tmp_path, capsys):
    """Read in src/util/xmlconfig.c of Mesa 26.3.3: an option outside an entry is taken (with a warning) and holds for every program, an entry names its programs also by `blake3` and by
    versions, an option in a <shader> is not one of the driver's, and what stands in the part of another driver is passed over, also inside one more <device>."""
    code, out, answers = said(base(tmp_path, module=True, library=True, drirc={"50-rules.conf": RULES}), capsys)
    assert code == 1 and '  drirc: usr/share/drirc.d/50-rules.conf sets radv_vm_explicit_sync to "true" for every program (the option stands outside an entry)\n' in out, out
    assert '50-rules.conf sets radv_vm_explicit_sync to "true" for By its hash (application_versions "1:3", blake3 "ab12")\n' in out
    assert '50-rules.conf sets radv_vm_explicit_sync to "true" for an entry without a name (engine_name_match "An engine", engine_versions "2:2")\n' in out
    assert "  drirc: radv_vm_explicit_sync is on for 4 programs\n" in out and "shader.exe" not in out and "inside.exe" not in out and "No drirc file" not in answers[0]
    assert out.count("(the option stands outside an entry)") == 2                                # the last one: after another driver's part, a <shader> and an entry were closed


@pytest.mark.parametrize("change", ["a link", "an entity", "an encoding that Python does not read", "no folder"])
def test_nothing_to_do_is_not_said_when_a_drirc_file_was_not_read(tmp_path, capsys, change):
    """An entry that turns the option on is a sign of the repair by itself (PARTLY). So with no mark in the module and the library, a drirc file that was not read leaves the question open."""
    root = base(tmp_path / "base", drirc={"00-mesa-defaults.conf": "<driconf/>"})
    code, out, answers = said(root, capsys)
    assert code == 0 and answers[0].startswith("NOT THERE: "), out
    (tmp_path / "outside.conf").write_text(FORZA)
    if change == "a link":
        (root / DRIRC / "10-radv.conf").symlink_to(tmp_path / "outside.conf")
    elif change == "an entity":
        (root / DRIRC / "10-radv.conf").write_text("<!DOCTYPE driconf [<!ENTITY it 'x'>]><driconf/>")
    elif change == "an encoding that Python does not read":
        (root / DRIRC / "10-radv.conf").write_text("<?xml version='1.0' encoding='shift_jis'?><driconf/>")
    else:
        shutil.rmtree(root / DRIRC)
    code, out, answers = said(root, capsys)
    assert code == 2 and answers[0].startswith("COULD NOT BE FOUND OUT: ") and "not every drirc file could be read" in answers[0] and "NOT THERE" not in out and "Nothing to do" not in out, out
    assert change != "an encoding that Python does not read" or "Python's XML reader does not take its encoding" in out


def test_white_space_before_a_value_is_passed_over_as_mesa_does(tmp_path, capsys):
    """parseValue in src/util/xmlconfig.c of Mesa 26.3.3 skips white space before a value, so value=" true" turns the option on."""
    text = "<driconf><device driver='radv'><application name='Spaced' executable='spaced.exe'><option name='radv_vm_explicit_sync' value=' \ttrue'/></application></device></driconf>"
    code, out, answers = said(base(tmp_path, drirc={"50-spaced.conf": text}), capsys)
    assert code == 1 and "  drirc: radv_vm_explicit_sync is on for 1 program\n" in out and answers[0].startswith("PARTLY: "), out


def test_a_drirc_file_of_many_elements_inside_each_other(tmp_path):
    """300,000 elements, one in the other, and 30,000 options in them: 3.6 MB, less than the limit for drirc files. A reader that searches the open elements for each option is busy with
    it for minutes: the first form of this one was stopped after 90 seconds with a file two thirds as large. This one takes less than a second, and the run is stopped after 30."""
    option = "<option name='radv_vm_explicit_sync' value='true'/>"
    text = "<driconf>" + "<a>" * 300_000 + option * 30_000 + "</a>" * 300_000 + "</driconf>"
    assert len(text) < ar.DRIRC_LIMIT
    root = base(tmp_path, module=True, library=True, drirc={"00-deep.conf": text})
    r = subprocess.run([sys.executable, "-I", str(TOOL), "--root", str(root)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 1 and "  drirc: radv_vm_explicit_sync is on for 30000 programs\n" in r.stdout and "\nARRIVED: " in r.stdout and not r.stderr, r.stdout[-2000:] + r.stderr
    assert f"  drirc: {30_000 - ar.NAMED} more lines like these are not shown\n" in r.stdout and r.stdout.count("\n") < ar.NAMED + 20


def test_many_lines_about_drirc_files_are_counted_and_not_printed(tmp_path, capsys, monkeypatch):
    root = base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": FORZA})
    monkeypatch.setattr(ar, "NAMED", 3)
    assert "more lines like these" not in said(root, capsys)[1]
    monkeypatch.setattr(ar, "NAMED", 2)
    code, out, answers = said(root, capsys)
    assert code == 1 and "ForzaHorizon5.exe" in out and "forzahorizon6.exe" not in out and "  drirc: 1 more lines like these are not shown\n  drirc: radv_vm_explicit_sync is on for 3 programs\n" in out, out


@pytest.mark.parametrize("kernel, answer", [(OLD, "NOT THERE"), (NEWER, "LOOK AGAIN")])
def test_a_drirc_entry_alone_is_a_sign_too(tmp_path, capsys, kernel, answer):
    """A drirc file turns the option on, and the library that was read does not have its name. Then the library may not be the one that the base uses, and "nothing to do" would be the
    wrong answer. An entry that sets the option to false is no sign."""
    code, out, answers = said(base(tmp_path / "a", kernel, drirc={"00-radv-defaults.conf": FORZA}), capsys)
    assert code == 1 and answers[0].startswith("PARTLY: amdgpu-sparse-binding (KI-782). The base has a drirc entry that turns radv_vm_explicit_sync on, and not the kernel part and the RADV part. "
                                               "One part alone repairs nothing for a game. The marks are ") and f". Read {WHERE} before anything is changed." in answers[0], out
    code, out, answers = said(base(tmp_path / "b", kernel, drirc={"00-radv-defaults.conf": FORZA.replace('value="true"', 'value="false"')}), capsys)
    assert code == (answer != "NOT THERE") and answers[0].startswith(f"{answer}: ") and "is on for 0 programs" in out, out
    code, out, answers = said(base(tmp_path / "c", kernel, library=True, drirc={"00-radv-defaults.conf": FORZA}), capsys)
    assert code == 1 and answers[0].startswith("PARTLY: amdgpu-sparse-binding (KI-782). The base has the RADV part, and not the kernel part. "), out


@pytest.mark.parametrize("change", ["a link", "a pipe", "an entity", "too large", "no folder"])
def test_arrived_claims_nothing_about_drirc_files_that_were_not_read(tmp_path, capsys, monkeypatch, change):
    """Mesa reads a drirc file behind a link too. So "no drirc file turns it on" is said only when every one of them was read."""
    root = base(tmp_path / "base", module=True, library=True, drirc={"00-mesa-defaults.conf": "<driconf/>"})
    none, not_known = "No drirc file in usr/share/drirc.d turns radv_vm_explicit_sync on: ", "Whether a drirc file turns radv_vm_explicit_sync on was not found out: not all of them could be read (above). "
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and none in answers[0] and not_known not in answers[0], out
    (tmp_path / "outside.conf").write_text(FORZA)
    if change == "a link":
        (root / DRIRC / "10-radv.conf").symlink_to(tmp_path / "outside.conf")
    elif change == "a pipe":
        os.mkfifo(root / DRIRC / "10-radv.conf")
    elif change == "an entity":
        (root / DRIRC / "10-radv.conf").write_text("<!DOCTYPE driconf [<!ENTITY it 'x'>]><driconf/>")
    elif change == "too large":
        (root / DRIRC / "10-radv.conf").write_text(FORZA)
        monkeypatch.setattr(ar, "DRIRC_LIMIT", len(FORZA) - 1)
    else:
        shutil.rmtree(root / DRIRC)
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and not_known in answers[0] and none not in answers[0], out
    assert change != "a pipe" or "  drirc: usr/share/drirc.d/10-radv.conf is not a regular file; it was not read\n" in out
    if change != "no folder":                                                                  # a link or a pipe of another name is not a drirc file for Mesa either
        (root / DRIRC / "10-radv.conf").unlink()
        (root / DRIRC / "notes.txt").symlink_to(tmp_path / "outside.conf")
        os.mkfifo(root / DRIRC / "a-pipe")
        monkeypatch.undo()
        code, out, answers = said(root, capsys)
        assert code == 1 and none in answers[0] and not_known not in answers[0], out


def test_both_parts_and_no_entry_that_turns_the_option_on(tmp_path, capsys):
    """SteamOS's Mesa has the option off unless a drirc file turns it on. Another Mesa may have it on: the tool cannot know, and says so."""
    code, out, answers = said(base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": "<driconf><device driver='radv'/></driconf>"}), capsys)
    assert code == 1 and "drirc: radv_vm_explicit_sync is on for 0 programs" in out, out
    assert "ARRIVED: amdgpu-sparse-binding (KI-782). The base has the kernel part and the RADV part. No drirc file in usr/share/drirc.d turns radv_vm_explicit_sync on: read in the source" in answers[0]


@pytest.mark.parametrize("text", ["<driconf><device driver='radv'><application name='x' executable='hidden.exe'>", b"\x7fELF\0\0\xff\xfe" * 20, ""], ids=["cut off", "no text", "empty"])
def test_a_drirc_file_that_is_not_xml_is_named_and_stops_nothing(tmp_path, capsys, text):
    code, out, answers = said(base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": FORZA, "20-broken.conf": text}), capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and "  drirc: usr/share/drirc.d/20-broken.conf is not XML that can be read (line 1: " in out, out
    assert "read 1 drirc file in usr/share/drirc.d: 00-radv-defaults.conf\n" in out and "is on for 3 programs" in out and "hidden.exe" not in out


def test_what_stands_before_the_fault_of_a_drirc_file_is_listed(tmp_path, capsys):
    """Mesa reads a drirc file piece by piece and keeps every option up to the first fault. So an entry before it is on for the game, and has to be named."""
    cut = FORZA[:FORZA.index('<application name="Forza Horizon 5"')] + "<application name='late' executable='late.exe'></device>"
    code, out, answers = said(base(tmp_path, module=True, library=True, drirc={"00-radv-defaults.conf": cut}), capsys)
    assert code == 1 and '00-radv-defaults.conf sets radv_vm_explicit_sync to "true" for Forza Horizon 4 (application_name_match "ForzaHorizon4.exe")\n' in out, out
    assert "00-radv-defaults.conf is not XML that can be read (line 12: mismatched tag); Mesa keeps what stands before that\n" in out and "is on for 1 program\n" in out
    assert "read 0 drirc files in usr/share/drirc.d: none\n" in out and "No drirc file" not in answers[0]


@pytest.mark.parametrize("declared", ['<!ENTITY it SYSTEM "file://{secret}">', '<!ENTITY it SYSTEM "https://tgos.invalid/it">', '<!ENTITY it "{inner}">', '<!ENTITY % it SYSTEM "file://{secret}"> %it;',
                                      '<!ENTITY a "aaaaaaaaaa"><!ENTITY it "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'], ids=["a file", "an address", "inside the file", "a parameter", "one in the other"])
def test_a_drirc_file_with_an_entity_is_not_read(tmp_path, capsys, declared):
    """An entity can name a file or an address that a parser then fetches, as root on the machine that reads the base. Nothing of it may be resolved, so the file is refused as a whole."""
    secret = tmp_path / "secret"
    secret.write_text("<option name='radv_vm_explicit_sync' value='true'/>the-secret-text")
    inner = "&lt;option name='radv_vm_explicit_sync' value='true'/&gt;the-secret-text"
    text = (f"<?xml version='1.0'?>\n<!DOCTYPE driconf [{declared.format(secret=secret, inner=inner)}]>\n"
            "<driconf><device driver='radv'><application name='named' executable='hidden.exe'>&it;<option name='radv_vm_explicit_sync' value='true'/></application></device></driconf>")
    code, out, answers = said(base(tmp_path / "base", module=True, library=True, drirc={"00-radv-defaults.conf": FORZA, "30-entity.conf": text}), capsys)
    assert code == 1 and "  drirc: usr/share/drirc.d/30-entity.conf declares an entity; such a file is not read\n" in out, out
    assert "the-secret-text" not in out and "hidden.exe" not in out and "is on for 3 programs" in out and "read 1 drirc file in " in out


def test_a_drirc_file_with_the_old_list_of_its_elements_is_read(tmp_path, capsys):
    """Mesa's files had a DOCTYPE that names their elements, and no entity. That is no reason to refuse a file."""
    text = FORZA.replace("<driconf>", "<!DOCTYPE driconf [\n<!ELEMENT driconf (device+)>\n<!ATTLIST option name CDATA #REQUIRED value CDATA #REQUIRED>\n]>\n<driconf>", 1)
    _, out, _ = said(base(tmp_path, drirc={"00-radv-defaults.conf": text}), capsys)
    assert "is on for 3 programs" in out


def test_drirc_files_that_are_links_too_large_or_not_there(tmp_path, capsys, monkeypatch):
    root = base(tmp_path / "base", module=True, library=True, drirc={"00-small.conf": "<driconf/>", "10-large.conf": FORZA, "30-after.conf": "<driconf/>"})
    (tmp_path / "outside.conf").write_text(FORZA)
    (root / DRIRC / "20-link.conf").symlink_to(tmp_path / "outside.conf")
    small = len("<driconf/>")
    monkeypatch.setattr(ar, "DRIRC_LIMIT", 2 * small + len(FORZA))
    assert "is on for 3 programs" in said(root, capsys)[1]
    monkeypatch.setattr(ar, "DRIRC_LIMIT", small + len(FORZA) - 1)                  # the limit is for all files together, and 00-small.conf has used its part of it
    code, out, answers = said(root, capsys)
    assert code == 1 and answers[0].startswith("ARRIVED: ") and "ForzaHorizon" not in out and "is on for 0 programs" in out, out
    assert "  drirc: usr/share/drirc.d/20-link.conf is a symbolic link; it was not followed\n" in out and "read 2 drirc files in usr/share/drirc.d: 00-small.conf, 30-after.conf\n" in out
    assert f"  drirc: usr/share/drirc.d/10-large.conf was not read: the drirc files have more than {small + len(FORZA) - 1} bytes\n" in out
    shutil.rmtree(root / DRIRC)
    code, out, answers = said(root, capsys)
    assert code == 1 and "  drirc: usr/share/drirc.d is not there; for which programs radv_vm_explicit_sync is on was not found out\n" in out, out
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere/00-radv-defaults.conf").write_text(FORZA)
    (root / DRIRC).symlink_to(tmp_path / "elsewhere")
    code, out, answers = said(root, capsys)
    assert code == 1 and "drirc: usr/share/drirc.d is a symbolic link" in out and "not followed; for which programs" in out and "ForzaHorizon" not in out, out


# ----------------------------------------------------------------------------------------------------------------------------------------------------- the call
def test_the_command_as_the_guide_gives_it(tmp_path):
    """With -I, as the comparison of two bases calls it: nothing of the folder it stands in or of the user's packages is used."""
    for name, more, code, answer in (("a", {}, 0, "NOT THERE"), ("b", {"module": True, "library": True}, 1, "ARRIVED"), ("c", {"kernel": NEWER}, 1, "LOOK AGAIN")):
        r = subprocess.run([sys.executable, "-I", str(TOOL), "--root", str(base(tmp_path / name, **more))], capture_output=True, text=True, cwd=tmp_path)
        assert r.returncode == code and f"\n{answer}: amdgpu-sparse-binding (KI-782). " in r.stdout and not r.stderr, r.stdout + r.stderr
    (tmp_path / "a" / LIBRARY).unlink()
    r = subprocess.run([sys.executable, "-I", str(TOOL), "--root", str(tmp_path / "a")], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 2 and "\nCOULD NOT BE FOUND OUT: amdgpu-sparse-binding (KI-782), because " in r.stdout, r.stdout + r.stderr
    for wrong in (["--root", str(tmp_path / "nothing")], ["--root", str(tmp_path / "b" / LIBRARY)], [], ["--root"]):
        r = subprocess.run([sys.executable, "-I", str(TOOL), *wrong], capture_output=True, text=True, cwd=tmp_path)
        assert r.returncode == 2 and r.stderr and "ARRIVED" not in r.stdout and "NOT THERE" not in r.stdout, r.stdout + r.stderr


# ---------------------------------------------------------------------------------------------------------------------- where the routine for a new base names it
COMPARE = REPO / "lab/compare-bases/compare.sh"
PODMAN = r"""#!/usr/bin/env bash
# stand-in: an image is "mounted" at $MOUNTS/<the last part of its name>
case "$1 $2" in
  "image exists" | "image unmount") exit 0 ;;
  "image mount") echo "$MOUNTS/${3##*/}" ;;
  "--version "*) echo "podman version 0 (a stand-in)" ;;
  *) echo "the stand-in was asked: $*" >&2; exit 1 ;;
esac
"""


def test_the_comparison_of_two_bases_has_the_section_among_those_it_runs_by_itself():
    text = COMPARE.read_text()
    by_default = re.search(r'^SECTIONS=\("\$@"\); \(\(\$\{#SECTIONS\[@\]\}\)\) \|\| SECTIONS=\(([a-z ]+)\)$', text, re.M)[1].split()
    assert "awaited" in by_default and all(re.search(rf"^s_{name}\(\) \{{", text, re.M) for name in by_default)
    assert re.search(r"^#\s+SECTION = " + " ".join(by_default) + r" \(default: all\)", text, re.M), "the list at the top names the same sections"
    body = re.search(r"^s_awaited\(\) \{.*?^\}$", text, re.M | re.S)[0]
    assert 'for n in new-desktop new-nvidia; do' in body and 'run python3 -B -I "$REPO/tools/awaited-repairs.py" --root "${MNT[$n]}"' in body and "old-" not in body


def test_the_section_of_the_comparison_on_made_up_mounts(tmp_path):
    """compare.sh itself, with a stand-in for podman that names a folder as an image's mount. The new desktop base has the repair, the new NVIDIA base has not, and the old bases are
    empty folders: read, they would be an error. Not shown here: the section with real mounts, on GitHub's machine."""
    repo, mounts, tools = tmp_path / "repo", tmp_path / "mounts", tmp_path / "bin"
    (repo / "lab").mkdir(parents=True)
    shutil.copytree(REPO / "lab/compare-bases", repo / "lab/compare-bases")
    (repo / "tools").mkdir()
    shutil.copy(TOOL, repo / "tools")
    (repo / "lab/bases.sh").write_text("DESKTOP_BASE=example.invalid/new-desktop-image\nNVIDIA_BASE=example.invalid/new-nvidia-image\n")
    (tmp_path / "old-bases.sh").write_text("DESKTOP_BASE=example.invalid/old-desktop-image\nNVIDIA_BASE=example.invalid/old-nvidia-image\n")
    base(mounts / "new-desktop-image", module=True, library=True, drirc={"00-radv-defaults.conf": FORZA})
    base(mounts / "new-nvidia-image")
    for name in ("old-desktop-image", "old-nvidia-image"):
        (mounts / name).mkdir()
    tools.mkdir()
    needed = re.search(r"^for c in (.*); do$", COMPARE.read_text(), re.M)[1].split()
    for name in ["podman", *(n for n in needed if not shutil.which(n))]:                      # the section uses none of the programs that this machine may lack
        (tools / name).write_text(PODMAN if name == "podman" else "#!/bin/sh\nexit 0\n")
        (tools / name).chmod(0o755)
    env = os.environ | {"PATH": f"{tools}:{os.environ['PATH']}", "MOUNTS": str(mounts), "OLD_BASES": str(tmp_path / "old-bases.sh"), "LOGS": str(tmp_path / "logs"), "W": str(tmp_path / "work")}
    r = subprocess.run(["bash", str(repo / "lab/compare-bases/compare.sh"), "awaited"], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "section awaited -> awaited.txt" in r.stdout and not r.stderr, r.stdout + r.stderr
    log = (tmp_path / "logs/awaited.txt").read_text()
    assert "# <new-desktop> = the root of: podman image mount example.invalid/new-desktop-image\n" in log and "# lab/compare-bases/compare.sh awaited\n" in log
    desktop, nvidia = log.split("--- <new-desktop>\n")[1].split("--- <new-nvidia>\n")
    assert "tools/awaited-repairs.py --root <new-desktop>\n" in desktop and "\nARRIVED: amdgpu-sparse-binding (KI-782). " in desktop and "is on for 3 programs" in desktop
    assert desktop.rstrip().endswith("(exit status 1)") and "\nNOT THERE: amdgpu-sparse-binding (KI-782). " in nvidia and nvidia.rstrip().endswith("(exit status 0)")
    assert "COULD NOT BE FOUND OUT" not in log and str(mounts) not in log and log.count("tools/awaited-repairs.py --root ") == 2


def test_the_guide_for_a_new_base_names_the_tool_and_its_answers():
    guide = (REPO / "docs/build-and-test.md").read_text()
    section = guide[guide.index("\n### Changing the base\n"):guide.index("\n### A version that only brings a newer kernel\n")]
    paragraph = next(p for p in section.split("\n\n") if "tools/awaited-repairs.py" in p)
    assert all(word in paragraph for word in ("`awaited.txt`", "ARRIVED", "PARTLY", "NOT THERE", "LOOK AGAIN", "COULD NOT BE FOUND OUT", "tools/unpack-base.py", "AWAITED", "**[UNTESTED]**"))
    assert f"]({'../' + REPAIR.page}#{REPAIR.section.lower().replace(' ', '-')})" in paragraph
