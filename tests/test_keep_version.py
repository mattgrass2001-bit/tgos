"""tgos-keep-version keeps an older version on the PC when a change of the running one would push it out (KI-181, KI-180, E-314, D-157).

`ostree` is a stand-in here that keeps the versions ostree keeps (`ostree_sysroot_simple_write_deployment` in ostree 2026.4: the loaded, the
running and the pinned ones). The same steps were run with the real ostree 2026.4: evidence/fixes/keep-version/."""
from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import json
import os
import random
import re
import subprocess
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image/files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-keep-version"
UNIT = FILES / "usr/lib/systemd/system/tgos-keep-version.service"
loader = importlib.machinery.SourceFileLoader("tgos_keep_version", str(PROGRAM))
kv = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_keep_version", loader))
loader.exec_module(kv)


def digest(image: str) -> str:
    return "sha256:" + hashlib.sha256(image.encode()).hexdigest()


class PC:
    """A PC's deployments. A version is "v8", with an extra package "v8+vlc": a commit of its own whose parent is the image's."""

    def __init__(self, tmp: Path):
        self.root, self.deps, self.commits, self.serial, self.locked, self.calls, self.broken = tmp, [], {}, 0, False, [], ""
        self.clock = 10**18

    def commit(self, version: str) -> str:
        c = hashlib.sha256(f"commit {version}".encode()).hexdigest()
        self.commits[c] = version
        return c

    def add(self, version: str, staged: bool, kernel: str = "") -> dict:
        image = version.split("+")[0]
        self.commit(image)
        self.serial += 1
        d = {"checksum": self.commit(version), "stateroot": "default", "serial": self.serial, "booted": False, "staged": staged, "pinned": False,
             "version": None}
        where = self.root / "deploy/default/deploy" / f"{d['checksum']}.{d['serial']}" / "usr/lib"
        (where / "modules/6.1").mkdir(parents=True)
        number = f"0.1.{image[1:]}" if image[1:].isdigit() else image            # "v8" is TGOS 0.1.8
        (where / "os-release").write_text(f"NAME=TGOS\nOSTREE_VERSION='45.1-tgos.{number}'\n")
        self.origin(d)
        for f in ("vmlinuz", "initramfs.img"):                      # ostree has each content once: the same file for the same kernel
            obj = self.root / "objects" / f"{kernel or image}.{f}"
            obj.parent.mkdir(exist_ok=True)
            if not obj.exists():
                obj.write_bytes(b"x" * 100)
            os.link(obj, where / "modules/6.1" / f)
        self.deps.insert(0, d)
        return d

    def origin(self, d: dict) -> None:
        """ostree writes a deployment's .origin file when it is made and at each change of its pin."""
        self.clock += 1
        f = self.root / "deploy/default/deploy" / f"{d['checksum']}.{d['serial']}.origin"
        f.write_text("[libostree-transient]\n")
        os.utime(f, ns=(self.clock, self.clock))

    def load(self, version: str, kernel: str = "") -> None:
        self.deps = [d for d in self.deps if not d["staged"]]
        self.add(version, True, kernel)

    def shutdown(self) -> None:
        """ostree writes what is loaded, and keeps it, the running version and the pinned ones."""
        if self.deps[0]["staged"] and not self.locked:
            self.deps = [d for d in self.deps if d["staged"] or d["booted"] or d["pinned"]]
            self.deps[0]["staged"] = False
        else:
            self.deps = [d for d in self.deps if not d["staged"]]
        self.locked = False

    def start(self, i: int = 0) -> None:
        for n, d in enumerate(self.deps):
            d["booted"] = n == i

    def menu(self) -> list[str]:
        return [self.commits[d["checksum"]] + ("*" if d["booted"] else "") + (" pinned" if d["pinned"] else "") for d in self.deps]

    def ostree(self, *args: str, timeout: int = 20) -> str:
        self.calls.append(args)
        no = subprocess.CalledProcessError(1, args, stderr="error: refused")
        if self.broken and self.broken in args:
            raise no
        if args == ("admin", "status", "--json"):
            return json.dumps({"deployments": [d | {"index": i, "finalization-locked": d["staged"] and self.locked}
                                               for i, d in enumerate(self.deps)]})
        if args[0] == "rev-parse":
            c, parent = args[2].rstrip("^"), args[2].endswith("^")
            if not parent:
                return c + "\n"
            if "+" not in self.commits[c]:
                raise no
            return self.commit(self.commits[c].split("+")[0]) + "\n"
        if args[0] == "show":
            assert args[1:3] == ("--repo=/ostree/repo", "--print-metadata-key=ostree.manifest-digest")      # the key ostree-rs-ext writes
            version = self.commits[args[-1]]
            if "+" in version or version == "local":                # rpm-ostree copies no digest into its own commit
                raise no
            return f"'{digest(version)}'\n"
        if args[:2] == ("admin", "pin"):
            d = self.deps[int(args[-1])]
            if d["staged"]:
                raise no
            if d["pinned"] != ("--unpin" not in args):               # otherwise "Deployment 2 is already pinned", and nothing is written
                d["pinned"] = not d["pinned"]
                self.origin(d)
            return ""
        if args[:2] == ("admin", "undeploy"):
            if self.deps[int(args[2])]["booted"]:
                raise no
            del self.deps[int(args[2])]
            return ""
        raise AssertionError(args)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    p = PC(tmp_path)
    monkeypatch.setattr(kv, "ostree", p.ostree)
    monkeypatch.setattr(kv, "ROOT", tmp_path / "deploy")
    monkeypatch.setattr(kv, "NOTE", tmp_path / "var/kept-version.json")
    monkeypatch.setattr(kv, "SKIPPED", tmp_path / "var/failed-updates.json")
    space = {"/sysroot": 100 << 30, "boot": 1 << 30, "same": False, "size": 0}
    monkeypatch.setattr(kv, "BOOT", tmp_path / "boot")
    monkeypatch.setattr(kv.os, "statvfs", lambda path: types.SimpleNamespace(f_bavail=space["/sysroot" if str(path) == "/sysroot" else "boot"], f_frsize=1,
                                                                                  f_blocks=space["size"]))
    real = os.stat
    monkeypatch.setattr(kv.os, "stat", lambda path, *a, **k: types.SimpleNamespace(st_dev=1 if space["same"] or str(path) == "/sysroot" else 2)
                        if str(path) in ("/sysroot", str(kv.BOOT)) else real(path, *a, **k))
    p.space = space
    p.add("v7", False)
    p.add("v8", False)
    p.start()
    return p


def skip(*versions):
    kv.SKIPPED.parent.mkdir(exist_ok=True)
    kv.SKIPPED.write_text(json.dumps({"format": "tgos-failed-updates/1", "entries": [{"digest": digest(v)} for v in versions]}))


def restart(pc, version, kernel=""):
    pc.load(version, kernel)
    kv.main()
    pc.shutdown()
    pc.start()


def test_a_package_does_not_push_the_version_before_out(pc, capsys):
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v8", "v7 pinned"]
    assert f"<5>45.1-tgos.0.1.7 ({digest('v7')[:19]}) stays on this PC" in capsys.readouterr().out
    restart(pc, "v8+htop+vlc")                                       # another one: v7 is still the one to go back to
    assert pc.menu() == ["v8+htop+vlc*", "v8+vlc", "v7 pinned"]
    assert not capsys.readouterr().out                               # nothing new to say
    restart(pc, "v9")                                                # an update: the version before is enough again
    assert pc.menu() == ["v9*", "v8+htop+vlc"] and not kv.NOTE.exists()
    assert "45.1-tgos.0.1.7 (" in (out := capsys.readouterr().out) and "is not needed any more" in out


def test_without_the_program_the_version_before_is_gone(pc):
    pc.load("v8+vlc")
    pc.shutdown()
    assert pc.menu() == ["v8+vlc", "v8*"]                             # what the program is for (KI-181)


def test_an_ordinary_update_pins_nothing(pc, capsys):
    restart(pc, "v9")
    assert pc.menu() == ["v9*", "v8"] and not kv.NOTE.exists() and not capsys.readouterr().out
    assert not [c for c in pc.calls if "pin" in c]


def test_after_going_back_a_newer_update_does_not_push_the_good_version_out(pc):
    """KI-180: v8 runs, was left for v7 (`back` puts v7 first), and v9 is loaded before the restart."""
    pc.deps.reverse()
    skip("v8")
    restart(pc, "v9")
    assert pc.menu() == ["v9*", "v7 pinned", "v8"]
    restart(pc, "v10")
    assert pc.menu() == ["v10*", "v9"]


def test_a_version_that_updates_skip_is_not_kept_and_a_list_that_cannot_be_read_skips_nothing(pc, capsys):
    skip("v7")
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v8"]
    pc.deps.append(pc.deps.pop(0))
    kv.SKIPPED.write_text(json.dumps({"entries": [{"digest": digest("v6"), "by": "older"}, {"digest": digest("v7"), "by": "user"}]}))
    assert kv.skipped() == {digest("v7")}                            # one that is only older than the running version is a good way back (D-304)
    for text in ("{", "[]", '{"entries": [1]}', '{"entries": null}'):
        kv.SKIPPED.write_text(text)
        assert kv.skipped() == set() and "cannot be read" in capsys.readouterr().out


def test_somebody_elses_pin_counts_and_stays(pc):
    pc.deps[1]["pinned"] = True
    restart(pc, "v8+vlc")
    restart(pc, "v9")
    restart(pc, "v10")
    assert pc.menu() == ["v10*", "v9", "v7 pinned"] and not kv.NOTE.exists()


@pytest.mark.parametrize("why", ["nothing loaded", "locked"])
def test_without_a_change_of_the_boot_menu_nothing_is_done(pc, why):
    if why == "locked":
        pc.load("v8+vlc")
        pc.locked = True
    kv.main()
    assert pc.calls == [("admin", "status", "--json")] and not kv.NOTE.exists()


def test_a_loaded_version_without_an_image_keeps_the_pin_that_is_there_if_it_has_room(pc, capsys):
    """Its image cannot be compared: nothing new is pinned. An earlier pin of TGOS's still makes room (review M2): ostree would not remove it
    for the new kernel, and the change would fail."""
    pc.load("local")
    kv.main()
    assert pc.menu() == ["local", "v8*", "v7"] and not kv.NOTE.exists()
    pc.deps.pop(0)
    restart(pc, "v8+vlc")
    restart(pc, "local")
    assert pc.menu() == ["local*", "v8+vlc", "v7 pinned"] and kv.NOTE.exists()
    pc.space["boot"] = 1 << 20
    restart(pc, "local+x", "own")
    assert pc.menu() == ["local+x*", "local"] and not kv.NOTE.exists() and "is not kept on this PC: /boot has 1 MiB free" in capsys.readouterr().out


@pytest.mark.parametrize("space, kernel, kept", [
    ({}, "", True),
    ({"/sysroot": (10 << 30) - 1}, "", False), ({"/sysroot": 10 << 30}, "", True),
    ({"boot": 0}, "", True),                                         # the running version's own kernel: /boot has it already
    ({"boot": (64 << 20) + 199}, "own", False), ({"boot": (64 << 20) + 200}, "own", True),
    ({"boot": 0, "same": True}, "own", True),                         # /boot is no file system of its own: the disk counts
    ({"/sysroot": (40 << 30) - 1, "size": 1000 << 30}, "", False), ({"/sysroot": 40 << 30, "size": 1000 << 30}, "", True),   # ostree leaves 3 % free
])
def test_nothing_is_kept_where_space_is_short(pc, capsys, space, kernel, kept):
    pc.space.update(space)
    restart(pc, "v8+vlc", kernel)
    assert ("v7 pinned" in pc.menu()) == kept == kv.NOTE.exists()
    assert ("is not kept on this PC: " in capsys.readouterr().out) != kept


def test_an_earlier_pin_makes_room_when_the_next_kernel_does_not_fit(pc):
    """ostree removes an old version early when /boot is full, but never a pinned one: the update would fail."""
    restart(pc, "v8+vlc")
    pc.space["boot"] = 1 << 20
    restart(pc, "v8+initramfs", "own")
    assert pc.menu() == ["v8+initramfs*", "v8+vlc"] and not kv.NOTE.exists()


def test_a_loaded_version_whose_kernel_is_not_found_keeps_nothing(pc, monkeypatch, capsys):
    monkeypatch.setattr(kv, "kernel", lambda d: [])
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v8"] and "cannot be told" in capsys.readouterr().out


def test_a_version_with_only_some_of_the_kernels_files_does_not_count_as_the_same_kernel(pc):
    for d in pc.deps:
        for f in (kv.ROOT / "default/deploy" / f"{d['checksum']}.{d['serial']}" / "usr/lib/modules/6.1").iterdir():
            f.unlink()
    pc.space["boot"] = 0
    restart(pc, "v8+vlc", "own")
    assert pc.menu() == ["v8+vlc*", "v8"]


def test_only_one_version_is_kept_the_one_that_comes_first_in_the_menu(pc):
    pc.add("v6", False)
    pc.deps.append(pc.deps.pop(0))                                   # v8*, v7, v6
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v8", "v7 pinned"]
    pc.add("v5", False)                                              # v5 becomes the next start, v8 the one to skip
    skip("v8")
    restart(pc, "v9")
    assert pc.menu() == ["v9*", "v5 pinned", "v8+vlc"] and list(json.loads(kv.NOTE.read_text())["kept"]) == [f"{pc.deps[1]['checksum']}.{pc.deps[1]['serial']}"]


def test_another_system_on_the_same_disk_is_left_alone(pc):
    d = pc.add("v6", False)
    d["stateroot"] = "other"
    pc.deps.append(pc.deps.pop(0))
    pc.deps[1:2] = []                                                # only v8 and the other system's v6
    pc.load("v8+vlc")
    kv.main()
    assert not d["pinned"]


@pytest.mark.parametrize("broken, says", [("status", "refused"), ("pin", "refused")])
def test_a_command_that_fails_ends_quietly(pc, broken, says):
    """As the program: the journal has the reason, and the exit code is 0."""
    pc.load("v8+vlc")
    pc.broken = broken
    with pytest.raises(subprocess.CalledProcessError):
        kv.main()
    pc.broken = ""                                                   # the next shutdown: the note names a version without a pin
    kv.main()
    assert pc.menu()[-1] == "v7 pinned"


def test_the_program_never_fails_the_shutdown(tmp_path):
    (tmp_path / "ostree").write_text("#!/bin/sh\necho 'error: no such thing' >&2\nexit 1\n")
    (tmp_path / "ostree").chmod(0o755)
    r = subprocess.run(["/usr/bin/env", "python3", "-I", str(PROGRAM)], env={"PATH": f"{tmp_path}:{os.environ['PATH']}"}, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("<4>nothing (more) is changed: ") and "no such thing" in r.stdout and not r.stderr
    (tmp_path / "ostree").unlink()
    r = subprocess.run([subprocess.sys.executable, "-I", str(PROGRAM)], env={"PATH": str(tmp_path)}, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("<4>nothing (more) is changed: ") and not r.stderr


def test_a_pin_that_does_not_hold_is_said(pc, monkeypatch, capsys):
    monkeypatch.setattr(kv, "ostree", lambda *a: "" if a[:2] == ("admin", "pin") else pc.ostree(*a))
    pc.load("v8+vlc")
    kv.main()
    assert "<4>45.1-tgos.0.1.7 (" in (out := capsys.readouterr().out) and "could not be pinned" in out and not kv.NOTE.exists()


@pytest.mark.parametrize("text", ["{", "[]", '{"format": "x", "kept": {}}', "", '{"format": "tgos-kept-version/1"}', '{"format": "tgos-kept-version/1", "kept": []}'])
def test_a_damaged_note_makes_the_pin_somebody_elses(pc, text):
    restart(pc, "v8+vlc")
    kv.NOTE.write_text(text or kv.NOTE.read_text().replace("tgos-kept-version/1", "tgos-kept-version/2"))
    restart(pc, "v9")
    assert pc.menu() == ["v9*", "v8+vlc", "v7 pinned"]


def test_random_histories_always_leave_a_version_to_go_back_to(pc):
    """Updates, changes of the running version, starts of another entry, versions left, pins by hand: after every shutdown there is a version to
    go back to if there was one before that the rule takes (`fits`), never more than one pin of TGOS's, never one of a version that a person
    left for the running one, and nobody else's pin changes."""
    rnd = random.Random(314)
    theirs, n, kept = set(), 8, 0
    ident = lambda d: f"{d['checksum']}.{d['serial']}"  # noqa: E731
    left: set[str] = set()
    for _ in range(1500):
        booted = next(d for d in pc.deps if d["booted"])
        base = pc.commits[booted["checksum"]].split("+")[0]
        what = rnd.random()
        if what < .35:
            n += 1
            pc.load(f"v{n}")
        elif what < .8:
            pc.load(f"{base}+p{rnd.randrange(99)}")
        if rnd.random() < .1:
            i, d = rnd.choice([(i, d) for i, d in enumerate(pc.deps) if not d["staged"]])
            if d["pinned"]:                                          # TGOS's own pin too: removed by hand and set again, it is the person's
                pc.ostree("admin", "pin", "--unpin", str(i))
            if ident(d) in theirs:
                theirs.discard(ident(d))
            else:
                pc.ostree("admin", "pin", str(i))
                theirs.add(ident(d))
        if rnd.random() < .1 and not pc.deps[0]["staged"] and len(pc.deps) > 1:      # `back`: another entry first, the running version left
            i = next((i for i, d in enumerate(pc.deps) if pc.commits[d["checksum"]].split("+")[0] not in {base, *left}), None)
            if i is not None:
                left.add(base)
                skip(*left)
                pc.deps.insert(0, pc.deps.pop(i))
        new = pc.deps[0] if pc.deps[0]["staged"] else None
        image = lambda d: pc.commits[d["checksum"]].split("+")[0]  # noqa: E731
        good = lambda ds, new=new: [d for d in ds if d is not new and image(d) not in left and (new is None or image(d) != image(new))]  # noqa: E731
        at = next(i for i, d in enumerate(pc.deps) if d["booted"])
        fits = {ident(d) for i, d in enumerate(pc.deps) if d["booted"] or ident(d) in theirs
                or int(image(d)[1:]) < int(base[1:])}
        had = [d for d in good(pc.deps) if ident(d) in fits]
        kv.main()
        pc.shutdown()
        assert not had or good(pc.deps) or new is None
        assert new is None or {ident(d) for d in pc.deps if d["pinned"]} <= fits
        pins = {ident(d) for d in pc.deps if d["pinned"]}
        mine = pins - theirs
        assert theirs - pins <= theirs - {ident(d) for d in pc.deps} and len(mine) <= 1
        assert mine == (set(json.loads(kv.NOTE.read_text())["kept"]) if kv.NOTE.exists() else set())
        kept += bool(mine)
        theirs &= pins
        pc.start(rnd.randrange(len(pc.deps)) if rnd.random() < .1 else 0)
    assert kept > 50                                                 # the histories reach what is tested


# --- what the independent review found ------------------------------------------------------------------------------------
def test_a_version_that_a_person_left_for_an_older_one_is_not_kept(pc):
    """Review H2: v7 was started from the boot menu and held (`ujust tgos-updates hold` loads v7's image once more, and v8 is on no list)."""
    pc.start(1)
    restart(pc, "v7+address")                                        # the same image at another address
    assert pc.menu() == ["v7+address*", "v7"] and not kv.NOTE.exists()


def test_a_newer_version_after_the_running_one_is_not_kept(pc):
    """The same after `hold` made v7 the first entry without loading anything, and then a package."""
    pc.deps.reverse()
    pc.start(0)
    assert pc.menu() == ["v7*", "v8"]
    restart(pc, "v7+vlc")
    assert pc.menu() == ["v7+vlc*", "v7"] and not kv.NOTE.exists()


def test_an_older_version_before_the_running_one_in_the_menu_is_kept(pc):
    """v7 was put first, v8 was started from the boot menu, and it gets a package (found by the second reviewer's random histories)."""
    pc.deps.reverse()
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v7 pinned", "v8"]


def test_of_two_builds_with_one_number_only_the_one_after_the_running_one_is_kept(pc, monkeypatch):
    monkeypatch.setattr(kv, "version", lambda d: "45.1-tgos.0.1.8")
    pc.deps.reverse()
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v8"]


def test_of_two_builds_with_one_number_the_first_is_kept_when_updates_skip_the_running_one(pc, monkeypatch):
    """The running build was left for the other one, was started again from the boot menu, and gets a package."""
    monkeypatch.setattr(kv, "version", lambda d: "45.1-tgos.0.1.8")
    pc.deps.reverse()
    skip("v8")
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v7 pinned", "v8"]


@pytest.mark.parametrize("a, b, says", [("45.1-tgos.0.1.10", "45.2-tgos.0.1.9", True), ("45.1-tgos.0.1.9", "45.1-tgos.0.1.9", False),
                                        ("45.2-tgos.0.1.8", "45.1-tgos.0.1.9", False), ("45.2", "45.1-tgos.0.1.9", False), ("", "", False)])
def test_newer_goes_by_tgos_number(monkeypatch, a, b, says):
    monkeypatch.setattr(kv, "version", lambda d: d)
    assert kv.newer(a, b) is says


def test_with_nothing_loaded_a_full_disk_takes_the_kept_version_off_again(pc, capsys):
    """Review M1: updates that find no room are never loaded, and only a loaded version made the program look at its pin."""
    restart(pc, "v8+vlc")
    pc.space["/sysroot"] = 5 << 30
    kv.main()
    assert pc.menu() == ["v8+vlc*", "v8", "v7 pinned"]
    capsys.readouterr()
    pc.space["/sysroot"] -= 1
    kv.main()
    assert pc.menu() == ["v8+vlc*", "v8"] and not kv.NOTE.exists()
    assert "45.1-tgos.0.1.7 (" in (out := capsys.readouterr().out) and "is removed from this PC to make room: the disk has 4 GiB free" in out


@pytest.mark.parametrize("which", ["runs", "starts next", "pinned by hand"])
def test_a_full_disk_never_removes_the_running_the_next_or_somebody_elses_version(pc, which):
    pc.space["/sysroot"] = 0
    if which == "pinned by hand":
        pc.deps[1]["pinned"] = True
    else:
        pc.space["/sysroot"] = 100 << 30
        restart(pc, "v8+vlc")
        pc.space["/sysroot"] = 0
        if which == "runs":
            pc.start(2)
        else:
            pc.deps.insert(0, pc.deps.pop())
    before = pc.menu()
    kv.main()
    assert pc.menu() == before and any("pinned" in m for m in before)


def test_a_pin_that_a_person_set_again_is_the_persons(pc):
    """Review M3. `ostree admin pin` alone says "already pinned" and writes nothing, which this program cannot see (its documentation says so)."""
    restart(pc, "v8+vlc")
    pc.ostree("admin", "pin", "2")
    kv.main()
    assert list(json.loads(kv.NOTE.read_text())["kept"].values()) == [pc.clock]
    pc.ostree("admin", "pin", "--unpin", "2")
    pc.ostree("admin", "pin", "2")
    restart(pc, "v9")
    restart(pc, "v10")
    assert pc.menu() == ["v10*", "v9", "v7 pinned"] and not kv.NOTE.exists()


def test_the_note_is_written_before_the_pin(pc, monkeypatch):
    """A pin without a note would count as somebody else's and stay for good."""
    pc.load("v8+vlc")
    monkeypatch.setattr(kv, "pin", lambda d, on: (_ for _ in ()).throw(subprocess.TimeoutExpired("ostree", 20)))
    with pytest.raises(subprocess.TimeoutExpired):
        kv.main()
    assert list(json.loads(kv.NOTE.read_text())["kept"].values()) == [0]


def test_a_version_without_an_image_is_nothing_to_go_back_to(pc):
    pc.deps.pop()
    pc.add("local", False)
    pc.deps.append(pc.deps.pop(0))                                   # v8*, local
    restart(pc, "v8+vlc")
    assert pc.menu() == ["v8+vlc*", "v8"] and not kv.NOTE.exists()


def test_a_pin_that_was_cut_short_is_still_tgos_own(pc):
    restart(pc, "v8+vlc")
    doc = json.loads(kv.NOTE.read_text())
    kv.NOTE.write_text(json.dumps(doc | {"kept": {k: 0 for k in doc["kept"]}}))
    restart(pc, "v9")
    assert pc.menu() == ["v9*", "v8+vlc"]


def test_a_note_without_a_pin_does_not_take_a_persons_later_pin(pc):
    """Second review, 6: the program stopped after the note, ostree wrote nothing, and a person pins that version."""
    ident = kv.deployments()[1]["id"]
    kv.note({ident: 0})
    kv.main()
    assert not kv.NOTE.exists()
    pc.ostree("admin", "pin", "1")
    restart(pc, "v9")
    restart(pc, "v10")
    assert pc.menu() == ["v10*", "v9", "v7 pinned"]


def test_ostrees_own_number_is_used_when_another_system_comes_first(pc):
    d = pc.add("v6", False)
    d["stateroot"] = "other"                                         # the first entry; the running system's list starts at 1
    pc.load("v8+vlc")
    kv.main()
    assert [m for m in pc.menu() if "pinned" in m] == ["v7 pinned"]


def test_a_loaded_version_is_never_pinned(pc):
    pc.load("v9")
    assert kv.pin(kv.deployments()[0], True) is False and not [c for c in pc.calls if "pin" in c]


def test_the_journal_says_why_a_pin_goes(pc, capsys):
    """Review L1: no "leaves this PC" for the version that runs, nor when the reason is the space."""
    restart(pc, "v8+vlc")
    pc.start(2)                                                      # v7, from the boot menu
    capsys.readouterr()
    pc.load("v9")
    kv.main()
    assert "runs now, and TGOS's pin is removed" in (out := capsys.readouterr().out) and "leaves" not in out
    pc.shutdown()
    assert pc.menu() == ["v9", "v7*"]
    pc.start()
    restart(pc, "v9+vlc")
    capsys.readouterr()
    pc.space["boot"] = 0
    pc.load("v9+vlc+x", "own")
    kv.main()
    assert "/boot has 0 MiB free" in (out := capsys.readouterr().out) and "leaves" not in out and out.count("\n") == 1


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired("ostree", 20), OSError(28, "No space left"), KeyError("staged"), TypeError("x")])
def test_every_error_is_only_said(tmp_path, exc):
    """As the program, with an `ostree` that raises it."""
    text = PROGRAM.read_text().replace("def main() -> int:\n", f"def main() -> int:\n    raise {'subprocess.' if 'Timeout' in repr(exc) else ''}{exc!r}\n", 1)
    (tmp_path / "p").write_text(text)
    r = subprocess.run([subprocess.sys.executable, "-I", str(tmp_path / "p")], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("<4>nothing (more) is changed: ") and not r.stderr


def test_a_command_that_hangs_is_stopped(monkeypatch):
    seen = []
    monkeypatch.setattr(kv.subprocess, "run", lambda cmd, **k: seen.append((cmd, k["timeout"], k["check"])) or types.SimpleNamespace(stdout=""))
    kv.ostree("admin", "status")
    kv.ostree("admin", "undeploy", "2", timeout=60)
    assert seen == [(["ostree", "admin", "status"], 20, True), (["ostree", "admin", "undeploy", "2"], 60, True)]


# --- the unit and the build -----------------------------------------------------------------------------------------------
def test_the_unit_runs_right_before_ostree_writes_the_boot_menu():
    unit, model = UNIT.read_text(), (UNIT.parent / "tgos-count-next-starts.service").read_text()
    lines = lambda t: [ln for ln in t.splitlines() if ln and not ln.startswith(("#", "Description="))]  # noqa: E731
    changed = {"RequiresMountsFor=/sysroot /boot": "RequiresMountsFor=/sysroot /boot /var/lib/tgos",
               "ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm-next": "ExecStop=-/usr/libexec/tgos/tgos-keep-version"}
    assert lines(unit) == [changed.get(ln, ln) for ln in lines(model)]
    assert "After=ostree-finalize-staged.service bootc-finalize-staged.service" in lines(unit)
    assert os.access(PROGRAM, os.X_OK) and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n")


def test_the_build_links_the_unit_and_checks_what_it_needs():
    build = (REPO / "image/build/build.sh").read_text()
    assert re.search(r"^for u in .*\btgos-keep-version\.service\b.*; do$", build, re.M)
    assert '|| { echo "a drop-in changes $k: read it for D-157" >&2; exit 1; }' in build and "\nk=tgos-keep-version.service\n" in build
    assert 'grep -q -- --json <<<"$(ostree admin status --help)" ||' in build
