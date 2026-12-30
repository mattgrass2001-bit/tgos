"""Collect the running system's actual security state (no configuration files are consulted).

Sources are kernel interfaces only: securityfs, sysfs, procfs, efivarfs, and the TPM (PCR values via sysfs,
event log via securityfs). Anything unreadable is recorded as unknown rather than guessed.
"""
from __future__ import annotations

import errno
import fcntl
import json
import os
import re
import stat
import struct
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..eventlog import tcg
from ..mode import TPM2_TABLE, TPM_DEVICES, chip_silent
from ..policy import cmdline as kcmd
from ..policy import measured as mbmod
from ..policy.checks import CAP_SYS_RAWIO, PM2_UNITS, EvalContext, RuntimeState
from . import virtsigns

EFI_GLOBAL = "8be4df61-93ca-11d2-aa0d-00e098032b8c"
EVENTLOG = "/sys/kernel/security/tpm0/binary_bios_measurements"
MOK_DIR = "/sys/firmware/efi/mok-variables"
FIRMWARE_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14)
CPU_FLAGS_OF_INTEREST = {"smep", "smap", "umip", "user_shstk", "ibt", "pku", "la57", "sme", "sev", "tme", "hypervisor"}

# --- Round 4: K-9 sysctl drift and PM-2 (D-009; reviews IMG-1, IMG-2, L4) -------------------------------------------
# TGOS's measured sysctls (data/protected-kargs.conf) and what tgos-protected-hardening sets: always read, whatever the
# command line says, so a measured key is never "not reported" because /proc/cmdline differs.
TGOS_SYSCTLS = ("kernel/kexec_load_disabled", "kernel/yama/ptrace_scope", "kernel/kptr_restrict", "kernel/dmesg_restrict",
                "kernel/unprivileged_bpf_disabled", "kernel/perf_event_paranoid", "dev/tty/ldisc_autoload")
MAX_SYSCTLS = 256              # bounds the report: /proc/cmdline holds at most 2047 bytes anyway
MAX_RAWIO_HOLDERS = 64
MAX_RESULT_FILE = 65536
MAX_RESULT_DEPTH = 16          # nesting of the result files' JSON (the image writes 3 levels)
PF_KTHREAD = 0x00200000        # include/linux/sched.h: /proc/<pid>/stat field 9
PM2_SCHEMA = "tgos-pm2-facts/1"
# systemd.unit(5) "Unit File Load Path", system manager, highest priority first. A unit is masked by a symlink to
# /dev/null or an empty file in any of them (systemctl mask: /etc; --runtime: /run/systemd/system; systemd.mask= on the
# kernel command line: systemd-debug-generator's /run/systemd/generator.early).
UNIT_DIRS = ("/etc/systemd/system.control", "/run/systemd/system.control", "/run/systemd/transient",
             "/run/systemd/generator.early", "/etc/systemd/system", "/etc/systemd/system.attached",
             "/run/systemd/system", "/run/systemd/system.attached", "/run/systemd/generator",
             "/usr/local/lib/systemd/system", "/usr/lib/systemd/system", "/run/systemd/generator.late")


def _read(path: str | Path, binary: bool = False):
    try:
        p = Path(path)
        return p.read_bytes() if binary else p.read_text(errors="replace").strip()
    except (OSError, PermissionError):
        return None


def _int(path: str | Path) -> int | None:
    v = _read(path)
    try:
        return int(v) if v is not None else None
    except ValueError:
        return None


def _efivar_u8(name: str, guid: str = EFI_GLOBAL) -> int | None:
    raw = _read(f"/sys/firmware/efi/efivars/{name}-{guid}", binary=True)
    return raw[4] if raw and len(raw) >= 5 else None


def started_by_uefi(root: str = "/") -> bool:
    """The kernel makes this folder at every start by UEFI, whatever the firmware's variables say. Only for the advice of `tgos status` (checks.without_uefi)."""
    return os.path.isdir(os.path.join(root, "sys/firmware/efi"))


def detect_virtualization() -> str:
    """systemd-detect-virt's answer: on bare metal it prints 'none' and exits 1, in a VM or container it prints what it
    found and exits 0. When its detection fails it prints nothing and exits 1 (audit L-4): that, any other output, and a
    program that cannot run all mean "cannot tell", and the CPU's hypervisor flag decides ('unknown-hypervisor', which
    counts as virtual, or 'unknown', which does not: INV-03)."""
    try:
        out = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True, timeout=5)
        answer = out.stdout.strip()
        if answer == "none" or (out.returncode == 0 and answer):
            return answer
    except (OSError, subprocess.SubprocessError):
        pass
    cpuinfo = _read("/proc/cpuinfo") or ""
    return "unknown-hypervisor" if " hypervisor" in cpuinfo else "unknown"


_PCI_ADDRESS = re.compile(r"[0-9a-f]{4,}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")


def iommu_group_identity(group: Path) -> dict:
    """One /sys/kernel/iommu_groups/<n>: its default-domain type and, per device, what IO-1 needs to recognize the
    kernel's AMD APU iGPU identity quirk (review policy-8): vendor/device/class, the upstream bridge (the parent PCI
    device in the sysfs hierarchy, as pci_upstream_bridge(); none on a root bus) and its vendor, the bound driver,
    the IOMMU unit (dmarN = Intel VT-d, ivhdN = AMD-Vi) and the removable/external-facing state."""
    def link_name(p: Path) -> str | None:
        return os.path.basename(os.path.realpath(p)) if os.path.lexists(p) else None

    devices = []
    devdir = group / "devices"
    for entry in sorted(devdir.iterdir()) if devdir.is_dir() else []:
        real = Path(os.path.realpath(entry))
        parent = real.parent
        bridge = parent if _PCI_ADDRESS.fullmatch(parent.name) and (parent / "vendor").exists() else None
        devices.append({"address": entry.name, "vendor": _read(real / "vendor"), "device": _read(real / "device"),
                        "class": _read(real / "class"), "bridge": bridge.name if bridge else None,
                        "bridge_vendor": _read(bridge / "vendor") if bridge else None,
                        "driver": link_name(real / "driver"), "iommu": link_name(real / "iommu"),
                        "removable": _read(real / "removable")})
    return {"group": group.name, "type": _read(group / "type"), "devices": devices}


def collect_runtime(root: str = "/") -> RuntimeState:
    r = lambda p: os.path.join(root, p.lstrip("/"))  # noqa: E731 - allows tests against a fake root
    rt = RuntimeState()
    rt.kernel_release = os.uname().release if root == "/" else (_read(r("/proc/sys/kernel/osrelease")) or "")
    osr = _read(r("/etc/os-release")) or ""
    fields = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', osr, re.M))
    rt.os_id, rt.os_version = fields.get("ID", ""), fields.get("VERSION_ID", "")
    rt.proc_cmdline = _read(r("/proc/cmdline")) or ""
    lock = _read(r("/sys/kernel/security/lockdown"))
    if lock:
        m = re.search(r"\[(\w+)\]", lock)
        rt.lockdown = m.group(1) if m else None
    else:
        rt.errors.append("lockdown LSM state unreadable")
    lsm = _read(r("/sys/kernel/security/lsm"))
    rt.lsm = [x for x in (lsm or "").split(",") if x]
    se = _read(r("/sys/module/module/parameters/sig_enforce"))
    rt.sig_enforce = None if se is None else se.upper().startswith("Y")
    rt.kexec_load_disabled = _int(r("/proc/sys/kernel/kexec_load_disabled"))
    rt.tainted = _int(r("/proc/sys/kernel/tainted"))
    groups = Path(r("/sys/kernel/iommu_groups"))
    if groups.exists():
        gs = [g for g in groups.iterdir() if g.is_dir()]
        rt.iommu_groups = len(gs)
        rt.iommu_domain_types = [t for t in (_read(g / "type") for g in gs) if t]
        try:
            rt.iommu_group_devices = [iommu_group_identity(g) for g in sorted(gs, key=lambda g: (len(g.name), g.name))]
        except OSError as exc:      # no device identity means no AMD iGPU exemption: IO-1 stays strict
            rt.errors.append(f"IOMMU group devices unreadable: {exc}")
    rt.dmar_or_ivrs_present = any(Path(r(f"/sys/firmware/acpi/tables/{t}")).exists() for t in ("DMAR", "IVRS")) \
        if Path(r("/sys/firmware/acpi/tables")).exists() else None
    enforce = _read(r("/sys/fs/selinux/enforce"))
    rt.selinux = None if not Path(r("/sys/fs/selinux")).exists() and not lsm else (
        "enforcing" if enforce == "1" else "permissive" if enforce == "0" else "disabled")
    rt.ptrace_scope = _int(r("/proc/sys/kernel/yama/ptrace_scope"))
    rt.unprivileged_bpf_disabled = _int(r("/proc/sys/kernel/unprivileged_bpf_disabled"))
    rt.kptr_restrict = _int(r("/proc/sys/kernel/kptr_restrict"))
    rt.perf_event_paranoid = _int(r("/proc/sys/kernel/perf_event_paranoid"))
    rt.randomize_va_space = _int(r("/proc/sys/kernel/randomize_va_space"))
    if root == "/":
        rt.secure_boot_efivar = _efivar_u8("SecureBoot")
        rt.setup_mode_efivar = _efivar_u8("SetupMode")
    rt.tpm_present = Path(r("/sys/class/tpm/tpm0")).exists()
    rt.tpm_version = _int(r("/sys/class/tpm/tpm0/tpm_version_major"))
    rt.tpm_silent = chip_silent(Path(r(str(TPM2_TABLE))), Path(r(str(TPM_DEVICES))))
    rt.eventlog_present = Path(r(EVENTLOG)).exists()
    rt.virtualization = detect_virtualization() if root == "/" else "unknown"
    rt.virtual_signs = virtsigns.look() if root == "/" else None
    cpuinfo = _read(r("/proc/cpuinfo")) or ""
    m = re.search(r"^vendor_id\s*:\s*(\S+)", cpuinfo, re.M)
    rt.cpu_vendor = m.group(1) if m else ""
    m = re.search(r"^flags\s*:\s*(.*)$", cpuinfo, re.M)
    rt.cpu_flags = sorted(set(m.group(1).split()) & CPU_FLAGS_OF_INTEREST) if m else []
    rt.chassis_type = _int(r("/sys/class/dmi/id/chassis_type"))
    # Round 4 (IMG-2): the remaining measured / hardening sysctls, and the running value of every sysctl the command
    # line sets (K-9 reports drift; PM-2 fails on it on protected boots).
    rt.dmesg_restrict = _int(r("/proc/sys/kernel/dmesg_restrict"))
    rt.ldisc_autoload = _int(r("/proc/sys/dev/tty/ldisc_autoload"))
    raw_cmdline = _read(r("/proc/cmdline"), binary=True) or b""
    rt.sysctl_values = collect_sysctl_values(raw_cmdline, root)
    # PM-2 facts only when the running kernel claims a protected boot (the same broad reading as
    # KernelCmdline.protected); elsewhere they are irrelevant, and a remote report would list every root process.
    if kcmd.parse(raw_cmdline, strip_image=False).protected:
        rt.protected_enforcement = collect_protected_enforcement(root)
    return rt


def collect_sysctl_values(raw_cmdline: bytes, root: str = "/") -> dict[str, str | None]:
    """{sysctl path: running value (stripped) or None if unreadable} for TGOS_SYSCTLS and every sysctl.* word of the
    running kernel's command line. Paths come from kcmd.sysctl_path(), which never returns an absolute path or a '..'
    component (IMG-3), so every read stays below /proc/sys."""
    r = lambda p: os.path.join(root, p.lstrip("/"))  # noqa: E731
    paths = list(TGOS_SYSCTLS)
    paths += [p for p in kcmd.sysctl_assignments(kcmd.parse(raw_cmdline, strip_image=False)) if p not in paths]
    out: dict[str, str | None] = {}
    for p in paths[:MAX_SYSCTLS]:
        if p.startswith("/") or ".." in p.split("/"):     # defense in depth: sysctl_path() never yields these
            continue
        out[p] = _read(r("/proc/sys/" + p))
    return out


def _json_file(path: str) -> tuple[dict | None, str | None]:
    """(object, None) for a JSON object file; (None, None) if absent; (None, why) if unreadable or not one."""
    p = Path(path)
    try:
        if not p.exists():
            return None, None
        data = p.read_bytes()
    except OSError as exc:
        return None, f"cannot read: {exc}"
    if len(data) > MAX_RESULT_FILE:
        return None, f"larger than {MAX_RESULT_FILE} bytes"
    try:
        doc = json.loads(data)
    except (ValueError, RecursionError) as exc:          # junk must never abort `tgos status` (review DV-R05)
        return None, f"not valid JSON: {exc}"
    if not isinstance(doc, dict):
        return None, "not a JSON object"
    level = [doc]                                         # deeper than any reader's recursion could follow: refused
    for _ in range(MAX_RESULT_DEPTH):
        level = [v for x in level for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ())]
        if not level:
            return doc, None
    return None, f"nested deeper than {MAX_RESULT_DEPTH} levels"


def _status_fields(text: str | None) -> dict[str, str]:
    out = {}
    for line in (text or "").splitlines():
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip()] = value.strip()
    return out


def _has_cap(mask: str | None, bit: int = CAP_SYS_RAWIO) -> bool:
    try:
        return bool((int(mask or "", 16) >> bit) & 1)
    except ValueError:
        return False


def _is_kernel_thread(stat: str) -> bool | None:
    """PF_KTHREAD from /proc/<pid>/stat (field 9, counted after the parenthesized comm); None if unparseable."""
    try:
        return bool(int(stat.rsplit(")", 1)[1].split()[6]) & PF_KTHREAD)
    except (IndexError, ValueError):
        return None


def _starttime(stat: str) -> int | None:
    """/proc/<pid>/stat field 22 (clock ticks after boot): with the pid it identifies a process across PID reuse, as in
    tgos-protected-hardening's rawio_holders."""
    try:
        return int(stat.rsplit(")", 1)[1].split()[19])
    except (IndexError, ValueError):
        return None


def rawio_holders(root: str = "/", *, uncapped: bool = False) -> tuple[list[dict] | None, int, str | None]:
    """Live processes that can still use CAP_SYS_RAWIO in the INITIAL user namespace (review L4): any task of the
    process has bit 17 in CapInh/CapPrm/CapEff/CapBnd/CapAmb. After tgos-protected-hardening's drop no process PID 1 or
    the kernel's usermode helper starts can get it, so a holder predates the drop (or descends from such a process).

    Excluded: kernel threads (PF_KTHREAD), and tasks in another user namespace - a new user namespace starts with a
    full capability set, but cap_capable() never grants it in an ancestor namespace, and the IOMMU type write checks
    the initial one (an unprivileged `unshare -U` or a sandbox would otherwise look like a holder). A task whose
    namespace cannot be read counts (fail closed), unless it has ended meanwhile: ENOENT or ESRCH and no /proc entry
    anymore (audit L-3). Returns (holders, total, error); holders is capped at
    MAX_RAWIO_HOLDERS (the report), unless `uncapped` (the dashboard helper's wait, which reports none of them)."""
    r = lambda p: os.path.join(root, p.lstrip("/"))  # noqa: E731
    try:
        init_ns = os.readlink(r("/proc/1/ns/user"))
    except OSError as exc:
        return None, 0, f"cannot read /proc/1/ns/user: {exc}"
    try:
        pids = sorted((p for p in Path(r("/proc")).iterdir() if p.name.isdigit()), key=lambda p: int(p.name))
    except OSError as exc:
        return None, 0, f"cannot list /proc: {exc}"
    holders, total = [], 0
    for proc in pids:
        stat = _read(proc / "stat")
        if stat is None:                       # exited meanwhile
            continue
        if _is_kernel_thread(stat):
            continue
        try:
            tasks = [t for t in (proc / "task").iterdir() if t.name.isdigit()]
        except OSError:
            tasks = []
        sets, comm, nses = set(), "", set()
        for task in tasks or [proc]:
            fields = _status_fields(_read(task / "status"))
            hit = [n for n in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb") if _has_cap(fields.get(n))]
            if not hit:
                continue
            try:
                ns = os.readlink(task / "ns" / "user")
            except OSError as exc:
                if exc.errno in (errno.ENOENT, errno.ESRCH) and not os.path.lexists(task):
                    continue                   # the task ended after its status was read: it holds nothing (audit L-3)
                ns = "unreadable"
            if ns == init_ns or ns == "unreadable":
                sets.update(hit)
                nses.add(ns)
                comm = comm or fields.get("Name", "")
        if sets:
            total += 1
            if uncapped or len(holders) < MAX_RAWIO_HOLDERS:
                holders.append({"pid": int(proc.name), "comm": comm, "starttime": _starttime(stat),
                                "sets": [n for n in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb") if n in sets],
                                "user_ns": sorted(nses)[0] if len(nses) == 1 else sorted(nses)})
    return holders, total, None


def _mask_files(root: str, unit: str) -> list[str]:
    out = []
    for d in UNIT_DIRS:
        p = Path(os.path.join(root, d.lstrip("/"))) / unit
        try:
            if p.is_symlink():
                if os.readlink(p) == "/dev/null" or (root == "/" and os.path.realpath(p) == "/dev/null"):
                    out.append(f"{d}/{unit} -> /dev/null")
            elif p.is_file() and p.stat().st_size == 0:
                out.append(f"{d}/{unit} (empty file)")
        except OSError:
            continue
    return out


def systemctl_states(units: tuple[str, ...], **more: str) -> tuple[dict | None, str | None]:
    """What systemd says about UNITS. MORE: other properties, and their names here."""
    names = {"LoadState": "load_state", "ActiveState": "active_state", "SubState": "sub_state", "Result": "result", "UnitFileState": "unit_file_state"} | more
    try:
        p = subprocess.run(["systemctl", "show", "--no-pager", "--property=" + ",".join(names), *units],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"systemctl unavailable: {exc}"
    if p.returncode != 0:
        return None, f"systemctl show failed: {p.stderr.strip()[:200]}"
    blocks = [b for b in p.stdout.strip().split("\n\n")]
    if len(blocks) != len(units):
        return None, "systemctl show returned an unexpected number of units"
    return {u: {names[k]: v for k, _, v in (line.partition("=") for line in b.splitlines()) if k in names}
            for u, b in zip(units, blocks)}, None


def system_starting() -> bool:
    """Whether systemd is still starting the system. That can take minutes: with a slow disk, or when the passphrase of an encrypted one is typed late. Without an answer: yes,
    so that nothing counts as missing that may only be late."""
    try:
        p = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return True
    return p.stdout.strip() in ("initializing", "starting")


def collect_protected_enforcement(root: str = "/") -> dict:
    """PM-2's raw facts (schema tgos-pm2-facts/1); tgos.policy.checks.pm2_findings() judges them, locally or - sent
    by the agent inside RuntimeState - as attester-reported facts in the verifier."""
    r = lambda p: os.path.join(root, p.lstrip("/"))  # noqa: E731
    rec: dict = {"schema": PM2_SCHEMA, "boot_id": _read(r("/proc/sys/kernel/random/boot_id")) or None}
    rec["hardening"], rec["hardening_error"] = _json_file(r("/run/tgos/protected-hardening.json"))
    rec["sysctl"], rec["sysctl_error"] = _json_file(r("/run/tgos/protected-sysctl.json"))
    rec["pid1_capbnd"] = _status_fields(_read(r("/proc/1/status"))).get("CapBnd")
    rec["usermodehelper_bset"] = _read(r("/proc/sys/kernel/usermodehelper/bset"))
    rec["rawio_holders"], rec["rawio_holders_total"], rec["rawio_scan_error"] = rawio_holders(root)
    units = {u: {"mask_files": _mask_files(root, u)} for u in PM2_UNITS}
    rec["units_error"] = None
    if root == "/":                     # systemd's own view adds failures (masked by other means, failed); optional
        states, rec["units_error"] = systemctl_states(PM2_UNITS)
        for u, st in (states or {}).items():
            units[u].update(st)
    rec["units"] = units
    return rec


PCR_DIR = "/sys/class/tpm/tpm0"
PCR_TRIES = 4                 # a TPM that is busy (its self-test after a start, another program's key generation) answers later
PCR_WAIT = 0.5                # seconds between two tries


def read_pcrs_sysfs(bank: str = "sha256", pcrs=range(24)) -> dict[int, bytes]:
    """PCR values straight from the TPM driver (Linux >= 5.12 exposes /sys/class/tpm/tpm0/pcr-<bank>/<n>). One that cannot be read is
    asked for again, PCR_TRIES times in all; without a TPM, or without this bank, there is nothing to wait for."""
    folder = f"{PCR_DIR}/pcr-{bank}"
    out = {}
    for attempt in range(PCR_TRIES):
        for p in pcrs:
            v = None if p in out else _read(f"{folder}/{p}")
            if v:
                out[p] = bytes.fromhex(v)
        if len(out) == len(pcrs) or not os.path.isdir(folder):
            break
        if attempt < PCR_TRIES - 1:
            time.sleep(PCR_WAIT)
    return out


@dataclass
class LocalMeasuredBoot:
    measured: mbmod.MeasuredBoot | None = None
    context: EvalContext = field(default_factory=EvalContext)
    pcrs: dict[int, bytes] = field(default_factory=dict)


def tpm_answers(local: LocalMeasuredBoot) -> bool:
    """Whether this status check heard from the TPM. The PCRs were read only when there is an event log that can be read; otherwise one is
    read here. Where the driver shows no SHA-256 PCRs, its entry for the TPM decides (it goes when the driver loses the chip)."""
    if local.measured is not None:
        return bool(local.pcrs)
    if os.path.isdir(f"{PCR_DIR}/pcr-sha256"):
        return bool(read_pcrs_sysfs(pcrs=range(1)))
    return os.path.isdir(PCR_DIR)


SEAL_DAYS = 3                  # so long a version may wait for tgos-verity-migrate on a PC that is switched on now and then for a moment
FS_IOC_MEASURE_VERITY = 0xC0046686                                           # linux/fsverity.h
_OSTREE_ARG = re.compile(r"(?:^|\s)ostree=(/ostree/boot\.[01](?:\.[01])?/[^/\s]+/[0-9a-f]{64}/[0-9]+)(?=\s|$)")


def _can_be_sealed(path: Path) -> bool:
    """Does the file system of this file have fs-verity? Then the kernel gives the file's digest, or says that this file has none (ENODATA)."""
    try:
        with open(path, "rb") as f:
            fcntl.ioctl(f, FS_IOC_MEASURE_VERITY, bytearray(struct.pack("=HH", 0, 64) + bytes(64)), True)
    except OSError as exc:
        return exc.errno == errno.ENODATA
    return True


def seal_is_coming(root: str = "/", now: float | None = None, possible=_can_be_sealed) -> bool:
    """This start mounted files without fs-verity (K-11). Is that TGOS's normal way with a new installation (D-383)? tgos-verity-migrate marks a version that it has sealed
    (the sticky bit of its .ostree.cfs) and says in /run what it did in this start. Yes, when it has sealed the running version in this start, so that the next one uses the seal, or when
    it has not come to it yet. No, when the version was sealed before this start, which did not use it, when a run ended and left it without, when the file system has no
    fs-verity, and when the version has waited longer than SEAL_DAYS: then something is in the way."""
    base = Path(root)
    arg = _OSTREE_ARG.search(_read(base / "proc/cmdline") or "")
    if arg is None:
        return False
    version = Path(os.path.realpath(base / "sysroot" / arg[1].lstrip("/")))
    told = (_read(base / "run/tgos-verity") or "").splitlines()
    try:
        st = os.stat(version / ".ostree.cfs")
    except OSError:
        return False
    if st.st_mode & stat.S_ISVTX:
        return f"sealed {version.name}" in told
    age = (time.time() if now is None else now) - st.st_ctime
    return f"left {version.name}" not in told and 0 <= age < SEAL_DAYS * 86400 and possible(version / ".ostree.cfs")


def built_in_drivers(path: str | Path | None = None) -> list[str] | None:
    """The drivers that are part of the running kernel itself, by the names that /proc/modules would use: no list of blocked drivers stops one, and none of them ever stands in
    /proc/modules. None: the list of the kernel's package could not be read."""
    text = _read(path or f"/usr/lib/modules/{os.uname().release}/modules.builtin")
    return None if not text else sorted({line.rpartition("/")[2].partition(".")[0].replace("-", "_") for line in text.splitlines()})


def kept_drivers(built_in: list[str] | None, path: str | Path = "/run/modprobe.d/00-tgos-module-blacklist.conf", modules: str | Path = "/proc/modules") -> list[str]:
    """The drivers that the initrd's tgos-keep-blacklist told modprobe to refuse on this start (KI-553), without any that is loaded all the same or part of the kernel (`built_in`)."""
    told, running = set((_read(path) or "").splitlines()), _read(modules)
    if running is None or built_in is None:                               # then nothing shows which ones work all the same
        return []
    loaded = {line.split(" ")[0] for line in running.splitlines()} | set(built_in)
    return sorted(n for n in (line.removeprefix("blacklist ") for line in told) if f"install {n} /usr/bin/false" in told and n not in loaded)


def collect_local_measured_boot(eventlog_path: str = EVENTLOG, ima_path: str | None = None) -> LocalMeasuredBoot:
    """Parse the firmware event log and bind it to the local TPM's PCRs (local integrity, not remote attestation).
    `ima_path`: IMA binary measurement list for the boot_aggregate seal (default: securityfs)."""
    from ..eventlog import ima as imamod

    out = LocalMeasuredBoot(context=EvalContext(mode="local"))
    raw = _read(eventlog_path, binary=True)
    if not raw:
        out.context.log_bound = False
        out.context.log_detail = "Event log unreadable (run as root) or not provided by firmware."
        return out
    try:
        log = tcg.parse(raw)
        replayed = log.replay("sha256")
    except (tcg.EventLogError, ValueError, IndexError, struct.error) as exc:  # truncated, SHA-1-only, ... (agent-9)
        out.context.log_bound = False
        out.context.log_detail = f"Event log malformed or without a SHA-256 bank: {exc}"
        return out
    out.pcrs = read_pcrs_sysfs("sha256")
    # K-11 (D-121): PCR 11 as the TPM holds it, then systemd's log, which only grows (read after the PCR).
    from ..eventlog import systemd_log
    out.context.pcr11 = out.pcrs.get(11)
    out.context.pcr11_detail = "" if out.context.pcr11 is not None else "PCR 11 could not be read from the TPM"
    out.context.pcr11_log = systemd_log.read()
    out.context.seal_coming = seal_is_coming()                            # K-11's words on the dashboard (D-383)
    from ..policy import settings
    out.context.changed_settings = settings.names()                       # K-14 (D-335): only here, never sent
    from .. import bootentries
    out.context.own_words = bootentries.own_words()                       # PM-1 (KI-552): the running version's list, never sent
    out.context.built_in = built_in_drivers()                             # K-6 (KI-553): only here, never sent
    out.context.kept_drivers = kept_drivers(out.context.built_in)
    bound = {p for p in FIRMWARE_PCRS if p in out.pcrs and replayed.get(p) == out.pcrs[p]}
    out.measured = mbmod.interpret(log, bound_pcrs=bound)
    mismatched = [p for p in FIRMWARE_PCRS if p in out.pcrs and replayed.get(p) != out.pcrs[p]]
    missing = [p for p in FIRMWARE_PCRS if p not in out.pcrs]
    out.context.log_bound = not mismatched and not missing
    # D-107: a log that replays every PCR the policy reads but not all of FIRMWARE_PCRS (a firmware that leaves events
    # out of its log, review HW-1). MB-1 still fails; the seal below is then checked against the TPM's own PCR 0-9.
    if mismatched and not missing and set(mbmod.POLICY_PCRS) <= bound:
        out.context.log_gap = tuple(mismatched)
    out.context.log_detail = ("Event log replay equals the TPM's PCR " + ",".join(map(str, FIRMWARE_PCRS)) + " (SHA-256)."
                              if out.context.log_bound else
                              "The TPM gave no PCR value at all, so the event log cannot be compared with it. Either the TPM "
                              "does not answer, or its driver found none." if not out.pcrs else
                              f"Replay mismatch in PCR {mismatched}; unreadable PCR {missing}.")
    mok = {n: _read(f"{MOK_DIR}/{n}", binary=True) for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}
    mok = {k: v for k, v in mok.items() if v is not None}
    out.context.mok_variables = mok
    out.context.mok_binding = mbmod.bind_mok_variables(out.measured, mok)
    # IMA boot_aggregate seal against the local PCR 10 (review eventlog-1/policy-2). The PCRs were read above, before
    # the measurement list, which only grows: the bound part is the shortest prefix whose replay equals PCR 10.
    raw_ima = _read(ima_path or imamod.MEASUREMENTS, binary=True)
    if raw_ima is None:
        seal = imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "IMA measurement list unreadable (run as root) or IMA disabled.")
    elif imamod.IMA_PCR not in out.pcrs:
        seal = imamod.BootSeal(imamod.SEAL_MISSING, "PCR 10 unreadable, so the IMA measurement list cannot be bound.")
    else:
        try:
            ima_log = imamod.parse(raw_ima)
        except imamod.ImaLogError as exc:
            seal = imamod.BootSeal(imamod.SEAL_MISSING, f"IMA measurement list rejected: {exc}")
        else:
            seal = imamod.check_boot_aggregate(ima_log, ima_log.bound_prefix(out.pcrs[imamod.IMA_PCR]), log,
                                               tpm_pcrs=out.pcrs if out.context.log_gap else None)
    out.context.boot_seal, out.context.boot_seal_detail = seal.state, seal.detail
    out.context.ima_entries = seal.entries if seal.state == imamod.SEAL_OK and seal.entries else None   # K-12
    return out
