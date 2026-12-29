"""Unit tests for the M6 suite's Protected Gaming Mode enforcement verdict (N-08a, tests/system/securitysuite).

The probe runs in a lab VM; these tests pin how its output is judged: only a kernel refusal errno counts as a
refusal, the runtime Yama ptrace_scope must be >= 1, and the attach to the caller's own child is checked against
the scope the kernel reports (permitted at scope 1, the measured value per D-006; refused from scope 2 upward).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "system"))

from securitysuite import cases  # noqa: E402
from securitysuite import lab as suite_lab  # noqa: E402


def probe_set(scope, own_child="allowed", own_errno="", overrides=None):
    probes = [{"id": i, "outcome": "refused", "errno": "EPERM", "detail": ""} for i in cases.PROTECTED_REFUSALS]
    probes.append({"id": cases.PTRACE_OWN_CHILD, "outcome": own_child, "errno": own_errno, "detail": ""})
    for p in probes:
        if overrides and p["id"] in overrides:
            p.update(overrides[p["id"]])
    ctx = {} if scope is None else {"ptrace_scope": str(scope)}
    return {"context": ctx, "probes": probes}


def problems(res):
    return cases.protected_refusal_problems(res)[0]


def test_scope1_own_child_allowed_is_by_design():
    probs, notes, caught = cases.protected_refusal_problems(probe_set(1))
    assert probs == []
    assert any("D-006" in n for n in notes)
    assert len(caught) == len(cases.PROTECTED_REFUSALS)


def test_scope1_non_descendant_attach_allowed_fails():
    res = probe_set(1, overrides={"ptrace-same-user": {"outcome": "allowed", "errno": ""}})
    assert any(p.startswith("ptrace-same-user: allowed") for p in problems(res))


def test_scope0_at_runtime_fails_even_if_probes_look_refused():
    assert any("ptrace_scope=0" in p for p in problems(probe_set(0)))


def test_unreadable_scope_fails():
    assert any("could not be read" in p for p in problems(probe_set(None)))


def test_scope2_requires_own_child_refusal():
    assert any(p.startswith(cases.PTRACE_OWN_CHILD) for p in problems(probe_set(2, "allowed")))
    assert problems(probe_set(2, "refused", "EPERM")) == []


def test_harness_error_is_not_a_refusal():
    res = probe_set(1, overrides={"ptrace-same-user": {"outcome": "refused", "errno": "HARNESS"}})
    assert any("not a kernel refusal" in p for p in problems(res))
    res = probe_set(1, overrides={"bpf-unpriv-prog-load": {"outcome": "error", "errno": "HARNESS"}})
    assert any(p.startswith("bpf-unpriv-prog-load: error") for p in problems(res))


def test_unexpected_errno_is_not_a_refusal():
    res = probe_set(1, overrides={"module-unsigned": {"outcome": "refused", "errno": "ENOENT"}})
    assert any("ENOENT" in p for p in problems(res))


def test_missing_probe_fails():
    res = probe_set(1)
    res["probes"] = [p for p in res["probes"] if p["id"] != "kexec_load"]
    assert "kexec_load: probe missing" in problems(res)


def test_skipped_module_probe_is_not_a_failure():
    res = probe_set(1, overrides={"module-rogue-signed": {"outcome": "skipped", "errno": ""}})
    assert problems(res) == []


# --- N-06: the answers after a kexec out of the general boot, with the log (kernels before 7.3.8) and without it --------------------------------

REPO = Path(__file__).resolve().parent.parent
WITH_LOG = REPO / "evidence/M6/tgos-dev-0.1.9/N-06"          # kernel 7.3.6: the kernel that kexec started still has the start's log
WITHOUT_LOG = REPO / "evidence/M4/0.1.10/base/kexec"         # kernel 7.3.9: it ignores the log
REFUSED = "exit 2\n--- stderr ---\nattestation failed: "


def answers(folder):
    """The real answers of one run, as after_kexec_problems takes them."""
    def read(name):
        return json.loads((folder / name).read_text())
    remote = next(folder.glob("remote-attestation.*")).read_text()
    return {"kernel": read("kexec-load.json")["kernel"], "before": read("state-before-kexec.json"), "after": read("state-after-kexec.json"),
            "local": cases.summarize(read("local-status.json")), "remote": cases.summarize(json.loads(remote) if remote.startswith("{") else None),
            "attest_output": remote}


def judged(folder, **changes):
    return cases.after_kexec_problems(**{**answers(folder), **changes})


def with_status(summary, check, status):
    return {**summary, "statuses": {**summary["statuses"], check: status}}


def test_n06_real_answers_of_both_kernels_pass():
    assert "7.3.6" in answers(WITH_LOG)["kernel"] and "7.3.9" in answers(WITHOUT_LOG)["kernel"]
    assert answers(WITH_LOG)["after"]["eventlog_present"] and not answers(WITHOUT_LOG)["after"]["eventlog_present"]
    assert judged(WITH_LOG) == judged(WITHOUT_LOG) == []


def test_n06_each_check_that_must_say_no_is_required():
    for folder, side, checks in ((WITH_LOG, "remote", ("MB-3", "K-3", "K-4", "IO-1")), (WITH_LOG, "local", ("K-3", "K-4", "IO-1")),
                                 (WITHOUT_LOG, "local", ("MB-1", "K-2", "K-3", "K-4"))):
        for check in checks:
            for status in ("pass", "unknown"):
                probs = judged(folder, **{side: with_status(answers(folder)[side], check, status)})
                assert probs == [("local: " if side == "local" else "") + f"{check} is {status!r}, expected fail"]
        for verdict in ("met", "met_on_virtual_tpm"):
            assert [p for p in judged(folder, **{side: {**answers(folder)[side], "verdict": verdict}}) if f"verdict {verdict!r}, expected one of ['not_met']" in p]


def test_n06_pcr8_must_still_be_the_general_boot_s():
    for folder in (WITH_LOG, WITHOUT_LOG):
        given = answers(folder)
        for changed in ({"before": given["before"], "after": {**given["after"], "pcr_sha256": {"8": "0" * 64}}},
                        {"before": given["before"], "after": {**given["after"], "pcr_sha256": {}}},
                        {"before": {**given["before"], "pcr_sha256": {}}, "after": {**given["after"], "pcr_sha256": {}}}):
            assert len(probs := judged(folder, **changed)) == 1 and "PCR 8 is not the general boot's anymore" in probs[0]


def test_n06_a_missing_log_must_have_the_known_cause():
    given = answers(WITHOUT_LOG)
    assert ["no event log before the kexec" in p for p in judged(WITHOUT_LOG, before={**given["before"], "eventlog_present": False})] == [True]
    for kernel in ("/usr/lib/modules/7.3.7-ogc1.1.fc45.x86_64/vmlinuz", "/boot/vmlinuz-6.18.44-200.fc45.x86_64", "/boot/vmlinuz", None):
        assert ["does not leave it out on purpose" in p for p in judged(WITHOUT_LOG, kernel=kernel)] == [True]
    for kernel in ("/usr/lib/modules/7.3.8-ogc1.1.fc45.x86_64/vmlinuz", "/usr/lib/modules/7.4.0-1.fc46.x86_64/vmlinuz", "/usr/lib/modules/7.3.10-1.fc45.x86_64/vmlinuz"):
        assert judged(WITHOUT_LOG, kernel=kernel) == []


def test_n06_with_the_log_the_attestation_must_answer():
    assert ["remote attestation failed unexpectedly" in p for p in judged(WITH_LOG, remote={"verdict": None}, attest_output=answers(WITHOUT_LOG)["attest_output"])] == [True]


def test_n06_without_the_log_nothing_may_be_attested_and_the_refusal_must_name_the_log():
    for verdict in ("met_on_virtual_tpm", "met", "not_met"):
        assert ["without an event log" in p for p in judged(WITHOUT_LOG, remote={"verdict": verdict}, attest_output="{}")] == [True]
    for text in ("ssh: connection timed out", REFUSED + "HTTP 500", REFUSED + "the firmware's event log /sys/kernel/security/tpm0/binary_bios_measurements cannot be read (cut); nothing was sent"):
        assert ["for another reason than the missing event log" in p for p in judged(WITHOUT_LOG, attest_output=text)] == [True]


class Lab:
    """n06 itself with the files of a real run instead of a VM."""
    def __init__(self, folder, out):
        self.folder, self.lab, self.target, self.phase, self.phase_evidence, self.out = folder, self, self, None, [], out
        self.states = iter(("state-before-kexec.json", "state-after-kexec.json"))

    def probe(self, what, *args):
        return json.loads((self.folder / (next(self.states) if what == "state" else "kexec-load.json")).read_text())

    def protected_cmdline(self):
        return json.loads((self.folder / "state-after-kexec.json").read_text())["cmdline"]

    def write(self, case, name, content):
        return name

    def status(self):
        return json.loads((self.folder / "local-status.json").read_text()), ""

    def attest(self):
        text = next(self.folder.glob("remote-attestation.*")).read_text()
        return (json.loads(text), text) if text.startswith("{") else (None, text)

    put = sudo = lambda self, *a, **kw: None
    wait_new_boot = lambda self, old, seconds: True
    serial_offset = lambda self: 0
    serial_since = lambda self, start, lines: ""
    verify_sig = lambda self, doc: {"valid": True}


def test_n06_whole_on_the_files_of_both_kernels(tmp_path, monkeypatch):
    for folder, said in ((WITH_LOG, "MB-3 (fail)"), (WITHOUT_LOG, "MB-1 (fail)")):
        r = cases.n06(Lab(folder, tmp_path))
        assert r.outcome == "PASS" and said in r.caught_by and len(r.notes) == 1, r.notes
        monkeypatch.setattr(Lab, "status", lambda self: ({**json.loads((self.folder / "local-status.json").read_text()), "checks": []}, ""))
        assert cases.n06(Lab(folder, tmp_path)).outcome == "FAIL"
        monkeypatch.undo()


class SlowToEnd(Lab):
    """The boot that is ending refuses one call and answers the next ones, then nothing answers, then the kernel that kexec started does. Seen in a rehearsal
    of 0.9.0's release run on a slow machine, 2026-12-29: N-06 took the ending boot for the new one, and its question for the state got no answer."""
    running = lambda self: True
    wait_ssh_down, wait_ssh, wait_new_boot, ssh_ok = suite_lab.Lab.wait_ssh_down, suite_lab.Lab.wait_ssh, suite_lab.Lab.wait_new_boot, suite_lab.Lab.ssh_ok

    def ssh(self, cmd, timeout=600, **kw):
        self.calls = getattr(self, "calls", 0) + 1
        boot = "old" if self.calls in (1, 3) else "new" if self.calls > 6 else None
        return (0, boot if "boot_id" in cmd else "", "") if boot else (255, "", "kex_exchange_identification: read: Connection reset by peer")

    def probe(self, what, *args):
        if what == "state" and getattr(self, "calls", 0) in range(1, 7):
            return {"harness_error": "exit 255: kex_exchange_identification: read: Connection reset by peer"}
        return {**super().probe(what, *args), **({"boot_id": "new" if getattr(self, "calls", 0) else "old"} if what == "state" else {})}


def test_n06_waits_for_the_new_kernel_and_not_for_the_boot_that_is_ending(tmp_path, monkeypatch):
    monkeypatch.setattr(suite_lab.time, "sleep", lambda seconds: None)
    r = cases.n06(SlowToEnd(WITHOUT_LOG, tmp_path))
    assert r.outcome == "PASS" and r.observed["boot_id_changed"], r.notes
    monkeypatch.setattr(SlowToEnd, "wait_new_boot", lambda self, old, seconds: False)
    r = cases.n06(SlowToEnd(WITHOUT_LOG, tmp_path))
    assert r.outcome == "ERROR" and r.observed["boot_id_changed"] is False                 # nothing answered: no boot was seen, so none changed
