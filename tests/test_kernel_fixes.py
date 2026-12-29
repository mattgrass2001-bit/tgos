"""K-15 and `tgos verify-result --require-fixes DAYS` (E-662, D-340): a kernel that lacks published repairs is named, and a relying party can refuse it.

UNIT: the genuine start of 0.1.8 (tests/vectors, recorded in a VM), Fedora's own starts, results signed by a test key and by the real Verifier with a simulated TPM. The list's facts are the kernel
project's CVE records of 2026-12-23. FAILS before D-340: there is no K-15 and no such option.
"""
from __future__ import annotations

import copy
import dataclasses
import datetime
import importlib.util
import json
import time
from pathlib import Path

import pytest

import test_ima_seal as S
from test_bootpath_r4 import app, first, vfy  # noqa: F401  (vfy, a module fixture: SimTPM + the real Verifier)
from test_policy import STOCK_RUNTIME
from test_verify_result_require import PIN, _no_config, check, result, run, signed_of, write, write_signed  # noqa: F401
from tgos.eventlog import tcg
from tgos.policy import bootfiles, kernelfixes as kf, measured, refusal
from tgos.policy.checks import NA, PASS, UNKNOWN, VERDICT_CHECKS, WARN, EvalContext, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "tests/vectors"
TGOS, KERNEL = "tgos-0.1.8-protected", "7.3.6-ogc4.1.fc45.x86_64"
READ = datetime.date(2026, 12, 23)

spec = importlib.util.spec_from_file_location("kernel_fixes_tool", ROOT / "tools/kernel-fixes.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def ago(n: int) -> str:
    return (refusal.utc_today() - datetime.timedelta(days=n)).isoformat()


def fix(version="7.3.7", published="2026-11-30", flaws=490) -> dict:
    return {"fixed_in": version, "published": published, "flaws": flaws}


def listing(*lacks: dict, read: str = "2026-12-23", kernel: str = KERNEL) -> dict:
    return {"format": kf.FORMAT, "read": read, "kernels": [{"kernel_version": kernel, "lacks_fixes": list(lacks)}]}


def loaded(tmp_path: Path, data: object) -> kf.KernelFixes:
    path = tmp_path / kf.NAME
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return kf.KernelFixes.load(path)


def appraise(vector: str = TGOS, fixes: kf.KernelFixes | None = None, now: datetime.date = READ, bound: bool = True) -> dict:
    wk = WellKnownKeys.load()
    if fixes is not None:
        wk.kernelfixes = fixes
    mb = measured.interpret(tcg.parse((VECTORS / vector / "eventlog.bin").read_bytes()))
    return {c.id: c for c in evaluate(mb, STOCK_RUNTIME, wk, EvalContext(mode="local", log_bound=bound, today=now))}


# === 1. the list ==============================================================================================================================================
def test_every_kernel_that_a_release_starts_is_in_the_list():
    """A new base's kernel without its line gives "unknown". After a change of base: python3 -I tools/kernel-fixes.py --records RECORDS"""
    listed = kf.KernelFixes.load(kf.DEFAULT_LIST)
    assert not listed.problem and {e.kernel_version for e in bootfiles.BootFilesList.load(bootfiles.DEFAULT_BOOT_FILES).entries} <= set(listed.kernels)
    bases, unread = bootfiles.load_base_kernels()             # D-572: the kernel of a pinned base that no version has had yet
    assert not unread and {k.kernel_version for k in bases} <= set(listed.kernels)


def test_the_list_says_what_the_records_of_its_day_said():
    listed = kf.KernelFixes.load(kf.DEFAULT_LIST)
    assert listed.read >= READ
    first = {name: (lacks[0].fixed_in, str(lacks[0].published)) for name, lacks in listed.kernels.items() if lacks}
    assert first["7.3.9-ogc1.1.fc45.x86_64"] == ("7.3.10", "2026-12-19") and first[KERNEL] == ("7.3.7", "2026-11-30")
    assert all(f.published <= listed.read for lacks in listed.kernels.values() for f in lacks)


GOOD = listing(fix())


@pytest.mark.parametrize("change, why", [
    (lambda d: d.update(format="tgos-kernel-fixes-2"), "not a"), (lambda d: d.update(kernels={}), "not a"), (lambda d: d.pop("read"), "YYYY-MM-DD"), (lambda d: d.update(read="2026-02-30"), ""),
    (lambda d: d.update(read="20261223"), "YYYY-MM-DD"), (lambda d: d["kernels"].append(d["kernels"][0]), "name of its own"), (lambda d: d["kernels"].append("x"), "name of its own"),
    (lambda d: d["kernels"][0].update(kernel_version="a b"), "name of its own"), (lambda d: d["kernels"][0].pop("lacks_fixes"), "lacks_fixes"), (lambda d: d["kernels"][0]["lacks_fixes"].append(None), "version"),
    (lambda d: d["kernels"][0]["lacks_fixes"][0].update(fixed_in="7.4-rc1"), "version"), (lambda d: d["kernels"][0]["lacks_fixes"][0].update(published=1), "YYYY-MM-DD"),
    (lambda d: d["kernels"][0]["lacks_fixes"][0].update(flaws=0), "how many"), (lambda d: d["kernels"][0]["lacks_fixes"][0].update(flaws=True), "how many"),
    (lambda d: d["kernels"][0].update(lacks_fixes=[fix()] * (kf.MAX_FIXES + 1)), "at most"), (lambda d: d.update(kernels=[{}] * (kf.MAX_KERNELS + 1)), "more than"),
])
def test_a_list_with_one_bad_line_is_no_list(tmp_path, change, why):
    """A line that is skipped would turn a kernel that lacks repairs into one that lacks none."""
    data = copy.deepcopy(GOOD)
    change(data)
    listed = loaded(tmp_path, data)
    assert listed.problem and why in listed.problem and not listed.kernels and listed.read is None
    c = appraise(fixes=listed)["K-15"]
    assert c.status == UNKNOWN and "cannot be used" in c.detail


@pytest.mark.parametrize("text", ["", "[", "[]", "null", '{"format": 1}', "\ud800".encode("utf-8", "surrogatepass").decode("latin-1"), "[" * 100000])
def test_a_file_that_is_no_list_is_not_trusted(tmp_path, text):
    assert loaded(tmp_path, text).problem and kf.KernelFixes.load(tmp_path / "none").problem == "it is missing"


def test_a_link_to_nothing_is_no_missing_file(tmp_path):
    (tmp_path / "link.json").symlink_to("nothing.json")
    link, missing = (kf.KernelFixes.load(tmp_path / name) for name in ("link.json", "nothing.json"))
    assert (link.label, link.problem) == ("link.json (unreadable)", "it is a link to nothing") and (missing.label, missing.problem) == ("nothing.json (missing)", "it is missing")


def test_a_key_that_stands_twice_makes_no_kernel_whole(tmp_path):
    """D-466: of two values the last one counted, and here it says that nothing is missing."""
    text = json.dumps(GOOD)
    assert not loaded(tmp_path, text).problem and appraise(fixes=loaded(tmp_path, text))["K-15"].status == WARN, "control"
    listed = loaded(tmp_path, text.replace('"lacks_fixes": ', '"lacks_fixes": [], "lacks_fixes": ', 1).replace("]}]}", '], "lacks_fixes": []}]}'))
    assert "duplicate JSON key" in listed.problem and appraise(fixes=listed)["K-15"].status == UNKNOWN


# === 2. K-15 ==================================================================================================================================================
def test_an_outdated_kernel_is_named_with_the_day_since_when(tmp_path):
    c = appraise(fixes=loaded(tmp_path, listing(fix("7.3.8", "2026-12-06", 367), fix())))["K-15"]
    assert (c.status, c.basis, c.requirement) == (WARN, "measured", "TGOS-K-15")
    assert KERNEL in c.detail and "the first came out with Linux 7.3.7 on 2026-11-30" in c.detail and "1 later version brought more" in c.detail and "857 flaws" in c.detail
    assert "Shown, not counted (D-340)" in c.detail and "taken in early are not seen" in c.detail
    assert [f["fixed_in"] for f in c.evidence["lacks_fixes"]] == ["7.3.7", "7.3.8"] and (c.evidence["fix_count"], c.evidence["flaw_count"], c.evidence["list_read"]) == (2, 857, "2026-12-23")


def test_the_repositorys_own_list_warns_for_0_1_8():
    c = appraise()["K-15"]
    assert c.status == WARN and c.evidence["lacks_fixes"][0]["fixed_in"] == "7.3.7"


@pytest.mark.parametrize("days, status", [(0, PASS), (kf.MAX_AGE, PASS), (kf.MAX_AGE + 1, UNKNOWN), (4000, UNKNOWN), (-1, PASS), (-2, UNKNOWN)])
def test_a_list_that_knows_of_nothing_is_believed_for_a_while(tmp_path, days, status):
    """An old list cannot know the newest repairs, and a list from the future is a wrong clock."""
    c = appraise(fixes=loaded(tmp_path, listing()), now=READ + datetime.timedelta(days=days))["K-15"]
    assert c.status == status and "2026-12-23" in c.detail and c.evidence["fix_count"] == 0
    assert ("clock" in c.detail) == (days == -2)


@pytest.mark.parametrize("lacks, days, overdue", [
    ((fix(published="2026-12-19"),), 26, False), ((fix(published="2026-12-19"),), 27, True), ((fix(published="2026-12-19"), fix("7.4", "2026-12-21", 1)), 27, True),
    ((fix("7.4", "2026-12-21", 1),), 28, False), ((fix("7.4", "2026-12-21", 1),), 29, True), ((), 9, False), ((), 30, False), ((), 31, True), ((fix(),), -1, False), ((fix(),), -2, None), ((), -2, None)])
def test_it_says_whether_the_repairs_are_late(tmp_path, lacks, days, overdue):
    """D-381: 30 days from the first missing repair, or from the list's day when it knows of none. The status is the same on both sides of that day."""
    c = appraise(fixes=loaded(tmp_path, listing(*lacks)), now=READ + datetime.timedelta(days=days))["K-15"]
    assert c.status == (WARN if lacks else UNKNOWN) and c.evidence["overdue"] is overdue


@pytest.mark.parametrize("read, status", [(READ, PASS), (READ - datetime.timedelta(days=15), UNKNOWN)])
def test_a_record_that_proves_nothing_leaves_no_word_about_late_repairs(tmp_path, read, status):
    """The engine takes the answer back when the record of the start does not match the security chip. "Not late" in the evidence would then make a calm line of a real problem, also
    where the answer was "unknown" before, because the list is some days old."""
    listed = loaded(tmp_path, listing(read=read.isoformat()))
    before, after = appraise(fixes=listed)["K-15"], appraise(fixes=listed, bound=False)["K-15"]
    assert before.status == status and before.evidence.get("overdue") is (False if status == UNKNOWN else None)
    assert after.status == UNKNOWN and "overdue" not in after.evidence and after.evidence["fix_count"] == 0


def test_an_old_list_that_knows_of_a_missing_repair_still_warns(tmp_path):
    assert appraise(fixes=loaded(tmp_path, GOOD), now=READ + datetime.timedelta(days=900))["K-15"].status == WARN


def test_only_the_oldest_versions_are_named_and_all_are_counted(tmp_path):
    many = [fix(f"7.3.{n}", f"2026-12-{n:02}", 1) for n in range(30, 9, -1)]
    c = appraise(fixes=loaded(tmp_path, listing(*many)))["K-15"]
    assert [f["fixed_in"] for f in c.evidence["lacks_fixes"]] == [f"7.3.{n}" for n in range(10, 10 + kf.LISTED)] and c.evidence["fix_count"] == 21


def test_a_kernel_that_no_release_started_is_unknown():
    c = appraise("fc45-generic")["K-15"]
    assert c.status == UNKNOWN and "not one of a TGOS release" in c.detail and c.evidence["kernel_version"] is None


def test_a_kernel_the_list_does_not_name_is_unknown(tmp_path):
    c = appraise(fixes=loaded(tmp_path, listing(kernel="7.3.9-ogc1.1.fc45.x86_64")))["K-15"]
    assert c.status == UNKNOWN and f"does not name the kernel {KERNEL}" in c.detail


def test_a_start_without_grub_has_no_kernel_to_look_up():
    assert appraise("fc45-uki")["K-15"].status == NA


def test_an_unbound_log_proves_nothing():
    c = appraise(bound=False)["K-15"]
    assert c.status == UNKNOWN and c.detail.startswith("UNVERIFIED")


def test_the_kernel_is_looked_up_without_tgos_s_mark_too():
    """K-10 asks only on a protected start; which kernel runs matters on every start."""
    log = measured.interpret(tcg.parse((VECTORS / TGOS / "eventlog.bin").read_bytes()))
    wk = WellKnownKeys.load()
    path = measured.tgos_boot_path(log, wk.shims, measured.grub_allowlist_for(wk))
    log.kernel_cmdline = None
    assert kf.kernel_fixes_check(log, path, wk, READ).status == WARN
    log.kernel_loads = 2
    assert kf.kernel_fixes_check(log, path, wk, READ).status == NA


def then_another_kernel(vector: str = TGOS) -> bytes:
    """The log of a start in which GRUB, after it had loaded a published kernel, started another signed one (`chainloader`): one application more in PCR 4."""
    log = (VECTORS / vector / "eventlog.bin").read_bytes()
    last = [e for e in tcg.parse(log).events if e.pcr == 4 and e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][-1]
    return log + app(last.data, "ab" * 32)


@pytest.mark.parametrize("lacks", [(), (fix(),)], ids=["a listed kernel without a flaw", "with one"])
def test_another_kernel_started_after_the_listed_one_makes_it_unknown(tmp_path, lacks):
    """The boot path then ends with a kernel that nobody looked up. FAILS on the first version of K-15: it passed for the listed one."""
    wk = WellKnownKeys.load()
    wk.kernelfixes = loaded(tmp_path, listing(*lacks))
    by = {c.id: c for c in evaluate(measured.interpret(tcg.parse(then_another_kernel())), STOCK_RUNTIME, wk, EvalContext(mode="local", log_bound=True))}
    assert by["MB-2"].status == "fail" and by["K-15"].status == UNKNOWN and "TGOS does not say which kernel runs now" in by["K-15"].detail and "lacks_fixes" not in by["K-15"].evidence


def test_a_digest_that_two_kernels_claim_names_none():
    """Two entries of boot-files.json with one kernel file and two names: one of them is wrong."""
    wk = WellKnownKeys.load()
    listed = bootfiles.boot_files_for(wk)
    entry = next(e for e in listed.entries if e.kernel_version == KERNEL)
    wk.bootfiles = dataclasses.replace(listed, entries=[*listed.entries, dataclasses.replace(entry, kernel_version="7.3.9-ogc1.1.fc45.x86_64")])
    log = measured.interpret(tcg.parse((VECTORS / TGOS / "eventlog.bin").read_bytes()))
    assert kf.kernel_fixes_check(log, measured.tgos_boot_path(log, wk.shims, measured.grub_allowlist_for(wk)), wk, READ).status == UNKNOWN


def test_a_verifier_reads_the_list_beside_its_own_shim_list(tmp_path):
    wk = WellKnownKeys.load()
    wk.shims.source = str(tmp_path / "shim-allowlist.json")
    assert kf.kernel_fixes_for(wk).label == kf.KernelFixes.load(kf.DEFAULT_LIST).label      # it has none of its own
    (tmp_path / kf.NAME).write_text(json.dumps(listing(read="2026-01-02")))
    assert str(kf.kernel_fixes_for(wk).read) == "2026-01-02"


def test_eight_days_are_the_limit_that_the_documents_name():
    """The documents say that a newer Linux with repairs came out every four to eight days from 7.3.3 to 7.3.11 (2026-12-23)."""
    days = sorted({f.published for lacks in kf.KernelFixes.load(kf.DEFAULT_LIST).kernels.values() for f in lacks if f.fixed_in.startswith("7.3.") and str(f.published) <= "2026-12-23"})
    assert max((b - a).days for a, b in zip(days, days[1:])) <= kf.MAX_AGE == 8
    assert all("older than eight days" in (ROOT / name).read_text() for name in ("docs/attestation-protocol.md", "docs/decisions.md", "data/reference/README.md"))


def test_k15_does_not_count(tmp_path):
    assert "K-15" not in VERDICT_CHECKS
    a, b = appraise(fixes=loaded(tmp_path, GOOD)), appraise(fixes=loaded(tmp_path, listing()))
    assert (a["K-15"].status, b["K-15"].status) == (WARN, PASS)
    assert {k: (c.status, c.detail) for k, c in a.items() if k != "K-15"} == {k: (c.status, c.detail) for k, c in b.items() if k != "K-15"}
    assert eac_v2_verdict(list(a.values())) == eac_v2_verdict(list(b.values()))


def test_an_older_version_is_judged_by_the_newest_installed_list(tmp_path, monkeypatch):
    """On a PC that went back to an older version, the newer one's list is still on the disk and knows more."""
    own = tmp_path / "own"
    own.mkdir()
    (own / "boot-files.json").write_text("{}")
    (own / kf.NAME).write_text(json.dumps(listing(read="2026-12-01")))
    deploy = tmp_path / "ostree/deploy"
    for name, data in (("newer", listing(fix(), read="2026-12-20")), ("older", listing(read="2026-11-01")), ("newest", listing(read="2026-12-22", kernel="7.3.9-ogc1.1.fc45.x86_64")), ("broken", {"read": "2027-01-01"})):
        folder = deploy / "default/deploy" / name / Path(bootfiles.DEPLOYMENT_BOOT_FILES).parent
        folder.mkdir(parents=True)
        (folder / "boot-files.json").write_text("{}")
        (folder / kf.NAME).write_text(json.dumps(data))
    booted = tmp_path / "booted"
    booted.touch()
    monkeypatch.setattr(kf, "DEFAULT_LIST", own / kf.NAME)
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", deploy)
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path / "not there")
    wk = WellKnownKeys.load()
    wk.shims.source = ""
    assert str(kf.kernel_fixes_for(wk).read) == "2026-12-01"               # a verifier elsewhere: its own list only
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", booted)
    assert str(kf.kernel_fixes_for(wk, KERNEL).read) == "2026-12-20" and kf.kernel_fixes_for(wk, KERNEL).kernels[KERNEL]
    assert str(kf.kernel_fixes_for(wk).read) == "2026-12-22" == str(kf.kernel_fixes_for(wk, "7.3.5").read)      # no list names it: the newest
    log = measured.interpret(tcg.parse((VECTORS / TGOS / "eventlog.bin").read_bytes()))
    c = kf.kernel_fixes_check(log, measured.tgos_boot_path(log, wk.shims, measured.grub_allowlist_for(wk)), wk, READ)
    assert c.status == WARN and c.evidence["list_read"] == "2026-12-20"


DAMAGED = {"a key twice": lambda p: p.write_text(json.dumps(listing(fix(), read="2026-12-22")).replace('"lacks_fixes": ', '"lacks_fixes": [], "lacks_fixes": ')),
           "half a file": lambda p: p.write_text(json.dumps(listing(fix()))[:-9]), "nothing": lambda p: p.write_text(""),
           "a link to nothing": lambda p: p.symlink_to("nothing.json"), "a folder": lambda p: p.mkdir()}


@pytest.mark.parametrize("what", [None, "missing", *DAMAGED])
@pytest.mark.parametrize("lacks", [(), (fix(),)], ids=["whole", "outdated"])
def test_a_newer_versions_list_that_cannot_be_read_does_not_lose_to_an_older_one(tmp_path, monkeypatch, capsys, lacks, what):
    """D-466: the older list knows no missing repair and K-15 passed, although the newer one, which is there, may name one."""
    own, other = tmp_path / "own", tmp_path / "ostree/deploy/default/deploy/newer" / Path(bootfiles.DEPLOYMENT_BOOT_FILES).parent
    for folder in (own, other):
        folder.mkdir(parents=True)
        (folder / "boot-files.json").write_text("{}")
    (own / kf.NAME).write_text(json.dumps(listing(*lacks, read="2026-12-20")))
    if what in DAMAGED:
        DAMAGED[what](other / kf.NAME)
    elif what is None:
        (other / kf.NAME).write_text(json.dumps(listing(*lacks, read="2026-12-21")))
    (tmp_path / "booted").touch()
    for where, name, value in ((kf, "DEFAULT_LIST", own / kf.NAME), (bootfiles, "OSTREE_DEPLOY_ROOT", tmp_path / "ostree/deploy"), (bootfiles, "OSTREE_BOOTED", tmp_path / "booted")):
        monkeypatch.setattr(where, name, value)
    wk = WellKnownKeys.load()
    wk.shims.source = ""
    log = measured.interpret(tcg.parse((VECTORS / TGOS / "eventlog.bin").read_bytes()))
    c = kf.kernel_fixes_check(log, measured.tgos_boot_path(log, wk.shims, measured.grub_allowlist_for(wk)), wk, READ)
    damaged = what in DAMAGED
    assert c.status == (WARN if lacks else UNKNOWN if damaged else PASS) and c.evidence["fix_count"] == len(lacks)
    assert ("cannot be read (the one of the installed version newer: " in c.detail and "may know of more" in c.detail) == damaged == bool(c.evidence.get("lists_unread")), c.detail
    assert "on this PC" not in c.detail + c.remediation or not damaged, "a verifier says it of its own lists"
    assert "overdue" not in c.evidence or lacks or not damaged, "--require-fixes takes that for a list that is only old"
    signed = {**check("K-15", c.status, "measured"), "evidence": json.loads(json.dumps(c.evidence))}
    code, out = ask(tmp_path, capsys, signed, sb5(), days="9999")
    assert code == (1 if damaged else 0) and (not damaged or "K-15" in out), out


# === 3. verify-result --require-fixes =========================================================================================================================
def k15(*lacks: dict, read: str | None = None, status: str | None = None, basis: str = "measured", **evidence) -> dict:
    c = check("K-15", status or ("warn" if lacks else "pass"), basis)
    c["evidence"] = {"list_read": read or ago(0), "lacks_fixes": list(lacks[:kf.LISTED]), "fix_count": len(lacks), **evidence}
    return c


def sb5(*published: str, status: str | None = None, basis: str = "measured", **evidence) -> dict:
    c = check("SB-5", status or ("warn" if published else "pass"), basis)
    c["evidence"] = {"lacks_fixes": [{"advisory": "A", "fixed_in": "grub2-2.12-84.fc45", "published": p} for p in published[:kf.LISTED]], "advisory_count": len(published), **evidence}
    return c


def ask(tmp_path, capsys, *checks: dict, days: str = "30", more=()) -> tuple[int, str]:
    return run(capsys, write(tmp_path, result(checks=list(checks))), *PIN, "--require-fixes", days, *more)


def test_a_kernel_and_a_grub_with_every_old_repair_satisfy_it(tmp_path, capsys):
    code, out = ask(tmp_path, capsys, k15(), sb5())
    assert code == 0 and "required: every repair of the kernel and the boot loader that the verifier's lists know and that is older than 30 days (K-15, SB-5)" in out, out


@pytest.mark.parametrize("days, age, code", [("30", 30, 0), ("30", 31, 1), ("0", 0, 0), ("0", 1, 1), ("7", 8, 1), ("9999", 4000, 0)])
def test_a_missing_repair_is_refused_once_it_is_old_enough(tmp_path, capsys, days, age, code):
    got, out = ask(tmp_path, capsys, k15(fix("7.3.10", ago(age))), sb5(), days=days)
    assert got == code, out
    assert code == 0 or f"the kernel lacks repairs that came out on {ago(age)} with 7.3.10, more than" in out
    got, out = ask(tmp_path, capsys, k15(), sb5(ago(age)), days=days)
    assert got == code and (code == 0 or "the boot loader lacks repairs" in out), out


def test_the_oldest_missing_repair_decides(tmp_path, capsys):
    code, out = ask(tmp_path, capsys, k15(fix("7.3.10", ago(3)), fix("7.3.7", ago(40)), fix("7.3.8", ago(35))), sb5())
    assert code == 1 and "with 7.3.7, more than 30 days ago (K-15)" in out, out


@pytest.mark.parametrize("read, code", [(30, 0), (31, 1), (-1, 0), (-2, 1)])
def test_a_list_older_than_the_limit_cannot_show_it(tmp_path, capsys, read, code):
    """K-15 itself says `unknown` after eight days when it knows of no missing repair; here the relying party's own limit counts, as it does with a missing one."""
    for one in (k15(read=ago(read)), k15(read=ago(read), status="unknown", overdue=False), k15(fix("7.3.10", ago(3)), read=ago(read))):
        got, out = ask(tmp_path, capsys, one, sb5())
        assert got == code and (code == 0 or "the verifier's list of kernel repairs is of" in out), out


@pytest.mark.parametrize("checks, said", [
    ([sb5()], "K-15 is in the result 0 times"), ([k15()], "SB-5 is in the result 0 times"), ([k15(), k15(), sb5()], "K-15 is in the result 2 times"),
    ([k15(status="unknown"), sb5()], "K-15 is 'unknown'"), ([k15(status="unknown", fix_count=None, overdue=False), sb5()], "K-15 is 'unknown'"), ([{**k15(status="unknown"), "evidence": None}, sb5()], "K-15 is 'unknown'"), ([k15(fix(), status="unknown"), sb5()], "K-15 is 'unknown'"),
    ([k15(), {**k15(status="unknown"), "id": "SB-5"}], "SB-5 is 'unknown'"), ([k15(status="n/a"), sb5()], "K-15 is 'n/a'"), ([k15(status="fail"), sb5()], "'fail'"), ([k15(), sb5(status="n/a")], "SB-5 is 'n/a'"),
    ([k15(status=["pass"]), sb5()], "which repairs the kernel lacks is not known"), ([k15(basis="attester-reported"), sb5()], "the TPM does not bind"), ([k15(), sb5(basis="runtime")], "the TPM does not bind"),
    ([k15(basis=["measured"]), sb5()], "the TPM does not bind"), ([k15(evidence=None, fix_count=None), sb5()], "does not say which"), ([k15(fix_count=1), sb5()], "does not say which"),
    ([k15(fix_count=False), sb5()], "does not say which"), ([k15(fix_count=-1), sb5()], "does not say which"), ([k15(lacks_fixes="none"), sb5()], "does not say which"),
    ([k15({"fixed_in": "7.3.10"}), sb5()], "YYYY-MM-DD"), ([k15({"published": "2026-12-19"}), sb5()], "without its version"), ([k15(fix(published="yesterday")), sb5()], "YYYY-MM-DD"), ([k15("7.3.10"), sb5()], "without its version"),
    ([k15(list_read=None), sb5()], "YYYY-MM-DD"), ([k15(), sb5(lacks_fixes_unread_in=["x"])], "could not read"), ([k15(fix(published=ago(1)), lists_unread=["x"]), sb5()], "K-15 names a list of repairs that the verifier could not read"), ([k15(), sb5(*[ago(0)] * 9)], "names only 8 of 9"),
])
def test_anything_that_does_not_show_it_is_refused(tmp_path, capsys, checks, said):
    code, out = ask(tmp_path, capsys, *checks)
    assert code == 1 and said in out, out


def test_a_check_without_evidence_is_refused(tmp_path, capsys):
    for evidence in (None, [], "x", {}):
        code, out = ask(tmp_path, capsys, {**k15(), "evidence": evidence}, {**sb5(), "evidence": evidence})
        assert code == 1 and "K-15 does not say which" in out and "SB-5 does not say which" in out, out


@pytest.mark.parametrize("days", ["", "-1", "1.5", "abc", "030", "10000", " 30", "３0"])
def test_a_limit_that_is_no_number_of_days_is_the_callers_mistake(tmp_path, capsys, days):
    code, out = run(capsys, write(tmp_path, result(checks=[k15(), sb5()])), *PIN, f"--require-fixes={days}")
    assert code == 2 and "is not a number of days" in out, out


def test_it_says_when_nobody_asked_for_the_tpm(tmp_path, capsys):
    path = write(tmp_path, result("met_on_virtual_tpm", "virtual", checks=[k15(), sb5()]))
    code, out = run(capsys, path, *PIN, "--require-fixes", "0")
    assert code == 0 and "hardware_trust is 'virtual', and --require-fixes does not ask for the TPM" in out, out
    assert run(capsys, path, *PIN, "--require-fixes", "30", "--require-met")[0] == 1


def test_the_real_verifiers_result(vfy, tmp_path, capsys, monkeypatch):  # noqa: F811
    """A verified quote of the genuine protected start of 0.1.8: the signed result names what its kernel and its GRUB lack, the verdict does not count it, and the relying party's limit decides."""
    lists = {"now": loaded(tmp_path, listing(fix("7.3.7", "2026-11-30"), fix("7.3.10", "2026-12-19")))}
    monkeypatch.setattr(kf, "kernel_fixes_for", lambda wk, kernel="": lists["now"])
    signed = signed_of(vfy, TGOS)
    c = next(c for c in signed["result"]["checks"] if c["id"] == "K-15")
    assert c["status"] == WARN and c["evidence"]["kernel_version"] == KERNEL and S.state(signed["result"]) == "met_on_virtual_tpm"
    path, pin = write_signed(tmp_path, signed, "protected"), ["--public-key", vfy[1].public_key_b64]
    code, out = run(capsys, path, *pin, "--require-fixes", "7")
    assert code == 1 and "the kernel lacks repairs that came out on 2026-11-30 with 7.3.7" in out and "the boot loader lacks repairs" in out, out
    assert run(capsys, path, *pin, "--require-fixes", "60")[0] == 0
    lists["now"] = loaded(tmp_path, listing(read="2026-12-13"))                # ten days old, and it knows of nothing that is missing
    signed = signed_of(vfy, TGOS)
    assert next(c for c in signed["result"]["checks"] if c["id"] == "K-15")["status"] == UNKNOWN
    path = write_signed(tmp_path, signed, "old-list")
    assert run(capsys, path, *pin, "--require-fixes", "60")[0] == 0
    code, out = run(capsys, path, *pin, "--require-fixes", "9")
    assert code == 1 and "the verifier's list of kernel repairs is of 2026-12-13, older than 9 days" in out, out


# === 4. the tool that writes the list =========================================================================================================================
def record(first: str, *repaired: str) -> dict:
    """A CVE record in the kernel project's form: affected since FIRST, repaired in the versions named (each to the end of its series; the last one for good)."""
    versions = [{"version": first, "status": "affected"}, {"version": "0", "lessThan": first, "status": "unaffected", "versionType": "semver"}]
    for v in repaired:
        series = v.rsplit(".", 1)[0] + ".*" if v.count(".") == 2 else "*"
        versions.append({"version": v, "lessThanOrEqual": series, "status": "unaffected", "versionType": "semver" if series != "*" else "original_commit_for_fix"})
    return {"containers": {"cna": {"affected": [{"defaultStatus": "affected", "versions": versions}]}}}


def test_the_real_verifier_with_another_kernel_behind_the_listed_one(vfy, tmp_path, capsys, monkeypatch):  # noqa: F811
    """The signed result of that start is refused, however old a repair may be."""
    vectors = tmp_path / "vectors"
    (vectors / TGOS).mkdir(parents=True)
    (vectors / TGOS / "eventlog.bin").write_bytes(then_another_kernel())
    import test_verify_result_require as V
    monkeypatch.setattr(V, "VEC", vectors)
    signed = signed_of(vfy, TGOS)
    assert next(c for c in signed["result"]["checks"] if c["id"] == "K-15")["status"] == UNKNOWN
    code, out = run(capsys, write_signed(tmp_path, signed, "chained"), "--public-key", vfy[1].public_key_b64, "--require-fixes", "9999")
    assert code == 1 and "K-15 is 'unknown': which repairs the kernel lacks is not known" in out, out


DAYS = {(7, 2, 4): datetime.date(2026, 11, 1), (7, 3, 9): datetime.date(2026, 12, 14), (7, 3, 10): datetime.date(2026, 12, 19), (7, 4): datetime.date(2026, 12, 21), (7, 3, 11): datetime.date(2026, 12, 23)}


@pytest.mark.parametrize("record_, first", [(record("7.1", "7.3.10", "7.4"), (7, 3, 10)), (record("7.1", "7.3.11", "7.4"), (7, 4)), (record("7.1", "7.3.11"), (7, 3, 11)), (record("7.1", "7.5-rc1"), None),
                                            (record("7.1", "7.2.4", "7.4"), (7, 4))])
def test_a_flaw_counts_for_the_first_version_that_repairs_it(record_, first):
    assert tool.first_repair(record_, (7, 3, 9), DAYS) == first


def test_a_record_may_name_only_where_the_flaw_ends():
    """As CVE-2026-157687 does: affected from 7.3.6 to below 7.3.10, and no line that says what is repaired."""
    only = {"containers": {"cna": {"affected": [{"defaultStatus": "unaffected", "versions": [{"version": "7.3.6", "lessThan": "7.3.10", "status": "affected", "versionType": "semver"}]}]}}}
    assert tool.first_repair(only, (7, 3, 9), DAYS) == (7, 3, 10)
    assert dict(tool.lacks([only], (7, 3, 9), DAYS)[0]) == {(7, 3, 10): 1} and not tool.lacks([only], (7, 3, 10), DAYS)[0]


def test_a_version_that_is_repaired_in_one_file_only_does_not_count():
    """A record can name several products; the flaw is repaired where none of them says "affected" anymore."""
    both = record("7.1", "7.3.10", "7.4")
    both["containers"]["cna"]["affected"] += record("7.1", "7.3.11", "7.4")["containers"]["cna"]["affected"]
    assert tool.first_repair(both, (7, 3, 9), DAYS) == (7, 4)


def test_a_flaw_without_a_repair_is_counted_apart():
    """A list that asks for a repair that does not exist would refuse every PC."""
    count, open_ = tool.lacks([record("7.1", "7.3.10", "7.4"), record("7.1", "7.3.10", "7.4"), record("7.1"), record("7.1", "7.3.9", "7.4"), record("7.4")], (7, 3, 9), DAYS)
    assert dict(count) == {(7, 3, 10): 2} and open_ == 1


@pytest.mark.parametrize("names", [("7.3.12", "7.4"), ("7.3.12",), ("7.3.10", "7.5")])
def test_pages_that_are_older_than_the_records_are_refused(names):
    """A repair in a version that kernel.org's page does not have yet was "not repaired" before, and the kernel's line stayed empty."""
    with pytest.raises(ValueError, match="do not name Linux 7.(3.12|5), which the CVE records name"):
        tool.lacks([record("7.1", *names)], (7, 3, 9), DAYS)


def test_the_first_version_of_a_series_has_two_numbers_on_kernel_org():
    built, _ = tool.build([record("7.1", "7.3.11", "7.4.1", "7.5")], ["7.4.0-ogc1.1.fc45.x86_64"], DAYS | {(7, 4, 1): datetime.date(2026, 12, 29), (7, 5): datetime.date(2027, 2, 20)}, READ, "c")
    assert built["kernels"][0]["lacks_fixes"] == [{"fixed_in": "7.4.1", "published": "2026-12-29", "flaws": 1}]


PAGE = """<a href="ChangeLog-7.4">ChangeLog-7.4</a>                                        21-Dec-2026 01:05    12M
<a href="ChangeLog-7.3.10">ChangeLog-7.3.10</a>                                   19-Dec-2026 13:05     2M
<a href="ChangeLog-7.3.10.sign">ChangeLog-7.3.10.sign</a>                         19-Dec-2026 13:05    989
<a href="ChangeLog-7.3.9">ChangeLog-7.3.9</a>                                    14-Dec-2026 10:35    968K
<a href="patch-7.3.9.xz">patch-7.3.9.xz</a>                                     13-Dec-2026 10:35    968K
"""


def test_the_days_come_from_the_change_logs():
    assert tool.release_days(PAGE) == {(7, 4): datetime.date(2026, 12, 21), (7, 3, 9): datetime.date(2026, 12, 14), (7, 3, 10): datetime.date(2026, 12, 19)}


def written(tmp_path, records, monkeypatch, page=PAGE, *words):
    import subprocess
    folder = tmp_path / "records/cve/published/2026"
    folder.mkdir(parents=True)
    for n, r in enumerate(records):
        (folder / f"CVE-2026-{n}.json").write_text(json.dumps(r))
    env = {"GIT_COMMITTER_DATE": "2026-12-22T23:30:00-0500", "GIT_AUTHOR_DATE": "2026-12-22T23:30:00-0500", "GIT_CONFIG_GLOBAL": "/dev/null", "PATH": "/usr/bin:/bin"}
    for command in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x", "--allow-empty"]):
        subprocess.run(["git", "-C", tmp_path / "records", *command], check=True, env=env)
    (tmp_path / "v7.x.html").write_text(page)
    (tmp_path / "boot-files.json").write_text(json.dumps({"entries": [{"kernel_version": "7.3.9-ogc1.1.fc45.x86_64"}] * 2}))
    monkeypatch.setattr(tool, "BOOT_FILES", tmp_path / "boot-files.json")
    out = tmp_path / "out.json"
    return tool.main(["--records", str(tmp_path / "records"), "--releases", str(tmp_path), "--out", str(out), *words]), out


@pytest.fixture
def new_york(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_the_tool_writes_a_list_that_k15_reads(tmp_path, monkeypatch, capsys, new_york):
    code, out = written(tmp_path, [record("7.1", "7.3.10", "7.4")], monkeypatch)
    listed = kf.KernelFixes.load(out)
    assert code == 0 and str(listed.read) == "2026-12-23"                                    # the records' day in UTC, not the day of the run
    assert listed.kernels == {"7.3.9-ogc1.1.fc45.x86_64": (kf.Fixes("7.3.10", datetime.date(2026, 12, 19), 1),)}
    assert "1 flaws repaired since, first in Linux 7.3.10 of 2026-12-19" in capsys.readouterr().err


BASE_KERNEL = {"image": "tgos", "kernel_version": "7.3.10-ogc1.1.fc45.x86_64", "base": "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64,
               "vmlinuz_sha256": "aa" * 32, "vmlinuz_authenticode_sha256": "bb" * 32, "vmlinuz_size": 1}


def test_the_tool_counts_for_the_kernel_of_a_new_base_too(tmp_path, monkeypatch):
    """D-572. The kernel of a pinned base stands in base-kernels.json until a version with it is published. A developer build starts it
    before that, and its K-15 is to have an answer."""
    (tmp_path / "base-kernels.json").write_text(json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL]}))
    code, out = written(tmp_path, [record("7.1", "7.3.10", "7.4")], monkeypatch)
    assert code == 0 and kf.KernelFixes.load(out).kernels == {"7.3.9-ogc1.1.fc45.x86_64": (kf.Fixes("7.3.10", datetime.date(2026, 12, 19), 1),),
                                                              "7.3.10-ogc1.1.fc45.x86_64": ()}


def test_the_tool_writes_nothing_when_the_kernels_of_the_bases_cannot_be_read(tmp_path, monkeypatch, capsys):
    (tmp_path / "base-kernels.json").write_text(json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, initrd=[])]}))
    code, out = written(tmp_path, [record("7.1", "7.3.10", "7.4")], monkeypatch)
    assert code == 2 and not out.exists() and "kernel-fixes: base-kernels.json" in capsys.readouterr().err


@pytest.mark.parametrize("records, page", [([], PAGE), ([record("7.1", "7.4")], "<html>moved</html>")])
def test_the_tool_writes_nothing_from_nothing(tmp_path, monkeypatch, capsys, records, page):
    code, out = written(tmp_path, records, monkeypatch, page)
    assert code == 2 and not out.exists() and "kernel-fixes:" in capsys.readouterr().err


@pytest.mark.parametrize("status, code", [(404, 0), (503, 2)])
def test_only_a_page_that_is_not_there_yet_may_be_missing(tmp_path, monkeypatch, capsys, status, code):
    """The series 8.x has no page before its first version. A server that is busy says nothing about that."""
    import io

    def page(url, timeout):
        if url.endswith("v7.x/"):
            return io.BytesIO(PAGE.encode())
        raise tool.urllib.error.HTTPError(url, status, "no", {}, None)
    monkeypatch.setattr(tool.urllib.request, "urlopen", page)
    real = tool.argparse.ArgumentParser.parse_args
    monkeypatch.setattr(tool.argparse.ArgumentParser, "parse_args", lambda self, argv: tool.argparse.Namespace(**{**vars(real(self, argv)), "releases": None}))
    assert written(tmp_path, [record("7.1", "7.3.10", "7.4")], monkeypatch)[0] == code


def test_the_tool_keeps_the_old_list_when_the_new_one_cannot_be_read_again(tmp_path, monkeypatch, capsys):
    (tmp_path / "out.json").write_text("the old one")
    monkeypatch.setattr(tool, "FORMAT", "another form")
    code, out = written(tmp_path, [record("7.1", "7.3.10", "7.4")], monkeypatch)
    assert code == 2 and out.read_text() == "the old one" and "cannot be read again" in capsys.readouterr().err and not list(tmp_path.glob("*.new"))
