"""tgos-show-notice, which shows the notices of the programs without a window (E-760, D-386): with stand-ins for the desktop's answers (busctl), notify-send and the clock (sleep)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

HELPERS = Path(__file__).resolve().parents[1] / "image/files/usr/libexec/tgos"


def ran(tmp_path, *argv, full=(), refused=0, always=False, limits=False, console="exit 1") -> tuple[int, list[str]]:
    """The program's exit status and what it did, in order: "sleep N", "sent ..." and "refused". `full` holds the desktop's answers about a full-screen program, one for each look, and
    `console` is what the bus says when it is asked whether console mode is in front."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "looks").write_text("".join(f"{x}\n" for x in full))
    (tmp_path / "refused").write_text("x" * refused)
    for name, does in {
            **({"timeout": f'echo "limit $1" >>{tmp_path}/did; shift; exec "$@"'} if limits else {}),
            "busctl": f'[[ $* == *" org.tgos.Pad1 Front" ]] && {{ [[ $* == *"--auto-start=no call "* ]] || echo "started it" >>{tmp_path}/did; {console}; exit; }}\n' + ('echo "b true"' if always else f'read -r now <{tmp_path}/looks || exit 1; sed -i 1d {tmp_path}/looks; echo "$now"'),
            "sleep": f'echo "sleep $1" >>{tmp_path}/did',
            "notify-send": f'if [[ -s {tmp_path}/refused ]]; then truncate -s -1 {tmp_path}/refused; echo refused >>{tmp_path}/did; exit 1; fi; echo "sent $*" >>{tmp_path}/did'}.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    r = subprocess.run([HELPERS / "tgos-show-notice", *argv], env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin"}, capture_output=True, text=True, timeout=60)
    assert r.stderr == ""
    return r.returncode, (tmp_path / "did").read_text().splitlines()


SENT = "sent --app-name=TGOS --hint=string:desktop-entry:org.tgos.Dashboard "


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
