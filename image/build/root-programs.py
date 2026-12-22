#!/usr/bin/python3
"""Which programs of the image run with more rights than the person who starts them (D-231).

A setuid or setgid program, or one with file capabilities, runs as root (or with a part of root's rights) for every program on the PC. A new
base can bring one, and no other check of the build looks for it: Bazzite 45.20261221 brought two. This program

  * takes the setuid bit from the ones in TAKEN,
  * and stops the build at any other one that is not in READ, or whose mode, owner, group or capabilities are not what READ says, also when a
    right is gone. A person then reads what it does and who may start it, and changes one of the two lists.

READ says that somebody knows why the program is there. It does not say that its code was audited.

With --check it changes nothing and looks into the folders too that the build leaves out. lab/image-build.sh runs that in the finished image, and
lab/release_judge.py asks for its line: whatever a later step of the build, or a base in a hidden folder, brings is seen there.
"""
import argparse
import errno
import os
import stat
import struct
import sys
from pathlib import Path

# path -> why it needs no such right here. Without the bit it runs as the person who starts it.
TAKEN = {
    "usr/libexec/spice-gtk-x86_64/spice-client-glib-usb-acl-helper":
        "spice-glib, which krdc needs since 26.12. It gives the person who calls it read and write access to any USB device that it is told, "
        "after a polkit question whose answer is `yes` for the person at the screen: keyboards, disks and security keys too. That is what "
        "72-tgos-input-access.rules takes away (KI-83, D-075). Without the bit a remote desktop over SPICE cannot pass a USB device on",
    "usr/bin/ksu": "krb5-workstation, which only fedora-packager-kerberos needs: `su` with a Kerberos ticket. sudo, su and pkexec are there",
}

SETUID, SETGID = 0o4000, 0o2000
PLAIN = "4755 root:root"
# path -> (mode, owner and group, capabilities as hex or "", package, why it is there). The first two are the packages' own (rpm's FILEMODES, FILEUSERNAME, FILEGROUPNAME and FILECAPS).
READ = {
    "usr/bin/chage": (PLAIN, "", "shadow-utils", "a person reads the age of the own password"),
    "usr/bin/chfn": ("4711 root:root", "", "util-linux", "a person changes the own full name"),
    "usr/bin/fusermount": (PLAIN, "", "fuse", "a person mounts a FUSE file system (AppImages, rclone)"),
    "usr/bin/fusermount3": (PLAIN, "", "fuse3", "the same with FUSE 3 (Flatpak's document portal)"),
    "usr/bin/gpasswd": (PLAIN, "", "shadow-utils", "a group's administrator changes the group"),
    "usr/bin/grub2-set-bootflag": (PLAIN, "", "grub2-tools-minimal", "Fedora's boot_success and menu_show_once in GRUB's environment, and nothing else"),
    "usr/bin/lockdev": ("2711 root:lock", "", "lockdev", "group lock: lock files of serial ports"),
    "usr/bin/mount": (PLAIN, "", "util-linux-core", "mounts that /etc/fstab allows to everybody"),
    "usr/bin/mount.nfs": (PLAIN, "", "nfs-common-utils", "the same for NFS"),
    "usr/bin/newgrp": (PLAIN, "", "shadow-utils", "a person changes to another own group"),
    "usr/bin/nvidia-modprobe": (PLAIN, "", "nvidia-modprobe", "NVIDIA edition: loads NVIDIA's modules and makes their device files"),
    "usr/bin/pam_timestamp_check": (PLAIN, "", "pam", "whether a password that a person gave for one of Fedora's config-util programs is still remembered (/etc/pam.d/config-util); sudo and pkexec do not use it"),
    "usr/bin/passwd": (PLAIN, "", "shadow-utils", "a person changes the own password"),
    "usr/bin/pkexec": (PLAIN, "", "polkit", "runs a program as root after polkit's question"),
    "usr/bin/su": (PLAIN, "", "util-linux", "another account with its password"),
    "usr/bin/sudo": ("4111 root:root", "", "sudo", "root for the group wheel with a password"),
    "usr/bin/umount": (PLAIN, "", "util-linux-core", "the other half of mount"),
    "usr/bin/unix_chkpwd": (PLAIN, "", "pam", "checks the own password, for the lock screen"),
    "usr/bin/vmware-user-suid-wrapper": (PLAIN, "", "open-vm-tools-desktop", "in a VMware guest: opens VMware's block device and /dev/uinput and hands both to vmtoolsd, which runs as the person; anywhere else it stops"),
    "usr/lib/polkit-1/polkit-agent-helper-1": (PLAIN, "", "polkit", "checks the password that polkit's window asks for"),
    "usr/libexec/Xorg.wrap": (PLAIN, "", "xorg-x11-server-Xorg", "NVIDIA edition: starts an X server for the person at the screen; it gives root back where the card's driver sets the mode in the kernel"),
    "usr/libexec/dbus-1/dbus-daemon-launch-helper": ("4750 root:dbus", "", "dbus-daemon", "only the group dbus may start it: system services on demand for dbus-daemon, which does not run here (dbus.service is dbus-broker)"),
    "usr/libexec/lxc/lxc-user-nic": (PLAIN, "", "lxc-libs", "network cards for containers without root, as /etc/lxc/lxc-usernet allows; the base has no such file, so nobody gets one. Waydroid starts its container as root and does not need it"),
    "usr/libexec/utempter/utempter": ("2711 root:utmp", "", "libutempter", "group utmp: terminals write who is logged in"),
    # File capabilities, as the packages name them (rpm -qa --qf '[%{FILENAMES} %{FILECAPS}\n]').
    "usr/bin/arping": ("0755 root:root", "p=2000 i=0", "iputils", "cap_net_raw, to be taken by the program itself"),
    "usr/bin/clockdiff": ("0755 root:root", "p=2000 i=0", "iputils", "the same"),
    "usr/bin/gamescope": ("0755 root:root", "p=800000 i=800000 e", "terra-gamescope", "cap_sys_nice: a high priority on the graphics card and the processor"),
    "usr/bin/kwin_wayland": ("0755 root:root", "p=800000 i=0 e", "kwin", "cap_sys_nice, as gamescope"),
    "usr/bin/mtr-packet": ("0755 root:root", "p=2000 i=0 e", "mtr", "cap_net_raw: sends and reads probe packets"),
    "usr/bin/newgidmap": ("0755 root:root", "p=40 i=0 e", "shadow-utils", "cap_setgid: the groups of /etc/subgid for containers without root"),
    "usr/bin/newuidmap": ("0755 root:root", "p=80 i=0 e", "shadow-utils", "cap_setuid: the accounts of /etc/subuid for containers without root"),
    "usr/libexec/gstreamer-1.0/gst-ptp-helper": ("0755 root:root", "p=801400 i=0 e", "gstreamer1", "cap_net_bind_service, cap_net_admin, cap_sys_nice: the network clock PTP"),
    "usr/libexec/ksysguard/ksgrd_network_helper": ("0755 root:root", "p=2000 i=0 e", "libksysguard", "cap_net_raw: network use of each program in KDE's monitor"),
    "usr/libexec/ksystemstats_intel_helper": ("0755 root:root", "p=4000000000 i=0 e", "ksystemstats", "cap_perfmon: load of an Intel graphics card"),
    "usr/libexec/ksystemstats_xe_helper": ("0755 root:root", "p=4000000000 i=0 e", "ksystemstats", "the same for Intel's newer driver"),
    "usr/libexec/sssd/krb5_child": ("0750 root:sssd", "p=c4 i=0", "sssd-krb5-common", "logins of a company network; only root and the group sssd may start it"),
    "usr/libexec/sssd/ldap_child": ("0750 root:sssd", "p=4 i=0", "sssd-krb5-common", "the same"),
    "usr/libexec/sssd/sssd_pam": ("0750 root:sssd", "p=4 i=0", "sssd-common", "the same"),
}
# Folders that are not part of the image, or belong to the build. --check leaves out only the kernel's own.
KERNELS = {"proc", "sys", "dev"}
OUTSIDE = KERNELS | {"run", "tmp", "ctx", "sysroot", "var/tmp", "var/cache"}


def capabilities(f: Path) -> str:
    """The file's capabilities: permitted and inheritable sets as hex, "e" if they are in force at once; "" without any. Any other error than "it has none" is raised:
    a file system that cannot tell would let everything pass."""
    try:
        raw = os.getxattr(f, "security.capability", follow_symlinks=False)
    except OSError as exc:
        if exc.errno == errno.ENODATA:
            return ""
        raise
    if len(raw) not in (12, 20, 24):                        # struct vfs_cap_data, revisions 1 to 3 (include/uapi/linux/capability.h)
        return f"in a form that this program does not know ({raw.hex()})"
    words = struct.unpack(f"<{len(raw) // 4}I", raw)
    low, high = words[1:3], words[3:5] if len(words) >= 5 else (0, 0)
    return f"p={high[0] << 32 | low[0]:x} i={high[1] << 32 | low[1]:x}" + (" e" if words[0] & 1 else "")


def names(root: Path, kind: str) -> dict[int, str]:
    """{number: name} of the image's own accounts (kind passwd) or groups (kind group). Fedora's stand in /usr/lib, those of the packages in /etc."""
    out = {0: "root"}
    for folder in ("usr/lib", "etc"):
        f = root / folder / kind
        for line in f.read_text().splitlines() if f.is_file() else []:
            if len(part := line.split(":")) > 2 and part[2].isdigit():
                out.setdefault(int(part[2]), part[0])
    return out


def raise_it(exc: OSError):
    raise exc


def privileged(root: Path, outside: set[str] = OUTSIDE) -> dict[str, tuple[str, str]]:
    """{path: (mode, owner and group, capabilities)} of every file with a setuid or setgid bit, and of every program with capabilities."""
    found, users, groups = {}, names(root, "passwd"), names(root, "group")
    for folder, folders, files in os.walk(root, onerror=raise_it):
        here = os.path.relpath(folder, root)
        folders[:] = sorted(d for d in folders if os.path.normpath(os.path.join(here, d)) not in outside)
        for name in files:
            f = Path(folder, name)
            st = f.lstat()
            mode = stat.S_IMODE(st.st_mode)
            if stat.S_ISREG(st.st_mode) and (mode & (SETUID | SETGID) or mode & 0o111 and capabilities(f)):
                who = f"{users.get(st.st_uid, st.st_uid)}:{groups.get(st.st_gid, st.st_gid)}"
                found[os.path.normpath(os.path.join(here, name))] = (f"{mode:04o} {who}", capabilities(f))
    return found


def say(right: str, caps: str) -> str:
    mode = int(right.split()[0], 8)
    return ", ".join(w for w in (right, "setuid" if mode & SETUID else "", "setgid" if mode & SETGID else "", f"capabilities {caps}" if caps else "") if w)


def problems(root: Path, found: dict[str, tuple[str, str]]) -> list[str]:
    said = [f"/{name} has {say(*have)}" + (f"; the list says {say(*READ[name][:2])}" if name in READ else "") + ": read it, then change image/build/root-programs.py (D-231)"
            for name, have in found.items() if name not in READ or READ[name][:2] != have]
    said += [f"/{name} no longer has {say(*READ[name][:2])}: if that is meant, take it from the list in image/build/root-programs.py (D-231)"
             for name in READ if name not in found and (root / name).is_file() and not (root / name).is_symlink()]
    if not found:
        said.append(f"{root} holds no such program at all: this is no image")
    return said


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    ap.add_argument("--check", action="store_true", help="change nothing, and look into the folders too that the build leaves out")
    args = ap.parse_args()
    try:
        for name in () if args.check else TAKEN:
            f = args.root / name
            if f.is_file() and not f.is_symlink():
                f.chmod(stat.S_IMODE(f.stat().st_mode) & ~(SETUID | SETGID))
                print(f"root-programs: /{name} no longer runs as root")
        found = privileged(args.root, KERNELS if args.check else OUTSIDE)
        said = problems(args.root, found)
    except OSError as exc:
        said = [f"cannot tell: {exc}"]
    for p in said:
        print("root-programs:", p, file=sys.stderr)
    if not said:
        with_caps = sum(1 for _, caps in found.values() if caps)
        print(f"root-programs: {len(found)} programs run with more rights than the person who starts them ({with_caps} with file capabilities), and all of them were read")
    return 1 if said else 0


if __name__ == "__main__":
    raise SystemExit(main())
