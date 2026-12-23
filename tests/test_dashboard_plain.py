"""The plain words of the dashboard for checks that do not count and for a PC without a verifier (tgos.dashboard.plain, D-258)."""
from __future__ import annotations

import copy
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from tgos.dashboard import plain
from tgos.dashboard.model import AttestationConfig, Inputs, build_model, check_rows
import test_deployment_pin as T
from test_posture import HEALTHY_POSTURE

FIX = Path(__file__).parent / "fixtures"
NOW = 1796300000.0
TITLE = {"K-11": "Deployment pinned in PCR 11 (shown, not counted)", "K-12": "Kernel modules are a release's own (shown, not counted)",
         "K-13": "Security state measured by the initrd (shown, not counted)", "SB-5": "Boot loader has the published security fixes (shown, not counted)"}


def check(cid, status, evidence=None):
    return {"id": cid, "title": TITLE.get(cid, cid), "status": status, "basis": "measured", "detail": f"technical text of {cid}",
            "remediation": f"advice of {cid}", "requirement": "", "evidence": evidence or {}}


def model(*checks, conf=None, attestation=None, **kw):
    st = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())
    own = {c["id"] for c in checks}
    st["checks"] = [c for c in st["checks"] if c["id"] not in own] + [*checks]
    before = copy.deepcopy(st)
    m = build_model(Inputs(status=st, status_source="helper", now=NOW, config=conf or AttestationConfig(), attestation=attestation, **kw))
    assert st == before                                                # what was measured is only read
    return m


def row(m, cid):
    return next(r for g in m.groups for r in g.rows if r.id == cid)


def group(m, cid):
    return next(g for g in m.groups if any(r.id == cid for r in g.rows))


@pytest.mark.parametrize("cid, status", [("K-11", "fail"), ("K-11", "unknown"), ("K-13", "unknown")])
def test_a_check_that_no_pc_can_pass_yet_does_not_look_failed(cid, status):
    m = model(check(cid, status, {"only_unproven": True, "only_unsealed": False}))
    r = row(m, cid)
    assert (r.shown, r.shown_label) == ("n/a", plain.NOT_PROVEN) and "do not need to do anything" in r.plain and "does not change this PC's result" in r.plain
    assert "says nothing about your PC, good or bad" in r.plain
    assert (r.status, r.detail, r.remediation) == (status, f"technical text of {cid}", f"advice of {cid}")      # the measured result stays in the row
    assert cid in {p.id for p in m.problems} and group(m, cid).status == "pass"


def test_files_without_their_seal_are_a_note():
    m = model(check("K-11", "fail", {"only_unproven": False, "only_unsealed": True}))
    r = row(m, "K-11")
    assert (r.shown, r.shown_label) == ("warn", "NOTE") and "not sealed yet" in r.plain and group(m, "K-11").status == "warn"


@pytest.mark.parametrize("evidence", [{}, {"only_unproven": False}, {"only_unproven": "true"}, {"only_unproven": 1}, {"only_unsealed": "yes"}, None, [], "x"])
@pytest.mark.parametrize("cid", ["K-11", "K-13"])
def test_a_failure_goes_on_looking_like_one_without_clear_evidence(cid, evidence):
    c = {**check(cid, "fail"), "evidence": evidence}
    m = model(c)
    r = row(m, cid)
    assert (r.shown, r.shown_label) == ("fail", "FAIL") and group(m, cid).status == "fail"


BOTH = ["enter-initrd", T.PIN, "leave-initrd", "sysinit", "ready"]
WITH = [BOTH[0], HEALTHY_POSTURE, *BOTH[1:]]
UNSEALED = [WITH[0], WITH[1], T.PIN.replace("composefs-verity", "composefs"), *WITH[3:]]


def looks(**kw):
    c, _ = T.appraise(**{"words": WITH, "mode": "local", "reference": T.listing(), **kw})
    rows = {r.id: r for r in check_rows([x.to_dict() if hasattr(x, "to_dict") else asdict(x) for x in c.values()], "local")}
    assert (rows["K-11"].status, rows["K-13"].status) == (c["K-11"].status, c["K-13"].status)
    return rows["K-11"].shown, rows["K-13"].shown


def test_the_real_checks_are_grey_only_while_the_lab_run_is_missing():
    """The policy engine itself on a simulated start of a version whose initrd carries no mark, and of the next one that carries it."""
    assert looks(pins=False) == ("n/a", "n/a")                                             # this version's own list cannot name it either
    assert looks(pins=False, reference=T.LISTED) == ("n/a", "n/a") == looks(pins=False, mode="remote")
    withdrawn = T.listing(T.dp.Deployment("tgos", T.CFS, ("0.2.0",), "a flaw"))
    assert looks(pins=False, reference=withdrawn) == ("fail", "n/a")
    assert looks(pins=True) == ("unknown", "pass")                                         # with the mark the grey text goes away
    assert looks(pins=False, words=UNSEALED) == ("warn", "n/a") and looks(pins=True, words=UNSEALED) == ("warn", "pass")


@pytest.mark.parametrize("kw", [
    {"argv": T.ARGV + ["SYSTEMD_FORCE_MEASURE=0"]},                                          # K-6 fails
    {"argv": T.cs.STOCK_ARGV + T.UNMARKED + ['x="y tgos.mode=protected"']},                  # systemd's own reading lacks the word
    {"pcr11": None}, {"log": None}, {"log": T.sl.Pcr11Log(error="missing")},                 # PCR 11 or its log
    {"words": [WITH[0], WITH[1], "tgos-deployment:unpinned:rawio", *WITH[3:]]},
    {"words": [WITH[0], WITH[1], "tgos-deployment:other", *WITH[3:]]},
    {"words": WITH + [T.PIN]}, {"words": ["tgos-emergency"]}, {"words": []},
])
@pytest.mark.parametrize("words", [None, UNSEALED])
def test_another_problem_beside_the_missing_mark_keeps_the_failure(kw, words):
    if words is not None and "words" in kw:
        return
    k11, k13 = looks(pins=False, **({"words": words} if words else {}), **kw)
    assert k11 == "fail" and (k13 == "unknown" or "unpinned" in str(kw)), (k11, k13)


def test_the_boot_loaders_gap_stays_visible_as_a_note():
    m = model(check("SB-5", "warn"))
    r = row(m, "SB-5")
    assert (r.shown, r.shown_label) == ("warn", "NOTE") and "real gap" in r.plain and "install TGOS's updates" in r.plain
    assert group(m, "SB-5").status == "warn" and "SB-5" in {p.id for p in m.problems}


@pytest.mark.parametrize("cid", sorted(plain.TITLES))
@pytest.mark.parametrize("status", ["pass", "fail", "warn", "unknown", "n/a"])
def test_every_status_has_an_honest_look(cid, status):
    r = row(model(check(cid, status)), cid)
    if r.plain:
        assert r.shown == status and r.plain_title.endswith(f"({cid})")
        assert ("does not change this PC's result" in r.plain) == (status in ("fail", "warn", "unknown"))
    else:                                                              # no words for a status that the policy never gives: the technical row
        assert (cid, status) in {("K-11", "warn"), ("K-13", "warn"), ("SB-5", "fail")} and r.shown == status


def test_with_a_remote_check_a_missing_record_of_the_start_is_not_called_harmless():
    """A remote check goes by the record of the start (D-331). The words said that a missing one changes nothing and that there is nothing to do."""
    checked = AttestationConfig(present=True, verifier_url="https://v.example", verifier_public_key="A" * 43 + "=")
    text = row(model(check("K-13", "unknown"), conf=checked), "K-13").plain
    assert plain.NO_EFFECT not in text and plain.NOTHING_TO_DO not in text
    assert "The remote check of this PC needs the record" in text and 'says "not met" without it' in text and "restart the PC" in text
    assert plain.NO_EFFECT in row(model(check("K-13", "fail"), conf=checked), "K-13").plain                     # the other states keep their words
    without = row(model(check("K-13", "unknown")), "K-13").plain                                                   # and without a remote check none is named
    assert "remote" not in without and plain.NO_EFFECT in without and plain.NOTHING_TO_DO in without


def test_checks_that_count_and_the_verdict_keep_their_look():
    m, plainer = model(), model(check("K-11", "fail"), check("SB-5", "warn"))
    assert asdict(m.verdict) == asdict(plainer.verdict)
    for r in (r for g in plainer.groups for r in g.rows if r.id not in plain.TITLES):
        assert r.plain == "" and (r.shown, r.shown_label) == (r.status, r.status_label), r.id
    counted = plain.explain(row(model(check("K-3", "fail")), "K-3"))
    assert counted is None


def test_no_verifier_is_said_calmly_and_never_looks_like_a_pass():
    signed = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]
    for att in (None, signed):
        m = model(attestation=att)
        a = m.attestation
        assert a.not_set_up and a.headline == plain.NO_VERIFIER and not a.usable and not a.current
        assert a.status == "n/a" and a.signature_status != "pass" and a.state == "" and a.checks == []
        assert (plain.OLD_RESULT in a.explanation) == (att is not None)
        tile = next(t for t in m.summary if t.key == "attestation")
        assert (tile.status, tile.status_label) == ("n/a", "NOT SET UP")


@pytest.mark.parametrize("conf", [AttestationConfig(verifier_url="https://verifier.example"), AttestationConfig(problems=["line 3 is not KEY=VALUE"])])
def test_the_warning_stays_once_a_verifier_is_configured_or_its_file_is_damaged(conf):
    signed = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]
    a = model(attestation=signed, conf=conf).attestation
    assert not a.not_set_up and a.status == "warn" and a.headline.startswith("UNAUTHENTICATED")
    assert not model(conf=conf).attestation.not_set_up


def test_a_damaged_result_is_still_a_failure_without_a_verifier():
    signed = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]
    signed["result"]["issued_at"] = 1
    a = model(attestation=signed).attestation
    assert not a.not_set_up and a.status == "fail" and "INVALID" in a.headline
    a = model(attestation_error="not JSON").attestation
    assert not a.not_set_up and "unreadable" in a.headline
