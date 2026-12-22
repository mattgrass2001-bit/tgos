"""lab/edge-cases.py without a lab: it covers what docs/release-criteria-1.0.md says is left for a VM, and its cases hold together."""
import calendar
import importlib.util
import json
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("edge_cases", REPO / "lab/edge-cases.py")
ec = importlib.util.module_from_spec(spec)
sys.modules["edge_cases"] = ec
spec.loader.exec_module(ec)
IMAGES = {n: "sha256:" + str(i) * 64 for i, n in enumerate(("older", "good", "hang", "big", "kernel", "newer"), 1)}


def rows():
    """(number, where it runs, state) of each case in the page."""
    for line in (REPO / "docs/release-criteria-1.0.md").read_text().split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if re.fullmatch(r"\d+\.\d+", cells[0]) and re.fullmatch(r"U|V|U, V", cells[-2]):
            yield cells[0], cells[-2], cells[-1]


def test_every_case_that_the_page_leaves_to_a_vm_has_a_place():
    page = {no: (where, state) for no, where, state in rows()}
    assert len(page) > 90
    here = {no for _, numbers, _, _ in ec.CASES.values() for no in numbers}
    assert here <= set(page) and set(ec.BY_HAND) <= set(page), "a number that the page does not have"
    assert not here & set(ec.BY_HAND)
    left = {no for no, (where, state) in page.items() if "V" in where and not state.startswith(("**shown**", "**open**"))}
    assert left - here - set(ec.BY_HAND) == set()


class Dry(ec.Edge):
    """No VM: the commands are kept, and the answers are those of a healthy PC."""

    def __init__(self, tmp):
        super().__init__(ec.Report(tmp / "case.txt"), IMAGES, 1, 1, random.Random(1))
        self.dir, self.asked, self.now, self.next = tmp, [], "older", "older"
        self.served, self.full, self.mode, self.runs_in = "older", False, "protected", "protected"
        self.slept, self.devices, self.stopped, self.year = 0, ["0000:00:00.0"], [], "2026"
        (tmp / "vm.conf").write_text("NAME=x\nMEM=6144\nCPUS=4\n")
        (tmp / "disk.qcow2").write_text("")
        (tmp / "logs").mkdir()

    def lab(self, script, *args, **kw):
        assert (REPO / "lab" / script).exists()
        self.asked.append((script, *args))
        return ""

    def ssh(self, command, timeout=900):
        """A healthy PC: an update that is asked for is loaded, but on a full disk."""
        self.asked.append(("ssh", command))
        if command == "rpm-ostree status --json":
            return 0, json.dumps({"deployments": [
                {"version": "45-tgos.0.1.9", "container-image-reference-digest": IMAGES[n], "booted": n == self.now, "staged": n != self.now}
                for n in dict.fromkeys((self.next, self.now))]})
        self.full = "fallocate" in command or (self.full and "rm -f" not in command)
        if ("uupd.service" in command and " start " in command or "bootc upgrade" in command) and not self.full and "lab-cut" not in command:
            self.next = self.served
        if "tgos-updates back" in command:
            self.next = "older"
        if modes := re.findall(r"tgos mode (general|protected)", command):
            self.mode = modes[-1]
        if command == "tgos mode status":
            return 0, f"Current boot: {self.runs_in}"
        if "systemctl --failed" in command:
            return 0, ""
        if command.startswith("sudo rtcwake"):
            self.slept += 1
        if command == "ls /sys/bus/pci/devices":
            return 0, "\n".join(self.devices)
        if command.startswith("sudo systemctl stop systemd-journald"):
            self.stopped = ["systemd-journald.service"]
        if "/dev/tcp/" in command or "getent hosts" in command:
            return 1, ""
        if command.startswith("ip -o route show default; ip -6"):                  # 2.8: no way out
            return 0, ""
        if "kernel.kptr_restrict=0" in command:
            self.drift = True
        if self.drift and "tgos status" in command:                               # 7.2: a measured setting undone fails PM-2
            return (0, "PM-2") if "--json" in command else (1, "")
        for ask, answer in (("cat /sys/power/suspend_stats/success", self.slept), ("cat /sys/bus/pci/devices/0000:09:00.0/iommu_group/type", "DMA-FQ"),
                            ("df --output=avail", 4096), ("cat /sys/class/rtc/rtc0/date", f"{self.year}-01-01"), ("date +%s", int(self.clock)),
                            ("systemctl show -P ActiveState greenboot-healthcheck.service", "failed"), ("cut -d. -f1 /proc/uptime", 200),
                            ("echo $(systemctl show -P ActiveState greenboot-healthcheck.service) $(cut -d. -f1 /proc/uptime)", "failed 200"),
                            ("systemctl show -P ActiveState systemd-journald.service", "inactive" if self.stopped else "active"),
                            ("sudo journalctl -b -1 -u ostree-finalize-staged.service -u uupd.service", "No space left on device")):
            if command.startswith(ask):
                return 0, str(answer)
        return (3 if "tgos status" in command else 0), "1"

    clock = 0.0
    drift = False

    def mark(self):
        return 0

    def start(self, extra="", wait=True):
        super().start(extra, wait)
        base = re.search(r"-rtc base=(\S+)", extra)
        self.clock = calendar.timegm(time.strptime(base[1], "%Y-%m-%dT%H:%M:%S")) if base else time.time()
        self.year = base[1][:4] if base else "2026"

    def up(self, limit=600):
        return ""

    def restart(self):
        self.drift = False
        self.now = self.next if self.next != "hang" else self.now
        self.next = self.now
        self.runs_in, self.mode = self.mode, "protected"                          # General is a choice for one start

    def off(self):
        self.restart()                                                            # an ordinary shutdown writes a loaded update into the menu

    def until_login(self, *a, choose_at=None, **kw):
        stops = 4 if self.next == "hang" else 0
        self.restart()
        return ["stopped"] * stops + ["login"] if choose_at is None else ["stopped"] * choose_at + ["second entry chosen", "login"]

    def revert(self, snapshot):
        self.now = self.next = "older"

    def running(self):
        return False

    def qmp(self, command, **arguments):
        self.asked.append((command, arguments))
        if command == "device_add":
            self.devices.append("0000:09:00.0")
        return {}

    def serve(self, name):
        self.served = name
        return IMAGES[name]


@pytest.mark.parametrize("name", ec.CASES)
def test_a_case_runs_to_its_end_and_asks_the_shell_nothing_it_cannot_read(name, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    layers = json.dumps({"layers": [{"size": 5}, {"size": 1 << 30}, {"size": 34}]})
    monkeypatch.setattr(ec, "run", lambda *a, **kw: (Path(a[5]).write_text("") if a[0] == "qemu-img" else None) or subprocess.CompletedProcess(a, 0, layers))
    v = Dry(tmp_path)
    ec.CASES[name][0](v)
    assert v.r.good and not v.r.bad, "a check that a healthy PC does not pass"
    for kind, *rest in v.asked:
        if kind == "ssh":
            done = subprocess.run(["bash", "-n", "-c", rest[0]], capture_output=True, text=True)
            assert done.returncode == 0, f"{rest[0]}\n{done.stderr}"
        if kind == "vm-start.sh" and "--extra" in rest:
            assert "'" not in rest[-1] and '"' not in rest[-1]                    # vm-start.sh splits it at spaces
    assert "MEM=6144" in (tmp_path / "vm.conf").read_text()                       # what a case changes in the VM's settings goes back


class Idle(Dry):
    """The same PC, on which what the case is about does not happen."""

    def ssh(self, command, timeout=900):
        rc, text = super().ssh(command, timeout)
        if command.startswith("sudo rtcwake"):
            return 1, "rtcwake: write error"
        if command.startswith("df --output=avail"):
            return 0, str(300 << 20)
        if command.startswith("cat /sys/class/rtc/rtc0/date"):
            return 0, time.strftime("%Y-%m-%d")
        if command == "systemctl show -P ActiveState systemd-journald.service":
            return 0, "active"
        if command == "systemctl is-active -q tgos-protected-sysctl.service":
            return 3, ""
        if command.startswith(("systemctl show -P ActiveState greenboot-healthcheck.service", "echo $(systemctl show -P ActiveState greenboot")):
            return 0, "active 200"
        return rc, text

    def qmp(self, command, **arguments):
        return {}

    def until_login(self, *a, **kw):
        self.now = self.next if self.next != "hang" else self.now
        self.next = self.now
        return ["login"]


@pytest.mark.parametrize("name, words", [
    ("neither-version-passes", ["stopped at each of its four starts", "still restarts the PC"]),
    ("older-version-chosen-while-the-way-back-is-pending", ["chosen after two stopped starts"]), ("wrong-clocks", ["the clock chip says"]),
    ("full-boot-partition", ["/boot is full but for"]), ("sleep-with-a-loaded-update", ["the kernel says that it slept"]),
    ("services-go-and-come", ["the journal has ended", "tgos-protected-sysctl.service runs again"]), ("fifty-sleeps", ["did not sleep"]),
    ("a-device-after-the-check", ["one more PCI device: none"]), ("the-worst-possible-tuesday", ["the PC slept while the update came"])])
def test_a_case_that_did_not_happen_does_not_pass(name, words, tmp_path, monkeypatch):
    """Second review of D-176, 6: a check of the end alone is content when nothing was cut off, chosen, filled or put to sleep."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Idle(tmp_path)
    ec.CASES[name][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    for w in words:
        assert any(w in line for line in failed), failed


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


FW = "BdsDxe: starting Boot0003 \"Fedora\"\n"                                    # OVMF's line at every start


def test_starts_that_stop_are_reset_until_the_login_comes(tmp_path, monkeypatch):
    v = console(tmp_path, [FW + "GRUB\nYou are in emergency mode. ", FW + "GRUB\nYou are in emergency mode. ", FW + "GRUB\nbazzite login: "], monkeypatch)
    assert ec.Vm.until_login(v, limit=20) == ["stopped", "stopped", "login"]
    assert v.resets == ["system_reset"] * 2 and v.typed == []


def test_the_second_entry_is_chosen_once(tmp_path, monkeypatch):
    v = console(tmp_path, [FW + "GRUB\nYou are in emergency mode. ", FW + "GNU GRUB  version 2.12\n", "never"], monkeypatch)
    late = threading.Timer(1.5, lambda: (tmp_path / "logs/serial.log").open("a").write("login: "))
    late.start()
    assert ec.Vm.until_login(v, limit=20, choose_at=1) == ["stopped", "second entry chosen", "login"]
    assert v.typed == ["\x1b[B\r"]


def test_the_start_before_is_not_taken_for_the_new_one(tmp_path, monkeypatch):
    """Lab review: the start before prints the login prompt again as it shuts down. Only what follows the next firmware line counts."""
    v = console(tmp_path, ["Stopping session-2.scope\ntgos login: \nreboot: Restarting system\n", FW + "GRUB\nbazzite login: "], monkeypatch)
    late = threading.Timer(1.5, lambda: (tmp_path / "logs/serial.log").open("a").write(FW + "GRUB\nYou are in emergency mode. "))
    late.start()
    assert ec.Vm.until_login(v, limit=20) == ["stopped", "login"]
    assert v.resets == ["system_reset"]


def test_from_a_mark_the_new_start_is_found_even_when_its_firmware_line_came_first(tmp_path, monkeypatch):
    v = console(tmp_path, ["never"], monkeypatch)
    since = (tmp_path / "logs/serial.log").stat().st_size
    with (tmp_path / "logs/serial.log").open("a") as f:
        f.write(FW + "GRUB\ntgos login: ")
    assert ec.Vm.until_login(v, limit=20, since=since) == ["login"]


def test_an_ssh_that_does_not_connect_gives_no_answer(tmp_path, monkeypatch):
    """Lab review: ssh's own message (exit 255) is not the VM's answer."""
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 255, "ssh: connect to host 127.0.0.1 port 2222: Connection refused"))
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    assert ec.Vm.ssh(v, "cut -d. -f1 /proc/uptime") == (255, "")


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
