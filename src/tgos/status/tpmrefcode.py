"""The two flaws of the TPM 2.0 reference code that CERT/CC published on 2026-08-11 (VU#431093), and which TPM firmware has them.
Most makers build their TPM firmware on that code. Known issue KI-405, decision D-367. Standard library only: the Windows pre-check
imports tpminfo.py, which imports this.

  CVE-2026-6726  TCG VRT0010  an administrator of the PC can make the TPM vouch for a key that is not in it
  CVE-2026-6727  TCG VRT0011  the time that an RSA decryption takes gives its content away, after many decryptions

What the makers name as the repair, read on 2026-12-23:

  AMD       AMD-SB-7064 (2026-08-25), for its fTPM and for Pluton in its processors: AGESA versions only, the oldest released to
            the board makers on 2026-05-08. No source says which version number the fTPM then reports. So a BIOS dated before that
            day cannot have the repair, and nothing more can be said. The rows of the desktop Ryzen 4000 (twice)
            and the EPYC Embedded 2005 name only CVE-2026-6727; the note names both flaws for every AMD processor, as the update is one.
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
# with newer processors): what lies between is not decided here. Intel puts the C230 chipsets into the row of C420 and X299 (11.13.6); one that runs
# the 100 series' line of versions is judged by that line's number here (11.9.6).
INTEL_ME = ((3, 0, 2, (3, 2, 5), True), (4, 0, 0, (4, 0, 62), True),
            (11, 0, 9, (11, 9, 6), True), (11, 10, 13, (11, 13, 6), True), (11, 20, 23, (11, 23, 6), True),
            (12, 0, 1, (12, 1, 5), False), (13, 0, 0, (13, 0, 76), False), (13, 50, 50, (13, 50, 36), False),
            (14, 0, 1, (14, 1, 80), False), (14, 5, 5, (14, 5, 62), False), (15, 0, 0, (15, 0, 56), False),
            (15, 20, 20, (15, 20, 26), False), (15, 40, 40, (15, 40, 42), False), (16, 0, 1, (16, 1, 42), False),
            (16, 11, 11, (16, 11, 26), False), (16, 50, 50, (16, 50, 20), False), (18, 0, 1, (18, 1, 21), False),
            (19, 0, 0, (19, 0, 11), False), (20, 0, 0, (20, 0, 11), False))
INTEL_ME_OPEN = ((16, 1, 38), (16, 1, 42))
ST_NO_UPDATE = (71, 73, 74)                                            # ST33TPHF2E and ST33TPHF20 (tpminfo.ST_TPM_FAIL)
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
        if v[0] in ST_NO_UPDATE:
            return Flaws(CLEAR, AFFECTED)
        return Flaws(CLEAR, UNKNOWN if v[0] not in (1, 2) else CLEAR if v[1] >= 771 else AFFECTED)
    return Flaws()


def no_update(manufacturer: str, version: int | None) -> bool:
    """Whether the maker says that the TPM has a flaw in every version, and names no update (ST SA0080: "system workaround")."""
    return manufacturer == "STM" and version is not None and version >> 48 in ST_NO_UPDATE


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
    """The running Management Engine's version, from the kernel's mei driver ("0:16.1.25.2124", the first of three lines). The driver writes zeros when
    the engine did not say it (fw_ver_show and bus-fixup.c in drivers/misc/mei)."""
    for path in sorted(glob.glob(pattern)):
        try:
            with open(path, encoding="ascii", errors="replace") as f:
                m = ME_VERSION.match(f.read(256))
        except OSError:
            continue
        if m and int(m[1]):
            return int(m[1]), int(m[2]), int(m[3])
    return None


WHAT = ("Two flaws of the code that most TPM makers build on (CVE-2026-6726 and CVE-2026-6727, published on 2026-08-11) let a PC's "
        "administrator make its TPM vouch for a key that is not in it. Nobody can use them without administrator rights on the PC, but an "
        "anti-cheat may refuse a TPM that has them. ")
KEY_FIRST = " Such an update can reset the TPM: if Windows with BitLocker is on this PC, have its recovery key ready first."
AMD_LISTS = " AMD's notice lists processors by series; for one that is not in it, for example a desktop Ryzen 1000 or 2000, it names no repair."
# Intel's notices ask for the maker's CSME update and name no BIOS. Boards before Intel's 800 series often have it as a download of its own
# (for example ASUS: https://www.asus.com/global/support/faq/1047868/).
ME_REPAIR = ("The repair is an update of the Management Engine's firmware. Look for it on the support page of the PC's or board's maker: it comes with a newer "
             "BIOS, or as a download of its own (\"Intel ME\" or \"CSME\" firmware), often as a program for Windows.")


def note(kind: str, manufacturer: str, version: int | None, bios_date: str = "", me: tuple[int, int, int] | None = None,
         amd: bool = False) -> tuple[str, str, str, list[str]] | None:
    """(id, level, text, sources) for tpminfo's note, or None if there is nothing to say. `kind`: tpminfo's word for the TPM; `amd`: the
    processor is AMD's. The id's ending says where the repair comes from: none for the BIOS, -ME for the Management Engine, -CHIP for a TPM of its own."""
    if kind in ("virtual", "software"):
        return None
    if kind == "amd-ftpm" or (kind == "pluton" and amd):               # AMD's list covers Pluton in its processors too
        flaws, sources = by_bios_date(bios_date), [AMD, CERT]
        if flaws.named:
            return ("TPM-REF-CODE", "warn", f"{WHAT}AMD gave the board makers its first repair on 2026-05-08, and this BIOS is from {bios_date}, so it cannot have "
                    f"it. Get the newest BIOS from the maker of the board or PC; if there is none yet, look again later.{AMD_LISTS}{KEY_FIRST}", sources)
        return ("TPM-REF-CODE", "info", f"{WHAT}AMD names the repair by the AGESA version inside the BIOS, for example ComboAM5 PI 1.2.0.3k, or ComboAM4v2 PI "
                "1.2.0.12 for the desktop Ryzen 4000 and 5000, and says for each version whether it repairs the fTPM, Pluton or both. TGOS cannot read whether "
                "this BIOS has it: compare with the notes of the BIOS on the maker's support page, and get the newest BIOS if it does not."
                f"{AMD_LISTS}{KEY_FIRST}", sources)
    if kind == "intel-ptt":
        flaws, sources = by_me_version(me), [*INTEL, CERT]
        shown = ".".join(map(str, me)) if me else ""
        if flaws.named:
            return ("TPM-REF-CODE-ME", "warn", f"{WHAT}Intel's list names this PC's Management Engine version {shown} as one without the repair for "
                    f"{' and '.join(flaws.named)}. {ME_REPAIR} If there is none yet, look again later.{KEY_FIRST}", sources)
        if flaws.clear:
            return None
        return ("TPM-REF-CODE-ME", "info", f"{WHAT}Intel names the repair by the version of its Management Engine, and "
                + (f"its list does not decide version {shown}" if me else "this PC's version could not be read") + f". {ME_REPAIR}{KEY_FIRST}", sources)
    flaws = by_tpm_version(manufacturer, version) if version is not None else Flaws()
    sources = [*(NUVOTON if manufacturer == "NTC" else (ST,) if manufacturer == "STM" else ()), CERT]
    if flaws.named and no_update(manufacturer, version):
        return ("TPM-REF-CODE-CHIP", "info", f"{WHAT}The TPM's maker says that this chip has {' and '.join(flaws.named)} in every version and names no update for it. "
                "There is nothing to do on this PC.", sources)
    if flaws.named:
        return ("TPM-REF-CODE-CHIP", "warn", f"{WHAT}The TPM's maker names this firmware as one without the repair for {' and '.join(flaws.named)}. Get the TPM's "
                f"firmware update from the maker of the PC or board; if there is none yet, look again later.{KEY_FIRST}", sources)
    if flaws.clear:
        return None
    return ("TPM-REF-CODE-CHIP", "info", f"{WHAT}{open_text(flaws, manufacturer, 'this TPM')}: TGOS found no version numbers of its maker for it. Ask the maker of the PC "
            "or board.", sources)


def open_text(flaws: Flaws, manufacturer: str, what: str) -> str:
    """The start of the sentence that says what is not known of `what`, with the half that is known."""
    if flaws.credential == CLEAR and manufacturer == "STM":
        return f"ST says that no TPM of its own has {CREDENTIAL}, and that its ST33K chips do not have {TIMING} either. Whether {what} has {TIMING} is not known"
    return f"Whether {what} has {CREDENTIAL} or {TIMING} is not known"
