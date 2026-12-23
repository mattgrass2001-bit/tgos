"""What only a systemd that runs can say about TGOS's units (KI-414, KI-415, D-373, D-375): whether a check follows a sleep, whether an attestation that was asked for waits, and what a unit can write below /run. The real
units, trigger and programs run under a systemd of their own (private_systemd.py). A sleep is two seconds in the place of the kernel's. It needs root and a cgroup2 mount: it is run by hand, see ../README.md."""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import private_systemd as own  # noqa: E402

pytestmark = pytest.mark.skipif(bool(own.missing()), reason=own.missing() or "-")
STATUS, ATTEST = "tgos-status.service", "tgos-attest.service"
TRIGGER, LOG = "/usr/libexec/tgos/tgos-dashboard-trigger", "/run/tgos/log"
IMAGE = own.ROOT / "image/files/usr"
# The units that name /run, and the folders below it (and one below /var) that are their own
FOLDERS = {STATUS: ["/run/tgos"], ATTEST: ["/run/tgos"], "tgos-disk-health.service": ["/run/tgos-disk-health"], "tgos-crash-report.service": ["/run/tgos-crash"], "tgos-crash-shutdown.service": ["/var/lib/tgos/crash"],
           "tgos-mok-check.service": ["/run/tgos"], "tgos-protected-sysctl.service": ["/run/tgos", "/run/sysctl.d"]}
RESULT = {STATUS: "status.json", "tgos-disk-health.service": "disk-health.json", "tgos-crash-report.service": "allow", "tgos-crash-shutdown.service": "stopping-*", "tgos-mok-check.service": "mok-check.json"}


@pytest.fixture
def pc(tmp_path):
    p = own.PrivatePC(tmp_path / "pc")
    yield p
    p.stop()


def note(words: str) -> str:
    return f"echo {words} >>{LOG}"


@pytest.mark.parametrize("checks_before, seconds, asleep_after", [(0, 0.1, 0), (0, 0.6, 0.3), (0, 3, 0.3), (12, 0.05, 0)], ids=["no check before", "a check that is over before the sleep", "a check cut in two by the sleep", "twelve checks before"])
def test_every_sleep_is_followed_by_a_check(pc, checks_before, seconds, asleep_after):
    """A check that runs when the sleep is asked for takes the start for after the sleep with it, however early it ends."""
    (pc.base / "units/systemd-suspend.service.d/x.conf").write_text("[Service]\nExecStart=\nExecStart=/bin/sh /run/lab/sleep.sh\n")
    (pc.base / "sleep.sh").write_text(f"sleep 1\n{note('asleep')}\nsleep 1\n{note('awake')}\n")
    pc.start()
    pc.instead(STATUS, f"{note('begins')}\nsleep {seconds}\n{note('ends')}\n")
    for _ in range(checks_before):
        pc.run(TRIGGER, "status")
    asked = pc.begin(TRIGGER, "status") if asleep_after else None
    time.sleep(asleep_after)
    assert pc.run("systemctl", "start", "suspend.target").returncode == 0
    time.sleep(1 + seconds)
    log = pc.path(LOG).read_text().split()
    assert log[log.index("awake"):] == ["awake", "begins", "ends"], log
    assert asked is None or asked.wait(20) == 0                                # who asked for a check is not told that it failed
    assert pc.unit(STATUS)["Result"] == "success" and pc.run(TRIGGER, "status").returncode == 0


def test_an_attestation_that_nobody_waits_for_any_more_is_not_sent_when_the_network_comes(pc):
    """The unit for the network stands for NetworkManager-wait-online.service: it ends when there is a network."""
    (pc.base / "units/network-online.target").write_text("[Unit]\nRequires=wait-online.service\nAfter=wait-online.service\n")
    (pc.base / "units/wait-online.service").write_text("[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/bin/sh -c 'until [ -e /run/lab/network ]; do sleep 0.1; done'\n")
    pc.start()
    pc.instead(ATTEST, note("sent-$(ls /run/lab | grep -x network || echo offline)"))
    asked = pc.begin(TRIGGER, "attest")
    time.sleep(1)
    asked.kill()                                                               # the window is closed
    asked.wait()
    (pc.base / "network").touch()
    time.sleep(1)
    assert pc.path(LOG).read_text().split() == ["sent-offline"] and pc.jobs() == ""        # tried at once, without a network, and nothing is left to be sent
    assert pc.run(TRIGGER, "attest").returncode == 0                           # control: asked again, it goes
    assert pc.path(LOG).read_text().split() == ["sent-offline", "sent-network"]


@pytest.mark.parametrize("unit", FOLDERS)
def test_a_unit_can_write_nothing_below_run_but_its_own_folders(pc, unit):
    if not (pc.base / "units" / unit).exists():
        shutil.copy(IMAGE / "lib/systemd/system" / unit, pc.base / "units")
        (pc.base / f"units/{unit}.d").mkdir()                                  # it can be started here, by hand, and without Fedora's group
        (pc.base / f"units/{unit}.d/a.conf").write_text("[Unit]\nConditionKernelCommandLine=\nConditionPathExists=\nRefuseManualStart=no\nRefuseManualStop=no\nRequiresMountsFor=\n[Service]\nSupplementaryGroups=\n")
        for f in (IMAGE / "libexec/tgos").iterdir():
            if f.is_file():
                shutil.copyfile(f, to := pc.base / "tree/usr/libexec/tgos" / f.name)
                to.chmod(0o755)
    pc.start()

    def order():
        return {tuple(sorted(line.split())) for line in pc.run("systemctl", "show", unit, "-p", "After,Requires,Wants,BindsTo,RequiresMountsFor").stdout.replace("=", "= ").splitlines()}
    with_run = order()
    verb = "stop" if unit == "tgos-crash-shutdown.service" else "start"        # it writes at the end

    def runs():
        return [pc.run("systemctl", v, unit).returncode for v in dict.fromkeys(("start", verb))]
    if unit in RESULT:                                                         # its own program works
        assert set(runs()) == {0} and list(pc.path(FOLDERS[unit][0]).glob(RESULT[unit]))
        pc.run("systemctl", "stop", unit)
    places = [own.STAGED, "/run/ostree/new", "/run/systemd/system/new.service", own.SCHEDULED, "/run/new", *(f"{d}/own" for d in FOLDERS[unit])]
    pc.instead(unit, f"for f in {' '.join(places)}; do (echo x >>$f) 2>/dev/null && echo $f >>{FOLDERS[unit][0]}/written; done; true\n")
    if verb == "stop":
        x = pc.path(f"/run/units/{unit}.d/x.conf")
        x.write_text(x.read_text().replace("ExecStart", "ExecStop"))
        pc.run("systemctl", "daemon-reload")
    assert set(runs()) == {0}
    assert pc.path(f"{FOLDERS[unit][0]}/written").read_text().split() == [f"{d}/own" for d in FOLDERS[unit]]
    pc.path(f"/run/units/{unit}").write_text(pc.path(f"/run/units/{unit}").read_text().replace("ReadOnlyPaths=/run\n", ""))
    pc.run("systemctl", "daemon-reload")
    assert order() == with_run   # the line changes nothing about when the unit starts
