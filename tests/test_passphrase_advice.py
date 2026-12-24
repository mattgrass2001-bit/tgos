"""Every advice to update the BIOS or Secure Boot's lists, or to remove a key, names the passphrase of an encrypted disk (IN-02).

A disk that the PC's security chip opens (`ujust setup-luks-tpm-unlock`, a PIN or nothing to type) is bound to Secure Boot's state and keys (PCR 7 and 14). A new BIOS, a new dbx or a
removed key changes them, and the next start asks for the passphrase again. Before, the advice named only Windows' BitLocker recovery key."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import re
from pathlib import Path

import pytest

from tgos import graphics
from tgos.dashboard import simple as S
from tgos.policy import checks, measured
from tgos.status import boardinfo, dbxlist, sbcerts, tpminfo

from test_secure_boot_certs import pc as certificates
from test_secure_boot_dbx import hashes, pc as with_dbx, without
from test_tpm_refcode import ZEN5, notes as reference_code_notes, version

REPO = Path(__file__).resolve().parents[1]
# A step after which the start may ask for the passphrase again
CHANGES = re.compile(r"fwupdmgr update|mokutil --delete|\b(?:newest|newer) BIOS\b|\bget the TPM(?:'s)? firmware update\b|\bfirmware update from the maker\b|\bupdate from the maker of the (?:PC|board)\b", re.I)
# A note that says what a newer BIOS changed and asks for nothing: the stutter of old AMD fTPM firmware, which Linux 6.5 and newer does not have
DESCRIBES = re.compile(r"does not use an AMD fTPM as a source of random numbers")


def fixed_advice() -> dict[str, str]:
    texts = {f"REMEDIATION[{k}]": v for k, v in checks.REMEDIATION.items()}
    texts |= {name: v for name, v in vars(measured).items() if name.startswith("_R_") and isinstance(v, str)}
    return texts | {"SB5_NO_UEFI_CA_2023": checks.SB5_NO_UEFI_CA_2023}


def tpm_notes(maker: str, *parts: int) -> list[str]:
    v = version(*parts)
    info = tpminfo.describe({tpminfo.PT_MANUFACTURER: int.from_bytes(maker.encode().ljust(4, b"\0"), "big"), tpminfo.PT_FIRMWARE_VERSION_1: v >> 32,
                             tpminfo.PT_FIRMWARE_VERSION_2: v & 0xFFFFFFFF}, "none")
    return [n.text for n in info.notes]


def hardware_notes() -> dict[str, str]:
    st = next(k for k in tpminfo.ST_TPM_FAIL)
    found = {f"TPM {m} {parts}": t for m, parts in (("AMD", (3, 49, 0, 5)), ("STM", (*st, 0, 0)), ("INTC", (302, 12, 0, 0))) for t in tpm_notes(m, *parts)}
    for case in (dict(maker="AMD", date="2026-03-02", cpu=ZEN5), dict(maker="INTC", me=(14, 1, 70)), dict(maker="NTC", parts=(7, 2, 3, 1))):
        found |= {f"{n.id} {case['maker']}": n.text for n in reference_code_notes(**case)}
    for info in (certificates(db=("windows-2011", "uefi-2011"), kek=("kek-2011",)), with_dbx(None), with_dbx(hashes(*without("2026-07-07")))):
        found |= {n.id: n.text for n in info.notes}
    for key, adv in boardinfo.ADVISORIES.items():                          # as boardinfo.describe finishes each note
        found[f"PREBOOT-DMA {key}"] = boardinfo.with_bitlocker_note(boardinfo.flaw_note(adv, sorted(adv.chipsets)[0], (2024, 1, 1)).text)
    return found


def crash_report():
    loader = importlib.machinery.SourceFileLoader("tgos_crash_report_texts", str(REPO / "image/files/usr/libexec/tgos/tgos-crash-report"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def every_text() -> dict[str, str]:
    texts = fixed_advice() | hardware_notes()
    texts |= {f"plain words of {name}": S.advice(text)[0] for name, text in fixed_advice().items()}
    texts |= {f"the simple view's {i}": S._known(entry, "warn").do for i, entry in S.NOTES.items()}
    texts |= {"graphics.AGAIN": graphics.AGAIN, "crash report": crash_report().OVERCLOCK}
    return texts


def test_every_advice_that_changes_what_the_disk_is_bound_to_names_the_passphrase():
    texts = every_text()
    asking = {name: text for name, text in texts.items() if CHANGES.search(text) and not DESCRIBES.search(text)}
    assert len(asking) > 25, sorted(asking)                               # the pattern still finds the advices
    assert {name: text for name, text in asking.items() if "passphrase" not in text} == {}


def test_the_sentences_are_the_same_in_every_copy():
    assert tpminfo.BITLOCKER_NOTE == checks.BITLOCKER_NOTE and "passphrase" in checks.BITLOCKER_NOTE and "BitLocker" in checks.BITLOCKER_NOTE
    assert crash_report().BITLOCKER == S.BITLOCKER and S.BITLOCKER in graphics.AGAIN
    for text in (S.BITLOCKER, S.BITLOCKER_AGAIN):
        assert "passphrase" in text and text.count("BitLocker") == 1, text


@pytest.mark.parametrize("key", ["mok"])
def test_removing_an_extra_key_names_the_passphrase(key):
    assert "passphrase" in checks.REMEDIATION[key] and "passphrase" in S.advice(checks.REMEDIATION[key])[0]


def test_the_notes_still_fit_the_dashboard():
    assert all(len(text) <= 800 for name, text in hardware_notes().items()), {n: len(t) for n, t in hardware_notes().items() if len(t) > 800}
