"""Machines the bench can drive.

  vm:NAME          a TGOS lab VM (run the bench as root inside the tgos-lab distro): SSH via lab/vm-ssh.sh,
                   serial console log, power cycling via lab/vm-stop.sh / lab/vm-start.sh. Results are VIRTUAL.
  ssh:USER@HOST[:PORT]   a physical (or any) machine reachable by SSH key, user with passwordless sudo for the bench
                   (e.g. a sudoers drop-in limited to the bench session). Reboots via `sudo systemctl reboot`.
  local            the machine running the bench. No reboot-based areas (boot cycles, mode switching).
"""
from __future__ import annotations

import io
import os
import shlex
import subprocess
import tarfile
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
REPO = BENCH.parent
REMOTE_DIR = "tgos-bench"


def _run(argv: list[str], timeout: float, input: bytes | None = None) -> dict:
    t0 = time.monotonic()
    try:
        p = subprocess.run(argv, input=input, capture_output=True, timeout=timeout)
        return {"rc": p.returncode, "out": p.stdout.decode(errors="replace"), "err": p.stderr.decode(errors="replace"),
                "seconds": round(time.monotonic() - t0, 3)}
    except subprocess.TimeoutExpired as ex:
        return {"rc": 124, "out": (ex.stdout or b"").decode(errors="replace"),
                "err": (ex.stderr or b"").decode(errors="replace") + f"\n[timeout {timeout}s]",
                "seconds": round(time.monotonic() - t0, 3)}


PUSHED = ("bench/guest", "bench/dx", "bench/update_reliability.sh", "data/protected-kargs.conf")
TEXT_SUFFIXES = {".py", ".sh", ".c", ".h", ".conf", ".toml", ".yaml", ".md", ".txt"}


def pushed_files() -> list[Path]:
    out: list[Path] = []
    for rel in PUSHED:
        p = REPO / rel
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            out += sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts)
    return out


def bench_tarball() -> bytes:
    """bench/guest + bench/dx + the canonical protected kargs, as a tar stream for the target's ~/tgos-bench.

    Text files are shipped with LF line endings whatever the checkout has: a CRLF copy of bench/guest/mode.sh
    (edited on Windows) failed on its first `set -o pipefail` line, the one-shot mode selection silently did
    nothing, and a whole run measured General mode under the Protected label (lab finding M7)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for f in pushed_files():
            data = f.read_bytes()
            if f.suffix in TEXT_SUFFIXES:
                data = data.replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo(f.relative_to(REPO).as_posix())
            ti.size = len(data)
            ti.mode = 0o755 if f.suffix in (".sh", ".py") else 0o644
            ti.mtime = int(f.stat().st_mtime)
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


class Target:
    kind = "local"
    name = "local"
    can_reboot = False
    has_serial = False
    net_peer_host = "127.0.0.1"

    def sh(self, cmd: str, timeout: float = 600, sudo: bool = False, input: bytes | None = None) -> dict:
        raise NotImplementedError

    def push_bench(self) -> dict:
        data = bench_tarball()
        return self.sh(f"rm -rf ~/{REMOTE_DIR} && mkdir -p ~/{REMOTE_DIR} && tar -C ~/{REMOTE_DIR} -xmf -",
                       timeout=120, input=data)

    def guest(self, script: str, args: str = "", sudo: bool = False, timeout: float = 900) -> dict:
        cmd = f"python3 ~/{REMOTE_DIR}/bench/guest/{script} {args}"
        if sudo:
            cmd = f"sudo -n {cmd}"
        return self.sh(cmd, timeout=timeout)

    def alive(self) -> bool:
        return self.sh("true", timeout=15)["rc"] == 0

    # reboot handling -------------------------------------------------------------------------------------------
    def reboot(self, up_timeout: float = 300) -> dict:
        if not self.can_reboot:
            raise RuntimeError(f"target {self.name} cannot be rebooted by the bench")
        boot_id = self.sh("cat /proc/sys/kernel/random/boot_id", timeout=20)["out"].strip()
        t0 = time.monotonic()
        self.sh("sudo -n systemctl reboot", timeout=20)
        down = None
        while time.monotonic() - t0 < 120:
            r = self.sh("cat /proc/sys/kernel/random/boot_id", timeout=8)
            if r["rc"] != 0 or r["out"].strip() != boot_id:
                down = time.monotonic() - t0
                break
            time.sleep(0.5)
        up = None
        while time.monotonic() - t0 < up_timeout:
            r = self.sh("cat /proc/sys/kernel/random/boot_id", timeout=8)
            if r["rc"] == 0 and r["out"].strip() and r["out"].strip() != boot_id:
                up = time.monotonic() - t0
                break
            time.sleep(1)
        return {"old_boot_id": boot_id, "down_after_s": round(down, 2) if down else None,
                "ssh_up_after_s": round(up, 2) if up else None, "ok": up is not None}

    def serial_offset(self) -> int:
        return 0

    def serial_since(self, off: int, limit: int = 4_000_000) -> str:
        return ""


class LocalTarget(Target):
    kind = "local"
    name = "local"

    def sh(self, cmd, timeout=600, sudo=False, input=None):
        if sudo:
            cmd = f"sudo -n {cmd}"
        return _run(["bash", "-c", cmd], timeout, input)


class SSHTarget(Target):
    kind = "ssh"
    can_reboot = True

    def __init__(self, spec: str, key: str | None = None):
        host, port = spec, "22"
        if ":" in spec:
            host, port = spec.rsplit(":", 1)
        self.name, self.host, self.port, self.key = spec, host, port, key
        self.net_peer_host = ""   # physical: give --net-peer explicitly (a host on the same LAN running netperf.py)

    def _argv(self) -> list[str]:
        a = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5",
             "-o", "ServerAliveCountMax=3", "-p", self.port]
        if self.key:
            a += ["-i", self.key]
        return a + [self.host]

    def sh(self, cmd, timeout=600, sudo=False, input=None):
        if sudo:
            cmd = f"sudo -n {cmd}"
        return _run(self._argv() + [cmd], timeout, input)


class VMTarget(Target):
    kind = "vm"
    can_reboot = True
    has_serial = True
    net_peer_host = "10.0.2.2"   # QEMU user networking: the lab host's loopback as seen from the guest

    def __init__(self, name: str, lab_root: str = "/srv/tgos-lab"):
        self.name = name
        self.vm_dir = Path(lab_root) / "vms" / name
        conf = {}
        for line in (self.vm_dir / "vm.conf").read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                conf[k] = v
        self.conf = conf
        self.key = str(Path(lab_root) / "keys" / "lab_ed25519")
        self.serial_log = self.vm_dir / "logs" / "serial.log"

    def _argv(self) -> list[str]:
        return ["ssh", "-i", self.key, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5",
                "-o", "ServerAliveCountMax=3", "-p", self.conf["SSH_PORT"], f"{self.conf['VM_USER']}@127.0.0.1"]

    def sh(self, cmd, timeout=600, sudo=False, input=None):
        if sudo:
            cmd = f"sudo -n {cmd}"
        return _run(self._argv() + [cmd], timeout, input)

    def serial_offset(self) -> int:
        try:
            return self.serial_log.stat().st_size
        except OSError:
            return 0

    def serial_since(self, off: int, limit: int = 4_000_000) -> str:
        try:
            with self.serial_log.open("rb") as f:
                f.seek(off)
                return f.read(limit).decode(errors="replace")
        except OSError:
            return ""

    def running(self) -> bool:
        pid = self.vm_dir / "run" / "qemu.pid"
        try:
            os.kill(int(pid.read_text().strip()), 0)
            return True
        except (OSError, ValueError):
            return False

    def power_cycle(self, up_timeout: float = 300, start_args: str = "--sb on --tpm on --iommu on") -> dict:
        """Cold boot: ACPI power-off, then a fresh QEMU process (firmware, TPM and IOMMU state all reset)."""
        t0 = time.monotonic()
        stop = _run(["bash", str(REPO / "lab" / "vm-stop.sh"), self.name, "--timeout", "90"], 200)
        t1 = time.monotonic()
        start = _run(["bash", str(REPO / "lab" / "vm-start.sh"), self.name] + shlex.split(start_args), 120)
        up = None
        while time.monotonic() - t1 < up_timeout:
            if self.sh("true", timeout=8)["rc"] == 0:
                up = time.monotonic() - t1
                break
            time.sleep(1)
        return {"power_off_s": round(t1 - t0, 2), "ssh_up_after_s": round(up, 2) if up else None, "ok": up is not None,
                "stop_rc": stop["rc"], "start_rc": start["rc"], "start_err": start["err"][-500:]}


def make_target(spec: str, key: str | None = None) -> Target:
    if spec == "local":
        return LocalTarget()
    if spec.startswith("vm:"):
        return VMTarget(spec[3:])
    if spec.startswith("ssh:"):
        return SSHTarget(spec[4:], key)
    raise ValueError(f"unknown target {spec!r} (vm:NAME | ssh:USER@HOST[:PORT] | local)")
