"""A line for debugfs in /etc/fstab does not stop a start in Protected Gaming Mode, where nobody mounts debugfs (KI-550, D-470).
UNIT: the words of the two drop-ins. What systemd makes of them was seen in small VMs (evidence/fixes/debugfs-line)."""
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
UNITS = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files") / "usr/lib/systemd/system"


@pytest.mark.parametrize("folder", ["sys-kernel-debug.mount.d", "sys-kernel-debug-.mount.d"])          # the folder itself; whatever is mounted below it (systemd.unit(5): a name that ends in "-")
def test_systemd_leaves_the_mount_out_in_protected_gaming_mode_only(folder):
    drop_in, = (UNITS / folder).iterdir()
    assert [line for line in drop_in.read_text().splitlines() if line and line[0] != "#"] == ["[Unit]", "ConditionKernelCommandLine=!tgos.mode=protected"]
    assert drop_in.suffix == ".conf"
