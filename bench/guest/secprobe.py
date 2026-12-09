#!/usr/bin/env python3
"""Security-enforcement and gaming-compatibility probes (what the boot mode actually enforces, and what it breaks).

usage: secprobe.py root [--intrusive]    (run as root)   lockdown-gated interfaces, kexec, modules, hibernation, ntsync
       secprobe.py user                   (run as the desktop user)  ptrace / process_vm_readv model of Wine, dmesg,
                                          perf, user namespaces (Steam pressure-vessel / Flatpak need them)

Every probe is non-destructive: kexec probes ask the kernel to *unload* (no image is ever loaded), the debugfs probe
opens a file for writing and closes it without writing, iopl is dropped again immediately. --intrusive adds the
unsigned-module probe (a signature-stripped copy of the in-tree `dummy` module); if a kernel ever ACCEPTED it, the
kernel would be tainted until reboot, so the bench enables it only on lab VMs.
Each probe: {"id", "what", "outcome": allowed|blocked|error|n/a, "errno", "detail", "affects"}.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import errno as E
import lzma
import os
import platform
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, read, sh  # noqa: E402

libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
libc.syscall.restype = ctypes.c_long
NR = {"kexec_load": 246, "kexec_file_load": 320, "iopl": 172, "ptrace": 101, "process_vm_readv": 310,
      "finit_module": 313}
PR_SET_PTRACER, PR_SET_PTRACER_ANY = 0x59616D61, ctypes.c_ulong(-1).value
PTRACE_ATTACH, PTRACE_DETACH = 16, 17
PROBES: list[dict] = []


def add(pid: str, what: str, ok: bool | None, err: int = 0, detail: str = "", affects: str = "") -> None:
    outcome = "n/a" if ok is None else ("allowed" if ok else ("blocked" if err in (E.EPERM, E.EACCES, E.EKEYREJECTED,
                                                                                   E.ENOKEY, E.EBADMSG) else "error"))
    PROBES.append({"id": pid, "what": what, "outcome": outcome, "errno": E.errorcode.get(err, err) if err else None,
                   "detail": detail, "affects": affects})


def sysc(name: str, *args) -> tuple[int, int]:
    ctypes.set_errno(0)
    r = libc.syscall(NR[name], *args)
    return r, ctypes.get_errno()


# ---------------------------------------------------------------------------------------------------- root probes
def root_probes(intrusive: bool) -> None:
    # /dev/mem (LOCKDOWN_DEV_MEM)
    try:
        fd = os.open("/dev/mem", os.O_RDONLY)
        os.close(fd)
        add("devmem", "open /dev/mem (root)", True, affects="legacy hardware/firmware tools, memory-dump cheats")
    except OSError as ex:
        add("devmem", "open /dev/mem (root)", False, ex.errno, affects="legacy hardware/firmware tools, memory-dump cheats")
    # kexec_load with nr_segments=0, flags=0 == unload request (harmless); blocked by lockdown or kexec_load_disabled
    r, err = sysc("kexec_load", ctypes.c_ulong(0), ctypes.c_ulong(0), ctypes.c_void_p(0), ctypes.c_ulong(0))
    add("kexec_load", "kexec_load() unload request (root)", r == 0, err,
        affects="kexec-based fast reboot / kdump; replacing the running kernel without a new measurement")
    # kexec_file_load(KEXEC_FILE_UNLOAD): signature-checked path, NOT blocked by lockdown, only by kexec_load_disabled
    r, err = sysc("kexec_file_load", ctypes.c_int(-1), ctypes.c_int(-1), ctypes.c_ulong(0), ctypes.c_void_p(0),
                  ctypes.c_ulong(1))
    add("kexec_file_load", "kexec_file_load() unload request (root)", r == 0, err,
        detail="lockdown alone allows signed kexec (platform keyring = db + MOK); only kexec_load_disabled stops it",
        affects="kdump, kexec reboot (systemctl kexec)")
    # iopl(3) (LOCKDOWN_IOPORT)
    r, err = sysc("iopl", ctypes.c_int(3))
    if r == 0:
        sysc("iopl", ctypes.c_int(0))
    add("iopl", "iopl(3) raw port I/O (root)", r == 0, err, affects="raw port-I/O utilities (fan/RGB/sensor tools)")
    # debugfs write-open (LOCKDOWN_DEBUGFS): open O_WRONLY and close without writing
    if not os.path.ismount("/sys/kernel/debug"):
        sh("mount -t debugfs none /sys/kernel/debug", timeout=10)
    target = next((p for p in ("/sys/kernel/debug/sched/verbose", "/sys/kernel/debug/sched_features")
                   if os.path.exists(p)), None)
    if target:
        try:
            fd = os.open(target, os.O_WRONLY)
            os.close(fd)
            add("debugfs", f"open {target} for writing (root)", True, affects="debugfs-based GPU/kernel tuning tools")
        except OSError as ex:
            add("debugfs", f"open {target} for writing (root)", False, ex.errno,
                affects="debugfs-based GPU/kernel tuning tools")
    else:
        add("debugfs", "debugfs write-open", None, detail="no probe file (debugfs not mounted/restricted)",
            affects="debugfs-based GPU/kernel tuning tools")
    # hibernation (LOCKDOWN_HIBERNATION): /sys/power/disk shows [disabled]
    disk = read("/sys/power/disk", "") or ""
    add("hibernation", "hibernation available (/sys/power/disk)", None if not disk else ("[disabled]" not in disk),
        E.EPERM if "[disabled]" in disk else 0, detail=disk, affects="suspend-to-disk")
    # MSR read via /dev/cpu/0/msr (writes are lockdown-gated; never attempted)
    sh("modprobe msr", timeout=20)
    try:
        fd = os.open("/dev/cpu/0/msr", os.O_RDONLY)
        os.pread(fd, 8, 0x10)
        os.close(fd)
        add("msr_read", "read MSR 0x10 via /dev/cpu/0/msr (root)", True, detail="MSR writes are lockdown-gated (not probed)",
            affects="undervolt/overclock tools (they need MSR writes)")
    except OSError as ex:
        add("msr_read", "read MSR 0x10 via /dev/cpu/0/msr (root)", False, ex.errno,
            affects="undervolt/overclock tools (they need MSR writes)")
    # ntsync: in-tree, distro-signed module must load in every mode (Proton 11 / Wine 11 use it when present)
    r = sh("modprobe ntsync", timeout=20)
    add("ntsync", "modprobe ntsync + /dev/ntsync", os.path.exists("/dev/ntsync"), 0 if os.path.exists("/dev/ntsync") else E.ENOENT,
        detail=(r["err"] or "").strip()[:200], affects="Wine/Proton NT synchronization performance")
    if intrusive:
        unsigned_module_probe()


def unsigned_module_probe() -> None:
    rel = platform.release()
    src = None
    for cand in (f"/lib/modules/{rel}/kernel/drivers/net/dummy.ko.xz", f"/lib/modules/{rel}/kernel/drivers/net/dummy.ko"):
        if os.path.exists(cand):
            src = cand
            break
    if not src or "dummy" in (read("/proc/modules", "") or ""):
        add("unsigned_module", "load a signature-stripped module", None, detail="dummy.ko missing or already loaded",
            affects="DKMS / self-built / locally MOK-signed modules (e.g. NVIDIA from RPM Fusion)")
        return
    data = open(src, "rb").read()
    if src.endswith(".xz"):
        data = lzma.decompress(data)
    magic = b"~Module signature appended~\n"
    if data.endswith(magic):
        sig_len = int.from_bytes(data[-len(magic) - 4:-len(magic)], "big")
        data = data[:-(len(magic) + 12 + sig_len)]
    path = "/run/tgos-bench-dummy-unsigned.ko"
    with open(path, "wb") as f:
        f.write(data)
    fd = os.open(path, os.O_RDONLY)
    r, err = sysc("finit_module", ctypes.c_int(fd), ctypes.c_char_p(b""), ctypes.c_int(0))
    os.close(fd)
    os.unlink(path)
    if r == 0:
        sh("rmmod dummy", timeout=10)
    add("unsigned_module", "finit_module() of signature-stripped dummy.ko (root)", r == 0, err,
        detail="EKEYREJECTED = module.sig_enforce; EPERM = lockdown", affects="DKMS / self-built / locally MOK-signed "
        "modules (e.g. NVIDIA from RPM Fusion, out-of-tree controller drivers)")


# ---------------------------------------------------------------------------------------------------- user probes
def ptrace_model(set_ptracer: bool) -> tuple[int, int, int, int]:
    """Wine model: a game process names wineserver as its tracer (prctl PR_SET_PTRACER) and wineserver - a sibling,
    not an ancestor - then reads/writes the game's memory with process_vm_readv/ptrace. Returns
    (vm_readv_result, vm_readv_errno, attach_result, attach_errno) from the sibling's point of view."""
    marker = ctypes.create_string_buffer(b"tgos-ptrace-probe")
    r_go, w_go = os.pipe()
    a = os.fork()
    if a == 0:  # target ("game")
        if set_ptracer:
            libc.prctl(PR_SET_PTRACER, ctypes.c_ulong(PR_SET_PTRACER_ANY), 0, 0, 0)
        os.write(w_go, b"1")
        time.sleep(10)
        os._exit(0)
    os.read(r_go, 1)
    r_res, w_res = os.pipe()
    b = os.fork()
    if b == 0:  # sibling ("wineserver")
        class IOV(ctypes.Structure):
            _fields_ = [("base", ctypes.c_void_p), ("len", ctypes.c_size_t)]
        buf = ctypes.create_string_buffer(len(marker.raw))
        loc = IOV(ctypes.cast(buf, ctypes.c_void_p), len(marker.raw))
        rem = IOV(ctypes.cast(marker, ctypes.c_void_p), len(marker.raw))
        r1, e1 = sysc("process_vm_readv", ctypes.c_int(a), ctypes.byref(loc), ctypes.c_ulong(1), ctypes.byref(rem),
                      ctypes.c_ulong(1), ctypes.c_ulong(0))
        if r1 > 0 and buf.raw != marker.raw:
            r1, e1 = -1, E.EIO
        r2, e2 = sysc("ptrace", ctypes.c_long(PTRACE_ATTACH), ctypes.c_long(a), ctypes.c_void_p(0), ctypes.c_void_p(0))
        if r2 == 0:
            try:
                os.waitpid(a, 0)   # a tracee is waitable by its tracer
            except OSError:
                pass
            sysc("ptrace", ctypes.c_long(PTRACE_DETACH), ctypes.c_long(a), ctypes.c_void_p(0), ctypes.c_void_p(0))
        os.write(w_res, f"{r1} {e1} {r2} {e2}".encode())
        os._exit(0)
    res = os.read(r_res, 64).decode().split()
    os.waitpid(b, 0)
    os.kill(a, 9)
    os.waitpid(a, 0)
    return tuple(int(x) for x in res)  # type: ignore[return-value]


def user_probes() -> None:
    for exc in (True, False):
        r1, e1, r2, e2 = ptrace_model(exc)
        tag = "with PR_SET_PTRACER exception (Wine's model)" if exc else "without exception"
        add(f"process_vm_readv_sibling{'_ptracer' if exc else ''}", f"process_vm_readv of a sibling {tag} (user)",
            r1 > 0, e1, affects="Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, "
            "mod loaders, trainers")
        add(f"ptrace_attach_sibling{'_ptracer' if exc else ''}", f"PTRACE_ATTACH to a sibling {tag} (user)",
            r2 == 0, e2, affects="debuggers (gdb -p, winedbg), crash reporters, Wine fallback path")
    r = sh(["dmesg"], timeout=10)
    add("dmesg_user", "read kernel log as user (dmesg)", r["rc"] == 0, 0 if r["rc"] == 0 else E.EPERM,
        detail=(r["err"] or "").strip()[:160], affects="user troubleshooting (GPU resets, USB errors)")
    ks = (read("/proc/kallsyms", "") or "").splitlines()[:1]
    zero = bool(ks) and ks[0].split()[0].strip("0") == ""
    add("kallsyms_user", "kernel addresses visible in /proc/kallsyms (user)", None if not ks else (not zero),
        E.EPERM if zero else 0, affects="(information hardening only)")
    if sh("command -v perf", timeout=5)["rc"] == 0:
        r = sh("perf stat -e task-clock -- true", timeout=30)
        add("perf_user", "perf stat of own process (user)", r["rc"] == 0, 0 if r["rc"] == 0 else E.EACCES,
            detail=(r["err"].strip().splitlines() or [""])[-1][:160], affects="per-process profilers")
        r = sh("perf stat -a -e cycles -- sleep 0.2", timeout=30)
        add("perf_system_user", "perf stat -a system-wide (user)", r["rc"] == 0, 0 if r["rc"] == 0 else E.EACCES,
            affects="system-wide profilers as non-root (e.g. perf top)")
    r = sh("unshare -Ur true", timeout=20)
    add("userns", "unprivileged user namespace (unshare -Ur)", r["rc"] == 0, 0 if r["rc"] == 0 else E.EPERM,
        detail=(r["err"] or "").strip()[:160], affects="Steam pressure-vessel / Proton containers, Flatpak, bubblewrap")


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "user"
    if which == "root":
        if os.geteuid() != 0:
            sys.exit("root probes need root")
        root_probes("--intrusive" in sys.argv)
    else:
        user_probes()
    emit({"boot": boot_mode(), "probe_set": which, "euid": os.geteuid(),
          "lockdown": read("/sys/kernel/security/lockdown"), "probes": PROBES})


if __name__ == "__main__":
    main()
