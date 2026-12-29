"""K-14 (D-335, E-650): the local settings that TGOS's initrd compares on a Protected Gaming Mode start, the word it measures, and the
verifier's reading of it. The initrd's script runs here as it is, on a small system root of the test's own."""
from __future__ import annotations

import copy
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from test_deployment_pin import BOOT, LISTED, PIN as DEPLOYMENT, appraise, log_of, pcr11_of
from test_pin_initrd_scripts import (CFS, HEALTHY_POSTURE, HEALTHY_SETTINGS, KINDS, PIN, PROTECTED_LINE, TARGET, fake_sysroot,
                                     run)
from tgos.policy import deployment as dp
from tgos.policy import settings as st

SCRIPT = PIN / "tgos-read-settings.sh"
# A few files of the image's /etc: a program's settings, a unit's start link, a switched-off unit, a folder of drop-ins.
ETC = {"passwd": "root:x:0:0:root:/root:/bin/bash\n", "machine-id": "", "hostname": "", "sudoers": "root ALL=(ALL) ALL\n", "bashrc": "# bash\n",
       "systemd/system/multi-user.target.wants/a.service": ("/usr/lib/systemd/system/a.service",),
       "systemd/system/iscsi.service": ("/dev/null",), "systemd/system/a.service.d/10-own.conf": "[Service]\n",
       "modprobe.d/own.conf": "blacklist x\n", "pki/ca/list": "one\n", "modprobe.d/tuned.conf": "# made by TuneD\n#\n",
       "tuned/bootcmdline": "# bootcmdline\nTUNED_BOOT_CMDLINE=\nTUNED_BOOT_INITRD_ADD=\n", "tuned/active_profile": "",
       "tuned/profile_mode": "", "adjtime": "0.0 0 0.0\n0\n", "pki/ca-trust/extracted/java/cacerts": "a\n", "group": "root:x:0:\nwheel:x:10:\n"}
# The accounts of the version itself, which lie outside /etc.
ACCOUNTS = "polkitd:x:999:998:polkitd:/:/usr/sbin/nologin\nplasmalogin:x:966:966:Greeter:/var/lib/plasmalogin:/usr/sbin/nologin\n"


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
        write(self.root, {"usr/lib/passwd": ACCOUNTS, "usr/lib/group": "bin:x:1:\ninput:x:104:\nplasmalogin:x:966:\npolkitd:x:998:\n"})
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
        if os.geteuid() != 0:                          # the test's files are root's only where root runs the test
            assert text.count(":0:0(:|$) ]]") == 1
            text = text.replace(":0:0(:|$) ]]", ":[0-9]+:[0-9]+(:|$) ]]")
            text = text.replace("= d:555:0:0 ]", f"= d:555:{os.geteuid()}:{os.getegid()} ]")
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
    "dbus-1/system-services/x.service": "services", "xdg/systemd": "services", "systemd/system.control/x.service.d/50-x.conf": "dropins",
    "sysconfig/x": "dropins", "default/x": "dropins", "systemd/network/x.network": "dropins", "system-update": "switches",
    "systemd/zram-generator.conf": "scripts", "sysconfig/network-scripts/ifup-x": "scripts", "uupd/config.json": "scripts",
    "distrobox/distrobox.conf": "scripts", "lvm/lvm.conf": "scripts", "audit/rules.d/x.rules": "scripts", "tuned/profiles/x/script.sh": "scripts",
    "pki/tls/openssl.cnf": "loader", "pkcs11/modules/x.module": "loader", "krb5.conf.d/x": "loader", "vulkan/implicit_layer.d/x.json": "loader",
    "default/grub": "kernel", "ima/ima-policy": "kernel", "firmware/x.bin": "kernel", "systemd/hwdb/hwdb.bin": "devices",
    "udev/hwdb.bin": "devices", "containers/policy.json": "rights", "pki/containers/x.pub": "rights", "ostree/remotes.d/x.conf": "rights", "sysusers.d/x.conf": "rights",
    "systemd/portable/profile/x": "extensions", "repart.d/x.conf": "mounts", "firewalld/direct.xml": "other", "cups/ppd/x.ppd": "other",
    "pki/ca-trust/source/anchors/x.pem": "other", "X11/xorg.conf.d/10-x.conf": "scripts", "os-release": "other",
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
    (lambda e: shutil.rmtree(e / "systemd/system/a.service.d"), "dropins", "removed"),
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


PROPERTY = '# This is a drop-in unit file extension, created via "systemctl set-property"\n# or an equivalent operation. Do not edit.\n'
# What differs on a PC straight from the installer after its first starts, with what the login of one player adds (VIRTUAL, 0.1.10:
# evidence/settings-in-the-start-proof/, and the files of uresourced as evidence/fixes/restart-tests/rehearsal-2026-12-15 has them).
KEYBOARD = """# Written by systemd-localed(8), read by systemd-localed and Xorg. It's
Section "InputClass"
        Identifier "system-keyboard"
        MatchIsKeyboard "on"
        Option "XkbLayout" "de,us"
        Option "XkbModel" "pc105"
        Option "XkbVariant" "nodeadkeys,"
        Option "XkbOptions" "grp:alt_shift_toggle"
EndSection
"""
INSTALLED = {
    ".fedora-kinoite-plasmalogin-workaround": "", ".linuxbrew": "", ".pwd.lock": "", ".rpm-ostree-shadow-mode-fixed2.stamp": "",
    ".updated": "TIMESTAMP_NSEC=0\n", "NetworkManager/system-connections/enp0s2.nmconnection": "[connection]\n",
    "X11/xorg.conf.d/00-keyboard.conf": KEYBOARD, "audit/audit.rules": "-D\n", "bazzite/fedora_version": "45\n",
    "bazzite/image_name": "bazzite\n", "cardwire/cardwire.toml": "x = true\n", "crypttab": "", "firewalld/zones/FedoraWorkstation.xml": "<zone/>\n",
    "firewalld/zones/FedoraWorkstation.xml.old": "<zone/>\n", "fstab": "UUID=1 / btrfs subvol=root 0 0\n", "group-": "x\n", "gshadow-": "x\n",
    "hostname": "pc\n", "locale.conf": 'LANG="de_DE.UTF-8"\nLC_TIME=C.UTF-8\n', "localtime": ("../usr/share/zoneinfo/Europe/Berlin",),
    "motd.d/boot-status": ("/run/motd.d/boot-status",), "nvme/hostid": "x\n", "nvme/hostnqn": "x\n", "passwd-": "x\n", "shadow-": "x\n",
    "ssh/ssh_host_ed25519_key": "x\n", "ssh/ssh_host_ed25519_key.pub": "x\n", "subgid-": "", "subuid-": "", "sysconfig/anaconda": "[General]\n",
    "systemd/system/default.target": ("/usr/lib/systemd/system/graphical.target",), "vconsole.conf": '# fallback\n\nKEYMAP="de-nodeadkeys"\nFONT="eurlatgr"\n',
    "adjtime": "0.0 0 0.0\n0\nLOCAL\n", "group": "root:x:0:\nwheel:x:10:player\nplayer:x:1000:\ninput:x:104:player\n", "gshadow": "x\n", "shadow": "x\n", "subgid": "x\n", "subuid": "x\n",
    "machine-id": "0123456789abcdef0123456789abcdef\n", "modprobe.d/tuned.conf": "", "pki/ca-trust/extracted/java/cacerts": "b\n",
    "tuned/active_profile": "balanced-bazzite\n", "tuned/bootcmdline": "# bootcmdline\nTUNED_BOOT_CMDLINE=\"\"\nTUNED_BOOT_INITRD_ADD=\n",
    "tuned/ppd_base_profile": "balanced\n", "tuned/profile_mode": "manual\n",
    "passwd": ETC["passwd"] + "player:x:1000:1000::/home/player:/bin/bash\n",
    **{f"systemd/system.control/{unit}.d/50-{key}.conf": f"{PROPERTY}[{'Service' if '@' in unit else 'Slice'}]\n{key}={value}\n"
       for unit in ("user-1000.slice", "user-966.slice", "user@1000.service", "user@966.service", "user.slice")
       for key, value in (("CPUWeight", 500), ("IOWeight", 100), ("MemoryLow", 0), ("MemoryMin", 262144000))},
    # what the desktop writes when its player sets something up there
    "cups/printers.conf": "x\n", "cups/printers.conf.O": "x\n", "cups/subscriptions.conf": "x\n", "luks-keys/x": "x\n", "filesystems": "f2fs\n",
    "sysctl.d/50-kde-inotify-survey-max_user_watches.conf": "fs.inotify.max_user_watches = 524288\n", "hosts": "x\n", "resolv.conf": "x\n",
    "lvm/devices/system.devices": "x\n", "fonts/local.conf": "<fontconfig/>\n", "sysconfig/network": "# made by the installer\n",
    "foomatic/hashes.d/hashes.foomatic-opt-update": "",                                                      # the first start of the printer service (E-652)
    "crypto-policies/config": "DEFAULT\n", "selinux/targeted/active/commit_num": "19" + "\0" * 30,               # an update from 0.1.9 (E-652)
}


def test_a_pc_straight_from_the_installer_shows_zero(system):
    write(system.etc, INSTALLED)
    for d in ("cardwire", "colord", "credstore", "bazzite/fixups"):                           # new empty folders
        (system.etc / d).mkdir(parents=True, exist_ok=True)
    assert system.word() == HEALTHY_SETTINGS, system.names()


@pytest.mark.parametrize("name", INSTALLED)
def test_each_of_the_pcs_own_files_alone_shows_zero(system, name):
    write(system.etc, {name: INSTALLED[name]})
    assert system.word() == HEALTHY_SETTINGS, system.names()


CONTROL = "systemd/system.control/user-1000.slice.d/50-CPUWeight.conf"


@pytest.mark.parametrize("name, content, kind", [
    # the place may hold more than what the PC writes there, so a line more counts
    (CONTROL, "[Slice]\nCPUWeight=500\nMemoryLow=0\n", "dropins"), (CONTROL, "[Unit]\nWants=x.service\n", "dropins"),
    (CONTROL, "[Slice]\nCPUWeight=500 x\n", "dropins"), (CONTROL, "# a\rWants=x.service\n[Slice]\nCPUWeight=500\n", "dropins"),
    (CONTROL, "# a\0Wants=x.service\n[Slice]\nCPUWeight=500\n", "dropins"), (CONTROL, "#\n" * 3000, "dropins"),
    (CONTROL, ("/var/home/x",), "dropins"), (CONTROL.replace("user-1000.slice", "sshd.service"), "[Slice]\nCPUWeight=500\n", "dropins"),
    (CONTROL.replace("CPUWeight", "ExecStartPre"), "[Service]\nExecStartPre=/x\n", "dropins"),
    (CONTROL.replace("/system.control/", "/system/"), "[Slice]\nCPUWeight=500\n", "dropins"),
    ("systemd/system/default.target", ("/usr/lib/systemd/system/multi-user.target",), "switches"),
    ("systemd/system/default.target", ("/usr/local/lib/systemd/system/graphical.target",), "switches"),
    ("systemd/system/default.target", "[Unit]\nWants=x.service\n", "services"),
    ("modprobe.d/tuned.conf", "install x /x\n", "kernel"), ("modprobe.d/tuned.conf", "#\ninstall x /x", "kernel"),
    ("modprobe.d/tuned.conf", "# made by Tune\nx\n", "kernel"),                                         # (as long as the version's own)
    ("tuned/bootcmdline", "TUNED_BOOT_CMDLINE=\"$(/x)\"\n", "kernel"), ("sysconfig/network", "NETWORKING=$(/x)\n", "scripts"),
    ("sysctl.d/50-kde-inotify-survey-max_user_watches.conf", "fs.inotify.max_user_watches=1\nkernel.core_pattern=|/x\n", "kernel"),
    # shells of root's read the language and the console's keyboard as shell code (profile.d/lang.sh, unicode_start)
    ("locale.conf", "LANG=$(/x)\n", "other"), ("locale.conf", "LANG=C.UTF-8;/x\n", "other"), ("locale.conf", 'LANG="C.UTF-8" /x\n', "other"),
    ("locale.conf", "LANG=C\nPATH=/x\n", "other"), ("locale.conf", "LANG=`/x`\n", "other"), ("locale.conf", "/x\n", "other"),
    ("vconsole.conf", "KEYMAP=us\n/x\n", "other"), ("vconsole.conf", "FONT=$(/x)\n", "other"),
    ("X11/xorg.conf.d/00-keyboard.conf", 'Section "Files"\n        ModulePath "/x"\nEndSection\n', "scripts"),
    ("X11/xorg.conf.d/00-keyboard.conf", KEYBOARD.replace("EndSection", '        Driver "x"\nEndSection'), "scripts"),
    ("foomatic/hashes.d/hashes.foomatic-opt-update", "ab\n", "other"),                                       # the commands of a printer's driver
    # weaker encryption for every program, and other rules for SELinux
    ("crypto-policies/config", "LEGACY\n", "loader"), ("crypto-policies/config", "DEFAULT:SHA1\n", "loader"), ("crypto-policies/config", ("/var/home/x",), "loader"),
    ("selinux/targeted/active/commit_num", ("/var/home/x",), "rights"), ("selinux/targeted/active/booleans.local", "x=1\n", "rights"),
    ("selinux/targeted/policy/policy.35", "x\n", "rights"), ("selinux/targeted/active/policy.kern", "x\n", "rights"),
    # a certificate authority that every program trusts from then on
    ("pki/ca-trust/extracted/pem/tls-ca-bundle.pem", "x\n", "other"), ("pki/ca-trust/extracted/pem/directory-hash/x.pem", "x\n", "other"),
    ("pki/ca-trust/extracted/pem/directory-hash", ("/var/home/x",), "other"),
])
def test_more_than_the_pc_writes_there_counts(system, name, content, kind):
    write(system.etc, {name: content})
    assert system.counts() == {kind: 1}, system.names()


def test_what_an_update_from_an_older_version_leaves_shows_zero(system):
    """The older version's own service wrote the policy for encryption again without its comments, and ostree counts how often it built SELinux's policy."""
    write(system.base, {"crypto-policies/config": "# LEGACY: old\n# DEFAULT: today\nDEFAULT\n", "selinux/targeted/active/commit_num": "18" + "\0" * 30})
    write(system.etc, {name: INSTALLED[name] for name in ("crypto-policies/config", "selinux/targeted/active/commit_num")})
    assert system.word() == HEALTHY_SETTINGS, system.names()
    write(system.etc, {"crypto-policies/config": "# LEGACY: old\n# DEFAULT: today\nLEGACY_\n"})             # (as long as the version's own)
    assert system.counts() == {"loader": 1}, system.names()


def test_only_the_mode_that_the_lists_of_certificates_get_is_the_pcs_own(system):
    """update-ca-trust takes the right to write from its folder at the installation (seen in E-651)."""
    folder = "pki/ca-trust/extracted/pem/directory-hash"
    for d in (system.etc, system.base):
        (d / folder).mkdir(parents=True)
        (d / folder).chmod(0o755)
    (system.etc / folder).chmod(0o555)
    assert system.word() == HEALTHY_SETTINGS, system.names()
    (system.etc / folder).chmod(0o777)
    assert system.counts() == {"other": 1}


@pytest.mark.parametrize("name, kind", [("system-update", "switches"), ("initrd-release", "switches"), ("bootc-destructive-cleanup", "switches"), ("nologin", "other")])
def test_a_folder_counts_where_only_the_name_is_asked_for(system, name, kind):
    (system.etc / name).mkdir()
    assert system.counts() == {kind: 1} and system.names() == [(kind, "added", f"/etc/{name}")]


def test_a_file_of_the_pc_that_everybody_may_write_counts(system):
    write(system.etc, {CONTROL: INSTALLED[CONTROL]})
    (system.etc / CONTROL).chmod(0o666)
    assert system.counts() == {"dropins": 1}


@pytest.mark.skipif(os.geteuid() != 0, reason="gives a folder to another group")
@pytest.mark.parametrize("mode, owner, group, counts", [(0o755, 0, 7, {}), (0o755, 0, 1000, {"other": 1}), (0o755, 7, 7, {"other": 1}), (0o775, 0, 7, {"other": 1})])
def test_only_the_group_that_the_printer_service_gives_its_folder_is_the_pcs_own(system, mode, owner, group, counts):
    """cupsd gives /etc/cups to the group lp when it first runs (seen after a login at the screen, E-652)."""
    for d in (system.etc, system.base):
        (d / "cups").mkdir()
        (d / "cups").chmod(0o755)
    os.chown(system.etc / "cups", owner, group)
    (system.etc / "cups").chmod(mode)
    assert system.counts() == counts, system.names()


@pytest.mark.parametrize("content", [None, "uninitialized\n", ("/var/home/x",)])
def test_a_pc_made_to_start_as_for_the_first_time_counts(system, content):
    """systemd then applies its presets again (machine-id(5)). The version's own file is empty, which is not that."""
    (system.etc / "machine-id").unlink()
    if content is not None:
        write(system.etc, {"machine-id": content})
    assert system.counts() == {"switches": 1} and system.names() == [("switches", "changed", "/etc/machine-id")]


@pytest.mark.parametrize("lines, how", [
    ("plasmalogin:x:966:966:Greeter:/var/lib/plasmalogin:/usr/sbin/nologin\n", None),                       # as the version has it
    ("plasmalogin:x:966:966::/var/home/x:/usr/sbin/nologin\n", "changed"), ("polkitd:x:999:998::/:/bin/bash", "changed"),
    ("polkitd:x:0:0::/:/usr/sbin/nologin\n", "changed"), ("polkitd:x:1000:1000::/:/usr/sbin/nologin\n", "changed"),
    ("plasmalogin:x:1000:966:Greeter:/var/lib/plasmalogin:/usr/sbin/nologin\n", "changed"),
    ("plasmalogin:x:966:1000:Greeter:/var/lib/plasmalogin:/usr/sbin/nologin\n", "changed"),
    ("player:x:999:1000::/home/player:/bin/bash\n", "added"),                                                # polkitd's number under another name
    ("  polkitd:x:1000:1000::/:/usr/sbin/nologin\n", "added"), ("polkitd:x:1000\n", "changed")])            # the C library skips the blanks
def test_an_account_of_the_version_that_is_another_one_counts(system, lines, how):
    (system.etc / "passwd").write_text(ETC["passwd"] + lines)
    assert system.counts() == ({} if how is None else {"rights": 1})
    assert [n[1] for n in system.names()] == ([] if how is None else [how])


@pytest.mark.parametrize("line, counts", [
    ("wheel:x:10:player,friend", 0), ("input:x:104:player", 0), ("friends:x:1001:player", 0), ("wheel:x:10:root", 0), ("wheel:x:10:", 0), ("", 0),
    ("wheel:x:10:polkitd", 1), ("wheel:x:10:player,plasmalogin", 1), ("mine:x:1001:polkitd", 1), ("input:x:1000:", 1), ("wheel:x:1000:player", 1), ("bin:x::", 1),
    (" input:x:1000:player", 1), ("input:x:0104:", 1)])
def test_a_group_counts_only_for_the_accounts_and_groups_of_the_version(system, line, counts):
    """/etc/group is every PC's own; no account of the version is in a group there."""
    write(system.etc, {"group": f"root:x:0:\nplayer:x:1000:\n{line}\n"})
    assert system.counts() == ({"rights": 1} if counts else {}), system.names()
    assert all(n[0] == "rights" and n[2].startswith("/etc/group: ") for n in system.names())


def test_another_shell_or_home_for_root_counts(system):
    for line in ("root:x:0:0:root:/var/home/x:/bin/bash\n", "root:x:0:0:root:/root:/var/x\n", "root:x:5:0:root:/root:/bin/bash\n"):
        (system.etc / "passwd").write_text(line)
        assert system.counts() == {"rights": 1}, line


def test_a_list_of_accounts_that_cannot_be_read_says_so(system):
    (system.etc / "passwd").write_text(ETC["passwd"] + "a:x:5\0:0::/:/bin/sh\n")
    assert system.counts() == {"rights": st.UNREAD}
    (system.etc / "passwd").unlink()
    (system.etc / "passwd").symlink_to("/var/x")
    assert system.counts() == {"rights": st.UNREAD}


@pytest.mark.parametrize("name", ["usr/lib/passwd", "usr/lib/group", "etc/group"])
def test_a_list_that_is_gone_says_so_too(system, name):
    (system.root / name).unlink()
    assert system.counts() == {"rights": st.UNREAD}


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
         "/dev/sdb1 /run/media/x\\040y ntfs3 nofail 0 0\n//10.0.0.2/a /mnt/a cifs guest 0 0\n"
         "//10.0.0.2/b /mnt/b cifs _netdev,credentials=/x\\040y,x-systemd.automount,x-systemd.idle-timeout=60,x-systemd.requires=network-online.target 0 0\n"
         "LABEL=b /mnt/c auto noauto,user,x-gvfs-show,x-systemd.device-timeout=5s,x-systemd.mount-timeout=9 0 0\n")


def test_the_drives_of_a_pc_do_not_count(system):
    write(system.etc, {"fstab": FSTAB})
    assert system.word() == HEALTHY_SETTINGS


@pytest.mark.parametrize("line", [
    "/x /usr/bin none bind 0 0", "/x /etc none bind 0 0", "overlay /usr overlay lowerdir=/usr:/x 0 0", "/x /usr/local none bind 0 0",
    "/x /var/lib/extensions none bind 0 0", "/x /mnt/../usr/bin none bind 0 0", "/x /mnt/.. none bind 0 0", "/x#y /mnt/a fuse./x/y defaults 0 0",
    "/x /mnt/a fuse.a;b defaults 0 0", "/x#y /mnt/a fuse defaults 0 0", "/x /mnt/a fuse.sshfs defaults 0 0", "/x /root none bind 0 0", "/x /u\\163r none bind 0 0", "/x /mnt/\\056./usr none bind 0 0",
    # an option that starts a unit of the version, whatever is mounted (systemd.mount(5)), also written with a number or on the line of /
    "LABEL=x /mnt/x ext4 nofail,x-systemd.requires=x.service 0 0", "LABEL=x /mnt/x ext4 x-systemd.wants=x.service 0 0", "UUID=1 / btrfs subvol=root,x-systemd.requires=x.service 0 0",
    "UUID=4 none swap x-systemd.requires=x.service 0 0", "LABEL=x /mnt/x ext4 x-systemd\\056requires=x.service 0 0", 'LABEL=x /mnt/x ext4 a="b,x-systemd.requires=x.service" 0 0',
    "LABEL=x /mnt/x ext4 x-systemd.requires=network-online.target.x.service 0 0", "LABEL=x /mnt/x ext4 x-systemd.before=x.service 0 0", "LABEL=x /mnt/x ext4 x-initrd.x 0 0",
    # a type that is not a drive's: `mount` starts a program of that name, and some of them run what the line names
    "x#y /mnt/a fuse3 defaults 0 0", "/x /mnt/a fuse3.x defaults 0 0", "a:/b /mnt/a sshfs defaults 0 0", "/x.raw /mnt/a ddi defaults 0 0", "/x /mnt/a mstack defaults 0 0",
    "/x /mnt/a composefs defaults 0 0", "/x /mnt/a storage defaults 0 0", "/x /mnt/a ext4,fuse3 defaults 0 0", "/x /mnt/a"])
def test_a_line_that_covers_a_part_of_the_system_counts(system, line):
    write(system.etc, {"fstab": FSTAB + line})                                              # the last line without its end
    assert system.counts() == {"mounts": 1}, system.names()


@pytest.mark.parametrize("target", ["fstab.d", "/var/home/x", "/run/x"])
def test_a_list_of_drives_that_is_a_link_counts(system, target):
    """systemd reads what the link leads to; in the initrd that may be another file, or none."""
    write(system.etc, {"fstab.d": FSTAB} if target == "fstab.d" else {})
    (system.etc / "fstab").unlink(missing_ok=True)
    (system.etc / "fstab").symlink_to(target)
    assert system.counts()["mounts"] == st.UNREAD and ("mounts", "added", "/etc/fstab") in system.names()


@pytest.mark.parametrize("name, kind", [("crypttab", "mounts"), ("hosts", "other"), ("shadow", "other"), ("firewalld/zones/a.xml", "other"), ("cups/printers.conf", "other")])
def test_a_link_in_the_place_of_a_file_that_is_passed_over_counts(system, name, kind):
    (system.etc / name).parent.mkdir(parents=True, exist_ok=True)
    (system.etc / name).unlink(missing_ok=True)
    (system.etc / name).symlink_to("/var/home/x")
    assert system.counts() == {kind: 1}


@pytest.mark.parametrize("name", ["localtime", "resolv.conf", "mtab", "motd.d/boot-status"])
def test_the_links_that_every_pc_has_do_not_count(system, name):
    (system.etc / name).parent.mkdir(parents=True, exist_ok=True)
    (system.etc / name).unlink(missing_ok=True)
    (system.etc / name).symlink_to("../run/x")
    assert system.word() == HEALTHY_SETTINGS


@pytest.mark.parametrize("where, link", [
    ("/mnt/games", "mnt/games"), ("/var/mnt/games", "mnt/games"), ("/mnt/a/b", "mnt/a"), ("/home/a/b", "home/a"), ("/var/home/a", "home"), ("/media/x", "media/x"), ("/srv/x", "srv/x"),
    ("//mnt//games", "mnt/games"), ("/mnt/./games", "mnt/games"), ("/mnt/my\\040games", "mnt/my games"), ("/mnt/games/", "mnt/games")])
def test_a_drive_on_a_folder_that_is_a_link_counts(system, where, link):
    """systemd follows the link before it mounts (systemd-fstab-generator(8)), so the line may cover any folder."""
    write(system.etc, {"fstab": f"UUID=1 / btrfs subvol=root 0 0\nLABEL=x {where} ext4 defaults 0 2\n"})
    folder = system.var / link
    folder.mkdir(parents=True, exist_ok=True)
    assert system.counts() in ({}, {"mounts": 1})
    folder.rmdir()
    folder.symlink_to("/etc/systemd/system")
    assert system.counts() == {"mounts": 1} and system.names()[0][2].startswith("/etc/fstab: "), system.names()


VAR = {
    "usrlocal/bin/bootctl": ("programs", "/usr/local/bin/bootctl"), "usrlocal/games/x": ("programs", "/usr/local/games/x"),
    "usrlocal/lib/systemd/system/x.service": ("services", "/usr/local/lib/systemd/system/x.service"),
    "usrlocal/lib/systemd/system/a.service.d/x.conf": ("dropins", "/usr/local/lib/systemd/system/a.service.d/x.conf"),
    "usrlocal/lib/udev/rules.d/x.rules": ("devices", "/usr/local/lib/udev/rules.d/x.rules"),
    "usrlocal/lib/modprobe.d/x.conf": ("kernel", "/usr/local/lib/modprobe.d/x.conf"),
    "usrlocal/share/dbus-1/system-services/x.service": ("services", "/usr/local/share/dbus-1/system-services/x.service"),
    "usrlocal/lib/python3.15/site-packages/x.pth": ("programs", "/usr/local/lib/python3.15/site-packages/x.pth"),
    "usrlocal/lib/confexts/x": ("extensions", "/usr/local/lib/confexts/x"),
    "lib/extensions/x.raw": ("extensions", "/var/lib/extensions/x.raw"), "lib/confexts/x.raw": ("extensions", "/var/lib/confexts/x.raw"),
    "lib/systemd/linger/player": ("switches", "/var/lib/systemd/linger/player"),
    "lib/systemd/home/x.identity": ("rights", "/var/lib/systemd/home/x.identity"),
    "roothome/.config/systemd/user/x.service": ("services", "/root/.config/systemd/user/x.service"),
    "roothome/.local/lib/python3.15/site-packages/usercustomize.py": ("programs", "/root/.local/lib/python3.15/site-packages/usercustomize.py"),
    "roothome/.ssh/authorized_keys": ("rights", "/root/.ssh/authorized_keys"), "roothome/.distroboxrc": ("scripts", "/root/.distroboxrc"),
    "roothome/.config/distrobox/distrobox.conf": ("scripts", "/root/.config/distrobox/distrobox.conf"),
    "roothome/.config/containers/policy.json": ("rights", "/root/.config/containers/policy.json"),
    "lib/systemd/home/x.public": ("rights", "/var/lib/systemd/home/x.public"),
    "lib/sss/pubconf/krb5.include.d/x": ("loader", "/var/lib/sss/pubconf/krb5.include.d/x"),
    # the login screen's account
    "lib/plasmalogin/.config/systemd/user/x.service": ("services", "/var/lib/plasmalogin/.config/systemd/user/x.service"),
    "lib/plasmalogin/.config/environment.d/x.conf": ("loader", "/var/lib/plasmalogin/.config/environment.d/x.conf"),
    "lib/plasmalogin/.config/autostart/x.desktop": ("scripts", "/var/lib/plasmalogin/.config/autostart/x.desktop"),
    "lib/plasmalogin/.local/share/dbus-1/services/x.service": ("programs", "/var/lib/plasmalogin/.local/share/dbus-1/services/x.service"),
    "lib/plasmalogin/.local/share/kwin/effects/x/contents/code/main.js": ("programs", "/var/lib/plasmalogin/.local/share/kwin/effects/x/contents/code/main.js"),
}


@pytest.mark.parametrize("name", VAR)
def test_the_places_of_var_that_a_start_reads_count(system, name):
    write(system.var, {name: "x"})
    kind, shown = VAR[name]
    assert system.counts() == {kind: 1} and system.names() == [(kind, "added", shown)]


@pytest.mark.parametrize("name", ["usrlocal/share/fonts/x.ttf", "lib/NetworkManager/x", "lib/systemd/random-seed", "lib/systemd/home/local.private", "lib/systemd/home/local.public",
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


def test_an_option_of_vars_line_that_starts_a_unit_counts(system):
    write(system.etc, {"fstab": FSTAB + "UUID=9 /var btrfs subvol=var,x-systemd.requires=x.service 0 0\n"})
    assert system.counts()["mounts"] == 1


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


@pytest.mark.parametrize("where", ["etc", "var"])
def test_a_list_of_names_has_a_largest_size(system, where):
    """However many files root puts there, find ends early: the start does not wait for all of them, and /run does not fill up."""
    write(system.etc if where == "etc" else system.var / "usrlocal/lib", {f"{'x' * 200}{i}": "" for i in range(40)})
    word = system.word(change=("\nMAX_LIST=8192 ", "\nMAX_LIST=6 "))
    assert word == st.UNREADABLE if where == "etc" else st.parse(word) == {k: 0 if k in NOT_VAR else st.UNREAD for k in KINDS}
    assert system.err == "" and not list(system.out.glob("tree.*"))
    assert st.parse(system.word())["other" if where == "etc" else "programs"] == st.MANY


def test_too_many_names_are_unreadable(system):
    write(system.etc, {f"x{i}": "" for i in range(60)})
    assert system.word(change=("\nMAX_ENTRIES=20000 ", "\nMAX_ENTRIES=50 ")) == st.UNREADABLE and not (system.out / "changed").exists()


@pytest.mark.parametrize("where", ["/usr", "/usr/etc", "/etc/systemd"])
def test_a_mount_over_what_is_compared_is_unreadable(system, where):
    m = system.root.parent / "mountinfo"
    m.write_text(m.read_text() + f"3 2 0:22 / {system.root}{where} rw - tmpfs none rw\n")
    assert system.word() == st.UNREADABLE


def test_a_second_mount_on_etc_is_unreadable(system):
    """ostree's own mount of /etc is one; a configuration extension's would lie over it."""
    m = system.root.parent / "mountinfo"
    line = f"3 2 0:22 / {system.root}/etc rw - btrfs none rw\n"
    m.write_text(m.read_text().replace(f" {system.root}/etc ", " /x ") + line)
    assert system.word() == HEALTHY_SETTINGS
    m.write_text(m.read_text() + line)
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
    before = time.monotonic()
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, settings="sleep 100 & sleep 100", keep_settings=True,
                    change=("SETTINGS_LIMIT=60", "SETTINGS_LIMIT=1"))
    assert rc == 0 and calls == [st.UNREADABLE, "tgos-deployment:unpinned:no-ostree"], calls
    assert time.monotonic() - before < 50


def test_a_settings_word_that_cannot_be_measured_stops_the_start(tmp_path):
    """Else PCR 11 would lack a record that a verifier expects, and root could add its own (as for the other words, D-115)."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path),
                    change=('"$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$settings"', "false"))
    assert rc == 1 and calls == [], calls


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


def test_a_start_that_stopped_after_the_settings_word_says_so():
    assert judged(["enter-initrd", HEALTHY_POSTURE, HEALTHY_SETTINGS, "leave-initrd"]).problems == [
        "no TGOS deployment measurement follows the settings word"]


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


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_damaged_part_of_the_list_says_nothing_about_a_version_that_it_names(mode):
    """K-11 says that the list is damaged, because that part may hold a withdrawal. Which version runs is known all the same."""
    from test_deployment_pin import LISTED
    damaged = copy.copy(LISTED)
    damaged.skipped = ["deployments.json entry 3: no object"]
    k, c, _v = k14(words=words(), mode=mode, reference=damaged)
    assert c["K-11"].status == "unknown" and "cannot be read" in c["K-11"].detail and k.status == "pass", (c["K-11"].detail, k.detail)
    assert k14(words=words(changed(services=1)), mode=mode, reference=damaged)[0].status == "warn"
    unlisted = words(deployment=DEPLOYMENT.replace(DEPLOYMENT[-4:], "0000"))
    assert k14(words=unlisted, mode=mode, reference=damaged)[0].status == ("pass" if mode == "local" else "unknown")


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
