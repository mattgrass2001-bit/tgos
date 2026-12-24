#!/usr/bin/python3 -I
"""The only program of a small VM: the reproducer on a fresh btrfs, again and again from an empty one, a minute at most each time, for the time that the command line gives."""
import ctypes, os, subprocess, sys, time
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp")):
    os.makedirs(where, exist_ok=True); libc.mount(b"none", where.encode(), kind.encode(), 0, None)
words = dict(w.split("=", 1) for w in open("/proc/cmdline").read().split() if "=" in w)
os.makedirs("/m")
print("kernel", os.uname().release, os.uname().version, flush=True)
end, times, rounds = time.monotonic() + int(words["stress"]), 0, 0
while (left := int(end - time.monotonic())) > 0:
    if libc.mount(b"/dev/vda", b"/m", b"btrfs", 0, None): print("mount", os.strerror(ctypes.get_errno()), flush=True)
    for d, ds, fs in os.walk("/m", topdown=False):
        for f in fs: os.unlink(f"{d}/{f}")
        if d != "/m": os.rmdir(d)
    libc.sync()
    times += subprocess.run(["/usr/bin/python3", "-I", "/tgos-kernel-guards", "/m", str(min(left, 60))]).returncode; rounds += 1
    libc.umount(b"/m")
print("THE END: read-only in", times, "of", rounds, "rounds of at most 60 s each, in", f"{time.monotonic():.0f} s", flush=True)
libc.sync(); libc.reboot(0x4321FEDC)
