"""KI-185, D-161: a boot menu that Bazzite's own buttons make (`ujust regenerate-grub`, `ujust grub-timeout`, both grub2-mkconfig) keeps the verdict. Without a setting
grub2-mkconfig chooses GRUB's graphical terminal, and K-10 refuses a start whose PCR 8 names `gfxterm` (D-124). TGOS ships /etc/default/grub with the console.
UNIT: grub2-mkconfig ran in the unpacked developer image (evidence/fixes/grub-mkconfig/); the measured starts are the genuine 0.1.8 vector (VIRTUAL) with the commands of
the two menus added before the kernel. No PC was started from such a menu."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import test_ima_seal as S
from test_audit4_boot import ipl8, local, raw
from tgos.eventlog import tcg
from tgos.policy.checks import FAIL, PASS

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
CONF = FILES / "etc/default/grub"
BUILD = REPO / "image/build/build.sh"
RECORD = REPO / "evidence/fixes/grub-mkconfig"
TERMINAL_WORDS = re.compile(r"^\s*(?:insmod gfxterm|terminal_(?:input|output) .*|load_video|set gfxmode=.*)$", re.M)


def variables(path: Path) -> dict[str, str]:
    """What the file sets, as grub2-mkconfig reads it: sourced by sh."""
    r = subprocess.run(["sh", "-c", 'before=$(set); . "$1"; set | grep "^GRUB"', "_", str(path)], capture_output=True, text=True, env={"PATH": os.environ["PATH"]})
    return dict(line.split("=", 1) for line in r.stdout.splitlines())


def terminal_commands(menu: str) -> list[str]:
    """The commands of a generated menu that set the terminal, each as GRUB measures it."""
    head = (RECORD / menu).read_text().split("### END /etc/grub.d/00_header ###")[0]
    return [line.strip() for line in TERMINAL_WORDS.findall(head)]


def start_from(menu: str) -> bytes:
    """The genuine 0.1.8 start, with the menu's terminal commands measured before GRUB's first other command."""
    log = raw()
    first = next(e.index for e in tcg.parse(log).by_pcr(8) if e.data.startswith(b"grub_cmd: "))
    return S.rewrite(log, insert_before={first: b"".join(ipl8(c) for c in terminal_commands(menu))})


def k10(log: bytes):
    return local(log)[0]["K-10"]


def test_the_file_sets_the_console_and_nothing_else():
    """No GRUB_TIMEOUT and no GRUB_DISABLE_OS_PROBER: `ujust grub-timeout` adds its own timeout, and `ujust regenerate-grub` has to find Windows."""
    assert variables(CONF) in ({"GRUB_TERMINAL_OUTPUT": "console"}, {"GRUB_TERMINAL_OUTPUT": "'console'"})
    assert CONF.read_bytes().isascii() and [l for l in CONF.read_text().splitlines() if l and not l.startswith("#")] == ['GRUB_TERMINAL_OUTPUT="console"']


def test_the_recorded_menus_differ_only_in_the_terminal():
    assert "terminal_output gfxterm" in terminal_commands("menu-without-the-file.cfg") and "insmod gfxterm" in terminal_commands("menu-without-the-file.cfg")
    assert terminal_commands("menu-with-the-file.cfg") == ["terminal_output console"]
    without, with_it = ((RECORD / name).read_text().splitlines() for name in ("menu-without-the-file.cfg", "menu-with-the-file.cfg"))
    at = with_it.index("terminal_output console")
    assert without[:at] == with_it[:at] and without[len(without) - (len(with_it) - at - 1):] == with_it[at + 1:]     # one block against one line


def test_without_the_file_the_verdict_was_lost_and_with_it_the_verdict_stays():
    lost, kept = k10(start_from("menu-without-the-file.cfg")), k10(start_from("menu-with-the-file.cfg"))
    assert lost.status == FAIL and "gfxterm" in lost.detail
    assert kept.status == PASS, kept.detail


def build_lines() -> str:
    text = BUILD.read_text()
    start = text.index("grep -qx '  . ${sysconfdir}/default/grub'")
    return text[start:text.index("\nfi\n", start) + 4]


HEADER = '#!/bin/sh\ncat <<X\nset pager=1\nX\n[ "x$GRUB_TERMINAL_OUTPUT" = x ] && echo "insmod gfxterm" && GRUB_TERMINAL_OUTPUT=gfxterm\necho "terminal_output $GRUB_TERMINAL_OUTPUT"\n'


@pytest.mark.parametrize("change, says", [
    (None, None),
    ("empty-file", "does not choose the console"),
    ("mkconfig-reads-another-file", "grub2-mkconfig no longer reads"),
    ("another-script-names-gfxterm", "K-10 refuses"),
    ("another-script-names-normal_exit", "K-10 refuses"),
    ("another-script-only-comments-on-it", None),
    ("the-header-loads-gfxterm-all-the-same", "K-10 refuses"),
])
def test_the_build_stops_where_the_file_would_not_help(tmp_path, change, says):
    """build.sh's own lines with stand-ins for the base's two scripts."""
    for d in ("etc/default", "etc/grub.d", "usr/bin"):
        (tmp_path / d).mkdir(parents=True)
    shutil.copy(CONF, tmp_path / "etc/default/grub")
    (tmp_path / "etc/grub.d/00_header").write_text(HEADER)
    (tmp_path / "etc/grub.d/10_linux").write_text("#!/bin/sh\necho 'insmod blscfg'\n")
    (tmp_path / "usr/bin/grub2-mkconfig").write_text("if test -f ${sysconfdir}/default/grub ; then\n  . ${sysconfdir}/default/grub\nfi\n")
    if change == "empty-file":
        (tmp_path / "etc/default/grub").write_text("")
    elif change == "mkconfig-reads-another-file":
        (tmp_path / "usr/bin/grub2-mkconfig").write_text("  . /usr/lib/grub/defaults\n")
    elif change == "another-script-names-gfxterm":
        (tmp_path / "etc/grub.d/36_theme").write_text("#!/bin/sh\necho 'insmod gfxterm'\n")
    elif change == "another-script-names-normal_exit":
        (tmp_path / "etc/grub.d/36_theme").write_text("#!/bin/sh\necho normal_exit\n")
    elif change == "the-header-loads-gfxterm-all-the-same":
        (tmp_path / "etc/grub.d/00_header").write_text(HEADER + "echo 'insmod gfxterm'\n")
    elif change == "another-script-only-comments-on-it":
        (tmp_path / "etc/grub.d/36_theme").write_text("#!/bin/sh\n# gfxterm is not used here\n")
    script = build_lines().replace(" /etc/", f" {tmp_path}/etc/").replace(" /usr/bin/", f" {tmp_path}/usr/bin/")
    r = subprocess.run(["bash", "-c", f"set -euo pipefail\n{script}\necho went-on"], capture_output=True, text=True)
    assert ("went-on" in r.stdout, r.returncode == 0) == (says is None,) * 2, r.stdout + r.stderr
    if says:
        assert says in r.stderr
