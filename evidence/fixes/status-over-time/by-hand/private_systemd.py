"""The machine's own systemd as PID 1 of namespaces of its own, with the real units, trigger and root helper of packaging/dashboard.

What is real: systemd, systemctl, the unit files with every setting of theirs, the trigger, the helper and `tgos status`. What stands in: the kernel's sleep, rpm-ostree's service,
ostree's finalize service, and the files that a loaded update and GRUB leave. Nothing of it is seen outside: the file system is read-only below it, /run, /boot, /tmp and /var and all changes to /etc and /usr are
memory, and the units are only the ones listed here (none that cleans or mounts anything of this machine). It needs root, unshare, nsenter and a cgroup2 mount."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE_UNITS = Path("/usr/lib/systemd/system")
FROM_THE_BASE = ("sysinit.target", "basic.target", "multi-user.target", "shutdown.target", "local-fs.target", "sockets.target", "timers.target", "paths.target", "slices.target",
                 "sleep.target", "suspend.target", "hibernate.target", "systemd-suspend.service", "reboot.target", "systemd-reboot.service", "umount.target", "final.target")
STAGED, GRUBENV = "/run/ostree/staged-deployment", "/boot/grub2/grubenv"
SCHEDULED = "/run/systemd/shutdown/scheduled"                 # what `shutdown -r 23:00` leaves for systemd-logind

BOOT = r"""set -eu
mount --make-rprivate /
mkdir -p "$1/new"
mount -t tmpfs -o mode=755 new "$1/new"
mkdir "$1/new/usr-up" "$1/new/usr-wk" "$1/new/etc-up" "$1/new/etc-wk"
mount -t overlay o -o "lowerdir=/etc,upperdir=$1/new/etc-up,workdir=$1/new/etc-wk" /etc
mount -t overlay o -o "lowerdir=/usr,upperdir=$1/new/usr-up,workdir=$1/new/usr-wk" /usr
cp -a "$1/tree/usr/libexec/tgos" /usr/libexec/tgos
mkdir -p /usr/lib/tgos; cp -a "$1/src" "$1/data" /usr/lib/tgos/
cp "$1"/stands/* /usr/local/bin/
umount -l /sys/fs/cgroup 2>/dev/null || true
mount -t cgroup2 cgroup2 /sys/fs/cgroup
mount -t tmpfs -o mode=755 var /var
mkdir -p /var/lib /var/tmp /var/log
mount -t tmpfs -o mode=755 boot /boot
mkdir -p /boot/grub2
cp "$1/grubenv" /boot/grub2/grubenv
mkdir -p "$1/keep"; mount --bind "$1" "$1/keep"
mount -t tmpfs -o mode=755 run /run
mkdir -p /run/systemd/system /run/systemd/shutdown /run/lock /run/units /run/lab /run/ostree /run/none
mount --bind "$1/keep" /run/lab
cp -a /run/lab/units/. /run/units/
cp /run/lab/staged /run/ostree/staged-deployment
cp /run/lab/scheduled /run/systemd/shutdown/scheduled
mount -t tmpfs -o mode=1777 tmp /tmp
mount -o remount,bind,ro / || true
export container=lab SYSTEMD_UNIT_PATH=/run/units SYSTEMD_GENERATOR_PATH=/run/none SYSTEMD_ENVIRONMENT_GENERATOR_PATH=/run/none PATH=/usr/local/bin:/usr/bin:/usr/sbin
exec /usr/lib/systemd/systemd --system --unit=default.target --log-target=console --show-status=no
"""


def missing() -> str:
    if os.geteuid() != 0:
        return "needs root (namespaces with a systemd of their own)"
    for p in ("unshare", "nsenter", "systemctl"):
        if shutil.which(p) is None:
            return f"not installed: {p}"
    return "" if cgroup2() else "no cgroup2 mount"


def cgroup2() -> Path | None:
    return next((Path(f[1]) for f in (ln.split() for ln in Path("/proc/mounts").read_text().splitlines()) if f[2] == "cgroup2" and "rw" in f[3].split(",")), None)


class PrivatePC:
    def __init__(self, base: Path, root: Path = ROOT):
        self.base = base
        base.mkdir(parents=True)
        env = dict(os.environ, TGOS_PYTHONPATH="/usr/lib/tgos/src", TGOS_BIN="/usr/bin/tgos", PYTHON="/usr/bin/python3")
        subprocess.run(["bash", str(root / "packaging/dashboard/install.sh"), str(base / "tree")], check=True, capture_output=True, env=env, timeout=60)
        shutil.copytree(root / "src", base / "src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(root / "data", base / "data")
        units = base / "units"
        shutil.copytree(base / "tree/usr/lib/systemd/system", units, symlinks=True)      # the real units, with their links in *.wants
        for name in FROM_THE_BASE:
            shutil.copy(BASE_UNITS / name, units / name)
        (units / "default.target").symlink_to("multi-user.target")
        (units / "systemd-suspend.service.d").mkdir()
        (units / "systemd-suspend.service.d/x.conf").write_text("[Service]\nExecStart=\nExecStart=/bin/sh -c 'sleep 1; date +%%s >/run/lab/awake'\n")
        (units / "rpm-ostreed.service").write_text("[Service]\nExecStart=/bin/sh -c 'echo started >>/run/lab/rpm-ostreed; exec sleep infinity'\n")
        (units / "ostree-finalize-staged.service").write_text("[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/bin/true\n"
                                                              "ExecStop=/bin/sh -c 'while [ -e /run/lab/hold-stop ]; do sleep 0.05; done; echo finalized >>/run/lab/finalized'\n")
        (units / "multi-user.target.wants/ostree-finalize-staged.service").symlink_to("../ostree-finalize-staged.service")
        # This PC's TPM gives no clock. With the file `hold` its answer is slow (the helper waits ten seconds for it), so that a test can stand in the middle of a check:
        # the checks are done, and the snapshot is not written yet.
        stands = base / "stands"
        stands.mkdir()
        (stands / "tpm2_readclock").write_text("#!/bin/sh\nwhile [ -e /run/lab/hold ]; do sleep 0.05; done\nexit 1\n")
        (stands / "rpm-ostree").write_text("#!/bin/sh\necho \"rpm-ostree $*\" >>/run/lab/rpm-ostreed\nsystemctl start rpm-ostreed.service\n")
        for p in stands.iterdir():
            p.chmod(0o755)
        (base / "staged").write_text('{"target": "tgos-0.1.11", "kargs": ["tgos.mode=protected"]}\n' * 40)
        (base / "scheduled").write_text("USEC=4102441200000000\nWARN_WALL=1\nMODE=reboot\n")
        (base / "grubenv").write_bytes((b"# GRUB Environment Block\nboot_success=1\nboot_counter=3\nnext_entry=tgos-general-0\n").ljust(1024, b"#"))
        self.cg = cgroup2() / f"tgos-private-{os.getpid()}-{id(self)}"
        self.console = base / "console"
        self.proc: subprocess.Popen | None = None

    def start(self) -> "PrivatePC":
        self.cg.mkdir()

        def into_the_cgroup():
            (self.cg / "cgroup.procs").write_text(str(os.getpid()))
        with self.console.open("w") as out:
            self.proc = subprocess.Popen(["unshare", "-m", "-p", "-u", "-i", "-C", "-n", "-f", "--mount-proc", "--kill-child", "bash", "-c", BOOT, "boot", str(self.base)],
                                         stdout=out, stderr=out, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=into_the_cgroup)
        until = time.monotonic() + 30
        while time.monotonic() < until and self.proc.poll() is None:
            if (one := self._pid1()) and self.run("systemctl", "is-active", "multi-user.target").stdout.strip() == "active":
                self.pid = one
                return self
            time.sleep(0.2)
        raise RuntimeError("the private systemd did not start: " + self.console.read_text()[-3000:])

    def _pid1(self) -> int | None:
        if self.proc.poll() is not None:                          # it went down by itself
            return None
        kids = Path(f"/proc/{self.proc.pid}/task/{self.proc.pid}/children").read_text().split()
        try:
            return int(kids[0]) if kids and os.readlink(f"/proc/{kids[0]}/exe").endswith("systemd") else None
        except OSError:
            return None

    def _enter(self, argv) -> list[str]:
        return ["nsenter", "-t", str(self._pid1()), "-m", "-p", "-u", "-i", "-n", "-C", "--", *argv]

    def run(self, *argv, timeout: float = 40) -> subprocess.CompletedProcess:
        return subprocess.run(self._enter(argv), capture_output=True, text=True, timeout=timeout)

    def begin(self, *argv) -> subprocess.Popen:
        return subprocess.Popen(self._enter(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)

    def path(self, inside: str) -> Path:
        """A file as this PC sees it."""
        return Path(f"/proc/{self._pid1()}/root{inside}")

    def unit(self, name: str) -> dict:
        props = "ActiveState,SubState,Result,Job,ExecMainStartTimestampMonotonic,ActiveEnterTimestampMonotonic,InvocationID"
        return dict(ln.split("=", 1) for ln in self.run("systemctl", "show", name, "-p", props).stdout.splitlines() if "=" in ln)

    def instead(self, unit: str, program: str) -> None:
        """`unit` with all its settings, and `program` (a shell script) in the place of its own; "" puts its own back."""
        d = self.path("/run/units") / f"{unit}.d"
        d.mkdir(exist_ok=True)
        if program:
            (self.base / "instead.sh").write_text(program)
            (d / "x.conf").write_text("[Service]\nExecStart=\nExecStart=/bin/sh /run/lab/instead.sh\n")
        else:
            (d / "x.conf").unlink()
        self.run("systemctl", "daemon-reload")

    def jobs(self) -> str:
        return self.run("systemctl", "list-jobs", "--no-legend", "--plain").stdout.strip()

    def in_the_middle(self, limit: float = 30) -> None:
        """Until the running check asks the TPM for its clock (with the file `hold` it stays there)."""
        until = time.monotonic() + limit
        while time.monotonic() < until:
            if self.unit("tgos-status.service")["ActiveState"] == "activating" and self.run("pgrep", "-f", "/usr/local/bin/tpm2_readclock").returncode == 0:
                return
            time.sleep(0.1)
        raise RuntimeError("no check was seen in its middle")

    def ended(self, name: str, limit: float = 30) -> dict:
        until = time.monotonic() + limit
        while (u := self.unit(name))["ActiveState"] in ("activating", "deactivating") and time.monotonic() < until:
            time.sleep(0.1)
        return u

    def stop(self) -> None:
        if self.proc is not None:
            with_children = self._pid1()
            if with_children:
                os.kill(with_children, signal.SIGKILL)            # PID 1 of its namespace: everything in it ends with it
            self.proc.kill()
            self.proc.wait()
            self.proc = None
        for _ in range(50):
            try:
                for d, _subs, _files in os.walk(self.cg, topdown=False):
                    os.rmdir(d)
                return
            except OSError:
                time.sleep(0.1)
