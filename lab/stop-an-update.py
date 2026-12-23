#!/usr/bin/python3 -I
"""Runs as root in the PC of the case an-update-is-stopped-while-it-is-loaded (lab/edge-cases.py). It stops an update at the worst moment of its loading (KI-285).

  stop-an-update.py tight          the disk was full once: every block group is given out, and the metadata gets no more room
  stop-an-update.py rounds N       N times: the update is loaded by uupd.service or by `bootc upgrade`, and stopped by `systemctl stop` or as Ctrl+C does it
  stop-an-update.py restart        the update is loaded, and the PC restarts in the middle of it
  stop-an-update.py walk           TGOS's own program is stopped in the middle of the big file
  stop-an-update.py listen | who   the kernel counts from now on who switches fs-verity on for files | what it counted

The worst moment is when the kernel switches fs-verity on for the update's big file (1 GB, the image "big"), which takes it a second or more. A program that is killed in there can make the
whole file system read-only: the kernel has to undo the half-done file, has to wait for room for that, and does not wait in a program that is being killed (KI-284, KI-285)."""
import json
import os
import re
import signal
import subprocess
import sys
import time

SWITCH, BIG = 0x40806685, 100 << 20                        # FS_IOC_ENABLE_VERITY; a file of this size is the big one
EVENT = "/sys/kernel/tracing/events/fsverity/fsverity_enable"
OURS, UPDATERS = "tgos-verity-migrate", ("bootc", "ostree", "rpm-ostree", "uupd", "skopeo")


def sh(command):
    p = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    return (p.stdout + p.stderr).strip()


def programs(names):
    """The processes that run a program of NAMES, or a script of that name."""
    found = []
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            words = open(f"/proc/{p}/cmdline").read().split("\0")[:3] + [os.readlink(f"/proc/{p}/exe")]
        except OSError:                                    # it is gone, or a thread of the kernel
            continue
        if any(os.path.basename(w) in names for w in words):
            found.append(p)
    return found


def big_files(p):
    """The big files of an ostree repository that P has open: {descriptor: size}."""
    found = {}
    try:
        for n in os.listdir(f"/proc/{p}/fd"):
            if "/repo/" in os.readlink(f"/proc/{p}/fd/{n}") and (size := os.stat(f"/proc/{p}/fd/{n}").st_size) >= BIG:
                found[int(n)] = size
    except OSError:
        pass
    return found


def in_the_switch(p):
    """Whether a thread of P has the kernel switch fs-verity on for a big file just now."""
    try:
        for t in os.listdir(f"/proc/{p}/task"):
            call = open(f"/proc/{p}/task/{t}/syscall").read().split()
            if call[0] == "16" and int(call[2], 16) == SWITCH and int(call[1], 16) in big_files(p):
                return True
    except (OSError, IndexError, ValueError):
        pass
    return False


def moment(names, goes_on, limit):
    """Until a program of NAMES has the kernel in the middle of the switch for a big file: "switch". Where nobody asks for the switch: "written", when the file has all of its 1 GB and a second
    has gone by, or it is closed again. "ended": the update was loaded, or failed, without either."""
    end, whole, seen, known, look = time.time() + limit, None, False, [], 0
    while time.time() < end:
        if time.time() > look:
            known, look = programs(names), time.time() + 0.3
            if not known and not goes_on():
                return "ended"
        sizes = {}
        for p in known:
            if in_the_switch(p):
                return "switch"
            sizes.update({(p, n): size for n, size in big_files(p).items()})
        if whole is None and max(sizes.values(), default=0) >= 1 << 30:
            whole = time.time()
        if seen and not sizes or whole and time.time() > whole + 1:
            return "written"
        seen = seen or bool(sizes)
        time.sleep(0.003)
    return "too late"


def read_only():
    try:
        with open("/var/lab-test", "w") as f:
            f.write("x")
            os.fsync(f.fileno())
    except OSError as exc:
        return exc.strerror
    return ""


def tight():
    """Every block group is given out and none is empty again, so the metadata gets no more room: as on a disk that was full once."""
    os.makedirs("/var/lab-fill", exist_ok=True)
    n = 0
    while not subprocess.run(["fallocate", "-l", "32M", f"/var/lab-fill/{n}"], capture_output=True).returncode:
        n += 1
    for k in range(n + 1):
        if k % 3 and os.path.exists(f"/var/lab-fill/{k}"):
            os.unlink(f"/var/lab-fill/{k}")
        if k % 30 == 0:
            os.sync()
    os.sync()
    print(n, "files of 32 MB filled the disk, and a third of them stays:", sh("btrfs filesystem usage -b /sysroot | grep -E 'unallocated|Free|Metadata,|Data,' | tr -s ' \t' ' ' | xargs"))


def writer():
    """Another program that makes and removes many small files, which is work for the metadata."""
    n = 0
    while True:
        folder = f"/var/lab-writers/{os.getpid()}-{n}"
        n += 1
        for do in (lambda f: open(f, "wb").write(os.urandom(1500)), os.unlink):
            try:
                os.makedirs(folder, exist_ok=True)
                for i in range(200):
                    do(f"{folder}/{i}")
            except OSError:
                time.sleep(0.05)
        try:
            os.rmdir(folder)
        except OSError:
            pass


def busy():
    pids = []
    for _ in range(3):
        pid = os.fork()
        if pid == 0:
            os.setsid()
            for n in range(3):
                os.dup2(os.open("/dev/null", os.O_RDWR), n)
            writer()
        pids.append(pid)
    return pids


def load(kind):
    if kind == "uupd.service":
        sh("systemctl reset-failed uupd.service; systemctl start --no-block uupd.service")
        return None, lambda: sh("systemctl show -P ActiveState uupd.service") in ("activating", "active", "deactivating")
    p = subprocess.Popen(["bootc", "upgrade"], stdout=open("/run/lab-bootc.txt", "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    return p, lambda: p.poll() is None


def rounds(many):
    said = {"switch": 0, "written": 0, "ended": 0, "too late": 0, "read-only": ""}
    others = busy()
    for n in range(many):
        kind = ("uupd.service", "bootc upgrade")[n % 2]
        began = time.time()
        p, goes_on = load(kind)
        when = moment(UPDATERS, goes_on, 240)
        took, began = time.time() - began, time.time()
        if p is None:
            sh("systemctl stop uupd.service")
        elif p.poll() is None:
            os.killpg(p.pid, signal.SIGINT)              # Ctrl+C
            try:
                p.wait(120)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
        said[when] += 1
        time.sleep(0.5)
        wrong = read_only()
        print(f"round {n + 1}, {kind}: after {took:.1f} s: {when}; the stop took {time.time() - began:.1f} s{'; THE FILE SYSTEM: ' + wrong if wrong else ''}", flush=True)
        if when == "ended":
            print(sh("journalctl -b -o cat --no-pager -u uupd.service | tail -4 | cut -c1-600" if p is None else "tail -c 600 /run/lab-bootc.txt"))
        if wrong:
            said["read-only"] = kind
            print(sh("journalctl -k -b -o short-monotonic --no-hostname --no-pager | grep -iE 'btrfs|verity' | tail -8; dmesg | grep -iE 'btrfs|verity' | tail -8"))
            break
    for pid in others:
        os.kill(pid, signal.SIGKILL)
    if not said["read-only"]:
        sh("rm -rf /var/lab-writers; sync")
    print(json.dumps(said))


def main(what, *words):
    if what == "tight":
        tight()
    elif what == "rounds":
        rounds(int(words[0]))
    elif what == "restart":                                  # the PC restarts while the update is loaded
        busy()
        _, goes_on = load("uupd.service")
        print(moment(UPDATERS, goes_on, 240), flush=True)
        sh("systemctl reboot")
    elif what == "walk":                                     # TGOS's own program is stopped in the middle of the big file
        when = moment((OURS,), lambda: True, 600)
        began = time.time()
        sh(f"systemctl stop {OURS}.service")
        print(json.dumps({"when": when, "took": round(time.time() - began, 1), "read-only": read_only()}))
    elif what == "listen":                                   # from now on the kernel counts who switches fs-verity on
        try:
            with open(EVENT + "/trigger", "w") as f:
                f.write("hist:keys=common_pid.execname")
            print("it counts")
        except OSError as exc:
            print("it does not count:", exc.strerror)
    elif what == "who":
        counts = {}
        for name, n in re.findall(r"common_pid: (.+?) *\[ *\d+\] *\} hitcount: *(\d+)", open(EVENT + "/hist").read()):
            counts[name] = counts.get(name, 0) + int(n)
        print(json.dumps(counts))


if __name__ == "__main__":
    main(*sys.argv[1:])
