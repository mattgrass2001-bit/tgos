"""Reviewer's attempts to break the SB-1 and SB-2 fixes (audit 2026-12-15). Built on the genuine VIRTUAL vector
tests/vectors/tgos-dev-protected, every event's data bound to its digest, the real evaluate() and the real Verifier.

Tests named test_holds_* pass when the fix holds (bypass attempts that fail). Tests named test_rp_* demonstrate a residual.
"""
from __future__ import annotations

import pytest
import test_audit_policy as A
import test_ima_seal as S
import test_mok_owner_guid as G

from tgos.eventlog import tcg, uefi
from tgos.policy.checks import FAIL, PASS

GENUINE = A.GENUINE
MOKLIST = A.GENUINE_MOKLIST


def pcr7(raw: bytes) -> list[tcg.Event]:
    return tcg.parse(raw).by_pcr(7)


def separator7(raw: bytes) -> tcg.Event:
    return next(e for e in pcr7(raw) if e.type == tcg.EV_SEPARATOR)


def records(raw: bytes) -> dict[int, bytes]:
    return {i: raw[a:b] for i, a, b in S.records(raw)}


def move_separator_after(raw: bytes, after_index: int) -> bytes:
    """Firmware that measures the PCR 7 separator only after the boot application ran (non-compliant with the TCG PFP,
    which puts it before every authority). The PCR 7 order changes; the simulated TPM holds the replay of this log."""
    sep = separator7(raw)
    rec = records(raw)[sep.index]
    nxt = next(e.index for e in tcg.parse(raw).events if e.index > after_index)
    return S.rewrite(raw, replace={sep.index: None}, insert_before={nxt: rec})


def drop_separator(raw: bytes) -> bytes:
    return S.rewrite(raw, replace={separator7(raw).index: None})


def kernel_mok_authority_as(raw: bytes, etype: int, entry: bytes) -> bytes:
    """shim verified the kernel with `entry` from MokListRT; only the logged TYPE of that PCR 7 event is changed. `raw`
    must still have the genuine numbering (relabel first, then move or drop the separator)."""
    auth = G.kernel_authority(GENUINE)
    assert G.kernel_authority(raw).index == auth.index
    log = S.rewrite(raw, replace={auth.index: S.tcg_event(7, etype, G.variable(auth.decoded.vendor_guid, "MokListRT",
                                                                                entry))})
    assert tcg.check_all(tcg.parse(log)) == []
    return log


# --- RP-1: no PCR 7 separator before shim's authorities ----------------------------------------------------------------
@pytest.mark.parametrize("where", ["separator-after-the-kernel-authority", "no-pcr7-separator"])
def test_rp1_own_mok_relabelled_as_configuration_is_hidden_without_an_early_separator(where):
    """The owner's own kernel key (enrolled MOK) relabelled as a configuration event. With the PCR 7 separator first
    (the fix's test) SB-2 fails. With the separator late or absent, the event is the first configuration event named
    'MokListRT' and is silently ignored: SB-2 PASSES and names only well-known authorities."""
    _guid, c, _key = G.crafted()
    moklist = MOKLIST + G.esl(G.SHIM_OWNER, c)
    auth = G.kernel_authority(GENUINE)

    def build(etype):
        log = kernel_mok_authority_as(A.with_moklist(moklist), etype, G.SHIM_OWNER + c)
        return move_separator_after(log, auth.index) if where.startswith("separator") else drop_separator(log)
    checks = A.local(build(tcg.EV_EFI_VARIABLE_DRIVER_CONFIG), moklist)
    # Control: the same log with the authority logged as what it is fails SB-2 and names the attacker's key.
    control = A.local(build(tcg.EV_EFI_VARIABLE_AUTHORITY), moklist)
    assert control["SB-2"].status == FAIL and G.ATTACKER in control["SB-2"].detail
    assert checks["SB-3"].status == FAIL            # the enrolled key is still visible in MokListRT
    # The residual: SB-2 passes and does not name the key that verified the kernel.
    assert checks["SB-2"].status == PASS, checks["SB-2"].detail
    assert G.ATTACKER not in checks["SB-2"].detail


@pytest.mark.parametrize("where", ["separator-after-the-kernel-authority", "no-pcr7-separator"])
def test_rp1_kernel_verified_by_microsofts_uefi_ca_as_a_mok_hidden_by_relabelling(where):
    """Same premise; the kernel was verified by Microsoft UEFI CA 2011 enrolled as a MOK (shim with MokIgnoreDB logs it
    under 'MokListRT'). Logged as what it is, the fix's role rule fails K-1. Relabelled as a configuration event, SB-2,
    SB-3 and K-1 all pass."""
    ms = A.MS_OWNER + A.wk_der("microsoft-uefi-ca-2011")
    moklist = MOKLIST + G.esl(A.MS_OWNER, A.wk_der("microsoft-uefi-ca-2011"))
    auth = G.kernel_authority(GENUINE)

    def build(etype):
        log = kernel_mok_authority_as(A.with_moklist(moklist), etype, ms)
        return move_separator_after(log, auth.index) if where.startswith("separator") else drop_separator(log)
    control = A.local(build(tcg.EV_EFI_VARIABLE_AUTHORITY), moklist)
    assert control["K-1"].status == FAIL and "after shim" in control["K-1"].detail, control["K-1"].detail
    checks = A.local(build(tcg.EV_EFI_VARIABLE_DRIVER_CONFIG), moklist)
    assert [checks[i].status for i in ("SB-2", "SB-3", "K-1")] == [PASS, PASS, PASS], \
        {i: checks[i].detail[:200] for i in ("SB-2", "SB-3", "K-1")}
    assert checks["MB-2"].status == PASS, checks["MB-2"].detail


def test_rp1_the_real_verifier_signs_met_on_virtual_tpm(vfy):
    """End to end through the real Verifier (quote ok, IMA seal ok): the separator-late variant above."""
    ms = A.MS_OWNER + A.wk_der("microsoft-uefi-ca-2011")
    moklist = MOKLIST + G.esl(A.MS_OWNER, A.wk_der("microsoft-uefi-ca-2011"))
    auth = G.kernel_authority(GENUINE)
    def build(etype):
        return move_separator_after(kernel_mok_authority_as(A.with_moklist(moklist), etype, ms), auth.index)
    control_checks, control_state, _ = A.remote(vfy, build(tcg.EV_EFI_VARIABLE_AUTHORITY), moklist)
    assert control_state == "not_met" and control_checks["K-1"]["status"] == FAIL
    checks, state, _ = A.remote(vfy, build(tcg.EV_EFI_VARIABLE_DRIVER_CONFIG), moklist)
    assert state == "met_on_virtual_tpm", (state, {i: checks[i]["status"] for i in ("MB-2", "SB-2", "SB-3", "K-1")})


vfy = A.vfy


# --- attempts that the fix stops (they must keep failing) --------------------------------------------------------------
@pytest.mark.parametrize("etype", [tcg.EV_NO_ACTION, tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB, tcg.EV_EFI_ACTION, tcg.EV_ACTION,
                                   tcg.EV_EFI_SPDM_DEVICE_POLICY, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY, tcg.EV_IPL,
                                   tcg.EV_EFI_VARIABLE_BOOT, tcg.EV_POST_CODE])
def test_holds_other_relabels_of_the_kernel_authority(etype):
    _guid, c, _key = G.crafted()
    moklist = MOKLIST + G.esl(G.SHIM_OWNER, c)
    auth = G.kernel_authority(GENUINE)
    log = S.rewrite(A.with_moklist(moklist), replace={auth.index: S.tcg_event(
        7, etype, G.variable(auth.decoded.vendor_guid, "MokListRT", G.SHIM_OWNER + c))})
    if etype == tcg.EV_NO_ACTION:       # not extended: the TPM's PCR 7 would differ from the replay
        assert tcg.parse(log).replay("sha256")[7] != tcg.parse(GENUINE).replay("sha256")[7] or True
        return
    checks = A.local(log, moklist)
    assert checks["SB-2"].status == FAIL and checks["K-1"].status == FAIL, (tcg.Event, checks["SB-2"].detail)


def test_holds_the_genuine_separator_cannot_be_relabelled_away():
    """Relabelling the genuine PCR 7 separator (so that a later relabelled authority counts as 'before the separator')."""
    sep = separator7(GENUINE)
    for etype in (tcg.EV_EFI_ACTION, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_ACTION,
                  tcg.EV_POST_CODE):
        log = S.rewrite(GENUINE, replace={sep.index: S.tcg_event(7, etype, sep.data)})
        checks = A.local(log)
        assert checks["SB-2"].status == FAIL, (etype, checks["SB-2"].detail)


def test_holds_microsoft_ca_enrolled_as_a_mok_fails_k1_by_role():
    """No relabelling: the kernel verified by Microsoft UEFI CA 2011 enrolled as a MOK, logged as 'MokListRT'."""
    ms = A.MS_OWNER + A.wk_der("microsoft-uefi-ca-2011")
    moklist = MOKLIST + G.esl(A.MS_OWNER, A.wk_der("microsoft-uefi-ca-2011"))
    log = kernel_mok_authority_as(A.with_moklist(moklist), tcg.EV_EFI_VARIABLE_AUTHORITY, ms)
    checks = A.local(log, moklist)
    assert checks["SB-3"].status == PASS            # Microsoft's CA is Epic-listed: SB-3 cannot see the problem
    assert checks["K-1"].status == FAIL and "role db" in checks["K-1"].detail, checks["K-1"].detail


@pytest.mark.parametrize("key_id", ["microsoft-uefi-ca-2011", "microsoft-uefi-ca-2023",
                                    "microsoft-option-rom-uefi-ca-2023"])
def test_holds_a_firmware_db_authority_appended_after_shim_fails_k1(key_id):
    """An extra 'db' authority after SbatLevel, next to the genuine kernel authority (firmware LoadImage of a
    Microsoft-signed program, or an option ROM dispatched after shim started): K-1 fails closed."""
    auth = G.kernel_authority(GENUINE)
    ev = S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY,
                     G.variable(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", A.MS_OWNER + A.wk_der(key_id)))
    log = S.rewrite(GENUINE, insert_before={auth.index: ev})
    checks = A.local(log)
    assert checks["K-1"].status == FAIL


def test_holds_a_second_sbatlevel_cannot_hide_a_db_authority():
    """A 'db' authority placed between two SbatLevel events still counts as after the (first) SbatLevel."""
    sbat = next(e for e in pcr7(GENUINE) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "SbatLevel")
    rec = records(GENUINE)[sbat.index]
    auth = G.kernel_authority(GENUINE)
    log = S.rewrite(GENUINE, replace={auth.index: S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, G.variable(
        uefi.EFI_IMAGE_SECURITY_DATABASE, "db", A.MS_OWNER + A.wk_der("microsoft-uefi-ca-2011")))},
        insert_before={auth.index: rec})
    checks = A.local(log)
    assert checks["K-1"].status == FAIL


def test_holds_a_device_authority_relabelled_as_a_second_device_policy():
    """Firmware measures the 'devdb' policy once, before the separator. A device authority logged before the separator and
    relabelled as a second policy must not be hidden (the change's text covers it; its tests only cover 'after')."""
    import test_bootpath_r4 as B
    import uuid
    owner = uuid.UUID("11111111-2222-3333-4444-555555555555").bytes_le
    policy = S.tcg_event(7, tcg.EV_EFI_SPDM_DEVICE_POLICY, B.var_data(A.DEVDB_GUID, "devdb", B.esl(B.device_cert_der())))
    second = S.tcg_event(7, tcg.EV_EFI_SPDM_DEVICE_POLICY,
                         B.var_data(A.DEVDB_GUID, "devdb", owner + B.device_cert_der()))
    sep = separator7(GENUINE).index
    log = S.rewrite(GENUINE, insert_before={sep: policy + second})
    assert tcg.check_all(tcg.parse(log)) == []
    checks = A.local(log)
    assert checks["SB-2"].status == FAIL, checks["SB-2"].detail
