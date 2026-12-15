"""Independent review of c033cc0 (E-155, D-078): proof tests. Run from the tree:
    PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider evidence/dbx-verifier/review/test_review_dbx.py
All pass on c033cc0. Each one pins a property that tests/test_dbx_verdict.py leaves open (see planted-faults.txt)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

import test_dbx_verdict as T
import test_ima_seal as S
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.policy.checks import FAIL

ROOT = Path(T.ROOT)

# Every logged type a PCR 2 or PCR 4 extension can carry that the author's tests do not try (they try only
# EV_EFI_BOOT_SERVICES_APPLICATION, EV_EFI_BOOT_SERVICES_DRIVER and EV_EFI_PLATFORM_FIRMWARE_BLOB). Types are not covered by
# the digest, so each must be looked up.
TYPES = {
    "EV_POST_CODE": tcg.EV_POST_CODE, "EV_IPL": tcg.EV_IPL, "EV_COMPACT_HASH": tcg.EV_COMPACT_HASH,
    "EV_S_CRTM_CONTENTS": tcg.EV_S_CRTM_CONTENTS, "EV_NONHOST_CODE": tcg.EV_NONHOST_CODE,
    "EV_EFI_RUNTIME_SERVICES_DRIVER": tcg.EV_EFI_RUNTIME_SERVICES_DRIVER,
    "EV_EFI_PLATFORM_FIRMWARE_BLOB2": tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB2,
    "EV_EFI_HANDOFF_TABLES": tcg.EV_EFI_HANDOFF_TABLES, "EV_EFI_HCRTM_EVENT": tcg.EV_EFI_HCRTM_EVENT,
    "EV_EFI_SPDM_FIRMWARE_BLOB": tcg.EV_EFI_SPDM_FIRMWARE_BLOB, "EV_EVENT_TAG": tcg.EV_EVENT_TAG,
    "vendor 0x7fff0001": 0x7FFF0001,
}


@pytest.mark.parametrize("tname", sorted(TYPES))
@pytest.mark.parametrize("where", ["PCR 4 kernel", "PCR 2 driver"])
def test_rx_any_logged_type_is_looked_up(tname, where):
    """A revoked image relabelled as any other type, in the kernel's place or as the PCR 2 driver, is still refused."""
    index = T.GEN_KERNEL if where == "PCR 4 kernel" else T.GEN_DRIVER
    raw = T.redigest(T.protected_log(), index, T.X64_SHIM, etype=TYPES[tname])
    c, v = T.appraise(raw)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", (tname, c["K-1"].detail)
    T.names_the_revocation(c["K-1"].detail, T.X64_SHIM, "X64", "2018-04-01")
    assert f"PCR {4 if where.startswith('PCR 4') else 2} #{index}" in c["K-1"].detail


@pytest.mark.parametrize("virt", ["none", "kvm"])
def test_rx_optional_table_counts_in_pcr2(virt):
    """An X64_OPTIONAL digest as a PCR 2 driver (the author's PCR 2 tests use an X64 digest only)."""
    c, v = T.appraise(T.redigest(T.protected_log(), T.GEN_DRIVER, T.OPT_GRUB), virt=virt)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", c["K-1"].detail
    T.names_the_revocation(c["K-1"].detail, T.OPT_GRUB, "X64_OPTIONAL", "2020-07-01")


def test_rx_every_hit_is_reported():
    """Two revoked measurements: both are named in the detail and in K-1's evidence (the author's tests have one hit each)."""
    raw = T.redigest(T.redigest(T.protected_log(), T.GEN_DRIVER, T.OPT_GRUB), T.GEN_KERNEL, T.X64_SHIM)
    c, _ = T.appraise(raw)
    hits = c["K-1"].evidence["dbx_list"]["revoked"]
    assert [(h["pcr"], h["event"], h["sha256"], h["list"]) for h in hits] == [
        (2, T.GEN_DRIVER, T.OPT_GRUB, "X64_OPTIONAL"), (4, T.GEN_KERNEL, T.X64_SHIM, "X64")], hits
    assert T.OPT_GRUB in c["K-1"].detail and T.X64_SHIM in c["K-1"].detail


def test_rx_revocation_is_a_tpm_bound_problem_not_a_label():
    """A revocation is judged on the TPM-bound digest: it belongs to boot_path.problems, never to the PCR 9 'labels, not
    digest-bound' consistency list, and the detail must not frame it as label-only."""
    c, _ = T.appraise(T.redigest(T.protected_log(), T.GEN_KERNEL, T.X64_SHIM))
    bp = c["K-1"].evidence["boot_path"]
    assert any(measured.P_REVOKED in p for p in bp["problems"]), bp
    assert not any(measured.P_REVOKED in p for p in bp["pcr9_consistency"]), bp
    for part in c["K-1"].detail.split("; "):
        if measured.P_REVOKED in part:
            assert "not digest-bound" not in part, part


def test_rx_relabelled_as_action_with_contradicting_data_is_still_looked_up():
    """A revoked kernel relabelled EV_EFI_ACTION (its data then contradicts its digest, an 'unbound' event): K-1 itself
    must still name the revocation, not only MB-2's 'event data contradicts digests'."""
    raw = T.redigest(T.protected_log(), T.GEN_KERNEL, T.X64_SHIM, etype=tcg.EV_EFI_ACTION)
    c, v = T.appraise(raw)
    assert v["state"] == "not_met" and c["K-1"].status == FAIL
    T.names_the_revocation(c["K-1"].detail, T.X64_SHIM, "X64", "2018-04-01")


def test_rx_empty_list_has_its_own_remediation(monkeypatch):
    T.with_table(monkeypatch, empty=True)
    c, _ = T.appraise(T.protected_log())
    assert "gen-dbx-list.py" in c["K-1"].remediation, c["K-1"].remediation


def _gen():
    spec = importlib.util.spec_from_file_location("gen_dbx_list_rx", ROOT / "tools/gen-dbx-list.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


@pytest.mark.parametrize("content", [None, b"{not json", b'{"format": "x"}', b'{"entries": 5}'],
                         ids=["missing", "not-json", "no-entries", "entries-not-a-list"])
def test_rx_generator_stops_on_an_unreadable_allowlist(tmp_path, content):
    """evidence/dbx-verifier/README.md: 'An allowlist it cannot read also stops it.' Not tested by the author."""
    p = tmp_path / "grub-allowlist.json"
    if content is not None:
        p.write_bytes(content)
    # c033cc0: 'entries-not-a-list' stops with a TypeError traceback, not the tool's message (low; it still stops)
    with pytest.raises((SystemExit, TypeError, KeyError)) as stop:
        _gen().allowlisted((ROOT / "data/reference/shim-allowlist.json", p))
    if stop.type is SystemExit:
        assert "grub-allowlist.json" in str(stop.value), stop.value


def test_rx_lab_logs_have_no_hit_including_base64_embedded_logs():
    """Re-run of the '91 lab logs' claim, widened to the event logs embedded as base64 in evidence JSON."""
    import base64
    import hashlib
    import re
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
