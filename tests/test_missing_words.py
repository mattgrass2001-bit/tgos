"""A start in Protected Gaming Mode that lacks one of the kernel parameters of its own version is never shown as fully protected (KI-552, D-472).

Before, four of the words of data/protected-kargs.conf could be missing and nothing changed: `tgos status`, `tgos mode status`, the dashboard and a verifier's
result all looked as with the word. Now PM-1 names it. The base start is the genuine Fedora GRUB boot of tests/vectors with TGOS's words (test_deployment_pin.appraise),
so everything here is UNIT.
"""
from __future__ import annotations

import importlib.util
import json
import re
import types
from pathlib import Path

import pytest

import test_cmdline_semantics as cs
import test_dashboard_simple as D
import test_deployment_pin as T
import test_settings as SET
from tgos import bootentries as be, mode
from tgos.dashboard import plain, simple as S
from tgos.policy import baseline, bootfiles, checks as C, cmdline
from tgos.status import collectors

REPO = Path(__file__).resolve().parents[1]
CONF = REPO / "data/protected-kargs.conf"
WORDS = [w for line in CONF.read_text().splitlines() for w in line.split("#")[0].split()]
NOW = "0.9.0"
KNOWS = hasattr(C.EvalContext, "own_words")            # not in the code before KI-552: there these tests shall fail on what it says, not on the call
FOUR = ["efi=disable_early_pci_dma", "proc_mem.force_override=ptrace", "ima_policy=critical_data", "module_blacklist=ryzen_smu"]     # nothing said that one of these was missing
# The words whose absence shows in another way than PM-1's list, with the reason.
OTHERWISE = {"tgos.mode=protected": "without the mark the start is not in Protected Gaming Mode at all, and PM-1 says that"}
IN_0_1_8 = {"lockdown=integrity", "module.sig_enforce=1", "sysctl.kernel.kexec_load_disabled=1", "intel_iommu=on", "amd_iommu=force_isolation", "iommu.passthrough=0", "iommu.strict=1",
            "efi=disable_early_pci_dma", "lsm=@LSM@", "sysctl.kernel.yama.ptrace_scope=1", "sysctl.kernel.kptr_restrict=1", "sysctl.kernel.dmesg_restrict=1",
            "sysctl.kernel.unprivileged_bpf_disabled=1", "sysctl.kernel.perf_event_paranoid=2", "tgos.mode=protected"}
IN_0_1_9 = IN_0_1_8 | {"systemd.import_credentials=no", "ima_policy=critical_data"}
HAD = {"0.1.6": IN_0_1_8, "0.1.7": IN_0_1_8, "0.1.8": IN_0_1_8, "0.1.9": IN_0_1_9, "0.1.10": IN_0_1_9, NOW: set(WORDS)}      # data/protected-kargs.conf at each release's tag


def on_line(word: str) -> str:
    return next(w for w in cs.PROTECTED if w.startswith("lsm=")) if word == "lsm=@LSM@" else word


def start(words, where: str, release=NOW, spelled={}, **k):
    """The checks and the verdict of a start with `words`: on the PC itself, which reads its own version's list, or at a verifier, which knows the release by K-10.
    `spelled`: what stands on the line in place of a word."""
    releases = [release] if isinstance(release, str) else release
    own = {"own_words": [on_line(w) for w in WORDS if w in HAD[release]]} if where == "local" and KNOWS else {}
    initrd = {"pins": True, "words": SET.words(), "entry": {"records_state": True}} if NOW in releases else {"pins": False, "entry": {}}       # what it recorded, as in that release
    initrd["entry"]["releases"] = tuple(releases)
    return T.appraise(cs.STOCK_ARGV + [spelled.get(w, on_line(w)) for w in WORDS if w in words], where, **(initrd | own | k))


def texts(c) -> dict:
    return {i: (x.status, x.detail, x.remediation) for i, x in c.items()}


@pytest.mark.parametrize("where", ["local", "remote"])
@pytest.mark.parametrize("word", WORDS)
def test_every_word_that_is_missing_is_named(word, where):
    full, best = start(WORDS, where)
    assert full["PM-1"].status == C.PASS and best["state"] == "met" and full["PM-1"].detail == "Measured boot entry marker tgos.mode=protected."
    c, v = start([w for w in WORDS if w != word], where)
    assert texts(c) != texts(full) and c["PM-1"].status == C.WARN
    if word in OTHERWISE:
        assert "marker tgos.mode=None" in c["PM-1"].detail and "ujust tgos-restore-parameters" in c["PM-1"].remediation
        return
    name = "lsm=" if where == "remote" and word.startswith("lsm=") else on_line(word)       # the verifier doesn't know the value: it is the kernel's own list
    assert c["PM-1"].evidence == {"mode": "protected", "missing": [name]}
    assert f"lacks 1 of the kernel parameters that its version starts with: {name}. So it is not fully protected." in c["PM-1"].detail
    assert "run ujust tgos-restore-parameters" in c["PM-1"].remediation and c["PM-1"].remediation.endswith("then restart.")
    assert ("--append-if-missing=" in c["PM-1"].remediation) == (name != "lsm=")
    counts = [i for i in C.VERDICT_CHECKS if c[i].status not in (C.PASS, C.NA)]                # shown; counted only where a check of its own asks
    assert v["state"] == ("not_met" if counts else "met") and "PM-1" not in C.VERDICT_CHECKS
    assert not set(FOUR) & {word} or [i for i in full if c[i].status != full[i].status] == ["PM-1"]


def test_the_written_list_and_the_first_releases_are_complete():
    assert set(OTHERWISE) <= set(WORDS) and set(cmdline.SINCE) == set(WORDS) - IN_0_1_8, "a new word needs its first release in cmdline.SINCE"
    assert {w: next(tuple(map(int, r.split("."))) for r in HAD if w in HAD[r]) for w in cmdline.SINCE} == cmdline.SINCE
    listed = {r for e in json.loads((REPO / "data/reference/boot-files.json").read_text())["entries"] for r in e["releases"]}
    assert all(r in HAD or tuple(map(int, r.split("."))) >= (0, 9, 0) for r in listed), listed
    assert set(FOUR) <= set(plain.SETTINGS) <= set(WORDS)


@pytest.mark.parametrize("where", ["local", "remote"])
@pytest.mark.parametrize("release", HAD)
def test_a_genuine_start_of_every_release_lacks_nothing(release, where):
    """The versions up to 0.1.10 never had all the words of today. Nothing is missing in their starts, and their result stays what it was."""
    c, v = start(HAD[release], where, release)
    assert c["K-10"].status == C.PASS and c["K-10"].evidence["matched"]["releases"] == [release]
    assert c["PM-1"].status == C.PASS and c["PM-1"].evidence == {"mode": "protected"} and "lacks" not in c["PM-1"].detail and v["state"] == "met"
    c, _ = start(HAD[release] - {"iommu.strict=1"}, where, release)
    assert c["PM-1"].evidence["missing"] == ["iommu.strict=1"]


@pytest.mark.parametrize("releases, missing", [(["0.1.8", NOW], None), ([NOW, "0.1.9"], None), ([NOW, "0.9.1"], ["module_blacklist=ryzen_smu", "proc_mem.force_override=ptrace"]),
                                               (["0.10.0"], ["module_blacklist=ryzen_smu", "proc_mem.force_override=ptrace"])])
def test_of_several_releases_with_the_same_files_the_oldest_counts(releases, missing):
    words = HAD["0.1.10"] if releases != ["0.1.8", NOW] else HAD["0.1.8"]
    c, _ = start(words, "remote", releases)
    assert sorted(c["PM-1"].evidence.get("missing", [])) == (missing or []) and c["PM-1"].status == (C.WARN if missing else C.PASS)


@pytest.mark.parametrize("case", ["a developer build", "one of them", "not listed", "local, no list"])
def test_where_nobody_knows_the_version_it_says_so_and_accuses_nobody(case, monkeypatch):
    if case == "local, no list":
        c, _ = start(HAD["0.1.8"], "local", own_words=None)
    elif case == "not listed":
        monkeypatch.setattr(T, "pinning_initrds", lambda pins, **_: bootfiles.BootFilesList([], "an empty list (test only)"))
        monkeypatch.setattr(bootfiles, "boot_files_for", lambda wk: wk.bootfiles)
        c, v = start(HAD["0.1.8"], "remote")
        assert c["K-10"].status != C.PASS and v["state"] == "not_met"
    else:
        c, _ = start(HAD["0.1.8"], "remote", ["image build 2026-12-24"] + ([NOW] if case == "one of them" else []))
    assert c["PM-1"].status == C.PASS and "missing" not in c["PM-1"].evidence
    assert "is not known here: " + ("the running version's list could not be read." if case == "local, no list" else "K-10 names no release.") in c["PM-1"].detail


def test_a_kernel_that_k_10_does_not_accept_names_no_release():
    line = cmdline.parse("rw tgos.mode=protected")
    named = {"matched": {"releases": [NOW]}}
    assert C.missing_protected_words(line, C.EvalContext(mode="remote"), C.Check("K-10", "", C.PASS, "measured", "", evidence=named))
    for k10 in (C.Check("K-10", "", C.FAIL, "measured", "", evidence=named), C.Check("K-10", "", C.UNKNOWN, "measured", "", evidence=named), None):
        assert C.missing_protected_words(line, C.EvalContext(mode="remote"), k10) is None


def test_a_verifier_never_goes_by_what_the_pc_says_about_its_words():
    c, _ = start([w for w in WORDS if w != FOUR[1]], "remote", own_words=[on_line(w) for w in WORDS if w != FOUR[1]])
    assert c["PM-1"].evidence["missing"] == [FOUR[1]]


@pytest.mark.parametrize("word, value, there", [
    ("efi=disable_early_pci_dma", "efi=debug,disable_early_pci_dma", True), ("efi=disable_early_pci_dma", "efi=debug", False), ("efi=disable_early_pci_dma", "efi=disable_early_pci_dmax", False),
    ("ima_policy=critical_data", "ima-policy=tcb|critical_data", True), ("ima_policy=critical_data", "ima_policy=tcb critical_data", True), ("ima_policy=critical_data", "ima_policy=critical_datax", False),
    ("module_blacklist=ryzen_smu", "module_blacklist=nouveau,ryzen_smu", True), ("module_blacklist=ryzen_smu", "module_blacklist=ryzen_smu," + "x" * 1014, True),
    ("module_blacklist=ryzen_smu", "module_blacklist=ryzen_smu," + "x" * 1015, False),                      # 1,025 characters: the kernel refuses the whole word
    ("lsm=lockdown,bpf", "lsm=lockdown,yama,bpf", True), ("lsm=lockdown,bpf", "lsm=lockdown|bpf", False), ("lsm=", "lsm=lockdown,bpf", True), ("lsm=", "quiet", False),
    ("intel_iommu=on", "intel_iommu=on,sm_on", True), ("amd_iommu=force_isolation", "amd_iommu=force_isolation,fullflush", True), ("lockdown=integrity", "lockdown=integrity,x", False), ("iommu.strict=1", "iommu.strict=1|x", True), ("amd_iommu=force_isolation", "amd_iommu=force_isolation|x", False)], ids=lambda x: str(x)[:50])
def test_a_value_is_taken_apart_as_the_kernel_does_it(word, value, there):
    """Linux 7.3.9: the EFI stub's parse_option_str(), blacklisted(), lsm_order_parse() and intel_iommu_setup() split at a comma, policy_setup() at | and a space; a yes or no is known by its first character, and
    the rest is compared whole."""
    assert cmdline.missing_words(["quiet", value], [word]) == ([] if there else [word])


@pytest.mark.parametrize("where", ["local", "remote"])
@pytest.mark.parametrize("word, value", [(FOUR[1], "proc_mem.force_override=ptrace,x"), (FOUR[0], "efi=disable_early_pci_dma|x"), (FOUR[2], "ima_policy=critical_data,x"),
                                         (FOUR[3], "module_blacklist=ryzen_smu|x")])
def test_a_spelling_that_does_nothing_in_the_kernel_is_missing(word, value, where):
    """No other check says anything about these: PM-1 is the only one that can."""
    full = start(WORDS, where)[0]
    c, _ = start(WORDS, where, spelled={word: value})
    assert [i for i in full if c[i].status != full[i].status] == ["PM-1"] and c["PM-1"].evidence == {"mode": "protected", "missing": [word]}


@pytest.mark.parametrize("where", ["local", "remote"])
def test_a_stricter_word_is_not_called_missing(where):
    c, v = start(WORDS, where, spelled={FOUR[1]: "proc_mem.force_override=never"})
    assert c["PM-1"].status == C.PASS and "lacks" not in c["PM-1"].detail and v["state"] == "met"


YAMA, KPTR, PERF, DMESG = "sysctl.kernel.yama.ptrace_scope", "sysctl.kernel.kptr_restrict", "sysctl.kernel.perf_event_paranoid", "sysctl.kernel.dmesg_restrict"
KEXEC, BPF, SIGNED, IMPORT = "sysctl.kernel.kexec_load_disabled=1", "sysctl.kernel.unprivileged_bpf_disabled", "module.sig_enforce", "systemd.import_credentials"


@pytest.mark.parametrize("line, wanted, back", [
    ([f"{YAMA}=1", f"{YAMA}=0"], f"{YAMA}=1", [f"{YAMA}=0"]), ([f"{YAMA}=1", "sysctl/kernel/yama/ptrace_scope=0x0", f"{YAMA}=00"], f"{YAMA}=1", ["sysctl/kernel/yama/ptrace_scope=0x0", f"{YAMA}=00"]),
    ([f"{YAMA}=0"], f"{YAMA}=1", []), ([], f"{YAMA}=1", []), ([f"{YAMA}=0", f"{YAMA}=1"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}=2"], f"{YAMA}=1", None),
    ([f"{YAMA}=3", f"{YAMA}=0"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}=0", f"{YAMA}=1"], f"{YAMA}=1", None),
    ([f"{YAMA}=1", f"{YAMA}=7"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}=-1"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}=0x"], f"{YAMA}=1", None), ([f"{YAMA}=1", YAMA], f"{YAMA}=1", None),
    ([f"{YAMA}=7"], f"{YAMA}=1", []), ([f"{YAMA}=1", "sysctl.kernel.yama.ptrace-scope=0"], f"{YAMA}=1", None),
    ([f"{KPTR}=2"], f"{KPTR}=1", None), ([f"{KPTR}=2", f"{KPTR}=0"], f"{KPTR}=1", [f"{KPTR}=0"]), ([f"{PERF}=3"], f"{PERF}=2", None), ([f"{PERF}=2", f"{PERF}=-1"], f"{PERF}=2", [f"{PERF}=-1"]),
    ([f"{BPF}=1", f"{BPF}=0"], f"{BPF}=1", None), ([f"{BPF}=2"], f"{BPF}=1", []), ([f"{BPF}=2", f"{BPF}=01"], f"{BPF}=1", None), (["sysctl/kernel/kexec_load_disabled=0x1"], KEXEC, None), ([KEXEC[:-1] + "0"], KEXEC, []),
    ([f"{YAMA}=0", f"{YAMA}=0x0x1"], f"{YAMA}=1", []), ([f"{YAMA}=1", f"{YAMA}=0x0x0"], f"{YAMA}=1", None), ([f"{KPTR}=0", f"{KPTR}={1:021}"], f"{KPTR}=1", []), ([f"{KPTR}=0", f"{KPTR}={1:020}"], f"{KPTR}=1", None),
    ([f"{KPTR}=1", f"{KPTR}={0:021}"], f"{KPTR}=1", None), ([f"{PERF}=2", f"{PERF}=-{1:020}"], f"{PERF}=2", None), ([f"{PERF}=2", f"{PERF}=-{1:019}"], f"{PERF}=2", [f"{PERF}=-{1:019}"]),
    ([f"{YAMA}=1", f"{YAMA}=08"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}=0,1"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}= 0 1"], f"{YAMA}=1", [f"{YAMA}= 0 1"]), ([f"{PERF}=0x10000000000000002"], f"{PERF}=2", []),
    ([f"{YAMA}=1", f"{YAMA}=0", f"{YAMA}=0"], f"{YAMA}=1", [f"{YAMA}=0"]), ([f"{YAMA}=0", f"{YAMA}=1", f"{YAMA}=0"], f"{YAMA}=1", [f"{YAMA}=0"]),
    ([f"{YAMA}=1", "lsm=lockdown,yama,bpf"], f"{YAMA}=1", None), ([f"{YAMA}=1", "lsm=bpf"], f"{YAMA}=1", []), ([f"{YAMA}=1", "lsm=yama,bpf", "lsm=bpf,yamas"], f"{YAMA}=1", ["lsm=bpf,yamas"]),
    ([f"{YAMA}=3", "lsm=yama", "lsm=bpf"], f"{YAMA}=1", ["lsm=bpf"]), ([f"{YAMA}=1", "lsm=bpf", "lsm=yama"], f"{YAMA}=1", None), ([f"{KPTR}=1", "lsm=yama", "lsm=bpf"], f"{KPTR}=1", None),
    ([f"{YAMA}=1", "lsm=yama", "lsm"], f"{YAMA}=1", None), ([f"{YAMA}=1", "lsm=yama", "lsm="], f"{YAMA}=1", ["lsm="]),
    ([f"{KPTR}=0", f"{KPTR}=7"], f"{KPTR}=1", []), ([f"{KPTR}=1", f"{KPTR}=-1"], f"{KPTR}=1", None), ([f"{DMESG}=0", f"{DMESG}=5"], f"{DMESG}=1", []), ([f"{DMESG}=1", f"{DMESG}=0"], f"{DMESG}=1", [f"{DMESG}=0"]),
    ([f"{PERF}=4"], f"{PERF}=2", None), ([f"{PERF}=3", f"{PERF}=1"], f"{PERF}=2", [f"{PERF}=1"]), ([f"{PERF}=2", f"{PERF}=-3"], f"{PERF}=2", [f"{PERF}=-3"]),
    ([f"{YAMA}=1", f"{YAMA}=0z"], f"{YAMA}=1", None), ([f"{YAMA}=1", f"{YAMA}= 0 x"], f"{YAMA}=1", [f"{YAMA}= 0 x"]),
], ids=lambda x: " ".join(x)[-60:] if isinstance(x, list) else None)
def test_of_a_sysctl_the_last_number_counts(line, wanted, back):
    """Linux 7.3.9: each sysctl.* word is written in turn; a number outside the sysctl's limits is refused, and so is one of 21 characters; ptrace_scope=3 and unprivileged_bpf_disabled=1 stay; there is no
    ptrace_scope when the last lsm= leaves Yama out. None: it is there."""
    assert cmdline.missing_words(["quiet", *line], [wanted]) == ([] if back is None else [wanted]) and cmdline.taken_back(["quiet", *line], wanted) == (back or [])


@pytest.mark.parametrize("word, spelled, there", [
    (f"{SIGNED}=1", SIGNED, True), (f"{SIGNED}=1", "module.sig-enforce=Y", True), (f"{SIGNED}=1", f"{SIGNED}=", False), (f"{SIGNED}=1", f"{SIGNED}=0", False),
    ("iommu.strict=1", "iommu.strict=on", True), ("iommu.strict=1", "iommu.strict=true", True), ("iommu.strict=1", "iommu.strict", False), ("iommu.strict=1", "iommu.strict=n", False), ("iommu.passthrough=0", "iommu.passthrough=off", True),
    ("iommu.passthrough=0", "iommu.passthrough=x", False), ("iommu.passthrough=0", "iommu.passthrough", False), ("iommu.passthrough=0", "iommu.passthrough=1", False),
    (f"{IMPORT}=no", f"{IMPORT}=0", True), (f"{IMPORT}=no", f"{IMPORT}=OFF", True), (f"{IMPORT}=no", IMPORT, False), (f"{IMPORT}=no", f"{IMPORT}=nope", False), (f"{IMPORT}=no", f"{IMPORT}=yes", False)])
def test_yes_and_no_count_in_every_spelling_that_the_kernel_or_systemd_takes(word, spelled, there):
    assert cmdline.missing_words(["quiet", spelled], [word]) == ([] if there else [word])


@pytest.mark.parametrize("where", ["local", "remote"])
@pytest.mark.parametrize("gone", [[], [FOUR[0]]], ids=["one taken back", "and another one missing"])
def test_pm_1_names_the_word_that_takes_a_sysctl_back_and_how_to_remove_it(where, gone):
    """K-6 says nothing about these. The recipe would not help: it only adds what is not on the line."""
    word, later = f"{YAMA}=1", f"{YAMA}=0"
    c, v = T.appraise(cs.STOCK_ARGV + [on_line(w) for w in WORDS if w not in gone] + [later], where, own_words=[on_line(w) for w in WORDS],
                      pins=True, words=SET.words(), entry={"records_state": True, "releases": (NOW,)})
    assert c["PM-1"].status == C.WARN and set(c["PM-1"].evidence["missing"]) == {word, *gone} and f"{word} ({later} takes it back)" in c["PM-1"].detail
    assert c["PM-1"].remediation.startswith(f"Remove {later} from the default boot entry: sudo rpm-ostree kargs --delete={later}, then reboot.")
    assert ("ujust tgos-restore-parameters" in c["PM-1"].remediation) == bool(gone) and f"--append-if-missing={YAMA}" not in c["PM-1"].remediation
    assert c["K-6"].status == C.PASS
    if where == "local":
        page = D.hides_nothing(D.model({"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v}))
        note = next(n for n in page.notes if n.code == "PM-1")
        assert f"`sudo rpm-ostree kargs --delete={later}`" in note.do and "technical words" not in note.said


def ostree(line: list[str], text: str) -> list[str]:
    """The line after the commands in `text`: `rpm-ostree kargs --delete=` takes away the first word that is the same."""
    line = list(line)
    for word in re.findall(r"rpm-ostree kargs --delete=([^\s;`,]+)", text):
        line.remove(word)
    return line


@pytest.mark.parametrize("before, behind", [([], [f"{YAMA}=0"]), ([], [f"{YAMA}=0"] * 3), ([f"{YAMA}=0"], [f"{YAMA}=0"]), ([], [f"{YAMA}=0", "sysctl/kernel/yama/ptrace_scope=0", f"{KPTR}=0", f"{KPTR}=0"])],
                         ids=["once", "three times", "in front too", "several"])
def test_after_the_commands_of_pm_1_nothing_is_missing(before, behind, tmp_path):
    """On the page and in `tgos mode status` too, and nobody is told to take away more than that."""
    own = [on_line(w) for w in WORDS]
    line = before + own + behind
    c, v = T.appraise(cs.STOCK_ARGV + line, "local", own_words=own, pins=True, words=SET.words(), entry={"records_state": True, "releases": (NOW,)})
    note = next(n for n in D.hides_nothing(D.model({"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v})).notes if n.code == "PM-1")
    (tmp_path / "cmdline").write_text(" ".join(line) + "\n")
    st = mode.status(tmp_path, tmp_path, tmp_path / "cmdline", kargsd(tmp_path / "root", own))
    for text in (c["PM-1"].remediation, note.do, "; ".join(st["remove"])):
        assert ostree(line, text) == own, text
    assert f"{YAMA}=0 takes it back)" in plain.settings(st["missing"], {f"{YAMA}=1": [f"{YAMA}=0"]}) and st["taken_back"] == {w: cmdline.taken_back(line, w) for w in st["missing"]}
    assert "=0, " + f"{YAMA}=0" not in c["PM-1"].detail and (" take it back)" in c["PM-1"].detail) == ("sysctl/kernel/yama/ptrace_scope=0" in behind)


def test_the_note_about_what_programs_can_read_points_to_the_word_that_is_missing():
    """K-9's own advice, a restart, does not help against a word on the line."""
    own = [on_line(w) for w in WORDS]
    for line, says in (([*own, f"{YAMA}=0"], True), ([w for w in own if w != FOUR[0]], False), (own, False)):
        c, v = T.appraise(cs.STOCK_ARGV + line, "local", own_words=own, pins=True, words=SET.words(), entry={"records_state": True, "releases": (NOW,)}, rt={"ptrace_scope": 0})
        page = D.hides_nothing(D.model({"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v}))
        k9, pm1 = (next((n for n in page.notes if n.code == i), None) for i in ("K-9", "PM-1"))
        assert (f'the note "{pm1.title}"' in k9.do if says else k9.do.endswith("If you're in it, restart.")), k9.do


def test_every_word_that_takes_a_sysctl_back_is_named_with_its_command(tmp_path, monkeypatch, capsys):
    """One command for only some of them would leave the setting lowered after the restart."""
    later = [f"{YAMA}=0", "sysctl/kernel/yama/ptrace_scope=0x0", f"{PERF}=1"]
    own = [on_line(w) for w in WORDS]
    c, _ = T.appraise(cs.STOCK_ARGV + own + later, "local", own_words=own, pins=True, words=SET.words(), entry={"records_state": True, "releases": (NOW,)})
    commands = [cmdline.kargs_delete_command(t) for t in later]
    assert f"({later[0]}, {later[1]} take it back)" in c["PM-1"].detail and "; ".join(commands) + ", then reboot." in c["PM-1"].remediation
    root, line = kargsd(tmp_path / "root", own), tmp_path / "cmdline"
    line.write_text(" ".join(["rw", *own, *later]) + "\n")
    real = mode.status
    monkeypatch.setattr(mode, "status", lambda boot, sysroot: real(boot, sysroot, line, root))
    mode.cli_main(types.SimpleNamespace(boot=str(tmp_path / "boot"), sysroot=str(tmp_path / "sysroot"), boot_sync=False, after_check=False, ask_first=False, action="status", json=False))
    assert f"Run: {'; '.join(commands)}, then restart." in capsys.readouterr().out
    line.write_text(" ".join(["rw", *own, f'"{YAMA}=0 x"']) + "\n")                    # the kernel reads the 0 and stops at the space; a shell must not
    mode.cli_main(types.SimpleNamespace(boot=str(tmp_path / "boot"), sysroot=str(tmp_path / "sysroot"), boot_sync=False, after_check=False, ask_first=False, action="status", json=False))
    assert f"Run: sudo rpm-ostree kargs --delete='{YAMA}=0 x', then restart." in capsys.readouterr().out


def test_the_example_game_server_does_not_say_that_such_a_pc_was_in_another_mode(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "examples/player-session"))
    spec = importlib.util.spec_from_file_location("the_example_server", REPO / "examples/player-session/server.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    result = {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}, "checks": [{"id": "PM-1", "status": "warn"}]}
    assert server.lab_rules(result) == ["the PC did not start in Protected Gaming Mode with all of its parameters"]


def test_general_mode_is_not_told_that_words_are_missing():
    c, _ = T.appraise(cs.STOCK_ARGV + ["tgos.mode=general"], "local", own_words=[on_line(w) for w in WORDS])
    assert c["PM-1"].status == C.WARN and c["PM-1"].evidence == {"mode": "general"} and "lacks" not in c["PM-1"].detail


def test_baseline_1_which_has_always_asked_for_pm_1_is_not_met_without_a_word():
    def open_points(words):
        return {i for i, x in start(words, "remote")[0].items() if x.status != C.PASS and i in [c.check for c in baseline.V1.criteria]}
    assert open_points([w for w in WORDS if w != FOUR[1]]) - open_points(WORDS) == {"PM-1"} and baseline.Criterion("PM-1") in baseline.V1.criteria


# --- what a person sees on the PC -----------------------------------------------------------------------------------------------------------------------

def kargsd(root: Path, words) -> Path:
    d = root / "usr/lib/bootc/kargs.d"
    d.mkdir(parents=True)
    (d / "10-tgos-protected.toml").write_text("kargs = " + json.dumps(words) + "\n")
    return root


def test_the_running_versions_own_list_is_read(tmp_path):
    assert be.own_words(kargsd(tmp_path / "a", ["a=1", "tgos.mode=protected"])) == ["a=1", "tgos.mode=protected"] and be.own_words(tmp_path) is None
    d = kargsd(tmp_path / "b", ["a=1"]) / "usr/lib/bootc/kargs.d/10-tgos-protected.toml"
    d.write_text("kargs = [")
    assert be.own_words(tmp_path / "b") is None


def test_tgos_status_reads_the_list_of_the_running_version(monkeypatch, tmp_path):
    monkeypatch.setattr(be, "own_words", lambda: ["a=1"])
    assert collectors.collect_local_measured_boot(str(cs.VM / "eventlog.bin"), ima_path=str(tmp_path / "no-ima")).context.own_words == ["a=1"]


@pytest.mark.parametrize("gone, release", [([], NOW), ([FOUR[3]], NOW), (FOUR, NOW), ([], "0.1.8")])
def test_mode_status_names_the_missing_settings(tmp_path, monkeypatch, capsys, gone, release):
    own = [on_line(w) for w in WORDS if w in HAD[release]]
    root, line = kargsd(tmp_path / "root", own), tmp_path / "cmdline"
    line.write_text(" ".join(["rw", "quiet", *(w for w in own if w not in gone)]) + "\n")
    real = mode.status
    monkeypatch.setattr(mode, "status", lambda boot, sysroot: real(boot, sysroot, line, root))
    args = types.SimpleNamespace(boot=str(tmp_path / "boot"), sysroot=str(tmp_path / "sysroot"), boot_sync=False, after_check=False, ask_first=False, action="status", json=False)
    assert mode.cli_main(args) == 0
    out = capsys.readouterr().out
    assert out.startswith("Current boot: protected\n")
    assert ("This start isn't fully protected. It lacks: " in out and "Run: ujust tgos-restore-parameters, then restart." in out) == bool(gone)
    assert all(f"{plain.SETTINGS[w]} ({w})" in out for w in gone)
    args.json = True
    mode.cli_main(args)
    assert sorted(json.loads(capsys.readouterr().out)["missing"]) == sorted(gone)
    behind = [w for w in own if w not in gone and w != "tgos.mode=protected"][-2:]                       # words behind a bare "--" are init's, not the kernel's
    line.write_text(" ".join(["rw", *(w for w in own if w not in gone and w not in behind), "--", *behind]) + "\n")
    assert sorted(real(tmp_path / "boot", tmp_path / "sysroot", line, root)["missing"]) == sorted([*gone, *behind])
    line.write_text(" ".join(["rw", "tgos.mode=protected", *(f'{k}="{v}"' for k, _, v in (w.partition("=") for w in own[:-1] if w not in gone))]) + "\n")   # the kernel takes the quotes off
    assert sorted(real(tmp_path / "boot", tmp_path / "sysroot", line, root)["missing"]) == sorted(gone)
    line.write_text("rw quiet tgos.mode=general\n")                           # General mode has none of them, and nobody is told that they are missing
    assert real(tmp_path / "boot", tmp_path / "sysroot", line, root)["missing"] == []


@pytest.mark.parametrize("gone", [[], [FOUR[3]]], ids=["one taken back", "and another one missing"])
def test_mode_status_says_which_word_has_to_go(tmp_path, monkeypatch, capsys, gone):
    own, later = [on_line(w) for w in WORDS], f"{YAMA}=0"
    root, line = kargsd(tmp_path / "root", own), tmp_path / "cmdline"
    line.write_text(" ".join(["rw", *(w for w in own if w not in gone), later]) + "\n")
    real = mode.status
    monkeypatch.setattr(mode, "status", lambda boot, sysroot: real(boot, sysroot, line, root))
    assert mode.cli_main(types.SimpleNamespace(boot=str(tmp_path / "boot"), sysroot=str(tmp_path / "sysroot"), boot_sync=False, after_check=False, ask_first=False, action="status", json=False)) == 0
    out = capsys.readouterr().out
    assert f"{YAMA}=1" in out and f"Run: sudo rpm-ostree kargs --delete={later}{'; ujust tgos-restore-parameters' if gone else ''}, then restart." in out


@pytest.mark.parametrize("gone", [[w] for w in FOUR] + [FOUR])
def test_the_dashboard_names_the_missing_settings(gone):
    c, v = start([w for w in WORDS if w not in gone], "local")
    m = D.model({"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v})
    assert m.mode.current == "protected" and m.mode.status == "warn" and "not fully protected" in m.mode.detail and "not fully protected" in m.mode.explanation
    page = D.hides_nothing(m)
    part = next(p for p in page.parts if p.title == "Protected Gaming Mode")
    assert part.look == "warn" and part.text.startswith("It's on. But ") and part.text.endswith("missing. There's a note about it on this page.")
    note = next(n for n in page.notes if n.code == "PM-1")
    assert note.look == "warn" and all(f"{plain.SETTINGS[w]} ({w})" in note.text for w in gone) and "`ujust tgos-restore-parameters`" in note.do and "technical words" not in note.said
    assert page.look != "pass" or page.notes
