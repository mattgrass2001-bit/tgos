"""KI-312, D-266: two services of root that answer every program start only on a PC that uses them."""
import subprocess
from pathlib import Path

import pytest

UNITS = Path(__file__).resolve().parents[1] / "image/files/usr/lib/systemd/system"
USED = {"systemd-homed.service.d": ["DirectoryNotEmpty=|/var/lib/systemd/home", "DirectoryNotEmpty=|/etc/systemd/home", "PathExists=|/etc/tgos/home-areas"],
        "gssproxy.service.d": ["PathExists=|/etc/krb5.keytab", "DirectoryNotEmpty=|/var/lib/gssproxy/clients"]}


@pytest.mark.parametrize("folder", USED)
def test_any_one_sign_of_use_starts_it(folder):
    """With `|` one condition that holds is enough; without it each would have to hold, and the service would never start."""
    lines = [x for x in (UNITS / folder / "50-tgos-when-used.conf").read_text().splitlines() if x and x[0] != "#"]
    assert lines == ["[Unit]", *("Condition" + x for x in USED[folder])]
    assert [f.name for f in (UNITS / folder).iterdir()] == ["50-tgos-when-used.conf"]
    assert not any("/home/" in x and "/systemd/" not in x for x in lines), "systemd looks at these places itself, and a network drive that does not answer would stop it"


def test_the_two_helpers_of_home_areas_wait_for_the_same():
    """systemd-homed-activate.service and systemd-homed-firstboot.service call the service; their names begin with systemd-homed-, for which systemd reads this folder too (systemd.unit(5))."""
    one, other = (UNITS / f"systemd-homed{x}.service.d/50-tgos-when-used.conf" for x in ("", "-"))
    assert one.read_bytes() == other.read_bytes() and len(list(other.parent.iterdir())) == 1


@pytest.mark.parametrize("line", [x for lines in USED.values() for x in lines])
def test_systemd_knows_each_condition(line, tmp_path):
    unit = tmp_path / "x.service"
    unit.write_text(f"[Unit]\nCondition{line}\n[Service]\nExecStart=/bin/true\n")
    said = subprocess.run(["systemd-analyze", "verify", str(unit)], capture_output=True, text=True)
    assert "Unknown key" not in said.stderr and "not a valid" not in said.stderr and "not absolute" not in said.stderr, said.stderr
