# TGOS Threat Model

Scope: the TGOS platform-integrity story — measured boot, the Protected-Gaming-Mode configuration, and the
attestation agent/verifier. It does **not** model the anti-cheat vendor's own runtime logic (Epic's eBPF
programs and systemd service), which TGOS does not own and must not interfere with. The properties that the code
must keep against these risks, with their tests, are in [security-invariants.md](security-invariants.md).

Guiding rule (project constraint): TGOS raises the *cost and visibility* of cheating and makes an honest machine
**easy to verify**. It does not claim to make cheating impossible, and it never hides a weakness. Several of the
most serious risks below are **unsolved for consumer PCs on any OS, Windows included**; they are stated plainly
rather than papered over.

Status tags: **[MITIGATED]** addressed in code/config with evidence; **[PARTIAL]** reduced, with residual risk;
**[OPEN]** known gap, not yet closed; **[PLANNED]** a measure that is not implemented yet;
**[OUT-OF-SCOPE-FIXABLE]** cannot be fixed by an OS (hardware/physical or publisher decision).

Revision: 2026-12-11, for TGOS 0.1.7, after review rounds 1 to 4c (DEVELOPMENT.md E-018 to E-044), the later reviews
(E-049, E-052), the five reviews of the update path ([record](../evidence/fixes/updates/review-0.1.6.md), E-054, E-055)
and the kernel-parameter sweep on the real protected line (E-058, R14). 0.1.6 added updates from GitHub (A5, §4.6, R8).
0.1.7 is 0.1.6 plus the fixes of the fourth and fifth reviews of the update path and of the hands-on sessions, and
`ujust tgos-updates dev` for the developer builds (E-057). The boot chain, the verifier and the policy checks are unchanged.
Later changes are marked with the version that has them, Where a sentence says "since 0.1.9", 0.1.8 does not have it.
IDs in brackets such
as (D4BP-1) name review findings; the reports are in [evidence/fixes](../evidence/fixes). Everything shown live here ran
on **virtual** hardware (QEMU/KVM, OVMF, swtpm, emulated IOMMU), unless it says physical. The only physical results come from one
PC. From its Windows: the EK certificate chain of its Intel PTT (E-015), and its firmware log, which TGOS's parser
replays to the TPM's values (E-053). From TGOS 0.1.7, installed next to that Windows: in one protected start TGOS's
own check says `met`, locally after the login and in an attestation signed by the real TPM, with the verifier on the same
PC ([record](../evidence/physical/first-start-2026-12-10.md), E-064). In the same start the attacks on the attestation that need
no restart were repeated there: foreign keys, old, late and changed evidence, a forged result. The real TPM or the verifier
refused each of them ([record](../evidence/physical/security-2026-12-11.md), E-067). No other attack below was tried on a physical PC.

---

## 1. Assets

| # | Asset | Why it matters |
|---|---|---|
| A1 | **Integrity of the measured-boot record** (PCRs 0–9 and 14 with the TCG event log, PCR 10 with the IMA list) | Everything the verifier concludes rests on these logs replaying to a genuine TPM quote. |
| A2 | **Genuineness of the TPM** (EK certificate → manufacturer root) | Distinguishes a real hardware TPM from a software/relayed one. The one thing a quote alone cannot prove about *which* machine. |
| A3 | **The protected kernel configuration actually in force** (lockdown, kexec off, IOMMU translating, module sig, BPF LSM) | These are the EAC v2 properties; if any is off while the attestation says on, the guarantee is void. |
| A4 | **The protected game process's memory** | What the anti-cheat ultimately protects; TGOS provides the kernel primitives (IOMMU, lockdown, ptrace scope, BPF LSM hooks). |
| A5 | **The signing trust anchors** (Fedora shim/db, Universal Blue MOK, well-known key list, verifier Ed25519 key) and, since 0.1.6, **TGOS's update keys** (a main key and a spare; the spare belongs offline and is not there yet, R8) and the GitHub account that publishes the images. The update keys are TGOS's own keys for update images only. They are not in the boot chain, which is unchanged from Bazzite ([check](../evidence/M4/0.1.7/desktop/judged.txt)) | Compromise of any lets an attacker produce a "valid" but dishonest boot or result. Whoever has an update key and can publish replaces the whole system on every TGOS PC within a day, and its measurements stay `met` (R10). |
| A6 | **Player privacy** (EK certificate, SMBIOS/GPT identifiers in the log) | The EK is a permanent, globally-unique hardware identifier; the log carries serials and disk GUIDs. |

---

## 2. Adversaries

| ID | Adversary | Capability assumed |
|---|---|---|
| ADV-root | **Cheat developer with root** on the attested machine | Full userspace root. Can load modules only if signed; under lockdown cannot write `/dev/mem`, MSRs, kexec. **Can extend any PCR 0–15 from locality 0** and controls the bytes uploaded as "evidence" ([R4 §F6](../research/R4-tpm-measured-boot.md)). |
| ADV-kmod | **Kernel-level cheat** | Wants to load unsigned/own-signed kernel code, or kexec a weaker kernel. |
| ADV-dma | **DMA / PCIe hardware cheat** | A bus-mastering device (internal M.2/PCIe slot, or external TB/USB4/OCuLink) reading game RAM directly. |
| ADV-fw | **Firmware / bootkit** | Code that runs before or beneath the OS (SMM, option ROM, malicious firmware). |
| ADV-tpm | **TPM bus / reset attacker** (Garrett) | Physical access to a discrete-TPM bus: interpose, sniff, reset, or substitute an external TPM. |
| ADV-vm | **VM-based cheat** | Runs the game in a VM and the cheat in the host (or vice-versa). |
| ADV-relay | **Relay / cuckoo attester** | Forwards attestation challenges to a second, honestly-booted machine. |
| ADV-verif | **Malicious or spoofed verifier** | Returns a "pass" the real policy would not, or impersonates a trusted verifier. |
| ADV-priv | **Privacy adversary** | Links players across sessions/accounts via the EK or log identifiers; or a curious operator aggregating evidence. |

---

## 3. Trust boundaries

```mermaid
flowchart TB
  subgraph HW["Hardware root (trusted by assumption)"]
    TPMHW["TPM 2.0 (EK)"]
    CPU["CPU: SMEP/SMAP/UMIP, VT-d/IOMMU"]
  end
  subgraph FWB["Firmware / boot (measured, not trusted a priori)"]
    UEFI["UEFI + Secure Boot db/dbx"]
    SHIM["shim (MS-signed)"]
    GRUB["GRUB (Fedora-signed)"]
  end
  subgraph KSPACE["Kernel space (integrity-enforced in protected mode)"]
    KERN["ublue-signed kernel"]
    LSM["lockdown + BPF LSM + SELinux"]
    IOMMU["IOMMU DMA translation"]
  end
  subgraph USPACE["User space (root = untrusted to the verifier)"]
    AGENT["tgos agent (attester)"]
    GAME["protected game + vendor AC service"]
  end
  subgraph REMOTE["Remote (independent)"]
    VERIF["verifier (Ed25519)"]
  end
  TPMHW --> FWB --> KSPACE --> USPACE
  AGENT -->|evidence| VERIF
  VERIF -->|signed result| USPACE
```

Key boundary: **everything userspace root reports is untrusted to the verifier.** Trust flows only from the
TPM-signed quote and the logs that replay to it. The runtime reads (`/sys`, `/proc`, `/run/tgos`) serve the *local*
status. Remotely they are attester-reported: they can add a failure, and they are never proof
([policy/checks.py](../src/tgos/policy/checks.py) docstring; `basis` field on every check). One counted check, PM-2,
can show a remote `pass` on such a report; that pass says only what the attester claims (R2).

---

## 4. STRIDE-style analysis per component

S=Spoofing, T=Tampering, R=Repudiation, I=Info disclosure, D=Denial of service, E=Elevation.

### 4.1 Firmware & boot chain (shim → GRUB → kernel)

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| T: boot an unsigned/modified kernel | replace kernel/bootloader | Secure Boot verifies each stage against db/MOK; PCR 7 records the verifying authorities ([R5](../research/R5-secure-boot-chain.md)). **K-1** also requires a well-known authority for the kernel (shim's vendor certificate or a well-known MOK) and identifies the first-stage loader (next row). It does not identify the kernel itself: an old signed one passes (R10). On TGOS protected boots, **K-10** (0.1.9, [D-106](decisions.md#d-106)) needs the kernel and the initrd of a published release | **[MITIGATED]** E-005/E-007 (virtual); K-10 UNIT (E-211) |
| T: firmware that does not enforce Secure Boot runs an unsigned pre-loader that chains the genuine shim (review policy-5) | "Always Execute" firmware policy + a pre-loader ahead of shim | K-1 requires the **first** PCR 4 boot application to be a shim whose Authenticode SHA-256 is on the reference allowlist (`data/reference/shim-allowlist.json`, built and signature-checked by `tools/refvalues.py`), and a Microsoft UEFI CA **db** authority event for it in PCR 7 | **[MITIGATED]** tests/test_boot_path.py (5 pre-loader variants: `met_on_virtual_tpm` before the fix, `not_met` after). Shown offline on constructed logs, not on live firmware. Real firmware that measures its own applications ahead of shim would fail closed (R13) |
| T: shim starts a kernel or UKI directly (UEFI boot entry with LoadOptions, GRUB skipped; possibly an old signed kernel whose EFI stub measures no LoadOptions) with IMA kept from extending PCR 10; root then writes a GRUB chain into PCR 4/8/9 and a matching IMA list (a residual of the independent re-test, E-023) | `initcall_blacklist=security_initcall_late` (Linux 7.x) or `=init_ima` (older kernels), or `elfcorehdr=… ima=off`, in the unmeasured LoadOptions; then `tpm2_pcrextend` on PCR 4/8/9/10 | TGOS accepts exactly one boot path, judged on TPM-bound PCR 4 order: allowlisted shim → (only if a MOK request was pending) the MokManager listed with that shim build → allowlisted GRUB build (`data/reference/grub-allowlist.json`: Authenticode digests of the OpenPGP-verified Fedora 45 grub2-efi-x64 2.12-81/-83 builds, signed under the Fedora CA; images that embed `disable_tpm_string_pcr`/`disable_shim_lock` are refused) → exactly one more application (the kernel GRUB had shim verify). A kernel or UKI that shim started is measured directly after shim, a place appended measurements can never take. MB-2 fails a PCR 8 GRUB load that PCR 4 does not back; K-1 fails every other path | **[MITIGATED]** tests/test_bootpath_anchor.py; all 13 forged variants are `not_met` ([matrix](../evidence/fixes/round3/bootpath-anchor-matrix-round3.txt), E-034). Live, with IMA running: a GRUB chain appended to a genuine shim → UKI boot is rejected; K-1 and MB-2 name the second PCR 4 application, and the quote did not match the forged log either ([log](../evidence/fixes/round3/prover3/live-uki-grubchain-attack.txt), E-036). That the PCR 4 order alone rejects the attack when IMA never ran is shown offline only: shim 16.1 refused to start a bare kernel ([log](../evidence/fixes/round3/prover3/live-fix3-shim-refuses-direct-kernel.txt)) |
| S: a Fedora-signed GRUB that measures nothing into PCR 8 stands in for TGOS's GRUB | Fedora 45 `grub2-efi-x64-cc` (`cc/grubx64-cc.efi`, built with `--disable-tpm-string-pcr`, grub2 patch 0447) verifies under the Fedora CA, so shim loads it | GRUB is identified by Authenticode digest, never by signer; `refvalues.py add-grub` refuses that marker | **[MITIGATED]** `test_fedora_signed_grub_that_measures_no_pcr8_cannot_stand_in_for_tgos_grub` (E-034) |
| D: an untouched chain fails because of GPU option-ROM authorities (review policy-9) | Microsoft Option ROM UEFI CA 2023 appears in PCR 7 | keys carry roles: `option-rom` authorities are named (WARN) and never count as a boot CA for K-1. Since 0.1.8 an `option-rom` key (or any key without the role `shim-vendor`, `mok` or `kernel-signer`) that is logged after shim's SbatLevel makes K-1 fail: such a CA never verifies a kernel (audit SB-2, [KI-64](known-issues.md)) | **[MITIGATED]** tests/test_boot_path.py; the K-1 role rule UNIT (`tests/test_audit_policy.py`, E-092); no recorded log has an authority after `SbatLevel` without a kernel-path role, and that shim logs a `db` CA again after `SbatLevel` is THEORETICAL |
| S: non-well-known signer passes as trusted | enroll a custom MOK or db key | SB-2 requires every PCR 7 authority ∈ well-known list; SB-3 requires every MOK ∈ well-known, bound to PCR 14. Since 0.1.8 ([audit of 2026-12-15](../evidence/audit-2026-12-15/README.md)): SB-2 and K-1 also fail on every PCR 7 event the policy skips, so an authority relabelled as a separator or a configuration event cannot hide (SB-1, [KI-61](known-issues.md)); a `shim-vendor-db` leaf passes SB-3 only if the shim that ran carries it (SB-4); a bound `MokListRT` is read up to 4096 entries and one that cannot be read fails SB-3 with the reason (LOG-1, SB-3, [KI-66](known-issues.md)) | **[MITIGATED]** E-005; the 0.1.8 rules UNIT (E-092). Two SB-1 cases remain, THEORETICAL and in no recorded log ([record](../evidence/audit-2026-12-15/fixes/policy.md)) |
| S: an enrolled key reads as a well-known one (0.1.8, independent test of the status work, F1) | whoever enrols a MOK chooses its 16-byte owner GUID; chosen as a DER header, the whole `EFI_SIGNATURE_DATA` (GUID and certificate) parses as a certificate whose names and key are the Universal Blue kernel key's, hidden in an extension of the attacker's own certificate | since 0.1.8 the shape of an authority or a `MokListRT` entry is taken from the variable's name, never from its bytes: only `"Shim"` (shim's built-in certificate) is read as a bare certificate; `db`, `MokListRT`, `vendor_db` and `devdb` are read after the owner GUID (`src/tgos/policy/measured.py`, `_cert_authority`) | **[OPEN] in 0.1.5 to 0.1.7**, where the real verifier said `met_on_virtual_tpm` for a kernel signed with the attacker's key (UNIT; that shim and MokManager keep such a GUID is not shown). **Fixed in 0.1.8** (UNIT, `tests/test_mok_owner_guid.py`, E-077, [record](../evidence/fixes/real-pc/status/FIXES.md)); [known-issues.md](known-issues.md), KI-47 |
| T: firmware does not actually enforce Secure Boot | MSI "Always Execute" policy ([R1 §2.4](../research/R1-eac-linux-v2.md)) | missing PCR 7 authority events fail SB-2 and K-1. K-1 counts a well-known `db` boot-CA authority only if it is logged in PCR 7 **before shim's SbatLevel** measurement (TPM-bound order; shim 16.1 measures SbatLevel at startup, before it starts GRUB). An authority that root appends after boot never satisfies K-1, with or without the IMA seal (E-034) | **[MITIGATED]** `test_db_authority_appended_after_shim_ran_fails_k1_without_the_seal`; firmware that runs unsigned code without logging any authority is only detected by the absence (no such firmware was tested; the firmware of the one physical PC logs its authority, [result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064; R13) |
| E: pre-boot DMA / firmware lies about IOMMU | Riot 2025 finding ([R3 §1](../research/R3-windows-platform-security-and-maa.md)) | `efi=disable_early_pci_dma`. Firmware that follows Microsoft's Kernel DMA Protection OEM requirement extends EV_EFI_ACTION `DMA Protection Disabled` into PCR 7 whenever VT-d/AMD-Vi or its DMA protection is disabled or lowered; that measured event fails IO-1 (tests/test_policy_honesty.py). TCG PFP 1.06 r52 defines no DMA event, so firmware that disables the IOMMU without logging it, or lies about it (Riot 2025), cannot be detected from measurements | **[PARTIAL]** where firmware implements the Microsoft requirement; **[OUT-OF-SCOPE-FIXABLE]** otherwise |
| T/E: a kernel parameter on the protected entry takes over the boot (F1, IMG-1, DV-R04, D4BP-6) | root adds `init=/bin/sh`, `kgdboc=`, `systemd.mask=tgos-protected-hardening.service`, `systemd.unit=emergency.target`, `--unit x`, `container=x` or `systemd.pull=…`. GRUB measures the line, and Epic's 12 checks still pass. In a Fedora VM `container=x` ended in a root shell without password ([log](../evidence/fixes/round4b/verdict/live/live-fix4b-vd.txt)) | **K-6** counts in the verdict (D-009). Replaced init processes, debug shells and kernel debuggers count on every line. Words that steer systemd, dracut or bootc count on the protected entry, in the spellings that systemd 262, dracut 111 and bootc 1.17 accept, including PID 1 options and environment variables (`UNIT_CONTROL` and `INIT_ENVIRONMENT` in [cmdline.py](../src/tgos/policy/cmdline.py)). On other lines they are not judged, because a distribution may use them itself | **[MITIGATED]** for the words TGOS knows (limits: R14): tests/test_verdict_r4.py, test_verdict_r4b.py, test_round4c.py; live on 0.1.7: `systemd.mask=` gives `not_met` locally and remotely ([log](../evidence/M5/0.1.7/runtime-checks.txt), E-057). The words that select the deployment (`ostree=` and others) are not judged (R10) |
| T: a kernel parameter weakens a protection (F1, DV-R04b, D4BP-5, D4BP-7, NEW-1, E-044) | for example: early DMA (`efi=no_disable_early_pci_dma`); CPU mitigations (`mitigations=off`, `nopti`, `dis_ucode_ldr`); kernel memory (`init_on_alloc=0`, `rodata=off`, `nokaslr`); IOMMU and interrupt remapping (`intremap=off`, `noapic`, `nolapic`); a log console or trace buffer at a memory address (`earlycon=uart8250,mmio32,<address>`, `trace_instance=x@<address>:<size>`), which lets root write into kernel memory although lockdown is on | **K-6** counts them on every line. It reads each value with that parameter's own parser and judges every occurrence, not only the last: the kernel ignores a value it cannot parse, so `rodata=off rodata=x` is off. IO-1 also fails on words that keep the IOMMU from starting (`acpi=off`, `nolapic`). Four words are reported but not counted, each with a reason: `vfio_pci.ids=`, `ima_appraise=`, `selinux=0`, `enforcing=0`. Values that K-2, K-3 or K-4 judge, such as `lockdown=none`, are also only reported here | **[PARTIAL]** K-6 is a reject list, not an allowlist: a word TGOS has not reviewed passes. R14 says how completeness was checked and what that cannot show. tests/test_verdict_r4b.py, test_round4c.py, test_param_effects.py |
| T: load forged CPU microcode from the initrd (EntrySign, CVE-2024-56161 and CVE-2024-36347; D4BP-1) | root puts a patch AMD never published into the initrd, which nothing verifies, and adds `microcode.amd_sha_check=off` | K-6 counts that word on every line, read like the kernel's early x86 parser, so quotes and `--` do not hide it | **[MITIGATED]** for the word (tests/test_round4c.py). A validly signed kernel from before the SHA-256 check, with a changed initrd, is the **[OPEN]** BYOVK gap (§4.6, R10); on TGOS protected boots K-10 (0.1.9, D-106) refuses any initrd but the release's, and any kernel but a published one (UNIT, E-211) |
| T: a boot program or driver that Microsoft revoked in dbx is measured on the boot, on a PC whose dbx lacks the revocation (for example BlackLotus's Windows boot manager, CVE-2022-21894, or a revoked shim or GRUB) | a stale or empty firmware dbx lets the revoked, still validly signed program start: before shim, in the kernel's place, as a PCR 2 driver, or as a shim or GRUB build that Microsoft revoked after TGOS allowlisted it | since 0.1.9, K-1 fails when any PCR 2 or PCR 4 extension (any logged type except `EV_NO_ACTION`) has the SHA-256 digest of a program on Microsoft's dbx list for x64 (`src/tgos/status/dbxlist.py`, the 154 optional revocations included), whatever this PC's dbx holds ([D-078](decisions.md#d-078)). The appraiser's own copy of the list decides, never one the attester sends; an empty copy fails every boot; `tools/gen-dbx-list.py` stops when a refresh revokes an allowlisted build | **[MITIGATED]** up to the list's date (2026-12-01), UNIT: `tests/test_dbx_verdict.py` and `tests/test_dbx_verdict_review.py`, 37 planted faults caught, independently reviewed ([record](../evidence/dbx-verifier/README.md), E-155). No real PC and no firmware ran a revoked program. Later revocations, certificates and SVNs: [KI-111](known-issues.md) |
| T: the firmware's platform key is a published test key (PKfail) | whoever has administrator rights can enrol new KEK, db and dbx entries with it | since 0.1.9 SB-1 warns when the measured platform key is a known test key (fwupd's rule, [D-117](decisions.md#d-117)). The warning does not change the verdict: what such a key enrols shows in SB-2 and K-1 when it is used (reasoned from the code, not tried) | **[PARTIAL]** UNIT (E-235, synthetic logs); no PC with such a key was measured |
| T: bootkit beneath the OS (ADV-fw) | malicious firmware/SMM | measured boot records firmware in PCR 0–3, but a verifier cannot tell honest from dishonest firmware without DRTM (not upstream, [R3 §5.2](../research/R3-windows-platform-security-and-maa.md)) | **[OUT-OF-SCOPE-FIXABLE]** |

### 4.2 TPM & the EK/AK identity

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| S: software TPM poses as hardware | present a swtpm/relayed key | EK cert must chain to a *physical* manufacturer root; classification `virtual` can never be upgraded ([tpm/ekcert.py](../src/tgos/tpm/ekcert.py)); virtual ⇒ `WARN`/`met_on_virtual_tpm` only | **[MITIGATED]** E-005 (correctly labels the lab swtpm virtual) |
| S: a certificate for another purpose, or an intermediate that may not issue, gives `physical` (audit EK-1 to EK-5, [KI-62](known-issues.md)) | a DICE alias or TLS client certificate issued under a physical anchor; an expired intermediate; a CA with `pathLenConstraint` 0 that issues a sub-CA; an intermediate without `keyCertSign`; a critical extension TGOS does not know | since 0.1.8 the leaf must be for an EK (the EK EKU `2.23.133.8.1`, or without an EKU a TCG subjectAltName naming a TPM maker; not a CA; no `keyCertSign`), every intermediate must be in its validity period with its path length and `keyCertSign`, and an unknown critical extension makes a certificate unusable ([D-042](decisions.md#d-042)). A malformed extension is a refusal, not an HTTP 500. Since the independent review (E-095): an intermediate with an EKU must name the EK purpose or `anyExtendedKeyUsage` (EKU chaining: a DICE Embedded CA cannot issue an EK leaf); an expired intermediate that issued the certificate below it while valid is used with a warning ([D-043](decisions.md#d-043)) | **[MITIGATED]** UNIT (`tests/test_audit_ekcert.py`, E-093, E-095). **[OPEN]** residuals: a leaf with no EKU but a TCG subjectAltName naming a TPM maker of the registry table is still accepted (a real hierarchy would have to certify a key that is not an EK; none is known); a CA with neither an EKU nor DICE evidence still issues (a DICE layer CA that carries DICE evidence needs the EK purpose or one of Intel's own anchors since E-210, [D-105](decisions.md#d-105), UNIT, since 0.1.9); a genuine DICE-based PTT chain whose issuer has only DICE EKUs would be refused (fails closed; not seen). A leaked key of an expired intermediate can sign a certificate dated back into its period and is accepted with a warning (D-043; TGOS has no trusted time). Taking such a CA out of `data/tpm-roots` does not stop a copy that the TPM sends; since E-237 the verifier refuses any certificate on the path that the trust set's revocation list names, stored, sent by the TPM or an EK certificate ([D-119](decisions.md#d-119), UNIT, since 0.1.9), and the defence against a leaked CA key is an entry there. The list is a snapshot of the makers' CRLs. Intel's On-Die CA CRL is in it (E-239); the CRL of AMD's fTPM issuing CAs cannot be read ([KI-145](known-issues.md)). That a real hierarchy certifies a key its owner can use is not shown. The PHYSICAL result of E-064 came from 0.1.7's code; 0.1.8's code was checked on that PC too (E-142, E-146, [KI-90](known-issues.md)) |
| S: AK not resident in the certified TPM | pair a genuine EK cert with a software AK | MakeCredential/ActivateCredential: only the TPM holding that EK, with that AK loaded, recovers the secret ([tpm/credential.py](../src/tgos/tpm/credential.py)); cross-check against the lab's virtual TPM passed, wrong-Name refused (`0x1df`); one physical TPM passed the activation too ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064); the quote's qualifiedSigner must be QN(AK as a child of the EK) (enforced by `tgos verifier`) | **[MITIGATED]** E-009 ([credential-xcheck.txt](../evidence/E-005/credential-xcheck.txt)) |
| T/E: dTPM bus interposer; reset-and-replay; external TPM via USB-SPI bridge (ADV-tpm) | physical bus access | **None at the OS level.** Kernel `TCG_TPM2_HMAC` protects only the *kernel's own* traffic, not firmware/bootloader extends ([R4 §F10.1](../research/R4-tpm-measured-boot.md)). Partial signals for a vendor: prefer fTPM/Pluton EK chains, track resetCount/clock per EK, ban EKs. The TGOS verifier does none of this; its result only carries the EK chain and the quote's clock | **[OUT-OF-SCOPE-FIXABLE]** (equally affects Windows) |
| I/E: fTPM full-state extraction (faulTPM, AMD Zen 1–3); TPM-Fail; ROCA | voltage fault / timing / weak keygen | the result names the TPM's manufacturer, model and firmware version, so a vendor can deny-list them; TGOS's verifier has no deny-list and cannot repair silicon ([R4 §F10.3](../research/R4-tpm-measured-boot.md)). Locally, `tgos status` names ST's TPM-Fail firmware, ROCA in an Infineon EK certificate and faulTPM by processor, as information only (D-048, KI-71). ROCA is the one of these a key shows: since E-236 (since 0.1.9) the verifier refuses an RSA EK or AK with ROCA's fingerprint, so such a TPM never gives `met` ([D-118](decisions.md#d-118)). TPM-Fail gives away elliptic-curve signing keys: since E-238 (since 0.1.9) the verifier refuses every elliptic-curve AK, so a key recovered that way cannot sign a quote it accepts ([D-120](decisions.md#d-120)) | **[OUT-OF-SCOPE-FIXABLE]**; ROCA keys **[MITIGATED]** UNIT (E-236); TPM-Fail on the AK **[MITIGATED]** UNIT (E-238) |
| T: S3-resume PCR reset (CVE-2018-6622); empty-PCR firmware (CVE-2021-42299) | firmware defect | none in TGOS: the result carries resetCount and restartCount (since 0.1.9 a tag of them made with the verifier's key, `quote.counters_tag`, which changes with a TPM reset or restart, [D-184](decisions.md#d-184)), but the verifier compares them with nothing. A vendor can re-quote after resume, watch the counters (the tag) and deny-list models | **[OUT-OF-SCOPE-FIXABLE]** (firmware fix) |

### 4.3 Measured-boot event log

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| T: forge the log to show a cleaner boot | send arbitrary event bytes | log must **replay to the quoted PCRs**; values for policy-relevant PCRs come from replay, never from the attester ([verifier/service.py](../src/tgos/verifier/service.py) `appraise`) | **[MITIGATED]** E-008 (`test_forged_event_digest_breaks_quote_binding`) |
| T: forge *event data* while keeping the digest | lie about what a digest covers | data↔digest binding checked for every policy-relevant event type ([eventlog/tcg.py](../src/tgos/eventlog/tcg.py) `check_event_data`); `check_all` must be empty | **[MITIGATED]** E-006/E-008 (`test_forged_cmdline_text_detected`) |
| T: append a forged `kernel_cmdline:`/MOK event *after* boot | ADV-root extends PCR 8/14 with a chosen digest and appends a matching event; the pair replays to the quote | facts come from the **first** occurrence (an appender cannot precede genuine events); duplicates, PCR 7 configuration events after the separator and extra separators are anomalies that fail MB-2/K-1 (R1) | **[MITIGATED]** E-018, live: [append-attack-live.txt](../evidence/fixes/append-attack-live.txt) |
| T: inject a command line into an **empty** PCR 8 (UKI/systemd-boot paths measure none), or extend any of PCR 0-9 after the kernel started (review eventlog-1, policy-2) | root extends PCR 8 with a forged GRUB `linux` body and its paired command line | **IMA boot_aggregate seal** (D-007): IMA's first entry is SHA-256(PCR 0-9) taken when the kernel initialises IMA. PCR 10 is quoted and derived only by replaying the uploaded IMA list. Any later PCR 0-9 extension breaks the seal, so MB-2 fails and the measured rows become UNKNOWN | **[MITIGATED]** tests/test_ima_seal.py (31 tests); live: E-023 |
| T: keep IMA from sealing through measured kernel parameters (FF3-3, DV-R02) | `initcall_blacklist=security_initcall_late`, `=init_ima` or a TPM driver's init; `elfcorehdr=… ima=off`; `driver_async_probe=tpm*` or `=*`; `ima_hash=sha1`/`md5`; `ima_template=ima`; a custom `ima_template_fmt`. Also `initcall_blacklist=` of an initcall that IMA's first TPM extension needs (`crypto_sha256_mod_init`, `crypto_sha1_mod_init`, `ecdh_init`, `cryptomgr_init`, `acpi_init`): with the sha256, sha1 or ecdh one skipped, PCR 10 stays zero while the TPM works, so root could fabricate the whole IMA list (shown on Fedora 45's 7.2.11 kernel: [sha1](../evidence/fixes/round4b/bootpath/vm_ima_closure.log), [sha256 and ecdh](../evidence/fixes/round4b/bootpath/vm_genuine_boots.log)) | `measured.ima_seal_params` (checked against Linux v7.3.5). What keeps IMA from extending PCR 10 fails MB-2 and K-6 on every line. What only weakens the seal (hash, template), `elfcorehdr`, `ima=off` and `evm=fix` fail K-6 on every line and MB-2 on a protected one. An `initcall_blacklist=` name counts in K-6 on every line unless it is one of the ten in `measured.HARMLESS_INITCALLS` (CPU-frequency and framebuffer drivers, and the AF_ALG initcalls Red Hat recommends against CVE-2026-31431). An `ima_hash=` value the kernel rejects, such as `SHA256`, changes nothing and is not reported. `lsm=`/`security=` cannot drop IMA (LSM_ORDER_LAST) | **[MITIGATED]** `test_protected_line_that_disables_or_weakens_ima_is_rejected`, tests/test_bootpath_r4.py, test_bootpath_r4b.py |
| T: switch a measured guarantee off by skipping the initcall behind it (DV-R02) | `initcall_blacklist=kexec_core_sysctl_init`: the sysctl is never registered, so the kernel does not find the measured `sysctl.kernel.kexec_load_disabled=1` and kexec stays enabled. Likewise `printk_late_init` (`kptr_restrict`, `dmesg_restrict`), `bpf_syscall_sysctl_init`, `init_events_core_sysctls` and `pci_iommu_init` (no IOMMU groups) | K-6 counts every initcall name that is not known to be harmless, on every line. K-4 also fails when the kexec initcall is skipped, and IO-1 when an IOMMU one is. Lockdown, the BPF LSM, Landlock, IPE and `kernel.yama.ptrace_scope` cannot be switched off this way: they are not set up by initcalls | **[MITIGATED]** tests/test_bootpath_r4b.py, test_verdict_r4b.py; the effects were shown on Fedora 45's 7.2.11 kernel ([boots](../evidence/fixes/round4b/bootpath/vm_genuine_boots.log), part I) and checked against the TGOS kernel's symbols and the v7.3.5 source |
| T: relabel measurements: GRUB prefix text, event types and PCR 14 names are not covered by the digests (review eventlog-1 part 2) | a pre-boot `grub_cmd: echo <protected args>` relabelled as `kernel_cmdline:` | label-independent grammar: every PCR 8 body must hash to its digest. The command line is the body immediately after the single GRUB `linux` body and must equal GRUB's quoting of that body's arguments | **[MITIGATED]** tests/test_boot_path.py (constructed from genuine logs, not shown live). Since the audit (E-092, E-095): SB-2 and K-1 also fail on a PCR 7 event that the policy skips, on a configuration event for a variable firmware does not measure, on shim's `SbatLevel` before the PCR 7 separator and on a log without a PCR 7 separator ([KI-61](known-issues.md), `tests/test_audit_policy.py`); THEORETICAL: no firmware is known to measure the separator late. A `db` authority relabelled as the first `db` configuration event is not caught |
| T: post-boot PCR 14 (`MokList*`) append | PCR 14 is outside the seal (PCR 0-9 only) | positional first-occurrence grammar; SB-3 hashes the uploaded `MokListRT` against the first PCR 14 measurement. On the accepted path PCR 4 proves that shim 16.1 reached GRUB. shim logs MokList and MokListX before it starts GRUB and halts in Secure Boot mode if a measurement fails, so both positions are always shim's; MB-2/K-1 fail if either is missing. `MokPolicy` (0x00 or 0x01) is accepted once, directly after `MokListTrusted`, for shim builds whose own table logs it there (M1). Root can append that event too, which gains nothing, because no check uses its value. `MokSBState` (shim's validation switched off) is placed by its digest-bound PCR 7 event, so relabelling cannot turn it into one of the others | **[PARTIAL]** bound by shim's verified behaviour, not sealed; after `mokutil --untrust-mok`, an appended `MokListTrusted` at position 3 is accepted, but SB-3 does not use it. tests/test_bootpath_r4b.py |
| D: malformed or truncated log crashes the verifier (review eventlog-2) | crafted Spec ID header, digest sizes or event sizes | bounds-checked parser. The log is rejected and the result is a signed `not_met` | **[MITIGATED]** E-020 tests |
| T: the verifier and the kernel read different command lines (review policy-1/3/4/6/10, IMG-3) | GRUB quotes, comma-prefix IOMMU lists (`iommu=pt,`), dash-spelled or doubled-dot `sysctl.` names, `bootconfig`, repeated `lockdown=` | exact ports of the kernel's `next_arg`/`parse_args`, `process_sysctl_arg` and `lock_kernel_down` semantics. A protected line must be plain words separated by single spaces, without quotes, backslashes or `--`. IOMMU parameters must match an allowlist. The booleans `iommu.passthrough`/`iommu.strict` accept the words every kernel since v4.6 reads the same way (0, n, no, off and 1, y, yes, on, in any case). They reject version-dependent words (`true`/`false` only since v5.19, `enabled`/`disabled` only since v6.16; older kernels ignore them and keep the build default) and malformed values (`0x1`, `01`, comma lists). `amd_iommu=on` is accepted because it does nothing. `bootconfig` fails IO-1, MB-2 and K-6 on every line. Since 0.1.8 K-6 also reads the line as systemd (`'` and `"` quote, a backslash is kept or unescaped), dracut (`dracut-getarg`), a shell and kmod (module options of any module part, no stop at `--`) read it, because those programs read `/proc/cmdline` themselves ([D-040](decisions.md#d-040); audit CMD-1 and CMD-2, [KI-60](known-issues.md)) | **[MITIGATED]** tests/test_cmdline_semantics.py; the user-space readings UNIT (`tests/test_audit_cmdline.py`, E-091), their ports THEORETICAL (from memory of systemd 262, dracut 111 and kmod 34; no boot has shown that those programs read the line so) |
| D: truncate/withhold part of the log | partial evidence | required-PCR coverage enforced in the quote; replay of a truncated log won't match | **[MITIGATED]** `required_pcrs` in `verify_quote` |

### 4.4 Attestation agent (attester, root) and local status

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| R/T: lie about runtime state | craft `runtime{}` in the evidence | runtime reads are untrusted: they can add failures, never prove anything. SB-1 to SB-3, K-1 to K-4 and K-6 pass on the TPM-bound log alone. A remote pass of IO-1 or K-5 proves the measured REQUEST only (basis `measured+attester-reported`): IO-1 the measured IOMMU parameters and the absence of a firmware `DMA Protection Disabled` PCR 7 event (which fails it), K-5 the measured `lsm=...,bpf`. K-5 also needs the attester to report `bpf` as active; without that report it is `unknown`. The IOMMU hardware state (groups, domain types, DMAR/IVRS) and the active LSM set are attester-reported, and each check's detail says so ([policy/checks.py](../src/tgos/policy/checks.py)). For the version after 0.1.10 the published initrd's own measurement of these states decides K-2 to K-5, IO-1 and IO-2, so a lying report no longer hides an IOMMU that is off ([D-219](decisions.md#d-219), E-476, UNIT); an older published initrd, and a device that appears later, still leave it to the report. **PM-2** (Protected Gaming Mode's runtime enforcement) is attester-reported as a whole: a reported failure gives `fail`, an incomplete report `unknown`, no report `n/a`. VIRT-1 is always emitted remotely: a virtual EK chain is `WARN` whatever the attester claims; an attester's `none` is `UNKNOWN` (a claim, never proof of bare metal). MB-3 is always reported (FAIL if the reported `/proc/cmdline` differs from the measured line, otherwise UNKNOWN). `platform.virtualization`, `kernel` and `os` are labelled attester-reported in the signed result | **[PARTIAL]** robust for measured checks. IO-1/K-5 prove the request, not the hardware or kernel-build state (§4.1 DMA row, R14). An attester that lies about PM-2, or leaves the facts out, gets the same verdict as an honest one (R2). K-7, K-9 and CPU-1 are informational |
| D: malformed runtime data aborts the appraisal (DV-R05) | a JSON list or object where a number or text belongs, e.g. as a process ID | the policy checks the type of each value it uses. A wrong type never makes a counted check pass, and the attester still gets a signed result | **[MITIGATED]** tests/test_verdict_r4b.py |
| E: wineserver/other root process reads game memory (ADV-root) | `process_vm_readv`, ptrace, `/proc/pid/mem` | the *vendor's* BPF LSM + Yama `ptrace_scope=1` (protected mode: descendants and explicit `PR_SET_PTRACER` exceptions only) police this ([R6 §F4](../research/R6-kernel-security.md), [R7](../research/R7-wine-proton-anticheat.md)); TGOS supplies the hooks, the vendor sets policy. Scope 2 was tested and breaks Wine's cross-process memory APIs (docs/performance.md F1; D-006) | **[PARTIAL]** depends on the vendor's eBPF policy; see R4 for what the verdict does not count |
| S: a user is shown a forged local status (PROTO-3) | `TGOS_RUN_DIR`, or a `/run/tgos` that others can write | the dashboard reads only `/run/tgos/status.json`, and only if the file and its directory belong to root and nobody else can write them. `TGOS_RUN_DIR` works only with `--testing-env-run-dir`; the data is then shown as untrusted test data and privileged actions are off | **[MITIGATED]** tests/test_round4_protocol.py. Root can still forge the local status: only remote attestation is meant to convince anybody else |
| S: a user is shown a forged attestation result (KI-98) | `--attestation-file` and `--attestation-conf` added by a program of the same user, for example in a `~/.local/share/applications` override of the dashboard's desktop entry: a result signed with its own key, and that key as the pinned one | since 0.1.9: a result or key named with either option, and the result embedded in a status file chosen with `--status-file` or `--testing-env-run-dir`, is shown as untrusted test data and never used; Run attestation and the mode switches are off; the hidden `--now` works only with those two ([D-074](decisions.md#d-074)) | **[MITIGATED]** at UNIT level, tests/test_audit2_dashboard.py (E-153) |
| S: a user is shown requirement profiles of their own choosing (KI-106) | `--games` or `$TGOS_GAMES_FILE` (for example in `~/.config/environment.d`) with a profile that needs no checks | since 0.1.9: a list named that way gets an error notice and a heading that says so ([D-074](decisions.md#d-074)) | **[MITIGATED]** at UNIT level, tests/test_audit2_dashboard.py (E-153 round 2) |
| D/E: the active local user disturbs the system's jobs through the dashboard's units (KI-95) | `systemctl start --job-mode=flush tgos-status.service` under a polkit yes for `manage-units`, which cannot see the job mode: every queued job is cancelled, a reboot included; `replace-irreversibly` makes reboots fail while the job runs | since 0.1.9: no polkit rule for `manage-units`; the dashboard starts the units through `pkexec tgos-dashboard-trigger status\|attest` (yes for the active local session only), which accepts one word, uses the job mode `fail` (it never reverses a queued job) and `--no-ask-password` (no tty password agent as root), and says yes to the session polkit maps the caller to, which for a process outside any session is the user's display session ([D-073](decisions.md#d-073)) | **[MITIGATED]** at UNIT level, tests/test_audit2_dashboard.py (E-153); no polkitd or systemd PID 1 ran |
| T: root adds a GRUB build to the local allowlist | `/etc/tgos/grub-allowlist.d/*.json` | `tgos status` accepts builds listed by any installed TGOS deployment or by such a file, because an honest rollback needs it (R13). A remote verifier never reads the attester's files. If it runs on a TGOS machine itself with the installed data, it also uses that machine's lists | **[MITIGATED]** remotely; local status trusts root by design |
| T: root lists another kernel or initrd as a release's | `/ostree/deploy/*/deploy/*/usr/lib/tgos/data/reference/boot-files.json` (K-10, D-106; review RB-3) | `tgos status` reads every installed deployment's list, because an honest rollback boots an older release; an entry cannot be checked for structure as a GRUB build can. A remote verifier pinned to its own copy never reads the attester's files; one that runs from the installed data on a TGOS machine also reads that machine's lists. A withdrawal in any list wins | **[MITIGATED]** remotely; local status trusts root by design |
| T: root lists another deployment as a release's, or marks an initrd as measuring | `deployments.json` and `boot-files.json` (`pins_deployment`) of the installed deployments (K-11, D-121) | as the row above: `tgos status` reads every installed deployment's lists, a verifier pinned to its own copy never reads the attester's files; a withdrawal in any list wins; K-11 is not counted | **[MITIGATED]** remotely; local status trusts root by design |
| T: root writes PCR 11's whole sequence after the boot | the initrd measured nothing (PCR 11 still zero), then root extends `enter-initrd`, a listed word, `leave-initrd`, `sysinit`, `ready` (review RV40-1) | K-11 passes only when K-10 matched an initrd that a lab run showed to measure and to stop the boot when it cannot, K-6 passes and systemd's own reading of the line holds `tgos.mode=protected` (the condition of TGOS's measuring units, D-115); SMBIOS credentials: see the next row | **[PARTIAL]** UNIT (E-240); no initrd is marked yet |
| T: firmware or a VM's host adds units through system credentials (KI-146) | the SMBIOS type 11 OEM strings (`io.systemd.credential:systemd.extra-unit.<name>=...`, `systemd.unit-dropin.*`) or qemu's fw_cfg; systemd imports them in the initrd and after it, and the measured command line does not show them | the protected entry carries `systemd.import_credentials=no` ([D-122](decisions.md#d-122)), and K-6 counts a word that switches the import back on. Entries of 0.1.8 and before lack the word, and K-6 does not count its absence yet | **[PARTIAL]** UNIT (E-241); VIRTUAL (E-242: a protected boot ignored an SMBIOS credential, the General boot imported it); [UNTESTED] on a PC |

### 4.5 Development verifier

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| S: spoof a trusted verifier | MITM returns "pass" | results are Ed25519-signed and AUTHENTICATED only with a pinned verifier key (`--verifier-key` / `VERIFIER_PUBLIC_KEY`, required by the dashboard); unpinned results are labelled UNAUTHENTICATED, exit 5, and are never shown as valid; plain `http://` to non-loopback verifiers is refused unless explicitly allowed; redirects are not followed | **[MITIGATED with a pinned key]** E-011, E-033 |
| I/S: another local user listens on the loopback port of a plain-http verifier (audit L-1) | any account can bind a loopback port from 1024 up (the development verifier's 8080 too), and the active user may start `tgos-attest.service` without a password; the root agent sent the EK, its certificate, the AK and the event log before any signature was checked, and the TPM quoted a session the listener chose | since 0.1.9 the agent sends nothing over plain `http://` until `/proc/net/tcp` or `tcp6` shows that the socket that took this very connection belongs to root or to the agent's own user; `localhost` is refused for plain `http://`; `--allow-insecure-http` / `ALLOW_INSECURE_HTTP=yes` turns the check off ([D-070](decisions.md#d-070)) | **[MITIGATED]** UNIT (E-151, a real loopback listener of uid 65534 got nothing). Open: a root-owned socket handed to another process (systemd socket activation with `User=`, a root proxy in front of a user's service) is trusted; with the allowance the old exposure returns for that run |
| T: rely on an old signed result (PROTO-2) | a result without `expires_at` passed `tgos verify-result` forever | a result is valid until its signed `expires_at`, 600 s after `issued_at`. A missing or invalid `expires_at`, or a lifetime over 24 h, is a failure: `tgos verify-result` exits 1, and `tgos status` and the dashboard never show such a result as current | **[MITIGATED]** tests/test_round4_protocol.py ([old results](../evidence/fixes/round4/protocol/proto2_legacy_results-rerun.txt)) |
| S: present a valid result of another machine or session (verifier-9) | hand a relying party somebody else's result | the relying party can set a challenge (`tgos attest --challenge`), which goes into the quote nonce and the signed result. `tgos verify-result --challenge`, `--expect-ak-name` and `--expect-ek-pseudonym` check it; since 0.1.9 an empty one is an error (exit 2) instead of being skipped (KI-137) | **[MITIGATED]** if the relying party uses them (E-033, E-219); a live relay remains (R6) |
| T: replay an old good quote | resend a prior quote | nonce = SHA-256(label‖session‖activated secret‖challenge) with a new 32-byte secret per session; sessions are single-use with a 120 s TTL ([service.py](../src/tgos/verifier/service.py)) | **[MITIGATED]** E-008 (`test_wrong_nonce_rejected`); N-09a on 0.1.7 ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)) |
| D: burn a session or exhaust the verifier (verifier-10, P-SESS) | anyone who knows a session id; slow clients; a client that opens sessions or connections in bulk (any EK certificate is enough to open a session, also one that chains to no anchor) | a session is consumed only by its activation token (a quote signed by the session AK over the activated nonce). In total 16 connections, 1,024 open sessions and 2 appraisals at once (`503` beyond). Per client address 8 of those connections and 64 of those sessions (`429` beyond); all of 127.0.0.0/8 is one address. 30 s per socket operation, 120 s to deliver a request, and a hard cap on threads ([limits](attestation-protocol.md#21-limits)) | **[MITIGATED]** against one address: while one address sent evidence near the size limit (30.7 MiB with 152,485 IMA entries) on 16 connections, an attester elsewhere got 5 of 5 attestations through, each in under 6 s ([measurement](../evidence/fixes/round4b/protocol/psess_appraisal_load.txt)). **[OPEN]** against several: 2 addresses together take every connection slot and 16 fill the session table ([shown](../evidence/fixes/round4b/protocol/psess_live.txt)); with the same load from 2 addresses only 1 of 15 attestations got through ([measurement](../evidence/fixes/round4b/protocol/psess_appraisal_load_two_addresses.txt)). Also, clients behind one NAT share its limits, and CPU is not limited per address. A public verifier needs a proxy with its own limits |
| D: one request costs far more than its size (PROTO-1, DS-1, D4BP-3, S4B-1) | up to 32 MiB of nested JSON arrays without any TPM; a body that makes the JSON check itself slow; evidence whose measured command line is megabytes long | the path is routed before the body is read; session requests are limited to 1 MiB; evidence is read only for an open session. A linear scan bounds the JSON structure before it is parsed. At most 2 appraisals run at once, and an IMA list is parsed up to 300,000 entries. Only the first 16 KiB of a measured line are read; a line longer than the kernel accepts is malformed and fails. The EK certificate and each chain certificate are at most 16 KiB and are refused before the request is parsed; an OID over 64 bytes is refused (RE-5: one 1 MB request cost 44 s of CPU, the reviewer's figure, E-095); certificate subjects are cut to 256 characters (RP-2). Since 0.1.9 a TPM-sent chain certificate with a key of a kind no maker's CA uses is ignored (E-246, E-251), and the lists in a result are cut (E-215, [KI-112](known-issues.md)) | **[MITIGATED]** at most 0.8 GiB measured under sustained load ([peak](../evidence/fixes/round4b/protocol/psess_appraisal_load_two_addresses.txt)), under 50 MiB when idle again ([memory](../evidence/fixes/round4b/protocol/psess_memory.txt)); a 40,000-word line costs 0.06 s instead of 110 s ([cost](../evidence/fixes/round4c/prover/appraise_cost.txt)). The lab unit also has `MemoryMax=2G`. **Since 0.1.8 the PCR selection of a quote is bounded too** (audit TPM-1/VER-1, [KI-63](known-issues.md)): a quote may select only SHA-256 with `sizeofSelect` at most 3, so one request of 13 MB no longer costs 114.5 s of CPU but is refused in 0.1 s (UNIT, single runs in one container, `tests/test_audit_verifier.py`, E-094; the agent's own request: 1.0 s). Not tried: load from several addresses |
| D: fill the verifier's disk | anyone: a software TPM with its own CA gets sessions and appraisals (result: untrusted), and every appraised evidence body, up to 32 MiB, is kept in `<state>/results/` | since 0.1.9 ([D-108](decisions.md#d-108)): `<state>/results/` is kept under 1 GiB (`--store-limit`), the oldest files go first, and an evidence body larger than the limit is not kept; `audit.jsonl` is rotated at 64 MiB with three old files, and each audit field is cut. Before, one client address stored 1.6 GiB in 30 s ([measured](../evidence/fixes/round4b/protocol/psess_appraisal_load.txt)) | **[MITIGATED]** UNIT (E-217): 40 padded attestations and 3,000 refused requests left 31.4 MiB under a 32 MiB limit and 242 KB of audit files under a 64 KiB limit, against 83.7 MiB and 437 KB before ([measurement](../evidence/fixes/verifier-disk/disk-use.txt)). The price: older records are pushed out. Not covered: other writers on the same file system |
| E: non-restricted AK signs attacker data | present a decrypt/unrestricted key | `check_attestation_key` requires fixedTPM/fixedParent/sensitiveDataOrigin/restricted/sign and a fixed signing scheme with SHA-256 or stronger ([tpm/structures.py](../src/tgos/tpm/structures.py)) | **[MITIGATED]** E-008 (`test_non_restricted_key_rejected`) |
| S: a *dishonest* verifier over-claims (ADV-verif) | operator lies | every result carries the DEVELOPMENT disclaimer; it is explicitly **not** an Epic/EAC decision; vendors run their own verifier | **[MITIGATED by labelling]** (D-004) |
| D: parser is the attack surface | malformed TPM/log structures | bounds-checked readers that "fail loudly" ([structures.py](../src/tgos/tpm/structures.py) `Reader`); strict event-log grammar; since E-218, mutation fuzzing of every parser, of the policy behind the event-log parser, of the verifier's HTTP front end and (E-219) of the relying party's `tgos verify-result`; since E-247 also systemd's PCR 11 log, K-11's rule and the EK rule of D-123: 24 fixed-seed tests in every unit run ([tests/test_fuzz_regression.py](../tests/test_fuzz_regression.py)) and a longer campaign | **[MITIGATED]** UNIT: no crash, 5xx, slow input, `met` with changed TPM-bound parts, or accepted changed result found; 17 of 17 planted faults caught ([record](../evidence/fixes/parser-fuzz/README.md)), and 25 of 25 in the code E-247 added ([record](../evidence/fixes/parser-fuzz-2/README.md)). Mutation from genuine seeds, not coverage-guided. Found on the way: IMA template names are not TPM-bound (KI-136, no verdict impact) |
| D: very large IMA lists exceed the request limit | `ima_policy=tcb` produces tens of thousands of entries | evidence may have 32 MiB. A genuine `ima_policy=tcb` list of 22,055 entries took 4.1 MB ([live run](../evidence/fixes/round4/protocol/live_tcb_vm.txt)). Anything larger than the limit gets HTTP 413 with a reason that names the IMA list | **[PARTIAL]** fails closed; trimming the list to the quoted PCR 10 prefix is future work |

### 4.6 Signing anchors & supply chain (A5)

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| E: compromise of a well-known signing key | Universal Blue / Fedora / verifier key theft | SPKI-pinned well-known store ([wellknown.py](../src/tgos/policy/wellknown.py)); re-issued cert for same key still matches, a look-alike never does; verifier key is 0600 | **[PARTIAL]** — key compromise is catastrophic by nature; SBAT/dbx revocation is the upstream remedy |
| T: old, vulnerable *signed* kernel ("BYOVK", F2) | boot a known-bad kernel that is still validly signed | none that counts. "Signed by a well-known key" admits it, and no check compares the kernel's digest with a reference. SB-4 shows the SbatLevel minimum but is informational, and SBAT cannot revoke kernels without SBAT metadata. Since E-155 (in 0.1.9) K-1 refuses a PCR 2 or PCR 4 digest on Microsoft's dbx list (§4.1, [D-078](decisions.md#d-078)), but that list names boot loaders, boot managers and EFI tools, and no entry is named as a Linux kernel. Reference values for TGOS's own kernels exist since 0.1.9 (K-10, [D-106](decisions.md#d-106)): on a TGOS protected boot only a published release's kernel passes, and an entry's `withdrawn` field refuses a kernel, but none is withdrawn yet and other boots are judged without it ([R3 §2.12](../research/R3-windows-platform-security-and-maa.md), [R4 §F10.5](../research/R4-tpm-measured-boot.md)). Since E-266 (in 0.1.9) a relying party can set its own floor without waiting for a withdrawal: `tgos verify-result --require-min-release VERSION` refuses a result whose K-10 matched files that only older releases shipped ([D-131](decisions.md#d-131); UNIT) | **[OPEN]** (R10); TGOS protected boots: **[PARTIAL]** (UNIT, E-211, E-266) |
| T: a listed GRUB build with a published flaw runs code under Secure Boot | write a crafted grub.cfg, file system, LUKS header or theme that a GRUB without the 2026-12 fixes reads (CVE-2026-136524, CVE-2026-136678 and 14 more), then let that code extend PCR 8 and 9 as a published boot would and start another kernel | none that counts. K-1 accepts GRUB 2.12-81 and 2.12-83 (every TGOS PC boots 2.12-83); since E-381 (since 0.1.9) the GRUB list names the fixes each lacks and SB-5 warns, not counted ([D-183](decisions.md#d-183)); 2.12-84, which has them, is listed. SBAT cannot revoke the old builds without revoking 2.12-84 too (KI-211) | **[PARTIAL]**: shown, not counted; closed for a PC only when it starts GRUB 2.12-84 and a later decision counts SB-5 |
| T: a changed TGOS is published (since 0.1.6) | the GitHub account or the update key is taken over | installed systems accept every image under the project's namespace (`ghcr.io/mattgrass2001-bit`, also names that Bazzite's recipes derive, such as `tgos-nvidia-open`) only with a signature of one of TGOS's two keys (`/etc/containers/policy.json`, put back at every start by `tgos-update-rule.service`, which also removes narrower rules that would win). A PC with 0.1.5 has neither the rule nor the keys: its one change to the published address is protected by HTTPS only. For the tested versions the workflow signs only the digest that passed the release test in the lab (`release/tested-images.json`) and keeps the key in one job that runs nothing from the image. Since 9 December 2026 the developer branch (`dev`) has a second job with the same key: it signs the images built from every push to that branch, untested, as `tgos-dev` and `tgos-nvidia-dev`. A signature names its repository, and the rule accepts it only there (`matchRepository`), so a PC on the tested versions does not accept a developer build (in the build of 0.1.7, with the real skopeo against a test registry: a developer build copied to the address of the tested versions is refused there, [log](../evidence/M4/0.1.7/github-scripts.txt)). A valid signature therefore stands for a passed release test only under `tgos` and `tgos-nvidia`. Whoever has both the account and the key is not stopped | **[OPEN by nature]** (R8). Shown in the lab (virtual): the rule is in place after the unattended installation of 0.1.7 ([log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)) and after the update from 0.1.6 ([12 facts](../evidence/M5/0.1.7/judged-update.txt)); before that update the VM, still on 0.1.6, refuses an unsigned and a foreign-signed image, with a lab registry, a lab key and a rule that the lab wrote ([6 facts](../evidence/M5/0.1.7/judged-negative.txt), [log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)); the signing scripts sign the tested digest and refuse another one, a wrong key and a key that the version before does not know, with the real skopeo against a test registry with test keys ([39 facts](../evidence/M4/0.1.7/github-scripts.txt)). On GitHub, the run for the tag `v0.1.6` built both images again, found them identical to the tested digests and signed them; its own check accepted each signature with the keys of 0.1.6 and refused it with another key ([log](../evidence/M4/0.1.6/github-publish.txt)). The packages have been public since 10 December 2026, and `stable` was set to 0.1.6 by a manual run that first checked each image like a PC: readable without a login, the tested digest, a signature accepted with the keys of 0.1.6 ([log](../evidence/M4/0.1.6/github-publish.txt), last section). Then the first real update from GitHub's registry passed in a lab VM (virtual, commands over ssh as root, but GitHub's real registry, signature and keys; [30 checks](../evidence/M5/0.1.6/github-update.txt), E-056): a 0.1.5 installed from its lab ISO switched once to `ghcr.io/mattgrass2001-bit/tgos:stable` and loaded 0.1.6 with the tested digest (by HTTPS only, as above); after the restart the rule was in force, and Bazzite's updater, started by hand, found nothing new and accepted the image under the rule. A signature that matches no key of the PC is refused: for the try, the PC's two public keys were replaced by a key made on the spot, and a `bootc switch` to `:0.1.6` failed with "cryptographic signature verification failed"; nothing waited for the next start, and the keys were put back afterwards ([script](../lab/github-update-test.sh)). For 0.1.7 the first run for the tag `v0.1.7` uploaded both images to the developer address, because a workflow expression gave `-dev` for a tag too; its sign job found nothing at the address of the tested versions and refused, so nothing was signed or published, and since b6a30b4 a unit test evaluates the workflow's expressions. After the fix, the run for the tag (moved to b6a30b4, which changes nothing in the images) built both images identical to the tested digests and signed them; its check accepted each signature with the keys of 0.1.7 and with those of 0.1.6, and refused it with another key. At 11:23 CST on 10 December 2026 a manual run moved `stable` to 0.1.7 after checking each image like a PC: readable without a login, the tested digest, a signature accepted with the keys of 0.1.7 and with those of 0.1.6 ([record](../evidence/M4/0.1.7/github-publish.txt), E-059). Then, for the first time, an installed PC found a new version by itself, in a lab VM (virtual, commands over ssh as root, but GitHub's real registry, signature and keys; [33 checks](../evidence/M5/0.1.7/github-update.txt), E-059): a 0.1.6 installed from its lab ISO already followed `ghcr.io/mattgrass2001-bit/tgos:stable` under the rule; only its daily update service ran (`uupd.service`, which `uupd.timer` starts every day at 04:00; here it was started at once over ssh instead), with no switch and no other command; it loaded 0.1.7 under the rule, and after the restart 0.1.7 ran, still following `stable`, with the rule in force; a signature by another key was refused again. On the same VM, `ujust tgos-updates nvidia` then loaded the NVIDIA image of 0.1.7 from GitHub under the rule, with the tested digest, and `ujust tgos-updates desktop` brought the desktop image back (virtual, no NVIDIA card; [17 checks](../evidence/M5/0.1.7/github-nvidia.txt), E-059). On the one physical PC, 0.1.7 follows `stable` under the rule, and the updater app asked GitHub, accepted the signed image and found the version that already runs ([record](../evidence/physical/first-start-2026-12-10.md), E-064). On 11 December 2026 its timer started the daily update there by itself, at 04:11 CST; because that PC has local rpm-ostree changes, it went through `rpm-ostree upgrade`, asked for `stable` under the same rule and found no newer version ([log](../evidence/physical/first-start-2026-12-10/update-by-timer.txt), E-069). **Not shown yet:** an NVIDIA GPU, a version taken back on GitHub (next row), and a change of version on a physical PC (DEVELOPMENT.md section 5a says where the publication stands) |
| T: an OLD signed TGOS is given to PCs as `stable` (rollback attack) | somebody who can write to the package, or who forges the TLS connection to ghcr.io | none: bootc compares only digests, the signature names the repository but neither the tag nor a date, and an older version is accepted. The same holds for Bazzite. It is also the emergency brake: "give a version to all PCs" can move back on purpose. The brake does not reach every PC: one that has already loaded the bad version starts it once, and one with local rpm-ostree changes gets an older version only within the same Bazzite base ([guide §6](install-and-recovery.md#6-updates), which also names the issues of the helper `ujust tgos-updates` in 0.1.6, fixed in 0.1.7, and the way out on a PC that still runs 0.1.6). The PC still starts such a version; a relying party can refuse it in attestation when its kernel and initrd are files that only older releases shipped (`tgos verify-result --require-min-release`, E-266, [D-131](decisions.md#d-131); UNIT) | **[OPEN]**. Shown in a container with the real bootc and rpm-ostree, unsigned test images and a test registry (not a whole PC, not GitHub's registry; E-055). When `stable` moves back, bootc loads the older version for the next start, whether its date is older ([log](../evidence/fixes/updates/taken-back/back.txt)) or the same ([log](../evidence/fixes/updates/taken-back/same-date-back.txt)). rpm-ostree's own upgrade, which a PC with local rpm-ostree changes uses, refuses a version with an older date ("chronologically older") and loads it with `--allow-downgrade` ([log](../evidence/fixes/updates/taken-back/backrpm.txt)); it loads a version with the same date ([log](../evidence/fixes/updates/taken-back/same-date-backrpm.txt)). The date it compares is the image's date field, which is the Bazzite base's date in 0.1.6 and stays so on purpose (DEVELOPMENT.md section 5a). Since 0.1.9, a take-back version on an older base can be built with the bad version's date as a floor (`IMAGE_DATE_FLOOR`, [D-088](decisions.md#d-088), [KI-09](known-issues.md)) |
| D: updates are held back | the address is blocked, the package is made private or deleted, or the account is renamed (its name is in the origin of every installed system, and a stranger could take the old name); or the project publishes nothing: there is no fixed schedule, and Bazzite's security fixes reach TGOS only with a new TGOS version | Bazzite's updater shows "Some System Updates Failed", and after a month without a new image "There hasn't been an update in over a month". Never rename or delete the account (`image/README.md`) | **[PARTIAL]**. State on 10 December 2026 (DEVELOPMENT.md section 5a): the packages have been public since that morning, and `stable` has been 0.1.7 since 11:23 CST; in a lab VM an installed 0.1.6 found it with its daily update service, started at once instead of at 04:00 (virtual, E-059). But a newer Bazzite base exists (45.20261207, kernel 7.3.6), while 0.1.7 has the base of 0.1.6, 45.20261125 with kernel 7.3.5 ([build](../evidence/M4/0.1.7/desktop/image-build.txt), [kernel](../evidence/M4/0.1.7/desktop/kargs-and-kernel.txt)). 0.1.8 (2026-12-15) is on the newer base, 45.20261207 with kernel 7.3.6-ogc4.1 |
| T: the rule for updates is switched off on one PC | root, or an old changed `policy.json` that survives an update, or a changed key file in `/etc/pki/containers`, which survives every update too (second audit, U-3), or a `policy.json` in root's home (`/root/.config/containers/`, which the container tools read before `/etc` and which survives every update) | `tgos-update-rule.service` puts the rule of the running version back at every start (since 0.1.9 also the two key files it names, from the image's copy in `/usr/etc`: KI-101, D-072, UNIT); Bazzite's updater is started with `CONTAINERS_POLICY_JSON=/etc/containers/policy.json`, so the daily update and the updater app do not use the file in root's home. One exception in 0.1.6: a PC with local rpm-ostree changes is updated by rpm-ostree's daemon, which does not have that setting, so the file in root's home still counts there (fourth review, F3-RPMOSTREE-PATH, [record](../evidence/fixes/updates/review-0.1.6.md); fixed in 0.1.7). Root can still change `/etc`'s file between two starts, and root's own `bootc` commands (on 0.1.6 also `ujust tgos-updates`) still read the file in root's home. Since 0.1.7 rpm-ostree's daemon (which updates PCs with local rpm-ostree changes), bootc's own update service and the helper's switch use `/etc`'s file too, and `tgos-update-rule` names a file in root's home in the journal. The image of 0.1.7 adds drop-ins for the daemon and for bootc's service ([diff](../evidence/M4/0.1.7/desktop/image-diff-vs-bazzite.txt)). The release build's test of the helper with the real programs (in containers, with test images) shows it for the helper's switch: with a file in root's home that refuses every image, a plain `bootc upgrade` is refused, and the helper's switch still loads the image ([log](../evidence/M4/0.1.7/helper.txt), scenario rootpolicy) | **[MITIGATED]** for the old file, and for the updater (on 0.1.6 except on a PC with local rpm-ostree changes); root is out of scope |
| T: a program of the desktop user changes what the next start runs, or keeps updates from it (second audit, U-1; review RU-1) | any program of the logged-in administrator, without root and without a password: Bazzite's polkit rule lets `rpm-ostree rollback`, `cleanup`, `cancel`, `install`, `upgrade` and `refresh-md` run without one. The previous, older signed TGOS starts next (it still gets `met`, KI-29), a loaded update is dropped every day, root's update is stopped, packages are layered (D-014), the next update is loaded locked so that it never applies (`upgrade --lock-finalization`, on a PC with local rpm-ostree changes), or rpm-ostree is kept busy so that root's update is refused | since 0.1.9, `49-tgos-rpm-ostree.rules`, which polkitd reads before the base's rule, gives these actions and the others that change the next start back rpm-ostree's own default, an administrator's password (KI-96, D-071). Since the review this includes `upgrade` (also `--check`) and `repo-refresh`. Root is never asked, so the daily update and the updater app's "Start update" are unchanged. uupd's lock file `/run/uupd.lock`, which any program could hold because it is created 0644, is made root's alone by `tgos-uupd-lock.conf` in `tmpfiles.d` (the second review, RU2-2; on a running system **[UNTESTED]**). Not closed: uupd skips the daily update while the load, the memory use or the network is above its limits, or the network is metered, so a program that keeps one of them high or marks the network as metered at that time still keeps the update away. Up to 0.1.7 none | **[PARTIAL]** since 0.1.9 (UNIT; no polkitd has run the rule; uupd's load, memory and metered-network checks remain; the lock file's mode is not seen on a running system); open up to 0.1.7 |
| T: an untested developer build reaches a PC that follows the tested versions (since the developer branch, 2026-12-09) | a mistake in the workflow, or somebody who can write to the package | developer builds live in repositories of their own (`tgos-dev`, `tgos-nvidia-dev`). A signature names the repository it was made for, and the rule of every TGOS (`matchRepository`) accepts it only there, so a developer build that is copied to `tgos:stable` is refused (tried with the real tools in the third review: a signature moved to another repository is refused). The workflow's job for developer builds writes only to names that end in `-dev`, and the tested versions are signed only from a tag and only with digests from `release/tested-images.json` (unit tests pin both). **The key is the same** for both: a workflow changed to sign a developer build for a tested address would not be stopped by the key, only by review of the workflow. A separate developer key would close that; it needs the key in every image and was left out so that a PC with 0.1.6 can follow the developer builds | **[MITIGATED]** |
| T: a developer build is bad | every change is built and published before any test | only PCs whose owners ran `ujust tgos-updates dev` (it asks first) get them. The previous version stays in the boot menu; `ujust tgos-updates` brings the tested versions back, `hold` keeps a build | **[ACCEPTED]**: that is what the developer branch is for |
| T: a changed or foreign base image is built into TGOS (since 0.1.8) | somebody who can write to Universal Blue's package or forge the connection to ghcr.io | the build takes a base only with Universal Blue's signature: `lab/ublue-os.pub`, whose hash stands in `lab/bases.sh`, in the lab and as the first step of every job on GitHub (`.github/scripts/base-rule.sh`); a foreign key, a changed key file, an unsigned image, another maker's image and a tag are refused before anything is built. Universal Blue's backup key is not accepted, so a change of their key stops the build until a person changes the key file | **[MITIGATED]** in the lab (VIRTUAL, E-074, [record](../evidence/fixes/real-pc/base/README.md)); an independent tester repeated the refusals with skopeo 1.13 (UNIT, E-078). Not yet run on GitHub |
| T: the base opens made-up input devices to every user (since 0.1.8) | Bazzite 45.20261207's package `logitech-trueforce` makes `/dev/uhid` writable for every user, so any program could type and click as a new keyboard or mouse | TGOS replaces that one rule file, so `/dev/uhid` belongs to root as in 0.1.7; `/dev/uinput` stays with the person at the screen (Steam Input). The build check `image/build/udev-check.py` stops a later base whose udev rules or tmpfiles lines give input devices away | **[PARTIAL]**: the closed device VIRTUAL (E-074). The check is a model of udev and systemd-tmpfiles, not the programs: after an independent tester found 30 forms that it passed (E-078) it was compared with the real udev 255 on hand-written lines only ([known-issues.md](known-issues.md), KI-49). Nothing at run time looks at `/dev/uhid` |
| T: the base lets every program make up a disk (every version so far whose base has `kmod-vhba`, 0.1.8 among them) | The driver `vhba` for CDEmu's virtual drives is loaded at every start, and its udev rule gives `/dev/vhba_ctl` to every program of the person at the screen. What such a program answers is read as a disk with root's rights, and mounted without a password | For the version after 0.1.10: the module is closed ([D-235](decisions.md#d-235), [KI-263](known-issues.md)), `modules-check.py` stops a build in which it would be loaded, and `udev-check.py` stops one whose rules give away `/dev/vhba_ctl` or another maker of disks in a way that was not read. systemd's image mounter, which only SELinux kept from a program's file ([KI-264](known-issues.md)), answers root only ([D-236](decisions.md#d-236)) | **[PARTIAL]**: VIRTUAL (E-484, E-485). A crafted stick or card in somebody's hand still works, and an owner who opens the driver for CDEmu has the old state |
| T/D: the base lets every program write to the mainboard's service buses (every version so far, 0.1.8 among them) | `60-openrgb.rules` gives every I2C and SMBus node to every program of the person at the screen, and the kernel's `i2c-dev` checks nothing more. The memory modules' descriptions, voltage regulators and fan chips are there. A write can break a PC for good, or make a module look larger than it is, so that two addresses reach the same memory (compare CVE-2024-21944), which no check of TGOS sees | For the version after 0.1.10: `72-tgos-mainboard-bus.rules` keeps them for root, except on graphics cards, docks and USB devices ([D-237](decisions.md#d-237), [KI-265](known-issues.md)), and `udev-check.py` stops a build whose rules give such a bus away in a way that was not read | **[PARTIAL]**: VIRTUAL (E-486). Where OpenRGB is or was used, every program keeps the access. Root and whoever has the module in hand still can |
| E/T/D: root does things for a program without a password (0.1.8, and 0.1.9 on the same base) | The base's polkit files say yes to every change of the firewall (its `direct` interface runs `iptables` with the program's own words) and to everything that systemd can do to the daily update's units, so that a program can end the updates for good. The newer base also says yes to raw access to any USB device | For the version after 0.1.10: `49-tgos-ask-first.rules` asks for an administrator's password first ([D-239](decisions.md#d-239), [KI-266](known-issues.md)), and `polkit-check.py` stops a build in which the base says yes to anything that was not read | **[PARTIAL]**: VIRTUAL for the whole PC, UNIT for the rules (E-488). The administrator can be talked into giving the password. Networks, and with them the firewall's zone of a connection, programs from Flathub and Thunderbolt devices stay without one; services of root that do not ask polkit are not covered |
| E/T/D: services of root on the system bus that ask nobody (0.1.8, and 0.1.9 on the same base) | Waydroid's service starts on any program's call, also without Waydroid set up, and builds a container from the caller's words; `ratbagd` writes into a mouse what its buttons type; `cardwired` hides graphics cards from everybody's programs | For the version after 0.1.10: the first runs only where root has set Waydroid up, the other two take changes from root and `wheel` only ([D-240](decisions.md#d-240), [KI-267](known-issues.md)), and `dbus-check.py` stops a build with a service on the bus that nobody has read | **[PARTIAL]**: VIRTUAL (10 of 10 checks in a VM; with 0.1.8 four of them fail) (E-489). With Waydroid set up every program reaches its service. The administrator's own programs reach all three. The list says who decides, not that a service does it right |
| E/D: systemd's services of root for containers, virtual machines, images and disks (every version up to 0.1.10) | They answer every program over nine sockets, and four of them on the system bus. Three flaws of 2026 came in there; all are repaired in TGOS's systemd. `sshd` answers every program over a local socket, also while it is switched off | For the version after 0.1.10: only root reaches them, and the build stops at a new open socket that nobody has read ([D-263](decisions.md#d-263), [KI-311](known-issues.md)) | **[PARTIAL]**: VIRTUAL (developer build) (E-540). The desktop's own sockets stay open: sessions, names, the journal |
| E/D: other services of root that answer every program (every version up to 0.1.10) | Of 56 local sockets of root 32 answer every program. Two services behind four of them are of no use on a gaming PC: `systemd-homed` and `gssproxy` | For the version after 0.1.10: these two start only on a PC that uses them, and a VM case fails when an open socket of root is not among those that were read ([D-266](decisions.md#d-266), [KI-312](known-issues.md)) | **[PARTIAL]**: VIRTUAL (developer build) (E-544). 28 stay open: sessions, names, printers, the journal, the bus itself |
| E: built-in parts of the kernel that no game needs (every version up to 0.1.10) | Every program opens performance counters, the encryption service and multipath TCP, and in a user namespace of its own sockets for packets by hand, traffic control and the firewall's rules. More than 400 flaws of 2026 are in them; 7.3.9 still has 24 by the records | For the version after 0.1.10: guards in the kernel close them to programs without root, the firewall's rules in Protected Gaming Mode only ([D-264](decisions.md#d-264), [KI-313](known-issues.md)) | **[PARTIAL]**: VIRTUAL (developer build) (E-542). The kernel has many more parts that programs must reach. Root can take the guards out |
| E: Android's driver `binder` in the kernel (0.1.8, 0.1.9, 0.1.10) | Every program mounts `binderfs` in a user namespace of its own and talks to a driver with 26 CVE records since 2021. No open flaw is known | For the version after 0.1.10: a guard in the kernel leaves the mount to root ([D-241](decisions.md#d-241), [KI-268](known-issues.md)) | **[PARTIAL]**: VIRTUAL (E-383). While Waydroid runs, its driver is open to all. Root can take the guard out |
| T: root writes the processor's registers through a signed driver, although the lockdown is on (AMD processors; every version up to 0.1.10) | Bazzite loads `ryzen_smu` at every start; it takes an address and a value from root and does not ask the lockdown | For the version after 0.1.10: `module_blacklist=ryzen_smu` on the measured command line of Protected Gaming Mode, and no loading by itself in General Mode ([D-243](decisions.md#d-243), [KI-212](known-issues.md)) | **[PARTIAL]**: VIRTUAL: refused in Protected Gaming Mode, for root too, and not loaded by itself in General Mode (E-385). No check of a verifier asks for the word yet, and the kernel's own five thousand modules were not all read for others of this kind |
| I/T: a program reads or changes the memory of another program of the same person (General Mode; every version up to 0.1.10) | `ptrace`, `process_vm_readv` and `/proc/PID/mem`, which `ptrace_scope=0` of the package `yama-ptrace-enable` allows: what a browser or a password manager holds in memory | For the version after 0.1.10: `ptrace_scope=1` in every mode ([D-244](decisions.md#d-244), [KI-213](known-issues.md)) | **[PARTIAL]**: VIRTUAL: 14 of 14 checks (E-386). The program still reads the same person's files and `/proc`, and changes what they start next |
| E: the kernel's drivers for virtual machines, on a PC that runs none (every version up to 0.1.10) | Any program opens a socket of the kind `AF_VSOCK`, or `/dev/vhost-net` or `/dev/vhost-vsock`, and the kernel loads the driver; three flaws of the last years in the sockets gave root. Two whose use is not known here are open in 0.1.10's kernel | For the version after 0.1.10: the devices belong to root and the group `kvm`, and no request loads the sockets ([D-260](decisions.md#d-260), [KI-214](known-issues.md)) | **[PARTIAL]**: VIRTUAL (16 of 16 checks in a VM), UNIT for the build's checks (E-387). `/dev/kvm` stays open, and so do the sockets from the moment a virtual machine got one until the next restart |
| E/I: other computers on the network (every version up to 0.1.10) | The firewall lets everything in from port 1025 up. Passim answers there, started by fwupd or by any program, with fwupd's lists | For the version after 0.1.10: Passim is masked and fwupd does not ask for it ([D-242](decisions.md#d-242), [KI-269](known-issues.md)) | **[PARTIAL]**: VIRTUAL: with an open desktop and after fwupd's look for new lists nothing of the base waits for other computers but the two services that find names, and KDE Connect (E-384). Avahi, KDE Connect and what the PC's owner starts still answer |
| S/I: another computer on the network answers for a name without a dot (every version up to 0.1.10) | The PC asked all computers (LLMNR) and believed the first answer | For the version after 0.1.10: LLMNR is off ([D-267](decisions.md#d-267), [KI-315](known-issues.md)) | **[PARTIAL]**: VIRTUAL (developer build) (E-545). Names that end in `.local` (Avahi), a network drive's bare name (Samba, by NetBIOS) and a network's own DNS server are believed as before |
| T/I: another computer on the network tells the PC to send its traffic through it (every version up to 0.1.10) | The kernel obeyed ICMP redirects, which carry no proof of their sender | For the version after 0.1.10: it does not ([D-270](decisions.md#d-270), [KI-317](known-issues.md)) | **[PARTIAL]**: VIRTUAL (E-548). A computer that answers for the router's hardware address (ARP), gives out addresses (DHCP) or announces itself as a router (IPv6), and a hostile router, still see the traffic; encryption protects the content |
| E: somebody at a locked PC plugs in a prepared SD card, or a disk with the name `steamgames` (every version up to 0.1.10) | Root repaired and mounted it at once, and the kernel read its file system | For the version after 0.1.10: it waits until the PC is unlocked ([D-271](decisions.md#d-271), [KI-318](known-issues.md)) | **[PARTIAL]**: VIRTUAL (E-550). The kernel still reads the partition table and the first block of a btrfs disk, and RAID and LVM parts are still put together. A disk that comes over USB waits for the unlocking altogether (the next row) |
| E: somebody at a locked PC plugs in a USB device that was built to use a flaw in a driver (every version up to 0.1.10) | The kernel gave it to the driver that it asked for, one of about 350, also at the login screen and while the screen was locked | For the version after 0.1.10: only HID devices, with the plain driver, and hubs work before the PC is unlocked, and what was there before ([D-273](decisions.md#d-273), [KI-320](known-issues.md)) | **[PARTIAL]**: shown in a VM (E-552). The kernel's code for keyboards and mice, for hubs and for descriptions of devices stays open. Whoever can copy a device of the PC gets that device's drivers. The first minute after a start |
| E: somebody at a locked PC plugs a device into a Thunderbolt, USB4 or OCuLink socket (every version up to 0.1.10) | The kernel gave it to the driver that its numbers ask for, one of 592. `boltd` lets a new device in by itself when the IOMMU protects the memory | For the version after 0.1.10: only bridges and USB controllers get a driver before the PC is unlocked, and what was there before ([D-274](decisions.md#d-274), [KI-321](known-issues.md)) | **[PARTIAL]**: shown in a VM (E-553). The kernel's own code for PCI devices stays open. Whoever can copy a device of the PC gets that device's driver. The first minute after a start |
| E: somebody at a locked PC puts a prepared card or device into the slot for SD cards, or plugs a device into a FireWire socket (every version up to 0.1.10) | The kernel read the card's partition table, or gave the device to one of 22 drivers. A FireWire device reached 12, and as a disk the lowest 4 GB of the PC's memory | For the version after 0.1.10: only what was there before gets a driver before the PC is unlocked ([D-275](decisions.md#d-275), [KI-322](known-issues.md)) | **[PARTIAL]**: @@LEVEL554M@@ (E-554). A card in a reader that is a USB disk to the PC is read as before, and nobody mounts it. The kernel's own code for cards stays open. The first minute after a start |
| E: a program uses a flaw in the driver of the PC's AI processor (every version up to 0.1.10) | Any program opens `/dev/accel/accel0`; the drivers are young, and 37 flaws were published in AMD's in 2026 alone | For the version after 0.1.10: only root and the group `render` open it ([D-272](decisions.md#d-272), [KI-319](known-issues.md)) | **[PARTIAL]**: UNIT (E-551). The driver is still loaded. The graphics card stays open to every program, with its part for calculations (`/dev/kfd`) |
| E/I: other computers on a Wi-Fi network without a password (every version up to 0.1.10) | They reach every program of the PC that waits at port 1025 or above | For the version after 0.1.10: such a network gets the firewall's zone `public` ([D-262](decisions.md#d-262), [KI-310](known-issues.md)) | **[PARTIAL]**: VIRTUAL (developer build) (E-389). Networks with a password that all guests know, and cables, keep the usual zone |
| I/T: a program of the person at the screen reads, grabs or types into a real keyboard or mouse (from the base; seen in 0.1.7) | the base's `openrgb-udev-rules` and Solaar's rule give the person at the screen the nodes of hundreds of keyboards and mice (event, hidraw, hiddev, USB): any program of that person, a background one too, logs keys, grabs the keyboard or types into its node, past the desktop's isolation of input (KI-83) | since 0.1.9, `72-tgos-input-access.rules` takes the access from keyboard, mouse and other pointer event nodes, from USB nodes of devices with a boot keyboard or mouse interface, and from hidraw and hiddev nodes whose descriptor declares keys ([D-075](decisions.md#d-075)), except a Valve controller's hidraw node that Steam Input reads ([D-077](decisions.md#d-077)); the base of 0.1.10 brought a program that hands out any USB device's node, and it loses root's rights in the build, where a list of all such programs stops a new one ([D-231](decisions.md#d-231)); `udev-check.py` stops a rule that undoes it or changes before it what it reads, and the build refuses a udev older than 261 | **[PARTIAL]**: UNIT (E-154, with an independent review's fixes), not seen on a PC. Left: input-remapper's root reader-service while its GUI is in use (KI-110), a Logitech receiver's vendor interface, writable vendor interfaces, the keys of a Valve controller's lizard mode and a device that claims Valve's number (KI-109), `/dev/uinput` (Steam Input), Xwayland's X11 clients, the group `input` (KI-53) |
| E/T: any account makes input-remapper's root service type into the session of the person at the screen (from the base; seen in 0.1.7) | input-remapper's bus policy let every user own `inputremapper.Control` and call it; the service runs as root, does not check the caller, and loads key maps with macros from any folder (KI-84) | since 0.1.9, TGOS's policy file: only root owns the name, only root and `wheel` call it ([D-076](decisions.md#d-076)); `dbus-check.py` stops a build in which another file opens it | **[PARTIAL]**: UNIT with the real dbus-daemon and dbus-broker (E-154). Every program of a member of `wheel`, the person at the screen too, can still call it; the service's own checks need input-remapper; the GUI's root reader-service talks through pipes under `/tmp` that another account can make first (KI-110, THEORETICAL) |

### 4.7 Privacy (A6)

| Threat | Vector | Mitigation | Status |
|---|---|---|---|
| I: link a player across sessions via the EK | EK is a permanent unique ID | **inherent** ([R9 §H](../research/R9-attestation-prior-art.md)). TGOS policy: local-only by default; disclose EK only at explicit attestation; the dev verifier needs no account, and its results name the TPM by a pseudonym that differs per verifier. Since 0.1.8 the pseudonym is an HMAC of the EK's public key, so one TPM has one pseudonym, not one per encoding of its request ([D-041](decisions.md#d-041), [KI-65](known-issues.md)); every pseudonym changed value once. Since E-246 (in 0.1.9) only the RSA 2048 EK of template L-1 is taken, so a TPM with several certified EKs (the development PC's PTT has three) no longer has one pseudonym per EK ([D-123](decisions.md#d-123), [KI-148](known-issues.md)) | **[PARTIAL]** — vendors may *want* linkability for bans; TGOS documents what leaves the machine |
| I: link a player's results across verifiers through what the results carry | up to 0.1.8 every verifier's result names the same AK (`subject.ak_name`); every result also carries the TPM's clock with its reset and restart counters (`quote.clock`), digests over PCR 0 to 9 (`boot.boot_seal`), the EK certificate's subject, the TPM's firmware version and the kernel's line | since 0.1.9 the agent keeps one AK per verifier ([D-182](decisions.md#d-182), E-380), so the AK Name differs between verifiers; file-system identifiers are `<uuid>` ([D-181](decisions.md#d-181)); results carry no clock, counter, digest over PCR 0 to 9 or EK subject ([D-184](decisions.md#d-184), E-382) | **[PARTIAL]** since 0.1.9, UNIT: results still show the TPM's firmware version, a count of IMA entries, user-added kernel arguments and the PC's own keys, modules and devices where checks show them, and the saved `latest.json` the unsigned `boot_id`, which `tgos attest --json` does not print (D-184); a verifier's operator gets the whole evidence |
| I: the TPM vendor learns of an attestation | if the TPM stores no RSA EK certificate, the agent asks the vendor's web service for it (`tpm2_getekcertificate`, a lookup derived from the EK) | `ONLINE_EK_CERT=no` in `/etc/tgos/attestation.conf` switches the lookup off, as since 0.1.9 does a configuration file that cannot be read in full without a clear `ONLINE_EK_CERT=yes` (review RL-2). Such a machine then presents no certificate, and the verifier refuses the session | **[PARTIAL]** on by default |
| I: SMBIOS serials, disk and partition GUIDs, boot entries and file-system UUIDs | up to 0.1.8 the agent sends the whole firmware log (PCR 1 and 5 events, and a partition GUID in each image's device path in PCR 4), a signed result shows the measured kernel line with `root=UUID=`, and the development verifier stores every appraised evidence body with the EK certificate | since 0.1.9 ([D-181](decisions.md#d-181), E-379) the agent sends no data of the types that name the PC (GPT, boot variables, handoff tables, SMBIOS-style tables) in any PCR, and none in PCR 1, 3, 5 and 6 but data bound to its digest; an image's device path keeps only the parts the checks show; every digest stays, so replay is the same, and `tests/test_firmware_log_privacy.py` shows that no check reads the withheld data. A signed result writes GRUB's and the kernel's file-system identifiers as `<uuid>`. The verifier creates its state directory with mode 0700. Since 0.1.9 it keeps at most 1 GiB of evidence and results by default ([D-108](decisions.md#d-108)), and the evidence also carries systemd's records for PCR 11, and no other PCR's | **[PARTIAL]** since 0.1.9, UNIT: a configuration variable in PCR 1 is sent whole; the stored evidence keeps GRUB's text and the kernel's line with their UUIDs (PCR 8's digest is the text's), the MOK lists and PCR 7's certificates; results show `LABEL=` and `/dev/disk/by-id/...` values; up to 0.1.8 the whole log is sent |
| I: volume names and UUIDs in IMA's device-mapper records | since 0.1.9 (E-375) the protected entry carries `ima_policy=critical_data`, and the kernel then records each device-mapper mapping set up after IMA started, in plain text: its name and UUID, for an encrypted volume the LUKS UUID, for LVM the names its owner chose, also for disks unlocked later; `tgos attest` sends the whole IMA list, and the development verifier stores it | no key material is recorded (Linux v7.3 `dm-crypt.c` reports sizes and flags only); the EK already identifies the TPM to every verifier, and `root=UUID=` on the measured command line the root file system; the policy reads only the records' names, and a result never shows their contents ([D-133](decisions.md#d-133)). A record cannot be left out: PCR 10's replay needs every entry's whole data | **[ACCEPTED]** (0.1.9); **[UNTESTED]** on a PC |
| I: the files of an encrypted disk, on a PC that somebody else has | `ujust setup-luks-tpm-unlock` up to 0.1.10: without a PIN, its default, the TPM gives the key to every system that starts through the same certificates, also with a changed line in the boot menu (KI-316) | from the version after 0.1.10 on a PIN is the default, and the way without one has to be typed out ([D-269](decisions.md#d-269), [KI-316](known-issues.md)). A passphrase alone, the installer's way, is not affected | **[PARTIAL]**: VIRTUAL (developer build) (E-547). A key made before stays as it is, and whoever can open the TPM itself can still guess a short PIN |

---

## 5. Residual risks (stated plainly)

### R1 — Post-boot PCR-8 / PCR-14 append · **[MITIGATED]** (E-018, E-020, E-034; live proofs E-023, E-036)

Found on 2026-12-02: the interpreter took the *last* `kernel_cmdline:` event. Root on a General-mode boot could
therefore extend PCR 8 with a forged protected command line, append the matching event, and pass K-3/K-4/IO-1,
because the log still replayed to the quote. Root can extend any PCR 0-15 at locality 0, and lockdown does not
gate TPM extends ([R4 §F6](../research/R4-tpm-measured-boot.md)). The fix has four layers:

1. **First occurrence wins, and duplicates are anomalies.** An appender can never precede the genuine events.
   Demonstrated live on a real (virtual) PCR 8 ([append-attack-live.txt](../evidence/fixes/append-attack-live.txt)).
2. **Label-independent PCR 8 grammar.** The command line must be the body that follows the single GRUB `linux`
   body, and it must quote that body's arguments.
3. **IMA boot_aggregate seal for PCR 0-9** (D-007). It also closes the variant where the genuine boot measured no
   command line at all (UKI / systemd-boot paths): any extension after the kernel started breaks the seal.
4. **Boot-path anchor.** The seal only holds if IMA extended PCR 10 at boot, and IMA can be kept from doing so (a
   kernel started directly by shim with `initcall_blacklist=security_initcall_late` or `ima=off`). The boot path is
   therefore anchored on TPM-bound PCR 4 order (shim → allowlisted GRUB → one kernel), the firmware `db` authority on
   PCR 7 order (before shim's SbatLevel), and the measured command line may not keep IMA from sealing (§4.3). On the
   accepted path every policy fact is then bound by first occurrence without IMA, and a fabricated seal gains nothing
   ([matrix](../evidence/fixes/round3/bootpath-anchor-matrix-round3.txt), case P2). This layer on its own, without a
   working seal, is shown offline only (§4.1).

Residuals: PCR 14 is bound by the grammar plus the PCR 4 anchor, not by the seal. PCR 9 labels are not digest-bound
(the guarantee comes from PCR 4). Boots where IMA cannot seal for reasons outside the measured line (IMA unreadable, a
SHA-1 or legacy `ima` template, a non-default IMA PCR, an SPI/I2C TPM whose driver is a module so IMA runs in
TPM-bypass) fail closed remotely. That is an availability cost, not a bypass.

### R2 — Runtime IOMMU downgrade on an unbound device · **[PARTIAL]** (closed for a running protected boot, not attestable)

Root with `CAP_SYS_ADMIN` + `CAP_SYS_RAWIO` can write `identity` to `/sys/kernel/iommu_groups/<n>/type` for a device
with no driver bound, with **no lockdown check** ([R6 §F9](../research/R6-kernel-security.md)). In Protected Gaming
Mode, `tgos-protected-hardening.service` drops `CAP_SYS_RAWIO` from PID 1's bounding set early in boot. Nothing that PID
1 or the kernel's usermode helper starts afterwards can regain it: root shells and new units get EPERM (E-022,
[experiment](../evidence/M4/iommu-lock-experiment-fc45.txt)). An SELinux-based lock was rejected because of permissive
domains ([why](../evidence/M4/selinux-lock-rejected.txt)).

`tgos status` checks that the lock of *this* boot is in force (**PM-2**, counted in the verdict, D-009). PM-2 fails if:
- the result file of `tgos-protected-hardening` or `tgos-protected-sysctl` in `/run/tgos` is missing, not "ok" or from
  another boot (`boot_id`);
- `CAP_SYS_RAWIO` is still in the bounding set of PID 1 or of the kernel's usermode helper;
- a live process from before the drop still holds the capability;
- one of the two units is masked or failed;
- a measured `sysctl.*` value is no longer in force.

On 0.1.7 a masked hardening unit gave `not_met` ([log](../evidence/M5/0.1.7/runtime-checks.txt), E-057).

Residuals:
- The drop is **not measured**. Root can mask the unit in `/etc` for a later boot (R10). A remote verifier never sees
  that mask. It gets only the facts the agent reports, which can add a failure and never prove the lock. An honest agent
  reports the missing lock; a lying one can report "ok", or leave the facts out (n/a), and the verdict stays met. A
  `systemd.mask=` on the kernel command line is measured and fails K-6. *Later, since 0.1.9:* TGOS's
  initramfs makes the drop first, before udev and the boot splash, where nothing in the real root's `/etc` can stop it,
  and measures the deployment as pinned only where no process kept the capability ([D-129](decisions.md#d-129), E-264,
  UNIT). So K-11's pass shows the lock. K-11 is shown and not counted ([D-121](decisions.md#d-121)), and no published
  initrd passes it yet, so this residual stands until K-11 counts.
  Kernel patches that refuse the switch to `identity` under lockdown, and record the IOMMU state in IMA, are drafted
  and were tried in QEMU (E-109, [D-097](decisions.md#d-097), [draft](upstream/iommu-lockdown-and-measurement.md)); they
  are not sent, and no kernel that TGOS uses has them. Even with them, VFIO's no-IOMMU mode works under lockdown and
  needs only `CAP_SYS_RAWIO`, so the drop stays needed.
- Without `tgos.mode=protected` on the line, PM-2 is n/a by design and the lock is not set at all. The boot is then
  judged like any other distribution: Epic's 12 checks and K-6. PM-1 (informational) shows the missing marker.
- Processes started before the drop keep the capability and pass it on, and PM-2 fails while one is still running. On
  TGOS that is the boot splash (`plymouthd`) until the login screen appears. The dashboard's boot snapshot waits for it
  (DV-R07), but not long enough on the one physical PC: there the splash ended 0.2 s after the snapshot began, so the
  snapshot said `not_met`; a check after the login passes ([record](../evidence/physical/first-start-2026-12-10.md), E-064).
  That was 0.1.7, which waited only for the units that end the splash. Since 0.1.8 the check of the start waits for the end
  of the processes recorded at the drop, 15 s at most; one that stays still fails PM-2 (VIRTUAL, E-073,
  [record](../evidence/fixes/real-pc/status/README.md)). An independent tester repeated it with real processes (UNIT, E-077).
  *Later, since 0.1.9:* the initramfs makes the drop before the splash starts, so the splash does not hold the
  capability ([D-129](decisions.md#d-129), UNIT).
- A second possible holder since [D-056](decisions.md#d-056): the `smartctl` of `tgos-disk-health`, if it is still
  waiting in the kernel for a SATA disk that does not answer when the lock is set. PM-2 fails until it ends. Since
  [D-129](decisions.md#d-129) (0.1.9) the initramfs runs that `smartctl` before its own lock, and one left waiting makes
  the deployment's measurement say unpinned.
- Tools that need `CAP_SYS_RAWIO` fail in protected mode (some smartctl/hdparm passthrough, MSR reads), and a program
  file that carries it as a forced file capability does not start at all. SATA disks' health is read once at each
  start, before the drop ([D-056](decisions.md#d-056)).
- Epic's anti-cheat service ran through 8 Fortnite matches without `CAP_SYS_RAWIO` and logged no error (R11, E-122, one PC).
- The durable fix is upstream: lockdown should gate this sysfs write. Until then, the vendor's BPF LSM must watch
  it during play.

### R3 — DMA / PCIe hardware cheat on internal slots · **[PARTIAL]** · **[OUT-OF-SCOPE-FIXABLE in part]**

IOMMU translating (IO-1) closes device→RAM DMA for devices the IOMMU covers, but: internal M.2/PCIe slots are
*not* "untrusted" so are not force-translated; lazy invalidation leaves a stale-mapping window (TGOS sets
`iommu.strict=1`, IO-2); pre-boot DMA depends on firmware ([R6 §F9](../research/R6-kernel-security.md)). TGOS mitigates
with `intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma`; the
residual (internal-slot DMA card) is a hardware/firmware limit.

The AMD IOMMU driver can give an APU's integrated GPU an identity (untranslated) domain. Up to Linux 7.3 it does so only
without `amd_iommu=force_isolation`, which TGOS sets. From Linux 7.4 on it does so even with that parameter (DV-R08). IO-1
exempts exactly that group, and only if it holds nothing but the APU's GPU, bound to its GPU driver. Any other identity
group fails IO-1. This is checked against the kernel sources only: the lab has no AMD processor, and TGOS 0.1.7 ships
Linux 7.3.5 ([kernel](../evidence/M4/0.1.7/desktop/kargs-and-kernel.txt)).

### R4 — Userspace root *before* the anti-cheat loads · **[PARTIAL]**

A pre-existing tracer, an open `/proc/<pid>/mem` fd, or a stolen pidfd obtained before the vendor service starts
survives the later policy ([R6 §F4.3](../research/R6-kernel-security.md)). The vendor service starts with the
game and must audit `TracerPid`/open fds. TGOS sets `ptrace_scope=1` in protected mode, so a non-root process can
attach only to its descendants or to a process that named it with `PR_SET_PTRACER`. Scope 2 would require
`CAP_SYS_PTRACE` for every attach, but it breaks wineserver (D-006).

The verdict does not count this baseline. PM-2 checks that the sysctl values in force are the *measured* ones. Whether
the measured values meet TGOS's baseline is K-9's question, and K-9 is informational, because Epic's list has no such
requirement. Root can therefore append `sysctl.kernel.yama.ptrace_scope=0` to the protected line and the verdict stays
met; K-9 shows a warning.

### R5 — The eBPF anti-cheat itself / `fmod_ret` on `security_*` · **[PARTIAL]** · **[OUT-OF-SCOPE-FIXABLE]**

Lockdown *integrity* does not gate BPF reads of other processes' memory, nor `fmod_ret` attaching to
`security_*` functions; a root BPF program could in principle alter LSM verdicts ([R6 §F1.3](../research/R6-kernel-security.md)).
TGOS keeps `unprivileged_bpf_disabled=1` (hardening only; irrelevant to root). Policing other processes' `bpf()`
during play is the vendor's job; a TGOS baseline BPF-loading policy is **[PLANNED]**. TGOS must never block the
vendor's own eBPF — coordination is a **publisher-authorization** item.

### R6 — Relay / cuckoo attestation · **[PARTIAL]** · **[OUT-OF-SCOPE-FIXABLE]**

A quote proves the state of *a* TPM, not that it is *this* session's machine ([R4
§F10.6](../research/R4-tpm-measured-boot.md)). Binding a TPM-resident session key via `TPM2_Certify` and tight latency
windows raise the cost (TGOS does neither); a determined two-machine relay is not prevented by any quote-only design.
This is a vendor-protocol concern, flagged for the EAC integration.

### R7 — VM-based cheating · **[MITIGATED by disclosure]**

TGOS **never hides virtualization**. Remote attestation always carries VIRT-1: `WARN` with basis `tpm` whenever the EK
chains to a virtual anchor, whatever the attester reports; `WARN` when the attester discloses a hypervisor; `UNKNOWN`
when it claims none, because a physical TPM can be passed through to a VM. Locally VIRT-1 is `WARN` whenever
systemd-detect-virt reports a hypervisor. The lab never passes `kvm=off` or hides the hypervisor bit
([lab/lib.sh](../lab/lib.sh) honesty rules). In remote attestation a TPM with a virtual EK chain yields
`met_on_virtual_tpm` at best. Local status reads no EK certificate: it relies on systemd-detect-virt alone, so a VM that
hides its hypervisor could show a local `met`, which proves nothing to anybody else. Whether to accept a VM is the
vendor's decision; TGOS makes the VM *visible* so that decision is informed.

### R8 — Compromised signing key · **[OPEN by nature]**

Theft of the Universal Blue, Fedora, or verifier key is catastrophic and not OS-fixable; SBAT/dbx revocation and
key rotation are the upstream remedies (§4.6). TGOS's own update key (since 0.1.6) has a spare
that every installed system already accepts. If the main key is **lost**, the spare signs the next version, which ships a new spare.
If it is **stolen**, the thief most likely came through the GitHub account or the build PC, and the secret `TGOS_SIGNING_KEY` can be
read by any workflow that someone with push rights adds. So the order matters: first cut the thief off (revoke every token, session
and key of the account, check collaborators, branches, tags and workflow runs, and treat the PCs that held the key as compromised);
only then sign the next version with the spare, preferably outside GitHub with the sign job's skopeo command on the tested digest.
That version names the former spare as main key and a new key as spare. PCs trust the stolen key until they have that version, and
PCs on `ujust tgos-updates hold` only after their owners end the hold (`.github/workflows/image.yml`). Up to 0.1.7 a PC whose key
file in `/etc/pki/containers` was ever changed keeps its own file across updates, and with it the stolen key (second audit, U-3,
KI-101); since 0.1.9 `tgos-update-rule` puts the running version's keys back at every start (D-072, UNIT). The keys belong to the version, so a PC
that goes back to an older version trusts that version's keys again, a stolen one too, as long as it runs; the thief would also need the right to
publish under the project's address. A PC that was off during two changes of keys refuses the newest version and gets there by the number of a
version between them. These cases were tried with test keys, the base's own skopeo and bootc's code (E-355, UNIT) and by a PC in a VM (E-412, VIRTUAL); how keys are
changed is [D-177](decisions.md#d-177). The spare and its passphrase
belong offline (a USB stick in a drawer), never on the build PC or in the lab: a copy there would be stolen together with the main
key. **State on 11 December 2026:** both private keys are still on the development PC (the maintainer's folder; the lab's copy was deleted, DEVELOPMENT.md section 5a); moving
the spare offline is the maintainer's step. GitHub's protections for the repository, which has been public since 10 December 2026,
were switched on the day after ([state](../evidence/M4/0.1.7/github-protections-2026-12-11.txt)): secret scanning with push protection, private
vulnerability reporting, only GitHub's own actions and only pinned by commit, and rules against rewriting `main` and moving version tags. They do not stop
somebody who holds the maintainer's account or an admin token, and the main key is still a repository secret that a workflow added by
someone with push rights can read (DEVELOPMENT.md section 6).

### R9 — A user-enrolled MOK loads modules in protected mode · **[PARTIAL]** (detected, not prevented)

Enrolling a MOK needs physical presence at the MokManager screen. Once enrolled, the kernel trusts it for module
signatures (`.machine` keyring), so modules signed with it load even under `lockdown=integrity` (M6 N-07). TGOS detects
this two ways. SB-3 fails in local status and in remote attestation, because MokListRT is bound to PCR 14.
`tgos-mok-check` also warns at every boot. Preventing it locally would need a kernel that ignores MOKs for modules,
which would also reject the Universal Blue key that signs Bazzite's kernel and its NVIDIA kmods.

Since 0.1.8 TGOS's boot menu has an entry that starts MokManager, and the public certificate of the Universal Blue key lies
on the EFI partition for it (E-072, [record](../evidence/fixes/real-pc/menu/README.md)). It still needs a person at the PC,
MokManager asks before it adds a key, a GRUB password (if one is set) is asked for first, and SB-3 fails for every key that
does not belong. The entry's text and the guide ask the person to compare the key's name and fingerprint before it is
enrolled (E-076; seen in a VM, E-144 and E-451, VIRTUAL).

### R10 — The deployment is not pinned, and userspace and `/etc` are not measured · **[OPEN]**

Measured boot covers firmware, shim, GRUB, the kernel, the initrd and the command line. TGOS compares shim, GRUB and
MokManager with reference digests, and it judges the command line. The rest is open:
- **Kernel (BYOVK).** Any kernel signed by a well-known key passes K-1, also an old one with known holes (F2).
- **Initrd.** GRUB hashes it into PCR 9. Since 0.1.9 (E-211, [D-106](decisions.md#d-106)) K-10
  compares it, and the kernel, with the digests each release publishes (`data/reference/boot-files.json`), on TGOS
  Protected Gaming Mode boots: an exchanged initrd, a second initrd file after it, or an unlisted kernel give `not_met`
  (UNIT on VIRTUAL vectors; a test runs it through the real verifier). Since E-245 ([KI-147](known-issues.md)) K-10 also
  requires GRUB's one `initrd` command after the kernel, with file names as arguments, so that the published initrd
  measured by another command, or by an `initrd` command that then fails, does not pass (UNIT; THEORETICAL on GRUB's side).
  Since E-250 ([KI-149](known-issues.md), [D-124](decisions.md#d-124)) it also fails when PCR 8 names `gfxterm` or
  `normal_exit`, GRUB's two known ways to read a file without a measured command (its graphical menu and its rescue
  mode), and when an initrd file is not on the kernel's local device. A later search found a third (a `for` loop's
  variable hooks, [KI-150](known-issues.md)), so since E-253 ([D-125](decisions.md#d-125)) K-10 also requires a command
  line on which a kernel started without its initrd cannot reach user space: every `root=` by UUID or label, no
  `rootfstype=` that needs no device, no `initrd=` or `initrdmem=`. It no longer depends on finding every reader.
  K-10 cannot see whether GRUB could still allocate and read the files after measuring them (review RK-3). Still open: a boot that drops
  `tgos.mode=protected` is judged like any distribution (D-009), so root can rebuild the initrd, remove that one word and
  keep `met` (review RB-1). A relying party that wants an unchanged TGOS release must ask for K-10 = pass and PM-1 = pass: since
  0.1.9 (E-261, [D-128](decisions.md#d-128)) `tgos verify-result ... --require-met --require-pass PM-1 --require-pass K-10`.
  One that also wants no older release's kernel adds `--require-min-release VERSION` (E-266, [D-131](decisions.md#d-131)).
  `--require-baseline 1` (E-470, [D-215](decisions.md#d-215)) asks for PM-1 and K-10 too, with the verdict's checks passed
  and a physical TPM, in one option whose meaning does not change between releases.
- **Deployment.** `ostree=`, `roothash=`, `usrhash=` and `systemd.verity_*` select what is mounted as the system. K-6 does
  not judge them; every honest TGOS boot has an `ostree=` word, and its value changes with the deployment. K-10 does not
  read them either: any image built on a listed Bazzite base boots the same kernel and initrd as TGOS and passes K-10.
  Since E-258 (in 0.1.9; [D-115](decisions.md#d-115)) TGOS's own initrd requires fs-verity for every file
  behind `/usr` on protected boots and measures the deployment's composefs image into PCR 11, which K-11 reads (seen in
  a lab VM, E-231, VIRTUAL). It requires fs-verity only once `tgos-verity-migrate` has seen it on every file of the deployment
  ([D-214](decisions.md#d-214)), and until then the initrd measures composefs without fs-verity and K-11 does not pass. K-11 is shown and not
  counted, and K-10 still accepts the base's initrd, which measures nothing, so this part stays open until K-11 counts
  ([D-121](decisions.md#d-121)).
- **Userspace.** The image's `/usr` (Bazzite's composefs is not signature-enforced) and the mutable `/etc` are not
  measured. Since 0.1.9, protected boots measure the composefs image behind `/usr` into PCR 11 (K-11, not counted, above);
  `/etc` is still not measured.

The kernel-enforced properties cannot be undone by userspace: lockdown cannot be lowered and `kexec_load_disabled`
cannot be reset. But root can disable TGOS's own userspace hardening for later boots: the `CAP_SYS_RAWIO` drop (R2), the
MOK warning, and the runtime sysctls such as `ptrace_scope` (which root may also lower at runtime). Local status reports
a missing lock and changed sysctls (PM-2, K-9). Remote attestation sees them only as attester-reported: PM-2 can add a
failure, never prove enforcement.

Two remedies exist:
- **Reference values for the kernel and initrd** of each TGOS release, so that PCR 4 and PCR 9 identify the exact boot
  files. This also catches a locally regenerated initramfs and gives the BYOVK deny-list a home (§4.6). **[DONE in 0.1.9
  for TGOS protected boots]** (K-10, E-211, D-106; UNIT): it does not cover boots without the marker, and it pins the
  boot files, not the deployment.
- **A sealed image**: a composefs digest bound into a signed UKI's measured command line. This is upstream bootc
  work, and it needs a signer on Epic's list, so Universal Blue would have to sign it.
- **A TGOS-built initramfs that measures the deployment** ([D-115](decisions.md#d-115), E-230; built in 0.1.9, E-258,
  UNIT; a lab VM run, E-231, VIRTUAL). On protected
  boots, fs-verity is required and the composefs digest goes into PCR 11 between systemd's initrd barriers; a
  verifier check compares it with the published digests. It needs no signer and no upstream change. The read of
  0.1.8 found composefs without fs-verity, so the files behind `/usr` are not checked there. It also found that the
  initrd's emergency shell asks for no password ([note](../research/deployment-pinning.md)). The verifier's side exists
  since 0.1.9: K-11 reads the word from PCR 11 and systemd's log, shown and
  not counted, and passes only for an initrd that a lab run marked as measuring ([D-121](decisions.md#d-121), E-240, UNIT).
  No published initrd is marked yet, so it passes on no protected boot.

### R11 — The vendor's anti-cheat service on TGOS · **[PARTIAL]** (installs, starts and ran through 8 matches on one PC; what it checks is not published)

EAC Linux v2 installs a root system service on first launch (from the launcher, or with `easyanticheat_eos_setup`
for Flatpak launchers). Tested install-only on TGOS 0.1.0 in Protected Gaming Mode (VIRTUAL, E-031,
[evidence](../evidence/M7/eac/README.md); not repeated on later versions): Epic's installer detects the read-only `/usr` and installs a
**systemd-sysext**, which merges fine on TGOS. The socket-activated service starts as root in SELinux
`unconfined_service_t` without `CAP_SYS_RAWIO` (TGOS's drop applies) with no error or denial, and Epic's uninstaller
removes its units and the system extension (the rest of the disk was not searched). On the development PC (TGOS 0.1.7, Protected Gaming Mode, PHYSICAL, E-122,
[record](../evidence/physical/fortnite-2026-12-13-and-14.md)) the game's own setup installed it the same way, and it ran through 8
Fortnite matches on 2026-12-13 and 14, without `CAP_SYS_RAWIO`, with no error in its log, no violation reported by the
game and no kick. Not known: what it checked, whether it loaded Epic's eBPF programs, and Epic's server verdict beyond
letting the PC play. On the first physical PC
Epic's launcher found nothing missing in its own check (in lab VMs the same check names what is missing, but it does not look at the
enrolled keys: [record](../evidence/M7/eac/launcher-check/README.md), E-068), and two other anti-cheats, EAC through Proton and BattlEye, ran there without a violation or a kick
([record](../evidence/physical/games-2026-12-11.md), E-065); neither uses this service. Two
consequences for TGOS's own model: the service is a root, unconfined, vendor-controlled component (TGOS never
patches, wraps or redistributes it), and a sysext is a second way to overlay `/usr` at runtime (R10).

### R12 — Handheld IOMMU exemption · **[by design: fails closed]**

Epic exempts handhelds from the IOMMU rule. The chassis type is attester-reported, not TPM-bound, so the TGOS
verifier never grants the exemption in remote mode (M6 N-09j); only an explicit verifier-side policy could.
Handhelds are not a protected-by-default target yet (D-006).

### R13 — False failures on real firmware · **[OPEN]** (needs physical validation)

The strict grammar is designed to fail closed, and it will on some genuine machines. The check's detail names the
reason, and its remediation says what to do.

The firmware's measurement log (MB-1):
- **A log that does not lead to the TPM's values.** MB-1 wants the replay of PCR 0 to 9 and 14 to equal the TPM. Other
  projects know firmware whose log is incomplete in PCR 5 or PCR 0. On such a PC MB-1 fails at every start, and the
  advice says that a firmware that leaves events out is the most likely cause. Since [D-107](decisions.md#d-107) (E-213,
  since 0.1.9, UNIT) MB-1 stays strict, but when every PCR the policy reads (2, 4, 7, 8, 9, 14) replays and IMA's
  `boot_aggregate` equals the TPM's own PCR 0 to 9, the other checks keep their results; MB-2 and K-1 stay unverified,
  because a gap can hide an error event they would fail on (review RG-1). Before, nearly every check became unknown
  ([review, HW-1](../evidence/fixes/hands-on/honest-machines.md)). The one public log of the PCR 5 case is SHA-1 only,
  which TGOS refuses anyway, and nobody knows whether Epic's service accepts a log that does not replay
  ([evidence](../evidence/fixes/firmware-log-gap/README.md)).
  On the one physical PC whose log could be read, all of it matches ([evidence](../evidence/physical/windows-precheck.md)), and under TGOS MB-1 passes there ([record](../evidence/physical/first-start-2026-12-10.md), E-064).

Firmware and boot path (MB-2 and K-1):
- **Applications before shim.** Firmware applications (one-time boot menu, setup UI, a boot option that ran and returned)
  measured in PCR 4 before shim fail both checks. The result calls them "firmware applications or boot attempts before
  shim", not tampering, and advises to boot TGOS directly (FF3-6). The firmware's standard boot-manager messages before
  the first application are harmless.
- **Firmware actions after shim.** "Returning from EFI Application from Boot Option" or a second "Calling ..." after shim
  fails.
- **PCR 7 event types outside the allowlist** are anomalies. SPDM device events (TCG PFP 1.06) for the device database
  `devdb` are accepted: they verified a device, not the boot chain, so they are never boot authorities and SB-2 shows
  them as a WARN (FF3-8).
- **MokManager.** A boot on which shim ran MokManager passes if that MokManager is listed with the shim build
  (`data/reference/shim-allowlist.json`; genuine vector `tests/vectors/fc45-mokmanager`). Any other fails that one boot;
  rebooting once helps (FF3-4).
- **MokPolicy.** shim's optional `MokPolicy` measurement is accepted in its normal place (genuine vector
  `tests/vectors/fc45-mokpolicy`). It still fails with an unknown value, and after `mokutil --untrust-mok` (M1).
- **An unlisted GRUB build** fails until `data/reference/grub-allowlist.json` lists it (FF3-1). bootupd never downgrades the
  GRUB on the ESP, so after a rollback the ESP can hold a newer GRUB than the booted deployment lists. Local status
  therefore also accepts builds listed by any installed TGOS deployment or by `/etc/tgos/grub-allowlist.d/*.json`. It
  still fails after a rollback into a TGOS older than 0.1.2, and, without such a file, once the newer deployment is gone.
  A remote verifier fails such a boot until its operator adds the build. Verifiers must therefore list a build before a
  TGOS release ships it and never remove one. `lab/image-build.sh` refuses to build an image whose GRUB or shim is not
  listed.
- **Lost boot entries.** If the firmware lost its boot entries, shim's fallback program recreates them and normally resets
  the machine. If the user chooses to continue instead, that one boot measures shim twice and fails (read from the
  shim 16.1 source, not tested).
- **Another way into the kernel.** A GRUB build that enters the kernel through LoadImage/StartImage (an EFI-stub
  LoadOptions tag in PCR 9, or a second PCR 4 kernel measurement) fails until LoadOptions binding exists.

Kernel parameters (K-6, on purpose):
- **On every distribution:** honest settings that weaken the system fail, for example `mitigations=off` and the switches for
  single mitigations, `nokaslr`, `init_on_alloc=0`, `clearcpuid=`, `ibt=off` (old NVIDIA and VirtualBox advice),
  `memmap=`/`mem=` workarounds for bad RAM, `efi=noruntime`, `intremap=off`, and an `initcall_blacklist=` name that TGOS does
  not know to be harmless. `init=` fails even if it names systemd.
- **On the protected entry:** any word that steers systemd or dracut fails, for example `systemd.unit=multi-user.target`
  for a text-mode boot.

Runtime enforcement (PM-2, protected boots):
- It fails while the boot splash still holds `CAP_SYS_RAWIO` (up to 0.1.8; since 0.1.9 see R2), and after any change of a
  measured sysctl, even to a stricter value. It also
  fails if the measured line names a sysctl that does not exist or cannot be read. On the one physical PC the check during the
  start of 0.1.7 came 0.2 s before the splash ended, and failed (R2, E-064); since 0.1.8 it waits (R2, VIRTUAL, E-073; PHYSICAL, one start, E-280).

New in 0.1.9:
- **K-10** (protected boots). An initramfs built on the PC gives `not_met` ([KI-135](known-issues.md)). A disk that opens
  with the TPM needs none (D-269).
- **A protected start that cannot check or measure its system files** does not go on once they have fs-verity: the
  initramfs restarts the PC, or stops in its emergency shell if the system cannot be mounted
  ([D-115](decisions.md#d-115)). Without a TPM 2.0 in the firmware nothing is measured and the start goes on. After four starts that stop before greenboot's check, GRUB starts the previous version
  ([D-135](decisions.md#d-135), UNIT). What can still loop: [KI-151](known-issues.md).

These are availability risks, not bypasses. How often real firmware triggers them is unknown: only one physical PC has run TGOS, and in the starts
recorded there its firmware triggered none ([record](../evidence/physical/first-start-2026-12-10.md), E-064; [record](../evidence/physical/start-2026-12-14.txt), 2026-12-14; what is open: [physical-validation.md](physical-validation.md)).

### R14 — Kernel build options and unreviewed words that measurements cannot show · **[PARTIAL]**

Some protections depend on how the kernel was built, not on what was measured:
- `CONFIG_BOOT_CONFIG_FORCE` / `_EMBED` and `CONFIG_CMDLINE_BOOL` / `_OVERRIDE` decide whether parameters can bypass
  the measured command line;
- `SECURITY_LOCKDOWN_LSM_EARLY` decides whether `lockdown=` is honoured when `lsm=` omits it;
- `CONFIG_BPF_LSM`: the kernel silently skips LSM names that are not built in, so a measured `lsm=...,bpf` proves the
  request only; whether the BPF LSM is active is the attester's report (K-5, basis `measured+attester-reported`), or, for the
  version after 0.1.10, the list of running modules that the published initrd measured (basis `measured`, [D-219](decisions.md#d-219));
- `CONFIG_IOMMU_DEFAULT_PASSTHROUGH` is the default domain whenever `iommu.passthrough` is absent or not understood by
  that kernel's kstrtobool(), which is why IO-1 requires an explicit, version-independent `iommu.passthrough=0|n|no|off`;
- `CONFIG_RANDOMIZE_BASE` decides whether KASLR exists at all; K-6 and K-8 only check that nothing on the line disables it.

They were checked for TGOS's OGC 7.3.5 kernel by reading its configuration, not by attestation. Kernel reference
values (R10) would make them provable per release. Since E-254 the image build and `tools/bootfiles.py add` read each
kernel's configuration and refuse a built-in initramfs, a built-in command line (`CMDLINE_BOOL`, `CMDLINE`,
`CMDLINE_OVERRIDE`) and an embedded boot configuration, which K-10's D-125 rule needs. The configuration file is the
kernel package's record; since E-371 ([D-132](decisions.md#d-132)) it is taken only when it is byte for byte the
configuration the kernel carries inside (`CONFIG_IKCONFIG=y`). Since E-255 ([D-126](decisions.md#d-126)) the same gate also needs
the options that a check's PASS takes for granted: `MODULE_SIG` (K-2), `SECURITY_LOCKDOWN_LSM` and `_EARLY` (K-3),
`SYSCTL` (K-4), `BPF_LSM` (K-5), `INTEL_IOMMU` and `AMD_IOMMU` (IO-1), `RANDOMIZE_BASE` (K-8). `IOMMU_DEFAULT_PASSTHROUGH`
needs no gate, because IO-1 asks for an explicit `iommu.passthrough=0`.

**K-6 is a reject list.** A word TGOS has not reviewed passes. For the TGOS 7.3.5 kernel and image, three checks look for
gaps, and unit tests keep their results in step with the code (tests/test_round4c.py, tests/test_param_effects.py):
1. the words the kernel reads outside its parameter tables, taken from its machine code;
2. the keys that systemd, dracut and the other programs of the image and its initramfs read, taken from the programs
   (of the 0.1.1 image; the programs of 0.1.3 read the same 262 keys,
   [check](../evidence/M4/0.1.3/userspace-keys-check.txt));
3. a sweep that booted the kernel once with every name in its parameter tables, in several value forms: 4,471 words on
   emulated VT-d and again on emulated AMD-Vi (E-044). 101 words changed a protection. 73 are rejected, and 28 are harmless
   for a [stated reason](../tests/fixtures/kernel/param-effects-7.3.5-ogc3.1.fc45.x86_64.tsv) (kernel 7.3.5 of 0.1.7; 0.1.8's kernel 7.3.6 has its own sweep, E-071, VIRTUAL). 44 more words keep the
   kernel from starting. The sweep found `nolapic`, which the source reviews had missed. It booted each word on a
   protected line typed by hand, not on TGOS's real one, so it was run again on the real line, with 38 more words: 4,509
   for each IOMMU type (E-058, [record](../evidence/fixes/sweep-real-line/README.md)). The second run found no new gap
   in the verdict: every word that loses a protection of Epic's list and still gets `met` has the same decision on record
   as in E-044. The new `met` rows touch only TGOS's own hardening, which the verdict does not count (R4): an `lsm=` list
   without Yama, SELinux, Landlock or IPE, lower values of `ptrace_scope`, `kptr_restrict`, `dmesg_restrict` and
   `perf_event_paranoid`, and `ipe.enforce=0` ([comparison](../evidence/fixes/sweep-real-line/compare.txt)). The unit
   tests still use E-044's results.

Limits: both sweeps tried one word per boot, so they show no combinations and not every value. Their VM had no EFI and no
TPM, the hardware was virtual, and the emulated AMD-Vi does not show interrupt remapping. A protection that the lab's
CPU and emulated devices do not have cannot be seen to disappear. Another kernel, which K-1 would also accept (R10), may
know other words. On the protected entry K-10 accepts only the kernels of the published list, and since 0.1.9 the unit
tests refuse a tested release whose list names a kernel without the three tables made from it (D-127, E-256).

---

## 6. What TGOS can and cannot guarantee versus Windows

From [research/R3](../research/R3-windows-platform-security-and-maa.md):

**Can match, provably through measured boot:** Secure Boot + well-known signers; TPM 2.0 presence/genuineness
(EK cert); measured boot; signed kernel + modules; lockdown integrity; kexec disabled. For IOMMU translation and the BPF
LSM, measured boot proves the request on the kernel command line, not the state of the hardware or the kernel build
(R14). Together these are EAC v2's eight requirements, and a protected TGOS 0.1.7 boot meets them on a virtual TPM
([suite report](../evidence/M6/tgos-dev-0.1.7/security-report.md), tests P-01 and P-02; DEVELOPMENT.md E-057) and, in one start, on a physical PC with an Intel PTT
([record](../evidence/physical/first-start-2026-12-10.md), E-064).

**Cannot match (structural):**
- **Hypervisor-enforced kernel integrity (VBS/HVCI).** No bare-metal upstream equivalent; Heki/LVBS/VBS-on-KVM
  are unmerged and guest-only ([R3 §5.2](../research/R3-windows-platform-security-and-maa.md), [D-285](decisions.md#d-285)). A kernel exploit
  can disable lockdown/module-sig/BPF-LSM — on Windows, HVCI's VTL1 would still stand. **TGOS must not fake
  `vbsEnabled`/`hvciEnabled`.**
- **DRTM / Secure Launch** (no upstream), and a **routine vulnerable-kernel revocation service** (SBAT cannot
  revoke a kernel lacking SBAT metadata).

**Equal weakness on both OSes (hardware/physical):** dTPM interposition/reset, fTPM extraction, firmware that
lies about DMA protection, relay attacks. These bound *every* consumer-PC attestation, Windows included.

**Publisher-authorization, not an OS property:** recognising TGOS/Bazzite keys, accepting Linux-native TCG+IMA
evidence instead of Windows SIPA events, and accepting the absence of HVCI. TGOS can make the machine verifiable
and apply for listing; it cannot grant itself acceptance.

---

## 7. Summary of open items blocking a stronger claim

| Item | Owner | Blocks |
|---|---|---|
| Physical validation (`met` is shown in one start of one PC with an Intel PTT, [record](../evidence/physical/first-start-2026-12-10.md), E-064; not shown: every test that needs a restart, AMD fTPM, a discrete TPM, an NVIDIA card) and real-firmware false fails (R13) | needs restarts of that PC, and other physical PCs ([physical-validation.md](physical-validation.md)) | a physical-platform-trust claim beyond that one PC and start |
| Anti-cheat service on TGOS (R11) | TGOS, on hardware with an Epic account; vendor coordination | more than one PC; what the service checks (Fortnite is `fully_verified` on one PC, E-122) |
| Kernel/initrd reference values per release (R10, R14, BYOVK) | TGOS verifier + image release process (done in 0.1.9 for TGOS protected boots: K-10, D-106) | closing the old-signed-kernel and changed-initrd gaps; provable kernel config; K-6's word list tied to the kernel it was checked on |
| Measured userspace: sealed composefs image + signed UKI (R10; since 0.1.9 TGOS's initramfs measures the deployment, K-11, not counted yet, [D-115](decisions.md#d-115)) | upstream bootc; a well-known signer (Universal Blue) | attestable userspace hardening |
| Runtime IOMMU-group lock that is not bypassable by later boots (R2) | upstream kernel (lockdown gate) or vendor BPF LSM | runtime IOMMU guarantee |
| Handheld exemption with a trustworthy device class (R12) | vendor (Epic) policy | protected mode on handhelds |
| Limits for CPU per client, and a proxy in front (§4.5; stored evidence is bounded since D-108) | TGOS verifier; its operator | running the development verifier on a public network |
| Updates from GitHub end to end (§4.6): shown only in lab VMs (a real update from GitHub's registry, 0.1.5 to 0.1.6, E-056; an installed 0.1.6 that found 0.1.7 by itself with its daily update service, started at once instead of by its timer, E-059; the NVIDIA image of 0.1.7 loaded from GitHub with `ujust tgos-updates nvidia`, without an NVIDIA card, E-059); not shown: a version taken back on GitHub, an NVIDIA GPU, a change of version on a physical PC (there the updater app and the daily update, started by its timer, have only found the version that already runs, E-064, E-069); the spare key offline (R8) | TGOS (a taken-back version on GitHub; a change of version on a physical PC); the maintainer (moving the spare key) | the claim that an installed TGOS gets signed updates from GitHub on a real PC and with either image (state: DEVELOPMENT.md section 5a) |
