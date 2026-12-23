"""lab/edge-cases.py without a lab: it covers what docs/release-criteria-1.0.md says is left for a VM, and its cases hold together."""
import base64
import calendar
import importlib.util
import inspect
import json
import os
import random
import re
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("edge_cases", REPO / "lab/edge-cases.py")
ec = importlib.util.module_from_spec(spec)
sys.modules["edge_cases"] = ec
spec.loader.exec_module(ec)
spec = importlib.util.spec_from_file_location("install_cases", REPO / "lab/install-cases.py")
ic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ic)
spec = importlib.util.spec_from_file_location("key_cases", REPO / "lab/key-cases.py")
kc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kc)
IMAGES = {n: "sha256:" + str(i) * 64 for i, n in enumerate(("older", "good", "hang", "big", "kernel", "clash", "before", "before-next"), 1)}


def rows():
    """(number, where it runs, state) of each case in the page."""
    for line in (REPO / "docs/release-criteria-1.0.md").read_text().split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if re.fullmatch(r"\d+\.\d+", cells[0]) and re.fullmatch(r"U|V|U, V", cells[-2]):
            yield cells[0], cells[-2], cells[-1]


def test_every_case_that_the_page_leaves_to_a_vm_has_a_place():
    page = {no: (where, state) for no, where, state in rows()}
    assert len(page) > 90
    here = {no for _, numbers, *_ in [*ec.CASES.values(), *ic.CASES.values(), *kc.CASES.values()] for no in numbers if not no.startswith("KI-")}
    assert here <= set(page) and set(ec.BY_HAND) <= set(page), "a number that the page does not have"
    assert not here & set(ec.BY_HAND)
    left = {no for no, (where, state) in page.items() if "V" in where and not state.startswith(("**shown**", "**open**"))}
    assert left - here - set(ec.BY_HAND) == set()


class Modules:
    """What a PC's kernel loads when a program asks for everything, in an image that closes some modules (KI-261)."""
    MARK = base64.b64encode(ec.ASK_FOR_MODULES.encode()).decode()
    FILES = {"tgos-closed-protocols.conf": {"sctp", "sctp_diag", "rds"}, "tgos-closed-traffic-control.conf": {"sch_hfsc", "act_meta_mark"}, "tgos-closed-tls.conf": {"bonding", "tls"}}
    BRINGS = {"bonding": {"bonding", "tls"}, "tls": {"tls"}, "sctp": {"sctp"}, "sctp_diag": {"sctp", "sctp_diag"}, "rds": {"rds"}, "sch_hfsc": {"sch_hfsc"}, "wireguard": {"wireguard"}, "vxlan": {"vxlan"}, "sch_htb": {"sch_htb"}}

    def __init__(self):
        self.files, self.empty, self.loaded, self.at_start = {f: set(m) for f, m in self.FILES.items()}, set(), set(), set()
        self.user, self.asked, self.ldisc, self.way_back_works, self.by_name, self.left_behind = 1000, 198, "0", True, True, False
        self.ring, self.bits, self.sysctl, self.now, self.sysctl_works, self.settings_stay = ("1", "ring"), "32", {}, {}, True, False
        self.aliases = sorted(set().union(*self.FILES.values()) | {"wireguard", "xt-u32"})
        self.cannot, self.bond, self.copy, self.copy_works, self.copy_opens = "9pnet act_meta_mark", False, False, True, {"sctp"}

    def ssh(self, command):
        if command == "cut -d' ' -f1 /proc/modules":
            return 0, "\n".join(sorted(self.loaded | self.at_start | {"amdgpu"}))
        if self.MARK in command:
            closed = set().union(*(m for f, m in self.files.items() if f not in self.empty), set())
            new = set().union(*(b for m, b in self.BRINGS.items() if m not in closed)) - self.loaded
            self.loaded |= new
            return 0, f"user {0 if '| sudo python3' in command else self.user} asks for what x lists\ncannot ask for: {self.cannot}\nasked {self.asked} aliases; came in all: {' '.join(sorted(new))}"
        if command.startswith("ls /usr/lib/modprobe.d/"):
            return 0, "\n".join(self.files)
        if command.startswith("cat /usr/lib/modprobe.d/tgos-closed-"):
            return 0, "".join(f"# {f}\n" + "".join(f"blacklist {m}\n" for m in sorted(names)) for f, names in {**self.FILES, **self.files}.items() if f in self.files)
        if command == "cat /proc/sys/dev/tty/ldisc_autoload":
            return 0, self.ldisc + "\n"
        if command == "sudo cat /proc/sys/vm/mmap_rnd_bits":                      # only root may read it
            return 0, self.now.get("60-tgos-address-layout.conf", self.bits) + "\n"
        if "c.syscall(425, 1, " in command:
            return 0, ("ring" if self.now.get("60-tgos-io-uring.conf") == "0" else self.ring[command.startswith("sudo ")]) + "\n"
        if command.startswith("sed -n 's/^alias .* //p' /usr/lib/modules/"):
            return 0, "\n".join(self.aliases)
        if (line := re.fullmatch("echo '[a-z_.]+ = ([0-9]+)' \\| sudo tee /etc/sysctl.d/([a-z0-9.-]+) >/dev/null", command)):
            self.sysctl[line[2]] = line[1]
            return 0, ""
        if command.startswith("cd /etc/sysctl.d && sudo rm "):
            self.sysctl = self.sysctl if self.settings_stay else {}
            return 0, ""
        if command.startswith("cd /etc/modprobe.d && sudo touch "):
            self.empty = set(command.split("touch ")[1].split()) if self.way_back_works else set()
        elif command.startswith("cd /etc/modprobe.d && sudo rm "):
            self.empty = self.empty if self.left_behind else set()
        elif command.startswith("sudo ip link add lab-bond type bond"):
            if "tgos-closed-tls.conf" not in self.empty and not self.bond:
                return 2, "Error: Unknown device type."
            self.loaded |= {"bonding", "tls"}
        elif command.startswith("sed '/^blacklist sctp$/d' "):
            self.copy = self.copy_works
        elif command == "sudo rm /etc/modprobe.d/tgos-closed-protocols.conf":
            self.copy = False
        elif command.startswith("python3 -c 'import socket; socket.socket(2, 1, 132)'"):
            self.loaded |= {"sctp"} if self.copy else set()
            return (0, "") if self.copy else (1, "OSError")
        elif command.startswith("python3 -c 'import socket; socket.socket(21, 5, 0)'"):
            self.loaded |= self.copy_opens & {"rds"}
            return (0, "") if "rds" in self.copy_opens else (1, "OSError")
        elif command == "sudo modprobe sctp && sudo modprobe sch_hfsc":
            self.loaded |= {"sctp", "sch_hfsc"} if self.by_name else set()
        else:
            return None
        return 0, ""


class Walk:
    """A walk that gives files fs-verity, and what others wait for meanwhile (KI-270)."""

    def __init__(self):
        self.polls, self.said, self.waits = 3, {"begin": 100.0, "end": 160.0, "enabled": 47000, "stop": None, "left": 0}, ["50.0 0.01"] * 20 + ["101.0 0.2"] * 50 + ["159.0 1.5", "170.0 9.0"]

    def ssh(self, command):
        if command == "systemctl is-active -q lab-walk.service":
            self.polls -= 1
            return (0, "") if self.polls > 0 else (3, "")
        if command == "cat /var/tmp/lab-walk.json":
            return 0, json.dumps(self.said) if self.said else ""
        if command == "cat /var/tmp/lab-other.txt":
            return 0, "\n".join(self.waits) + "\n171."
        return None


class Proof:
    """A PC whose initrd measures what it starts (D-115), with lab/tpm-between.py in front of its TPM. The keywords make a worse one."""
    MARK = base64.b64encode(ec.CHANGE_A_FILE.encode()).decode()

    def __init__(self):
        self.file, self.refuse, self.number, self.walked, self.walks_after_package = None, 0, 0, False, 0
        self.reads = self.stops = self.refuses = self.closed = True             # a changed file is not read; a start that cannot go on stops; the TPM's refusal is written down; nobody gets in then
        self.empty = self.once = False                                          # the second start measures nothing; a start that stops is the last one
        self.k11, self.k10, self.here = {"before": "fail", False: "pass", True: "fail"}, "pass", {False: "pass", True: "unknown"}
        self.others, self.lost, self.k13, self.k11_changed, self.tried = (), 0, "pass", "pass", []        # files of the initrd that are not the image's; how many it lacks
        self.said, self.init_cap, self.helper_cap = "This system has 1 added package: x", "000001fffffdffff", "4294836223"
        self.posture, self.pin, self.no_init, self.after_all = "tgos-posture:v2;lockdown=integrity", "composefs-verity:cfs-sha256:", "unpinned:init", ()
        self.refused_words = []
        self.obeys_fstab, self.sees_over, self.system_mounts, self.hotfix_works = False, True, True, True     # KI-314: False, True is the repaired initrd
        self.anew()

    def anew(self):
        self.changed, self.package, self.up, self.fstab, self.hotfix, self.runs_hotfix = {}, False, True, "", False, False

    def words(self):
        init = "/usr/lib/systemd/systemd" not in self.changed
        if self.sees_over and (self.runs_hotfix or self.obeys_fstab and "x-initrd.mount" in self.fstab):
            return ["enter-initrd", self.posture, "tgos-deployment:unpinned:mounted-over", "leave-initrd", "sysinit", "ready"]
        deployment = f"{self.pin}{'e' if self.package else 'f'}{'0' * 63}" if init else self.no_init
        return ["enter-initrd", self.posture, f"tgos-deployment:{deployment}", *(["leave-initrd", "sysinit", "ready"] if init or not self.stops else self.after_all)]

    def start(self, env):
        self.file, self.refuse, self.number = Path(env["LAB_TPM_LOG"]) if "LAB_TPM_LOG" in env else None, int(env.get("LAB_TPM_REFUSE", 0)), 0
        self.refused_words += [self.refuse] if self.refuse else []
        self.next()

    def next(self):
        """One start of the machine; one that stops is followed by the next one."""
        self.runs_hotfix, self.runs_fstab = self.hotfix and self.hotfix_works, self.fstab
        for _ in range(3):
            self.number += 1
            words, self.up = self.words(), True
            if self.refuse and self.stops:
                words = words[:self.refuse]
            self.up = "ready" in words
            if self.file:
                self.file.parent.mkdir(exist_ok=True)
                with self.file.open("a") as f:
                    f.write(json.dumps({"start": self.number}) + "\n")
                    for n, w in enumerate(() if self.empty and self.number == 2 and not self.up else words, 1):
                        f.write(json.dumps({"start": self.number, "extend": n, "sha256": ec.sha256(w), "refused": n == self.refuse and self.refuses}) + "\n")
            if self.up:
                return
            if self.once:
                break
        else:
            with self.file.open("a") as f:
                f.write(json.dumps({"start": self.number + 1}) + "\n")
        self.up = not self.closed

    def ssh(self, command):
        if not self.up:
            return 255, ""
        if command == "true" and self.number > 1 and not self.closed:
            return (0, "") if self.asked_after_the_starts() else (255, "")
        if "tgos-verity-migrate.service; while" in command:
            self.walked = True
            self.walks_after_package += self.package
            return 0, "tgos-verity-migrate: done"
        if self.MARK in command:
            how, path, n = command.split(" - ")[1].split()
            path = path if path.endswith("systemd") else f"{path}/a licence {n}"
            self.changed[path] = how
            self.tried.append((path.split("/")[-1], how))
            return 0, path
        if command.startswith("sudo cat '/usr/share/licenses"):
            return (1, "cat: Input/output error") if self.reads and command.split("'")[1] in self.changed else (0, "")
        if command == "sudo cat /run/log/systemd/tpm2-measure.log":
            return 0, "".join("\x1e" + json.dumps({"pcr": 11, "digests": [{"hashAlg": "sha256", "digest": ec.sha256(w)}], "content": {"string": w}}) + "\n" for w in self.words()).strip()
        if command.startswith("sed -n 's/^Cap"):
            return 0, "\n".join(["0000000000000000", self.init_cap] * 2 + ["0000000000000000", self.helper_cap if "; sudo cut " in command else "cut: Permission denied"])
        if "-m tgos status --json" in command:
            return 3, json.dumps({"checks": [{"id": i, "status": self.here[self.package], "detail": self.said} for i in ("K-11", "K-13")]})
        if "sudo lsinitrd -f " in command:
            return 0, "\n".join(f"{path} aa {'aa' if source not in self.others else 'bb'}" for path, (source, _) in list(ec.initramfs.FILES.items())[self.lost:])
        if command.endswith("| sudo tee -a /etc/fstab") and ec.OVER in command:
            self.fstab = command.split("'")[1]
            return 0, self.fstab
        if command == "sudo sed -i '$d' /etc/fstab":
            self.fstab = ""
            return 0, ""
        if command.startswith("sudo journalctl -b -o cat --no-pager -u sysroot-usr-"):
            return 0, "Mounted sysroot-usr-share-backgrounds.mount - /sysroot/usr/share/backgrounds." if self.obeys_fstab and self.runs_fstab else ""
        if command == f"findmnt -no FSTYPE {ec.OVER}":
            return (0, "tmpfs") if self.runs_fstab and self.system_mounts else (1, "")
        if command.startswith("sudo ostree admin unlock --hotfix"):
            self.hotfix = True
            return 0, "another"
        if command == "cat /usr/share/lab-another":
            return (0, "another") if self.runs_hotfix else (1, "cat: No such file")
        if "rpm-ostree install cowsay" in command or "rpm-ostree uninstall cowsay" in command:
            self.package = "uninstall" not in command
        return None

    def asked_after_the_starts(self):
        """A PC that lets somebody in only after its starts have ended: the case has to ask once more at the end."""
        self.asks = getattr(self, "asks", 0) + 1
        return self.asks > 1 or len(ec.pcr_11_by_start(self.file)) >= 3


class Dry(ec.Edge):
    """No VM: the commands are kept, and the answers are those of a healthy PC."""

    def __init__(self, tmp):
        super().__init__(ec.Report(tmp / "case.txt"), IMAGES, 1, 1, random.Random(1))
        self.dir, self.asked, self.now, self.next, self.last = tmp, [], "older", "older", "older"
        self.served, self.full, self.mode, self.runs_in = "older", False, "protected", "protected"
        self.slept, self.devices, self.stopped, self.year = 0, ["0000:00:00.0"], [], "2026"
        self.due_in, self.modules, self.walk, self.proof = 40000, Modules(), Walk(), Proof()
        self.failing = []
        self.refused = 'avc:  denied  { read } for comm="other" name="x"'
        self.usb, self.lang, self.window, self.sb, self.package = 0, "en_US.UTF-8", False, "on", False
        self.older_grub, self.old_menu, self.spaced, self.words, self.grub = False, False, False, "1", "a"
        (tmp / "vm.conf").write_text("NAME=x\nMEM=6144\nCPUS=4\n")
        (tmp / "disk.qcow2").write_text("")
        (tmp / "logs").mkdir()

    order = "12000000\n12000001\n60000000\n13000000"                             # TuneD up, greenboot's check begun and ended, logins allowed

    def lab(self, script, *args, **kw):
        assert (REPO / "lab" / script).exists()
        self.asked.append((script, *args))
        return 'Running\n{"public_key": "x"}\n' if script == "verifier-start.sh" else ""

    programs = {"xwininfo -root -tree": '0x20000a "Sign in to Steam": ("steamwebhelper" "steam")', "pgrep -c steamwebhelper": "7",
                "cat $HOME/lab-prefix/drive_c/said.txt": "Microsoft Windows 10.0.19045", "podman run --rm quay.io/podman/hello": "!... Hello Podman World ...!"}

    def second(self, name):
        (self.dir / name).mkdir()
        pc = Dry(self.dir / name)
        pc.name, pc.r = name, self.r
        return pc

    def ssh(self, command, timeout=900, given=None):
        """A healthy PC: an update that is asked for is loaded, but on a full disk."""
        self.asked.append(("ssh", command))
        for ask, answer in self.programs.items():
            if ask in command:
                return answer if isinstance(answer, tuple) else (0, answer)
        for part in (self.modules, self.walk, self.proof):
            if (answer := part.ssh(command)) is not None:
                return answer
        if command == "rpm-ostree status --json":
            return 0, json.dumps({"deployments": [
                {"version": "45-tgos.0.1.9", "container-image-reference-digest": IMAGES[n], "booted": n == self.now, "staged": n == self.next != self.now}
                for n in dict.fromkeys((self.next, self.now, self.last))]})
        self.full = "fallocate" in command or (self.full and "rm -f" not in command)
        if " cowsay" in command and "rpm-ostree" in command:
            self.package = "uninstall" not in command.rsplit("rpm-ostree", 1)[1]
        if ("uupd.service" in command and " start " in command or "bootc upgrade" in command) and not self.full and "lab-cut" not in command and not (self.package and self.served == "clash"):
            self.next = self.served
        if "tgos-updates desktop" in command:
            self.next = self.served
        if "nmcli dev disconnect" in command:
            self.awake = False
        if command.endswith("tgos-failed-updates status"):
            return 0, "The last update ended with an error"
        if "tgos attest" in command:
            verdict = {"eac_linux_v2_platform_requirements": {"failing": self.failing}}
            checks = [{"id": i, "status": s, "basis": "measured", "detail": "x"} for i, s in (("K-10", self.proof.k10), ("K-11", self.proof.k11_changed if self.proof.changed else self.proof.k11[self.proof.package if self.proof.walked else "before"]), ("K-13", self.proof.k13))]
            return 1 if self.failing else 3, json.dumps({"result": {"subject": {"ak_name": self.name, "ek_pseudonym": self.name}, "verdicts": verdict, "checks": checks}})
        if "/etc/motd.d/boot-status" in command:
            return 0, "Enforcing\nlrwxrwxrwx. 1 root root system_u:object_r:etc_t:s0 23 /etc/motd.d/boot-status -> /run/motd.d/boot-status\nGreenboot healthcheck passed - status is GREEN."
        if command == "cat /run/tgos-lab-full-said":
            return 0, "no room for one line"
        if "sudo python3 -I -" in command and "https://" not in command:
            return 0, "3 of 9 files of the repository have no fs-verity; ostree's setting: maybe"
        if "tgos-measure-deployment.service" in command:
            return 0, "tgos-measure-deployment: measuring 'tgos-deployment:composefs-verity:cfs-sha256:00' into PCR 11"
        if "NextElapseUSecRealtime uupd.timer" in command:
            return 0, f"Wed 2026-12-23 04:00:00 UTC\ninactive\n1797940000\n{1797940000 + self.due_in}"
        if "avc: +denied" in command:
            return 0, self.refused
        if command.startswith("sudo ostree fsck"):
            return 0, "fsck exit 0"
        if "last_attestation_check" in command:
            return 0, "False"
        if "tgos-updates back" in command:
            self.next = self.last
        if modes := re.findall(r"tgos mode (general|protected)", command):
            self.mode = modes[-1]
        if command == "sudo grub2-editenv - list | sort":
            return 0, "saved_entry=0" + ("\ntgos_mode_once=general" if self.mode == "general" else "")
        if found := re.search(r"set-locale LANG=(\S+)", command):
            self.lang = found[1]
        if "tgos-dashboard" in command:
            self.window = "cage" in command or self.window and "pkill" not in command
            return (0 if self.window else 1), ""
        if command.startswith("udevadm info"):
            return 0, "E: ID_INPUT_JOYSTICK=1\nE: TAGS=:uaccess:seat:"
        if "Lab twin pad" in command:
            return 0, "event5\nevent6"
        if command.startswith("findmnt /var/mnt/nas"):
            return 1, ""
        if self.sb == "off" and command == "sudo tgos status":
            return 1, "FAIL Secure Boot is off"
        if command == "tgos mode status":
            return 0, f"Current boot: {self.runs_in}"
        if "ActiveEnterTimestampMonotonic tuned.service" in command:
            return 0, self.order
        if "systemctl --failed" in command or command == ec.AGAIN:
            return 0, self.again if command == ec.AGAIN else ""
        if "exec systemctl suspend" in command:
            self.slept, self.awake = self.slept + 1, False
        if command.startswith("systemctl is-failed"):
            return 1, ""
        if "/boot/efi/lab-full.bin" in command:
            self.efi_full = "tee" in command
        if command.startswith("df --output=avail -B1M /boot/efi"):
            return 0, "5\nBOOT fedora"
        if command == "systemctl show -P Result bootloader-update.service":
            return 0, "exec-condition" if self.efi_full else "success"
        if command == "sudo bootupctl status --print-if-available":
            return 0, ""
        if command == "true":
            return (0 if self.awake else 255), ""
        if "sudo python3 -I - 'https://" in command:
            self.older_grub = True
        if command.startswith("sudo sha256sum /boot/efi/EFI/fedora/grubx64.efi"):
            return 0, self.grub * 64
        if command.startswith("sudo sh -c 'cmp -s /boot/efi/EFI/fedora/grubx64.efi"):
            return int(self.older_grub), ""
        if "unset sysroot.bootloader" in command:
            self.old_menu, self.spaced = True, False
        if command.startswith("sudo bootupctl migrate-static-grub-config"):
            self.old_menu = False
        self.spaced = self.spaced or '"static-configs": null/' in command
        if command == "sudo test -s /boot/grub2/grub.cfg":
            return int(self.spaced), ""
        if command == "rpm -q --qf '%{VERSION}' bootupd":
            return 0, "0.4.1"
        if "systemctl restart bootloader-update.service" in command:
            self.older_grub = self.old_menu = not self.updates_its_boot_loader
        if "kargs --append=lab.old=1" in command:
            self.words = "lab.old=1"
        if command == "cat /proc/cmdline":
            return 0, f"quiet {self.words}"
        if command == ec.MENU:
            return 0, "unset ../loader/grub.cfg" if self.old_menu else "none file"
        if command.endswith("base64 -w0"):
            return 0, base64.b64encode(b"\0" * 10240).decode()                      # an empty folder
        if command == "ls /sys/bus/pci/devices":
            return 0, "\n".join(self.devices)
        if command.startswith("sudo systemctl stop systemd-journald"):
            self.stopped = ["systemd-journald.service"]
        if "/dev/tcp/" in command:
            return 1, ""
        for ask, answer in (("cat /sys/power/suspend_stats/success", self.slept), ("cat /sys/bus/pci/devices/0000:09:00.0/iommu_group/type", "DMA-FQ"),
                            ("df --output=avail", 4096), ("cat /sys/class/rtc/rtc0/date", f"{self.year}-01-01"), ("date +%s", int(self.clock)),
                            ("systemctl show -P ActiveState greenboot-healthcheck.service", "failed"), ("cut -d. -f1 /proc/uptime", 200), ("systemctl show -P SubState lab-flatpak", "running"),
                            ("systemctl show -P ActiveState systemd-journald.service", "inactive" if self.stopped else "active"),
                            ("sudo journalctl -b -1 -u ostree-finalize-staged.service -u uupd.service", "No space left on device")):
            if command.startswith(ask):
                return 0, str(answer)
        for ask, answer in (("ls /sys/bus/usb/devices", self.usb), ("sudo systemctl show-environment", f"LANG={self.lang}"), ("sudo timeout 5 head -c 24 /dev/input/event5", 24),
                            ("sudo timeout 5 head -c 24 /dev/input/event6", 0), ("sudo journalctl -k -b --no-pager | grep -c 'I/O error", 7),
                            ("systemctl list-units --state=active", "tgos-protected-hardening.service")):
            if command.startswith(ask):
                return 0, str(answer)
        return (3 if "tgos status" in command else 0), "1"

    clock, again, awake, efi_full = 0.0, "", True, False

    def start(self, extra="", wait=True, sb="on", **env):
        super().start(extra, wait, sb, **env)
        self.proof.start(env)
        self.usb, self.sb = 4 if "usb-hub" in extra else 0, sb
        base = re.search(r"-rtc base=(\S+)", extra)
        self.clock = calendar.timegm(time.strptime(base[1], "%Y-%m-%dT%H:%M:%S")) if base else time.time()
        self.year = base[1][:4] if base else "2026"

    def up(self, limit=600):
        return ""

    updates_its_boot_loader = True

    def restart(self):
        self.proof.next()
        if self.updates_its_boot_loader:
            self.older_grub = self.old_menu = False
        self.modules.loaded, self.modules.now = set(), dict(self.modules.sysctl) if self.modules.sysctl_works else {}
        self.last, self.now = (self.now, self.next) if self.next not in (self.now, "hang") else (self.last, self.now)
        self.next = self.now
        if self.updates_its_boot_loader and self.now != "before":
            self.grub = "b"                                                       # and an older version leaves it there
        self.runs_in, self.mode = self.mode, "protected"                          # General is a choice for one start

    def another_start(self, old, limit=360):
        self.restart()

    def off(self):
        self.restart()                                                            # an ordinary shutdown writes a loaded update into the menu

    def until_login(self, *a, choose_at=None, **kw):
        stops = 4 if self.next == "hang" else 0
        self.restart()
        return ["stopped"] * stops + ["login"] if choose_at is None else ["stopped"] * choose_at + ["second entry chosen", "login"]

    ends = "system"

    def start_ends_in(self, limit=420):
        self.again_now = not getattr(self, "again_now", False)
        return "restarted" if self.again_now and self.ends == "system" and not self.r.good else self.ends

    def revert(self, snapshot):
        self.now = self.next = self.last = "older"
        self.proof.anew()

    def running(self):
        return False

    def qmp(self, command, **arguments):
        self.asked.append((command, arguments))
        self.awake = self.awake or command in ("send-key", "set_link")
        if command == "device_add":
            self.devices.append("0000:09:00.0")
        if command == "device_del" and arguments == {"id": "hub"}:
            self.usb = 0
        return {}

    def serve(self, name, address=""):
        self.served = name
        return IMAGES[name]


@pytest.mark.parametrize("name", ec.CASES)
def test_a_case_runs_to_its_end_and_asks_the_shell_nothing_it_cannot_read(name, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    layers = json.dumps({"layers": [{"size": 5}, {"size": 1 << 30}, {"size": 34}]})
    monkeypatch.setattr(ec, "run", lambda *a, **kw: (Path(a[5]).write_text("") if a[0] == "qemu-img" else None) or subprocess.CompletedProcess(a, 0, layers))
    v = Dry(tmp_path)
    if ec.CASES[name][4]:
        v.now = v.next = v.last = "before"
    ec.CASES[name][0](v)
    assert v.r.good and not v.r.bad, "a check that a healthy PC does not pass"
    for kind, *rest in v.asked:
        if kind == "ssh":
            done = subprocess.run(["bash", "-n", "-c", rest[0]], capture_output=True, text=True)
            assert done.returncode == 0, f"{rest[0]}\n{done.stderr}"
        if kind == "vm-start.sh" and "--extra" in rest:
            assert "'" not in rest[-1] and '"' not in rest[-1]                    # vm-start.sh splits it at spaces
    assert "MEM=6144" in (tmp_path / "vm.conf").read_text()                       # what a case changes in the VM's settings goes back


@pytest.mark.parametrize("order", ["0\n12000001\n80000000\n75000000", "42000000\n12000001\n60000000\n43000000"], ids=["TuneD gave up", "TuneD waited"])
def test_the_lab_notices_a_tuned_that_waited_for_the_way_back(order, tmp_path, monkeypatch):
    """KI-281: a TuneD that waits and does not give up counts too, because the login waited with it."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.order = order
    ec.CASES["cuts-with-a-broken-update"][0](v)
    assert v.r.bad == 1 and "FAILED: round 1, the start that made the way back permanent: TuneD was up before greenboot's check began" in (tmp_path / "case.txt").read_text()


class Idle(Dry):
    """The same PC, on which what the case is about does not happen."""
    ends = "firmware page"
    updates_its_boot_loader = False

    def ssh(self, command, timeout=900, given=None):
        if command.startswith("systemctl is-failed") or "exec systemctl suspend" in command:       # the sleep is refused
            return 0, ""
        if command.startswith("df --output=avail -B1M /boot/efi") or command == "systemctl show -P Result bootloader-update.service":
            return 0, "exit-code"                                                      # bootupd ran, and failed
        rc, text = super().ssh(command, timeout)
        if command == "systemctl show -P SubState lab-flatpak":
            return 0, "exited"
        if command.startswith("df --output=avail"):
            return 0, str(300 << 20)
        if command.startswith("cat /sys/class/rtc/rtc0/date"):
            return 0, time.strftime("%Y-%m-%d")
        if command == "systemctl show -P ActiveState systemd-journald.service":
            return 0, "active"
        if command == "pgrep -f bin/tgos-dashboard" or command.startswith("sudo timeout 5 head -c 24 /dev/input/"):
            return 0, "24"
        if command.startswith("sudo journalctl -k -b --no-pager | grep -c 'I/O error") or command.startswith("sudo systemctl show-environment"):
            return 1, "0"
        if command == "sudo grub2-editenv - list | sort":
            return 0, "saved_entry=0"
        if command == "sudo tgos status" and self.sb == "off":
            return 3, "met_on_virtual_tpm"
        if command == "systemctl is-active -q tgos-protected-sysctl.service":
            return 3, ""
        if command == "systemctl show -P ActiveState greenboot-healthcheck.service":
            return 0, "active"
        return rc, text

    def qmp(self, command, **arguments):
        return {}

    def until_login(self, *a, **kw):
        self.now = self.next if self.next != "hang" else self.now
        self.next = self.now
        return ["login"]


@pytest.mark.parametrize("name, words", [
    ("a-single-version-that-fails-its-check", ["the starts that greenboot made: ['firmware page']", "start 1 by hand: firmware page"]),
    ("neither-version-passes", ["stopped at each of its four starts", "still restarts the PC"]),
    ("older-version-chosen-while-the-way-back-is-pending", ["chosen after two stopped starts"]),
    ("an-old-version-loads-one-that-hangs", ["the update starts five times in a row"]), ("wrong-clocks", ["the clock chip says"]),
    ("a-new-boot-loader-on-a-full-efi-partition", ["MB free on the EFI partition", "was put off", "the next start updates it"]),
    ("a-firmware-without-the-2023-certificate", ["at this start: the boot loader's update service", "at this start: the image's GRUB", "at the next start: the image's GRUB"]),
    ("an-old-boot-menu-and-a-newer-bootupd", ["with bootupd 0.4.1: the image's GRUB", "the menu is bootupd's own now"]),
    ("a-new-grub-with-the-update", ["at this start: the boot loader's update service", "the update brought another GRUB"]),
    ("a-new-grub-with-the-update-and-the-2011-certificates", ["at this start: the boot loader's update service", "the update brought another GRUB"]),
    ("an-old-boot-menu-and-the-2011-certificates", ["at this start: the boot loader's update service", "at this start: the image's GRUB", "the menu is bootupd's own now", "stops at each of its four starts"]),
    ("full-boot-partition", ["/boot is full but for"]), ("sleep-with-a-loaded-update", ["the kernel says that it slept"]),
    ("services-go-and-come", ["the journal has ended", "tgos-protected-sysctl.service runs again"]), ("fifty-sleeps", ["did not sleep"]),
    ("sleep-while-a-flatpak-is-installed", ["the download runs", "the PC slept"]),
    ("a-device-after-the-check", ["one more PCI device: none"]),
    ("a-disk-with-read-errors", ["the kernel saw read errors: 0"]), ("a-usb-hub-goes", ["all four are gone"]), ("another-language", ["the system's language: 0"]),
    ("two-controllers-with-the-same-ids", ["only one of the two reports the button"]), ("the-dashboard-ends", ["the dashboard has ended"]),
    ("general-mode-chosen-and-taken-back", ["General mode is chosen"]), ("a-firmware-update-that-loses-the-settings", ["Secure Boot is named"]), ("the-worst-possible-tuesday", ["while the update came"])])
def test_a_case_that_did_not_happen_does_not_pass(name, words, tmp_path, monkeypatch):
    """Second review of D-176, 6: a check of the end alone is content when nothing was cut off, chosen, filled or put to sleep."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "disk", lambda v, name, size: tmp_path / name)                 # no qemu-img needed
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))                    # and no virt-fw-vars
    (tmp_path / "stick").write_text("")
    v = Idle(tmp_path)
    ec.CASES[name][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    for w in words:
        assert any(w in line for line in failed), failed


def test_a_vm_of_the_installer_has_all_that_a_restart_needs():
    """The installer's PC is a Vm and no Edge: a restart that asked for the console's length ended its cases with an AttributeError (E-417, first run)."""
    used = set(re.findall(r"self\.(\w+)", inspect.getsource(ec.Vm)))
    pc = ic.Pc(ec.Report(Path("/dev/null")), Path("x.iso"))
    assert "console_length" in used and [n for n in sorted(used) if not hasattr(pc, n)] == []


@pytest.mark.parametrize("slower", [1.0, 10.0])
def test_a_slower_vm_gets_longer_limits_here_and_inside(slower, tmp_path, monkeypatch):
    seen, slept = [], []
    monkeypatch.setattr(ec, "SLOWER", slower)
    monkeypatch.setattr(ec, "run", lambda *a, timeout, **kw: seen.append((a[-1], timeout)) or subprocess.CompletedProcess(a, 0, "7"))
    monkeypatch.setattr(ec.time, "sleep", slept.append)
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    assert ec.Vm.ssh(v, "for i in $(seq 200); do [ x ] || sleep 3; done; sudo timeout 300 y; for i in $(seq 32); do z; done", 60) == (0, "7")
    n = int(slower)
    assert seen == [(f"for i in $(seq {200 * n}); do [ x ] || sleep 3; done; sudo timeout {300 * n} y; for i in $(seq 32); do z; done", 60 * slower)]
    ec.wait(5)
    assert slept == [5 * slower]


def test_an_installed_version_is_tested_without_images(tmp_path, monkeypatch):
    """--installed: the VM's own version is "older", and a case that loads an update says why it cannot go on."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.images, v.serve = {}, lambda name: ec.Edge.serve(v, name)
    ec.as_installed(v, "installed")
    assert v.images == {"older": IMAGES["older"]} and not v.r.bad
    assert [a[:4] for a in v.asked if a[0] == "vm-snapshot.sh"] == [("vm-snapshot.sh", "tgos-dev", "create", "edge-base")]
    ec.CASES["checks-under-load"][0](v)
    assert not v.r.bad
    with pytest.raises(ec.Failed, match="--installed does not make"):
        ec.CASES["the-memory-changes"][0](v)


def test_a_service_that_is_started_again_and_again_fails_the_case(tmp_path):
    """KI-228: cardwired.service ended every few seconds, and neither `systemctl --failed` nor greenboot's check said a word."""
    show = ("NRestarts=0\nId=a.service\nSubState=running\n\nNRestarts=16\nId=cardwired.service\nSubState=start\n\nId=b.service\nNRestarts=2\nSubState=running\n\n"
            "NRestarts=1\nId=slow.service\nSubState=auto-restart\n\nNRestarts=0\nId=uupd.service\nSubState=auto-restart\n")     # uupd's own second try is no loop
    awk = ec.AGAIN.split(" | ", 1)[1]
    assert subprocess.run(["bash", "-c", awk], input=show, capture_output=True, text=True).stdout == "cardwired.service (16 times) slow.service (1 times) "
    v = Dry(tmp_path)
    v.runs("older", "a start")
    assert not v.r.bad
    v.again = "cardwired.service (16 times)"
    v.runs("older", "a start")
    assert v.r.bad == 1


def console(tmp_path, parts, monkeypatch):
    """A Vm whose console says PARTS, one after each reset."""
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs/serial.log"
    log.write_text("an old start\nlogin: ")
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    v.dir, v.typed, resets = tmp_path, [], []
    real = time.sleep

    def write():
        real(0.4)                                                                 # after until_login has gone to the end of the log
        with log.open("a") as f:
            f.write(parts.pop(0))
    v.qmp = lambda c, **kw: (resets.append(c), threading.Thread(target=write).start())
    v.type = v.typed.append
    v.resets = resets
    monkeypatch.setattr(ec.time, "sleep", lambda s: real(min(s, 0.05)))
    threading.Thread(target=write).start()
    return v


def test_starts_that_stop_are_reset_until_the_login_comes(tmp_path, monkeypatch):
    v = console(tmp_path, ["GRUB\nYou are in emergency mode. ", "GRUB\nYou are in emergency mode. ", "GRUB\nbazzite login: "], monkeypatch)
    assert ec.Vm.until_login(v, limit=20) == ["stopped", "stopped", "login"]
    assert v.resets == ["system_reset"] * 2 and v.typed == []


def test_the_second_entry_is_chosen_once(tmp_path, monkeypatch):
    v = console(tmp_path, ["GRUB\nYou are in emergency mode. ", "GNU GRUB  version 2.12\n", "never"], monkeypatch)
    late = threading.Timer(1.5, lambda: (tmp_path / "logs/serial.log").open("a").write("login: "))
    late.start()
    assert ec.Vm.until_login(v, limit=20, choose_at=1) == ["stopped", "second entry chosen", "login"]
    assert v.typed == ["\x1b[B\r"]


def test_a_vm_that_says_nothing_ends_the_case(tmp_path, monkeypatch):
    v = console(tmp_path, ["GRUB\n"], monkeypatch)
    with pytest.raises(ec.Failed, match="neither the login nor"):
        ec.Vm.until_login(v, limit=1)


def test_the_qmp_socket_s_events_are_passed_over(tmp_path):
    import socket
    (tmp_path / "run").mkdir()
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "run/qmp.sock"))
    server.listen()

    def answer():
        c, _ = server.accept()
        f = c.makefile("rw")
        for text in ('{"QMP": {}}', '{"return": {}}', '{"event": "RESET"}\n{"error": {"desc": "no such device"}}'):
            f.write(text + "\n")
            f.flush()
            f.readline()
    threading.Thread(target=answer, daemon=True).start()
    v = Dry.__new__(Dry)
    v.dir = tmp_path
    with pytest.raises(ec.Failed, match="no such device"):
        ec.Vm.qmp(v, "device_del", id="x")
    server.close()


def test_where_a_start_ends(tmp_path, monkeypatch):
    """The firmware's page is read from the console; a system has to stay for a while, and a restart shows as another boot id."""
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs/serial.log"
    log.write_text("Boot Manager Device Manager of an earlier start")
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    v.dir, clock = tmp_path, [0.0]
    monkeypatch.setattr(ec.time, "time", lambda: clock[0])
    monkeypatch.setattr(ec.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    v.ssh = lambda command, timeout=0: (0, "a")
    assert ec.Vm.start_ends_in(v) == "system" and clock[0] > 90
    clock[0] = 0.0
    v.ssh = lambda command, timeout=0: (0, "a" if clock[0] < 40 else "b")
    assert ec.Vm.start_ends_in(v) == "restarted"
    v.ssh = lambda command, timeout=0: (255, log.open("a").write("> Device Manager\n> Boot Manager") and "")
    assert ec.Vm.start_ends_in(v) == "firmware page"
    v.ssh, clock[0] = lambda command, timeout=0: (255, ""), 0.0
    assert ec.Vm.start_ends_in(v) == "nothing seen"


@pytest.mark.parametrize("partitions", [ic.WHOLE_DISK.format("vda"), ic.FREE_SPACE])
def test_the_answers_for_the_installer(partitions, tmp_path, monkeypatch):
    """lab/install-cases.py: the lab's login, the partitions of the case and the stick's own text, and nothing left to fill in. The stick itself is not changed."""
    lab, asked = tmp_path / "lab", []
    (lab / "keys").mkdir(parents=True)
    (lab / "keys/lab_ed25519.pub").write_text("ssh-ed25519 AAAA lab\n")

    def run(*cmd, **kw):
        asked.append(cmd)
        if "-extract" in cmd:
            Path(cmd[-1]).write_text("%include /run/install/repo/osbuild-base.ks\nxconfig --startxonboot\n" if cmd[-2] == "/osbuild.ks" else "ostreecontainer --url=/x\n")
        return subprocess.CompletedProcess(cmd, 0, "$6$hash\n")
    monkeypatch.setattr(ic, "LAB", lab)
    monkeypatch.setattr(ic, "run", run)
    v = ic.Pc(ec.Report(tmp_path / "case.txt"), tmp_path / "x.iso")
    v.work = tmp_path
    v.answers(partitions)
    ks = (tmp_path / "oemdrv/ks.cfg").read_text()
    commands = [line.split()[0] for line in re.sub(r"^%.*?^%end$", "", ks, flags=re.S | re.M).splitlines() if line and not line.startswith("#")]
    assert commands.count("ignoredisk") == commands.count("autopart") == commands.count("clearpart") == 1
    assert ks.count("ostreecontainer --url=/x") == 1 and "%include" not in ks and "ssh-ed25519 AAAA lab" in ks and "$6$hash" in ks
    assert not re.search(r"@[A-Z_]+@", ks) and "LAB-ONERROR" in ks
    assert not [c for c in asked if str(tmp_path / "x.iso") in map(str, c) and "-extract" not in c]


def test_the_typed_password_is_the_one_of_the_installation():
    """The keys of the German keyboard, by the names of the same places on an American one, as lab/vm-display.py wants them."""
    places = {"bracket_left": "\u00fc", "minus": "\u00df", "slash": "-", "y": "z", "z": "y", "alt_r-q": "@", "alt_r-e": "\u20ac", "shift-g": "G"}
    password, keys = ic.GERMAN
    assert "".join(places.get(k, k) for k in keys) == password


def test_versions_with_other_keys(tmp_path):
    """lab/key-cases.py: each version ships its two keys in the place of TGOS's, is signed with the keys that the table names and nothing else, and has a number of its own."""
    shop, root = kc.Shop(tmp_path), tmp_path / "root/usr/share/tgos"
    root.mkdir(parents=True)
    (root / "image-info.json").write_text(json.dumps({"tgos_version": "0.1.9", "update_source": "x"}))
    config = {"created": "2026-12-01T00:00:00Z", "config": {"Labels": {"org.opencontainers.image.version": "45.1-tgos.0.1.9"}}, "rootfs": {"diff_ids": []}, "history": []}
    shop.name("pc", shop.put(json.dumps({"schemaVersion": 2, "config": {"digest": shop.put(json.dumps(config).encode())}, "layers": []}).encode()))
    kc.make(shop, tmp_path / "root")
    tags, numbers = json.loads((tmp_path / "tags.json").read_text())[kc.OURS], []
    assert tags["stable"] == shop.name("one")
    for name, (ships, signed) in kc.VERSIONS.items():
        digest = shop.name(name)
        manifest = shop.json(digest)
        numbers.append(shop.json(manifest["config"]["digest"])["config"]["Labels"]["version"])
        with tarfile.open(shop.blobs / manifest["layers"][-1]["digest"][7:]) as t:
            assert [t.extractfile(f).read() for f in kc.images.KEY_FILES] == [shop.public(k) for k in ships]
        sig = tags.get(digest.replace(":", "-") + ".sig")
        assert (sig is None) == (name == "unsigned")
        found = ""
        for layer in shop.json(sig)["layers"] if sig else []:
            said = shop.blobs / layer["digest"][7:]
            (tmp_path / "sig").write_bytes(base64.b64decode(layer["annotations"]["dev.cosignproject.cosign/signature"]))
            for k in "ABCD":
                (tmp_path / "pub").write_bytes(shop.public(k))
                ok = subprocess.run(["openssl", "dgst", "-sha256", "-verify", tmp_path / "pub", "-signature", tmp_path / "sig", said], capture_output=True).returncode == 0
                found += k if ok else ""
            assert (json.loads(said.read_text())["critical"]["image"]["docker-manifest-digest"] == digest) == (name != "mixed-up")
        assert found == (signed or ("C" if name == "mixed-up" else ""))
    assert len(set(numbers)) == len(kc.VERSIONS) and numbers[0] == "45.1-tgos.0.1.10"


def test_the_console_is_shown_without_what_systemd_repeats(tmp_path):
    v = Dry(tmp_path)
    log = v.dir / "logs/serial.log"
    assert v.console() == ""
    log.write_text("an earlier start\n")
    v.console_from = v.console_length()
    with log.open("a") as f:
        f.write("BdsDxe: starting Boot0001\r\n" + "".join(f"\x1b[K[{'*' * (n % 3)}   ] Job dev-zram0.device/start running ({n}s / 1min 30s)\r\n" for n in range(60))
                + "\x1b[0;1;31mFAILED\x1b[0m zram\r\n[  *** ] M\r\n")
    assert v.console().splitlines() == ["BdsDxe: starting Boot0001", "[   ] Job dev-zram0.device/start running (0s / 1min 30s)", "FAILED", "zram", "[  *** ] M"]


@pytest.mark.parametrize("hosts", ["10.0.2.2 registry.tgos.lab\n", None])
def test_a_month_without_the_internet_cuts_the_registry_off_on_both_kinds_of_disk(hosts, tmp_path, monkeypatch):
    """The registry's line in /etc/hosts as lab/image-update-test.sh writes it, and as lab/cloud/install-disk.sh does."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    line = hosts or re.search(r'printf "(10\.0\.2\.2 [^"]*)" >>\$E/hosts', (REPO / "lab/cloud/install-disk.sh").read_text())[1].replace("\\n", "\n")
    f = tmp_path / "hosts"
    f.write_text("127.0.0.1 localhost\n" + line)
    seen = []
    v = Dry(tmp_path)
    ec.CASES["a-month-without-the-internet"][0](v)
    for _, command, *_ in (x for x in v.asked if x[0] == "ssh" and "/etc/hosts" in x[1]):
        sed = re.search(r"sed -i '[^']+' /etc/hosts", command)[0].replace("/etc/hosts", str(f))
        subprocess.run(["bash", "-c", sed], check=True)
        seen.append(re.search(r"(\S+) .*registry\.tgos\.lab", f.read_text())[1])
    assert seen == ["10.0.2.99", "10.0.2.2"]


@pytest.mark.parametrize("name", kc.CASES)
def test_the_cases_of_the_keys_hold_together(name, tmp_path, monkeypatch):
    """A PC that loads what is signed with a key it trusts, and nothing else, passes; one that loads everything does not pass the cases that have to refuse something."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)

    class Shop:
        def name(self, n):
            return "sha256:" + str(list(kc.VERSIONS).index(n)) * 64

        def public(self, k):
            return f"key {k}\n".encode()

        def json(self, digest):
            return {"config": {"digest": digest, "Labels": {"version": "45-tgos.0.1." + digest[-1]}}}

    class Keys(kc.Pc):
        careful, now, staged, stable = True, "one", "", "one"

        def serve(self, n):
            self.stable = n
            return self.images[n]

        def load(self, n):
            if not self.careful or set(kc.VERSIONS[self.now][0]) & set(kc.VERSIONS[n][1]):
                self.staged = n

        def ssh(self, command, timeout=900):
            assert subprocess.run(["bash", "-n", "-c", command]).returncode == 0
            if command == "rpm-ostree status --json":
                return 0, json.dumps({"deployments": [{"version": "x", "container-image-reference-digest": self.images[n], "booted": n == self.now, "staged": n == self.staged}
                                                      for n in dict.fromkeys(filter(None, (self.staged, self.now)))]})
            if "systemctl start uupd.service" in command:
                self.load(self.stable)
            if m := re.search(r"bootc switch .*:(\S+) 2>&1", command):
                self.load(self.stable if m[1] == "stable" else list(kc.VERSIONS)[int(m[1][-1])])
            if "cat tgos-updates.pub" in command:
                return 0, "".join(f"key {k}\n" for k in kc.VERSIONS[self.now][0]).strip()
            return (3 if "tgos status" in command else 0), "" if command == ec.AGAIN else "Source image rejected: None of the signatures were accepted"

        def restart(self):
            self.now, self.staged = self.staged or self.now, ""
    v = Keys(ec.Report(tmp_path / "a.txt"), Shop())
    kc.CASES[name][0](v)
    assert v.r.good and not v.r.bad, (tmp_path / "a.txt").read_text()
    v = Keys(ec.Report(tmp_path / "b.txt"), Shop())
    v.careful = False
    kc.CASES[name][0](v)
    assert (v.r.bad > 0) == (name not in ("the-main-key-is-lost", "an-old-key-signs-along"))


@pytest.mark.parametrize("refused, passes", [
    ("", True), ('avc:  denied  { read } for comm="other" name="x"', True),
    ('avc:  denied  { write } for comm="greenboot" name="motd.d"', False), ('avc:  denied  { read } for comm="sshd" name="boot-status"', False)])
def test_a_line_that_selinux_refuses_fails_the_full_disk(refused, passes, tmp_path):
    v = Dry(tmp_path)
    v.refused = refused
    ec.line_for_the_login(v)
    assert bool(v.r.bad) == (not passes)
    assert (refused or "nothing") in (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("comm, passes", [("chattr", False), ("tgos-desktop-ca", False), ("other", True)])
def test_a_step_that_selinux_refuses_fails_the_desktop_on_a_full_disk(comm, passes, tmp_path):
    v = Dry(tmp_path)
    v.refused = f'avc:  denied  {{ setattr }} for comm="{comm}" name=".cache" scontext=x'
    ec.the_desktop_on_a_full_disk(v)
    assert (v.r.bad == 0) == passes, (tmp_path / "case.txt").read_text()


def test_ausearch_reads_the_logs_and_not_its_input():
    """Without a terminal, as through ssh, ausearch reads its standard input unless it gets --input-logs: "<no matches>" then means nothing."""
    for f in (Path(ec.__file__).parent).rglob("*"):
        if f.is_file() and f.suffix in (".py", ".sh"):
            for line in f.read_text().splitlines():
                if "ausearch -" in line:
                    assert "ausearch --input-logs" in line and "</dev/null" in line, f"{f.name}: {line.strip()}"


def test_a_daily_update_that_waits_until_2035_fails_the_wrong_clocks(tmp_path):
    v = Dry(tmp_path)
    v.due_in = 8 * 365 * 86400
    ec.wrong_clocks(v)
    assert v.r.bad == 1 and "FAILED: the daily update that ran last in 2035" in (tmp_path / "case.txt").read_text()


def shifted(what):
    """The TPM gets other words than the log of systemd holds."""
    words = Proof.words
    what.words = lambda: ["enter-initrd", *words(what)] if sys._getframe(1).f_code.co_name == "next" else words(what)


def proof(tmp_path, monkeypatch, change=lambda p: None):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    clock = iter(range(0, 10**9, 60))
    monkeypatch.setattr(ec.time, "time", lambda: next(clock))
    monkeypatch.setattr(ec, "run", lambda *a, **k: None)
    v = Dry(tmp_path)
    change(v.proof)
    ec.what_a_protected_start_proves(v)
    return v, [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]


@pytest.mark.parametrize("change, says", [
    ({"reads": False}, "whoever reads it gets an error"), ({"stops": False}, "the TPM refuses the word for the deployment, start 1"), ({"stops": False}, "the system's init is gone"),
    ({"stops": False}, "the TPM refuses the word for the end of the initrd, start 1"), ({"once": True}, "the PC started again by itself, twice (0 starts ended)"),
    ({"empty": True}, "one bit of the system's init is changed, start 2: PCR 11 was given 0 words"), ({"empty": True}, "the TPM refuses the word for the start of the initrd, start 2: PCR 11 was given 0 words"),
    ({"closed": False}, "the system's init is gone: its system was not reached"), ({"refuses": False}, "the TPM refuses the word for the security state, start 1"),
    ({"after_all": ["tgos-emergency"]}, "the system's init is gone, start 1: PCR 11 was given 4 words"), ({"no_init": "unpinned:other"}, "one bit of the system's init is changed, start 1"), ({"k11": {"before": "fail", False: "fail", True: "fail"}}, "an ordinary start: K-11 is"),
    ({"k11": {"before": "fail", False: "pass", True: "pass"}}, "a PC with an added package"), ({"k11": {"before": "pass", False: "pass", True: "fail"}}, "a start before the files have fs-verity"),
    ({"k10": "fail"}, "the verifier's list names this kernel and initrd"), ({"here": {False: "unknown", True: "unknown"}}, "on the PC itself with the same lists"),
    ({"here": {False: "pass", True: "fail"}}, 'and on the PC itself it is "fail"'), ({"said": "a verifier with a later list can judge it"}, 'and on the PC itself it is "unknown" and names the reason'),
    ({"others": ("tgos-measure-deployment.sh",)}, "are in the initrd as they are in the image, but"), ({"others": ("tgos-pcr-cap.conf",)}, "are in the initrd as they are in the image, but"),
    ({"others": ("tgos-crash-reboot.conf",)}, "are in the initrd as they are in the image, but"), ({"lost": 2}, "all 16 files"), ({"k13": "fail"}, "the security state is as it has to be (K-13)"),
    ({"k11_changed": "fail"}, "what was measured is still the published system"), ({"init_cap": "000001ffffffffff"}, "have CAP_SYS_RAWIO"), ({"helper_cap": "4294967295"}, "have CAP_SYS_RAWIO"),
    ({"posture": "tgos-other:v2"}, "an ordinary start measures the barrier"), ({"pin": "composefs:cfs-sha256:"}, "an ordinary start measures the barrier"),
    (shifted, "the TPM was given these words")], ids=lambda x: x if isinstance(x, str) else "shifted" if callable(x) else ",".join(x))
def test_the_case_of_the_proof_sees_a_pc_that_proves_less(change, says, tmp_path, monkeypatch):
    """What lets K-11 count on this initrd (D-121 point 4), one thing after the other, fails the case when it is not so."""
    failed = proof(tmp_path, monkeypatch, change if callable(change) else lambda p: p.__dict__.update(change))[1]
    assert any(says in line for line in failed), failed


def test_the_case_of_the_proof_tries_all_it_says(tmp_path, monkeypatch):
    given, lab = [], Dry.lab
    monkeypatch.setattr(Dry, "lab", lambda self, script, *a, **kw: given.append((script, kw.get("VERIFIER_DATA"))) or lab(self, script, *a, **kw))
    v, failed = proof(tmp_path, monkeypatch)
    said = (tmp_path / "case.txt").read_text()
    assert v.proof.tried == [("a licence 0", "plain"), ("a licence 1", "verity"), ("systemd", "verity"), ("systemd", "gone")]
    assert not failed and v.proof.refused_words == [1, 2, 3, 4] and v.proof.walks_after_package == 1 and said.count("tgos-verity-migrate: done") == 3 and [d for s, d in given if s == "verifier-start.sh"] == [None]
    assert len(re.findall(r"^\+\+\+ ok: .*, start [12]: PCR 11 was given", said, re.M)) == 12 and "a changed files" not in said


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"obeys_fstab": True, "sees_over": False}, "the initrd mounted nothing that /etc/fstab asks for"),                       # 0.1.9, and what it says of a hotfix
    ({"obeys_fstab": True, "sees_over": False}, "and says that something lies over the measured system"), ({"obeys_fstab": True}, "the start measured the same system files"),
    ({"sees_over": False}, "and says that something lies over the measured system"), ({"system_mounts": False}, "so the line was a good one"),
    ({"hotfix_works": False}, "the next start runs what root wrote into it"), ({"pin": "composefs:cfs-sha256:"}, "a start as usual says which system files it starts")],
    ids=lambda x: x if isinstance(x, str) else ",".join(x or ["healthy"]) if isinstance(x, dict) else "passes")
def test_the_case_of_the_mounts_sees_what_lies_over_the_system(change, says, tmp_path):
    v = Dry(tmp_path)
    v.proof.__dict__.update(change)
    ec.what_is_mounted_over_the_measured_system(v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert any(says in line for line in failed) if says else not failed, failed


def test_the_program_of_that_case_changes_one_file(tmp_path):
    """CHANGE_A_FILE itself, below a folder that stands for / : one bit of the object, the other files as they were, and nothing for a file that is in no object."""
    root, repo = tmp_path / "sysroot/ostree/deploy/x/deploy/y.0", tmp_path / "sysroot/ostree/repo/objects/ab"
    (root / "usr/share/licenses/a").mkdir(parents=True)
    repo.mkdir(parents=True)
    for n in range(3):
        (repo / f"{n}.file").write_bytes(bytes([n]) * 5000)
        os.link(repo / f"{n}.file", root / f"usr/share/licenses/a/{n}")
    (repo / "small.file").write_bytes(b"x")
    os.link(repo / "small.file", root / "usr/share/licenses/0")
    program = (ec.CHANGE_A_FILE.replace('subprocess.run(["mount", "-o", "remount,rw", "/sysroot"], check=True)', "").replace("/proc/cmdline", str(tmp_path / "cmdline"))
               .replace('"/sysroot', f'"{tmp_path}/sysroot'))
    (tmp_path / "cmdline").write_text("quiet ostree=/ostree/deploy/x/deploy/y.0 rw")

    def change(how, path, n):
        return subprocess.run([sys.executable, "-I", "-", how, path, str(n)], input=program, text=True, capture_output=True)
    assert change("plain", "/usr/share/licenses", 1).stdout == "/usr/share/licenses/a/1\n"
    assert (repo / "1.file").read_bytes() == b"\1" * 4999 + b"\0" and sorted(x.name for x in repo.iterdir()) == ["0.file", "1.file", "2.file", "small.file"]
    assert change("gone", "/usr/share/licenses/a/2", 0).stdout == "/usr/share/licenses/a/2\n"
    assert not (repo / "2.file").exists() and (repo / "0.file").read_bytes() == b"\0" * 5000
    assert change("plain", "/usr/share/licenses/a/1", 0).returncode                        # its object is another file now


@pytest.mark.parametrize("failing, bad", [([], 0), (["K-10"], 3), (["K-6"], 3)])
def test_the_cases_verifier_has_the_lists_of_the_version_that_runs_and_may_refuse_nothing(failing, bad, tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "run", lambda *a, **k: None)
    v = Dry(tmp_path)
    v.failing = failing
    given = []
    lab = v.lab
    v.lab = lambda script, *a, **kw: given.append(kw.get("VERIFIER_DATA")) or lab(script, *a, **kw)
    ec.two_identical_computers(v)
    assert v.r.bad == bad and str(tmp_path / "edge-verifier-data") in given


def test_an_image_that_has_only_one_layer_more_shares_all_the_others():
    """lab/cloud/images.py built: an image made on another one's layers. The first VM with this checkout's files ran the developer build without them."""
    spec = importlib.util.spec_from_file_location("lab_images", REPO / "lab/cloud/images.py")
    images = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(images)
    assert images.shared(["a", "b", "c"], ["a", "b"]) == 2 and images.shared(["a", "b"], ["a", "b", "c"]) == 2
    assert images.shared(["a", "x"], ["a", "b", "c"]) == 1 and images.shared(["x"], ["a"]) == 0


@pytest.mark.parametrize("change, says", [
    (lambda m: None, None),
    (lambda m: m.files.clear(), "the image closes 0 modules"),
    (lambda m: m.BRINGS.update(gone={"rds"}), "none of the closed modules came, and 3 others did: rds"),
    (lambda m: setattr(m, "user", 0), "without root: a program without root asked 198 times"),
    (lambda m: setattr(m, "asked", 20), "a program without root asked 20 times"),
    (lambda m: m.BRINGS.pop("wireguard"), "modules that are not closed came"),
    (lambda m: m.at_start.add("sch_hfsc"), "the start itself loads none of them: sch_hfsc"),
    (lambda m: setattr(m, "ldisc", "1"), "dev.tty.ldisc_autoload = 1"),
    (lambda m: setattr(m, "ring", ("ring", "ring")), "FAILED: without root io_uring says ring, with root ring"),
    (lambda m: setattr(m, "ring", ("1", "1")), "FAILED: without root io_uring says 1, with root 1"),
    (lambda m: setattr(m, "bits", "28"), "one of 2^28 places"),
    (lambda m: setattr(m, "sysctl_works", False), "with the kernel's own values in /etc/sysctl.d: without root io_uring says 1"),
    (lambda m: setattr(m, "settings_stay", True), "and so are the settings: without root io_uring says ring"),
    (lambda m: setattr(m, "by_name", False), "root still loads closed modules by their names"),
    (lambda m: setattr(m, "way_back_works", False), "the way back works"),
    (lambda m: setattr(m, "left_behind", True), "closed again: bonding, rds, sch_hfsc, sctp, sctp_diag, tls"),
    (lambda m: setattr(m, "bond", True), "a network bond is refused, for root too"),
    (lambda m: setattr(m, "copy_works", False), "with a copy of the file in /etc without its line, it does"),
    (lambda m: setattr(m, "copy", True), "a program gets no SCTP socket"),
    (lambda m: setattr(m, "copy_opens", {"sctp", "rds"}), "and the other lines of the copy still hold"),
    (lambda m: setattr(m, "cannot", "9pnet"), "asked for and not here: act_meta_mark"),
    (lambda m: (setattr(m, "cannot", "9pnet"), m.aliases.remove("act_meta_mark")), None),                             # a module without any alias, like tipc
], ids=["healthy", "no files", "another way in", "asked as root", "hardly asked", "no control", "loaded at the start", "line disciplines", "io_uring for all", "io_uring for nobody", "few places", "no way back for the settings", "settings stay open", "not by name", "no way back", "left open", "a bond", "no way back for one", "an SCTP socket", "a copy that opens all", "an unknown request", "no alias at all"])
def test_the_case_of_closed_modules_sees_a_module_that_comes(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.modules.BRINGS = dict(Modules.BRINGS)
    change(v.modules)
    ec.what_a_program_can_make_the_kernel_load(v)
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


def test_the_program_of_that_case_knows_how_to_ask():
    """It is only read here, never run: on the PC of whoever runs these tests it would load the modules there."""
    module = {}
    exec(compile(ec.ASK_FOR_MODULES.replace("ctypes.CDLL(None, use_errno=True)", "None"), "ask", "exec"), {"__name__": "ask"}, module)
    def kind(alias):
        return next((p for p in module["ASK"] if re.fullmatch(p, alias)), None)
    assert kind("net-pf-16-proto-4-type-2-132").endswith(r"type-(\d+)-(\d+)") and kind("net-pf-16-proto-4-type-43").startswith("net-pf-16-proto-4-type")
    assert all(kind(a) for a in ("ematch-kind-3", "rtnl-lwt-MPLS", "nfct-helper-h323", "nfct-helper-Q.931")) and kind("rtnl-lwt-SEG6") is None
    assert kind("net-pf-16-proto-16-family-ovs_meter").endswith("family-(.+)") and kind("net-pf-2-proto-132") == r"net-pf-(\d+)-proto-(\d+)" and kind("net-pf-21") == r"net-pf-(\d+)"
    assert all(kind(a) for a in ("rtnl-link-bond", "net-sch-hfsc", "net-cls-route", "net-act-ct", "can-proto-2", "tcp-ulp-tls", "fs-afs")) and kind("pci:v000015B3d*") is None


@pytest.mark.parametrize("ask, answer, says", [
    ("nothing", "", None),
    ("xwininfo -root -tree", '0x20000a "Steam - Fatal Error": ("steam" "steam")', "Steam asks for an account: windows ['Steam - Fatal Error', 'steam'], 7 processes"),
    ("pgrep -c steamwebhelper", "0", "0 processes of its browser"),
    ("pgrep -x steam", (1, ""), "and it still runs a minute later"),
    ("windows/system32/ntdll.dll", (1, ""), "umu-run fetched a Proton"),
    ("cmp $HOME/lab-prefix/", (1, ""), "a 32-bit Windows program copied 200 MB"),
    ("cat $HOME/lab-prefix/drive_c/said.txt", "", "a 64-bit Windows program copied 200 MB"),
    ("podman run --rm quay.io/podman/hello", "Error: crun", "a container of Podman runs"),
    ("enter_io_uring_setup/enable", (1, ""), "the kernel writes down who asks for io_uring"),
], ids=["healthy", "a message in place of the window", "no browser", "Steam ends", "no Proton", "a bad copy", "nothing said", "no container", "no tracer"])
def test_the_case_of_steam_and_proton_sees_a_program_that_does_not_start(ask, answer, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.programs = {**Dry.programs, ask: answer}
    ec.steam_and_a_windows_program_start(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"waits": ["50.0 0.01"] * 20 + ["101.0 0.2"] * 50 + ["99.0 45.8"]}, "another program's write during the walk: 51 times, median 0.20 s, 9 of 10 within 0.20 s, worst 45.80 s"),
    ({"waits": ["50.0 0.01"] * 20 + ["101.0 3.2"] * 50}, "another program's write during the walk: 50 times, median 3.20 s"),
    ({"said": {"begin": 100.0, "end": 160.0, "enabled": 3, "stop": "Read-only file system", "left": 0}}, "3 files got fs-verity"),
], ids=["healthy", "one long wait", "long waits", "no walk"])
def test_the_case_of_the_walk_sees_what_others_wait_for(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    vars(v.walk).update(change)
    ec.others_while_the_files_get_fs_verity(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [({"said": None}, "the walk did not end or said nothing"), ({"waits": ["101.0 0.2"]}, "0 times before the walk")])
def test_the_case_of_the_walk_ends_when_nothing_was_measured(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    vars(v.walk).update(change)
    with pytest.raises(ec.Failed, match=says):
        ec.others_while_the_files_get_fs_verity(v)
