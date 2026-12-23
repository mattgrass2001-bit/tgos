"""E-268: the image build reads back its new initramfs and stops when the dracut module tgos-pin is not in it whole
(src/tgos/policy/initramfs.py, image/build/build.sh section 7c).

dracut goes on when install() cannot install a file or a link, so an initramfs without the pin's measurement, its IOMMU lock,
its crash restart or its panic restart would build and boot. These tests build initramfs files the way dracut writes them
(cpio newc; an uncompressed early part, then a gzip, xz or zstd part) and check the reader and the check. The published dev
build g866747a passes the same check: evidence/fixes/initramfs-contents/.
"""

from __future__ import annotations

import gzip
import importlib
import lzma
import os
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


def newc(entries: list[tuple], pad_to: int = 512, magic: bytes = b"070701") -> bytes:
    """A cpio newc archive of (name, mode, data[, ino, nlink]) as GNU cpio writes it (data of hard links on the last name)."""
    out = bytearray()
    for i, e in enumerate(entries + [("TRAILER!!!", 0, b"")]):
        name, mode, data = e[0], e[1], e[2]
        ino, nlink = (e[3], e[4]) if len(e) > 3 else (i + 1, 1)
        raw = name.encode() + b"\0"
        out += magic + b"".join(b"%08X" % v for v in (ino, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(raw), 0))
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
    for unit in ir.BASE_UNITS + ir.TARGETS:
        t[f"{ir.UNITS}/{unit}"] = (FILE | 0o644, b"[Unit]\nDescription=the base's unit\n")
    for target, unit in ir.BASE_WANTS:
        t[f"{ir.UNITS}/{target}.wants/{unit}"] = (LINK | 0o777, f"../{unit}".encode())
    t["usr/bin/bash"] = (FILE | 0o755, b"\x7fELF bash")
    for prog in ir.BASE_PROGRAMS:
        t[f"usr/bin/{prog}"] = (FILE | 0o755, f"\x7fELF {prog}".encode())
    t["usr/bin/sh"] = (LINK | 0o777, b"bash")
    # As in the published dev build: systemd's own file, the base's drop-in for another unit, Steam's limit.
    t["usr/lib/systemd/system.conf"] = (FILE | 0o644, b"[Manager]\n#CrashAction=freeze\n")
    t["usr/lib/systemd/system.conf.d/01-steam.conf"] = (FILE | 0o644, b"[Manager]\nDefaultLimitNOFILE=1024:1048576\n")
    t[f"{ir.UNITS}/systemd-udev-trigger.service.d/systemd-udev-trigger-no-reload.conf"] = (FILE | 0o644,
                                                                                         b"[Unit]\nRefuseManualStop=true\n")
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


def test_the_managers_settings_are_what_the_module_files_say():
    crash, mounts = (dict(ir._manager_settings((MODULE / f"tgos-{n}.conf").read_text())) for n in ("crash-reboot", "own-mounts"))
    assert crash == {"CrashAction": "reboot", "CrashShell": "no"}
    assert mounts == {k: "SYSTEMD_SYSROOT_FSTAB=/dev/null" for k in ("ManagerEnvironment", "DefaultEnvironment")}
    assert crash | mounts == ir.MANAGER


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
    (lambda b: b[:200], "the archive ends inside the header at byte"),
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
    ({"etc/systemd/system.conf.d/99-tgos-own-mounts.conf": b"[Manager]\n"}, "ManagerEnvironment=(unset)"),    # D-265
    ({"usr/lib/systemd/system.conf.d/zz-other.conf": b"[Manager]\nManagerEnvironment=\n"}, "ManagerEnvironment=, not"),
    ({"usr/lib/systemd/system.conf.d/zz-other.conf": b"[Manager]\nDefaultEnvironment=SYSTEMD_SYSROOT_FSTAB=/sysroot/etc/fstab\n"},
     "DefaultEnvironment=SYSTEMD_SYSROOT_FSTAB=/sysroot/etc/fstab"),
    ({"usr/lib/systemd/system.conf.d/zz-other.conf": b"[Manager]\nManagerEnvironment=LANG=C\n"}, "ManagerEnvironment=LANG=C"),
])
def test_a_later_setting_that_undoes_the_modules_own_stops_the_build(tmp_path, extra, said):
    tree = good_tree() | {n: (FILE | 0o644, d) for n, d in extra.items()}
    assert any(said in p for p in problems(tmp_path, tree))


@pytest.mark.parametrize("extra", [
    {"etc/systemd/system.conf": b"[Manager]\nManagerEnvironment=LANG=C\nDefaultEnvironment=A=b\n"},           # before the module's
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
    assert '\nif ! python3 -I -B - "$(tail -n 1 "$REPORT_DIR/initramfs-tgos.txt" | awk \'{print $2}\')" <<\'PY\'\n' in gate
    assert "initramfs.pin_problems(entries, Path(\"/\") / initramfs.MODULE)" in gate
    assert "sys.exit(1 if problems else 0)" in gate and "  exit 1\nfi\nrm -rf /var/tmp/tgos-initramfs" in gate
    assert s7c.index('bash "$CTX/image/build/build-initramfs.sh"') < s7c.index("# E-268")


def test_the_gate_reads_the_path_from_the_reports_last_line(tmp_path):
    """Release thread's review of PR 191: the gate takes the path from the report's last line, so a line that
    build-initramfs.sh might print before it cannot add words to the path."""
    text = BUILD.read_text()
    line = next(ln for ln in text.splitlines() if ln.startswith("if ! python3 -I -B - ") and "initramfs-tgos.txt" in ln)
    expr = line[len("if ! python3 -I -B - "):line.index(" <<'PY'")]
    (tmp_path / "initramfs-tgos.txt").write_text("build-initramfs: a note\nabc123  /usr/lib/modules/7.3.6/initramfs.img\n")
    r = subprocess.run(["bash", "-c", f"printf '%s\\n' {expr}"], capture_output=True, text=True,
                       env={"REPORT_DIR": str(tmp_path), "PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    assert r.stdout == "/usr/lib/modules/7.3.6/initramfs.img\n", (r.stdout, r.stderr)


def test_the_report_line_the_gate_reads_names_the_initramfs():
    """build-initramfs.sh's last line is `sha256sum "$out"`: the hash, two spaces, the path the gate reads."""
    text = (ROOT / "image/build/build-initramfs.sh").read_text().rstrip().splitlines()
    assert text[-1] == 'sha256sum "$out"' and "out=/usr/lib/modules/$KVER/initramfs.img" in "\n".join(text)


# --- review RI8 (evidence/fixes/initramfs-contents/review/REPORT.md) ------------------------------------------------------
def _with(tree: dict, extra: dict) -> dict:
    out = dict(tree)
    for n, v in extra.items():
        if v is None:
            out.pop(n, None)
        elif isinstance(v, str):
            out[n] = (LINK | 0o777, v.encode())
        else:
            out[n] = (FILE | 0o644, v)
    return out


@pytest.mark.parametrize("extra, said", [
    ({"etc/systemd/system/emergency.service.d/tgos-pcr-cap.conf": "/dev/null"},
     "/etc/systemd/system/emergency.service.d/tgos-pcr-cap.conf changes the unit emergency.service"),
    ({"run/systemd/system/rescue.service.d/tgos-pcr-cap.conf": b""},
     "/run/systemd/system/rescue.service.d/tgos-pcr-cap.conf changes the unit rescue.service"),
    ({f"{ir.UNITS}/emergency.service.d/zz.conf": b"[Service]\nExecStartPre=\n"}, "emergency.service.d/zz.conf changes"),
    ({f"{ir.UNITS}/dracut-.service.d/zz.conf": b"[Service]\nExecStartPre=\n"}, "changes the unit dracut-emergency.service"),
    ({"etc/systemd/system/systemd-pcrphase-initrd.service.d/tgos-protected.conf": b""}, "systemd-pcrphase-initrd.service"),
    ({f"{ir.UNITS}/systemd-.service.d/zz.conf": b"[Unit]\nConditionPathExists=/nowhere\n"}, "systemd-.service.d/zz.conf"),
    ({f"{ir.UNITS}/systemd-pcrphase-.service.d/zz.conf": b"[Unit]\nConditionPathExists=/nowhere\n"}, "pcrphase-.service.d"),
    ({f"{ir.UNITS}/service.d/zz.conf": b"[Unit]\nConditionPathExists=/nowhere\n"}, "changes the unit tgos-rawio-lock.service"),
    ({f"{ir.UNITS}/ostree-prepare-root.service.d/x.conf": b"[Service]\nExecStart=\n"}, "ostree-prepare-root.service"),
    ({"etc/systemd/system/systemd-pcrphase-initrd.service": "/dev/null"},
     "/etc/systemd/system/systemd-pcrphase-initrd.service replaces the unit systemd-pcrphase-initrd.service"),
    ({"usr/local/lib/systemd/system/emergency.service": b"[Service]\nExecStart=/bin/sh\n"}, "replaces the unit emergency"),
])
def test_what_would_undo_the_modules_drop_ins_or_the_base_units_it_needs_stops_the_build(tmp_path, extra, said):
    """RI8-1 and RI8-2: an /etc copy of a drop-in replaces it, a later one can reset ExecStartPre=, a prefix or type
    drop-in applies too, and a mask removes systemd's barrier. The published dev build has no such file (README)."""
    assert any(said in p for p in problems(tmp_path, _with(good_tree(), extra))), problems(tmp_path, _with(good_tree(), extra))


@pytest.mark.parametrize("unit", ir.BASE_UNITS)
def test_each_base_unit_the_pin_needs_must_be_there(tmp_path, unit):
    tree = _with(good_tree(), {f"{ir.UNITS}/{unit}": None})
    assert f"/{ir.UNITS}/{unit} is missing: the pin needs the base's unit" in problems(tmp_path, tree)
    tree = _with(good_tree(), {f"{ir.UNITS}/{unit}": "/dev/null"})
    assert f"/{ir.UNITS}/{unit} is a link: the pin needs the base's unit" in problems(tmp_path, tree)


@pytest.mark.parametrize("target, unit", ir.BASE_WANTS)
def test_each_base_start_link_the_pin_needs_must_be_there(tmp_path, target, unit):
    tree = _with(good_tree(), {f"{ir.UNITS}/{target}.wants/{unit}": None})
    assert f"no link {target}.wants/{unit}: {target} would not start it" in problems(tmp_path, tree)


def test_a_start_link_hidden_in_etc_stops_the_build_though_usr_lib_has_one(tmp_path):
    """RI8-6: for one name the highest directory's link wins, and a link to /dev/null there hides the lower one."""
    tree = _with(good_tree(), {"etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service": "/dev/null",
                               f"{ir.UNITS}/sysinit.target.wants/tgos-panic-restart.service": "../tgos-panic-restart.service"})
    assert ("/etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service does not lead to tgos-panic-restart.service: "
            "sysinit.target would not start it") in problems(tmp_path, tree)


@pytest.mark.parametrize("d", ["run/systemd/system", "usr/local/lib/systemd/system"])
def test_start_links_in_every_unit_directory_count(tmp_path, d):
    tree = good_tree()
    link = tree.pop("etc/systemd/system/initrd.target.wants/tgos-measure-deployment.service")
    tree[f"{d}/initrd.target.wants/tgos-measure-deployment.service"] = link
    assert problems(tmp_path, tree) == []


@pytest.mark.parametrize("extra, said", [
    ({"usr/lib/systemd/system.conf.d/zz.conf": "/usr/share/x.conf", "usr/share/x.conf": b"[Manager]\nCrashShell=yes\n"},
     "/usr/lib/systemd/system.conf.d/zz.conf leads to /usr/share/x.conf, which systemd reads and this check cannot"),
    ({"etc/systemd/system.conf.d/99-tgos-crash-reboot.conf": "/dev/null"}, "CrashAction=(unset)"),
    ({"usr/lib/systemd/system.conf.d/zz.conf": b"[Manager]\nCrashReboot=no\n"}, "CrashAction=freeze"),
    ({"etc/systemd/system.conf.d/99-tgos-crash-reboot.conf": b"",
      "usr/local/lib/systemd/system.conf": b"[Manager]\nCrashAction=freeze\n"}, "CrashAction=freeze"),
    ({"etc/systemd/system.conf.d/99-tgos-crash-reboot.conf": b"", "usr/lib/systemd/system.conf": None,
      "run/systemd/system.conf": "../../usr/share/s.conf"}, "leads to /usr/share/s.conf"),
])
def test_links_crash_reboot_and_every_main_file_are_read_as_systemd_reads_them(tmp_path, extra, said):
    """RI8-3 to RI8-5."""
    assert any(said in p for p in problems(tmp_path, _with(good_tree(), extra)))


@pytest.mark.parametrize("extra", [
    {"usr/lib/systemd/system.conf.d/zz.conf": b"[Manager]\nCrashShell=false\nCrashReboot=yes\n"},
    {"usr/lib/systemd/system.conf.d/zz.conf": b"[Manager]\nCrashShell=maybe\nCrashAction=explode\n"},   # refused values
    {"usr/lib/systemd/system.conf.d/zz.txt": b"[Manager]\nCrashAction=freeze\n"},                         # not a .conf
    {"etc/systemd/system.conf.d/99-tgos-crash-reboot.conf": "/usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf"},
    {"usr/bin/sleep": "coreutils", "usr/bin/coreutils": b"\x7fELF coreutils"},                             # RI8-7
])
def test_spellings_systemd_accepts_and_links_to_programs_pass(tmp_path, extra):
    assert problems(tmp_path, _with(good_tree(), extra)) == []


@pytest.mark.parametrize("gone, said", [("usr/bin/bash", "starts with /bin/bash, which is missing"),
                                        ("usr/bin/sh", "starts with /bin/sh, which is missing")])
def test_the_scripts_interpreters_must_be_there(tmp_path, gone, said):
    assert any(said in p for p in problems(tmp_path, _with(good_tree(), {gone: None})))


def test_a_directory_is_no_program(tmp_path):
    tree = _with(good_tree(), {"usr/bin/smartctl": None})
    tree["usr/bin/smartctl"] = (DIR | 0o755, b"")
    assert "the program smartctl is missing" in problems(tmp_path, tree)


def test_a_newc_archive_with_checksums_is_read_too(tmp_path):
    (tmp_path / "i.img").write_bytes(newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())], magic=b"070702"))
    entries, parts = ir.read(tmp_path / "i.img")
    assert parts == ["plain"] and ir.pin_problems(entries, MODULE) == []


def test_hard_links_whose_bytes_never_came_are_still_named(tmp_path):
    (tmp_path / "i.img").write_bytes(newc([("usr/libexec/tgos-x", FILE | 0o755, b"", 77, 2),
                                           ("usr/libexec/tgos-y", FILE | 0o755, b"", 77, 2)]))
    entries, _ = ir.read(tmp_path / "i.img")
    assert entries["usr/libexec/tgos-x"].data == b"" and entries["usr/libexec/tgos-y"].data == b""


def test_an_archive_cut_inside_a_file_it_skips_is_refused(tmp_path):
    raw = newc([("usr/lib/firmware/big.bin", FILE | 0o644, b"x" * 9000)])
    (tmp_path / "i.img").write_bytes(raw[:5000])
    with pytest.raises(ValueError, match="the archive ends inside /usr/lib/firmware/big.bin"):
        ir.read(tmp_path / "i.img")


@pytest.mark.parametrize("compress", ["gzip", "xz", pytest.param("zstd", marks=pytest.mark.skipif(
    not shutil.which("zstd"), reason="no zstd program"))])
def test_a_damaged_compressed_part_is_refused_not_misread(tmp_path, compress):
    p = image(tmp_path, good_tree(), compress=compress)
    raw = p.read_bytes()
    p.write_bytes(raw[:len(raw) // 2] + bytes(64) + raw[len(raw) // 2 + 64:len(raw) - 3000])
    with pytest.raises(ValueError):
        ir.read(p)


@pytest.mark.skipif(not shutil.which("zstd"), reason="no zstd program")
def test_much_data_after_the_trailer_of_a_zstd_part_is_read_through(tmp_path):
    """RI8-7: the program is read to its end before it is closed, or it dies of SIGPIPE and a good file is refused."""
    main = newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())]) + bytes(1 << 20)
    (tmp_path / "i.img").write_bytes(subprocess.run(["zstd", "-q", "-c"], input=main, capture_output=True, check=True).stdout)
    entries, parts = ir.read(tmp_path / "i.img")
    assert parts == ["zstd"] and ir.pin_problems(entries, MODULE) == []


def _gate(tmp_path: Path, img: Path) -> subprocess.CompletedProcess:
    """RI8-9: the build's own heredoc, run on a test image (its two paths pointed at this checkout)."""
    text = BUILD.read_text()
    gate = text[text.index("# E-268"):]
    code = gate[gate.index("<<'PY'\n") + 7:gate.index("\nPY\n")]
    assert code.count('"/usr/lib/tgos/src"') == 1 and code.count('Path("/") / initramfs.MODULE') == 1
    code = code.replace('"/usr/lib/tgos/src"', repr(str(ROOT / "src")))
    code = code.replace('Path("/") / initramfs.MODULE', f"Path({str(ROOT / 'image/files')!r}) / initramfs.MODULE")
    return subprocess.run(["python3", "-I", "-B", "-", str(img)], input=code, capture_output=True, text=True)


def test_the_builds_own_code_passes_a_whole_module_and_stops_on_a_missing_file(tmp_path):
    ok = _gate(tmp_path, image(tmp_path, good_tree()))
    assert ok.returncode == 0, ok.stderr
    assert "0 problems" in ok.stdout and "CrashAction=reboot, CrashShell=no" in ok.stdout
    tree = _with(good_tree(), {"usr/libexec/tgos-rawio-lock": None})
    bad = _gate(tmp_path, image(tmp_path, tree, name="bad.img"))
    assert bad.returncode == 1 and "TGOS initramfs: /usr/libexec/tgos-rawio-lock is missing" in bad.stderr


@pytest.mark.parametrize("extra, said", [
    ({f"{ir.UNITS}/rd-shell.service": "emergency.service", f"{ir.UNITS}/rd-shell.service.d/x.conf": b"[Service]\nExecStartPre=\n"},
     "/usr/lib/systemd/system/rd-shell.service.d/x.conf changes the unit emergency.service"),
    ({"run/systemd/generator/rescue.service.d/x.conf": b"[Service]\nExecStartPre=\n"}, "changes the unit rescue.service"),
    ({"run/systemd/generator.late/emergency.service.d/x.conf": b""}, "changes the unit emergency.service"),
    ({"etc/systemd/system.control/systemd-pcrphase-initrd.service": "/dev/null"}, "replaces the unit systemd-pcrphase-initrd"),
    ({"run/systemd/transient/tgos-rawio-lock.service": b"[Service]\nExecStart=/bin/true\n"}, "replaces the unit tgos-rawio-lock"),
])
def test_every_directory_of_systemds_unit_path_and_aliases_count(tmp_path, extra, said):
    """systemd v262 src/shared/path-lookup.c lists twelve unit directories for the system manager, and reads the drop-ins
    of every name of a unit (src/core/unit.c, unit_load_dropin)."""
    assert any(said in p for p in problems(tmp_path, _with(good_tree(), extra)))


def test_a_unit_in_the_late_generator_directory_does_not_replace_the_base_one(tmp_path):
    assert problems(tmp_path, _with(good_tree(), {"run/systemd/generator.late/emergency.service": b"[Unit]\n"})) == []


@pytest.mark.parametrize("text, want", [
    ("[Manager]\nCrashAction=\\\n  freeze\n", [("CrashAction", "freeze")]),        # a continued line
    ("[Manager]\nCrashAction=\\\n# note\nfreeze\n", [("CrashAction", "freeze")]),  # a comment inside it is dropped
    ("[Manager]\nCrashAction=Reboot\n", []),                                       # names are exact: systemd ignores it
    ("[Manager]\nCrashAction=\n", [("CrashAction", "freeze")]),                     # empty is the default
    ("[Manager]\nCrashReboot=\n", [("CrashAction", "reboot")]),
    ("[Manager]\nCrashShell=\nCrashShell=ON\n", [("CrashShell", "yes")]),
    ("[Manager]\n  ; CrashAction=freeze\nCrashAction=reboot\\\\\n", []),            # ends in an escaped backslash
])
def test_settings_are_read_as_systemd_v262_reads_them(text, want):
    """src/shared/conf-parser.c (continuations, config_parse_bool), src/core/main.c (CrashReboot, CrashAction with the
    default freeze), src/basic/parse-util.c (parse_boolean ignores case)."""
    assert ir._manager_settings(text) == want


@pytest.mark.parametrize("compress", ["gzip", "xz", pytest.param("zstd", marks=pytest.mark.skipif(
    not shutil.which("zstd"), reason="no zstd program"))])
def test_a_part_whose_end_is_cut_after_the_trailer_is_refused(tmp_path, compress):
    """The compressed part is read to its end: a cut end, which the kernel would refuse, is found even when the archive's
    trailer came before it."""
    main = newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())]) + bytes(1 << 18)
    packed = {"gzip": lambda b: gzip.compress(b), "xz": lambda b: lzma.compress(b),
              "zstd": lambda b: subprocess.run(["zstd", "-q", "-c"], input=b, capture_output=True, check=True).stdout}[compress](main)
    (tmp_path / "i.img").write_bytes(packed[:-8])
    with pytest.raises(ValueError, match=f"zstd exited with|the {compress} part cannot be read"):
        ir.read(tmp_path / "i.img")


@pytest.mark.parametrize("compress", ["gzip", "xz", pytest.param("zstd", marks=pytest.mark.skipif(
    not shutil.which("zstd"), reason="no zstd program"))])
def test_a_second_archive_after_the_trailer_of_the_compressed_part_is_refused(tmp_path, compress):
    """The kernel reads on after a trailer, so a second archive could replace the module's files; dracut writes one."""
    tree = good_tree()
    main = newc([(n, m, d) for n, (m, d) in sorted(tree.items())])
    main += newc([("usr/libexec/tgos-rawio-lock", FILE | 0o755, b"#!/bin/sh\nexit 0\n")])
    packed = {"gzip": gzip.compress, "xz": lzma.compress,
              "zstd": lambda b: subprocess.run(["zstd", "-q", "-c"], input=b, capture_output=True, check=True).stdout}[compress](main)
    (tmp_path / "i.img").write_bytes(packed)
    with pytest.raises(ValueError, match=f"the {compress} part holds more than one archive"):
        ir.read(tmp_path / "i.img")


@pytest.mark.parametrize("prog", ir.BASE_PROGRAMS)
def test_the_base_programs_the_scripts_run_must_be_there(tmp_path, prog):
    assert f"the program {prog} is missing" in problems(tmp_path, _with(good_tree(), {f"usr/bin/{prog}": None}))


def test_the_scripts_run_no_other_program_from_outside_the_shell():
    """Each command at the start of a script line is a shell builtin, a function of the script, or a program the check
    requires (PROGRAMS, BASE_PROGRAMS): a new one has to be added to the check."""
    builtins = {"if", "then", "else", "elif", "fi", "for", "while", "do", "done", "case", "esac", "set", "export", "echo",
                "printf", "read", "exit", "return", "break", "continue", "local", "readonly", "true", "false", "shift", "[",
                "test", "exec", ":", "wait", "trap", "unset", "cd", "{", "}", "!", "eval", "command", "kill"}
    unknown = set()
    for script in MODULE.glob("tgos-*.sh"):
        text = script.read_text()
        funcs = set(re.findall(r"^\s*([a-z_][a-z0-9_]*)\s*\(\)", text, re.M))
        heredoc = None
        for line in text.splitlines():
            s = line.strip()
            if heredoc is not None:                       # the body of a here-document is text
                heredoc = None if s == heredoc else heredoc
                continue
            m = re.search(r"<<-?'?([A-Z]+)'?$", s)
            heredoc = m[1] if m else None
            if not s or s.startswith(("#", "((")) or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", s):
                continue
            word = re.split(r"[\s;|&()]", s.lstrip("!({ "), maxsplit=1)[0]
            if word and re.fullmatch(r"[a-z][a-z0-9_.-]*", word) and word not in builtins | funcs:
                unknown.add((script.name, word))
    allowed = set(ir.PROGRAMS) | set(ir.BASE_PROGRAMS)
    assert {(n, w) for n, w in unknown if w not in allowed} == set()



# --- second review (evidence/fixes/initramfs-contents/review2/REPORT.md) -----------------------------------------------------
@pytest.mark.parametrize("extra, said", [
    ({"etc/systemd/system/emergency.service.d": "/usr/share/x", "usr/share/x/zz.conf": b"[Service]\nExecStartPre=\n"},
     "/etc/systemd/system/emergency.service.d is a link to /usr/share/x"),
    ({f"{ir.UNITS}/service.d": "/usr/share/x", "usr/share/x/zz.conf": b"[Unit]\nConditionPathExists=/no\n"},
     f"/{ir.UNITS}/service.d is a link"),
    ({"etc/systemd/system.conf.d": "/usr/share/c", "usr/share/c/zz.conf": b"[Manager]\nCrashAction=freeze\n"},
     "/etc/systemd/system.conf.d is a link to /usr/share/c"),
    ({"usr/local/lib/systemd/system": "/usr/share/u", "usr/share/u/emergency.service": b"[Service]\nExecStart=/bin/sh\n"},
     "/usr/local/lib/systemd/system is a link"),
    ({"run/systemd": "/usr/share/r"}, "/run/systemd is a link"),
    ({"etc/systemd/system/sysinit.target.wants": "/usr/share/w"}, "sysinit.target.wants is a link"),
    ({"etc/systemd/system.conf.d/01-steam.conf": "/dev/null"}, "01-steam.conf leads to /dev/null: systemd may then read none"),
    ({"etc/systemd/system.conf": "/dev/null"}, "/etc/systemd/system.conf leads to /dev/null"),
    ({f"{ir.UNITS}/emergency.service": b""}, f"/{ir.UNITS}/emergency.service is empty"),
    ({f"{ir.UNITS}/systemd-pcrphase-initrd.service": b""}, "systemd-pcrphase-initrd.service is empty"),
    ({f"{ir.UNITS}/initrd.target": "/dev/null"}, f"/{ir.UNITS}/initrd.target is a link"),
    ({"etc/systemd/system/sysinit.target": "/dev/null"}, "/etc/systemd/system/sysinit.target replaces the unit sysinit.target"),
    ({"etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service": b""},
     "/etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service does not lead to tgos-panic-restart.service"),
    ({"etc/systemd/system/rd-shell.service": f"/{ir.UNITS}/rescue.service",
      "run/systemd/system/rd-shell.service.d/x.conf": b"[Service]\nExecStartPre=\n"}, "changes the unit rescue.service"),
    ({"usr/lib/systemd/system.conf.d/zz.conf": "zz.conf"}, "zz.conf leads to a loop of links"),
])
def test_what_the_second_review_found_stops_the_build(tmp_path, extra, said):
    """N1 linked directories, N4 a masked configuration file, N6 empty files that mask, a masked target, an alias in
    /etc, a link loop."""
    got = problems(tmp_path, _with(good_tree(), extra))
    assert any(said in p for p in got), got


@pytest.mark.parametrize("text, want", [
    ("[Manager]\nCrashShell=yes \\", [("CrashShell", "yes")]),               # N2: a continued last line
    ("\ufeff[Manager]\nCrashShell=yes\n", [("CrashShell", "yes")]),           # N3: a byte-order mark
    ("[Manager]\nCrashAction=freeze\\\\\n", []),                           # an even count of backslashes
    ("[Manager]\nCrashAction=free\\\nze\n", []),                            # joined with a space: "free ze", refused
])
def test_file_edges_are_read_as_systemd_reads_them(text, want):
    assert ir._manager_settings(text) == want


def test_the_first_main_file_counts_and_a_nested_file_does_not(tmp_path):
    tree = _with(good_tree(), {"etc/systemd/system.conf": b"[Manager]\nCrashShell=yes\n",
                               "usr/lib/systemd/system.conf.d/sub/zz.conf": b"[Manager]\nCrashAction=freeze\n"})
    found, sources, unread = ir.manager_settings(_entries(tmp_path, tree))
    assert found == ir.MANAGER and unread == []
    assert sources[0].startswith("etc/systemd/system.conf: ") and len(sources) == 3        # and the module's two files
    tree["etc/systemd/system.conf.d/99-tgos-crash-reboot.conf"] = (FILE | 0o644, b"")
    tree["etc/systemd/system.conf.d/99-tgos-own-mounts.conf"] = (FILE | 0o644, b"")
    found, _, _ = ir.manager_settings(_entries(tmp_path, tree))
    assert found == {"CrashShell": "yes"}


def _entries(tmp_path: Path, tree: dict) -> dict:
    p = image(tmp_path, tree, name="e.img")
    return ir.read(p)[0]


@pytest.mark.parametrize("compress", ["gzip", "xz"])
def test_anything_after_the_compressed_part_is_refused(tmp_path, compress):
    """N5: the kernel unpacks what follows the compressed part too."""
    main = newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())])
    packed = {"gzip": gzip.compress, "xz": lzma.compress}[compress](main)
    after = newc([("usr/libexec/tgos-rawio-lock", FILE | 0o755, b"#!/bin/sh\nexit 0\n")])
    for tail in (after, bytes(512) + after, bytes(4096)):
        (tmp_path / "i.img").write_bytes(packed + tail)
        if tail.strip(b"\0"):
            with pytest.raises(ValueError, match=f"the file holds more after the {compress} part"):
                ir.read(tmp_path / "i.img")
        else:
            assert ir.read(tmp_path / "i.img")[1] == [compress]


@pytest.mark.parametrize("compress", ["gzip", "xz"])
def test_streams_of_one_kind_that_follow_each_other_are_one_part(tmp_path, compress):
    main = newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())])
    c = {"gzip": gzip.compress, "xz": lzma.compress}[compress]
    (tmp_path / "i.img").write_bytes(c(main[:3000]) + c(main[3000:]))
    entries, parts = ir.read(tmp_path / "i.img")
    assert parts == [compress] and ir.pin_problems(entries, MODULE) == []


def _zstd_module():
    for name in ("compression.zstd", "backports.zstd"):
        try:
            return importlib.import_module(name)
        except ImportError:
            pass
    return None


@pytest.mark.skipif(_zstd_module() is None or not shutil.which("zstd"), reason="no zstd module (Python 3.14) or program")
def test_pythons_zstd_module_reads_the_part_and_what_follows(tmp_path, monkeypatch):
    """The image build's Python 3.14 reads zstd with its own module: the part's end is known, and what follows is judged."""
    monkeypatch.setattr(ir, "_zstd", _zstd_module)
    main = newc([(n, m, d) for n, (m, d) in sorted(good_tree().items())])
    z = lambda b: subprocess.run(["zstd", "-q", "-c"], input=b, capture_output=True, check=True).stdout  # noqa: E731
    early = newc([("kernel/x86/microcode/AuthenticAMD.bin", FILE | 0o644, b"ucode")])
    (tmp_path / "i.img").write_bytes(early + bytes(512 - len(early) % 512) + z(main) + bytes(100))
    entries, parts = ir.read(tmp_path / "i.img")
    assert parts == ["plain", "zstd"] and ir.pin_problems(entries, MODULE) == []
    (tmp_path / "i.img").write_bytes(z(main[:5000]) + z(main[5000:]))
    assert ir.read(tmp_path / "i.img")[1] == ["zstd"]
    (tmp_path / "i.img").write_bytes(z(main) + newc([("x", FILE | 0o644, b"x")]))
    with pytest.raises(ValueError, match="the file holds more after the zstd part"):
        ir.read(tmp_path / "i.img")
    (tmp_path / "i.img").write_bytes(z(main)[:-8])
    with pytest.raises(ValueError, match="the zstd part cannot be read"):
        ir.read(tmp_path / "i.img")
