"""D-475: a PC on AC power doesn't go to sleep by itself while a game is open or while it downloads, copies or computes.

image/files/usr/libexec/tgos/tgos-stay-awake runs as the user unit tgos-stay-awake.service. These tests run it with made-up /proc and /sys folders, a made-up clock and a stand-in for Plasma's list.
What Plasma's own power service does with the entry was tried with the programs of the base (evidence/fixes/stay-awake/README.md).
"""
from __future__ import annotations

import configparser
import importlib.machinery
import importlib.util
import random
import re
import signal
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRAM = REPO / "image/files/usr/libexec/tgos/tgos-stay-awake"
UNIT = REPO / "image/files/usr/lib/systemd/user/tgos-stay-awake.service"
SLICE = "user.slice/user-1000.slice/user@1000.service/app.slice"
GAME = "app-steam-app236390-4711.scope"
HELD, FREE = "TGOS asks Plasma to keep this PC awake", "This PC may go to sleep by itself"
MB = 1_000_000


class Plasma:
    """Plasma's list: `owner` is its program on the bus, empty when none is there. Each change makes Plasma count its times for the screen anew, so they are counted here."""

    def __init__(self):
        self.owner, self.entries, self.changes, self.held, self.battery = ":1.7", 0, 0, None, False

    def on_battery(self):
        return self.battery

    def hold(self):
        if self.owner and self.held != self.owner:
            self.held = self.owner; self.entries += 1; self.changes += 1
        return bool(self.owner)

    def release(self, limit=None):
        if self.held and self.held == self.owner:
            self.entries -= 1; self.changes += 1
        self.held = None


class Pc:
    """A PC of 16 processor cores that is only switched on: a chat, a few pages and the desktop's own programs."""

    def __init__(self, tmp, m, monkeypatch):
        self.m, self.proc, self.sys, self.clock, self.work, self.plasma, self.said = m, tmp / "proc", tmp / "sys", 1000.0, m.Work(), Plasma(), FREE
        self.does = {"net": 5_000.0, "disk": 100_000.0, "cpu": 0.2}                                                 # each second
        self.has, self.swapped, self.back, self.waited = {"rx": 7e9, "disk": 5e9, "cpu": 900.0}, 0.0, 0.0, 44444     # swapped, back: pages that went into the swap and came back; waited: for a disk, which is no work of the processors
        self.kernels = 0.0                                                                                          # seconds of a processor in the kernel and its interrupts
        self.proc.mkdir(parents=True); (self.sys / "class/net").mkdir(parents=True)
        self.apps = self.sys / "fs/cgroup" / SLICE; self.apps.mkdir(parents=True)
        self.device("eth0"); self.device("lo", real=False)
        monkeypatch.setattr(m, "PROC", self.proc); monkeypatch.setattr(m, "SYS", self.sys); monkeypatch.setattr(m.time, "monotonic", lambda: self.clock)
        self.write(); self.look()

    def device(self, name, real=True):
        d = self.sys / "class/net" / name; (d / "statistics").mkdir(parents=True)
        if real:
            (d / "device").mkdir()
        for way in ("rx", "tx"):
            (d / f"statistics/{way}_bytes").write_text("0\n")

    def write(self):
        (self.sys / "class/net/eth0/statistics/rx_bytes").write_text(f"{int(self.has['rx'])}\n")
        (self.proc / "vmstat").write_text(f"nr_free_pages 5\npgpgin {int(self.has['disk']) // 2048 + int(self.back) * 4}\npgpgout {int(self.has['disk']) // 2048 + int(self.swapped) * 4}\npswpin {int(self.back)}\npswpout {int(self.swapped)}\n")
        ticks = int(self.has["cpu"] * 100)
        (self.proc / "stat").write_text(f"cpu  {ticks - 3} 1 {1 + int(self.kernels * 60)} {int(self.clock * 1600)} {int(self.waited)} {1 + int(self.kernels * 20)} {int(self.kernels * 20)} 0 55 0\ncpu0 1 2 3 4 5 6 7 0 0 0\nintr 5\n")

    def look(self):
        self.said = self.m.one_look(self.work, self.plasma, self.said)

    def passes(self, minutes, **does):
        """So many minutes, each with one look; whether the sleep was held off after each."""
        self.does |= does; held = []
        for _ in range(minutes):
            self.clock += 60; self.waited += 6000
            for name, kind in (("rx", "net"), ("disk", "disk"), ("cpu", "cpu")):
                self.has[name] += self.does[kind] * 60
            self.write(); self.look(); held.append(self.plasma.entries == 1)
        return held

    def game(self, populated=1, name=GAME):
        (self.apps / name).mkdir(exist_ok=True); (self.apps / name / "cgroup.events").write_text(f"populated {populated}\nfrozen 0\n")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.dont_write_bytecode", True)
    loader = importlib.machinery.SourceFileLoader("tgos_stay_awake", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_stay_awake", loader))
    loader.exec_module(m)
    assert (m.PROC, m.SYS) == (Path("/proc"), Path("/sys"))                                                         # the real places, before they are replaced
    return Pc(tmp_path, m, monkeypatch)


def test_a_pc_that_is_only_switched_on_may_sleep(pc, capsys):
    assert pc.passes(120) == [False] * 120 and pc.plasma.changes == 0 and capsys.readouterr().out == ""


@pytest.mark.parametrize("work, what", [({"net": 60_000}, "the network"), ({"net": 50 * MB}, "the network"), ({"disk": 2 * MB}, "the disks"), ({"cpu": 1.0}, "the processors")],
                         ids=("a download on a slow line", "a fast download", "files are unpacked", "shaders are prepared"))
def test_a_pc_at_work_stays_awake_and_may_sleep_again_soon_after_it(pc, capsys, work, what):
    held = pc.passes(300, **work)
    assert held[10:] == [True] * 290
    assert f"{HELD}: {what} " in capsys.readouterr().out
    after = pc.passes(60, net=5_000, disk=100_000, cpu=0.2)
    assert after[0] and after[11:] == [False] * 49 and pc.plasma.changes == 2 and capsys.readouterr().out.splitlines() == [FREE]


def test_a_download_that_stops_for_some_minutes_is_still_one(pc):
    """A server that is busy, or Steam that unpacks what it has. Fifteen minutes without input may have passed long ago."""
    pc.passes(30, net=20 * MB)
    for _ in range(10):
        assert pc.passes(5, net=0) == [True] * 5 and pc.passes(5, net=20 * MB) == [True] * 5
    assert pc.plasma.changes == 1


# A job of two or three minutes every 5 minutes is work for half of the time, so these two aren't asked together.
SHARES = {"in a minute": (1,), "over two looks": (0.4, 0.6), "in two minutes": (0.2, 0.45, 0.35), "in three minutes": (0.15, 0.35, 0.35, 0.15)}
NOW_AND_THEN = [pytest.param(every, shares, id=f"{how}-{every}") for how, shares in SHARES.items() for every in (5, 12, 15, 20, 24) if len(shares) <= 2 or every >= 12]


@pytest.mark.parametrize("every, shares", NOW_AND_THEN)
@pytest.mark.parametrize("job", ({"net": 300_000}, {"net": 5 * MB}, {"disk": 60 * MB}, {"cpu": 14.0}), ids=("a page with pictures", "a large mail", "a look through the disk", "a minute of computing"))
def test_a_small_job_now_and_then_does_not_keep_it_awake(pc, every, job, shares):
    """With the ten minutes that are looked back and Plasma's fifteen, one such job every 24 minutes would keep it awake for good. And each change of the list makes Plasma count its minutes for the dark screen anew."""
    for _ in range(20):
        for share in shares:
            pc.passes(1, **{kind: much * share for kind, much in job.items()})
        pc.passes(every - len(shares), net=5_000, disk=100_000, cpu=0.2)
    assert pc.plasma.changes == 0


@pytest.mark.parametrize("every", (2, 3, 4, 5, 6))
@pytest.mark.parametrize("first", (0, 20))
def test_a_job_every_few_minutes_does_not_change_the_list_all_the_time(pc, every, first):
    """A cloud that is synchronized, 12 MB each time, alone and after a download."""
    pc.passes(first, net=MB); changes = pc.plasma.changes
    for _ in range(100):
        pc.passes(1, net=200_000); pc.passes(every - 1, net=5_000)
    assert pc.plasma.changes - changes <= 1


def test_the_journal_names_the_work_that_keeps_it_awake_now(pc, capsys):
    """The help page sends people to its last line."""
    pc.passes(30, net=5 * MB); pc.passes(60, net=5_000, cpu=1.0)
    assert capsys.readouterr().out.splitlines() == [f"{HELD}: the network is at work", f"{HELD}: the processors are at work"] and pc.plasma.changes == 1


def test_work_that_goes_up_and_down_around_the_bound_changes_little(pc):
    rng = random.Random(7)
    for _ in range(144):
        pc.passes(10, cpu=0.55 + rng.uniform(-0.1, 0.1))
    assert pc.plasma.changes <= 8                                                  # in 24 hours


@pytest.mark.parametrize("load, minutes", ((0.2, 10), (0.36, 10), (0.4, 40), (0.49, 40)))
def test_a_little_in_the_background_does_not_keep_a_pc_awake_that_somebody_has_used(pc, load, minutes):
    """A browser with some pages, a chat and a moving wallpaper. Three quarters of a bound are enough to stay awake, and once that lasted for good."""
    pc.passes(30, cpu=1.5, net=MB)
    held = pc.passes(600, cpu=load, net=5_000)
    assert held[0] and held.index(False) <= minutes and not any(held[held.index(False):]) and pc.plasma.changes == 2


def test_work_that_is_enough_only_now_and_then_changes_the_list_seldom(pc):
    for _ in range(36):
        pc.passes(10, cpu=1.0); pc.passes(10, cpu=0.4)
    assert pc.plasma.changes == 1


def test_the_bound_is_half_of_a_core_and_a_look_that_comes_late_changes_nothing(pc):
    """A look takes some time itself, so ten of them are a little more than ten minutes."""
    for _ in range(30):
        pc.clock += 0.05
        held = pc.passes(1, cpu=0.51)
    assert held == [True]


@pytest.mark.parametrize("way", ("swapped", "back"))
def test_what_goes_into_the_swap_and_comes_back_is_no_work_of_the_disks(pc, way):
    """It lies in the memory, packed, and the kernel counts it among what was written to disks and read from them."""
    for _ in range(30):
        setattr(pc, way, getattr(pc, way) + 60 * 2 * MB / 4096)
        assert pc.passes(1) == [False]


@pytest.mark.parametrize("does, works", (({"net": 48_000}, False), ({"net": 52_000}, True), ({"disk": 0.97 * MB}, False), ({"disk": 1.03 * MB}, True), ({"cpu": 0.48}, False), ({"cpu": 0.52}, True)))
def test_what_is_work_begins_where_the_records_say(pc, does, works):
    """D-475: 30 MB over the network, 600 MB of the disks or five minutes of one processor core in ten minutes."""
    assert pc.passes(40, **does)[-1] is works


def test_what_is_sent_is_work_too(pc):
    """A video goes up to a cloud."""
    for n in range(30):
        (pc.sys / "class/net/eth0/statistics/tx_bytes").write_text(f"{(n + 1) * 60 * 200_000}\n")
        held = pc.passes(1)
    assert held == [True]


def test_the_kernels_own_time_is_work_too(pc):
    """A disk that is encrypted, or a file system that checks itself."""
    for _ in range(30):
        pc.kernels += 60
        held = pc.passes(1)
    assert held == [True]


def test_one_large_mail_now_and_then_does_not_hold_what_a_download_began(pc):
    """To stay awake two of the ten minutes have to have their part."""
    assert pc.passes(30, net=5 * MB)[-1]
    for _ in range(12):
        pc.passes(1, net=MB); held = pc.passes(9, net=5_000)
    assert held == [False] * 9


def test_it_looks_once_a_minute(pc, monkeypatch):
    waits = []
    monkeypatch.setattr(pc.m, "Plasma", Plasma)
    monkeypatch.setattr(pc.m.time, "sleep", lambda s: waits.append(s) if len(waits) < 3 else (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        pc.m.main()
    assert waits == [60] * 3


def test_a_game_that_is_open_keeps_it_awake_whatever_it_does(pc, capsys):
    """Behind the locked screen a game can do next to nothing, and its login queue goes on."""
    pc.game()
    assert pc.passes(200) == [True] * 200 and f"{HELD}: a game is open" in capsys.readouterr().out
    pc.game(populated=0)
    assert pc.passes(3) == [False] * 3 and pc.plasma.changes == 2


def test_a_quiet_game_of_somebody_else_who_is_logged_in_keeps_it_awake(pc):
    """The PC goes to sleep for both, and it is this person's Plasma that decides (NB-72)."""
    pc.apps = pc.sys / "fs/cgroup/user.slice/user-1001.slice/user@1001.service/app.slice"; pc.apps.mkdir(parents=True)
    pc.game()
    assert pc.passes(200) == [True] * 200
    pc.game(populated=0)
    assert pc.passes(3) == [False] * 3 and pc.plasma.changes == 2


def test_after_a_game_its_own_work_does_not_count_any_more(pc):
    pc.game(); pc.passes(60, cpu=3.0, net=MB, disk=5 * MB); pc.game(populated=0)
    assert pc.passes(30, cpu=0.2, net=5_000, disk=100_000) == [False] * 30


def test_a_download_beside_a_game_goes_on_after_it(pc):
    """The minutes until it is seen again are fewer than Plasma's fifteen."""
    pc.game(); pc.passes(60, net=10 * MB); pc.game(populated=0)
    assert True in pc.passes(6)


@pytest.mark.parametrize("name", ("app-steam@autostart.service", "app-org.mozilla.firefox@1f.service", "app-steam-app570-3.scope.d", "x-app-steam-app570-3.scope"))
def test_steam_itself_and_other_programs_are_no_game(pc, name):
    pc.game(name=name)
    assert pc.passes(20) == [False] * 20


def test_plasma_started_again_gets_the_entry_again(pc):
    pc.game(); pc.passes(3)
    pc.plasma.owner, pc.plasma.entries = "", 0
    assert pc.passes(2) == [False, False]
    pc.plasma.owner = ":1.99"
    assert pc.passes(3) == [True] * 3


def test_on_battery_it_saves_the_battery(pc, capsys):
    """The charger is pulled out during a game and put in again."""
    pc.game()
    assert pc.passes(2) == [True] * 2
    pc.plasma.battery = True
    assert pc.passes(2) == [False] * 2
    pc.plasma.battery = False
    assert pc.passes(2) == [True] * 2 and capsys.readouterr().out.splitlines() == [f"{HELD}: a game is open", FREE, f"{HELD}: a game is open"]


class Bus:
    """The two buses, with Plasma's program (OWNER) and UPower. LATE: the next call is answered after more than five seconds, as when the memory is short: whoever waits for five gets an error, and it is done all the same."""

    def __init__(self):
        self.owner, self.entries, self.last, self.late, self.battery, self.calls = ":1.7", {}, 0, False, False, []

    def call_sync(self, name, path, interface, method, given, kind, flags, limit, cancel):
        self.calls.append((name, method, given[1]))
        assert (path, interface, given[1][:2]) in (("/org/freedesktop/DBus", "org.freedesktop.DBus", ("org.freedesktop.PowerManagement.Inhibit",)),
                                                   ("/org/freedesktop/UPower", "org.freedesktop.DBus.Properties", ("org.freedesktop.UPower", "OnBattery")),
                                                   ("/org/freedesktop/PowerManagement/Inhibit", "org.freedesktop.PowerManagement.Inhibit", given[1][:2]))          # the names that Plasma and UPower have on the bus
        if method == "GetNameOwner":
            return self.answers(limit, self.owner) if self.owner else self.fails("org.freedesktop.DBus.Error.NameHasNoOwner: no such name")
        if name == "org.freedesktop.UPower":
            return self.answers(limit, self.battery) if self.battery is not None else self.fails("org.freedesktop.DBus.Error.ServiceUnknown: not there")
        if name not in (self.owner, "org.freedesktop.PowerManagement.Inhibit"):
            return self.fails("org.freedesktop.DBus.Error.NameHasNoOwner: gone")
        if method == "Inhibit":
            assert given == ("(ss)", ("TGOS", "A game is open or this PC is still working"))
            self.last += 1; self.entries[self.last] = name
            return self.answers(limit, self.last)
        assert method == "UnInhibit" and given[0] == "(u)"
        del self.entries[given[1][0]]
        return self.answers(limit)

    def answers(self, limit, *values):
        late, self.late = self.late, False
        return self.fails("Timeout was reached") if late and limit < 2**31 - 1 else types.SimpleNamespace(unpack=lambda: values)

    def fails(self, words):
        error = Broken(words); error.message = words
        raise error


class Broken(Exception):
    pass


@pytest.fixture(autouse=True)
def sigterm():
    """main() sets what happens at SIGTERM."""
    yield
    signal.signal(signal.SIGTERM, signal.SIG_DFL)


@pytest.fixture
def plasma(pc, monkeypatch):
    bus = Bus()
    gio = types.SimpleNamespace(BusType=types.SimpleNamespace(SESSION=1, SYSTEM=2), bus_get_sync=lambda kind: bus, DBusCallFlags=types.SimpleNamespace(NO_AUTO_START=1))
    monkeypatch.setitem(sys.modules, "gi", types.ModuleType("gi"))
    monkeypatch.setitem(sys.modules, "gi.repository", types.SimpleNamespace(Gio=gio, GLib=types.SimpleNamespace(Error=Broken, Variant=lambda kind, args: (kind, args))))
    return pc.m.Plasma(), bus


def test_one_entry_is_made_and_taken_back(plasma):
    p, bus = plasma
    assert [p.hold(), p.hold(), p.hold()] == [True] * 3 and list(bus.entries) == [1]
    p.release(); p.release()
    assert not bus.entries and [c[1] for c in bus.calls].count("UnInhibit") == 1


@pytest.mark.parametrize("when", ("it is made", "it is taken back"))
def test_an_answer_that_comes_late_leaves_no_entry_behind(plasma, when):
    """Plasma works through a call also when nobody waits for its answer anymore. With a limit of five seconds the PC never slept again then."""
    p, bus = plasma
    ask = bus.call_sync

    def slow(*call):
        bus.late = call[3] == ("Inhibit" if when == "it is made" else "UnInhibit")
        return ask(*call)
    bus.call_sync = slow
    p.hold(); p.hold(); p.release()
    assert not bus.entries


def test_the_bus_itself_answers_late_when_the_game_ends(plasma):
    p, bus = plasma
    p.hold(); bus.late = True; p.release()
    assert not bus.entries


def test_the_entry_goes_to_the_program_that_was_asked_for(plasma):
    """Plasma's program starts anew between the two questions: an entry at the new one that nobody knows of would stay."""
    p, bus = plasma
    ask = bus.call_sync

    def restarted(*call):
        if call[3] == "Inhibit" and bus.owner == ":1.7":
            bus.owner = ":1.9"
        return ask(*call)
    bus.call_sync = restarted
    assert not p.hold() and not bus.entries
    assert p.hold() and list(bus.entries.values()) == [":1.9"]
    p.release()
    assert not bus.entries


@pytest.mark.parametrize("owner", ("", ":1.9"))
def test_a_restart_of_plasmas_program_takes_nothing_from_the_new_one(plasma, owner, capsys):
    p, bus = plasma
    p.hold(); bus.owner, bus.entries = owner, {}
    p.release()
    assert p.held is None and capsys.readouterr().err == ""


def test_plasma_and_upower_that_are_not_there(plasma, capsys):
    p, bus = plasma
    bus.owner, bus.battery = "", None
    assert not p.hold() and p.on_battery() and capsys.readouterr() == ("", "")                                      # nobody knows: then a laptop saves its battery
    bus.battery = True
    assert p.on_battery()
    bus.battery = False
    assert not p.on_battery()


def test_upower_is_asked_on_the_systems_bus_and_plasma_on_the_persons(pc, monkeypatch):
    """On the wrong one each laptop would count as one on AC power."""
    session, system = Bus(), Bus(); session.battery, system.owner, system.battery = None, "", True
    gio = types.SimpleNamespace(BusType=types.SimpleNamespace(SESSION=1, SYSTEM=2), bus_get_sync={1: session, 2: system}.get, DBusCallFlags=types.SimpleNamespace(NO_AUTO_START=1))
    monkeypatch.setitem(sys.modules, "gi", types.ModuleType("gi"))
    monkeypatch.setitem(sys.modules, "gi.repository", types.SimpleNamespace(Gio=gio, GLib=types.SimpleNamespace(Error=Broken, Variant=lambda kind, args: (kind, args))))
    p = pc.m.Plasma()
    assert p.on_battery() and p.hold() and len(session.entries) == 1 and not system.entries
    system.battery = False
    assert not p.on_battery()


def test_plasmas_program_starts_anew_while_the_entry_is_held(plasma):
    p, bus = plasma
    p.hold(); bus.owner, bus.entries = ":1.9", {}
    assert p.hold() and list(bus.entries.values()) == [":1.9"]


@pytest.mark.parametrize("at", (1, 3))
def test_it_takes_its_entry_back_when_it_is_asked_to_end(pc, plasma, monkeypatch, at):
    """Plasma drops the entry of a program that has gone, but not when the person has refused it and allowed it again. And while it waits for an answer of Plasma's it ends at once, as any program does."""
    p, bus = plasma; bus.battery = False; pc.game(); waits, while_it_asks, ask = [], [], bus.call_sync

    def asks(*call):
        while_it_asks.append(signal.getsignal(signal.SIGTERM)); return ask(*call)

    def wait(seconds):
        waits.append(seconds); assert len(bus.entries) == 1
        if len(waits) == at:
            signal.raise_signal(signal.SIGTERM)
    bus.call_sync = asks; monkeypatch.setattr(pc.m, "Plasma", lambda: p); monkeypatch.setattr(pc.m.time, "sleep", wait)
    with pytest.raises(SystemExit) as end:
        pc.m.main()
    assert end.value.code == 0 and waits == [60] * at and not bus.entries and [c[1] for c in bus.calls].count("Inhibit") == 1
    assert set(while_it_asks[:-1]) == {signal.SIG_DFL}


def test_what_is_less_than_three_quarters_does_not_keep_it_awake(pc):
    pc.passes(30, net=5 * MB)
    assert pc.passes(20, net=5_000, cpu=0.33)[-1] is False


def test_what_a_vpn_or_a_container_moves_counts_once(pc):
    """It goes through the real device too. A device without hardware behind it is left out."""
    pc.device("wg0", real=False)
    (pc.sys / "class/net/wg0/statistics/rx_bytes").write_text("999999999999\n"); (pc.sys / "class/net/lo/statistics/tx_bytes").write_text("999999999999\n")
    assert pc.passes(5) == [False] * 5


def test_a_device_that_comes_or_goes_is_no_work(pc):
    """A phone's network at USB comes with a number that is large already, or starts at 0 again."""
    pc.passes(20); pc.device("usb0"); (pc.sys / "class/net/usb0/statistics/rx_bytes").write_text("5000000000\n")
    assert pc.passes(30) == [False] * 30
    (pc.sys / "class/net/usb0/statistics/rx_bytes").write_text("0\n")
    assert pc.passes(30) == [False] * 30


def test_a_kernel_that_says_nothing_is_no_error(pc):
    for name in ("stat", "vmstat"):
        (pc.proc / name).unlink()
    pc.clock += 60; pc.look()
    assert pc.said == FREE


def test_the_time_asleep_does_not_count(pc):
    """The clock stands still in the sleep, so the averages are those of the time awake. The kernel's processor times stand still too."""
    assert "time.monotonic()" in PROGRAM.read_text() and "BOOTTIME" not in PROGRAM.read_text()


def test_the_entry_can_be_refused_for_good_in_plasma(pc):
    """Plasma keeps the ones that a person has refused as a list of "who:why" with commas between."""
    assert not re.search(r"[,:]", pc.m.WHO + pc.m.WHY)


def test_it_takes_no_lock_that_would_stop_sleep_from_the_menu():
    """A lock of logind's for the sleep would refuse the menu's "Sleep" and the lid too."""
    code = PROGRAM.read_text().split('"""', 2)[2]
    assert "systemd-inhibit" not in code and "login1" not in code and "ScreenSaver" not in code


def test_the_unit_and_the_build():
    u = configparser.ConfigParser(interpolation=None, strict=False); u.optionxform = str; u.read_string(UNIT.read_text())
    assert u["Service"]["ExecStart"] == "/usr/libexec/tgos/tgos-stay-awake" and u["Unit"]["PartOf"] == u["Unit"]["After"] == "graphical-session.target" and "Install" not in u
    assert {k: u["Service"][k] for k in ("Restart", "RestartSec", "RestrictAddressFamilies", "MemoryMax")} == {"Restart": "on-failure", "RestartSec": "60", "RestrictAddressFamilies": "AF_UNIX", "MemoryMax": "128M"}          # it needs the bus, and about 20 MB
    text = (REPO / "image/build/build.sh").read_text()
    assert u["Service"]["Type"] == "simple" and not [k for k in u["Unit"] if k.startswith(("Condition", "Assert"))]
    assert u["Unit"]["StartLimitIntervalSec"] == "15min" and int(u["Unit"]["StartLimitBurst"]) * int(u["Service"]["RestartSec"]) < 15 * 60          # else it never becomes "failed"
    assert "\nln -sfn ../tgos-stay-awake.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-stay-awake.service\n" in text
    assert "\npython3 -I -c 'from gi.repository import Gio, GLib'\n" in text and re.search(r"^grep -q org\.freedesktop\.PowerManagement\.Inhibit /usr/libexec/org_kde_powerdevil \|\| \{.*exit 1; \}$", text, re.M)          # what the program needs of the base
    assert re.search(r"for f in ([^;]*tgos-stay-awake[^;]*); do\n\s+python3 -I -c 'import ast", text)


@pytest.mark.parametrize("load", (0.0, 0.3, 0.45, 0.49))
@pytest.mark.parametrize("last", (0.0, 20.0, 59.0))
def test_what_a_game_did_in_its_last_minute_is_no_work(pc, load, last):
    """It ends between two looks, and eight busy cores are 480 seconds of one in that minute."""
    pc.game(); pc.passes(60, cpu=8.0); pc.has["cpu"] += 8 * last; pc.game(populated=0)
    assert pc.passes(200, cpu=load) == [False] * 200


def test_the_help_page_names_the_panel_that_the_image_has():
    """TGOS's own look takes KDE's battery part out of the image."""
    page = (REPO / "docs/when-something-goes-wrong.md").read_text(); part = page.split('## "The PC doesn\'t go to sleep by itself"')[1].split("\n## ")[0]
    assert "battery" in re.search(r"^for \w+ in ([^;\n]*battery[^;\n]*);", (REPO / "packaging/look/install.sh").read_text(), re.M)[1]
    assert "**Power Mode**" in part and "battery symbol" not in part and "small arrow" not in part
