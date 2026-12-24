from test_why_program import *
from test_why_program import pc, quiet, firefox, dump, kernel, unit_ran, journalctl, systemd, NOW, ZED, HANG, FULL, HEX, three, why, as_installed
from test_why_game import at_once, failing, explained, epic_lines, steam_lines, T0, journal
import test_why_game as games
OTHER = FULL.format(uid=os.getuid())
EPIC = f"app-com.epicgames.launcher@{HEX}.service"
def hang(at): return [kernel(x, at + i / 10) for i, x in enumerate(HANG)]
@pytest.mark.parametrize("rows", [[kernel(OTHER, NOW + 30)], [kernel("PM: suspend exit", NOW + 30)]], ids=["memory", "woke"])
def test_P04_what_came_after_the_crash_is_not_its_reason(firefox, rows):
    assert [p.title for p in firefox.check(*rows, dump())] == ["Firefox crashed"]
def test_P06_memory_long_before(firefox):
    assert [p.title for p in firefox.check(kernel(OTHER, NOW - 90), dump())] == ["Firefox crashed"]
def test_P08_card_long_before(firefox):
    assert [p.title for p in firefox.check(*hang(NOW - 90), dump())] == ["Firefox crashed"]
def test_P09_card_after(firefox):
    assert [p.title for p in firefox.check(*hang(NOW + 20), dump())] == ["Firefox crashed"]
def test_P11_full_disk_now(firefox, monkeypatch):
    monkeypatch.setattr(X.shutil, "disk_usage", lambda _p: types.SimpleNamespace(free=1000))
    assert not X.around([X.crashed(L.record(json.dumps(dump(at=NOW - 7200))), firefox.home, systemd())[0]], firefox.home, journalctl()).disk_full
def epic(pc):
    pc.menu("com.epicgames.launcher", "Epic Games Launcher", more="Categories=Game;", command="/home/a/EpicGamesLauncher.AppImage")
def test_P12_a_game_that_started_after_the_crash(pc):
    epic(pc); pc.epic_ran(start=int(NOW) + 4, lasted=30)
    assert len(pc.check(dump(unit=EPIC, comm="Other.exe", exe="/home/a/wine64-preloader"), units={EPIC: ("active", 5, "")})) == 1
def test_P13_another_program_hours_after_a_game(pc):
    epic(pc); pc.epic_ran(start=int(NOW) - 5000, lasted=1000)
    assert len(pc.check(dump(unit=EPIC, comm="Other.exe", exe="/home/a/wine64-preloader"), units={EPIC: ("active", 5, "")})) == 1
def test_P14_the_last_start_is_meant(pc):
    pc.game("5", "Zed"); pc.ran("5", start=int(NOW) - 3000, lasted=1000); pc.ran("5", start=int(NOW) - 1000, lasted=1000)
    assert [p.title for p in pc.check(dump(pid=5001, unit=ZED, comm="zed", exe="/home/a/zed", took=25.0))] == ['"Zed" crashed after 17 minutes']
def test_P15_an_older_start_of_the_system(pc):
    pc.game("5", "Zed")
    assert [p.title for p in pc.check(*unit_ran(NOW - 8000, NOW - 7000), dump(pid=1, unit="app-steam-app5-99.scope", comm="zed", exe="/home/a/zed"))] == ['"Zed" crashed']
def test_P18_only_what_was_handed_over(pc):
    a, b, _ = three(pc); b["__REALTIME_TIMESTAMP"] = str(int((NOW + 3) * 1e6)); b["COREDUMP_TIMESTAMP"] = str(int((NOW + 2) * 1e6))
    assert [p.title for p in pc.check(a, b, first=int(NOW) + 1, last=int(NOW) + 1)] == ['"Alpha" crashed']
def test_P21_a_game_that_ended_long_before_the_desktop_crashed(pc):
    pc.game("5", "Zed"); pc.ran("5", start=int(NOW) - 9000, lasted=1000)
    assert len(pc.check(dump(pid=9, unit=X.DESKTOP["Xwayland"], comm="Xwayland", exe="/usr/bin/Xwayland"), units={X.DESKTOP["Xwayland"]: ("active", 5, "")})) == 1
def test_P25_each_of_a_group_counts_as_told(pc):
    a, b, _ = three(pc)
    assert len(pc.check(a, b)) == 1 and pc.check(b) == []
def test_P26_the_stop_of_the_card_counts_as_told(firefox):
    got, run = [], journalctl(*hang(NOW - 5), dump())
    X.check(X.INSTANCE.fullmatch(f"program-{int(NOW)+1}-{int(NOW)+1}"), firefox.home, lambda p, sent: sent(), run, systemd(), lambda _: None)
    assert graphics.was_told(firefox.home, graphics.stops(NOW - 60, NOW, run)[0])
def test_P28_one_of_two_units(monkeypatch):
    clock, got = [100.0], []; monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    class U:
        next = []
        def rows(self): o, self.next = [L.unit_line(json.dumps(x)) for x in self.next], []; return o
    log = U(); p = X.Programs(got.append, log)
    a, b = unit_ran(NOW - 300, NOW - 200, "app-steam-app5-1.scope"), unit_ran(NOW - 299, NOW, "app-steam-app5-2.scope")
    log.next = [a[0], b[0]]; p.look({}); clock[0] += 100; log.next = [a[1]]; p.look({}); clock[0] += 100; p.look({})
    assert got == []
def test_P31_a_kwin_inside_the_desktop(pc):
    pc.menu("org.test.nested", "Nested")
    u = f"app-org.test.nested@{HEX}.service"
    assert "desktop" not in "".join(p.title for p in pc.check(dump(unit=u, comm="kwin_wayland", exe="/usr/bin/kwin_wayland")))
def test_P38_autostart(pc):
    f = pc.menu("helper", "Helper", ".config/autostart"); u = "app-helper@autostart.service"
    assert pc.check(dump(unit=u, comm="helper", exe="/usr/bin/helper"), units={u: ("inactive", 0, str(f))}) == []
def test_G03_the_end_of_another_game():
    log = L.EpicLog(); z = lambda t: zulu(t)
    log.feed(f"{z(NOW)}  INFO Spawning game process category=Launch.GameSpawning app_id=a:b:Two ")
    assert log.feed(f"{z(NOW+9)}  INFO Game session ended category=Launch.SessionEnded app_id=a:b:One result=unobservable") is None and "Two" in log.running
def test_G04_an_old_log_of_eac(pc):
    pc.epic_ran(lasted=14, failing="SecureBoot"); f = pc.eac("Fortnite", prefix=pc.epic / "compat/compatdata/Fortnite/pfx")
    f.write_text(f.read_text().replace("Launcher finished with: 301,", "Launcher finished, result 301:")); os.utime(f, (T0 - 9000, T0 - 9000))
    assert explained(pc, checks=failing("SB-1"))[1].cause == "not_ready"
def test_G11_days_ago(): assert not L.same_moment(NOW, NOW - 3 * 86400)
def test_G13_the_older_half(pc):
    pc.ran("5", start=int(NOW) - 20, lasted=20); pc.log.rename(pc.log.with_name("gameprocess_log.previous.txt")); pc.log.write_text("")
    assert L.unwritten(pc.home, NOW - 100, NOW + 100, journalctl(*unit_ran(NOW - 20, NOW))) == []
@pytest.mark.parametrize("at", [3000, 7230], ids=["G19", "G20"])
def test_G19_20_the_desktop_crashed_at_another_time(pc, at):
    pc.game("5", "Zed"); pc.ran("5", lasted=7200)
    assert explained(pc, games.recorded(games.crash(T0 + at, comm="Xwayland", pid=9) | {"COREDUMP_USER_UNIT": X.DESKTOP["Xwayland"]}))[1].cause == "normal"
def test_H04_the_watcher_forgets(pc, at_once, monkeypatch):
    pc.game("5", "Zed"); pc.ran("5", start=int(time.time()), lasted=40); pc.log.write_text("\n".join(pc.log.read_text().splitlines()[:2]) + "\n")
    seen = []
    class Card: 
        def __init__(self, *a): pass
        def look(self, s): seen.append(s and s.app)
    monkeypatch.setattr(W, "Card", Card); monkeypatch.setattr(X.Programs, "look", lambda self, wrote: ["5"] if len(seen) == 1 else [])
    W.watch(pc.home, lambda _: None, lambda _: None, 3)
    assert seen == ["5", None, None]
def test_H09_a_program_that_fails_at_its_start(pc):
    pc.game("5", "Zed"); pc.ran("5", lasted=5)
    w = explained(pc, games.recorded(games.crash(T0 + 5, stack="#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n")))[1]
    assert w.notify and "while it was closing" not in w.title
def test_H11_what_ended_last(pc, monkeypatch, capsys):
    pc.game("5", "Zed"); pc.game("6", "Yan")
    monkeypatch.setattr(L.unwritten, "__defaults__", (journalctl(*unit_ran(NOW - 9000, NOW - 8000)),)); pc.ran("6", start=int(NOW) - 300, lasted=200)
    assert '"Yan"' in why(monkeypatch, capsys, pc, [])[1]
def test_H18_a_game_in_an_older_log(pc, at_once):
    seen, d = [], pc.epic / "logs"; d.mkdir(parents=True)
    (d / "EpicGamesLauncher_2026-12-16_01.log").write_text("")
    w = W.Watcher(pc.home, seen.append); w.look(); lines = epic_lines(T0, 90)
    with (d / "EpicGamesLauncher_2026-12-16_01.log").open("a") as f: f.write("\n".join(lines[:2]) + "\n")
    w.look()
    for n in range(2, 6): (d / f"EpicGamesLauncher_2026-12-16_0{n}.log").write_text("x\n"); os.utime(d / f"EpicGamesLauncher_2026-12-16_0{n}.log", (NOW + n, NOW + n))
    os.utime(d / "EpicGamesLauncher_2026-12-16_01.log", (T0, T0)); w.look()
    with (d / "EpicGamesLauncher_2026-12-16_01.log").open("a") as f: f.write("\n".join(lines[2:]) + "\n")
    os.utime(d / "EpicGamesLauncher_2026-12-16_01.log", (T0, T0)); w.look(); w.look()
    assert len(seen) == 1
