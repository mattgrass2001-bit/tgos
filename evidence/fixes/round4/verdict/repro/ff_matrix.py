"""Falsefail review (round 3): honest platform variants of the genuine TGOS vector, appraised by the REAL Verifier.

Run inside tgos-lab:
  cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/review/falsefail/ff_matrix.py            (round 3 tree)
  cd <repo> && PYTHONPATH=/srv/tgos-lab/snap/r2-20261203/src python3 evidence/.../ff_matrix.py      (round 2 snapshot)

Each case is something an honest machine produces BEFORE the kernel starts (firmware, shim, GRUB, the boot parameters
the user/image set). ff_harness.honest() makes the platform consistent: the TPM PCRs are the replay of the case's log,
IMA's boot_aggregate is SHA-256(PCR 0-9 of that log) and PCR 10 the replay of the genuine IMA list (seal 'ok').
Base vector: tests/vectors/tgos-dev-protected (TGOS 0.1.1 image, Protected Gaming Mode, OVMF + swtpm: VIRTUAL TPM, so
the best possible verdict is met_on_virtual_tpm).
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ff_harness as H  # noqa: E402
from ff_harness import S, tcg  # noqa: E402

VM = "tgos-dev-protected"
RAW = S.raw_log(VM)
LOG = tcg.parse(RAW)


def first(pred) -> int:
    return H.index_of(RAW, pred)


def vname(e) -> str:
    return getattr(e.decoded, "name", "") if e.decoded is not None else ""


CALLING = first(lambda e: e.pcr == 4 and e.type == H.EV_EFI_ACTION)
SEP7 = first(lambda e: e.pcr == 7 and e.type == tcg.EV_SEPARATOR)
DB_AUTH = first(lambda e: e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and vname(e) == "db")
SBAT = first(lambda e: e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and vname(e) == "SbatLevel")
MOKLT = first(lambda e: e.pcr == 14 and e.text().startswith("MokListTrusted"))
APPS = [e for e in LOG.by_pcr(4) if e.type == H.EV_APP]
SHIM, GRUB, KERNEL = (a.index for a in APPS[:3])
PCI_ROM_DRIVER = first(lambda e: e.pcr == 2 and e.type == 0x80000004)   # EV_EFI_BOOT_SERVICES_DRIVER (OVMF NIC ROM)

CALLING_TXT = b"Calling EFI Application from Boot Option"
RETURNING_TXT = b"Returning from EFI Application from Boot Option"
OVMF_DXEFV = "7cb8bdc9-f8eb-4f34-aaea-3ee4af6516a1"          # OvmfPkg DXEFV FvNameGuid
UIAPP = "462caa21-7614-4503-836e-8ab6f4662331"               # MdeModulePkg UiApp FILE_GUID (= OVMF PcdBootManagerMenuFile)
SHIM_LOCK = "605dab50-e046-4300-abb6-3dd810dd8b23"
IMAGE_SECURITY_DB = "d719b2cb-3d3a-4596-a3bc-dad00e67656f"
MICROSOFT_OWNER = "77fa9abd-0359-4d32-bd60-28f4e78f784b"
DEVICE_SECURITY_DB = "b9c2b4f4-bf5f-462d-8adf-c5c70ac35dad"   # EFI_DEVICE_SECURITY_DATABASE_GUID (PFP 1.06 SPDM)


def ins(mapping: dict[int, bytes]) -> bytes:
    return S.rewrite(RAW, insert_before=mapping)


def pem_der(name: str) -> bytes:
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    pem = (H.REPO / "data" / "wellknown-keys" / name).read_bytes()
    return x509.load_pem_x509_certificate(pem).public_bytes(serialization.Encoding.DER)


# --- banks: rebuild the genuine log with another set of PCR banks (sha256 digests unchanged) ---------------------
ALG = {"sha1": 0x0004, "sha256": 0x000B, "sha384": 0x000C, "sm3_256": 0x0012}
SIZE = {0x0004: 20, 0x000B: 32, 0x000C: 48, 0x0012: 32}


def _walk(raw: bytes):
    hdr = 32 + struct.unpack_from("<I", raw, 28)[0]
    spec = raw[32:hdr]
    nalg = struct.unpack_from("<I", spec, 24)[0]
    sizes = {}
    for i in range(nalg):
        a, s = struct.unpack_from("<HH", spec, 28 + 4 * i)
        sizes[a] = s
    p = hdr
    out = []
    while p + 12 <= len(raw):
        pcr, et, cnt = struct.unpack_from("<III", raw, p)
        q = p + 12
        ds = {}
        for _ in range(cnt):
            a = struct.unpack_from("<H", raw, q)[0]
            ds[a] = raw[q + 2:q + 2 + sizes[a]]
            q += 2 + sizes[a]
        n = struct.unpack_from("<I", raw, q)[0]
        out.append((pcr, et, ds, raw[q + 4:q + 4 + n]))
        p = q + 4 + n
    return spec, nalg, out


def rebank(raw: bytes, banks: list[str]) -> tuple[bytes, dict[str, int]]:
    """The same boot with PCR banks `banks` allocated: what the firmware/shim/GRUB would have logged. For every event
    whose SHA-256 digest is the hash of a payload visible in the log (actions, separators, UEFI variables, GRUB
    strings) the other banks are computed over that payload; the rest (PE images, files, variable contents not in the
    log) cannot be recomputed and get a placeholder digest - their SHA-256 digests, the only ones the quote binds, are
    the genuine ones. SM3 placeholders are used throughout (hashlib has no SM3 here)."""
    spec, nalg, events = _walk(raw)
    algs = [ALG[b] for b in banks]
    newspec = (spec[:24] + struct.pack("<I", len(algs)) + b"".join(struct.pack("<HH", a, SIZE[a]) for a in algs)
               + spec[28 + 4 * nalg:])
    out = bytearray(struct.pack("<II", 0, 3) + bytes(20) + struct.pack("<I", len(newspec)) + newspec)
    stats = {"recomputed": 0, "placeholder": 0}
    for pcr, et, ds, data in events:
        s256 = ds[0x000B]
        payload = None
        if et != 3:
            text = data.rstrip(b"\x00")
            cands = [data, text]
            for pre in tcg.GRUB_PREFIXES:
                if text.startswith(pre.encode()):
                    cands += [text[len(pre):], text[len(pre):] + b"\x00"]
            payload = next((c for c in cands if hashlib.sha256(c).digest() == s256), None)
        digs = b""
        for a in algs:
            if et == 3:
                d = bytes(SIZE[a])
            elif a == 0x000B:
                d = s256
            elif a == 0x0004 and 0x0004 in ds:
                d = ds[0x0004]
            elif payload is not None and a in (0x0004, 0x000C):
                d = hashlib.new({0x0004: "sha1", 0x000C: "sha384"}[a], payload).digest()
            else:
                d = hashlib.new("sha384", b"placeholder" + s256).digest()[:SIZE[a]]
            digs += struct.pack("<H", a) + d
        if et != 3:
            stats["recomputed" if payload is not None else "placeholder"] += 1
        out += struct.pack("<III", pcr, et, len(algs)) + digs + struct.pack("<I", len(data)) + data
    return bytes(out), stats


# --- cases -------------------------------------------------------------------------------------------------------
def cases():
    yield "C0 control: genuine tgos-dev-protected", RAW, None
    yield "C1 control: genuine tgos-dev-general (General mode, expected not_met)", S.raw_log("tgos-dev-general"), "general"

    # PCR 4 ---------------------------------------------------------------------------------------------------------
    ui = H.ev(4, H.EV_APP, H.fv_app_event(OVMF_DXEFV, UIAPP), b"OVMF UiApp Authenticode (illustrative)")
    yield ("P1 firmware UI visited before booting TGOS (OVMF: ESC/F2, 'systemctl reboot --firmware-setup' or GRUB "
           "'UEFI Firmware Settings', then Continue/Boot Manager): UiApp in PCR 4 before 'Calling'"), ins({CALLING: ui}), None
    yield ("P2 control: first boot option failed to load (stale entry / no media / PXE timeout), nothing measured: "
           "Calling, Returning, Calling, shim"), ins({DB_AUTH: H.action(4, RETURNING_TXT) + H.action(4, CALLING_TXT)}), None
    usb = H.ev(4, H.EV_APP, H.file_app_event("\\EFI\\BOOT\\BOOTX64.EFI"), b"removable media loader (illustrative)")
    yield ("P3 first boot option's application ran and returned (e.g. removable media loader that exits), then the "
           "TGOS entry: Calling, X, Returning, Calling, shim"), ins({DB_AUTH: usb + H.action(4, RETURNING_TXT)
                                                                   + H.action(4, CALLING_TXT)}), None
    omit = H.ev(4, 0x00000012, b"BOOT ATTEMPTS OMITTED")
    yield "P4 EV_OMIT_BOOT_DEVICE_EVENTS (PFP) in PCR 4 instead of the boot-attempt actions", ins({CALLING: omit}), None
    mm = H.ev(4, H.EV_APP, H.file_app_event("\\EFI\\fedora\\mmx64.efi"), b"MokManager mmx64.efi (illustrative)")
    yield ("P5 pending MOK request (e.g. mokutil --import of an already-enrolled key, mokutil --timeout/--trust-mok "
           "request) and MokManager timed out / 'Continue boot': shim, MokManager, GRUB, kernel"), ins({GRUB: mm}), None

    # PCR 7 ---------------------------------------------------------------------------------------------------------
    spdm = H.ev(7, 0x800000E3, H.variable_data(DEVICE_SECURITY_DB, "devdb", b"\x00" * 28))
    yield "S1 PFP 1.06 SPDM device policy event (EV_EFI_SPDM_DEVICE_POLICY) in PCR 7", ins({SEP7: spdm}), None
    rom = H.ev(7, tcg.EV_EFI_VARIABLE_AUTHORITY,
               H.variable_data(IMAGE_SECURITY_DB, "db", H.guid_le(MICROSOFT_OWNER) + pem_der("microsoft-option-rom-uefi-ca-2023.pem")))
    yield ("S3 control: GPU option ROM verified by 'Microsoft Option ROM UEFI CA 2023' during PCI enumeration "
           "(authority logged before BDS)"), ins({PCI_ROM_DRIVER + 1: rom}), None
    yield ("S4 firmware logs EV_EFI_ACTION 'DMA Protection Disabled' in PCR 7 (VT-d/AMD-Vi on, firmware pre-boot / "
           "Kernel DMA Protection setting off)"), ins({SEP7: H.action(7, b"DMA Protection Disabled")}), None

    # PCR 14 --------------------------------------------------------------------------------------------------------
    pol = H.ev(14, tcg.EV_IPL, b"MokPolicy\x00", b"\x01")
    yield "M1 shim logs MokPolicy (present only when the MokPolicy variable is set) after MokListTrusted", \
        ins({MOKLT + 1: pol}), None

    # GRUB build ----------------------------------------------------------------------------------------------------
    g = tcg.parse(RAW).events[GRUB - 1]
    other = H.digest_ev(4, H.EV_APP, g.data, hashlib.sha256(b"Fedora 45 grub2-efi-x64 2.12-84.fc45 (not yet listed)").digest())
    yield ("G1 ESP holds a newer Fedora-signed GRUB build than the allowlist (rollback after an update, rebase from a "
           "newer Bazzite, or an ESP shared with another Fedora install; bootupd never downgrades)"), \
        S.rewrite(RAW, replace={GRUB: other}), None

    # kernel parameters on the protected (default BLS) line: rpm-ostree kargs land there ------------------------------
    for tag, extra in (
            ("K1 initcall_blacklist=acpi_cpufreq_init (old amd-pstate advice)", "initcall_blacklist=acpi_cpufreq_init"),
            ("K2 initcall_blacklist=simpledrm_platform_driver_init (old NVIDIA/simpledrm advice)",
             "initcall_blacklist=simpledrm_platform_driver_init"),
            ("K3 ima_hash=SHA256 (invalid spelling: match_string() is case-sensitive, the kernel keeps sha256)",
             "ima_hash=SHA256"),
            ("K4 control: bazzite-hardware-setup kargs (handheld/Framework/OneXFly/Slide/TSC fixes)",
             "amdgpu.ppfeaturemask=0xfffd7fff module_blacklist=hid_sensor_hub amdgpu.dcdebugmask=0x410 acpi=strict "
             "tsc=directsync video=eDP-1:panel_orientation=left_side_up plymouth.use-simpledrm=0 loglevel=0 "
             "drm.edid_firmware=eDP-1:edid/aokzoea1ar07_edid.bin"),
            ("K5 control: LUKS + NVIDIA + quiet boot kargs",
             "rd.luks.uuid=luks-0f5e3a3e-6c2b-4c7e-9d6c-0a1b2c3d4e5f rhgb quiet rd.driver.blacklist=nouveau "
             "modprobe.blacklist=nouveau nvidia-drm.modeset=1 nvidia-drm.fbdev=1"),
            ("K6 amd_iommu=on (no-op on Linux: 'Unknown option'; common in VFIO guides)", "amd_iommu=on"),
            ("K7 control: mitigations=off (TGOS-only K-6, not an EAC v2 check)", "mitigations=off")):
        yield tag, H.with_kargs(VM, extra), extra

    # PCR banks -----------------------------------------------------------------------------------------------------
    for tag, banks in (("T1 control: SHA-1 + SHA-256 + SHA-384 banks allocated", ["sha1", "sha256", "sha384"]),
                       ("T2 control: SHA-256 bank only (SHA-1 bank disabled in firmware)", ["sha256"]),
                       ("T3 control: SHA-1 + SHA-256 + SHA-384 + SM3_256 banks (Intel PTT, all banks)",
                        ["sha1", "sha256", "sha384", "sm3_256"])):
        log, stats = rebank(RAW, banks)
        yield f"{tag} [{stats}]", log, None


def main():
    print(H.code_label())
    print(f"base vector {VM}: Calling #{CALLING}, PCR7 separator #{SEP7}, db authority #{DB_AUTH}, SbatLevel #{SBAT}, "
          f"MokListTrusted #{MOKLT}, PCR 4 apps shim #{SHIM} GRUB #{GRUB} kernel #{KERNEL}, PCI ROM driver #{PCI_ROM_DRIVER}")
    rows = []
    for label, log, extra in cases():
        vm = "tgos-dev-general" if extra == "general" else VM
        rt = H.runtime_with(VM, extra) if extra not in (None, "general") else None
        try:
            res = H.honest(vm, log, rt=rt)
            st = H.show(label, res)
            c = {x["id"]: x["status"] for x in res["checks"]}
            bad = [i for i in ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")
                   if c.get(i) not in ("pass",)]
        except Exception as exc:  # noqa: BLE001 - report, keep going
            st, bad = f"ERROR {type(exc).__name__}: {exc}", []
            print(f"--- {label}\n    {st}", flush=True)
        rows.append((label.split(" ", 1)[0], st, bad))
    print("\n=== summary (EAC v2 rows not 'pass')")
    for k, st, bad in rows:
        print(f"{k:4} {st:22} {', '.join(bad)}")


if __name__ == "__main__":
    main()
