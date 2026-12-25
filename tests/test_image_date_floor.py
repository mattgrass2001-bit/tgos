"""The date floor for a take-back version (KI-09, D-088, E-176).

rpm-ostree, which updates a PC with local rpm-ostree changes, refuses an image whose date is older than the one the PC runs. The date is the one
that lab/image-build.sh gives the build (SOURCE_DATE_EPOCH, normally the base's creation time). IMAGE_DATE_FLOOR in lab/bases.sh raises it
for a version that has to take such PCs back from a bad version on a newer base. Unset, the build must be exactly what it was before.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BASES = REPO / "lab/bases.sh"
# The two bases of 0.1.8 have dates of their own, 7 s apart (evidence/M4/0.1.8/base/identity.txt): a floor must hold for both images.
DESKTOP, NVIDIA = (re.search(rf"^{v}=(?:\"\$\{{NVIDIA_BASE:-)?(ghcr\.io/ublue-os/[\w-]+@sha256:[0-9a-f]{{64}})", BASES.read_text(), re.M)[1] for v in ("DESKTOP_BASE", "NVIDIA_BASE"))
CREATED = {"desktop": "2026-12-07T04:43:55Z", "nvidia-open": "2026-12-07T04:44:02Z"}
LATER, EARLIER = "2026-12-15T00:00:00Z", "2026-11-25T03:27:12Z"
FLOOR_LINE = re.compile(r'^IMAGE_DATE_FLOOR="[^"$`\\]*"(?=[ \t]*(?:#.*)?$)', re.M)

posix = pytest.mark.skipif(os.name == "nt" or not all(shutil.which(t) for t in ("bash", "tar", "sha256sum", "date")), reason="needs bash and GNU tools")

STAND_IN = r"""#!/usr/bin/env bash
echo "${0##*/} $*" >>"$ASKED"
case "${0##*/} $*" in
  skopeo*) exit 0 ;;
  *"{{len .RepoTags}}"*) echo 0 ;;
  *image.version*) echo 45.20261207 ;;
  *image.created*) echo "$CREATED" ;;
  *image.revision*) echo 0123 ;;
  "podman build"*) printf %b "${BUILD_SAYS:-}"; exit 3 ;;                       # (far enough: the date is decided before the build)
esac
"""


def epoch(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())


def checkout(tmp_path: Path, floor: str | None) -> Path:
    """A copy of the parts of the repository that lab/image-build.sh reads, with the floor that lab/bases.sh is to hold (None: as it stands)."""
    repo = tmp_path / "repo"
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    for part in ("lab", "image", "src/tgos", "data", "packaging"):
        if (REPO / part).is_dir():
            shutil.copytree(REPO / part, repo / part, ignore=skip, symlinks=True)
    shutil.rmtree(repo / "packaging/look/build", ignore_errors=True)            # its packages would come from the network (tests/test_look_build.py has that step)
    if floor is not None:
        bases = repo / "lab/bases.sh"
        text, n = FLOOR_LINE.subn(f'IMAGE_DATE_FLOOR="{floor}"', bases.read_text())
        assert n == 1, "lab/bases.sh must set IMAGE_DATE_FLOOR once, on a line of its own"
        bases.write_text(text)
    return repo


def build(tmp_path: Path, floor: str | None, variant: str = "desktop", extra_env: dict | None = None):
    repo = checkout(tmp_path, floor)
    (tmp_path / "bin").mkdir()
    for name in ("podman", "skopeo"):
        (tmp_path / "bin" / name).write_text(STAND_IN)
        (tmp_path / "bin" / name).chmod(0o755)
    env = os.environ | {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "ASKED": str(tmp_path / "log"), "CREATED": CREATED[variant],
                        "LAB_ROOT": str(tmp_path / "lab-root")} | (extra_env or {})
    args = [] if variant == "desktop" else ["--base", NVIDIA, "--variant", variant]
    r = subprocess.run(["bash", str(repo / "lab/image-build.sh"), "--evidence", str(tmp_path / "ev"), *args], env=env, capture_output=True, text=True)
    log = (tmp_path / "log").read_text() if (tmp_path / "log").exists() else ""
    command = re.search(r"^podman build .*$", log, re.M)
    return r, command[0] if command else None


def sde(command: str) -> int:
    return int(re.search(r" --source-date-epoch (\d+) --rewrite-timestamp ", command)[1])


@posix
@pytest.mark.parametrize("variant", ["desktop", "nvidia-open"])
@pytest.mark.parametrize("floor, wins", [("", "base"), (LATER, "floor"), (EARLIER, "base"), (CREATED["desktop"], "base")],
                         ids=["unset", "later: the floor", "earlier: the base", "the desktop's date: the base"])
def test_the_image_date_is_the_later_of_the_base_and_the_floor(tmp_path, floor, wins, variant):
    r, command = build(tmp_path, floor, variant)
    assert command is not None, r.stderr
    date = floor if wins == "floor" else CREATED[variant]
    assert sde(command) == epoch(date)
    assert f"--build-arg TGOS_VARIANT={variant} " in command
    # The build's context gets the same time (GH-1): the files that go into the image carry the chosen date too.
    times = {p.lstat().st_mtime for p in (tmp_path / "lab-root/build/ctx").rglob("*") if p.is_file() or p.is_symlink()}
    assert times == {epoch(date)}
    assert ("image date:" in r.stderr) == bool(floor), r.stderr
    if wins == "floor":
        assert f"the date floor of lab/bases.sh, {floor}, which is later than the base's date {CREATED[variant]}" in r.stderr
    elif floor:
        assert f"the base's date {CREATED[variant]}; the date floor of lab/bases.sh, {floor}, is not later" in r.stderr


@posix
def test_unset_the_build_command_is_the_one_without_the_floor(tmp_path):
    """The release review's condition: with the floor unset, the build is what it was before (shown against the old script and on GitHub in
    E-176's record). Here: the podman build command is the same as with a floor that is not later than the base, and names the base's date."""
    r1, unset = build(tmp_path / "a", "")
    r2, earlier = build(tmp_path / "b", EARLIER)
    assert unset is not None and earlier is not None, r1.stderr + r2.stderr
    assert unset.replace(str(tmp_path / "a"), "X") == earlier.replace(str(tmp_path / "b"), "X") and sde(unset) == epoch(CREATED["desktop"])


@posix
@pytest.mark.parametrize("floor", ["2026-12-15", "2026-12-15 00:00:00", "2026-12-15T00:00Z", "2026-12-15T00:00:00+01:00", "2026-12-15T00:00:00.5Z",
                                   "2026-12-15t00:00:00z", "2026-13-40T00:00:00Z", "2026-02-30T00:00:00Z", "tomorrow", "@1797292800",
                                   " 2026-12-15T00:00:00Z"])
def test_a_floor_that_is_not_a_plain_utc_date_stops_the_build(tmp_path, floor):
    r, command = build(tmp_path, floor)
    assert r.returncode != 0 and command is None
    assert "IMAGE_DATE_FLOOR in lab/bases.sh is not a date like" in r.stderr and "nothing is built" in r.stderr, r.stderr


@posix
def test_a_floor_later_than_now_stops_the_build(tmp_path):
    """A floor is a published version's date. A later one is a typing error (2062 for 2026), and the build would depend on the day it runs."""
    r, command = build(tmp_path, "2099-01-01T00:00:00Z")
    assert r.returncode != 0 and command is None
    assert "IMAGE_DATE_FLOOR in lab/bases.sh, 2099-01-01T00:00:00Z, is later than now; nothing is built" in r.stderr, r.stderr


@posix
def test_the_floor_comes_only_from_the_repository(tmp_path):
    """The lab and GitHub must build the same image: a value in the environment of one of them must not change the date."""
    r, command = build(tmp_path, "", extra_env={"IMAGE_DATE_FLOOR": LATER})
    assert command is not None and sde(command) == epoch(CREATED["desktop"]), r.stderr
    assert len(FLOOR_LINE.findall(BASES.read_text())) == 1, "lab/bases.sh sets the floor once, to a plain value, not one taken from the environment"


@posix
def test_the_evidence_names_a_floor_only_when_one_is_set():
    """The record of a build says which date it got; without a floor it is the same text as before."""
    text = (REPO / "lab/image-build.sh").read_text()
    evidence = text[text.index("# --- 3. evidence"):]
    assert 'echo "SOURCE_DATE_EPOCH: $SDE (--rewrite-timestamp)"\n  [[ -z "$FLOOR_NOTE" ]] || echo "image date:        $FLOOR_NOTE"\n' in evidence
    decided = text.index('FLOOR_NOTE=""')
    assert text.index('SDE=$(date -u -d "$CREATED" +%s)') < decided < text.index("\nbuild() {")


@posix
def test_the_lines_of_the_images_own_checks_are_kept_however_long_the_log_is(tmp_path):
    """The record keeps the end of the build log. In 0.1.10 the initramfs's own line stood 48 lines before it and was lost (E-506). Every check of image/build says its result as "NAME-check: ..."."""
    said = ["udev-check: no rule gives input away", "polkit-check: every yes was read", "root-programs: 36 programs", "bootupd-record: bootupd wrote both records again",
            "TGOS initramfs: 5316 entries in 2 parts (plain, zstd); tgos-pin: 17 files, 0 problems", "TGOS initramfs, systemd reads: CrashAction=reboot"]
    r, _ = build(tmp_path, None, extra_env={"BUILD_SAYS": "\\n".join([*said, *["+ a line of the trace"] * 200]) + "\\n"})
    kept = (tmp_path / "ev/image-build-FAILED.txt").read_text().splitlines()
    assert r.returncode != 0 and kept[:len(said) + 2] == ["## every line of the image's checks", *said, "## the end of the build log"] and len(kept) == len(said) + 2 + 60
    text = (REPO / "lab/image-build.sh").read_text()
    assert 'echo; echo "$CHECKS_ARE"; grep -E "$CHECKS" "$LOG" | cut -c1-400\n  echo; echo "## build log (tail' in text                      # and in the record of a build that worked
    for f in (REPO / "image/build").glob("*-check.py"):
        assert f'"{f.stem}: ' in f.read_text(), f"{f.name} says its result in other words"
