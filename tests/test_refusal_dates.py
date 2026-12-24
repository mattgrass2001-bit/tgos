"""D-332 (E-642, KI-372): a boot loader with published holes is refused from a set day on, and no PC before it had time to update.

K-1 accepts the GRUB builds 2.12-81 and 2.12-83 although they lack the fixes of 16 published flaws (SB-5 shows it, D-183), because
refusing them at once would fail every PC in use. `refusal` in data/reference/grub-allowlist.json now names the first day on which
K-1 refuses a build; it can be no earlier than 30 days after the release that brings the repair became the stable version
(policy/refusal.py, shared with D-331). 0.1.10 brings GRUB 2.12-84 and became the stable version on 2026-12-23, so the published list
names 2027-01-22. `doc()` is that list without the day; the tests below set days of their own."""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

import pytest
from conftest import TODAY
from test_grub_fixes import CAS, GRUB_81, GRUB_83, GRUB_84, LIST, STOCK_RUNTIME, VECTORS, _refvalues, doc, entry, published, write_list

from tgos.eventlog import tcg
from tgos.policy import measured, refusal
from tgos.policy.checks import FAIL, PASS, UNKNOWN, WARN, EvalContext, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

DAY = datetime.date.fromisoformat
ROOT = Path(__file__).resolve().parents[1]
STABLE, FIRST = DAY("2027-01-04"), DAY("2027-02-03")
RAW = {"from": "2027-02-03", "release": "0.1.10", "stable_since": "2027-01-04"}


def refusing(path, d=None, **by_digest) -> measured.GrubAllowlist:
    d = d or doc()
    for digest in (GRUB_81, GRUB_83):
        entry(digest, d)["refusal"] = RAW
    return measured.GrubAllowlist.load(write_list(path, d))


def checks(vector: str, day: datetime.date, grubs) -> dict:
    wk = WellKnownKeys.load()
    wk.grubs = grubs
    mb = measured.interpret(tcg.parse((VECTORS / vector / "eventlog.bin").read_bytes()))
    return {c.id: c for c in evaluate(mb, STOCK_RUNTIME, wk, EvalContext(mode="local", log_bound=True, today=day))}


# --- the form ---------------------------------------------------------------------------------------------------------
def test_a_refusal_is_read_and_begins_on_its_day():
    r = refusal.parse_refusal(RAW)
    assert (r.first_day, r.release, r.stable_since) == (FIRST, "0.1.10", STABLE) and r.as_dict() == RAW
    assert [r.in_force(FIRST + datetime.timedelta(days=n)) for n in (-1, 0, 1)] == [False, True, True]
    assert refusal.parse_refusal(None) is None and refusal.GRACE_DAYS == 30


@pytest.mark.parametrize("bad, why", [
    ({"from": "2027-02-02"}, "earlier than 30 days"), ({"from": "2027-01-04"}, "earlier than 30 days"), ({"from": "2020-01-01"}, "earlier than 30 days"),
    ({"from": "2027-02-30"}, "no real day"), ({"from": "20270203"}, "not a day"), ({"from": "2027-02-03\n"}, "not a day"), ({"from": 20270203}, "not a day"),
    ({"stable_since": None}, "not a day"), ({"release": "v0.1.10"}, "not a TGOS version"), ({"release": 10}, "not a TGOS version"),
    ({"release": "0.1.10\n"}, "not a TGOS version"), ({"why": "x"}, "exactly"), ({"from": "2027-02-0３"}, "not a day")])
def test_anything_else_is_an_error_and_no_refusal(bad, why):
    with pytest.raises(ValueError, match=why):
        refusal.parse_refusal({**RAW, **bad})


@pytest.mark.parametrize("bad", [[], "2027-02-03", {}, {"from": "2027-02-03"}, True])
def test_a_refusal_is_an_object_with_all_three_fields(bad):
    with pytest.raises(ValueError, match="exactly"):
        refusal.parse_refusal(bad)


def test_the_day_is_utc():
    """The real clock, which tests/conftest.py puts aside for the other tests."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("refusal_e642", refusal.__file__)
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    now = [datetime.datetime.now(datetime.timezone.utc).date() for _ in range(2)]
    assert now[0] <= mod.utc_today() <= datetime.datetime.now(datetime.timezone.utc).date() and EvalContext().day() == TODAY


# --- what K-1 and SB-5 do with it --------------------------------------------------------------------------------------
@pytest.mark.parametrize("vector", ["fc45-generic", "tgos-0.1.8-protected"])
def test_until_the_day_nothing_changes_but_the_warning_that_names_it(tmp_path, vector):
    before = checks(vector, FIRST, measured.GrubAllowlist.load(write_list(tmp_path / "plain.json", doc())))
    c = checks(vector, FIRST - datetime.timedelta(days=1), refusing(tmp_path / "g.json"))
    assert c["K-1"].status == before["K-1"].status == PASS and c["K-1"].detail == before["K-1"].detail
    assert c["K-1"].evidence["grub_refusal"] == RAW and before["K-1"].evidence["grub_refusal"] is None
    assert c["SB-5"].status == WARN and "From 2027-02-03 on K-1 will refuse this build (D-332)" in c["SB-5"].detail
    assert c["SB-5"].remediation.startswith("Update before 2027-02-03") and c["SB-5"].evidence["refusal"] == RAW and c["SB-5"].evidence["refused_now"] is False
    assert "Shown, not counted (D-183)" in before["SB-5"].detail and "D-332" not in before["SB-5"].detail


@pytest.mark.parametrize("vector", ["fc45-generic", "tgos-0.1.8-protected"])
@pytest.mark.parametrize("day", [FIRST, DAY("2031-05-01")])
def test_from_the_day_on_k1_refuses_the_build_and_says_what_to_do(tmp_path, vector, day):
    was = checks(vector, FIRST - datetime.timedelta(days=1), refusing(tmp_path / "g.json"))
    c = checks(vector, day, refusing(tmp_path / "g.json"))
    assert c["K-1"].status == FAIL and "is refused since 2027-02-03: TGOS 0.1.10 brings the repair" in c["K-1"].detail
    assert "bootupctl status" in c["K-1"].remediation and "2.12-84.fc45" in c["K-1"].remediation
    assert "Since 2027-02-03 K-1 refuses this build" in c["SB-5"].detail and c["SB-5"].evidence["refused_now"] is True
    assert "Nothing is needed" not in c["SB-5"].remediation
    v, w = eac_v2_verdict(list(c.values())), eac_v2_verdict(list(was.values()))
    assert v["state"] == "not_met" and v["failing"] == sorted({*w["failing"], "K-1"}, key=v["counted_checks"].index)
    assert {k: x.status for k, x in c.items() if k != "K-1"} == {k: x.status for k, x in was.items() if k != "K-1"}


def test_another_reason_of_k1_keeps_its_own_remedy(tmp_path):
    """A start that K-1 refuses anyway: the old GRUB is named too, and the first thing to do stays the first."""
    wk = WellKnownKeys.load()
    wk.grubs = refusing(tmp_path / "g.json")
    mb = measured.interpret(tcg.parse((VECTORS / "fc45-generic" / "eventlog.bin").read_bytes()))
    mb.secure_boot = False
    c = {c.id: c for c in evaluate(mb, STOCK_RUNTIME, wk, EvalContext(mode="local", log_bound=True, today=FIRST))}["K-1"]
    assert c.status == FAIL and c.detail.startswith("Secure Boot off; ") and "is refused since" in c.detail
    assert "Secure Boot enabled and enforced" in c.remediation


# --- the lists -------------------------------------------------------------------------------------------------------
def test_the_published_list_refuses_the_old_builds_30_days_after_0_1_10():
    """The day on which `stable` moved is in evidence/M4/0.1.10/github-publish.txt (E-497). Nobody makes the day earlier afterwards."""
    days = {e["version"]: e.get("refusal") for e in published()["entries"]}
    day = {"from": "2027-01-22", "release": "0.1.10", "stable_since": "2026-12-23"}
    assert days == {"2.12-81.fc45": day, "2.12-83.fc45": day, "2.12-84.fc45": None}
    assert "2026-12-23T23:10:17.151Z  ghcr.io/mattgrass2001-bit/tgos:stable is now 0.1.10" in (ROOT / "evidence/M4/0.1.10/github-publish.txt").read_text()


@pytest.mark.parametrize("vector", ["fc45-generic", "tgos-0.1.8-protected"])
@pytest.mark.parametrize("day, status", [("2027-01-21", PASS), ("2027-01-22", FAIL)])
def test_with_the_published_list_k1_turns_on_that_day(vector, day, status):
    assert checks(vector, DAY(day), measured.GrubAllowlist.load(LIST))["K-1"].status == status


@pytest.mark.parametrize("change", [{"from": "2027-02-02"}, {"release": ""}])
def test_the_judges_own_list_with_a_bad_day_is_refused_whole(tmp_path, change):
    d = doc()
    entry(GRUB_81, d)["refusal"] = {**RAW, **change}
    with pytest.raises(ValueError, match="refusal"):
        measured.GrubAllowlist.load(write_list(tmp_path / "g.json", d))
    assert any("loader rejects" in p for p in _refvalues().verify_grub_allowlist(tmp_path / "g.json"))


def test_a_build_that_lacks_nothing_cannot_be_refused(tmp_path):
    d = doc()
    entry(GRUB_84, d)["refusal"] = RAW
    with pytest.raises(ValueError, match="needs the lacks_fixes"):
        measured.GrubAllowlist.load(write_list(tmp_path / "g.json", d))


def test_the_earliest_day_of_any_installed_list_counts(tmp_path):
    """Locally each installed version brings its list: an older one that sets no day cannot undo a newer one's."""
    later = doc()
    entry(GRUB_81, later)["refusal"] = {**RAW, "from": "2027-03-01"}
    early = doc()
    entry(GRUB_81, early)["refusal"] = RAW
    a, b = write_list(tmp_path / "later.json", later), write_list(tmp_path / "early.json", early)
    plain = write_list(tmp_path / "plain.json", doc())
    for primary, extras in ((plain, [a, b]), (a, [b, plain]), (b, [a, plain])):
        u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(primary), extras, CAS)
        assert u.match(GRUB_81).refusal.first_day == FIRST and u.match(GRUB_83).refusal is None and u.skipped == []


def test_an_extra_list_with_a_day_that_cannot_be_read_keeps_its_builds_and_says_so(tmp_path):
    d = doc()
    entry(GRUB_81, d)["refusal"] = {**RAW, "from": "soon"}
    x = write_list(tmp_path / "x.json", d)
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(write_list(tmp_path / "plain.json", doc())), [x], CAS)
    assert u.skipped == [] and u.match(GRUB_81).refusal is None and u.match(GRUB_81).fixes_unread == (str(x),)


def text_with(change: str) -> str:
    """The list with the build 2.12-81 refused from a day on, and one mistake that would lose the day."""
    d = doc()
    e = entry(GRUB_81, d)
    if change == "outside the entries":
        d["refusals"] = {GRUB_81: RAW}
    elif change == "twice":
        e["refusal"] = RAW
        return json.dumps(d).replace(json.dumps(RAW), json.dumps(RAW) + ', "refusal": null', 1)
    elif change == "one level too deep":
        e["fixes"] = {"refusal": RAW}
    else:
        e[change] = RAW
    return json.dumps(d)


LOST = ["Refusal", "refusals", "refused", "refusal_from", "refusla", "one level too deep", "outside the entries", "twice"]


@pytest.mark.parametrize("change", LOST)
def test_a_refusal_that_nobody_would_read_costs_the_judges_own_list(tmp_path, change):
    """D-466: as a day that cannot be read. Read past, the build would stay accepted for good, and nobody would know."""
    p = tmp_path / "grub-allowlist.json"
    p.write_text(text_with(change))
    with pytest.raises(ValueError, match="refus"):
        measured.GrubAllowlist.load(p)


@pytest.mark.parametrize("change", LOST)
def test_a_refusal_that_nobody_would_read_is_named_in_an_extra_list(tmp_path, change):
    """The list of another installed version costs the PC nothing: its builds stay, and the mistake is named. A day that can be read counts."""
    x, plain = tmp_path / "x.json", write_list(tmp_path / "plain.json", doc())
    x.write_text(text_with(change))
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(plain), [x], CAS)
    assert u.match(GRUB_81) is not None and (u.match(GRUB_81).refusal is not None) == (change == "twice")
    assert u.match(GRUB_81).fixes_unread == (str(x),) and u.skipped == []


def twice(text: str, key: str, other: object, nth: int = 0) -> str:
    """The key `key` once more, before the place where it stands: a reader that takes the last value sees no change."""
    at = [i for i in range(len(text)) if text.startswith(f'"{key}": ', i)][nth]
    return text[:at] + f'"{key}": {json.dumps(other)}, ' + text[at:]


def _doc_of(change) -> str:
    d = doc()
    entry(GRUB_81, d)["refusal"] = RAW
    change(d)
    return json.dumps(d)


# what stands beside the refusal of 2.12-81 in the list of another installed version, and whether that list still names builds
BESIDE = {
    "a key twice outside the entries": (lambda: twice(_doc_of(lambda d: d.update(updated="x")), "updated", "y"), True),
    "a key twice in another entry": (lambda: twice(_doc_of(lambda d: d["entries"].reverse()), "version", "2.12-84.fc45"), True),
    "a key twice in the entry": (lambda: _doc_of(lambda d: None).replace('"version": "2.12-81.fc45"', '"version": "x", "version": "2.12-81.fc45"'), True),
    "the list twice, the second empty": (lambda: _doc_of(lambda d: None)[:-1] + ', "entries": []}', True),
    "the fixes twice, the second empty": (lambda: _doc_of(lambda d: None).replace('"refusal": ', '"lacks_fixes": [], "refusal": ', 1), True),
    "a later day after it": (lambda: _doc_of(lambda d: None).replace(json.dumps(RAW), json.dumps(RAW) + ', "refusal": ' + json.dumps({**RAW, "from": "2031-01-01"})), True),
    "a later day before it": (lambda: _doc_of(lambda d: None).replace(json.dumps(RAW), json.dumps({**RAW, "from": "2031-01-01"}) + ', "refusal": ' + json.dumps(RAW)), True),
    "a note outside the entries": (lambda: _doc_of(lambda d: d.update(refusals_note="see D-332")), True),
    "a note in the entry": (lambda: _doc_of(lambda d: entry(GRUB_81, d).update(refusal_note="see D-332")), True),
    "a fix that cannot be read": (lambda: _doc_of(lambda d: entry(GRUB_81, d)["lacks_fixes"].append({"advisory": 7})), True),
    "no fix that can be read": (lambda: _doc_of(lambda d: entry(GRUB_81, d).update(lacks_fixes="all")), True),
    "another digest before its own": (lambda: _doc_of(lambda d: None).replace(f'"authenticode_sha256": "{GRUB_81}"', f'"authenticode_sha256": "{"ab" * 32}", "authenticode_sha256": "{GRUB_81}"'), True),
    "a withdrawal outside the entries": (lambda: _doc_of(lambda d: d.update(withdrawn=[GRUB_84])), False),
    "a withdrawal that this list does not know in another entry": (lambda: _doc_of(lambda d: entry(GRUB_83, d).update(withdrawn={"from": "2027-02-03"})), True),
    "an entry that is none": (lambda: _doc_of(lambda d: d["entries"].append(None)), False),
    "an entry signed by somebody else": (lambda: _doc_of(lambda d: entry(GRUB_84, d).update(signed_under=["my-own-ca"])), False),
    "an entry without a signature": (lambda: _doc_of(lambda d: entry(GRUB_84, d).pop("signed_under")), False),
    "an entry without a digest": (lambda: _doc_of(lambda d: entry(GRUB_84, d).update(authenticode_sha256="?")), False),
    "the entry itself without a signature": (lambda: _doc_of(lambda d: entry(GRUB_81, d).pop("signed_under")), False),
    "another digest after its own": (lambda: _doc_of(lambda d: None).replace(f'"authenticode_sha256": "{GRUB_81}"', f'"authenticode_sha256": "{GRUB_81}", "authenticode_sha256": "{"ab" * 32}"'), True),
}


@pytest.mark.parametrize("beside", BESIDE)
def test_a_mistake_beside_a_refusal_does_not_undo_it(tmp_path, beside):
    """D-466, found by a second review: the list was put aside as a whole, and the build that it refuses passed K-1 again. Nothing that such a list names
    is accepted more easily for the mistake: with an entry that fails the checks it names no build."""
    text, names = BESIDE[beside]
    own = dict(doc(), entries=[entry(GRUB_81), entry(GRUB_83)])
    x, primary = tmp_path / "x.json", measured.GrubAllowlist.load(write_list(tmp_path / "own.json", own))
    x.write_text(_doc_of(lambda d: None))
    control = measured.GrubAllowlist.union(primary, [x], CAS)
    x.write_text(text())
    u = measured.GrubAllowlist.union(primary, [x], CAS)
    assert text() != _doc_of(lambda d: None) and u.match(GRUB_81).refusal == control.match(GRUB_81).refusal == refusal.parse_refusal(RAW), u.skipped
    assert u.match(GRUB_81).lacks_fixes == control.match(GRUB_81).lacks_fixes != ()
    assert (u.match(GRUB_84) is not None) == names and control.match(GRUB_84) is not None and bool(u.skipped) == (not names)
    assert u.match("ab" * 32) is None or beside == "another digest after its own"
    said = [u.match(d).fixes_unread for d in (GRUB_81, GRUB_83, GRUB_84) if u.match(d)]
    assert (str(x),) in said and set(said) <= {(), (str(x),)} and control.match(GRUB_81).fixes_unread == () == tuple(control.skipped)
    for day, status in ((FIRST - datetime.timedelta(days=1), PASS), (FIRST, FAIL)):
        assert checks("fc45-generic", day, u)["K-1"].status == checks("fc45-generic", day, control)["K-1"].status == status
    for e in own["entries"]:                                                    # an older version's list, which knows no missing fix: what the other one names counts
        e.pop("lacks_fixes", None)
    older = measured.GrubAllowlist.union(measured.GrubAllowlist.load(write_list(tmp_path / "own.json", own)), [x], CAS).match(GRUB_81)
    assert older.refusal == refusal.parse_refusal(RAW) and len(older.lacks_fixes) == (0 if beside == "no fix that can be read" else len(control.match(GRUB_81).lacks_fixes))


def test_a_refusal_whose_fixes_no_list_names_still_has_an_advice(tmp_path):
    """The build of an older version's list that knew no missing fixes, and a newer one whose fixes this version cannot read."""
    d = doc()
    for e in d["entries"]:
        e.pop("lacks_fixes", None)
    x = tmp_path / "x.json"
    x.write_text(BESIDE["no fix that can be read"][0]())
    c = checks("fc45-generic", FIRST, measured.GrubAllowlist.union(measured.GrubAllowlist.load(write_list(tmp_path / "own.json", d)), [x], CAS))
    assert c["K-1"].status == FAIL and "a GRUB with these fixes, install it" in c["K-1"].remediation and "()" not in c["K-1"].remediation
    assert c["SB-5"].status == UNKNOWN and "has a part that this version cannot read" in c["SB-5"].detail


@pytest.mark.parametrize("text", ["", "{", "[]", '{"format": "tgos-grub-allowlist/2", "entries": []}', "[" * 100000, '{"format": "tgos-grub-allowlist/1", "entries": {}}'])
def test_a_list_of_another_version_that_cannot_be_read_at_all_is_named_beside_a_listed_build(tmp_path, text):
    x = tmp_path / "x.json"
    x.write_text(text)
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(LIST), [x], CAS)
    assert len(u.skipped) == 1 and str(x) in u.skipped[0] and len(u) == len(measured.GrubAllowlist.load(LIST))
    c = checks("fc45-generic", FIRST - datetime.timedelta(days=30), u)
    assert c["K-1"].status == PASS and c["SB-5"].evidence["lacks_fixes_unread_in"] == [str(x)] and "cannot read" in c["SB-5"].detail


WITHDRAWN = {"in the entry": lambda d: d["entries"][0].update(withdrawn=True), "with a day": lambda d: d["entries"][0].update(Withdrawal={"from": "2027-02-03"}),
             "outside": lambda d: d.update(withdrawn=[d["entries"][0]["authenticode_sha256"]]), "deeper": lambda d: d["entries"][0]["files"][0].update(withdrawn_since="x")}


@pytest.mark.parametrize("change", WITHDRAWN)
@pytest.mark.parametrize("name", ["shim-allowlist.json", "grub-allowlist.json"])
def test_a_withdrawal_written_into_a_loader_list_is_not_read_past(tmp_path, name, change):
    """D-466: the boot-files list has the key `withdrawn`, these two have none. Read past, the build would stay accepted."""
    from tgos.policy.wellknown import ShimAllowlist
    load = {"shim-allowlist.json": ShimAllowlist.load, "grub-allowlist.json": measured.GrubAllowlist.load}[name]
    path = tmp_path / name
    path.write_text((ROOT / "data/reference" / name).read_text())
    d, digest = json.loads(path.read_text()), json.loads(path.read_text())["entries"][0]["authenticode_sha256"]
    assert load(path).match(digest) is not None, "control"
    WITHDRAWN[change](d)
    path.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="nothing in this list reads the key|a withdrawal outside the entries") as said:
        load(path)
    assert str(path) in str(said.value)
    tool = _refvalues()
    problems = (tool.verify_allowlist if name.startswith("shim") else tool.verify_grub_allowlist)(path)
    assert any("ithdraw" in p or "outside the entries" in p for p in problems), problems


def test_a_shim_list_that_loses_something_is_refused(tmp_path):
    from tgos.policy.wellknown import ShimAllowlist
    path = tmp_path / "shim-allowlist.json"
    text = json.dumps(json.loads((ROOT / "data/reference/shim-allowlist.json").read_text()))
    for wrong, why in ((text[:-1] + ', "entries": []}', "duplicate"), (text[:-1], "delimiter|Expecting"), ("[]", "format"), (text[:-1] + ', "refusal": {}}', "nothing in this list reads")):
        path.write_text(text)
        assert len(ShimAllowlist.load(path)) > 10
        path.write_text(wrong)
        with pytest.raises(ValueError, match=why) as said:
            ShimAllowlist.load(path)
        assert str(path) in str(said.value) and any(str(path) in p or "loader rejects" in p for p in _refvalues().verify_allowlist(path))


@pytest.mark.parametrize("change", ["in the entry", "with a day", "outside", "deeper"])
def test_a_withdrawal_in_the_list_of_another_version_is_named_and_lists_nothing(tmp_path, change):
    d = dict(doc(), entries=[entry(GRUB_84)])
    x = tmp_path / "x.json"
    own = measured.GrubAllowlist.load(write_list(tmp_path / "own.json", dict(doc(), entries=[entry(GRUB_81), entry(GRUB_83)])))
    write_list(x, d)
    assert measured.GrubAllowlist.union(own, [x], CAS).match(GRUB_84) is not None, "control"
    WITHDRAWN[change](d)
    write_list(x, d)
    u = measured.GrubAllowlist.union(own, [x], CAS)
    both = measured.GrubAllowlist.union(measured.GrubAllowlist.load(write_list(tmp_path / "all.json", doc())), [x], CAS)
    assert u.match(GRUB_84) is None and both.match(GRUB_84).fixes_unread == (str(x),), "the judge's own list still names it, and SB-5 says so"


def test_a_list_that_changed_without_a_new_time_is_read_again(tmp_path, monkeypatch):
    """A copy that keeps the time, or an image, whose files all have the same one."""
    x = tmp_path / "x.json"
    monkeypatch.setattr(measured, "local_grub_allowlist_sources", lambda: [x])
    monkeypatch.setattr(measured, "_GRUB_CACHE", {})
    wk = WellKnownKeys.load()
    seen = []
    d = doc()
    for day in ("2027-01-10", "2027-01-05"):                            # both before the day in the published list, and the file keeps its size
        entry(GRUB_81, d)["refusal"] = {**RAW, "from": day, "stable_since": "2026-12-01"}
        write_list(tmp_path / "new.json", d)
        os.utime(tmp_path / "new.json", (10**9, 10**9))
        os.replace(tmp_path / "new.json", x)
        seen.append(measured.grub_allowlist_for(wk).match(GRUB_81).refusal.first_day.isoformat())
    assert seen == ["2027-01-10", "2027-01-05"]


def test_control_the_published_list_has_no_such_mistake_and_a_later_versions_key_is_none(tmp_path):
    from tgos.policy.bootfiles import refusal_keys
    d = published()
    assert sum(bool(e.get("refusal")) for e in d["entries"]) == len(refusal_keys(d)) > 0
    entry(GRUB_81, d)["reviewed_by"] = d["about_the_reasons"] = "a later version's key"
    assert measured.GrubAllowlist.load(write_list(tmp_path / "g.json", d)).match(GRUB_81).refusal is not None


@pytest.mark.parametrize("change", ["refusals", "twice"])
def test_the_verifier_does_not_start_with_a_list_that_loses_a_refusal(tmp_path, monkeypatch, change):
    import shutil

    from tgos import cli
    from tgos.verifier import service
    data = shutil.copytree(ROOT / "data", tmp_path / "data", ignore=shutil.ignore_patterns("tpm-roots"))
    served = []
    monkeypatch.setattr(service, "serve", lambda *a: served.append(a))
    args = ["verifier", "--state", str(tmp_path / "state"), "--wellknown", str(data / "wellknown-keys")]
    assert cli.main(args) == 0 and len(served) == 1, "control"
    (data / "reference/grub-allowlist.json").write_text(text_with(change))
    with pytest.raises((SystemExit, ValueError)) as stopped:
        raise SystemExit(cli.main(args))
    assert stopped.value.args[0] != 0 and len(served) == 1


def test_the_verifier_names_the_list_of_another_installed_version_that_it_cannot_read(tmp_path, monkeypatch, capsys):
    from tgos import cli
    from tgos.verifier import service
    x = tmp_path / "x.json"
    monkeypatch.setattr(service, "serve", lambda *a: None)
    monkeypatch.setattr(measured, "local_grub_allowlist_sources", lambda: [x])
    for text, said in ((_doc_of(lambda d: None), False), ("{", True)):
        x.write_text(text)
        measured._GRUB_CACHE.clear()
        assert cli.main(["verifier", "--state", str(tmp_path / "state")]) == 0
        assert (f"[verifier]   cannot be read: {x}: " in capsys.readouterr().out) == said


# --- the tool --------------------------------------------------------------------------------------------------------
def run(monkeypatch, *args) -> None:
    import sys
    monkeypatch.setattr(sys, "argv", ["refvalues.py", "grub-refuse", *args])
    _refvalues().main()


def test_the_tool_sets_the_day_on_every_build_that_lacks_fixes(tmp_path, monkeypatch, capsys):
    path = write_list(tmp_path / "g.json", doc())
    run(monkeypatch, "--release", "0.1.10", "--stable-since", "2027-01-04", "--grub-allowlist", str(path))
    d = json.loads(path.read_text())
    assert entry(GRUB_81, d)["refusal"] == entry(GRUB_83, d)["refusal"] == RAW and "refusal" not in entry(GRUB_84, d)
    assert capsys.readouterr().out.count("REFUSE") == 2 and _refvalues().verify_grub_allowlist(path) == []
    run(monkeypatch, "--release", "0.1.10", "--stable-since", "2027-01-04", "--from", "2027-04-01", "--digest", GRUB_81,
        "--grub-allowlist", str(path))
    d = json.loads(path.read_text())
    assert entry(GRUB_81, d)["refusal"]["from"] == "2027-04-01" and entry(GRUB_83, d)["refusal"] == RAW


@pytest.mark.parametrize("args, why", [
    (["--from", "2027-02-02"], "earlier than 30 days"), (["--digest", GRUB_84], "lacks no fix"), (["--digest", "ab" * 32], "not in")])
def test_the_tool_writes_nothing_that_breaks_the_rule(tmp_path, monkeypatch, args, why):
    path = write_list(tmp_path / "g.json", doc())
    was = path.read_text()
    with pytest.raises((SystemExit, ValueError), match=why):
        run(monkeypatch, "--release", "0.1.10", "--stable-since", "2027-01-04", "--grub-allowlist", str(path), *args)
    assert path.read_text() == was


def test_the_tool_does_not_write_a_list_again_that_has_a_key_twice(tmp_path, monkeypatch, capsys):
    """Of the two values one would be lost for good, here the refusal of a build that the command does not even name."""
    path = tmp_path / "g.json"
    path.write_text(text_with("twice"))
    was = path.read_text()
    with pytest.raises((SystemExit, ValueError), match="duplicate JSON key"):
        run(monkeypatch, "--release", "0.1.10", "--stable-since", "2027-01-04", "--grub-allowlist", str(path), "--digest", GRUB_83)
    assert path.read_text() == was
    monkeypatch.setattr("sys.argv", ["refvalues.py", "verify-grub", "--grub-allowlist", str(path)])
    with pytest.raises(SystemExit) as stopped:
        _refvalues().main()
    assert stopped.value.code == 1 and "duplicate JSON key" in capsys.readouterr().out


def test_adding_a_listed_build_again_keeps_its_day(tmp_path, monkeypatch):
    """As its lacks_fixes (review RG81-2, tests/test_grub_fixes.py)."""
    d = doc()
    entry(GRUB_83, d)["refusal"] = RAW
    rv, path, e83 = _refvalues(), write_list(tmp_path / "g.json", d), entry(GRUB_83)
    found = {GRUB_83: {"files": e83["files"], "signed": set(e83["signed_under"]),
                       "info": {"objects": e83["core_image_objects"], "sbat": e83["sbat"], "refused_objects": []}}}
    monkeypatch.setattr(rv, "scan_grub", lambda root: found)
    monkeypatch.setattr("sys.argv", ["refvalues.py", "add-grub", str(tmp_path), "--grub-allowlist", str(path),
                                     "--distro", e83["distro"], "--release", e83["release"], "--package", e83["package"],
                                     "--version", e83["version"], "--package-url", e83["package_url"],
                                     "--package-sha256", e83["package_sha256"], "--verified", e83["package_verified"]])
    rv.main()
    assert entry(GRUB_83, json.loads(path.read_text()))["refusal"] == RAW and rv.verify_grub_allowlist(path) == []
