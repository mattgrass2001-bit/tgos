"""What the harness records about the machine, and only what it may record.

A comparison of two runs is only worth something when everything else is the same, so every group of runs stores a
fingerprint of the setup (kernel, image version, CPU governor, GPU driver, power profile, kernel parameters that
matter, and so on) and `compare` refuses to judge two groups whose fingerprints differ without a declared reason.

The repository is public. Nothing here may record a host name, a user name, a home path, a machine id, a MAC
address, a serial number, a disk id or a UUID. The kernel command line is filtered (words that name a disk or a
deployment are dropped; its hash is kept so that two different lines never look the same), and free text taken from
a game's output goes through `scrub`.

Every reader takes its roots as arguments so that tests can point it at a made-up /proc and /sys.
"""
from __future__ import annotations

import getpass
import hashlib
import os
import re
import socket
import subprocess
from pathlib import Path

SCHEMA = "tgos-gameperf/1"

# Only kernel parameters on this list are written out (they are the ones that change how a game runs). Everything else
# on the line (root=, ostree=, disk ids, a sandbox's own options, a word nobody listed) stays out of the file; the hash
# of the whole line is kept, so a changed line is still seen as changed.
_KEEP_WORD = re.compile(
    r"^(tgos\.|amdgpu\.|amdgpu_|nvidia|nouveau\.|i915\.|xe\.|radeon\.|amd_|intel_|iommu|mitigations|nowatchdog|"
    r"nmi_watchdog|split_lock_detect|quiet$|rhgb$|splash$|preempt|threadirqs|pcie_|processor\.|cpufreq\.|"
    r"transparent_hugepage|hugepages|nohz|isolcpus|rcu|mem_sleep_default|video=|drm\.|nvme_core\.|usbcore\.|"
    r"module_blacklist|modprobe\.blacklist|selinux|enforcing|lockdown|lsm=|swiotlb|pci=|acpi|nomodeset|psi=|"
    r"zswap\.|zram|numa_balancing|kvm|vfio)")
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_MAC = re.compile(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", re.I)
# a folder name: anything up to a slash, white space or a colon, but not ending in a quote, a comma, a semicolon, a
# bracket or a full stop, so that the punctuation after a path stays and a name with such a character inside goes whole
# (E-128)
_NAME = r"[^/\s:]*[^/\s:'\",;()\[\]<>.]"
_HOME = re.compile(r"(/var/home|/home|/Users)/" + _NAME)
_MEDIA = re.compile(r"(/run/media|/media)/[^/\s:]+")
_GENERIC_NAMES = {"root", "user", "admin", "default", "guest", "localhost", "localhost.localdomain", "fedora", "ubuntu"}
_SOFT_GPU = re.compile(r"llvmpipe|lavapipe|softpipe|swrast|software", re.I)


def _home_pattern() -> re.Pattern:
    """HOME, its resolved form and the usual home folders, in one pattern for one pass from left to right (E-128).
    On TGOS (Fedora Atomic) /home is a link to /var/home: HOME says /home/NAME, a resolved path says /var/home/NAME.
    At each place HOME itself is tried before the general pattern, so that a HOME below /home/GROUP/NAME goes whole;
    and a path is replaced only from where it starts, so that /home/NAME inside /var/home/NAME cannot leave "/var~".
    Two passes did both wrong, one or the other, depending on their order. HOME takes the rest of a name that goes on
    after it (HOME-games, HOME.old), but not a full stop that ends a sentence. The longer form goes first: a HOME whose
    resolved form is its own parent must go whole."""
    home = os.path.expanduser("~")
    exact = sorted({h.rstrip("/") for h in (home, os.path.realpath(home)) if h and len(h.rstrip("/")) > 1},
                   key=lambda h: (-len(h), h))
    alts = [re.escape(h) + r"(?:[\w.-]*[\w-])?" for h in exact] + [_HOME.pattern]
    return re.compile("|".join(f"(?:{a})" for a in alts))


def scrub(text: str) -> str:
    """Remove what must not reach a public repository from text a program printed."""
    text = _home_pattern().sub("~", text)
    text = _MEDIA.sub(r"\1/<user>", text)
    text = _MAC.sub("<mac>", _UUID.sub("<uuid>", text))
    text = re.sub(r"\b(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}\b", "<mac>", text)
    for what, name in (("<user>", _own_user()), ("<host>", _own_host())):
        if name and len(name) >= 3 and name.lower() not in _GENERIC_NAMES:
            text = re.sub(rf"(?<![A-Za-z0-9_.-]){re.escape(name)}(?![A-Za-z0-9_-])", what, text)
    return text


def _own_user() -> str | None:
    try:
        return os.environ.get("USER") or os.environ.get("LOGNAME") or getpass.getuser()
    except (KeyError, OSError):
        return None


def _own_host() -> str | None:
    try:
        return socket.gethostname().split(".")[0]
    except OSError:
        return None


def _read(path: str | Path) -> str | None:
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return None


def _run(cmd: list[str], timeout: float = 10, any_rc: bool = False) -> str | None:
    """Standard output of a command, or None. A command that failed gives None, unless any_rc: some programs answer
    with a non-zero status (systemd-detect-virt prints 'none' and exits 1 on a real machine, `systemctl
    is-system-running` prints 'degraded' and exits 1)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = p.stdout.strip()
    return out if (p.returncode == 0 or any_rc) and out else None


def filter_cmdline(cmdline: str) -> dict:
    words = cmdline.split()
    kept = [w for w in words if _KEEP_WORD.match(w) and not _UUID.search(w)]
    marker = [w.split("=", 1)[1] for w in words if w.startswith("tgos.mode=")]
    return {"cmdline": " ".join(kept), "cmdline_sha256": hashlib.sha256(cmdline.encode()).hexdigest()[:12],
            "tgos_mode": marker[-1] if marker else None}


def parse_os_release(text: str) -> dict:
    out = {}
    for ln in text.splitlines():
        k, eq, v = ln.partition("=")
        if eq:
            out[k.strip()] = v.strip().strip('"')
    return out


def memory_limit(cgroup_root: str = "/sys/fs/cgroup", proc_cgroup: str = "/proc/self/cgroup") -> int | None:
    """The tightest memory.max between this process's cgroup and the root (cgroup v2), or None when there is none
    or the hierarchy is not v2. A lab container capped from outside shows up here."""
    text = _read(proc_cgroup)
    if not text:
        return None
    rel = next((ln[3:] for ln in text.splitlines() if ln.startswith("0::")), None)
    if rel is None:
        return None
    root = Path(cgroup_root)
    path = root / rel.lstrip("/")
    limits: list[int] = []
    for _ in range(64):
        v = _read(path / "memory.max")
        if v and v.isdigit():
            limits.append(int(v))
        if path == root or path == path.parent:
            break
        path = path.parent
    return min(limits) if limits else None


def collect_setup(*, proc: str = "/proc", sys_root: str = "/sys", etc: str = "/etc", run=_run,
                  cgroup_root: str = "/sys/fs/cgroup") -> dict:
    proc, sys_root, etc = Path(proc), Path(sys_root), Path(etc)
    s: dict = {}
    osr = parse_os_release(_read(etc / "os-release") or "")
    s["os"] = osr.get("PRETTY_NAME")
    s["os_image_version"] = osr.get("IMAGE_VERSION") or osr.get("OSTREE_VERSION") or osr.get("BUILD_ID")
    s["kernel_release"] = _read(proc / "sys/kernel/osrelease")
    cmd = filter_cmdline(_read(proc / "cmdline") or "")
    s.update(cmd)

    cpuinfo = _read(proc / "cpuinfo") or ""
    model = re.search(r"^(?:model name|Model|Hardware)\s*:\s*(.+)$", cpuinfo, re.M)
    s["cpu_model"] = model.group(1).strip() if model else None
    s["cpu_threads"] = len(re.findall(r"^processor\s*:", cpuinfo, re.M)) or None
    cf = sys_root / "devices/system/cpu/cpu0/cpufreq"
    s["cpu_governor"] = _read(cf / "scaling_governor")
    s["cpu_scaling_driver"] = _read(cf / "scaling_driver")
    s["cpu_epp"] = _read(cf / "energy_performance_preference")
    s["cpu_boost"] = _read(sys_root / "devices/system/cpu/cpufreq/boost")
    s["intel_no_turbo"] = _read(sys_root / "devices/system/cpu/intel_pstate/no_turbo")

    gpus = []
    for card in sorted((sys_root / "class/drm").glob("card[0-9]*")):
        if not re.fullmatch(r"card\d+", card.name):
            continue
        dev = card / "device"
        vendor, devid = _read(dev / "vendor"), _read(dev / "device")
        drv = (dev / "driver").resolve().name if (dev / "driver").exists() else None
        if vendor and devid:
            gpus.append(f"{vendor[2:]}:{devid[2:]} {drv or '?'}")
    s["gpus"] = gpus

    mem = _read(proc / "meminfo") or ""
    for key, name in (("MemTotal", "mem_total_kib"), ("SwapTotal", "swap_total_kib"), ("MemAvailable", "mem_available_kib")):
        m = re.search(rf"^{key}:\s+(\d+)", mem, re.M)
        s[name] = int(m.group(1)) if m else None
    la = (_read(proc / "loadavg") or "").split()
    s["loadavg_1m"] = float(la[0]) if la else None
    s["ambient_memory_limit_bytes"] = memory_limit(cgroup_root, str(proc / "self/cgroup"))

    s["power_profile"] = run(["powerprofilesctl", "get"])
    if s["power_profile"] is None:
        tuned = run(["tuned-adm", "active"])
        s["power_profile"] = ("tuned:" + tuned.split(":")[-1].strip()) if tuned else None
    batt = None
    for ps in sorted((sys_root / "class/power_supply").glob("*")):
        t = _read(ps / "type")
        if t == "Battery":
            batt = (batt or False) or (_read(ps / "status") == "Discharging")
    s["on_battery"] = batt

    virt = run(["systemd-detect-virt"], any_rc=True)
    s["virtualization"] = virt if virt and re.fullmatch(r"[a-z0-9-]+", virt) else None
    # settings that change how a game runs and that two groups must share; the list is fixed (anything else that was
    # changed by hand goes into --setting)
    s["sysctl"] = {k: _read(proc / "sys" / k.replace(".", "/")) for k in (
        "vm.swappiness", "vm.max_map_count", "vm.compaction_proactiveness", "vm.page_lock_unfairness", "kernel.split_lock_mitigate",
        "kernel.numa_balancing", "kernel.sched_autogroup_enabled", "kernel.sched_child_runs_first")}
    s["sysctl"] = {k: v for k, v in s["sysctl"].items() if v is not None}
    s["transparent_hugepage"] = _read(sys_root / "kernel/mm/transparent_hugepage/enabled")
    s["sched_ext"] = _read(sys_root / "kernel/sched_ext/state")
    s["zram_devices"] = len(list((sys_root / "block").glob("zram[0-9]*"))) if (sys_root / "block").is_dir() else None
    return s


def level_of(setup: dict, mangohud_system: dict | None = None) -> dict:
    """PHYSICAL / VIRTUAL / UNKNOWN as the project defines them (docs/status.md), and whether the picture was drawn by
    the CPU. The harness decides this itself; the person who runs it does not get to choose."""
    names = " ".join(str((mangohud_system or {}).get(k, "")) for k in ("gpu", "driver", "raw_line"))
    named = bool(_SOFT_GPU.search(names))
    if not setup:           # a log analysed away from the machine that made it: nothing is known about the machine
        return {"level": "UNKNOWN", "software_rendered": named,
                "software_rendered_reason": "MangoHud names a software renderer" if named else None}
    virt = setup.get("virtualization")
    lvl = "PHYSICAL" if virt == "none" else ("VIRTUAL" if virt else "UNKNOWN")
    why = []
    if named:
        why.append("MangoHud names a software renderer")
    if not setup.get("gpus"):
        why.append("no graphics card under /sys/class/drm")
    return {"level": lvl, "software_rendered": bool(why), "software_rendered_reason": "; ".join(why) or None}
