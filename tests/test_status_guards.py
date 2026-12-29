"""`tgos status` and the dashboard say when TGOS's guards in the kernel, or the one for new devices at the locked PC, may be off (tgos.status.guards, D-473, KI-555).

A stand-in `systemctl` gives the answers that the base's own systemd 262 gave for the two units (evidence/fixes/guards-off/states.txt)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from test_command_line import status  # noqa: F401
from test_dashboard_simple import everything, hides_nothing, model, pc
from test_dashboard_window import app, home, measured, page, screen  # noqa: F401
from tgos.dashboard import simple
from tgos.status import collectors, guards

UNITS = Path(__file__).resolve().parents[1] / "image/files/usr/lib/systemd/system"
KERNEL, LOCKED = "tgos-kernel-guards.service", "tgos-devices-while-locked.service"


def state(active, sub, result="success", load="loaded", file="static", job="", restarts=0) -> str:
    return f"LoadState={load}\nActiveState={active}\nSubState={sub}\nResult={result}\nUnitFileState={file}\nJob={job}\nNRestarts={restarts}\n"


DONE, RUNS = state("active", "exited"), state("active", "running")
WORKS = {KERNEL: DONE, LOCKED: RUNS}
QUEUED, STARTS = state("inactive", "dead", job=6), state("activating", "start", job=9)
NEVER, FAILED, TIMEOUT = state("inactive", "dead"), state("failed", "failed", "exit-code"), state("failed", "failed", "timeout")
AGAIN, STARTS_AGAIN = state("activating", "auto-restart", "exit-code"), state("activating", "start", job=12, restarts=1)
GIVEN_UP, STOPS = state("deactivating", "stop-sigterm", "timeout"), state("deactivating", "stop-post")
MASKED, OPTION = state("inactive", "dead", load="masked", file="masked"), state("inactive", "dead", load="masked", file="masked-runtime")
UNKNOWN = state("inactive", "dead", load="not-found", file="")


@pytest.fixture
def systemd(tmp_path, monkeypatch):
    """`systemd({unit: state, ...}, what is-system-running says)`: what systemctl answers from now on, only what it was asked for. None: it fails."""
    def says(states, system="running"):
        (tmp_path / "bin").mkdir(exist_ok=True)
        (tmp_path / "answer").write_text("\n".join((states or {}).values()))
        tool = tmp_path / "bin/systemctl"
        tool.write_text(f"""#!/bin/sh
echo "$*" >>"{tmp_path}/asked"
[ "$*" = is-system-running ] && {{ echo {system}; exit 1; }}
[ {states is None:d} = 1 ] && {{ echo 'System has not been booted with systemd as init system (PID 1).' >&2; exit 1; }}
wanted=$(echo "$*" | sed 's/.*--property=\\([^ ]*\\).*/\\1/; s/,/|/g'); grep -E "^($wanted)=|^$" "{tmp_path}/answer"
""")
        tool.chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}/bin:/usr/bin:/bin")
        return guards.read_linux()
    says.asked = tmp_path / "asked"
    return says


def ids(found) -> list[str]:
    return [n.id for n in found.notes]


def test_it_asks_once_for_the_two_units_that_the_image_has(systemd):
    assert systemd(WORKS).units[KERNEL]["active_state"] == "active"
    asked = systemd.asked.read_text().splitlines()
    assert len(asked) == 1 and asked[0].split()[-2:] == [KERNEL, LOCKED] == list(guards.GUARDS) and all((UNITS / u).is_file() for u in guards.GUARDS)


BOTH = ["KERNEL-GUARDS", "LOCKED-PC"]


@pytest.mark.parametrize("kernel, locked, system, notes", [
    (DONE, RUNS, "running", []),
    (QUEUED, QUEUED, "starting", []), (QUEUED, QUEUED, "running", []), (STARTS, STARTS, "initializing", []), (STARTS, STARTS, "running", []),       # only late, however long the PC is up
    (NEVER, NEVER, "initializing", []), (NEVER, NEVER, "starting", []), (NEVER, NEVER, "running", BOTH), (NEVER, NEVER, "degraded", BOTH),
    (FAILED, TIMEOUT, "starting", BOTH), (DONE, AGAIN, "starting", ["LOCKED-PC"]), (DONE, STARTS_AGAIN, "starting", ["LOCKED-PC"]),                  # it failed at least once
    (GIVEN_UP, RUNS, "starting", ["KERNEL-GUARDS"]), (STOPS, RUNS, "running", ["KERNEL-GUARDS"]),
    (MASKED, MASKED, "starting", ["KERNEL-GUARDS-MASKED", "LOCKED-PC-MASKED"]), (OPTION, OPTION, "starting", ["KERNEL-GUARDS-MASKED-AT-START", "LOCKED-PC-MASKED-AT-START"]),
    (state("active", "exited", load="masked", file="masked"), state("active", "running", load="masked", file="masked"), "running", []),              # masked while they run: on until the restart
    (UNKNOWN, UNKNOWN, "running", []),                                                                                                             # another system, or an older TGOS
], ids=lambda x: " ".join(re.findall("(?:Active|Sub)State=(.*)", x) if isinstance(x, str) and "=" in x else [x] if isinstance(x, str) else x))
def test_what_is_said_about_each_state(systemd, kernel, locked, system, notes):
    found = systemd({KERNEL: kernel, LOCKED: locked}, system)
    assert ids(found) == notes and found.error is None
    for n in found.notes:
        unit, effect = (KERNEL, "programs without root may reach parts of the kernel") if "KERNEL" in n.id else (LOCKED, "new devices may not wait while the PC is locked")
        assert n.level == "warn" and n.text.startswith(unit) and f", so {effect}" in n.text and "estart the PC" in n.text
        assert (f"sudo systemctl unmask {unit}, then" in n.text) is n.id.endswith("-MASKED")
        assert (f"sudo rpm-ostree kargs --delete-if-present=systemd.mask={unit} " in n.text) is n.id.endswith("-AT-START")                         # `systemctl unmask` does nothing there
        assert ("a PC that starts without one does not have it. Otherwise restart" in n.text) is (n.id == "LOCKED-PC" and locked == NEVER)       # there a restart changes nothing
    assert bool(guards.text_lines(found)) is bool(notes)


def test_without_an_answer_nothing_is_said(systemd, monkeypatch, tmp_path):
    found = systemd(None)
    assert (found.units, ids(found), guards.text_lines(found)) == ({}, [], []) and "not been booted with systemd" in found.error
    (tmp_path / "bin/systemctl").unlink()
    monkeypatch.setenv("PATH", f"{tmp_path}/bin")
    assert ids(guards.read_linux()) == [] and "systemctl unavailable" in guards.read_linux().error


def test_a_systemctl_that_hangs_does_not_hold_the_status_up(systemd, monkeypatch, tmp_path):
    systemd(WORKS)
    (tmp_path / "bin/systemctl").write_text("#!/bin/sh\nexec sleep 30\n")
    real, limits = subprocess.run, []
    monkeypatch.setattr(collectors.subprocess, "run", lambda *a, timeout, **k: limits.append(timeout) or real(*a, timeout=0.3, **k))
    found = guards.read_linux()
    assert ids(found) == [] and "timed out" in found.error and limits == [10]


def test_without_an_answer_about_the_start_nothing_counts_as_missing(systemd, monkeypatch):
    systemd({KERNEL: NEVER, LOCKED: NEVER})
    real = subprocess.run

    def run(command, **more):
        if command[1] == "is-system-running":
            raise subprocess.TimeoutExpired(command, more["timeout"])
        return real(command, **more)
    monkeypatch.setattr(collectors.subprocess, "run", run)
    assert ids(guards.read_linux()) == []


def test_the_status_names_it_and_the_result_stays(status, systemd):  # noqa: F811
    systemd(WORKS)
    good, good_json = status(), json.loads(status("--json")[1])
    systemd({KERNEL: FAILED, LOCKED: MASKED})
    bad, bad_json = status(), json.loads(status("--json")[1])
    assert good[0] == bad[0] == 0 and "guards" not in good[1] and good_json["guards"]["notes"] == []
    assert f"[WARN] {KERNEL} is not running (systemd: failed, failed, exit-code)" in bad[1] and f"[WARN] {LOCKED} is masked" in bad[1]
    assert bad[1].split("TGOS's own guards:")[1].endswith(good[1].split("\n\n")[-1])                       # the answer stays at the end, and it is the same
    assert {k: v for k, v in bad_json.items() if k != "guards"} == {k: v for k, v in good_json.items() if k != "guards"}


def test_both_views_of_the_dashboard_name_it_and_the_result_stays(app, screen, measured, systemd, monkeypatch):  # noqa: F811
    import test_dashboard_simple as T
    for states, titles in ((WORKS, []), ({KERNEL: MASKED, LOCKED: AGAIN}, [simple.KERNEL_GUARDS[0], simple.LOCKED_PC[0]])):
        st = pc() | {"guards": systemd(states).to_dict()}
        v = hides_nothing(model(st))
        assert v.look == "pass" and v.title == "This PC meets the security requirements" and not v.attention
        assert [x.title for x in v.notes if x.title in (simple.KERNEL_GUARDS[0], simple.LOCKED_PC[0])] == titles
        monkeypatch.setitem(T.MADE, "met", st)
        assert all(t in page(screen("--page", "overview")) for t in titles)
        advanced = page(screen("--page", "overview", "--view", "advanced"))
        assert ("TGOS's own guards" in advanced) is bool(titles) is (f"{KERNEL} is masked" in advanced)
    assert "sudo systemctl unmask tgos-kernel-guards.service" in everything(v) and "tgos-devices-while-locked" not in everything(v)      # that one isn't masked: a restart


def test_the_simple_view_says_may_and_its_command_fits_the_mask():
    for unit, (i, *_) in guards.GUARDS.items():
        assert "Right now, " in simple.NOTES[i][1] and " may not work." in simple.NOTES[i][1]
        assert f"`sudo systemctl unmask {unit}`" in simple.NOTES[f"{i}-MASKED"][2]
        assert f"`sudo rpm-ostree kargs --delete-if-present=systemd.mask={unit}`" in simple.NOTES[f"{i}-MASKED-AT-START"][2]
    build = (UNITS.parents[4] / "build/build.sh").read_text(encoding="utf-8")                                                   # only the desktop starts that one: a restart without it changes nothing
    assert [line.split()[-1] for line in build.splitlines() if line.startswith("ln ") and LOCKED in line] == [f"/usr/lib/systemd/system/graphical.target.wants/{LOCKED}"]
    assert "into the desktop" in simple.NOTES["LOCKED-PC"][2]


@pytest.mark.parametrize("block", [None, [], "x", 5, {}, {"notes": None}, {"notes": ["x", {"id": 1}]}])
def test_an_odd_or_missing_block_says_nothing(block):
    from tgos.dashboard.model import build_guards
    assert build_guards({"guards": block}) == build_guards(None) == build_guards({}) == []
