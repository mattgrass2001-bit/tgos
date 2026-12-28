#!/usr/bin/env python3
"""A TGOS PC without a kernel of its own: the installed system's real programs on a real disk, at the speed of this machine. LAB ONLY, as root.

A whole virtual PC without KVM takes ten minutes for a start and twenty for an update. Here a disk of lab/cloud/install-disk.sh is mounted through a
loop device, the deployment that GRUB would start is set up by the image's own ostree-prepare-root, and the image's own systemd runs as
PID 1 in namespaces of its own with the units that matter for updates and recovery: greenboot, ostree's finalization, rpm-ostree, bootc, uupd and TGOS's.
/boot is the real ext4 partition, the root the real btrfs. A start takes seconds, an update about a minute.

What is NOT real:
  - GRUB: grub() does what tests/softboot.py's grub() does, which was compared with the real one (E-352); it reads and writes the environment on
    the disk itself, past the journal, as GRUB does.
  - the kernel and the initramfs: this machine's kernel runs. A version that is meant not to start (kernel parameter systemd.unit=emergency.target)
    ends there: the start counts as stopped.
  - no Secure Boot, TPM, SELinux, udev or desktop; two network cards of a namespace, with lab/cloud/registry.py as ghcr.io at the other end.
  - systemd-detect-virt says "none", because greenboot does nothing in a container; sudo and pkexec ask nothing.
Level: UNIT, with real programs.

A power loss (cut()) is a btrfs snapshot of the folder with the disk, taken while the system runs. What the system had not sent to its disk is lost, and
of the last writes some may be there and others not, unless the system had waited for them (a flush): as on a real disk with a cache.
"""
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_START = b"# GRUB Environment Block\n"
UNITS = """dbus-broker.service dbus.socket systemd-journald.service systemd-journal-flush.service systemd-logind.service polkit.service NetworkManager.service
 greenboot-healthcheck.service greenboot-set-rollback-trigger.service tgos-bootentries.service tgos-bootentries-finalize.service tgos-count-next-starts.service tgos-keep-version.service
 tgos-update-rule.service ostree-boot-complete.service systemd-tmpfiles-setup.service rpm-ostree-fix-shadow-mode.service"""

# In new namespaces, as PID 1 of them, with a private view of the image as the "initramfs" in $I. Everything is gone when it ends.
INIT = r"""
set -eu
mount --make-rprivate /
I=$WORK/initrd; mkdir -p $I
mount -t tmpfs t $I; mkdir -p $I/{proc,run,sysroot,dev,sys,etc,tmp}; for l in bin sbin lib lib64; do ln -s usr/$l $I/$l; done
mkdir $I/usr; mount --bind "$IMAGE/usr" $I/usr; mount --rbind /dev $I/dev
mount -t proc proc $I/proc; mount -t tmpfs run $I/run; mount -t sysfs -o ro sys $I/sys
printf '%s\n' "$CMDLINE" >$WORK/cmdline; echo $BOOT_ID >$WORK/boot_id
mount --bind $WORK/cmdline $I/proc/cmdline
mount -t btrfs -o subvol=root,compress=zstd:1,noatime $ROOTDEV $I/sysroot
chroot $I /usr/lib/ostree/ostree-prepare-root /sysroot
N=$I/sysroot
mount --move $I/run $N/run; mount -t proc proc $N/proc
mount --bind $N/proc/sys $N/proc/sys; mount -o remount,bind,ro $N/proc/sys
mount --bind $WORK/cmdline $N/proc/cmdline; mount --bind $WORK/boot_id $N/proc/sys/kernel/random/boot_id
mount -t sysfs -o ro sys $N/sys; mount -t cgroup2 cgroup2 $N/sys/fs/cgroup
mount -t tmpfs -o mode=755 dev $N/dev; mkdir -p $N/dev/{pts,shm,disk/by-uuid,mapper}; mount -t devpts -o newinstance,ptmxmode=0666,mode=620,gid=5 devpts $N/dev/pts; mount -t tmpfs shm $N/dev/shm
ln -s pts/ptmx $N/dev/ptmx; ln -s /proc/self/fd $N/dev/fd; ln -s /proc/self/fd/0 $N/dev/stdin; ln -s /proc/self/fd/1 $N/dev/stdout; ln -s /proc/self/fd/2 $N/dev/stderr
for d in null zero full random urandom tty fuse; do [ -e /dev/$d ] && { touch $N/dev/$d; mount --bind /dev/$d $N/dev/$d; }; done
for d in $ROOTDEV $BOOTDEV; do cp -a $d $N/dev/; ln -s ../../${d##*/} $N/dev/disk/by-uuid/$(blkid -s UUID -o value $d); done
chroot $N /usr/bin/mount -t tmpfs -o mode=1777 tmp /tmp
bo=$(awk '$2 == "/boot" {print $4}' $N/etc/fstab); mount -t ext4 -o ${bo:-rw} $BOOTDEV $N/boot
printf '#!/bin/sh\ncase " $* " in *" -q "*|*" --quiet "*) ;; *) echo none;; esac\nexit 1\n' >$N/run/detect-virt; chmod 755 $N/run/detect-virt; mount --bind $N/run/detect-virt $N/usr/bin/systemd-detect-virt
printf '#!/bin/sh\nexec /usr/bin/env "$@"\n' >$N/run/sudo; chmod 755 $N/run/sudo; mount --bind $N/run/sudo $N/usr/bin/sudo; mount --bind $N/run/sudo $N/usr/bin/pkexec
S=$N/run/systemd/system; mkdir -p $S/tgos-soft.target.wants $S/network-online.target.wants
printf '[Unit]\nDescription=The part of TGOS that this machine can run\nAfter=sysinit.target basic.target\n' >$S/tgos-soft.target
# /boot is mounted already. Without a unit file systemd would not stop what needs it (greenboot's trigger) before it is unmounted.
printf '[Mount]\nWhat=none\nWhere=/boot\nType=none\nOptions=bind\n' >$S/boot.mount
for u in $UNITS; do [ -e $N/usr/lib/systemd/system/$u ] && ln -s /usr/lib/systemd/system/$u $S/tgos-soft.target.wants/$u; done
for u in $MASK; do ln -sf /dev/null $S/$u; done
echo $$ >$WORK/started
mkdir -p $N/run/NetworkManager/{conf.d,system-connections}; printf '[connectivity]\nenabled=false\n' >$N/run/NetworkManager/conf.d/lab.conf
for n in 0 1; do printf '[connection]\nid=lab%s\ntype=ethernet\ninterface-name=eth%s\n[ipv4]\nmethod=manual\naddress1=10.0.%s.15/24\nroute-metric=%s\ngateway=10.0.%s.2\n' $n $n $((n+2)) $((100+n)) $((n+2)) >$N/run/NetworkManager/system-connections/lab$n.nmconnection; done
chmod 600 $N/run/NetworkManager/system-connections/*
cd $N; mount --move . /; exec chroot . /usr/bin/env -i container=docker SYSTEMD_PROC_CMDLINE="$CMDLINE" PATH=/usr/bin:/usr/sbin /usr/lib/systemd/systemd --system --unit=tgos-soft.target --show-status=no --log-target=journal
"""
MASK = """NetworkManager-wait-online.service systemd-udevd.service systemd-udev-trigger.service systemd-udev-settle.service systemd-modules-load.service systemd-sysctl.service
 systemd-hwdb-update.service ldconfig.service systemd-firstboot.service systemd-homed.service systemd-userdbd.service systemd-resolved.service systemd-networkd.service
 systemd-networkd.socket boot-efi.automount boot.automount efi.automount home.mount var-home.mount rpmdb-rebuild.service systemd-machine-id-commit.service systemd-update-done.service
 systemd-journal-catalog-update.service auditd.service audit-rules.service lvm2-monitor.service systemd-binfmt.service proc-sys-fs-binfmt_misc.automount systemd-zram-setup@zram0.service
 dev-zram0.swap tgos-panic-restart-end.service tgos-crash-report.service tgos-crash-shutdown.service tgos-disk-health.service tgos-protected-hardening.service tgos-protected-selftest.service tgos-protected-sysctl.service tgos-status.service
 tgos-mok-check.service systemd-tpm2-setup.service systemd-tpm2-setup-early.service systemd-pcrphase.service systemd-pcrphase-sysinit.service systemd-pcrmachine.service systemd-oomd.service
 bootloader-update.service bazzite-hardware-setup.service iscsi-starter.service multipathd.service dracut-shutdown.service plymouth-start.service plymouth-read-write.service cryptsetup.target
 systemd-nsresourced.socket systemd-mountfsd.socket lvm-devices-import.path lvm-devices-import.service"""


def sh(*cmd, check=True, **kw) -> str:
    p = subprocess.run([str(c) for c in cmd], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if check and p.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd))[:200]}: exit {p.returncode}: {p.stdout[-800:]}")
    return p.stdout


def copy(src: Path, dst: Path) -> None:
    """A disk is a raw file (as lab/cloud/install-disk.sh makes it) or a btrfs subvolume with disk.raw in it, which is copied in one step."""
    if src.is_dir():
        sh("btrfs", "subvolume", "snapshot", src, dst)
    else:
        sh("btrfs", "subvolume", "create", dst)
        sh("cp", "--reflink=always", src, dst / "disk.raw")


def drop(disk: Path) -> None:
    if disk.is_dir():
        sh("btrfs", "subvolume", "delete", disk)


def free(loop: str) -> None:
    for i in (1, 2, 3):
        sh("delpart", loop, i, check=False)
    sh("losetup", "-d", loop, check=False)


class Pc:
    def __init__(self, disk: Path, image: Path, store: Path, netns: str):
        """disk: a folder's name on a btrfs, for the PC's own disk. image: an unpacked image with ostree-prepare-root (the "initramfs")."""
        self.disk, self.image, self.store, self.netns = disk, image, store, netns
        self.work = disk.with_suffix(".run")
        self.loop = self.outer = self.pid = None
        for line in sh("losetup", "-j", disk / "disk.raw", check=False).splitlines():  # left by a run that was killed; network() has ended its programs
            self.loop = line.split(":")[0]
            self.detach()
        self.starts: list[str] = []                         # what happened at each start since the last look
        self.modes: list[str] = []                          # the kernel parameters of every start that reached the kernel
        self.entry, self.boot_id = None, None

    # --- the disk
    def attach(self) -> None:
        for line in sh("losetup", "-a").splitlines():      # disks of ended PCs whose partitions were in use a moment too long: they hold their space
            if str(self.disk.parent) in line and line.endswith("(deleted))"):
                free(line.split(":")[0])
        self.loop, passed = sh("losetup", "-f", "--show", self.disk / "disk.raw").strip(), []
        while list(Path("/sys/class/block").glob(Path(self.loop).name + "p*")):         # partitions of an earlier disk are still in use
            passed.append(self.loop)
            self.loop = sh("losetup", "-f", "--show", self.disk / "disk.raw").strip()
        for loop in passed:
            free(loop)
        for i in (1, 2, 3):
            a, b = (int(re.search(rf"{w} sector: (\d+)", sh("sgdisk", f"-i{i}", self.disk / "disk.raw"))[1]) for w in ("First", "Last"))
            sh("addpart", self.loop, i, a, b - a + 1)

    def detach(self) -> None:
        """A partition goes only when nothing has it mounted: with the last process of the start."""
        if self.loop:
            end = time.time() + 30
            for i in (1, 2, 3):
                while Path(f"/sys/class/block/{Path(self.loop).name}p{i}").exists() and sh("delpart", self.loop, i, check=False):
                    if time.time() > end:
                        raise RuntimeError(f"{self.loop}p{i} stays in use: {sh('lsblk', self.loop, check=False)}")
                    time.sleep(0.05)
            sh("losetup", "-d", self.loop)
            self.loop = None

    @property
    def bootdev(self) -> str:
        return self.loop + "p2"

    # --- GRUB
    def debugfs(self, request: str) -> bytes:
        return subprocess.run(["debugfs", "-R", request, self.bootdev], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout

    def env_block(self) -> int:
        return int(self.debugfs("blocks /grub2/grubenv").split()[0])

    def grubenv(self) -> dict[str, str] | None:
        """As GRUB reads it: from the disk, without the journal. None: damaged."""
        raw = self.debugfs("cat /grub2/grubenv")
        if not raw.startswith(ENV_START) or len(raw) != 1024:
            return None
        return dict(line.split("=", 1) for line in raw.decode(errors="replace").splitlines() if "=" in line and not line.startswith("#"))

    def save_env(self, env: dict[str, str]) -> None:
        raw = ENV_START + "".join(f"{k}={v}\n" for k, v in env.items()).encode()
        with open(self.bootdev, "r+b", buffering=0) as f:
            f.seek(self.env_block() * 4096)
            block = bytearray(f.read(4096))
            block[:1024] = raw.ljust(1024, b"#")
            f.seek(-4096, 1)
            f.write(block)
            os.fsync(f.fileno())

    def entries(self) -> list[dict]:
        """The boot menu as GRUB's blscfg makes it from the disk without the journal: ostree's entries, the newest first."""
        def exists(path: str) -> bool:
            return b"Type: regular" in self.debugfs(f"stat {path}")
        out = []                                            # by debugfs, because a mount here would live on in the namespaces of programs that start at this moment
        names = [line.split("/")[5] for line in self.debugfs("ls -p /loader/entries").decode().splitlines() if line.count("/") >= 6]
        for name in sorted((n for n in names if n.endswith(".conf")), key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)], reverse=True):
            kv = dict(re.findall(r"^(\w+)\s+(.*)$", self.debugfs(f"cat /loader/entries/{name}").decode(), re.M))
            kv["file"], kv["loads"] = name, all(exists("/" + kv.get(k, "none").lstrip("/")) for k in ("linux", "initrd"))
            out.append(kv)
        return out

    def grub(self) -> int:
        """Which entry GRUB takes, and its writes (tests/softboot.py, PC.grub)."""
        env, entry = self.grubenv(), 0
        if env is None:
            return 0
        if env.get("boot_counter", "") != "" and env.get("boot_success") == "0":
            if env["boot_counter"] in ("0", "-1"):
                entry, env["boot_counter"] = 1, "-1"
            else:
                env["boot_counter"] = str(int(env["boot_counter"]) - 1)
            self.save_env(env)
        env["boot_success"] = "0"
        self.save_env(env)
        return entry

    def general(self) -> str | None:
        """TGOS's block in custom.cfg (src/tgos/bootentries.py): the kernel parameters of the entry that `tgos mode general` asked for, once."""
        env = self.grubenv() or {}
        if not (wanted := env.get("next_entry")):
            return None
        text = self.debugfs("cat /grub2/custom.cfg").decode(errors="replace")
        if "save_env next_entry" not in text:
            return None
        self.save_env({**env, "next_entry": ""})
        found = re.search(rf"menuentry [^\n]* --id {re.escape(wanted)} .*?\n\s*linux \S+ ([^\n]*)", text, re.S)
        return found[1] if found else None

    # --- a start
    def start(self, choice: int | None = None) -> str:
        """One start: "stopped" (the version does not start), "menu"/"firmware" (GRUB has nothing), or "runs"."""
        assert self.outer is None, "it runs already"
        shutil.rmtree(self.work, ignore_errors=True)
        self.work.mkdir()
        self.attach()
        entry = self.grub() if choice is None else (self.grub(), choice)[1]
        menu = self.entries()
        env = self.grubenv() or {}
        if entry < len(menu) and not menu[entry]["loads"]:
            if env.get("fallback") != "1" or entry == 1:
                self.detach()
                return self.note("menu")
            entry = 1
        if entry >= len(menu):
            self.detach()
            return self.note("firmware")
        options = menu[entry]["options"]
        if choice is None and (other := self.general()):
            options, entry = other, next(n for n, e in enumerate(menu) if re.search(r"ostree=(\S+)", e["options"])[1] in other)
        self.entry = entry
        self.modes.append(options)
        if "systemd.unit=emergency.target" in options or not menu[entry]["loads"]:
            self.detach()
            return self.note("stopped")
        self.boot_id = str(uuid.uuid4())
        for card in ("eth0", "eth1"):                       # as after a cold start; NetworkManager would take what it finds for another's
            sh("ip", "-n", self.netns, "link", "set", card, "down")
            sh("ip", "-n", self.netns, "addr", "flush", "dev", card)
        e = {"PATH": os.environ["PATH"], "WORK": str(self.work), "IMAGE": str(self.image), "CMDLINE": options, "BOOT_ID": self.boot_id, "ROOTDEV": self.loop + "p3",
             "BOOTDEV": self.bootdev, "UNITS": UNITS, "MASK": MASK}
        log = open(self.work / "console", "w")
        cg = Path("/run/tgos-soft-cgroup")                  # each PC its own tree, or one PC's systemd ends the other's services
        if not (cg / "cgroup.procs").exists():
            cg.mkdir(exist_ok=True)
            sh("mount", "-t", "cgroup2", "cgroup2", cg)
        for old in sorted((cg / self.netns).glob("**/"), reverse=True):
            old.rmdir()
        (cg / self.netns).mkdir()
        self.outer = subprocess.Popen(["bash", "-c", 'echo $$ >"$1/cgroup.procs"; shift; exec "$@"', "x", cg / self.netns, "nsenter", f"--net=/run/netns/{self.netns}", "unshare", "-m", "-p", "-f", "-u", "-i",
                                       "--cgroup", "--kill-child", "bash", "-c", INIT], env=e, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        end = time.time() + 30
        while not (self.work / "started").exists():
            if self.outer.poll() is not None or time.time() > end:
                said = (self.work / "console").read_text()
                self.kill()
                raise RuntimeError(f"the start failed: {said[-1500:]}")
            time.sleep(0.05)
        self.pid = self.first()
        return self.note("runs")

    def note(self, what: str) -> str:
        self.starts.append(what if what != "runs" else f"entry {self.entry}")
        return what

    def first(self) -> int:
        """systemd's number outside. The programs before it (INIT's mount, for one) come and go while this looks."""
        end = time.time() + 30
        while time.time() < end:
            p = self.outer.pid
            try:
                while kids := Path(f"/proc/{p}/task/{p}/children").read_text().split():
                    p = int(kids[0])
                    if Path(f"/proc/{p}/comm").read_text().strip() == "systemd":
                        return p
            except (FileNotFoundError, ProcessLookupError):
                pass
            time.sleep(0.02)
        raise RuntimeError("no PID 1")

    def running(self) -> bool:
        return self.outer is not None and self.outer.poll() is None

    def sh(self, command: str, timeout: float = 900) -> tuple[int, str]:
        """A command in the running system, as root."""
        if not self.running():
            return 255, ""
        try:
            p = subprocess.run(["nsenter", "-t", str(self.pid), "-m", "-p", "-u", "-i", "-n", "-C", "--root", "--wdns=/", "/usr/bin/env", "-i", "HOME=/root", "LANG=C.UTF-8",
                                "PATH=/usr/local/bin:/usr/bin:/usr/sbin", "bash", "-c", command], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                               stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as exc:
            return 124, (exc.stdout or b"").decode(errors="replace") if isinstance(exc.stdout, bytes) else exc.stdout or ""
        return p.returncode, p.stdout.strip()

    def out(self, command: str, timeout: float = 900) -> str:
        return self.sh(command, timeout)[1]

    def settle(self, limit: float = 240) -> bool:
        """Until this start has ended: systemd is done and greenboot's check has passed or failed. False: the system ended meanwhile."""
        end = time.time() + limit
        while self.running():
            said = self.out("systemctl is-system-running; systemctl show -P ActiveState greenboot-healthcheck.service tgos-count-after-check.service; systemctl list-jobs --no-legend | wc -l", 20).split()
            if len(said) >= 4 and said[0] in ("running", "degraded") and "activating" not in said and said[-1] == "0":
                return True
            if time.time() > end:
                raise RuntimeError(f"the start does not end: {said} {self.out('systemctl list-jobs --no-pager')}")
            time.sleep(0.2)
        return False

    # --- the end of a session
    def ended(self, limit: float = 600) -> None:
        """Wait until the system has gone down by itself."""
        self.outer.wait(limit)
        self.outer = self.pid = None
        self.detach()

    def off(self) -> None:
        self.sh("systemctl poweroff --no-block", 30)
        self.ended()

    def button(self) -> None:
        """An orderly power-off at any moment, also before systemd takes commands: the signal that systemd-logind's work comes down to.
        In its first moments systemd does not hear it, so the person presses again until the PC goes down."""
        for _ in range(60):
            with contextlib.suppress(ProcessLookupError):
                os.kill(self.pid, signal.SIGRTMIN + 4)
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.outer.wait(1)
                break
            with contextlib.suppress(RuntimeError, subprocess.SubprocessError):
                if "stopping" in self.out("systemctl is-system-running", 20):
                    break
        self.ended()

    def kill(self) -> None:
        if self.outer is not None:
            try:
                os.killpg(self.outer.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if self.pid:
                try:
                    os.kill(self.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            self.outer.wait(30)
        self.outer = self.pid = None
        self.detach()

    def copy_now(self, path: Path) -> None:
        """What the disk holds at this moment, while the system runs."""
        copy(self.disk, path)

    def cut(self) -> None:
        """The power goes now."""
        now = self.disk.with_suffix(".cut")
        self.copy_now(now)
        self.kill()
        drop(self.disk)
        now.rename(self.disk)

    def copy_to(self, path: Path) -> None:
        assert self.outer is None
        copy(self.disk, path)

    def back_to(self, path: Path) -> None:
        if self.outer is not None:
            self.kill()
        drop(self.disk)
        copy(path, self.disk)

    # --- what is on it
    def menu(self) -> str:
        """The boot menu in words: *running, +loaded, by the versions' names."""
        names = {d: n for n, d in json.loads((self.store / "names.json").read_text()).items()}
        try:
            deployments = json.loads(self.out("rpm-ostree status --json"))["deployments"]
        except (ValueError, KeyError):
            return "rpm-ostree status cannot be read"
        return " | ".join(("*" if d.get("booted") else "") + ("+" if d.get("staged") else "") + ("^" if d.get("pinned") else "") +
                          names.get(d.get("container-image-reference-digest") or d.get("base-commit-meta", {}).get("ostree.manifest-digest"), str(d.get("version"))) +
                          (f"({','.join(d['requested-packages'] + d['requested-local-packages'])})" if d.get("requested-packages") or d.get("requested-local-packages") else "")
                          for d in deployments)

    def journal(self, what: str = "-b") -> str:
        return self.out(f"journalctl {what} --no-pager -o short-monotonic")


def network(store: Path, netns: str) -> Path:
    """The PC's network cards (namespace NETNS) and what is at the other end (NETNS-net): 10.0.2.2 is lab/cloud/registry.py, with tags of its
    own over STORE's blobs. Gives the folder of the tags."""
    own = store / "soft" / netns
    shutil.rmtree(own, ignore_errors=True)
    own.mkdir(parents=True)
    (own / "blobs").symlink_to(store / "blobs")
    shutil.copy(store / "tags.json", own)
    shutil.copy(store / "names.json", own)
    far = netns + "-net"
    for name in (netns, far):
        for pid in sh("ip", "netns", "pids", name, check=False).split():
            if pid.isdigit():
                os.kill(int(pid), signal.SIGKILL)
        sh("ip", "netns", "del", name, check=False)
        sh("ip", "netns", "add", name)
        sh("ip", "-n", name, "link", "set", "lo", "up")
    for n in (0, 1):                                        # two network cards, the second one without a cable: link(1, True)
        sh("ip", "-n", netns, "link", "add", f"eth{n}", "type", "veth", "peer", "name", f"port{n}", "netns", far)
        sh("ip", "-n", far, "addr", "add", f"10.0.{n + 2}.2/24", "dev", f"port{n}")
    sh("ip", "-n", far, "addr", "add", "10.0.2.2/32", "dev", "lo")   # over either card
    sh("ip", "-n", far, "link", "set", "port0", "up")
    subprocess.Popen(["ip", "netns", "exec", far, sys.executable, HERE / "registry.py", own, "443", "5081", store / "ca/srv.crt", store / "ca/srv.key"],
                     env={**os.environ, "LAB_LISTEN": "0.0.0.0"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(1)
    return own


def cable(netns: str, card: int, there: bool) -> None:
    sh("ip", "-n", netns + "-net", "link", "set", f"port{card}", "up" if there else "down")


def control(netns: str, **change) -> dict:
    data = ["-d", json.dumps(change)] if change else []
    return json.loads(sh("ip", "netns", "exec", netns + "-net", "curl", "-s", "--noproxy", "*", *data, "http://127.0.0.1:5081/"))
