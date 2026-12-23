"""The programs that run cases in whole VMs say "ok" only for the reason that they name, end every case with a result, and say which image it ran on (E-723).

Each test runs the case itself against the stand-in for a healthy PC (test_edge_cases_lab.py) on which one thing is wrong. The same case on the healthy PC is the control.
"""
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_edge_cases_lab import Asks, Dry, ec, ic, kc
from tgos.status import sbcerts

DIGEST = "sha256:" + "ab" * 32


@pytest.fixture(autouse=True)
def no_waits(monkeypatch):
    for module in (ec, ic.edge, kc.edge):
        monkeypatch.setattr(module.time, "sleep", lambda s: None)


def failed(v, name) -> list[str]:
    ec.CASES[name][0](v)
    v.r.file.flush()
    return [line for line in Path(v.r.file.name).read_text().splitlines() if line.startswith("+++ FAILED")]


@pytest.mark.parametrize("rc", [3, 1, 2, 124, 255], ids=["healthy", "not met", "an error", "too slow", "no connection"])
def test_a_status_that_does_not_work_fails_the_disk_with_read_errors(rc, tmp_path):
    """3.9: "the PC works on, `tgos status` too". A healthy status in a VM ends with 3 and never with 0, so "not 0" was true of everything."""
    class Pc(Dry):
        def ssh(self, command, timeout=900):
            first = sum(x[0] == "vm-start.sh" for x in self.asked) == 1
            return (rc, "what it said") if command == "sudo tgos status" and first else super().ssh(command, timeout)
    v = Pc(tmp_path)
    said = failed(v, "a-disk-with-read-errors")
    assert [f"tgos status with a disk that fails: exit {rc}" in line for line in said] == [True] * (rc != 3), said
    assert ("what it said" in Path(v.r.file.name).read_text()) == (rc != 3), "4,000 sectors by chance: a failure has to say what it was"


@pytest.mark.parametrize("failing, bad", [("MB-2, SB-1, SB-2, K-1, K-10", 0), ("IO-1", 1), ("SB-10", 1)])
def test_a_pc_that_fails_for_another_reason_does_not_pass_the_lost_firmware_settings(failing, bad, tmp_path):
    """11.8: "`tgos status` names Secure Boot". Every status has the words, in the heading of the certificates."""
    certificates = "\n".join(sbcerts.text_lines(sbcerts.SecureBootCerts()))
    assert "Secure Boot" in certificates

    class Pc(Dry):
        def ssh(self, command, timeout=900):
            if self.sb == "off" and command == "sudo tgos status":
                return 1, f"EAC Linux v2 platform requirements: NOT_MET  failing: {failing}\n\n{certificates}"
            return super().ssh(command, timeout)
    said = failed(Pc(tmp_path), "a-firmware-update-that-loses-the-settings")
    assert len(said) == bad and all("Secure Boot is named" in line for line in said), said


@pytest.mark.parametrize("name", ["full-disk", "an-update-while-the-files-get-fs-verity"])
@pytest.mark.parametrize("held, good", [("Enforcing\n# 0 in auditd's log, 66 in the journal", True), ("Enforcing\n# 1246 in auditd's log, 0 in the journal", True),
                                        ("Enforcing\n# 0 in auditd's log, 0 in the journal", False), ("Permissive\n# 9 in auditd's log, 9 in the journal", False), ("", False)],
                         ids=["the journal has some", "auditd has some", "nothing was recorded", "SELinux is off", "no answer"])
def test_selinux_refused_nothing_only_where_a_refusal_would_have_been_seen(name, held, good, tmp_path):
    """The other cases that say so ask the same function. "0 in auditd's log, 66 in the journal" is a recorded answer (evidence/edge-cases-1.0/vm/full-disk.txt)."""
    v = Dry(tmp_path)
    v.refused, v.programs = "", {**Dry.programs, "audit records of this start": held.replace("#", "audit records of this start:")}
    said = failed(v, name)
    assert not said if good else said and all("what it refuses is written down" in line for line in said), said


@pytest.mark.parametrize("answer", [None, "Call failed: Unknown method addPort or interface org.fedoraproject.FirewallD1.zone.", "Call failed: Too many parameters for signature.",
                                    "timeout: failed to run command 'busctl': No such file or directory"], ids=["healthy", "another name", "other parameters", "no busctl"])
def test_a_call_that_works_for_nobody_does_not_show_that_the_firewall_asks_for_a_password(answer, tmp_path):
    class Firewall(Asks):
        def ssh(self, command):
            said = super().ssh(command)
            return (0, answer) if answer and said and ("Connection timed out" in said[1] or command.startswith("sudo busctl")) else said
    v = Dry(tmp_path)
    v.disks = Firewall()
    said = failed(v, "what-root-does-without-a-password")
    assert [w in line for w, line in zip(("does not open a port", "iptables"), said, strict=True)] == [True] * 2 if answer else not said, said


def test_a_result_that_is_current_nowhere_says_nothing_about_a_copied_disk(tmp_path):
    """11.3: without a pinned key `current` is false on every PC, also on the one that was judged."""
    for folder in ("healthy", "never"):
        (tmp_path / folder).mkdir()
    assert not failed(Dry(tmp_path / "healthy"), "two-identical-computers")
    v = Dry(tmp_path / "never")
    v.programs = {**Dry.programs, "last_attestation_check": "False"}
    said = failed(v, "two-identical-computers")
    assert len(said) == 1 and "the PC that was judged takes the saved result for its own" in said[0], said


def small(base, release):
    """A PC of BASE's kind that answers what every start is asked; its /etc/os-release is the file RELEASE."""
    class Pc(base):
        def lab(self, *a, **k):
            return ""

        def serve(self, name, address=""):
            return ""

        def ssh(self, command, timeout=900):
            if command == "rpm-ostree status --json":
                return 0, json.dumps({"deployments": [{"version": "45-tgos.0.1.11", "container-image-reference-digest": DIGEST, "booted": True}]})
            if "/etc/os-release" in command:
                return 0, subprocess.run(["bash", "-c", command.replace("/etc/os-release", str(release))], capture_output=True, text=True, check=True).stdout.strip()
            if command == "sudo cat /etc/containers/policy.json":
                return 0, kc.rules("AB", {"transports": {"docker": {}}})[kc.RULE_FILES[0]].decode()
            return (3 if "tgos status" in command else 0), "AB" if "tgos-updates.pub" in command else "tgos:100000:65536\n" * 2 if "/etc/subuid" in command else ""
    return Pc


@pytest.fixture(params=["edge-cases", "edge-cases with updates", "install-cases", "key-cases"])
def program(request, tmp_path, monkeypatch):
    """main() of one of the three programs with the cases that it gets, on such a PC. The result: a function that runs them and gives the exit code and each case's output."""
    m = {"install-cases": ic, "key-cases": kc}.get(request.param, ec)
    edge = getattr(m, "edge", m)
    release, iso = tmp_path / "os-release", tmp_path / "x.iso"
    release.write_text('NAME="TGOS"\nBUILD_ID="TGOS 0.1.11 dev-g1234567 on Bazzite Stable (F45.20261221)"\nVARIANT_ID="bazzite-nvidia-open"\n')
    iso.write_text("")
    monkeypatch.setattr(edge, "LAB", tmp_path)
    monkeypatch.setattr(edge, "OUT", tmp_path / "out")
    ids = {"localhost/tgos:new": " (id 1111)\n", "localhost/tgos:pc": " (id 2222)\n"}
    monkeypatch.setattr(edge, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, ids.get(a[3], "") if a[:3] == ("podman", "image", "inspect") else ""))
    if m is ec:
        monkeypatch.setattr(ec, "Edge", small(ec.Edge, release))
        monkeypatch.setattr(ec, "make_images", lambda image, kinds=(): {"older": DIGEST, "before": DIGEST})
        monkeypatch.setattr(ec, "prepare", lambda v, snapshot: None)
    else:
        monkeypatch.setattr(m, "Pc", small(m.Pc, release))
    if m is ic:
        monkeypatch.setattr(ic.Pc, "new", lambda self: None)
    if m is kc:
        monkeypatch.setattr(kc, "Shop", lambda store: SimpleNamespace(name=lambda n: DIGEST if n == "one" else n, public=lambda k: k.encode()))
        registry = SimpleNamespace(terminate=lambda: None)
        monkeypatch.setattr(kc, "subprocess", SimpleNamespace(Popen=lambda *a, **k: registry, SubprocessError=subprocess.SubprocessError))
    how = {"edge-cases": ["--installed", "--from", "x"], "edge-cases with updates": ["--image", "localhost/tgos:new", "--before", "localhost/tgos:pc", "--from", "x"], "install-cases": ["--iso", str(iso)],
           "key-cases": [str(tmp_path)]}[request.param]

    def main(**cases):
        monkeypatch.setattr(m, "CASES", {name: (f, ["1.1"], False, 1, "updates" in request.param) if m is ec else (f, ["1.1"]) for name, f in cases.items()})
        return m.main(["run", *how, *cases]), [(tmp_path / f"out/{name}.txt").read_text() for name in cases]
    main.kind, main.edge = request.param, edge
    return main


def start(v):
    v.healthy("the first start") if isinstance(v, ic.Pc) else v.verdict()


@pytest.mark.parametrize("wrong", [lambda edge: IndexError("list index out of range"), lambda edge: KeyError("verdict"), lambda edge: edge.Failed("no ssh")], ids=["an empty answer", "an answer without a field", "a lost PC"])
def test_a_case_that_cannot_read_an_answer_does_not_stop_the_others(wrong, program):
    """`"".splitlines()[-1]` ended the whole run: the later cases never ran, and the case's own output had no result."""
    def broken(v):
        start(v)
        raise wrong(program.edge)
    code, (first, second) = program(one=broken, two=start)
    assert code == 1 and "the case ended early" in first and first.splitlines()[-1].startswith("RESULT: FAIL")
    assert second.splitlines()[-1].startswith("RESULT: PASS"), second


def test_the_output_of_each_case_names_the_image_that_it_ran_on(program):
    """Two builds can have the same version number, and so do the two editions. The commit in the first line is that of the test program."""
    _, (said,) = program(one=start)
    assert f"the PC runs {DIGEST}: BUILD_ID=TGOS 0.1.11 dev-g1234567 on Bazzite Stable (F45.20261221) VARIANT_ID=bazzite-nvidia-open" in said
    assert ("localhost/tgos:new (id 1111) after localhost/tgos:pc (id 2222)" in said.splitlines()[0]) == ("updates" in program.kind)
