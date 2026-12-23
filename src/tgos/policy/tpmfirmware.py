"""TPM-2, shown and not counted: whether the attested TPM's firmware has one of the two flaws of the TPM 2.0 reference code that were
published on 2026-08-11 (CVE-2026-6726 and CVE-2026-6727; KI-405, D-367).

It never decides, because most makers do not say which version number a TPM reports once it is repaired, and a guess would shut out good
PCs. What the flaws would allow is met elsewhere, on every TPM: TPM-1 needs the TPM's own statement about its key (D-365), and the answer
has a time limit (D-366)."""
from __future__ import annotations

from ..status import tpmrefcode
from .checks import BITLOCKER_NOTE, NA, PASS, UNKNOWN, WARN, Check

TITLE = "TPM firmware without the reference-code flaws of 2026"
NOT_COUNTED = " Shown, not counted (D-367)."
CERTIFIED = " The TPM itself certified its key (TPM-1), which also holds on firmware with CVE-2026-6726."
UNPROVEN = " The version comes from a key that the TPM did not certify, so it is no proof."


def tpm_firmware_check(trust: str, manufacturer_id: str, version: int | None, certified: bool) -> Check:
    """`manufacturer_id` (from the EK certificate: hex, but nothing has checked that) and `version` (from the quote) only of a TPM that
    TPM-1 accepts; "" and None otherwise. `certified`: the TPM certified the AK (D-365)."""
    key = CERTIFIED if certified else UNPROVEN
    def row(status: str, detail: str, remedy: str = "") -> Check:
        return Check("TPM-2", TITLE, status, "tpm", detail + NOT_COUNTED, remedy, "TGOS-TPM-2")

    if version is None:
        return row(UNKNOWN, "Nothing shows which TPM this is (see TPM-1), so nothing can be said about its firmware.")
    if trust == "virtual":
        return row(NA, "A virtual TPM is a program on the host, not firmware.")
    try:
        maker = bytes.fromhex(manufacturer_id).rstrip(b"\0 ").decode("ascii", "replace")
    except ValueError:
        maker = ""
    flaws = tpmrefcode.by_tpm_version(maker, version)
    whose = maker or "this TPM's"
    shown = f"{whose} firmware {'.'.join(str(version >> s & 0xFFFF) for s in (48, 32, 16, 0))}"
    if flaws.clear:
        return row(PASS if certified else UNKNOWN, f"The maker names {shown} as repaired or as never having had {tpmrefcode.CREDENTIAL} and {tpmrefcode.TIMING}."
                   + ("" if certified else key))
    if flaws.named:
        return row(WARN, f"The maker names {shown} as firmware with {' and '.join(flaws.named)}.{key}",
                   "Nothing to do for the verdict: TPM-2 is not counted. " + (
                       "The maker names no update for this chip." if tpmrefcode.no_update(maker, version) else
                       f"Install the TPM's firmware update from the maker of the PC or board. {BITLOCKER_NOTE}"))
    return row(UNKNOWN, f"{tpmrefcode.open_text(flaws, maker, shown)}: the maker names the repair by another version (AMD the BIOS's AGESA, Intel the "
                        f"Management Engine's), or not at all.{key}")
