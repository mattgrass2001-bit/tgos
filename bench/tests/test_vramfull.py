"""Unit tests for the full-card test (bench/vramfull.py, bench/tgosbench/{wlframes,vkload}.py) and the kernel's protection rules in
evidence/fixes/vram-full/protection.py. UNIT only: made-up folders for /sys and /proc, stand-ins for the programs, and a tiny compositor in this file.
Nothing here fills a graphics card. Run: PYTHONPATH=bench python3 -m pytest -q -p no:cacheprovider bench/tests/
"""
from __future__ import annotations

import json
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH.parent / "evidence/fixes/vram-full"))

import protection  # noqa: E402
import vramfull  # noqa: E402
from tgosbench import vkload, wlframes  # noqa: E402

FULL = 17095983104
REGION = "drm/0000:03:00.0/vram"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def root(tmp_path):
    """A PC as the development PC was on 2026-12-22, with its real numbers."""
    r = tmp_path / "root"
    dev = r / "sys/devices/pci0000:00/0000:03:00.0"
    for name, v in (("mem_info_vram_total", FULL), ("mem_info_vram_used", 2331361280), ("mem_info_gtt_used", 176381952)):
        write(dev / name, f"{v}\n")
    (r / "sys/class/drm/card2").mkdir(parents=True)
    (r / "sys/class/drm/card2/device").symlink_to(dev)
    (r / "sys/class/drm/card1").mkdir()                     # the processor's graphics unit has no such files
    (r / "sys/class/drm/card1/device").mkdir()
    write(r / "sys/fs/cgroup/dmem.capacity", f"{REGION} {FULL}\n")
    user = r / "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service"
    for group, low, used in (("session.slice", 0, 771186688), ("session.slice/plasma-kwin_wayland.service", 0, 408309760), ("app.slice", FULL, 980447232)):
        write(user / group / "dmem.low", f"{REGION} {low}\n")
        write(user / group / "dmem.current", f"{REGION} {used}\n")
    write(r / "proc/meminfo", "MemTotal: 32000000 kB\nMemAvailable: 20000000 kB\n")
    write(r / "proc/77/comm", "kwin_wayland\n")
    return r


@pytest.fixture
def pc(root):
    return vramfull.Pc(str(root), 1000)


# ------------------------------------------------------------------------------------------------ what the PC has
def test_the_card_and_its_region_are_found(pc):
    assert (pc.region, pc.capacity, pc.low(pc.session), pc.low(pc.app)) == (REGION, FULL, 0, FULL)
    assert pc.problems() == []
    s = pc.sample()
    assert (s["vram"], s["kwin"], s["load"]) == (2331361280, 408309760, None)


@pytest.mark.parametrize("change, words", [
    (lambda r: write(r / "proc/99/comm", "wineserver\n"), "Wine or Proton is running"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", "9000000000\n"), "53% of the card's memory is in use"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", "?\n"), "unknown part"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_total", f"{512 << 20}\n"), "only 512 MiB"),
    (lambda r: write(r / "proc/meminfo", "MemAvailable: 4000000 kB\n"), "Only 3906 MiB"),
    (lambda r: (r / "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/session.slice/dmem.low").unlink(), "no dmem.low"),
    (lambda r: (r / "sys/fs/cgroup/dmem.capacity").unlink(), "does not offer video memory"),
])
def test_a_run_is_refused_and_says_why(root, change, words):
    change(root)
    p = vramfull.Pc(str(root), 1000).problems()
    assert any(words in x for x in p), p


def test_without_a_card_nothing_is_touched(tmp_path):
    pc = vramfull.Pc(str(tmp_path), 1000)
    assert "No AMD graphics card" in pc.problems()[0]
    with pytest.raises(vramfull.CannotRun):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert not (tmp_path / "out").exists()


def test_a_setting_that_does_not_stick_is_an_error(pc, monkeypatch):
    pc.set_low(pc.session, FULL)
    assert pc.low(pc.session) == FULL
    monkeypatch.setattr(pc, "low", lambda g: 0)
    with pytest.raises(vramfull.CannotRun, match="is 0 after writing"):
        pc.set_low(pc.session, FULL)


# ------------------------------------------------------------------------------------------------ the numbers of a turn
def test_stillness_counts_the_edges():
    shown = [1.0 + i * 0.01 for i in range(100)] + [4.0 + i * 0.01 for i in range(100)]            # stands still from 1.99 to 4.0
    s = vramfull.stillness(shown, 1.0, 6.0)
    assert s["longest_still_s"] == pytest.approx(2.01) and s["still_over_1s"] == 2                 # and from 4.99 to the end
    assert s["still_s"] == pytest.approx(3.02) and s["pictures_per_s"] == pytest.approx(199 / 5, abs=0.01)
    assert vramfull.stillness([], 0, 10) == {"longest_still_s": 10, "still_s": 10, "still_over_1s": 1, "pictures_per_s": 0.0}


def test_load_speed_is_taken_while_the_most_memory_is_held(tmp_path):
    f = tmp_path / "load.csv"
    f.write_text("# card=x\n0.0,64\n0.1,64\n1.0,128\n1.5,128\n2.0,128\n")
    assert vramfull.load_speed(f) == {"load_mib": 128, "load_frames_per_s": 2.0}
    assert vramfull.load_speed(tmp_path / "none")["load_frames_per_s"] is None


def test_the_order_is_balanced():
    assert vramfull.order(5) == "ABBAABBAAB"
    assert all(vramfull.order(n).count("A") == n for n in range(1, 9))


def test_messages_are_counted_and_not_kept(monkeypatch):
    def fake(cmd, **kw):
        assert "--since=@100" in cmd and "--until=@131" in cmd
        text = "amdgpu: [drm] *ERROR* Failed to pin framebuffer: -ENOMEM\nother\n" * 2 if "-k" in cmd else "Atomic commit failed: Cannot allocate memory\n"
        return subprocess.CompletedProcess(cmd, 0, text, "")
    monkeypatch.setattr(vramfull.subprocess, "run", fake)
    assert vramfull.count_messages(100, 130) == {"pin_failed": 2, "commands_refused": 0, "commit_failed": 1, "xwayland_ended": 0}


# ------------------------------------------------------------------------------------------------ a whole run with stand-ins
WINDOW = """
import sys, time
end, still = time.monotonic() + float(sys.argv[2]), float(sys.argv[3])
print("# start=0", flush=True)
begin = time.monotonic()
while time.monotonic() < end:
    if not (2.5 < time.monotonic() - begin < 2.5 + still): print(f"{time.monotonic():.6f}", flush=True)
    time.sleep(0.01)
"""
LOAD = """
import sys, time
with open(sys.argv[1], "w") as f:
    for i in range(int(float(sys.argv[2]) / 0.05)): f.write(f"{time.monotonic()},{64 if i < 5 else 128}\\n"); time.sleep(0.05)
"""


@pytest.fixture
def stand_ins(pc, monkeypatch, tmp_path):
    """The two programs as plain Python, and a scope folder that appears as systemd's would. With the desktop unprotected the window stands still for 0.6 s."""
    seen = []

    def scope(name, program, *args):
        seen.append((name, program, pc.low(pc.session)))
        if program == "tgosbench.wlframes":
            return ["/bin/sh", "-c", 'exec "$0" -c "$1" x "$3" "$4" >"$2"', sys.executable, WINDOW, args[0], args[2], "0.6" if pc.low(pc.session) == 0 else "0"]
        group = pc.app / f"{name}.scope"
        write(group / "dmem.low", f"{REGION} 0\n")
        write(group / "dmem.current", f"{REGION} 1000\n")
        return [sys.executable, "-c", LOAD, args[args.index("--log") + 1], args[args.index("--seconds") + 1]]
    monkeypatch.setattr(vramfull, "scope", scope)
    monkeypatch.setattr(vramfull, "count_messages", lambda a, b: {k: 0 for k in vramfull.MESSAGES})
    sleep = time.sleep
    monkeypatch.setattr(vramfull.time, "sleep", lambda s: sleep(0.1 if s == 5 else s))
    return seen


def test_a_run_alternates_restores_and_reports(pc, stand_ins, tmp_path, capsys):
    (pc.session / "dmem.low").write_text(f"{REGION} 12345\n")
    assert vramfull.run(pc, tmp_path / "out", 1, 2, 512) == 0
    assert pc.low(pc.session) == 12345
    assert [(p, low) for _, p, low in stand_ins] == [("tgosbench.wlframes", 0), ("tgosbench.vkload", 0), ("tgosbench.wlframes", FULL), ("tgosbench.vkload", FULL)]
    a, b = (json.loads((tmp_path / "out" / d / "result.json").read_text()) for d in ("00-A", "01-B"))
    assert 0.5 < a["longest_still_s"] < 1.2 and b["longest_still_s"] < 0.4
    assert a["load_was_favoured"] and a["load_ended_well"] and a["load_mib"] == 128 and a["stopped"] is None
    assert a["kwin_first_mib"] == 389
    text = capsys.readouterr().out
    assert "never full" in text and "too few" in text and "12345 again" in text
    assert json.loads((tmp_path / "out/setup.json").read_text())["load_mib"] == (FULL >> 20) + 512


def test_a_picture_that_stands_still_ends_the_turn_and_the_load(pc, stand_ins, tmp_path, monkeypatch):
    monkeypatch.setattr(vramfull, "STILL_LIMIT", 0.4)
    t = time.monotonic()
    r = vramfull.turn(pc, 0, "A", tmp_path / "t", 20, 512)
    assert "stood still" in r["stopped"] and not r["load_ended_well"] and time.monotonic() - t < 12


def test_ctrl_c_puts_the_setting_back(pc, stand_ins, tmp_path, monkeypatch):
    def broken(*a):
        assert pc.low(pc.session) == FULL or a[2] == "A"
        pc.set_low(pc.session, FULL)
        raise KeyboardInterrupt
    monkeypatch.setattr(vramfull, "turn", broken)
    with pytest.raises(KeyboardInterrupt):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert pc.low(pc.session) == 0


def test_the_end_of_xwayland_ends_the_test(pc, stand_ins, tmp_path, monkeypatch):
    monkeypatch.setattr(vramfull, "count_messages", lambda a, b: {**{k: 0 for k in vramfull.MESSAGES}, "xwayland_ended": 1})
    vramfull.run(pc, tmp_path / "out", 2, 1, 0)
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-A"]


# ------------------------------------------------------------------------------------------------ the window's program, against a tiny compositor
class Compositor(threading.Thread):
    """Speaks just enough of Wayland to show `count` pictures, 10 ms apart, with one pause."""

    def __init__(self, path: Path, clock: int, pause_after: int, pause: float):
        super().__init__(daemon=True)
        self.clock, self.pause_after, self.pause, self.seen = clock, pause_after, pause, []
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(path))
        self.server.listen(1)

    def run(self):
        c, _ = self.server.accept()
        names = ["wl_compositor", "wl_shm", "xdg_wm_base", "wp_presentation"]
        ids, rest, shown, frame, feedback = {}, b"", 0, None, None
        try:
            while True:
                data, fds, *_ = socket.recv_fds(c, 65536, 4)
                if not data:
                    return
                events, rest = wlframes.split(rest + data)
                for obj, op, body in events:
                    word = struct.unpack_from("=I", body)[0] if len(body) >= 4 else 0
                    if (obj, op) == (1, 0):                                                       # sync
                        c.sendall(wlframes.message(word, 0, 0))
                    elif (obj, op) == (1, 1):                                                     # get_registry
                        ids["registry"] = word
                        for i, n in enumerate(names):
                            c.sendall(wlframes.message(word, 0, i, n, 4))
                    elif obj == ids.get("registry"):
                        ids[wlframes.string(body, 4)] = struct.unpack_from("=I", body, len(body) - 4)[0]
                        if wlframes.string(body, 4) == "wp_presentation":
                            c.sendall(wlframes.message(ids["wp_presentation"], 0, self.clock))
                    elif obj == ids.get("xdg_wm_base") and op == 2:
                        ids["xdg"] = word
                    elif obj == ids.get("wl_compositor"):
                        ids["surface"] = word
                    elif obj == ids.get("surface") and op == 3:
                        frame = word
                    elif obj == ids.get("wp_presentation") and op == 1:
                        feedback = struct.unpack_from("=I", body, 4)[0]
                    elif obj == ids.get("surface") and op == 6:
                        if frame is None:                                                         # the first commit has no buffer: configure
                            c.sendall(wlframes.message(ids["xdg"], 0, 7))
                            continue
                        time.sleep(self.pause if shown == self.pause_after else 0.01)
                        now = time.clock_gettime(self.clock)
                        c.sendall(wlframes.message(feedback, 1, 0, int(now), int(now % 1 * 1e9), 0, 0, 0, 0) + wlframes.message(frame, 0, 0)
                                  + wlframes.message(self.buffer, 0))
                        shown += 1
                    if obj == ids.get("surface") and op == 1:
                        self.buffer = word
                    self.seen.append((obj, op))
        except OSError:
            return


@pytest.mark.parametrize("clock", [time.CLOCK_MONOTONIC, time.CLOCK_MONOTONIC_RAW, time.CLOCK_REALTIME])
def test_the_window_records_when_pictures_were_shown(tmp_path, monkeypatch, clock):
    path = Path(__import__("tempfile").mkdtemp(prefix="wl")) / "s"                                  # a socket's path must be short
    server = Compositor(path, clock, 20, 0.5)
    server.start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(path))
    begin = time.monotonic()
    r = wlframes.record(tmp_path / "out.csv", 1.5)
    shown, head = vramfull.read_shown(tmp_path / "out.csv")
    assert r["shown"] == len(shown) > 25 and head["drawn"] == r["drawn"]
    assert begin - 0.01 < shown[0] < shown[-1] < time.monotonic() + 0.01                           # on the monotonic clock, whichever the compositor uses
    gaps = sorted(b - a for a, b in zip(shown, shown[1:]))
    assert 0.45 < gaps[-1] < 1.0 and gaps[-2] < 0.3


def test_wayland_messages_round_trip_and_a_half_one_waits():
    m = wlframes.message(5, 2, 7, "abc", -1)
    assert len(m) % 4 == 0
    events, rest = wlframes.split(m + m[:9])
    assert [(o, p) for o, p, _ in events] == [(5, 2)] and rest == m[:9]
    assert wlframes.string(events[0][2], 4) == "abc"
    with pytest.raises(wlframes.Gone):
        wlframes.split(struct.pack("=II", 1, 4 << 16))


# ------------------------------------------------------------------------------------------------ the filling program
def test_the_memory_type_is_on_the_card_and_hidden_from_the_processor():
    p = vkload.MemProps()
    p.nt = 4
    for i, flags in enumerate((0x6, 0x7, 0x1, 0x1)):
        p.types[i].flags = flags
    assert vkload.device_local(p) == 2
    p.nt = 2
    assert vkload.device_local(p) == 1
    p.nt = 1
    with pytest.raises(vkload.VkError):
        vkload.device_local(p)


class FakeCard:
    name, kind = "fake", "software"

    def __init__(self, room):
        self.room, self.blocks, self.most = room, [], 0

    def take(self):
        if len(self.blocks) >= self.room:
            return False
        self.blocks.append(1)
        self.most = max(self.most, len(self.blocks))
        return True

    def give_back(self, i):
        self.blocks.pop(i)

    def frame(self, n, touch):
        time.sleep(0.002)

    def idle(self):
        pass


@pytest.mark.parametrize("room, held, refused", [(99, 10, 0), (4, 4, 1)])
def test_the_filling_program_grows_holds_churns_and_gives_back(tmp_path, room, held, refused):
    c = FakeCard(room)
    r = vkload.run(c, 640, 0.9, 1, tmp_path / "l.csv", churn=10)
    assert (r["mib"], r["refused"], c.blocks, c.most) == (held * 64, refused, [], held) and r["churned"] >= 3
    assert vramfull.load_speed(tmp_path / "l.csv")["load_mib"] == held * 64


# ------------------------------------------------------------------------------------------------ the kernel's rules
def test_the_protection_rules():
    protection.check()
