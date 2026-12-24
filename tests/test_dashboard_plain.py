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
from test_measured_state import boot, changed
from test_own_report import OLD, RECORDS, judge
from test_pin_initrd_scripts import HEALTHY_POSTURE_V1
from test_posture import HEALTHY_POSTURE

FIX = Path(__file__).parent / "fixtures"
NOW = 1796300000.0
TITLE = {"K-11": "Deployment pinned in PCR 11 (shown, not counted)", "K-12": "Kernel modules are a release's own (shown, not counted)",
         "K-13": "Security state measured by the initrd (shown, not counted)", "K-14": "Local settings unchanged at the start (shown, not counted)", "K-15": "Kernel has the published security fixes (shown, not counted)", "SB-5": "Boot loader has the published security fixes (shown, not counted)"}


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


@pytest.mark.parametrize("cid, status", [("K-11", "fail"), ("K-11", "unknown"), ("K-13", "unknown"), ("K-14", "unknown")])
def test_a_check_that_no_pc_can_pass_yet_does_not_look_failed(cid, status):
    m = model(check(cid, status, {"only_unproven": True, "only_unsealed": False}))
    r = row(m, cid)
    assert (r.shown, r.shown_label) == ("n/a", plain.NOT_PROVEN) and "don't need to do anything" in r.plain and "doesn't change this PC's result" in r.plain
    assert "says nothing about your PC, good or bad" in r.plain
    assert (r.status, r.detail, r.remediation) == (status, f"technical text of {cid}", f"advice of {cid}")      # the measured result stays in the row
    assert cid in {p.id for p in m.problems} and group(m, cid).status == "pass"


def test_files_without_their_seal_are_a_note():
    m = model(check("K-11", "fail", {"only_unproven": False, "only_unsealed": True}))
    r = row(m, "K-11")
    assert (r.shown, r.shown_label) == ("warn", "NOTE") and "didn't use the seal" in r.plain and "-u tgos-pin-config -u tgos-verity-migrate" in r.plain and group(m, "K-11").status == "warn"


@pytest.mark.parametrize("evidence", [{}, {"only_unproven": False}, {"only_unproven": "true"}, {"only_unproven": 1}, {"only_unsealed": "yes"}, None, [], "x"])
@pytest.mark.parametrize("cid", ["K-11", "K-13", "K-14"])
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
    assert looks(pins=True) == ("n/a", "pass") and looks(pins=True, reference=T.LISTED) == ("pass", "pass")        # with the mark: a version cannot list itself (D-380)
    assert looks(pins=True, mode="remote")[0] == "fail"
    for coming, shown in ((True, "n/a"), (False, "warn"), (1, "warn")):
        assert looks(pins=False, words=UNSEALED, seal_coming=coming)[0] == shown
    assert looks(pins=False, words=UNSEALED, seal_coming=True, mode="remote")[0] == "warn" and looks(pins=False, words=["enter-initrd"], seal_coming=True)[0] == "fail"
    assert looks(pins=False, words=UNSEALED) == ("warn", "n/a") and looks(pins=True, words=UNSEALED) == ("warn", "pass")


@pytest.mark.parametrize("nothing_proven", [{"log_bound": False}, {"boot_seal": "mismatch"}])
def test_a_record_that_proves_nothing_leaves_no_calm_line(nothing_proven):
    """Whatever keeps K-11 and K-13 open there, it isn't only TGOS's missing lab run, the version's own list or a seal that comes with the next restart."""
    for kw, calm, taken_back in (({"pins": False}, "n/a", "unknown"), ({"pins": True}, "n/a", "unknown"), ({"pins": False, "words": UNSEALED, "seal_coming": True}, "n/a", "warn")):
        assert looks(**kw)[0] == calm and looks(**kw, **nothing_proven) == (taken_back, "unknown"), kw
    text = row(model(check("K-11", "unknown")), "K-11").plain
    assert "can't trust the record of this start" in text and "look at the failed checks first" in text and plain.NOTHING_TO_DO not in text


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


def test_files_that_get_their_seal_by_themselves_are_a_calm_line():
    """The first start after an installation (D-383). Only the engine's word True makes it calm, and only when nothing else is open."""
    r = row(model(check("K-11", "fail", {"only_unsealed": True, "seal_coming": True})), "K-11")
    assert (r.shown, r.shown_label, r.status) == ("n/a", plain.WITH_RESTART, "fail") and "your next restart uses the seal" in r.plain
    for odd in (False, None, 1, "true"):
        assert row(model(check("K-11", "fail", {"only_unsealed": True, "seal_coming": odd})), "K-11").shown == "warn", odd
    assert row(model(check("K-11", "fail", {"only_unsealed": False, "seal_coming": True})), "K-11").shown == "fail"


def test_a_version_that_cannot_list_itself_is_no_question_mark():
    r = row(model(check("K-11", "unknown", {"only_unproven": False, "only_unlisted": True})), "K-11")
    assert (r.shown, r.shown_label) == ("n/a", plain.NOT_JUDGED) and "can't be the judge of its own files" in r.plain and plain.NOTHING_TO_DO in r.plain
    for also in ({}, {"only_unlisted": True}):
        r = row(model(check("K-11", "unknown", {"list_unreadable": True, **also})), "K-11")
        assert r.shown == "unknown" and r.plain == f"{plain.LIST_DAMAGED} {plain.NO_EFFECT}. {plain.LIST_TO_DO}"
    [theirs] = check_rows([check("K-11", "unknown", {"list_unreadable": True})], "verifier")              # the list of the service: no update of this PC repairs it
    assert theirs.plain == f"{plain.SERVICE_LIST_DAMAGED} {plain.NO_EFFECT}. {plain.SERVICE_LIST_TO_DO}" and "nothing to do on this PC" in theirs.plain
    for odd in ({}, {"only_unlisted": 1}, {"only_unlisted": "true"}, {"only_unlisted": False}):
        assert row(model(check("K-11", "unknown", odd)), "K-11").shown == "unknown", odd
    assert row(model(check("K-11", "fail", {"only_unlisted": True})), "K-11").shown == "fail"


LACKS = [{"fixed_in": "7.3.10", "published": "2026-12-19", "flaws": 548}]


@pytest.mark.parametrize("status, evidence, shown, words", [
    ("warn", {"overdue": False, "fix_count": 1, "lacks_fixes": LACKS}, "n/a", "came out on December 19, 2026. You'll get them with a TGOS update."),
    ("warn", {"overdue": True, "fix_count": 1, "lacks_fixes": LACKS}, "warn", "that matters: a harmful program could use one"),
    ("warn", {"overdue": None, "fix_count": 1, "lacks_fixes": LACKS}, "warn", "The first of these fixes came out on December 19, 2026."),
    ("warn", {"fix_count": 1, "lacks_fixes": LACKS}, "warn", "that matters"),                             # a result by an older verifier
    ("warn", {"overdue": 0, "fix_count": 1, "lacks_fixes": LACKS}, "warn", "that matters"),
    ("warn", {"overdue": False, "fix_count": 1, "lacks_fixes": "x"}, "n/a", "came out. You'll get"), ("warn", {"overdue": False, "lacks_fixes": [None]}, "n/a", "came out. You'll get"),
    ("unknown", {"overdue": False, "fix_count": 0, "list_read": "2026-12-23"}, "n/a", "when TGOS last looked on December 23, 2026."),
    ("unknown", {"overdue": True, "fix_count": 0, "list_read": "2026-12-23"}, "unknown", "can't say whether"),
    ("unknown", {"overdue": False, "fix_count": 1, "lacks_fixes": LACKS}, "unknown", "can't say whether"),     # a warning that the engine took back
    ("unknown", {"overdue": None, "fix_count": 0}, "unknown", "can't say whether"), ("unknown", {}, "unknown", "can't say whether")])
def test_a_repair_of_the_kernel_is_a_calm_line_until_it_is_late(status, evidence, shown, words):
    """D-381. Only the look and the words change with the day: the status and the engine's text stay in the row, and the row stays in the list."""
    m = model(check("K-15", status, evidence))
    r = row(m, "K-15")
    assert r.shown == shown and words in r.plain and plain.NO_EFFECT in r.plain and "{" not in r.plain, r.plain
    assert (r.status, r.detail) == (status, "technical text of K-15") and "K-15" in {p.id for p in m.problems}
    assert r.shown_label == ({"warn": plain.WITH_UPDATE, "unknown": plain.NONE_KNOWN}[status] if shown == "n/a" else {"warn": "NOTE", "unknown": "UNKNOWN"}[status])


def test_the_boot_loaders_gap_stays_visible_as_a_note():
    m = model(check("SB-5", "warn"))
    r = row(m, "SB-5")
    assert (r.shown, r.shown_label) == ("warn", "NOTE") and "real gap" in r.plain and "install TGOS updates" in r.plain
    assert group(m, "SB-5").status == "warn" and "SB-5" in {p.id for p in m.problems}


def loader(**evidence) -> str:
    """SB-5's words, with what the policy engine puts beside them."""
    return row(model(check("SB-5", "warn", evidence)), "SB-5").plain


def test_the_day_on_which_the_old_boot_loader_is_refused_is_told_before_it_comes():
    """From that day on K-1 fails (D-332). Before, "it doesn't change this PC's result, install updates when they come out" was all that a player read."""
    day = {"from": "2027-01-22", "release": "0.1.10", "stable_since": "2026-12-23"}
    before, since, never = loader(refusal=day, refused_now=False), loader(refusal=day, refused_now=True), loader()
    assert "From January 22, 2027 on, a PC that starts with it won't meet the security requirements (K-1)." in before
    assert "Since January 22, 2027, a PC that starts with it doesn't meet the security requirements (K-1)." in since
    for text in (before, since):                                            # the version that knows the day brings the newer boot loader itself: the restarts come first
        assert text.endswith("What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the details say what to check next.")
        assert plain.NO_EFFECT not in text and "when they come out" not in text
    assert plain.NO_EFFECT in never and "install TGOS updates when they come out" in never and "2027" not in never
    for odd in ("soon", {}, {"from": None}, {"from": "2027-02-30"}, {"from": 20270122}, ["2027-01-22"]):
        assert loader(refusal=odd, refused_now=True) == never, odd


@pytest.mark.parametrize("cid", sorted(plain.TITLES))
@pytest.mark.parametrize("status", ["pass", "fail", "warn", "unknown", "n/a"])
def test_every_status_has_an_honest_look(cid, status):
    r = row(model(check(cid, status)), cid)
    if r.plain:
        assert r.shown == status and r.plain_title.endswith(f"({cid})")
        assert ("doesn't change this PC's result" in r.plain) == (status in ("fail", "warn", "unknown"))
    else:                                                              # no words for a status that the policy never gives: the technical row
        assert (cid, status) in {("K-11", "warn"), ("K-13", "warn"), ("K-14", "fail"), ("K-15", "fail"), ("SB-5", "fail")} and r.shown == status


def test_with_a_remote_check_a_missing_record_of_the_start_is_not_called_harmless():
    """A remote check goes by the record of the start (D-331). The words said that a missing one changes nothing and that there is nothing to do."""
    checked = AttestationConfig(present=True, verifier_url="https://v.example", verifier_public_key="A" * 43 + "=")
    for status in ("unknown", "fail"):                                 # "fail" too: a start whose lock was missing makes no record either
        text = row(model(check("K-13", status), conf=checked), "K-13").plain
        assert plain.NO_EFFECT not in text and plain.NOTHING_TO_DO not in text
        assert "a remote check by this TGOS version looks for two protections in this record (K-5 and IO-1)" in text and "says \"not met\" when it doesn't find them" in text
        assert "restart the PC in Protected Gaming Mode" in text and "top of this page" not in text           # the row stands on pages with other results at their top
        without = row(model(check("K-13", status)), "K-13").plain                                                  # without a remote check none is named
        assert "remote" not in without and plain.NO_EFFECT in without and plain.NOTHING_TO_DO in without
    grey = row(model(check("K-13", "unknown", {"only_unproven": True}), conf=checked), "K-13")
    assert grey.shown == "n/a" and plain.NO_EFFECT in grey.plain                                                  # grey says nothing about this PC
    for cid in ("K-11", "K-12", "SB-5"):                                                                           # and no other check is about this record
        assert "remote" not in row(model(check(cid, "unknown"), conf=checked), cid).plain


BEFORE_THE_LOCK = ["enter-initrd", "tgos-deployment:unpinned:rawio-holder", "leave-initrd", "sysinit", "ready"]


@pytest.mark.parametrize("words, kw, missed", [
    (boot(None), {}, True), (boot(), {"log": None}, True), (boot("tgos-posture:unreadable"), {}, True),
    (boot(HEALTHY_POSTURE_V1.replace("lockdown=integrity", "lockdown=none")), {}, True),                  # a word of version 1 decides nothing (D-219)
    (BEFORE_THE_LOCK, {}, True),                                                             # a FAIL, and the initrd wrote no state at all
    (boot(changed(iommus="?")), {}, True), (boot(changed(lsm="?")), {}, True), (boot(changed(groups="DMA:3,unmanaged:20")), {}, True),
    (boot(changed(kexec_load_disabled="?")), {}, False), (boot(changed(lockdown="?")), {}, False),         # the record leaves open what the measured line shows
    (boot(changed(no_group="0200:1")), {}, False)],
    ids=["no word", "no log", "unreadable", "version 1", "no lock", "IOMMUs unread", "modules unread", "unknown groups", "kexec unread", "lockdown unread", "a device without a group"])
def test_the_words_about_the_record_are_those_of_the_judge(words, kw, missed):
    """The policy engine itself, once on the PC and once as a verifier: K-13's words name the remote check exactly when that one misses the record."""
    def rows(mode, entry=RECORDS):
        c, v = judge(words, entry, mode, **kw)
        return check_rows([x.to_dict() for x in c.values()], "local" if mode == "local" else "verifier"), v
    own, _ = rows("local")
    remote, verdict = rows("remote")
    assert bool(verdict["unverified"]) is missed and set(verdict["unverified"]) <= {"K-5", "IO-1"} and verdict["failing"] == []
    for made in (own, remote):
        k13 = next(r for r in made if r.id == "K-13")
        assert k13.shown in ("fail", "unknown") and plain.NO_EFFECT in k13.plain
        plain.with_a_remote_check(made)
        assert (plain.REMOTE_NEEDS_IT in k13.plain, plain.NO_EFFECT in k13.plain) == (missed, not missed)
    old, verdict = rows("remote", OLD)                                    # 0.1.6 to 0.1.8, before the day: a verifier still believes the PC's report
    plain.with_a_remote_check(old)
    assert verdict["unverified"] == [] and not any(plain.REMOTE_NEEDS_IT in r.plain for r in old)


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
