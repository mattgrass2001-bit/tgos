"""D-331 (E-641, KI-371): what a PC says of itself counts for the IOMMU and the BPF LSM only with the record of its start.

IO-1 and K-5 passed at a remote verifier when the measured line asked for the state and the PC reported it, and a report is only the
word of whoever runs the PC (KI-30). Since TGOS 0.1.9 the initrd writes the state into PCR 11 (K-13), and D-219 let it decide only for an
initrd marked `pins_deployment`, which no release has. Now the record of every initrd that makes one decides (`records_state`, read
from the file itself), and without a record the two checks are unknown. The initrds of 0.1.6 to 0.1.8 record
nothing: there the report counts until 2027-01-21, 30 days after 0.1.9 became the stable version."""
from __future__ import annotations

import dataclasses
import datetime
import json

import pytest
import test_deployment_pin as T
from conftest import NEVER_REFUSED, TODAY
from test_boot_files import LIST, fake_root, ref
from test_initramfs_contents import FILE, good_tree, image
from test_measured_state import CONTRADICTED, STATES, boot, changed
from test_pin_initrd_scripts import HEALTHY_POSTURE

from tgos.policy import bootfiles, initramfs, refusal
from tgos.policy.checks import FAIL, NOT_PROVEN, PASS, REMEDIATION, UNKNOWN

DAY = datetime.date.fromisoformat
RECORDS = {"records_state": True, "report_refusal": None}
OLD = {"report_refusal": refusal.Refusal(DAY("2027-01-21"), "0.1.9", DAY("2026-12-22"))}
OWN_WORD = ("IO-1", "K-5")


def judge(words, entry, mode="remote", **kw):
    return T.appraise(words=words, pins=False, entry=entry, mode=mode, **kw)


# --- an initrd that records the state, as every one since 0.1.9 ------------------------------------------------------
def test_a_published_initrds_record_decides_and_k11_still_waits():
    """`pins_deployment` stays the condition of K-11: what the system's files are is not shown (KI-314)."""
    c, v = judge(boot(), RECORDS)
    assert v["state"] == "met" and c["K-13"].status == PASS
    assert c["K-11"].status == UNKNOWN and c["K-11"].evidence["only_unproven"] is True
    for name in OWN_WORD:
        assert (c[name].status, c[name].basis, c[name].evidence["measured_state"]) == (PASS, "measured", "shown")
        assert "does not rest on the attester's report" in c[name].detail and NOT_PROVEN[name] not in c[name].detail


# What the development PC's initrd wrote on a start of the installed 0.1.9 (E-641, PHYSICAL: the measuring program's line in the journal).
REAL_PC = ("tgos-posture:v2;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;sig_enforce=Y;kexec_load_disabled=1;"
           "iommus=2;groups=DMA:30;no_group=none;kernel=7.3.6-ogc4.1.fc45.x86_64;mem_encrypt=0;identity=none")


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_the_word_of_a_real_pc_passes(mode):
    """The one PC that TGOS runs on keeps its `met`. (The vector's kernel is another one, so the word gets that name.)"""
    release = HEALTHY_POSTURE.split(";kernel=")[1].split(";")[0]
    c, v = judge(boot(REAL_PC.replace("7.3.6-ogc4.1.fc45.x86_64", release)), RECORDS, mode)
    assert v["state"] == "met" and c["K-13"].status == PASS and (c["IO-1"].basis, c["IO-1"].evidence["measured_state"]) == ("measured" if mode == "remote" else "measured+runtime", "shown")


@pytest.mark.parametrize("mode", ["remote", "local"])
@pytest.mark.parametrize("check, fields, why", CONTRADICTED)
def test_a_record_that_contradicts_the_report_decides(check, fields, why, mode):
    """The lie of KI-30: the IOMMU is off in the firmware, and root reports six groups."""
    c, v = judge(boot(changed(**fields)), RECORDS, mode)
    assert (c[check].status, c[check].basis) == (FAIL, "measured") and why in c[check].detail
    assert (v["state"], v["failing"]) == ("not_met", [check])


@pytest.mark.parametrize("words, kw, why", [
    (boot(None), {}, "PCR 11 holds no posture word"), (boot(), {"log": None}, "no PCR 11 log"),
    (boot(), {"pcr11": None}, "PCR 11 is not TPM-bound"), (boot(), {"pcr11": b"\x11" * 32}, ""),
    (["enter-initrd", T.PIN, "leave-initrd", HEALTHY_POSTURE, "ready"], {}, ""),
], ids=["no word", "log withheld", "not quoted", "log of another start", "word after the initrd"])
def test_a_pc_that_keeps_its_record_back_gets_no_yes(words, kw, why):
    c, v = judge(words, RECORDS, **kw)
    assert (v["state"], v["failing"], v["unverified"]) == ("not_met", [], ["K-5", "IO-1"])
    for name in OWN_WORD:
        assert c[name].status == UNKNOWN and "no such record could be read" in c[name].detail and why in c[name].detail
        assert c[name].remediation == REMEDIATION["no_record"] and c[name].evidence["measured_state"] == "no record"


def test_a_line_that_switches_the_recording_off_gets_no_yes_either():
    """systemd runs the initrd's measurement only for its own reading of tgos.mode=protected; K-10 takes the kernel's. Between them the
    initrd records nothing, and root could write the whole sequence afterward."""
    argv = [{"tgos.mode=protected": "tgos.mode=protectedx"}.get(w, w) for w in T.ARGV]
    c, v = judge(boot(), RECORDS, argv=argv)
    assert c["K-10"].status == PASS and v["unverified"] == ["K-5", "IO-1"] and "ConditionKernelCommandLine" in c["IO-1"].detail


def test_a_line_that_lets_the_firmware_add_units_gets_no_yes():
    """KI-146: without the word systemd takes units from the firmware's strings in the initrd too, so the published initrd alone does not say
    who wrote the record. K-6 does not count that the word is missing. Every version whose initrd records the state has it."""
    argv = [w for w in T.ARGV if w != "systemd.import_credentials=no"]
    c, v = judge(boot(), RECORDS, argv=argv)
    assert c["K-6"].status == PASS and v["unverified"] == ["K-5", "IO-1"] and "KI-146" in c["IO-1"].detail
    assert {c[n].remediation for n in OWN_WORD} == {REMEDIATION["no_import_word"]} and "tgos-restore-parameters" in REMEDIATION["no_import_word"]
    assert judge(boot(), OLD, argv=argv)[1]["state"] == "met" == judge(boot(), RECORDS, "local", argv=argv)[1]["state"]


@pytest.mark.parametrize("fields, why", [({"groups": "unknown:9"}, "9 unknown"), ({"groups": "DMA:3,unmanaged:20"}, "20 unmanaged"),
                                         ({"no_group": "?"}, "could not read the PCI devices without an IOMMU group")])
def test_a_record_that_does_not_show_the_translation_is_not_filled_up_by_the_report(fields, why):
    c, v = judge(boot(changed(**fields)), RECORDS)
    assert (v["state"], v["failing"], v["unverified"]) == ("not_met", [], ["IO-1"])
    assert "its record does not show it: " in c["IO-1"].detail and why in c["IO-1"].detail
    assert "no TPM measurement records the IOMMU state" not in c["IO-1"].detail                 # it did, and says something else
    assert judge(boot(changed(**fields)), RECORDS, "local")[1]["state"] == "met"


@pytest.mark.parametrize("no_group, named", [("0200:1", "1 of class 0200"), ("0108:2,0300:1", "2 of class 0108, 1 of class 0300")])
def test_a_device_without_a_group_passes_and_is_named(no_group, named):
    """The firmware's table of an honest PC can leave a device out. Nobody knows how many do, so it stays a pass, and the check says it."""
    c, v = judge(boot(changed(no_group=no_group)), RECORDS)
    assert v["state"] == "met" and c["IO-1"].basis == "measured+attester-reported"
    assert "leaves open: PCI devices without an IOMMU group" in c["IO-1"].detail and named in c["IO-1"].detail
    assert "no TPM measurement records the IOMMU state" not in c["IO-1"].detail


def test_locally_a_missing_record_changes_nothing():
    """The PC judges itself there, and every local check trusts its administrator."""
    c, v = judge(boot(None), RECORDS, "local")
    assert v["state"] == "met" and all(c[n].status == PASS for n in OWN_WORD)


# --- an initrd that records nothing ----------------------------------------------------------------------------------
def test_before_the_day_an_older_release_passes_and_is_told():
    c, v = judge(boot(None), OLD, today=DAY("2027-01-20"))
    assert v["state"] == "met"
    for name in OWN_WORD:
        assert c[name].status == PASS and "From 2027-01-21 on this report alone no longer counts" in c[name].detail
        assert "TGOS 0.1.9 brings the repair and became the stable version on 2026-12-22" in c[name].detail


@pytest.mark.parametrize("words", [boot(None), boot()], ids=["nothing in PCR 11", "root wrote the words itself"])
@pytest.mark.parametrize("day", ["2027-01-21", "2030-01-01"])
def test_from_the_day_on_it_does_not(day, words):
    """An initrd that measures nothing leaves PCR 11 to whoever gets root: words that say the right thing are no record of it."""
    c, v = judge(words, OLD, today=DAY(day))
    old_grub = ["K-1"] if DAY(day) >= DAY("2027-01-22") else []      # the vector's GRUB is an old one, with a day of its own (D-332)
    assert (v["state"], v["failing"], v["unverified"]) == ("not_met", old_grub, ["K-5", "IO-1"])
    assert all("since 2027-01-21 that is no longer accepted" in c[n].detail for n in OWN_WORD)


def test_an_initrd_that_the_list_says_nothing_of_is_never_believed():
    """The base's own initrd with a new kernel, say: no record, and no reason to wait."""
    c, v = judge(boot(), {"report_refusal": None})
    assert v["unverified"] == ["K-5", "IO-1"] and "records no such state." in c["IO-1"].detail
    assert all("measured_state" not in c[n].evidence for n in STATES if n not in OWN_WORD)
    c, v = judge(boot(), {"report_refusal": None}, "local")         # the PC's own view trusts its administrator (D-331, point 7)
    assert v["state"] == "met" and all(c[n].status == PASS for n in ("K-10", *OWN_WORD))


def test_the_day_is_the_judges_own_and_not_the_pcs(monkeypatch):
    """EvalContext.today is for tests alone: the verifier leaves it out, and the day is then its own clock's (UTC)."""
    assert judge(boot(None), OLD)[1]["state"] == "met"
    monkeypatch.setattr(refusal, "utc_today", lambda: DAY("2027-01-21"))
    assert judge(boot(None), OLD)[1]["state"] == "not_met"


# --- the list --------------------------------------------------------------------------------------------------------
def test_every_published_initrd_records_the_state_or_has_a_day():
    """The published files were read for it (evidence/judge-strictness/). A new entry must say which it is."""
    entries = json.loads(LIST.read_text())["entries"]
    assert {e["image"] for e in entries} == {"tgos", "tgos-nvidia"}
    for releases, e in ((tuple(e["releases"]), e) for e in entries):
        old = set(releases) <= {"0.1.6", "0.1.7", "0.1.8"}
        assert e["records_state"] is not old, releases
        assert e.get("report_refusal") == ({"from": "2027-01-21", "release": "0.1.9", "stable_since": "2026-12-22"} if old else None)
    assert bootfiles.BootFilesList.load(LIST).skipped == []


@pytest.mark.parametrize("change, why", [
    ({"records_state": "yes"}, "'records_state' must be true or false"),
    ({"report_refusal": {"from": "2027-01-20", "release": "0.1.9", "stable_since": "2026-12-22"}}, "earlier than 30 days"),
    ({"records_state": True, "report_refusal": {"from": "2027-01-21", "release": "0.1.9", "stable_since": "2026-12-22"}}, "only for an initrd"),
    ({"pins_deployment": True, "report_refusal": {"from": "2027-01-21", "release": "0.1.9", "stable_since": "2026-12-22"}}, "only for an initrd"),
])
def test_a_malformed_entry_is_skipped_so_its_pcs_do_not_pass(change, why, tmp_path):
    e = dict(json.loads(LIST.read_text())["entries"][0], **{"report_refusal": None, **change})
    with pytest.raises(ValueError, match=why):
        bootfiles._entry(e)
    (tmp_path / "l.json").write_text(json.dumps({"format": bootfiles.FORMAT, "entries": [e]}))
    got = bootfiles.BootFilesList.load(tmp_path / "l.json")
    assert not got.entries and why in got.skipped[0]


def test_an_entry_that_does_not_say_what_its_initrd_records_is_not_believed():
    e = {k: v for k, v in json.loads(LIST.read_text())["entries"][4].items() if k != "records_state"}
    assert bootfiles._entry(e).records_state is False


# --- what the file holds --------------------------------------------------------------------------------------------
def tree(**changes) -> dict:
    t = {**good_tree(), **{k: v for k, v in changes.items() if v is not None}}
    return {k: initramfs.Entry(*v) for k, v in t.items() if changes.get(k, 1) is not None}


PROGRAM = "usr/libexec/tgos-measure-deployment"


def test_the_initramfs_that_the_build_makes_records_the_state():
    assert initramfs.records_state(tree()) is True


@pytest.mark.parametrize("changes", [
    {PROGRAM: None}, {f"{initramfs.UNITS}/tgos-measure-deployment.service": None},
    {"etc/systemd/system/initrd.target.wants/tgos-measure-deployment.service": None},
    {PROGRAM: (FILE | 0o755, b"#!/bin/bash\n#   \"tgos-posture:v2;lockdown=<level>\n")},
    {PROGRAM: (FILE | 0o755, b"#!/bin/bash\necho \"tgos-posture:v1;lockdown=$l\"\n")},
], ids=["no program", "no unit", "never started", "only a comment", "version 1"])
def test_one_without_a_part_of_it_does_not(changes):
    assert initramfs.records_state(tree(**changes)) is False


@pytest.mark.parametrize("version", [b"v3", b"v10"])
def test_a_later_version_of_the_word_records_it_too(version):
    assert initramfs.records_state(tree(**{PROGRAM: (FILE | 0o755, b"echo \"tgos-posture:%s;lockdown=$l\"\n" % version)})) is True


@pytest.mark.parametrize("starts", [True, False])
def test_a_build_says_what_the_initramfs_it_just_made_records(starts, tmp_path):
    t = {k: v for k, v in good_tree().items() if starts or "initrd.target.wants/tgos-measure" not in k}
    root, listed = fake_root(tmp_path, initrd=image(tmp_path, t).read_bytes())
    got = bootfiles.own_initramfs_entries(root, "tgos", ref([dict(listed, initrd=[{"sha256": "a" * 64, "size": 9}])]), "base", "build")
    assert [e["records_state"] for e in got] == [starts]


def test_two_entries_with_the_same_files_must_say_the_same(tmp_path, capsys):
    from test_bootfiles_own_layers import ROOT
    import importlib.util
    spec = importlib.util.spec_from_file_location("bootfiles_tool_e641", ROOT / "tools/bootfiles.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    data = json.loads(LIST.read_text())
    data["entries"].append(dict(data["entries"][4], image="tgos-nvidia", records_state=False))
    (tmp_path / "l.json").write_text(json.dumps(data))
    assert tool.main(["--file", str(tmp_path / "l.json"), "verify"]) == 1
    assert "says something else about what its initrd records" in capsys.readouterr().err


def test_the_scaffolding_names_a_day_that_no_test_reaches():
    assert NEVER_REFUSED.first_day.year == 2999 and refusal.utc_today() == TODAY
    assert dataclasses.replace(NEVER_REFUSED, first_day=TODAY).in_force(TODAY) and ref([]).entries == []
