"""A full disk does not end greenboot's check before it began (KI-252, E-454, D-212).

greenboot writes its line for the login into /etc/motd.d/boot-status first, and gives up when it cannot (evidence/fixes/boot-counting/sources).
TGOS's rule for systemd-tmpfiles makes that file a link into memory. These tests ask the real systemd-tmpfiles what the rule does, and a real btrfs
without a free block (as root with a loop device, else it is skipped). The image's own greenboot at a start: lab/cloud/soft-edge.py, the case
no-room-for-greenboots-line.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
RULE = REPO / "image/files/usr/lib/tmpfiles.d/tgos-greenboot-motd.conf"
BUILD = (REPO / "image/build/build.sh").read_text()
LINE, KEPT = "etc/motd.d/boot-status", "/run/motd.d/boot-status"


def tmpfiles(root: Path) -> None:
    if not shutil.which("systemd-tmpfiles"):
        pytest.skip("no systemd-tmpfiles")
    subprocess.run(["systemd-tmpfiles", "--create", f"--root={root}", RULE], check=True, capture_output=True)


@pytest.fixture
def pc(tmp_path):
    root = tmp_path / "pc"
    for folder in ("etc/motd.d", "run/motd.d"):
        (root / folder).mkdir(parents=True)
    return root


@pytest.mark.parametrize("version", ["v0.16.6", "v0.16.7"])         # the bases of 0.1.9 and 0.1.10
def test_greenboot_gives_up_when_it_cannot_write_its_first_line(version):
    """Why there is a rule: the first line is asked for with `?`, before the checks run. When greenboot lets it pass one day, the rule can go."""
    source = (REPO / f"evidence/fixes/boot-counting/sources/{version}-main.rs").read_text()
    first = source.index('"Greenboot healthcheck is in progress"')
    assert re.match(r'"Greenboot healthcheck is in progress",\s*previous_rollback,\s*\)\?\)\?;\s*match run_diagnostics', source[first:])


def test_the_line_of_an_earlier_version_becomes_a_link_into_memory(pc):
    (pc / LINE).write_text("Greenboot healthcheck passed - status is GREEN\n")
    for _ in range(2):                                      # and the next start leaves it
        tmpfiles(pc)
        assert os.readlink(pc / LINE) == KEPT
    assert os.listdir(pc / "etc/motd.d") == ["boot-status"]


def test_the_build_stops_when_greenboot_or_setup_change_the_paths():
    for asked, what in (("grep -qaF '/etc/motd.d/boot-status' /usr/libexec/greenboot/greenboot || {", "greenboot"), ("grep -rqsE '^d!?[[:space:]]+/run/motd", "setup")):
        line = next(x for x in BUILD.splitlines() if x.startswith(asked))
        assert line.endswith("exit 1; }"), what
    pattern = re.search(r"grep -rqsE '(\^d!\?\[\[:space:\]\]\+/run/motd[^']+)'", BUILD)[1]
    for text, found in (("d /run/motd.d 0755 root root -", True), ("d! /run/motd.d", True), ("d /run/motd.dd 0755", False), ("f /run/motd 0644", False)):
        assert (subprocess.run(["grep", "-qE", pattern], input=text, text=True).returncode == 0) == found, text


def test_on_a_btrfs_without_a_free_block_only_the_link_can_be_written(pc, tmp_path):
    if not shutil.which("mkfs.btrfs"):
        pytest.skip("mkfs.btrfs is not installed")
    if os.geteuid():
        pytest.skip("only root gets a loop device")
    disk, there = tmp_path / "disk", pc / "etc"
    with disk.open("wb") as f:
        f.truncate(300 << 20)
    subprocess.run(["mkfs.btrfs", "-q", disk], check=True)
    if subprocess.run(["mount", "-o", "loop", disk, there], capture_output=True).returncode:
        pytest.skip("no loop device or no btrfs in this kernel")
    try:
        (there / "motd.d").mkdir()
        (there / "motd.d/another").write_text("x")
        tmpfiles(pc)
        (pc / LINE).unlink()
        (pc / LINE).symlink_to(pc / KEPT[1:])               # the same link, for a program outside of this root
        os.sync()
        with (there / "game").open("ab", buffering=0) as f:
            for block in (1 << 20, 4096):
                try:
                    while f.write(os.urandom(block)):
                        pass
                except OSError:
                    os.sync()
        with pytest.raises(OSError, match="No space left"):
            (there / "motd.d/another").write_text("Greenboot healthcheck is in progress\n")
        (pc / LINE).write_text("Greenboot healthcheck is in progress\n")
        assert (pc / KEPT[1:]).read_text().startswith("Greenboot")
    finally:
        subprocess.run(["umount", there], check=True)
