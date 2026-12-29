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
import shutil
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
    """The day on which `stable` moved is in evidence/M4/0.1.10/github-publish.txt (E-497). Nobody makes the day earlier afterward."""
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
    assert u.match(GRUB_81).fixes_unread == (str(x),) and len(u.skipped) == (change in ("outside the entries", "twice"))


@pytest.mark.parametrize("change", ["refusals", "Entries", "withdrawals"])
def test_what_an_extra_list_says_outside_its_entries_is_named_beside_every_build(tmp_path, change):
    """The build that it is about may be in no entry of that list, so nobody can tell which build is meant."""
    text = json.loads(json.dumps(dict(doc(), entries=[entry(GRUB_84)])))
    text[change] = {"Entries": [{**entry(GRUB_81), "refusal": RAW}], "refusals": {GRUB_81: RAW}, "withdrawals": [GRUB_81]}[change]
    own, x = measured.GrubAllowlist.load(write_list(tmp_path / "own.json", dict(doc(), entries=[entry(GRUB_81)]))), write_list(tmp_path / "x.json", text)
    u = measured.GrubAllowlist.union(own, [x], CAS)
    assert len(u.skipped) == 1 and str(x) in u.skipped[0] and "outside the entries" in u.skipped[0]
    assert u.match(GRUB_81).fixes_unread == (str(x),) and u.match(GRUB_81).refusal is None and (u.match(GRUB_84) is None) == (change == "withdrawals")
    assert str(x) in checks("fc45-generic", FIRST, u)["SB-5"].evidence["lacks_fixes_unread_in"]


def test_an_extra_list_without_entries_is_named(tmp_path):
    x = write_list(tmp_path / "x.json", {k: v for k, v in doc().items() if k != "entries"})
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(LIST), [x], CAS)
    assert len(u.skipped) == 1 and u.match(GRUB_81).fixes_unread == (str(x),)


@pytest.mark.parametrize("value", ["core_image_objects", "signed_under", "sbat", "package_sha256", "version", "authenticode_sha256"])
def test_a_value_that_would_fail_the_checks_is_not_hidden_by_a_second_one(tmp_path, value):
    """Of two values the last one counted, also where the first shows that the build is not one to accept."""
    own = measured.GrubAllowlist.load(write_list(tmp_path / "own.json", dict(doc(), entries=[entry(GRUB_81)])))
    text, x = json.dumps(dict(doc(), entries=[entry(GRUB_84)])), tmp_path / "x.json"
    x.write_text(text)
    assert measured.GrubAllowlist.union(own, [x], CAS).match(GRUB_84) is not None, "control"
    x.write_text(twice(text, value, {"core_image_objects": {"shim_lock_verifier_off": 1}, "signed_under": ["my-own-ca"], "sbat": "x"}.get(value, "0" * 64)))
    u = measured.GrubAllowlist.union(own, [x], CAS)
    assert u.match(GRUB_84) is None and "stands twice" in "".join(u.skipped) and u.match(GRUB_81) is not None


def twice(text: str, key: str, other: object, nth: int = 0) -> str:
    """The key `key` once more, before the place where it stands: a reader that takes the last value sees no change."""
    at = [i for i in range(len(text)) if text.startswith(f'"{key}": ', i)][nth]
    return text[:at] + f'"{key}": {json.dumps(other)}, ' + text[at:]


def _doc_of(change) -> str:
    d = doc()
    entry(GRUB_81, d)["refusal"] = RAW
    change(d)
    return json.dumps(d)


def _with_text(old: str, new: str) -> str:
    text = _doc_of(lambda d: None)
    assert old in text
    return text.replace(old, new, 1)


# what stands beside the refusal of 2.12-81 in the list of another installed version, and whether that list still names builds
BESIDE = {
    "a key twice outside the entries": (lambda: twice(_doc_of(lambda d: d.update(updated="x")), "updated", "y"), True),
    "a key twice in another entry": (lambda: twice(_doc_of(lambda d: d["entries"].reverse()), "version", "2.12-84.fc45"), False),
    "a key twice in the entry": (lambda: _doc_of(lambda d: None).replace('"version": "2.12-81.fc45"', '"version": "x", "version": "2.12-81.fc45"'), False),
    "the list twice, the second empty": (lambda: _doc_of(lambda d: None)[:-1] + ', "entries": []}', True),
    "the fixes twice, the second empty": (lambda: _doc_of(lambda d: None).replace('"refusal": ', '"lacks_fixes": [], "refusal": ', 1), False),
    "a later day after it": (lambda: _doc_of(lambda d: None).replace(json.dumps(RAW), json.dumps(RAW) + ', "refusal": ' + json.dumps({**RAW, "from": "2031-01-01"})), False),
    "a later day before it": (lambda: _doc_of(lambda d: None).replace(json.dumps(RAW), json.dumps({**RAW, "from": "2031-01-01"}) + ', "refusal": ' + json.dumps(RAW)), False),
    "a note outside the entries": (lambda: _doc_of(lambda d: d.update(refusals_note="see D-332")), True),
    "a note in the entry": (lambda: _doc_of(lambda d: entry(GRUB_81, d).update(refusal_note="see D-332")), True),
    "a fix that cannot be read": (lambda: _doc_of(lambda d: entry(GRUB_81, d)["lacks_fixes"].append({"advisory": 7})), True),
    "no fix that can be read": (lambda: _doc_of(lambda d: entry(GRUB_81, d).update(lacks_fixes="all")), True),
    "another digest before its own": (lambda: _doc_of(lambda d: None).replace(f'"authenticode_sha256": "{GRUB_81}"', f'"authenticode_sha256": "{"ab" * 32}", "authenticode_sha256": "{GRUB_81}"'), False),
    "a withdrawal outside the entries": (lambda: _doc_of(lambda d: d.update(withdrawn=[GRUB_84])), False),
    "a withdrawal that this list does not know in another entry": (lambda: _doc_of(lambda d: entry(GRUB_83, d).update(withdrawn={"from": "2027-02-03"})), True),
    "a second day in it": (lambda: _with_text(f'"from": "{RAW["from"]}"', f'"from": "{RAW["from"]}", "from": "2031-01-01"'), False),
    "its version twice, the second none": (lambda: _with_text(f'"release": "{RAW["release"]}"', f'"release": "{RAW["release"]}", "release": null'), False),
    "its version twice, the first none": (lambda: _with_text(f'"release": "{RAW["release"]}"', f'"release": null, "release": "{RAW["release"]}"'), False),
    "a second stable day in it": (lambda: _with_text(f'"stable_since": "{RAW["stable_since"]}"', f'"stable_since": "{RAW["stable_since"]}", "stable_since": "2027-02-02"'), False),
    "a stable day twice, the second none": (lambda: _with_text(f'"stable_since": "{RAW["stable_since"]}"', f'"stable_since": "{RAW["stable_since"]}", "stable_since": 7'), False),
    "another format after its own": (lambda: _doc_of(lambda d: None)[:-1] + ', "format": "tgos-grub-allowlist/2"}', False),
    "the list twice, the second null": (lambda: _doc_of(lambda d: None)[:-1] + ', "entries": null}', False),
    "the list twice, the first an object": (lambda: _with_text('"entries": [', '"entries": {}, "entries": ['), False),
    "half a character outside the entries": (lambda: _doc_of(lambda d: d.update(updated="\ud800")), False),
    "half a character in another entry": (lambda: _doc_of(lambda d: entry(GRUB_84, d).update(version="2.12-84\ud800")), False),
    "half a character in its own name": (lambda: _doc_of(lambda d: entry(GRUB_81, d).update({"\udfff": 1})), False),
    "a key twice deep in another entry": (lambda: _with_text('"core_image_objects": {', '"core_image_objects": {"mm": 1, "mm": 2, '), False),
    "an entry that is none": (lambda: _doc_of(lambda d: d["entries"].append(None)), False),
    "an entry signed by somebody else": (lambda: _doc_of(lambda d: entry(GRUB_84, d).update(signed_under=["my-own-ca"])), False),
    "an entry without a signature": (lambda: _doc_of(lambda d: entry(GRUB_84, d).pop("signed_under")), False),
    "an entry without a digest": (lambda: _doc_of(lambda d: entry(GRUB_84, d).update(authenticode_sha256="?")), False),
    "the entry itself without a signature": (lambda: _doc_of(lambda d: entry(GRUB_81, d).pop("signed_under")), False),
    "another digest after its own": (lambda: _doc_of(lambda d: None).replace(f'"authenticode_sha256": "{GRUB_81}"', f'"authenticode_sha256": "{GRUB_81}", "authenticode_sha256": "{"ab" * 32}"'), False),
}


IN_ITS_ENTRY = ("a note in the entry", "a fix that cannot be read", "no fix that can be read")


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
    assert (u.match(GRUB_84) is not None) == names and control.match(GRUB_84) is not None
    assert (u.skipped == []) == (beside in IN_ITS_ENTRY) and all(str(x) in said for said in u.skipped)          # there SB-5 of that build says it, and it is a listed one
    json.dumps([u.skipped, *map(vars, u._by_digest.values())], default=lambda o: getattr(o, "__dict__", str(o)), ensure_ascii=False).encode()       # a signed result can carry it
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
             "outside": lambda d: d.update(withdrawn=[d["entries"][0]["authenticode_sha256"]]), "deeper": lambda d: d["entries"][0]["files"][0].update(withdrawn_since="x"),
             "by another word": lambda d: d["entries"][0].update(revoked="a flaw"), "by another word outside": lambda d: d.update(revocations=[d["entries"][0]["authenticode_sha256"]])}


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
    assert any("ithdraw" in p or "outside the entries" in p or "revoked" in p for p in problems), problems
    assert any("nothing reads the key" in p for p in problems), "and the tool names each key that the list does not have"


@pytest.mark.parametrize("name", ["shim-allowlist.json", "grub-allowlist.json"])
def test_the_tool_stops_on_a_key_that_a_loader_list_does_not_have(tmp_path, name):
    """The judge reads past it, for a PC that went back to an older version. Whoever writes the list meant something by it."""
    from tgos.policy.wellknown import ShimAllowlist
    verify, load = (_refvalues().verify_allowlist, ShimAllowlist.load) if name.startswith("shim") else (_refvalues().verify_grub_allowlist, measured.GrubAllowlist.load)
    path, text = tmp_path / name, (ROOT / "data/reference" / name).read_text()
    path.write_text(text)
    builds = len(load(path))
    assert verify(path) == [] and builds
    for change in (lambda d: d.update(blocked=[]), lambda d: d["entries"][0].update(status="no longer accepted"), lambda d: d["entries"][0]["files"][0].update(ended="2027-01-01")):
        d = json.loads(text)
        change(d)
        path.write_text(json.dumps(d))
        assert any("nothing reads the key" in p for p in verify(path)) and len(load(path)) == builds


def test_the_tool_stops_on_a_refusals_fields_outside_a_refusal(tmp_path):
    """The names are known, so nothing else would say that the build goes on passing after its day."""
    published = {k: v for k, v in RAW.items()}
    rv, path = _refvalues(), tmp_path / "g.json"
    assert rv.verify_grub_allowlist(write_list(path, doc())) == []
    for moved in (("from",), ("from", "stable_since"), ("from", "stable_since", "release")):
        for where in ("entry", "lacks_fixes"):
            d = doc()
            e = entry(GRUB_83, d)
            e.pop("refusal", None)
            (e if where == "entry" else e["lacks_fixes"][0]).update({k: published[k] for k in moved})
            problems = rv.verify_grub_allowlist(write_list(path, d))
            assert any(GRUB_83 in p and "'from' belongs in 'refusal'" in p for p in problems), (moved, where, problems)
            assert any("'stable_since' belongs" in p for p in problems) == ("stable_since" in moved)
    for where in ("the list", "a file"):
        d = doc()
        (d if where == "the list" else entry(GRUB_83, d)["files"][0]).update({"from": published["from"], "stable_since": published["stable_since"]})
        said = [p for p in rv.verify_grub_allowlist(write_list(path, d)) if "belongs in 'refusal'" in p]
        assert len(said) == 2 and all(p.startswith("the list: " if where == "the list" else f"{GRUB_83}: ") for p in said), said
    d = doc()
    entry(GRUB_83, d)["lacks_fixes"] = 5
    assert any("lacks_fixes is not a list" in p for p in rv.verify_grub_allowlist(write_list(path, d))), "said, and no traceback"
    d, deep = doc(), {"from": published["from"]}
    for _ in range(3000):
        deep = [deep]
    d["seen_in"] = deep
    assert any(p == "the list: the key 'from' belongs in 'refusal'" for p in rv.outside_a_refusal(d)), "read to the end, however deep"


def test_no_key_of_the_well_known_keys_loses_a_withdrawal(tmp_path):
    folder = shutil.copytree(ROOT / "data/wellknown-keys", tmp_path / "wellknown-keys")
    index = json.loads((folder / "index.json").read_text())
    assert WellKnownKeys.load(folder).keys, "control"
    for key in ("revoked", "withdrawn"):
        (folder / "index.json").write_text(json.dumps({**index, "keys": [{**index["keys"][0], key: "leaked"}, *index["keys"][1:]]}))
        with pytest.raises(ValueError, match="nothing in this list reads the key") as said:
            WellKnownKeys.load(folder)
        assert str(folder) in str(said.value)


@pytest.mark.parametrize("damage", [lambda d: d["entries"].insert(3, None), lambda d: d["entries"][3].update(microsoft_signed_under=7), lambda d: d["entries"][3].update(mokmanager=[7]),
                                    lambda d: d.update(entries=None)])
def test_a_shim_list_with_an_entry_that_is_none_names_its_file(tmp_path, damage):
    """`tgos verifier` ends with this text, and its keeper has to find the file by it."""
    from tgos.policy.wellknown import ShimAllowlist
    d = json.loads((ROOT / "data/reference/shim-allowlist.json").read_text())
    damage(d)
    path = write_list(tmp_path / "shim-allowlist.json", d)
    with pytest.raises(ValueError) as said:
        ShimAllowlist.load(path)
    assert str(path) in str(said.value)


@pytest.mark.parametrize("mode", ["local", "remote"])
@pytest.mark.parametrize("which", ["GRUB", "shim"])
def test_a_list_that_is_missing_or_empty_is_said_to_be_the_reason(tmp_path, which, mode):
    """The PC read that it starts a program that TGOS does not know, and should install an update. It is the judge that knows none."""
    from tgos import whygame
    from tgos.dashboard import simple
    from tgos.policy.wellknown import ShimAllowlist
    name, wk = {"GRUB": "grub-allowlist.json", "shim": "shim-allowlist.json"}[which], WellKnownKeys.load()
    empty = {**json.loads((ROOT / "data/reference" / name).read_text()), "entries": []}
    for lst in (tmp_path / "gone" / name, write_list(tmp_path / name, empty)):
        if which == "GRUB":
            wk.grubs = measured.GrubAllowlist.load(lst)
        else:
            wk.shims, wk.grubs = ShimAllowlist.load(lst), measured.GrubAllowlist.load(LIST)
        mb = measured.interpret(tcg.parse((VECTORS / "tgos-0.1.8-protected/eventlog.bin").read_bytes()), shims=wk.shims)
        c = {c.id: c for c in evaluate(mb, STOCK_RUNTIME, wk, EvalContext(mode=mode, log_bound=True, today=FIRST - datetime.timedelta(days=90)))}
        for i in ("K-1", "MB-2") if which == "GRUB" else ("K-1",):
            assert c[i].status == FAIL and c[i].remediation == measured._R_NO_LIST, (i, c[i].detail, c[i].remediation)
            assert f"allowlist unavailable: {name}" in c[i].detail and str(tmp_path) not in c[i].detail
            assert simple._finding(i, whygame.Checks([], [i], [], {i: c[i].remediation}, ""), {}).title == whygame.NO_LIST
        assert which == "shim" or "says nothing about the start of this one" in c["MB-2"].detail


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
    assert len(u.skipped) == 1 and str(x) in u.skipped[0] and "a withdrawal" in u.skipped[0]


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


@pytest.mark.parametrize("how", ["written in place", "the number of the file comes back"])
def test_a_list_with_the_old_time_and_the_old_number_is_read_again(tmp_path, monkeypatch, how):
    """`cp -p` over a list keeps the file, its size and its time, and a file that takes the place of another can get the number that an earlier one had."""
    path, wk = tmp_path / "grub-allowlist.json", WellKnownKeys.load()
    monkeypatch.setattr(measured, "_GRUB_CACHE", {})
    monkeypatch.setattr(measured, "pinned_or", lambda *a: path)
    d, days, numbers = doc(), ("2027-01-10", "2027-01-05"), []
    for day in days:
        entry(GRUB_81, d)["refusal"] = {**RAW, "from": day, "stable_since": "2026-12-01"}
        if how == "written in place":
            write_list(path, d)
        else:                                   # what os.stat() says of a file system that gives the number again at once
            write_list(tmp_path / "new.json", d)
            os.replace(tmp_path / "new.json", path)
            real = os.stat
            monkeypatch.setattr(measured.Path, "stat", lambda self, **kw: type("Stat", (), {
                **{k: getattr(real(self), k) for k in dir(real(self)) if k.startswith("st_")}, **({"st_ino": 7} if self == path else {})})())
        os.utime(path, (10**9, 10**9))
        numbers.append((path.stat().st_ino, path.stat().st_size, path.stat().st_mtime_ns))
        assert measured.grub_allowlist_for(wk).match(GRUB_81).refusal.first_day.isoformat() == day
    assert numbers[0] == numbers[1], "control: nothing else tells the two files apart"


@pytest.mark.parametrize("what", ["a link to nothing", "a folder", "{"])
def test_a_list_of_another_version_that_is_there_and_no_list_is_named(tmp_path, monkeypatch, what):
    """On an installed system: the paths come from local_grub_allowlist_sources(), which left the first two out without a word."""
    (tmp_path / "ostree-booted").touch()
    root = tmp_path / "ostree/deploy"
    for name, change in (("ostree/deploy/default/deploy/a.0", None), ("ostree/deploy/default/deploy/b.0", what), ("etc", what)):
        x = tmp_path / name / (measured.DEPLOYMENT_GRUB_ALLOWLIST if name != "etc" else "mine.json")
        x.parent.mkdir(parents=True)
        if change is None:
            write_list(x, doc())
        elif change == "{":
            x.write_text(change)
        else:
            x.mkdir() if change == "a folder" else x.symlink_to("nothing.json")
    (root / "default/deploy/a.0.origin").write_text("no version")
    (root / "default/deploy/older.0").mkdir()                               # a version without such a list
    for name, value in (("OSTREE_BOOTED", tmp_path / "ostree-booted"), ("OSTREE_DEPLOY_ROOT", root), ("GRUB_ALLOWLIST_DROPIN_DIR", tmp_path / "etc"), ("_GRUB_CACHE", {})):
        monkeypatch.setattr(measured, name, value)
    u = measured.grub_allowlist_for(WellKnownKeys.load())
    assert [("b.0" in said or "mine.json" in said) for said in u.skipped] == [True, True], u.skipped
    assert len(u.match(GRUB_81).fixes_unread) == 2 and len(u) >= len(measured.GrubAllowlist.load(LIST))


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
