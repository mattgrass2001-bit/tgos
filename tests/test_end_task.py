""""End Task" in the menu of a program on the taskbar (D-583, D-624): which processes belong to a program, on made-up lists of processes, and the end itself, with real ones. The menu is seen on a running desktop
(evidence/right-click-menus)."""
import os
import re
import select
import signal
import subprocess
import sys
import time

import pytest
import test_look as look

LOOK = look.LOOK
ME = os.getuid()
SYSTEMD = 900                                                   # the person's systemd, which adopts what has lost its parent
BASE = f"/user.slice/user-{ME}.slice/user@{ME}.service"


@pytest.fixture
def program(tmp_path, monkeypatch):
    module = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    monkeypatch.setattr(module, "PROC", tmp_path)
    return module


def put(tmp_path, unit, *lines, uid=ME, started=1000):
    """Processes of a unit, each as "PID PARENT NAME" and, where it has them, "tty=NUMBER", "sid=PID" for the session's first one (else it is that itself), "first" for the first one of a
    sandbox, "ns=NUMBER" for the sandbox, "gone" for one that waits to be counted, "threads=NUMBER". The later ones began later."""
    for i, line in enumerate(lines):
        pid, parent, name, *more = line.split()
        more = dict(x.partition("=")[::2] for x in more)
        here = tmp_path / pid
        here.mkdir()
        (here / "cgroup").write_text(f"1:name=systemd:/x\n0::{unit if unit.startswith('/') else f'{BASE}/app.slice/{unit}'}\n")
        (here / "status").write_text(f"Name:\t{name}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\nNSpid:\t{pid}{chr(9) + '1' if 'first' in more else ''}\nThreads:\t{more.get('threads', 1)}\n")
        (here / "stat").write_text(f"{pid} ({name}) {'Z' if 'gone' in more else 'S'} {parent} {pid} {more.get('sid', pid)} {more.get('tty', 0)} -1 {'0 ' * 13}{started + i} 0\n")
        rooms = tmp_path / "rooms"
        rooms.mkdir(exist_ok=True)
        room = rooms / more.get("ns", pid if "first" in more else "0")
        room.touch()
        (here / "ns").mkdir()
        (here / "ns/pid").symlink_to(room)


def ends(program, windows, others=()):
    return sorted(program.belongs([windows] if isinstance(windows, int) else windows, list(others)))


def test_all_of_a_program_ends_its_helpers_too(program, tmp_path):
    put(tmp_path, "app-org.mozilla.firefox@1f.service", f"10 {SYSTEMD} firefox", "11 10 forkserver", "12 11 Web Content".replace(" Content", ""), f"13 {SYSTEMD} crashhelper", "14 10 old gone")
    put(tmp_path, "app-org.kde.kwrite@2f.service", f"20 {SYSTEMD} kwrite")
    assert ends(program, 10) == [10, 11, 12, 13] == ends(program, 10, [20])
    assert ends(program, [10, 20]) == [10, 11, 12, 13, 20], "a button can stand for windows of several"
    assert ends(program, 99) == [], "it has just ended"
    assert ends(program, 10, [10]) == [10, 11, 12, 13], "two buttons of one process go together"


def test_a_game_of_steams_is_a_unit_and_steam_another(program, tmp_path):
    put(tmp_path, "app-steam@1f.service", f"10 {SYSTEMD} steam", "11 10 steamwebhelper")
    put(tmp_path, "app-steam-app1174180-30.scope", "30 10 reaper", "31 30 srt-bwrap", "32 31 pv-adverb first", "33 32 wineserver", "34 32 services.exe", "35 32 Launcher.exe", "36 32 RDR2.exe")
    assert ends(program, 36, [11]) == [30, 31, 32, 33, 34, 35, 36], "Proton and the publisher's launcher are a part of it"
    assert ends(program, 11, [36]) == [10, 11], "the game goes on"


def test_a_game_that_hangs_while_it_closes(program, tmp_path):
    """As on the development PC, where the game was the only one that was not ended (E-1185): Proton gives each Windows program a session of its own, and the first thread of the game was through while another one waited."""
    put(tmp_path, "app-steam-app400-30.scope", "30 29 reaper sid=29", "31 30 srt-bwrap sid=29", "32 31 pv-adverb first", "33 32 python3 sid=32", "34 33 steam.exe sid=32", "35 32 wineserver", "36 32 services.exe", "37 32 xalia.exe",
        "38 32 game.exe gone threads=9", "39 32 tabtip.exe gone")
    assert ends(program, 38) == [30, 31, 32, 33, 34, 35, 36, 37, 38], "a zombie with living threads is no zombie, and one without any is"


@pytest.mark.parametrize("between", ["srt-bwrap", "sh", "steamwebhelper."])
def test_what_stands_between_steam_and_its_window(program, tmp_path, between):
    put(tmp_path, "app-steam@1f.service", f"10 {SYSTEMD} steam.sh", "11 10 steam", f"12 11 {between}", "13 12 pv-adverb first", "14 13 steamwebhelper", "15 14 steamwebhelper", "16 11 fossilize")
    assert ends(program, 14) == list(range(10, 17)), "Steam runs its window in its runtime, and would open a new one"
    put(tmp_path, "app-flatpak-com.valvesoftware.Steam-20.scope", f"20 {SYSTEMD} bwrap", "21 20 bwrap first", "22 21 steam.sh", "23 22 steam", f"24 23 {between}", "25 24 steamwebhelper", "26 23 reaper", "27 26 hl2_linux")
    assert ends(program, 25, [27]) == [22, 23, 24, 25] and ends(program, 27, [25]) == [26, 27]
    put(tmp_path, "app-sunshine@2f.service", f"30 {SYSTEMD} sunshine", "31 30 steam", f"32 31 {between}", "33 32 steamwebhelper")
    assert ends(program, 33) == [31, 32, 33], "what streams the screen goes on"


HEROIC = (f"10 {SYSTEMD} bwrap", "11 10 bwrap first", "12 11 heroic", "13 12 heroic", "14 12 legendary", "15 14 umu-run", "16 15 pv-bwrap", "17 16 pv-adverb first", "18 17 wineserver", "19 17 Game.exe", "20 17 explorer.exe")


def test_a_launcher_and_its_game_in_one_unit(program, tmp_path):
    put(tmp_path, "app-flatpak-com.heroicgameslauncher.hgl-10.scope", *HEROIC)
    assert ends(program, 19, [12]) == [14, 15, 16, 17, 18, 19, 20], "the game with its Wine, and not the launcher"
    assert ends(program, 12, [19]) == [12, 13], "the launcher, and neither the game nor the sandbox that holds it"
    assert ends(program, 12) == list(range(10, 21)), "without a window of its own nobody could end the rest later"


def test_the_games_launcher_in_the_same_windows(program, tmp_path):
    put(tmp_path, "app-net.lutris.Lutris@1f.service", f"10 {SYSTEMD} lutris", "11 10 lutris-wrapper", "12 11 wineserver", "13 11 Battle.net.exe", "14 11 Diablo.exe", "15 14 helper")
    assert ends(program, 14, [10, 13]) == [14, 15] == ends(program, 14, [13]), "with Wine's server the other one would go too"
    assert ends(program, 13, [10, 14]) == [13]
    assert ends(program, 13, [10]) == [11, 12, 13, 14, 15]
    assert ends(program, 10, [13, 14]) == [10]


def test_steam_as_a_flatpak(program, tmp_path):
    put(tmp_path, "app-flatpak-com.valvesoftware.Steam-10.scope", f"10 {SYSTEMD} bwrap", "11 10 bwrap first", "12 11 steam.sh", "13 12 steam", "14 13 steamwebhelper", "15 13 reaper", "16 15 hl2_linux", "17 13 fossilize")
    assert ends(program, 14, [16]) == [12, 13, 14, 17], "with its window alone gone, Steam would open a new one"
    assert ends(program, 16, [14]) == [15, 16]


def test_a_program_that_was_started_in_a_terminal(program, tmp_path):
    tty = "tty=34816 sid=10"
    put(tmp_path, "ptyxis-spawn-1f.scope", f"10 5 bash {tty}", f"11 10 vim {tty}", f"12 11 electron {tty}", f"13 12 electron {tty}", "14 13 zygote", f"15 10 make {tty}", f"16 {SYSTEMD} code", "17 16 code sid=16")
    assert ends(program, 13) == [12, 13, 14] == ends(program, 12), "neither the shell nor its other jobs, and the text editor that it was opened from may hold unsaved text"
    assert ends(program, 16) == [16, 17], "it has left the terminal"
    tty = "tty=34817 sid=20"
    put(tmp_path, "ptyxis-spawn-2f.scope", f"20 5 bash {tty}", f"21 20 lutris {tty}", f"22 21 WebKitNet {tty}", f"23 21 lutris-wrapper {tty}", f"24 23 Game.exe {tty}", f"25 24 helper {tty}", f"26 23 wineserver {tty}")
    assert ends(program, 24, [21]) == [24, 25] and ends(program, 21, [24]) == [21, 22], "each without the other"
    put(tmp_path, "ptyxis-spawn-3f.scope", "30 5 bash tty=34818 sid=30", "31 30 steam.sh tty=34818 sid=30", "32 31 steam tty=34818 sid=30", "33 32 steamwebhelper tty=34818 sid=30")
    assert ends(program, 33) == [31, 32, 33], "with its window alone gone, Steam would open a new one"
    tty = "tty=34819 sid=40"
    put(tmp_path, "ptyxis-spawn-4f.scope", f"40 5 bash {tty}", f"41 40 steam.sh {tty}", f"42 41 steam {tty}", f"43 42 srt-bwrap {tty}", f"44 43 pv-adverb first {tty}", "45 44 steamwebhelper", "46 45 steamwebhelper sid=45", f"47 40 make {tty}")
    assert ends(program, 45) == [41, 42, 43, 44, 45, 46]


def test_a_flatpak_that_was_started_in_a_terminal(program, tmp_path):
    put(tmp_path, "app-flatpak-com.heroicgameslauncher.hgl-10.scope", *(f"{x} tty=34816 sid=5" for x in HEROIC))
    assert ends(program, 19, [12]) == [14, 15, 16, 17, 18, 19, 20] and ends(program, 12, [19]) == [12, 13] and ends(program, 12) == list(range(10, 21)), "it has a unit of its own, without the shell"


def test_what_was_told_to_go_on_goes_on(program, tmp_path):
    put(tmp_path, "app-org.kde.konsole@1f.service", f"15 {SYSTEMD} code", "16 15 code sid=15", f"17 {SYSTEMD} ffmpeg sid=9", "18 17 x264 sid=9", f"19 {SYSTEMD} rsync sid=9", f"24 {SYSTEMD} emacs")
    assert ends(program, 15) == [15, 16], "its terminal was closed, and `nohup` jobs have lost their shell"
    put(tmp_path, "app-code@2f.service", f"20 {SYSTEMD} code", "21 20 code sid=20", f"22 {SYSTEMD} make sid=8", f"23 {SYSTEMD} crashhelper")
    assert ends(program, 20) == [20, 21, 23], "the same in a terminal inside of a program"
    put(tmp_path, "app-spotify@3f.service", f"31 {SYSTEMD} spotify sid=30", f"32 {SYSTEMD} helper sid=30")
    assert ends(program, 31) == [31, 32], "the script that had started both is through"


def test_a_terminal_ends_and_the_kernel_tells_its_shells(program, tmp_path):
    put(tmp_path, "app-org.kde.konsole@1f.service", f"10 {SYSTEMD} konsole", "11 10 helper", "12 10 bash tty=34816", "13 12 server sid=12", f"14 {SYSTEMD} code", "15 14 bash tty=34817")
    assert ends(program, 10, [14]) == [10, 11] == ends(program, 10), "a shell can still write its history, and what was told to go on goes on"
    assert ends(program, 14, [10]) == [14]
    put(tmp_path, "app-org.kde.yakuake@autostart.service", f"20 {SYSTEMD} yakuake", "21 20 zsh tty=34818", f"22 {SYSTEMD} kwrite")
    assert ends(program, 22) == [22], "its terminal has no button on the bar"


def test_the_one_that_starts_others_goes_on(program, tmp_path):
    put(tmp_path, "app-net.lutris.Lutris@1f.service", f"10 {SYSTEMD} lutris", "11 10 lutris-wrapper", "12 11 wineserver", "14 11 Diablo.exe")
    assert ends(program, 14) == [11, 12, 14], "a launcher in the tray has no window"
    assert ends(program, 10) == [10, 11, 12, 14]
    put(tmp_path, "app-org.kde.kdeconnect.daemon@autostart.service", f"20 {SYSTEMD} kdeconnectd", f"21 {SYSTEMD} mpv sid=7", "22 20 kate")
    assert ends(program, 21) == [21] and ends(program, 22) == [22], "the connection to the phone"
    put(tmp_path, "flatpak-session-helper.service", f"30 {SYSTEMD} flatpak-session", "31 30 kate", "32 30 rsync")
    assert ends(program, 31) == [31], "it holds what every Flatpak has started outside of its sandbox"
    put(tmp_path, "app-org.gnome.Example@4f.service", f"40 {SYSTEMD} example", f"41 {SYSTEMD} firefox", "42 41 forkserver")
    assert ends(program, 41) == [41, 42], "not the unit's own program"


def test_a_game_in_its_launchers_sandbox_and_in_a_unit_of_its_own(program, tmp_path):
    put(tmp_path, "app-flatpak-com.heroicgameslauncher.hgl-10.scope", f"10 {SYSTEMD} bwrap", "11 10 bwrap first ns=1", "12 11 heroic ns=1", "13 12 heroic ns=1", "14 12 umu-run ns=1", "15 14 launch-client ns=1")
    put(tmp_path, "app-flatpak-com.heroicgameslauncher.hgl-30.scope", "30 5 bwrap", "31 30 pv-bwrap ns=1", "32 31 pv-adverb first ns=2", "33 32 Game.exe ns=2")
    assert ends(program, 12, [33]) == [12, 13], "with the first process of the sandbox the kernel would end the game, and without any process of it the first one goes"
    assert ends(program, 33, [12]) == [30, 31, 32, 33]
    assert ends(program, 12) == [10, 11, 12, 13, 14, 15]
    put(tmp_path, "app-flatpak-org.mozilla.firefox-40.scope", f"40 {SYSTEMD} bwrap", "41 40 bwrap first ns=4", "42 41 firefox ns=4")
    assert ends(program, 42, [12, 33]) == [40, 41, 42] and ends(program, 12, [42]) == [10, 11, 12, 13, 14, 15], "another sandbox has nothing to do with it"


def test_whoever_ends_others_goes_on_itself(program, tmp_path, monkeypatch):
    put(tmp_path, "ptyxis-spawn-1f.scope", f"10 {SYSTEMD} plasmashell sid=9", "11 10 end-task sid=9", f"12 {SYSTEMD} kwrite sid=9", "13 10 kate sid=9")
    monkeypatch.setattr(program.os, "getpid", lambda: 11)
    assert ends(program, 12) == [12] and ends(program, 13) == [13] and ends(program, 10) == []


def test_one_program_of_a_container(program, tmp_path):
    box = f"{BASE}/user.slice/user-libpod_pod_1.slice/libpod-0a1b.scope/container"
    put(tmp_path, box, "10 5 init first", "11 10 daemon", "12 4 sh", "13 12 gimp", "14 13 script-fu", "15 10 xclock")
    assert ends(program, 13) == [12, 13, 14]
    assert ends(program, 15) == [15], "with its first process the whole container would end"
    put(tmp_path, f"{BASE}/app.slice/mybox.service/libpod-payload-0a1b", "20 5 init first", "21 20 daemon", "22 4 gimp")
    assert ends(program, 22) == [22], "a container that systemd starts by itself"


@pytest.mark.parametrize("unit, name", [
    (f"{BASE}/session.slice/plasma-plasmashell.service", "plasmashell"), (f"{BASE}/session.slice/plasma-kwin_wayland.service", "kwin_killer_helper"), (f"{BASE}/session.slice/plasma-xdg-desktop-portal-kde.service", "portal"),
    (f"{BASE}/background.slice/plasma-polkit-agent.service", "agent"), (f"{BASE}/background.slice/plasma-krunner.service", "krunner"), (f"{BASE}/init.scope", "systemd"),
    (f"{BASE}/app.slice/app-dbus\\x2d:1.2\\x2dorg.kde.kwalletd6.slice/dbus-:1.2-org.kde.kwalletd6@0.service", "ksecretd"), (f"{BASE}/app.slice/dbus-broker.service", "dbus-broker"),
    (f"{BASE}/app.slice/app-dbus\\x2d:1.2\\x2dorg.freedesktop.impl.portal.desktop.kwallet.slice/dbus-:1.2-org.freedesktop.impl.portal.desktop.kwallet@0.service", "ksecretd"),
    (f"{BASE}/app.slice/app-dbus\\x2d:1.2\\x2dorg.kde.kssld6.slice/dbus-:1.2-org.kde.kssld6@0.service", "kiod6"), (f"{BASE}/app.slice/xdg-desktop-portal-gtk.service", "portal"),
    (f"{BASE}/app.slice/tgos-game-memory.service", "python3"), ("/system.slice/sddm.service", "greeter"), ("/lxc.payload.waydroid", "surfaceflinger"), ("/system.slice/libvirtd.service", "qemu"), (f"/user.slice/user-{ME}.slice/session-2.scope", "startplasma"),
    ("/", "x")])
def test_no_part_of_the_desktop_or_of_the_system(program, tmp_path, unit, name):
    put(tmp_path, unit, f"10 {SYSTEMD} {name}")
    assert ends(program, 10) == [] and not offered(tmp_path, 10)


def offered(proc, pid):
    """What the bar asks before it shows the entry (EndTask::can in menus/endtask.cpp), with the same patterns."""
    text = (LOOK / "build/menus/endtask.cpp").read_text()
    part = text[text.index("bool EndTask::can(int process)"):text.index("EndTask::EndTask(")]
    unit, shared, of_the_desktop, desktop = (re.compile(x.replace("\\\\", "\\"), re.M) for x in re.findall(r'Expression \w+\(QStringLiteral\("(.*?)"\)[,)]', part))
    group = (proc / f"{pid}/cgroup").read_text()
    if (its := unit.search(group)) and its[1] == str(ME) and not of_the_desktop.search(its[3]) and (its[2] != "background" or its[3].startswith("plasma-dolphin.")):
        return True
    place = shared.search(group)
    if not place or f"/user-{ME}.slice/" not in place[1]:
        return bool(place)

    def began(one):
        name, _, rest = (proc / one / "stat").read_text().partition("(")[2].rpartition(")")
        return int(rest.split(" ")[20]), int(one), name
    here = [began(x.name) for x in proc.iterdir() if x.name.isdigit() and (y := shared.search((x / "cgroup").read_text())) and y[1] == place[1]]
    mine = began(str(pid))
    return not desktop.search(mine[2]) and min(here) < mine


@pytest.mark.parametrize("unit", [f"{BASE}/background.slice/plasma-dolphin.service", f"{BASE}/app.slice/app-dbus\\x2d:1.2\\x2dorg.gnome.DiskUtility.slice/dbus-:1.2-org.gnome.DiskUtility@0.service",
                                  f"{BASE}/app.slice/app-org.kde.konsole-10.scope/tab(12).scope", f"{BASE}/app.slice/app-Discord@autostart.service", f"{BASE}/user.slice/libpod-0a.scope/container"])
def test_every_program_has_the_entry(program, tmp_path, unit):
    put(tmp_path, unit, f"10 {SYSTEMD} x")
    assert ends(program, 10) == [10] and offered(tmp_path, 10)


def test_a_program_of_the_administrators_or_of_another_account(program, tmp_path):
    put(tmp_path, "app-gparted@1f.service", f"10 {SYSTEMD} gparted")
    put(tmp_path, "app-gparted@1f.service/x", "11 10 gpartedbin", "12 11 udevadm", uid=ME + 7)
    assert ends(program, 11) == [10, 11, 12] and offered(tmp_path, 11), "pkexec leaves it in the unit of what called it"
    put(tmp_path, f"/user.slice/user-{ME + 7}.slice/session-c1.scope", "20 5 pkexec", "21 20 btrfs-assistant", uid=ME + 7)
    put(tmp_path, "/system.slice/run-p77-i78.service", "30 1 gimp", "31 30 script-fu", uid=ME + 7)
    put(tmp_path, f"/user.slice/user-{ME + 7}.slice/user@{ME + 7}.service/app.slice/app-x.service", "40 5 x", "41 5 unrelated", uid=ME + 7)
    assert ends(program, 21) == [20, 21] and ends(program, 30) == [30, 31] and ends(program, 40) == [40], "no whole unit there"
    assert all(offered(tmp_path, x) for x in (21, 30, 40))
    tty = "tty=34816 sid=50"
    put(tmp_path, "app-org.kde.konsole@2f.service", f"49 {SYSTEMD} konsole", f"50 49 bash {tty}", f"51 50 sudo {tty}", f"52 51 kate {tty}", f"53 50 make {tty}")
    assert ends(program, 52) == [52], "sudo has nothing to wait for then, and the shell goes on"


def test_a_program_in_a_unit_of_the_desktop(program, tmp_path):
    portal = f"{BASE}/session.slice/xdg-desktop-portal.service"
    put(tmp_path, portal, f"10 {SYSTEMD} xdg-desktop-por", f"11 {SYSTEMD} firefox", "12 11 Web", f"13 {SYSTEMD} mpv", "14 10 newname")
    assert ends(program, 11) == [11, 12] and offered(tmp_path, 11), "a browser that a link in a Flatpak has started"
    assert ends(program, 14) == [14] and ends(program, 10) == [] and not offered(tmp_path, 10)
    put(tmp_path, f"{BASE}/session.slice/plasma-plasmashell.service", f"20 {SYSTEMD} plasmashell", "21 20 plasmashell", "22 20 kate", "23 22 lsp", f"24 {SYSTEMD} krunner")
    assert ends(program, 22) == [22, 23] and offered(tmp_path, 22), "the bar itself goes on"
    assert not any(ends(program, x) or offered(tmp_path, x) for x in (20, 21, 24))
    put(tmp_path, f"/user.slice/user-{ME}.slice/session-2.scope", "30 1 plasmalogin-hel", "31 30 startplasma-way", "32 31 discord", "33 32 discord", "34 31 kwin_wayland_wr", "35 34 kwin_wayland", "36 35 Xwayland")
    assert ends(program, 33) == [32, 33] and offered(tmp_path, 33)
    assert not any(ends(program, x) or offered(tmp_path, x) for x in (30, 31, 34, 35, 36)), "without them the session is over"
    put(tmp_path, f"/user.slice/user-{ME}.slice/session-3.scope", "40 1 sshd-session", "41 40 bash tty=34820 sid=41", "42 41 vim tty=34820 sid=41", "43 42 gimp tty=34820 sid=41")
    assert ends(program, 43) == [43], "a program from a text console, and not what it was opened from"


def test_the_only_program_in_the_unit_of_the_bar(program, tmp_path, monkeypatch):
    """end-task is a child of the bar's and leaves that out itself: then the unit still is the bar's and not the program's."""
    put(tmp_path, f"{BASE}/session.slice/plasma-plasmashell.service", f"20 {SYSTEMD} plasmashell", "22 20 kate", "23 22 lsp", "29 20 end-task")
    monkeypatch.setattr(program.os, "getpid", lambda: 29)
    assert ends(program, 22) == [22, 23] and offered(tmp_path, 22) and ends(program, 20) == []


def test_the_programs_of_the_desktop_itself_do_not_count_among_a_programs_own(program, tmp_path):
    put(tmp_path, "app-gamescope@1f.service", f"10 {SYSTEMD} gamescope", "11 10 Xwayland", "12 10 dbus-daemon", "13 10 game")
    assert ends(program, 10) == [10, 11, 12, 13]


MANY = """
import os, subprocess, sys, time
def child(depth):
    if os.fork() == 0:
        os.setsid()
        if depth: child(depth - 1)
        while True: time.sleep(0.01); os.fork() == 0 and os._exit(0)
for _ in range(3): child(2)
print("ready", flush=True)
time.sleep(60)
"""


def test_real_processes_end_also_when_they_stand_still_or_start_others(tmp_path, monkeypatch):
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    told = []
    p = subprocess.Popen([sys.executable, "-c", MANY], env={**os.environ, "END_TASK": str(tmp_path)}, stdout=subprocess.PIPE, start_new_session=True)
    other = subprocess.Popen(["sleep", "60"])
    try:
        assert p.stdout.readline() == b"ready\n"
        os.kill(p.pid, signal.SIGSTOP)                          # it hangs

        def process(pid):
            try:
                if f"END_TASK={tmp_path}".encode() not in (program.PROC / f"{pid}/environ").read_bytes().split(b"\0"):
                    return None
                f = (program.PROC / f"{pid}/stat").read_text().rpartition(")")[2].split()
                return program.Process(pid, int(f[19]), int(f[1]), int(f[3]), 0, "x", "/app.slice/app-x@1.service", False, f[0] in "ZX")
            except OSError:
                return None
        monkeypatch.setattr(program, "process", process)
        monkeypatch.setattr(program.syslog, "syslog", lambda _level, text: told.append(text))
        monkeypatch.setattr(program.subprocess, "run", lambda argv, **_: told.append(argv))
        began = time.monotonic()
        assert program.main([str(p.pid), str(other.pid)]) == 0
        assert time.monotonic() - began < program.HIDE and p.wait(5) == -signal.SIGKILL
        time.sleep(0.2)
        assert not [x for x in program.PROC.iterdir() if x.name.isdigit() and (y := process(int(x.name))) and not y.gone] and other.poll() is None
        assert told[0].startswith("ended ") and "app-x@1.service: " in told[0] and str(p.pid) in told[0].split()
        assert told[1] == ["systemctl", "--user", "reset-failed", "--", "app-x@1.service"], "KDE's unit for it would stand among what has failed"
        assert program.main([str(p.pid)]) == 0, "it has ended by itself, and a notice would be wrong"
    finally:
        for one in p, other:
            one.kill()
            one.wait()


def alone(program, monkeypatch, *processes, unit="/app.slice/app-x@1.service"):
    """These real processes, and no others, are a program."""
    at = {p.pid: program.Process(p.pid, 1, 1, 1, 0, f"x{p.pid}", unit, False) for p in processes}
    told, said, lives = [], [], {p.pid: lambda p=p: p.poll() is None for p in processes}
    monkeypatch.setattr(program, "process", lambda pid: at[pid] if pid in at and lives[pid]() else None)
    monkeypatch.setattr(program, "belongs", lambda windows, _others: {pid: p for pid, p in at.items() if lives[pid]()} if any(lives[pid]() for pid in windows) else {})
    monkeypatch.setattr(program.syslog, "syslog", lambda _level, text: told.append(text))
    return told, said


CLOSES = """
import ctypes, threading, time
def other():
    print("ready", flush=True)
    time.sleep(60)
threading.Thread(target=other).start()
time.sleep(0.3)
ctypes.CDLL(None).syscall({"x86_64": 60, "aarch64": 93}[__import__("platform").machine()], 0)
"""


def test_a_real_process_whose_first_thread_is_through(tmp_path):
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    program.SHARED, program.UNIT = re.compile(r"^(0:.*|.+:/.*)$", re.M), re.compile("(?!)")        # in whatever unit the tests run
    p = subprocess.Popen([sys.executable, "-c", CLOSES], stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline() == b"ready\n"
        until = time.monotonic() + 10
        while (state := (program.PROC / f"{p.pid}/stat").read_text().rpartition(")")[2].split()[0]) != "Z" and time.monotonic() < until:
            time.sleep(0.05)
        assert state == "Z" and p.poll() is None, "the kernel calls it a zombie, and it lives"
        assert program.process(p.pid).gone is False
        p.kill()
        time.sleep(0.3)
        assert program.process(p.pid).gone is True
    finally:
        p.kill()
        p.wait()


def test_what_the_kernel_holds_is_told(monkeypatch):
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    p, helper = (subprocess.Popen(["sleep", "60"]) for _ in range(2))
    try:
        told, said = alone(program, monkeypatch, p, helper, unit="/app.slice/app-steam-app1-2.scope")
        real = program.tell
        monkeypatch.setattr(program, "tell", lambda fd, what: None if fd == held[0] else real(fd, what))          # as when it waits for a graphics card
        held, open_ = [], os.pidfd_open

        def opened(pid):
            fd = open_(pid)
            if pid == p.pid:
                held.append(fd)
            return fd
        monkeypatch.setattr(program.os, "pidfd_open", opened)
        monkeypatch.setattr(program, "HIDE", 0.2)
        monkeypatch.setattr(program, "WAITING", 0.4)
        monkeypatch.setattr(program, "STUCK", 0.6)
        monkeypatch.setattr(program, "LIMIT", 0.8)
        ended, code = program.end([p.pid], [], None, said.append)
        assert sorted(ended) == sorted([p.pid, helper.pid]) and code == 1 and said == ["held", "waiting", "stuck"]
        assert f"the kernel held x{p.pid} for 1 seconds, and still does" in told and told[-1] == f"ended 1 processes of app-steam-app1-2.scope: {p.pid}", "`tgos why` looks at the end of the game, which is only now"
        said.clear()
        held.clear()
        monkeypatch.setattr(program, "LIMIT", 60.0)

        def then(word):
            said.append(word)
            if word == "waiting":
                p.kill()                                        # the graphics card has let go of it
        assert program.end([p.pid], [], None, then)[1] == 0 and said == ["held", "waiting"]
    finally:
        for one in p, helper:
            one.kill()
            one.wait()


def test_the_password_comes_before_the_end(monkeypatch):
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    window, helper = (subprocess.Popen(["sleep", "60"]) for _ in range(2))
    try:
        told, said = alone(program, monkeypatch, window, helper)
        its, asked = {}, []
        open_ = os.pidfd_open
        monkeypatch.setattr(program.os, "pidfd_open", lambda pid: its.setdefault(open_(pid), pid) and max(its, key=lambda fd: (its[fd] == pid, fd)))
        root = {window.pid}
        monkeypatch.setattr(program, "may_end", lambda fd: its[fd] not in root)
        monkeypatch.setattr(program, "tell", lambda fd, what, real=program.tell: None if its[fd] in root else real(fd, what))

        def no(processes):
            asked.append(processes)
            return False

        def yes(processes):
            asked.append(processes)
            for pid in processes:
                os.kill(pid, signal.SIGKILL)
            return True
        assert program.end([window.pid], [], no, said.append) == ({}, 3) and asked == [[window.pid]]
        assert window.poll() is None and helper.poll() is None and not told, "nothing has ended when somebody says no"
        its.clear()
        ended, code = program.end([window.pid], [], yes, said.append)
        assert sorted(ended) == sorted([window.pid, helper.pid]) and code == 0 and len(asked) == 2 and not said
        assert window.wait(5) == helper.wait(5) == -signal.SIGKILL
    finally:
        for one in window, helper:
            one.kill()
            one.wait()


def test_what_happens_while_the_question_is_open(monkeypatch):
    """The program ends by itself, or it starts another process that needs the password, too."""
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    window, held, new = (subprocess.Popen(["sleep", "60"]) for _ in range(3))
    try:
        told, said = alone(program, monkeypatch, window, held, new)
        asked, known, real = [], {window.pid, held.pid}, program.belongs
        monkeypatch.setattr(program, "may_end", lambda _fd: False)
        monkeypatch.setattr(program, "tell", lambda *_: None)
        monkeypatch.setattr(program, "HIDE", 0.2)
        monkeypatch.setattr(program, "belongs", lambda *x: {pid: p for pid, p in real(*x).items() if pid in known})

        def yes(processes):
            asked.append(processes)
            if len(asked) == 1:                                # the window's process is still there, as when the kernel holds it, and so the next look finds the new one
                known.add(new.pid)
            else:
                for one in window, held, new:
                    one.kill()
            return True
        ended, code = program.end([window.pid], [], yes, said.append)
        assert asked == [sorted([window.pid, held.pid]), [new.pid]] and sorted(ended) == sorted([window.pid, held.pid, new.pid]) and code == 0
    finally:
        for one in window, held, new:
            one.kill()
            one.wait()
    last = subprocess.Popen(["sleep", "60"])
    try:
        alone(program, monkeypatch, last)

        def gone(_processes):
            last.kill()
            last.wait()
            return False
        assert program.end([last.pid], [], gone, said.append) == ({}, 0) and not said, "nothing is left that needs a password"
    finally:
        last.kill()
        last.wait()


def test_one_question_at_a_time():
    """KAuth gives an answer to everyone who waits for one to the same action."""
    text = (LOOK / "build/menus/endtask.cpp").read_text()
    ask = text[text.index("void EndTask::askForPassword("):]
    assert ask.index("if (asking) {") < ask.index("waiting.append({this, processes});\n        return;") < ask.index("asking = m_asks = true;") < ask.index("xdgActivationToken")
    assert "connect(job, &KJob::result, qApp, &EndTask::nextQuestion, Qt::QueuedConnection);" in text and text.count("end.execute()") == 1
    assert "m_helper.disconnect(this);" in text[text.index("EndTask::~EndTask()"):text.index("void EndTask::start(")], "else it tells of an end that is none, out of what has gone"


@pytest.mark.parametrize("answer, code", [("yes", 0), ("no", 3), ("", 3)])
def test_a_helper_with_more_rights_is_asked_for_only_when_it_stays(monkeypatch, answer, code):
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    window, helper = (subprocess.Popen(["sleep", "60"]) for _ in range(2))
    try:
        told, said = alone(program, monkeypatch, window, helper)
        its, open_ = {}, os.pidfd_open

        def opened(pid):
            fd = open_(pid)
            its[fd] = pid
            return fd
        monkeypatch.setattr(program.os, "pidfd_open", opened)
        monkeypatch.setattr(program, "may_end", lambda fd: its[fd] != helper.pid)
        monkeypatch.setattr(program, "tell", lambda fd, what, real=program.tell: None if its[fd] == helper.pid else real(fd, what))
        monkeypatch.setattr(program, "HIDE", 0.2)

        def line():
            assert said == [("password", helper.pid)] and window.wait(5) == -signal.SIGKILL
            if answer == "yes":
                helper.kill()
            return answer + "\n" * bool(answer)
        monkeypatch.setattr(program, "say", lambda *words: said.append(words))
        monkeypatch.setattr(program.sys, "stdin", type("Bar", (), {"readline": staticmethod(line)}))
        monkeypatch.setattr(program.subprocess, "run", lambda *_, **__: None)
        assert program.main([str(window.pid)]) == code
        assert (helper.poll() is None) == (answer != "yes") and len(told) == (2 if answer == "yes" else 1)
    finally:
        for one in window, helper:
            one.kill()
            one.wait()


def test_nothing_stands_still_after_a_mistake(monkeypatch):
    program = look.program(LOOK / "files/usr/libexec/tgos/end-task")
    p = subprocess.Popen(["sleep", "60"])
    try:
        at, calls = program.Process(p.pid, 1, 1, 1, 0, "x", "/app.slice/app-x@1.service", False), []

        def belongs(*_):
            calls.append(1)
            if len(calls) > 1:
                raise RuntimeError("a mistake")
            return {p.pid: at}
        monkeypatch.setattr(program, "process", lambda _pid: at)
        monkeypatch.setattr(program, "belongs", belongs)
        with pytest.raises(RuntimeError):
            program.end([p.pid], [], None, None)
        assert p.wait(5) == -signal.SIGKILL
    finally:
        p.kill()
        p.wait()


def test_the_entry_stands_above_close_and_the_bar_comes_up_without_it():
    bar = look.program(LOOK / "taskbar.py")
    menu = next(new for old, new in bar.CHANGES["ContextMenu.qml"] if "closeWindowItem" in old)
    assert menu.index('word("EndTask")') < menu.index("id: closeWindowItem") and "tasks.more?.canEnd(process) ?? false" in menu
    assert "readonly property string app: menu.get(" in menu and "tasks.endTask(processes, app, " in menu, "both of the same moment: the buttons can move while the menu is open"
    main = next(new for old, new in bar.CHANGES["main.qml"] if "signal requestLayout" in old)
    assert '"import org.tgos.menus\\nMenus {}"' in main and "catch (error)" in main and 'app === "steam_app_default"' in main


def test_the_menu_of_a_button_opens_with_the_release_and_the_press_shows():
    bar = look.program(LOOK / "taskbar.py")
    old, new = next((old, new) for old, new in bar.CHANGES["Task.qml"] if "Qt.RightButton" in old)
    assert "if (pressed) contextMenuTimer.start()" in old and "onPressedChanged" not in new, "a menu that opens with the press takes the release, and the next press opens nothing"
    assert "onTapped: contextMenuTimer.start()" in new and "onLongPressed: contextMenuTimer.start()" in new
    assert any("rightTapHandler.pressed" in new for _, new in bar.CHANGES["Task.qml"])
