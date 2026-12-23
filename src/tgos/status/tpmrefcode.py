"""The two flaws of the TPM 2.0 reference code that CERT/CC published on 2026-08-11 (VU#431093), and which TPM firmware has them.
Most makers build their TPM firmware on that code. Known issue KI-405, decision D-367. Standard library only: the Windows pre-check
imports tpminfo.py, which imports this.

  CVE-2026-6726  TCG VRT0010  an administrator of the PC can make the TPM vouch for a key that is not in it
  CVE-2026-6727  TCG VRT0011  the time that an RSA decryption takes gives its content away, after many decryptions

What the makers name as the repair, read on 2026-12-23:

  AMD       AMD-SB-7064 (2026-08-25), for its fTPM and for Pluton in its processors: AGESA versions only, the oldest released to
            the board makers on 2026-05-08. No source says which version number the fTPM then reports. So a BIOS dated before that
            day cannot have the repair, and nothing more can be said.
  Intel     INTEL-SA-01372 (CVE-2026-6726) and INTEL-SA-01371 (CVE-2026-6727), revised 2026-09-09: versions of the Management Engine
            (CSME). Linux shows the running one in /sys/class/mei/mei*/fw_ver. No version of the TPM itself is given.
  Nuvoton   SA-006 and SA-007, NPCT7xx: versions as the TPM reports them.
  ST        SB0081 and SA0080: no TPM of ST has CVE-2026-6726. CVE-2026-6727: every ST33TPHF2E, ST33TPHF20 and ST33GTPM, and
            ST33TPHF2X before 1.771 (SPI) and 2.771 (I2C); not the ST33K, whose version numbers ST does not give there.
  Infineon  and the others: no statement was found.

"Unknown" is not "affected" and leads to nothing but a line of text. TGOS's verifier does not need to know: it asks every TPM for a proof that
also holds on one with the first flaw (tpm/keyproof.py, D-365), within a time limit chosen against the second one (D-366)."""
from __future__ import annotations

import glob
import re
from dataclasses import dataclass

CREDENTIAL, TIMING = "CVE-2026-6726", "CVE-2026-6727"
AFFECTED, CLEAR, UNKNOWN = "affected", "clear", "unknown"          # clear: repaired, or never had the flaw

CERT = "https://kb.cert.org/vuls/id/431093"
AMD = "https://www.amd.com/en/resources/product-security/bulletin/amd-sb-7064.html"
INTEL = ("https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-01372.html",
         "https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-01371.html")
NUVOTON = ("https://www.nuvoton.com/support/security/security-advisories/sa-006/", "https://www.nuvoton.com/support/security/security-advisories/sa-007/")
ST = ("https://www.st.com/resource/en/security_advisory/sa0080-applicability-of-security-vulnerability-tcg-vrt0011-on-stsafetpm-products-"
      "stmicroelectronics.pdf")
AMD_FIRST_REPAIR = (2026, 5, 8)
# Intel's first repaired CSME version for each line of versions: (major, lowest and highest minor version, repaired from, whether
# CVE-2026-6727 is in the older ones too). For 16.0 and 16.1 Intel gives 16.1.38 (600 series) and 16.1.42 (700 series, and the 600 series
# with newer processors): what lies between is not decided here.
INTEL_ME = ((3, 0, 2, (3, 2, 5), True), (4, 0, 0, (4, 0, 62), True),
            (11, 0, 9, (11, 9, 6), True), (11, 10, 13, (11, 13, 6), True), (11, 20, 23, (11, 23, 6), True),
            (12, 0, 1, (12, 1, 5), False), (13, 0, 0, (13, 0, 76), False), (13, 50, 50, (13, 50, 36), False),
            (14, 0, 1, (14, 1, 80), False), (14, 5, 5, (14, 5, 62), False), (15, 0, 0, (15, 0, 56), False),
            (15, 20, 20, (15, 20, 26), False), (15, 40, 40, (15, 40, 42), False), (16, 0, 1, (16, 1, 42), False),
            (16, 11, 11, (16, 11, 26), False), (16, 50, 50, (16, 50, 20), False), (18, 0, 1, (18, 1, 21), False),
            (19, 0, 0, (19, 0, 11), False), (20, 0, 0, (20, 0, 11), False))
INTEL_ME_OPEN = ((16, 1, 38), (16, 1, 42))
ME_VERSION = re.compile(r"(?:\d+:)?(\d{1,3})\.(\d{1,3})\.(\d{1,4})\.\d{1,5}")


@dataclass(frozen=True)
class Flaws:
    """What is known of one TPM: for each flaw AFFECTED, CLEAR or UNKNOWN."""
    credential: str = UNKNOWN
    timing: str = UNKNOWN

    @property
    def named(self) -> list[str]:
        return [cve for cve, state in ((CREDENTIAL, self.credential), (TIMING, self.timing)) if state == AFFECTED]

    @property
    def clear(self) -> bool:
        return self.credential == self.timing == CLEAR


def by_tpm_version(manufacturer: str, version: int) -> Flaws:
    """From the maker's code ("NTC") and the 64-bit firmware version that the TPM reports, also in every quote."""
    v = tuple(version >> shift & 0xFFFF for shift in (48, 32, 16, 0))
    if manufacturer == "NTC" and v[:2] == (7, 2):
        repaired = v >= (7, 2, 4, 1) and v != (7, 2, 5, 0)            # SA-006 names 7.2.4.1, and 7.2.5.1 and above
        return Flaws(CLEAR if repaired else AFFECTED, CLEAR if v >= (7, 2, 3, 0) else AFFECTED)
    if manufacturer == "STM":
        if v[0] in (71, 73, 74):                                      # ST33TPHF2E and ST33TPHF20 (tpminfo.ST_TPM_FAIL)
            return Flaws(CLEAR, AFFECTED)
        return Flaws(CLEAR, UNKNOWN if v[0] not in (1, 2) else CLEAR if v[1] >= 771 else AFFECTED)
    return Flaws()


def by_me_version(me: tuple[int, int, int] | None) -> Flaws:
    """From the version of Intel's Management Engine, in which Intel's firmware TPM (PTT) runs."""
    for major, low, high, repaired, timing in INTEL_ME:
        if me and me[0] == major and low <= me[1] <= high:
            if me >= repaired:
                return Flaws(CLEAR, CLEAR)
            if INTEL_ME_OPEN[0] <= me < INTEL_ME_OPEN[1]:
                return Flaws(UNKNOWN, CLEAR)
            return Flaws(AFFECTED, AFFECTED if timing else CLEAR)
    return Flaws()


def by_bios_date(date: str) -> Flaws:
    """An AMD fTPM, from the BIOS's date (YYYY-MM-DD, or "")."""
    try:
        old = tuple(map(int, date.split("-"))) < AMD_FIRST_REPAIR
    except ValueError:
        return Flaws()
    return Flaws(AFFECTED, AFFECTED) if old and len(date) == 10 else Flaws()


def me_version(pattern: str = "/sys/class/mei/mei*/fw_ver") -> tuple[int, int, int] | None:
    """The running Management Engine's version, from the kernel's mei driver ("0:16.1.25.2124", the first of up to three lines)."""
    for path in sorted(glob.glob(pattern)):
        try:
            with open(path, encoding="ascii", errors="replace") as f:
                m = ME_VERSION.match(f.read(256))
        except OSError:
            continue
        if m:
            return int(m[1]), int(m[2]), int(m[3])
    return None


WHAT = ("Two flaws of the code that most TPM makers build on (CVE-2026-6726 and CVE-2026-6727, published on 2026-08-11) let a PC's "
        "administrator make its TPM vouch for a key that is not in it. Nobody can use them without administrator rights on the PC, but an "
        "anti-cheat may refuse a TPM that has them. ")
REPAIR = ("Get the newest BIOS from the maker of the board or PC; if there is none yet, look again later. A BIOS update can reset the TPM: if "
          "Windows with BitLocker is on this PC, have its recovery key ready first.")


def note(kind: str, manufacturer: str, version: int | None, bios_date: str = "", me: tuple[int, int, int] | None = None,
         amd: bool = False, zen: int | None = None) -> tuple[str, str, list[str]] | None:
    """(level, text, sources) for tpminfo's note, or None if there is nothing to say. `kind`: tpminfo's word for the TPM; `amd`: the
    processor is AMD's; `zen`: its generation (tpminfo.zen)."""
    if kind in ("virtual", "software"):
        return None
    if kind == "amd-ftpm" or (kind == "pluton" and amd):               # AMD's list covers Pluton in its processors too
        flaws, sources = by_bios_date(bios_date), [AMD, CERT]
        if flaws.named:
            return "warn", (f"{WHAT}AMD gave the board makers its first repair on 2026-05-08, and this BIOS is from {bios_date}, so it cannot have it. "
                            f"{REPAIR}" + (" AMD's notice names no repair for the desktop processors Ryzen 1000 and 2000." if zen == 1 else "")), sources
        return "info", (f"{WHAT}AMD names the repair by the AGESA version inside the BIOS, for example ComboAM5 PI 1.2.0.3k or 1.3.0.1b, and "
                        "ComboAM4v2 PI 1.2.0.12. TGOS cannot read whether this BIOS has it: compare with the notes of the BIOS on the maker's "
                        "support page."), sources
    if kind == "intel-ptt":
        flaws, sources = by_me_version(me), [*INTEL, CERT]
        shown = ".".join(map(str, me)) if me else ""
        if flaws.named:
            return "warn", (f"{WHAT}Intel's list names this PC's Management Engine version {shown} as one without the repair for "
                            f"{' and '.join(flaws.named)}. {REPAIR}"), sources
        if flaws.clear:
            return None
        return "info", (f"{WHAT}Intel names the repair by the version of its Management Engine, and "
                        + (f"its list does not decide version {shown}" if me else "this PC's version could not be read")
                        + ". The newest BIOS from the maker of the board or PC is the way to have it."), sources
    flaws = by_tpm_version(manufacturer, version) if version is not None else Flaws()
    if flaws.named:
        return "warn", (f"{WHAT}The TPM's maker names this firmware as one without the repair for {' and '.join(flaws.named)}. Get the TPM's "
                        "firmware update from the maker of the PC or board, if there is one. If Windows with BitLocker is on this PC, have its "
                        "recovery key ready first."), [*(NUVOTON if manufacturer == "NTC" else (ST,)), CERT]
    if not flaws.clear:
        return "info", (f"{WHAT}Whether this TPM's firmware has them is not known: TGOS found no version numbers of its maker for it. Ask the maker of "
                        "the PC or board."), [CERT]
    return None
