"""D-115: tgos-verity-migrate gives the deployment's files fs-verity (ostree's own `admin post-copy`), and the initramfs asks for
fs-verity only once the deployment's composefs image has it. The ostree commands and the kernel's answer are faked here; what
ostree and the kernel do is VIRTUAL (E-231) or read in their source (ostree 2026.4, Linux 7.3)."""
from __future__ import annotations

import errno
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


class Ostree:
    """A fake `ostree`: the repository config value, and whether each command succeeds."""

    def __init__(self, value=None, set_ok=True, post_copy_ok=True):
        self.value, self.set_ok, self.post_copy_ok, self.calls = value, set_ok, post_copy_ok, []

    def __call__(self, argv):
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


def test_the_initramfs_keeps_systemds_freeze():
    """No CrashAction=reboot: E-231 C (VIRTUAL) showed GRUB starting the same protected entry again and again (7 rounds in
    181 s, no fallback) when boot counting is not armed. A start that cannot go on stops with its message on screen."""
    assert not (PIN / "tgos-crash-reboot.conf").exists()
    setup = (PIN / "module-setup.sh").read_text()
    assert "CrashAction" not in setup and "system.conf.d" not in setup and "lsattr" in setup


def test_the_migration_runs_at_every_start_without_holding_it():
    unit = (FILES / "usr/lib/systemd/system/tgos-verity-migrate.service").read_text()
    assert "Type=exec" in unit and "ConditionPathExists=/run/ostree-booted" in unit and "Nice=19" in unit
    build = (FILES.parents[0] / "build/build.sh").read_text()
    assert "tgos-verity-migrate.service" in build


def test_the_build_needs_no_package_from_the_network():
    """Review B2: the image is built without network (lab/image-build.sh, GitHub's image checks), and a package fetched
    at build time would tie the release's digest to a mirror's state. Every program the pin uses is in the base."""
    build = (FILES.parents[0] / "build/build.sh").read_text()
    need = next(ln for ln in build.splitlines() if ln.startswith("NEED=("))
    assert "fsverity-utils" not in need and "e2fsprogs" in need
    setup = (PIN / "module-setup.sh").read_text()
    assert "fsverity" not in setup.replace("fs-verity", "")
