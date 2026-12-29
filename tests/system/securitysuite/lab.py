"""Lab VM control for the security suite (runs inside the tgos-lab distro as root, wraps lab/*.sh)."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
import urllib.request
from pathlib import Path

LAB_ROOT = Path(os.environ.get("LAB_ROOT", "/srv/tgos-lab"))


class LabError(RuntimeError):
    pass


def log(msg: str) -> None:
    print(f"[suite {time.strftime('%H:%M:%S')}] {msg}", flush=True)


class Lab:
    def __init__(self, repo: Path, vm: str):
        self.repo, self.vm = Path(repo), vm
        self.vm_dir = LAB_ROOT / "vms" / vm
        conf = self.vm_dir / "vm.conf"
        if not conf.exists():
            raise LabError(f"no such VM {vm} ({conf})")
        self.conf = dict(line.split("=", 1) for line in conf.read_text().splitlines()
                         if "=" in line and not line.startswith("#"))
        self.port, self.user = self.conf["SSH_PORT"], self.conf.get("VM_USER", "tgos")
        self.vars_ext = self.conf.get("VARS_EXT", "qcow2")
        self.key = LAB_ROOT / "keys" / "lab_ed25519"

    # --- lab scripts --------------------------------------------------------------------------------------------
    def script(self, name: str, *args: str, timeout: int = 900) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(self.repo / "lab" / name), *args], capture_output=True, text=True,
                              timeout=timeout)

    def running(self) -> bool:
        pid = self.vm_dir / "run" / "qemu.pid"
        try:
            os.kill(int(pid.read_text().strip()), 0)
            return True
        except (OSError, ValueError):
            return False

    def start(self, sb: str = "on", tpm: str = "on", iommu: str = "on", wait_ssh: int = 300) -> str:
        p = self.script("vm-start.sh", self.vm, "--sb", sb, "--tpm", tpm, "--iommu", iommu, "--wait-ssh", str(wait_ssh),
                        timeout=wait_ssh + 120)
        out = (p.stdout + p.stderr).strip()
        if p.returncode != 0:
            raise LabError(f"vm-start failed: {out[-600:]}")
        return out + (f"\nsystem state: {self.wait_boot_finished()}" if wait_ssh else "")

    def wait_boot_finished(self, timeout: int = 300) -> str:
        """Wait until systemd has finished the boot ('running' or 'degraded').

        Since round 4, PM-2 counts every live process that still holds CAP_SYS_RAWIO from before the capability drop. The
        boot splash (plymouthd, started in the initrd) holds it until the login screen is up, so a status taken as soon
        as sshd answers would fail an honest protected boot."""
        rc, out, err = self.ssh(f"timeout {timeout} systemctl is-system-running --wait", timeout=timeout + 30)
        lines = (out + err).strip().splitlines()
        return lines[-1] if lines else f"unknown (rc {rc})"

    def stop(self, timeout: int = 120) -> str:
        p = self.script("vm-stop.sh", self.vm, "--timeout", str(timeout), timeout=timeout + 60)
        return (p.stdout + p.stderr).strip()

    def started_config(self) -> dict:
        """VM firmware configuration the running VM was started with (written by vm-start.sh to run/mode)."""
        f = self.vm_dir / "run" / "mode"
        try:
            kv = dict(x.split("=", 1) for x in f.read_text().split() if "=" in x)
        except OSError:
            return {}
        return {"sb": kv.get("SB", "").lower(), "tpm": kv.get("TPM", "").lower(), "iommu": kv.get("IOMMU", "").lower()}

    def reboot_guest(self, cmd: str, down_timeout: int = 120, up_timeout: int = 300) -> str:
        """Reboot from inside the guest with `cmd` (run as root, detached so the SSH session can end cleanly).

        Done means: SSH answers again *with a different boot_id*. A single failed `ssh true` is not proof that the
        guest went down (a VM just restored from a snapshot can reset a connection), and an SSH answer right after it
        can still come from the old boot that is about to shut down (seen on 2026-12-03: the precondition probe then
        hit the shutdown and the phase was reported with an empty probe)."""
        old = self.ssh("cat /proc/sys/kernel/random/boot_id", timeout=30)[1].strip()
        rc, out, err = self.sudo("systemd-run --quiet --collect --unit=tgos-suite-reboot --on-active=2 "
                                 "/bin/sh -c " + shlex.quote(cmd))
        if rc != 0:
            raise LabError(f"could not schedule in-guest reboot ({cmd}): {(out + err).strip()}")
        t0 = time.time()
        if not old:  # boot_id unreadable: fall back to down-then-up
            if not self.wait_ssh_down(down_timeout):
                raise LabError(f"guest did not go down within {down_timeout}s after: {cmd}")
            if not self.wait_ssh(up_timeout):
                raise LabError(f"guest did not come back within {up_timeout}s after: {cmd}")
            return (f"in-guest reboot: {cmd}  (scheduled via systemd-run; ssh back after {round(time.time() - t0)}s; "
                    f"system state {self.wait_boot_finished()})")
        if self.wait_new_boot(old, down_timeout + up_timeout):
            return (f"in-guest reboot: {cmd}  (scheduled via systemd-run; ssh back with a new boot_id after "
                    f"{round(time.time() - t0)}s; system state {self.wait_boot_finished()})")
        if not self.running():
            raise LabError(f"VM stopped instead of rebooting after: {cmd}")
        raise LabError(f"guest did not come back with a new boot_id within {down_timeout + up_timeout}s after: {cmd}")

    def wait_new_boot(self, old: str, timeout: int) -> bool:
        """Wait until SSH answers from another boot than OLD (a boot_id). False: not within TIMEOUT, or the VM has stopped."""
        end = time.time() + timeout
        while time.time() < end:
            rc, out, _ = self.ssh("cat /proc/sys/kernel/random/boot_id", timeout=8)
            new = out.strip()
            if rc == 0 and new and new != old:
                return True
            if rc != 0 and not self.running():
                return False
            time.sleep(3)
        return False

    def serial_offset(self) -> int:
        f = self.vm_dir / "logs" / "serial.log"
        return f.stat().st_size if f.exists() else 0

    def serial_since(self, offset: int, max_lines: int = 400) -> str:
        f = self.vm_dir / "logs" / "serial.log"
        if not f.exists():
            return ""
        with f.open("rb") as fh:
            fh.seek(offset)
            data = fh.read().decode(errors="replace")
        import re
        data = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\r", "", data)
        lines = [l for l in data.splitlines() if l.strip()]
        return "\n".join(lines[-max_lines:])

    # --- ssh ------------------------------------------------------------------------------------------------------
    def ssh(self, cmd: str, input: bytes | str | None = None, timeout: int = 600) -> tuple[int, str, str]:
        args = ["ssh", "-i", str(self.key), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5",
                "-o", "ServerAliveCountMax=4", "-o", "BatchMode=yes", "-p", self.port, f"{self.user}@127.0.0.1", cmd]
        data = input.encode() if isinstance(input, str) else input
        try:
            p = subprocess.run(args, input=data, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 124, "", f"ssh timeout after {timeout}s: {cmd[:120]}"
        return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")

    def sudo(self, cmd: str, **kw) -> tuple[int, str, str]:
        return self.ssh("sudo bash -c " + shlex.quote(cmd), **kw)

    def ssh_ok(self) -> bool:
        return self.ssh("true", timeout=20)[0] == 0

    def wait_ssh(self, timeout: int = 300) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.ssh_ok():
                return True
            if not self.running():
                return False
            time.sleep(3)
        return False

    def wait_ssh_down(self, timeout: int = 90) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.ssh("true", timeout=8)[0] != 0:
                return True
            time.sleep(1)
        return False

    def put(self, data: bytes | str, remote: str, mode: str = "0644") -> None:
        d = shlex.quote(os.path.dirname(remote))
        r = shlex.quote(remote)
        rc, _, err = self.ssh(f"sudo mkdir -p {d} && sudo tee {r} >/dev/null && sudo chmod {mode} {r}",
                              input=data if isinstance(data, bytes) else data.encode(), timeout=120)
        if rc != 0:
            raise LabError(f"copy to {remote} failed: {err.strip()}")

    def get(self, remote: str) -> bytes:
        args = ["ssh", "-i", str(self.key), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=5", "-p", self.port, f"{self.user}@127.0.0.1",
                "sudo cat " + shlex.quote(remote)]
        p = subprocess.run(args, capture_output=True, timeout=120)
        if p.returncode != 0:
            raise LabError(f"read {remote} failed: {p.stderr.decode(errors='replace').strip()}")
        return p.stdout


def http_json(url: str, timeout: int = 10) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - lab-local verifier
        return json.loads(r.read())


def ensure_verifier(repo: Path, url: str = "http://127.0.0.1:8080") -> dict:
    """The lab verifier must be up; (re)start it with lab/verifier-start.sh when it is not."""
    try:
        return http_json(url + "/v1/verifier")
    except OSError:
        log("lab verifier not answering - starting it with lab/verifier-start.sh")
        subprocess.run(["bash", str(repo / "lab" / "verifier-start.sh")], capture_output=True, text=True, timeout=120)
        return http_json(url + "/v1/verifier")
