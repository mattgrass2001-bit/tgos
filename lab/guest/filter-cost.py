#!/usr/bin/python3
"""Measure what net.core.bpf_jit_harden costs a program with a seccomp filter (D-270). Root starts it, in a lab VM: it changes that setting for the whole computer and puts it back at the end.

    filter-cost.py PROGRAM [ROUNDS]     PROGRAM is the built lab/guest/filter-cost.c

Every round starts PROGRAM anew for each pair of filter and setting, because the kernel translates a filter when it is loaded. The printed numbers are the medians of the rounds: nanoseconds for one system call, and microseconds for loading the filter.
"""
import ctypes
import errno
import os
import statistics
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

SETTING = Path("/proc/sys/net/core/bpf_jit_harden")
ALLOW, X86_64, IOCTL, FIONBIO = 0x7FFF0000, 0xC000003E, 16, 0x5421
EPERM = ("syslog", "uselib", "acct", "quotactl", "add_key", "keyctl", "request_key", "move_pages", "mbind", "get_mempolicy", "set_mempolicy", "migrate_pages", "unshare", "setns", "mount",
         "umount2", "pivot_root", "chroot", "perf_event_open", "ptrace")
ENOSYS = ("clone3", "open_tree", "move_mount", "fsopen", "fsconfig", "fsmount", "fspick", "mount_setattr")


class Compare(ctypes.Structure):
    _fields_ = [("arg", ctypes.c_uint), ("op", ctypes.c_int), ("a", ctypes.c_uint64), ("b", ctypes.c_uint64)]


def like_flatpak(path: str) -> None:
    """Rules like those that Flatpak gives its programs (common/flatpak-run.c), written from its lists and made with the same library: everything is allowed but these calls, and ioctl, clone, personality and socket by an argument."""
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    context = ctypes.c_void_p(lib.seccomp_init(ctypes.c_uint32(ALLOW)))
    lib.seccomp_arch_add(context, ctypes.c_uint32(0x40000003))              # 32-bit programs too, for games

    def rule(name: str, error: int, *compare: Compare) -> None:
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if (code := lib.seccomp_rule_add_array(context, ctypes.c_uint32(0x00050000 | error), number, len(compare), (Compare * len(compare))(*compare))) and code != -errno.EFAULT:
            raise OSError(-code, name)

    for name in EPERM:
        rule(name, errno.EPERM)
    for name in ENOSYS:
        rule(name, errno.ENOSYS)
    rule("clone", errno.EPERM, Compare(0, 7, 0x10000000, 0x10000000))                                      # 7: equal under a mask
    for request in (0x5412, 0x541C):                                                                       # TIOCSTI, TIOCLINUX
        rule("ioctl", errno.EPERM, Compare(1, 7, 0xFFFFFFFF, request))
    rule("personality", errno.EPERM, Compare(0, 1, 0, 0))                                                  # 1: not equal
    for family in range(11, 46):                                                                           # all but local, IPv4, IPv6, netlink
        if family != 16:
            rule("socket", errno.EAFNOSUPPORT, Compare(0, 4, family, 0))
    with open(path, "wb") as file:
        if lib.seccomp_export_bpf(context, file.fileno()):
            raise OSError("seccomp_export_bpf")


def long_chain(path: str, comparisons: int = 300) -> None:
    """The worst case: ioctl passes COMPARISONS comparisons of the call's number, and then its argument is looked at."""
    def step(code: int, k: int, yes: int = 0, no: int = 0) -> bytes:
        return struct.pack("=HBBI", code, yes, no, k)
    program = [step(0x20, 4), step(0x15, X86_64, 1, 0), step(0x06, 0x80000000), step(0x20, 0)]
    for number in range(comparisons):
        program += [step(0x15, 1000 + number, 0, 1), step(0x06, ALLOW)]
    program += [step(0x15, IOCTL, 1, 0), step(0x06, ALLOW), step(0x20, 24), step(0x15, FIONBIO, 0, 1), step(0x06, ALLOW), step(0x06, 0x00050000 | errno.EPERM)]
    Path(path).write_bytes(b"".join(program))


def main(program: str, rounds: int) -> None:
    before = SETTING.read_text()
    with tempfile.TemporaryDirectory() as folder:
        os.chmod(folder, 0o755)
        flatpak, chain = f"{folder}/flatpak", f"{folder}/chain"
        like_flatpak(flatpak)
        long_chain(chain)
        cases = [(title, file, user, value) for title, file in (("no filter", "-"), ("rules like Flatpak's", flatpak), ("300 comparisons", chain)) for user in (1000, 0) for value in (0, 1)]
        seen: dict = {case: [] for case in cases}
        try:
            for turn in range(rounds):
                for case in cases if turn % 2 else cases[::-1]:
                    SETTING.write_text(str(case[3]))
                    done = subprocess.run([program, case[1], "200000", "3"], capture_output=True, text=True, user=case[2], group=case[2], extra_groups=[], check=True)
                    seen[case].append([float(word) for word in done.stdout.split()])
        finally:
            SETTING.write_text(before)
    print(f"{rounds} rounds; medians in ns for one call: getppid (the kernel remembers the filter's answer), ioctl (the filter runs every time); then the time to load the filter, in microseconds")
    for (title, _, user, value), found in seen.items():
        steps, cached, looked, load = (statistics.median(column) for column in zip(*found))
        print(f"{title} | {steps:.0f} steps | user {user} | bpf_jit_harden {value} | {cached:.1f} | {looked:.1f} | {load:.0f}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 9)
