"""Protected starts keep tracefs (KI-228, E-358): without it Bazzite's graphics card manager was started again every few seconds, for as long as the PC ran.
UNIT: the drop-in's words and the build's check. The fault and the fix were seen in a VM (evidence/edge-cases-1.0/README.md)."""
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
DROPIN = FILES / "usr/lib/systemd/system/sys-kernel-tracing.mount.d/20-tgos-protected.conf"
BASE = ["ConditionVirtualization=!lxc", "ConditionPathExists=/sys/kernel/tracing", "ConditionCapability=CAP_SYS_RAWIO"]      # systemd 262.2's unit


def test_only_the_capability_that_protected_starts_drop_is_no_longer_asked_for():
    """An empty assignment resets the conditions of every kind (systemd.unit(5)), so it comes first and the others follow."""
    got = [line for line in DROPIN.read_text().splitlines() if line and not line.startswith("#")]
    assert got == ["[Unit]", "ConditionCapability=", *BASE[:2], "ConditionCapability=CAP_SYS_ADMIN"]


@pytest.mark.parametrize("conditions, good", [(BASE, True), (BASE[::-1], True), (BASE[:2], False), ([*BASE, "ConditionSecurity=!tpm2"], False),
                                              ([*BASE[:2], "ConditionCapability=CAP_SYS_ADMIN"], False)])
def test_the_build_stops_when_systemd_changes_the_conditions(conditions, good, tmp_path):
    check = [line for line in (REPO / "image/build/build.sh").read_text().splitlines() if "20-tgos-protected.conf" in line and line.startswith("[[")]
    assert len(check) == 1
    unit = tmp_path / "sys-kernel-tracing.mount"
    unit.write_text("# ConditionCapability=x\n[Unit]\nDescription=x\n" + "\n".join(conditions) + "\nBefore=sysinit.target\n[Mount]\nWhat=tracefs\n")
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", f"u={unit}\n{check[0]}\necho goes on"], capture_output=True, text=True)
    assert (r.returncode == 0 and "goes on" in r.stdout) if good else (r.returncode == 1 and "KI-228" in r.stderr)
