"""The dashboard never shows more than what was measured: each of these rules could be taken out of src/tgos/dashboard without any test noticing.

The status is the repository's own capture of a protected start in a VM (`met`, with PM-2 and K-10 missing because tgos was older). Only what the test names is changed in it."""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path

import pytest

from test_dashboard_model import NOW, TEST_KEY, make, pinned_test_key, status, tile, with_lifetime

from tgos.dashboard import sources
from tgos.dashboard.model import build_model, check_rows, trust_on_this_pc
from tgos.verifier.service import canonical

BARE = "none"                                             # systemd-detect-virt's word for no virtual machine


def protected(**checks) -> dict:
    """The capture, with the two newer checks passed and without VIRT-1, so that `meta` alone says what machine it is. CHECKS changes the status of a check, None takes it out."""
    st = copy.deepcopy(status("dash-fc45-protected-attested"))
    st["checks"] = [c for c in st["checks"] if c["id"] != "VIRT-1"] + [{"id": i, "title": i, "status": "pass", "basis": "measured", "detail": ""} for i in ("PM-2", "K-10")]
    for name, value in checks.items():
        cid = name.replace("_", "-")
        st["checks"] = [c | ({"status": value} if c["id"] == cid else {}) for c in st["checks"] if c["id"] != cid or value is not None]
    return st


def shown(st: dict, virtualization: str = BARE):
    return make(st, source="helper", meta={"generated_at": NOW - 10, "boot_id": "b", "virtualization": virtualization}, now=NOW, local_boot_id="b")


@pytest.mark.parametrize("change, colour, listed", [
    ({}, "pass", ([], [])),
    ({"PM_2": None}, "warn", (["PM-2"], [])),
    ({"K_10": "unknown"}, "warn", ([], ["K-10"])),
], ids=["control-all-there", "a-check-is-missing", "a-check-is-unknown"])
def test_met_is_green_only_when_every_check_that_counts_was_evaluated(change, colour, listed):
    """D-009. The status says `met`, as an older tgos does that did not count the check yet."""
    v = shown(protected(**change)).verdict
    assert v.state == "met" and v.status == colour and (v.not_evaluated, v.unknown) == listed


@pytest.mark.parametrize("virt_1", [False, True], ids=["no-VIRT-1", "VIRT-1-unknown"])
def test_a_virtual_machine_that_the_root_helper_saw_is_never_a_physical_pc(virt_1):
    """KI-42. VIRT-1 can say `unknown`, and an older status has none; what the helper itself saw as root decides then."""
    st = protected()
    if virt_1:
        st["checks"].append({"id": "VIRT-1", "title": "Virtualization", "status": "unknown", "basis": "attester-reported", "detail": ""})
    m = shown(st, "kvm")
    assert m.platform.is_virtual is True and "VIRTUAL MACHINE (kvm)" in m.platform.banner
    assert m.verdict.status == "warn" and m.verdict.label == "MET (VIRTUAL MACHINE)" and tile(m, "tpm").virtual
    m = shown(st, BARE)                                   # control: the same status without it
    assert m.platform.is_virtual is (None if virt_1 else False) and m.verdict.label == "MET" and not tile(m, "tpm").virtual


def test_a_tile_of_two_checks_is_not_green_with_one_of_them():
    assert tile(shown(protected()), "measured_boot").status == "pass"                                    # control
    t = tile(shown(protected(MB_2=None)), "measured_boot")
    assert t.status == "unknown" and "not evaluated: MB-2" in t.text


@pytest.mark.parametrize("made, stale", [(NOW - 10, False), (None, True), ("1796300000", True)], ids=["control-ten-seconds-ago", "no-time", "a-text"])
def test_a_snapshot_that_does_not_say_when_it_was_made_is_not_taken_for_a_new_one(made, stale):
    """KI-205: MET is green only while the snapshot is known to be fresh."""
    m = make(protected(), source="helper", meta={"generated_at": made, "boot_id": "b", "virtualization": BARE}, now=NOW, local_boot_id="b")
    assert m.source.stale is stale and m.verdict.status == ("warn" if stale else "pass")
    assert m.source.stale_reason == ("The snapshot has no timestamp." if stale else "")


@pytest.mark.parametrize("same", [True, False], ids=["control-this-start", "another-start"])
def test_the_snapshot_is_compared_with_the_boot_id_of_this_pc(monkeypatch, same):
    """`gather` is what the window calls. The rule itself has tests, with a boot id that they hand in; here the kernel's own has to arrive there."""
    mine = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    st = protected() | {"meta": {"generated_at": NOW - 10, "boot_id": mine if same else "0" * 8 + mine[8:], "virtualization": BARE}}
    monkeypatch.setattr(sources, "read_root_json", lambda p, *a, **k: (json.loads(json.dumps(st)), "", "") if p == sources.STATUS_SNAPSHOT else (None, "", ""))
    monkeypatch.setattr(sources, "read_json", lambda *a, **k: (None, ""))
    inp = sources.gather(read_library=False)
    inp.now = NOW
    m = build_model(inp)
    assert inp.status_source == "helper" and m.source.stale is not same
    assert (m.verdict.label, m.verdict.status) == (("MET", "pass") if same else ("MET (when last measured)", "warn"))


@pytest.mark.parametrize("refused", [True, False], ids=["refused", "control-read"])
def test_a_refused_record_of_the_last_attestation_is_said(monkeypatch, refused):
    monkeypatch.setattr(sources, "read_root_json", lambda p, *a, **k: (None, "", "it is not owned by root") if refused and p == sources.ATTEST_RUN else (None, "", ""))
    monkeypatch.setattr(sources, "read_json", lambda *a, **k: (None, ""))
    said = [n.text for n in build_model(sources.gather(read_library=False)).notices if "last attestation run" in n.text]
    assert said == (["The record of the last attestation run is not shown: it is not owned by root."] if refused else [])


def attested(issued_ago: float = 60, fmt: str | None = None, state: str = "met"):
    """The captured result with a physical TPM's word and STATE, signed again by the tests' own key, which is pinned. A result like this is input to the window, never evidence."""
    st = with_lifetime(protected() | {"last_attestation": status("dash-fc45-protected-attested")["last_attestation"]}, issued_ago=issued_ago)
    signed = st["last_attestation"]
    r = signed["result"]
    r["platform"]["tpm_trust"], r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], r["format"] = "physical", state, fmt or r["format"]
    r["checks"] = [c for c in r["checks"] if c["id"] != "VIRT-1"]
    signed["signature"] = base64.b64encode(TEST_KEY.sign(canonical(r))).decode()
    return make(st, source="helper", cfg=pinned_test_key(), meta={"generated_at": NOW - 10, "virtualization": BARE, "tpm_clock": {"reset_count": r["quote"]["clock"]["reset_count"]}}, now=NOW)


def test_a_signed_state_that_is_not_met_is_never_shown_as_met():
    a = attested().attestation                                                      # control
    assert (a.usable, a.current, a.status, a.headline) == (True, True, "pass", "MET - physical TPM")
    a = attested(state="error").attestation
    assert (a.usable, a.status, a.headline) == (True, "unknown", "Verdict: ERROR")


def test_a_signed_result_of_another_format_is_not_read():
    a = attested(fmt="tgos-attestation-result/999").attestation
    assert (a.usable, a.signature, a.status, a.state) == (False, "valid", "fail", "") and a.headline.startswith("Unsupported result format")


@pytest.mark.parametrize("issued_ago, colour", [(60, "pass"), (10 ** 6, "unknown")], ids=["control-current", "expired"])
def test_an_attestation_that_is_not_current_says_nothing_about_this_start(issued_ago, colour):
    m = attested(issued_ago)
    text, shown_as, _ = trust_on_this_pc(["attestation"], {c.id: c for c in check_rows(protected()["checks"], "local")}, m.attestation, m.platform, False)
    assert m.attestation.usable and m.attestation.current is (colour == "pass") and shown_as == colour
    assert ("checked this boot: MET - physical TPM" in text, "this boot has no current attestation" in text) == (colour == "pass", colour != "pass")
