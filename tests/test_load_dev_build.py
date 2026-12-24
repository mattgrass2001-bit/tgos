"""tools/load-dev-build.py (D-425): the newest developer build on a PC with added packages, against a PC that is played here. It loads or it leaves the PC as it was."""
import copy
import importlib.util
import json
import subprocess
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
WORDS = ["lsm=lockdown,bpf", "tgos.mode=protected"]
ADDED = ["proc_mem.force_override=ptrace", "module_blacklist=ryzen_smu"]


def version(image, digest, **more):
    return {"container-image-reference": SIGNED + image, "container-image-reference-digest": digest, "version": "45-tgos.0.1.10" if digest == OLD else "45-tgos.0.9.0",
            "checksum": digest[-8:], "requested-packages": ["cowsay"], "packages": ["cowsay"], **more}


class PC:
    """rpm-ostree, ostree, systemctl and skopeo, as far as the program uses them."""

    def __init__(self):
        self.deps = [version(f"{IMAGE}:0.1.10", OLD, booted=True), version(f"{IMAGE}:0.1.9", "sha256:" + "0" * 64)]
        self.kargs = ["root=UUID=x", "ostree=/ostree/boot.1/x", *WORDS, "quiet"]
        self.toml = WORDS + ADDED
        self.units, self.calls, self.fail, self.game, self.build = {}, [], "", 1, {}

    def loads(self):
        self.deps = [version(DEV, NEW, staged=True, **self.build), *[d for d in self.deps if not d.get("staged")]]
        self.before = list(self.kargs)

    def run(self, cmd, **_):
        line = " ".join(cmd)
        self.calls.append(line)
        text = ""
        if self.fail and self.fail in line:
            return SimpleNamespace(returncode=1, stdout="", stderr="it failed")
        if cmd[0] == "pgrep":
            return SimpleNamespace(returncode=self.game, stdout="", stderr="")
        if cmd[:2] == ["systemctl", "show"]:
            text = self.units.get(cmd[-1], "inactive")
        elif cmd[0] == "skopeo":
            text = json.dumps({"Digest": NEW, "Labels": {"org.opencontainers.image.version": "45-tgos.0.9.0", "org.opencontainers.image.revision": "dev-g1234567"}})
        elif line == "rpm-ostree status --json":
            text = json.dumps({"deployments": self.deps})
        elif line == "rpm-ostree kargs":
            text = " ".join(self.kargs)
        elif line == "sudo rpm-ostree cleanup -p":                       # everything before the running version goes
            self.deps = self.deps[next(i for i, d in enumerate(self.deps) if d.get("booted")):]
        elif cmd[:4] == ["sudo", "ostree", "admin", "set-default"]:
            self.deps.insert(0, self.deps.pop(int(cmd[4])))
        elif line == "sudo ostree admin pin 0":
            self.deps[0]["pinned"] = True
        elif cmd[:3] == ["sudo", "rpm-ostree", "rebase"]:
            assert cmd[3] == SIGNED + DEV
            self.loads()
        elif cmd[:3] == ["sudo", "rpm-ostree", "kargs"]:
            self.kargs += [w.removeprefix("--append-if-missing=") for w in cmd[3:]]
        elif cmd[:3] == ["sudo", "ostree", "cat"]:
            text = f"kargs = {json.dumps(self.toml)}\n"
        else:
            raise AssertionError(line)
        return SimpleNamespace(returncode=0, stdout=text, stderr="")


@pytest.fixture
def pc(monkeypatch, tmp_path):
    p = PC()
    monkeypatch.setattr(ldb.subprocess, "run", p.run)
    monkeypatch.setattr(ldb, "SOURCE", ROOT / "data/update-source.json")
    monkeypatch.setattr(ldb.shutil, "disk_usage", lambda _: SimpleNamespace(free=1 << 40))
    real = Path.read_text
    monkeypatch.setattr(ldb.Path, "read_text", lambda self, *a, **k: "root=UUID=x tgos.mode=protected\n" if str(self) == "/proc/cmdline" else real(self, *a, **k))
    monkeypatch.setattr(ldb.Path, "rglob", lambda *_: iter(()))
    return p


def go(monkeypatch, *args):
    monkeypatch.setattr(ldb.sys, "argv", ["load-dev-build.py", "--wait", "0", *args])
    return ldb.main()


def changed(p):
    return [c for c in p.calls if c.startswith("sudo") and not c.startswith("sudo ostree cat")]


def test_it_loads_the_build_with_its_parameters_and_keeps_the_running_version(pc, monkeypatch, capsys):
    assert go(monkeypatch, "--digest", NEW) == 0
    assert [ldb.digest(d) for d in pc.deps[:2]] == [NEW, OLD] and pc.deps[0]["staged"] and pc.deps[1]["pinned"]
    assert pc.kargs[-2:] == ADDED and changed(pc)[-1].startswith("sudo rpm-ostree kargs")
    said = capsys.readouterr().out
    assert "LOADED: 45-tgos.0.9.0 (dev-g1234567)" in said and "cowsay" not in said


def test_a_loaded_copy_of_the_running_version_goes_first(pc, monkeypatch):
    pc.deps.insert(0, version(f"{IMAGE}:stable", OLD, staged=True))
    assert go(monkeypatch) == 0
    assert changed(pc)[:2] == ["sudo rpm-ostree cleanup -p", "sudo ostree admin pin 0"]


def test_nothing_is_added_when_the_words_are_there(pc, monkeypatch):
    pc.toml = WORDS
    assert go(monkeypatch) == 0
    assert not [c for c in changed(pc) if "kargs" in c]


@pytest.mark.parametrize("what", ["look", "game", "update", "other", "digest", "image", "entry"])
def test_nothing_is_changed(pc, monkeypatch, what):
    args = {"look": ["--look"], "digest": ["--digest", OLD]}.get(what, [])
    if what == "game":
        pc.game = 0
    if what == "update":
        pc.units["uupd.service"] = "activating"
    if what == "other":
        pc.deps.insert(0, version(f"{IMAGE}:stable", "sha256:" + "3" * 64, staged=True))
    if what == "image":
        pc.deps[0]["container-image-reference"] = f"{SIGNED}{IMAGE}-nvidia:stable"
    if what == "entry":
        monkeypatch.setattr(ldb.Path, "read_text", lambda self, *a, **k: "tgos.mode=general" if str(self) == "/proc/cmdline" else (ROOT / "data/update-source.json").open().read())
    was = copy.deepcopy(pc.deps)
    assert go(monkeypatch, *args) == (0 if what == "look" else 1)
    assert changed(pc) == [] and pc.deps == was


@pytest.mark.parametrize("what", ["rebase", "sudo rpm-ostree kargs", "value", "packages", "another build", "stopped"])
def test_a_failure_takes_the_build_back(pc, monkeypatch, capsys, what):
    if what == "value":
        pc.kargs.append("module_blacklist=other")
    elif what == "packages":
        pc.build = {"requested-packages": []}
    elif what == "another build":
        pc.build = {"container-image-reference-digest": "sha256:" + "4" * 64}
    elif what == "stopped":
        monkeypatch.setattr(ldb.time, "sleep", lambda _: ldb.sys.exit(143))
    else:
        pc.fail = what
    if what == "stopped":
        with pytest.raises(SystemExit):
            go(monkeypatch)
    else:
        assert go(monkeypatch) == 1
    assert changed(pc)[-1] == "sudo rpm-ostree cleanup -p"
    assert pc.deps[0]["booted"] and pc.deps[0]["pinned"]
    said = capsys.readouterr()
    assert "taken back" in said.err and "LOADED" not in said.out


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


def test_back_needs_one_pinned_tested_version(pc, monkeypatch):
    pc.deps = [version(DEV, NEW, booted=True, pinned=True), version(f"{IMAGE}:0.1.10", OLD)]
    assert go(monkeypatch, "--back") == 1 and changed(pc) == []
