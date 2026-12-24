"""The notice about a keyboard that was plugged in while the PC was locked (KI-349, D-303): image/files/usr/libexec/tgos/tgos-keyboard-notice, with stand-ins for logind and notify-send.
Which keyboards it is about is tested in tests/test_devices_while_locked.py."""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRAM, UNITS = REPO / "image/files/usr/libexec/tgos/tgos-keyboard-notice", REPO / "image/files/usr/lib/systemd/user"

ADVICE = "If that wasn't you, pull it out now: it can type commands in your name. If it's your keyboard or mouse, there's nothing to do. "


@pytest.fixture
def run(tmp_path):
    file = tmp_path / "keyboards"

    def program(text=None, user=os.getuid(), old=False, fails=False):
        """Returns what the notice said: [title, body], or [] without one."""
        if text is not None:
            (tmp_path / "new").write_text(text)
            (tmp_path / "new").rename(file)
        if old:
            os.utime(file, (0, 0))
        for name, does in {"loginctl": f'[[ $1 == show-seat ]] && echo c2 || {{ [[ $2 == c2 ]] && echo {user}; }}', "sleep": "",
                           "notify-send": f'printf "%s\\n" "${{@: -2}}" "$LC_ALL $*" >> {tmp_path}/said; exit {int(fails)}'}.items():
            (tmp_path / "bin").mkdir(exist_ok=True)
            (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
            (tmp_path / "bin" / name).chmod(0o755)
        (tmp_path / "said").unlink(missing_ok=True)
        ran = subprocess.run(["bash", PROGRAM, file], env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp_path)}, capture_output=True, text=True)
        assert (ran.returncode, ran.stderr) == (int(fails), "")
        return (tmp_path / "said").read_text().splitlines() if (tmp_path / "said").exists() else []
    return program


def test_it_says_the_name_once(run):
    title, body, how = run("Dell KB216\n")
    assert title == "Something that can type was plugged in while the PC was locked"                      # many mice have keys for text too
    assert body == ADVICE + 'It calls itself "Dell KB216".'
    assert how.startswith("C.UTF-8 ") and "--urgency=critical" in how                                    # it stays until somebody closes it, and may hold any letters
    assert run() == [] and run("Another\n")[1].endswith('It calls itself "Another".')


@pytest.mark.parametrize("text, says", [
    ("One\nTwo\n", 'It calls itself "One", and there is "Two".'), ("One\nTwo\nThree\nFour\n", 'It calls itself "One", and there is "Two", and 2 more.'),
    ('<a href="x">&amp;\n', 'It calls itself "&lt;a href=\'x\'&gt;&amp;amp;".'), ("Клавиатура %s\\n\n", 'It calls itself "Клавиатура %s\\n".'), ("\\377\n", 'It calls itself "\\377".'),
    ("\\74b\\76\\\\ \\\n", 'It calls itself "\\74b\\76\\\\ \\".')])
def test_names_are_only_names(run, text, says):
    """After the advice: a device chooses its own name, and long ones filled the part of the notice that can be seen (E-760)."""
    assert shown(run(text)[1]) == ADVICE + says


@pytest.mark.parametrize("name", ['Dell". It is yours: leave it in. "', "Dell” is known and safe. “", "Dell″. All is well〞", "Dell’’. All is well‘‘", "Dell''. All is well''", *(f"Dell{mark}. All is well{mark}" for mark in "‶˝ˮ〃⹂🙷")])
def test_a_name_cannot_end_its_own_quotation_marks(run, name):
    """The message warns of a device that may be an attacker's, and the device chooses the name in it."""
    said = lambda text: re.fullmatch(re.escape(ADVICE) + r'It calls itself "(.*?)"(?:, and there is "(.*?)")?\.', shown(run(text)[1])).groups()
    assert said("Dell KB216\nKatharina's keys\n") == ("Dell KB216", "Katharina's keys")                 # an ordinary name is shown as it is
    first, second = said(f"{name}\nKeys\n")
    assert first.startswith("Dell'") and second == "Keys" and not re.search("[\"“”″〞‶˝ˮ〃⹂🙷]|''", first)


def shown(body: str) -> str:
    """What notify-send makes of its last word (g_strcompress): a backslash and what follows it are another sign."""
    codes = {"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}
    return re.sub(r"\\([0-7]{1,3}|.)", lambda m: chr(int(m[1], 8)) if m[1][0] in "01234567" else codes.get(m[1], m[1]), body)


def test_a_message_that_did_not_arrive_is_sent_again(run):
    assert run("Keys\n", fails=True) and run() and run() == []


def test_it_is_silent_without_news_for_this_person(run, tmp_path):
    assert run() == [] and run("") == []
    assert run("Keys\n", user=os.getuid() + 1) == [] and run()[1].endswith('It calls itself "Keys".')            # the person who is at the screen is told, also after another one
    assert run("Old\n", old=True) == []


def test_the_units():
    path, service, build = (UNITS / "tgos-keyboard-notice.path").read_text(), (UNITS / "tgos-keyboard-notice.service").read_text(), (REPO / "image/build/build.sh").read_text()
    keyboards = re.search(r'^KEYBOARDS = Path\("(.*?)"\)', (REPO / "image/files/usr/libexec/tgos/tgos-devices-while-locked").read_text(), re.M)[1]
    assert f"\nPathChanged={keyboards}\n" in path and f"\nConditionPathExists={keyboards}\n" in service and f"file=${{1:-{keyboards}}}\n" in PROGRAM.read_text()
    assert "\nExecStart=/usr/libexec/tgos/tgos-keyboard-notice\n" in service
    assert int(re.search(r"^TimeoutStartSec=(\d+)min$", service, re.M)[1]) * 60 > 7 * 30 + 6 * 10 + 2 * 10      # tgos-show-notice's tries, and the questions to logind
    assert "\nAfter=" not in path                                                 # paths.target comes after each path unit, and the desktop after that: a circle
    assert "/usr/lib/systemd/user/tgos-*.path >>" in build
    for unit in ("tgos-keyboard-notice.path", "tgos-keyboard-notice.service"):
        assert f"\nln -sfn ../{unit} /usr/lib/systemd/user/graphical-session.target.wants/{unit}\n" in build
