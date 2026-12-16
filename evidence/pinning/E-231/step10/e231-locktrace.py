#!/usr/bin/python3 -I
"""E-231 step 10: while tgos-verity-migrate's `ostree admin post-copy` runs, who waits and who holds which lock (as root in the
lab VM; read-only): the ostree, bootc, rpm-ostree, TuneD and greenboot processes with every thread's state, wchan and kernel stack,
every open file that carries a lock or is a lock file (/proc/PID/fdinfo), /proc/locks, lslocks, fuser and lsof on the sysroot
lock, and systemd's job queue."""
import os, re, subprocess, time

def rd(p):
    try:
        with open(p) as f:
            return f.read()
    except OSError as e:
        return f"({e.strerror})"

def run(cmd, t=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=t)
        return (r.stdout + r.stderr).rstrip()
    except Exception as e:
        return f"({e})"

up = rd("/proc/uptime").split()[0]
print(f"# {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} uptime {up}")
mono = run(["systemctl", "show", "-p", "ExecMainStartTimestampMonotonic", "--value", "tgos-verity-migrate.service"])
print(f"into the migration: {float(up) - int(mono) / 1e6:.1f} s" if mono.isdigit() and int(mono) else f"the migration's start: {mono!r}")
NAMES = re.compile(r"^(ostree|bootc|rpm-ostree|tuned|tuned-ppd|tgos-verity-mig|bazzite-hardwar|greenboot|tgos-failed-upd|\.tmp\S*)$")
procs = []
for d in os.listdir("/proc"):
    if not d.isdigit():
        continue
    comm = rd(f"/proc/{d}/comm").strip()
    args = rd(f"/proc/{d}/cmdline").replace("\0", " ").strip()
    first = os.path.basename(args.split(" ")[0]) if args else ""
    if NAMES.match(comm) or first in ("bootc", "ostree", "rpm-ostree"):
        procs.append((int(d), comm, args))
print("## the processes, each thread: state, wchan, kernel stack")
for pid, comm, args in sorted(procs):
    st = rd(f"/proc/{pid}/status")
    ppid = re.search(r"PPid:\s+(\d+)", st)
    pcomm = rd(f"/proc/{ppid.group(1)}/comm").strip() if ppid else "?"
    print(f"### {pid} {comm} (parent {ppid.group(1) if ppid else '?'} {pcomm}): {args[:220]}")
    try:
        tids = sorted(os.listdir(f"/proc/{pid}/task"), key=int)
    except OSError:
        print("   (gone)")
        continue
    for t in tids:
        tp = f"/proc/{pid}/task/{t}"
        ts = re.search(r"State:\s+(.*)", rd(f"{tp}/status"))
        print(f"-- task {t} {rd(tp + '/comm').strip()}: {ts.group(1) if ts else '?'}, wchan {rd(tp + '/wchan').strip()}")
        for line in rd(f"{tp}/stack").strip().splitlines()[:14]:
            print("     " + line)
print("## open files that carry a lock (fdinfo 'lock:') or are lock files")
for d in sorted((x for x in os.listdir("/proc") if x.isdigit()), key=int):
    try:
        fds = os.listdir(f"/proc/{d}/fd")
    except OSError:
        continue
    for fd in fds:
        try:
            target = os.readlink(f"/proc/{d}/fd/{fd}")
        except OSError:
            continue
        locks = [l for l in rd(f"/proc/{d}/fdinfo/{fd}").splitlines() if l.startswith("lock:")]
        if locks or re.search(r"(^|/)(\.lock|lock|[^/ ]+\.lock)$", target):
            print(f"{d} {rd(f'/proc/{d}/comm').strip()} fd {fd} -> {target}")
            for l in locks:
                print("     " + l)
locks = rd("/proc/locks").rstrip()
print("## the lock files and their lines in /proc/locks (matched by inode: on btrfs stat's device is the subvolume's, not the one")
print("## /proc/locks writes)")
for f in ("/sysroot/ostree/lock", "/sysroot/ostree/repo/.lock", "/run/ostree/lock", "/run/bootc.lock", "/run/rpm-ostree.lock"):
    try:
        ino = os.stat(f).st_ino
    except OSError as e:
        print(f"{f}: {e.strerror}")
        continue
    hits = [x for x in locks.splitlines() if any(re.fullmatch(rf"[0-9a-f]+:[0-9a-f]+:{ino}", w) for w in x.split())]
    print(f"{f}: inode {ino}; {len(hits)} line(s) in /proc/locks")
    for x in hits:
        print("     " + x)
print("## /proc/locks"); print(locks)
print("## lslocks"); print(run(["lslocks", "-u", "-o", "COMMAND,PID,TYPE,MODE,M,BLOCKER,PATH"]))
print("## fuser -v /sysroot/ostree/lock"); print(run(["fuser", "-v", "/sysroot/ostree/lock"]))
print("## lsof /sysroot/ostree/lock"); print(run(["lsof", "-n", "/sysroot/ostree/lock"]))
print("## systemctl list-jobs"); print(run(["systemctl", "list-jobs", "--no-pager"]))
