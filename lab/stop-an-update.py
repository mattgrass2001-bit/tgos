#!/usr/bin/python3 -I
"""Runs as root in the PC of the case an-update-is-stopped-while-it-is-loaded (lab/edge-cases.py). It stops an update at the worst moment of its loading (KI-285).

  stop-an-update.py tight          the disk was full once, so the metadata gets no more room, and small files take most of what is left there
  stop-an-update.py rounds N KIND  N times: the update is loaded by KIND, and stopped: uupd (`systemctl stop uupd`), bootc (`bootc upgrade` and Ctrl+C), rpm-ostree (`systemctl stop rpm-ostreed`)
  stop-an-update.py restart N KIND the update is loaded by KIND, "kept-N" is written into a file, and the PC restarts in the middle of the loading
  stop-an-update.py walk           TGOS's own program is stopped in the middle of the big file
  stop-an-update.py listen | who   the kernel counts from now on who switches fs-verity on for files | what it counted

The worst moment is when the kernel switches fs-verity on for the update's big file (1 GB, the image "big"), which takes it a second or more. A program that is killed in there can make the
whole file system read-only: the kernel has to undo the half-done file, has to wait for room for that, and does not wait in a program that is being killed (KI-284, KI-285).

When that is, the kernel says itself, by its events fsverity_enable and fsverity_tree_done. Two things that look simpler do not work. ostree gives a file its full length before it writes the
first byte, so the length says nothing. And /proc/PID/syscall says only "running" while a thread is on the processor, as it is while the kernel works through a file that is in memory."""
import json
import os
import random
import re
import signal
import subprocess
import sys
import time

BIG, WHOLE, LAST = 100 << 20, 1 << 30, 32 << 20            # a file of this size is a big one; the update's has 1 GB; so much of it may be written between two looks
TRACING, REPO, JUST_BEFORE, LAYERS = "/sys/kernel/tracing", "/sysroot/ostree/repo", "/var/lab-just-before", "/var/lab-layers"
FILL, LEFT = "/var/lab-fill", 64 << 20                   # the disk is filled there; so much room for metadata stays: the update itself needs some
SAID = "/run/lab-updater.txt"
COUNT = TRACING + "/events/fsverity/fsverity_enable"
OURS, UPDATERS = "tgos-verity-migrate", ("bootc", "ostree", "rpm-ostree", "uupd", "skopeo")


def sh(command):
    p = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    return (p.stdout + p.stderr).strip()


def programs(names):
    """The processes that run a program of NAMES, or a script of that name."""
    found = []
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            words = open(f"/proc/{p}/cmdline", errors="replace").read().split("\0")[:3] + [os.readlink(f"/proc/{p}/exe")]
        except OSError:                                    # it is gone, or a thread of the kernel
            continue
        if any(os.path.basename(w) in names for w in words):
            found.append(p)
    return found


def big_files(p):
    """The big files that P writes into an ostree repository: {descriptor: how far}. ostree writes them below tmp/; a file in objects/ is one that it only reads, for its digest."""
    found = {}
    try:
        for n in os.listdir(f"/proc/{p}/fd"):
            if "/repo/tmp/" in os.readlink(f"/proc/{p}/fd/{n}") and os.stat(f"/proc/{p}/fd/{n}").st_size >= BIG:
                found[int(n)] = int(open(f"/proc/{p}/fdinfo/{n}").readline().split()[1])
    except OSError:
        pass
    return found


class Kernel:
    """What the kernel says from now on about the big files for which TGOS's own program (OURS) asks, or any other program: ASKED, and those of them that it FINISHED. The kernel compares the
    program's name itself, because its lines often have only "<...>" for a program that has just begun. TGOS's own program asks for every file of the system, also for those that have
    fs-verity already, and the kernel says so before it looks: so of its files only the update's own counts."""

    def __init__(self, ours):
        self.asked, self.finished, self.rest = set(), set(), b""
        here = TRACING + "/instances/lab-stop"               # a buffer of our own: what others listen to stays as it is
        os.makedirs(here, exist_ok=True)
        for event in ("fsverity_enable", "fsverity_tree_done"):
            for name, word in (("filter", f'data_size >= {WHOLE if ours else BIG} && comm {"==" if ours else "!="} "{OURS[:15]}"'), ("enable", "1")):
                with open(f"{here}/events/fsverity/{event}/{name}", "w") as f:
                    f.write(word)
        with open(here + "/trace", "w"):                     # that empties it
            pass
        self.pipe = os.open(here + "/trace_pipe", os.O_RDONLY | os.O_NONBLOCK)

    def look(self):
        try:
            while more := os.read(self.pipe, 65536):
                self.rest += more
        except BlockingIOError:
            pass
        *lines, self.rest = self.rest.split(b"\n")
        for line in lines:
            if found := re.search(r": fsverity_(enable|tree_done): ino (\d+) ", line.decode(errors="replace")):
                (self.asked if found[1] == "enable" else self.finished).add(found[2])

    def close(self):
        os.close(self.pipe)


def moment(kernel, goes_on, limit, ours=False):
    """Until the kernel begins to switch fs-verity on for a big file: "switch". Where no updater asks for it: "written", when all of the file is written and a second has gone by, or it is
    closed again. "ended": the update was loaded, or failed, without either."""
    end, nearly, whole, known, look = time.time() + limit, False, None, [], 0
    while time.time() < end:
        kernel.look()
        if kernel.asked:
            return "switch"
        if time.time() > look:
            known, look = programs(UPDATERS), time.time() + 0.3
            if not goes_on():
                kernel.look()
                return "switch" if kernel.asked else "ended"
        far = [n for p in known for n in big_files(p).values()] if not ours else []
        nearly = nearly or max(far, default=0) >= WHOLE - LAST
        if whole is None and max(far, default=0) >= WHOLE:
            whole = time.time()
        if nearly and not far or whole and time.time() > whole + 1:
            kernel.look()
            return "switch" if kernel.asked else "written"
        time.sleep(0.003)
    return "too late"


def layers():
    """What the repository has of container images: {name: commit}. An image keeps its name when a newer one is loaded."""
    top = f"{REPO}/refs/heads/"
    return {os.path.relpath(f"{folder}/{f}", top): open(f"{folder}/{f}").read().strip() for folder, _, files in os.walk(top + "ostree/container") for f in files}


def nothing_is_there_yet():
    """What a stopped update left goes, so that the next one has to load the big file again: one that was stopped a moment too late has the whole file already, or all of its layer."""
    if os.path.exists("/run/ostree/staged-deployment"):
        sh("ostree admin undeploy 0")
    before = json.load(open(LAYERS))
    new = "".join(f"ostree refs --repo={REPO} --force --create={ref} {before[ref]}; " if ref in before else f"ostree refs --repo={REPO} --delete {ref}; "
                  for ref, commit in sorted(layers().items()) if before.get(ref) != commit)
    sh(f"unshare -m sh -c 'mount -o remount,rw /sysroot; {new}rm -rf {REPO}/tmp/staging-*; find {REPO}/objects -name \"*.file\" -size {WHOLE >> 20}M -delete'")
    if left := sh(f"find {REPO}/objects {REPO}/tmp -size {WHOLE >> 20}M"):
        raise SystemExit("the big file is there before the update is loaded: " + left)
    if left := layers().items() - before.items():
        raise SystemExit(f"an image is there before the update is loaded: {left}")


def read_only():
    try:
        with open("/var/lab-test", "w") as f:
            f.write("x")
            os.fsync(f.fileno())
    except OSError as exc:
        return exc.strerror
    return ""


def room():
    """The bytes that are left for metadata: what its block groups have free, without what the kernel keeps for itself."""
    said = sh("btrfs filesystem usage -b /sysroot")
    size, used = map(int, re.search(r"Metadata,\w+: *Size:(\d+), *Used:(\d+)", said).groups())
    return size - used - int(re.search(r"Global reserve:\s*(\d+)", said)[1])


def tight():
    """Every block group is given out and none is empty again, so the metadata gets no more room: as on a disk that was full once. Then small files, which btrfs keeps in its metadata, take
    most of what is left there."""
    with open(LAYERS, "w") as f:
        json.dump(layers(), f)
    os.makedirs(FILL, exist_ok=True)
    n = 0
    while not subprocess.run(["fallocate", "-l", "32M", f"{FILL}/{n}"], capture_output=True).returncode:
        n += 1
    for k in range(n + 1):
        if k % 3 and os.path.exists(f"{FILL}/{k}"):
            os.unlink(f"{FILL}/{k}")
        if k % 30 == 0:
            os.sync()
    os.sync()
    before, small = room(), 0
    while room() > LEFT and small < 1000000:
        os.makedirs(f"{FILL}/small-{small}")
        for i in range(2000):
            with open(f"{FILL}/small-{small}/{i}", "wb") as f:
                f.write(os.urandom(1900))
        small += 2000
        os.sync()
    print(f"{n} files of 32 MB filled the disk, and a third of them stays; {small} small files; room for metadata: {before >> 20} MB, then {room() >> 20} MB:",
          sh("btrfs filesystem usage -b /sysroot | grep -E 'unallocated|Free|Metadata,|Data,|reserve' | tr -s ' \t' ' ' | xargs"))
    print(json.dumps({"room": room() >> 20}))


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
    if kind == "uupd":
        sh("systemctl reset-failed uupd.service")            # the start is over when the update is: the unit is a oneshot. Its state is still "inactive" while it waits for another unit
        p = subprocess.Popen(["systemctl", "start", "uupd.service"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        return None, lambda: p.poll() is None
    if kind == "rpm-ostree":
        sh("systemctl reset-failed rpm-ostreed.service")     # it is stopped more often than a unit may start in a while
    p = subprocess.Popen([kind, "upgrade"], stdout=open(SAID, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    return p, lambda: p.poll() is None


def rounds(many, kind):
    said = {"switch": 0, "switched": 0, "written": 0, "ended": 0, "too late": 0, "read-only": ""}
    others, most = busy(), 0.4
    for n in range(many):
        nothing_is_there_yet()
        began, kernel = time.time(), Kernel(False)
        p, goes_on = load(kind)
        when = moment(kernel, goes_on, 240)
        took = time.time() - began
        if when == "switch":
            time.sleep(random.random() * most)             # so that there is something to undo
        began = time.time()
        if kind != "bootc":
            sh(f"systemctl stop {'uupd' if p is None else 'rpm-ostreed'}.service")
        elif p.poll() is None:
            os.killpg(p.pid, signal.SIGINT)              # Ctrl+C
        if p:
            try:
                p.wait(120)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
        stop = time.time() - began
        kernel.look()
        if kernel.asked:                                     # the kernel was quicker than the stop, or was stopped in the middle
            when = "switched" if kernel.asked <= kernel.finished else "switch"
            most *= 0.5 if when == "switched" else 1
        kernel.close()
        said[when] += 1
        time.sleep(0.5)
        wrong = read_only()
        print(f"round {n + 1}, {kind}: after {took:.1f} s: {when}; the stop took {stop:.1f} s{'; THE FILE SYSTEM: ' + wrong if wrong else ''}", flush=True)
        if when == "ended":
            print(sh("journalctl -b -o cat --no-pager -u uupd.service | tail -4 | cut -c1-600" if p is None else f"tail -c 600 {SAID}"))
        if wrong:
            said["read-only"] = kind
            print(sh("journalctl -k -b -o short-monotonic --no-hostname --no-pager | grep -iE 'btrfs|verity' | tail -8; dmesg | grep -iE 'btrfs|verity' | tail -8"))
            break
    for pid in others:
        os.kill(pid, signal.SIGKILL)
    if not said["read-only"]:
        nothing_is_there_yet()
        sh("rm -rf /var/lab-writers; sync")
    print(json.dumps({**said, "room": room() >> 20}))


def main(what, *words):
    if what == "tight":
        tight()
    elif what == "rounds":
        rounds(int(words[0]), words[1])
    elif what == "restart":                                  # the PC restarts while the update is loaded
        nothing_is_there_yet()
        busy()
        kernel = Kernel(False)
        _, goes_on = load(words[1])
        when = moment(kernel, goes_on, 240)
        with open(JUST_BEFORE, "w") as f:                    # a shutdown writes it to the disk, unless the file system is read-only by then
            f.write("kept-" + words[0])
        print(when, flush=True)
        sh("systemctl reboot")
        while when != "switch":                              # until this program is ended too: an updater may still ask for the switch before it is
            kernel.look()
            if kernel.asked:
                when = "switch"
                print(when, flush=True)
                with open("/dev/kmsg", "w") as f:            # the connection may be gone, the console is not
                    f.write("lab-stop: an updater asked for the switch after all")
            time.sleep(0.003)
    elif what == "walk":                                     # TGOS's own program is stopped in the middle of the big file, and finishes it
        kernel = Kernel(True)
        when = moment(kernel, lambda: True, 600, ours=True)
        began = time.time()
        kernel.look()
        if kernel.finished:
            when = "switched"
        sh(f"systemctl stop {OURS}.service")
        took = round(time.time() - began, 1)
        kernel.look()
        print(json.dumps({"when": when, "took": took, "finished": bool(kernel.asked) and kernel.asked <= kernel.finished, "read-only": read_only()}))
    elif what == "listen":                                   # from now on the kernel counts who switches fs-verity on
        try:
            with open(COUNT + "/trigger", "w") as f:
                f.write("hist:keys=common_pid.execname")
            print("it counts")
        except OSError as exc:
            print("it does not count:", exc.strerror)
    elif what == "who":
        counts = {}
        for name, n in re.findall(r"common_pid: (.+?) *\[ *\d+\] *\} hitcount: *(\d+)", open(COUNT + "/hist").read()):
            counts[name] = counts.get(name, 0) + int(n)
        print(json.dumps(counts))


if __name__ == "__main__":
    main(*sys.argv[1:])
