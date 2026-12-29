"""KI-495: on a metered connection uupd leaves the daily update out and ends without an error, and until 0.1.10 the next try came a day later. KI-429: Homebrew's programs were
updated after such a run all the same. UNIT: the units' own commands, with stand-ins for the programs that they ask. The units also ran under the base's own systemd
(evidence/fixes/real-systemd/retry-metered.sh, retry-metered.txt)."""
import os
import re
import subprocess
from pathlib import Path

import pytest

from softboot import program

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SYSTEM = FILES / "usr/lib/systemd/system"
RECORD = REPO / "evidence/fixes/real-systemd/retry-metered.txt"


def command(unit, word):
    """What an ExecCondition= of UNIT that has WORD gives to bash: `$$` is systemd's way to write `$`."""
    line, = (ln for ln in (SYSTEM / unit).read_text().splitlines() if ln.startswith("ExecCondition=") and word in ln)
    return re.fullmatch(r"ExecCondition=/usr/bin/bash -c '([^']*)'", line)[1].replace("$$", "$")


def runs(script, **env):
    r = subprocess.run(["bash", "-c", script], env={"PATH": "/usr/bin:/bin"} | env, capture_output=True, text=True)
    assert not r.stderr
    return r.returncode == 0


@pytest.mark.parametrize("state, said, again", [
    ("failed", "Hardware checks failed", True), ("inactive", "Skipping updates, network is metered", True),
    ("failed", "module_fail", False), ("failed", "network is metered", False), ("inactive", "Updates Completed Successfully", False), ("inactive", "", False),
    ("inactive", "Hardware checks failed", True), ("inactive", "A game is played, so the daily update waits.", True), ("failed", "A game is played, so the daily update waits.", False),
    ("inactive", "A game is played, but the daily update has waited for 3 days", False), ("activating", "network is metered", False), ("activating", "Hardware checks failed", False),
    ("active", "network is metered", False)])
def test_the_update_is_tried_again_only_when_uupd_put_it_off(tmp_path, state, said, again):
    for name, answer in (("systemctl", state), ("journalctl", said)):
        (tmp_path / name).write_text(f"#!/bin/sh\necho '{answer}'\n")
        (tmp_path / name).chmod(0o755)
    assert runs(command("tgos-update-retry.service", "journalctl"), PATH=f"{tmp_path}:/usr/bin:/bin") == again


def test_the_timer_starts_after_every_end_of_the_daily_run():
    text = (SYSTEM / "uupd.service.d/40-tgos-retry.conf").read_text().splitlines()
    assert {"OnFailure=tgos-update-retry.timer", "OnSuccess=tgos-update-retry.timer"} == {ln for ln in text if ln.startswith("On")}


@pytest.mark.parametrize("why, goes_on", [("metered", False), ("", True), ("offline", True), (None, True)])
def test_homebrews_programs_wait_for_a_connection_that_is_not_metered(tmp_path, why, goes_on):
    """The note is the one that `tried` in tgos-failed-updates writes, which runs before uupd.service has ended. Without a note there is nothing to wait for."""
    note = tmp_path / "update-tries.json"
    if why is not None:
        program().write_json(note, {"format": "tgos-update-tries/1", "why": why, "since": 1, "last": 2, "told": 0, "unit": "uupd"})
    script = command("tgos-homebrew-update@.service", "update-tries.json")
    assert "/var/lib/tgos/update-tries.json" in script
    assert runs(script.replace("/var/lib/tgos/update-tries.json", str(note))) == goes_on


def test_the_record_shows_a_try_every_hour_until_the_connection_changes():
    """Under the base's systemd, an hour as 10 seconds: metered three times, then one run on another line, which also updates Homebrew's programs, and no more."""
    counts = re.findall(r"tries=(\d+) brews=(\d+)", RECORD.read_text())
    assert counts[:5] == [("1", "0"), ("2", "0"), ("3", "0"), ("4", "1"), ("4", "1")]
    assert counts[-1] == counts[-2] == counts[-3]                                # switched off: no further try
