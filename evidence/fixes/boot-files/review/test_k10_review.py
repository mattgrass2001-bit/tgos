"""Independent review of K-10 (commits 8054a83..85b48a2, E-211): attempts to break the rule "kernel and initrd of a
published TGOS release".

Run from the repository's root:
  PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider evidence/fixes/boot-files/review/test_k10_review.py

This module lies outside tests/, so tests/conftest.py (which adds the Fedora test vectors' kernel to the list) never
applies here: every test reads data/reference/boot-files.json or a list it builds itself.

Naming:
  test_holds_*   an attack that K-10 refuses, or an honest boot it accepts, as it should (passes on 85b48a2);
  test_rbN_*     a finding of REPORT.md. `xfail(strict=True)` marks a property the reviewer expects and the code does
                 not have: the test turns into a failure (XPASS) once the code is changed, so it must then be updated.
                 A `test_rbN_demo_*` shows current behaviour that is a design question, not a bug.
All data are the lab vectors (OVMF + swtpm): UNIT/VIRTUAL.
"""
from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

import pytest

import test_ima_seal as S
from test_boot_files import (INITRD_735, INITRD_EV, K735_AUTH, K735_FILE, KERNEL_EV, LIST, OTHER, PROT, VEC, append,
                             event, k10, local, pcr9, raw, redigest)
from test_bootpath_r4 import honest, runtime, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import bootfiles, measured
from tgos.policy.checks import FAIL, NA, PASS
from tgos.policy.wellknown import ShimAllowlist, WellKnownKeys

pytestmark = pytest.mark.real_boot_files

ROOT = Path(__file__).resolve().parents[4]
EV_NO_ACTION = 0x03


# --- helpers ------------------------------------------------------------------------------------------------------------
def entries() -> list[bootfiles.BootFiles]:
    return [bootfiles._entry(e) for e in json.loads(LIST.read_text())["entries"]]


def with_list(lst: list[bootfiles.BootFiles], source: str = "review list") -> WellKnownKeys:
    wk = WellKnownKeys.load()
    wk.bootfiles = bootfiles.BootFilesList(lst, source)
    return wk


def edit_cmdline(log: bytes, old: str, new: str) -> bytes:
    """Re-measure GRUB's 'linux' command and kernel_cmdline with `old` replaced by `new`, exactly as GRUB measures them
    (the text after the label is hashed). Models a person who edits the boot entry."""
    edits = {}
    for e in tcg.parse(log).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            body = text[len(prefix):]
            assert old in body
            body = body.replace(old, new)
            edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + body).encode() + b"\x00", body.encode())
    return S.rewrite(log, edits)


def forged(vfy, vm: str, booted: bytes, shown: bytes, kernel_started: bytes | None = None) -> dict:  # noqa: F811
    """The REAL Verifier when the TPM holds the replay of `booted` (what really happened, post-boot extensions
    included) and the attester sends `shown`. IMA's boot_aggregate is of `kernel_started` (the log as it stood when
    the kernel started; default `booted`)."""
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(vm), S.aggregate(kernel_started or booted))
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: v for p, v in tcg.parse(booted).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return S.appraise(vfy, vm, shown, pcrs, ima_bytes, runtime=runtime(vm))


# =========================================================================================================================
# A. False passes that K-10 refuses
# =========================================================================================================================
def test_holds_a_hidden_exchanged_initrd_relabelled_no_action_does_not_pass(vfy):  # noqa: F811
    """Boot with another initrd, extend PCR 9 with the published initrd's digest after boot, and show a log in which
    the real initrd measurement is relabelled EV_NO_ACTION (which replay skips). The TPM's PCR 9 still holds the real
    extension, so the shown log does not replay to it: nothing passes."""
    booted_at_start = redigest(raw(), INITRD_EV, OTHER)
    booted = append(booted_at_start, pcr9(9, INITRD_735))
    e = event(booted, INITRD_EV)
    shown = redigest(booted, INITRD_EV, OTHER, data=e.data, etype=EV_NO_ACTION)
    mb = measured.interpret(tcg.parse(shown), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert [d for _, d in mb.pcr9_digests][-2:] == [K735_FILE, INITRD_735]      # the shown log alone would pass ...
    res = forged(vfy, PROT, booted, shown, kernel_started=booted_at_start)
    c = S.by_id(res)
    assert not res["quote"]["ok"] and c["K-10"]["status"] == FAIL, c["K-10"]                     # ... but is not bound
    assert res["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "not_met"


def test_holds_an_initrd_measurement_moved_to_an_unquoted_pcr_does_not_pass(vfy):  # noqa: F811
    """The same, with the real initrd measurement moved to PCR 16 in the shown log (not quoted, not replayed)."""
    booted_at_start = redigest(raw(), INITRD_EV, OTHER)
    booted = append(booted_at_start, pcr9(9, INITRD_735))
    e = event(booted, INITRD_EV)
    shown = S.rewrite(booted, replace={INITRD_EV: pcr9(16, OTHER, e.data)})
    res = forged(vfy, PROT, booted, shown, kernel_started=booted_at_start)
    assert S.by_id(res)["K-10"]["status"] == FAIL and not res["quote"]["ok"]


def test_holds_the_published_initrd_extended_after_boot_fails_locally():
    """Locally: exchanged initrd, then root extends PCR 9 with the published initrd (log and TPM agree)."""
    k = k10(append(redigest(raw(), INITRD_EV, OTHER), pcr9(9, INITRD_735)))
    assert k.status == FAIL and "is not the published initrd" in k.detail, k.detail


def test_holds_no_action_records_between_kernel_and_initrd_change_nothing():
    """EV_NO_ACTION records are never extended: one between the kernel file and the initrd neither passes a bad boot
    nor fails a good one."""
    noise = pcr9(9, OTHER, etype=EV_NO_ACTION)
    assert k10(S.rewrite(raw(), insert_before={INITRD_EV: noise})).status == PASS
    assert k10(append(raw(), noise)).status == PASS
    assert k10(S.rewrite(redigest(raw(), INITRD_EV, OTHER), insert_before={INITRD_EV: pcr9(9, INITRD_735,
                                                                                        etype=EV_NO_ACTION)})).status == FAIL


def test_holds_an_entry_with_two_initrds_needs_both_and_nothing_else():
    two = [dataclasses.replace(e, initrd_sha256=(e.initrd_sha256[0], OTHER)) if e.image == "tgos" and
           e.vmlinuz_sha256 == K735_FILE else e for e in entries()]
    wk = with_list(two)
    assert k10(raw(), wk=wk).status == FAIL                                   # only the first of the two
    assert k10(append(raw(), pcr9(9, OTHER)), wk=wk).status == PASS
    assert k10(append(raw(), pcr9(9, OTHER), pcr9(9, OTHER)), wk=wk).status == FAIL


def test_holds_duplicate_entries_and_a_skipped_bad_entry_change_nothing(tmp_path):
    data = json.loads(LIST.read_text())
    data["entries"] = data["entries"] + data["entries"] + [{"image": "x"}]
    (tmp_path / "boot-files.json").write_text(json.dumps(data))
    lst = bootfiles.BootFilesList.load(tmp_path / "boot-files.json")
    assert len(lst) == 8 and len(lst.skipped) == 1
    wk = WellKnownKeys.load()
    wk.bootfiles = lst
    assert k10(raw(), wk=wk).status == PASS
    assert k10(redigest(raw(), INITRD_EV, OTHER), wk=wk).status == FAIL


def test_holds_a_malformed_list_next_to_the_shim_allowlist_does_not_fall_back_to_the_default(tmp_path):
    """A verifier whose own list is broken does not silently use the repository copy: K-10 fails."""
    shutil.copy(ROOT / "data/reference/shim-allowlist.json", tmp_path / "shim-allowlist.json")
    (tmp_path / "boot-files.json").write_text("{broken")
    wk = WellKnownKeys.load()
    wk.shims = ShimAllowlist.load(tmp_path / "shim-allowlist.json")
    k = k10(raw(), wk=wk)
    assert k.status == FAIL and "nothing passes" in k.detail, k.detail


def test_holds_the_kernel_of_another_release_with_this_releases_initrd_fails():
    """A cross-release pair (7.3.5 kernel, 7.3.6 initrd): both published, but never together."""
    i736 = next(e for e in entries() if e.image == "tgos" and e.kernel_version.startswith("7.3.6")).initrd_sha256[0]
    k = k10(redigest(raw(), INITRD_EV, i736))
    assert k.status == FAIL and "is not the published initrd" in k.detail, k.detail


def test_holds_the_kernel_file_of_another_release_under_this_pcr4_kernel_fails():
    k736_file = next(e for e in entries() if e.kernel_version.startswith("7.3.6")).vmlinuz_sha256
    assert k10(redigest(raw(), KERNEL_EV, k736_file)).status == FAIL


# =========================================================================================================================
# B. Findings
# =========================================================================================================================
def test_rb1_demo_without_the_protected_marker_an_exchanged_initrd_still_gives_met(vfy):  # noqa: F811
    """RB-1 (design scope). Root rebuilds the initrd and boots the protected entry's line WITHOUT the word
    tgos.mode=protected (every parameter Epic's list needs is kept). K-10 and PM-2 are n/a, and the verdict is what it
    was before K-10: `met` locally (the harness's runtime is an honest desktop), `met_on_virtual_tpm` from the real
    Verifier (swtpm). The same holds for the real Verifier. So the verdict alone
    never tells a consumer that the initrd is a published one; only K-10 == pass does."""
    line = edit_cmdline(raw(), " tgos.mode=protected", "")
    attack = redigest(line, INITRD_EV, OTHER)
    c, v = local(attack)
    assert c["K-10"].status == NA and c["PM-2"].status == NA, (c["K-10"].detail, c["PM-2"].detail)
    assert v["state"] == "met", v          # local harness: runtime of an honest desktop (no VM detected)
    res = honest(vfy, PROT, attack)
    rc = S.by_id(res)
    assert rc["K-10"]["status"] == NA and S.state(res) == "met_on_virtual_tpm", (rc["K-10"], res["verdicts"])
    good, _ = local(raw())                                         # the control: the protected boot with it fails
    assert good["K-10"].status == PASS and local(redigest(raw(), INITRD_EV, OTHER))[1]["state"] == "not_met"


@pytest.fixture
def installed_ostree(tmp_path, monkeypatch):
    """A booted ostree system whose installed list (sibling of the installed shim allowlist, = DEFAULT_BOOT_FILES)
    withdrew the 7.3.5 kernel, and whose rollback deployment still has the list of the release that shipped it."""
    inst = tmp_path / "usr/lib/tgos/data/reference"
    inst.mkdir(parents=True)
    shutil.copy(ROOT / "data/reference/shim-allowlist.json", inst / "shim-allowlist.json")
    data = json.loads(LIST.read_text())
    for e in data["entries"]:
        if e["vmlinuz_authenticode_sha256"] == K735_AUTH:
            e["withdrawn"] = "CVE-2099-0001: lockdown bypass (review test)"
    (inst / "boot-files.json").write_text(json.dumps(data))
    older = tmp_path / "ostree/deploy/default/deploy" / ("a" * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES
    older.parent.mkdir(parents=True)
    older.write_text(LIST.read_text())                                       # the release that shipped 7.3.5
    (tmp_path / "run").mkdir()
    (tmp_path / "run/ostree-booted").write_text("")
    monkeypatch.setattr(bootfiles, "DEFAULT_BOOT_FILES", inst / "boot-files.json")
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path / "run/ostree-booted")
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", tmp_path / "ostree/deploy")
    wk = WellKnownKeys.load()
    wk.shims = ShimAllowlist.load(inst / "shim-allowlist.json")
    return {"wk": wk, "older": older, "booted": tmp_path / "run/ostree-booted"}


def test_rb2_control_the_withdrawal_works_without_another_deployment(installed_ostree):
    installed_ostree["booted"].unlink()                 # not an ostree boot: the installed list alone
    k = k10(raw(), wk=installed_ostree["wk"])
    assert k.status == FAIL and "was withdrawn" in k.detail, k.detail


@pytest.mark.xfail(strict=True, reason="RB-2: the union keeps the older list's copy of the entry, so a withdrawal in "
                                       "the installed list is undone by any deployment that still lists it")
def test_rb2_a_withdrawal_survives_the_union_with_older_deployments(installed_ostree):
    lst = bootfiles.boot_files_for(installed_ostree["wk"])
    assert any(e.withdrawn for e in lst.entries)
    k = k10(raw(), wk=installed_ostree["wk"])
    assert k.status == FAIL and "was withdrawn" in k.detail, k.detail


def test_rb2_demo_the_union_lets_an_older_list_undo_the_withdrawal(installed_ostree):
    k = k10(raw(), wk=installed_ostree["wk"])
    assert k.status == PASS, k.detail


def test_rb3_demo_any_file_under_the_deploy_root_counts_locally(installed_ostree, tmp_path):
    """RB-3: locally, a list in ANY directory that matches /ostree/deploy/*/deploy/*/usr/lib/tgos/data/reference/
    counts, with no check of where it came from (root can write there; `rpm-ostree rebase` to any image adds one too).
    An exchanged initrd then passes local K-10. Remote verifiers are not affected (the attester's files never count)."""
    installed_ostree["older"].unlink()
    planted = installed_ostree["older"].parents[6] / "planted" / bootfiles.DEPLOYMENT_BOOT_FILES
    planted.parent.mkdir(parents=True)
    data = json.loads(LIST.read_text())
    data["entries"] = [dict(data["entries"][0], initrd=[{"sha256": OTHER}], withdrawn="")]
    planted.write_text(json.dumps(data))
    k = k10(redigest(raw(), INITRD_EV, OTHER), wk=installed_ostree["wk"])
    assert k.status == PASS, k.detail


def test_rb4_demo_a_verifier_on_an_ostree_host_also_reads_its_deployments_lists(installed_ostree):
    """RB-4: boot_files_for() does not know the appraisal mode. A remote verifier that runs on a booted TGOS PC with the
    installed data (E-064 ran it so) unions that host's deployment lists too. The module docstring says 'A remote
    verifier uses its own copy only'."""
    lst = bootfiles.boot_files_for(installed_ostree["wk"])
    assert str(installed_ostree["older"]) in lst.source


def test_holds_a_verifier_pinned_to_its_own_list_ignores_the_hosts_deployments(installed_ostree, tmp_path):
    """Closes planted fault M12 (mutants-85b48a2.txt): with its own boot-files.json next to its shim allowlist, a
    verifier on a booted ostree host reads that file only."""
    pinned = tmp_path / "verifier"
    pinned.mkdir()
    shutil.copy(ROOT / "data/reference/shim-allowlist.json", pinned / "shim-allowlist.json")
    shutil.copy(LIST, pinned / "boot-files.json")
    wk = WellKnownKeys.load()
    wk.shims = ShimAllowlist.load(pinned / "shim-allowlist.json")
    assert bootfiles.boot_files_for(wk).source == str(pinned / "boot-files.json")


def test_rb4_demo_on_a_tgos_host_the_repository_tests_read_the_installed_lists(tmp_path, monkeypatch):
    """RB-4, test portability: CLAUDE.md runs the unit tests on the development PC, which runs TGOS. Once a release with
    boot-files.json is installed there, the repository's default list is unioned with the PC's deployments, and
    tests/test_boot_files.py::test_the_verifier_reads_its_own_list (source == the repository's file) fails."""
    older = tmp_path / "ostree/deploy/default/deploy" / ("b" * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES
    older.parent.mkdir(parents=True)
    older.write_text(LIST.read_text())
    (tmp_path / "ostree-booted").write_text("")
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path / "ostree-booted")
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", tmp_path / "ostree/deploy")
    assert bootfiles.boot_files_for(WellKnownKeys.load()).source != str(LIST.resolve())


def _initrd_command_replaced_by(log: bytes, command: str) -> bytes:
    """GRUB's measured 'initrd <files>' command (PCR 8, digest-bound) replaced by '<command> <the same files>'; PCR 9 keeps
    the measurement of the file, as GRUB's file verifier measures every file a command reads."""
    e = next(ev for ev in tcg.parse(log).by_pcr(8) if ev.data.startswith(b"grub_cmd: initrd "))
    body = e.data.rstrip(b"\x00").decode()[len("grub_cmd: "):].replace("initrd ", command + " ", 1)
    return S.rewrite(log, {e.index: S.tcg_event(8, tcg.EV_IPL, ("grub_cmd: " + body).encode() + b"\x00", body.encode())})


def test_rb5_demo_the_initrd_file_read_by_another_grub_command_passes():
    """RB-5: K-10 reads only PCR 9's digests. A boot entry that reads the published initramfs with `cat` instead of
    `initrd` gives the same PCR 9 sequence, so K-10 (and MB-2, K-1, K-6) pass, although GRUB gave the kernel no initrd.
    PCR 8 holds GRUB's command text, digest-bound, so K-10 could tell."""
    c, v = local(_initrd_command_replaced_by(raw(), "cat"))
    assert c["K-10"].status == PASS and v["state"] == "met", (c["K-10"].detail, v)


@pytest.mark.xfail(strict=True, reason="RB-5: K-10 does not require GRUB's PCR 8 'initrd' command to have loaded the "
                                       "files it finds after the kernel in PCR 9")
def test_rb5_k10_requires_grubs_initrd_command():
    assert k10(_initrd_command_replaced_by(raw(), "cat")).status == FAIL


def test_rb6_demo_a_remote_result_names_the_verifiers_file_path(vfy):  # noqa: F811
    """RB-6: the signed result's K-10 detail and evidence carry the verifier's absolute path of its list (here the
    checkout's). A verifier run from a home directory writes that path into every result it signs and sends."""
    res = honest(vfy, PROT, raw())
    k = S.by_id(res)["K-10"]
    assert str(LIST.resolve()) in k["detail"] and k["evidence"]["reference"] == str(LIST.resolve())


def test_rb7_demo_the_dashboard_files_k10_under_other_checks():
    """RB-7: K-10 counts in the verdict but the dashboard shows it in the group 'Other checks', and its text about what
    counts names only K-6 and PM-2."""
    from test_dashboard_model import make
    from test_games_profile import current_status, real_games
    from tgos.dashboard import model
    m = make(current_status(), gm=real_games())
    other = next(g for g in m.groups if g.id == "other")
    assert [r.id for r in other.rows] == ["K-10"]
    assert "K-10" not in model.GATING_TEXT


def test_rb1_demo_k10_does_not_pin_the_deployment():
    """RB-1, second half: K-10 reads PCR 4 and PCR 9 only. The measured `ostree=` word that selects the deployment (any
    image built on the same Bazzite base has the same kernel and initramfs) is not read: another deployment passes."""
    other = edit_cmdline(raw(), "/0 ", "/1 ")              # ostree=/ostree/boot.0/default/<bootcsum>/1: deployment 1
    assert k10(other).status == PASS


def test_rb12_demo_k10_reads_unbound_pcr4_and_pcr8_facts():
    """RB-12 (note): only PCR 9's binding is checked; with PCR 4 or PCR 8 outside the bound set K-10 still passes (the
    verdict fails on MB-1 in that case)."""
    for drop in (4, 8):
        assert k10(raw(), bound=tuple(p for p in REQUIRED_BOUND_PCRS if p != drop)).status == PASS
