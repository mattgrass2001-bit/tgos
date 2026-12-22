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
import shutil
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
  *BUILDTIME*) case "$*" in *shimx64.efi*grub2-install*|*grub2-install*shimx64.efi*) echo 1774981097; echo {time} ;; *) echo 1774981097 ;; esac ;;
  *EPOCH*grub2-install*) echo "{grub}" ;;
  *grub2-install*) echo "{grub}" | cut -d: -f2 ;;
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
(root / "usr/lib/bootupd/updates/EFI.json").write_text(json.dumps({{"timestamp": date, "version": ",".join(f"{{k}}-{{v}}" for k, v in found.items()),
                                                                   "versions": [{{"name": k, "rpm_evr": v}} for k, v in found.items()], "default-bootloader": None}}))
(root / "usr/lib/bootupd/updates/BIOS.json").write_text(json.dumps({{"timestamp": date, "version": "grub2-tools-{grub}.x86_64", "versions": [{{"name": "grub2", "rpm_evr": "{grub}"}}],
                                                                    "default-bootloader": None}}))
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
        (root / "usr/lib/ostree-boot/loader").symlink_to("loader.0")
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


CURRENT = BASE_EFI.replace("2.12-83", "2.12-84")


@pytest.mark.parametrize("record", [
    "", "{}", "[]", "null", '{"versions": null}', '{"versions": [{"name": "grub2"}]}',
    # bootupd reads more of it than the list: without a timestamp nothing at all, and the text where a PC's own record has no list yet
    re.sub(r'"timestamp":"[^"]*",', "", CURRENT), re.sub(r'"timestamp":"[^"]*"', '"timestamp":null', CURRENT), re.sub(r'"timestamp":"[^"]*"', '"timestamp":""', CURRENT),
    CURRENT.replace('"version":"grub2-1:2.12-84', '"version":"grub2-1:2.12-83'), CURRENT.replace(',shim-16.1-7"', '"'), CURRENT.replace(',shim-16.1-7"', ',shim-16.1-7,shim-16.1-6"'),
    CURRENT.replace('"version":"grub2-1:2.12-84.fc45,shim-16.1-7"', '"version":5')])
def test_a_record_that_cannot_be_read_is_written_again(base, record):
    root = base(efi=record, bios=BASE_BIOS.replace("2.12-83", "2.12-84"))
    done = run(root, "--check")
    assert done.returncode == 1 and "EFI.json" in done.stderr and "BIOS.json" not in done.stderr
    assert run(root).returncode == 0 and versions(root, "EFI.json") == {"grub2": NEW, "shim": SHIM}


def test_the_check_changes_nothing_and_fails_on_the_base(base):
    root = base()
    done = run(root, "--check")
    assert done.returncode == 1 and "2.12-83" in done.stderr and "2.12-84" in done.stderr and not done.stdout
    assert (root / "usr/lib/bootupd/updates/EFI.json").read_text() == BASE_EFI


def test_only_right_records_are_called_right(base):
    root = base(efi=CURRENT, bios=BASE_BIOS.replace("2.12-83", "2.12-84"))
    assert run(root, "--check").returncode == 0


@pytest.mark.parametrize("record", ["EFI.json", "BIOS.json"])
def test_a_default_boot_loader_is_not_taken_away_in_silence(base, record):
    root = base(**{"efi" if record == "EFI.json" else "bios": (BASE_EFI if record == "EFI.json" else BASE_BIOS).replace('"default-bootloader":null', '"default-bootloader":"grub2"')})
    done = run(root)
    assert done.returncode == 1 and record in done.stderr and "default boot loader ('grub2')" in done.stderr
    assert (root / "usr/lib/bootupd/updates/BIOS.json").read_text().startswith(BASE_BIOS[:60])


@pytest.mark.parametrize("more, named", [
    ('next((root / "usr/lib/efi").rglob("shimx64.efi")).write_text("other")', "shimx64.efi"),
    ('next((root / "usr/lib/efi").rglob("grubia32.efi")).unlink()', "grubia32.efi"),
    ('(root / "usr/lib/bootupd/grub2-static/grub-static-pre.cfg").write_text("")', "grub-static-pre.cfg"),
    ('(root / "boot/grub.cfg").write_text("x")', "boot/grub.cfg"),
    ('(root / "usr/lib/bootupd/updates/EFI").symlink_to("/usr/lib/efi")', "updates/EFI"),
    ('p = root / "usr/lib/ostree-boot/loader"; p.unlink(); p.symlink_to("loader.1")', "usr/lib/ostree-boot/loader"),
    ('(root / "usr/lib/ostree-boot/efi/EFI").mkdir()', "usr/lib/ostree-boot/efi/EFI"),
    ('(root / "usr/lib/ostree-boot/efi").rmdir()', "usr/lib/ostree-boot/efi"),
    ('(root / "usr/lib/efi/other").mkdir()', "usr/lib/efi/other"),
    ('next((root / "usr/lib/efi").rglob("shimx64.efi")).chmod(0o4777)', "shimx64.efi"),
    ('(root / "usr/lib/bootupd/updates").chmod(0o777)', "usr/lib/bootupd/updates"),
    ('(root / "usr/lib/bootupd/updates/EFI.json").chmod(0o666)', "EFI.json"),
    ('p = root / "usr/lib/bootupd/updates/BIOS.json"; q = root / "BIOS.json"; p.rename(q); p.symlink_to(q)', "BIOS.json"),
    ('(root / "boot").rmdir(); (root / "boot").symlink_to("tmp")', "boot"),
    ('os.mkfifo(root / "boot/fifo")', "boot/fifo"),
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


@pytest.mark.parametrize("program", ["bootupctl", "rpm"])
def test_the_build_stops_when_a_program_fails(base, program):
    """Also when it has printed or written the right thing before."""
    root = base()
    f = root.parent / "bin" / program
    f.write_text(f.read_text() + ("sys.exit(3)\n" if program == "bootupctl" else "exit 1\n"))
    done = run(root)
    assert done.returncode == 1 and done.stderr and "wrote both records" not in done.stdout


@pytest.mark.parametrize("change", ["two versions", "no EFI", "no grub2", "no shim", "a file"])
def test_the_build_stops_on_a_layout_that_nobody_read(base, change):
    root = base()
    efi = root / "usr/lib/efi"
    if change == "two versions":
        (efi / "grub2" / OLD / "EFI").mkdir(parents=True)
    elif change == "no EFI":
        (efi / "shim" / SHIM / "EFI").rename(efi / "shim" / SHIM / "efi")
    elif change == "no grub2":
        (efi / "grub2").rename(root / "elsewhere")
    elif change == "no shim":
        (efi / "shim").rename(root / "elsewhere")
    else:
        (efi / "README").write_text("x")
    done = run(root)
    assert done.returncode == 1 and "/usr/lib/efi" in done.stderr
    assert (root / "usr/lib/bootupd/updates/EFI.json").read_text() == BASE_EFI


# --- build.sh: what stands in the boot path is the same before the first step and after the last one

def digests(root: Path) -> list[str]:
    """As build.sh takes them: inside $(...) bash does not stop at a command that fails."""
    text = BUILD.read_text()
    functions = text[text.index("boot_path_digest() {"):text.index("BOOT_BEFORE=")]
    done = subprocess.run(["bash", "-c", f'set -euo pipefail\n{functions}\nA=$(boot_path_digest "$1"); B=$(records_digest "$1"); echo $A $B', "x", str(root)], capture_output=True, text=True)
    return done.stdout.split() if done.returncode == 0 else [done.stderr]


@pytest.fixture
def boot_path(base):
    root = base()
    (kernel := root / "usr/lib/modules/7.3.9/kernel").mkdir(parents=True)
    (kernel / "a.ko.xz").write_text("module")
    (kernel.parent / "vmlinuz").write_text("kernel")
    (kernel.parent / "initramfs.img").write_text("the base's")
    return root


def test_the_digests_leave_out_what_the_build_may_write(boot_path):
    before = digests(boot_path)
    assert len(before) == 2 and all(re.fullmatch("[0-9a-f]{64}", d) for d in before)
    (boot_path / "usr/lib/modules/7.3.9/initramfs.img").write_text("TGOS's")
    assert digests(boot_path) == before
    (boot_path / "usr/lib/bootupd/updates/EFI.json").write_text("{}")
    after = digests(boot_path)
    assert after[0] == before[0] and after[1] != before[1]


@pytest.mark.parametrize("change", [
    lambda r: (r / "usr/lib/modules/7.3.9/vmlinuz").write_text("other"),
    lambda r: (r / "usr/lib/modules/7.3.9/vmlinuz").chmod(0o4755),
    lambda r: (r / "usr/lib/modules/7.3.9/kernel/b.ko.xz").write_text("one more"),
    lambda r: (r / "usr/lib/modules/7.3.9/kernel/a.ko.xz").unlink(),
    lambda r: (r / "usr/lib/modules/7.3.9/build").symlink_to("/tmp"),
    lambda r: next((r / "usr/lib/efi").rglob("shimx64.efi")).write_text("other"),
    lambda r: (r / "usr/lib/efi/shim/16.1-8").mkdir(),
    lambda r: (r / "usr/lib/bootupd/updates/EFI").mkdir(),
    lambda r: (r / "usr/lib/bootupd/grub2-static/grub-static-pre.cfg").write_text(""),
    lambda r: (r / "usr/lib/ostree-boot/efi").chmod(0o777),
    lambda r: (r / "boot/grub.cfg").write_text(""),
], ids=lambda c: "change")
def test_the_digest_sees_every_other_change(boot_path, change):
    before = digests(boot_path)
    change(boot_path)
    after = digests(boot_path)
    assert len(after) == 2 and after[0] != before[0] and after[1] == before[1]


def test_a_list_that_find_could_not_make_stops_the_build(boot_path, tmp_path, monkeypatch):
    """The first find lists modes, owners, folders and links; without it the digest would silently hold the files' contents only."""
    (own := tmp_path / "own-find").mkdir()
    (own / "find").write_text(f'#!/bin/sh\ncase "$*" in *-printf*) exit 1 ;; esac\nexec {shutil.which("find")} "$@"\n')
    (own / "find").chmod(0o755)
    monkeypatch.setenv("PATH", f"{own}:{os.environ['PATH']}")
    assert len(digests(boot_path)) == 1


def test_a_missing_folder_stops_the_build(boot_path):
    (boot_path / "boot").rmdir()
    assert len(digests(boot_path)) == 1


def test_the_build_corrects_the_record_after_the_first_fingerprint_and_before_anything_else():
    lines = [x for x in BUILD.read_text().splitlines() if x and not x.startswith("#")]
    first = lines.index("BOOT_BEFORE=$(boot_path_digest)")
    assert lines[first + 1:first + 3] == ['python3 "$CTX/image/build/bootupd-record.py"', "RECORDS_BEFORE=$(records_digest)"]
    assert not re.search(r"^\s*(dnf|rpm|install|cp|mv|ln|chmod|sed|python3) ", "\n".join(lines[:first]).replace('install -d -m 0755 "$REPORT_DIR"', ""), re.M)     # nothing before it
    last = lines.index("BOOT_AFTER=$(boot_path_digest)")
    stop = "\n".join(lines[last:last + 4])
    assert last > first and '[[ "$BOOT_BEFORE" == "$BOOT_AFTER" ]] || {' in stop and '[[ "$RECORDS_BEFORE" == "$(records_digest)" ]] || {' in stop and stop.count("exit 1") == 2


def test_the_finished_image_is_checked_and_not_the_base():
    text = (ROOT / "lab/image-build.sh").read_text()
    line = next(x for x in text.splitlines() if "/bootupd-record.py --check" in x)
    assert line.startswith("podman run --rm ") and '"$REPO/image/build/bootupd-record.py:/bootupd-record.py:ro"' in line
    assert '"$TAG" -I -B /bootupd-record.py --check >"$EVID/bootupd-record.txt"' in line
