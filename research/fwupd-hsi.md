# What fwupd's Host Security ID checks, next to TGOS's checks (E-234)

**Status:** read, not run (THEORETICAL). Written 2026-12-16, before any new firmware check, as the survey of related
projects (PR 127) asked. Sources: fwupd's [HSI specification](https://fwupd.github.io/libfwupdplugin/hsi.html) and the
fwupd source at commit `c2466cbc` (2026-12-15), `plugins/uefi-boot/fu-uefi-boot-pk-device.c`.

## Why read it first

fwupd ships in Bazzite and so in TGOS. Its HSI report (`fwupdmgr security`) already reads firmware settings that TGOS
does not read: SPI flash locks, Intel Boot Guard, AMD Platform Secure Boot, SMM locks and others. A new TGOS firmware
check should not redo that work. It should also not be weaker than fwupd's version.

One difference decides how each finding can be used. fwupd reads registers and files at runtime as root. Nothing ties
those reads to the TPM, so for a verifier they are what the attester says (like PM-2). TGOS's verdict rests on what the
TPM quotes and the event log replays.

## fwupd's attributes and TGOS's checks

| fwupd attribute (HSI level) | What TGOS has |
|---|---|
| `Uefi.SecureBoot` (1) | SB-1, measured from PCR 7. |
| `Uefi.Pk` (1): the platform key is not a test key | **Nothing.** SB-1 only asks whether PK is set. See below. |
| `Uefi.Db` (2023 certificates) | `tgos status` shows KEK and db (D-080, KI-73). |
| `Uefi.BootserviceVars` (1), `Uefi.MemoryProtection` (3) | Nothing. Runtime reads only. |
| `Tpm.Version20` (1), `Tpm.EmptyPcr` (1), `Tpm.ReconstructionPcr0` (2) | TPM-1 and MB-1 do more: an EK certificate, a quote, and a replay of PCRs 0 to 9 and 14 (INV-07). |
| `Iommu` (2), `PrebootDma` (3) | IO-1 and IO-2 check the kernel's IOMMU, passthrough and IOTLB invalidation. The pre-boot DMA flag in ACPI (DMAR/IVRS) is not read. |
| `Kernel.Lockdown`, `Kernel.Tainted` (runtime `!`) | K-3 (lockdown on the measured command line), K-2 (module signatures enforced), PM-2. |
| `Spi.*`, `Mei.*`, `IntelBootguard.*`, `PlatformDebug*`, `PlatformFused` (1 to 3) | Nothing. Intel register reads. |
| `Amd.PlatformSecureBoot`, `Amd.SpiWriteProtection`, `Amd.SpiReplayProtection`, `Amd.RollbackProtection`, `Amd.SmmLocked`, `Amd.EntrySign` (1 to 4) | Nothing. Read through the kernel's `ccp` driver. |
| `Bios.CapsuleUpdates`, `Bios.RollbackProtection`, `Hp.Surestart` | Nothing. |
| `Cet.*`, `Smap`, `EncryptedRam`, `SuspendTo*`, `IntelGds` (2 to 4) | Nothing. |

## What follows

1. **The test platform key (PKfail) is the one gap TGOS can close with TPM-bound evidence.** The PK's contents are in the
   PCR 7 log as Secure Boot configuration, and the replay binds them.
   - fwupd flags a PK whose certificate subject or issuer contains `DO NOT TRUST` or `DO NOT SHIP`, or whose
     certificate has SHA-1 `a773113bafaf5129aa83fd0912e95da4fa555f91` (AMI's test key).
   - Anyone may hold the private key of such a PK, so anyone with root can rewrite KEK, db and dbx on that PC.
   - SB-2 and K-1 still catch the obvious uses: a boot authority that is not well known fails SB-2, and a binary on
     Microsoft's dbx list fails K-1 (D-078). A PC with such a PK still deserves a warning.
   - Built as E-235 ([D-117](../docs/decisions.md#d-117)).
2. **The rest of HSI is runtime information.** A shown-only line in `tgos status` with fwupd's HSI level, marked as
   attester-reported, would tell the PC's owner about SPI locks or Boot Guard without TGOS reading registers itself. Running
   fwupd from `tgos status` needs its daemon. That step is not built. It needs a lab VM case first, to see the JSON of
   `fwupdmgr security --json` in a VM, where most attributes are missing.
3. **No HSI value goes into the verdict.** None of them is bound to the TPM.

## Not shown

fwupd was not run on any TGOS PC or VM. The attribute list is the specification's. Only the platform-key test was read
in the source.
