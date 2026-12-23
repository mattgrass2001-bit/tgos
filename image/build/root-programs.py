#!/usr/bin/python3
"""Which programs of the image run with more rights than the person who starts them (D-231).

A setuid or setgid program, or one with file capabilities, runs as root (or with a part of root's rights) for every program on the PC. A new
base can bring one, and no other check of the build looks for it: Bazzite 45.20261221 brought two. This program

  * takes the setuid and setgid bits and the capabilities from the ones in TAKEN (D-231, D-268),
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

# path -> why it needs no such right here. Without it the program runs as the person who starts it; `sudo` in front gives root's rights, after the password.
TAKEN = {
    "usr/libexec/spice-gtk-x86_64/spice-client-glib-usb-acl-helper":
        "spice-glib, which krdc needs since 26.12. It gives the person who calls it read and write access to any USB device that it is told, "
        "after a polkit question whose answer is `yes` for the person at the screen: keyboards, disks and security keys too. That is what "
        "72-tgos-input-access.rules takes away (KI-83, D-075). Without the bit a remote desktop over SPICE cannot pass a USB device on",
    "usr/bin/ksu": "krb5-workstation, which only fedora-packager-kerberos needs: `su` with a Kerberos ticket. sudo, su and pkexec are there",
    # D-268: programs that were on the list because they had always been there, and that no program of the image needs with more rights.
    "usr/bin/chage": "shadow-utils: a person reads the age of the own password (`chage -l`). root, `sudo` and AccountsService change it as before",
    "usr/bin/chfn": "util-linux: a person changes the own full name in a terminal. The base's /etc/login.defs has no CHFN_RESTRICT, so it refuses that to everybody but root anyway",
    "usr/bin/gpasswd": "shadow-utils: a group's administrator, whom /etc/gshadow names, changes the group. No group has one; `sudo gpasswd` works as before",
    "usr/bin/grub2-set-bootflag": "grub2-tools-minimal: writes boot_success=1 into GRUB's environment for anybody, and GRUB does not count the start after it. A program that does so at each "
        "start keeps the version before from coming back when an update does not work. Only greenboot's check may say that (KI-117, D-113); its unit in the image is skipped, but any program could run this directly",
    "usr/bin/pam_timestamp_check": "pam: whether a password for one of Fedora's config-util programs is still remembered. The base has no program that uses /etc/pam.d/config-util",
    "usr/bin/vmware-user-suid-wrapper": "open-vm-tools-desktop: in a VMware guest it opens VMware's block device and /dev/uinput and hands both to a program of the person. TGOS is made for real PCs; "
        "its autostart entry runs it at every login",
    "usr/libexec/Xorg.wrap": "xorg-x11-server-Xorg, NVIDIA edition: starts an X server as root where the graphics driver cannot set the mode in the kernel, and as the person otherwise. "
        "The desktop and the game mode use Wayland, and NVIDIA's driver sets the mode in the kernel",
    "usr/libexec/dbus-1/dbus-daemon-launch-helper": "dbus-daemon: starts system services on demand for dbus-daemon, which does not run here (dbus.service is dbus-broker). Only the group dbus could start it",
    "usr/libexec/lxc/lxc-user-nic": "lxc-libs: network cards for containers without root, as /etc/lxc/lxc-usernet allows; the base has no such file. Waydroid starts its container as root and does not need it",
    "usr/bin/arping": "iputils, cap_net_raw: asks for a network card by address. `sudo arping` works as before",
    "usr/bin/clockdiff": "iputils, cap_net_raw: compares two computers' clocks. `sudo clockdiff` works as before",
    "usr/libexec/gstreamer-1.0/gst-ptp-helper": "gstreamer1, cap_net_admin, cap_net_bind_service and cap_sys_nice: the network clock PTP of sound studios. No program of the image asks for it",
}

SETUID, SETGID = 0o4000, 0o2000
PLAIN = "4755 root:root"
# path -> (mode, owner and group, capabilities as hex or "", package, why it is there). The first two are the packages' own (rpm's FILEMODES, FILEUSERNAME, FILEGROUPNAME and FILECAPS).
READ = {
    "usr/bin/fusermount": (PLAIN, "", "fuse", "a person mounts a FUSE file system (AppImages, rclone)"),
    "usr/bin/fusermount3": (PLAIN, "", "fuse3", "the same with FUSE 3 (Flatpak's document portal)"),
    "usr/bin/lockdev": ("2711 root:lock", "", "lockdev", "group lock: lock files of serial ports"),
    "usr/bin/mount": (PLAIN, "", "util-linux-core", "mounts that /etc/fstab allows to everybody"),
    "usr/bin/mount.nfs": (PLAIN, "", "nfs-common-utils", "the same for NFS: a network drive that /etc/fstab allows to everybody, which the file manager opens with a click"),
    "usr/bin/newgrp": (PLAIN, "", "shadow-utils", "a person changes to another own group; guides for Docker and others name it after `usermod -aG`"),
    "usr/bin/nvidia-modprobe": (PLAIN, "", "nvidia-modprobe", "NVIDIA edition: loads NVIDIA's modules and makes their device files"),
    "usr/bin/passwd": (PLAIN, "", "shadow-utils", "a person changes the own password"),
    "usr/bin/pkexec": (PLAIN, "", "polkit", "runs a program as root after polkit's question"),
    "usr/bin/su": (PLAIN, "", "util-linux", "another account with its password"),
    "usr/bin/sudo": ("4111 root:root", "", "sudo", "root for the group wheel with a password"),
    "usr/bin/umount": (PLAIN, "", "util-linux-core", "the other half of mount"),
    "usr/bin/unix_chkpwd": (PLAIN, "", "pam", "checks the own password, for the lock screen"),
    "usr/lib/polkit-1/polkit-agent-helper-1": (PLAIN, "", "polkit", "checks the password that polkit's window asks for"),
    "usr/libexec/utempter/utempter": ("2711 root:utmp", "", "libutempter", "group utmp: terminals write who is logged in"),
    # File capabilities, as the packages name them (rpm -qa --qf '[%{FILENAMES} %{FILECAPS}\n]').
    "usr/bin/gamescope": ("0755 root:root", "p=800000 i=800000 e", "terra-gamescope", "cap_sys_nice: a high priority on the graphics card and the processor"),
    "usr/bin/kwin_wayland": ("0755 root:root", "p=800000 i=0 e", "kwin", "cap_sys_nice, as gamescope"),
    "usr/bin/mtr-packet": ("0755 root:root", "p=2000 i=0 e", "mtr", "cap_net_raw: sends and reads probe packets"),
    "usr/bin/newgidmap": ("0755 root:root", "p=40 i=0 e", "shadow-utils", "cap_setgid: the groups of /etc/subgid for containers without root"),
    "usr/bin/newuidmap": ("0755 root:root", "p=80 i=0 e", "shadow-utils", "cap_setuid: the accounts of /etc/subuid for containers without root"),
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
                mode, caps = stat.S_IMODE(f.stat().st_mode), capabilities(f)
                f.chmod(mode & ~(SETUID | SETGID))
                if caps:
                    os.removexattr(f, "security.capability", follow_symlinks=False)
                if caps or mode & (SETUID | SETGID):
                    print(f"root-programs: /{name} no longer has more rights than the person who starts it")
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
