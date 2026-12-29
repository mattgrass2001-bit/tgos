"""Nothing out of Homebrew's folder runs for another account than its owner (KI-324, D-278, D-279): image/build/homebrew-owner.py, /usr/libexec/tgos/tgos-own-homebrew and the update of its programs."""
import configparser
import hashlib
import importlib.util
import json
import re
import shutil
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


UPDATE = '{"modules": {"distrobox": {"disable": true}}}'
KNOWN_TEXT = "#!/bin/sh\n  /home/linuxbrew/.linuxbrew/bin/brew x\n"
SUNSHINE = 'modprobe uhid\nprogram=$(readlink -f "$(which sunshine)")\necho "$program"\n'
UNITS = REPO / "image/files/usr/lib/systemd/system"


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setitem(ho.KNOWN, "usr/bin/bbrew-helper", hashlib.sha256(KNOWN_TEXT.splitlines()[1].strip().encode()).hexdigest())
    root = tmp_path / "root"
    for name, text in {**FILES, "etc/sudoers": SUDOERS, "usr/lib/uupd/config.json": UPDATE, "usr/bin/bbrew-helper": KNOWN_TEXT, "usr/libexec/sunshine-postinst": SUNSHINE, "usr/libexec/tgos/tgos-own-homebrew": "/home/linuxbrew"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    (root / "usr/bin/uupd").write_bytes(b"\x7fELF /home/linuxbrew/.linuxbrew")
    (root / "etc/a-link").symlink_to(root / "usr/bin/bbrew-helper")                                          # a file that is known, under another name
    return root


# --- whose folder is it?
@pytest.mark.parametrize("me, upper, lower, own", [
    (1000, 1000, 1000, True), (1000, 0, 1000, True), (1001, 1001, 1001, True),
    (0, 1000, 1000, False), (0, 0, 0, False), (0, 0, 1000, False), (1001, 1000, 1000, False), (1001, 1000, 1001, False), (1000, 1000, 1001, False), (1000, 0, 0, False), (1001, 0, 1000, False),
    (1000, 1000, None, False), (1000, None, None, False), (100, 1000, 1000, False), (1000, 100, 1000, False), (None, 1000, 1000, False),
], ids=["the first account", "an upper folder of root", "another owner", "root", "root's own", "root, upper folder of its own", "the second account", "the second account's in a folder of the first", "somebody else's inside",
        "root's folder", "somebody else, upper folder of root", "no Homebrew", "nothing at all", "a number that begins alike", "an upper folder with such a number", "no answer who it is"])
def test_only_the_owner_gets_a_yes(me, upper, lower, own, tmp_path):
    for name, lines in (("id", [f"echo {me}"] if me is not None else ["exit 1"]), ("stat", [f"echo {n}" for n in (upper, lower) if n is not None] + (["echo no such folder >&2; exit 1"] if lower is None else []))):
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


def test_a_known_file_may_change_elsewhere(base):
    (base / "usr/bin/bbrew-helper").write_text("# new\n" + KNOWN_TEXT.replace("  /home", "\t/home"))
    assert ho.main(base, AS_READ) is None


@pytest.mark.parametrize("place", ["usr/bin", ".linuxbrew/bin", None])
def test_sunshine_is_still_found_for_the_right_to_see_the_screen(base, place, tmp_path):
    """`ujust setup-sunshine` has root run this with sudo's own PATH, in which Homebrew is no longer."""
    assert ho.main(base, AS_READ) is None
    if place:
        (tmp_path / place).mkdir(parents=True)
        (tmp_path / place / "sunshine").write_text("#!/bin/sh\n")
        (tmp_path / place / "sunshine").chmod(0o755)
    text = (base / "usr/libexec/sunshine-postinst").read_text().replace("modprobe uhid\n", "").replace("/home/linuxbrew", str(tmp_path))
    done = subprocess.run(["sh", "-c", text], env={"PATH": f"{tmp_path}/usr/bin:/usr/bin:/bin"}, capture_output=True, text=True)
    assert done.stdout.strip() == (str(tmp_path / place / "sunshine") if place else "")


def test_a_base_without_sunshines_script_is_fine(base):
    (base / "usr/libexec/sunshine-postinst").unlink()
    assert ho.main(base, AS_READ) is None and not (base / "usr/libexec/sunshine-postinst").exists()


def test_the_daily_update_leaves_homebrew_alone(base):
    assert ho.main(base, AS_READ) is None
    assert json.loads((base / "usr/lib/uupd/config.json").read_text()) == {"modules": {"distrobox": {"disable": True}, "brew": {"disable": True}}}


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
    (put("etc/profile.d/another.sh", ". /home/linuxbrew/.linuxbrew/x"), "these name /home/linuxbrew/.linuxbrew in a new way: read as whom they run what lies there (KI-324): etc/profile.d/another.sh"),
    (put("usr/lib/systemd/system/another.service", "ExecStart=/home/linuxbrew/.linuxbrew/bin/x"), "usr/lib/systemd/system/another.service"), (put("etc/sudoers.d/brew", "Defaults secure_path=/home/linuxbrew/.linuxbrew/bin"), "etc/sudoers.d/brew"),
    (put("usr/share/zsh/site/brew.zsh", "/home/linuxbrew/.linuxbrew/bin/brew shellenv"), "usr/share/zsh/site/brew.zsh"),
    (lambda base: (base / "usr/lib/uupd/config.json").unlink(), "/usr/lib/uupd/config.json is not there"), (put("usr/lib/uupd/config.json", "[1]"), "not as it was"), (put("usr/lib/uupd/config.json", '{"modules": '), "not as it was"),
    (put("usr/lib/uupd/config.json", '{"modules": {"brew": false}}'), "not as it was"),
    (put("usr/bin/bbrew-helper", KNOWN_TEXT + "/home/linuxbrew/.linuxbrew/bin/y\n"), "usr/bin/bbrew-helper"), (put("usr/share/yafti/yafti.yml", "sudo /home/linuxbrew/.linuxbrew/bin/x"), "usr/share/yafti/yafti.yml"),
    (put("usr/share/ublue-os/bazaar/new.py", "/home/linuxbrew/.linuxbrew/bin/x"), "bazaar/new.py"), (put("usr/libexec/sunshine-postinst", "command -v sunshine\n"), "sunshine-postinst has changed"),
], ids=["new login file", "new completions", "new fish", "no login file", "sudo in the middle", "sudo twice", "a rule of sudo", "another file of the shells", "another service", "another file of sudo", "zsh", "no settings of the update", "a list", "half a file", "another kind of settings", "a known file with a new line", "the portal", "the store", "sunshine"])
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
    assert sum(line.startswith("[[ $(uupd config-dump | jq .modules.brew.disable) == true ]] || {") and line.endswith("exit 1; }") for line in lines) == 1
    done = subprocess.run([sys.executable, REPO / "image/build/homebrew-owner.py", REPO / "tests/vectors"], capture_output=True, text=True)
    assert done.returncode == 1 and "/etc/profile.d/brew.sh is not there" in done.stderr


# --- the update of Homebrew's programs
@pytest.mark.parametrize("own, there, fails, ran, code", [
    (True, True, "", ["update", "upgrade -y"], 0), (False, True, "", [], 0), (True, False, "", [], 0), (True, True, "update", ["update"], 1), (True, True, "upgrade", ["update", "upgrade -y"], 1),
], ids=["healthy", "another account's", "no Homebrew", "the list is not to be had", "a program cannot be updated"])
def test_homebrews_programs_are_updated_by_their_owner(own, there, fails, ran, code, tmp_path):
    ask, brew, heard = tmp_path / "ask", tmp_path / "brew", tmp_path / "heard"
    ask.write_text(f"#!/bin/sh\nexit {int(not own)}\n")
    brew.write_text(f'#!/bin/sh\necho "$HOMEBREW_NO_SUDO $*" >> {heard}\n[ "$1" != "{fails}" ]\n')
    ask.chmod(0o755)
    brew.chmod(0o755 if there else 0o644)
    text = (REPO / "image/files/usr/libexec/tgos/tgos-homebrew-update").read_text()
    assert text.count("/usr/libexec/tgos/tgos-own-homebrew") == 1 and text.count("/home/linuxbrew/.linuxbrew/bin/brew") == 1
    done = subprocess.run(["bash", "-c", text.replace("/usr/libexec/tgos/tgos-own-homebrew", str(ask)).replace("/home/linuxbrew/.linuxbrew/bin/brew", str(brew))], capture_output=True, text=True)
    assert (done.returncode, done.stderr) == (code, "") and (heard.read_text().splitlines() if heard.exists() else []) == [f"1 {words}" for words in ran]
    assert ("nothing to do" in done.stdout) is (not ran)


def unit(path) -> configparser.ConfigParser:
    c = configparser.ConfigParser(strict=True, interpolation=None)
    c.optionxform = str
    c.read_string(path.read_text())
    return c


def test_the_update_of_homebrew_is_never_root_and_follows_each_update():
    service = unit(UNITS / "tgos-homebrew-update@.service")["Service"]
    assert (service["User"], service["NoNewPrivileges"], service["ExecStart"]) == ("1000", "yes", "/usr/libexec/tgos/tgos-homebrew-update")
    for name in ("uupd", "uupd-manual"):
        assert dict(unit(UNITS / f"{name}.service.d/50-tgos-homebrew.conf")["Unit"]) == {"OnSuccess": "tgos-homebrew-update@%N.service"}


def test_no_unit_that_looks_how_the_run_before_it_ended_can_be_started_by_two():
    """systemd tells it ($MONITOR_SERVICE_RESULT) only when one loaded unit alone could have started this one. On a PC uupd-manual.service is always loaded, so a unit that both updaters name is told nothing
    (KI-740: Homebrew's update ran beside the game every ten minutes)."""
    asks = [p.name for p in (REPO / "image/files/usr/libexec/tgos").iterdir() if p.is_file() and b"MONITOR_SERVICE_RESULT" in p.read_bytes()]
    started = [p for p in UNITS.glob("*.service") if any(f"/{name}" in p.read_text() for name in asks)]
    assert asks == ["tgos-homebrew-update"] and [p.name for p in started] == ["tgos-homebrew-update@.service"]
    names = [line.split("=", 1)[1].strip() for p in UNITS.rglob("*") if p.is_file() for line in p.read_text().splitlines() if line.startswith(("OnSuccess=", "OnFailure=")) and "homebrew" in line]
    assert names == ["tgos-homebrew-update@%N.service"] * 2


def test_two_updates_of_homebrew_run_one_after_the_other(tmp_path):
    """Both updaters can end at nearly the same time, and `brew` gives up when another one runs."""
    brew, heard = tmp_path / "bin/brew", tmp_path / "heard"
    brew.parent.mkdir()
    brew.write_text(f'#!/bin/sh\necho "in $1" >> {heard}\nsleep 0.3\necho "out $1" >> {heard}\n')
    brew.chmod(0o755)
    text = (REPO / "image/files/usr/libexec/tgos/tgos-homebrew-update").read_text().replace("/usr/libexec/tgos/tgos-own-homebrew", "true").replace("/home/linuxbrew/.linuxbrew/bin/brew", str(brew))
    both = [subprocess.Popen(["bash", "-c", text], stdout=subprocess.DEVNULL) for _ in range(2)]
    assert [p.wait(20) for p in both] == [0, 0] and heard.read_text().split("\n")[:-1] == ["in update", "out update", "in upgrade", "out upgrade"] * 2


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")
def test_systemd_understands_the_service(tmp_path):
    text = (UNITS / "tgos-homebrew-update@.service").read_text().replace("/usr/libexec/tgos/tgos-homebrew-update", "/bin/true")
    (tmp_path / "tgos-homebrew-update@.service").write_text(text)
    done = subprocess.run(["systemd-analyze", "verify", "--man=no", "--recursive-errors=no", tmp_path / "tgos-homebrew-update@uupd.service"], capture_output=True, text=True)
    assert done.returncode == 0 and "tgos-homebrew-update" not in done.stderr, done.stderr
