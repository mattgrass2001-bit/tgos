"""Which TPM firmware has the two flaws of the TPM 2.0 reference code of August 2026 (tgos.status.tpmrefcode, KI-405, D-367): the makers' lists as
tables, what `tgos status`, the dashboard and the Windows pre-check say, and the remote check TPM-2, which never decides. No real TPM is used."""
from __future__ import annotations

import pytest

from tgos.dashboard import simple
from tgos.policy.baseline import BASELINES
from tgos.policy.checks import VERDICT_CHECKS
from tgos.policy.tpmfirmware import tpm_firmware_check
from tgos.status import tpminfo, tpmrefcode
from tgos.status.tpmrefcode import AFFECTED, CLEAR, UNKNOWN, Flaws

ZEN5 = ("AuthenticAMD", 0x1A, 0x44)


def version(*parts: int) -> int:
    a, b, c, d = (*parts, 0, 0, 0)[:4]
    return a << 48 | b << 32 | c << 16 | d


@pytest.mark.parametrize("maker, parts, credential, timing", [
    # Nuvoton SA-006: repaired in 7.2.4.1, and in 7.2.5.1 and above; SA-007: in 7.2.3.0 and above
    ("NTC", (7, 2, 2, 9), AFFECTED, AFFECTED), ("NTC", (7, 2, 3, 0), AFFECTED, CLEAR), ("NTC", (7, 2, 4, 0), AFFECTED, CLEAR),
    ("NTC", (7, 2, 4, 1), CLEAR, CLEAR), ("NTC", (7, 2, 5, 0), AFFECTED, CLEAR), ("NTC", (7, 2, 5, 1), CLEAR, CLEAR), ("NTC", (7, 2, 6, 0), CLEAR, CLEAR),
    ("NTC", (1, 3, 2, 8), UNKNOWN, UNKNOWN),
    # ST SB0081: never CVE-2026-6726; SA0080: every ST33TPHF2E and ST33TPHF20, and ST33TPHF2X before 1.771 and 2.771
    ("STM", (73, 20, 17568, 6684), CLEAR, AFFECTED), ("STM", (1, 769), CLEAR, AFFECTED), ("STM", (1, 771), CLEAR, CLEAR),
    ("STM", (2, 770), CLEAR, AFFECTED), ("STM", (2, 771), CLEAR, CLEAR), ("STM", (9, 257), CLEAR, UNKNOWN),
    # makers that name the repair by another version than the TPM's, or not at all
    ("AMD", (6, 32, 0, 6), UNKNOWN, UNKNOWN), ("INTC", (600, 18, 0, 0), UNKNOWN, UNKNOWN), ("IFX", (7, 85, 4555, 0), UNKNOWN, UNKNOWN),
])
def test_what_the_makers_say_about_a_tpms_version(maker, parts, credential, timing):
    assert tpmrefcode.by_tpm_version(maker, version(*parts)) == Flaws(credential, timing)


@pytest.mark.parametrize("me, credential, timing", [
    ((11, 8, 97), AFFECTED, AFFECTED), ((11, 9, 6), CLEAR, CLEAR), ((11, 12, 99), AFFECTED, AFFECTED), ((11, 13, 6), CLEAR, CLEAR), ((11, 22, 0), AFFECTED, AFFECTED),
    ((12, 0, 98), AFFECTED, CLEAR), ((12, 1, 5), CLEAR, CLEAR), ((13, 0, 75), AFFECTED, CLEAR), ((14, 1, 79), AFFECTED, CLEAR), ((14, 5, 61), AFFECTED, CLEAR),
    ((14, 5, 62), CLEAR, CLEAR), ((15, 0, 55), AFFECTED, CLEAR), ((16, 1, 37), AFFECTED, CLEAR), ((16, 1, 38), UNKNOWN, CLEAR), ((16, 1, 41), UNKNOWN, CLEAR),
    ((16, 1, 42), CLEAR, CLEAR), ((18, 0, 5), AFFECTED, CLEAR), ((19, 0, 10), AFFECTED, CLEAR), ((20, 0, 11), CLEAR, CLEAR), ((21, 0, 1), UNKNOWN, UNKNOWN),
    ((13, 30, 5), UNKNOWN, UNKNOWN), ((3, 1, 90), AFFECTED, AFFECTED), ((4, 0, 62), CLEAR, CLEAR), (None, UNKNOWN, UNKNOWN),
])
def test_intels_list_of_management_engine_versions(me, credential, timing):
    assert tpmrefcode.by_me_version(me) == Flaws(credential, timing)


@pytest.mark.parametrize("date, state", [("2026-05-07", AFFECTED), ("2025-11-30", AFFECTED), ("2026-05-08", UNKNOWN), ("2026-12-01", UNKNOWN), ("", UNKNOWN),
                                         ("05/07/2026", UNKNOWN), ("26-05-07", UNKNOWN)])
def test_an_amd_bios_from_before_amds_first_repair_cannot_have_it(date, state):
    assert tpmrefcode.by_bios_date(date) == Flaws(state, state)


def test_the_management_engines_version_as_the_kernel_shows_it(tmp_path):
    def shown(text):
        (tmp_path / "mei0").mkdir(exist_ok=True)
        (tmp_path / "mei0" / "fw_ver").write_text(text)
        return tpmrefcode.me_version(str(tmp_path / "mei*" / "fw_ver"))
    assert shown("0:16.1.25.2124\n0:16.1.25.2124\n0:16.1.25.2124\n") == (16, 1, 25)
    assert shown("16.1.25.2124\n") == (16, 1, 25)
    assert shown("") is None and shown("0:0.0\n") is None and shown("\0\xff" * 9) is None
    assert shown("0:0.0.0.0\n" * 3) is None                              # the engine did not answer the driver's question
    assert tpmrefcode.me_version(str(tmp_path / "none" / "fw_ver")) is None


BITLOCKER = "if Windows with BitLocker is on this PC, have its recovery key ready first."


def notes(maker: str, parts=(6, 32, 0, 6), date="", me=None, cpu=None, virtualization="none", vendor="") -> list[tpminfo.Note]:
    v = version(*parts)
    props = {tpminfo.PT_MANUFACTURER: int.from_bytes(maker.encode().ljust(4, b"\0"), "big"), tpminfo.PT_FIRMWARE_VERSION_1: v >> 32,
             tpminfo.PT_FIRMWARE_VERSION_2: v & 0xFFFFFFFF,
             **{p: int.from_bytes(vendor.encode()[4 * i:4 * i + 4].ljust(4, b"\0"), "big") for i, p in enumerate(tpminfo.PT_VENDOR_STRINGS)}}
    info = tpminfo.with_reference_code(tpminfo.describe(props, virtualization), date, me, cpu)
    return [n for n in info.notes if n.id.startswith("TPM-REF-CODE")]


@pytest.mark.parametrize("case, kind, level, words", [
    (dict(maker="AMD", date="2026-03-02", cpu=ZEN5), "", "warn", ("2026-03-02", "newest BIOS", "a desktop Ryzen 1000 or 2000, it names no repair", BITLOCKER)),
    (dict(maker="AMD", date="2026-09-01", cpu=ZEN5), "", "info", ("AGESA", "1.2.0.12 for the desktop Ryzen 4000 and 5000", "a desktop Ryzen 1000 or 2000, it names no repair", BITLOCKER)),
    (dict(maker="AMD"), "", "info", ("AGESA",)),
    (dict(maker="INTC", me=(14, 1, 70)), "-ME", "warn", ("14.1.70", "CVE-2026-6726. ", "a newer BIOS, or as a download of its own", BITLOCKER)),
    (dict(maker="INTC", me=(11, 8, 70)), "-ME", "warn", ("CVE-2026-6726 and CVE-2026-6727. ",)),
    (dict(maker="INTC", me=(16, 1, 40)), "-ME", "info", ("does not decide version 16.1.40", BITLOCKER)),
    (dict(maker="INTC"), "-ME", "info", ("could not be read", "as a download of its own", BITLOCKER)),                         # every Intel PC in the Windows pre-check
    (dict(maker="NTC", parts=(7, 2, 3, 1)), "-CHIP", "warn", ("CVE-2026-6726. ", "Get the TPM's firmware update", BITLOCKER)),
    (dict(maker="STM", parts=(1, 769)), "-CHIP", "warn", ("without the repair for CVE-2026-6727. ", "Get the TPM's firmware update", BITLOCKER)),
    (dict(maker="STM", parts=(73, 64)), "-CHIP", "info", ("has CVE-2026-6727 in every version and names no update", "nothing to do on this PC")),
    (dict(maker="STM", parts=(9, 257)), "-CHIP", "info", ("no TPM of its own has CVE-2026-6726", "Whether this TPM has CVE-2026-6727 is not known")),
    (dict(maker="IFX", parts=(7, 85)), "-CHIP", "info", ("Whether this TPM has CVE-2026-6726 or CVE-2026-6727 is not known",)),
    (dict(maker="MSFT"), "-CHIP", "info", ("not known",)),
    (dict(maker="MSFT", vendor="Pluton", date="2026-03-02", cpu=ZEN5), "", "warn", ("AMD gave the board makers",)),
    (dict(maker="MSFT", vendor="Pluton", date="2026-09-01", cpu=ZEN5), "", "info", ("whether it repairs the fTPM, Pluton or both",)),
])
def test_a_player_reads_what_to_do(case, kind, level, words):
    (n,) = notes(**case)
    assert (n.id, n.level) == ("TPM-REF-CODE" + kind, level) and n.sources and all(u.startswith("https://") for u in n.sources)
    assert [w for w in words if w not in n.text] == [] and "administrator rights" in n.text
    assert "1.3.0.1b" not in n.text                                          # AMD names it for the fTPM only
    assert (BITLOCKER in n.text) is any(w in n.text for w in ("newest BIOS", "newer BIOS", "firmware update"))       # every advice to update says it


@pytest.mark.parametrize("case", [dict(maker="INTC", me=(16, 1, 42)), dict(maker="NTC", parts=(7, 2, 5, 1)), dict(maker="STM", parts=(1, 771)), dict(maker="IBM", vendor="SW   TPM"),
                                  dict(maker="AMD", date="2026-03-02", virtualization="kvm")])
def test_nothing_is_said_about_repaired_and_virtual_tpms(case):
    assert notes(**case) == []


def test_a_tpm_that_could_not_be_read_gets_no_note():
    assert tpminfo.with_reference_code(tpminfo.TpmInfo(error="needs root"), "2020-01-01").notes == []


@pytest.mark.parametrize("kind, there, not_there", [("", "newest BIOS", "firmware"), ("-ME", "\"Intel ME\"", "TPM's"), ("-CHIP", "update of the TPM's firmware", "BIOS")])
def test_the_simple_view_names_the_update_that_the_maker_has(kind, there, not_there):
    title, what, do = simple.NOTES["TPM-REF-CODE" + kind]
    assert there in do and not_there not in do and "look again later" in do and simple.needs_the_key(do) and "CVE" not in title + what + do
    assert "2026" not in do                                                   # AMD's first repairs are from May, before the flaws were public


# --- the remote check --------------------------------------------------------------------------------------------------
def test_tpm_2_never_decides():
    assert "TPM-2" not in VERDICT_CHECKS
    assert all(c.check != "TPM-2" for b in BASELINES.values() for c in (*b.criteria, *b.reports))


@pytest.mark.parametrize("trust, maker, parts, status", [
    ("physical", b"NTC\0", (7, 2, 5, 1), "pass"), ("physical", b"NTC\0", (7, 2, 4, 0), "warn"), ("physical", b"STM ", (73, 20), "warn"),
    ("physical", b"AMD\0", (6, 32, 0, 6), "unknown"), ("physical", b"INTC", (600, 18), "unknown"), ("virtual", b"IBM\0", (0x2024, 0x125), "n/a"),
])
def test_tpm_2_from_the_quotes_firmware_version(trust, maker, parts, status):
    c = tpm_firmware_check(trust, maker.hex().upper(), version(*parts), True)
    assert (c.id, c.status, c.basis) == ("TPM-2", status, "tpm") and c.detail.endswith("Shown, not counted (D-367).")
    assert ("certified its key" in c.detail) is (status in ("warn", "unknown"))
    unproven = tpm_firmware_check(trust, maker.hex(), version(*parts), False)
    assert "certified its key" not in unproven.detail and unproven.status == ("unknown" if status == "pass" else status)
    assert ("is no proof" in unproven.detail) is (trust == "physical")
    assert ("BitLocker" in c.remediation) is (status == "warn" and maker != b"STM ")


@pytest.mark.parametrize("maker", ["", "NTC", "INTC", "4E54430", "0x494E5443", "NTC ", "FF", "4E54430A"])
def test_a_certificate_that_names_its_maker_in_another_way_changes_nothing(maker):
    """Nothing checks this text in a certificate with the TPM's EKU: TPM-2 raised for it, and the PC got no result at all."""
    c = tpm_firmware_check("physical", maker, version(7, 2, 5, 1), True)
    assert c.status == "unknown" and "firmware 7.2.5.1 has CVE-2026-6726 or CVE-2026-6727 is not known" in c.detail and "  " not in c.detail


def test_tpm_2_says_what_st_says():
    c = tpm_firmware_check("physical", b"STM ".hex(), version(9, 257), True)
    assert c.status == "unknown" and "no TPM of its own has CVE-2026-6726" in c.detail and "Whether STM firmware 9.257.0.0 has CVE-2026-6727 is not known" in c.detail


def test_tpm_2_says_nothing_about_a_tpm_that_is_not_proven():
    assert tpm_firmware_check("untrusted", "", None, False).status == "unknown"
