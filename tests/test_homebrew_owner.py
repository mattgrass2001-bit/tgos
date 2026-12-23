"""Shells run Homebrew's programs only for the account that Homebrew's folder belongs to (KI-324, D-278): image/build/homebrew-owner.py and /usr/libexec/tgos/tgos-own-homebrew."""
import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("homebrew_owner", REPO / "image/build/homebrew-owner.py")
ho = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ho)
QUESTION = REPO / "image/files/usr/libexec/tgos/tgos-own-homebrew"

# The lines of the base's files that matter here.
LOGIN = '''#!/usr/bin/env bash
if [[ -z "${HOMEBREW_PREFIX:-}" && -d /home/linuxbrew/.linuxbrew && ! "$PATH" =~ "/home/linuxbrew/.linuxbrew" ]]; then
  eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv | grep -Ev '\\bPATH=')"
  export PATH="${PATH}:/home/linuxbrew/.linuxbrew/bin"
fi
'''
COMPLETIONS = '''#!/bin/sh
if [ "x${BASH_VERSION-}" != x -a "x${PS1-}" != x -a "x${BREW_BASH_COMPLETION-}" = x ]; then
    for rc in /home/linuxbrew/.linuxbrew/etc/bash_completion.d/*; do
        . "$rc"
    done
    BREW_BASH_COMPLETION=1
fi
'''
FISH = '''if status --is-interactive
    if test -d /home/linuxbrew/.linuxbrew
        /home/linuxbrew/.linuxbrew/bin/brew shellenv fish | source
    end
end
'''
FILES = {"etc/profile.d/brew.sh": LOGIN, "etc/profile.d/brew-bash-completion.sh": COMPLETIONS, "usr/share/fish/vendor_conf.d/ublue-brew.fish": FISH}
AS_READ = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in FILES.items()}
SUDOERS = "Defaults    env_reset\nDefaults    secure_path = /usr/local/sbin:/usr/bin:/home/linuxbrew/.linuxbrew/bin\nroot\tALL=(ALL) \tALL\n"


@pytest.fixture
def base(tmp_path):
    root = tmp_path / "root"
    for name, text in {**FILES, "etc/sudoers": SUDOERS, "usr/bin/bbrew-helper": "/home/linuxbrew/.linuxbrew/bin/brew", "usr/libexec/tgos/tgos-own-homebrew": "/home/linuxbrew"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    (root / "usr/bin/uupd").write_bytes(b"\x7fELF /home/linuxbrew/.linuxbrew")
    (root / "etc/a-link").symlink_to("/home/linuxbrew/.linuxbrew")
    return root


# --- whose folder is it?
@pytest.mark.parametrize("me, upper, lower, own", [
    (1000, 1000, 1000, True), (1000, 0, 1000, True), (1001, 1001, 1001, True),
    (0, 1000, 1000, False), (0, 0, 0, False), (0, 0, 1000, False), (1001, 1000, 1000, False), (1001, 1000, 1001, False), (1000, 1000, 1001, False), (1000, 0, 0, False), (1001, 0, 1000, False),
    (1000, 1000, None, False), (1000, None, None, False), (100, 1000, 1000, False), (1000, 100, 1000, False), (None, 1000, 1000, False),
], ids=["the first account", "an upper folder of root", "another owner", "root", "root's own", "root, upper folder of its own", "the second account", "the second account's in a folder of the first", "somebody else's inside",
        "root's folder", "somebody else, upper folder of root", "no Homebrew", "nothing at all", "a number that begins alike", "an upper folder with such a number", "no answer who it is"])
def test_only_the_owner_gets_a_yes(me, upper, lower, own, tmp_path):
    for name, lines in (("id", [f"echo {me}"] if me is not None else ["exit 1"]), ("stat", [f"echo {n}" for n in (upper, lower) if n is not None] + [f"exit {int(lower is None)}"])):
        (tmp_path / name).write_text("\n".join(["#!/bin/sh", *lines]) + "\n")
        (tmp_path / name).chmod(0o755)
    text = QUESTION.read_text()
    assert text.count("/usr/bin/id -u") == 1 and text.count("/usr/bin/stat -c %u /home/linuxbrew/ /home/linuxbrew/.linuxbrew/ ") == 1
    done = subprocess.run(["sh", "-c", text.replace("/usr/bin/", f"{tmp_path}/")], capture_output=True, text=True)
    assert (done.returncode, done.stdout, done.stderr) == (0 if own else 1, "", "")


def test_a_link_in_the_place_of_the_folder_is_followed(tmp_path):
    """The one who owns the upper folder can put a link to a folder of somebody else there. `stat` with the slash at the end looks at what lies behind it, as the shells do."""
    text = QUESTION.read_text().replace("/home/linuxbrew", str(tmp_path / "homebrew")).replace("$(/usr/bin/id -u)", str(tmp_path.stat().st_uid or 4242))
    (tmp_path / "homebrew").mkdir()
    (tmp_path / "homebrew/.linuxbrew").symlink_to("/proc/1" if tmp_path.stat().st_uid else "/usr")               # root's
    assert subprocess.run(["sh", "-c", text]).returncode == 1
    (tmp_path / "homebrew/.linuxbrew").unlink()
    assert subprocess.run(["sh", "-c", text], capture_output=True).returncode == 1


# --- the shells ask
@pytest.mark.parametrize("answer", [0, 1])
@pytest.mark.parametrize("name", ["etc/profile.d/brew.sh", "etc/profile.d/brew-bash-completion.sh"])
def test_a_shell_runs_nothing_of_it_without_a_yes(base, name, answer, tmp_path):
    assert ho.main(base, AS_READ) is None
    prefix, ask, heard = tmp_path / "homebrew/.linuxbrew", tmp_path / "ask", tmp_path / "heard"
    for file, text in (("bin/brew", f"#!/bin/sh\necho ran >> {heard}\n"), ("etc/bash_completion.d/brew", f"echo ran >> {heard}\n")):
        (prefix / file).parent.mkdir(parents=True)
        (prefix / file).write_text(text)
        (prefix / file).chmod(0o755)
    ask.write_text(f"#!/bin/sh\nexit {answer}\n")
    ask.chmod(0o755)
    text = (base / name).read_text()
    assert text.count(ho.ASK) == 1
    text = text.replace("/home/linuxbrew/.linuxbrew", str(prefix)).replace(ho.ASK, str(ask))
    done = subprocess.run(["bash", "-e", "-u", "-c", f"PS1=x\n{text}\necho \"PATH=$PATH\""], env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    assert (done.returncode, done.stderr) == (0, "") and heard.exists() is (answer == 0)
    assert (str(prefix) in done.stdout) is (answer == 0 and name.endswith("/brew.sh"))


def test_what_the_build_changes(base):
    assert ho.main(base, AS_READ) is None
    for name, text in FILES.items():
        old, new = text.splitlines(), (base / name).read_text().splitlines()
        assert [(a, b) for a, b in zip(old, new, strict=True) if a != b] == [next((a, b) for a, b in zip(old, new) if ho.ASK in b)]
        assert new.index(next(line for line in new if ho.ASK in line)) < min(n for n, line in enumerate(new) if "/.linuxbrew/" in line)
    assert (base / "etc/sudoers").read_text() == SUDOERS.replace(":/home/linuxbrew/.linuxbrew/bin", "")


def test_a_base_whose_sudo_does_not_look_there_is_fine(base):
    (base / "etc/sudoers").write_text(calm := SUDOERS.replace(":/home/linuxbrew/.linuxbrew/bin", ""))
    assert ho.main(base, AS_READ) is None and (base / "etc/sudoers").read_text() == calm


# --- and the build stops
def put(name, text):
    def change(base):
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        (base / name).write_text(text)
    return change


@pytest.mark.parametrize("change, says", [
    (put("etc/profile.d/brew.sh", LOGIN + "# new\n"), "/etc/profile.d/brew.sh has changed"), (put("etc/profile.d/brew-bash-completion.sh", COMPLETIONS + "# new\n"), "brew-bash-completion.sh has changed"),
    (put("usr/share/fish/vendor_conf.d/ublue-brew.fish", FISH + "# new\n"), "ublue-brew.fish has changed"), (lambda base: (base / "etc/profile.d/brew.sh").unlink(), "/etc/profile.d/brew.sh is not there"),
    (put("etc/sudoers", SUDOERS.replace(":/home/linuxbrew/.linuxbrew/bin", ":/home/linuxbrew/.linuxbrew/bin:/usr/sbin")), "/etc/sudoers names"), (put("etc/sudoers", SUDOERS * 2), "/etc/sudoers names"),
    (put("etc/sudoers", SUDOERS + "%x ALL=(root) /home/linuxbrew/.linuxbrew/bin/y\n"), "/etc/sudoers names"),
    (put("etc/profile.d/another.sh", ". /home/linuxbrew/.linuxbrew/x"), "something else names /home/linuxbrew/.linuxbrew: read as whom it runs what lies there (KI-324): etc/profile.d/another.sh"),
    (put("usr/lib/systemd/system/another.service", "ExecStart=/home/linuxbrew/.linuxbrew/bin/x"), "usr/lib/systemd/system/another.service"), (put("etc/sudoers.d/brew", "Defaults secure_path=/home/linuxbrew/.linuxbrew/bin"), "etc/sudoers.d/brew"),
    (put("usr/share/zsh/site/brew.zsh", "/home/linuxbrew/.linuxbrew/bin/brew shellenv"), "usr/share/zsh/site/brew.zsh"),
], ids=["new login file", "new completions", "new fish", "no login file", "sudo in the middle", "sudo twice", "a rule of sudo", "another file of the shells", "another service", "another file of sudo", "zsh"])
def test_the_build_stops_at_what_nobody_has_read(base, change, says):
    change(base)
    before = {f: f.read_bytes() for f in base.rglob("*") if f.is_file()}
    assert says in (ho.main(base, AS_READ) or "")
    assert before == {f: f.read_bytes() for f in base.rglob("*") if f.is_file()}


@pytest.mark.parametrize("name", list(ho.CHANGES))
def test_the_build_stops_when_the_place_is_gone(base, name):
    text = (base / name).read_text().replace(ho.CHANGES[name][0], "")
    (base / name).write_text(text)
    assert "has no single place" in ho.main(base, {**AS_READ, name: hashlib.sha256(text.encode()).hexdigest()})


def test_the_build_ends_when_the_step_does():
    lines = (REPO / "image/build/build.sh").read_text().splitlines()
    assert lines.count('python3 "$CTX/image/build/homebrew-owner.py"') == 1 and any(re.match(r"set -\w*e", line) for line in lines)
    assert any(line.startswith("visudo -cf /etc/sudoers") for line in lines[lines.index('python3 "$CTX/image/build/homebrew-owner.py"'):])
    done = subprocess.run([sys.executable, REPO / "image/build/homebrew-owner.py", REPO / "tests/vectors"], capture_output=True, text=True)
    assert done.returncode == 1 and "/etc/profile.d/brew.sh is not there" in done.stderr
