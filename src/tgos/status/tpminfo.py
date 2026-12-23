"""Which TPM this PC has, and whether its firmware is on a list of faulty TPM firmware (`tgos status`, the dashboard, the Windows
pre-check). Decisions D-047 and D-048.

One command is sent: TPM2_GetCapability for the fixed properties TPM_PT_MANUFACTURER to TPM_PT_FIRMWARE_VERSION_2 (TPM 2.0 Library,
Part 2, 6.13). It reads no secret, needs no authorization (so it can never count towards a dictionary-attack lockout) and creates no
object, session or handle. On Linux it goes through the kernel's resource manager (/dev/tpmrm0), which needs root; the Windows
pre-check sends the same bytes through Windows' TPM Base Services. Like the PCR reads of `tgos status`, it waits while another program
uses the TPM, and at most for the kernel's own command timeouts.

What is found here is shown to the player. It never changes a check, the verdict or an exit code: the checks of `tgos status` decide
those, and a virtual TPM is recognised there (VIRT-1, KI-42), not here.

The firmware version is written as Windows' tpm.msc writes "Manufacturer Version" and fwupd writes the TPM's version: the four 16-bit
halves of TPM_PT_FIRMWARE_VERSION_1 and _2, in decimal (AMD 0x0003005C, 0x00000005 is 3.92.0.5).

The list of faulty firmware has only entries whose versions a primary source gives:

  AMD-FTPM-ATTEST   warn  AMD fTPM 3.*.0.* (in this form): attestation may fail on Windows (AMD PA-420); Activision asks for a BIOS update
  INTC-302-303      warn  Intel PTT 302.12.*.* and 303.12.*.* (in this form): "may need a firmware update" (Activision)
  ST-TPM-FAIL       warn  ST33 TPM firmware that ST lists for its ECDSA update (CVE-2019-16863, TPM-Fail): 71.0, 71.4, 71.12, 73.0, 73.4, 73.5,
                          73.8, 73.9, 74.0, 74.4, 74.5, 74.8, 74.9 and 74.16, as the first two halves (ST's update tools name the full
                          version, for example 73.20.17568.6684). ST: "The TPM products and firmware not listed are not affected."
  AMD-FTPM-STUTTER  info  AMD fTPM 3.x below 0x0003005700000005 and 6.x below 0x0006000000180006: the constants of the Linux kernel 6.3 and
                          6.4 (drivers/char/tpm/tpm-chip.c, tpm_amd_is_rng_defective) for the stutter that AMD describes in PA-410 for
                          Windows. Shown as 3.87.0.5 and 6.0.24.6; the kernel's comment writes them 3.57.y.5 and 6.0.18.6, and which
                          reading AMD meant is not known. TGOS follows the constants, as the kernel did. Only "info": Linux 6.5 and newer
                          does not use an AMD fTPM for random numbers, the use Linux tied to the stutter.

Three more notes do not come from the firmware version alone (D-048):

  FAULTPM           info  an AMD fTPM on a processor that the Linux kernel counts as Zen 1, Zen 2 or Zen 3 (arch/x86/kernel/cpu/amd.c,
                          bsp_init_amd): faulTPM (Jacob, Werling, Buhren, Seifert, 2023) reads such an fTPM's secrets with physical access.
  TPM-REF-CODE      warn  the TPM's firmware has one of the two flaws of the TPM 2.0 reference code published on 2026-08-11 (CVE-2026-6726,
                          CVE-2026-6727), by the maker's list: AMD from the BIOS's date, Intel from the Management Engine's version, Nuvoton and
                          ST from the TPM's; info when it cannot be told (tpmrefcode.py, D-367).
  ROCA              warn  an Infineon TPM whose RSA endorsement certificate names a key with ROCA's fingerprint (ekroca.py); info when the
                          key is fine or could not be tested.

Known flaws that are not detected, because no primary source gives their versions in a form the TPM reports, are in KI-71.
"""
from __future__ import annotations

import os
import struct
from dataclasses import asdict, dataclass, field

TPM_ST_NO_SESSIONS = 0x8001
TPM_CC_GET_CAPABILITY = 0x0000017A
TPM_CAP_TPM_PROPERTIES = 0x00000006
PT_MANUFACTURER = 0x105
PT_VENDOR_STRINGS = (0x106, 0x107, 0x108, 0x109)
PT_FIRMWARE_VERSION_1 = 0x10B
PT_FIRMWARE_VERSION_2 = 0x10C
WANTED = tuple(range(PT_MANUFACTURER, PT_FIRMWARE_VERSION_2 + 1))   # 0x105 to 0x10C: eight properties
MAX_RESPONSE = 4096
DEVICE = "/dev/tpmrm0"

# TCG TPM Vendor ID Registry (Family 1.2 and 2.0, version 1.07), the codes as fwupd's plugins/tpm/tpm.quirk lists them: the four ASCII
# characters of TPM_PT_MANUFACTURER, without trailing NUL or spaces. The names are the makers' own (fwupd writes "ST Microelectronics").
MAKERS = {
    "AMD": "AMD", "ANT": "Ant Group", "ATML": "Atmel", "BRCM": "Broadcom", "CSCO": "Cisco", "FLYS": "Flyslice", "ROCC": "Rockchip",
    "GOOG": "Google", "HPI": "HPI", "HPE": "HPE", "IBM": "IBM", "IFX": "Infineon", "INTC": "Intel", "LEN": "Lenovo",
    "MSFT": "Microsoft", "NSM": "National Semiconductor", "NTZ": "Nationz", "NSG": "NSING", "NTC": "Nuvoton", "QCOM": "Qualcomm",
    "SMSN": "Samsung", "SECE": "SecEdge", "SMSC": "SMSC", "STM": "STMicroelectronics", "SNS": "Sinosun", "TXN": "Texas Instruments",
    "WEC": "Winbond", "SEAL": "Wisekey",
}
CHIP_MAKERS = {"ATML", "BRCM", "FLYS", "GOOG", "IFX", "NSG", "NSM", "NTC", "NTZ", "ROCC", "SECE", "SEAL", "SMSC", "SMSN", "SNS", "STM",
               "TXN", "WEC"}   # makers of separate TPM chips (Google: the Titan chips of Chromebooks)

KIND_TEXT = {
    "amd-ftpm": "AMD fTPM, a firmware TPM in the processor's security processor",
    "intel-ptt": "Intel PTT, a firmware TPM in Intel's Management Engine",
    "pluton": "Microsoft Pluton, a TPM in the processor",
    "microsoft": "a TPM by Microsoft: Pluton in the processor, or the virtual TPM of Hyper-V",
    "chip": "a separate TPM chip by {maker}",
    "virtual": "a virtual TPM ({why})",
    "software": "TPM software ({why}), although no virtual machine was detected",
    "other": "a TPM by {maker}",
}

PA_410 = "https://www.amd.com/en/resources/support-articles/faqs/pa-410.html"
PA_420 = "https://www.amd.com/en/resources/support-articles/faqs/pa-420.html"
ACTIVISION = "https://support.activision.com/articles/trusted-platform-module-and-secure-boot"
KERNEL = "https://github.com/torvalds/linux/blob/v6.4/drivers/char/tpm/tpm-chip.c"
ST_UPDATE = "https://www.st.com/content/st_com/en/campaigns/tpm-update.html"
TPM_FAIL = "https://tpm.fail/"
FAULTPM = "https://arxiv.org/abs/2304.14717"
ZEN_KERNEL = "https://github.com/torvalds/linux/blob/v6.12/arch/x86/kernel/cpu/amd.c"
# ST's list: (first half, second half) of the affected firmware -> the version that fixes it (ST_UPDATE)
ST_TPM_FAIL = {(71, 0): "71.16", (71, 4): "71.16", (71, 12): "71.16", (73, 0): "73.20", (73, 4): "73.20", (73, 8): "73.64",
               (73, 5): "73.21", (73, 9): "73.65", (74, 0): "74.20", (74, 4): "74.20", (74, 8): "74.64", (74, 16): "74.64",
               (74, 5): "74.21", (74, 9): "74.65"}
# systemd-detect-virt prints these for containers. A container that is given /dev/tpmrm0 uses the host's TPM: it is judged by its maker.
CONTAINERS = {"docker", "podman", "lxc", "lxc-libvirt", "systemd-nspawn", "openvz", "rkt", "wsl", "proot", "pouch"}


# The sentence that every advice naming firmware setup ends with (tgos.policy.checks.BITLOCKER_NOTE, E-134), kept here as a copy because
# the Windows pre-check imports this module with the standard library only; tests/test_firmware_flaws.py checks that the two are equal.
BITLOCKER_NOTE = "If Windows with BitLocker is on this PC, have its recovery key ready first."


def with_bitlocker_note(text: str) -> str:
    """`text` with BITLOCKER_NOTE at its end if it names firmware setup and does not warn about BitLocker yet (as checks.py does)."""
    if "firmware setup" in text.lower() and "bitlocker" not in text.lower():
        return f"{text.rstrip()} {BITLOCKER_NOTE}"
    return text


class TpmInfoError(Exception):
    pass


@dataclass
class Note:
    id: str
    level: str          # warn | info
    text: str
    sources: list[str] = field(default_factory=list)


@dataclass
class TpmInfo:
    read: bool = False
    manufacturer: str = ""          # the four characters, such as "AMD", "INTC", "IFX"
    maker: str = ""                 # the maker's name, from MAKERS
    vendor_string: str = ""         # TPM_PT_VENDOR_STRING_1 to _4, printable ASCII only
    firmware: str = ""              # a.b.c.d, as tpm.msc and fwupd write it
    firmware_raw: str = ""          # 0x + 16 hex digits: VERSION_1, VERSION_2 (as the Linux kernel prints it)
    kind: str = ""                  # amd-ftpm | intel-ptt | pluton | microsoft | chip | virtual | software | other
    text: str = ""
    notes: list[Note] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def status(self) -> str:
        """For the dashboard: warn when a note warns, unknown when the TPM could not be read, else info."""
        if not self.read:
            return "unknown"
        return "warn" if any(n.level == "warn" for n in self.notes) else "info"


# --------------------------------------------------------------------------------------------------------------
# the command and its answer
# --------------------------------------------------------------------------------------------------------------
def command(first: int = WANTED[0], count: int = len(WANTED)) -> bytes:
    """TPM2_GetCapability(TPM_CAP_TPM_PROPERTIES, property=first, propertyCount=count), without sessions."""
    body = struct.pack(">III", TPM_CAP_TPM_PROPERTIES, first, count)
    return struct.pack(">HII", TPM_ST_NO_SESSIONS, 10 + len(body), TPM_CC_GET_CAPABILITY) + body


def parse(response: bytes) -> tuple[dict[int, int], bool]:
    """({property: value}, moreData) from a GetCapability response. Raises TpmInfoError for anything else."""
    if len(response) < 10:
        raise TpmInfoError(f"the TPM's answer is {len(response)} bytes long")
    tag, size, rc = struct.unpack_from(">HII", response)
    if size != len(response):
        raise TpmInfoError(f"the TPM's answer says it is {size} bytes long but has {len(response)}")
    if rc:
        raise TpmInfoError(f"the TPM answered with error 0x{rc:x}")
    if tag != TPM_ST_NO_SESSIONS or len(response) < 19:
        raise TpmInfoError("the TPM's answer is not one to GetCapability")
    more, cap, count = struct.unpack_from(">BII", response, 10)
    if cap != TPM_CAP_TPM_PROPERTIES:
        raise TpmInfoError(f"the TPM answered with capability 0x{cap:x}")
    if more not in (0, 1) or 19 + 8 * count != len(response):
        raise TpmInfoError("the TPM's list of properties does not fit its answer")
    props = {}
    for i in range(count):
        p, v = struct.unpack_from(">II", response, 19 + 8 * i)
        props[p] = v
    return props, bool(more)


def read_properties(send) -> dict[int, int]:
    """The properties of WANTED that the TPM reports. `send`: command bytes -> response bytes. A TPM may answer with fewer than
    asked (moreData); then the rest is asked for, at most len(WANTED) times."""
    props: dict[int, int] = {}
    nxt = WANTED[0]
    for _ in WANTED:
        got, more = parse(send(command(nxt, WANTED[-1] - nxt + 1)))
        props.update({p: v for p, v in got.items() if p in WANTED})
        later = [p for p in got if p >= nxt]
        if not more or not later:
            break
        nxt = max(later) + 1
        if nxt > WANTED[-1]:
            break
    return props


def _ascii(value: int) -> str:
    """Four characters of a property, without NUL, spaces at the ends and anything that is not printable ASCII."""
    return "".join(chr(b) for b in value.to_bytes(4, "big") if 0x20 <= b < 0x7F).strip()


def quad(v1: int, v2: int) -> tuple[int, int, int, int]:
    return v1 >> 16, v1 & 0xFFFF, v2 >> 16, v2 & 0xFFFF


# --------------------------------------------------------------------------------------------------------------
# what the TPM is, and what is known about its firmware
# --------------------------------------------------------------------------------------------------------------
def describe(props: dict[int, int], virtualization: str | None = None, cpu: tuple[str, int, int] | None = None) -> TpmInfo:
    """TpmInfo from the properties. `virtualization`: systemd-detect-virt's word ('none' on real hardware), or None if unknown.
    `cpu`: (vendor id, family, model) of the processor, as /proc/cpuinfo gives them, or None if unknown."""
    info = TpmInfo(read=True)
    m = props.get(PT_MANUFACTURER)
    info.manufacturer = _ascii(m) if m is not None else ""
    info.maker = MAKERS.get(info.manufacturer, info.manufacturer or "an unknown maker")
    info.vendor_string = "".join(_ascii(props[p]) for p in PT_VENDOR_STRINGS if p in props)[:16]
    v1, v2 = props.get(PT_FIRMWARE_VERSION_1), props.get(PT_FIRMWARE_VERSION_2)
    if v1 is not None and v2 is not None:
        info.firmware = ".".join(map(str, quad(v1, v2)))
        info.firmware_raw = f"0x{v1:08x}{v2:08x}"
    info.kind, why = classify(info.manufacturer, info.vendor_string, virtualization)
    info.text = KIND_TEXT[info.kind].format(maker=info.maker, why=why)
    if virtualization in CONTAINERS:
        info.text += f" (seen from a container: {virtualization})"
    if info.kind not in ("virtual", "software") and v1 is not None and v2 is not None:
        info.notes = firmware_notes(info.manufacturer, v1, v2)
    if info.kind == "amd-ftpm" and cpu and cpu[0] == "AuthenticAMD" and zen(cpu[1], cpu[2]) in (1, 2, 3):
        info.notes.append(faultpm_note(zen(cpu[1], cpu[2])))
    if info.kind == "pluton":
        info.notes.append(Note("PLUTON", "info", "Linux drives Pluton as a TPM since kernel 6.3. No PC with Pluton has run TGOS yet."))
    elif info.kind == "virtual":
        info.notes.append(Note("VIRTUAL", "info", "What a virtual TPM measures describes the virtual machine, not a PC. The local "
                                                  "check TPM-1 warns about it."))
    elif info.kind == "software":
        info.notes.append(Note("SOFTWARE-TPM", "warn", "The TPM's maker code is IBM's, whose TPM code software TPMs such as swtpm run. "
                                                       "No virtual machine was detected, so the local checks count this TPM like a "
                                                       "physical one; only remote attestation, through the TPM's endorsement "
                                                       "certificate, shows that it is not one (KI-42)."))
    for n in info.notes:
        n.text = with_bitlocker_note(n.text)
    return info


def classify(manufacturer: str, vendor_string: str, virtualization: str | None) -> tuple[str, str]:
    """(kind, why) for KIND_TEXT. Inside a virtual machine every TPM counts as virtual: a TPM passed through to a VM is rare, and
    what the VM measures is not the PC's start anyway. A container is no virtual machine: its TPM is the host's."""
    if virtualization not in (None, "", "none", "unknown") and virtualization not in CONTAINERS:
        return "virtual", f"inside a virtual machine: {virtualization}"
    if manufacturer == "IBM":
        return "software", "IBM's TPM 2.0 code, which swtpm runs" if vendor_string.startswith("SW") else "by IBM"
    if manufacturer == "AMD":
        return "amd-ftpm", ""
    if manufacturer == "INTC":
        return "intel-ptt", ""
    if manufacturer == "MSFT":
        return ("pluton", "") if vendor_string.startswith("Pluton") else ("microsoft", "")
    if manufacturer in CHIP_MAKERS:
        return "chip", ""
    return "other", ""


def firmware_notes(manufacturer: str, v1: int, v2: int) -> list[Note]:
    a, b, c, _ = quad(v1, v2)
    version = (v1 << 32) | v2
    notes = []
    if manufacturer == "AMD" and a == 3 and c == 0:
        notes.append(Note("AMD-FTPM-ATTEST", "warn",
                          f"AMD lists fTPM firmware 3.*.0.* (this one is {'.'.join(map(str, quad(v1, v2)))}) as firmware whose attestation may "
                          "fail on Windows (error 0x80070490), so a game may turn off features such as ranked play or tournaments; AMD gave the "
                          "fix to the board makers in 2022. Activision names it as needing a BIOS update for Call of Duty. Whether it also "
                          "fails attestation on Linux is not known. Get the newest BIOS from the maker of the board or PC.",
                          [PA_420, ACTIVISION]))
    stutter = (version >> 48 == 3 and version < 0x0003005700000005) or (version >> 48 == 6 and version < 0x0006000000180006)
    if manufacturer == "AMD" and stutter:
        notes.append(Note("AMD-FTPM-STUTTER", "info",
                          "The Linux kernel 6.3 and 6.4 treated AMD fTPM firmware below 3.87.0.5 (6.x series: below 6.0.24.6) as the cause of "
                          "the short pauses (stutter) that AMD describes for Windows, where the fTPM works on the board's flash memory. The "
                          "kernel's comment writes these limits as 3.57.y.5 and 6.0.18.6; which reading AMD meant is not known. AMD says that "
                          "a BIOS based on AGESA 1.2.0.7 or newer resolves the stutter, but a newer BIOS does not always bring firmware above "
                          "the kernel's limit. Linux 6.5 and newer does not use an AMD fTPM as a source of random numbers, the use that Linux "
                          "tied to the stutter; whether TGOS's own use of the TPM causes pauses here was not measured.",
                          [PA_410, KERNEL]))
    if manufacturer == "STM" and (a, b) in ST_TPM_FAIL:
        notes.append(Note("ST-TPM-FAIL", "warn",
                          f"ST lists TPM firmware {a}.{b} as needing its update to {ST_TPM_FAIL[(a, b)]} or newer, which protects the TPM's "
                          "ECDSA signatures: their timing could give away the signing key (CVE-2019-16863, TPM-Fail). Get the TPM firmware "
                          "update from the maker of the PC.", [ST_UPDATE, TPM_FAIL]))
    if manufacturer == "INTC" and a in (302, 303) and b == 12:
        notes.append(Note("INTC-302-303", "warn",
                          f"Activision says that Intel PTT firmware {a}.12.*.* may need a firmware update for Call of Duty's attestation. Look "
                          "for a newer BIOS from the maker of the board or PC.", [ACTIVISION]))
    return notes


def zen(family: int, model: int) -> int | None:
    """The Zen generation that the Linux kernel 6.12 sets for an AMD processor (bsp_init_amd: X86_FEATURE_ZEN1 to ZEN5), else None."""
    ranges = {0x17: ((1, ((0x00, 0x2F), (0x50, 0x5F))), (2, ((0x30, 0x4F), (0x60, 0x7F), (0x90, 0x91), (0xA0, 0xAF)))),
              0x19: ((3, ((0x00, 0x0F), (0x20, 0x5F))), (4, ((0x10, 0x1F), (0x60, 0xAF)))),
              0x1A: ((5, ((0x00, 0x2F), (0x40, 0x4F), (0x60, 0x7F))),)}
    for gen, spans in ranges.get(family, ()):
        if any(lo <= model <= hi for lo, hi in spans):
            return gen
    return None


def faultpm_note(gen: int) -> Note:
    which = {1: "Zen 1 or Zen+", 2: "Zen 2", 3: "Zen 3"}[gen]
    how = ("Researchers showed on Zen 2 and Zen 3 processors in 2023 (faulTPM) that someone with the PC in hand can read the complete "
           "internal state of an AMD fTPM, in two to three hours and with parts that cost less than 200 USD; for Zen 1 and Zen+ they cite "
           "an older attack that reads the security processor's secret.")
    return Note("FAULTPM", "info",
                f"This processor is a {which} (the Linux kernel's count). {how} No firmware update fixes it. It matters for secrets that only "
                "the TPM guards, such as a disk key that the TPM releases without a PIN. That state includes the seed from which a TPM "
                "derives its endorsement key (TPM 2.0 Library, Part 1), so TGOS concludes, which the paper does not test, that the owner of "
                "such a PC could copy the fTPM's identity into software, and an anti-cheat could not tell the copy from the real one.",
                [FAULTPM, ZEN_KERNEL])


def read_cpu(path: str = "/proc/cpuinfo") -> tuple[str, int, int] | None:
    """(vendor id, family, model) of the first processor in /proc/cpuinfo, or None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(65536)
    except OSError:
        return None
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            break
        key, _, value = line.partition(":")
        fields.setdefault(key.strip(), value.strip())
    try:
        return fields["vendor_id"], int(fields["cpu family"]), int(fields["model"])
    except (KeyError, ValueError):
        return None


# --------------------------------------------------------------------------------------------------------------
# reading it on Linux
# --------------------------------------------------------------------------------------------------------------
def send_linux(cmd: bytes, device: str = DEVICE) -> bytes:
    """One command through the kernel's resource manager: write it, read the answer (one read: MAX_RESPONSE is the kernel's
    TPM_BUFSIZE). It blocks like the PCR reads of `tgos status` do: while another program uses the TPM, and at most for the kernel's own
    command timeouts. A non-blocking write and a timeout would not bound it either: the kernel's poll and close wait for the command."""
    fd = os.open(device, os.O_RDWR | os.O_CLOEXEC)
    try:
        if os.write(fd, cmd) != len(cmd):
            raise TpmInfoError("the command was not taken whole")
        return os.read(fd, MAX_RESPONSE)
    finally:
        os.close(fd)


def read_linux(virtualization: str | None = None, send=None, cpu: tuple[str, int, int] | None = None) -> TpmInfo:
    """TpmInfo of this PC's TPM; never raises. Without /dev/tpmrm0, or without root, it says so in `error`. `cpu` defaults to
    /proc/cpuinfo's."""
    send = send or send_linux
    try:
        return with_roca(describe(read_properties(send), virtualization, cpu if cpu is not None else read_cpu()), send)
    except FileNotFoundError:
        return TpmInfo(error=f"no {DEVICE}: the kernel drives no TPM 2.0")
    except PermissionError:
        return TpmInfo(error=f"{DEVICE} needs root")
    except (OSError, TpmInfoError, struct.error) as exc:
        return TpmInfo(error=f"the TPM could not be read: {exc}")
    except Exception as exc:  # noqa: BLE001 - the TPM's type is shown only: it must never stop `tgos status`
        return TpmInfo(error=f"the TPM could not be read: {exc.__class__.__name__}: {exc}")


def with_roca(info: TpmInfo, send) -> TpmInfo:
    """Adds the ROCA note (ekroca.py) to a separate Infineon chip. Never raises."""
    if info.kind == "chip" and info.manufacturer == "IFX":
        from . import ekroca
        info.notes.append(ekroca.note(send))
    return info


def with_reference_code(info: TpmInfo, bios_date: str = "", me: tuple[int, int, int] | None = None, cpu: tuple[str, int, int] | None = None) -> TpmInfo:
    """Adds the note about the two flaws of the TPM 2.0 reference code (tpmrefcode.py, D-367). `bios_date`: YYYY-MM-DD or ""; `me`: the
    Management Engine's version on an Intel PC, or None; `cpu`: as for describe()."""
    from . import tpmrefcode
    if info.read:
        found = tpmrefcode.note(info.kind, info.manufacturer, int(info.firmware_raw, 16) if info.firmware_raw else None, bios_date, me,
                                *((True, zen(cpu[1], cpu[2])) if cpu and cpu[0] == "AuthenticAMD" else ()))
        if found:
            info.notes.append(Note("TPM-REF-CODE", *found))
    return info


def text_lines(info: TpmInfo) -> list[str]:
    """For `tgos status` and the Windows pre-check: the TPM, then each note."""
    if not info.read:
        return [f"This PC's TPM: not read ({info.error})"]
    fw = f", firmware {info.firmware}" if info.firmware else ""
    out = [f"This PC's TPM: {info.text}{fw}"]
    for n in info.notes:
        out.append(f"  [{n.level.upper()}] {n.text}" + (f" ({', '.join(n.sources)})" if n.sources else ""))
    return out
