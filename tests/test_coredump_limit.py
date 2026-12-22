"""Everyday annoyance 14 of docs/linux-annoyances.md: a crashed program's core dump that systemd-coredump copies, compresses and reads (systemd's limit is 32 GiB on 64-bit).
TGOS limits one core to 2 GiB. UNIT: the file that goes into the image is read byte by byte, and systemd-analyze (the real systemd's own reader) is asked which files it finds.
Nothing was crashed. The file is judged by rules that follow systemd's parser (conf-parser.c), not Python's configparser, which accepts files that systemd refuses."""
from __future__ import annotations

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
KEYS = ("ProcessSizeMax", "ExternalSizeMax")


def iec(text: str) -> int:
    """config_parse_iec_uint64: a number with an optional K, M, G, T, P or E (base 1024). ASCII digits only: strtoull does not read others."""
    m = re.fullmatch(r"([0-9]+)([KMGTPE]?)", text, re.ASCII)
    assert m, f"not a size that systemd reads: {text!r}"
    return int(m[1]) * 1024 ** "_KMGTPE".index(m[2] or "_")


def lines_of(path: Path) -> list[str]:
    """The lines that systemd would act on, judged strictly. Whatever systemd would refuse or read differently fails here: bytes that are not ASCII (a no-break space after a value
    or after the section header, a digit of another script, a byte order mark), carriage returns, a header with anything after the ']', a value with anything after the unit."""
    raw = path.read_bytes()
    assert raw.isascii(), "the file has bytes that are not ASCII"
    assert b"\r" not in raw and b"\x00" not in raw and b"\\\n" not in raw, "carriage return, NUL or a continuation line"
    out = []
    for n, line in enumerate(raw.decode("ascii").split("\n"), 1):
        if line == "" or line.startswith("#"):
            continue
        assert re.fullmatch(r"\[Coredump\]|(ProcessSizeMax|ExternalSizeMax)=[0-9]+[KMGTPE]?", line, re.ASCII), f"line {n} is not one that this file may have: {line!r}"
        out.append(line)
    return out


def values(path: Path) -> dict[str, str]:
    lines = lines_of(path)
    assert lines and lines[0] == "[Coredump]" and lines.count("[Coredump]") == 1, "one section [Coredump], first"
    pairs = [l.split("=", 1) for l in lines[1:]]
    assert sorted(k for k, _ in pairs) == sorted(KEYS), "each key once"
    return dict(pairs)


def test_one_core_is_cut_at_two_gibibytes_in_both_limits():
    """With the default Storage=external, systemd-coredump copies MIN(RLIMIT_CORE, MAX(ProcessSizeMax, ExternalSizeMax)) bytes: the larger of the two counts, so both must be set."""
    v = values(CONF)
    assert set(v) == set(KEYS)
    assert iec(v["ProcessSizeMax"]) == iec(v["ExternalSizeMax"]) == 2 * GIB
    assert max(iec(v["ProcessSizeMax"]), iec(v["ExternalSizeMax"])) < SYSTEMD_DEFAULT


def test_the_limit_is_not_below_one_gibibyte():
    """A smaller limit would cut the cores of ordinary desktop programs too. (The sizes of ordinary cores are an estimate, not measured.)"""
    v = values(CONF)
    assert min(iec(v["ProcessSizeMax"]), iec(v["ExternalSizeMax"])) >= GIB


def test_nothing_else_is_changed_in_how_cores_are_kept():
    """Storage, Compress, MaxUse, KeepFree and JournalSizeMax stay as systemd and Fedora have them: the file only bounds the size."""
    assert set(values(CONF)) == set(KEYS)


def test_the_file_is_in_the_vendor_directory_with_a_name_that_systemd_reads():
    """coredump.conf(5): /usr/lib/systemd/coredump.conf.d/*.conf, read in the order of the names; a file of the same name in /etc/systemd/coredump.conf.d replaces it."""
    assert CONF.is_file()
    assert CONF.relative_to(FILES).as_posix() == "usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf"
    assert re.fullmatch(r"[0-9][0-9]-[a-z0-9-]+\.conf", CONF.name)
    for p in (CONF, *CONF.parents):
        if p == FILES:
            break
        assert not p.is_symlink(), f"{p} is a link"


def test_the_comment_names_the_cost_the_way_back_and_what_was_not_shown():
    text = CONF.read_text(encoding="ascii")
    assert "Cost:" in text and "To change it:" in text and "/etc/systemd/coredump.conf.d" in text
    assert "Not shown on a PC" in text                         # no claim that the freeze is gone
    assert "COREDUMP_TRUNCATED=1" in text                      # the sign in the journal with the default Compress=yes (the text "Core file was truncated" is logged only with Compress=no)
    assert "Core file was truncated" not in text


needs_analyze = pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")


def cat_config(root: Path) -> subprocess.CompletedProcess:
    done = subprocess.run(["systemd-analyze", "cat-config", f"--root={root}", "systemd/coredump.conf"], capture_output=True, text=True, timeout=60)
    if done.returncode != 0 and "unrecognized option" in done.stderr:
        pytest.skip("this systemd-analyze has no cat-config --root")
    assert done.returncode == 0, done.stderr
    return done


def listed(done: subprocess.CompletedProcess, root: Path) -> list[str]:
    """The files that systemd reads, in order, as paths below the root (the lines '# /path' that systemd-analyze prints before each file)."""
    return [Path(l[2:]).relative_to(root).as_posix() for l in done.stdout.splitlines() if l.startswith("# /")]


def settings(done: subprocess.CompletedProcess) -> list[str]:
    return [l for l in done.stdout.splitlines() if l and not l.startswith("#")]


@needs_analyze
def test_systemd_itself_reads_exactly_this_file_for_the_whole_image_tree():
    """`systemd-analyze cat-config --root=ROOT systemd/coredump.conf` on the image's whole tree (not on a copy of one folder): the real search path. Nothing else in the image, in
    /etc or /usr/lib, may add, replace or hide a coredump.conf file."""
    done = cat_config(FILES)
    assert listed(done, FILES) == ["usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf"], done.stdout
    assert settings(done) == ["[Coredump]", "ProcessSizeMax=2G", "ExternalSizeMax=2G"], done.stdout


@needs_analyze
def test_a_file_of_the_same_name_in_etc_replaces_ours_and_an_empty_one_goes_back_to_the_defaults(tmp_path):
    """The way back that the file's comment names. An empty file of the same name masks ours. systemd 255 still names the empty file, systemd 262 leaves
    masked files out of its answer (seen in the lab, in the release run of 0.1.9), so the test asks for ours first and then that it is gone."""
    root = tmp_path / "root"
    (root / "usr" / "lib" / "systemd").mkdir(parents=True)
    shutil.copytree(CONF.parent, root / "usr" / "lib" / "systemd" / "coredump.conf.d")
    ours = f"usr/lib/systemd/coredump.conf.d/{CONF.name}"
    assert listed(cat_config(root), root) == [ours]
    (root / "etc" / "systemd" / "coredump.conf.d").mkdir(parents=True)
    (root / "etc" / "systemd" / "coredump.conf.d" / CONF.name).write_text("")
    done = cat_config(root)
    assert listed(done, root) in ([f"etc/systemd/coredump.conf.d/{CONF.name}"], []), done.stdout    # at most the one in /etc, and not ours
    assert settings(done) == [], done.stdout
