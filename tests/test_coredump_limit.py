"""Everyday annoyance 14 of docs/linux-annoyances.md: a crashed game's core dump of 10 to 30 GiB that systemd-coredump writes and compresses (systemd's limit is 32 GiB on 64-bit).
TGOS limits one core to 2 GiB. UNIT: the file that goes into the image is read, and systemd-analyze (the real systemd's own reader) is asked what it finds. Nothing was crashed."""
from __future__ import annotations

import configparser
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
CONF = FILES / "usr" / "lib" / "systemd" / "coredump.conf.d" / "90-tgos-core-size.conf"

GIB = 1024 ** 3
SYSTEMD_DEFAULT = 32 * GIB                       # systemd v258, src/coredump/coredump.c: PROCESS_SIZE_MAX and EXTERNAL_SIZE_MAX on a 64-bit system


def iec(text: str) -> int:
    """config_parse_iec_uint64: a number with an optional K, M, G, T, P or E (base 1024)."""
    m = re.fullmatch(r"(\d+)([KMGTPE]?)", text.strip())
    assert m, f"not a size that systemd reads: {text!r}"
    return int(m[1]) * 1024 ** "_KMGTPE".index(m[2] or "_")


def values(path: Path) -> dict[str, str]:
    cp = configparser.ConfigParser(interpolation=None, delimiters=("=",), comment_prefixes=("#", ";"), strict=True)
    cp.optionxform = str
    cp.read_string(path.read_text(encoding="utf-8"))
    assert cp.sections() == ["Coredump"], cp.sections()
    return dict(cp["Coredump"])


def test_one_core_is_cut_at_two_gibibytes_in_both_limits():
    """systemd-coredump copies MIN(RLIMIT_CORE, MAX(ProcessSizeMax, ExternalSizeMax)) bytes: the larger of the two counts, so both must be set."""
    v = values(CONF)
    assert set(v) == {"ProcessSizeMax", "ExternalSizeMax"}
    assert iec(v["ProcessSizeMax"]) == iec(v["ExternalSizeMax"]) == 2 * GIB
    assert max(iec(v["ProcessSizeMax"]), iec(v["ExternalSizeMax"])) < SYSTEMD_DEFAULT


def test_the_limit_is_not_so_small_that_an_ordinary_program_loses_its_core():
    """A desktop program's core is a few hundred MiB; a browser's can reach 1 to 4 GiB. Under 1 GiB would cut ordinary cores."""
    v = values(CONF)
    assert min(iec(v["ProcessSizeMax"]), iec(v["ExternalSizeMax"])) >= GIB


def test_nothing_else_is_changed_in_how_cores_are_kept():
    """Storage, Compress, MaxUse, KeepFree and JournalSizeMax stay as systemd and Fedora have them: not stopping core dumps, only bounding their size."""
    v = values(CONF)
    for key in ("Storage", "Compress", "MaxUse", "KeepFree", "JournalSizeMax"):
        assert key not in v


def test_the_file_is_in_the_vendor_directory_with_a_name_that_systemd_reads():
    """coredump.conf(5): /usr/lib/systemd/coredump.conf.d/*.conf, read in the order of the names; a file of the same name in /etc/systemd/coredump.conf.d replaces it."""
    assert CONF.is_file()
    assert CONF.relative_to(FILES).as_posix() == "usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf"
    assert re.fullmatch(r"\d\d-[a-z0-9-]+\.conf", CONF.name)
    assert not CONF.is_symlink()


def test_the_comment_names_the_cost_and_the_way_back():
    text = CONF.read_text(encoding="utf-8")
    assert "Cost:" in text and "To change it:" in text and "/etc/systemd/coredump.conf.d" in text
    assert "Not shown on a PC" in text                         # no claim that the freeze is gone


needs_analyze = pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")


@needs_analyze
def test_systemd_itself_finds_the_file_in_a_root_and_reads_both_values(tmp_path):
    """`systemd-analyze cat-config --root=ROOT systemd/coredump.conf` lists the files that systemd reads for that name, in order: the real search path, not a guess of this test."""
    root = tmp_path / "root"
    (root / "usr" / "lib" / "systemd").mkdir(parents=True)
    shutil.copytree(CONF.parent, root / "usr" / "lib" / "systemd" / "coredump.conf.d")
    done = subprocess.run(["systemd-analyze", "cat-config", f"--root={root}", "systemd/coredump.conf"], capture_output=True, text=True, timeout=60)
    if done.returncode != 0 and "unrecognized option" in done.stderr:
        pytest.skip("this systemd-analyze has no cat-config --root")
    assert done.returncode == 0, done.stderr
    listed = [l for l in done.stdout.splitlines() if l.startswith("# ") and l.endswith(".conf")]
    assert [Path(l[2:]).relative_to(root).as_posix() for l in listed] == ["usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf"], done.stdout
    assert "ProcessSizeMax=2G" in done.stdout and "ExternalSizeMax=2G" in done.stdout and "[Coredump]" in done.stdout


@needs_analyze
def test_a_file_of_the_same_name_in_etc_replaces_ours_and_an_empty_one_goes_back_to_the_defaults(tmp_path):
    """The way back that the file's comment names."""
    root = tmp_path / "root"
    (root / "usr" / "lib" / "systemd").mkdir(parents=True)
    shutil.copytree(CONF.parent, root / "usr" / "lib" / "systemd" / "coredump.conf.d")
    (root / "etc" / "systemd" / "coredump.conf.d").mkdir(parents=True)
    (root / "etc" / "systemd" / "coredump.conf.d" / CONF.name).write_text("")
    done = subprocess.run(["systemd-analyze", "cat-config", f"--root={root}", "systemd/coredump.conf"], capture_output=True, text=True, timeout=60)
    if done.returncode != 0 and "unrecognized option" in done.stderr:
        pytest.skip("this systemd-analyze has no cat-config --root")
    assert "ProcessSizeMax" not in done.stdout and "ExternalSizeMax" not in done.stdout, done.stdout
