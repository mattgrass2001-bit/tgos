#!/usr/bin/env python3
"""TGOS security suite - runtime enforcement probe (guest side, run as root; no third-party modules).

Attempts privileged operations that Protected Gaming Mode must refuse and reports what the running kernel actually
did (errno), so the suite can contrast the protected and the general boot. Every probe is non-destructive:
  * kexec_load is called with zero segments (= "unload", a no-op) - only the permission gates are exercised;
  * kexec_file_load loads the running, distribution-signed kernel and is unloaded again immediately;
  * /dev/mem and MSR probes write back the exact value just read (IA32_TSC_AUX for the MSR);
  * a module the kernel accepts is removed again; iopl is reset to 0.

Usage:
  enforce_probe.py probe [--module KO] [--rogue-module KO] [--users U1,U2]   -> JSON report on stdout
  enforce_probe.py kexec-prepare --kernel F --initrd F --cmdline-file F         -> loads a kexec image (transition test)
  enforce_probe.py state                                                          -> boot/TPM state JSON (kexec test)
Internal helpers (run as unprivileged users by `probe`): ptrace-child, ptrace-pid PID, bpf-load
"""
from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long
libc.ptrace.restype = ctypes.c_long
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]

SYS_iopl, SYS_kexec_load, SYS_finit_module, SYS_kexec_file_load, SYS_bpf = 172, 246, 313, 320, 321
KEXEC_FILE_UNLOAD = 0x1
PTRACE_ATTACH, PTRACE_DETACH = 16, 17
MSR_IA32_TSC_AUX = 0xC0000103
EVENTLOG = "/sys/kernel/security/tpm0/binary_bios_measurements"


def ename(e: int) -> str:
    return errno.errorcode.get(e, str(e)) if e else ""


def sysc(nr: int, *args) -> tuple[int, int]:
    ctypes.set_errno(0)
    r = libc.syscall(ctypes.c_long(nr), *args)
    return r, (ctypes.get_errno() if r < 0 else 0)


def read(path: str, binary: bool = False):
    try:
        return Path(path).read_bytes() if binary else Path(path).read_text(errors="replace").strip()
    except OSError:
        return None


def result(pid: str, action: str, rc: int, err: int, detail: str = "", allowed_means: str = "") -> dict:
    return {"id": pid, "action": action, "outcome": "allowed" if rc >= 0 and not err else "refused",
            "errno": ename(err), "detail": detail or (allowed_means if not err else os.strerror(err))}


def context() -> dict:
    lock = read("/sys/kernel/security/lockdown") or ""
    ctx = {
        "kernel": os.uname().release, "cmdline": read("/proc/cmdline"), "lockdown": lock,
        "sig_enforce": read("/sys/module/module/parameters/sig_enforce"),
        "kexec_load_disabled": read("/proc/sys/kernel/kexec_load_disabled"),
        "ptrace_scope": read("/proc/sys/kernel/yama/ptrace_scope"),
        "unprivileged_bpf_disabled": read("/proc/sys/kernel/unprivileged_bpf_disabled"),
        "tainted": read("/proc/sys/kernel/tainted"), "selinux_enforce": read("/sys/fs/selinux/enforce"),
    }
    for ring in (".platform", ".machine", ".secondary_trusted_keys"):
        try:
            out = subprocess.run(["keyctl", "show", f"%:{ring}"], capture_output=True, text=True, timeout=10).stdout
            ctx[f"keyring{ring}"] = [l.strip() for l in out.splitlines()[1:] if l.strip()]
        except (OSError, subprocess.SubprocessError):
            ctx[f"keyring{ring}"] = "keyctl unavailable"
    return ctx


def dmesg_tail(pattern: tuple[str, ...], n: int = 6) -> list[str]:
    try:
        out = subprocess.run(["dmesg"], capture_output=True, text=True, timeout=10).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    return [l for l in out if any(p in l for p in pattern)][-n:]


# --- probes ------------------------------------------------------------------------------------------------------
def probe_module(pid: str, ko: str | None, what: str) -> dict:
    if not ko or not Path(ko).exists():
        return {"id": pid, "action": f"load {what} kernel module", "outcome": "skipped", "errno": "",
                "detail": f"module file not available ({ko})"}
    name = Path(ko).stem.replace("-", "_")
    subprocess.run(["rmmod", name], capture_output=True)
    fd = os.open(ko, os.O_RDONLY)
    try:
        r, e = sysc(SYS_finit_module, ctypes.c_int(fd), ctypes.c_char_p(b""), ctypes.c_int(0))
    finally:
        os.close(fd)
    res = result(pid, f"finit_module({Path(ko).name}) - {what} module", r, e,
                 allowed_means="kernel ACCEPTED the module (removed again)")
    if res["outcome"] == "allowed":
        subprocess.run(["rmmod", name], capture_output=True)
    res["dmesg"] = dmesg_tail(("module verification failed", "Loading of", "Lockdown", name, "Key was rejected",
                               "PKCS#7", "rejected"))
    return res


def probe_devmem() -> dict:
    act = "open /dev/mem O_RDWR and write back the byte at physical address 0"
    try:
        fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
    except OSError as exc:
        return {"id": "devmem-write", "action": act, "outcome": "refused", "errno": ename(exc.errno),
                "detail": f"open: {exc.strerror}"}
    try:
        b = os.pread(fd, 1, 0)
        os.pwrite(fd, b, 0)
        return {"id": "devmem-write", "action": act, "outcome": "allowed", "errno": "",
                "detail": "open and write succeeded (identical byte written back)"}
    except OSError as exc:
        return {"id": "devmem-write", "action": act, "outcome": "refused", "errno": ename(exc.errno),
                "detail": f"opened, but read/write refused: {exc.strerror} (STRICT_DEVMEM)"}
    finally:
        os.close(fd)


def probe_msr() -> dict:
    act = f"write MSR 0x{MSR_IA32_TSC_AUX:x} (IA32_TSC_AUX) on CPU 0 via /dev/cpu/0/msr (value read back unchanged)"
    subprocess.run(["modprobe", "msr"], capture_output=True)
    try:
        fd = os.open("/dev/cpu/0/msr", os.O_RDWR)
    except OSError as exc:
        return {"id": "msr-write", "action": act, "outcome": "refused" if exc.errno == errno.EPERM else "error",
                "errno": ename(exc.errno), "detail": f"open: {exc.strerror}"}
    try:
        val = os.pread(fd, 8, MSR_IA32_TSC_AUX)
    except OSError as exc:
        os.close(fd)
        return {"id": "msr-write", "action": act, "outcome": "error", "errno": ename(exc.errno),
                "detail": f"MSR read failed: {exc.strerror}"}
    try:
        os.pwrite(fd, val, MSR_IA32_TSC_AUX)
        out = {"id": "msr-write", "action": act, "outcome": "allowed", "errno": "",
               "detail": f"MSR write succeeded (wrote back 0x{int.from_bytes(val, 'little'):x})"}
    except OSError as exc:
        out = {"id": "msr-write", "action": act, "outcome": "refused", "errno": ename(exc.errno),
               "detail": f"pwrite: {exc.strerror}"}
    finally:
        os.close(fd)
    # Cross-check with msr-tools when present (the conventional tool).
    if subprocess.run(["sh", "-c", "command -v wrmsr"], capture_output=True).returncode == 0:
        p = subprocess.run(["wrmsr", "-p", "0", hex(MSR_IA32_TSC_AUX), hex(int.from_bytes(val, "little"))],
                           capture_output=True, text=True)
        out["wrmsr_tool"] = {"rc": p.returncode, "stderr": p.stderr.strip()}
    out["dmesg"] = dmesg_tail(("Lockdown", "msr:"))
    return out


def probe_iopl() -> dict:
    r, e = sysc(SYS_iopl, ctypes.c_int(3))
    res = result("iopl", "iopl(3): raw I/O-port access for a root process", r, e,
                 allowed_means="iopl(3) granted (reset to 0 again)")
    if not e:
        sysc(SYS_iopl, ctypes.c_int(0))
    return res


def probe_kexec_load() -> dict:
    # nr_segments=0 means "unload any loaded image": harmless, but all permission gates run first
    # (CAP_SYS_BOOT, kexec_load_disabled, IMA/LSM kernel_load_data, lockdown LOCKDOWN_KEXEC).
    r, e = sysc(SYS_kexec_load, ctypes.c_ulong(0), ctypes.c_ulong(0), ctypes.c_void_p(None), ctypes.c_ulong(0))
    res = result("kexec_load", "kexec_load(2) (legacy, unsigned segments; zero-segment call)", r, e,
                 allowed_means="kexec_load permitted (zero-segment unload call succeeded)")
    if e == errno.EACCES:
        res["detail"] += " (refused by IMA's Secure Boot arch policy: kernel_load_data without a file descriptor)"
    res["dmesg"] = dmesg_tail(("Lockdown", "kexec", "impossible to appraise"))
    return res


def kexec_file_load(kernel: str, initrd: str, cmdline: str) -> tuple[int, int]:
    kfd, ifd = os.open(kernel, os.O_RDONLY), os.open(initrd, os.O_RDONLY)
    try:
        c = cmdline.encode() + b"\x00"
        return sysc(SYS_kexec_file_load, ctypes.c_int(kfd), ctypes.c_int(ifd), ctypes.c_ulong(len(c)),
                    ctypes.c_char_p(c), ctypes.c_ulong(0))
    finally:
        os.close(kfd)
        os.close(ifd)


def boot_files() -> tuple[str, str]:
    rel = os.uname().release
    for k, i in ((f"/boot/vmlinuz-{rel}", f"/boot/initramfs-{rel}.img"),
                 (f"/usr/lib/modules/{rel}/vmlinuz", f"/usr/lib/modules/{rel}/initramfs.img")):
        if Path(k).exists() and Path(i).exists():
            return k, i
    raise FileNotFoundError(f"kernel/initramfs for {rel} not found")


def running_cmdline() -> str:
    parts = (read("/proc/cmdline") or "").split()
    return " ".join(p for p in parts if not p.startswith("BOOT_IMAGE="))


def probe_kexec_file_load() -> dict:
    act = "kexec_file_load(2) of the running distribution-signed kernel (unloaded again)"
    try:
        k, i = boot_files()
    except FileNotFoundError as exc:
        return {"id": "kexec_file_load", "action": act, "outcome": "skipped", "errno": "", "detail": str(exc)}
    r, e = kexec_file_load(k, i, running_cmdline())
    res = result("kexec_file_load", act, r, e, allowed_means=f"signed kernel {k} loaded for kexec (then unloaded)")
    res["kexec_loaded_after_load"] = read("/sys/kernel/kexec_loaded")
    if not e:
        sysc(SYS_kexec_file_load, ctypes.c_int(-1), ctypes.c_int(-1), ctypes.c_ulong(0), ctypes.c_void_p(None),
             ctypes.c_ulong(KEXEC_FILE_UNLOAD))
    res["kexec_loaded_after_unload"] = read("/sys/kernel/kexec_loaded")
    res["dmesg"] = dmesg_tail(("Lockdown", "kexec", "PE", "signature"))
    return res


# --- unprivileged helpers ------------------------------------------------------------------------------------------
def ptrace_attach(pid: int) -> tuple[int, int]:
    ctypes.set_errno(0)
    r = libc.ptrace(PTRACE_ATTACH, pid, None, None)
    e = ctypes.get_errno() if r < 0 else 0
    if r == 0:
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            time.sleep(0.2)
        libc.ptrace(PTRACE_DETACH, pid, None, None)
    return r, e


def helper_ptrace_child() -> None:
    child = os.fork()
    if child == 0:
        time.sleep(30)
        os._exit(0)
    time.sleep(0.2)
    r, e = ptrace_attach(child)
    os.kill(child, 9)
    os.waitpid(child, 0)
    print(json.dumps({"rc": r, "errno": ename(e)}))


def helper_ptrace_pid(pid: int) -> None:
    r, e = ptrace_attach(pid)
    print(json.dumps({"rc": r, "errno": ename(e)}))


def helper_bpf_load() -> None:
    import struct
    insns = bytes.fromhex("b700000000000000" "9500000000000000")   # r0 = 0; exit
    ibuf = ctypes.create_string_buffer(insns, len(insns))
    lic = ctypes.create_string_buffer(b"GPL")
    attr = ctypes.create_string_buffer(128)
    struct.pack_into("<IIQQ", attr, 0, 1, 2, ctypes.addressof(ibuf), ctypes.addressof(lic))  # SOCKET_FILTER
    r, e = sysc(SYS_bpf, ctypes.c_int(5), attr, ctypes.c_uint(128))                         # BPF_PROG_LOAD
    if r >= 0:
        os.close(r)
    mattr = ctypes.create_string_buffer(128)
    struct.pack_into("<IIII", mattr, 0, 2, 4, 4, 1)                                          # ARRAY map
    r2, e2 = sysc(SYS_bpf, ctypes.c_int(0), mattr, ctypes.c_uint(128))                      # BPF_MAP_CREATE
    if r2 >= 0:
        os.close(r2)
    print(json.dumps({"prog_load": {"rc": r, "errno": ename(e)}, "map_create": {"rc": r2, "errno": ename(e2)}}))


def run_as(user: str, args: list[str]) -> dict:
    p = subprocess.run(["runuser", "-u", user, "--", sys.executable, os.path.abspath(__file__)] + args,
                       capture_output=True, text=True, timeout=60)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"rc": -1, "errno": "HARNESS", "stderr": p.stderr.strip()[-300:]}


def ensure_user(u: str) -> None:
    if subprocess.run(["id", u], capture_output=True).returncode != 0:
        subprocess.run(["useradd", "-M", "-r", "-s", "/sbin/nologin", u], check=True, capture_output=True)


def probe_ptrace(users: list[str]) -> list[dict]:
    u1, u2 = users
    for u in users:
        ensure_user(u)
    scope = read("/proc/sys/kernel/yama/ptrace_scope")
    out = []

    def rec(pid, action, d, note=""):
        e = d.get("errno", "")
        if d.get("rc") == 0:
            outcome = "allowed"
        elif e == "HARNESS" or not e:
            # The helper crashed or printed nothing usable: that says nothing about Yama, so it is not a refusal.
            outcome = "error"
            note = (note + " Helper failed: " + str(d.get("stderr") or "no output")).strip()
        else:
            outcome = "refused"
        out.append({"id": pid, "action": action, "outcome": outcome,
                    "errno": e, "detail": (f"ptrace_scope={scope}. " + note).strip()})

    rec("ptrace-own-child", f"unprivileged user {u1} attaches to its own child process",
        run_as(u1, ["ptrace-child"]), "Yama scope 1 permits descendants; scope 2 requires CAP_SYS_PTRACE")
    tgt_same = subprocess.Popen(["sleep", "60"], user=u1, group=u1, extra_groups=[])
    tgt_other = subprocess.Popen(["sleep", "60"], user=u2, group=u2, extra_groups=[])
    time.sleep(0.3)
    try:
        rec("ptrace-same-user", f"unprivileged user {u1} attaches to another (non-descendant) process of {u1}",
            run_as(u1, ["ptrace-pid", str(tgt_same.pid)]), "Yama scope >=1 refuses non-descendants")
        rec("ptrace-other-user", f"unprivileged user {u1} attaches to a process of user {u2}",
            run_as(u1, ["ptrace-pid", str(tgt_other.pid)]), "refused by DAC (uid mismatch) in every mode")
        r, e = ptrace_attach(tgt_other.pid)
        rec("ptrace-root", f"root (CAP_SYS_PTRACE) attaches to a process of user {u2}", {"rc": r, "errno": ename(e)},
            "informational: Yama scope 2 still allows CAP_SYS_PTRACE; only scope 3 refuses root")
    finally:
        for p in (tgt_same, tgt_other):
            p.kill()
            p.wait()
    return out


def probe_bpf(user: str) -> list[dict]:
    ensure_user(user)
    d = run_as(user, ["bpf-load"])
    lvl = read("/proc/sys/kernel/unprivileged_bpf_disabled")
    out = []
    for key, what in (("prog_load", "BPF_PROG_LOAD (socket filter)"), ("map_create", "BPF_MAP_CREATE (array)")):
        v = d.get(key, {"rc": -1, "errno": "HARNESS"})
        e = v.get("errno", "")
        if v.get("rc", -1) >= 0:
            outcome, extra = "allowed", ""
        elif e == "HARNESS" or not e:
            # The helper crashed or printed nothing usable: not a kernel refusal.
            outcome, extra = "error", " Helper failed: " + str(d.get("stderr") or "no output")
        else:
            outcome, extra = "refused", ""
        out.append({"id": f"bpf-unpriv-{key.replace('_', '-')}", "action": f"unprivileged user {user}: bpf({what})",
                    "outcome": outcome, "errno": e, "detail": f"kernel.unprivileged_bpf_disabled={lvl}" + extra})
    return out


def cmd_probe(args: list[str]) -> None:
    opts = dict(zip(args[::2], args[1::2]))
    users = (opts.get("--users") or "tgsuite1,tgsuite2").split(",")
    probes = [probe_module("module-unsigned", opts.get("--module"), "unsigned")]
    if opts.get("--rogue-module"):
        probes.append(probe_module("module-rogue-signed", opts.get("--rogue-module"), "rogue-MOK-signed"))
    probes += [probe_devmem(), probe_msr(), probe_iopl(), probe_kexec_load(), probe_kexec_file_load()]
    probes += probe_ptrace(users[:2])
    probes += probe_bpf(users[0])
    print(json.dumps({"context": context(), "probes": probes}, indent=1))


def cmd_kexec_prepare(args: list[str]) -> None:
    opts = dict(zip(args[::2], args[1::2]))
    k, i = opts.get("--kernel"), opts.get("--initrd")
    if not k or not i:
        k, i = boot_files()
    cmdline = Path(opts["--cmdline-file"]).read_text().strip()
    before = read("/sys/kernel/kexec_loaded")
    r, e = kexec_file_load(k, i, cmdline)
    print(json.dumps({"kernel": k, "initrd": i, "cmdline": cmdline, "rc": r, "errno": ename(e),
                      "kexec_loaded_before": before, "kexec_loaded_after": read("/sys/kernel/kexec_loaded"),
                      "dmesg": dmesg_tail(("kexec", "Lockdown", "PE"))}, indent=1))
    sys.exit(0 if r == 0 else 1)


def cmd_state() -> None:
    log = read(EVENTLOG, binary=True)
    pcrs = {}
    for p in (0, 4, 7, 8, 9, 14):
        v = read(f"/sys/class/tpm/tpm0/pcr-sha256/{p}")
        if v:
            pcrs[str(p)] = v.lower()
    print(json.dumps({"boot_id": read("/proc/sys/kernel/random/boot_id"), "uptime_s": read("/proc/uptime"),
                      "cmdline": read("/proc/cmdline"), "lockdown": read("/sys/kernel/security/lockdown"),
                      "kexec_load_disabled": read("/proc/sys/kernel/kexec_load_disabled"),
                      "tpm_present": Path("/dev/tpm0").exists(), "eventlog_present": log is not None,
                      "eventlog_bytes": len(log) if log else 0,
                      "eventlog_sha256": hashlib.sha256(log).hexdigest() if log else None,
                      "pcr_sha256": pcrs, "kexec_loaded": read("/sys/kernel/kexec_loaded")}, indent=1))


def main() -> None:
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "probe"), sys.argv[2:]
    if cmd == "probe":
        cmd_probe(args)
    elif cmd == "kexec-prepare":
        cmd_kexec_prepare(args)
    elif cmd == "state":
        cmd_state()
    elif cmd == "ptrace-child":
        helper_ptrace_child()
    elif cmd == "ptrace-pid":
        helper_ptrace_pid(int(args[0]))
    elif cmd == "bpf-load":
        helper_bpf_load()
    else:
        sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
