"""What nine starts of a real PC on 0.1.8 showed (E-326 to E-328): slow shutdowns (KI-187), a daily update that gave up for the day (KI-188, D-163), and a clock that only
the router sets (KI-189, D-164). UNIT: the units' words and the helper with files written here. The units also ran under the image's own systemd, chronyd and greenboot, in
an unpacked image without a PC (evidence/fixes/real-systemd/)."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SYSTEM, USER = FILES / "usr/lib/systemd/system", FILES / "usr/lib/systemd/user"
HELPER = FILES / "usr/libexec/tgos/tgos-time-sources"


def lines(path: Path) -> list[str]:
    """The lines that act, in order: a unit may hold one key twice."""
    raw = path.read_text()
    assert raw.isascii() and "\\\n" not in raw and "\r" not in raw
    return [line for line in raw.splitlines() if line and not line.startswith("#")]


# --- slow shutdowns (KI-187) ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("dropin, limit", [(USER / "plasma-plasmashell.service.d/20-tgos-stop-limit.conf", 15), (SYSTEM / "usbmuxd.service.d/20-tgos-stop-limit.conf", 5)])
def test_only_the_time_to_stop_is_limited(dropin, limit):
    """Not TimeoutSec=, which would also cut the 40 s that KDE's shell has to start."""
    assert lines(dropin) == ["[Service]", f"TimeoutStopSec={limit}s"]


# --- the daily update that gave up for the day (KI-188, D-163) ------------------------------------------------------------------------------
def test_a_failed_daily_update_starts_the_timer_and_only_the_daily_one():
    assert lines(SYSTEM / "uupd.service.d/40-tgos-retry.conf") == ["[Unit]", "OnFailure=tgos-update-retry.timer", "OnSuccess=tgos-update-retry.timer"]       # the second: KI-495
    assert not (SYSTEM / "uupd-manual.service.d/40-tgos-retry.conf").exists()                        # started by hand: the person sees the error


def test_the_daily_update_says_that_a_loaded_version_waits_for_a_restart():
    """E-760, by uupd's own notice; the build asks uupd whether it still knows the word."""
    assert lines(SYSTEM / "uupd.service.d/60-tgos-update-ready.conf") == ["[Service]", "Environment=UUPD_NOTIFY_STAGED=true"]
    assert not list((SYSTEM / "uupd-manual.service.d").glob("60-*"))                                  # the person looks on
    build = (REPO / "image/build/build.sh").read_text()
    assert "uupd.service.d/60-tgos-update-ready.conf) uupd config-dump | jq -r '.modules.system.\"notify-staged\"') == true ]] ||" in build


def test_the_timer_runs_once_an_hour_later_and_can_be_started_again():
    """Without RemainAfterElapse=no a timer that ran stays active, and the next failure's start of it does nothing. Each start of the PC starts it once, by a link that the build makes (KI-495)."""
    got = lines(SYSTEM / "tgos-update-retry.timer")
    assert "[Install]" not in got and got[got.index("[Timer]"):] == ["[Timer]", "OnActiveSec=1h", "AccuracySec=5min", "RemainAfterElapse=no"]
    build = (REPO / "image/build/build.sh").read_text()
    assert "enable tgos-update-retry" not in build and "\nln -sfn ../tgos-update-retry.timer /usr/lib/systemd/system/timers.target.wants/tgos-update-retry.timer\n" in build


def test_the_retry_asks_before_it_starts_the_update_and_does_not_wait_for_it():
    got = lines(SYSTEM / "tgos-update-retry.service")
    assert got[got.index("[Service]"):] == ["[Service]", "Type=oneshot",
                                            "ExecCondition=/usr/bin/systemctl --quiet is-active uupd.timer",
                                            "ExecCondition=/usr/bin/systemctl --quiet is-enabled uupd.timer",     # `systemctl disable` without --now changes only this
                                            "ExecCondition=/usr/bin/bash -c '[[ $$(systemctl show --property=LoadState --value uupd.service) == loaded ]]'",         # masked: starting it would only fail
                                            next(line for line in got if "journalctl" in line),                   # uupd refused to run: no message was shown (test_metered_updates.py)
                                            "ExecStart=/usr/bin/systemctl reset-failed uupd.service",
                                            "ExecStart=/usr/bin/systemctl --no-block start uupd.service"]


def test_the_build_stops_when_uupd_words_its_refusal_in_another_way():
    """The retry reads uupd's own words in the journal. A base whose uupd says it otherwise would switch the retry off without a sign."""
    words = [line for line in (REPO / "image/build/build.sh").read_text().splitlines() if "/usr/bin/uupd" in line and "Hardware checks failed" in line]
    assert len(words) == 1 and words[0].startswith("grep -qF 'Hardware checks failed' /usr/bin/uupd || {") and "exit 1" in words[0]


# --- the clock (KI-189, D-164) --------------------------------------------------------------------------------------------------------------
REST = "# Use NTP servers from DHCP.\nsourcedir /run/chrony-dhcp\ndriftfile /var/lib/chrony/drift\nmakestep 1.0 3\nrtcsync\n#hwtimestamp *\n#allow 192.168.0.0/16\n#local stratum 10\n"
INSTALLED = "# These servers were defined in the installation:\nserver _gateway iburst\n\n" + REST        # as pyanaconda/ntp.py writes it, and as the real PC had it


def helper(tmp_path: Path, conf: str | None, before: str | None = None, folder: bool = True) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    """The helper itself, with its two paths under tmp_path."""
    run, etc = tmp_path / "chrony-dhcp", tmp_path / "chrony.conf"
    if folder:
        run.mkdir()
        (run / "eth0.sources").write_text("server 192.0.2.1 iburst\n")
    if before is not None:
        (run / "tgos-public-pool.sources").write_text(before)
    if conf is not None:
        etc.write_text(conf)
    text = HELPER.read_text()
    assert text.count("conf=/etc/chrony.conf\n") == 1 and text.count("\ndir=/run/chrony-dhcp\n") == 1
    r = subprocess.run(["bash", "-c", text.replace("conf=/etc/chrony.conf\n", f"conf={etc}\n").replace("\ndir=/run/chrony-dhcp\n", f"\ndir={run}\n")],
                       capture_output=True, text=True)
    left = {p.name: p.read_text() for p in run.iterdir()} if folder else {}
    assert not folder or left.pop("eth0.sources") == "server 192.0.2.1 iburst\n"                 # NetworkManager's file is not touched
    assert conf is None or etc.read_text() == conf                                                    # nor is the person's
    return r, left


@pytest.mark.parametrize("conf", [INSTALLED, INSTALLED.replace("server _gateway", "  Server\t_gateway"), INSTALLED.replace("sourcedir", "SourceDir")])
def test_with_only_the_router_fedoras_servers_are_asked_too(tmp_path, conf):
    r, left = helper(tmp_path, conf)
    assert r.returncode == 0 and left == {"tgos-public-pool.sources": "pool 2.fedora.pool.ntp.org iburst\n"} and "KI-189" in r.stdout


@pytest.mark.parametrize("conf", [
    "pool 2.fedora.pool.ntp.org iburst\n" + REST,                                                     # Fedora's own file
    INSTALLED.replace("_gateway", "ntp.example.org"), INSTALLED.replace("_gateway", "10.0.0.1"),      # a server that somebody may have typed
    INSTALLED + "server ntp.example.org\n", INSTALLED + "POOL pool.example.org\n", INSTALLED + "refclock PPS /dev/pps0\n", INSTALLED + "peer other\n",
    INSTALLED + "include /etc/chrony.d/x.conf\n", INSTALLED + "confdir /etc/chrony.d\n", INSTALLED + "sourcedir /etc/chrony/sources.d\n",
    INSTALLED.replace("_gateway", "_gateway.lan"), INSTALLED + "manual\n", INSTALLED + "initstepslew 30 ntp.example.org\n",
    INSTALLED + "local stratum 10\n",                                                                 # a network that keeps its own time
    INSTALLED.replace("sourcedir /run/chrony-dhcp\n", ""),                                            # chronyd would not read the file
    INSTALLED.replace("server _gateway", "#server _gateway"), "", None,
])
@pytest.mark.parametrize("before", [None, "pool 2.fedora.pool.ntp.org iburst\n"], ids=["first", "a-file-from-an-earlier-start-of-chronyd"])
def test_any_other_choice_stays_alone(tmp_path, conf, before):
    r, left = helper(tmp_path, conf, before)
    assert r.returncode == 0 and left == {} and r.stdout == ""


def test_without_chronys_folder_nothing_is_made(tmp_path):
    r, _ = helper(tmp_path, INSTALLED, folder=False)
    assert r.returncode == 0 and r.stdout == "" and not (tmp_path / "chrony-dhcp").exists()


def test_the_helper_runs_before_chronyd_and_cannot_stop_it():
    assert lines(SYSTEM / "chronyd.service.d/20-tgos-sources.conf") == ["[Service]", "ExecStartPre=-/usr/libexec/tgos/tgos-time-sources"] and os.access(HELPER, os.X_OK)
    assert lines(FILES / "usr/lib/tmpfiles.d/tgos-chrony-dhcp.conf") == ["d /run/chrony-dhcp 0755 root root -"]


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="systemd-analyze is not installed")
def test_systemd_reads_the_new_units_without_a_word(tmp_path):
    unit = tmp_path / "uupd.service"
    unit.write_text("[Service]\nType=oneshot\nExecStart=/bin/true\nRestart=on-failure\n")
    (tmp_path / "uupd.service.d").mkdir()
    for name in ("tgos-update-retry.timer", "tgos-update-retry.service", "uupd.service.d/40-tgos-retry.conf"):
        (tmp_path / name).write_text((SYSTEM / name).read_text().replace("/usr/bin/systemctl", "/bin/true"))
    r = subprocess.run(["systemd-analyze", "verify", "--man=no", *(str(tmp_path / n) for n in ("uupd.service", "tgos-update-retry.timer", "tgos-update-retry.service"))],
                       capture_output=True, text=True)
    said = [line for line in r.stderr.splitlines() if str(tmp_path) in line or "tgos-update-retry" in line or "uupd" in line]
    assert said == [], r.stderr
