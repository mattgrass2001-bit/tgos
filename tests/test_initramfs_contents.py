"""E-268: the image build reads back its new initramfs and stops when the dracut module tgos-pin is not in it whole
(src/tgos/policy/initramfs.py, image/build/build.sh section 7c).

dracut goes on when install() cannot install a file or a link, so an initramfs without the pin's measurement, its IOMMU lock,
its crash restart or its panic restart would build and boot. These tests build initramfs files the way dracut writes them
(cpio newc; an uncompressed early part, then a gzip, xz or zstd part) and check the reader and the check. The published dev
build g866747a passes the same check: evidence/fixes/initramfs-contents/.
"""

from __future__ import annotations

import gzip
import lzma
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tgos.policy import initramfs as ir

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "image/files" / ir.MODULE
BUILD = ROOT / "image/build/build.sh"

FILE, LINK, DIR = 0o100000, 0o120000, 0o040000


def newc(entries: list[tuple], pad_to: int = 512) -> bytes:
    """A cpio newc archive of (name, mode, data[, ino, nlink]) as GNU cpio writes it (data of hard links on the last name)."""
    out = bytearray()
    for i, e in enumerate(entries + [("TRAILER!!!", 0, b"")]):
        name, mode, data = e[0], e[1], e[2]
        ino, nlink = (e[3], e[4]) if len(e) > 3 else (i + 1, 1)
        raw = name.encode() + b"\0"
        out += b"070701" + b"".join(b"%08X" % v for v in (ino, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(raw), 0))
        out += raw + b"\0" * ((-(110 + len(raw))) % 4)
        out += data + b"\0" * ((-len(data)) % 4)
    out += b"\0" * ((-len(out)) % pad_to)
    return bytes(out)


def good_tree() -> dict[str, tuple[int, bytes]]:
    """An initramfs as module-setup.sh's install() leaves it, with a few of dracut's own files around it."""
    t: dict[str, tuple[int, bytes]] = {}
    for path, (src, mode) in ir.FILES.items():
        t[path] = (FILE | (mode or 0o644), (MODULE / src).read_bytes())
    for target, unit in ir.WANTS:
        t[f"etc/systemd/system/{target}.wants/{unit}"] = (LINK | 0o777, f"/usr/lib/systemd/system/{unit}".encode())
    for prog in ir.PROGRAMS:
        where = "usr/lib/systemd" if prog.startswith("systemd-") else "usr/bin"
        t[f"{where}/{prog}"] = (FILE | 0o755, b"\x7fELF program")
    t["usr/lib/systemd/system.conf.d/01-steam.conf"] = (FILE | 0o644, b"[Manager]\nDefaultLimitNOFILE=1024:1048576\n")
    t["usr/lib/systemd/system/sysinit.target"] = (FILE | 0o644, b"[Unit]\nDescription=System Initialization\n")
    t["bin"] = (LINK | 0o777, b"usr/bin")
    t["init"] = (LINK | 0o777, b"usr/lib/systemd/systemd")
    return t


def image(tmp_path: Path, tree: dict, compress: str = "gzip", early: bool = True, name: str = "initramfs.img") -> Path:
    main = newc([(n, m, d) for n, (m, d) in sorted(tree.items())])
    if compress == "gzip":
        main = gzip.compress(main, mtime=0)
    elif compress == "xz":
        main = lzma.compress(main, check=lzma.CHECK_CRC32)
    elif compress == "zstd":
        main = subprocess.run(["zstd", "-q", "-c"], input=main, capture_output=True, check=True).stdout
    early_part = newc([("kernel", DIR | 0o755, b""), ("kernel/x86/microcode/AuthenticAMD.bin", FILE | 0o644, b"ucode")])
    p = tmp_path / name
    p.write_bytes((early_part if early else b"") + main)
    return p


def problems(tmp_path: Path, tree: dict, **kw) -> list[str]:
    entries, _ = ir.read(image(tmp_path, tree, **kw))
    return ir.pin_problems(entries, MODULE)


# --- the list matches module-setup.sh ------------------------------------------------------------------------------------
def _setup() -> str:
    return (MODULE / "module-setup.sh").read_text()


def test_the_files_are_those_module_setup_installs():
    text = _setup()
    got = {}
    for src, dest in re.findall(r'^\s*inst_simple "\$moddir/([^"]+)" "?([^"\s]+)"?\s*$', text, re.M):
        if "$u" not in dest:                                                  # the loop below
            got[dest.replace("$systemdsystemunitdir", ir.UNITS).lstrip("/")] = src
    loop = re.search(r'for u in ([a-z -]+); do\s*\n\s*inst_simple "\$moddir/([^"]+)" "\$systemdsystemunitdir/\$u\.service\.d/'
                     r'([^"]+)"', text)
    for u in loop.group(1).split():
        got[f"{ir.UNITS}/{u}.service.d/{loop.group(3)}"] = loop.group(2)
    m = re.search(r'command install -D -m (\d+) "\$moddir/([^"]+)" "\$initdir/([^"]+)"', text)
    got[m.group(3)] = m.group(2)
    assert got == {k: v[0] for k, v in ir.FILES.items()}
    assert oct(ir.FILES[m.group(3)][1]) == "0o" + m.group(1).lstrip("0")


def test_the_scripts_are_those_install_makes_executable():
    chmod = re.search(r'chmod 0755 ((?:"\$initdir/[^"]+"\s*\\?\s*)+)', _setup()).group(1)
    made = set(re.findall(r'"\$initdir/([^"]+)"', chmod))
    assert made == {p for p, (_, mode) in ir.FILES.items() if mode == 0o755}


def test_the_start_links_are_those_install_adds():
    got = re.findall(r"add-wants (\S+) (\S+)", _setup())
    assert tuple(got) == ir.WANTS


def test_the_programs_are_those_check_and_install_name():
    text = _setup()
    in_check = re.search(r"for b in ([^;]+); do", text).group(1).split()
    in_install = re.search(r"inst_multiple ([^\n]+)", text).group(1).split()
    assert {p.rsplit("/", 1)[-1] for p in in_check} | set(in_install) == set(ir.PROGRAMS)


def test_the_crash_restart_is_what_the_module_file_says():
    assert ir._manager_settings((MODULE / "tgos-crash-reboot.conf").read_text()) == ir.MANAGER


# --- the reader --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("compress", ["gzip", "xz", "none",
                                      pytest.param("zstd", marks=pytest.mark.skipif(not shutil.which("zstd"),
                                                                                     reason="no zstd program"))])
@pytest.mark.parametrize("early", [True, False])
def test_a_whole_module_passes(tmp_path, compress, early):
    entries, parts = ir.read(image(tmp_path, good_tree(), compress=compress, early=early))
    assert ir.pin_problems(entries, MODULE) == []
    assert parts == (["plain"] if early else []) + (["plain"] if compress == "none" else [compress])
    assert entries["kernel/x86/microcode/AuthenticAMD.bin"].kind == "file" if early else True


def test_the_reader_keeps_only_what_the_check_reads(tmp_path):
    tree = good_tree() | {"usr/lib/firmware/big.bin": (FILE | 0o644, b"x" * 5000)}
    entries, _ = ir.read(image(tmp_path, tree))
    assert entries["usr/lib/firmware/big.bin"].data is None and entries["usr/lib/firmware/big.bin"].kind == "file"
    assert entries["usr/bin/smartctl"].data is None
    assert entries["init"].data == b"usr/lib/systemd/systemd"                    # links always keep their target


def test_hard_links_get_their_bytes_from_the_last_name(tmp_path):
    body = (MODULE / "tgos-pcr-cap.conf").read_bytes()
    names = [f"{ir.UNITS}/{u}.service.d/tgos-pcr-cap.conf" for u in ("emergency", "rescue", "dracut-emergency")]
    tree = {n: v for n, v in good_tree().items() if n not in names}
    plain = [(n, m, d) for n, (m, d) in sorted(tree.items())]
    plain += [(n, FILE | 0o644, b"" if i < 2 else body, 4242, 3) for i, n in enumerate(names)]
    (tmp_path / "i.img").write_bytes(gzip.compress(newc(plain)))
    entries, _ = ir.read(tmp_path / "i.img")
    assert [entries[n].data for n in names] == [body] * 3
    assert ir.pin_problems(entries, MODULE) == []


def test_a_later_part_replaces_an_earlier_ones_file(tmp_path):
    """The kernel unpacks the parts in order, so the last copy of a name is the one the initrd sees."""
    early = newc([(f"{ir.UNITS}/tgos-rawio-lock.service", FILE | 0o644, b"[Service]\nExecStart=/bin/true\n")])
    main = gzip.compress(newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())]))
    (tmp_path / "i.img").write_bytes(early + main)
    entries, parts = ir.read(tmp_path / "i.img")
    assert parts == ["plain", "gzip"] and ir.pin_problems(entries, MODULE) == []
    (tmp_path / "j.img").write_bytes(newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())]) + early)
    entries, _ = ir.read(tmp_path / "j.img")
    assert any("tgos-rawio-lock.service differs" in p for p in ir.pin_problems(entries, MODULE))


@pytest.mark.parametrize("damage, said", [
    (lambda b: b"070799" + b[6:], "unknown data"),
    (lambda b: b[:b.index(b"070701", 110)] + b"070799" + b[b.index(b"070701", 110) + 6:], "no cpio header at byte"),
    (lambda b: b[:200], "ends in the middle"),
    (lambda b: b[:6] + b"ZZZZZZZZ" + b[14:], "not hexadecimal"),
    (lambda b: b"PK\x03\x04" + b[4:], "unknown data"),
])
def test_a_damaged_initramfs_is_refused_not_misread(tmp_path, damage, said):
    raw = newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())])
    (tmp_path / "i.img").write_bytes(damage(raw))
    with pytest.raises(ValueError, match=said):
        ir.read(tmp_path / "i.img")


def test_too_many_entries_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "MAX_ENTRIES", 10)
    with pytest.raises(ValueError, match="more than 10 entries"):
        ir.read(image(tmp_path, good_tree()))


# --- the check ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", sorted(ir.FILES))
def test_each_missing_file_stops_the_build(tmp_path, path):
    tree = good_tree()
    del tree[path]
    assert f"/{path} is missing" in problems(tmp_path, tree)


@pytest.mark.parametrize("path", sorted(ir.FILES))
def test_each_changed_file_stops_the_build(tmp_path, path):
    tree = good_tree()
    mode, data = tree[path]
    tree[path] = (mode, data + b"\n# changed\n")
    assert any(p.startswith(f"/{path} differs") for p in problems(tmp_path, tree))


@pytest.mark.parametrize("path", sorted(p for p, (_, m) in ir.FILES.items() if m == 0o755))
def test_a_script_that_cannot_run_stops_the_build(tmp_path, path):
    tree = good_tree()
    tree[path] = (FILE | 0o644, tree[path][1])
    assert f"/{path} has mode 0644, not 0755" in problems(tmp_path, tree)


def test_a_link_where_a_file_belongs_stops_the_build(tmp_path):
    tree = good_tree()
    tree["usr/libexec/tgos-rawio-lock"] = (LINK | 0o777, b"/bin/true")
    assert "/usr/libexec/tgos-rawio-lock is a link, not the module's file tgos-rawio-lock.sh" in problems(tmp_path, tree)


def test_a_file_too_large_to_read_stops_the_build(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "MAX_KEPT", 10)
    assert any("is larger than 10 bytes" in p for p in problems(tmp_path, good_tree()))


@pytest.mark.parametrize("target, unit", ir.WANTS)
def test_each_missing_start_link_stops_the_build(tmp_path, target, unit):
    tree = good_tree()
    del tree[f"etc/systemd/system/{target}.wants/{unit}"]
    assert f"no link {target}.wants/{unit}: {target} would not start it" in problems(tmp_path, tree)


def test_a_start_link_in_usr_lib_counts_and_one_to_another_unit_does_not(tmp_path):
    tree = good_tree()
    link = tree.pop("etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service")
    tree["usr/lib/systemd/system/sysinit.target.wants/tgos-panic-restart.service"] = link
    assert problems(tmp_path, tree) == []
    tree["usr/lib/systemd/system/sysinit.target.wants/tgos-panic-restart.service"] = (LINK | 0o777, b"/dev/null")
    assert any("sysinit.target.wants/tgos-panic-restart.service" in p for p in problems(tmp_path, tree))


@pytest.mark.parametrize("prog", ir.PROGRAMS)
def test_each_missing_program_stops_the_build(tmp_path, prog):
    tree = {n: v for n, v in good_tree().items() if not n.endswith("/" + prog)}
    assert f"the program {prog} is missing" in problems(tmp_path, tree)


def test_the_bases_etc_prepare_root_conf_stops_the_build(tmp_path):
    tree = good_tree() | {"etc/ostree/prepare-root.conf": (FILE | 0o644, b"[composefs]\nenabled = yes\n")}
    assert any(p.startswith("/etc/ostree/prepare-root.conf is there") for p in problems(tmp_path, tree))


@pytest.mark.parametrize("extra, said", [
    ({"usr/lib/systemd/system.conf.d/zz-other.conf": b"[Manager]\nCrashAction=freeze\n"}, "CrashAction=freeze"),
    ({"etc/systemd/system.conf.d/99-tgos-crash-reboot.conf": b"[Manager]\n"}, "CrashAction=(unset)"),
    ({"run/systemd/system.conf.d/99-zz.conf": b"[Manager]\nCrashShell=yes\n"}, "CrashShell=yes"),
    ({"etc/systemd/system.conf.d/99-tgos-crash-reboot.conf": b"[Manager]\n",           # ours emptied: the main file's
      "etc/systemd/system.conf": b"[Manager]\nCrashAction=freeze\n"}, "CrashAction=freeze"),   # setting is what is left
])
def test_a_later_setting_that_undoes_the_crash_restart_stops_the_build(tmp_path, extra, said):
    tree = good_tree() | {n: (FILE | 0o644, d) for n, d in extra.items()}
    assert any(said in p for p in problems(tmp_path, tree))


@pytest.mark.parametrize("extra", [
    {"etc/systemd/system.conf": b"[Manager]\nCrashAction=freeze\n"},                # the drop-in comes after the main file
    {"usr/lib/systemd/system.conf.d/50-other.conf": b"[Manager]\nCrashAction=poweroff\n"},   # before ours by name
    {"usr/lib/systemd/system.conf.d/zz-other.conf": b"[Unit]\nCrashAction=freeze\n# [Manager]\n"},  # another section
])
def test_settings_that_systemd_reads_before_ours_do_not_count(tmp_path, extra):
    tree = good_tree() | {n: (FILE | 0o644, d) for n, d in extra.items()}
    assert problems(tmp_path, tree) == []


@pytest.mark.parametrize("extra", [
    "etc/systemd/system/tgos-rawio-lock.service",
    "run/systemd/system/tgos-measure-deployment.service",
    "usr/lib/systemd/system/tgos-panic-restart.service.d/10-off.conf",
    "etc/systemd/system/tgos-pin-config.service.d/x.conf",
    "usr/lib/systemd/system/tgos-.service.d/x.conf",
    "usr/lib/systemd/system/tgos-initrd-.service.d/x.conf",
])
def test_a_unit_or_drop_in_that_changes_the_modules_units_stops_the_build(tmp_path, extra):
    tree = good_tree() | {extra: (LINK | 0o777, b"/dev/null") if extra.endswith(".service") else
                          (FILE | 0o644, b"[Service]\nExecStart=\n")}
    assert any(p.startswith(f"/{extra} ") for p in problems(tmp_path, tree))


# --- the build ---------------------------------------------------------------------------------------------------------
def test_the_image_build_reads_its_initramfs_back_and_stops_on_a_problem():
    text = BUILD.read_text()
    s7c = text[text.index("# --- 7c."):text.index("# --- 8b.")]
    gate = s7c[s7c.index("# E-268"):]
    assert '\nif ! python3 -I -B - "$(awk \'{print $2}\' "$REPORT_DIR/initramfs-tgos.txt")" <<\'PY\'\n' in gate
    assert "initramfs.pin_problems(entries, Path(\"/\") / initramfs.MODULE)" in gate
    assert "sys.exit(1 if problems else 0)" in gate and "  exit 1\nfi\nrm -rf /var/tmp/tgos-initramfs" in gate
    assert s7c.index('bash "$CTX/image/build/build-initramfs.sh"') < s7c.index("# E-268")


def test_the_report_line_the_gate_reads_names_the_initramfs():
    """build-initramfs.sh's last line is `sha256sum "$out"`: the hash, two spaces, the path the gate reads."""
    text = (ROOT / "image/build/build-initramfs.sh").read_text().rstrip().splitlines()
    assert text[-1] == 'sha256sum "$out"' and "out=/usr/lib/modules/$KVER/initramfs.img" in "\n".join(text)
