"""The VM security suite's attacks on an attestation, carried out without a VM: the suite's own case functions and tamper agent, a software TPM with tpm2-tools, and
the real `tgos verifier` (softsuite.py). What stands in for the firmware, GRUB and the kernel is in softpc.py. UNIT.

Each case names words of the reason with which the verifier or the TPM must refuse it. A release run in the lab is a late moment to find out that a text has changed.
"""
from __future__ import annotations

import time

import pytest

import softpc
import test_ima_seal as seal
from softsuite import ROOT, on_soft_pc
from test_edge_attestation import Network

from securitysuite import cases
from tgos.eventlog import tcg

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
        ctx.verifier = verifier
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
    for name, data in (("N-09a/captured-protected-evidence.json", (ctx.guest / "evidence-honest.json").read_bytes()),
                       ("N-10/clean-MokListRT.bin", b"the list of another start")):
        (ctx.out / name).parent.mkdir()
        (ctx.out / name).write_bytes(data)
    passes(ctx, "p03", "n09a", "n09d", "n09e", "n09f", "n10")
    assert ctx.tamper("honest")["steps"][-1]["verdict"]["state"] == "met_on_virtual_tpm"          # and the PC attests as before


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


def test_a_verifier_that_was_started_again_shows_nothing_about_late_evidence(suite, monkeypatch):
    """The verifier has one sentence for a late, a used and an unknown session, so P-04 also asks whether it is the same process."""
    ctx, sleep = suite("tgos-0.1.8-protected"), time.sleep
    monkeypatch.setattr(cases, "fresh_run_problems", lambda runs: [])
    monkeypatch.setattr(cases, "verifier_process", lambda: str(ctx.verifier.proc.pid))
    monkeypatch.setattr(cases.time, "sleep", lambda s: (ctx.verifier.kill(), ctx.verifier.start()) if s > 100 else sleep(min(s, 0.1)))
    ctx.attest = lambda: (None, "")
    r = cases.p04(ctx)
    assert r.outcome == "ERROR" and len(r.notes) == 1 and "same verifier" in r.notes[0], (r.outcome, r.notes)
    assert r.caught_by == ["verifier refused: unknown, expired or already used session"]


@pytest.mark.parametrize("name, line, runtime", [
    ("n09i", lambda text: text.replace(" intel_iommu=on", ""), {"dmar_or_ivrs_present": False, "iommu_groups": 0, "iommu_domain_types": []}),
    ("n09j", lambda text: text + " iommu.passthrough=1", {"dmar_or_ivrs_present": True, "iommu_groups": 6, "iommu_domain_types": ["identity"] * 6})], ids=["N-09i", "N-09j"])
def test_the_forged_claims_about_the_iommu(suite, name, line, runtime):
    passes(suite("tgos-0.1.8-protected", {"cpu_vendor": "GenuineIntel", "chassis_type": 1, **runtime}, line), name)
