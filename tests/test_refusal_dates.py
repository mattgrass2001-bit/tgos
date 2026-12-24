"""D-332 (E-642, KI-372): a boot loader with published holes is refused from a set day on, and no PC before it had time to update.

K-1 accepts the GRUB builds 2.12-81 and 2.12-83 although they lack the fixes of 16 published flaws (SB-5 shows it, D-183), because
refusing them at once would fail every PC in use. `refusal` in data/reference/grub-allowlist.json now names the first day on which
K-1 refuses a build; it can be no earlier than 30 days after the release that brings the repair became the stable version
(policy/refusal.py, shared with D-331). 0.1.10 brings GRUB 2.12-84 and became the stable version on 2026-12-23, so the published list
names 2027-01-22. `doc()` is that list without the day; the tests below set days of their own."""
from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest
from conftest import TODAY
from test_grub_fixes import CAS, GRUB_81, GRUB_83, GRUB_84, LIST, STOCK_RUNTIME, VECTORS, _refvalues, doc, entry, published, write_list

from tgos.eventlog import tcg
from tgos.policy import measured, refusal
from tgos.policy.checks import FAIL, PASS, WARN, EvalContext, eac_v2_verdict, evaluate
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
    """The list of another installed version costs the PC nothing: its builds stay, without a day, and the mistake is named."""
    x, plain = tmp_path / "x.json", write_list(tmp_path / "plain.json", doc())
    x.write_text(text_with(change))
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(plain), [x], CAS)
    assert u.match(GRUB_81) is not None and u.match(GRUB_81).refusal is None
    assert str(x) in " ".join((*u.skipped, *u.match(GRUB_81).fixes_unread)), (u.skipped, u.match(GRUB_81))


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
