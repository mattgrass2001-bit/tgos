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

ZEN5, ZEN1 = ("AuthenticAMD", 0x1A, 0x44), ("AuthenticAMD", 0x17, 0x08)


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
    assert tpmrefcode.me_version(str(tmp_path / "none" / "fw_ver")) is None


def notes(maker: str, parts=(6, 32, 0, 6), date="", me=None, cpu=None, virtualization="none", vendor="") -> list[tpminfo.Note]:
    v = version(*parts)
    props = {tpminfo.PT_MANUFACTURER: int.from_bytes(maker.encode().ljust(4, b"\0"), "big"), tpminfo.PT_FIRMWARE_VERSION_1: v >> 32,
             tpminfo.PT_FIRMWARE_VERSION_2: v & 0xFFFFFFFF,
             **{p: int.from_bytes(vendor.encode()[4 * i:4 * i + 4].ljust(4, b"\0"), "big") for i, p in enumerate(tpminfo.PT_VENDOR_STRINGS)}}
    info = tpminfo.with_reference_code(tpminfo.describe(props, virtualization), date, me, cpu)
    return [n for n in info.notes if n.id == "TPM-REF-CODE"]


@pytest.mark.parametrize("case, level, words", [
    (dict(maker="AMD", date="2026-03-02", cpu=ZEN5), "warn", ("2026-03-02", "newest BIOS", "BitLocker")),
    (dict(maker="AMD", date="2026-03-02", cpu=ZEN1), "warn", ("Ryzen 1000 and 2000",)),
    (dict(maker="AMD", date="2026-09-01", cpu=ZEN5), "info", ("AGESA", "1.2.0.12")),
    (dict(maker="AMD"), "info", ("AGESA",)),
    (dict(maker="INTC", me=(14, 1, 70)), "warn", ("14.1.70", "CVE-2026-6726. ", "newest BIOS", "BitLocker")),
    (dict(maker="INTC", me=(11, 8, 70)), "warn", ("CVE-2026-6726 and CVE-2026-6727. ",)),
    (dict(maker="INTC", me=(16, 1, 40)), "info", ("does not decide version 16.1.40",)),
    (dict(maker="INTC"), "info", ("could not be read",)),
    (dict(maker="NTC", parts=(7, 2, 3, 1)), "warn", ("CVE-2026-6726. ", "firmware update", "BitLocker")),
    (dict(maker="IFX", parts=(7, 85)), "info", ("not known",)), (dict(maker="MSFT"), "info", ("not known",)),
    (dict(maker="MSFT", vendor="Pluton", date="2026-03-02", cpu=ZEN5), "warn", ("AMD gave the board makers",)),
])
def test_a_player_reads_what_to_do(case, level, words):
    (n,) = notes(**case)
    assert n.level == level and all(w in n.text for w in words) and n.sources and all(u.startswith("https://") for u in n.sources)
    assert "administrator rights" in n.text


@pytest.mark.parametrize("case", [dict(maker="INTC", me=(16, 1, 42)), dict(maker="NTC", parts=(7, 2, 5, 1)), dict(maker="STM", parts=(1, 771)), dict(maker="IBM"),
                                  dict(maker="AMD", date="2026-03-02", virtualization="kvm")])
def test_nothing_is_said_about_repaired_and_virtual_tpms(case):
    assert notes(**case) == []


def test_a_tpm_that_could_not_be_read_gets_no_note():
    assert tpminfo.with_reference_code(tpminfo.TpmInfo(error="needs root"), "2020-01-01").notes == []


def test_the_simple_view_has_words_for_it():
    title, what, do = simple.NOTES["TPM-REF-CODE"]
    assert "BIOS" in do and simple.needs_the_key(do) and "CVE" not in title + what + do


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
    assert "certified its key" not in tpm_firmware_check(trust, maker.hex(), version(*parts), False).detail


def test_tpm_2_says_nothing_about_a_tpm_that_is_not_proven():
    assert tpm_firmware_check("untrusted", "", None, False).status == "unknown"
