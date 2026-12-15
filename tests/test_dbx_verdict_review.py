"""The independent review of the dbx rule (E-155, D-078): its proof tests, and the tests of its fixes RX-3 and RX-4.

The review (evidence/dbx-verifier/review/) planted faults that tests/test_dbx_verdict.py let pass. The tests named test_rx_* are the
reviewer's (evidence/dbx-verifier/review/test_review_dbx.py), ported unchanged where they pass on c033cc0: they pin properties that the
first tests left open (RX-1, RX-2), and they pass on c033cc0 and on the fix. The generator test is widened for RX-3, and the
test_rx4_* tests are new for RX-4: both fail on c033cc0 (evidence/dbx-verifier/review-tests-on-c033cc0.txt).

UNIT only: the logs are the lab's vectors with changed digests, types or appended events.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import re
import struct
from pathlib import Path

import pytest

import test_dbx_verdict as T
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.policy.checks import FAIL

ROOT = Path(T.ROOT)
NAMED = 8           # measured.DBX_NAMED: the distinct revoked digests that K-1 names (RX-4); a literal, so the tests run on c033cc0

# Every logged type a PCR 2 or PCR 4 extension can carry that tests/test_dbx_verdict.py does not try (it tries only
# EV_EFI_BOOT_SERVICES_APPLICATION, EV_EFI_BOOT_SERVICES_DRIVER and EV_EFI_PLATFORM_FIRMWARE_BLOB). Types are not covered by the digest,
# so each must be looked up.
TYPES = {
    "EV_POST_CODE": tcg.EV_POST_CODE, "EV_IPL": tcg.EV_IPL, "EV_COMPACT_HASH": tcg.EV_COMPACT_HASH,
    "EV_S_CRTM_CONTENTS": tcg.EV_S_CRTM_CONTENTS, "EV_NONHOST_CODE": tcg.EV_NONHOST_CODE,
    "EV_EFI_RUNTIME_SERVICES_DRIVER": tcg.EV_EFI_RUNTIME_SERVICES_DRIVER,
    "EV_EFI_PLATFORM_FIRMWARE_BLOB2": tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB2,
    "EV_EFI_HANDOFF_TABLES": tcg.EV_EFI_HANDOFF_TABLES, "EV_EFI_HCRTM_EVENT": tcg.EV_EFI_HCRTM_EVENT,
    "EV_EFI_SPDM_FIRMWARE_BLOB": tcg.EV_EFI_SPDM_FIRMWARE_BLOB, "EV_EVENT_TAG": tcg.EV_EVENT_TAG,
    "vendor 0x7fff0001": 0x7FFF0001,
}


# =============================================================================================================================================
# RX-1: whatever its logged type
# =============================================================================================================================================
@pytest.mark.parametrize("tname", sorted(TYPES))
@pytest.mark.parametrize("where", ["PCR 4 kernel", "PCR 2 driver"])
def test_rx_any_logged_type_is_looked_up(tname, where):
    """A revoked image relabelled as any other type, in the kernel's place or as the PCR 2 driver, is still refused (review faults R1,
    R2: a scan that skips EV_IPL, EV_COMPACT_HASH and EV_POST_CODE, or that reads PCR 2 only for driver and firmware-blob types, gave a
    false met there)."""
    index = T.GEN_KERNEL if where == "PCR 4 kernel" else T.GEN_DRIVER
    raw = T.redigest(T.protected_log(), index, T.X64_SHIM, etype=TYPES[tname])
    c, v = T.appraise(raw)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", (tname, c["K-1"].detail)
    T.names_the_revocation(c["K-1"].detail, T.X64_SHIM, "X64", "2018-04-01")
    assert f"PCR {4 if where.startswith('PCR 4') else 2} #{index}" in c["K-1"].detail


# =============================================================================================================================================
# RX-2: the other gaps of the first tests
# =============================================================================================================================================
@pytest.mark.parametrize("virt", ["none", "kvm"])
def test_rx_optional_table_counts_in_pcr2(virt):
    """An X64_OPTIONAL digest as a PCR 2 driver (the first PCR 2 tests use an X64 digest only; review fault R3)."""
    c, v = T.appraise(T.redigest(T.protected_log(), T.GEN_DRIVER, T.OPT_GRUB), virt=virt)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", c["K-1"].detail
    T.names_the_revocation(c["K-1"].detail, T.OPT_GRUB, "X64_OPTIONAL", "2020-07-01")


def test_rx_every_hit_is_reported():
    """Two revoked measurements: both are named in the detail and in K-1's evidence (the first tests have one hit each; review fault R4)."""
    raw = T.redigest(T.redigest(T.protected_log(), T.GEN_DRIVER, T.OPT_GRUB), T.GEN_KERNEL, T.X64_SHIM)
    c, _ = T.appraise(raw)
    hits = c["K-1"].evidence["dbx_list"]["revoked"]
    assert [(h["pcr"], h["event"], h["sha256"], h["list"]) for h in hits] == [
        (2, T.GEN_DRIVER, T.OPT_GRUB, "X64_OPTIONAL"), (4, T.GEN_KERNEL, T.X64_SHIM, "X64")], hits
    assert T.OPT_GRUB in c["K-1"].detail and T.X64_SHIM in c["K-1"].detail


def test_rx_revocation_is_a_tpm_bound_problem_not_a_label():
    """A revocation is judged on the TPM-bound digest: it belongs to boot_path.problems, never to the PCR 9 'labels, not digest-bound'
    consistency list, and the detail must not frame it as label-only (review fault R6)."""
    c, _ = T.appraise(T.redigest(T.protected_log(), T.GEN_KERNEL, T.X64_SHIM))
    bp = c["K-1"].evidence["boot_path"]
    assert any(measured.P_REVOKED in p for p in bp["problems"]), bp
    assert not any(measured.P_REVOKED in p for p in bp["pcr9_consistency"]), bp
    for part in c["K-1"].detail.split("; "):
        if measured.P_REVOKED in part:
            assert "not digest-bound" not in part, part


def test_rx_relabelled_as_action_with_contradicting_data_is_still_looked_up():
    """A revoked kernel relabelled EV_EFI_ACTION (its data then contradicts its digest, an 'unbound' event): K-1 itself must still name
    the revocation, not only MB-2's 'event data contradicts digests' (review fault R5)."""
    raw = T.redigest(T.protected_log(), T.GEN_KERNEL, T.X64_SHIM, etype=tcg.EV_EFI_ACTION)
    c, v = T.appraise(raw)
    assert v["state"] == "not_met" and c["K-1"].status == FAIL
    T.names_the_revocation(c["K-1"].detail, T.X64_SHIM, "X64", "2018-04-01")


def test_rx_empty_list_has_its_own_remediation(monkeypatch):
    """Review fault R7: without its own remediation an empty list got the generic boot-path text."""
    T.with_table(monkeypatch, empty=True)
    c, _ = T.appraise(T.protected_log())
    assert "gen-dbx-list.py" in c["K-1"].remediation, c["K-1"].remediation


# =============================================================================================================================================
# RX-2 and RX-3: the generator stops, with its own message, on an allowlist it cannot read whole
# =============================================================================================================================================
def _gen():
    spec = importlib.util.spec_from_file_location("gen_dbx_list_rx", ROOT / "tools/gen-dbx-list.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


GOOD = "a" * 64
UNREADABLE = {
    # the reviewer's four (R8: an unreadable allowlist skipped); on c033cc0 the fourth stopped with a TypeError traceback (RX-3)
    "missing": None,
    "not-json": b"{not json",
    "no-entries": b'{"format": "x"}',
    "entries-not-a-list": b'{"entries": 5}',
    # RX-3: before the fix a traceback (KeyError, AttributeError, TypeError) or, for a digest that is not one, no stop at all
    "document-is-a-list": b"[]",
    "entry-not-an-object": b'{"entries": [5]}',
    "entry-without-digest": b'{"entries": [{"distro": "x"}]}',
    "digest-not-hex": b'{"entries": [{"authenticode_sha256": "not a digest"}]}',
    "digest-not-a-string": b'{"entries": [{"authenticode_sha256": 5}]}',
    "mokmanager-not-a-list": json.dumps({"entries": [{"authenticode_sha256": GOOD, "mokmanager": 5}]}).encode(),
    "mokmanager-without-digest": json.dumps({"entries": [{"authenticode_sha256": GOOD, "mokmanager": [{"files": []}]}]}).encode(),
}


@pytest.mark.parametrize("case", list(UNREADABLE))
def test_rx_generator_stops_on_an_unreadable_allowlist(tmp_path, case):
    """evidence/dbx-verifier/README.md: 'An allowlist it cannot read also stops it.' It stops with its own message, naming the file
    (RX-3), never with a traceback, and never goes on without the builds it could not read."""
    p = tmp_path / "grub-allowlist.json"
    if UNREADABLE[case] is not None:
        p.write_bytes(UNREADABLE[case])
    with pytest.raises(SystemExit) as stop:
        _gen().allowlisted((ROOT / "data/reference/shim-allowlist.json", p))
    assert "cannot read the allowlist" in str(stop.value) and "grub-allowlist.json" in str(stop.value), stop.value


def test_control_the_generator_reads_both_real_allowlists_whole():
    """Every entry and MokManager of data/reference, in lower case: the checks of RX-3 refuse none of them."""
    got = _gen().allowlisted()
    assert set(got) == set(T._allowlisted()) and len(got) >= 16 and T.MM in got
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in got)


# =============================================================================================================================================
# Record item 1: the lab's logs, counted by distinct content, with the logs embedded as base64 in evidence JSON
# =============================================================================================================================================
def test_rx_lab_logs_have_no_hit_including_base64_embedded_logs():
    """Re-run of the lab-logs claim, widened to the event logs embedded as base64 in evidence JSON (the reviewer's test)."""
    if not (ROOT / "evidence").is_dir():
        pytest.skip("no evidence/ in this copy")
    seen, hits = set(), []
    for p in sorted((ROOT / "evidence").rglob("*")) + sorted((ROOT / "tests/vectors").rglob("*")):
        if not p.is_file() or p.stat().st_size > 40_000_000:
            continue
        raw = p.read_bytes()
        cands = [raw] if b"Spec ID Event03" in raw[:200] else []
        if p.suffix == ".json":
            cands += [b for m in re.finditer(rb'"([A-Za-z0-9+/=]{200,})"', raw)
                      for b in [base64.b64decode(m.group(1), validate=False)] if b"Spec ID Event03" in b[:200]]
        for c in cands:
            try:
                log = tcg.parse(c)
            except tcg.EventLogError:
                continue
            seen.add(hashlib.sha256(c).hexdigest())
            hits += [(str(p), r.index) for r in measured.interpret(log).dbx_revoked]
    assert len(seen) >= 60 and not hits, (len(seen), hits)


# =============================================================================================================================================
# RX-4: the output is bounded, the verdict stays fail-closed
# =============================================================================================================================================
def _sizes(c: dict) -> tuple[int, int]:
    """(K-1 as JSON, MB-2's boot_path evidence as JSON), in bytes: the two places the revocations are written."""
    return len(json.dumps(c["K-1"].to_dict())), len(json.dumps(c["MB-2"].to_dict()["evidence"]["boot_path"]))


def test_rx4_one_revoked_digest_measured_many_times_is_named_once():
    """The review's case: 20,000 appended events with one revoked digest gave a 10 MB K-1 detail and 33 MB of checks. Now the digest is
    named once, with its first event and the number of events that carry it."""
    n = 20_000
    c, v = T.appraise(T.protected_log() + T.record(4, T.EV_APP, b"", T.X64_SHIM) * n)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", v
    detail = c["K-1"].detail
    T.names_the_revocation(detail, T.X64_SHIM, "X64", "2018-04-01")
    assert detail.count(T.X64_SHIM) == 1 and f"and {n - 1} more PCR 2 or PCR 4 measurement(s) with the same digest" in detail, detail
    ev = c["K-1"].evidence["dbx_list"]
    assert len(ev["revoked"]) == 1 and ev["revoked"][0]["events"] == n, ev["revoked"][:2]
    assert ev["revoked_digests"] == 1 and ev["revoked_events"] == n
    k1, mb2 = _sizes(c)
    assert k1 < 16_000 and mb2 < 16_000, (k1, mb2)
    assert "dbx" in c["K-1"].remediation


@pytest.mark.parametrize("mode, virt", [("local", "none"), ("local", "kvm"), ("remote", "none")])
def test_rx4_every_digest_of_the_list_is_counted_and_eight_are_named(mode, virt):
    """All 445 digests of Microsoft's list appended once each: K-1 names the first eight in log order, counts the rest, and fails."""
    every = sorted(measured.DBX_REVOKED)
    c, v = T.appraise(T.protected_log() + b"".join(T.record(4, T.EV_APP, b"", h) for h in every), mode, virt)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", v
    detail = c["K-1"].detail
    assert [h for h in every if h in detail] == every[:NAMED], [h for h in every if h in detail][:12]
    assert f"{len(every) - NAMED} more distinct digest(s), in {len(every) - NAMED} PCR 2 or PCR 4 measurement(s), are " \
           f"{T.PHRASE} too" in detail, detail[-600:]
    ev = c["K-1"].evidence["dbx_list"]
    assert [r["sha256"] for r in ev["revoked"]] == every[:NAMED] and all(r["events"] == 1 for r in ev["revoked"])
    assert ev["revoked_digests"] == len(every) == ev["revoked_events"] == 445
    k1, mb2 = _sizes(c)
    assert k1 < 16_000 and mb2 < 16_000, (k1, mb2)


def test_rx4_a_long_logged_device_path_is_cut():
    """The device path is the event's own text, not covered by the digest: 300,059 characters were copied into each of K-1's detail, K-1's
    evidence and MB-2's evidence. Now it is cut to TEXT_LIMIT characters and its length is named."""
    name = "\\EFI\\" + "A" * 30_000
    node = struct.pack("<BBH", 4, 4, 4 + 2 * len(name) + 2) + name.encode("utf-16-le") + b"\0\0"
    dp = node * 10 + b"\x7f\xff\x04\x00"
    raw = T.protected_log() + T.record(4, T.EV_APP, struct.pack("<QQQQ", 0, 0, 0, len(dp)) + dp, T.X64_SHIM)
    c, v = T.appraise(raw)
    assert c["K-1"].status == FAIL and v["state"] == "not_met"
    T.names_the_revocation(c["K-1"].detail, T.X64_SHIM, "X64", "2018-04-01")
    assert f"[{10 * len(name) + 9} characters]" in c["K-1"].detail and len(c["K-1"].detail) < 2_000, len(c["K-1"].detail)
    k1, mb2 = _sizes(c)
    assert k1 < 16_000 and mb2 < 16_000, (k1, mb2)


def test_rx4_the_count_alone_still_fails(monkeypatch):
    """Fail-closed whatever the cap: with no digest named (DBX_NAMED 0) the count of the rest is a problem of its own, so K-1 fails with
    the dbx remediation. raising=False: on c033cc0 the name does not exist and the assertion on the count fails there."""
    monkeypatch.setattr(measured, "DBX_NAMED", 0, raising=False)
    c, v = T.appraise(T.redigest(T.protected_log(), T.GEN_KERNEL, T.X64_SHIM))
    assert c["K-1"].status == FAIL and v["state"] == "not_met"
    assert f"1 more distinct digest(s), in 1 PCR 2 or PCR 4 measurement(s), are {T.PHRASE} too" in c["K-1"].detail, c["K-1"].detail
    assert "dbx" in c["K-1"].remediation, c["K-1"].remediation
