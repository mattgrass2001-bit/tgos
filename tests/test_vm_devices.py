"""What only virtual machines need (KI-214, D-260): the files behind /dev/vhost-net and /dev/vhost-vsock, what udev-check.py says of them, and the build's step that asks
systemd-tmpfiles. The closed modules are in test_closed_modules.py. The VM case is what-programs-get-of-virtual-machines."""
import importlib.machinery
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FILES = REPO / "image/files"
STEP = re.search(r"^# --- the devices of virtual machines.*?(?=^# --- end of the devices)", (REPO / "image/build/build.sh").read_text(), re.M | re.S)[0]
UDEV, TMP = "usr/lib/udev/rules.d/72-tgos-vm-devices.rules", "usr/lib/tmpfiles.d/zz-tgos-vm-devices.conf"
# The base's own lines (systemd 262.2, Bazzite 45.20261221)
BASE = {"usr/lib/udev/rules.d/50-udev-default.rules": 'KERNEL=="vhost-vsock", GROUP="kvm", MODE="0666", OPTIONS+="static_node=vhost-vsock"\n\nKERNEL=="vhost-net", GROUP="kvm", MODE="0666", OPTIONS+="static_node=vhost-net"\n',
        "usr/lib/tmpfiles.d/static-nodes-permissions.conf": "z /dev/kvm          0666 - kvm -\nz /dev/vhost-net    0666 - kvm -\nz /dev/vhost-vsock  0666 - kvm -\n"}
OURS = {name: (FILES / name).read_text() for name in (UDEV, TMP)}
loader = importlib.machinery.SourceFileLoader("udev_check_vm", str(REPO / "image/build/udev-check.py"))
uc = importlib.util.module_from_spec(importlib.util.spec_from_loader("udev_check_vm", loader))
loader.exec_module(uc)


def pc(tmp_path: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


RULES, LINES = "usr/lib/udev/rules.d/", "usr/lib/tmpfiles.d/"


@pytest.mark.parametrize("change, says", [
    ({}, None),
    ({UDEV: "# nothing\n"}, "50-udev-default.rules:1 gives away /dev/vhost-vsock"),
    ({"etc/udev/rules.d/72-tgos-vm-devices.rules": "# hides TGOS's\n"}, "50-udev-default.rules:1 gives away /dev/vhost-vsock"),
    ({TMP: "#z /dev/vhost-net 0660 - kvm -\nz /dev/vhost-vsock 0660 - kvm -\n"}, "static-nodes-permissions.conf:2 gives away /dev/vhost-net"),
    ({UDEV: OURS[UDEV].replace("0660", "0666")}, "72-tgos-vm-devices.rules:10 gives away /dev/vhost-net"),
    # what the review planted, all of it unseen by the check's first form
    ({RULES + "70-x.rules": 'KERNEL=="vhost-net", TAG+="uaccess"\n'}, "70-x.rules:1 gives away /dev/vhost-net"),
    ({RULES + "90-x.rules": 'KERNEL=="vhost-*", MODE="0666"\n'}, "90-x.rules:1 gives away /dev/vhost-net, /dev/vhost-vsock"),
    ({RULES + "90-x.rules": 'KERNEL=="vhost-net|vhost-vsock", MODE="0666"\n'}, "90-x.rules:1 gives away /dev/vhost-net, /dev/vhost-vsock"),
    ({RULES + "40-x.rules": 'KERNEL=="vhost-net", MODE:="0666"\n'}, "40-x.rules:1 gives away /dev/vhost-net"),
    ({RULES + "90-x.rules": 'KERNEL=="vhost-net", GROUP="users", MODE="0660"\n'}, "90-x.rules:1 gives away /dev/vhost-net"),
    ({RULES + "90-x.rules": 'KERNEL=="vhost-net", MODE="0660", RUN+="/usr/bin/chmod 0666 /dev/vhost-net"\n'}, "90-x.rules:1 gives away /dev/vhost-net"),
    ({RULES + "90-x.rules": 'KERNEL=="card0", RUN+="/usr/bin/sh /x /dev/vhost-net"\n'}, "90-x.rules:1 runs a program that names an input node"),
    ({RULES + "90-x.rules": 'ENV{DEVNAME}=="/dev/vhost-net", MODE="0666"\n'}, "90-x.rules:1 gives away /dev/vhost-net"),
    ({LINES + "zzz.conf": "z /dev/vhost-* 0666 - - -\n"}, "zzz.conf:1 gives away /dev/vhost-net, /dev/vhost-vsock"),
    ({LINES + "zzz.conf": "z //dev/vhost-net 0666 - - -\n"}, "zzz.conf:1 gives away /dev/vhost-net"),
    ({LINES + "zzz.conf": "a+ /dev/vhost-net - - - - g:users:rw\n"}, "zzz.conf:1 gives away /dev/vhost-net"),
    ({LINES + "zzz.conf": "z /dev/vhost-vsock 0660 - users -\n"}, "zzz.conf:1 gives away /dev/vhost-vsock"),
])
def test_the_build_reads_who_gets_the_devices(tmp_path, change, says):
    found = [f for f in uc.check(pc(tmp_path, BASE | OURS | change)) if "vhost" in f]
    assert not found if says is None else any(says in f for f in found), found


# A stand-in that does what systemd 262 does with `z` lines: every line that fits, in the order of the files' names (tmpfiles.c, item_compatible: `z` is no type that owns its path).
# It refuses what the real program does not know, and writes the group beside the file, because only root may give a file away.
TMPFILES = r"""#!/usr/bin/python3 -I
import os, sys
root = [a[7:] for a in sys.argv[1:] if a.startswith("--root=")][0]
prefixes = [a[9:] for a in sys.argv[1:] if a.startswith("--prefix=")]
assert all(a == "--create" or a.startswith(("--root=", "--prefix=")) for a in sys.argv[1:]) and "--create" in sys.argv and prefixes, sys.argv
folder = root + "/usr/lib/tmpfiles.d/"
assert "kvm:x:36:" in open(root + "/etc/group").read()
for name in sorted(os.listdir(folder)):
    for part in (line.split() for line in open(folder + name) if line.strip() and not line.startswith("#")):
        if part[0] == "z" and part[1] in prefixes:
            os.chmod(root + part[1], int(part[2], 8))
            open(root + part[1].replace("/dev/", "/etc/group-of-"), "w").write({"kvm": "36"}[part[4]])
"""


@pytest.mark.parametrize("change, says", [
    ({}, None),
    ({TMP: "# nothing\n"}, "vhost-net 666 36,vhost-vsock 666 36"),
    ({LINES + "zzz.conf": "z /dev/vhost-vsock 0666 - kvm -\n"}, "vhost-net 660 36,vhost-vsock 666 36"),
    ({LINES + "a.conf": "z /dev/vhost-vsock 0666 - kvm -\n"}, None),
    ({TMP: "", LINES + "60-tgos-vm-devices.conf": OURS[TMP]}, "vhost-net 666 36,vhost-vsock 666 36"),
    ({"no program": ""}, "vhost-net 644 "),
], ids=["TGOS's files", "without TGOS's lines", "a later file", "an earlier file", "TGOS's file too early, as it was first", "systemd-tmpfiles fails"])
def test_the_build_asks_systemd_tmpfiles(tmp_path, change, says):
    pc(tmp_path, BASE | OURS | change)
    bin = tmp_path / "bin"
    bin.mkdir()
    (bin / "systemd-tmpfiles").write_text("#!/bin/sh\nexit 1\n" if "no program" in change else TMPFILES)
    (bin / "stat").write_text("""#!/bin/bash
[ "$1 $2" = "-c %n %a %g" ] || exit 9
for f in "${@:3}"; do echo "$f $(/usr/bin/stat -c %a "$f") $(cat "${f/\\/dev\\///etc/group-of-}" 2>/dev/null)"; done
""")
    for f in bin.iterdir():
        f.chmod(0o755)
    (tmp_path / "usr/lib/group").write_text("root:x:0:\nkvm:x:36:\n")
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/group").write_text("root:x:0:\nwheel:x:10:owner\n")
    step = STEP.replace("cp -r /usr/lib/tmpfiles.d ", f"cp -r {tmp_path}/usr/lib/tmpfiles.d ").replace(" /etc/group /usr/lib/group ", f" {tmp_path}/etc/group {tmp_path}/usr/lib/group ")
    assert step.count(f"{tmp_path}/") == 3
    done = subprocess.run(["bash", "-euo", "pipefail", "-c", f'export LC_ALL=C TMPDIR="{tmp_path}" PATH="{bin}:$PATH"\numask 022\n{step}\necho done'], capture_output=True, text=True, timeout=20)
    assert (done.returncode, done.stdout, done.stderr) == (0, "done\n", "") if says is None else done.returncode == 1 and says in done.stderr, done


def test_each_file_names_both_devices_and_their_place_before_the_driver_comes():
    rules = [line for line in OURS[UDEV].splitlines() if not line.startswith("#")]
    assert rules == [f'KERNEL=="{n}", GROUP="kvm", MODE="0660", OPTIONS+="static_node={n}"' for n in ("vhost-net", "vhost-vsock")]
    assert [line.split() for line in OURS[TMP].splitlines() if not line.startswith("#")] == [["z", f"/dev/{n}", "0660", "-", "kvm", "-"] for n in ("vhost-net", "vhost-vsock")]
