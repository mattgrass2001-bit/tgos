"""D-115: tgos-verity-migrate gives the deployment's files fs-verity, as the only program that does (D-320), and the initramfs asks for
fs-verity only for a deployment that the program has marked (D-214). The ostree commands and the kernel's answer are faked here; what
ostree and the kernel do is VIRTUAL (E-231, E-620) or read in their source (ostree 2026.4, Linux 7.3)."""
from __future__ import annotations

import contextlib
import errno
import fcntl
import importlib.machinery
import importlib.util
import inspect
import os
import random
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

FILES = Path(__file__).resolve().parents[1] / "image" / "files"
HELPER = FILES / "usr/libexec/tgos/tgos-verity-migrate"
PIN = FILES / "usr/lib/dracut/modules.d/99tgos-pin"
TARGET = "/ostree/boot.1/default/0123abcd/0"


def _module():
    loader = importlib.machinery.SourceFileLoader("tgos_verity_migrate", str(HELPER))
    spec = importlib.util.spec_from_loader("tgos_verity_migrate", loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


m = _module()


@pytest.fixture(autouse=True)
def _no_namespace(monkeypatch):
    """The tests never unshare pytest's own mount namespace, and wait for nobody who writes a file."""
    monkeypatch.setattr(m, "writable_sysroot", lambda runner: None)
    monkeypatch.setattr(m, "PAUSE", 0.0)


class Ostree:
    """A fake `ostree`: the repository config value, and whether each command succeeds."""

    def __init__(self, value=None, set_ok=True, greenboot="active"):
        self.value, self.set_ok, self.calls = value, set_ok, []
        self.greenboot, self.asked = greenboot, []

    def __call__(self, argv):
        if argv[0] == "systemctl":                                         # the state of greenboot's check at this start
            self.asked.append(argv[1:])
            assert argv[1:] == ["show", "--property=ActiveState", "--value", "greenboot-healthcheck.service"], argv
            return subprocess.CompletedProcess(argv, 0, self.greenboot + "\n", "")
        self.calls.append(argv[1:])
        if argv[1:3] == ["config", f"--repo={m.REPO}"] and argv[3] == "get":
            ok = self.value is not None
            return subprocess.CompletedProcess(argv, 0 if ok else 1, (self.value or "") + "\n", "" if ok else "error: key not found")
        if argv[1:3] == ["config", f"--repo={m.REPO}"] and argv[3] == "set":
            if self.set_ok:
                self.value = argv[5]
            return subprocess.CompletedProcess(argv, 0 if self.set_ok else 1, "", "" if self.set_ok else "read-only file system")
        raise AssertionError(argv)

    def did(self):
        return [c[2] if c[0] == "config" else " ".join(c) for c in self.calls]


def _root(tmp_path, cmdline=f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz root=UUID=x ostree={TARGET} rw tgos.mode=protected", booted=True):
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/cmdline").write_text(cmdline + "\n")
    if booted:
        (tmp_path / "run").mkdir()
        (tmp_path / "run/ostree-booted").write_text("")
    return tmp_path


def _ready(tmp_path):
    (tmp_path / "sysroot/ostree/repo/objects").mkdir(parents=True)
    return _root(tmp_path)


def _state(answer):
    """The kernel's answer for the composefs image of the deployment that runs."""
    def state(path):
        assert str(path).endswith("/sysroot" + TARGET + "/.ostree.cfs"), path
        return answer
    return state


def _nothing(*a):
    raise AssertionError("the repository was touched")


def test_a_pc_from_before_the_pin_is_migrated(tmp_path, capsys):
    ostree = Ostree(value=None)
    assert m.main(_ready(tmp_path), ostree, _state("missing")) == 0
    assert ostree.did() == ["get", "set"] and ostree.value == "no"
    assert "next protected start mounts the deployment with fs-verity required" in capsys.readouterr().out


def test_the_setting_is_the_one_ostree_reads():
    """ostree 2026.4 reads [ex-integrity] fsverity (yes/no/maybe) of the repository (_ostree_repo_parse_fsverity_config). With "yes" or "maybe" it switches fs-verity on for each file that it
    writes, and dies there at a restart (KI-285). Without a value [ex-integrity] composefs decides, so the "no" is written out."""
    assert m.SETTING == "ex-integrity.fsverity" and m.REPO == "/sysroot/ostree/repo"


@pytest.mark.parametrize("value", ["no", "false", "0"])
def test_a_config_that_says_no_already_is_left_alone(tmp_path, value):
    ostree = Ostree(value=value)
    assert m.main(_ready(tmp_path), ostree, _state("missing")) == 0
    assert ostree.did() == ["get"] and ostree.value == value


@pytest.mark.parametrize("value", [None, "maybe", "yes", "true", "1", "Maybe", "anything"])
def test_ostree_is_told_to_leave_fs_verity_to_this_program(tmp_path, value):
    ostree = Ostree(value=value)
    assert m.main(_ready(tmp_path), ostree, _state("missing")) == 0
    assert ostree.did() == ["get", "set"] and ostree.value == "no"


def test_a_migrated_pc_does_nothing(tmp_path, capsys):
    ostree = Ostree(value="no")
    assert m.main(_root(tmp_path), ostree, _state("enabled"), sysroot=_nothing, enable=_nothing) == 0
    assert ostree.did() == ["get"] and "have fs-verity already" in capsys.readouterr().out


@pytest.mark.parametrize("why", ["all is done", "no image", "no fs-verity here", "greenboot's check failed"])
def test_the_setting_comes_before_everything_else(tmp_path, why):
    """A PC that has nothing to do for its files, or must leave them alone at this start, loads its next update too. After a way back to 0.1.9 or 0.1.10, whose program sets "maybe", all files
    have fs-verity and only the setting is wrong."""
    ostree = Ostree(value="maybe", greenboot="failed" if why == "greenboot's check failed" else "active")
    answer = {"all is done": "enabled", "no image": "absent", "no fs-verity here": "unsupported"}.get(why, "missing")
    assert m.main(_root(tmp_path), ostree, _state(answer), sysroot=_nothing, enable=_nothing) == 0
    assert ostree.did() == ["get", "set"] and ostree.value == "no"


def test_the_start_asks_for_the_setting_only(tmp_path):
    """`tgos-verity-migrate setting`, at every start: no word of the command line, no image and no object is looked at."""
    for value in (None, "maybe", "no"):
        ostree = Ostree(value=value)
        root = tmp_path / str(value)
        (root / "run").mkdir(parents=True)
        (root / "run/ostree-booted").write_text("")
        assert m.main(root, ostree, _nothing, sysroot=_nothing, enable=_nothing, only_setting=True) == 0
        assert ostree.value == "no" and ostree.asked == []
    tail = HELPER.read_text().split('if __name__ == "__main__":')[1]
    assert 'main(only_setting=sys.argv[1:] == ["setting"])' in tail


def test_each_start_sets_ostree_right_before_anything_loads_an_update():
    """The two minutes until the timer are too late for an update that is loaded by hand or by uupd's timer right after the start."""
    unit = _unit("tgos-ostree-setting.service")
    assert [x for x in unit if x.startswith("Exec")] == ["ExecStart=-/usr/libexec/tgos/tgos-verity-migrate setting"] and "Type=oneshot" in unit
    before = next(x for x in unit if x.startswith("Before="))[len("Before="):].split()
    assert before == ["uupd.service", "uupd-manual.service", "rpm-ostreed.service", "bootc-fetch-apply-updates.service"]
    assert [x for x in unit if x.startswith("After=")] == ["After=local-fs.target"]      # and nothing that comes late in the start
    assert "StartLimitIntervalSec=0" in unit[:unit.index("[Service]")]                               # each updater starts it
    assert "TimeoutStartSec=20" in unit and "TimeoutStopSec=2" in unit     # a oneshot has no limit of its own for its start, and updates wait for this one
    assert not [x for x in unit if x.startswith("RemainAfterExit")]        # or it would not run again before an updater
    assert not [x for x in unit if x.startswith(("CapabilityBoundingSet", "RestrictNamespaces", "ProtectSystem", "[Install]"))]     # ostree remounts /sysroot in a namespace of its own
    build = (FILES.parents[0] / "build/build.sh").read_text()
    links = next(ln for ln in build.splitlines() if ln.startswith("for u in tgos-") and " tgos-bootentries.service " in ln)
    assert " tgos-ostree-setting.service " in links


def test_each_updater_sets_ostree_right_once_more(tmp_path):
    """A start on a full disk cannot write the setting, and room can be made in the same session: the lines of build.sh, run here."""
    build = (FILES.parents[0] / "build/build.sh").read_text()
    lines = re.search(r"^for u in uupd .*?done$", build, re.M | re.S)[0].replace("/usr/lib", f"{tmp_path}/usr/lib")
    subprocess.run(["bash", "-euc", lines], check=True)
    links = {(p.parent.name.removesuffix(".wants"), p.name): os.readlink(p) for p in tmp_path.glob("usr/lib/systemd/system/*.wants/*")}
    before = next(x for x in _unit("tgos-ostree-setting.service") if x.startswith("Before="))[len("Before="):].split()
    assert links == dict.fromkeys(((u, "tgos-ostree-setting.service") for u in before), "../tgos-ostree-setting.service")


@pytest.mark.parametrize("only_setting", [False, True])
def test_a_failed_set_stops_before_anything_else(tmp_path, capsys, only_setting):
    ostree = Ostree(value=None, set_ok=False)
    assert m.main(_root(tmp_path), ostree, _nothing, sysroot=_nothing, enable=_nothing, only_setting=only_setting) == 1
    assert ostree.did() == ["get", "set"] and "read-only file system" in capsys.readouterr().out


def test_the_note_of_the_older_program_goes(tmp_path):
    """0.1.9 and 0.1.10 wrote down for which deployment `ostree admin post-copy` had been in vain, and left that one alone. Nothing reads it anymore."""
    root = _ready(tmp_path)
    for _ in range(2):                                                     # and the second time there is none
        assert m.main(root, Ostree(value="no"), _state("missing")) == 0
        assert not (root / m.TRIED).exists()
        (root / m.TRIED).parent.mkdir(parents=True, exist_ok=True)
        (root / m.TRIED).write_text(TARGET + "\n")
    assert m.main(root, Ostree(value="no"), _state("missing")) == 0 and not (root / m.TRIED).exists()


def test_a_filesystem_that_answers_unsupported_is_left_alone(tmp_path):
    assert m.main(_root(tmp_path), Ostree(value="no"), _state("unsupported"), sysroot=_nothing, enable=_nothing) == 0


@pytest.mark.parametrize("case", ["not-ostree", "no-word", "not-under-ostree", "no-image"])
def test_nothing_to_do(tmp_path, case):
    ostree = Ostree(value=None)
    cmdline = {"no-word": "root=UUID=x rw", "not-under-ostree": "ostree=/sysroot/x rw"}.get(case, f"ostree={TARGET} rw")
    root = _root(tmp_path, cmdline=cmdline, booted=case != "not-ostree")
    assert m.main(root, ostree, _state("absent"), sysroot=_nothing, enable=_nothing) == 0
    assert ostree.value == (None if case == "not-ostree" else "no")


def test_the_first_ostree_word_counts():
    assert m.booted_target(f"a ostree={TARGET} ostree=/ostree/boot.0/other/x/0") == TARGET
    assert m.booted_target("ostree=relative/x") is None and m.booted_target("rw quiet") is None


def test_the_kernel_is_asked_with_the_right_request(tmp_path):
    """FS_IOC_MEASURE_VERITY = _IOWR('f', 134, struct fsverity_digest) (include/uapi/linux/fsverity.h), 0xc0046686."""
    assert m.FS_IOC_MEASURE_VERITY == 0xC0046686
    assert m.verity_state(tmp_path / "missing") == "absent"
    os.mkfifo(tmp_path / "fifo")
    assert m.verity_state(tmp_path / "fifo") == "absent"                      # not a regular file; opened without blocking
    (tmp_path / "file").write_bytes(b"x" * 4096)
    (tmp_path / "link").symlink_to(tmp_path / "file")
    assert m.verity_state(tmp_path / "link") == "absent"                      # the image itself must not be a link
    assert m.verity_state(tmp_path / "file") in ("missing", "unsupported")    # this test's filesystem: no fs-verity on the file


def test_the_kernel_answers_are_read(tmp_path, monkeypatch):
    (tmp_path / "file").write_bytes(b"x")
    for err, want in ((errno.ENODATA, "missing"), (errno.ENOTTY, "unsupported"), (errno.EOPNOTSUPP, "unsupported")):
        def ioctl(fd, req, buf, mutate, err=err):
            raise OSError(err, os.strerror(err))
        monkeypatch.setattr(m.fcntl, "ioctl", ioctl)
        assert m.verity_state(tmp_path / "file") == want
    monkeypatch.setattr(m.fcntl, "ioctl", lambda fd, req, buf, mutate: 0)
    assert m.verity_state(tmp_path / "file") == "enabled"

    def eio(fd, req, buf, mutate):
        raise OSError(errno.EIO, "I/O error")
    monkeypatch.setattr(m.fcntl, "ioctl", eio)
    with pytest.raises(OSError):
        m.verity_state(tmp_path / "file")


# --- the initramfs side (shell; read as text, the start itself is VIRTUAL in E-231) ----------------------------------------------

def test_the_initramfs_asks_for_verity_only_when_the_image_has_it_and_the_mark():
    text = (PIN / "tgos-pin-config.sh").read_text()
    check = text.index('flags=$(lsattr -- "$cfs" 2>/dev/null) || flags=""')
    assert check < text.index("enabled = verity") and "exit 0" in text[check:text.index("enabled = verity")]
    assert '    *V*) ;;' in text[check:text.index("enabled = verity")]
    mark = text.index('if ! [ -k "$cfs" ]; then')
    assert check < mark < text.index("enabled = verity") and "exit 0" in text[mark:text.index("enabled = verity")]
    assert 'cfs="/sysroot$target/.ostree.cfs"' in text and "set -f" in text
    unit = (PIN / "tgos-pin-config.service").read_text()
    assert "After=sysroot.mount" in unit and "Before=ostree-prepare-root.service" in unit


def test_the_initramfs_restarts_instead_of_freezing():
    """KI-151, E-262: a start whose /sbin/init cannot run (an exchanged composefs image, a file without fs-verity) ends in
    systemd's crash handler, which freezes unless CrashAction= says otherwise (crash-handler.c, v262). Since every protected
    start is counted (D-135), the initrd restarts instead, and GRUB starts the previous version once the count runs out.
    Before D-135, E-231 C (VIRTUAL) saw the same restart loop 7 times in 181 s with no fallback, so it was not taken."""
    conf = PIN / "tgos-crash-reboot.conf"
    settings = [ln.strip() for ln in conf.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    assert settings == ["[Manager]", "CrashAction=reboot", "CrashShell=no"], settings
    setup = (PIN / "module-setup.sh").read_text()
    assert 'inst_simple "$moddir/tgos-crash-reboot.conf" /usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf' in setup


def test_the_crash_restart_is_not_a_kernel_parameter():
    """The initrd's own file, not systemd.crash_action= on the line: K-6 refuses that word on the protected entry
    (UNIT_CONTROL), and the measured line stays as published. The image's files and data/ (the protected entry's
    kernel parameters, data/protected-kargs.conf) are both read, and src/, lab/ and packaging/ too (review RC-8)."""
    from tgos.policy import cmdline
    assert {"systemd.crash_action", "systemd.crash_reboot"} <= set(cmdline.UNIT_CONTROL)
    repo = FILES.parents[1]
    assert (repo / "data" / "protected-kargs.conf").is_file()
    for f in [p for top in ("image", "data", "src", "lab", "packaging") for p in (repo / top).rglob("*")]:
        if f.is_file() and f.suffix not in (".png", ".gz", ".img", ".der", ".bin"):
            try:
                text = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for word in ("systemd.crash_action=", "systemd.crash-action=", "systemd.crash_reboot=", "systemd.crash-reboot="):
                assert word not in text, (f, word)


def _unit(name):
    text = (FILES / "usr/lib/systemd/system" / name).read_text()
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_the_migration_starts_after_the_start_has_finished():
    """E-263 (E-231 step 8b, VIRTUAL): run as part of the start, `ostree admin post-copy` held ostree's sysroot lock for minutes, and greenboot's
    check (`tgos-failed-updates unfinalized`, 30 s) and tuned timed out on bootc calls that waited for it. A timer starts it two
    minutes in, after greenboot's check and tuned; no link from multi-user.target, which greenboot's check runs after (a cycle)."""
    unit = _unit("tgos-verity-migrate.service")
    after = " ".join(x[len("After="):] for x in unit if x.startswith("After=")).split()
    for u in ("boot-complete.target", "greenboot-healthcheck.service", "tuned.service", "tuned-ppd.service"):
        assert u in after, u
    assert "Type=exec" in unit and "ConditionPathExists=/run/ostree-booted" in unit and "Nice=19" in unit
    assert "IOSchedulingClass=idle" in unit and "MemoryHigh=512M" in unit and "[Install]" not in unit
    timer = _unit("tgos-verity-migrate.timer")
    assert "[Timer]" in timer and "OnBootSec=2min" in timer and "[Install]" not in timer
    assert not any(x.startswith(("Unit=", "OnUnitActiveSec", "OnCalendar", "Persistent")) for x in timer), timer
    build = (FILES.parents[0] / "build/build.sh").read_text()
    assert "ln -sfn ../tgos-verity-migrate.timer /usr/lib/systemd/system/timers.target.wants/tgos-verity-migrate.timer" in build
    links = next(ln for ln in build.splitlines() if ln.startswith("for u in tgos-") and " tgos-bootentries.service " in ln)
    assert "tgos-verity-migrate" not in links, links
    assert "/usr/lib/systemd/system/tgos-*.{timer,path}" in build              # systemd-analyze verify reads them too


def test_an_update_is_looked_at_when_it_is_loaded():
    """D-214: ostree writes /run/ostree/staged-deployment when a deployment is loaded for the next start (ostree 2026.4,
    ostree_sysroot_stage_tree_with_options), whoever loads it. The service marks it then, so that its first start is pinned."""
    path = _unit("tgos-verity-migrate.path")
    assert [x for x in path if "=" in x and not x.startswith(("Description", "Documentation"))] == [
        "ConditionPathExists=/run/ostree-booted", "PathChanged=/run/ostree/staged-deployment"], path
    build = (FILES.parents[0] / "build/build.sh").read_text()
    assert "ln -sfn ../tgos-verity-migrate.path /usr/lib/systemd/system/paths.target.wants/tgos-verity-migrate.path" in build
    assert build.index("/usr/lib/systemd/system/paths.target.wants\n") < build.index("ln -sfn ../tgos-verity-migrate.path")


# --- E-263: the objects get fs-verity without the sysroot lock, then the images (D-320) ------------------------------------------
def _repo(root, objects=("ab/" + "c" * 62 + ".file", "ab/" + "d" * 62 + ".file", "0f/" + "e" * 62 + ".file")):
    base = root / "sysroot/ostree/repo/objects"
    for rel in objects:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_bytes(b"content")
    return base


def test_the_objects_get_fs_verity_before_the_images(tmp_path, capsys):
    pc, old = _old_pc(tmp_path)
    base = _repo(pc.root)
    (base / "ab" / ("1" * 62 + ".dirtree")).write_bytes(b"x")                   # not a content object
    (base / "zz").mkdir()
    (base / "zz" / ("2" * 62 + ".file")).write_bytes(b"x")                    # not a two-hex directory
    log, inner = [], pc.run
    pc.run = lambda argv: log.append(" ".join(argv[:2] + argv[3:4])) or inner(argv)
    with pytest.MonkeyPatch.context() as patch:
        assert pc.migrate(patch, lambda fd, name: log.append(name) or pc.enable(fd, name), sysroot=lambda r: log.append("namespace")) == 0
    assert log[:4] == ["ostree config get", "ostree config set", "systemctl show --value", "namespace"]
    assert sorted(log[4:-1]) == sorted(p.name for p in base.glob("[0-9a-f][0-9a-f]/*.file")) and log[-1] == ".ostree.cfs"
    assert "fs-verity switched on for 6 objects without the sysroot lock (0 had it, 0 skipped, 0 left without)" in capsys.readouterr().out
    assert pc.marked(old) and pc.starts(old)


def test_without_a_writable_sysroot_the_unit_fails_and_nothing_is_marked(tmp_path, monkeypatch, capsys):
    pc, old = _old_pc(tmp_path)
    assert pc.migrate(monkeypatch, _nothing, sysroot=lambda r: "unshare refused") == 1
    assert "unshare refused, so no file can get fs-verity" in capsys.readouterr().out and not pc.marked(old)
    assert pc.setting == "no" and pc.migrate(monkeypatch) == 0 and pc.marked(old)


@pytest.mark.parametrize("where", ["object", "image"])
def test_a_walk_that_the_kernel_ends_fails_the_unit(tmp_path, monkeypatch, capsys, where):
    """Nothing else goes on after it, as `ostree admin post-copy` did once. The unit runs again at the next start."""
    pc, old = _old_pc(tmp_path)
    refused = pc.object("5b").name if where == "object" else ".ostree.cfs"
    asked = []

    def enable(fd, name):
        asked.append(name)
        return "stop:No space left on device" if name == refused else pc.enable(fd, name)
    assert pc.migrate(monkeypatch, enable) == 1 and asked[-1] == refused and asked.count(refused) == 1
    assert "; stopped early: No space left on device, the next run does the rest" in capsys.readouterr().out
    assert not pc.marked(old) and pc.starts(old)
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old)


def test_the_walk_follows_no_link(tmp_path):
    repo = tmp_path / "repo"
    real = tmp_path / "elsewhere"
    (real / "ab").mkdir(parents=True)
    (real / "ab" / ("c" * 62 + ".file")).write_bytes(b"x")
    repo.mkdir()
    (repo / "objects").symlink_to(real)
    called = []
    counts = m.enable_objects(repo, lambda fd, n: called.append(n) or "enabled")
    assert called == [] and counts["stop"] and "cannot open the objects" in counts["stop"]
    (repo / "objects").unlink()
    (repo / "objects").mkdir()
    (repo / "objects" / "ab").symlink_to(real / "ab")                              # a linked fan-out directory: not looked at
    counts = m.enable_objects(repo, lambda fd, n: called.append(n) or "enabled")
    assert called == [] and counts == {"enabled": 0, "had": 0, "skipped": 0, "left": 1, "stop": None,
                                       "syncs": {"own": 0, "dirty": 0, "end": 0}, "sync_s": 0.0, "longest_s": 0.0, "rest_s": 0.0, "portions": None, "pacing_off": None}


def test_the_request_is_ostrees():
    """FS_IOC_ENABLE_VERITY = _IOW('f', 133, struct fsverity_enable_arg) = 0x40806685, with ostree 2026.4's values
    (_ostree_fsverity_enable): version 1, FS_VERITY_HASH_ALG_SHA256 (1), block size 4096, no salt, no signature. The composefs
    image's digests were computed with them; others would make overlayfs refuse every file."""
    import struct
    assert m.FS_IOC_ENABLE_VERITY == 0x40806685 and len(m.ENABLE_ARG) == 128
    assert struct.unpack_from("=IIIIQIIQ", m.ENABLE_ARG) == (1, 1, 4096, 0, 0, 0, 0, 0)
    assert m.ENABLE_ARG[40:] == bytes(88)


def test_the_kernels_answers_to_the_request(tmp_path, monkeypatch):
    d = tmp_path / "d"
    d.mkdir()
    (d / "obj.file").write_bytes(b"x")
    (d / "link.file").symlink_to(d / "obj.file")
    os.mkfifo(d / "fifo.file")
    fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
    try:
        seen = []

        def ok(f, req, arg):
            seen.append((req, bytes(arg)))
            return 0
        monkeypatch.setattr(m.fcntl, "ioctl", ok)
        assert m.enable_verity(fd, "obj.file") == "enabled" and seen == [(m.FS_IOC_ENABLE_VERITY, m.ENABLE_ARG)]
        assert m.enable_verity(fd, "gone.file") == "skipped"                     # a prune removed it (ENOENT)
        assert m.enable_verity(fd, "link.file") == "skipped" and len(seen) == 1   # O_NOFOLLOW: ELOOP
        assert m.enable_verity(fd, "fifo.file") == "skipped" and len(seen) == 1   # not a regular file; opened without blocking
        for err, want in ((errno.EEXIST, "had"), (errno.ETXTBSY, "left"), (errno.EFBIG, "left"), (errno.EINVAL, "stop:"),
                          (errno.EMSGSIZE, "stop:"),
                          (errno.EROFS, "stop:"), (errno.EOPNOTSUPP, "stop:"), (errno.ENOTTY, "stop:"), (errno.ENOSPC, "stop:"),
                          (errno.EIO, "stop:")):
            def refuse(f, req, arg, err=err):
                raise OSError(err, os.strerror(err))
            monkeypatch.setattr(m.fcntl, "ioctl", refuse)
            assert m.enable_verity(fd, "obj.file").startswith(want), err
    finally:
        os.close(fd)


def test_the_namespace_is_made_before_the_remount(monkeypatch):
    """The unit's process gets a mount namespace of its own before /sysroot is remounted writable, so the system keeps its
    read-only /sysroot; any refusal ends the program."""
    calls = []

    def runner(argv):
        calls.append(tuple(argv))
        return subprocess.CompletedProcess(argv, 0, "", "")
    real = _module()                                                               # the module's own function, not the fixture's
    monkeypatch.setattr(real.os, "unshare", lambda flags: calls.append(("unshare", flags)), raising=False)
    assert real.writable_sysroot(runner) is None
    assert calls == [("unshare", os.CLONE_NEWNS), ("mount", "--make-rprivate", "/"), ("mount", "-o", "remount,rw", "/sysroot")]

    def fails(argv):
        return subprocess.CompletedProcess(argv, 32, "", "mount: permission denied")
    assert "remount,rw /sysroot failed" not in (real.writable_sysroot(fails) or "")
    assert "--make-rprivate / failed: mount: permission denied" in real.writable_sysroot(fails)

    def no_unshare(flags):
        raise OSError(1, "Operation not permitted")
    monkeypatch.setattr(real.os, "unshare", no_unshare)
    assert "no mount namespace" in real.writable_sysroot(runner)


def test_the_build_needs_no_package_from_the_network():
    """Review B2: the image is built without network (lab/image-build.sh, GitHub's image checks), and a package fetched
    at build time would tie the release's digest to a mirror's state. Every program the pin uses is in the base."""
    build = (FILES.parents[0] / "build/build.sh").read_text()
    need = next(ln for ln in build.splitlines() if ln.startswith("NEED=("))
    assert "fsverity-utils" not in need and "e2fsprogs" in need
    setup = (PIN / "module-setup.sh").read_text()
    assert "fsverity" not in setup.replace("fs-verity", "")


def test_nothing_runs_at_a_start_whose_greenboot_check_failed(tmp_path, capsys):
    """greenboot rolls back or restarts inside its check (greenboot 0.16.7 health_check); a check that failed and left the PC
    running waits for the owner. The migration does not read the repository there (review RE263-3)."""
    ostree = Ostree(value="no", greenboot="failed")
    assert m.main(_root(tmp_path), ostree, _state("missing"), sysroot=_nothing, enable=_nothing) == 0
    assert ostree.did() == ["get"] and ostree.asked
    assert "greenboot's check failed at this start" in capsys.readouterr().out


@pytest.mark.parametrize("state", ["active", "inactive", "activating", ""])
def test_a_check_that_did_not_fail_lets_it_run(tmp_path, state):
    """Only "failed" holds it back: a PC without greenboot (systemctl answers "inactive" for a unit it does not know) migrates."""
    called = []
    assert m.main(_ready(tmp_path), Ostree(value=None, greenboot=state), _state("missing"), sysroot=lambda r: called.append(r)) == 0
    assert len(called) == 1


def test_the_unit_still_orders_after_greenboot_and_never_requires_it():
    """Requires= on a greenboot unit would start greenboot's check again when it had failed, and that check restarts the PC
    or rolls back; the program asks for the state instead (review RE263-3)."""
    unit = _unit("tgos-verity-migrate.service")
    assert not [x for x in unit if x.startswith(("Requires=", "Requisite=", "BindsTo=", "Wants="))], unit
    assert "greenboot-healthcheck.service" in next(x for x in unit if x.startswith("After="))


def test_a_walk_that_cannot_read_a_directory_fails_the_unit(tmp_path, monkeypatch, capsys):
    """An error while listing the objects ends the walk, and says so (review RE263-4)."""
    root = _root(tmp_path)
    _repo(root)
    real = os.listdir

    def listdir(path):
        if isinstance(path, int):
            raise OSError(errno.EIO, "Input/output error")
        return real(path)
    monkeypatch.setattr(m.os, "listdir", listdir)
    assert m.main(root, Ostree(value="no"), _state("missing"), enable=_nothing) == 1
    assert "stopped early: reading the objects failed (Input/output error)" in capsys.readouterr().out


def test_a_folder_that_cannot_be_read_costs_its_own_files_and_the_mark(tmp_path, monkeypatch, capsys):
    """The other files still get fs-verity. A mark would make the next protected start stop (review RE263-4, second review of E-487)."""
    pc, old = _old_pc(tmp_path)
    real, broken = os.scandir, pc.object("5b").parent

    def scandir(path):
        if isinstance(path, int) and os.path.samestat(os.fstat(path), os.stat(broken)):
            raise OSError(errno.EIO, "Input/output error")
        return real(path)
    monkeypatch.setattr(m.os, "scandir", scandir)
    walked = []
    assert pc.migrate(monkeypatch, lambda fd, name: walked.append(name) or pc.enable(fd, name)) == 0
    assert set(walked) == {pc.object("0a").name, pc.object("c3").name}
    assert not pc.marked(old) and pc.starts(old) and "The next run looks again" in capsys.readouterr().out


def test_an_object_is_looked_at_before_it_is_opened(tmp_path, monkeypatch):
    """Like ostree, the walk opens only a regular file, read-only (a writable descriptor of its own would make the kernel answer
    ETXTBSY for every object), and never takes a terminal (review RE263-5, RE263-6)."""
    d = tmp_path / "d"
    d.mkdir()
    (d / "obj.file").write_bytes(b"x")
    (d / "link.file").symlink_to("/dev/tty")
    (d / "dir.file").mkdir()
    fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
    opened, modes = [], []
    real_open = os.open

    def spy(path, flags, *a, **k):
        opened.append((path, flags))
        return real_open(path, flags, *a, **k)

    def ioctl(f, req, arg):
        modes.append(fcntl.fcntl(f, fcntl.F_GETFL) & os.O_ACCMODE)
        return 0
    monkeypatch.setattr(m.os, "open", spy)
    monkeypatch.setattr(m.fcntl, "ioctl", ioctl)
    try:
        assert m.enable_verity(fd, "link.file") == "skipped"
        assert m.enable_verity(fd, "dir.file") == "skipped"
        assert opened == []                                                # neither was opened
        assert m.enable_verity(fd, "obj.file") == "enabled"
    finally:
        os.close(fd)
    assert [p for p, _ in opened] == ["obj.file"] and modes == [os.O_RDONLY]
    flags = opened[0][1]
    assert flags & os.O_NOCTTY and flags & os.O_NOFOLLOW and flags & os.O_NONBLOCK



def test_each_line_reaches_the_journal_when_it_is_printed():
    """E-231 step 9 (VIRTUAL): under systemd stdout is a pipe, and Python buffers it, so every line got the time of the exit."""
    text = (FILES / "usr/libexec/tgos/tgos-verity-migrate").read_text()
    tail = text[text.index('if __name__ == "__main__":'):]
    assert tail.index("sys.stdout.reconfigure(line_buffering=True)") < tail.index("sys.exit(main(")


# --- the mark (KI-254, D-214) ------------------------------------------------------------------------------------------------
class NoPace:
    """No pacing and no sync: the simulation below runs thousands of walks."""

    def __init__(self, fd):
        self.syncs, self.waited, self.longest, self.rested, self.portions, self.off = {"own": 0, "dirty": 0, "end": 0}, 0.0, 0.0, 0.0, None, None

    def tick(self):
        pass

    def finish(self):
        pass


class Stopped(BaseException):
    """The PC restarts here."""


class Pc:
    """A repository and deployments as files, and what the kernel and ostree do with fs-verity: ostree gives it to what it writes
    when the setting asked for it as the command began."""

    def __init__(self, root, setting=None):
        self.root = _root(root)
        self.setting, self.verity, self.uses, self.synced, self.n, self.at = setting, set(), {}, [], 0, lambda: None
        self.objects = self.root / "sysroot/ostree/repo/objects"
        self.deploys = self.root / "sysroot/ostree/deploy/default/deploy"
        self.objects.mkdir(parents=True)
        self.deploys.mkdir(parents=True)

    def write(self, path, setting):
        if not path.exists():                                              # ostree never writes an object twice
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"x")
            if setting in ("maybe", "yes"):
                self.verity.add(path.stat().st_ino)
        return path

    def object(self, digits):
        return self.objects / digits / (digits[0] * 62 + ".file")

    def pull(self, digits):
        """The objects of a version, one in each named fan-out directory."""
        return [self.write(self.object(d), self.setting) for d in digits]

    def deploy(self, files, setting="now", name=None):
        self.n += 1
        cfs = self.deploys / f"{name or self.n:064x}.0" / ".ostree.cfs"
        assert not cfs.exists()
        self.uses[self.write(cfs, self.setting if setting == "now" else setting)] = files
        return cfs

    def boot(self, cfs):
        link = self.root / ("sysroot" + TARGET)
        link.parent.mkdir(parents=True, exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to(cfs.parent)

    def unlink(self, path):
        self.verity.discard(path.stat().st_ino)                            # the number may be given out again
        path.unlink()

    def remove(self, cfs, keep=()):
        """A deployment goes, and with it every object that no other one uses."""
        self.unlink(cfs)
        cfs.parent.rmdir()
        del self.uses[cfs]
        for f in {*self.objects.glob("*/*.file")} - {f for files in self.uses.values() for f in files} - {*keep}:
            self.unlink(f)

    def state(self, path):
        self.at()
        try:
            return "enabled" if os.stat(path).st_ino in self.verity else "missing"
        except FileNotFoundError:
            return "absent"

    def enable(self, dir_fd, name):
        self.at()
        try:
            ino = os.stat(name, dir_fd=dir_fd).st_ino
        except FileNotFoundError:                                          # removed after the walk had looked into its folder
            return "skipped"
        had = ino in self.verity
        self.verity.add(ino)
        return "had" if had else "enabled"

    def run(self, argv):
        self.at()
        if argv[0] == "systemctl":
            return subprocess.CompletedProcess(argv, 0, "active\n", "")
        assert argv[1] == "config", argv
        if argv[3] == "set":
            self.setting = argv[5]
        elif self.setting is None:
            return subprocess.CompletedProcess(argv, 1, "", "error: key not found")
        return subprocess.CompletedProcess(argv, 0, (self.setting or "") + "\n", "")

    def sync(self, fd):
        self.synced.append(set(self.verity))
        return 0

    def migrate(self, monkeypatch, enable=None, sysroot=lambda r: None):
        monkeypatch.setattr(m, "syncfs", self.sync)
        return m.main(self.root, self.run, self.state, sysroot, enable or self.enable, NoPace)

    def marked(self, cfs):
        return bool(cfs.stat().st_mode & 0o1000)

    def starts(self, cfs, needs_mark=True):
        """tgos-pin-config's rule, then ostree-prepare-root: fs-verity is required, or it is not and every file opens."""
        required = cfs.stat().st_ino in self.verity and (self.marked(cfs) or not needs_mark)
        return not required or all(f.stat().st_ino in self.verity for f in self.uses[cfs])


def _old_pc(tmp_path):
    """A PC that was installed with a version before the pin: no file has fs-verity."""
    pc = Pc(tmp_path)
    old = pc.deploy(pc.pull(["0a", "5b", "c3"]))
    pc.boot(old)
    return pc, old


def test_an_update_that_comes_before_a_stopped_migration_is_finished_starts(tmp_path, monkeypatch):
    """KI-254 (VIRTUAL, E-453): the PC restarts while the first migration walks. The older program had told ostree to give fs-verity to what it writes, so the
    next update's image has it, and the files that it shares with the old version have none. The old rule, the image's own
    fs-verity, required it for all of them, and the update did not start."""
    pc, old = _old_pc(tmp_path)
    seen = []

    def enable(dir_fd, name):
        if seen:
            raise Stopped
        seen.append(name)
        return pc.enable(dir_fd, name)
    with pytest.raises(Stopped):
        pc.migrate(monkeypatch, enable)
    assert pc.setting == "no" and not pc.marked(old)
    pc.setting = "maybe"                                                   # a way back to the older program, or its updater was at work already
    update = pc.deploy(pc.pull(["0a", "5b", "d4"]))
    assert not pc.starts(update, needs_mark=False), "the simulation does not show the fault"
    assert pc.starts(update) and not pc.marked(update)
    pc.boot(update)                                                        # ... and that start finishes the migration
    assert pc.migrate(monkeypatch) == 0
    assert pc.marked(update) and pc.marked(old) and pc.starts(update) and pc.starts(old)


def test_a_migrated_pc_marks_an_update_while_it_waits(tmp_path, monkeypatch, capsys):
    pc, old = _old_pc(tmp_path)
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old)
    assert pc.migrate(monkeypatch) == 0 and "have fs-verity already" in capsys.readouterr().out
    update = pc.deploy(pc.pull(["0a", "d4"]))
    assert not pc.marked(update) and pc.state(update) == pc.state(pc.object("d4")) == "missing", "ostree has switched fs-verity on"
    assert pc.migrate(monkeypatch) == 0                                    # what tgos-verity-migrate.path starts
    assert pc.marked(update) and pc.starts(update)


def test_an_image_from_the_old_program_gets_its_mark(tmp_path, monkeypatch):
    """A PC whose files got fs-verity from the program as it was before D-214 has everything but the mark."""
    pc, old = _old_pc(tmp_path)
    pc.setting = "maybe"
    pc.verity = {p.stat().st_ino for p in (old, *pc.uses[old])}
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old)


def test_the_running_version_is_done_also_when_its_link_leads_to_another_one(tmp_path, monkeypatch):
    """After a way back the menu's order changes while the PC runs, and ostree's /ostree/boot.N/.../0 leads to the other deployment. The
    program before D-214 looked at that one only and said that all was done, with 27,716 files left (VIRTUAL, E-455)."""
    pc, old = _old_pc(tmp_path)
    pc.setting = "maybe"
    update = pc.deploy(pc.pull(["0a", "d4"]))
    pc.boot(update)
    assert pc.state(update) == "enabled" and pc.state(old) == "missing"
    assert pc.migrate(monkeypatch) == 0
    assert all(pc.marked(c) and pc.starts(c) for c in (old, update))


def test_a_file_that_is_open_for_writing_is_tried_again(tmp_path, monkeypatch):
    """ostree can link a new object into place before it closes it, and the kernel answers ETXTBSY until then."""
    pc, old = _old_pc(tmp_path)
    rests, busy = [], [2]
    monkeypatch.setattr(m, "PAUSE", 5.0)
    monkeypatch.setattr(m, "rest", rests.append)

    def enable(fd, name):
        if name.startswith("5") and busy[0]:
            busy[0] -= 1
            return "left"
        assert name != ".ostree.cfs" or not busy[0], "the image before its files"
        return pc.enable(fd, name)
    assert pc.migrate(monkeypatch, enable) == 0
    assert pc.marked(old) and pc.starts(old) and rests == [5.0, 5.0]


def test_nothing_is_marked_while_a_file_is_left(tmp_path, monkeypatch, capsys):
    pc, old = _old_pc(tmp_path)
    rests = []
    monkeypatch.setattr(m, "rest", rests.append)
    assert pc.migrate(monkeypatch, lambda fd, name: "left" if name.startswith("5") else pc.enable(fd, name)) == 0
    assert not pc.marked(old) and pc.state(old) == "missing" and "The next run looks again" in capsys.readouterr().out
    assert len(rests) == m.ROUNDS - 1                                      # and none after the last walk
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old)


@pytest.mark.parametrize("why", ["a program writes to it", "its folder cannot be read"])
def test_an_image_that_has_fs_verity_gets_no_mark_while_a_file_of_it_has_none(tmp_path, monkeypatch, why):
    """KI-254 again: the updater of 0.1.9 or 0.1.10 gave the image fs-verity, so its state says nothing about the files that it shares with the version before."""
    pc, _ = _old_pc(tmp_path)
    monkeypatch.setattr(m, "PAUSE", 0.0)
    pc.setting, enable = "maybe", None
    update = pc.deploy(pc.pull(["0a", "5b", "d4"]))
    assert pc.state(update) == "enabled" and pc.state(pc.object("5b")) == "missing", "the simulation does not show the danger"
    if why == "a program writes to it":
        def enable(fd, name):
            return "left" if name.startswith("5") else pc.enable(fd, name)
    else:
        real, broken = os.scandir, pc.object("5b").parent

        def scandir(path):
            if isinstance(path, int) and os.path.samestat(os.fstat(path), os.stat(broken)):
                raise OSError(errno.EIO, "x")
            return real(path)
        monkeypatch.setattr(m.os, "scandir", scandir)
    assert pc.migrate(monkeypatch, enable) == 0
    assert not pc.marked(update) and pc.starts(update)


def test_a_deployment_that_goes_before_its_image_is_done_harms_nothing(tmp_path, monkeypatch):
    pc, old = _old_pc(tmp_path)
    gone = pc.deploy(pc.pull(["0a", "d4"]))

    def enable(fd, name):
        if gone in pc.uses:
            pc.remove(gone)
        return pc.enable(fd, name)
    assert pc.migrate(monkeypatch, enable) == 0 and pc.marked(old) and not gone.parent.exists()


def test_the_files_are_on_the_disk_before_the_mark(tmp_path, monkeypatch):
    """A power loss must not leave a mark without the fs-verity that it stands for."""
    pc, old = _old_pc(tmp_path)
    marked_at_sync = []
    sync = pc.sync
    pc.sync = lambda fd: marked_at_sync.append(pc.marked(old)) or sync(fd)
    assert pc.migrate(monkeypatch) == 0
    assert marked_at_sync == [False, True]
    assert {p.stat().st_ino for p in (old, *pc.uses[old])} <= pc.synced[0]


def test_a_disk_that_does_not_take_the_files_gets_no_mark(tmp_path, monkeypatch, capsys):
    pc, old = _old_pc(tmp_path)
    pc.sync = lambda fd: errno.EIO
    assert pc.migrate(monkeypatch) == 0
    assert not pc.marked(old) and "nothing is marked" in capsys.readouterr().out


def test_only_a_regular_file_with_a_deployments_name_is_marked(tmp_path, monkeypatch):
    pc, old = _old_pc(tmp_path)
    other = pc.deploys / "notes"
    other.mkdir()
    (other / ".ostree.cfs").write_text("x")
    pc.verity.add((other / ".ostree.cfs").stat().st_ino)
    linked = pc.deploys / ("f" * 64 + ".0")
    linked.mkdir()
    (linked / ".ostree.cfs").symlink_to(other / ".ostree.cfs")
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old)
    assert not pc.marked(other / ".ostree.cfs")


def test_an_image_that_got_no_fs_verity_gets_no_mark(tmp_path, monkeypatch, capsys):
    """Its own answer counts, not that the program has asked for it."""
    pc, old = _old_pc(tmp_path)
    assert pc.migrate(monkeypatch, lambda fd, name: "left" if name == ".ostree.cfs" else pc.enable(fd, name)) == 0
    assert not pc.marked(old) and "The next run looks again" in capsys.readouterr().out


def test_an_update_that_is_loaded_during_the_walk_is_marked_by_the_same_run(tmp_path, monkeypatch):
    """The path unit cannot start the service while it runs, so the run looks again before it ends."""
    pc, old = _old_pc(tmp_path)
    updates = []

    def enable(dir_fd, name):
        if not updates:
            updates.append(pc.deploy(pc.pull(["0a", "d4"])))
        return pc.enable(dir_fd, name)
    assert pc.migrate(monkeypatch, enable) == 0
    assert pc.marked(old) and pc.marked(updates[0]) and pc.starts(updates[0])


def test_a_start_whose_link_is_gone_does_the_others(tmp_path, monkeypatch, capsys):
    """ostree 2026.4 writes /ostree/boot.1 and removes /ostree/boot.0 when another version with another kernel becomes the first one, or one goes: the ostree= link of this start leads nowhere then."""
    pc, old = _old_pc(tmp_path)
    update = pc.deploy(pc.pull(["0a", "d4"]))
    (tmp_path / "proc/cmdline").write_text("root=UUID=x ostree=/ostree/boot.0/default/0123abcd/0 rw\n")
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old) and pc.marked(update)
    assert pc.migrate(monkeypatch) == 0 and "have fs-verity already" in capsys.readouterr().out


@pytest.mark.parametrize("same_name", [False, True])
def test_a_deployment_that_came_during_the_walk_waits_for_the_next_one(tmp_path, monkeypatch, same_name):
    """The walk has passed a directory when a program that still has the old setting writes a file there, without fs-verity, and
    then a deployment comes that uses it and whose image has fs-verity. This walk says nothing about it, also when it took the
    name of a deployment that was there before the walk. The next walk sees the file, and only then comes the mark."""
    pc, old = _old_pc(tmp_path)
    assert pc.migrate(monkeypatch) == 0
    waiting = pc.deploy(pc.pull(["0a", "d4"]), name=1001)
    came, walks = [], []

    def enable(dir_fd, name):
        walks.append(name[0])
        if name[0] == "5" and not came:
            if same_name:
                pc.remove(waiting)
            pc.write(pc.object("1b"), None)
            came.append(pc.deploy(pc.pull(["1b", "e4"]), "maybe", name=1001 if same_name else 1002))
            assert not pc.starts(came[0], needs_mark=False)
        assert not came or not pc.marked(came[0]) or pc.starts(came[0])
        return pc.enable(dir_fd, name)
    assert pc.migrate(monkeypatch, enable) == 0
    assert walks.count("0") == 2 and pc.marked(came[0]) and all(pc.starts(c) for c in pc.uses)


def test_an_image_is_known_by_more_than_the_number_of_its_inode(tmp_path):
    """ext4 gives the number of a deleted file to the next one."""
    pc, old = _old_pc(tmp_path)
    before = m.images(pc.root)
    os.utime(old, ns=(0, old.stat().st_mtime_ns + 1))
    assert set(before) == set(m.images(pc.root)) == {old} and before != m.images(pc.root)


@pytest.mark.parametrize("seed", range(200))
def test_no_deployment_is_marked_too_early_whatever_happens_meanwhile(tmp_path, monkeypatch, seed):
    """Updates that are read file by file, deployed (also under a name that was there before) and removed at any moment of the
    migration, by updaters that began before or after the setting, and restarts at any moment: a start that requires fs-verity
    finds it on every file. In the end everything is marked."""
    dice = random.Random(seed)
    pc, old = _old_pc(tmp_path)
    pc.setting = dice.choice([None, "no", "maybe", "maybe", "yes"])        # as an older version left it
    fans = ["0a", "2e", "5b", "9d", "c3", "f0"]
    updaters = []                                                          # [setting, files still to write, files written]

    def meanwhile():
        what = dice.random()
        if what < 0.06:                                                    # an updater begins: it keeps the setting that it read
            updaters.append([pc.setting, dice.sample(fans, 3), []])
        elif what < 0.30 and updaters:                                     # ... writes a file, or deploys after the last one
            one = dice.choice(updaters)
            if one[1]:
                one[2].append(pc.write(pc.object(one[1].pop()), one[0]))
            else:
                updaters.remove(one)
                if free := [n for n in (1001, 1002, 1003) if not (pc.deploys / f"{n:064x}.0").exists()]:
                    pc.deploy(one[2], one[0], dice.choice(free))
        elif what < 0.34 and len(pc.uses) > 1:
            pc.remove(dice.choice([c for c in pc.uses if c != old]), [f for u in updaters for f in u[2]])
        elif what < 0.35:
            raise Stopped
    for _ in range(4):
        pc.at = meanwhile
        with contextlib.suppress(Stopped):                                 # now and then a program has a file open for writing
            pc.migrate(monkeypatch, lambda fd, name: "left" if dice.random() < 0.04 else pc.enable(fd, name))
        pc.at = lambda: None
        assert all(pc.starts(c) for c in pc.uses), "a start would stop"
        assert all(c.stat().st_ino in pc.verity for c in pc.uses if pc.marked(c))
        while updaters and dice.random() < 0.8:                            # an updater ends after it, or goes on in the next run
            setting, files, written = updaters.pop()
            pc.deploy(written + [pc.write(pc.object(d), setting) for d in files], setting)
        assert all(pc.starts(c) for c in pc.uses), "a start would stop"
    assert pc.migrate(monkeypatch) == 0
    assert all(pc.marked(c) and pc.starts(c) for c in pc.uses)


def test_the_walk_goes_in_the_order_of_the_inodes(tmp_path):
    """E-487: beside each other on the disk, so that btrfs writes few leaves for many files. The names are hashes and say nothing about that."""
    base, made = tmp_path / "repo/objects", []
    for i in range(300):
        name = base / f"{i * 151 % 256:02x}" / (f"{i * 7919 % 1000:062x}" + ".file")
        name.parent.mkdir(parents=True, exist_ok=True)
        name.write_bytes(b"x")
        made.append(name)
    asked = []
    counts = m.enable_objects(tmp_path / "repo", lambda fd, n: asked.append(os.stat(n, dir_fd=fd).st_ino) or "enabled", NoPace)
    assert asked == sorted(p.stat().st_ino for p in made) and counts["enabled"] == 300
    left_open = lambda: [fd for fd in os.listdir("/proc/self/fd") if os.path.realpath(f"/proc/self/fd/{fd}").startswith(str(tmp_path))]
    assert not left_open()
    assert m.enable_objects(tmp_path / "repo", lambda fd, n: "stop:enough", NoPace)["stop"] == "enough" and not left_open()


# --- write-back pacing (E-269) -----------------------------------------------------------------------------------------------
class Proc:
    """Stand-ins for /proc/self/io, /proc/meminfo, syncfs and the clock."""

    def __init__(self, written=0, dirty=0, fail=0, takes=0.5):
        self.mine, self.sys, self.fail, self.takes, self.now, self.synced, self.rests = written, dirty, fail, takes, 100.0, [], []

    def written(self):
        return self.mine

    def dirty(self):
        return self.sys

    def sync(self, fd):
        self.synced.append((fd, self.now))
        if self.fail:
            return self.fail
        self.now += self.takes(self.mine) if callable(self.takes) else self.takes          # a sync takes time
        self.sys = 0
        return 0

    def clock(self):
        return self.now

    def rest(self, seconds):
        self.rests.append(seconds)
        self.now += seconds

    def pacer(self, fd):
        return m.Pacer(fd, self.written, self.dirty, self.sync, self.clock, self.rest)


def _objects(p: Proc, pace, n: int, per_object: int = 0, dirty_per_object: int = 0, step: float = 0.0):
    for _ in range(n):
        p.mine += per_object
        p.sys += dirty_per_object
        p.now += step
        pace.tick()


def test_the_walk_syncs_after_dirtying_a_portion_of_its_own():
    p = Proc()
    pace = p.pacer(7)
    per = m.PACE_LEAST // (m.PACE_EVERY * 4)                  # the first portion after 4 looks; a sync of PACE_LONG keeps it
    _objects(p, pace, m.PACE_EVERY * 4 - 1, per)
    assert p.synced == []
    _objects(p, pace, 1, per)
    assert [fd for fd, _ in p.synced] == [7] and pace.syncs == {"own": 1, "dirty": 0, "end": 0} and pace.waited == 0.5
    _objects(p, pace, m.PACE_EVERY * 3, per)                   # counted again from the sync
    assert pace.syncs["own"] == 1
    _objects(p, pace, m.PACE_EVERY, per)
    assert pace.syncs["own"] == 2
    _objects(p, pace, 1, 0, step=0.0)
    assert pace.syncs["own"] == 2                              # its own bytes need no gap, but they need the bytes


def test_it_looks_only_every_pace_every_objects():
    p = Proc()
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY - 1, m.PACE_BYTES)          # far over the limit, but no look yet
    assert p.synced == []
    _objects(p, pace, 1)
    assert len(p.synced) == 1


def test_the_systems_dirty_pages_count_too_but_at_most_once_in_pace_gap():
    """For dirty pages that are not counted to the walk (/proc/self/io), and for other writers on the same filesystem."""
    p = Proc(dirty=m.PACE_DIRTY, takes=0.1)
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY)
    assert len(p.synced) == 1 and pace.syncs["dirty"] == 1
    p.sys = m.PACE_DIRTY * 2
    _objects(p, pace, m.PACE_EVERY, step=(m.PACE_GAP - 0.1) / m.PACE_EVERY)
    assert len(p.synced) == 1                                   # too soon after the last one
    _objects(p, pace, m.PACE_EVERY, step=0.2 / m.PACE_EVERY)
    assert len(p.synced) == 2
    p.sys = m.PACE_DIRTY - 1
    _objects(p, pace, m.PACE_EVERY * 10, step=1.0)
    assert len(p.synced) == 2


def test_after_a_slow_sync_the_systems_dirty_pages_wait_four_times_as_long():
    """Review L1: another writer on the same filesystem keeps Dirty high; the walk must not spend most of its time syncing
    that writer's data."""
    p = Proc(dirty=m.PACE_DIRTY, takes=3.0)
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY)
    assert len(p.synced) == 1 and pace.gap == 12.0
    p.sys = m.PACE_DIRTY
    _objects(p, pace, m.PACE_EVERY * 11, step=1.0 / m.PACE_EVERY)          # 11 s later: still waiting
    assert len(p.synced) == 1
    _objects(p, pace, m.PACE_EVERY * 2, step=1.0 / m.PACE_EVERY)
    assert len(p.synced) == 2


def test_a_sync_for_the_systems_dirty_pages_restarts_the_walks_own_count_too():
    p = Proc(dirty=m.PACE_DIRTY)
    pace = p.pacer(3)
    per = m.PACE_LEAST // (m.PACE_EVERY * 2)
    _objects(p, pace, m.PACE_EVERY, per)                         # half a portion, Dirty over its limit
    assert pace.syncs == {"own": 0, "dirty": 1, "end": 0}
    _objects(p, pace, m.PACE_EVERY, per)                         # a portion since the start, half since the sync
    assert pace.syncs == {"own": 0, "dirty": 1, "end": 0}
    _objects(p, pace, m.PACE_EVERY, per)
    assert pace.syncs == {"own": 1, "dirty": 1, "end": 0}


def test_below_both_limits_or_without_proc_it_never_syncs_during_the_walk():
    p = Proc()
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY * 100, m.PACE_LEAST // (m.PACE_EVERY * 200), step=0.1)
    assert p.synced == []
    q = Proc()
    blind = m.Pacer(3, lambda: None, lambda: None, q.sync, q.clock, q.rest)
    _objects(q, blind, m.PACE_EVERY * 100)
    assert q.synced == []


def test_the_walk_ends_with_a_sync(tmp_path):
    """Whoever holds ostree's lock next does not wait for what the walk left dirty."""
    p = Proc()
    counts = m.enable_objects(_many_objects(tmp_path, 5), lambda fd, n: "enabled", p.pacer)
    assert len(p.synced) == 1 and counts["syncs"] == {"own": 0, "dirty": 0, "end": 1}
    answers = iter(["enabled", "stop:Read-only file system"])
    q = Proc()
    counts = m.enable_objects(_many_objects(tmp_path / "b", 5), lambda fd, n: next(answers), q.pacer)
    assert counts["stop"] and counts["syncs"]["end"] == 1                      # also after a walk that stopped early
    r = Proc()
    counts = m.enable_objects(_many_objects(tmp_path / "c", 0), lambda fd, n: "enabled", r.pacer)
    assert r.synced == []                                                      # nothing walked, nothing to sync


def test_a_failed_sync_turns_the_pacing_off_and_the_walk_goes_on(tmp_path):
    p = Proc(written=0, fail=m.errno.ENOSYS)
    repo = _many_objects(tmp_path, m.PACE_EVERY * 3)
    called = []
    counts = m.enable_objects(repo, lambda fd, n: called.append(n) or (p.__setattr__("mine", p.mine + m.PACE_BYTES) or "enabled"),
                              p.pacer)
    assert len(called) == m.PACE_EVERY * 3 and len(p.synced) == 1                # no further try, not even at the end
    assert counts["syncs"] == {"own": 0, "dirty": 0, "end": 0} and counts["stop"] is None
    assert counts["pacing_off"] == m.os.strerror(m.errno.ENOSYS)


def _walk_of(p: Proc, own: int):
    """A walk that writes OWN bytes, a MiB per look."""
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY * (own >> 20), (1 << 20) // m.PACE_EVERY)
    pace.finish()
    return pace


def test_on_a_slow_disk_others_get_the_disk_half_of_the_time_and_no_sync_is_long():
    """KI-270: 72 syncs of 64 MiB took 546 of 631 s on a VM's disk that wrote 8.4 MiB a second, and every fsync of another program waited behind them."""
    p, done = Proc(), [0]

    def takes(mine):
        size, done[0] = mine - done[0], mine
        return size / (8.4 * (1 << 20))
    p.takes = takes
    pace = _walk_of(p, 4608 << 20)
    assert pace.longest < 1.0 and pace.portions == (m.PACE_LEAST, m.PACE_LEAST)
    assert abs(pace.rested - pace.waited) < 1.0 and len(p.rests) == pace.syncs["own"] and pace.syncs["end"] == 1
    assert p.now - 100 < 2 * 549 + 5                          # the price: twice as long at most, when the disk writes as fast as before


def test_on_a_quick_disk_the_portions_grow_to_what_they_were():
    p, done = Proc(), [0]

    def takes(mine):
        size, done[0] = mine - done[0], mine
        return size / (1000 << 20)
    p.takes = takes
    pace = _walk_of(p, 4608 << 20)
    assert pace.portions == (m.PACE_LEAST, m.PACE_BYTES) and pace.syncs["own"] < 80 and pace.rested < 5


@pytest.mark.parametrize("each, rate, portions, seconds", [(0.05, 100, (8, 32), 110), (0.3, 100, (8, 8), 440), (1.0, 100, (8, 8), 1250)], ids=["a little", "a hard disk's search", "a very slow one"])
def test_a_sync_that_costs_something_by_itself_ends_with_small_portions_and_the_walk_still_ends(each, rate, portions, seconds):
    """A sync on a hard disk takes a while however little it writes. Smaller portions do not help there, so the price is the time: 4,608 MiB at `rate` MiB a second."""
    p, done = Proc(), [0]

    def takes(mine):
        size, done[0] = mine - done[0], mine
        return each + size / (rate << 20)
    p.takes = takes
    pace = _walk_of(p, 4608 << 20)
    assert pace.portions == tuple(x << 20 for x in portions) and pace.longest < max(m.PACE_LONG, each + 0.1) and p.now - 100 < seconds


def test_a_sync_that_took_long_makes_the_next_portion_smaller_in_that_measure():
    p = Proc(takes=0.0)
    pace = p.pacer(3)
    for expected in (16, 32, 64, 64):
        _objects(p, pace, m.PACE_EVERY, pace.portion // m.PACE_EVERY)
        assert pace.portion == expected << 20
    for takes, expected in ((1.0, 32 << 20), (0.4, 32 << 20), (60.0, m.PACE_LEAST), (0.2, 16 << 20)):
        p.takes = takes
        _objects(p, pace, m.PACE_EVERY, pace.portion // m.PACE_EVERY)
        assert pace.portion == expected, takes
    assert pace.longest == 60.0 and [round(s, 6) for s in p.rests] == [0.0] * 4 + [1.0, 0.4, m.PACE_REST, 0.2] and abs(pace.rested - sum(p.rests)) < 1e-9
    assert pace.syncs["own"] == 8 and pace.portions == (m.PACE_LEAST, m.PACE_BYTES)


def test_only_the_walks_own_syncs_say_how_large_a_portion_may_be():
    """A sync for the system's Dirty writes what others wrote, or next to nothing."""
    p = Proc(dirty=m.PACE_DIRTY, takes=0.0)
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY)
    assert pace.syncs["dirty"] == 1 and pace.portion == m.PACE_LEAST
    p.mine = m.PACE_BYTES
    _objects(p, pace, m.PACE_EVERY)
    assert pace.syncs["own"] == 1 and pace.portion == m.PACE_LEAST * 2
    p.sys, p.takes = m.PACE_DIRTY, 30.0
    _objects(p, pace, m.PACE_EVERY, step=1.0)
    assert pace.syncs["dirty"] == 2 and pace.portion == m.PACE_LEAST * 2 and p.rests[-1] == m.PACE_REST


def test_a_clock_that_is_set_and_a_stop_during_a_rest(monkeypatch):
    """The real clock and the real rest: setting the PC's clock must not make a sync look long, and a shutdown need not wait for a rest."""
    real = {k: v.default for k, v in inspect.signature(m.Pacer.__init__).parameters.items()}
    assert real["clock"] is m.time.monotonic and real["rest"] is m.rest
    code = "import importlib.machinery as i, importlib.util as u, sys; sys.dont_write_bytecode = True\n" \
           f"l = i.SourceFileLoader('m', {str(m.__file__)!r}); m = u.module_from_spec(u.spec_from_loader('m', l)); l.exec_module(m)\n" \
           "m.listen()\np = m.Pacer(0, sync=lambda fd: 0, clock=iter([15.0, 15.0]).__next__)\nprint('rests', flush=True)\np._sync('own', 0.0)"
    child = subprocess.Popen([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, text=True)
    assert child.stdout.readline() == "rests\n"
    m.time.sleep(0.3)
    child.terminate()
    assert child.wait(3) == 0                                              # not killed: a kill in the middle of a file does harm (KI-284)


def test_after_its_last_sync_the_walk_does_not_rest():
    p = Proc()
    pace = p.pacer(3)
    _objects(p, pace, 1)
    pace.finish()
    assert pace.syncs["end"] == 1 and p.rests == []


def test_the_report_names_the_portions(tmp_path, capsys):
    p = Proc(takes=0.1)
    root = _root(tmp_path)
    base = root / m.REPO.lstrip("/") / "objects"
    for i in range(m.PACE_EVERY * 3):
        d = base / f"{i % 256:02x}"
        d.mkdir(parents=True, exist_ok=True)
        (d / (f"{i:062x}" + ".file")).write_bytes(b"x")

    def enable(fd, name):
        p.mine += m.PACE_LEAST * 2 // m.PACE_EVERY
        return "enabled"
    assert m.main(root, Ostree(value="no"), _state("missing"), enable=enable, pacer=p.pacer) == 0
    out = capsys.readouterr().out
    assert "synced its filesystem 3 times in 0.3 s (2 for its own data in portions of 8 to 16 MiB, 0 for the system's Dirty, 1 at its end), the longest 0.1 s, and rested 0.2 s\n" in out, out


def _many_objects(tmp_path: Path, n: int) -> Path:
    repo = tmp_path / "repo"
    (repo / "objects").mkdir(parents=True)
    for i in range(n):
        d = repo / "objects" / f"{i % 256:02x}"
        d.mkdir(exist_ok=True)
        (d / (f"{i:062x}" + ".file")).write_bytes(b"x")
    return repo


def _main_with(tmp_path, p: Proc, n: int):
    root = _root(tmp_path)
    base = root / m.REPO.lstrip("/") / "objects"
    for i in range(n):
        d = base / f"{i % 256:02x}"
        d.mkdir(parents=True, exist_ok=True)
        (d / (f"{i:062x}" + ".file")).write_bytes(b"x")
    return m.main(root, Ostree(value="no"), _state("missing"), enable=lambda fd, name: "enabled", pacer=p.pacer)


def test_the_walk_paces_each_object_and_reports_it(tmp_path, capsys):
    p = Proc(dirty=m.PACE_DIRTY)
    assert _main_with(tmp_path, p, m.PACE_EVERY * 2) == 0
    out = capsys.readouterr().out
    assert "the walk synced its filesystem 2 times in 1.0 s (0 for its own data, 1 for the system's Dirty, 1 at its end), the longest 0.5 s, and rested 0.5 s\n" in out, out


def test_a_pacing_that_failed_is_reported(tmp_path, capsys):
    p = Proc(dirty=m.PACE_DIRTY, fail=m.errno.EIO)
    assert _main_with(tmp_path, p, m.PACE_EVERY) == 0
    out = capsys.readouterr().out
    assert f"synced its filesystem 0 times in 0.0 s" in out and f"; pacing turned off: syncfs failed ({os.strerror(errno.EIO)})" in out


def test_the_proc_readers_and_syncfs_work_here(tmp_path):
    """On the Linux that runs the tests: the files are there and parse, and syncfs(2) answers 0 for a directory and the
    error number for a closed descriptor."""
    assert isinstance(m.own_written(), int) and isinstance(m.system_dirty(), int)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert m.syncfs(fd) == 0
    finally:
        os.close(fd)
    assert m.syncfs(fd) == errno.EBADF


def test_syncfs_gives_the_kernels_error_number(monkeypatch):
    class Libc:
        def syncfs(self, fd):
            m.ctypes.set_errno(errno.EROFS)
            return -1
    monkeypatch.setattr(m.ctypes, "CDLL", lambda *a, **k: Libc())
    assert m.syncfs(3) == errno.EROFS


def test_the_proc_readers_say_none_rather_than_guess(monkeypatch):
    def refuse(*a, **k):
        raise PermissionError(13, "denied")
    monkeypatch.setattr(m, "open", refuse, raising=False)
    assert m.own_written() is None and m.system_dirty() is None


def test_by_default_the_walk_paces_with_the_real_readers(tmp_path, monkeypatch):
    made = []
    real = m.Pacer

    class Spy(real):
        def __init__(self, fd, *a, **k):
            made.append((a, k))
            super().__init__(fd, *a, **k)
    monkeypatch.setattr(m, "Pacer", Spy)
    counts = m.enable_objects(_many_objects(tmp_path, 3), lambda fd, n: "enabled")
    assert made == [((), {})] and counts["enabled"] == 3
    p = real(5)
    assert (p.written, p.dirty, p.sync, p.rest) == (m.own_written, m.system_dirty, m.syncfs, m.rest)


def test_the_proc_readers_read_the_right_lines(monkeypatch):
    import io
    files = {"/proc/self/io": b"rchar: 9\nwchar: 8\nsyscr: 1\nsyscw: 1\nread_bytes: 4096\nwrite_bytes: 12288\n"
                              b"cancelled_write_bytes: 0\n",
             "/proc/meminfo": b"MemTotal: 8000000 kB\nDirty:          355000 kB\nWriteback:  12 kB\n"}
    monkeypatch.setattr(m, "open", lambda path, mode="r": io.BytesIO(files[path]), raising=False)
    assert m.own_written() == 12288 and m.system_dirty() == 355000 * 1024


def test_the_limits_keep_what_a_remount_waits_for_small():
    """E-231 step 11 (VIRTUAL): the walk left up to 355 MB dirty, and a power-profile switch took 18.6 s while a remount
    waited in its sync. The limits keep the walk's share to a fifth of that or less, and look often enough (a few thousand
    objects a second in the lab)."""
    assert m.PACE_BYTES <= 64 << 20 and m.PACE_DIRTY <= 128 << 20 and m.PACE_GAP <= 1.0 and m.PACE_EVERY <= 64
    assert m.PACE_LEAST <= 8 << 20 and m.PACE_LONG <= 0.5 and m.PACE_REST <= 20       # KI-270


# KI-284: a program that is killed while the kernel switches fs-verity on for a file can make the whole file system read-only (btrfs, Linux 7.3). So the
# program ends between two files, and it is the only one that switches fs-verity on (KI-285).

@pytest.fixture
def listening(monkeypatch):
    """The program hears the signals as in the service, and pytest gets its own handlers back."""
    before = {number: signal.getsignal(number) for number in m.SIGNALS}
    monkeypatch.setattr(m, "_asked", [])
    m.listen()
    yield
    for number, handler in before.items():
        signal.signal(number, handler)


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_stop_during_the_walk_ends_after_the_file_it_came_in(tmp_path, monkeypatch, capsys, listening, number):
    pc, old = _old_pc(tmp_path)
    monkeypatch.setattr(NoPace, "finish", lambda self: pytest.fail("a shutdown waits for a sync of the walk"))
    done, ran, inner = [], [], pc.run

    def enable(dir_fd, name):
        if not done:
            os.kill(os.getpid(), number)                                   # systemd, in the middle of a file
        done.append(name)
        return pc.enable(dir_fd, name)
    pc.run = lambda argv: ran.append(argv[1:3]) or inner(argv)
    assert pc.migrate(monkeypatch, enable) == 0                            # the unit does not fail for a restart
    assert len(done) == 1 and len(pc.verity) == 1, "the file is finished, and no other one is begun"
    assert ran == [["config", f"--repo={m.REPO}"]] * 2 + [["show", "--property=ActiveState"]] and not pc.marked(old)
    assert f"stopped early: {m.STOPPED}, the next start does the rest" in capsys.readouterr().out
    monkeypatch.setattr(NoPace, "finish", lambda self: None)
    _next_start_does_the_rest(pc, old, monkeypatch)


def _next_start_does_the_rest(pc, old, monkeypatch):
    m._asked.clear()
    assert pc.migrate(monkeypatch) == 0 and pc.marked(old) and pc.starts(old)


@pytest.mark.parametrize("last", ["object", "image", "second image"])
def test_a_stop_in_the_last_file_marks_nothing(tmp_path, monkeypatch, capsys, listening, last):
    pc, old = _old_pc(tmp_path)
    other = pc.deploy(pc.pull(["0a"]))
    left, asked = [{"object": 3, "image": 4, "second image": 5}[last]], []

    def enable(dir_fd, name):
        left[0] -= 1
        asked.append(name)
        if not left[0]:
            os.kill(os.getpid(), signal.SIGTERM)
        return pc.enable(dir_fd, name)
    assert pc.migrate(monkeypatch, enable) == 0 and left == [0], "a file was begun after the signal"
    assert asked.count(".ostree.cfs") == ("object", "image", "second image").index(last) and not pc.marked(old) and not pc.marked(other)
    assert capsys.readouterr().out.count("the next start does the rest") == 1
    _next_start_does_the_rest(pc, old, monkeypatch)
    assert pc.marked(other)


def test_a_stop_while_it_waits_for_a_writer_begins_no_new_walk(tmp_path, monkeypatch, capsys, listening):
    pc, old = _old_pc(tmp_path)
    monkeypatch.setattr(m, "rest", lambda seconds: os.kill(os.getpid(), signal.SIGTERM))
    asked = []
    assert pc.migrate(monkeypatch, lambda fd, name: asked.append(name) or ("left" if name.startswith("5") else pc.enable(fd, name))) == 0
    assert len(asked) == 3 and "the next start does the rest" in capsys.readouterr().out
    monkeypatch.setattr(m, "rest", lambda seconds: None)
    _next_start_does_the_rest(pc, old, monkeypatch)


def test_after_a_stop_the_walk_waits_for_no_sync(tmp_path, listening):
    """The signal comes in the file after which a sync is due. On a slow disk one took seconds (KI-270), and the shutdown writes everything itself."""
    p, seen = Proc(dirty=m.PACE_DIRTY), []

    def enable(fd, name):
        seen.append(name)
        if len(seen) == m.PACE_EVERY:
            os.kill(os.getpid(), signal.SIGTERM)
        return "enabled"
    counts = m.enable_objects(_many_objects(tmp_path, m.PACE_EVERY * 2), enable, p.pacer)
    assert len(seen) == counts["enabled"] == m.PACE_EVERY and counts["stop"] == m.STOPPED and counts["syncs"] == {"own": 0, "dirty": 0, "end": 0}


def test_a_stop_before_the_walk_begins_nothing(tmp_path, monkeypatch, capsys, listening):
    pc, old = _old_pc(tmp_path)
    assert pc.migrate(monkeypatch, sysroot=lambda runner: os.kill(os.getpid(), signal.SIGTERM)) == 0 and not pc.verity
    assert "the next start does the rest" in capsys.readouterr().out
    _next_start_does_the_rest(pc, old, monkeypatch)


def test_the_commands_do_not_hear_the_signals():
    for number in m.SIGNALS:
        said = m.run(["sh", "-c", f"kill -{int(number)} $$; echo goes on"])
        assert (said.returncode, said.stdout) == (0, "goes on\n"), said


def test_a_rest_ends_at_a_signal(listening):
    began = time.monotonic()
    m.rest(0.05)
    assert time.monotonic() - began >= 0.05
    later = subprocess.Popen(["sh", "-c", f"sleep 0.3; kill -TERM {os.getpid()}"])
    began = time.monotonic()
    m.rest(m.PACE_REST)
    assert later.wait() == 0 and m._asked == [signal.SIGTERM] and time.monotonic() - began < m.PACE_REST / 2


SLOW_KERNEL = '''
import errno, sys
from pathlib import Path
helper, root, end = *sys.argv[1:], 'sys.exit(main(only_setting=sys.argv[1:] == ["setting"]))'
program = Path(helper).read_text()
assert program.count(end) == 1
program = program.replace(end, """
def ioctl(fd, number, *more):
    if number == FS_IOC_MEASURE_VERITY:
        raise OSError(errno.ENODATA, "none")
    print("begins", flush=True)
    end = time.monotonic() + 1
    while time.monotonic() < end:
        time.sleep(0.05)
    print("ends", flush=True)

fcntl.ioctl = ioctl
sys.exit(main(Path(sys.argv[2]), sysroot=lambda r: None))
""")
exec(compile(program, "tgos-verity-migrate", "exec"), {"__name__": "__main__"})
'''
# ostree and systemctl for the program's own runner
OSTREE = """#!/bin/sh
case "$1" in
  config) echo no ;;
  *) echo active ;;
esac
"""


def test_the_program_itself_finishes_its_work_when_systemd_stops_it(tmp_path):
    """The whole program with its own runner, and SIGTERM from outside, three times, to it and to all that it started: in the middle of the kernel's work for a file (a slow
    stand-in for it)."""
    pc, old = _old_pc(tmp_path)
    (tmp_path / "bin").mkdir()
    for name in ("ostree", "systemctl"):
        (tmp_path / "bin" / name).write_text(OSTREE)
        (tmp_path / "bin" / name).chmod(0o755)
    p = subprocess.Popen([sys.executable, "-I", "-c", SLOW_KERNEL, str(HELPER), str(pc.root)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                         env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})
    said = []
    for line in p.stdout:
        said.append(line.strip())
        if said[-1] == "begins":
            for _ in range(3):
                os.killpg(p.pid, signal.SIGTERM)
                time.sleep(0.1)
    assert p.wait(30) == 0, said
    assert said.count("begins") == said.count("ends") == 1, said


def test_the_commands_have_no_limit_after_which_they_are_killed(monkeypatch):
    asked = []
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: asked.append(k))
    m.run(["ostree", "config"])
    assert asked == [{"capture_output": True, "text": True, "preexec_fn": m._deaf}]
    assert inspect.signature(m.main).parameters["runner"].default is m.run
    assert inspect.getsource(m).count("subprocess.run(") == 1


def test_systemd_waits_for_the_program_and_nothing_else_ends_it():
    """The base's own limit is 15 s (/etc/systemd/system.conf.d/timeout.conf), after which systemd kills. Whatever else can end the program is not set. Its slice only shares the processor (D-434): systemd stops one after the units in it."""
    unit = _unit("tgos-verity-migrate.service")
    service = [x.split("=", 1) for x in unit[unit.index("[Service]") + 1:]]
    ends = [(k, v) for k, v in service if k.startswith(("Kill", "Send", "Timeout", "Watchdog", "RuntimeMax", "FinalKill", "RestartKill", "OOM", "ManagedOOM", "Memory", "ExecStop", "Slice", "JobTimeout"))]
    assert sorted(ends) == [("ManagedOOMPreference", "omit"), ("MemoryHigh", "512M"), ("OOMScoreAdjust", "-900"), ("Slice", "tgosbackground.slice"), ("TimeoutStopSec", "5min")]


def test_the_service_runs_this_program_and_nothing_else():
    """`setting` there would end every pin without a failed unit, and post-copy does not hear a stop. Without CAP_DAC_OVERRIDE, or in a user namespace, the kernel refuses every object."""
    unit = _unit("tgos-verity-migrate.service")
    assert [x for x in unit if x.startswith("Exec")] == ["ExecStart=/usr/libexec/tgos/tgos-verity-migrate"]
    assert not [x for x in unit if x.startswith(("CapabilityBoundingSet", "AmbientCapabilities", "RestrictNamespaces", "PrivateUsers", "User=", "DynamicUser", "ReadOnlyPaths", "SystemCall", "ConditionPath"))
                and x != "ConditionPathExists=/run/ostree-booted"]
    assert not re.search(r"post-copy|Popen|os\.(system|popen|exec|spawn|posix_spawn)", inspect.getsource(m))
