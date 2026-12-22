#!/usr/bin/python3
"""Which programs of the image run with more rights than the person who starts them (D-231).

A setuid or setgid program, or one with file capabilities, runs as root (or with a part of root's rights) for every program on the PC. A new
base can bring one, and no other check of the build looks for it: Bazzite 45.20261221 brought two. This program

  * takes the setuid bit from the ones in TAKEN,
  * and stops the build at any other one that is not in READ, or that has other bits or capabilities than READ says. A person then reads what it
    does and who may start it, and adds it to one of the two lists.

READ says that somebody knows why the program is there. It does not say that its code was audited.
"""
import argparse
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
# path -> (bits, capabilities as hex or "", package, why it is there)
READ = {
    "usr/bin/chage": (SETUID, "", "shadow-utils", "a person reads the age of the own password"),
    "usr/bin/chfn": (SETUID, "", "util-linux", "a person changes the own full name"),
    "usr/bin/fusermount": (SETUID, "", "fuse", "a person mounts a FUSE file system (AppImages, rclone)"),
    "usr/bin/fusermount3": (SETUID, "", "fuse3", "the same with FUSE 3 (Flatpak's document portal)"),
    "usr/bin/gpasswd": (SETUID, "", "shadow-utils", "a group's administrator changes the group"),
    "usr/bin/grub2-set-bootflag": (SETUID, "", "grub2-tools-minimal", "Fedora's boot_success and menu_show_once in GRUB's environment, and nothing else"),
    "usr/bin/lockdev": (SETGID, "", "lockdev", "group lock: lock files of serial ports"),
    "usr/bin/mount": (SETUID, "", "util-linux-core", "mounts that /etc/fstab allows to everybody"),
    "usr/bin/mount.nfs": (SETUID, "", "nfs-common-utils", "the same for NFS"),
    "usr/bin/newgrp": (SETUID, "", "shadow-utils", "a person changes to another own group"),
    "usr/bin/nvidia-modprobe": (SETUID, "", "nvidia-modprobe", "NVIDIA edition: loads NVIDIA's modules and makes their device files"),
    "usr/bin/pam_timestamp_check": (SETUID, "", "pam", "whether sudo or pkexec still remembers a password"),
    "usr/bin/passwd": (SETUID, "", "shadow-utils", "a person changes the own password"),
    "usr/bin/pkexec": (SETUID, "", "polkit", "runs a program as root after polkit's question"),
    "usr/bin/su": (SETUID, "", "util-linux", "another account with its password"),
    "usr/bin/sudo": (SETUID, "", "sudo", "root for the group wheel with a password"),
    "usr/bin/umount": (SETUID, "", "util-linux-core", "the other half of mount"),
    "usr/bin/unix_chkpwd": (SETUID, "", "pam", "checks the own password, for the lock screen"),
    "usr/bin/vmware-user-suid-wrapper": (SETUID, "", "open-vm-tools-desktop", "in a VMware guest: opens the file system and the clipboard of the host"),
    "usr/lib/polkit-1/polkit-agent-helper-1": (SETUID, "", "polkit", "checks the password that polkit's window asks for"),
    "usr/libexec/Xorg.wrap": (SETUID, "", "xorg-x11-server-Xorg", "NVIDIA edition: starts an X server for the person at the screen; it gives root back where the card's driver sets the mode in the kernel"),
    "usr/libexec/dbus-1/dbus-daemon-launch-helper": (SETUID, "", "dbus-daemon", "only the group dbus may start it: system services on demand"),
    "usr/libexec/lxc/lxc-user-nic": (SETUID, "", "lxc-libs", "network cards for containers without root (Waydroid), as /etc/lxc/lxc-usernet allows"),
    "usr/libexec/utempter/utempter": (SETGID, "", "libutempter", "group utmp: terminals write who is logged in"),
    # File capabilities, as the packages name them (rpm -qa --qf '[%{FILENAMES} %{FILECAPS}\n]').
    "usr/bin/arping": (0, "p=2000 i=0", "iputils", "cap_net_raw, to be taken by the program itself"),
    "usr/bin/clockdiff": (0, "p=2000 i=0", "iputils", "the same"),
    "usr/bin/gamescope": (0, "p=800000 i=800000 e", "terra-gamescope", "cap_sys_nice: a high priority on the graphics card and the processor"),
    "usr/bin/kwin_wayland": (0, "p=800000 i=0 e", "kwin", "cap_sys_nice, as gamescope"),
    "usr/bin/mtr-packet": (0, "p=2000 i=0 e", "mtr", "cap_net_raw: sends and reads probe packets"),
    "usr/bin/newgidmap": (0, "p=40 i=0 e", "shadow-utils", "cap_setgid: the groups of /etc/subgid for containers without root"),
    "usr/bin/newuidmap": (0, "p=80 i=0 e", "shadow-utils", "cap_setuid: the accounts of /etc/subuid for containers without root"),
    "usr/libexec/gstreamer-1.0/gst-ptp-helper": (0, "p=801400 i=0 e", "gstreamer1", "cap_net_bind_service, cap_net_admin, cap_sys_nice: the network clock PTP"),
    "usr/libexec/ksysguard/ksgrd_network_helper": (0, "p=2000 i=0 e", "libksysguard", "cap_net_raw: network use of each program in KDE's monitor"),
    "usr/libexec/ksystemstats_intel_helper": (0, "p=4000000000 i=0 e", "ksystemstats", "cap_perfmon: load of an Intel graphics card"),
    "usr/libexec/ksystemstats_xe_helper": (0, "p=4000000000 i=0 e", "ksystemstats", "the same for Intel's newer driver"),
    "usr/libexec/sssd/krb5_child": (0, "p=c4 i=0", "sssd-krb5-common", "logins of a company network; only root and the group sssd may start it"),
    "usr/libexec/sssd/ldap_child": (0, "p=4 i=0", "sssd-krb5-common", "the same"),
    "usr/libexec/sssd/sssd_pam": (0, "p=4 i=0", "sssd-common", "the same"),
}
# Folders that are not part of the image, or belong to the build.
OUTSIDE = {"proc", "sys", "dev", "run", "tmp", "ctx", "sysroot", "var/tmp", "var/cache"}


def capabilities(f: Path) -> str:
    """The file's capabilities: permitted and inheritable sets as hex, "e" if they are in force at once; "" without any."""
    try:
        raw = os.getxattr(f, "security.capability", follow_symlinks=False)
    except OSError:
        return ""
    if len(raw) not in (12, 20, 24):                        # struct vfs_cap_data, revisions 1 to 3 (include/uapi/linux/capability.h)
        return f"in a form that this program does not know ({raw.hex()})"
    words = struct.unpack(f"<{len(raw) // 4}I", raw)
    low, high = words[1:3], words[3:5] if len(words) >= 5 else (0, 0)
    return f"p={high[0] << 32 | low[0]:x} i={high[1] << 32 | low[1]:x}" + (" e" if words[0] & 1 else "")


def privileged(root: Path) -> dict[str, tuple[int, str]]:
    found = {}
    for folder, folders, files in os.walk(root):
        here = os.path.relpath(folder, root)
        folders[:] = sorted(d for d in folders if os.path.normpath(os.path.join(here, d)) not in OUTSIDE)
        for name in files:
            f = Path(folder, name)
            st = f.lstat()
            if stat.S_ISREG(st.st_mode) and ((bits := st.st_mode & (SETUID | SETGID)) or (st.st_mode & 0o111 and capabilities(f))):
                found[os.path.normpath(os.path.join(here, name))] = (bits, capabilities(f))
    return found


def say(bits: int, caps: str) -> str:
    return " and ".join(w for w in ("setuid" if bits & SETUID else "", "setgid" if bits & SETGID else "", f"capabilities {caps}" if caps else "") if w) or "no such right"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    for name in TAKEN:
        f = root / name
        if f.is_file() and not f.is_symlink():
            f.chmod(stat.S_IMODE(f.stat().st_mode) & 0o1777)
            print(f"root-programs: /{name} no longer runs as root")
    found = privileged(root)
    problems = [f"/{name} has {say(*have)}" + (f"; the list says {say(*READ[name][:2])}" if name in READ else "") + ": read it, then add it to image/build/root-programs.py (D-231)"
                for name, have in found.items() if name not in READ or READ[name][:2] != have]
    for p in problems:
        print("root-programs:", p, file=sys.stderr)
    if not problems:
        with_caps = sum(1 for _, caps in found.values() if caps)
        print(f"root-programs: {len(found)} programs run with more rights than the person who starts them ({with_caps} with file capabilities), and all of them were read")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
