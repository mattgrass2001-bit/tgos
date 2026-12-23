"""While a game runs, no other app can take the memory that it needs (KI-325, D-280).

image/files/usr/libexec/tgos/tgos-game-room is run here with a stand-in for systemctl and with made-up control groups. What the limits do to a game in a real shortage was measured in
VMs (evidence/fixes/memory-shortage/), and how the unit starts and ends was tried on the image's own systemd (evidence/fixes/memory-shortage/service/).
"""
import configparser
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "image/files/usr/lib/systemd/user"
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-game-room"
CODE = PROGRAM.read_text()
OWN = "user.slice/user-1000.slice/user@1000.service/app.slice/tgos-game-room.service"


class Pc:
    def __init__(self, tmp: Path):
        self.run, self.groups = tmp / "run", tmp / "cgroup"
        self.apps = (self.groups / OWN).parent
        (self.groups / OWN).mkdir(parents=True); (tmp / "bin").mkdir(); self.run.mkdir()
        (tmp / "own").write_text(f"1:name=systemd:/something\n0::/{OWN}\n")
        (tmp / "meminfo").write_text("MemTotal:       32295936 kB\nMemFree:  1 kB\n")
        fake = tmp / "bin/systemctl"
        fake.write_text(f'#!/bin/bash\necho "$*: $(cd {self.run} && find . -name "6*.conf" | wc -l)" >>{tmp}/asked\n'); fake.chmod(0o755)
        self.asked = tmp / "asked"
        self.program = tmp / "tgos-game-room"
        code = CODE
        for real, here in (("/proc/self/cgroup", tmp / "own"), ("/sys/fs/cgroup", self.groups), ("/proc/meminfo", tmp / "meminfo"), ("read -rt 5 ", "read -rt 0.2 ")):
            assert real in code, real
            code = code.replace(real, str(here))
        self.program.write_text(code)
        self.env = {"PATH": f"{tmp}/bin:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.run)}

    def start(self, *words):
        return subprocess.Popen(["bash", str(self.program), *words], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def __call__(self, *words):
        p = self.start(*words)
        out, err = p.communicate(timeout=30)
        return p.returncode, out + err

    def game(self, name="app-steam-app236390-4711.scope", populated=1):
        (self.apps / name).mkdir(exist_ok=True)
        (self.apps / name / "cgroup.events").write_text(f"populated {populated}\nfrozen 0\n")

    def files(self):
        return {str(p.relative_to(self.run / "systemd/user")): p.read_text().splitlines()[1:] for p in self.run.rglob("*.conf")}


@pytest.fixture
def pc(tmp_path):
    return Pc(tmp_path)


def wait_for(what, seconds=10):
    import time
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not happen"
        time.sleep(0.05)


def test_every_app_gets_a_limit_and_the_launchers_and_steam_get_none(pc):
    assert pc("on") == (0, "")
    files = pc.files()
    assert files["app-.scope.d/60-tgos-game-room.conf"] == ["[Scope]", "MemoryHigh=15769M", "MemorySwapMax=3942M"]
    assert files["app-.service.d/60-tgos-game-room.conf"] == ["[Service]", "MemoryHigh=15769M", "MemorySwapMax=3942M"]
    free = {k: v for k, v in files.items() if "/61-" in k}                         # systemd reads all files of a unit in the order of their names, so 61 wins over 60
    assert len(free) == len(files) - 2 and all(v[1:] == ["MemoryHigh=infinity", "MemorySwapMax=infinity"] for v in free.values())
    assert all(v[0] == ("[Service]" if ".service.d/" in k else "[Scope]") for k, v in free.items())
    for unit in ("app-steam-.scope.d", "app-steam@.service.d", "app-flatpak-com.valvesoftware.Steam-.scope.d", r"app-flatpak-io.github.Faugus.faugus\x2dlauncher-.scope.d", "app-net.lutris.Lutris@.service.d"):
        assert f"{unit}/61-tgos-game-room.conf" in free, unit
    assert not any(re.search(r"faugus-launcher", k) for k in free)                 # a dash inside a name is written \x2d, or systemd would take it for a prefix's end
    assert pc.asked.read_text().splitlines()[0] == f"--user daemon-reload: {len(files)}"     # after all of them are written


@pytest.mark.parametrize("gib, high, swap", [(8, 4096, 1024), (16, 8192, 2048), (32, 16384, 4096), (48, 32768, 6144), (64, 49152, 8192)])
def test_half_of_the_memory_or_all_but_16_gib(pc, tmp_path, gib, high, swap):
    (tmp_path / "meminfo").write_text(f"MemTotal: {gib << 20} kB\n")
    assert pc("on")[0] == 0
    assert pc.files()["app-.scope.d/60-tgos-game-room.conf"] == ["[Scope]", f"MemoryHigh={high}M", f"MemorySwapMax={swap}M"]


def test_it_goes_on_while_a_game_has_a_process_and_ends_after_the_last(pc):
    pc.game(); pc.game("app-steam-app570-12.scope")
    p = pc.start("on")
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(2)
        pc.game(populated=0)                                                       # the group of a game that has ended can stay, empty
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(1.5)
        pc.game("app-steam-app570-12.scope", 0)
        assert p.wait(5) == 0
    finally:
        p.kill(); p.communicate()


def test_a_game_that_starts_a_moment_after_the_unit_is_seen(pc):
    p = pc.start("on")
    try:
        wait_for(pc.asked.exists)
        pc.game()
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(1.5)
    finally:
        p.kill(); p.communicate()


@pytest.mark.parametrize("name", ["app-steam-1234.scope", "app-org.kde.konsole-1.scope", "app-steam@autostart.service"])
def test_steam_itself_and_other_apps_are_no_game(pc, name):
    pc.game(name)
    assert pc("on") == (0, "")


def test_the_end_takes_away_its_own_files_only(pc):
    assert pc("on")[0] == 0
    other = pc.run / "systemd/user/app-org.kde.konsole-1.scope.d/50-CPUWeight.conf"           # what Plasma's booster writes there
    other.parent.mkdir(); other.write_text("[Scope]\nCPUWeight=200\n")
    assert pc("off") == (0, "") and list(pc.files()) == ["app-org.kde.konsole-1.scope.d/50-CPUWeight.conf"]
    assert pc.asked.read_text().splitlines()[-1] == "--user daemon-reload: 0"
    assert pc("off") == (0, "")


def test_the_end_without_a_beginning(pc):
    assert pc("off") == (0, "")


def test_without_its_unit_or_with_another_word_it_says_so(pc, tmp_path):
    assert pc()[0] == 2 and pc("both")[0] == 2 and not pc.files()
    (tmp_path / "own").write_text("0::/user.slice/user-1000.slice/session-2.scope\n")
    rc, said = pc("on")
    assert rc == 1 and "not started by its unit" in said


def test_every_flatpak_launcher_that_tgos_knows_has_no_limit():
    """A launcher's games run inside its own unit, so a limit for the launcher would be one for the game."""
    known = set(re.findall(r'\.var/app/([\w.-]+)/', (ROOT / "src/tgos/launchers.py").read_text()))
    free = set(re.search(r"^games=\((.*?)\)$", CODE, re.M | re.S)[1].split())
    assert len(known) > 5 and known <= free, known - free


def read(path: Path) -> dict:
    u = configparser.ConfigParser(strict=True, interpolation=None, comment_prefixes=("#",)); u.optionxform = str
    u.read_string(path.read_text())
    return {s: dict(u[s]) for s in u.sections()}


def test_each_steam_game_brings_the_unit_and_the_unit_cleans_up():
    game = read(UNITS / "app-steam-.scope.d/50-tgos-memory.conf")
    assert game == {"Unit": {"Wants": "tgos-game-room.service"}, "Scope": {"OOMPolicy": "continue"}}
    assert read(UNITS / "app-steam@.service.d/50-tgos-memory.conf") == {"Service": {"OOMPolicy": "continue", "OOMScoreAdjust": "100"}}
    unit = read(UNITS / "tgos-game-room.service")
    assert unit["Service"]["ExecStart"] == "/usr/libexec/tgos/tgos-game-room on"
    assert unit["Service"]["ExecStopPost"] == "/usr/libexec/tgos/tgos-game-room off"           # also after a kill or a failed start, where ExecStop= does not run
    assert "StopWhenUnneeded" not in unit["Unit"] and "Install" not in unit
    assert PROGRAM.stat().st_mode & 0o111
