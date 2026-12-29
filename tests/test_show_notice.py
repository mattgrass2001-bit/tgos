"""tgos-show-notice, which shows the notices of the programs without a window (E-760, D-386): with stand-ins for the desktop's answers (busctl), notify-send and the clock (sleep)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

HELPERS = Path(__file__).resolve().parents[1] / "image/files/usr/libexec/tgos"


def ran(tmp_path, *argv, full=(), locked=(), refused=0, always=False, limits=False, covered=(), login=None, console=None, program=HELPERS / "tgos-show-notice") -> tuple[int, list[str]]:
    """The program's exit status and what it did, in order: "sleep N", "sent ..." and "refused". `full` holds the desktop's answers about a full-screen program, one for each look, and `covered` those of
    tgos.dashboard.covered (0: one fills the screen with the notices, 1: none does); then it says 1. "asked" is noted for each of them.
    `console` is what the bus says when it is asked whether console mode is in front; None: it was never opened, and nobody asks."""
    (tmp_path / "bin").mkdir(parents=True, exist_ok=login is not None)                                              # `login`: the folder of a login that goes on
    (tmp_path / "did").unlink(missing_ok=True)
    (tmp_path / "covers").write_text("".join(f"{x}\n" for x in covered))
    (tmp_path / "locks").write_text("".join(f"b {x}\n" for x in locked))
    (tmp_path / "looks").write_text("".join(f"{x}\n" for x in full))
    (tmp_path / "refused").write_text("x" * refused)
    for name, does in {
            **({"timeout": f'echo "limit $1" >>{tmp_path}/did; shift; exec "$@"'} if limits else {}),
            "busctl": f'[[ $* == *" org.tgos.Pad1 Front" ]] && {{ [[ $* == *"--auto-start=no call "* ]] || echo "started it" >>{tmp_path}/did; {console or f"echo asked for console mode >>{tmp_path}/did"}; exit; }}\n' + ('echo "b true"' if always else f"""[[ $* == *" GetActive" ]] && from=locks || from=looks
read -r now <{tmp_path}/$from || exit 1; sed -i 1d {tmp_path}/$from; echo "$now\""""),
            "python3": f'[[ "$*" == "-I {COVERED}" ]] || exit 9; echo asked >>{tmp_path}/did; read -r now <{tmp_path}/covers || exit 1; sed -i 1d {tmp_path}/covers; exit "$now"',
            "sleep": f'echo "sleep $1" >>{tmp_path}/did',
            "notify-send": f'if [[ -s {tmp_path}/refused ]]; then truncate -s -1 {tmp_path}/refused; echo refused >>{tmp_path}/did; exit 1; fi; echo "sent $*" >>{tmp_path}/did'}.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    runtime = Path(login or tmp_path / "run")
    if console:
        runtime.mkdir(parents=True, exist_ok=True)
        (runtime / "tgos-console.lock").touch()
    text = Path(program).read_text()
    assert ("/usr/bin/python3 -I" in text) is (program == HELPERS / "tgos-show-notice")                              # another Python on the person's PATH has no gi
    (tmp_path / "program").write_text(text.replace("/usr/bin/python3", "python3"))
    r = subprocess.run(["bash", tmp_path / "program", *argv], env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(runtime)}, capture_output=True, text=True, timeout=60)
    assert r.stderr == ""
    did = (tmp_path / "did").read_text().splitlines() if (tmp_path / "did").exists() else []
    return r.returncode, did if covered else [x for x in did if x != "asked"]


COVERED = "/usr/lib/tgos/src/tgos/dashboard/covered.py"
SENT = "sent --app-name=TGOS --hint=string:desktop-entry:org.tgos.Warnings "


def test_an_ordinary_notice_waits_while_a_program_fills_the_screen_with_the_notices_and_the_person_works_on_another(tmp_path):
    """The desktop holds nothing back then, and the notice appeared behind the game. KWin is asked every 15 seconds only."""
    assert ran(tmp_path, "--urgency=normal", "T", "B", full=["b false"] * 9, covered=[0, 0, 1, 0]) == (
        0, ["asked", "sleep 10", "sleep 5"] * 2 + ["asked", "sleep 5", "asked", "sleep 10", "sleep 5", "asked", "sleep 5", "asked", SENT + "--urgency=normal T B"])


def test_nobody_asks_kwin_while_the_desktop_holds_notices_back_or_for_an_urgent_one(tmp_path):
    assert ran(tmp_path, "--urgency=normal", "T", "B", full=["b true"] * 3 + ["b false"] * 2, covered=[1])[1].count("asked") == 2
    assert ran(tmp_path / "x", "--urgency=critical", "T", "B", covered=[0]) == (0, [SENT + "--urgency=critical T B"])


def test_it_waits_behind_the_lock_screen_where_nobody_would_see_it(tmp_path):
    assert ran(tmp_path, "--urgency=normal", "T", "B", full=["b false"] * 5, locked=["true", "false", "true", "false", "false"], covered=[1] * 5) == (
        0, ["sleep 5", "asked", "sleep 5", "sleep 5", "asked", "sleep 5", "asked", SENT + "--urgency=normal T B"])
    assert ran(tmp_path / "x", "--urgency=critical", "T", "B", locked=["true"]) == (0, [SENT + "--urgency=critical T B"])


def test_that_wait_ends_after_six_hours_too(tmp_path):
    """A tenth of them, in a copy: a look that waits longer counts for longer."""
    short, whole = tmp_path / "short", (HELPERS / "tgos-show-notice").read_text()
    short.write_text(whole.replace("i < 4320", "i < 432").replace("/usr/bin/python3", "python3"))
    assert whole.count("i < 4320") == 1
    code, did = ran(tmp_path, "--urgency=normal", "T", "B", covered=[0] * 150, program=short)
    assert code == 1 and sum(int(x.split()[1]) for x in did if x.startswith("sleep")) == 6 * 60 * 6 and did.count("asked") == 144 and did[-1] == SENT + "--urgency=normal T B"


def test_the_file_that_it_runs_is_in_the_image():
    """image/build/build.sh installs src below /usr/lib/tgos. It is run by itself, so it takes nothing else of TGOS."""
    source = Path(__file__).resolve().parents[1] / "src" / COVERED.partition("/src/")[2]
    assert "\nif __name__ == \"__main__\":\n    sys.exit(main())\n" in source.read_text() and "from ." not in source.read_text() and "import tgos" not in source.read_text()


def test_an_ordinary_notice_waits_until_no_program_fills_the_screen(tmp_path):
    assert ran(tmp_path, "--urgency=normal", "T", "B", full=["b true"] * 3 + ["b false"] * 2) == (0, ["sleep 5"] * 4 + [SENT + "--urgency=normal T B"])


@pytest.mark.parametrize("console, waits", [('echo "v b true"', 0), ('echo "v b false"', 3), ("exit 1", 3)], ids=["in front", "behind a game", "not there"])
def test_the_screens_of_console_mode_show_it_themselves(tmp_path, console, waits):
    """They fill the screen, so the desktop hides an ordinary notice. A person on the couch may not see the desktop for weeks."""
    code, did = ran(tmp_path, "--urgency=normal", "T", "B", full=["b true"] * 2 + ["b false"] * 2, console=console)
    assert code == 0 and did == ["sleep 5"] * (waits or 1) + [SENT + "--urgency=normal T B"]


def test_the_moment_between_a_game_and_its_launcher_is_not_enough(tmp_path):
    assert ran(tmp_path, "--urgency=normal", "T", "B", full=["b true", "b false", "b true", "b false", "b false"]) == (0, ["sleep 5"] * 4 + [SENT + "--urgency=normal T B"])


def test_an_urgent_one_does_not_wait(tmp_path):
    assert ran(tmp_path, "--urgency=critical", "T", "B", full=["b true"] * 3) == (0, [SENT + "--urgency=critical T B"])


def test_it_waits_six_hours_at_most(tmp_path):
    """"Do Not Disturb" can be on for good: then the notice goes into the desktop's list, and the status says that nobody saw it."""
    assert ran(tmp_path, "--urgency=normal", "T", "B", always=True) == (1, ["sleep 5"] * 4320 + [SENT + "--urgency=normal T B"])


def test_a_program_that_tries_again_puts_no_second_copy_into_the_list(tmp_path):
    """tgos-disk-health tries again until somebody saw it. On a PC that stood locked for days, the same notice was in the list four times a day."""
    (tmp_path / "run").mkdir()
    notice, waits = ("--urgency=normal", "T", "B"), ["sleep 5"] * 4320

    def again(*argv, **desktop):
        return ran(tmp_path / "x", *argv, login=tmp_path / "run", **desktop)
    assert again(*notice, always=True) == (1, [*waits, SENT + "--urgency=normal T B"])
    assert (tmp_path / "run/tgos").stat().st_mode & 0o777 == 0o700
    assert again(*notice, always=True) == (1, waits)                                                                # it is there, and still nobody saw it
    assert again("--urgency=normal", "T", "B2", always=True)[1][-1] == SENT + "--urgency=normal T B2"               # another one is another one
    seen = (0, ["sleep 5", SENT + "--urgency=normal T B"])
    assert again(*notice) == seen == again(*notice)                                                                 # it is shown as soon as somebody can see it
    assert again(*notice, always=True) == (1, [*waits, SENT + "--urgency=normal T B"])                              # and what is new after that goes into the list again


def test_without_a_place_for_that_mark_it_goes_into_the_list_as_before(tmp_path):
    (tmp_path / "file").touch()
    for _ in range(2):
        assert ran(tmp_path / "x", "--urgency=normal", "T", "B", login=tmp_path / "file", always=True)[1][-1] == SENT + "--urgency=normal T B"


def test_a_desktop_that_does_not_answer_holds_nothing_up_for_long(tmp_path):
    assert ran(tmp_path, "--urgency=critical", "T", "B", limits=True) == (0, ["limit 30", SENT + "--urgency=critical T B"])


def test_a_desktop_that_cannot_say_it_holds_nothing_up(tmp_path):
    assert ran(tmp_path, "--urgency=normal", "T", "B") == (0, ["sleep 5", SENT + "--urgency=normal T B"])


@pytest.mark.parametrize("refused, status", [(1, 0), (6, 0), (7, 1)])
def test_it_is_sent_until_the_desktop_takes_it(tmp_path, refused, status):
    """Right after the login the desktop may not be ready. The status says whether it was shown: the keyboard's notice is noted as told only then."""
    code, did = ran(tmp_path, "--urgency=critical", "T", "B", refused=refused)
    assert code == status and did.count("refused") == refused and did.count("sleep 10") == min(refused, 6)
    assert (did[-1] == SENT + "--urgency=critical T B") is (status == 0)


def test_only_one_program_calls_notify_send():
    """So each notice has the hint, waits and is sent again."""
    calls = {p.name for p in HELPERS.iterdir() if p.is_file() and any("notify-send" in x and not x.lstrip().startswith("#") for x in p.read_text("utf-8", "replace").splitlines())}
    assert calls == {"tgos-show-notice"}
