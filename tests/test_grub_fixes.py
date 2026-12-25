"""E-381 (D-183, TGOS-SB-5): the GRUB list records the published security fixes a listed build lacks, and SB-5 shows them.

Facts behind the data (evidence/boot-loaders/e381/): Fedora's update FEDORA-2026-42f7acc23b (grub2-2.12-84.fc45, stable
2026-12-21) ports the fixes of the 16 CVEs that the GRUB 2.18~rc1 announcement of 2026-12-08 lists. Fedora 45's GRUB
2.12-81 and 2.12-83, which K-1 accepts, lack them. K-1 keeps accepting them (withdrawing them would fail every PC that
boots them); SB-5 shows what they lack and is not counted. Genuine vectors: tests/vectors/fc45-generic (GRUB 2.12-81),
tgos-0.1.8-protected (2.12-83), fc45-uki (no GRUB)."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from tgos.dashboard import model as dash
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.policy.checks import NA, PASS, UNKNOWN, VERDICT_CHECKS, WARN, EvalContext, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "tests" / "vectors"
LIST = ROOT / "data" / "reference" / "grub-allowlist.json"
EVIDENCE = ROOT / "evidence" / "boot-loaders" / "e381"
GRUB_81 = "a1f4e105059c2816e6f1a3a961fb66ae8ad273fe6cbbb04b37053f7b7949ff78"
GRUB_83 = "f29ae65741d350a1d73be8230dbfda62c6c63bcb00992f9b36931340ab5448be"
GRUB_84 = "c04b03e2b6e7b0f5deea29b3699625668ad6fdfac3b16b73a93bb066ea1ca30e"
ADVISORY = "FEDORA-2026-42f7acc23b"

# Runtime facts of the stock Fedora 45 VM (as tests/test_policy.py); SB-5 reads only the measured boot path.
from test_policy import STOCK_RUNTIME  # noqa: E402


def _refvalues():
    spec = importlib.util.spec_from_file_location("refvalues_tool_e381", ROOT / "tools" / "refvalues.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod             # Python 3.13: @dataclass looks its own module up in sys.modules
    spec.loader.exec_module(mod)
    return mod


def published() -> dict:
    return json.loads(LIST.read_text(encoding="utf-8"))


def doc() -> dict:
    """The published list without the day on which K-1 begins to refuse the old builds (D-332, tests/test_refusal_dates.py)."""
    d = published()
    for e in d["entries"]:
        e.pop("refusal", None)
    return d


def entry(digest: str, d: dict | None = None) -> dict:
    return next(e for e in (d or doc())["entries"] if e["authenticode_sha256"] == digest)


def fedora_cves() -> list[str]:
    """The CVE ids Fedora's update says it resolves, from the saved copy of its notes."""
    return re.findall(r"^Resolves: (CVE-\d{4}-\d+)$", (EVIDENCE / "fedora-update.txt").read_text(), re.M)


def checks(vector: str, grubs: measured.GrubAllowlist | None = None) -> dict:
    wk = WellKnownKeys.load()
    if grubs is not None:
        wk.grubs = grubs
    mb = measured.interpret(tcg.parse((VECTORS / vector / "eventlog.bin").read_bytes()))
    return {c.id: c for c in evaluate(mb, STOCK_RUNTIME, wk, EvalContext(mode="local", log_bound=True))}


def write_list(path: Path, d: dict) -> Path:
    path.write_text(json.dumps(d), encoding="utf-8")
    return path


def without_flaws(d: dict) -> dict:
    d = copy.deepcopy(d)
    for e in d["entries"]:
        e.pop("lacks_fixes", None)
    return d


# getattr: so that the module collects on the code before E-381, where each test then fails on its own
FLAW_MAX = getattr(measured, "GRUB_FLAW_MAX", 16)
CVES_MAX = getattr(measured, "GRUB_FLAW_CVES_MAX", 64)
GOOD = {"advisory": "X-1", "fixed_in": "2.12-84.fc45", "published": "2026-12-08", "cves": ["CVE-2026-13017"],
        "source": "https://example.org/x-1"}


# --- The data ---------------------------------------------------------------------------------------------------------
def test_fedora_update_names_sixteen_cves():
    assert len(fedora_cves()) == 16 and len(set(fedora_cves())) == 16
    text = (EVIDENCE / "fedora-update.txt").read_text()
    assert "status: stable" in text and "date_stable: 2026-12-21 01:06:28" in text and "type: security" in text


@pytest.mark.parametrize("digest,version", [(GRUB_81, "2.12-81.fc45"), (GRUB_83, "2.12-83.fc45")])
def test_older_fedora_builds_lack_the_fixes_of_the_update(digest, version):
    e = entry(digest)
    assert e["version"] == version
    flaws = measured.grub_flaws(e)
    assert [f.advisory for f in flaws] == [ADVISORY]
    f = flaws[0]
    assert sorted(f.cves) == sorted(fedora_cves()) and f.fixed_in == "2.12-84.fc45" and f.published == "2026-12-08"
    assert f.source == f"https://bodhi.fedoraproject.org/updates/{ADVISORY}"


def test_the_fixed_build_is_listed_and_lacks_nothing():
    e = entry(GRUB_84)
    assert e["version"] == "2.12-84.fc45" and e["package"] == "grub2-efi-x64" and "lacks_fixes" not in e
    assert e["signed_under"] == ["fedora-secure-boot-ca-20200709"]
    # KI-211: Fedora's fixed GRUB still declares SBAT generation 5.
    assert e["sbat"].splitlines()[1].startswith("grub,5,")
    assert measured.GrubAllowlist.load(LIST).match(GRUB_84).lacks_fixes == ()


def test_the_list_passes_verify_grub():
    assert _refvalues().verify_grub_allowlist(LIST) == []


# --- The loader's form checks -----------------------------------------------------------------------------------------
def test_a_good_item_is_read():
    flaws = measured.grub_flaws({"lacks_fixes": [GOOD]})
    assert flaws == (measured.GrubFlaw("X-1", "2.12-84.fc45", "2026-12-08", ("CVE-2026-13017",), "https://example.org/x-1"),)
    assert measured.grub_flaws({}) == ()


@pytest.mark.parametrize("bad", [
    "not a list",
    [GOOD | {"advisory": f"X-{i}"} for i in range(FLAW_MAX + 1)],
    ["not an object"],
    [{k: v for k, v in GOOD.items() if k != "advisory"}],
    [GOOD | {"fixed_in": ""}],
    [GOOD | {"advisory": "X\n1"}],
    [GOOD | {"advisory": "x" * 201}],
    [GOOD | {"published": "2026-13-01"}],
    [GOOD | {"published": "2026-02-30"}],
    [GOOD | {"published": "26-12-08"}],
    [GOOD | {"published": "20261208"}],
    [GOOD | {"published": "2026-W50-2"}],
    [GOOD | {"published": 20261208}],
    [GOOD | {"source": "http://example.org/x-1"}],
    [GOOD | {"source": "https://"}],
    [GOOD | {"source": "https:///x"}],
    [GOOD | {"advisory": "X\x7f1"}],
    [GOOD | {"advisory": "X\u202e1"}],
    [GOOD | {"advisory": "X\ud8001"}],
    [GOOD | {"cves": ["CVE-\uff12026-13017"]}],
    [GOOD | {"published": "\u0662026-12-08"}],
    [GOOD | {"cves": []}],
    [GOOD | {"cves": "CVE-2026-13017"}],
    [GOOD | {"cves": ["CVE-2026-1"]}],
    [GOOD | {"cves": ["cve-2026-13017"]}],
    [GOOD | {"cves": ["CVE-2026-13017", "CVE-2026-13017"]}],
    [GOOD | {"cves": [f"CVE-2026-{10000 + i}" for i in range(CVES_MAX + 1)]}],
    [GOOD, GOOD | {"cves": ["CVE-2026-92728"]}],
], ids=["not-list", "too-many", "item-not-object", "no-advisory", "empty-fixed-in", "control-char", "too-long",
        "month-13", "feb-30", "short-year", "basic-form", "week-date", "not-text", "http", "https-only", "https-no-host", "del", "bidi", "surrogate", "fullwidth-digit",
        "arabic-digit", "no-cves", "cves-not-list", "short-cve", "lower-case",
        "duplicate-cve", "too-many-cves", "advisory-twice"])
def test_a_malformed_lacks_fixes_is_refused(bad):
    with pytest.raises(ValueError):
        measured.grub_flaws({"lacks_fixes": bad})


def test_the_main_list_with_a_malformed_lacks_fixes_does_not_load(tmp_path):
    d = doc()
    entry(GRUB_83, d)["lacks_fixes"] = [GOOD | {"published": "yesterday"}]
    with pytest.raises(ValueError, match=GRUB_83):
        measured.GrubAllowlist.load(write_list(tmp_path / "g.json", d))


CAS = frozenset({"fedora-secure-boot-ca-20200709"})


def test_an_extra_list_with_an_unreadable_lacks_fixes_keeps_its_builds(tmp_path):
    """Review RG81-1: another deployment's list may come from a newer TGOS with other bounds; its builds stay listed for
    K-1, and the build records that a list names fixes this code cannot read."""
    primary = measured.GrubAllowlist.load(write_list(tmp_path / "p.json", dict(doc(), entries=[entry(GRUB_81)])))
    d = doc()
    entry(GRUB_84, d)["lacks_fixes"] = [GOOD | {"source": "ftp://x"}]
    u = measured.GrubAllowlist.union(primary, [write_list(tmp_path / "x.json", d)], CAS)
    assert u.skipped == [] and u.match(GRUB_84) is not None and u.match(GRUB_84).lacks_fixes == ()
    assert u.match(GRUB_84).fixes_unread == (str(tmp_path / "x.json"),)
    assert u.match(GRUB_81).fixes_unread == () and u.match(GRUB_83).fixes_unread == ()


def test_sb5_says_when_a_list_names_fixes_it_cannot_read(tmp_path):
    d = doc()
    entry(GRUB_81, d)["lacks_fixes"] = [GOOD | {"cves": ["CVE-2026-1"]}]
    extra = write_list(tmp_path / "x.json", d)
    plain = measured.GrubAllowlist.load(write_list(tmp_path / "p.json", without_flaws(doc())))
    c = checks("fc45-generic", measured.GrubAllowlist.union(plain, [extra], CAS))["SB-5"]
    assert c.status == UNKNOWN and "cannot read" in c.detail and str(tmp_path / "x.json")[:40] in c.detail, c.detail
    assert c.evidence["lacks_fixes_unread_in"] == [str(extra)]
    c = checks("fc45-generic", measured.GrubAllowlist.union(measured.GrubAllowlist.load(LIST), [extra], CAS))["SB-5"]
    assert c.status == WARN and "cannot read" in c.detail and ADVISORY in c.detail, c.detail


# --- Several lists: the fixes are joined ------------------------------------------------------------------------------
def test_an_older_list_cannot_hide_what_a_newer_one_records(tmp_path):
    """Local appraisal on an installed PC: the running deployment's (older) list names GRUB 2.12-83 without the update's
    fixes, another deployment's (newer) list records them. The build keeps the first list's name, and lacks the fixes."""
    cas = frozenset({"fedora-secure-boot-ca-20200709"})
    older = measured.GrubAllowlist.load(write_list(tmp_path / "old.json", without_flaws(doc())))
    u = measured.GrubAllowlist.union(older, [write_list(tmp_path / "new.json", doc())], cas)
    b = u.match(GRUB_83)
    assert b.source == "" and [f.advisory for f in b.lacks_fixes] == [ADVISORY]
    # ... and the other way around, without counting an advisory twice
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(LIST), [write_list(tmp_path / "n2.json", doc()),
                                                                         tmp_path / "old.json"], cas)
    assert [f.advisory for f in u.match(GRUB_83).lacks_fixes] == [ADVISORY]


def test_a_revised_advisory_adds_its_cves(tmp_path):
    """Review RG81-3: an older list names the advisory with fewer CVEs (before the advisory was revised); the CVEs of
    every list are joined."""
    d = doc()
    entry(GRUB_83, d)["lacks_fixes"] = [entry(GRUB_83, d)["lacks_fixes"][0] | {"cves": ["CVE-2026-13017"]}]
    older = measured.GrubAllowlist.load(write_list(tmp_path / "old.json", d))
    u = measured.GrubAllowlist.union(older, [LIST], CAS)
    [f] = u.match(GRUB_83).lacks_fixes
    assert f.cves[0] == "CVE-2026-13017" and sorted(f.cves) == sorted(fedora_cves())


def test_the_joined_cves_stay_bounded(tmp_path):
    lists = []
    for n in range(3):
        d = doc()
        entry(GRUB_83, d)["lacks_fixes"] = [GOOD | {"cves": [f"CVE-2026-{30000 + n * 100 + j}" for j in range(CVES_MAX)]}]
        lists.append(write_list(tmp_path / f"x{n}.json", d))
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(lists[0]), lists[1:], CAS)
    [f] = [g for g in u.match(GRUB_83).lacks_fixes if g.advisory == "X-1"]
    assert len(f.cves) == CVES_MAX


def test_a_grub_only_extra_lists_name_gets_the_fixes_of_both(tmp_path):
    a, b = doc(), doc()
    entry(GRUB_84, a)["lacks_fixes"] = [GOOD]
    entry(GRUB_84, b)["lacks_fixes"] = [GOOD | {"advisory": "X-2"}]
    primary = measured.GrubAllowlist.load(write_list(tmp_path / "p.json", dict(doc(), entries=[entry(GRUB_81)])))
    u = measured.GrubAllowlist.union(primary, [write_list(tmp_path / "a.json", a), write_list(tmp_path / "b.json", b)], CAS)
    build = u.match(GRUB_84)
    assert [f.advisory for f in build.lacks_fixes] == ["X-1", "X-2"] and str(tmp_path / "a.json") in build.label


def test_two_advisories_from_two_lists_are_both_kept(tmp_path):
    d = doc()
    entry(GRUB_83, d)["lacks_fixes"] = [GOOD]
    cas = frozenset({"fedora-secure-boot-ca-20200709"})
    u = measured.GrubAllowlist.union(measured.GrubAllowlist.load(LIST), [write_list(tmp_path / "x.json", d)], cas)
    assert [f.advisory for f in u.match(GRUB_83).lacks_fixes] == [ADVISORY, "X-1"]
    assert len(u) == 3


# --- SB-5 -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("vector,version", [("fc45-generic", "2.12-81.fc45"), ("tgos-0.1.8-protected", "2.12-83.fc45"),
                                            ("tgos-dev-protected", "2.12-83.fc45")])
@pytest.mark.parametrize("day_is_set", [True, False], ids=["published", "without the day"])
def test_sb5_warns_on_a_grub_that_lacks_the_fixes(tmp_path, vector, version, day_is_set):
    c = checks(vector, measured.GrubAllowlist.load(write_list(tmp_path / "g.json", published() if day_is_set else doc())))["SB-5"]
    assert c.status == WARN, c.detail
    assert f"grub2-efi-x64 {version}" in c.detail and ADVISORY in c.detail and "16 CVE(s)" in c.detail
    assert "2026-12-08" in c.detail and "fixed in 2.12-84.fc45" in c.detail
    assert ("From 2027-01-22 on K-1 will refuse this build (D-332)" if day_is_set else "Shown, not counted (D-183)") in c.detail
    assert "PCR 8 and PCR 9" in c.detail and "bootupctl" in c.remediation
    assert c.requirement == "TGOS-SB-5" and c.basis == "measured"
    [f] = c.evidence["lacks_fixes"]
    assert f["cve_count"] == 16 and sorted(f["cves"]) == sorted(fedora_cves())


def test_sb5_passes_when_the_list_records_no_missing_fix(tmp_path):
    c = checks("fc45-generic", measured.GrubAllowlist.load(write_list(tmp_path / "g.json", without_flaws(doc()))))["SB-5"]
    assert c.status == PASS and "2.12-81.fc45" in c.detail and c.evidence["lacks_fixes"] == [], c.detail


def test_sb5_is_na_without_grub_and_with_an_unlisted_grub(tmp_path):
    c = checks("fc45-uki")["SB-5"]
    assert c.status == NA and "not a GRUB boot" in c.detail
    empty = measured.GrubAllowlist.load(write_list(tmp_path / "g.json", dict(doc(), entries=[])))
    cs = checks("fc45-generic", empty)
    assert cs["SB-5"].status == NA and "no GRUB build of TGOS's GRUB list" in cs["SB-5"].detail
    assert cs["K-1"].status != PASS          # K-1 and MB-2 judge the unlisted GRUB, not SB-5


def test_sb5_is_not_counted():
    assert "SB-5" not in VERDICT_CHECKS


@pytest.mark.parametrize("vector", ["fc45-generic", "tgos-0.1.8-protected"])
def test_the_verdict_is_the_same_with_and_without_the_missing_fixes(tmp_path, vector):
    plain = measured.GrubAllowlist.load(write_list(tmp_path / "g.json", without_flaws(doc())))
    a, b = checks(vector), checks(vector, plain)
    assert a["SB-5"].status == WARN and b["SB-5"].status == PASS
    va, vb = eac_v2_verdict(list(a.values())), eac_v2_verdict(list(b.values()))
    assert va == vb
    assert {k: (c.status, c.detail) for k, c in a.items() if k != "SB-5"} == \
           {k: (c.status, c.detail) for k, c in b.items() if k != "SB-5"}


def test_sb5_names_at_most_three_advisories_and_lists_at_most_twenty_cves(tmp_path):
    d = doc()
    entry(GRUB_81, d)["lacks_fixes"] = [GOOD | {"advisory": f"X-{i}", "cves": [f"CVE-2026-{20000 + i * 100 + j}"
                                                                               for j in range(30)]} for i in range(5)]
    c = checks("fc45-generic", measured.GrubAllowlist.load(write_list(tmp_path / "g.json", d)))["SB-5"]
    assert c.status == WARN and "150 CVE(s) in all" in c.detail and "and 2 more advisories" in c.detail
    assert "X-3" not in c.detail and len(c.evidence["lacks_fixes"]) == 5 and c.evidence["advisory_count"] == 5
    assert all(len(f["cves"]) == 20 and f["cve_count"] == 30 for f in c.evidence["lacks_fixes"])


def test_sb5_evidence_lists_at_most_eight_advisories(tmp_path):
    """Review RG81-5: many drop-ins cannot make a result large."""
    d = doc()
    entry(GRUB_81, d)["lacks_fixes"] = [GOOD | {"advisory": f"X-{i}"} for i in range(FLAW_MAX)]
    c = checks("fc45-generic", measured.GrubAllowlist.load(write_list(tmp_path / "g.json", d)))["SB-5"]
    assert len(c.evidence["lacks_fixes"]) == 8 and c.evidence["advisory_count"] == FLAW_MAX


def test_sb5_remediation_does_not_promise_an_update_that_does_not_exist_yet(tmp_path):
    """Review RG81-4: on 2026-12-22 no TGOS version carried GRUB 2.12-84. Since 0.1.10 does, the published list names a day to be ready by."""
    c = checks("tgos-0.1.8-protected", measured.GrubAllowlist.load(write_list(tmp_path / "g.json", doc())))["SB-5"]
    assert c.remediation.startswith("Nothing is needed for the verdict") and "Once an update" in c.remediation
    assert "2.12-84.fc45" in c.remediation
    c = checks("tgos-0.1.8-protected")["SB-5"]
    assert c.remediation.startswith("Update before 2027-01-22") and "2.12-84.fc45" in c.remediation


def test_sb5_is_unknown_when_the_log_is_not_bound():
    wk = WellKnownKeys.load()
    mb = measured.interpret(tcg.parse((VECTORS / "fc45-generic" / "eventlog.bin").read_bytes()))
    c = {c.id: c for c in evaluate(mb, STOCK_RUNTIME, wk, EvalContext(mode="local", log_bound=False))}["SB-5"]
    assert c.status == UNKNOWN and c.detail.startswith("UNVERIFIED"), c.detail


def test_the_dashboard_shows_sb5_with_the_boot_checks():
    group = next(g for g in dash.GROUPS if g[0] == "boot")
    assert "SB-5" in group[2]


# --- tools/refvalues.py grub-lacks-fixes and verify-grub --------------------------------------------------------------
def _mark(rv, path, *digests, fixed_in="2.12-84.fc45", advisory="X-1", monkeypatch=None):
    argv = ["refvalues.py", "grub-lacks-fixes", "--grub-allowlist", str(path), "--advisory", advisory, "--fixed-in",
            fixed_in, "--published", "2026-12-08", "--source", "https://example.org/x-1", "--cve", "CVE-2026-13017"]
    for d in digests:
        argv += ["--digest", d]
    monkeypatch.setattr("sys.argv", argv)
    rv.main()


def test_grub_lacks_fixes_marks_listed_builds(tmp_path, monkeypatch, capsys):
    rv, path = _refvalues(), write_list(tmp_path / "g.json", without_flaws(doc()))
    _mark(rv, path, GRUB_81, GRUB_83.upper(), monkeypatch=monkeypatch)
    d = json.loads(path.read_text())
    assert [f["advisory"] for f in entry(GRUB_81, d)["lacks_fixes"]] == ["X-1"]
    assert [f["advisory"] for f in entry(GRUB_83, d)["lacks_fixes"]] == ["X-1"] and "lacks_fixes" not in entry(GRUB_84, d)
    assert "2 GRUB build(s) marked" in capsys.readouterr().out
    _mark(rv, path, GRUB_81, monkeypatch=monkeypatch)          # the same advisory again replaces, never doubles
    assert len(entry(GRUB_81, json.loads(path.read_text()))["lacks_fixes"]) == 1
    assert rv.verify_grub_allowlist(path) == []


@pytest.mark.parametrize("digests,fixed_in,why", [
    (("0" * 64,), "2.12-84.fc45", "not in"),
    ((GRUB_84,), "2.12-84.fc45", "own version"),
    ((GRUB_83,), "2.12-99.fc45", "no listed grub2-efi-x64 build has version"),
])
def test_grub_lacks_fixes_refuses(tmp_path, monkeypatch, digests, fixed_in, why):
    rv, path = _refvalues(), write_list(tmp_path / "g.json", without_flaws(doc()))
    before = path.read_text()
    with pytest.raises(SystemExit) as stop:
        _mark(rv, path, *digests, fixed_in=fixed_in, monkeypatch=monkeypatch)
    assert why in str(stop.value) and path.read_text() == before


def test_verify_grub_refuses_a_fix_whose_build_lacks_it_too(tmp_path):
    d = doc()
    entry(GRUB_84, d)["lacks_fixes"] = [GOOD | {"advisory": ADVISORY, "fixed_in": "2.12-83.fc45"}]
    entry(GRUB_83, d)["lacks_fixes"].append(GOOD | {"advisory": "X-2", "fixed_in": "2.12-81.fc45"})
    problems = _refvalues().verify_grub_allowlist(write_list(tmp_path / "g.json", d))
    assert any(GRUB_84 in p and "marked as lacking the same fixes" in p for p in problems), problems
    assert not any(GRUB_83 in p and "X-2" in p for p in problems), problems     # 2.12-81 does not lack X-2


def test_add_grub_again_keeps_the_fixes_a_build_lacks(tmp_path, monkeypatch):
    """Review RG81-2: adding a listed build again (same digest, same package) keeps its lacks_fixes."""
    rv, path = _refvalues(), write_list(tmp_path / "g.json", doc())
    e83 = entry(GRUB_83)
    found = {GRUB_83: {"files": e83["files"], "signed": set(e83["signed_under"]),
                       "info": {"objects": e83["core_image_objects"], "sbat": e83["sbat"], "refused_objects": []}}}
    monkeypatch.setattr(rv, "scan_grub", lambda root: found)
    monkeypatch.setattr("sys.argv", ["refvalues.py", "add-grub", str(tmp_path), "--grub-allowlist", str(path),
                                     "--distro", e83["distro"], "--release", e83["release"], "--package", e83["package"],
                                     "--version", e83["version"], "--package-url", e83["package_url"],
                                     "--package-sha256", e83["package_sha256"], "--verified", e83["package_verified"],
                                     "--seen-in", "a second place"])
    rv.main()
    after = entry(GRUB_83, json.loads(path.read_text()))
    assert after["seen_in"] == ["a second place"] and after["lacks_fixes"] == e83["lacks_fixes"]
    assert rv.verify_grub_allowlist(path) == []


def test_fixed_in_must_name_a_build_of_the_same_package(tmp_path):
    d = doc()
    other = copy.deepcopy(entry(GRUB_84, d)) | {"package": "grub2-efi-x64-cc", "version": "2.12-99.fc45",
                                                "authenticode_sha256": "1" * 64}
    d["entries"].append(other)
    entry(GRUB_83, d)["lacks_fixes"][0]["fixed_in"] = "2.12-99.fc45"
    problems = _refvalues().verify_grub_allowlist(write_list(tmp_path / "g.json", d))
    assert any(GRUB_83 in p and "no listed grub2-efi-x64 build has version '2.12-99.fc45'" in p for p in problems), problems


def test_grub_lacks_fixes_refuses_a_list_whose_marks_are_malformed(tmp_path, monkeypatch):
    rv, d = _refvalues(), doc()
    entry(GRUB_83, d)["lacks_fixes"] = ["not an object"]
    path = write_list(tmp_path / "g.json", d)
    with pytest.raises(SystemExit) as stop:
        _mark(rv, path, GRUB_83, monkeypatch=monkeypatch)
    assert "malformed already" in str(stop.value)


def test_verify_grub_refuses_a_malformed_lacks_fixes(tmp_path):
    d = doc()
    entry(GRUB_83, d)["lacks_fixes"] = [GOOD | {"cves": ["CVE-26-1"]}]
    problems = _refvalues().verify_grub_allowlist(write_list(tmp_path / "g.json", d))
    assert any("cves is not a list" in p for p in problems), problems


# --- The real verifier (review RG81-8) --------------------------------------------------------------------------------
from test_bootpath_r4 import vfy  # noqa: E402,F401  (module fixture: SimTPM + the real Verifier)


def test_the_real_verifier_shows_sb5_in_its_signed_result(vfy):  # noqa: F811
    """A verified quote of the genuine 0.1.8 protected boot (GRUB 2.12-83): the signed result holds SB-5's warning and
    the verdict does not count it."""
    import test_ima_seal as S
    from test_bootpath_r4 import runtime
    from tgos.eventlog import ima
    from tgos.evidence import REQUIRED_BOUND_PCRS
    name = "tgos-0.1.8-protected"
    raw = (VECTORS / name / "eventlog.bin").read_bytes()
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(name), S.aggregate(raw))
    pcrs = S.quoted_pcrs(name)
    pcrs.update({p: v for p, v in tcg.parse(raw).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    result = S.appraise(vfy, name, tcg.without_private_data(raw), pcrs, ima_bytes, runtime=runtime(name))
    sb5 = next(c for c in result["checks"] if c["id"] == "SB-5")
    assert sb5["status"] == WARN and "2.12-83.fc45" in sb5["detail"] and ADVISORY in sb5["detail"], sb5
    assert S.state(result) == "met_on_virtual_tpm"
