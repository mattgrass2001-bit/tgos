"""The VM security suite's attacks on an attestation, carried out without a VM: the suite's own case functions and tamper agent, a software TPM with tpm2-tools, and
the real `tgos verifier` (softsuite.py). What stands in for the firmware, GRUB and the kernel is in softpc.py. UNIT.

Each case names words of the reason with which the verifier or the TPM must refuse it. A release run in the lab is a late moment to find out that a text has changed.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import json
import time
from types import SimpleNamespace

import pytest

import softpc
import test_ima_seal as seal
from softsuite import AGENT, ROOT, on_soft_pc
from test_edge_attestation import Network

from securitysuite import cases
from tgos.eventlog import tcg
from tgos.evidence import Evidence

pytestmark = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")
PROTECTED = (ROOT / "tests/vectors/tgos-0.1.8-protected/runtime.txt").read_text().splitlines()[1].split(" ", 1)[1]


@pytest.fixture(scope="module")
def maker(tmp_path_factory):
    return softpc.Maker(tmp_path_factory.mktemp("maker") / "ca")


@pytest.fixture
def suite(tmp_path, maker):
    """suite(vector) starts a PC and gives the suite's context for it."""
    verifier, pcs = softpc.SoftVerifier(tmp_path / "verifier", maker).start(), []

    def new(vector: str, runtime: dict | None = None, line=None):
        pc = softpc.SoftPC(tmp_path / "pc", maker, vector)
        pcs.append(pc)
        pc.runtime = runtime or {}
        pc.power_on(firmware=line and (lambda log: with_line(log, line)))
        ctx = on_soft_pc(tmp_path / "out", pc, verifier, PROTECTED)
        ctx.verifier, ctx.pc = verifier, pc
        return ctx
    yield new
    for pc in pcs:
        pc.power_off()
    verifier.kill()


def with_line(log: bytes, change) -> bytes:
    """The same start with another kernel command line, which GRUB measures as such."""
    edits = {}
    for e in tcg.parse(log).by_pcr(8):
        text = e.data.rstrip(b"\0").decode()
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            name, line = text.split(": ", 1)
            line = change(line).encode()
            edits[e.index] = seal.tcg_event(8, tcg.EV_IPL, name.encode() + b": " + line + b"\0", line)
    assert len(edits) == 2
    return seal.rewrite(log, edits)


def passes(ctx, *names: str) -> None:
    for name in names:
        r = getattr(cases, name)(ctx)
        assert r.outcome == "PASS" and r.caught_by, (r.id, r.outcome, r.caught_by, r.notes)


def test_the_attacks_from_a_protected_start(suite):
    ctx = suite("tgos-0.1.8-protected")
    honest = ctx.tamper("honest")                                                                 # as capture_for_later does it in the protected phase
    assert honest["steps"][-1]["verdict"]["state"] == "met_on_virtual_tpm"
    sent = json.loads((ctx.guest / "evidence-honest.json").read_text())
    sent |= {f"quote_{k}" if k != "pcrs" else "quoted_pcrs": v for k, v in sent["quote"].items()}
    missing = [f.name for f in dataclasses.fields(Evidence) if sent.get(f.name) is None]
    assert not missing, f"the real agent sends {missing} too, and a TGOS that measures its state is not_met without the record of PCR 11 (S-01)"
    for name, data in (("N-09a/captured-protected-evidence.json", (ctx.guest / "evidence-honest.json").read_bytes()),
                       ("N-10/clean-MokListRT.bin", b"the list of another start")):
        (ctx.out / name).parent.mkdir()
        (ctx.out / name).write_bytes(data)
    passes(ctx, "p03", "n09a", "n09d", "n09e", "n09f", "n10")
    assert ctx.tamper("honest")["steps"][-1]["verdict"]["state"] == "met_on_virtual_tpm"          # and the PC attests as before
    assert list(ctx.pc.disk.rglob("ak.priv")), "the agent kept its key outside the made-up PC, in a folder that all tests share"


def test_the_attacks_from_general_mode_and_a_verifier_that_forgot_the_session(suite):
    ctx = suite("tgos-0.1.8-general")
    passes(ctx, "n09b", "n09c", "n09g")
    # The verifier starts anew between the session and the evidence, so it refuses the forged evidence without a look at it.
    network = Network(ctx.verifier.url)
    network.before = lambda path, _body: (ctx.verifier.kill(), ctx.verifier.start()) if path.endswith("/evidence") else None
    ctx.guest_verifier = network.url
    r = cases.n09b(ctx)
    assert r.outcome == "ERROR" and "unknown, expired or already used session" in r.notes[0], (r.outcome, r.caught_by, r.notes)
    ctx.guest_verifier = ctx.verifier.url
    passes(ctx, "n09b")


@pytest.mark.parametrize("again", [False, True])
def test_late_evidence_and_a_verifier_that_was_started_again_in_the_meantime(suite, monkeypatch, again):
    """The second one knows no session. It refuses too, in words that are not about the time, and P-04 has shown nothing."""
    ctx, sleep = suite("tgos-0.1.8-protected"), time.sleep
    monkeypatch.setattr(cases, "fresh_run_problems", lambda runs: [])
    monkeypatch.setattr(cases.time, "sleep", lambda s: sleep(min(s, 0.1)) if s < 20 else (ctx.verifier.kill(), ctx.verifier.start()) if again else sleep(s))
    ctx.attest = lambda: (None, "")
    r = cases.p04(ctx)
    if again:
        assert r.outcome == "ERROR" and len(r.notes) == 1 and "refused for another reason: unknown, expired or already used session" in r.notes[0] and not r.caught_by, (r.outcome, r.notes)
    else:
        assert r.outcome == "PASS" and "its answer had to be here within 30 s" in r.caught_by[0], (r.outcome, r.notes)


@pytest.mark.parametrize("name, line, runtime", [
    ("n09i", lambda text: text.replace(" intel_iommu=on", ""), {"dmar_or_ivrs_present": False, "iommu_groups": 0, "iommu_domain_types": []}),
    ("n09j", lambda text: text + " iommu.passthrough=1", {"dmar_or_ivrs_present": True, "iommu_groups": 6, "iommu_domain_types": ["identity"] * 6})], ids=["N-09i", "N-09j"])
def test_the_forged_claims_about_the_iommu(suite, name, line, runtime):
    passes(suite("tgos-0.1.8-protected", {"cpu_vendor": "GenuineIntel", "chassis_type": 1, **runtime}, line), name)


def test_the_suites_agent_works_with_a_tgos_that_has_no_record_of_pcr_11(tmp_path, monkeypatch):
    """0.1.8 and older: its `Evidence` has no such field. The tests on a real PC import the installed TGOS (docs/physical-validation.md)."""
    monkeypatch.setenv("TGOS_STATE", str(tmp_path))
    spec = importlib.util.spec_from_file_location("suites_agent", AGENT)
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    (tmp_path / "log").write_bytes(b"L")
    older = SimpleNamespace(read_ima_log=lambda: b"I")
    monkeypatch.setattr(agent, "quote_sel", lambda *_: (b"M", b"S", {}))
    monkeypatch.setattr(agent, "collectors", SimpleNamespace(EVENTLOG=tmp_path / "log", MOK_DIR=tmp_path, collect_runtime=lambda: None))
    monkeypatch.setattr(agent, "runtime_to_dict", lambda _: {})
    monkeypatch.setattr(agent, "Evidence", dict)
    now = SimpleNamespace(**vars(older), systemd_log=SimpleNamespace(read=lambda: "R"))
    for a, record in ((older, {}), (now, {"pcr11_log": "R"})):
        monkeypatch.setattr(agent, "A", a)
        sent = agent.build_evidence(tmp_path, "s", b"E", None, b"K", b"N")
        assert {k: v for k, v in sent.items() if k == "pcr11_log"} == record and sent["ima_log"] == b"I"
