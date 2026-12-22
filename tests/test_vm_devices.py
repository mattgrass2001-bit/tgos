"""What only virtual machines need (KI-214, D-260): the files behind /dev/vhost-net and /dev/vhost-vsock, and the build's step that reads who may open them. The closed modules are
in test_closed_modules.py. The VM case is what-programs-get-of-virtual-machines."""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FILES = REPO / "image/files/usr/lib"
STEP = re.search(r"^# --- the devices of virtual machines.*?(?=^# --- end of the devices)", (REPO / "image/build/build.sh").read_text(), re.M | re.S)[0]
UDEV, TMP = "udev/rules.d/72-tgos-vm-devices.rules", "tmpfiles.d/60-tgos-vm-devices.conf"
# The base's own lines (systemd 262.2, Bazzite 45.20261221)
BASE = {"udev/rules.d/50-udev-default.rules": 'KERNEL=="vhost-vsock", GROUP="kvm", MODE="0666", OPTIONS+="static_node=vhost-vsock"\nKERNEL=="vhost-net", GROUP="kvm", MODE="0666", OPTIONS+="static_node=vhost-net"\n',
        "tmpfiles.d/static-nodes-permissions.conf": "z /dev/kvm          0666 - kvm -\nz /dev/vhost-net    0666 - kvm -\nz /dev/vhost-vsock  0666 - kvm -\n"}
OURS = {name: (FILES / name).read_text() for name in (UDEV, TMP)}


def step(tmp_path: Path, files: dict[str, str]) -> subprocess.CompletedProcess:
    """The step with stand-ins for the two programs, which print the files in the order of their names, as the real ones do."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    (tmp_path / "bin").mkdir()
    for program, words, folder in (("systemd-tmpfiles", "--cat-config", "tmpfiles.d"), ("udevadm", "cat --no-pager", "udev/rules.d")):
        (tmp_path / "bin" / program).write_text(f'#!/bin/bash\n[ "$*" = "{words}" ] || exit 9\nexport LC_ALL=C\nfor f in {tmp_path}/{folder}/*; do echo "# $f"; cat "$f"; done\n')
        (tmp_path / "bin" / program).chmod(0o755)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", f'PATH="{tmp_path}/bin:$PATH"\n{STEP}\necho done'], capture_output=True, text=True, timeout=20)


@pytest.mark.parametrize("change, says", [
    ({}, None),
    ({UDEV: "# nothing\n"}, "every program may open /dev/vhost-net: tmpfiles.d says '0660', udev's last rule 'KERNEL==\"vhost-net\", GROUP=\"kvm\", MODE=\"0666\""),
    ({TMP: "# nothing\n"}, "every program may open /dev/vhost-net: tmpfiles.d says '0666'"),
    ({"udev/rules.d/90-new.rules": 'KERNEL=="vhost-vsock", TAG+="uaccess"\n'}, "every program may open /dev/vhost-vsock"),
    ({"tmpfiles.d/50-new.conf": "z /dev/vhost-vsock 0666 - kvm -\n"}, "every program may open /dev/vhost-vsock"),
], ids=["TGOS's files", "without the rule", "without the line of tmpfiles.d", "a later rule", "an earlier file"])
def test_the_build_reads_who_may_open_them(tmp_path, change, says):
    done = step(tmp_path, BASE | OURS | change)
    assert (done.returncode, done.stdout, done.stderr) == (0, "done\n", "") if says is None else done.returncode == 1 and says in done.stderr, done


def test_each_file_names_both_devices_and_their_place_before_the_driver_comes():
    rules = [line for line in OURS[UDEV].splitlines() if not line.startswith("#")]
    assert rules == [f'KERNEL=="{n}", GROUP="kvm", MODE="0660", OPTIONS+="static_node={n}"' for n in ("vhost-net", "vhost-vsock")]
    assert [line.split() for line in OURS[TMP].splitlines() if not line.startswith("#")] == [["z", f"/dev/{n}", "0660", "-", "kvm", "-"] for n in ("vhost-net", "vhost-vsock")]
