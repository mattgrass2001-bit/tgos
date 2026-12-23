"""The notice about a keyboard that was plugged in while the PC was locked (KI-349, D-303): image/files/usr/libexec/tgos/tgos-keyboard-notice, with stand-ins for logind and notify-send.
Which keyboards it is about is tested in tests/test_devices_while_locked.py."""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRAM, UNITS = REPO / "image/files/usr/libexec/tgos/tgos-keyboard-notice", REPO / "image/files/usr/lib/systemd/user"


@pytest.fixture
def run(tmp_path):
    file = tmp_path / "keyboards"

    def program(text=None, user=os.getuid(), old=False):
        """Returns what the notice said: [title, body], or [] without one."""
        if text is not None:
            (tmp_path / "new").write_text(text)
            (tmp_path / "new").rename(file)
        if old:
            os.utime(file, (0, 0))
        for name, does in {"loginctl": f'[[ $1 == show-seat ]] && echo c2 || {{ [[ $2 == c2 ]] && echo {user}; }}', "notify-send": f'printf "%s\\n" "${{@: -2}}" "$LC_ALL $*" >> {tmp_path}/said'}.items():
            (tmp_path / "bin").mkdir(exist_ok=True)
            (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
            (tmp_path / "bin" / name).chmod(0o755)
        (tmp_path / "said").unlink(missing_ok=True)
        ran = subprocess.run(["bash", PROGRAM, file], env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp_path)}, capture_output=True, text=True)
        assert (ran.returncode, ran.stderr) == (0, "")
        return (tmp_path / "said").read_text().splitlines() if (tmp_path / "said").exists() else []
    return program


def test_it_says_the_name_once(run):
    title, body, how = run("Dell KB216\n")
    assert title == "A keyboard was plugged in while the PC was locked" and body.startswith('It calls itself "Dell KB216". If that was you, there is nothing to do. If not, pull it out now')
    assert how.startswith("C.UTF-8 ") and "--urgency=critical" in how                                    # it stays until somebody closes it, and may hold any letters
    assert run() == [] and run("Another\n")[1].startswith('It calls itself "Another".')


@pytest.mark.parametrize("text, says", [
    ("One\nTwo\n", 'It calls itself "One", and there is "Two". If'), ("One\nTwo\nThree\nFour\n", 'It calls itself "One", and there is "Two", and there is "Three". If'),
    ('<a href="x">&amp;\n', 'It calls itself "&lt;a href="x"&gt;&amp;amp;". If'), ("Клавиатура %s\\n\n", 'It calls itself "Клавиатура %s\\n". If')])
def test_names_are_only_names(run, text, says):
    assert run(text)[1].startswith(says)


def test_it_is_silent_without_news_for_this_person(run, tmp_path):
    assert run() == [] and run("") == []
    assert run("Keys\n", user=os.getuid() + 1) == [] and run()[1].startswith('It calls itself "Keys"')            # the person who is at the screen is told, also after another one
    assert run("Old\n", old=True) == []


def test_the_units():
    path, service, build = (UNITS / "tgos-keyboard-notice.path").read_text(), (UNITS / "tgos-keyboard-notice.service").read_text(), (REPO / "image/build/build.sh").read_text()
    keyboards = re.search(r'^KEYBOARDS = Path\("(.*?)"\)', (REPO / "image/files/usr/libexec/tgos/tgos-devices-while-locked").read_text(), re.M)[1]
    assert f"\nPathChanged={keyboards}\n" in path and f"\nConditionPathExists={keyboards}\n" in service and f"file=${{1:-{keyboards}}}\n" in PROGRAM.read_text()
    assert "\nExecStart=/usr/libexec/tgos/tgos-keyboard-notice\n" in service
    for unit in ("tgos-keyboard-notice.path", "tgos-keyboard-notice.service"):
        assert f"\nln -sfn ../{unit} /usr/lib/systemd/user/graphical-session.target.wants/{unit}\n" in build
