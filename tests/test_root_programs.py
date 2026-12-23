"""D-231: which programs of the image run with more rights than the person who starts them.

Bazzite 45.20261221 brought two new setuid-root programs, and no check of the build saw them. One hands any USB device to the program that
asks (KI-83). image/build/root-programs.py takes the bit from both and stops the build at any other one that is not in its list. It ran on
the unpacked bases of 0.1.9 and 0.1.10 too (E-500).
"""
from __future__ import annotations

import errno
import importlib.util
import os
import re
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/build/root-programs.py"
BUILD = ROOT / "image/build/build.sh"

spec = importlib.util.spec_from_file_location("root_programs", PROGRAM)
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


def program(root: Path, name: str, mode: int) -> Path:
    f = root / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("#!/bin/sh\n")
    f.chmod(mode)
    return f


GROUPS = {0: "root", 54: "lock", 22: "utmp", 81: "dbus", 993: "sssd"}
CAPS = {n: caps for n, (_, caps, _, _) in rp.READ.items() if caps}
# What the packages give to the programs that TGOS takes it from (rpm's own words, as in the list of what stays).
GIVEN = {**dict.fromkeys(rp.TAKEN, 0o4755), "usr/bin/chfn": 0o4711, "usr/libexec/dbus-1/dbus-daemon-launch-helper": 0o4750, "usr/bin/arping": 0o755, "usr/bin/clockdiff": 0o755,
         "usr/libexec/gstreamer-1.0/gst-ptp-helper": 0o755}
GIVEN_CAPS = {"usr/bin/arping": "p=2000 i=0", "usr/bin/clockdiff": "p=2000 i=0", "usr/libexec/gstreamer-1.0/gst-ptp-helper": "p=801400 i=0 e"}


@pytest.fixture
def image(tmp_path, monkeypatch):
    """The programs of the desktop base of 0.1.10 and of the NVIDIA edition, as their packages install them (rpm's own words, E-500). A test cannot give a file to another account or
    write capabilities without root, so the owner and the capabilities of each file stand in two tables; the programs that read the real ones have tests of their own below."""
    root = tmp_path / "image"
    for folder, kind, text in (("usr/lib", "passwd", "root:x:0:0::/root:/bin/bash\n"), ("etc", "passwd", "root:x:0:0::/root:/bin/bash\nplayer:x:1000:1000::/:/bin/bash\n"),
                               ("usr/lib", "group", "".join(f"{n}:x:{g}:\n" for g, n in GROUPS.items())), ("etc", "group", "root:x:0:\nplayer:x:1000:\n")):
        (root / folder).mkdir(parents=True, exist_ok=True)
        (root / folder / kind).write_text(text)
    owner, caps = {"usr/libexec/dbus-1/dbus-daemon-launch-helper": (0, 81)}, {**CAPS, **GIVEN_CAPS}
    for name, (right, _, _, _) in rp.READ.items():
        mode, who = right.split()
        program(root, name, int(mode, 8))
        owner[name] = (0, next(g for g, n in GROUPS.items() if n == who.split(":")[1]))
    for name in rp.TAKEN:
        program(root, name, GIVEN[name])
    program(root, "usr/bin/bash", 0o755)
    real = Path.lstat

    def lstat(self):
        st, (uid, gid) = real(self), owner.get(os.path.relpath(self, root), (0, 0))
        return os.stat_result([*st[:4], uid, gid, *st[6:]])

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(rp, "capabilities", lambda f: caps.get(os.path.relpath(f, root), ""))

    def removexattr(path, name, *, follow_symlinks=True):
        assert name == "security.capability" and not follow_symlinks
        del caps[os.path.relpath(path, root)]

    monkeypatch.setattr(os, "removexattr", removexattr)
    return SimpleNamespace(root=root, owner=owner, caps=caps)


@pytest.fixture
def run(image, monkeypatch, capsys):
    def go(*args: str):
        monkeypatch.setattr(sys, "argv", ["root-programs.py", "--root", str(image.root), *args])
        code = rp.main()
        out, err = capsys.readouterr()
        return SimpleNamespace(returncode=code, stdout=out, stderr=err)
    return go


def test_the_taken_programs_lose_their_rights_and_the_rest_stays(image, run):
    assert {n.rsplit("/", 1)[1] for n in rp.TAKEN} == {"spice-client-glib-usb-acl-helper", "ksu", "chage", "chfn", "gpasswd", "grub2-set-bootflag", "pam_timestamp_check", "vmware-user-suid-wrapper", "Xorg.wrap",
                                                       "dbus-daemon-launch-helper", "lxc-user-nic", "arping", "clockdiff", "gst-ptp-helper"}
    done = run()
    assert done.returncode == 0, done.stderr
    for name in rp.TAKEN:
        assert (image.root / name).stat().st_mode & 0o7777 == GIVEN[name] & 0o777 and name not in image.caps and f"/{name} no longer has more rights than the person who starts it" in done.stdout
    assert (image.root / "usr/bin/sudo").stat().st_mode & 0o4000 and (image.root / "usr/bin/lockdev").stat().st_mode & 0o2000 and image.caps == CAPS
    assert f"{len(rp.READ)} programs run with more rights than the person who starts them ({len(CAPS)} with file capabilities), and all of them were read" in done.stdout


def test_a_second_run_changes_nothing_and_says_so(image, run):
    run()
    done = run()
    assert done.returncode == 0 and "no longer has" not in done.stdout and "all of them were read" in done.stdout


def test_what_runs_as_root_for_everybody_is_a_short_list():
    """Every one of these is a way to root for any program if it has a flaw (D-268). A new name here needs a reason that a person gave."""
    anybody = {n.rsplit("/", 1)[1] for n, (right, _, _, _) in rp.READ.items() if int(right.split()[0], 8) & 0o4000 and int(right.split()[0], 8) & 0o001}
    assert anybody == {"fusermount", "fusermount3", "mount", "mount.nfs", "newgrp", "nvidia-modprobe", "passwd", "pkexec", "polkit-agent-helper-1", "su", "sudo", "umount", "unix_chkpwd"}


@pytest.mark.parametrize("mode", [0o6755, 0o2755])
def test_a_taken_program_loses_both_bits(image, run, mode):
    (image.root / "usr/bin/ksu").chmod(mode)
    assert run().returncode == 0 and (image.root / "usr/bin/ksu").stat().st_mode & 0o7777 == 0o755


def test_a_base_without_them_is_no_fault(image, run):
    for name in rp.TAKEN:
        (image.root / name).unlink()
    assert run().returncode == 0


@pytest.mark.parametrize("name, mode, said", [
    ("usr/libexec/new-helper", 0o4755, "4755 root:root, setuid"),
    ("usr/libexec/new-helper", 0o2755, "2755 root:root, setgid"),
    ("usr/libexec/new-helper", 0o4700, "4700 root:root, setuid"),    # only root may start it today: still to be read
    ("etc/new-helper", 0o4644, "4644 root:root, setuid"),            # not executable today
    ("opt/app/chrome-sandbox", 0o4755, "4755 root:root, setuid"),
    ("var/opt/app/chrome-sandbox", 0o4755, "setuid"),                # /opt and /usr/local are links to these two in the image
    ("var/usrlocal/bin/helper", 0o4755, "setuid"),
    ("usr/local/bin/helper", 0o4755, "setuid"),
    ("home/helper", 0o4755, "setuid"),
    ("usr/bin/lockdev", 0o4711, "4711 root:lock, setuid; the list says 2711 root:lock, setgid"),
    ("usr/bin/sudo", 0o6111, "6111 root:root, setuid, setgid; the list says 4111 root:root, setuid"),
    # who may start or change it is part of what was read
    ("usr/bin/sudo", 0o4777, "4777 root:root, setuid; the list says 4111 root:root"),
    ("usr/libexec/utempter/utempter", 0o2755, "2755 root:utmp, setgid; the list says 2711 root:utmp"),
    ("usr/libexec/sssd/krb5_child", 0o755, "0755 root:sssd, capabilities p=c4 i=0; the list says 0750 root:sssd"),
])
def test_any_other_one_stops_the_build(image, run, name, mode, said):
    program(image.root, name, mode)
    done = run()
    assert done.returncode == 1 and f"/{name} has " in done.stderr and said in done.stderr and "D-231" in done.stderr
    assert "all of them were read" not in done.stdout


@pytest.mark.parametrize("name, ids, said", [
    ("usr/bin/sudo", (1000, 0), "4111 player:root"), ("usr/bin/lockdev", (0, 6), "2711 root:6"), ("usr/bin/lockdev", (0, 993), "2711 root:sssd"),
    ("usr/bin/newuidmap", (0, 1000), "0755 root:player")])
def test_another_owner_or_group_stops_the_build(image, run, name, ids, said):
    image.owner[name] = ids
    done = run()
    assert done.returncode == 1 and f"/{name} has {said}" in done.stderr


@pytest.mark.parametrize("name", ["usr/bin/kwin_wayland", "usr/bin/sudo"])
def test_a_right_that_is_gone_stops_the_build(image, run, name):
    """Else a build in which no capability can be read would pass."""
    image.caps.pop(name, None)
    (image.root / name).chmod(0o755)
    done = run()
    assert done.returncode == 1 and f"/{name} no longer has" in done.stderr
    (image.root / name).unlink()                                        # a program that the base does not have is no fault (the NVIDIA edition has two more)
    assert run().returncode == 0


def test_a_folder_without_any_such_program_is_no_image(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["root-programs.py", "--root", str(tmp_path)])
    assert rp.main() == 1 and "this is no image" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["root-programs.py", "--root", str(tmp_path / "nothing")])
    assert rp.main() == 1 and "cannot tell" in capsys.readouterr().err


def test_links_and_folders_are_no_programs(image, run):
    (image.root / "usr/bin/again").symlink_to("sudo")
    (image.root / "usr/share/shared").mkdir(parents=True)
    (image.root / "usr/share/shared").chmod(0o2775)
    program(image.root, "proc/1/su", 0o4755)
    program(image.root, "var/tmp/su", 0o4755)
    assert run().returncode == 0


def test_a_link_in_place_of_a_taken_program_is_not_followed(image, run):
    helper = image.root / "usr/bin/ksu"
    helper.unlink()
    helper.symlink_to("sudo")
    assert run().returncode == 0 and (image.root / "usr/bin/sudo").stat().st_mode & 0o4000


@pytest.mark.parametrize("folder", ["tmp", "run", "var/tmp", "var/cache"])
def test_the_check_of_the_finished_image_changes_nothing_and_sees_the_hidden_folders(image, run, folder):
    done = run("--check")
    assert done.returncode == 1 and "/usr/bin/ksu has 4755 root:root, setuid: read it" in done.stderr
    assert (image.root / "usr/bin/ksu").stat().st_mode & 0o4000
    assert run().returncode == 0 and run("--check").returncode == 0
    program(image.root, f"{folder}/su", 0o4755)
    assert run().returncode == 0
    done = run("--check")
    assert done.returncode == 1 and f"/{folder}/su has 4755" in done.stderr


def test_the_list_says_what_the_packages_say():
    """rpm's FILEMODES, FILEUSERNAME, FILEGROUPNAME and FILECAPS of the desktop base 45.20261221 (E-500), so that a slip in the list is seen before a build. What stands here was read:
    a new name belongs into the record of the base too (docs/decisions.md, D-231)."""
    special = {"usr/bin/lockdev": "2711 root:lock", "usr/bin/sudo": "4111 root:root", "usr/libexec/utempter/utempter": "2711 root:utmp",
               **{f"usr/libexec/sssd/{n}": "0750 root:sssd" for n in ("krb5_child", "ldap_child", "sssd_pam")}}
    assert {n: v[0] for n, v in rp.READ.items() if v[0] not in ("4755 root:root", "0755 root:root")} == special
    plain = sorted(n.rsplit("/", 1)[1] for n, v in rp.READ.items() if v[0] == "4755 root:root")
    assert plain == ["fusermount", "fusermount3", "mount", "mount.nfs", "newgrp", "nvidia-modprobe", "passwd", "pkexec", "polkit-agent-helper-1", "su", "umount", "unix_chkpwd"]
    assert {n.rsplit("/", 1)[1]: c for n, c in CAPS.items()} == {
        "gamescope": "p=800000 i=800000 e", "kwin_wayland": "p=800000 i=0 e", "mtr-packet": "p=2000 i=0 e",
        "newgidmap": "p=40 i=0 e", "newuidmap": "p=80 i=0 e", "ksgrd_network_helper": "p=2000 i=0 e",
        "ksystemstats_intel_helper": "p=4000000000 i=0 e", "ksystemstats_xe_helper": "p=4000000000 i=0 e", "krb5_child": "p=c4 i=0", "ldap_child": "p=4 i=0", "sssd_pam": "p=4 i=0"}
    assert len(rp.READ) == len(special) + len(plain) + len(CAPS) - 3 and not set(rp.READ) & set(rp.TAKEN)


CAP_SYS_NICE, CAP_PERFMON, CAP_SYS_ADMIN = 23, 38, 21


def raw(permitted: int, inheritable: int = 0, effective: bool = True, revision: int = 2) -> bytes:
    """security.capability as the kernel stores it (struct vfs_cap_data, include/uapi/linux/capability.h)."""
    words = [revision << 24 | effective, permitted & 0xffffffff, inheritable & 0xffffffff, permitted >> 32, inheritable >> 32]
    return struct.pack(f"<{len(words) + (revision == 3)}I", *words, *([0] if revision == 3 else []))


def test_capabilities_are_read_as_the_kernel_stores_them(monkeypatch, tmp_path):
    stored = {}

    def getxattr(path, name, *, follow_symlinks=True):
        assert name == "security.capability" and not follow_symlinks
        if isinstance(found := stored.get(Path(path).name, errno.ENODATA), int):
            raise OSError(found, os.strerror(found))
        return found

    monkeypatch.setattr(os, "getxattr", getxattr)
    stored["kwin_wayland"] = raw(1 << CAP_SYS_NICE)
    stored["gamescope"] = raw(1 << CAP_SYS_NICE, 1 << CAP_SYS_NICE)
    stored["ksystemstats_intel_helper"] = raw(1 << CAP_PERFMON)
    stored["ldap_child"] = raw(1 << 2, effective=False)
    for name in ("usr/bin/kwin_wayland", "usr/bin/gamescope", "usr/libexec/ksystemstats_intel_helper", "usr/libexec/sssd/ldap_child"):
        program(tmp_path, name, 0o755)
        assert rp.READ[name][1] == rp.capabilities(tmp_path / name), name
    program(tmp_path, "usr/bin/new", 0o755)
    assert "usr/bin/new" not in rp.privileged(tmp_path)
    stored["new"] = raw(1 << CAP_SYS_ADMIN, revision=3)
    assert rp.privileged(tmp_path)["usr/bin/new"][1] == f"p={1 << CAP_SYS_ADMIN:x} i=0 e"
    stored["new"] = b"\x01"
    assert "does not know (01)" in rp.privileged(tmp_path)["usr/bin/new"][1]
    stored["ldap_child"] = raw(1 << 2)                                 # in force at once, which is not what the list says
    assert rp.privileged(tmp_path)["usr/libexec/sssd/ldap_child"][1] != rp.READ["usr/libexec/sssd/ldap_child"][1]


@pytest.mark.skipif(os.geteuid() != 0, reason="only root may give a file capabilities")
def test_the_capabilities_are_really_gone(tmp_path, monkeypatch, capsys):
    f = program(tmp_path, "usr/bin/arping", 0o755)
    program(tmp_path, "usr/bin/su", 0o4755)
    os.setxattr(f, "security.capability", raw(1 << 13, effective=False))
    monkeypatch.setattr(sys, "argv", ["root-programs.py", "--root", str(tmp_path)])
    assert rp.capabilities(f) == "p=2000 i=0" and rp.main() == 0 and rp.capabilities(f) == ""


@pytest.mark.parametrize("error", [errno.EOPNOTSUPP, errno.EACCES, errno.EIO])
def test_a_file_system_that_cannot_tell_stops_the_build(monkeypatch, tmp_path, capsys, error):
    program(tmp_path, "usr/bin/new", 0o755)
    program(tmp_path, "usr/bin/sudo", 0o4111)

    def getxattr(*args, **kwargs):
        raise OSError(error, os.strerror(error))

    monkeypatch.setattr(os, "getxattr", getxattr)
    monkeypatch.setattr(sys, "argv", ["root-programs.py", "--root", str(tmp_path)])
    assert rp.main() == 1 and "cannot tell" in capsys.readouterr().err


def test_owner_and_group_are_read_with_the_images_own_names(tmp_path):
    f = program(tmp_path, "usr/bin/x", 0o4755)
    (tmp_path / "etc").mkdir()
    uid, gid = f.stat().st_uid, f.stat().st_gid
    said = rp.privileged(tmp_path)["usr/bin/x"][0]
    assert said == f"4755 {'root' if uid == 0 else uid}:{'root' if gid == 0 else gid}"      # no name in the image: the number
    if uid == 0:
        os.chown(f, uid := 4711, gid := 4712)
        f.chmod(0o4755)
    (tmp_path / "etc/passwd").write_text(f"player:x:{uid}:{gid}::/:/bin/sh\n")
    (tmp_path / "usr/lib").mkdir()
    (tmp_path / "usr/lib/group").write_text(f"players:x:{gid}:\n")
    assert rp.privileged(tmp_path)["usr/bin/x"][0] == "4755 player:players"


def test_nothing_in_the_build_gives_such_a_right():
    """The check runs in the middle of the build, and once more in the finished image. No step of TGOS's own may need either."""
    folder = ROOT / "image"
    texts = {f: f.read_text() for f in [*folder.glob("build/*"), *folder.glob("Containerfile*"), *ROOT.glob("packaging/*/install.sh")] if f.is_file() and f != PROGRAM}
    assert BUILD in texts and len(texts) > 10
    for f, text in texts.items():
        assert not re.search(r"chmod\s+(?:-\S+\s+)*(?:[ugoa]*[+=][rwx]*s|0?[2-7][0-7]{3}\b)|install\b[^\n]*-m\s*0?[2-7][0-7]{3}\b|\bsetcap\b", text), f


def test_the_build_runs_it_after_everything_that_installs_a_program():
    build = BUILD.read_text()
    assert build.index("# --- 3. ") < build.index('bash "$inst" /') < build.index('\npython3 "$CTX/image/build/root-programs.py"\n') < build.index("# --- 7c. ")


def test_the_finished_image_is_looked_at_too():
    text = (ROOT / "lab/image-build.sh").read_text()
    line = next(x for x in text.splitlines() if "/root-programs.py --check" in x)
    assert line.startswith("podman run --rm ") and '"$REPO/image/build/root-programs.py:/root-programs.py:ro"' in line and '"$TAG" -I -B /root-programs.py --check >"$EVID/root-programs.txt"' in line
