"""Prover harness: runs as PID 1 of a fresh PID namespace (unshare --pid --fork --mount-proc), as root.
Starts real processes that hold CAP_SYS_RAWIO (they stand for plymouthd: started 'before the drop'), then drops
CAP_SYS_RAWIO from itself (bounding set, permitted, effective, inheritable) as tgos-protected-hardening does for PID 1,
writes the hardening result the way the hardening script writes it, runs the helper's real `status` command, and at the
moment the snapshot is taken evaluates PM-2's real holder judgement (checks.pm2_findings on collectors.rawio_holders()).
Usage: harness.py TREE SCENARIO"""
import contextlib, ctypes, io, json, os, signal, subprocess, sys, threading, time
from pathlib import Path

TREE, SCEN = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(TREE, "src"))
sys.dont_write_bytecode = True
from tgos.dashboard import helper                      # noqa: E402
from tgos.status import collectors                     # noqa: E402
from tgos.policy import checks, cmdline as kcmd        # noqa: E402

PLY = "bin/plymouthd"
WORK = Path(f"run-{SCEN}-{os.path.basename(TREE)}")
WORK.mkdir(parents=True, exist_ok=True)
libc = ctypes.CDLL(None, use_errno=True)
T0 = time.monotonic()
def log(*a):
    print(f"[{time.monotonic() - T0:7.3f}]", *a, flush=True)

def drop_rawio_self():
    class Hdr(ctypes.Structure): _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]
    class Data(ctypes.Structure): _fields_ = [("eff", ctypes.c_uint32), ("prm", ctypes.c_uint32), ("inh", ctypes.c_uint32)]
    assert libc.prctl(24, 17, 0, 0, 0) == 0, ctypes.get_errno()          # PR_CAPBSET_DROP CAP_SYS_RAWIO
    h, d = Hdr(0x20080522, 0), (Data * 2)()
    assert libc.capget(ctypes.byref(h), d) == 0
    m = ~(1 << 17) & 0xffffffff
    d[0].eff &= m; d[0].prm &= m; d[0].inh &= m
    assert libc.capset(ctypes.byref(h), d) == 0, ctypes.get_errno()
    libc.prctl(47, 4, 0, 0, 0)                                           # PR_CAP_AMBIENT_CLEAR_ALL
    assert threading.active_count() == 1
    for c in PENDING:
        threading.Thread(target=c, daemon=True).start()

PENDING = []
def start(seconds, reap_after=0.0, reap=True, name=PLY):
    p = subprocess.Popen([name, str(seconds)])
    def collect():
        os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOWAIT)
        log(f"pid {p.pid} ended (zombie until collected)")
        if reap:
            time.sleep(reap_after); p.wait(); log(f"pid {p.pid} collected")
    PENDING.append(collect)              # threads start after the drop: capabilities are per thread
    return p

def starttime(pid):
    return collectors._starttime(Path(f"/proc/{pid}/stat").read_text())

def record(procs):
    """What the hardening script records at the drop (its own loop: pid, comm, starttime of CapBnd holders)."""
    out = []
    for pid in sorted(int(x) for x in os.listdir("/proc") if x.isdigit()):
        if pid == 1:
            continue
        try:
            st = Path(f"/proc/{pid}/status").read_text()
        except OSError:
            continue
        bnd = [l.split()[1] for l in st.splitlines() if l.startswith("CapBnd:")][0]
        if (int(bnd, 16) >> 17) & 1:
            out.append({"pid": pid, "comm": Path(f"/proc/{pid}/comm").read_text().strip(), "starttime": starttime(pid)})
    return {"schema": "tgos-protected-hardening/2", "time": int(time.time()), "result": "ok",
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(), "rawio_holders": out,
            "iommu_type_lock": {"active": True}}

def pm2_holders(doc):
    """PM-2's real judgement of the live holders at this moment (the other PM-2 facts are not modelled here)."""
    h, total, err = collectors.rawio_holders()
    rec = {"boot_id": doc["boot_id"], "hardening": doc, "hardening_error": None, "rawio_holders": h,
           "rawio_holders_total": total, "rawio_scan_error": err, "pid1_capbnd": "0", "usermodehelper_bset": "0 0",
           "units": {u: {"mask_files": []} for u in checks.PM2_UNITS}, "sysctl": doc, "sysctl_error": None}
    fails, missing, notes = checks.pm2_findings(kcmd.parse("tgos.mode=protected"),
                                                checks.RuntimeState(protected_enforcement=rec))
    return [f for f in fails if "CAP_SYS_RAWIO" in f], missing

def run_helper(doc, extra=None):
    path = WORK / "protected-hardening.json"
    path.write_text(json.dumps(doc))
    helper.HARDENING_RESULT = path
    helper.JUST_STARTED = 10 ** 9            # this VM has been up longer than 180 s: stand for "the start of the PC"
    if extra:
        extra()
    seen = {}
    def snapshot(*a, **k):
        seen["t"] = time.monotonic() - T0
        seen["pm2"] = pm2_holders(doc)
        return {"checks": [], "verdict": {"state": "met" if not seen["pm2"][0] else "not_met"}, "meta": {}}
    helper.build_snapshot = snapshot
    buf = io.StringIO()
    t = time.monotonic()
    with contextlib.redirect_stdout(buf):
        rc = helper.main(["status", "--output", str(WORK / "status.json")])
    took = time.monotonic() - t
    log(f"helper rc={rc} took {took:.2f} s; snapshot at {seen['t']:.2f} s")
    for line in buf.getvalue().splitlines():
        log("  helper says:", line)
    log("  PM-2 holder failures at the snapshot:", seen["pm2"][0] or "none", "| missing:", seen["pm2"][1] or "none")
    return took, seen

S = {}
def scenario(f):
    S[f.__name__] = f
    return f

@scenario
def late1s():
    """plymouth-quit-wait is over (t=0); the process itself ends 1 s later (the decisive experiment's timing)."""
    p = start(1.0)
    doc = record([p]); drop_rawio_self()
    run_helper(doc)

@scenario
def stays():
    p = start(10 ** 6)
    doc = record([p]); drop_rawio_self()
    run_helper(doc)
    p.kill()

@scenario
def zombie3s():
    p = start(0.2, reap_after=3.0)
    doc = record([p]); drop_rawio_self()
    run_helper(doc)

@scenario
def zombie_forever():
    p = start(0.2, reap=False)
    doc = record([p]); drop_rawio_self()
    time.sleep(0.5)
    log("state:", Path(f"/proc/{p.pid}/stat").read_text().split(")")[1].split()[0])
    run_helper(doc)

@scenario
def sigstop():
    p = start(2.0)
    doc = record([p]); drop_rawio_self()
    os.kill(p.pid, signal.SIGSTOP); log(f"pid {p.pid} stopped with SIGSTOP")
    run_helper(doc)
    os.kill(p.pid, signal.SIGKILL)

@scenario
def child_of_recorded():
    """A recorded holder forks a child after the drop (it inherits the bounding set); the parent ends at 1 s."""
    sh = subprocess.Popen(["/bin/sh", "-c", f"{PLY} 1000 & sleep 1; exit 0"])
    time.sleep(0.2)
    doc = record([sh]); drop_rawio_self()
    threading.Thread(target=sh.wait, daemon=True).start()
    run_helper(doc)
    subprocess.run(["pkill", "-f", f"{PLY} 1000"])

@scenario
def pid_reuse():
    """The recorded holder ends; its pid is taken by a process that holds the capability (forked by another recorded
    holder that stays): different starttime."""
    victim = start(0.3)
    keeper = subprocess.Popen([sys.executable, "-I", "-c", "import time,sys; time.sleep(1e6)"])
    doc = record([victim, keeper]); drop_rawio_self()
    time.sleep(0.8)
    vpid = victim.pid
    log(f"victim pid {vpid} gone: {not os.path.exists(f'/proc/{vpid}')}")
    # take the pid back: ns_last_pid = vpid-1, then let the keeper (holder) fork a child
    keeper.kill(); keeper.wait()
    doc["rawio_holders"] = [h for h in doc["rawio_holders"] if h["pid"] == vpid]
    with open("/proc/sys/kernel/ns_last_pid", "w") as f:
        f.write(str(vpid - 1))
    # a holder still needed to fork it: PID 1 has dropped; use a recorded holder kept aside
    log("note: the reuser below is forked by PID 1 after its drop, so it is NOT a holder")
    reuser = subprocess.Popen([PLY, "1000"])
    log(f"reuser pid {reuser.pid} starttime {starttime(reuser.pid)} (recorded {doc['rawio_holders'][0]['starttime']})")
    run_helper(doc)
    reuser.kill(); reuser.wait()

@scenario
def pid_reuse_holder():
    """As pid_reuse, but the new process at the recorded pid DOES hold the capability (forked by a holder that predates
    the drop)."""
    victim = start(0.3)
    r, w = os.pipe()
    keeper = subprocess.Popen([sys.executable, "-I", "-c",
        "import os,sys,time\nr=int(sys.argv[1])\nos.read(r,1)\n"
        f"pid=os.fork()\nif pid==0: os.execv('{PLY}',['{PLY}','1000'])\ntime.sleep(1e6)", str(r)], pass_fds=(r,))
    doc = record([victim, keeper]); drop_rawio_self()
    time.sleep(0.8)
    vpid = victim.pid
    doc["rawio_holders"] = [h for h in doc["rawio_holders"] if h["pid"] == vpid]
    with open("/proc/sys/kernel/ns_last_pid", "w") as f:
        f.write(str(vpid - 1))
    os.write(w, b"x"); time.sleep(0.3)
    log(f"process now at pid {vpid}: comm {Path(f'/proc/{vpid}/comm').read_text().strip()}, starttime {starttime(vpid)} "
        f"(recorded {doc['rawio_holders'][0]['starttime']}), CapBnd has RAWIO: "
        f"{collectors._has_cap([l.split()[1] for l in Path(f'/proc/{vpid}/status').read_text().splitlines() if l.startswith('CapBnd')][0])}")
    run_helper(doc)
    subprocess.run(["pkill", "-f", f"{PLY} 1000"]); keeper.kill()


def as_user(code):
    return subprocess.Popen(["setpriv", "--reuid=tgosprobe", "--regid=tgosprobe", "--clear-groups", "--no-new-privs",
                             "/usr/bin/python3", "-I", "-c", code])

THREADS = ("import threading,time,os\n"
           "ev=threading.Event()\n"
           "for i in range(int(os.environ.get('N','2000'))):\n"
           "    t=threading.Thread(target=ev.wait,daemon=True); t.start()\n"
           "time.sleep(1e6)")

def scan_time():
    t = time.monotonic(); h, total, e = collectors.rawio_holders(); return time.monotonic() - t

def load_common(n_proc, n_threads, hogs, holder_seconds):
    p = start(holder_seconds)
    doc = record([p]); drop_rawio_self()
    os.environ["N"] = str(n_threads)
    users = [as_user(THREADS) for _ in range(n_proc)]
    users += [as_user("while True: pass") for _ in range(hogs)]
    time.sleep(8)
    tasks = sum(len(os.listdir(f"/proc/{u.pid}/task")) for u in users if os.path.exists(f"/proc/{u.pid}/task"))
    log(f"ordinary user: {len(users)} processes, {tasks} tasks, {hogs} busy loops; one PM-2 scan takes {scan_time():.2f} s")
    run_helper(doc)
    for u in users:
        u.kill()
    p.kill()

@scenario
def load_stays():
    load_common(10, 2500, 8, 10 ** 6)

@scenario
def load_late1s():
    load_common(10, 2500, 8, 9.0)       # ends 1 s after the helper starts (8 s of set-up)


@scenario
def many_holders():
    """70 recorded holders: the 64 with the lowest pids end after 0.3 s, the other 6 after 3 s."""
    early = [start(0.3) for _ in range(64)]
    late = [start(3.0) for _ in range(6)]
    doc = record(early + late); drop_rawio_self()
    log(f"recorded {len(doc['rawio_holders'])}; late pids {[p.pid for p in late]}")
    run_helper(doc)

if __name__ == "__main__":
    assert os.getpid() == 1, "run me as PID 1 of a new PID namespace"
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    log("scenario", SCEN, "tree", TREE)
    S[SCEN]()
    log("done")
