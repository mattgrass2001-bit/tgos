"""lab/edge-cases.py without a lab: it covers what docs/release-criteria-1.0.md says is left for a VM, and its cases hold together."""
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
IMAGES = {n: "sha256:" + str(i) * 64 for i, n in enumerate(("older", "good", "hang", "big", "kernel"), 1)}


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
        if command.startswith("cat $(ls -td /sys/kernel/iommu_groups"):
            return 0, "DMA-FQ"
        return (3 if "tgos status" in command else 0), "1"

    def up(self, limit=600):
        return ""

    def restart(self):
        self.now = self.next if self.next != "hang" else self.now
        self.next = self.now
        self.runs_in, self.mode = self.mode, "protected"                          # General is a choice for one start

    def off(self):
        self.restart()                                                            # an ordinary shutdown writes a loaded update into the menu

    def until_login(self, *a, **kw):
        self.restart()
        return ["login"]

    def revert(self, snapshot):
        self.now = self.next = "older"

    def running(self):
        return False

    def qmp(self, command, **arguments):
        self.asked.append((command, arguments))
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


def console(tmp_path, parts, monkeypatch):
    """A Vm whose console says PARTS, one after each reset."""
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs/serial.log"
    log.write_text("an old start\nlogin: ")
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    v.dir, v.typed, resets = tmp_path, [], []

    def write():
        time.sleep(0.2)
        with log.open("a") as f:
            f.write(parts.pop(0))
    v.qmp = lambda c, **kw: (resets.append(c), threading.Thread(target=write).start())
    v.type = v.typed.append
    v.resets = resets
    real = time.sleep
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
