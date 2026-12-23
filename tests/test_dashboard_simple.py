"""The simple view of the dashboard (tgos.dashboard.simple, D-325): it uses everyday words, and it hides no problem.

The statuses come from TGOS's real policy: the captures of lab VMs in tests/fixtures, the event logs of TGOS 0.1.8 in tests/vectors, and boot command lines that were
changed on purpose. After a change of a sentence, write the examples again and read what changed:
`TGOS_WRITE_EXAMPLES=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_dashboard_simple.py -k examples`"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import stat
from pathlib import Path

import pytest

import test_why_game as WG
from test_cmdline_semantics import PROTECTED, STOCK_ARGV, appraise
from test_dashboard_plain import check
from test_honest_machines import lost
from tgos import games as G, whygame as W
from tgos.dashboard import plain, simple as S
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.dashboard.sources import load_games
from tgos.policy import checks as C, measured

REPO = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
EXAMPLES = REPO / "evidence/simple-dashboard/examples.md"
NOW = 1796300000.0
RANK = {"pass": 0, "n/a": 0, "warn": 1, "unknown": 2, "fail": 3}


def line(argv, **state) -> dict:
    _, c, v = appraise(argv, "local", **state)
    return {"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v}


def pc(log="tgos-0.1.8-protected", **k) -> dict:
    return WG.a_pc(log, read=WG.status_by_tgos, **k)


NO_IOMMU = {"iommu_groups": 0, "dmar_or_ivrs_present": False}
CASES = {
    "met": lambda: pc(),
    "Secure Boot is off": lambda: pc(secure_boot=False),
    "Secure Boot and the IOMMU are off": lambda: pc(secure_boot=False, **NO_IOMMU),
    "after a reset of the BIOS": lambda: WG.status_by_tgos(tpm_present=False, tpm_version=None, secure_boot_efivar=0, **NO_IOMMU),
    "General mode": lambda: pc("tgos-0.1.8-general"),
    "General mode, IOMMU off in the BIOS": lambda: pc("tgos-0.1.8-general", **NO_IOMMU),
    "start options were lost": lambda: line(lost("lockdown", "sysctl.kernel.kexec_load_disabled", "intel_iommu"), cpu_vendor="GenuineIntel"),
    "no marker of TGOS": lambda: line(STOCK_ARGV),
    "an unsigned driver": lambda: line(STOCK_ARGV + PROTECTED, tainted=1 << 13),
    "a start option was added": lambda: line(STOCK_ARGV + PROTECTED + ["iommu=pt"]),
    "a virtual machine": lambda: pc(virtualization="kvm"),
}


class Made(dict):
    """The states, each made once and inside a test: tests/conftest.py lets the kernel of the event logs that `line` uses count as published only there."""
    def __missing__(self, name):
        self[name] = CASES[name]()
        return self[name]


MADE = Made()


@pytest.fixture
def cases() -> Made:
    return MADE


def model(status, source="helper", age=20, **k):
    status = copy.deepcopy(status)
    if isinstance(status, dict):
        status["meta"] = {**status.get("meta", {}), "generated_at": NOW - age, "boot_id": "b"}
        status.pop("last_attestation", None)
    return build_model(Inputs(**{"status": status, "status_source": source, "now": NOW, "local_boot_id": "b", **k}))


def everything(v: S.SimpleView) -> str:
    return "\n".join([v.title, v.text, v.virtual, v.old, *(f"{x.title}\n{x.said}" for x in v.attention + v.parts + v.notes), *(f"{a} {b}" for a, b in v.help)])


def commands(text: str) -> set[str]:
    """What a person has to type for an advice: a plain text must keep all of it."""
    return set(re.findall(r"ujust [a-z-]+[a-z]|sudo rpm-ostree kargs --delete=[^;,` <]+|systemctl unmask [^;)`]+", text))


def hides_nothing(m) -> S.SimpleView:
    """The three promises of simple.py, for one model."""
    v, c = S.build(m), S.checks_of(m)
    by = S.rows_of(m)
    # 1. never milder than the verdict, and green only where the verdict is green
    assert RANK[v.look] >= RANK[m.verdict.status], (v.look, m.verdict.label)
    assert (v.look == "pass") <= (m.verdict.status == "pass" and not c.failed and not c.open and not m.source.stale and not m.platform.is_virtual)
    # every failed or unclear check that counts has a line, or is counted in one; what is wrong is read here from the rows and the verdict, not from simple.py
    wrong = {i for i in m.verdict.gating if i not in by or by[i].status not in ("pass", "warn", "n/a")} | {f["id"] for f in m.verdict.failing} | {*m.verdict.not_evaluated, *m.verdict.unknown}
    assert wrong == {*c.failed, *c.open}
    said, codes = "\n".join(x.title + "\n" + x.said for x in v.attention), {x.code for x in v.attention}
    silent = [i for i in c.failed + c.open if i not in codes and W.SHORT.get(i, i) not in said]
    if m.verdict.available:
        if c.mode == "general" and silent:
            assert set(silent) <= set(W.OF_THE_MODE) and "General mode" in v.title
            assert ("1 protection is" if len(silent) == 1 else f"{len(silent)} protections are") in v.text, (silent, v.text)
        else:
            assert not silent, (silent, said)
    # a part of the PC is green only when every check of it that counts passed
    for (title, ids, _good), part in zip(S.PARTS, v.parts):
        bad = [i for i in ids if i in c.failed + c.open]
        assert part.title == title and (part.look != "pass" or not bad) and (part.look != "fail" or any(i in c.failed for i in ids)), (part, bad)
    # what does not count and is not in order, every warning about the hardware, and every message
    notes = "\n".join(f"{x.title} [{x.code}]" for x in v.notes)
    for r in by.values():
        if not r.eac_v2 and r.shown in ("fail", "warn", "unknown") and r.id not in ("PM-1", "VIRT-1"):
            assert (r.plain_title if r.plain else f"[{r.id}]") in notes, r.id
    warned = [n for view in (m.tpm, m.board, m.secure_boot_certs) for n in view.notes if n["level"] == "warn"]
    for n in warned:
        assert (S.NOTES[n["id"]][0] if n["id"] in S.NOTES else n["text"]) in "\n".join(f"{x.title}\n{x.text}" for x in v.notes), n["id"]
    for n in m.notices:
        assert n.kind in ("stale", "no_status") or n.text in said, n.text
    # 2. no advice is cut
    for x in v.attention:
        fix = c.fixes.get(x.code) or (by["PM-1"].remediation if x.code == "PM-1" else "")
        if fix and "same step as above" not in x.do:
            assert commands(fix) <= commands(x.do), (fix, x.do)
            assert ("BitLocker" in x.do) >= ("BitLocker" in fix) and ("BitLocker" in x.do) >= ("BIOS" in x.do), x.do
    return v


JARGON = ("PCR", "TCG", "event log", "cmdline", "command line", "boot_aggregate", "EK certificate", "attest", "MEASURED", "RUNTIME", "kexec", "lockdown=", "swtpm", "OVMF", "emediation", "polkit",
          "pkexec", "JSON", "initramfs", "initrd", "dbx", "shim", "IOTLB", "Authenticode", "policy engine", "verdict", "NOT MET", "D-0", "KI-")


def plain_words_only(v: S.SimpleView):
    """Outside commands and the names of settings, which stand in quotation marks."""
    text = re.sub(r"`[^`\n]*`|\"[^\"\n]*\"", "", "\n".join([v.title, v.text, v.virtual, v.old, *(f"{x.title}\n{x.said}" for x in v.attention + v.parts), *(b for _a, b in v.help)]))
    assert not [w for w in JARGON if w in text], [ln for ln in text.splitlines() if any(w in ln for w in JARGON)]
    assert "in technical words" not in text, text


# --- the page as a whole ----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", CASES)
def test_every_state_of_a_pc_is_told_in_plain_words_and_nothing_is_hidden(cases, name):
    plain_words_only(hides_nothing(model(cases[name])))
    hides_nothing(model(cases[name], age=4000))
    hides_nothing(model(cases[name], local_boot_id="another start"))
    for source in ("file", "testing"):
        v = hides_nothing(model(cases[name], source))
        assert v.look != "pass" and v.button == "" and v.title.startswith("The ") and "in this file" in v.title and v.text.startswith("You are looking at a file, not at this PC.")


@pytest.mark.parametrize("name", sorted(p.name for p in FIX.glob("status-*.json")))
def test_the_captures_of_real_runs(name):
    for source in ("helper", "file"):
        hides_nothing(model(json.loads((FIX / name).read_text()), source))


def judged(status: dict, changes: dict) -> dict:
    """The status with some checks changed (None: the check is missing), and the verdict that the real policy gives then."""
    rows = [{**r, "status": changes.get(r["id"], r["status"]), "remediation": r["remediation"] or f"Advice about {r['id']}."} for r in status["checks"] if changes.get(r["id"], "") is not None]
    return {**status, "checks": rows, "verdict": C.eac_v2_verdict([C.Check(id=r["id"], title=r["title"], status=r["status"], basis=r["basis"], detail=r["detail"]) for r in rows])}


@pytest.mark.parametrize("name", ["met", "General mode", "a virtual machine"])
def test_no_single_check_can_go_wrong_in_silence(cases, name):
    base = cases[name]
    ids = [r["id"] for r in base["checks"]]
    assert set(C.VERDICT_CHECKS if hasattr(C, "VERDICT_CHECKS") else C.EAC_V2_CHECKS) <= set(ids) and len(ids) > 20
    for i in ids:
        for st in ("fail", "unknown", "warn", "n/a", "not a status", None):
            v = hides_nothing(model(judged(base, {i: st})))
            if st in ("fail", "unknown", None) and i in W.PLAIN and name == "met":
                assert v.look == "fail" and v.title in ("This PC does not meet the security requirements", "This PC could not be checked completely"), (i, st, v.title)


def test_two_checks_at_once(cases):
    counted = [i for i in W.PLAIN]
    for a in counted:
        for b in counted:
            if a < b:
                for x, y in (("fail", "fail"), ("fail", "unknown"), ("unknown", "fail"), ("fail", None)):
                    hides_nothing(model(judged(cases["met"], {a: x, b: y})))


def test_a_check_that_this_view_does_not_know_is_shown_in_its_own_words(cases):
    st = copy.deepcopy(cases["met"])
    st["checks"] += [check("K-99", "fail"), check("K-98", "warn"), check("K-97", "pass")]
    v = S.build(model(st))
    shown = {x.code: x for x in v.notes}
    assert shown["K-99"].said == "technical text of K-99\nWhat to do, in technical words: advice of K-99" and shown["K-98"].look == "warn" and "K-97" not in shown
    st["verdict"] = {"state": "not_met", "failing": ["K-99", "K-96"], "not_evaluated": [], "unverified": []}
    v = S.build(model(st))
    new = {x.code: x for x in v.attention}
    assert new["K-99"].title == "K-99" and new["K-99"].text == "technical text of K-99" and new["K-96"].title == "The check K-96" and v.look == "fail"


def test_a_verdict_and_its_rows_that_disagree_are_never_met(cases):
    st = copy.deepcopy(cases["met"])
    next(r for r in st["checks"] if r["id"] == "K-2")["status"] = "fail"          # the verdict still says met
    v = S.build(model(st))
    assert v.look == "fail" and v.title == "This PC does not meet the security requirements" and [x.code for x in v.attention] == ["K-2"]
    st = copy.deepcopy(cases["met"])
    st["verdict"]["state"] = "super"
    v = S.build(model(st))
    assert v.look != "pass" and v.title == "The result of the last check cannot be read" and "super" in v.text and v.button == "refresh"


@pytest.mark.parametrize("name, look, title, button, codes", [
    ("met", "pass", "This PC meets the security requirements", "", []),
    ("Secure Boot is off", "fail", "This PC does not meet the security requirements", "refresh", ["SB-1", ""]),
    ("Secure Boot and the IOMMU are off", "fail", "This PC does not meet the security requirements", "refresh", ["SB-1", "IO-1", ""]),
    ("after a reset of the BIOS", "fail", "This PC does not meet the security requirements", "refresh", ["SB-1", "TPM-1", "IO-1", ""]),
    ("General mode", "fail", "This PC is in General mode", "protected", []),
    ("General mode, IOMMU off in the BIOS", "fail", "This PC is in General mode", "protected", ["IO-1"]),
    ("no marker of TGOS", "fail", "This PC does not meet the security requirements", "refresh", ["PM-1", "IO-1", "K-3", "K-4"]),
    ("a virtual machine", "warn", "This virtual machine passed the checks", "", [])])
def test_the_top_of_the_page(cases, name, look, title, button, codes):
    v = S.build(model(cases[name]))
    assert (v.look, v.title, v.button, [x.code for x in v.attention]) == (look, title, button, codes)


def test_an_old_result_is_told_as_the_past(cases):
    v = S.build(model(cases["met"], age=4000))
    assert (v.look, v.title, v.button) == ("warn", "This PC met the security requirements when it was last checked", "refresh") and v.old == "The result on this page is old: it was measured 66 min ago."
    v = S.build(model(cases["General mode"], local_boot_id="another start"))
    assert v.title == "This PC was in General mode when it was last checked" and v.button == "refresh" and "from before the last restart" in v.old      # the restart may have changed the mode
    v = S.build(model(cases["Secure Boot is off"], age=-500))
    assert v.title == "This PC did not meet the security requirements when it was last checked" and "nobody can say when" in v.old


def test_without_a_result(cases):
    v = S.build(model(None, "none"))
    assert (v.look, v.title, v.button) == ("unknown", "This PC has not been checked yet", "refresh") and not v.attention and not v.parts and not v.notes and "BIOS" not in everything(v)
    v = S.build(model(None, "none", status_refused="The file is not root's."))
    assert [x.title for x in v.attention] == ["The file is not root's."] and v.attention[0].look == "fail"
    v = S.build(model({"checks": [], "verdict": {"state": "met", "failing": [], "not_evaluated": [], "unverified": []}}))
    assert v.look != "pass" and v.title == "This PC could not be checked completely" and v.attention[0].title == "15 checks have no result"
    broken = copy.deepcopy(cases["met"]) | {"verdict": {"state": "met", "failing": "SB-1"}}
    v = hides_nothing(model(broken))
    assert v.look == "unknown" and v.title == "The result of the last check cannot be read" and v.button == "refresh"


def test_the_line_with_the_age():
    m = model(pc())
    assert S.checked_text(m.source, NOW) == "Last checked 20 s ago." and S.checked_text(m.source, NOW + 600) == "Last checked 10 min ago."
    assert S.checked_text(m.source, NOW - 600).startswith("Last checked at 20")
    assert S.checked_text(model(None, "none").source, NOW) == "" and "from a file, not from this PC" in S.checked_text(model(pc(), "file").source, NOW)


def test_the_parts_hold_every_check_that_counts_once():
    ids = [i for _t, those, _g in S.PARTS for i in those]
    assert sorted(ids) == sorted(C.EAC_V2_CHECKS) == sorted(W.PLAIN) == sorted(W.SHORT)


def test_the_same_step_is_written_once(cases):
    v = S.build(model(cases["start options were lost"]))
    steps = [x.do for x in v.attention]
    assert sum("ujust tgos-restore-parameters" in x for x in steps) == 1 and steps[1:3] == ["What to do: the same step as above."] * 2 and v.text.startswith("3 things need your attention")


def test_what_only_tgos_asks_for_is_told(cases):
    v = S.build(model(cases["a start option was added"]))
    assert {x.code for x in v.attention if x.text.startswith("Only TGOS asks for this")} == {"K-6"}


def test_the_page_says_how_to_do_what_it_asks_for(cases):
    assert [h[0] for h in S.build(model(cases["Secure Boot is off"])).help] == ["The BIOS settings", "The commands"]
    assert [h[0] for h in S.build(model(cases["start options were lost"])).help] == ["The commands"] and not S.build(model(cases["General mode"])).help


# --- what to do -------------------------------------------------------------------------------------------------------------------------------

# Advice that stays as the policy engine writes it: a verifier's own (it does not come up on the PC itself), and two for people who know what they did.
KEPT = {"ek_chain", "ek_mismatch", "_R_DBX_MISSING", "_R_MOKPOLICY"}
# The first letters of the hash of each sentence whose plain words were read against it. When one changes: read S.SENTENCES again, then change it here.
READ = json.loads((FIX / "simple-advice-read.json").read_text())


def fixed_advice() -> dict[str, str]:
    return {**C.REMEDIATION, "BITLOCKER_NOTE": C.BITLOCKER_NOTE, "STATE_NOT_IN_EFFECT": C.STATE_NOT_IN_EFFECT, **{k: getattr(measured, k) for k in dir(measured) if k.startswith("_R_")}}


def test_every_fixed_advice_has_plain_words_that_were_read_against_it():
    for key, text in fixed_advice().items():
        said, all_plain = S.advice(text)
        assert all_plain == (key not in KEPT) and (all_plain or text in said), key
        assert "BIOS" not in said or said.endswith(S.BITLOCKER), key                     # Windows may ask for the key after a change there
    assert {k: hashlib.sha256(t.encode()).hexdigest()[:12] for k, t in fixed_advice().items() if k not in KEPT} == READ


def test_the_real_policy_gives_no_advice_without_plain_words(cases):
    """All that the states of a PC above lead to, and the ones that start options bring."""
    more = [line(STOCK_ARGV + PROTECTED + extra) for extra in (["init=/bin/bash"], ["systemd.mask=tgos-protected-hardening.service"], ["ima_hash=sha1"], ["nokaslr"], ["bootconfig"], ["lsm=lockdown"],
                                                              ["lockdown=confidentiality"], ["initcall_blacklist=kexec_core_sysctl_init"], ["x=\"a b\""])]
    seen = 0
    for st in [*(cases[name] for name in CASES), *more]:
        for r in st["checks"]:
            if r["id"] in W.PLAIN and r["status"] not in ("pass", "n/a") and r["remediation"] and not r["remediation"].startswith("Virtual TPM"):
                said, all_plain = S.advice(r["remediation"])
                assert all_plain, (r["id"], r["remediation"], said)
                assert commands(r["remediation"]) <= commands(said), (r["remediation"], said)
                seen += 1
    assert seen > 40


def test_an_advice_is_never_cut():
    odd = "Do the new thing with the flux capacitor."
    assert S.advice(odd) == (odd, False) and S.advice("") == ("", True) and S.todo("") == "" and S.todo(odd) == f"What to do, in technical words: {odd}"
    said, all_plain = S.advice(f"{odd} {C.REMEDIATION['tpm']} {C.BITLOCKER_NOTE}")
    assert not all_plain and said.startswith(odd) and "Turn on the TPM 2.0" in said and said.endswith(S.BITLOCKER) and said.count("BitLocker") == 1
    said, all_plain = S.advice(f"{C.REMEDIATION['iommu_fw']} {C.BITLOCKER_NOTE} {C.REMEDIATION['no_cmdline']}")
    assert all_plain and said.endswith(S.BITLOCKER) and "TGOS can check this only when" in said                     # the warning about Windows is always the last thing read
    two = C._kargs_delete(["a=1", "b=2"])
    assert all(c in S.advice(two)[0] for c in two.split(": ", 1)[1].removesuffix(", then reboot.").split("; "))
    assert S.advice("Remove a, b from the default boot entry: do something else, then reboot.")[1] is False


# --- what is good to know ---------------------------------------------------------------------------------------------------------------------

def test_every_warning_about_the_hardware_has_plain_words():
    names = ("tpminfo", "boardinfo", "sbcerts", "ekroca")
    source = "\n".join((REPO / f"src/tgos/status/{n}.py").read_text() for n in names)
    warned = set(re.findall(r"Note\(\s*\"([A-Z0-9-]+)\",\s*\"warn\"", source))
    assert warned == set(S.NOTES) and len(warned) > 10
    for i, (title, text, do) in S.NOTES.items():
        x = S._known((title, text, do), "warn", bitlocker=do == S.FWUPD)
        assert ("BIOS" not in x.do and "fwupdmgr" not in x.do) or x.do.endswith(S.BITLOCKER), i


def test_the_notes_about_the_hardware_and_about_checks_that_do_not_count(cases):
    st = copy.deepcopy(cases["met"])
    st["secure_boot_certs"] = {"read": True, "text": "x", "kek": [], "db": [], "notes": [
        {"id": "DBX-OLD", "level": "warn", "text": "technical", "sources": []}, {"id": "NEW-ONE", "level": "warn", "text": "A new warning.", "sources": []},
        {"id": "WINDOWS-CA-2023", "level": "info", "text": "only information", "sources": []}]}
    st["checks"] = [r for r in st["checks"] if r["id"] not in ("K-7", "K-9", "K-11")] + [check("K-7", "fail"), check("K-9", "unknown"), check("K-11", "fail", {"only_unproven": True})]
    v = hides_nothing(model(st))
    text = everything(v)
    assert S.NOTES["DBX-OLD"][0] in text and "A new warning." in text and "only information" not in text
    assert v.notes[0].title == S.CHECKS["K-7", "fail"][0] and "technical text of K-9" in text                        # failures first; what has no plain words stands in its own
    assert plain.TITLES["K-11"] not in text                                                                        # nothing about this PC (grey in the other view)
    assert v.look == "pass"                                                                                        # none of this changes the result


def test_a_test_key_of_the_firmware_needs_attention_although_the_pc_meets_the_requirements(cases):
    st = judged(cases["met"], {"SB-1": "warn"})
    next(r for r in st["checks"] if r["id"] == "SB-1")["remediation"] = f"{C.REMEDIATION['pk_test_key']} {C.BITLOCKER_NOTE}"
    v = hides_nothing(model(st))
    assert v.look == "pass" and v.text.endswith("1 thing needs your attention: see below.") and v.attention[0].title == W.WARNED["SB-1"] and "BitLocker" in v.attention[0].do


def test_a_remote_check_is_named_only_when_one_is_set_up(cases):
    assert "remote check" not in everything(S.build(model(cases["met"])))
    v = S.build(model(cases["met"], config=AttestationConfig(present=True, verifier_url="https://v.example", verifier_public_key="A" * 43 + "="), attest_run={"ok": False, "error": "no route"}))
    said, = [x for x in v.notes if x.title == "The remote check of this PC"]
    assert "no route" in said.text and "page Attestation" in said.text and v.look == "pass"


# --- the games --------------------------------------------------------------------------------------------------------------------------------

def test_the_page_games(cases):
    games, _ = load_games(str(REPO / "data/games/games.yaml"))[:2]
    for name, sentence in (("met", ""), ("General mode", "Right now this PC does not meet it"), ("a virtual machine", "This is a virtual machine, which its anti-cheat may refuse.")):
        m = model(cases[name], games=games, games_path="games.yaml")
        found = S.all_games(m.games.items)
        titles = [x.title.split(": ")[0] if x.title not in {g.title for g in m.games.items} else x.title for _h, those in found for x in those]
        assert len(titles) == len(m.games.items) > 100
        text = "\n".join(f"{h.title} {h.text}\n" + "\n".join(f"{x.title} {x.text}" for x in those) for h, those in found)
        assert "ujust" not in text and "`" not in text and (not sentence or sentence in text)
        assert [h.look for h, _ in found].count("pass") == 1 and found[0][0].look == "pass" and found[0][0].title.startswith(G.HEADLINE["verified"])
        assert name != "met" or "does not meet" not in text


def test_the_commands_in_an_advice_about_a_game_are_the_ones_that_are_replaced():
    e = {"id": "x", "title": "X", "status": "fully_verified", "profile": "eac-linux-v2", "anti_cheat": ["easy-anti-cheat"]}
    for status in ("fully_verified", "platform_requirements_satisfied"):
        for mode in ("general", "unmarked", "protected"):
            text = G.advice({**e, "status": status}, mode).text
            assert ("ujust" in text) and "ujust" not in S.game_advice(text) and "the page Overview" in S.game_advice(text)


# --- the choice of the view -------------------------------------------------------------------------------------------------------------------

def test_the_choice_is_kept_in_a_file_of_the_person(tmp_path):
    home, env = tmp_path / "h", {}
    assert S.advanced_on(home, env) is False
    S.set_advanced(home, True, env)
    mark = home / ".config/tgos/dashboard-advanced"
    assert S.advanced_on(home, env) and stat.S_IMODE(mark.stat().st_mode) == 0o600 and stat.S_IMODE(mark.parent.stat().st_mode) == 0o700 and mark.read_bytes() == b""
    S.set_advanced(home, True, env)
    S.set_advanced(home, False, env)
    S.set_advanced(home, False, env)
    assert not S.advanced_on(home, env)
    elsewhere = {"XDG_CONFIG_HOME": str(tmp_path / "x")}
    S.set_advanced(home, True, elsewhere)
    assert S.advanced_on(home, elsewhere) and not S.advanced_on(home, env)


# --- what a person reads, in full (evidence/simple-dashboard/examples.md) ----------------------------------------------------------------------

ICON = {"pass": "✔", "fail": "✘", "warn": "!", "unknown": "?", "n/a": "-"}


def example(name: str, m) -> str:
    v = S.build(m)
    out = [f"{ICON[v.look]} {v.title}", v.text] + ([f"[{S.TO_PROTECTED if v.button == 'protected' else S.AGAIN}]"] if v.button else []) + [S.checked_text(m.source, NOW)]
    out = [f"({x})" for x in (v.virtual, v.old) if x] + out
    for head, items in (("What needs your attention", v.attention), ("What was checked", v.parts), ("Good to know", v.notes)):
        if items:
            out += ["", head] + [f"  {ICON[x.look]} {x.title}{f' ({x.code})' if x.code else ''}" + "".join(f"\n      {t}" for t in x.said.splitlines()) for x in items]
        if head == "What needs your attention" and v.help:
            out += ["", "How to do it"] + [f"  {a}: {b}" for a, b in v.help]
    return f"## {name[0].upper()}{name[1:]}\n\nThe Advanced view says: {m.verdict.label}.\n\n```\n" + "\n".join(x for x in out if x is not None).strip() + "\n```\n"


def examples() -> str:
    states = {name: model(MADE[name]) for name in CASES} | {"an old result": model(pc(), age=4000), "not checked yet": model(None, "none")}
    notes = pc() | {"secure_boot_certs": {"read": True, "notes": [{"id": i, "level": "warn", "text": "x"} for i in ("DBX-OLD", "KEK-2023")]}}
    states["the lists of Secure Boot are old"] = model(notes)
    return "\n".join(["# What the simple view says: examples\n\nMade by TGOS's real policy from states that were set up for the tests, not seen on a PC (UNIT). `tests/test_dashboard_simple.py` compares this "
                      "file with what the code writes, and says how to write it again.\n"] + [example(name, m) for name, m in states.items()])


def test_the_examples_are_what_the_code_writes():
    if os.environ.get("TGOS_WRITE_EXAMPLES"):
        EXAMPLES.write_text(examples())
    assert EXAMPLES.read_text() == examples()
