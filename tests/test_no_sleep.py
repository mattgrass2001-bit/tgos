"""KI-564, D-478: when the PC cannot go to sleep, a report and a notice say why, as far as the kernel's lines prove it. tgos-crash-report `no-sleep` runs on the made-up PC of test_crash_report.py.

The lines are those of Linux 7.3 (kernel/power/suspend.c and process.c, drivers/base/power/main.c, amdgpu_device.c), of NVIDIA's open driver 620.85.02 (dynamic-power.c, nv.c) and of systemd 262
(sleep.c), put together by hand: no sleep has failed here. That the base still has the texts is checked by tools/kernel-words.py and by image/build/build.sh."""
from __future__ import annotations

import json
import os
import re
import types
from pathlib import Path

import pytest

from test_crash_report import BOX, NOW, REPO, lines_of, said
from test_crash_report import here, one_report, pc  # noqa: F401  (fixtures)
from tgos import problems
from tgos.dashboard import notice
from tgos.dashboard.__main__ import main, parse_args

SYSTEM, USER = REPO / "image/files/usr/lib/systemd/system", REPO / "image/files/usr/lib/systemd/user"
ASKED, AGAIN, OVER = "PM: suspend entry (deep)", "PM: suspend entry (s2idle)", "PM: suspend exit"
BEGIN, FAILED, SLEPT = "Performing sleep operation 'suspend'...", "Failed to put system to sleep. System resumed again: Cannot allocate memory", "System returned from sleep operation 'suspend'."
FROZEN = ("Freezing user space processes", "Freezing user space processes completed (elapsed 0.004 seconds)", "Freezing remaining freezable tasks completed (elapsed 0.001 seconds)")
NOT_ALL = "PM: Some devices failed to suspend, or early wake event detected"
EVICT, NOT_READY = "amdgpu 0000:03:00.0: evicting device resources failed", "amdgpu 0000:03:00.0: PM: not prepared for power transition: code -12"
FULL_CARD = (*FROZEN, EVICT, "amdgpu 0000:03:00.0: PM: device_prepare(): pci_pm_prepare returns -12", NOT_READY, NOT_ALL)
WIFI = "iwlwifi 0000:05:00.0: PM: failed to suspend async: error -110"
STUCK, SIGNAL = (f"Freezing user space processes {how} seconds ({n} tasks refusing to freeze, wq_busy=0):" for how, n in (("failed after 20.004", 170), ("aborted after 0.412", 3)))
THREAD = ("task:SecretGame.exe  state:D stack:0     pid:4321  tgid:4321  ppid:1", "Call Trace:", " <TASK>", *[" __schedule+0x4c5/0x13f0"] * 28, " </TASK>")      # what the kernel writes for each that doesn't stop


class Journal:
    """What journalctl answers, by the age of each line in seconds: with --grep only the lines that match, the newest first. `late`: so many questions are answered without the newest try."""

    def __init__(self, pc, *lines, old=(), late=0, age=2.0):  # noqa: F811
        self.pc, self.rows, self.asked, self.slept = pc, [(x, 1800.0) for x in old] + [(x, age) for x in lines], 0, []
        self.old, self.late = len(old), late
        pc.prog.subprocess.run = self.run
        pc.mp.setattr(pc.prog.time, "sleep", self.slept.append)

    def run(self, argv, timeout, **k):
        assert argv[5] == "--boot=0" and argv[-4:] == ["_TRANSPORT=kernel", "SYSLOG_IDENTIFIER=kernel", "+", "_SYSTEMD_UNIT=systemd-suspend.service"] and timeout <= 5
        how = dict(x[2:].split("=", 1) for x in argv[6:-4])
        assert set(how) <= {"since", "lines", "grep"}
        self.asked += 1
        rows = self.rows if self.asked > self.late else self.rows[:self.old]
        rows = [(x, age) for x, age in rows if self.pc.clock - age >= float(how.get("since", "@0")[1:]) and re.search(how.get("grep", ""), x)][-int(how["lines"]):][::-1 if "grep" in how else 1]
        return types.SimpleNamespace(returncode=0, stdout="".join(json.dumps({"MESSAGE": x, "__REALTIME_TIMESTAMP": str(int((self.pc.clock - age) * 1e6))}) + "\n" for x, age in rows).encode())


def tried(*lines, then=None):
    """One run of systemd-sleep. The kernel refuses "mem", and it asks at once for "freeze": that ends the same way, or as `then` says."""
    return (BEGIN, ASKED, *lines, OVER, AGAIN, *(lines if then is None else then), OVER, FAILED)


@pytest.fixture
def desk(here):  # noqa: F811
    (here.root / "run/tgos-no-sleep").mkdir()
    for driver in ("iwlwifi", "xhci_hcd", "nvidia"):
        (here.root / "sys/bus/pci/drivers" / driver).mkdir(parents=True)
    here.modules("kernel/drivers/net/wireless/intel/iwlwifi/iwlwifi.ko.zst:", "kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko:")
    return here


def new(pc) -> str:  # noqa: F811
    file = pc.root / "run/tgos-no-sleep/new"
    return file.read_text().strip() if file.exists() else ""


def fails(pc, *lines, **k) -> Journal:  # noqa: F811
    journal = Journal(pc, *lines, **k)
    assert pc.prog.main(["no-sleep"]) == 0
    return journal


MEMORY, CARD, DISK, PROGRAM = ("The graphics card's memory has to move into the main memory first, and there wasn't enough room for it.", "The graphics driver has to empty the graphics card's memory first, and that didn't work.",
                               "The graphics driver has to save the graphics card's memory on the disk first, and couldn't get the room for it.", "A program didn't stand still in time, and all of them have to before the PC sleeps.")
WOKEN, DEVICE, OTHER = ("The PC got a signal to wake up before it slept.", "A device in the PC or plugged into it didn't go to sleep.", "The system didn't record a cause that's known here.")
CASES = [
    (FULL_CARD, "memory", [MEMORY]),
    ((*FROZEN, EVICT.replace(": evict", ": amdgpu: evict"), "amdgpu 0000:03:00.0: PM: failed to suspend async: error -12", NOT_ALL), "memory", [MEMORY]),
    ((*FROZEN, EVICT, NOT_READY.replace("-12", "-110"), NOT_ALL), "card", [CARD]),                                 # the card did not answer: no word about room
    ((*FROZEN, EVICT, WIFI.replace("-110", "-12"), NOT_ALL), "card", [CARD]),                                      # another device's memory
    (("NVRM: FBSR: could not reserve space for video memory preservation. Aborting suspend.", "NVRM: Please refer to the 'Preserving Video Memory Allocations' section in the driver README.",
      "NVRM: nvidia_suspend returned 0x51; aborting suspend.", "NVRM: PM suspend notifier failed: 0x51"), "disk", [DISK]),
    (("NVRM: PM suspend notifier failed: 0x55",), "device", [DEVICE, "The error came from the graphics driver (nvidia)."]),
    ((FROZEN[0], "Freezing user space processes failed after 20.003 seconds (1 tasks refusing to freeze, wq_busy=0):", "task:SecretGame.exe  state:D stack:0     pid:4321  tgid:4321  ppid:1"), "program", [PROGRAM]),
    ((FROZEN[0], "Freezing user space processes aborted after 0.012 seconds (3 tasks refusing to freeze, wq_busy=0):"), "woken", [WOKEN]),
    ((*FROZEN[:2], "Freezing remaining freezable tasks aborted after 0.012 seconds (0 tasks refusing to freeze, wq_busy=1):"), "woken", [WOKEN]),
    ((*FROZEN, WIFI, NOT_ALL), "device", [DEVICE, "The error came from the Wi-Fi driver (iwlwifi)."]),
    ((*FROZEN, "xhci_hcd 0000:02:00.0: PM: failed to suspend async noirq: error -16", "PM: noirq suspend of devices failed"), "device", [DEVICE, "The error came from a driver called xhci_hcd."]),
    ((*FROZEN, "A Name 1-4: PM: failed to suspend: error -5", NOT_ALL), "device", [DEVICE]),                         # no name of a driver
    ((*FROZEN, "pci 0000:0a:00.0: PM: failed to suspend: error -5", NOT_ALL), "device", [DEVICE]),                   # nor this one: the device has no driver, and the kernel names the bus
    ((*FROZEN, NOT_ALL), "other", [OTHER]),                                                                         # a device or a signal to wake up: the kernel does not say which
    ((*FROZEN[:2], "Freezing remaining freezable tasks failed after 20.001 seconds (0 tasks refusing to freeze, wq_busy=1):"), "other", [OTHER]),       # a part of the kernel, no program
    ((*FROZEN, "iwlwifi 0000:05:00.0: PM: failed to resume async: error -110"), "other", [OTHER]),
    ((*FROZEN, f"evil: {EVICT}", f"evil: {FROZEN[0]} failed after 20 seconds"), "other", [OTHER])]


@pytest.mark.parametrize("lines, why, known", CASES)
def test_the_report_says_what_the_lines_prove(desk, lines, why, known):
    fails(desk, *tried(*lines))
    r = one_report(desk)
    assert (r["kind"], r["id"], r["time"], r["sleep"]) == ("no_sleep", "no-sleep-20261222T213854Z", "2026-12-22T21:38:54Z", why) and "crash" not in r
    assert r["title"] == ("Something woke this PC just as it was going to sleep" if why == "woken" else "This PC couldn't go to sleep") and r["summary"] == "It was on December 22 at 15:38, and the PC stayed on."
    assert r["sections"][0]["lines"] == known and ("If a game is open, close it." in r["sections"][1]["lines"][0]) is (why != "woken")
    assert "SecretGame" not in said(r) and new(desk) == r["id"] and (desk.root / "run/tgos-no-sleep/new").stat().st_mode & 0o777 == 0o644
    assert {f.suffix: f.stat().st_mode & 0o777 for f in (desk.root / "var/lib/tgos/problems").iterdir()} == {".json": 0o644, ".txt": 0o644}


def test_every_cause_is_in_the_cases(desk):
    assert {why for _, why, _ in CASES} == set(desk.prog.SLEEPLESS)


def test_only_the_last_run_counts(desk):
    """The first of two runs failed because of the card, before the game was closed; some time before that the PC had slept."""
    fails(desk, *tried(*FULL_CARD), *tried(*FROZEN, WIFI, NOT_ALL), old=(BEGIN, ASKED, *FROZEN, OVER, SLEPT))
    assert one_report(desk)["sleep"] == "device"


@pytest.mark.parametrize("lines, then, why", [(FULL_CARD, (SIGNAL,), "memory"), ((SIGNAL,), FULL_CARD, "memory"), ((STUCK,), (*FROZEN, NOT_ALL), "program"), ((*FROZEN, WIFI, NOT_ALL), (SIGNAL,), "device"),
                                              ((*FROZEN, WIFI, NOT_ALL), (*FROZEN, NOT_ALL), "device"), ((SIGNAL,), (*FROZEN, NOT_ALL), "woken")])
def test_both_tries_of_one_run_count(desk, lines, then, why):
    """systemd-sleep asks for "mem" and, when that is refused, for "freeze" (sleep.c, write_state). A signal to wake up is told only where nothing else stood in the way."""
    fails(desk, *tried(*lines, then=then))
    assert one_report(desk)["sleep"] == why


def test_a_run_whose_end_stands_among_its_kernel_lines_is_not_mixed_with_the_next(desk):
    """journald takes one line of the kernel and one of the programs in turn: systemd's "Failed" comes long before the last lines of the kernel."""
    before = (BEGIN, ASKED, *FROZEN, FAILED, EVICT, NOT_READY, OVER, AGAIN, *FULL_CARD, OVER)
    fails(desk, *before, BEGIN, ASKED, *FROZEN, FAILED, WIFI, NOT_ALL, OVER, AGAIN, *FROZEN, NOT_ALL, OVER)
    assert one_report(desk)["sleep"] == "device"


def test_the_stacks_of_a_big_game_hide_no_cause(desk):
    """The kernel writes them for each thread that doesn't stand still, in both tries."""
    fails(desk, *tried(STUCK, *THREAD * 170))
    assert one_report(desk)["sleep"] == "program"


@pytest.mark.parametrize("lines", [(BEGIN, ASKED, *FROZEN, OVER, SLEPT), (*tried(*FULL_CARD), BEGIN, ASKED, *FROZEN, OVER, SLEPT), (BEGIN, ASKED, *FULL_CARD, OVER, AGAIN, *FROZEN, OVER, SLEPT)])
def test_a_pc_that_did_sleep_is_not_told_that_it_did_not(desk, lines):
    """systemd-suspend.service fails too when it could not let the programs go on after the sleep."""
    fails(desk, *lines)
    assert desk.files() == [] and new(desk) == ""


@pytest.mark.parametrize("old", [(), (BEGIN, ASKED, *FROZEN, OVER, SLEPT), tried(*FULL_CARD)])
def test_a_try_that_never_reached_the_kernel_gets_no_cause_of_an_earlier_one(desk, old):
    """A unit that systemd-suspend.service needs had failed, or systemd's program ended before it asked the kernel."""
    journal = fails(desk, old=old)
    assert one_report(desk)["sleep"] == "other" and journal.asked == 3 and journal.slept == [0, 2, 4]


def test_a_journal_that_is_behind_is_waited_for(desk):
    """It stood still with the programs. systemd's line can come before the last ones of the kernel."""
    journal = fails(desk, *tried(*FULL_CARD), late=1)
    assert one_report(desk)["sleep"] == "memory" and journal.asked == 2
    for f in (desk.root / "var/lib/tgos/problems").iterdir():
        f.unlink()
    fails(desk, BEGIN, ASKED, FAILED, *FULL_CARD, OVER)
    assert one_report(desk)["sleep"] == "memory"


def test_a_slow_disk_before_the_sleep_does_not_hide_the_cause(desk):
    """The kernel writes everything to the disks after "suspend entry": that can take minutes."""
    journal = Journal(desk, *tried(*FULL_CARD))
    journal.rows[:2] = [(BEGIN, 900.0), (ASKED, 900.0)]
    assert desk.prog.main(["no-sleep"]) == 0 and one_report(desk)["sleep"] == "memory"


def test_trying_again_and_again_is_one_report(desk):
    """Five times in a minute, and a laptop all night by itself. Another cause is news, and so is the same one the next day; "no cause" after a cause is not."""
    fails(desk, *tried(*FULL_CARD))
    (desk.root / "run/tgos-no-sleep/new").unlink()
    for after in (10, 10, 10, 10, 3600, 4 * 3600):
        desk.clock += after
        fails(desk, *tried(*FULL_CARD))
        fails(desk, *tried(*FROZEN, NOT_ALL))
    assert len(desk.files()) == 2 and new(desk) == ""
    fails(desk, *tried(*FROZEN, WIFI, NOT_ALL))
    assert len(desk.files()) == 4 and new(desk) == "no-sleep-20261223T023934Z"
    desk.clock = NOW + 86400
    fails(desk, *tried(*FULL_CARD))
    assert len(desk.files()) == 6 and new(desk) == "no-sleep-20261223T213854Z"


@pytest.mark.parametrize("text", ["{", "[]", '{"sleep": "memory"}', '{"sleep": "memory", "time": 5}', '{"sleep": "memory", "time": "2099-01-01T00:00:00Z"}'])
def test_a_damaged_report_hides_no_new_one(desk, text):
    (desk.root / "var/lib/tgos/problems/no-sleep-20261222T213000Z.json").write_text(text)
    fails(desk, *tried(*FULL_CARD))
    assert new(desk) == "no-sleep-20261222T213854Z"


def test_ten_reports_stay_and_push_out_no_crash(desk):
    folder = desk.root / "var/lib/tgos/problems"
    (folder / "system-crash-20261221T000000Z.json").write_text("x")
    for i in range(14):
        (folder / f"no-sleep-202612{i + 1:02d}T000000Z.json").write_text("{}")
    fails(desk, *tried(*FULL_CARD))
    assert len([f for f in desk.files() if f.startswith("no-sleep-") and f.endswith(".json")]) == 10 and "system-crash-20261221T000000Z.json" in desk.files()


def test_without_room_for_the_report_nobody_is_called(desk):
    Journal(desk, *tried(*FULL_CARD))
    desk.mp.setattr(desk.prog.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert desk.prog.main(["no-sleep"]) == 1 and desk.files() == [] and new(desk) == ""


# --- the notice ------------------------------------------------------------------------------------------------------------------------------

def told(pc) -> problems.Problem | None:  # noqa: F811
    (pc.root / "var/lib/tgos/problems").chmod(0o755)
    return notice.no_sleep(pc.root / "var/lib/tgos/problems", os.geteuid())


@pytest.mark.parametrize("why", [why for _, why, _ in CASES])
def test_the_notice_says_when_why_and_what_to_do(desk, why):
    fails(desk, *tried(*next(lines for lines, x, _ in CASES if x == why)))
    n = notice.no_sleep_notice_for(told(desk))
    first, what = desk.prog.SLEEPLESS[why][1][0], desk.prog.SLEEPLESS[why][0]
    assert n.body == f"It was on December 22 at 15:38, and the PC stayed on. {what} {first} Click to see more."
    assert len(n.title) <= 95 and len(n.body) <= notice.BODY
    assert n.urgent and n.on_screen == notice.STAYS and n.page == "problems"      # the game to close fills the screen, and a laptop with its lid closed has nobody in front of it


def test_it_comes_once_for_each_report_and_session(desk, tmp_path):
    shown, env = [], {"XDG_RUNTIME_DIR": str(tmp_path / "session")}

    def show(n, seconds, on_sent, on_open):
        shown.append(n.title)
        assert seconds == notice.CRASH_WAIT and on_open is notice.open_problems      # systemd would end a dashboard that is a part of the notice's unit
        on_sent()
        return True
    run = lambda: notice.no_sleep_main(env, lambda s: None, lambda: told(desk), show)  # noqa: E731
    assert run() == 0 and shown == []                                             # no report, no notice
    fails(desk, *tried(*FULL_CARD))
    assert run() == 0 and run() == 0 and shown == ["This PC couldn't go to sleep"]
    desk.clock += 60
    fails(desk, *tried(FROZEN[0], "Freezing user space processes aborted after 0.012 seconds (3 tasks refusing to freeze, wq_busy=0):"))
    for f in (desk.root / "var/lib/tgos/problems").glob("no-sleep-*"):
        os.utime(f, (desk.clock - ("213854" in f.name), ) * 2)
    assert run() == 0 and shown[1:] == ["Something woke this PC just as it was going to sleep"]


def test_another_cause_while_the_notice_is_on_the_screen_follows_when_that_is_closed(desk, tmp_path):
    """The path unit starts nothing while the notice's unit runs, and that waits for a click for hours."""
    shown = []

    def show(n, seconds, on_sent, on_open):
        on_sent()
        shown.append(n.body)
        if len(shown) == 1:                                                         # it is still open, and the person tries again
            desk.clock += 60
            fails(desk, *tried(FROZEN[0], "Freezing user space processes failed after 20.004 seconds (1 tasks refusing to freeze, wq_busy=0):"))
            for f in (desk.root / "var/lib/tgos/problems").glob("no-sleep-*"):
                os.utime(f, (desk.clock - ("213854" in f.name), ) * 2)
        return True
    fails(desk, *tried(*FULL_CARD))
    for env in ({"XDG_RUNTIME_DIR": str(tmp_path / "run")}, {}):                    # {}: no mark can be written, and it ends all the same
        shown.clear()
        assert notice.no_sleep_main(env, lambda s: None, lambda: told(desk), show) == 0
        assert ["enough room" in b for b in shown] == ([True, False] if env else [False])
    assert "stand still" in shown[0]


def test_a_desktop_that_does_not_answer_is_tried_again(desk):
    fails(desk, *tried(*FULL_CARD))
    tries = []
    assert notice.no_sleep_main({}, lambda s: None, lambda: told(desk), lambda *a, **k: tries.append(1) and False) == 0 and len(tries) == notice.TRIES


def test_a_crash_and_a_failed_sleep_are_told_apart(desk):
    """The login's notice about crashes does not take up the other, and the page lists both."""
    fails(desk, *tried(*FULL_CARD))
    folder = desk.root / "var/lib/tgos/problems"
    folder.chmod(0o755)
    assert notice.crashes(folder, lambda p: (json.loads(p.read_text()), "", "")) == []
    (p,), bad = problems.read_folder(folder, os.geteuid(), by_root=True)
    assert bad == [] and p.kind == "no_sleep" and "wasn't enough room" in problems.as_text(p)


# --- the units --------------------------------------------------------------------------------------------------------------------------------

def test_the_failure_of_the_sleep_starts_the_program_in_a_closed_box():
    drop_ins = list(SYSTEM.glob("systemd-*.service.d/*tgos-say-why.conf"))
    assert [d.parent.name for d in drop_ins] == ["systemd-suspend.service.d"] and lines_of(drop_ins[0]) == ["[Unit]", "OnFailure=tgos-no-sleep.service"]
    s = lines_of(SYSTEM / "tgos-no-sleep.service")
    of_a_start = {"RemainAfterExit=yes", "DefaultDependencies=no", "Conflicts=shutdown.target", "RefuseManualStop=yes"}      # this one runs again, in a running system
    assert sorted(s) == sorted({*BOX} - of_a_start | {"ExecStart=/usr/libexec/tgos/tgos-crash-report no-sleep", "TimeoutStartSec=30", "StateDirectory=tgos/problems", "RuntimeDirectory=tgos-no-sleep",
                                                      "RuntimeDirectoryPreserve=yes"})
    # nothing here waits longer than the unit's time: three questions, and the pauses between them
    assert 3 * 4.0 + 6 < 30


def test_the_notice_comes_while_the_desktop_runs():
    path, service = lines_of(USER / "tgos-no-sleep-notice.path"), lines_of(USER / "tgos-no-sleep-notice.service")
    assert path == ["[Unit]", "PartOf=graphical-session.target", "[Path]", "PathChanged=/run/tgos-no-sleep/new"]
    assert service == ["[Unit]", "PartOf=graphical-session.target", "After=graphical-session.target", "[Service]", "Type=simple", "ExecStart=/usr/bin/tgos-dashboard --no-sleep-notice"]
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-no-sleep-notice.path /usr/lib/systemd/user/graphical-session.target.wants/tgos-no-sleep-notice.path\n" in build and "graphical-session.target.wants/tgos-no-sleep-notice.service" not in build


def test_the_word_for_it_starts_the_notice(monkeypatch):
    ran = []
    monkeypatch.setattr(notice, "no_sleep_main", lambda: ran.append(1) or 0)
    assert parse_args(["--no-sleep-notice"]).no_sleep_notice and main(["--no-sleep-notice"]) == 0 and ran == [1]


def test_the_build_stops_where_systemd_says_it_in_other_words(desk):
    """The program knows by these words whether the PC slept, and it lets journalctl pick the lines."""
    build = (REPO / "image/build/build.sh").read_text()
    asked = re.search(r"for x in (.*); do\n  grep -qaF \"\$x\" /usr/lib/systemd/systemd-sleep", build)[1]
    texts = [a or b for a, b in re.findall(r"\"([^\"]*)\"|'([^']*)'", asked)]
    assert [t.replace("%s", "suspend").replace("%m", "Cannot allocate memory") for t in texts] == [BEGIN, FAILED, SLEPT]
    assert '[[ "$(journalctl --version)" == *+PCRE2* ]] || { echo ' in build


# --- the help page -----------------------------------------------------------------------------------------------------------------------------

HELP = (REPO / "docs/when-something-goes-wrong.md").read_text(encoding="utf-8")


def test_the_help_page_has_the_notices_own_words(desk):
    part = HELP[HELP.index('## "The PC doesn\'t go to sleep"'):]
    part = part[:part.index("\n## ", 5)]
    texts = " ".join([desk.prog.COULD_NOT, desk.prog.WOKEN, *(what for what, _ in desk.prog.SLEEPLESS.values())])
    quoted = re.findall(r'"([^"]+)"', part.partition("|---|---|")[2])
    assert len(quoted) == 5 and all(q in texts for q in quoted), quoted
    assert f'just as it was going to sleep" | {" ".join(desk.prog.SLEEPLESS["woken"][1])[:-1]} |' in part
    assert desk.prog.QUIET == 6 * 3600 and "after six hours at the earliest" in part
