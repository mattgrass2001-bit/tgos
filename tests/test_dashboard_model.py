"""Dashboard view-model tests (no GTK). Inputs are REAL `tgos status --json` captures from lab VMs
(tests/fixtures/status-*.json; provenance in evidence/dashboard/capture-*.txt):

  status-fc45-generic-general.json         fc45-generic, default (unmarked) boot; last attestation = Protected Gaming
                                           Mode boot from an EARLIER boot (met_on_virtual_tpm)
  status-fc45-generic-protected.json       fc45-generic, Protected Gaming Mode boot (captured read-only later)
  snapshot-dash-fc45-protected.json        /run/tgos/status.json written by the installed tgos-status.service
  status-dash-fc45-default-noattest.json   dash-fc45, default boot, no attestation yet
  status-dash-fc45-default-attested.json   dash-fc45, default boot, fresh attestation (not_met)
  status-dash-fc45-protected-prevattest.json  dash-fc45, Protected Gaming Mode; last attestation from the default boot
  status-dash-fc45-protected-attested.json dash-fc45, Protected Gaming Mode, fresh attestation (met_on_virtual_tpm)

All are VIRTUAL platforms (OVMF + swtpm under KVM).
"""
from __future__ import annotations

import base64
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tgos.dashboard import model as M
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.dashboard.sources import load_games, parse_attestation_conf, pick_attestation

FIX = Path(__file__).parent / "fixtures"
REPO = Path(__file__).resolve().parents[1]


def status(name: str) -> dict:
    return json.loads((FIX / f"status-{name}.json").read_text())


# Every captured result was signed by the lab verifier. A result is used only when it verifies with the PINNED key
# (review verifier-4/agent-7), so tests that look at a usable result pin this key the way /etc/tgos/attestation.conf does.
LAB_KEY = status("dash-fc45-protected-attested")["last_attestation"]["verifier_public_key"]


def pinned() -> AttestationConfig:
    return AttestationConfig(present=True, verifier_public_key=LAB_KEY)


# Round 4 (review PROTO-2): every captured result above is a verifier-0.1.0 result WITHOUT expires_at, which is never
# current. Tests that need a CURRENT result use the captured result with a signed lifetime added, re-signed by this
# throwaway TEST key (not the lab verifier's key; only issued_at/expires_at change) and pin that key instead.
from cryptography.hazmat.primitives import serialization as _ser  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as _Ed  # noqa: E402

from tgos.verifier.service import RESULT_TTL, canonical  # noqa: E402

TEST_KEY = _Ed.generate()
TEST_PUB = base64.b64encode(TEST_KEY.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw)).decode()
NOW = 1796300000.0


def pinned_test_key() -> AttestationConfig:
    return AttestationConfig(present=True, verifier_public_key=TEST_PUB)


def with_lifetime(st: dict, issued_ago: float = 60, lifetime: int = RESULT_TTL, now: float = NOW) -> dict:
    """`st` (a status capture) whose embedded result carries issued_at/expires_at, re-signed with TEST_KEY."""
    st = copy.deepcopy(st)
    signed = st["last_attestation"]
    r = signed["result"]
    r["issued_at"] = int(now - issued_ago)
    r["expires_at"] = r["issued_at"] + lifetime
    signed["signature"] = base64.b64encode(TEST_KEY.sign(canonical(r))).decode()
    signed["verifier_public_key"] = TEST_PUB
    return st


def games() -> dict:
    data, _, err = load_games(str(FIX / "games-fixture.yaml"))
    assert not err
    return data


def make(st: dict | None, *, source: str = "file", att="embedded", cfg: AttestationConfig | None = None,
         meta: dict | None = None, now: float = 1796300000.0, local_boot_id: str | None = None, gm="fixture") -> M.DashboardModel:
    st = copy.deepcopy(st)
    if st is not None and meta is not None:
        st["meta"] = meta
    attestation = (st or {}).get("last_attestation") if att == "embedded" else att
    return build_model(Inputs(status=st, status_source=source, status_path="fixture", attestation=attestation,
                              games=games() if gm == "fixture" else gm, games_path="games-fixture.yaml",
                              config=cfg or AttestationConfig(), now=now, local_boot_id=local_boot_id,
                              tgos_command="/usr/bin/tgos"))


def tile(m, key):
    return next(t for t in m.summary if t.key == key)


def action(m, aid):
    return next(a for a in m.actions if a.id == aid)


def game(m, gid):
    return next(g for g in m.games.items if g.id == gid)


# --- local status ------------------------------------------------------------------------------------------------
def test_every_check_is_shown_with_basis_and_local_provenance():
    st = status("fc45-generic-general")
    m = make(st)
    rows = [r for g in m.groups for r in g.rows]
    assert sorted(r.id for r in rows) == sorted(c["id"] for c in st["checks"])   # nothing dropped or invented
    by = {r.id: r for r in rows}
    assert all(r.provenance == "local" and r.provenance_label == "Local verification" for r in rows)
    assert by["SB-1"].basis_kind == "measured" and by["SB-1"].basis_label == "MEASURED"
    assert by["TPM-1"].basis_kind == "runtime"                  # local TPM check cannot prove genuineness
    assert by["K-2"].basis == "measured+runtime" and by["K-2"].basis_kind == "mixed"
    assert by["K-5"].basis_kind == "runtime"                    # no lsm= on the default command line
    prot = {r.id: r for g in make(status("dash-fc45-protected-attested")).groups for r in g.rows}
    assert prot["K-5"].basis_kind == "measured"                 # lsm=...,bpf,... is on the measured command line
    for r in rows:                                              # statuses copied verbatim from the policy engine
        c = next(c for c in st["checks"] if c["id"] == r.id)
        assert (r.status, r.detail, r.remediation) == (c["status"], c["detail"], c["remediation"])


def test_general_boot_verdict_failures_and_remediation():
    m = make(status("fc45-generic-general"))
    assert m.verdict.state == "not_met" and m.verdict.label == "NOT MET" and m.verdict.status == "fail"
    assert [f["id"] for f in m.verdict.failing] == ["K-3", "K-4", "IO-1"]
    assert "not remote attestation" in m.verdict.scope
    assert m.verdict.note.startswith("Local/development verification")       # policy note, verbatim
    probs = [(p.id, p.status) for p in m.problems]
    assert probs[:3] == [("K-3", "fail"), ("K-4", "fail"), ("IO-1", "fail")]
    assert {"IO-2", "K-9", "PM-1", "VIRT-1"} <= {p.id for p in m.problems}
    assert all(p.status in ("fail", "warn", "unknown") for p in m.problems)
    k3 = next(p for p in m.problems if p.id == "K-3")
    assert "lockdown=integrity" in k3.remediation
    for key, st in (("lockdown", "fail"), ("kexec", "fail"), ("iommu", "fail"), ("secure_boot", "pass"),
                    ("tpm", "pass"), ("kernel_signature", "pass"), ("module_integrity", "pass"),
                    ("measured_boot", "pass"), ("bpf_lsm", "pass"), ("boot_mode", "warn")):
        assert tile(m, key).status == st, key


def test_protected_boot_all_eac_checks_pass_but_virtual_is_labelled():
    m = make(status("dash-fc45-protected-attested"))
    assert m.verdict.state == "met" and m.verdict.failing == []
    assert m.verdict.label == "MET (VIRTUAL MACHINE)" and m.verdict.status == "warn" and m.verdict.virtual
    assert m.platform.is_virtual and m.platform.virtualization == "kvm" and "VIRTUAL" in m.platform.banner
    assert all(tile(m, k).virtual for k in ("secure_boot", "tpm", "measured_boot", "iommu"))
    assert [p.id for p in m.problems] == ["VIRT-1"]


def test_boot_mode_comes_from_measured_pm1():
    assert make(status("dash-fc45-protected-attested")).mode.current == "protected"
    m = make(status("fc45-generic-general"))
    assert m.mode.current == "unmarked" and m.mode.source_check == "PM-1" and m.mode.basis_label == "MEASURED"
    st = status("fc45-generic-general")
    pm = next(c for c in st["checks"] if c["id"] == "PM-1")
    pm["detail"] = "Measured boot entry marker tgos.mode=general."            # what a TGOS General boot reports
    assert make(st).mode.current == "general"
    st["checks"] = [c for c in st["checks"] if c["id"] != "PM-1"]
    assert make(st).mode.current == "unknown"


def test_mode_switch_actions():
    m = make(status("dash-fc45-protected-attested"), source="helper")
    assert not action(m, "mode_protected").enabled and "Already" in action(m, "mode_protected").reason
    g = action(m, "mode_general")
    assert g.enabled and g.command == ["/usr/bin/pkexec", "/usr/bin/tgos", "mode", "general", "--reboot"]
    m = make(status("fc45-generic-general"), source="helper")
    assert action(m, "mode_protected").enabled and action(m, "mode_general").enabled   # unmarked boot
    assert "ONCE" in g.reason and "later boots return to Protected Gaming Mode" in g.reason
    from tgos.policy.checks import REMEDIATION
    silent = status("dash-fc45-protected-attested")                                    # KI-535: later boots do not, while the chip gives no answer
    next(c for c in silent["checks"] if c["id"] == "TPM-1").update(status="fail", remediation=REMEDIATION["tpm_silent"])
    g = action(make(silent, source="helper"), "mode_general")
    assert g.enabled and "until the security chip (TPM) answers" in g.reason and "ONCE" not in g.reason and "return" not in g.reason
    m = make(status("fc45-generic-general"), source="file")                           # never act on a file
    assert [a.id for a in m.actions if a.enabled] == ["refresh"]


# --- attestation -------------------------------------------------------------------------------------------------
def test_attestation_current_boot_valid_signature_virtual_tpm():
    from tgos.verifier.service import DISCLAIMER

    st = status("dash-fc45-protected-attested")
    reset = st["last_attestation"]["result"]["quote"]["clock"]["reset_count"]
    meta = {"tpm_clock": {"reset_count": reset}, "generated_at": 1796299990}
    # the genuine capture (verifier 0.1.0, no expires_at): shown, signature valid, but NEVER current (PROTO-2)
    a = make(st, source="helper", meta=meta, cfg=pinned()).attestation
    assert a.usable and a.signature == "valid" and a.same_boot is True
    assert a.lifetime == "invalid" and not a.current and a.status == "fail" and "NOT CURRENT" in a.headline
    # the same result with a signed lifetime (re-signed with the throwaway test key): current
    st = with_lifetime(st)
    m = make(st, source="helper", meta=meta, cfg=pinned_test_key())
    a = m.attestation
    assert a.lifetime == "valid" and a.current and a.lifetime_status == "pass" and "NOT CURRENT" not in a.headline
    assert a.present and a.usable and a.signature == "valid" and a.signature_status == "pass"
    assert (a.verifier_name, a.verifier_mode) == ("tgos-dev-verifier", "DEVELOPMENT")
    assert a.tpm_trust == "virtual" and a.tpm_virtual and "VIRTUAL TPM" in a.tpm_label
    assert a.disclaimer == st["last_attestation"]["result"]["disclaimer"]
    assert DISCLAIMER == a.disclaimer                              # verbatim from the verifier
    assert a.state == "met_on_virtual_tpm" and a.status == "warn" and "VIRTUAL TPM" in a.headline
    assert a.same_boot is True and a.mode_matches is True and "another boot" not in a.headline
    assert a.key_pinned is True and "pinned verifier key" in a.key_text
    assert "virtualization: kvm (attester-reported)" in a.platform_text
    assert all(r.provenance == "verifier" for r in a.checks)
    assert {r.id: r.basis_kind for r in a.checks}["TPM-1"] == "tpm"
    assert tile(m, "attestation").provenance == "verifier"


@pytest.mark.parametrize("failing, unverified, missing, said", [
    ([], ["IO-1"], [], "NOT MET - not proven IO-1"),
    (["K-5"], ["IO-1"], ["K-6"], "NOT MET - failing K-5; not proven IO-1, K-6"),
    (["K-5"], [], [], "NOT MET - failing K-5"), ([], ["IO-1"], ["IO-1"], "NOT MET - not proven IO-1"),
    ([], [], [], "NOT MET")])
def test_a_remote_result_that_is_not_met_names_every_reason(failing, unverified, missing, said):
    """A check without an answer counts as not met (D-009). With nothing failing, the page said "NOT MET" and no reason."""
    st = with_lifetime(status("dash-fc45-protected-attested"))
    st["last_attestation"]["result"]["verdicts"]["eac_linux_v2_platform_requirements"].update(
        state="not_met", failing=failing, unverified=unverified, not_evaluated=missing)
    st = with_lifetime(st)                                             # signed again: the page shows no result with another signature
    reset = st["last_attestation"]["result"]["quote"]["clock"]["reset_count"]
    a = make(st, source="helper", meta={"tpm_clock": {"reset_count": reset}, "generated_at": 1796299990}, cfg=pinned_test_key()).attestation
    assert (a.usable, a.current, a.status, a.headline) == (True, True, "fail", said)


def test_the_verifiers_own_row_does_not_call_a_missing_record_harmless():
    """The page Attestation lists the verifier's checks below "NOT MET - not proven IO-1". K-13 said there too that nothing depends on it."""
    st = with_lifetime(status("dash-fc45-protected-attested"))
    r = st["last_attestation"]["result"]
    r["verdicts"]["eac_linux_v2_platform_requirements"].update(state="not_met", failing=[], unverified=["IO-1"], not_evaluated=[])
    next(c for c in r["checks"] if c["id"] == "IO-1")["status"] = "unknown"
    r["checks"].append({"id": "K-13", "title": "t", "status": "unknown", "basis": "measured", "detail": "d", "evidence": {"problems": ["x"]}})
    a = make(with_lifetime(st), source="helper", cfg=pinned_test_key()).attestation
    said = next(c for c in a.checks if c.id == "K-13").plain
    assert a.usable and M.plain.REMOTE_NEEDS_IT in said and M.plain.NO_EFFECT not in said


def test_attestation_from_previous_boot_is_flagged():
    st = with_lifetime(status("dash-fc45-protected-prevattest"))  # protected boot, attestation of the default boot
    reset = st["last_attestation"]["result"]["quote"]["clock"]["reset_count"]
    a = make(st, source="helper", meta={"tpm_clock": {"reset_count": reset + 1}}, cfg=pinned_test_key()).attestation
    assert a.usable and a.same_boot is False and "PREVIOUS BOOT" in a.freshness_text
    assert a.mode_matches is False and a.status == "fail"          # not_met stays a failure
    assert "describes another boot" in a.headline and not a.current
    # fc45-generic: protected attestation (met_on_virtual_tpm) shown while running the unmarked default boot
    a = make(with_lifetime(status("fc45-generic-general")), source="helper", cfg=pinned_test_key()).attestation
    assert a.mode_matches is False and a.status == "warn" and "describes another boot" in a.headline
    assert any("Protected Gaming Mode" in n for n in a.notes) and not a.current


def test_attestation_freshness_by_timestamps_when_no_tpm_counter():
    st = status("dash-fc45-protected-attested")
    issued = st["last_attestation"]["result"]["issued_at"]
    assert make(st, source="helper", meta={"boot_time": issued - 60}, cfg=pinned()).attestation.same_boot is True
    a = make(st, source="helper", meta={"boot_time": issued + 60}, cfg=pinned()).attestation
    assert a.same_boot is False and "clocks" in a.freshness_text
    assert make(st, source="helper", cfg=pinned()).attestation.same_boot is None    # raw `tgos status --json`: no boot reference


def test_tampered_attestation_is_rejected():
    st = status("dash-fc45-default-attested")
    forged = copy.deepcopy(st["last_attestation"])
    forged["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] = "met"
    forged["result"]["verdicts"]["hardware_trust"] = "physical"
    forged["result"]["platform"]["tpm_trust"] = "physical"
    m = make(st, source="helper", att=forged)
    a = m.attestation
    assert a.signature == "invalid" and not a.usable and a.status == "fail" and "INVALID" in a.headline
    assert a.checks == [] and a.state == "" and a.tpm_trust == ""       # nothing from a forged result is shown
    assert all(g.attested is None for g in m.games.items)


def test_pinned_verifier_key():
    st = status("dash-fc45-protected-attested")
    key = st["last_attestation"]["verifier_public_key"]
    a = make(st, source="helper", cfg=AttestationConfig(present=True, verifier_public_key=key)).attestation
    assert a.usable and a.key_pinned is True
    other = base64.b64encode(bytes(32)).decode()
    a = make(st, source="helper", cfg=AttestationConfig(present=True, verifier_public_key=other)).attestation
    assert not a.usable and a.key_pinned is False and a.status == "fail" and "untrusted key" in a.headline
    a = make(st, source="helper", cfg=AttestationConfig(present=True, verifier_public_key="%%%")).attestation
    assert not a.usable and a.key_pinned is False


def test_no_attestation_and_attest_action():
    m = make(status("dash-fc45-default-noattest"), source="helper")
    assert not m.attestation.present and m.attestation.status == "n/a" and m.attestation.not_set_up      # no verifier: calm (D-258)
    assert not action(m, "attest").enabled and "VERIFIER_URL" in action(m, "attest").reason
    cfg = parse_attestation_conf(f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={LAB_KEY}\nALLOW_INSECURE_HTTP=yes\n")
    m = make(status("dash-fc45-default-noattest"), source="helper", cfg=cfg)
    a = action(m, "attest")
    assert a.enabled and a.command == ["/usr/bin/pkexec", "/usr/bin/tgos", "attest", "--verifier", "http://10.0.2.2:8080",
                                       "--json"]


def test_attestation_config_parser():
    cfg = parse_attestation_conf('# c\nexport verifier_url = "https://v.example/"\nVERIFIER_PUBLIC_KEY=abc=\nnonsense\n')
    assert cfg.verifier_url == "https://v.example/" and cfg.verifier_public_key == "abc="
    assert any("not a KEY=VALUE" in p for p in cfg.problems)
    bad = parse_attestation_conf("VERIFIER_URL=file:///etc/shadow\n")
    assert bad.verifier_url is None and any("http(s)" in p for p in bad.problems)


def test_pick_newest_attestation():
    st = status("dash-fc45-protected-prevattest")
    newer = status("dash-fc45-protected-attested")["last_attestation"]
    assert pick_attestation(st, newer)[0] is newer
    assert pick_attestation(st, None)[0] is st["last_attestation"]
    assert pick_attestation(None, None) == (None, "")


# --- games -------------------------------------------------------------------------------------------------------
FORBIDDEN = ("playable", "supported", "works on", "compatible")


def test_games_platform_readiness_is_separate_from_publisher_status():
    st = status("dash-fc45-protected-attested")
    reset = st["last_attestation"]["result"]["quote"]["clock"]["reset_count"]
    # PROTO-2: the genuine 0.1.0 result has no expires_at, so it never feeds the attested readiness
    m = make(st, source="helper", meta={"tpm_clock": {"reset_count": reset}}, cfg=pinned())
    assert game(m, "fixture-arena").attested is None and m.attestation.lifetime == "invalid"
    m = make(with_lifetime(st), source="helper", meta={"generated_at": NOW - 10, "tpm_clock": {"reset_count": reset}}, cfg=pinned_test_key())
    g = game(m, "fixture-arena")
    assert g.platform.state == "satisfied" and g.platform.label == "Platform requirements satisfied (locally verified)"
    assert g.platform.basis == "local"
    assert g.attested is not None and g.attested.state == "satisfied" and g.attested.status == "warn"
    assert "attested by tgos-dev-verifier" in g.attested.label and "VIRTUAL TPM" in g.attested.label
    assert g.publisher_status == "pending_publisher_authorization" and g.publisher_status_kind == "pending"
    assert g.virtual_platform
    for gm in m.games.items:
        texts = [gm.platform.label, gm.attested.label if gm.attested else ""]
        if gm.publisher_status in M.PUBLISHER_STATUS:
            texts.append(gm.publisher_status_label)
        assert not any(w in t.lower() for t in texts for w in FORBIDDEN), gm.id


def test_games_on_general_boot_and_edge_cases():
    m = make(status("fc45-generic-general"))
    g = game(m, "fixture-arena")
    assert g.platform.state == "not_satisfied" and g.platform.failing == ["K-3", "K-4", "IO-1"]
    assert g.attested is None                                     # attestation describes another boot
    assert game(m, "fixture-minimal").platform.label == "Platform requirements satisfied (locally verified)"
    assert game(m, "fixture-minimal").publisher_status_kind == "verified"
    k = game(m, "fixture-kernel-ac")
    assert k.platform.state == "no_profile" and k.publisher_status_kind == "blocked" and "Windows kernel driver" in k.blocker
    assert game(m, "fixture-untested").platform.state == "unknown_profile"
    odd = game(m, "fixture-odd-status")
    assert odd.publisher_status_kind == "unknown" and odd.publisher_status_label.startswith("Unrecognised status")
    assert odd.title == "Fixture Odd Status <&> (markup test)"
    assert any("broken-profile" in p for p in m.games.problems) and any("#7" in p for p in m.games.problems)
    assert [x.id for x in m.games.items] == ["fixture-arena", "fixture-royale", "fixture-kernel-ac", "fixture-minimal",
                                             "fixture-untested", "fixture-odd-status"]


def test_undetermined_check_never_counts_as_satisfied():
    st = status("dash-fc45-protected-attested")
    next(c for c in st["checks"] if c["id"] == "K-5")["status"] = "unknown"
    m = make(st, att=None)
    g = game(m, "fixture-arena")
    assert g.platform.state == "not_evaluated" and g.platform.undetermined == ["K-5"]
    assert m.verdict.unknown == ["K-5"] and m.verdict.status == "warn"
    st["checks"] = [c for c in st["checks"] if c["id"] != "IO-1"]
    assert game(make(st, att=None), "fixture-arena").platform.missing == ["IO-1"]


def test_missing_or_invalid_game_list(tmp_path):
    data, path, err = load_games(str(tmp_path / "nope.yaml"))
    assert data is None and "not found" in err
    m = make(status("fc45-generic-general"), gm=None)
    assert not m.games.available and m.games.items == []
    bad = tmp_path / "g.yaml"
    bad.write_text("schema: tgos-games/9\ngames: []\n")
    data, _, _ = load_games(str(bad))
    m = make(status("fc45-generic-general"), gm=data)
    assert not m.games.available and "Unsupported game list schema" in m.games.message
    bad.write_text("schema: [unclosed\n")
    assert "unreadable" in load_games(str(bad))[2]


# --- sources / staleness / no data --------------------------------------------------------------------------------
def test_helper_snapshot_staleness():
    st = status("dash-fc45-protected-attested")
    m = make(st, source="helper", meta={"generated_at": 1796300000 - 3600, "boot_id": "b1"}, local_boot_id="b1")
    assert m.source.stale and "old" in m.source.stale_reason
    m = make(st, source="helper", meta={"generated_at": 1796300000 - 10, "boot_id": "b0"}, local_boot_id="b1")
    assert m.source.stale and "different boot" in m.source.stale_reason
    m = make(st, source="helper", meta={"generated_at": 1796300000 - 10, "boot_id": "b1"}, local_boot_id="b1")
    assert not m.source.stale and m.source.age_seconds == 10


@pytest.mark.parametrize("source", ["helper", "pkexec"])
def test_an_old_check_makes_nothing_green(source):
    """KI-205, KI-414: neither the verdict nor a tile, a game or the mode, whichever way root made the check. A failure is no better for its age."""
    def shown(name, age):
        return make(status(name), source=source, meta={"generated_at": NOW - age, "boot_id": "b"}, local_boot_id="b")
    now, old = shown("dash-fc45-protected-attested", 10), shown("dash-fc45-protected-attested", 3600)
    green = [t.key for t in now.summary if t.status == "pass"]
    assert {"boot_mode", "secure_boot", "tpm", "lockdown"} <= set(green) and game(now, "fixture-arena").platform.status == now.mode.status == "pass"
    assert old.source.stale and [t.key for t in old.summary if t.status == "pass"] == [] and old.mode.status == "warn"
    assert all(tile(old, k).status == "warn" and (k == "boot_mode" or tile(old, k).text == tile(now, k).text + M.WHEN) for k in green)
    arena = game(old, "fixture-arena").platform
    assert (arena.state, arena.status, arena.label) == ("satisfied", "warn", M.PLATFORM_LOCAL_OK + M.WHEN)
    now, old = shown("fc45-generic-general", 10), shown("fc45-generic-general", 3600)
    failed = [t.key for t in now.summary if t.status == "fail"]
    assert "lockdown" in failed and [t.key for t in old.summary if t.status == "fail"] == failed and game(old, "fixture-arena").platform.status == "fail"


def test_no_status_data_is_explicit():
    m = build_model(Inputs(games=games(), games_path="g", now=1.0))
    assert m.verdict.label == "NO DATA" and m.verdict.status == "unknown"
    assert m.mode.current == "unknown" and m.groups == [] and m.problems == []
    assert [t.key for t in m.summary] == ["attestation"]
    assert any("No platform status" in n.text for n in m.notices)
    assert all(g.platform.state in ("not_evaluated", "no_profile", "unknown_profile") for g in m.games.items)


def test_helper_error_snapshot_is_shown_as_error():
    m = build_model(Inputs(status={"checks": [], "verdict": None, "last_attestation": None,
                                   "meta": {"error": "EventLogError: truncated"}}, status_source="helper", now=1.0))
    assert any(n.level == "error" and "EventLogError" in n.text for n in m.notices)
    assert m.verdict.label == "NO DATA"


def test_dump_model_does_not_need_gtk(tmp_path):
    fake = tmp_path / "gi"
    fake.mkdir()
    (fake / "__init__.py").write_text("raise ImportError('GTK must not be imported by --dump-model')\n")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(tmp_path), str(REPO / "src")]))
    conf = tmp_path / "attestation.conf"
    conf.write_text(f"VERIFIER_PUBLIC_KEY={LAB_KEY}\n")
    out = subprocess.run([sys.executable, "-m", "tgos.dashboard", "--dump-model",
                          "--status-file", str(FIX / "status-dash-fc45-protected-attested.json"),
                          "--games", str(FIX / "games-fixture.yaml"), "--now", "1796300000",
                          "--attestation-conf", str(conf), "--no-library"],
                         capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    assert d["format"] == "tgos-dashboard-model/1" and d["source"]["kind"] == "file"
    assert d["games"]["library"]["read"] is False                    # --no-library: the developer's own games stay out of the output
    assert d["verdict"]["state"] == "met"
    # a key from a file the user chose is never used (KI-98): the result is shown as untrusted test data
    assert d["attestation"]["usable"] is False and d["attestation"]["headline"].startswith("UNTRUSTED TEST DATA")
    assert {g["id"] for g in d["games"]["items"]} >= {"fixture-arena"}


def test_real_snapshot_written_by_tgos_status_service():
    """snapshot-dash-fc45-protected.json = /run/tgos/status.json written by the installed, hardened
    tgos-status.service on dash-fc45 (Protected Gaming Mode) after tgos-attest.service ran against the lab verifier
    (evidence/dashboard/vm-install-e2e.txt). The guest clock was ~6 h behind the verifier's: only the TPM reset
    counter can tie the attestation to this boot reliably."""
    snap = json.loads((FIX / "snapshot-dash-fc45-protected.json").read_text())
    meta = snap["meta"]
    assert meta["format"] == "tgos-status-snapshot/1" and meta["euid"] == 0 and meta["error"] == ""
    assert meta["tpm_clock"]["reset_count"] == snap["last_attestation"]["result"]["quote"]["clock"]["reset_count"]
    key = snap["last_attestation"]["verifier_public_key"]
    cfg = parse_attestation_conf(f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={key}\nALLOW_INSECURE_HTTP=yes\n")
    inp = Inputs(status=snap, status_source="helper", status_path="/run/tgos/status.json",
                 attestation=snap["last_attestation"], games=games(), config=cfg, now=meta["generated_at"] + 30,
                 local_boot_id=meta["boot_id"], status_unit=True, attest_unit=True, tgos_command="/usr/local/bin/tgos")
    m = build_model(inp)
    assert m.source.kind == "helper" and not m.source.stale and m.source.age_seconds == 30
    assert m.source.host["virtualization"] == "kvm" and m.platform.is_virtual
    assert m.mode.current == "protected" and m.verdict.state == "met"
    a = m.attestation
    assert a.usable and a.key_pinned is True and a.same_boot is True and "reset counter" in a.freshness_text
    # PROTO-2: this genuine 0.1.0 result has no expires_at: shown, never current, never used for games
    assert a.lifetime == "invalid" and not a.current and a.status == "fail" and "NOT CURRENT" in a.headline
    assert game(m, "fixture-arena").attested is None
    # with a signed lifetime (re-signed with the throwaway test key, pinned instead of the lab key) it is current
    snap = with_lifetime(snap, now=inp.now)
    inp.status, inp.attestation = snap, snap["last_attestation"]
    inp.config = parse_attestation_conf(f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={TEST_PUB}\n"
                                        "ALLOW_INSECURE_HTTP=yes\n")
    m = build_model(inp)
    a = m.attestation
    assert a.usable and a.current and a.same_boot is True and "reset counter" in a.freshness_text
    assert a.status == "warn" and a.headline == "MET ON VIRTUAL TPM - validates the software path only"
    assert game(m, "fixture-arena").attested.state == "satisfied"
    trigger = ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-dashboard-trigger"]          # D-073
    assert action(m, "refresh").command == trigger + ["status"]
    assert action(m, "attest").command == trigger + ["attest"]
    # the same files one boot later: the TPM reset counter moved on, so the result is flagged as a previous boot
    later = copy.deepcopy(snap)
    later["meta"]["tpm_clock"]["reset_count"] += 1
    inp.status, inp.local_boot_id = later, "another-boot"
    m = build_model(inp)
    assert m.attestation.same_boot is False and m.attestation.status == "warn"
    assert game(m, "fixture-arena").attested is None
    assert m.source.stale and "different boot" in m.source.stale_reason


def test_fc45_generic_both_boots():
    """fc45-generic (security-suite agent's VM, read only): default boot and a Protected Gaming Mode boot."""
    gen, prot = make(status("fc45-generic-general")), make(status("fc45-generic-protected"), source="helper", meta={"generated_at": NOW - 10}, cfg=pinned())
    assert (gen.verdict.state, gen.mode.current) == ("not_met", "unmarked")
    assert (prot.verdict.state, prot.mode.current) == ("met", "protected")
    assert prot.attestation.usable and prot.attestation.mode_matches is True
    assert game(prot, "fixture-arena").platform.label == "Platform requirements satisfied (locally verified)"
    assert game(gen, "fixture-arena").platform.state == "not_satisfied"


@pytest.mark.parametrize("name", ["fc45-generic-general", "fc45-generic-protected", "dash-fc45-default-noattest",
                                  "dash-fc45-default-attested", "dash-fc45-protected-prevattest",
                                  "dash-fc45-protected-attested"])
def test_every_capture_builds_and_serialises(name):
    m = make(status(name))
    json.dumps(m.to_dict())
    assert {"secure_boot", "tpm", "kernel_signature", "module_integrity", "iommu", "measured_boot", "lockdown",
            "bpf_lsm", "attestation", "boot_mode"} <= {t.key for t in m.summary}
