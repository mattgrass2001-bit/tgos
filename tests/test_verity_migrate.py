"""D-115: tgos-verity-migrate gives the deployment's files fs-verity (ostree's own `admin post-copy`), and the initramfs asks for
fs-verity only once the deployment's composefs image has it. The ostree commands and the kernel's answer are faked here; what
ostree and the kernel do is VIRTUAL (E-231) or read in their source (ostree 2026.4, Linux 7.3)."""
from __future__ import annotations

import errno
import fcntl
import importlib.machinery
import importlib.util
import os
import subprocess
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
    """The tests never unshare pytest's own mount namespace: by default the object walk is refused, as where unshare fails,
    and post-copy does all of it. The tests of the walk pass their own `sysroot`."""
    monkeypatch.setattr(m, "writable_sysroot", lambda runner: "test: no mount namespace", raising=False)


class Ostree:
    """A fake `ostree`: the repository config value, and whether each command succeeds."""

    def __init__(self, value=None, set_ok=True, post_copy_ok=True, greenboot="active"):
        self.value, self.set_ok, self.post_copy_ok, self.calls = value, set_ok, post_copy_ok, []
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
        if argv[1:] == ["admin", "post-copy"]:
            return subprocess.CompletedProcess(argv, 0 if self.post_copy_ok else 1, "", "" if self.post_copy_ok else "EIO")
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


def _states(*answers):
    """The kernel's answer for the composefs image, before and after post-copy."""
    seen = list(answers)

    def state(path):
        assert str(path).endswith("/sysroot" + TARGET + "/.ostree.cfs"), path
        return seen.pop(0) if len(seen) > 1 else seen[0]
    return state


def test_a_pc_from_before_the_pin_is_migrated(tmp_path, capsys):
    ostree = Ostree(value=None)
    assert m.main(_root(tmp_path), ostree, _states("missing", "enabled")) == 0
    assert ostree.did() == ["get", "set", "admin post-copy"] and ostree.value == "maybe"
    assert "next protected start mounts the deployment with fs-verity required" in capsys.readouterr().out


def test_the_setting_is_the_one_ostree_reads():
    """ostree 2026.4 reads [ex-integrity] fsverity (yes/no/maybe) of the system repository; without it post-copy does nothing
    (ostree_sysroot_update_post_copy returns at once), and 'yes' would stop updates on a filesystem without fs-verity."""
    assert m.SETTING == "ex-integrity.fsverity" and m.REPO == "/sysroot/ostree/repo"
    assert "\"maybe\"]" in HELPER.read_text()


@pytest.mark.parametrize("value", ["maybe", "yes", "true", "1"])
def test_a_config_that_asks_already_is_left_alone(tmp_path, value):
    ostree = Ostree(value=value)
    assert m.main(_root(tmp_path), ostree, _states("missing", "enabled")) == 0
    assert ostree.did() == ["get", "admin post-copy"] and ostree.value == value


@pytest.mark.parametrize("value", [None, "no", "false", "0"])
def test_a_config_that_does_not_ask_is_set_to_maybe(tmp_path, value):
    ostree = Ostree(value=value)
    assert m.main(_root(tmp_path), ostree, _states("missing", "enabled")) == 0
    assert ostree.did() == ["get", "set", "admin post-copy"] and ostree.value == "maybe"


def test_a_migrated_pc_does_nothing(tmp_path, capsys):
    ostree = Ostree(value="maybe")
    assert m.main(_root(tmp_path), ostree, _states("enabled")) == 0
    assert ostree.did() == ["get"] and "have fs-verity already" in capsys.readouterr().out


def test_an_image_with_verity_but_no_config_still_gets_the_config(tmp_path):
    """New objects get fs-verity only with the setting; the image's own fs-verity is not enough."""
    ostree = Ostree(value=None)
    assert m.main(_root(tmp_path), ostree, _states("enabled", "enabled")) == 0
    assert ostree.did() == ["get", "set", "admin post-copy"]


def test_a_failed_set_stops_before_post_copy(tmp_path, capsys):
    ostree = Ostree(value=None, set_ok=False)
    assert m.main(_root(tmp_path), ostree, _states("missing")) == 1
    assert ostree.did() == ["get", "set"] and "read-only file system" in capsys.readouterr().out


def test_a_failed_post_copy_fails_the_unit(tmp_path):
    ostree = Ostree(value="maybe", post_copy_ok=False)
    assert m.main(_root(tmp_path), ostree, _states("missing")) == 1


def test_a_post_copy_that_gives_no_fs_verity_does_not_fail_the_unit(tmp_path, capsys):
    """With "maybe" ostree goes on quietly where it cannot give a file fs-verity. The unit must not fail at every start for
    that."""
    ostree = Ostree(value=None)
    assert m.main(_root(tmp_path), ostree, _states("missing", "missing")) == 0
    out = capsys.readouterr().out
    assert "not pinned" in out and "Not tried again for this deployment" in out
    assert (tmp_path / m.TRIED).read_text() == TARGET + "\n"


def test_post_copy_is_not_repeated_at_every_start_for_the_same_deployment(tmp_path, capsys):
    """Review RP-3: post-copy reads every object (7.6 minutes in E-231 B) and holds the sysroot lock; once it gave this
    deployment's image no fs-verity, the next starts leave it."""
    root = _root(tmp_path)
    assert m.main(root, Ostree(value=None), _states("missing", "missing")) == 0
    for _ in range(2):
        again = Ostree(value="maybe")
        assert m.main(root, again, _states("missing")) == 0
        assert "admin post-copy" not in again.did(), "full-repository scan at every start"
    assert "ran for this deployment once" in capsys.readouterr().out


def test_the_next_deployment_is_tried_again(tmp_path):
    root = _root(tmp_path)
    (tmp_path / m.TRIED).parent.mkdir(parents=True)
    (tmp_path / m.TRIED).write_text("/ostree/boot.1/default/fedcba98/0\n")      # an earlier deployment
    ostree = Ostree(value="maybe")
    assert m.main(root, ostree, _states("missing", "enabled")) == 0
    assert ostree.did() == ["get", "admin post-copy"]


def test_the_note_never_stops_putting_the_setting_back(tmp_path):
    """The note only spares a full read for an image without fs-verity; a removed setting is set again whatever it says."""
    root = _root(tmp_path)
    (tmp_path / m.TRIED).parent.mkdir(parents=True)
    (tmp_path / m.TRIED).write_text(TARGET + "\n")
    ostree = Ostree(value=None)
    assert m.main(root, ostree, _states("enabled", "enabled")) == 0
    assert ostree.did() == ["get", "set", "admin post-copy"]


def test_a_note_that_cannot_be_written_does_not_fail_the_unit(tmp_path, capsys):
    root = _root(tmp_path)
    (tmp_path / "var").write_text("not a directory")
    assert m.main(root, Ostree(value=None), _states("missing", "missing")) == 0
    assert "runs again at the next start" in capsys.readouterr().out


def test_a_filesystem_that_answers_unsupported_is_left_alone(tmp_path):
    ostree = Ostree(value=None)
    assert m.main(_root(tmp_path), ostree, _states("unsupported")) == 0
    assert ostree.did() == ["get"]


@pytest.mark.parametrize("case", ["not-ostree", "no-word", "not-under-ostree", "no-image"])
def test_nothing_to_do(tmp_path, case):
    ostree = Ostree(value=None)
    cmdline = {"no-word": "root=UUID=x rw", "not-under-ostree": "ostree=/sysroot/x rw"}.get(case, f"ostree={TARGET} rw")
    root = _root(tmp_path, cmdline=cmdline, booted=case != "not-ostree")
    assert m.main(root, ostree, _states("absent")) == 0
    assert ostree.calls == []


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

def test_the_initramfs_asks_for_verity_only_when_the_image_has_it():
    text = (PIN / "tgos-pin-config.sh").read_text()
    check = text.index('flags=$(lsattr -- "$cfs" 2>/dev/null) || flags=""')
    assert check < text.index("enabled = verity") and "exit 0" in text[check:text.index("enabled = verity")]
    assert '    *V*) ;;' in text[check:text.index("enabled = verity")]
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
    """E-263 (E-231 step 8b, VIRTUAL): run as part of the start, post-copy held ostree's sysroot lock for minutes, and greenboot's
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
    links = next(ln for ln in build.splitlines() if ln.startswith("for u in tgos-bootentries.service"))
    assert "tgos-verity-migrate" not in links, links
    assert "/usr/lib/systemd/system/tgos-*.timer" in build                     # systemd-analyze verify reads the timer too


# --- E-263: the objects get fs-verity without the sysroot lock, then post-copy ------------------------------------------------
def _repo(root, objects=("ab/" + "c" * 62 + ".file", "ab/" + "d" * 62 + ".file", "0f/" + "e" * 62 + ".file")):
    base = root / "sysroot/ostree/repo/objects"
    for rel in objects:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_bytes(b"content")
    return base


def test_the_objects_get_fs_verity_before_post_copy(tmp_path, capsys):
    root = _root(tmp_path)
    base = _repo(root)
    (base / "ab" / ("1" * 62 + ".dirtree")).write_bytes(b"x")                   # not a content object
    (base / "zz").mkdir()
    (base / "zz" / ("2" * 62 + ".file")).write_bytes(b"x")                    # not a two-hex directory
    log = []
    ostree = Ostree(value=None)
    inner = ostree.__call__

    def runner(argv):
        log.append(" ".join(argv[1:3]))
        return inner(argv)

    def enable(dir_fd, name):
        log.append("enable " + name[:2])
        return "enabled"
    namespaced = []
    assert m.main(root, runner, _states("missing", "enabled"), sysroot=lambda r: namespaced.append(r) or None,
                  enable=enable) == 0
    assert log == ["config --repo=" + m.REPO, "show --property=ActiveState", "config --repo=" + m.REPO, "enable ee", "enable cc",
                   "enable dd", "admin post-copy"], log
    assert namespaced == [runner]
    assert "fs-verity switched on for 3 objects without the sysroot lock (0 had it, 0 skipped)" in capsys.readouterr().out


def test_without_a_writable_sysroot_post_copy_does_all_of_it(tmp_path, capsys):
    root = _root(tmp_path)
    _repo(root)
    ostree = Ostree(value="maybe")
    called = []
    assert m.main(root, ostree, _states("missing", "enabled"), sysroot=lambda r: "unshare refused",
                  enable=lambda fd, n: called.append(n) or "enabled") == 0
    assert called == [] and ostree.did()[-1] == "admin post-copy"
    assert "unshare refused; post-copy switches fs-verity on for every object" in capsys.readouterr().out


def test_a_walk_that_stops_leaves_the_rest_to_post_copy(tmp_path, capsys):
    root = _root(tmp_path)
    _repo(root)
    answers = iter(["had", "stop:Read-only file system"])
    ostree = Ostree(value="maybe")
    assert m.main(root, ostree, _states("missing", "enabled"), sysroot=lambda r: None, enable=lambda fd, n: next(answers)) == 0
    assert ostree.did()[-1] == "admin post-copy"
    out = capsys.readouterr().out
    assert "for 0 objects without the sysroot lock (1 had it, 0 skipped); stopped early: Read-only file system" in out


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
    (repo / "objects" / "ab").symlink_to(real / "ab")                              # a linked fan-out directory: skipped
    counts = m.enable_objects(repo, lambda fd, n: called.append(n) or "enabled")
    assert called == [] and counts == {"enabled": 0, "had": 0, "skipped": 1, "stop": None,
                                       "syncs": {"own": 0, "dirty": 0, "end": 0}, "sync_s": 0.0, "pacing_off": None}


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
        for err, want in ((errno.EEXIST, "had"), (errno.ETXTBSY, "skipped"), (errno.EFBIG, "skipped"), (errno.EINVAL, "stop:"),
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
    read-only /sysroot; any refusal leaves the objects to post-copy."""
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


@pytest.mark.parametrize("value", [None, "maybe"])
def test_nothing_runs_at_a_start_whose_greenboot_check_failed(tmp_path, capsys, value):
    """greenboot rolls back or restarts inside its check (greenboot 0.16.7 health_check); a check that failed and left the PC
    running waits for the owner. The migration neither sets the config nor reads the repository there (review RE263-3)."""
    root = _root(tmp_path)
    ostree = Ostree(value=value, greenboot="failed")
    walked = []
    assert m.main(root, ostree, _states("missing"), sysroot=lambda r: walked.append("ns"),
                  enable=lambda d, n: walked.append(n) or "enabled") == 0
    assert ostree.did() == ["get"] and walked == [] and ostree.asked
    assert "greenboot's check failed at this start" in capsys.readouterr().out


@pytest.mark.parametrize("state", ["active", "inactive", "activating", ""])
def test_a_check_that_did_not_fail_lets_it_run(tmp_path, state):
    """Only "failed" holds it back: a PC without greenboot (systemctl answers "inactive" for a unit it does not know) migrates."""
    root = _root(tmp_path)
    ostree = Ostree(value=None, greenboot=state)
    assert m.main(root, ostree, _states("missing", "enabled")) == 0
    assert ostree.did() == ["get", "set", "admin post-copy"]


def test_the_unit_still_orders_after_greenboot_and_never_requires_it():
    """Requires= on a greenboot unit would start greenboot's check again when it had failed, and that check restarts the PC
    or rolls back; the program asks for the state instead (review RE263-3)."""
    unit = _unit("tgos-verity-migrate.service")
    assert not [x for x in unit if x.startswith(("Requires=", "Requisite=", "BindsTo=", "Wants="))], unit
    assert "greenboot-healthcheck.service" in next(x for x in unit if x.startswith("After="))


def test_a_walk_that_cannot_read_a_directory_still_leaves_post_copy_to_run(tmp_path, monkeypatch, capsys):
    """An error while listing the objects ends the walk, not the program: post-copy still runs (review RE263-4)."""
    root = _root(tmp_path)
    _repo(root)
    real = os.listdir

    def listdir(path):
        if isinstance(path, int):
            raise OSError(errno.EIO, "Input/output error")
        return real(path)
    monkeypatch.setattr(m.os, "listdir", listdir)
    ostree = Ostree(value="maybe")
    assert m.main(root, ostree, _states("missing", "enabled"), sysroot=lambda r: None) == 0
    assert ostree.did() == ["get", "admin post-copy"]
    assert "stopped early: reading the objects failed (Input/output error)" in capsys.readouterr().out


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
    assert tail.index("sys.stdout.reconfigure(line_buffering=True)") < tail.index("sys.exit(main())")



# --- write-back pacing (E-269) -----------------------------------------------------------------------------------------------
class Proc:
    """Stand-ins for /proc/self/io, /proc/meminfo, syncfs and the clock."""

    def __init__(self, written=0, dirty=0, fail=0, takes=0.5):
        self.mine, self.sys, self.fail, self.takes, self.now, self.synced = written, dirty, fail, takes, 100.0, []

    def written(self):
        return self.mine

    def dirty(self):
        return self.sys

    def sync(self, fd):
        self.synced.append((fd, self.now))
        if self.fail:
            return self.fail
        self.now += self.takes                   # a sync takes time
        self.sys = 0
        return 0

    def clock(self):
        return self.now

    def pacer(self, fd):
        return m.Pacer(fd, self.written, self.dirty, self.sync, self.clock)


def _objects(p: Proc, pace, n: int, per_object: int = 0, dirty_per_object: int = 0, step: float = 0.0):
    for _ in range(n):
        p.mine += per_object
        p.sys += dirty_per_object
        p.now += step
        pace.tick()


def test_the_walk_syncs_after_dirtying_pace_bytes_of_its_own():
    p = Proc()
    pace = p.pacer(7)
    per = m.PACE_BYTES // (m.PACE_EVERY * 4)                  # PACE_BYTES after 4 looks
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
    per = m.PACE_BYTES // (m.PACE_EVERY * 2)
    _objects(p, pace, m.PACE_EVERY, per)                         # half of PACE_BYTES, Dirty over its limit
    assert pace.syncs == {"own": 0, "dirty": 1, "end": 0}
    _objects(p, pace, m.PACE_EVERY, per)                         # PACE_BYTES since the start, half since the sync
    assert pace.syncs == {"own": 0, "dirty": 1, "end": 0}
    _objects(p, pace, m.PACE_EVERY, per)
    assert pace.syncs == {"own": 1, "dirty": 1, "end": 0}


def test_below_both_limits_or_without_proc_it_never_syncs_during_the_walk():
    p = Proc()
    pace = p.pacer(3)
    _objects(p, pace, m.PACE_EVERY * 100, m.PACE_BYTES // (m.PACE_EVERY * 200), step=0.1)
    assert p.synced == []
    q = Proc()
    blind = m.Pacer(3, lambda: None, lambda: None, q.sync, q.clock)
    _objects(q, blind, m.PACE_EVERY * 100)
    assert q.synced == []


def test_the_walk_ends_with_a_sync_so_post_copy_starts_clean(tmp_path):
    """Post-copy holds the sysroot lock; what the walk left dirty would be written while it holds it."""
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
    rc = m.main(root, Ostree(value="maybe"), _states("missing", "enabled"), sysroot=lambda r: None,
                enable=lambda fd, name: "enabled", pacer=p.pacer)
    return rc


def test_the_walk_paces_each_object_and_reports_it(tmp_path, capsys):
    p = Proc(dirty=m.PACE_DIRTY)
    assert _main_with(tmp_path, p, m.PACE_EVERY * 2) == 0
    out = capsys.readouterr().out
    assert (f"the walk synced its filesystem 2 times in 1.0 s (0 for its own {m.PACE_BYTES >> 20} MiB, 1 for the system's "
            "Dirty, 1 at its end)\n") in out, out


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
    assert (p.written, p.dirty, p.sync) == (m.own_written, m.system_dirty, m.syncfs)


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
