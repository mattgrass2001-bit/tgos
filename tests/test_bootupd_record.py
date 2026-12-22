"""KI-275, D-230: a GRUB in the image reaches a PC only when bootupd's record names it.

Bazzite 45.20261221 carries GRUB 2.12-84 and a record that still says 2.12-83, and bootupd 0.3.2 compares only the record. The build has
bootupd write it again (image/build/bootupd-record.py). Here that program runs on folders laid out as the base's, with the base's own
records as its input, and with stand-ins for `rpm` and `bootupctl`; with the real programs of the base it ran in E-500
(evidence/M4/0.1.10/base/bootupd-record.txt).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/build/bootupd-record.py"
BUILD = ROOT / "image/build/build.sh"
OLD, NEW, SHIM = "1:2.12-83.fc45", "1:2.12-84.fc45", "16.1-7"

# As the base 45.20261221 has them (both editions).
BASE_EFI = ('{"timestamp":"2026-12-21T01:19:59.002792868Z","version":"grub2-1:2.12-83.fc45,shim-16.1-7","versions":[{"name":"grub2","rpm_evr":"1:2.12-83.fc45"},'
            '{"name":"shim","rpm_evr":"16.1-7"}],"default-bootloader":null}')
BASE_BIOS = ('{"timestamp":"2026-10-14T16:23:02Z","version":"grub2-tools-1:2.12-83.fc45.x86_64","versions":[{"name":"grub2","rpm_evr":"1:2.12-83.fc45"}],'
             '"default-bootloader":null}')

RPM = """#!/bin/sh
# the package of grub2-install and of the files under usr/lib/efi, as the base's rpm answers
case "$*" in
  *BUILDTIME*) echo 1774981097; echo {time} ;;
  *grub2-install*) echo "{grub}" ;;
  *) echo "no such query: $*" >&2; exit 1 ;;
esac
"""
BOOTUPCTL = """#!{python}
import json, os, sys
from pathlib import Path
assert sys.argv[1:3] == ["backend", "generate-update-metadata"], sys.argv
root = Path(sys.argv[3])
date = os.environ["SOURCE_DATE_EPOCH"]
found = {{c.name: next(c.iterdir()).name for c in sorted((root / "usr/lib/efi").iterdir())}}
if {lazy}:
    sys.exit(0)
(root / "usr/lib/bootupd/updates/EFI.json").write_text(json.dumps({{"timestamp": date, "versions": [{{"name": k, "rpm_evr": v}} for k, v in found.items()]}}))
(root / "usr/lib/bootupd/updates/BIOS.json").write_text(json.dumps({{"timestamp": date, "versions": [{{"name": "grub2", "rpm_evr": "{grub}"}}]}}))
{more}
"""


@pytest.fixture
def base(tmp_path):
    def make(carries=NEW, tools=None, efi=BASE_EFI, bios=BASE_BIOS, time=1797638073, lazy=False, more="") -> Path:
        root = tmp_path / "root"
        for component, version, files in (("grub2", carries, ("fedora/grubx64.efi", "fedora/grubia32.efi")), ("shim", SHIM, ("BOOT/BOOTX64.EFI", "fedora/shimx64.efi"))):
            for f in files:
                (path := root / "usr/lib/efi" / component / version / "EFI" / f).parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"{component} {version} {f}")
        records = root / "usr/lib/bootupd/updates"
        records.mkdir(parents=True)
        (records / "EFI.json").write_text(efi)
        (records / "BIOS.json").write_text(bios)
        (static := root / "usr/lib/bootupd/grub2-static").mkdir()
        (static / "grub-static-pre.cfg").write_text("set timeout=1\n")
        (root / "usr/lib/ostree-boot/efi").mkdir(parents=True)
        (root / "boot").mkdir()
        programs = tmp_path / "bin"
        programs.mkdir()
        for name, text in (("rpm", RPM.format(time=time, grub=tools or carries)),
                           ("bootupctl", BOOTUPCTL.format(python=sys.executable, grub=tools or carries, lazy=lazy, more=more))):
            (programs / name).write_text(text)
            (programs / name).chmod(0o755)
        return root
    return make


def run(root: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PATH": f"{root.parent / 'bin'}:{os.environ['PATH']}"}
    return subprocess.run([sys.executable, "-I", "-B", str(PROGRAM), "--root", str(root), *args], env=env, capture_output=True, text=True)


def versions(root: Path, name: str) -> dict:
    return {m["name"]: m["rpm_evr"] for m in json.loads((root / "usr/lib/bootupd/updates" / name).read_text())["versions"]}


def test_a_record_older_than_the_files_is_written_again(base):
    root = base()
    done = run(root)
    assert done.returncode == 0, done.stderr
    assert versions(root, "EFI.json") == {"grub2": NEW, "shim": SHIM} and versions(root, "BIOS.json") == {"grub2": NEW}
    assert json.loads((root / "usr/lib/bootupd/updates/EFI.json").read_text())["timestamp"] == "1797638073"      # the packages' date, not the clock's
    again = run(root, "--check")
    assert again.returncode == 0 and again.stdout.strip() == f"bootupd-record: bootupd's records are right: {{'grub2': '{NEW}', 'shim': '{SHIM}'}}"


def test_right_records_are_left_as_they_are(base):
    root = base(carries=OLD)
    done = run(root)
    assert done.returncode == 0 and "records are right" in done.stdout
    assert (root / "usr/lib/bootupd/updates/EFI.json").read_text() == BASE_EFI and (root / "usr/lib/bootupd/updates/BIOS.json").read_text() == BASE_BIOS


def test_one_wrong_record_is_enough(base):
    root = base(efi=BASE_EFI.replace("2.12-83", "2.12-84"))
    assert run(root, "--check").returncode == 1
    assert run(root).returncode == 0 and versions(root, "BIOS.json") == {"grub2": NEW}


@pytest.mark.parametrize("record", ["", "{}", "[]", "null", '{"versions": null}', '{"versions": [{"name": "grub2"}]}'])
def test_a_record_that_cannot_be_read_is_written_again(base, record):
    root = base(efi=record)
    assert run(root, "--check").returncode == 1
    assert run(root).returncode == 0 and versions(root, "EFI.json") == {"grub2": NEW, "shim": SHIM}


def test_the_check_changes_nothing_and_fails_on_the_base(base):
    root = base()
    done = run(root, "--check")
    assert done.returncode == 1 and "2.12-83" in done.stderr and "2.12-84" in done.stderr and not done.stdout
    assert (root / "usr/lib/bootupd/updates/EFI.json").read_text() == BASE_EFI


@pytest.mark.parametrize("more, named", [
    ('next((root / "usr/lib/efi").rglob("shimx64.efi")).write_text("other")', "shimx64.efi"),
    ('next((root / "usr/lib/efi").rglob("grubia32.efi")).unlink()', "grubia32.efi"),
    ('(root / "usr/lib/bootupd/grub2-static/grub-static-pre.cfg").write_text("")', "grub-static-pre.cfg"),
    ('(root / "boot/grub.cfg").write_text("x")', "boot/grub.cfg"),
    ('(root / "usr/lib/bootupd/updates/EFI").symlink_to("/usr/lib/efi")', "updates/EFI"),
])
def test_the_build_stops_when_bootupctl_changes_anything_else(base, more, named):
    done = run(base(more=more))
    assert done.returncode == 1 and "changed more than its records" in done.stderr and named in done.stderr


def test_the_build_stops_when_the_record_stays_wrong(base):
    done = run(base(lazy=True))
    assert done.returncode == 1 and "still wrong" in done.stderr


def test_the_build_stops_when_rpm_and_the_folders_disagree_about_what_was_written(base):
    root = base(more='(root / "usr/lib/bootupd/updates/BIOS.json").write_text(json.dumps({"versions": [{"name": "grub2", "rpm_evr": "1:2.12-85.fc45"}]}))')
    done = run(root)
    assert done.returncode == 1 and "still wrong" in done.stderr


@pytest.mark.parametrize("change", ["two versions", "no EFI", "no grub2", "a file"])
def test_the_build_stops_on_a_layout_that_nobody_read(base, change):
    root = base()
    efi = root / "usr/lib/efi"
    if change == "two versions":
        (efi / "grub2" / OLD / "EFI").mkdir(parents=True)
    elif change == "no EFI":
        (efi / "shim" / SHIM / "EFI").rename(efi / "shim" / SHIM / "efi")
    elif change == "no grub2":
        (efi / "grub2").rename(root / "elsewhere")
    else:
        (efi / "README").write_text("x")
    done = run(root)
    assert done.returncode == 1 and "/usr/lib/efi" in done.stderr
    assert (root / "usr/lib/bootupd/updates/EFI.json").read_text() == BASE_EFI


def test_the_build_corrects_the_record_before_it_takes_the_first_fingerprint():
    lines = BUILD.read_text().splitlines()
    call = lines.index('python3 "$CTX/image/build/bootupd-record.py"')
    first = lines.index("BOOT_BEFORE=$(boot_path_digest)")
    assert call < first < lines.index("BOOT_AFTER=$(boot_path_digest)")
    assert not re.search(r"^\s*(dnf|rpm|install|cp|mv|ln) ", "\n".join(lines[:call]).replace('install -d -m 0755 "$REPORT_DIR"', ""), re.M)       # nothing before it
