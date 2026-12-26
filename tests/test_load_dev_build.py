"""tools/load-dev-build.py (D-425): the newest developer build on a PC with added packages, against a PC that is played here. It loads or it leaves the PC as it was."""
import copy
import fcntl
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("load_dev_build", ROOT / "tools/load-dev-build.py")
ldb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ldb)

IMAGE = "ghcr.io/mattgrass2001-bit/tgos"
DEV = f"{IMAGE}-dev:latest"
SIGNED = "ostree-image-signed:docker://"
OLD, NEW = "sha256:" + "1" * 64, "sha256:" + "2" * 64
HELD = f"{IMAGE}-dev@{NEW}"
WORDS = ["lsm=lockdown,bpf", "tgos.mode=protected"]
ADDED = ["proc_mem.force_override=ptrace", "module_blacklist=ryzen_smu"]


def version(image, digest, **more):
    return {"container-image-reference": SIGNED + image, "container-image-reference-digest": digest, "version": "45-tgos.0.1.10" if digest == OLD else "45-tgos.0.9.0",
            "checksum": digest[-8:], "requested-packages": ["cowsay"], "packages": ["cowsay"], **more}


class PC:
    """rpm-ostree, ostree, systemctl and skopeo, as far as the program uses them."""
    locks = unlocks = True

    def __init__(self):
        self.deps = [version(f"{IMAGE}:0.1.10", OLD, booted=True), version(f"{IMAGE}:0.1.9", "sha256:" + "0" * 64)]
        self.kargs = ["root=UUID=x", "ostree=/ostree/boot.1/x", *WORDS, "quiet"]
        self.toml = WORDS + ADDED
        self.files = {"10-tgos-protected.toml": self.toml, "10-bazzite-plymouth.toml": ["quiet", "rhgb"]}
        self.units, self.calls, self.fail, self.game, self.build, self.lost, self.busy = {}, [], "", 1, {}, "", {}
        self.locked, self.others = False, 0

    def loads(self):
        self.deps = [version(DEV, NEW, staged=True, **self.build), *[d for d in self.deps if not d.get("staged")]]
        self.kargs = [w for w in self.kargs if w != self.lost]
        self.locked = self.locks

    def run(self, cmd, **_):
        line = " ".join(cmd)
        self.calls.append(line)
        text = ""
        if self.fail and self.fail in line:
            return SimpleNamespace(returncode=1, stdout="", stderr="it failed: needed by secret-package")
        if waits := [w for w, times in self.busy.items() if w in line and times]:
            self.busy[waits[0]] -= 1
            return SimpleNamespace(returncode=1, stdout="", stderr="error: System transaction in progress")
        if cmd[0] == "pgrep":
            return SimpleNamespace(returncode=self.game, stdout="", stderr="")
        if cmd[:2] == ["systemctl", "show"]:
            text = self.units.get(cmd[-1], "inactive")
        elif cmd[0] == "skopeo":
            text = json.dumps({"Digest": NEW, "Labels": {"org.opencontainers.image.version": "45-tgos.0.9.0", "org.opencontainers.image.revision": "dev-g1234567"}})
        elif line == "rpm-ostree status --json":
            text = json.dumps({"deployments": self.deps, "transaction": ["other"] if self.others and self.deps[0].get("staged") else None})
            self.others -= self.others > 0 and bool(self.deps[0].get("staged"))
        elif line == "rpm-ostree kargs":
            text = " ".join(self.kargs)
        elif line == "sudo rpm-ostree cleanup -p":                       # everything before the running version goes
            self.deps = self.deps[next(i for i, d in enumerate(self.deps) if d.get("booted")):]
        elif cmd[:4] == ["sudo", "ostree", "admin", "set-default"]:
            self.deps.insert(0, self.deps.pop(int(cmd[4])))
        elif cmd[:4] == ["sudo", "ostree", "admin", "pin"]:
            assert not self.deps[int(cmd[-1])].get("staged")                    # the real one refuses
            self.deps[int(cmd[-1])]["pinned"] = "--unpin" not in cmd
        elif cmd[:3] == ["sudo", "rpm-ostree", "rebase"]:
            assert cmd[3:] in (["--lock-finalization", SIGNED + DEV], ["--lock-finalization", SIGNED + HELD])
            self.loads()
            self.deps[0]["container-image-reference"] = cmd[4]
        elif line == "sudo ostree admin lock-finalization --unlock":
            self.locked = not self.unlocks
        elif line == "sudo ostree admin status --json":                  # rpm-ostree 2026.3 does not name the lock; this always does
            text = json.dumps({"deployments": [{"staged": bool(d.get("staged")), "finalization-locked": bool(d.get("staged")) and self.locked} for d in self.deps]})
        elif cmd[:3] == ["sudo", "rpm-ostree", "kargs"]:
            assert cmd[3] == "--lock-finalization"
            self.kargs += [w.removeprefix("--append-if-missing=") for w in cmd[4:]]
        elif cmd[:3] == ["sudo", "ostree", "ls"]:
            assert cmd[3] == self.deps[0]["checksum"]
            text = "d00755 0 0 0 /usr/lib/bootc/kargs.d\n" + "".join(f"-00644 0 0 99 /usr/lib/bootc/kargs.d/{f}\n" for f in self.files)
        elif cmd[:3] == ["sudo", "ostree", "cat"]:
            text = f"kargs = {json.dumps(self.files[Path(cmd[4]).name])}\n"
        else:
            raise AssertionError(line)
        return SimpleNamespace(returncode=0, stdout=text, stderr="")


@pytest.fixture
def pc(monkeypatch, tmp_path):
    p = PC()
    monkeypatch.setattr(ldb.subprocess, "run", p.run)
    monkeypatch.setattr(ldb, "HELD", [])
    monkeypatch.setattr(ldb, "SOURCE", ROOT / "data/update-source.json")
    monkeypatch.setattr(ldb, "KARGS_D", tmp_path)
    monkeypatch.setattr(ldb, "KEPT", tmp_path / "kept-version.json")
    monkeypatch.setattr(ldb, "__file__", str(tmp_path / "program"))      # what it locks
    (tmp_path / "program").touch()
    (tmp_path / "10-bazzite-plymouth.toml").write_text('kargs = ["quiet", "rhgb"]\n')
    monkeypatch.setattr(ldb.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(ldb.time, "sleep", lambda _: None)
    monkeypatch.setattr(ldb.signal, "signal", lambda *_: None)
    monkeypatch.setattr(ldb.shutil, "disk_usage", lambda _: SimpleNamespace(free=1 << 40))
    real = Path.read_text
    monkeypatch.setattr(ldb.Path, "read_text", lambda self, *a, **k: "root=UUID=x tgos.mode=protected\n" if str(self) == "/proc/cmdline" else real(self, *a, **k))
    monkeypatch.setattr(ldb.Path, "rglob", lambda *_: iter(()))
    return p


def go(monkeypatch, *args):
    monkeypatch.setattr(ldb.sys, "argv", ["load-dev-build.py", "--wait", "0", *args])
    return ldb.main()


def changed(p):
    return [c for c in p.calls if c.startswith("sudo") and not c.startswith(("sudo ostree cat", "sudo ostree ls", "sudo ostree admin status"))]


def test_it_loads_the_build_with_its_parameters_and_keeps_the_running_version(pc, monkeypatch, capsys):
    assert go(monkeypatch, "--digest", NEW) == 0
    assert [ldb.digest(d) for d in pc.deps[:2]] == [NEW, OLD] and pc.deps[0]["staged"] and pc.deps[1]["pinned"]
    assert pc.kargs[-2:] == ADDED and changed(pc)[-1] == "sudo ostree admin lock-finalization --unlock"        # locked until everything was looked at
    said = capsys.readouterr().out
    assert "LOADED: 45-tgos.0.9.0 (dev-g1234567)" in said and "run there at once: ujust tgos-updates hold\n" in said and "answer n:" in said and "cowsay" not in said


def test_a_build_that_is_held_is_followed_by_its_digest(pc, monkeypatch, capsys):
    assert go(monkeypatch, "--digest", NEW, "--hold") == 0
    assert ldb.follows(pc.deps[0]) == HELD and f"skopeo inspect --no-creds --no-tags docker://{HELD}" in pc.calls and "stays until you change it" in capsys.readouterr().out
    assert go(monkeypatch, "--digest", NEW, "--hold") == 1 and "--back takes it away" in capsys.readouterr().out
    assert go(monkeypatch, "--back") == 0 and pc.deps[0]["booted"] and pc.deps[0]["pinned"]
    with pytest.raises(SystemExit):
        go(monkeypatch, "--hold")
    pc.unlocks = False
    assert go(monkeypatch, "--digest", NEW, "--hold") == 1 and pc.deps[0]["booted"] and "Taken back" in capsys.readouterr().out


THIRD = "sha256:" + "3" * 64


def a_build_runs(pc, **tested):
    pc.deps = [version(f"{IMAGE}-dev@{THIRD}", THIRD, booted=True), version(f"{IMAGE}:0.1.10", OLD, **{"pinned": True} | tested)]
    pc.kargs += ADDED


def test_the_next_build_is_loaded_while_one_runs(pc, monkeypatch, capsys):
    a_build_runs(pc)
    pc.toml.append("new.word=1")
    assert go(monkeypatch, "--digest", NEW, "--hold") == 0
    assert [ldb.digest(d) for d in pc.deps] == [NEW, THIRD, OLD] and [bool(d.get("pinned")) for d in pc.deps] == [False, False, True]
    assert not [c for c in changed(pc) if "admin pin" in c] and pc.kargs[-3:] == [*ADDED, "new.word=1"]
    said = capsys.readouterr().out
    assert "45-tgos.0.1.10 stays in the boot menu" in said and "without the word pre-release, the upper one if there are two, and run there at once: ujust tgos-updates hold\n" in said
    assert go(monkeypatch, "--back") == 0 and ldb.digest(pc.deps[0]) == OLD and not any(d.get("staged") for d in pc.deps)


def test_without_a_pinned_tested_version_no_second_build_is_loaded(pc, monkeypatch, capsys):
    a_build_runs(pc, pinned=False)
    assert go(monkeypatch, "--digest", NEW, "--hold") == 1 and changed(pc) == [] and "no way back" in capsys.readouterr().out


@pytest.mark.parametrize("what", ["unlock", "the pin", "packages"])
def test_a_second_build_that_fails_leaves_the_first(pc, monkeypatch, capsys, what):
    a_build_runs(pc)
    loads = pc.loads
    if what == "the pin":
        pc.loads = lambda: (loads(), pc.deps[-1].update(pinned=False))
    elif what == "packages":
        pc.build = {"requested-packages": []}
    else:
        pc.fail = what
    assert go(monkeypatch, "--digest", NEW, "--hold") == 1
    said = capsys.readouterr().out
    assert [ldb.digest(d) for d in pc.deps] == [THIRD, OLD] and pc.deps[0]["booted"]
    assert f"Taken back: the build that runs, {THIRD[:19]}, starts at the next restart. 45-tgos.0.1.10 stays pinned." in said and "nothing newer" not in said


def test_a_pin_that_cannot_be_set_again_is_told(pc, monkeypatch, capsys):
    a_build_runs(pc)
    kept(pc.deps[1])
    pc.fail = "admin pin 1"
    assert go(monkeypatch, "--digest", NEW, "--hold") == 1 and not any("rebase" in c for c in pc.calls)
    assert "45-tgos.0.1.10 may not be pinned now. Before the next restart, run: sudo ostree admin pin 1" in capsys.readouterr().out


@pytest.mark.parametrize("copy_waits", [False, True])
def test_the_address_that_is_followed_already_is_not_loaded(pc, monkeypatch, capsys, copy_waits):
    """rpm-ostree refuses such a rebase, and taking the build back would remove a copy of the running build that waits for the restart (found in a review)."""
    a_build_runs(pc)
    pc.deps[0]["container-image-reference"] = SIGNED + DEV
    if copy_waits:
        pc.deps.insert(0, pc.deps[0] | {"booted": False, "staged": True})
    was = copy.deepcopy(pc.deps)
    assert go(monkeypatch) == 1 and changed(pc) == [] and pc.deps == was and "the daily update brings the newer ones" in capsys.readouterr().out
    assert go(monkeypatch, "--digest", NEW, "--hold") == 0


def test_a_held_build_goes_on_to_the_newest_one(pc, monkeypatch, capsys):
    a_build_runs(pc)
    assert go(monkeypatch) == 0 and ldb.follows(pc.deps[0]) == DEV and "stays until you change it" not in capsys.readouterr().out


def test_a_build_that_waits_is_named_with_both_ways_out(pc, monkeypatch, capsys):
    a_build_runs(pc)
    assert go(monkeypatch, "--digest", NEW, "--hold") == 0 and go(monkeypatch, "--digest", NEW, "--hold") == 1
    assert "the build that runs stays the next start: sudo rpm-ostree cleanup -p. --back goes to 45-tgos.0.1.10" in capsys.readouterr().out
    pc.deps[0] = version(f"{IMAGE}-dev@{THIRD}", THIRD, staged=True, **{"requested-packages": ["cowsay", "sl"]})
    assert go(monkeypatch, "--digest", NEW, "--hold") == 1
    said = capsys.readouterr().out
    assert "has other packages. Restart into it first" in said and "takes it away" not in said          # it is the running build with a package that was just added


def test_the_way_back_that_it_names_is_the_one_of_the_address(pc, monkeypatch, capsys):
    """0.1.10's `ujust tgos-updates` makes the running version the next start only when it follows the address that is asked for (run in the review: it offers bootc switch else)."""
    pc.deps[0]["container-image-reference"] = f"{SIGNED}{IMAGE}:stable"
    assert go(monkeypatch) == 0 and "run there at once: ujust tgos-updates\n" in capsys.readouterr().out


def test_a_loaded_copy_of_the_running_version_gives_its_parameters(pc, monkeypatch):
    pc.deps.insert(0, version(f"{IMAGE}:stable", OLD, staged=True))
    pc.kargs.append("my.word=1")
    assert go(monkeypatch) == 0
    assert changed(pc)[0] == "sudo ostree admin pin 1" and "my.word=1" in pc.kargs and not [c for c in changed(pc) if "cleanup" in c]


def kept(d):
    ldb.KEPT.write_text(json.dumps({"format": "tgos-kept-version/1", "kept": {f"{d['checksum']}.0": 1}}))


@pytest.mark.parametrize("build", [False, True])
def test_a_pin_that_tgos_set_by_itself_is_made_anew(pc, monkeypatch, build):
    """tgos-keep-version takes a pin of its own away again; one that a person sets stays. With a build running, the tested version would be gone after the restart (found in a review)."""
    if build:
        a_build_runs(pc)
    n = int(build)
    pc.deps[n]["pinned"] = True
    kept(pc.deps[n])
    was = copy.deepcopy(pc.deps), list(pc.kargs)
    assert go(monkeypatch, "--digest", NEW, "--hold") == 0 and changed(pc)[:2] == [f"sudo ostree admin pin --unpin {n}", f"sudo ostree admin pin {n}"]
    for text in (None, json.dumps({"format": "tgos-kept-version/1", "kept": {"another.0": 1}})):            # a person's pin
        ldb.KEPT.unlink() if text is None else ldb.KEPT.write_text(text)
        (pc.deps, pc.kargs), pc.calls = copy.deepcopy(was), []
        assert go(monkeypatch, "--digest", NEW, "--hold") == 0 and not [c for c in changed(pc) if "admin pin" in c]


def test_only_what_is_new_is_added(pc, monkeypatch):
    pc.files["10-tgos-protected.toml"] = WORDS
    assert go(monkeypatch) == 0 and not [c for c in changed(pc) if "rpm-ostree kargs" in c]          # rhgb: the running version names it too, and the person took it away
    pc.deps = [version(f"{IMAGE}:0.1.10", OLD, booted=True)]
    pc.files["20-new.toml"] = ["base.word=1"]
    assert go(monkeypatch) == 0 and pc.kargs[-1] == "base.word=1"


@pytest.mark.parametrize("what", ["look", "game", "update", "other", "copy", "digest", "image", "entry"])
def test_nothing_is_changed(pc, monkeypatch, what):
    args = {"look": ["--look"], "digest": ["--digest", OLD]}.get(what, [])
    if what == "game":
        pc.game = 0
    if what == "update":
        pc.units["uupd.service"] = "activating"
    if what == "other":
        pc.deps.insert(0, version(f"{IMAGE}:stable", "sha256:" + "3" * 64, staged=True))
    if what == "copy":
        pc.deps.insert(0, version(f"{IMAGE}:stable", OLD, staged=True, **{"regenerate-initramfs": True}))
    if what == "image":
        pc.deps[0]["container-image-reference"] = f"{SIGNED}{IMAGE}-nvidia:stable"
    if what == "entry":
        monkeypatch.setattr(ldb.Path, "read_text", lambda self, *a, **k: "tgos.mode=general" if str(self) == "/proc/cmdline" else (ROOT / "data/update-source.json").open().read())
    was = copy.deepcopy(pc.deps)
    assert go(monkeypatch, *args) == (0 if what == "look" else 1)
    assert changed(pc) == [] and pc.deps == was


@pytest.mark.parametrize("what", ["rpm-ostree kargs --lock", "value", "lost", "packages", "another build", "unlock", "stopped", "not locked", "still locked"])
def test_a_failure_takes_the_build_back(pc, monkeypatch, capsys, what):
    if what == "value":
        pc.kargs.append("module_blacklist=other")
    elif what == "lost":
        pc.lost = "root=UUID=x"
    elif what == "packages":
        pc.build = {"requested-packages": []}
    elif what == "another build":
        pc.build = {"container-image-reference-digest": "sha256:" + "4" * 64}
    elif what == "stopped":
        loads = pc.loads
        pc.loads = lambda: (loads(), ldb.stopped(signal.SIGTERM, None))
    elif what == "not locked":
        pc.locks = False
    elif what == "still locked":
        pc.unlocks = False
    else:
        pc.fail = what
    if what == "stopped":
        with pytest.raises(SystemExit) as end:
            go(monkeypatch)
        assert end.value.code == 143
    else:
        assert go(monkeypatch) == 1
    assert changed(pc)[-1] == "sudo rpm-ostree cleanup -p"
    assert pc.deps[0]["booted"] and pc.deps[0]["pinned"]
    said = capsys.readouterr().out
    assert "Taken back: 45-tgos.0.1.10" in said and f"sudo rpm-ostree rebase {SIGNED}{IMAGE}:stable" in said and "LOADED" not in said


def test_a_stop_while_the_running_version_is_pinned(pc, monkeypatch, capsys):
    """Ctrl+C at sudo's question for the password ends the command, too. That is a stop and not a step that failed, and nothing is there to be taken back."""
    pc.fail, real, waits = "admin pin", pc.run, []
    monkeypatch.setattr(ldb.subprocess, "run", lambda cmd, **k: ("pin" in cmd and waits.append(signal.SIGINT), real(cmd, **k))[1])
    monkeypatch.setattr(ldb.signal, "pthread_sigmask", lambda how, _: how == signal.SIG_SETMASK and [ldb.stopped(n, None) for n in waits])
    with pytest.raises(SystemExit) as end:
        go(monkeypatch)
    said = capsys.readouterr().out
    assert end.value.code == 130 and "STOP" not in said and "aken back" not in said and not any("rebase" in c for c in pc.calls)


def test_a_build_that_was_left_behind_is_named(pc, monkeypatch, capsys):
    """After a SIGKILL. It is locked, so it doesn't start; the way out must be said."""
    pc.deps[0]["pinned"] = True
    pc.loads()
    assert go(monkeypatch) == 1 and "--back takes it away" in capsys.readouterr().out and changed(pc) == []
    assert go(monkeypatch, "--back") == 0 and pc.deps[0]["booted"]


def test_a_build_that_cannot_be_loaded_leaves_the_copy_and_names_no_package(pc, monkeypatch, capsys, tmp_path):
    pc.deps.insert(0, version(f"{IMAGE}:stable", OLD, staged=True))
    pc.fail = "rebase"
    assert go(monkeypatch) == 1
    said = capsys.readouterr().out
    assert pc.deps[0]["staged"] and ldb.follows(pc.deps[0]) == f"{IMAGE}:stable" and "secret-package" not in said and "nothing newer" not in said
    kept, = tmp_path.glob("load-dev-build-*.txt")
    assert "secret-package" in kept.read_text() and kept.stat().st_mode & 0o777 == 0o600


def test_only_one_runs_at_a_time(pc, monkeypatch, capsys):
    with open(ldb.__file__, "rb") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        assert go(monkeypatch) == 1 and "runs already" in capsys.readouterr().out and pc.calls == []


def test_it_waits_while_another_program_holds_the_lock(pc, monkeypatch, capsys):
    """rpm-ostree refuses at once while another program holds ostree's lock (KI-283). The build must not stay loaded without its parameters because of that."""
    pc.busy = {"sudo rpm-ostree rebase": 2, "sudo rpm-ostree kargs": 3}
    assert go(monkeypatch) == 0 and set(ADDED) <= set(pc.kargs) and "LOADED" in capsys.readouterr().out
    pc.deps, pc.kargs = pc.deps[1:], [w for w in pc.kargs if w not in ADDED]
    pc.others = 3                                                       # a change of another program that was begun right after the load
    assert go(monkeypatch) == 0 and "LOADED" in capsys.readouterr().out
    pc.busy, pc.lost = {"cleanup": 3}, "quiet"                          # and the way back waits, too
    pc.deps, pc.kargs = pc.deps[1:], [w for w in pc.kargs if w not in ADDED]
    assert go(monkeypatch) == 1 and pc.deps[0]["booted"] and "Taken back" in capsys.readouterr().out


# rpm-ostree as its client and its service are: the service goes on when the client is gone, and refuses a second change meanwhile (D-061).
RPM_OSTREE = r"""
import fcntl, json, os, subprocess, sys, time
d = os.environ["PLAYED"]; busy, state = d + "/busy", d + "/state.json"
if sys.argv[1] == "status":
    at_work = os.path.exists(busy)                         # first: the real one has the new list before its change counts as ended
    print(json.dumps({"deployments": json.load(open(state)), "transaction": ["rebase"] if at_work else None}))
elif sys.argv[1] == "kargs":
    print("root=UUID=x tgos.mode=protected")
elif sys.argv[1] == "service":                              # it says itself that it is at work: a signal to the client's group must find it in a session of its own
    open(busy, "w").close(); open(d + "/began", "w").close()
    time.sleep(float(os.environ["TAKES"]))
    s = json.load(open(state)); json.dump([s[0] | {"booted": False, "pinned": False, "staged": True, "finalization-locked": True, "container-image-reference": sys.argv[2],
                                                   "container-image-reference-digest": "sha256:" + "2" * 64}, *s], open(state + ".new", "w"))
    os.replace(state + ".new", state); os.unlink(busy); open(d + "/ended", "w").close()
elif os.path.exists(busy):
    sys.exit("error: Transaction in progress")
elif sys.argv[1] == "rebase":
    late = float(os.environ["LATE"])
    if late:
        open(d + "/began", "w").close(); time.sleep(late)
    subprocess.Popen([sys.executable, __file__, "service", sys.argv[-1]], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while not os.path.exists(d + "/ended"):
        time.sleep(0.1)
elif sys.argv[1] == "ostree":
    print(json.dumps({"deployments": [{"staged": bool(x.get("staged")), "finalization-locked": bool(x.get("staged"))} for x in json.load(open(state))]}))
elif sys.argv[1] == "cleanup":
    s = json.load(open(state)); json.dump([x for x in s if not x.get("staged")], open(state, "w"))
"""


@pytest.mark.skipif(sys.platform != "linux", reason="Linux only")
@pytest.mark.parametrize("numbers,step", [((signal.SIGTERM,), "loads"), ((signal.SIGHUP, signal.SIGHUP), "loads"), ((signal.SIGINT, signal.SIGINT), "loads"), ((signal.SIGTERM,), "takes back"),
                                          ((signal.SIGTERM,), "begins"), ((signal.SIGTERM,), "is started")])
def test_a_program_that_is_stopped_waits_for_the_service_and_takes_the_build_back(tmp_path, numbers, step):
    """A closed window sends SIGHUP twice, a person presses Ctrl+C twice. The program as it is, in a process group of its own, with rpm-ostree's service played. "takes back": a step failed by
    itself (the build names no protected parameters), and the signal comes during the way back. "begins": only the program gets the signal, and rpm-ostree's client, which sudo leaves behind when it
    is killed, needs 5 seconds more to reach the service. "is started": the same, right after the fork."""
    tools = tmp_path / "bin"
    tools.mkdir()
    (tmp_path / "rpm-ostree.py").write_text(RPM_OSTREE)
    played, build = f"exec {sys.executable} {tmp_path}/rpm-ostree.py", {"org.opencontainers.image.version": "v", "org.opencontainers.image.revision": "r"}
    for name, text in {"rpm-ostree": f'{played} "$@"', "ostree": f'[ "$2" != status ] || {played} ostree', "systemctl": "echo inactive", "pgrep": "exit 1",
                       "sudo": '[ -p /dev/stdout ] && [ -p /dev/stderr ] || touch "$PLAYED/no-pipe"; "$@" & wait $!',
                       "skopeo": "echo '" + json.dumps({"Digest": NEW, "Labels": build}) + "'"}.items():
        (tools / name).write_text(f"#!/bin/sh\n{text}\n")
        (tools / name).chmod(0o755)
    (tmp_path / "state.json").write_text(json.dumps([version(f"{IMAGE}:0.1.10", OLD, booted=True, pinned=True)]))
    start = (f"import runpy, sys, pathlib, shutil, types; g = runpy.run_path({str(ROOT / 'tools/load-dev-build.py')!r}); m = g['main'].__globals__; "
             f"m['SOURCE'] = pathlib.Path({str(ROOT / 'data/update-source.json')!r}); m['ROOM'] = {{}}; m['__file__'] = {str(tmp_path / 'rpm-ostree.py')!r}; read = pathlib.Path.read_text; "
             + ("import os, signal, subprocess; fork = subprocess.Popen._execute_child; "
                "subprocess.Popen._execute_child = lambda s, a, *r: (fork(s, a, *r), 'rebase' in a and os.kill(os.getpid(), signal.SIGTERM)); " if step == "is started" else "") +
             "pathlib.Path.read_text = lambda s, *a, **k: 'tgos.mode=protected' if str(s) == '/proc/cmdline' else read(s, *a, **k); sys.argv = ['x']; sys.exit(m['main']())")
    p = subprocess.Popen([sys.executable, "-c", start], env=os.environ | {"PATH": f"{tools}:{os.environ['PATH']}", "PLAYED": str(tmp_path), "TAKES": "3" if step == "loads" else "0",
                         "LATE": "5" if step in ("begins", "is started") else "0"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, start_new_session=True)
    end, first = time.monotonic() + 60, ""
    while not (tmp_path / "began").exists() and time.monotonic() < end:
        time.sleep(0.05)
    while step == "takes back" and "It did not work" not in first and (line := p.stdout.readline()):
        first += line
    for n in numbers if step != "is started" else ():
        (os.kill if step == "begins" else os.killpg)(p.pid, n)
        time.sleep(0.3)
    said = p.communicate(timeout=90)[0]
    while step != "takes back" and not (tmp_path / "ended").exists() and time.monotonic() < end:
        time.sleep(0.05)
    left = json.loads((tmp_path / "state.json").read_text())
    assert not (tmp_path / "busy").exists() and [d.get("staged") for d in left] == [None], said
    assert "Taken back" in said and "Traceback" not in said and p.returncode == (1 if step == "takes back" else 128 + numbers[0]), first + said
    assert not (tmp_path / "no-pipe").exists()              # with a file there, the real sudo keeps Ctrl+C from the program


@pytest.mark.parametrize("runs", ["build 1", "build 2", "a build with the next one loaded", "the tested version, from the boot menu", "it, with a build loaded"])
def test_back_makes_the_pinned_version_the_next_start(pc, monkeypatch, capsys, runs):
    old = version(f"{IMAGE}:0.1.10", OLD, pinned=True)
    builds = [version(DEV, "sha256:" + c * 64) for c in "654"]
    pc.deps = {"build 1": [builds[2], old], "build 2": [builds[1], builds[2], old], "a build with the next one loaded": [builds[0] | {"staged": True}, builds[1], old],
               "the tested version, from the boot menu": [builds[1], builds[2], old], "it, with a build loaded": [builds[0] | {"staged": True}, builds[1], old]}[runs]
    me = pc.deps[-1] if runs.startswith(("the tested", "it,")) else next(d for d in pc.deps if not d.get("staged"))
    me["booted"] = True
    assert go(monkeypatch, "--back") == 0
    assert ldb.digest(pc.deps[0]) == OLD and not any(d.get("staged") for d in pc.deps) and any(d.get("booted") for d in pc.deps)
    assert "BACK: 45-tgos.0.1.10 starts at the next restart" in capsys.readouterr().out


def test_back_takes_the_newest_of_two_pinned_versions(pc, monkeypatch):
    old = [version(f"{IMAGE}:0.1.10", OLD, pinned=True), version(f"{IMAGE}:0.1.9", "sha256:" + "0" * 64, pinned=True)]
    pc.deps = [version(DEV, NEW, booted=True), *old]
    assert go(monkeypatch, "--back") == 0 and ldb.digest(pc.deps[0]) == OLD


def test_back_needs_a_pinned_tested_version(pc, monkeypatch):
    pc.deps = [version(DEV, NEW, booted=True, pinned=True), version(f"{IMAGE}:0.1.10", OLD)]
    assert go(monkeypatch, "--back") == 1 and changed(pc) == []
