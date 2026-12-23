import ctypes, errno, fcntl, os, random, signal, struct, subprocess, sys, time
from pathlib import Path
libc = ctypes.CDLL(None, use_errno=True)
words = dict(w.split("=", 1) for w in open("/proc/cmdline").read().split() if "=" in w)
def say(*a): print("@@", f"{time.monotonic():.1f}", *a, flush=True)
def sh(c, t=600): 
    p = subprocess.run(["/bin/bash", "-c", c], capture_output=True, text=True, timeout=t); return (p.stdout + p.stderr).strip()
random.seed(int(words.get("seed", "1"))); end = time.monotonic() + int(words["stress"])
def mount():
    if libc.mount(b"/dev/vdb", b"/m", b"btrfs", 0x400, b"compress=zstd:1,ssd,discard=async"): say("mount", os.strerror(ctypes.get_errno()))
def readonly():
    try:
        with open("/m/test", "w") as f: f.write("x")
        return False
    except OSError as e: return e.errno == errno.EROFS
exec(open(f"/part-{words['part']}.py").read())
libc.sync()
