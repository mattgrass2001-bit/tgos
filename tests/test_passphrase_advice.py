"""Every advice to update the BIOS or Secure Boot's lists, or to remove a key, names the passphrase of an encrypted disk (IN-02).

A disk that the PC's security chip opens (`ujust setup-luks-tpm-unlock`, a PIN or nothing to type) is bound to Secure Boot's state and keys (PCR 7 and 14). A new BIOS, a new dbx or a
removed key changes them, and the next start asks for the passphrase again. Before, the advice named only Windows' BitLocker recovery key."""
from __future__ import annotations

import ast
import importlib.machinery
import importlib.util
import re
from pathlib import Path

import pytest

from tgos import graphics
from tgos.dashboard import model as M, simple as S
from tgos.policy import checks, measured
from tgos.status import boardinfo, dbxlist, sbcerts, tpminfo, tpmrefcode

from test_policy import STOCK_RUNTIME, WK, stock
from test_secure_boot_certs import pc as certificates
from test_secure_boot_dbx import certs, hashes, pc as with_dbx, without
from test_tpm_refcode import ZEN5, notes as reference_code_notes, version

REPO = Path(__file__).resolve().parents[1]
# A step after which the start may ask for the passphrase again
CHANGES = re.compile(r"fwupdmgr update|\bfwupd\b|mokutil --delete|mokutil --(?:enable|disable)-validation|mokutil --(?:un)?trust-mok|\b(?:newest|newer) BIOS\b|\bupdate the firmware\b|\bmaker's firmware update\b|"
                     r"\bget the TPM(?:'s)? firmware update\b|\bfirmware update from the maker\b|\bupdate from the maker of the (?:PC|board)\b", re.I)
# A note that says what a newer BIOS changed and asks for nothing: the stutter of old AMD fTPM firmware, which Linux 6.5 and newer does not have
DESCRIBES = re.compile(r"does not use an AMD fTPM as a source of random numbers")


def fixed_advice() -> dict[str, str]:
    """Each as a player reads it: evaluate() ends an advice that names firmware setup with the sentence (with_bitlocker_note)."""
    texts = {f"REMEDIATION[{k}]": v for k, v in checks.REMEDIATION.items()}
    texts |= {name: v for name, v in vars(measured).items() if name.startswith("_R_") and isinstance(v, str)}
    texts |= {"SB5_NO_UEFI_CA_2023": checks.SB5_NO_UEFI_CA_2023}
    return {name: checks.with_bitlocker_note(text) for name, text in texts.items()}


def tpm_notes(maker: str, *parts: int) -> list[str]:
    v = version(*parts)
    info = tpminfo.describe({tpminfo.PT_MANUFACTURER: int.from_bytes(maker.encode().ljust(4, b"\0"), "big"), tpminfo.PT_FIRMWARE_VERSION_1: v >> 32,
                             tpminfo.PT_FIRMWARE_VERSION_2: v & 0xFFFFFFFF}, "none")
    return [n.text for n in info.notes]


def hardware_notes() -> dict[str, str]:
    """The notes about the TPM, the board and Secure Boot's lists, every branch that asks for something, each finished as `tgos status` finishes it. Each
    has a name of its own: a TPM can have more than one note."""
    st = next(k for k in tpminfo.ST_TPM_FAIL)
    found = {f"TPM {m} {parts} note {i}": t for m, parts in (("AMD", (3, 49, 0, 5)), ("STM", (*st, 0, 0)), ("INTC", (302, 12, 0, 0))) for i, t in enumerate(tpm_notes(m, *parts))}
    for case in (dict(maker="AMD", date="2026-03-02", cpu=ZEN5), dict(maker="INTC", me=(14, 1, 70)), dict(maker="NTC", parts=(7, 2, 3, 1))):
        found |= {f"{n.id} {case['maker']}": n.text for n in reference_code_notes(**case)}
    for date in ("", "2026-03-02", "2026-11-02"):
        found[f"AMD fTPM, BIOS of {date!r}"] = tpmrefcode.note("amd-ftpm", "AMD", None, date)[2]
    for me in [None, *((major, minor, 9999) for major, low, high, *_ in tpmrefcode.INTEL_ME for minor in (low, high))]:
        if note := tpmrefcode.note("intel-ptt", "INTC", None, me=me):
            found[f"Management Engine {me}"] = note[2]
    found |= {f"FAULTPM Zen {g}": tpminfo.faultpm_note(g).text for g in (1, 2, 3)}
    for i, info in enumerate((certificates(db=("windows-2011", "uefi-2011"), kek=("kek-2011",)), certificates(db=("windows-2011",)), with_dbx(None),
                              with_dbx(hashes(*without("2026-07-07"))), with_dbx(certs("uefi-2011", "uefi-2023")), certificates(kek=(), db=(), pk=False, sb="off", kek_extra=()))):
        found |= {f"{n.id} of PC {i}": n.text for n in info.notes}
    for key, adv in boardinfo.ADVISORIES.items():                          # as boardinfo.describe finishes each note
        for chipset in sorted(adv.chipsets):
            for date in (None, (2024, 1, 1), (2026, 1, 1)):
                found[f"PREBOOT-DMA {key} {chipset} {date}"] = boardinfo.with_bitlocker_note(boardinfo.flaw_note(adv, chipset, date).text)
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
    assert any("0x80070490" in text for text in asking.values())          # one of AMD's two notes about its fTPM: the other doesn't take its place
    assert {name: text for name, text in asking.items() if "passphrase" not in text} == {}


def test_the_sentences_are_the_same_in_every_copy():
    assert tpminfo.BITLOCKER_NOTE == checks.BITLOCKER_NOTE and "passphrase" in checks.BITLOCKER_NOTE and "BitLocker" in checks.BITLOCKER_NOTE
    assert crash_report().BITLOCKER == S.BITLOCKER and S.BITLOCKER in graphics.AGAIN
    for text in (S.BITLOCKER, S.BITLOCKER_AGAIN):
        assert "passphrase" in text and text.count("BitLocker") == 1, text


@pytest.mark.parametrize("key", ["mok"])
def test_removing_an_extra_key_names_the_passphrase(key):
    assert "passphrase" in checks.REMEDIATION[key] and "passphrase" in S.advice(checks.REMEDIATION[key])[0]


def test_the_dashboard_shows_every_note_whole():
    """The sentence about the recovery key and the passphrase is a note's last: a note that the dashboard cuts loses it."""
    for name, text in hardware_notes().items():
        assert M._notes({"notes": [{"id": "X", "level": "warn", "text": text}]})[0]["text"] == text, (name, len(text))


def test_the_warning_about_an_old_sbat_list_names_the_passphrase():
    mb, ctx = stock()
    mb.sbat_level = "sbat,1,2021030218\n"                    # the list that shim goes back to with Secure Boot off
    sb4 = next(c for c in checks.evaluate(mb, STOCK_RUNTIME, WK, ctx) if c.id == "SB-4")
    assert sb4.status == checks.WARN and "BitLocker" in sb4.remediation and "passphrase" in sb4.remediation


def test_the_journal_line_about_an_extra_key_names_the_passphrase():
    """tgos-mok-check says it in the journal, and no dashboard finishes that sentence."""
    tree = ast.parse((REPO / "image/files/usr/libexec/tgos/tgos-mok-check").read_text(encoding="utf-8"))
    said = ["".join(c.value for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str))
            for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "log"]
    asking = [line for line in said if "mokutil --delete" in line]
    assert asking and all("passphrase" in line.split("mokutil --delete", 1)[1] for line in asking), said


def test_bazzites_own_check_comes_after_the_recovery_key_and_the_passphrase():
    """`ujust check-anticheat` sends people into the BIOS settings and to `mokutil --delete` without a word about either."""
    recipe = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text(encoding="utf-8").split('\ncheck-anticheat ACTION="":\n', 1)[1]
    before, runs, _ = recipe.partition("exec /usr/bin/just ")
    said = " ".join(line.strip() for line in before.splitlines() if line.strip().startswith("echo "))
    assert runs and "BitLocker recovery key" in said and "passphrase" in said, said
