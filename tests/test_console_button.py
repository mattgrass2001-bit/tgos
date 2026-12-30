"""Holding the center button of a controller for three seconds on the desktop (tgos.console.button). What the kernel makes of it, with a made-up controller: evidence/console-mode."""
import inspect
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest

from test_console_shell import Pc, unit
from test_pad import A, CENTER, DROPPED, HOME, KEY, Room
from tgos.console import button as B
from tgos.console import shell

REPO = Path(__file__).resolve().parents[1]


class Desk(Room):
    """The controllers of a desktop whose PC is not locked. `opened`: how often console mode was asked for."""

    def __init__(self, count=1, locked=False, takes=True):
        super().__init__(count)
        self.opened, self.asked, self.notices = 0, [], []
        self.buttons = B.Buttons(self, self, self.opens, lambda: self.now, self.mask, shows=lambda rest: self.notices.append(round(rest, 3)), hides=lambda seconds: self.notices.append(f"after {seconds:.2f}"))
        self.takes = takes
        if not locked:
            assert self.buttons.lock(False)
            self.buttons.scan()

    def opens(self): self.opened += 1

    def mask(self, fd, keys, axes):
        self.asked.append((keys, axes))
        return self.takes

    def tell(self, n, *events):
        """The controller says it, and we read it."""
        self.only(n, *events)
        self.buttons.read(f"/dev/input/event{n}")

    def only(self, n, *events):
        for kind, code, value in events:
            if kind == KEY:
                (self.is_[f"event{n}"].down.add if value else self.is_[f"event{n}"].down.discard)(code)
        os.write(self.ends[n], b"".join(self.EVENT.pack(0, 0, *e) for e in events))

    def goes_on(self, seconds):
        """The time passes as in the program: it wakes up when there is something to do."""
        end = self.now + seconds
        while (wait := self.buttons.wait()) != B.NEVER and self.now + wait <= end:
            self.now += wait
            self.buttons.held()
        self.now = end


DOWN, UP = (KEY, CENTER, 1), (KEY, CENTER, 0)


def test_console_mode_opens_after_three_seconds_and_once():
    desk = Desk()
    desk.tell(0, DOWN)
    desk.goes_on(2.99)
    assert desk.opened == 0
    desk.goes_on(0.01)
    assert desk.opened == 1
    desk.tell(0, (KEY, CENTER, 2))                      # a button that repeats
    desk.goes_on(60)
    assert desk.opened == 1 and desk.buttons.wait() == B.NEVER                 # nothing more until it is let go, and nobody has to wake up for it
    desk.tell(0, UP)
    desk.tell(0, DOWN)
    desk.goes_on(3)
    assert desk.opened == 2


def test_the_notice_comes_after_half_a_second_and_goes_when_the_button_is_let_go():
    desk = Desk()
    desk.tell(0, DOWN)
    desk.goes_on(0.49)
    desk.tell(0, UP)                                    # a press that is meant for Steam
    assert desk.notices == []
    desk.tell(0, DOWN)
    desk.goes_on(0.5)
    assert desk.notices == [2.5]
    desk.goes_on(1.6)
    desk.tell(0, UP)
    assert desk.notices == [2.5, "after 2.10"] and desk.opened == 0
    desk.goes_on(1)
    desk.tell(0, DOWN)
    desk.goes_on(3)
    desk.tell(0, UP)
    assert desk.notices == [2.5, "after 2.10", 2.5] and desk.opened == 1        # a full one is not taken away: the ring of console mode comes over it


def test_the_notice_goes_with_the_controller_and_with_the_lock_and_begins_anew_when_events_were_lost():
    desk = Desk(2)
    desk.tell(0, DOWN)
    desk.goes_on(1)
    os.close(desk.ends[0])
    desk.buttons.read("/dev/input/event0")
    assert desk.notices == [2.5, "after 1.00"]
    desk.tell(1, DOWN)
    desk.goes_on(1)
    desk.tell(1, DROPPED)
    desk.goes_on(0.5)
    assert desk.notices[2:] == [2.5, "after 1.00", 2.5]
    desk.buttons.lock(True)
    assert desk.notices[5:] == ["after 0.50"] and not desk.buttons.told


def test_a_controller_that_the_system_shows_twice_has_one_notice():
    desk = Desk(2)
    desk.tell(0, DOWN)
    desk.goes_on(0.01)
    desk.tell(1, DOWN)
    desk.goes_on(1)
    desk.tell(0, UP)
    assert desk.notices == [2.5]
    desk.tell(1, UP)
    assert desk.notices == [2.5, "after 1.00"]


@pytest.mark.parametrize("seconds", [0.08, 0.5, 2, 2.9])
def test_a_shorter_press_does_nothing(seconds):
    desk = Desk()
    for _ in range(3):                                  # and several of them are not one long one
        desk.tell(0, DOWN)
        desk.goes_on(seconds)
        desk.tell(0, UP)
        desk.goes_on(0.05)
    assert desk.opened == 0 and desk.buttons.wait() == B.NEVER


def test_only_the_center_button_is_asked_for():
    desk = Desk()
    assert desk.asked == [({CENTER, HOME}, set())]
    desk.tell(0, (KEY, A, 1), (3, 0, 32767))            # what was on its way already when the kernel was told
    desk.goes_on(9)
    assert desk.opened == 0


def test_a_kernel_that_would_hand_over_everything_leaves_the_controller_closed():
    desk = Desk(takes=False)
    assert not desk.devices and not desk.buttons.codes


def test_the_clock_stands_still_while_the_pc_sleeps():
    """A button that is held while the PC goes to sleep would have been held for hours after it wakes up."""
    for what in (B.Buttons, B.serve):
        assert inspect.signature(what).parameters["clock"].default is time.monotonic
    assert time.get_clock_info("monotonic").implementation == "clock_gettime(CLOCK_MONOTONIC)"          # clock_gettime(2): it does not count the time in suspend; CLOCK_BOOTTIME does


def test_a_controller_that_the_system_shows_twice_opens_once():
    """Steam's own controller says the same press a moment later."""
    desk = Desk(2)
    desk.tell(0, DOWN)
    desk.goes_on(0.01)
    desk.tell(1, DOWN)
    desk.goes_on(30)
    assert desk.opened == 1
    desk.tell(0, UP)
    desk.goes_on(30)                                    # the copy is let go a little later
    desk.tell(1, UP)
    assert desk.opened == 1 and not desk.buttons.spent


def test_one_that_was_let_go_unnoticed_does_not_open_anything():
    """The word of the kernel counts: is it down now?"""
    desk = Desk()
    desk.tell(0, DOWN)
    desk.is_["event0"].down.clear()
    desk.goes_on(9)
    assert desk.opened == 0 and desk.buttons.wait() == B.NEVER
    desk.tell(0, DOWN)
    desk.goes_on(1)
    desk.now += 2
    desk.only(0, UP)                                    # it waits to be read when the three seconds are over
    desk.only(0, DOWN)
    desk.buttons.held()
    assert desk.opened == 0
    desk.goes_on(3)
    assert desk.opened == 1


def test_when_the_kernel_dropped_events_the_time_begins_anew():
    desk = Desk()
    desk.tell(0, DOWN)
    desk.goes_on(2)
    desk.tell(0, DROPPED)
    desk.goes_on(2)
    assert desk.opened == 0
    desk.goes_on(1)
    assert desk.opened == 1
    desk.tell(0, DROPPED)
    desk.goes_on(30)
    assert desk.opened == 1                             # it has had its answer
    desk.is_["event0"].down.clear()
    desk.tell(0, DROPPED)
    assert not desk.buttons.since and not desk.buttons.spent


def test_a_controller_that_goes_away_while_it_is_held_opens_nothing():
    desk = Desk(2)
    desk.tell(0, DOWN)
    desk.goes_on(2)
    os.close(desk.ends[0])
    desk.buttons.read("/dev/input/event0")
    desk.goes_on(9)
    assert desk.opened == 0 and set(desk.buttons.codes) == {"/dev/input/event1"} == set(desk.devices)
    desk.tell(1, DOWN)
    desk.close("/dev/input/event1")                     # the look for controllers finds it gone first
    desk.buttons.scan()
    desk.goes_on(9)
    assert desk.opened == 0 and not desk.buttons.codes and not desk.buttons.since


def test_a_controller_that_comes_later_counts_and_one_that_is_held_when_it_comes_does_not():
    desk = Desk(0)
    desk.plug(0)
    desk.is_["event0"].down.add(CENTER)
    desk.buttons.scan()
    desk.goes_on(9)
    desk.tell(0, UP)
    assert desk.opened == 0
    desk.tell(0, DOWN)
    desk.goes_on(3)
    assert desk.opened == 1


def test_nothing_is_open_while_the_pc_is_locked_and_a_lock_ends_what_is_held():
    desk = Desk(locked=True)
    desk.buttons.scan()
    assert desk.scans == 0 and not desk.buttons.codes
    assert desk.buttons.lock(False)
    desk.buttons.scan()
    desk.tell(0, DOWN)
    desk.goes_on(2)
    assert not desk.buttons.lock(True)
    assert not desk.devices and not desk.buttons.codes
    desk.goes_on(9)
    assert desk.opened == 0 and desk.buttons.wait() == B.NEVER


# --- whether it opens ----------------------------------------------------------------------------------------------------------------------------------------------------

class Session:
    """What the session bus and systemd's logind say."""

    def __init__(self, locked=False, front=True, ends=False):
        self.says, self.front, self.ends, self.notice = locked, front, ends, None

    def locked(self): return self.says
    def in_front(self): return self.front
    def show(self, rest): self.notice = rest
    def leave(self): self.notice = None

    def hide(self):
        was, self.notice = self.notice, None
        return was is not None

    def yes(self, *what):
        assert what == B.SESSION_ENDS
        return self.ends


@pytest.fixture
def pc(monkeypatch, tmp_path):
    return Pc(monkeypatch, tmp_path, **{shell.UNIT: "inactive"})


def starts(pc):
    return [argv for argv in pc.ran if "start" in argv]


@pytest.mark.parametrize("mode", ["inactive", "failed"])
@pytest.mark.parametrize("ends", [False, None])
def test_the_persons_systemd_starts_console_mode(pc, mode, ends, capsys):
    pc.units[shell.UNIT] = mode
    B.opens(Session(ends=ends))
    assert starts(pc) == [["systemctl", "--user", "start", "--no-block", "tgos-console-mode.service"]] and "console mode opens" in capsys.readouterr().err


@pytest.mark.parametrize("session, units, why", [
    (Session(locked=True), {}, "locked"), (Session(locked=None), {}, "locked"), (Session(front=False), {}, "another person"), (Session(ends=True), {}, "it ends"),
    *((Session(), {shell.SESSION: is_}, "it ends") for is_ in ("deactivating", "inactive", "")),
    *((Session(), {shell.UNIT: is_}, "console mode is open") for is_ in ("activating", "active", "deactivating", ""))])
def test_and_when_nothing_opens(pc, session, units, why, capsys):
    pc.units |= units
    B.shows(session, 2.5)
    assert session.notice is None                       # and then there's no notice that says so
    B.hides(session, 1.2)
    assert capsys.readouterr().err == ""
    session.show(2.5)                                   # it was locked since then
    B.opens(session)
    assert starts(pc) == [] and session.notice is None and why in capsys.readouterr().err


def test_a_button_that_is_let_go_too_early_is_written_down(pc, capsys):
    session = Session()
    B.shows(session, 2.5)
    assert session.notice == 2.5
    B.hides(session, 2.13)
    assert session.notice is None and capsys.readouterr().err == "the center button was let go after 2.1 seconds: nothing opens, it takes 3\n"


def test_the_notice_goes_when_systemd_refuses(pc, monkeypatch):
    monkeypatch.setattr(B, "systemctl", lambda *a: (1, "no"))
    session = Session()
    session.show(2.5)
    B.opens(session)
    assert session.notice is None


def test_a_notice_that_has_led_to_console_mode_is_not_ours_anymore(pc, monkeypatch, capsys):
    """Console mode has notices of its own, which count from 1 again. The next long hold is for its switcher: it closed whatever had our old number then."""
    bus, told = object.__new__(B.Bus), []
    monkeypatch.setattr(bus, "tell", lambda what, *rest, **more: told.append((what, *rest)) or 1, raising=False)
    for name in "locked", "in_front", "yes":
        monkeypatch.setattr(bus, name, getattr(Session(), name), raising=False)
    B.shows(bus, 2.5)
    assert [t[0] for t in told] == ["Notify"] and told[0][-1] == 0, "how long it stays is the look's"
    bus.asked, bus.number = 0, 7                        # the answer is there
    B.opens(bus)
    pc.units[shell.UNIT] = "active"
    capsys.readouterr()
    B.shows(bus, 2.5)
    B.hides(bus, 0.9)
    assert [t[0] for t in told] == ["Notify"] and capsys.readouterr().err == ""


def test_not_while_a_sign_in_leads_to_console_mode(pc):
    shell.first().touch()
    B.opens(Session())
    assert starts(pc) == []


# --- the program ---------------------------------------------------------------------------------------------------------------------------------------------------------

class Lock(Session):
    """A session bus that speaks through a pipe."""

    def __init__(self, says):
        super().__init__(says)
        self.out, self.into = os.pipe2(os.O_NONBLOCK)
        self.questions = 0

    def fileno(self): return self.out

    def locked(self):
        self.questions += 1
        return self.says

    def news(self):
        try:
            return bool(os.read(self.out, 99))
        except BlockingIOError:
            return False

    def becomes(self, locked):
        self.says = locked
        os.write(self.into, b"x")


@pytest.fixture
def program(monkeypatch):
    """serve() itself, fifty times as fast, until the test is over."""
    for name, seconds in (("HOLD", 0.1), ("SHOWS", 0.02), ("SOON", 0.003), ("LATER", 0.04), ("ASKS_AGAIN", 0.2), ("LOOKS_AGAIN", 0.3)):
        monkeypatch.setattr(B, name, seconds)
    ends = []

    def run(desk, bus, sees=None):
        on, turns, wrong = [True], [], []
        desk.buttons = B.Buttons(desk, desk, desk.opens, masks=desk.mask)

        def main():
            try:
                B.serve(bus, desk.buttons, sees, going=lambda: turns.append(time.monotonic()) or on[0])
            except BaseException as e:  # noqa: BLE001 - told below
                wrong.append(e)
        thread = threading.Thread(target=main, daemon=True)
        thread.start()
        ends.append(lambda: (on.clear(), on.append(False), os.write(bus.into, b"x"), thread.join(5), wrong))
        return turns
    yield run
    for end in ends:
        *_, wrong = end()
        assert not wrong, wrong


def until(what, seconds=5.0):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not come"
        time.sleep(0.002)


def test_the_program_opens_controllers_only_while_the_pc_is_not_locked(program):
    desk, bus = Desk(0, locked=True), Lock(True)
    there, into = os.pipe2(os.O_NONBLOCK)
    program(desk, bus, there)
    time.sleep(0.5)
    assert desk.scans == 0 and bus.questions == 1           # it does not ask again: the lock speaks
    desk.plug(0)
    bus.becomes(False)
    until(lambda: desk.buttons.codes)
    desk.only(0, DOWN)
    until(lambda: desk.opened)
    bus.becomes(True)
    until(lambda: not desk.devices)
    bus.becomes(False)
    until(lambda: desk.scans == 2)


def test_it_asks_again_when_nobody_says_whether_the_pc_is_locked(program):
    desk, bus = Desk(0, locked=True), Lock(None)
    program(desk, bus)
    until(lambda: bus.questions >= 3)
    assert desk.scans == 0
    desk.plug(0)
    bus.says = False
    until(lambda: desk.buttons.codes)


def test_nothing_wakes_it_while_nothing_happens(program):
    desk, bus = Desk(1, locked=True), Lock(False)
    there, into = os.pipe2(os.O_NONBLOCK)
    turns = program(desk, bus, there)
    until(lambda: desk.buttons.codes)
    time.sleep(0.1)
    before = len(turns)
    time.sleep(1)
    assert len(turns) == before
    desk.plug(1)
    os.write(into, b"x")                                    # something was plugged in
    until(lambda: len(desk.buttons.codes) == 2)
    until(lambda: desk.scans == 3)                          # and once more, for a udev that was slower
    before = len(turns)
    time.sleep(0.5)
    assert len(turns) == before


def test_without_a_folder_to_watch_it_looks_now_and_then(program):
    desk, bus = Desk(0, locked=True), Lock(False)
    program(desk, bus)
    until(lambda: desk.scans >= 1)
    desk.plug(0)
    until(lambda: desk.buttons.codes)


def test_the_folder_of_the_devices_is_watched(tmp_path):
    fd = B.eye(tmp_path)
    try:
        for change in (lambda: (tmp_path / "event7").touch(), lambda: (tmp_path / "event7").chmod(0o600), (tmp_path / "event7").unlink):
            with pytest.raises(BlockingIOError):
                os.read(fd, 4096)
            change()
            assert os.read(fd, 4096)
    finally:
        os.close(fd)
    assert B.eye(tmp_path / "gone") is None


@pytest.mark.parametrize("taken, state, given", [(True, "failed", True), (True, "inactive", True), (True, "active", False), (True, "activating", False), (True, "deactivating", False), (False, "inactive", False)])
def test_a_center_button_that_console_mode_left_with_another_code_gets_its_own_back(monkeypatch, taken, state, given):
    """Everything that gives it back may have been killed together with console mode, for example with the whole session. While console mode is open it is left alone."""
    done = []
    monkeypatch.setattr(B.own, "taken", lambda fd: taken)
    monkeypatch.setattr(B.own, "give", done.append)
    monkeypatch.setattr(B, "state", lambda unit: state)
    desk = Desk(0)
    desk.buttons.comes = B.comes
    desk.plug(0)
    desk.buttons.scan()
    assert done == [desk.devices["/dev/input/event0"][0]] * given and len(desk.asked) == 1


# --- its unit ------------------------------------------------------------------------------------------------------------------------------------------------------------

def test_its_unit():
    its, other = unit("tgos-console-button.service"), unit("tgos-console.service")
    assert its["ExecStart"] == ["@LIBEXECDIR@/tgos/tgos-console-button"] and its["ConditionUser"] == ["!@system"] and its["PartOf"] == [shell.SESSION] == its["After"]
    assert its["Restart"] == ["on-failure"] and int(its["StartLimitBurst"][0]) <= 5 and int(its["StartLimitIntervalSec"][0]) > int(its["StartLimitBurst"][0]) * int(its["RestartSec"][0])       # else the limit is never reached
    assert its["NoNewPrivileges"] == other["NoNewPrivileges"] and its["RestrictAddressFamilies"] == ["AF_UNIX"] and "WantedBy" not in its
    for file in (REPO / "packaging/console").glob("*.service"):
        assert file.name == "tgos-console-button.service" or "tgos-console-button" not in file.read_text(), "nothing depends on it"


def test_it_loads_no_glib():
    """GLib and Python's modules for it take more memory than all the rest."""
    done = subprocess.run([os.sys.executable, "-c", "import sys, tgos.console.button; print(*sys.modules)"], capture_output=True, text=True, env=os.environ | {"PYTHONPATH": str(REPO / "src")}, check=True)
    loaded = set(done.stdout.split())
    assert "tgos.console.devices" in loaded and not loaded & {"gi", "tgos.console.pad", "tgos.console.facts", "tgos.console.library"}
