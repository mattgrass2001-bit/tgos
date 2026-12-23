"""K-14 (D-335, E-650): the local settings that TGOS's initrd compares on a Protected Gaming Mode start, the word it measures, and the
verifier's reading of it. The initrd's script runs here as it is, on a small system root of the test's own."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_deployment_pin import BOOT, LISTED, PIN as DEPLOYMENT, appraise, log_of, pcr11_of
from test_pin_initrd_scripts import (CFS, HEALTHY_POSTURE, HEALTHY_SETTINGS, KINDS, PIN, PROTECTED_LINE, TARGET, fake_sysroot,
                                     run)
from tgos.policy import deployment as dp
from tgos.policy import settings as st

SCRIPT = PIN / "tgos-read-settings.sh"
# A few files of the image's /etc: a program's settings, a unit's start link, a switched-off unit, a folder of drop-ins.
ETC = {"passwd": "root:x:0:0:root:/root:/bin/bash\n", "hostname": "", "sudoers": "root ALL=(ALL) ALL\n", "bashrc": "# bash\n",
       "systemd/system/multi-user.target.wants/a.service": ("/usr/lib/systemd/system/a.service",),
       "systemd/system/iscsi.service": ("/dev/null",), "systemd/system/a.service.d/10-own.conf": "[Service]\n",
       "modprobe.d/own.conf": "blacklist x\n", "pki/ca/list": "one\n"}


def write(root: Path, files: dict) -> None:
    for name, content in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.is_symlink() or p.exists():
            p.unlink()
        if isinstance(content, tuple):
            p.symlink_to(content[0])
        else:
            p.write_text(content)


class System:
    """A system root as the initrd sees it: /etc and the /usr/etc it came from, and the /var beside the deployment."""

    def __init__(self, tmp: Path):
        self.root, self.tmp = fake_sysroot(tmp), tmp
        self.etc, self.base = self.root / "etc", self.root / "usr/etc"
        self.var = self.root / "sysroot/ostree/deploy/default/var"
        for d in (self.etc, self.base):
            d.mkdir(parents=True)
            write(d, ETC)
        for d in ("usrlocal/bin", "usrlocal/lib", "lib/systemd", "roothome"):
            (self.var / d).mkdir(parents=True)
        self.out = tmp / "run/tgos-settings"
        self.path = os.environ.get("PATH", "/usr/bin:/bin")

    def script(self, change: tuple[str, str] | None = None) -> Path:
        text = SCRIPT.read_text()
        if change is not None:
            assert text.count(change[0]) == 1, change[0]
            text = text.replace(*change)
        for old, new in (("\nSYSROOT=/sysroot\n", f"\nSYSROOT={self.root}\n"), ("\nOUT=/run/tgos-settings\n", f"\nOUT={self.out}\n")):
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        text = text.replace("/proc/cmdline", str(self.tmp / "cmdline")).replace("/proc/self/mountinfo", str(self.root.parent / "mountinfo"))
        copy = self.tmp / "read-settings.sh"
        copy.write_text(text)
        return copy

    def word(self, change: tuple[str, str] | None = None) -> str:
        (self.tmp / "cmdline").write_text(PROTECTED_LINE + "\n")
        r = subprocess.run(["bash", str(self.script(change))], capture_output=True, text=True, env={"PATH": self.path}, timeout=60)
        assert r.returncode == 0 and r.stdout.count("\n") == 1, (r.returncode, r.stdout, r.stderr)
        self.err = r.stderr
        return r.stdout.strip()

    def counts(self, change: tuple[str, str] | None = None) -> dict:
        kinds = st.parse(self.word(change))
        assert kinds is not None
        return {k: n for k, n in kinds.items() if n != 0}

    def names(self) -> list:
        return st.names(self.out / "changed")


@pytest.fixture
def system(tmp_path) -> System:
    return System(tmp_path)


# === 1. The initrd's script ==============================================================================================
def test_control_an_untouched_system_has_no_differences(system):
    assert system.word() == HEALTHY_SETTINGS and system.names() == [] and system.err == ""
    assert set(st.parse(HEALTHY_SETTINGS)) == set(KINDS) == set(st.KINDS)
    assert (system.out / "changed").stat().st_mode & 0o777 == 0o600
    assert sorted(p.name for p in system.out.iterdir()) == ["changed"]                     # nothing of its work is left


ADDED = {
    "systemd/system/x.service": "services", "systemd/system/x.timer": "services", "systemd/user/x.service": "services",
    "systemd/system.control/x.service": "services", "systemd/system.attached/x.service": "services",
    "systemd/system-generators/x": "services", "containers/systemd/x.container": "services",
    "systemd/system/a.service.d/20-x.conf": "dropins", "systemd/system/x.service.d/deep/er.conf": "dropins",
    "systemd/system.conf.d/x.conf": "dropins", "systemd/journald.conf": "dropins",
    "systemd/system/multi-user.target.wants/x.service": "switches", "systemd/system-preset/x.preset": "switches",
    "ld.so.preload": "loader", "ld.so.conf.d/x.conf": "loader", "environment": "loader", "environment.d/x.conf": "loader",
    "modprobe.d/x.conf": "kernel", "sysctl.d/x.conf": "kernel", "modules-load.d/x.conf": "kernel", "binfmt.d/x.conf": "kernel",
    "udev/rules.d/x.rules": "devices", "polkit-1/rules.d/x.rules": "rights", "pam.d/x": "rights", "sudoers.d/x": "rights",
    "dbus-1/system.d/x.conf": "rights", "userdb/x:wheel.membership": "rights", "tgos/x": "rights",
    "NetworkManager/dispatcher.d/x": "scripts", "profile.d/x.sh": "scripts", "xdg/autostart/x.desktop": "scripts",
    "tmpfiles.d/x.conf": "extensions", "credstore/x": "extensions", "extensions/x/y": "extensions",
    "alternatives/x": "programs", "something": "other", "new/folder/file": "other",
}


@pytest.mark.parametrize("name, kind", ADDED.items())
def test_an_added_file_counts_in_its_kind(system, name, kind):
    write(system.etc, {name: "x\n"})
    assert system.counts() == {kind: 1} and system.names() == [(kind, "added", f"/etc/{name}")]


@pytest.mark.parametrize("name, link, kind", [
    ("systemd/system/x.service", "/dev/null", "switches"), ("systemd/system/x.service", "/usr/lib/systemd/system/y.service", "switches"),
    ("systemd/system/multi-user.target.wants/x.service", "/usr/lib/systemd/system/x.service", "switches"),
    ("udev/rules.d/80-x.rules", "/dev/null", "devices"), ("new-folder", "/var/home/x", "other")])
def test_an_added_link_counts(system, name, link, kind):
    write(system.etc, {name: (link,)})
    assert system.counts() == {kind: 1}


@pytest.mark.parametrize("change, kind, how", [
    (lambda e: (e / "sudoers").write_text("root ALL=(ALL) AL!\n"), "rights", "changed"),               # the same length
    (lambda e: (e / "sudoers").write_text("# longer than it was before\n"), "rights", "changed"),
    (lambda e: (e / "sudoers").chmod(0o666), "rights", "changed"),
    (lambda e: (e / "sudoers").unlink(), "rights", "removed"),
    (lambda e: (e / "modprobe.d").chmod(0o777), "kernel", "changed"),                                    # a folder's own mode
    (lambda e: shutil.rmtree(e / "modprobe.d"), "kernel", "removed"),
    (lambda e: write(e, {"systemd/system/iscsi.service": ("/usr/lib/systemd/system/iscsi.service",)}), "switches", "changed"),
    (lambda e: write(e, {"systemd/system/iscsi.service": "[Service]\nExecStart=/x\n"}), "services", "changed"),    # a link became a file
    (lambda e: (e / "systemd/system/iscsi.service").unlink(), "switches", "removed"),
    (lambda e: write(e, {"systemd/system/a.service.d/10-own.conf": "[Slice]  \n"}), "dropins", "changed"),
])
def test_a_changed_or_removed_file_counts(system, change, kind, how):
    change(system.etc)
    assert system.counts() == {kind: 1} and [n[:2] for n in system.names()] == [(kind, how)], system.names()


def test_a_change_that_keeps_size_and_times_counts(system):
    f = system.etc / "sudoers"
    before = f.stat()
    f.write_text("evil ALL=(ALL) ALL\n")
    os.utime(f, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert f.stat().st_size == before.st_size and system.counts() == {"rights": 1}


@pytest.mark.parametrize("name", ["machine-id", "hostname", "hosts", "resolv.conf", "passwd-", "NetworkManager/system-connections/Home.nmconnection",
                                  "ssh/ssh_host_ed25519_key", "crypttab"])
def test_what_every_pc_changes_by_itself_does_not_count(system, name):
    write(system.etc, {name: "of this PC\n"})
    assert system.word() == HEALTHY_SETTINGS


def test_odd_names_are_counted_once_and_shown_safely(system):
    odd = ["@", "*", "a b", "line\nbreak", "$(touch x)", "]", "-rf", "\x1b[31mred", "ü"]
    write(system.etc, {n: "x" for n in odd})
    (system.etc / os.fsdecode(b"\xff\xfe")).write_text("x")
    write(system.base, {"gone]$(x)": "x", "@": "x", "both\nlines": "same"})
    write(system.etc, {"both\nlines": "same"})
    assert system.counts() == {"other": st.MANY}
    names = [n for _, _, n in system.names()]
    assert len(names) == 10 and "/etc/line?break" in names and "/etc/?[31mred" in names and "/etc/ü" in names, names
    assert [n for n in system.names() if n[1] == "removed"] == [("other", "removed", "/etc/gone]$(x)")]


@pytest.mark.parametrize("n, says", [(9, 9), (10, st.MANY), (40, st.MANY)])
def test_the_numbers_stop_at_nine(system, n, says):
    write(system.etc, {f"udev/rules.d/{i}.rules": "x" for i in range(n)})
    assert system.counts() == {"devices": says} and len(system.names()) == n


def test_two_accounts_with_roots_number_count(system):
    """/etc/passwd differs on every PC, so only this is read from it."""
    lines = ETC["passwd"] + "player:x:1000:1000::/home/player:/bin/bash\ngame:x:10:0::/:/sbin/nologin\n"
    (system.etc / "passwd").write_text(lines)
    assert system.word() == HEALTHY_SETTINGS
    for number in ("0", "00", "+0", " 0", ""):
        (system.etc / "passwd").write_text(lines + f"toor:x:{number}:0::/:/bin/sh\n")
        assert system.counts() == {"rights": 1}, number
    (system.etc / "passwd").write_text(lines + "toor:x:0:0::/:/bin/sh")                                  # a last line without its end
    assert system.counts() == {"rights": 1}


FSTAB = ("UUID=1 / btrfs subvol=root 0 0\n\n# a note\nUUID=2 /boot ext4 defaults 1 2\nUUID=3 /boot/efi vfat umask=0077 0 2\n"
         "UUID=1 /home btrfs subvol=home 0 0\nUUID=4 none swap defaults 0 0\nLABEL=games /var/mnt/games ext4 nofail 0 2\n"
         "/dev/sdb1 /run/media/x\\040y ntfs3 nofail 0 0\n//10.0.0.2/a /mnt/a cifs guest 0 0\n")


def test_the_drives_of_a_pc_do_not_count(system):
    write(system.etc, {"fstab": FSTAB})
    assert system.word() == HEALTHY_SETTINGS


@pytest.mark.parametrize("line", [
    "/x /usr/bin none bind 0 0", "/x /etc none bind 0 0", "overlay /usr overlay lowerdir=/usr:/x 0 0", "/x /usr/local none bind 0 0",
    "/x /var/lib/extensions none bind 0 0", "/x /mnt/../usr/bin none bind 0 0", "/x /mnt/.. none bind 0 0", "/x#y /mnt/a fuse./x/y defaults 0 0",
    "/x /mnt/a fuse.a;b defaults 0 0", "/x /root none bind 0 0", "/x /u\\163r none bind 0 0", "/x /mnt/\\056./usr none bind 0 0"])
def test_a_line_that_covers_a_part_of_the_system_counts(system, line):
    write(system.etc, {"fstab": FSTAB + line})                                              # the last line without its end
    assert system.counts() == {"mounts": 1}, system.names()


VAR = {
    "usrlocal/bin/bootctl": ("programs", "/usr/local/bin/bootctl"), "usrlocal/games/x": ("programs", "/usr/local/games/x"),
    "usrlocal/lib/systemd/system/x.service": ("services", "/usr/local/lib/systemd/system/x.service"),
    "usrlocal/lib/systemd/system/a.service.d/x.conf": ("dropins", "/usr/local/lib/systemd/system/a.service.d/x.conf"),
    "usrlocal/lib/udev/rules.d/x.rules": ("devices", "/usr/local/lib/udev/rules.d/x.rules"),
    "usrlocal/lib/modprobe.d/x.conf": ("kernel", "/usr/local/lib/modprobe.d/x.conf"),
    "usrlocal/share/dbus-1/system-services/x.service": ("rights", "/usr/local/share/dbus-1/system-services/x.service"),
    "usrlocal/lib/python3.15/site-packages/x.pth": ("programs", "/usr/local/lib/python3.15/site-packages/x.pth"),
    "usrlocal/lib/confexts/x": ("extensions", "/usr/local/lib/confexts/x"),
    "lib/extensions/x.raw": ("extensions", "/var/lib/extensions/x.raw"), "lib/confexts/x.raw": ("extensions", "/var/lib/confexts/x.raw"),
    "lib/systemd/linger/player": ("switches", "/var/lib/systemd/linger/player"),
    "lib/systemd/home/x.identity": ("rights", "/var/lib/systemd/home/x.identity"),
    "roothome/.config/systemd/user/x.service": ("services", "/root/.config/systemd/user/x.service"),
    "roothome/.local/lib/python3.15/site-packages/usercustomize.py": ("programs", "/root/.local/lib/python3.15/site-packages/usercustomize.py"),
    "roothome/.ssh/authorized_keys": ("rights", "/root/.ssh/authorized_keys"),
}


@pytest.mark.parametrize("name", VAR)
def test_the_places_of_var_that_a_start_reads_count(system, name):
    write(system.var, {name: "x"})
    kind, shown = VAR[name]
    assert system.counts() == {kind: 1} and system.names() == [(kind, "added", shown)]


@pytest.mark.parametrize("name", ["usrlocal/share/fonts/x.ttf", "lib/NetworkManager/x", "lib/systemd/random-seed", "lib/systemd/home/local.private",
                                  "roothome/.ssh/known_hosts", "log/x", "opt/x/y"])
def test_other_places_of_var_do_not_count(system, name):
    write(system.var, {name: "x"})
    assert system.word() == HEALTHY_SETTINGS


@pytest.mark.parametrize("name", ["lib", "usrlocal", "lib/extensions", "roothome/.local"])
def test_a_link_on_the_way_counts_and_is_not_followed(system, name):
    """In the initrd the link's target is another place than on the running system: reading it would see nothing."""
    shutil.rmtree(system.var / name, ignore_errors=True)
    (system.var / name).symlink_to("/var/home/x")
    assert system.counts() and all("(a link on the way)" in n for _, _, n in system.names())


def test_a_folder_that_is_a_file_system_of_its_own_is_read_too():
    """A btrfs subvolume inside /etc or /var has another device number: find must go into it."""
    code = "\n".join(line.split("#", 1)[0] for line in SCRIPT.read_text().splitlines())
    assert "-xdev" not in code and "-mount" not in code


# --- what cannot be read is said so ---------------------------------------------------------------------------------------
NOT_VAR = ("mounts", "other")


def test_a_var_that_is_not_found_is_not_read(system):
    shutil.rmtree(system.var)
    assert system.counts() == {k: st.UNREAD for k in KINDS if k not in NOT_VAR}
    write(system.etc, {"something": "x"})
    assert system.counts()["other"] == 1


@pytest.mark.parametrize("line", ["UUID=9 /var ext4 defaults 0 2", "LABEL=v /var btrfs subvol=var 0 0", "UUID=9 /var btrfs subvol=var 0 0",
                                  "UUID=../x /var btrfs subvol=var 0 0"])
def test_a_var_on_another_disk_is_not_read_and_not_taken_for_empty(system, line):
    write(system.etc, {"fstab": FSTAB + line + "\n"})
    assert system.counts() == {k: st.UNREAD for k in KINDS if k not in NOT_VAR}


def test_only_the_first_line_of_var_is_the_systems(system):
    write(system.etc, {"fstab": "UUID=9 /var ext4 defaults 0 2\nUUID=8 /var ext4 defaults 0 2\n"})
    assert system.counts()["mounts"] == 1


@pytest.mark.parametrize("which", ["was", "is"])
def test_a_file_whose_bytes_cannot_be_read_makes_its_kind_unread(system, which):
    """sha256sum says nothing about a file it cannot read, and the time limit ends it: both leave a file without a digest."""
    tools = system.tmp / "tools"
    tools.mkdir()
    real = shutil.which("sha256sum")
    where = "usr/etc" if which == "was" else "/etc"
    (tools / "sha256sum").write_text(f'#!/bin/bash\n[[ $PWD == *{"/usr/etc" if which == "was" else "/sysroot/etc"} ]] || exec {real} "$@"\n'
                                     f'a=(); for f in "$@"; do [ "$f" = ./sudoers ] || a+=("$f"); done; {real} "${{a[@]}}"; exit 1\n')
    (tools / "sha256sum").chmod(0o755)
    system.path = f"{tools}:{system.path}"
    assert system.counts() == {"rights": st.UNREAD}, where


def test_when_the_time_for_the_contents_is_over_the_kinds_say_so(system):
    counts = system.counts(change=("\nREAD_LIMIT=20 ", "\nREAD_LIMIT=0 "))
    assert counts == {k: st.UNREAD for k in ("dropins", "kernel", "rights", "scripts", "other")}       # each kind that has a file in ETC


def test_too_many_names_are_unreadable(system):
    write(system.etc, {f"x{i}": "" for i in range(60)})
    assert system.word(change=("\nMAX_ENTRIES=20000 ", "\nMAX_ENTRIES=50 ")) == st.UNREADABLE and not (system.out / "changed").exists()


@pytest.mark.parametrize("where", ["/usr", "/usr/etc", "/etc/systemd"])
def test_a_mount_over_what_is_compared_is_unreadable(system, where):
    m = system.root.parent / "mountinfo"
    m.write_text(m.read_text() + f"3 2 0:22 / {system.root}{where} rw - tmpfs none rw\n")
    assert system.word() == st.UNREADABLE


def test_an_etc_that_is_gone_is_unreadable(system):
    shutil.rmtree(system.base)
    assert system.word() == st.UNREADABLE


# === 2. The measurement in the initrd ====================================================================================
NO_OSTREE = "BOOT_IMAGE=/vmlinuz root=UUID=x"


def test_the_word_is_measured_between_the_posture_and_the_deployment(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path), keep_posture=True,
                    keep_settings=True)
    assert rc == 0 and calls[:2] == [HEALTHY_POSTURE, HEALTHY_SETTINGS] and calls[2].startswith("tgos-deployment:composefs-verity:") and len(calls) == 3


@pytest.mark.parametrize("line", ["exit 1", "true", "echo", "echo hello", "echo 'tgos-settings:v1;a=1 b'", "echo 'tgos-settings:v1;a=1'; exit 3",
                                  "printf 'tgos-settings:v1;a=1\\nx'", "kill -9 $$"])
def test_a_comparison_that_fails_never_stops_the_start(tmp_path, line):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, settings=line, keep_settings=True)
    assert rc == 0 and calls == [st.UNREADABLE, "tgos-deployment:unpinned:no-ostree"], calls


def test_a_comparison_that_hangs_is_ended(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, settings="sleep 100 & sleep 100", keep_settings=True,
                    change=("SETTINGS_LIMIT=60", "SETTINGS_LIMIT=1"))
    assert rc == 0 and calls == [st.UNREADABLE, "tgos-deployment:unpinned:no-ostree"], calls


def test_a_folder_of_changes_over_usr_is_not_the_measured_deployment(tmp_path):
    """KI-376: `ostree admin unlock --hotfix` leaves an overlay that ostree-prepare-root mounts over /usr, while /sysroot stays the
    composefs image: the word said the deployment was mounted with fs-verity."""
    root = fake_sysroot(tmp_path)
    m = root.parent / "mountinfo"
    m.write_text(m.read_text() + f"3 2 0:22 / {root}/usr rw,relatime - overlay overlay rw,lowerdir={root}/usr,upperdir=.usr-ovl-upper\n")
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=root)
    assert rc == 0 and calls == ["tgos-deployment:unpinned:usr-covered"], calls


def test_the_systems_own_mounts_wait_for_the_comparison():
    """/etc/fstab may ask the initrd to mount something over /usr or /etc (x-initrd.mount): systemd reads it in initrd-parse-etc."""
    unit = (PIN / "tgos-measure-deployment.service").read_text()
    before = " ".join(re.findall(r"^Before=(.*)$", unit, re.M)).split()
    assert {"initrd-parse-etc.service", "initrd-switch-root.target"} <= set(before)


# === 3. The verifier =====================================================================================================
def words(settings: str | None = HEALTHY_SETTINGS, posture: str | None = HEALTHY_POSTURE, deployment: str = DEPLOYMENT,
          rest: list = BOOT[2:]) -> list:
    return ["enter-initrd"] + [w for w in (posture, settings) if w is not None] + [deployment] + list(rest)


def changed(**kinds) -> str:
    return "tgos-settings:v1" + "".join(f";{k}={kinds.get(k, 0)}" for k in KINDS)


def judged(w: list) -> dp.DeploymentFinding:
    return dp.judge(pcr11_of(w), log_of(w), LISTED)


@pytest.mark.parametrize("word, kinds", [
    (HEALTHY_SETTINGS, {}), (changed(services=1, other="many"), {"services": 1, "other": "many"}), (changed(loader="?"), {"loader": "?"})])
def test_the_word_is_read_kind_by_kind(word, kinds):
    assert st.parse(word) == {**{k: 0 for k in KINDS}, **kinds} and dp.SETTINGS_PREFIX == st.PREFIX


@pytest.mark.parametrize("word", [
    changed(services=10), changed(services="-1"), changed(services=""), changed(services="MANY"), changed(services="٣"), HEALTHY_SETTINGS + ";x=0",
    HEALTHY_SETTINGS.replace(";kernel=0", ""), HEALTHY_SETTINGS.replace(":v1;", ":v2;"), HEALTHY_SETTINGS + "\n", " " + HEALTHY_SETTINGS,
    HEALTHY_SETTINGS.replace("services=0;dropins=0", "dropins=0;services=0"), st.UNREADABLE, "tgos-settings:"])
def test_a_word_not_written_by_this_initrd_version_is_not_read(word):
    assert st.parse(word) is None


@pytest.mark.parametrize("settings", [HEALTHY_SETTINGS, changed(services=2), st.UNREADABLE, "tgos-settings:v9;x"])
def test_the_deployment_and_the_posture_are_read_whatever_the_settings_word_says(settings):
    f = judged(words(settings))
    assert f.ok and f.sequence_ok and f.posture == HEALTHY_POSTURE and f.settings == settings


@pytest.mark.parametrize("w", [
    words(posture=None),                                                                    # without the posture word before it
    ["enter-initrd", HEALTHY_SETTINGS, HEALTHY_POSTURE, DEPLOYMENT, "leave-initrd"],
    ["enter-initrd", HEALTHY_POSTURE, DEPLOYMENT, HEALTHY_SETTINGS, "leave-initrd"],
    ["enter-initrd", HEALTHY_POSTURE, HEALTHY_SETTINGS, HEALTHY_SETTINGS, DEPLOYMENT, "leave-initrd"],
    ["enter-initrd", HEALTHY_POSTURE, HEALTHY_SETTINGS, "leave-initrd"],
    ["enter-initrd", HEALTHY_POSTURE, DEPLOYMENT, "leave-initrd", HEALTHY_SETTINGS]])
def test_the_settings_word_counts_in_its_one_place_only(w):
    f = judged(w)
    assert not f.ok and not f.sequence_ok and f.settings is None and f.posture is None, f.problems


def k14(**kw):
    c, v = appraise(**kw)
    return c["K-14"], c, v


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_control_an_unchanged_system_passes(mode):
    k, c, v = k14(words=words(), mode=mode)
    assert k.status == "pass" and c["K-11"].status == c["K-13"].status == "pass", k.detail
    assert k.evidence["kinds"] == {n: 0 for n in KINDS} and k.evidence["problems"] == [] and k.evidence["counted"] is False
    assert "Shown, not counted (D-335)" in k.detail


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_change_is_shown_with_its_kind_and_does_not_change_the_verdict(mode):
    k, c, v = k14(words=words(changed(services=1, dropins="many")), mode=mode)
    assert k.status == "warn" and "services added or changed: 1" in k.detail and "changes to the options of services: more than 9" in k.detail
    assert "device rules" not in k.detail and k.evidence["kinds"]["dropins"] == "many"
    assert v == k14(words=words(), mode=mode)[2]


@pytest.mark.parametrize("w, kw, why", [
    (words(st.UNREADABLE), {}, "could not compare"), (words("tgos-settings:v7;x=1"), {}, "not one this verifier reads"),
    (words(None), {}, "older than E-650"), (BOOT, {}, "older than E-650"), (words(changed(rights="?")), {}, "Not read: rules about logins and rights"),
    (words(), {"pins": False}, "pins_deployment"), (words(), {"pcr11": None}, "not TPM-bound"), (words(), {"log": None}, "no PCR 11 log"),
    (words() + ["again"], {}, "something was measured into PCR 11 after the initrd"),
    (words(deployment="tgos-deployment:unpinned:usr-covered"), {}, "which version that is, is not shown"),
    (words(deployment=DEPLOYMENT.replace("composefs-verity", "composefs")), {}, "without fs-verity"),
    (words(deployment=DEPLOYMENT.replace(DEPLOYMENT[-4:], "0000")), {}, "no published list names")])
def test_what_is_not_shown_is_unknown_and_never_a_pass(w, kw, why):
    k, _, _ = k14(words=w, **kw)
    assert k.status == "unknown" and why in k.detail, k.detail


def test_a_change_is_shown_even_where_the_version_is_not_known_or_a_kind_was_not_read():
    k, _, _ = k14(words=words(changed(loader=1, rights="?"), deployment="tgos-deployment:unpinned:usr-covered"))
    assert k.status == "warn" and "libraries or variables given to every program: 1" in k.detail and "Not read: rules about" in k.detail


def test_only_the_missing_lab_run_is_marked_for_the_dashboard():
    """D-258: the dashboard shows it as not proven yet, not as something wrong with the PC."""
    assert k14(words=words(), pins=False)[0].evidence["only_unproven"] is True
    assert k14(words=words(st.UNREADABLE), pins=False)[0].evidence["only_unproven"] is False
    k = k14(words=words(changed(services=1)), pins=False)[0]                                              # the numbers are there all the same
    assert k.status == "unknown" and k.evidence["kinds"]["services"] == 1 and "services added or changed: 1. Here nothing proves it" in k.detail


def test_a_pc_that_judges_itself_need_not_have_its_own_version_listed():
    unlisted = words(deployment=DEPLOYMENT.replace(DEPLOYMENT[-4:], "0000"))
    assert k14(words=unlisted, mode="local")[0].status == "pass" and k14(words=unlisted, mode="remote")[0].status == "unknown"


def test_it_does_not_apply_to_other_starts():
    from test_deployment_pin import UNMARKED, cs
    k, _, _ = k14(argv=cs.STOCK_ARGV + UNMARKED, words=words())
    assert k.status == "n/a" and k.evidence == {"applies": False, "counted": False}


# --- the names: on the PC only ---------------------------------------------------------------------------------------------
LIST = [("services", "added", "/etc/systemd/system/x.service"), ("dropins", "changed", "/etc/systemd/system/a.service.d/x.conf")]


def test_the_pc_shows_the_names_and_a_verifier_never_has_them():
    w = words(changed(services=1, dropins=1))
    k = k14(words=w, mode="local", changed_settings=LIST)[0]
    assert "/etc/systemd/system/x.service (added)" in k.detail and k.evidence["names"] == [list(x) for x in LIST]
    k = k14(words=w, mode="remote", changed_settings=LIST)[0]
    assert "/etc/" not in k.detail.split("(/etc, and what a start reads in /var)")[1] and k.evidence["names"] is None


def test_the_names_are_shown_only_where_they_fit_the_measured_numbers():
    k = k14(words=words(changed(services=2)), mode="local", changed_settings=LIST)[0]
    assert "does not fit the measured numbers" in k.detail and k.evidence["names"] is None and "x.service" not in k.detail
    many = [("services", "added", f"/etc/systemd/system/{i:03}.service") for i in range(600)]
    k = k14(words=words(changed(services="many")), mode="local", changed_settings=many)[0]
    assert "and 588 more" in k.detail and len(k.evidence["names"]) == 500
    assert "only root can read" in k14(words=words(changed(services=2)), mode="local", changed_settings=None)[0].detail


@pytest.mark.parametrize("blob", [b"services A", b"x A /y\0", b"services X /y\0", b"\0"])
def test_a_list_that_is_not_the_initrds_is_not_read(tmp_path, blob):
    (tmp_path / "changed").write_bytes(blob)
    assert st.names(tmp_path / "changed") in (None, []) and st.names(tmp_path / "none") is None


def test_the_agent_sends_no_name_and_no_list():
    """The evidence has PCR 11's words, so the numbers. Nothing in the agent reads the list."""
    for name in ("agent/agent.py", "evidence.py", "verifier/service.py"):
        text = (Path(st.__file__).parents[1] / name).read_text()
        assert "tgos-settings" not in text and "changed_settings" not in text and "policy.settings" not in text, name


def test_the_script_says_the_words_the_verifier_reads():
    text = SCRIPT.read_text()
    assert re.search(r'^KINDS="([a-z ]+)"$', text, re.M)[1].split() == list(st.KINDS) == list(KINDS)
    assert "/run/tgos-settings" in text and st.NAMES == Path("/run/tgos-settings/changed")
    assert set(re.findall(r"kind=([a-z]+)", text)) | {"mounts"} == set(KINDS)
    longest = "tgos-settings:v1" + "".join(f";{k}=many" for k in KINDS)
    assert len(longest) < 512                                                              # systemd_log.MAX_WORD


def test_control_the_words_of_this_file_are_the_ones_a_start_measures(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path), keep_posture=True,
                    keep_settings=True)
    f = judged(["enter-initrd", *calls, "leave-initrd", "sysinit", "ready"])
    assert f.sequence_ok and f.unlisted and f.settings == HEALTHY_SETTINGS and f.posture == HEALTHY_POSTURE and CFS
