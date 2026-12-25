"""Somebody else is still logged in when the PC restarts (tgos.others): who counts, what `ujust tgos-mode` then says, and that it changes nothing for one person alone.

The stand-in for loginctl prints what systemd 262's prints for the same sessions; the sessions are made up."""
from __future__ import annotations

import json
import sys
import time

import pytest

from test_command_line import CLOSED, PROGRAM, needs_just, nothing_of_this_machine, ujust  # noqa: F401  (fixtures)
from tgos import mode, others

ME, ANNA = 1000, 1001
MINE = ("2", ME, "user", "wayland", "active")
LOGIN_SCREEN = ("c1", 980, "greeter", "wayland", "online")
HERS = ("5", ANNA, "user", "wayland", "online")
LOGINCTL = """#!{python} -I
import sys
sessions = {sessions!r}
if sys.argv[1:] == ["list-sessions", "--json=short"]:
    import json
    print(json.dumps([{{"session": i, "uid": uid, "user": "somebody", "seat": "seat0", "leader": 1, "class": c, "tty": "tty2", "idle": False, "since": None}} for i, uid, c, _t, _s in sessions]))
else:
    assert sys.argv[1:6] == ["show-session", "-p", "Type", "-p", "State"], sys.argv
    about = {{i: f"Type={{t}}\\nState={{s}}\\n" for i, _uid, _c, t, s in sessions}}
    print("\\n".join(about[i] for i in sys.argv[6:]), end="")
"""


@pytest.fixture
def logind(tmp_path, monkeypatch):
    """`logind(*sessions)`: from then on these sessions are there; `logind(text=...)`: loginctl is this shell script."""
    program = tmp_path / "loginctl"
    monkeypatch.setattr(others, "LOGINCTL", str(program))

    def set_to(*sessions, text=None):
        program.write_text(f"#!/bin/bash\n{text}\n" if text is not None else LOGINCTL.format(python=sys.executable, sessions=sessions))
        program.chmod(0o755)
        return program
    return set_to


@pytest.mark.parametrize("sessions, there", [
    ([MINE, LOGIN_SCREEN], False), ([], False), ([MINE, HERS, LOGIN_SCREEN], True), ([HERS], True), ([("7", ANNA, "user", "tty", "active"), MINE], True), ([MINE, (*HERS[:3], "x11", "online")], True),
    ([MINE, ("3", ME, "user", "tty", "online")], False), ([MINE, (*HERS[:4], "closing")], False), ([MINE, ("9", ANNA, "background", "unspecified", "active")], False),
    ([MINE, ("9", ANNA, "manager", "unspecified", "active")], False), ([MINE, ("9", ANNA, "user", "unspecified", "active")], False),
    ([MINE, (*HERS[:4], "closing"), ("8", 1002, "user", "wayland", "online")], True), ([MINE, ("1", 999, "user", "wayland", "online")], True),
], ids=["one person", "nobody", "two desktops", "called for somebody without a session", "a text session", "an X11 desktop", "twice the same person", "she is logging out", "a job of hers", "her services", "a service in her name",
        "one is logging out and one is there", "the first account of the PC"])
def test_who_counts_as_somebody_else(logind, sessions, there):
    logind(*sessions)
    assert others.somebody_else(ME) is there


@pytest.mark.parametrize("env, hers, there", [({"SUDO_UID": str(ME)}, False, False), ({"PKEXEC_UID": str(ME)}, False, False), ({"SUDO_UID": str(ME)}, True, True), ({"PKEXEC_UID": str(ME)}, True, True),
                                             ({}, False, True), ({"SUDO_UID": "me"}, False, True), ({"SUDO_UID": "", "PKEXEC_UID": str(ME)}, False, False)])
def test_with_sudo_and_pkexec_the_own_desktop_is_not_somebody_elses(logind, monkeypatch, env, hers, there):
    logind(MINE, *[HERS] * hers)
    for name in ("SUDO_UID", "PKEXEC_UID"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(others.os, "getuid", lambda: 0)
    assert others.somebody_else() is there
    monkeypatch.setattr(others.os, "getuid", lambda: ANNA)                         # no root: the words of somebody's own environment count for nothing
    assert others.somebody_else() is True


@pytest.mark.parametrize("text", ["exit 1", "echo no JSON", "echo '{\"a\": 1}'", "echo '[1]'", "echo '[{\"class\": \"user\"}]'", "printf '\\xff'", "sleep 30", None])
def test_without_an_answer_nobody_is_there(logind, monkeypatch, text):
    """Also within the time limit: the dashboard asks when somebody presses a button."""
    monkeypatch.setattr(others, "SECONDS", 0.5)
    if text is not None:
        logind(text=text)
    began = time.monotonic()
    assert others.somebody_else(ME) is False and time.monotonic() - began < 5


def test_an_end_between_the_two_questions(logind):
    """loginctl knows the session from the list no more: it writes an error, and says nothing about it."""
    logind(text=f"""[[ $1 == list-sessions ]] && echo '{json.dumps([{"session": "5", "uid": ANNA, "class": "user"}])}' || {{ echo "Failed to get session: No session '5' known" >&2; exit 1; }}""")
    assert others.somebody_else(ME) is False


# --- `ujust tgos-mode` ---------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def recipe(ujust, logind, tmp_path):  # noqa: F811
    """The real recipe with the real `tgos mode --ask-first`; every other command of `tgos` is the stand-in's, and so is pkexec."""
    stand_in = (tmp_path / "bin/tgos").rename(tmp_path / "bin/tgos-stand-in")
    (tmp_path / "bin/tgos").write_text(f"#!{sys.executable} -I\n{PROGRAM}from tgos import others\nimport os\nothers.LOGINCTL = {str(tmp_path / 'loginctl')!r}\nos.getuid = lambda: {ME}\n"
                                       f"if '--ask-first' not in sys.argv: os.execv({str(stand_in)!r}, ['tgos', *sys.argv[1:]])\nsys.exit(cli.main())\n")
    (tmp_path / "bin/tgos").chmod(0o755)
    return ujust


@needs_just
@pytest.mark.parametrize("word", ["general", "protected"])
def test_the_recipe_asks_before_the_password_if_somebody_else_is_there(recipe, logind, word):
    logind(MINE, HERS)
    question = f"{others.LOSES}\nRestart anyway? [y/N] "
    code, out = recipe("tgos-mode", word, input="n\n")
    assert (code, out) == (1, question + "n\nNothing was changed.\n")
    code, out = recipe("tgos-mode", word, input="\n")                 # Enter alone is no yes
    assert (code, out) == (1, question + "\nNothing was changed.\n")
    code, out = recipe("tgos-mode", word)                             # nobody can answer: /dev/null, a menu entry
    assert (code, out) == (1, question + "\nNobody answered, so nothing was changed. Run this in Terminal to answer, or log the other person out first.\n")
    code, out = recipe("tgos-mode", word, input="Yes\n")
    assert code == 0 and out.startswith(question + "Yes\n") and f"TGOS <mode> <{word}> <--reboot>" in out
    code, out = recipe("tgos-mode", word, input="y\n", **CLOSED)
    assert code == 126 and out.endswith("You closed the password window, so nothing was changed.\n")


@needs_just
def test_one_person_alone_is_asked_nothing_new(recipe, logind):
    logind(MINE, LOGIN_SCREEN)
    code, out = recipe("tgos-mode", "general")
    assert code == 0 and "Somebody" not in out and "y/N" not in out and "TGOS <mode> <general> <--reboot>" in out
    logind(MINE, HERS)
    assert "Somebody" not in recipe("tgos-mode")[1] and "Somebody" not in recipe("tgos-mode", "generel")[1]             # no restart, no question


def test_the_question_changes_nothing_itself(logind, monkeypatch, capsys):
    """`tgos mode general --reboot --ask-first` too: it's the question alone."""
    logind(MINE, LOGIN_SCREEN)
    monkeypatch.setattr(others.os, "getuid", lambda: ME)
    monkeypatch.setattr(mode, "select", lambda *a: pytest.fail("changed the mode"))
    assert mode.main(["general", "--reboot", "--ask-first"]) == 0 and capsys.readouterr() == ("", "")
