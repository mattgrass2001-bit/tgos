# TGOS Architecture

**How to read this.** This document explains how TGOS works; it does not track progress. Where everything stands, what
is proven at which level, and what 0.1.8 contains are in [status.md](status.md). The
tags defined below map to the levels of [status.md](status.md#verification-levels): **[VERIFIED, physical]** is PHYSICAL;
**[VERIFIED, virtual]** is VIRTUAL (lab VM: QEMU/KVM, OVMF with Secure Boot, swtpm, emulated VT-d); a plain
**[VERIFIED]** rests on what is named next to it (unit tests, recorded test vectors or lab runs), so it is UNIT or VIRTUAL;
**[IMPLEMENTED]** was not shown end to end when the text was written, and the evidence next to it says how far it got;
**[PLANNED]** is not built.

Trusted Gaming OS (TGOS) is a Linux gaming distribution that aims to meet the **published platform-integrity
requirements** of modern anti-cheat — above all Epic's Easy Anti-Cheat (EAC) Linux v2, announced 2026-10-14
([research/R1](../research/R1-eac-linux-v2.md)) — *legitimately*: by configuring and measuring real Linux
security mechanisms, never by circumventing, patching, deceiving or disabling any anti-cheat, never by
impersonating Windows, and never by fabricating attestation.

This document describes TGOS as built in the code and lab. Much of its lab evidence is from 0.1.7; what 0.1.8, 0.1.9 and 0.1.10 (the current
release, [status.md](status.md#versions)) added is marked where it applies. It
distinguishes throughout:

- **[VERIFIED]** implemented and demonstrated with saved evidence (path cited);
- **[IMPLEMENTED]** in the code/tests but not yet demonstrated end-to-end on the target image;
- **[PLANNED]** designed, not yet built.

It is a design document, not a marketing document. Where a claim rests on virtual hardware, it says so; **[VERIFIED, physical]**
marks what the only physical PC so far has shown (DEVELOPMENT.md E-062 to E-065, E-067 and E-069). 0.1.6 added
updates from GitHub (§7). 0.1.7 is 0.1.6 plus the fixes from the reviews of the update path and from the hands-on sessions,
and `ujust tgos-updates dev` for the developer builds, on the same Bazzite base (DEVELOPMENT.md E-057). Its images are
signed on GitHub and public, and `stable` was 0.1.7 from 2026-12-10 until 0.1.8 came on 2026-12-15. In a lab VM, a 0.1.6 installed from its lab
ISO found 0.1.7 by itself with its daily update service, which the test started at once instead of at 04:00; it loaded
0.1.7 and ran it after the restart (§7, E-059). The boot chain, the verifier, the policy checks and the dashboard are
unchanged (DEVELOPMENT.md E-057).

---

## 1. Goals and non-goals

### 1.1 What TGOS tries to remove

Publishers give three *distinct* kinds of reason for not supporting Linux. TGOS separates them deliberately,
because only the first two are ours to fix (see [research/R1 §"Requirements discovered"](../research/R1-eac-linux-v2.md)
and [the requirements matrix](requirements-matrix.md)):

| Category | Meaning | Can TGOS close it? |
|---|---|---|
| **Technical incompatibility (TI)** | A Windows-only code path (e.g. a kernel-mode anti-cheat driver, the Windows NCrypt/TBS attestation APIs). | Partially: provide the Linux-native equivalent (eBPF LSM + systemd service; TPM quote + EK/AK). The *vendor* must port or accept it. |
| **Platform security deficiency (PSD)** | A security property Windows has on-by-default that a stock Linux desktop does not *measure* or *enforce* (explicit lockdown, kexec disabled, IOMMU translating, measured command line). | **Yes** — this is TGOS's core work: configure it, and make it provable through measured boot. |
| **Publisher authorization (PA)** | A decision only the publisher/anti-cheat vendor can make: recognizing a distro signing key, accepting Linux-native evidence instead of Windows SIPA events, accepting the absence of an HVCI equivalent. | **No.** TGOS can only make the machine easy to verify and apply for listing. |

TGOS targets PSD in full, provides the Linux-native building blocks for TI, and is explicit that PA is out of
its hands. A machine whose verdict is `met` (§9) is *configured and measured* to meet Epic's published
requirements; it is **not** "EAC-approved" — Epic's service makes its own decision
([research/R9 §G](../research/R9-attestation-prior-art.md)).

### 1.2 Hard constraints

- Never circumvent, patch out, deceive or disable anti-cheat; never fabricate attestation; never hide
  virtualization from software.
- Virtual-hardware results (OVMF firmware, swtpm vTPM) are labeled **VIRTUAL**. A vTPM proves the software
  path works; it does **not** establish physical platform trust ([research/R4 §F10](../research/R4-tpm-measured-boot.md)).
- No new signing keys in the protected boot path: reuse upstream, already-listed distribution signing
  infrastructure (decision **D-002**). TGOS's own keys for update images (since 0.1.6, §7) are not in that path.

---

## 2. Base distribution (decision D-002)

TGOS is a **bootc-derived image built `FROM ghcr.io/ublue-os/bazzite`**, pinned by digest
`sha256:f4657136…` (Bazzite 45.20261221, for 0.1.10; `dev` is on `sha256:1356d2a4…`, testing-45.20261229, since 2026-12-30, [D-619](decisions.md#d-619); 0.1.8 and 0.1.9 use `sha256:c2644983…`, 45.20261207, and 0.1.7 `sha256:b0c3d992…`, 45.20261125), keeping the Universal-Blue-signed kernel and out-of-tree modules
and the Fedora shim/GRUB **byte-for-byte**. Rationale and alternatives are in
[research/R8](../research/R8-distro-evaluation.md); the short version:

- Bazzite's kernel (`7.3.9-ogc1.1.fc45`, on `dev` `7.3.9-ogc2.1.fc45`; 0.1.8 and 0.1.9 have `7.3.6-ogc4.1.fc45`, 0.1.7 `7.3.5-ogc3.1.fc45`) and every out-of-tree module (NVIDIA, xone, openrazer, v4l2loopback,
  nct6687d, …) are signed by the **Universal Blue** key (`/etc/pki/akmods/certs/akmods-ublue.der`, SPKI
  `d4a2d02f…`), which is on Epic's well-known list. This solves the NVIDIA-module problem that defeats stock
  Fedora, where RPM Fusion akmods are signed by a *local* MOK that is not well-known
  ([research/R1 §2.2](../research/R1-eac-linux-v2.md), [research/R8 §1.4](../research/R8-distro-evaluation.md)).
- The boot chain is Fedora's shim (Microsoft → Fedora CA) + GRUB 2.12, both already on Epic's list.
- Since 0.1.8 the build takes a base only with Universal Blue's signature (`lab/ublue-os.pub`, its hash in `lab/bases.sh`),
  in the lab and in every job on GitHub (`.github/scripts/base-rule.sh`). Shown in the lab **[VERIFIED, virtual]** (E-074,
  [record](../evidence/fixes/real-pc/base/README.md)); not yet run on GitHub.
- bootc 1.17 / ostree 2026.4 give an image-based, read-only, atomically-updated, rollback-capable system.

### 2.1 Gap that TGOS closes

Bazzite's OGC kernel has **no lockdown-on-Secure-Boot** patch: `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT` is absent,
`MODULE_SIG_FORCE` is unset, `INTEL_IOMMU_DEFAULT_ON` is unset, and `lockdown` was removed from `CONFIG_LSM`
([research/R6 §F1.4, §F10](../research/R6-kernel-security.md); DEVELOPMENT.md E-013). So stock Bazzite with Secure Boot
on runs lockdown `none`, allows kexec and starts no Intel IOMMU translation. It does refuse unsigned modules while
Secure Boot is on (through IMA's architecture policy). The lab tested this on stock Bazzite itself, in a VM: `sig_enforce`
is `Y` and the module is rejected ([log](../evidence/M5/0.1.6/leave.txt), E-054). But the measured command line does not
show that. The protected parameters TGOS ships are therefore **mandatory, not cosmetic**: they are what raises Bazzite
from "signed boot" to "meets EAC v2". Because `SECURITY_LOCKDOWN_LSM_EARLY=y` is kept, an explicit
`lockdown=integrity` token takes effect.

---

## 3. Boot chain and what each PCR records

TGOS boots **shim → GRUB → kernel** (not a UKI), so the competitive configuration is carried on the GRUB-measured
kernel command line in **PCR 8**. Signers, in order, and where each step is measured
([research/R4 §F5](../research/R4-tpm-measured-boot.md), [research/R5](../research/R5-secure-boot-chain.md)):

```mermaid
flowchart LR
  FW["UEFI firmware<br/>(OEM / OVMF in lab)"] -->|"verifies vs db (Microsoft UEFI CA 2011/2023)"| SHIM["shimx64.efi<br/>(Fedora, MS-signed)"]
  SHIM -->|"verifies vs Fedora SB CA"| GRUB["grubx64.efi<br/>(Fedora)"]
  GRUB -->|"verifies via shim protocol vs Universal Blue MOK"| KERNEL["vmlinuz<br/>(ublue kernel)"]
  KERNEL -->|"module sigs vs .machine / .builtin keyrings"| MODS["ublue/Fedora modules<br/>(incl. NVIDIA)"]
```

| PCR | Extended by | Contents relevant to TGOS |
|---|---|---|
| 0–3 | Firmware | Firmware code/config, option ROMs. Replay-only (per-OEM). |
| **4** | Firmware; shim | Authenticode PE digest of each image started, in order: shim, GRUB, kernel. TGOS accepts exactly this path (below). |
| 5 | Firmware | GPT; ExitBootServices actions. |
| **7** | Firmware; shim | Secure Boot policy (`SecureBoot`, `PK`, `KEK`, `db`, `dbx`) **then** one `EV_EFI_VARIABLE_AUTHORITY` per certificate that verified an image: `db` → *Microsoft UEFI CA* (verified shim); `MokListRT` → *Fedora SB CA* or, on TGOS/Bazzite, the *Universal Blue* key (verified GRUB/kernel); plus `SbatLevel`. |
| **8** | GRUB | Every GRUB command (`grub_cmd:`) and the **kernel command line** (`kernel_cmdline:`). This is where the Protected-Gaming-Mode parameters are measured. |
| 9 | GRUB | Files GRUB read (grub.cfg, kernel, initrd). Up to 0.1.8 the kernel and initrd digests are not compared with a reference; since 0.1.9, K-10 compares them on TGOS protected boots (§9). |
| **10** | IMA (kernel) | The IMA list. Its first entry, `boot_aggregate`, is the hash of PCR 0-9 at kernel start. The quote covers PCR 10, the verifier replays the list, and `boot_aggregate` must match the replayed PCR 0-9: this seals them against later extension (decision **D-007**). |
| **11** | systemd; TGOS's initramfs | Since 0.1.9: on protected boots, systemd's boot phases and, between `enter-initrd` and `leave-initrd`, TGOS's word for the mounted deployment (K-11; [D-115](decisions.md#d-115)). On any boot, another word before an emergency shell of the initramfs. |
| **14** | shim | `MokList` and `MokListX` digests, then `MokListTrusted` and `MokPolicy` if they have data. The raw lists are supplied out-of-band and bound to these digests. |

**The accepted boot path.** K-1 accepts one path, judged on the order in PCR 4: a Microsoft-signed shim, then GRUB, then
exactly one kernel. MB-2 requires the same path whenever the log shows that GRUB loaded the kernel. Shim and GRUB must
be builds listed by Authenticode digest in [data/reference](../data/reference/README.md). When a key enrollment was
pending, the MokManager listed with that shim may run in between. Consequences to know: a GRUB build that is not listed
fails until it is added, and a boot that went through shim's fallback program (after the firmware lost its boot entries)
can fail once (read from the shim source, not tested: R13 in [threat-model.md](threat-model.md)). Whatever the path, K-1
also fails when any PCR 2 or PCR 4 measurement has the digest of a program on Microsoft's dbx list, whatever the PC's own
dbx holds ([D-078](decisions.md#d-078), UNIT).

Lab confirmation of this exact structure on the stock-Fedora vector (shim→GRUB→kernel, SecureBoot=1, one
`kernel_cmdline:` in PCR 8, `db`+`MokListRT` authorities in PCR 7, three MOK events in PCR 14):
[tests/vectors/fc45-generic](../tests/vectors/fc45-generic/) and
[evidence/E-005/fc45-generic-probe.txt](../evidence/E-005/fc45-generic-probe.txt) **[VERIFIED, virtual]**.

> **Bazzite-specific authorities.** On TGOS/Bazzite the kernel is verified by the **Universal Blue MOK**, so the
> PCR 7 authority for the kernel is `MokListRT` = Universal Blue, and PCR 14 `MokList` includes that key
> (DEVELOPMENT.md D-002, E-013). **[VERIFIED, virtual]** on the actual TGOS image (E-028): SB-2 names
> `db: Microsoft Corporation UEFI CA 2011`, `MokListRT: Fedora Secure Boot CA (20200709)` (shim → GRUB) and
> `MokListRT: Universal Blue` (kernel); SB-3 binds the two-entry MokListRT to PCR 14. Genuine vectors:
> `tests/vectors/tgos-dev-{protected,general}` (0.1.1, kernel 7.3.5) and `tests/vectors/tgos-0.1.8-{protected,general}`
> (0.1.8, kernel 7.3.6; E-214).

---

## 4. Two boot modes (decision D-003)

**Protected Gaming Mode is the default boot. General (developer) mode is an extra entry.** This follows Epic's
own framing: "the more distributions that meet these requirements by default, the fewer players will need to
change their setup" ([research/R1 §1.1](../research/R1-eac-linux-v2.md)).

| | Protected Gaming Mode (default) | General (developer) mode |
|---|---|---|
| Kernel parameters | ships the full [`data/protected-kargs.conf`](../data/protected-kargs.conf) set via `/usr/lib/bootc/kargs.d/` (bootc keeps them across updates) | same ostree deployment **minus** the protected parameters |
| Marker | `tgos.mode=protected` | `tgos.mode=general` |
| lockdown / kexec / IOMMU / module sig | integrity / disabled / translating+strict / enforced by parameter | distro defaults (lockdown `none`, kexec enabled, …); with Secure Boot on the kernel still refuses unsigned modules |
| For | playing titles that require EAC v2 | kexec, kernel debugging, undervolting and other direct hardware access |

Own or DKMS modules are no reason to switch: with Secure Boot on they need an enrolled Machine Owner Key (MOK) in both
modes, and while that key is enrolled SB-3 fails in both.

The two entries differ **only in the measured kernel command line (PCR 8)** and the `tgos.mode` marker — same
signed kernel, **no new signing key**. A verifier can therefore tell them apart from the TPM-quoted event log
without any change to the signed boot chain. This was demonstrated on Fedora 45 in the lab (DEVELOPMENT.md
E-014): the protected entry passed every EAC v2 check (remote `MET_ON_VIRTUAL_TPM`); the stock
entry failed exactly K-3 (lockdown), K-4 (kexec) and IO-1 (IOMMU) —
[evidence/E-005/e2e-protected-mode.txt](../evidence/E-005/e2e-protected-mode.txt) and
[e2e-stock-fedora.txt](../evidence/E-005/e2e-stock-fedora.txt) **[VERIFIED, virtual]**. The TGOS image shows the same
locally (E-028). Remotely its General entry also fails K-2 and leaves K-5 unknown, because without measured parameters
only the attester reports module-signature enforcement and the active LSMs (0.1.7:
[security suite, N-05](../evidence/M6/tgos-dev-0.1.7/security-report.md)).

On protected boots two services add what a kernel parameter cannot: `tgos-protected-hardening` locks the IOMMU group
types, and `tgos-protected-sysctl` re-applies the measured sysctls after the distribution's own settings. Check **PM-2**
reports whether both are in force (§9).

Since 0.1.9 TGOS also builds its own initramfs. On a protected boot it makes the IOMMU lock first
([D-129](decisions.md#d-129)), requires fs-verity for the deployment's files once they have it, and measures the mounted
deployment into PCR 11 ([D-115](decisions.md#d-115)). Its units are listed in
[image/README.md](../image/README.md#what-is-changed-versus-bazzite).

### 4.1 How mode switching preserves measured-boot integrity

Switching modes is **reboot-only**. There is no in-place transition into a protected measurement, by design:

- **kexec is disabled in protected mode** (`sysctl.kernel.kexec_load_disabled=1`), so a protected boot cannot
  hand off to another kernel without a fresh, measured boot.
- **kexec in general mode cannot forge a protected measurement.** kexec does not reset the TPM PCRs: after a
  `kexec` the PCRs still describe the *original* boot, and so does the firmware event log, which a kernel since 7.3.8 no longer reads then
  ([research/R1 §2.8](../research/R1-eac-linux-v2.md), [research/R4 §F6](../research/R4-tpm-measured-boot.md)).
  So a user who kexecs from General into a "protected-looking" kernel still presents **General-mode PCR 8**,
  and the measured command line still lacks the protected tokens → the attestation correctly fails. This is one
  of the structural reasons Epic requires kexec disabled.
- **Runtime must equal measured.** In remote attestation, check **MB-3**
  ([verifier/service.py](../src/tgos/verifier/service.py), `runtime_cmdline_check()`) compares the running
  `/proc/cmdline` with the measured `kernel_cmdline`. A difference (kexec or tampering after boot) fails the check. A
  match is reported as *unknown*, because the attester supplies `/proc/cmdline`: MB-3 can reveal a mismatch, never prove
  a match. It does not count in the verdict. After a kexec from General mode the verdict fails anyway, on the measured
  General command line. A kernel since 7.3.8 that was started by kexec ignores the event log of the PC's start (VIRTUAL,
  E-502): the agent on it has nothing to send, and the local status fails without a measured line (MB-1, K-2, K-3, K-4).
  A log saved before the kexec does not help, because PCR 8 still holds the General command line (N-09g).

> A distinct path is a root attacker *appending* a forged `kernel_cmdline:` event to PCR 8 after a General-mode
> boot. It is closed in four layers:
> - the first occurrence wins, and duplicates are anomalies (E-018, shown live);
> - a label-independent PCR 8 grammar;
> - the IMA `boot_aggregate` seal over PCR 0-9 (D-007), which also covers boots whose PCR 8 is empty;
> - the accepted boot path in PCR 4 order (§3), which holds even if IMA was kept from sealing (E-034).
>
> See [threat-model.md §5, R1](threat-model.md#5-residual-risks-stated-plainly).

### 4.2 Mode CLI and boot-entry generation — **[VERIFIED, virtual]** (E-028, E-051, E-052)

- **The default entry is the protected one.** It is the normal ostree/BLS entry of the default deployment, so it needs no
  entry of its own. `tgos mode general [--reboot]` selects General mode for the next boot only, through GRUB's
  `next_entry` (as `grub2-reboot` does). `tgos mode protected [--reboot]` clears such a selection. The boot after a
  General boot is protected again, except while the firmware names a TPM 2.0 that Linux has no device for: TGOS then chooses General mode again after each
  passed check, and a protected start that cannot be measured chooses it from the initramfs ([D-460](decisions.md#d-460), for version 0.9).
- Switching needs root. The dashboard uses `pkexec /usr/libexec/tgos/tgos-mode`. `tgos mode status [--json]` shows the
  current mode and the next boot; run it with sudo where `/boot/grub2` is readable by root only.
- **General entries** are written by [bootentries.py](../src/tgos/bootentries.py) into a marked block of
  `/boot/grub2/custom.cfg`, which Bazzite's static GRUB configuration sources after the default entries
  (`configs.d/41_custom.cfg`). Each one is the deployment's own entry without the protected parameters, plus
  `tgos.mode=general`. Everything else in the file is left as it is.
- **Only TGOS deployments get one.** `tgos-general-<n>` belongs to deployment *n*, and `tgos-general-0` to the default
  deployment. GRUB shows an entry only while its kernel file exists. If the default deployment is not TGOS, for example
  after `bootc switch` to stock Bazzite, TGOS removes the block and `tgos mode general` refuses.
- `tgos-bootentries.service` refreshes the block at every boot, and `tgos-bootentries-finalize.service` does so at shutdown,
  after a staged update has been written. From 0.9 on `tgos-count-after-check.service` looks once more after a passed check, because greenboot can turn the versions round in between, and `ujust tgos-updates back` writes them anew itself. `tgos bootentries status | regenerate | remove` does it by hand; on a TGOS
  system the services write a removed block again.
- **The way back to the key screen (since 0.1.8).** The same block ends with the entry `tgos-enroll-key`. It is not a
  system: it says what to do when the PC does not trust the kernel's key ("bad shim signature") and starts shim's
  MokManager. GRUB opens it by itself when the automatic start fails (`fallback`), never instead of it, and shows it only
  under Secure Boot and while MokManager and the key file are on the EFI partition. A GRUB password, if one is set, is
  asked for. Its text asks the person to check the key ("View key 0", the name and the fingerprint) before it is enrolled.
  The two services also keep `/boot/efi/TGOS-KERNEL-KEY.cer` equal to the certificate in the image that starts next. A
  normal start measures four more commands in PCR 8; a start that opened the key screen ends in a restart and never
  reaches TGOS **[VERIFIED, virtual]** (E-072, [record](../evidence/fixes/real-pc/menu/README.md)). The key check and the
  safer writing of the key file came after an independent test and are UNIT only (E-076,
  [record](../evidence/fixes/real-pc/menu/FIXES.md)). The automatic opening rests on Fedora's GRUB, which takes an entry's
  name as `fallback` ([known-issues.md](known-issues.md), KI-46).
- On the TGOS image `tgos mode general --reboot` boots General once (K-3, K-4 and IO-1 then fail, PM-1 shows `general`),
  and the next boot is protected ([evidence](../evidence/M5/tgos-dev-general.txt)).

---

## 5. Components

```mermaid
flowchart TB
  subgraph MACHINE["Attested machine"]
    COLL["status/collectors.py<br/>(reads securityfs, sysfs,<br/>efivarfs, TPM)"]
    POL1["policy engine<br/>(policy/*.py)"]
    DASH["security dashboard<br/>(GUI + root helper)"]
    AGENT["agent/agent.py<br/>(attester; tpm2-tools)"]
    CLI["cli.py<br/>tgos status | attest | session | verifier |<br/>verify-result | mode | bootentries | games | why"]
    COLL --> POL1 --> DASH
    COLL --> CLI
    AGENT --> CLI
  end
  subgraph VERIF["Verifier (independent)"]
    VSVC["verifier/service.py<br/>HTTP, Ed25519-signed results"]
    POL2["same policy engine<br/>(policy/*.py)"]
    TPM["tpm/*.py<br/>quote, MakeCredential,<br/>EK chain, structures"]
    ELOG["eventlog/*.py<br/>TCG log replay + binding"]
    VSVC --> TPM
    VSVC --> ELOG
    VSVC --> POL2
  end
  AGENT -->|"Evidence (evidence.py)"| VSVC
  VSVC -->|"signed attestation result"| AGENT
```

| Component | Path | Status |
|---|---|---|
| **Policy engine** — the 27 check IDs of 0.1.9 (23 in 0.1.8; K-10, K-11, K-12 and K-13 are new; K-14 and K-15 come with the version after 0.1.10); local and remote paths share all but MB-3, which is remote only. For 0.9 also TPM-2, remote only ([policy/tpmfirmware.py](../src/tgos/policy/tpmfirmware.py), [D-367](decisions.md#d-367)) | [policy/checks.py](../src/tgos/policy/checks.py), `cmdline.py`, `measured.py`, `wellknown.py`; since 0.1.9 also `bootfiles.py`, `deployment.py`, `authenticode.py`, `kernelmodules.py`; for the version after 0.1.10 `settings.py` and `kernelfixes.py` | **[VERIFIED]** unit suite: 1,717 passed, 1 skipped ([0.1.7](../evidence/M4/0.1.7/unit-tests.txt)) |
| **Collectors** — runtime security state from kernel interfaces, plus the state of TGOS's enforcement units | [status/collectors.py](../src/tgos/status/collectors.py) | **[VERIFIED, virtual]** on the TGOS image (E-028, E-052, E-054) |
| **TPM type** — the TPM's maker and firmware (one TPM2_GetCapability) and firmware on a list of faulty versions; faulTPM by processor; for 0.9 the two flaws of August 2026 by the makers' lists ([status/tpmrefcode.py](../src/tgos/status/tpmrefcode.py), [D-367](decisions.md#d-367)); ROCA in an Infineon TPM's EK certificate (NV_ReadPublic, NV_Read only without lockout counting); shown by `tgos status`, the dashboard and the Windows pre-check, never part of the verdict | [status/tpminfo.py](../src/tgos/status/tpminfo.py), [status/ekroca.py](../src/tgos/status/ekroca.py) | UNIT only (E-102, E-103, [D-047](decisions.md#d-047), [D-048](decisions.md#d-048)) |
| **Board and BIOS** — the board's maker and model, the BIOS's version and date, the chipset, the Kernel DMA Protection flag, and the pre-boot DMA flaw (CERT VU#382314) by the makers' chipset lists; shown the same way, never part of the verdict | [status/boardinfo.py](../src/tgos/status/boardinfo.py) | UNIT only (E-103, [D-048](decisions.md#d-048)) |
| **Secure Boot certificates** — which of Microsoft's 2011 and 2023 certificates are in the firmware's KEK and db, counted by their exact bytes, and what a missing 2023 certificate means; and whether dbx holds the revocations of Microsoft's signed updates, by Microsoft's list (optional ones apart), and which Microsoft certificates it revokes; shown the same way, never part of the verdict. Microsoft's list itself counts in K-1: a PCR 2 or PCR 4 measurement on it fails the boot path ([D-078](decisions.md#d-078)) | [status/sbcerts.py](../src/tgos/status/sbcerts.py), [status/dbxlist.py](../src/tgos/status/dbxlist.py) | UNIT only (E-105, E-106, E-155, [D-080](decisions.md#d-080), [D-081](decisions.md#d-081)) |
| **TGOS's own guards** (for 0.9) — whether systemd calls the service that closes parts of the kernel, or the one for new devices at the locked PC, masked, failed or not started; shown by `tgos status` and the dashboard only then, never part of the verdict, and never as a proof that a guard is on | [status/guards.py](../src/tgos/status/guards.py) | UNIT only (E-924, [D-473](decisions.md#d-473)) |
| **Attestation agent** — gathers TPM-signed evidence (tpm2-tools) | [agent/agent.py](../src/tgos/agent/agent.py) | **[VERIFIED, virtual]** E-011/E-014, E-052, E-054 |
| **Development verifier** — independent, pure-Python appraiser | [verifier/service.py](../src/tgos/verifier/service.py) | **[VERIFIED, virtual]** E-011/E-014, E-052, E-054 |
| **TPM core** — quote, MakeCredential, EK-cert, structures; for 0.9 the key proof [D-365](decisions.md#d-365), UNIT, and one physical TPM, E-848) | [tpm/*.py](../src/tgos/tpm/) | **[VERIFIED]** E-008/E-009 |
| **Event-log core** — TCG crypto-agile parse, replay, data↔digest binding; IMA list and seal; since 0.1.9 systemd's PCR 11 records (`systemd_log.py`, UNIT) | [eventlog/*.py](../src/tgos/eventlog/) | **[VERIFIED]** E-006/E-008, E-023 |
| **CLI** — `tgos status`, `attest`, `verifier`, `verify-result`, `mode`, `bootentries` | [cli.py](../src/tgos/cli.py) | **[VERIFIED, virtual]** (E-028, E-052, E-054) |
| **`session`** (for the version after 0.1.10) — a proof that is tied to one player's connection: `tgos session` answers the questions of a game's anti-cheat on the PC, `PlayerSessions` is the judge's part for a game server ([D-350](decisions.md#d-350), [one-pc-one-player.md](one-pc-one-player.md)) | [session.py](../src/tgos/session.py), [examples/player-session](../examples/player-session/README.md) | UNIT (E-680), VIRTUAL (E-681) |
| **`games`** — which installed games (Steam, and since 0.1.9 the launchers that `launchers.py` reads: Epic's for Linux, Heroic, Lutris, Bottles, GOG, itch and others, and the Windows launchers in Wine prefixes) are on the game list, and what their status means for a player, and what a game's publisher said about Secure Boot, a TPM or attestation (the dashboard puts this PC's checks next to it); the dashboard's Games page and the Windows pre-check use the same code | [games.py](../src/tgos/games.py), [launchers.py](../src/tgos/launchers.py) | UNIT; PHYSICAL on one PC for Steam and Epic's launcher (E-431) (E-100, [D-045](decisions.md#d-045); E-101, [D-046](decisions.md#d-046); E-108, [D-096](decisions.md#d-096); E-430, [D-200](decisions.md#d-200), [D-201](decisions.md#d-201)) |
| **`why`** (for the version after 0.1.10) — why a game closed at its start: reads the logs of Steam, the Epic Games Launcher and Easy Anti-Cheat after the game's end, systemd's list of crashes and the last result of `tgos status`, and names one reason with its source; the watcher and the notice are user units; reports in the format `tgos-problem/1`, which the crash report of the PC shares. The same watcher listens to systemd's crash records of any other program that a person started, and to the units that Steam makes for its games, which stand in for a log that has changed ([D-255](decisions.md#d-255) to [D-257](decisions.md#d-257), [D-385](decisions.md#d-385), [D-405](decisions.md#d-405), [D-406](decisions.md#d-406)) | [whygame.py](../src/tgos/whygame.py), [whyprogram.py](../src/tgos/whyprogram.py), [gamelogs.py](../src/tgos/gamelogs.py), [problems.py](../src/tgos/problems.py) | **[IMPLEMENTED]**: UNIT (E-530), VIRTUAL with stand-ins for games (E-761) |
| **Crash report** (for the version after 0.1.10) — after greenboot's check: the kernel's store in the firmware and the restart after a panic, both or neither; at the next start: the dump becomes a report in the format `tgos-problem/1` below `/var/lib/tgos/problems`, and is deleted from the firmware; after a start that ended without a shutdown and left no dump, the journal is asked for the time and for the reason that the processor noted ([D-389](decisions.md#d-389)); after the login: one notice, which waits for a program that fills the screen ([D-250](decisions.md#d-250), [D-251](decisions.md#d-251), [D-386](decisions.md#d-386)) | `image/files/usr/libexec/tgos/tgos-panic-restart-end`, `image/files/usr/libexec/tgos/tgos-crash-report`, [notice.py](../src/tgos/dashboard/notice.py) | **[IMPLEMENTED]**: VIRTUAL, UNIT (E-520) |
| **Graphics card that stops answering** (for the version after 0.1.10) — knows the lines with which amdgpu, i915, xe and NVIDIA's driver say so in the kernel's log; used by the watcher while a game runs, by `tgos why`, and once after a login ([D-291](decisions.md#d-291), [D-385](decisions.md#d-385)). `tgos-restart-keys.service` gives the kernel the three keys that restart a PC with a dead screen ([D-290](decisions.md#d-290)) | [graphics.py](../src/tgos/graphics.py), [whygame.py](../src/tgos/whygame.py), `image/files/usr/lib/systemd/system/tgos-restart-keys.service` | **[IMPLEMENTED]**: UNIT, VIRTUAL (E-580 to E-582) |
| **Security dashboard** — GUI + root status helper | `src/tgos/dashboard/**`, `packaging/dashboard/**` | **[VERIFIED, virtual]**: its pages were rendered without a screen on the 0.1.7 image in both modes (E-057, pictures: [protected](../evidence/dashboard/screens/tgos-0.1.7-protected/), [General](../evidence/dashboard/screens/tgos-0.1.7-general/)); its two restart buttons were used by hand on 0.1.4 (E-051, [pictures](../evidence/M5/0.1.4/by-hand/README.md)). The simple view, which opens first in the version after 0.1.10 ([D-325](decisions.md#d-325), [simple.py](../src/tgos/dashboard/simple.py)): **[IMPLEMENTED]**, UNIT (E-630) |
| **`bootentries` / `mode`** — General-entry generator, mode switch | [mode.py](../src/tgos/mode.py), [bootentries.py](../src/tgos/bootentries.py) | **[VERIFIED, virtual]** on the TGOS image (E-028, E-051, E-052, E-054) |
| **Protected-mode runtime units** — IOMMU domain-type lock, measured-sysctl re-apply, MOK hygiene check | `image/files/usr/libexec/tgos/*` | **[VERIFIED, virtual]** (E-022, E-028, E-029, E-052, E-054) |
| **TGOS's initramfs module** (since 0.1.9) — deployment pin and PCR 11 word, IOMMU lock, the guard of the memory (D-345, on `dev`), SATA health read, restart on a panic or crash, `modprobe` refuses the drivers of an earlier `module_blacklist=` (from 0.9 on, [D-472](decisions.md#d-472)) | `image/files/usr/lib/dracut/modules.d/99tgos-pin/`, `image/build/build-initramfs.sh` | **[IMPLEMENTED]**: UNIT; what a lab VM showed of the pin is in [D-115](decisions.md#d-115); [D-129](decisions.md#d-129) and [D-130](decisions.md#d-130) are **[UNTESTED]** in a VM |
| **The picture of the start** (on `dev`): a Plymouth theme of settings and pictures, the font of its words, and the question as text when Plymouth crashes | `packaging/look/draw/boot.py`, `packaging/look/files/usr/lib/dracut/modules.d/46tgos-look/` | **[IMPLEMENTED]**: what was seen is in [D-525](decisions.md#d-525) |

On one physical PC the collectors, the agent, the verifier and the runtime units worked too **[VERIFIED, physical]** (E-064, §9).

The verifier and dashboard run the **same** `policy/checks.py`, so local self-check and remote attestation agree
on what each requirement means; only the *basis* differs. Locally the running system may confirm what was measured.
Remotely such facts are attester-reported: they can add a failure, and a pass that uses them says so. The states that
TGOS's initrd measures into PCR 11 are not such facts ([D-219](decisions.md#d-219), for the version after 0.1.10). The verifier is
pure Python (with the `cryptography` package) and needs no tpm2-tools, so an anti-cheat vendor can audit it (decision
**D-004**, [research/R9 §I](../research/R9-attestation-prior-art.md)). With the policy, TPM and event-log modules it is
about 10,900 lines since 0.1.9, comments included; most of that is policy. It is a development tool, not a public service: it
keeps every appraised evidence body and its result on disk (since 0.1.9 at most 1 GiB, oldest removed first,
[D-108](decisions.md#d-108); up to 0.1.8 without a limit), has no CPU limit per client address, and two client addresses
together can occupy all its connection slots.

---

## 6. Data flows

### 6.1 Local status (`tgos status`)

```mermaid
sequenceDiagram
  participant U as User / dashboard
  participant C as collectors.py
  participant F as securityfs/sysfs/TPM
  participant P as policy/checks.py
  U->>C: collect_runtime() + collect_local_measured_boot()
  C->>F: read lockdown, lsm, kexec, iommu, cmdline, /proc, efivars
  C->>F: read event log + PCRs (sysfs), bind log↔local PCRs
  C->>P: evaluate(measured_boot, runtime, wellknown, ctx[mode=local])
  P-->>U: checks[] + verdict (MET / MET_ON_VIRTUAL_TPM / NOT_MET)
```

Local status is bound to the **local** TPM's PCRs (event-log replay must equal `/sys/class/tpm/tpm0/pcr-*`),
so it is honest about the current boot, but it is **not** remote attestation: genuineness of the TPM is only
established by the EK certificate in the remote path (the `TPM-1` detail says so). `tgos status` needs root. On
protected boots it also reads the state of the two enforcement units for PM-2. Since 0.1.9 it also reads PCR 11 and
systemd's records of it, for K-11.

### 6.2 Remote attestation (`tgos attest`) — two round trips

```mermaid
sequenceDiagram
  participant A as agent (attester, root)
  participant V as verifier
  A->>A: tpm2_createek / createak (restricted signing AK)
  A->>V: POST /v1/sessions {ek_public, ek_certificate?, ak_public}
  V->>V: validate EK cert chain (physical|virtual), check AK attributes
  V->>V: MakeCredential(EK, secret, Name(AK)), for 0.9 also three one-time HMAC keys for this EK
  V-->>A: {session_id, credential, key_challenges}
  A->>A: secret = tpm2_activatecredential(...)  (only this TPM, this AK)
  A->>A: for 0.9: tpm2_import + tpm2_certify(AK) with each HMAC key (the TPM's own word that the AK is in it)
  A->>A: nonce = SHA-256("tgos-attest-v1" || session_id || secret)
  A->>A: tpm2_quote(PCR 0-15, nonce); gather event log, IMA list, MOK vars, runtime (since 0.1.9: PCR 11 records)
  A->>V: POST /v1/sessions/<id>/evidence {Evidence}
  V->>V: replay log and IMA list, bind to quote, check seal, run policy, classify TPM trust
  V-->>A: Ed25519-signed attestation result (+ DEVELOPMENT disclaimer)
```

Deriving the nonce from the activated secret makes a **single** quote prove *both* freshness *and* AK residency
in the certified TPM. On a TPM with CVE-2026-6726 the second half does not hold, so for 0.9 the TPM also certifies the AK
itself ([D-365](decisions.md#d-365), [KI-405](known-issues.md)), and the whole answer has 30 s ([D-366](decisions.md#d-366)). The agent treats a result as authenticated only if its signature verifies with a pinned verifier
key (`--verifier-key`, or `VERIFIER_PUBLIC_KEY` in `/etc/tgos/attestation.conf`); otherwise `tgos attest` exits with 5,
whatever the verdict. It refuses plain `http://` to another machine unless `--allow-insecure-http` is given (lab networks
only). Full message formats, bindings and failure semantics are in
[attestation-protocol.md](attestation-protocol.md). End-to-end runs:
[evidence/E-005/e2e-protected-mode.txt](../evidence/E-005/e2e-protected-mode.txt) (protected: `MET_ON_VIRTUAL_TPM`)
and [e2e-stock-fedora.txt](../evidence/E-005/e2e-stock-fedora.txt) (stock: `NOT_MET`, fails K-3/K-4/IO-1)
**[VERIFIED, virtual]**.

### 6.3 Mode switch — **[VERIFIED, virtual]** (E-028)

```mermaid
sequenceDiagram
  participant U as User / dashboard
  participant M as tgos mode (root via pkexec)
  participant G as grub2-reboot / next_entry
  U->>M: tgos mode general --reboot
  M->>G: next_entry = tgos-general-0 (this one boot)
  M->>M: reboot
  Note over U,G: PCR 8 measures the General command line.
  U->>M: tgos mode protected --reboot
  M->>G: clear next_entry if one is pending
  M->>M: reboot into the default entry
  Note over U,G: PCR 8 measures the protected command line.<br/>No in-place transition, no kexec.
```

---

## 7. Updates and rollback

TGOS inherits Bazzite's image-based lifecycle ([research/R8 §2.1](../research/R8-distro-evaluation.md)):

- **bootc / ostree** — the OS is a container image. `bootc upgrade` or `bootc switch` stages it as a new deployment, and
  the next boot uses it. The previous deployment stays bootable for **rollback** (`bootc rollback`, or its entry in the
  boot menu). Since 0.1.6 Bazzite's updater (`uupd`, daily) runs `bootc upgrade`, which stages the newest signed image again
  after a rollback; `ujust tgos-updates hold` pins the running version instead. It names the versions and asks when the
  restart would remove another version, a loaded update included (pinned ones stay). 0.1.6 asked only when another version
  would start next; 0.1.7 asks also in the newest version. When the running version already follows that address,
  `bootc switch` would change nothing, so it puts the running entry first (0.1.6: `bootc rollback`; since 0.1.7
  `ostree admin set-default`, which also works when the other version has local rpm-ostree changes or a third version
  exists). In 0.1.7 the plain `ujust tgos-updates` does the same, for example in a tested version started from the boot
  menu, and `nvidia` and `desktop` keep a hold of a tested version. Bazzite's "Rollback Last Update" card is hidden and the updater's Rebase page
  is off, and TGOS replaces Bazzite's rollback and rebase helper (`brh`, also used by the Bazzite Portal) by one that explains
  this way and stops. Since the developer branch (2026-12-09) there is a second channel: every change of the branch `dev` is
  built by GitHub and published, untested, as `tgos-dev:latest`; since 0.1.7 `ujust tgos-updates dev` follows it (threat model
  §4.6 says what keeps it from other PCs). What 0.1.6 added here was **[IMPLEMENTED]** at its release: unit tests and checks in
  the image build covered the helper and the changes to Bazzite's tools, but the release run did not try them, or the daily
  updater, on a running system; it switches images with `bootc switch` itself. Since 0.1.7 the release build also runs the
  helper with the real bootc, ostree and rpm-ostree daemon, in containers with test images, not on a whole PC: 241 facts in
  28 scenarios, the cases above among them **[VERIFIED, virtual]** (E-057, [log](../evidence/M4/0.1.7/helper.txt)). What the
  Bazzite Portal and the updater app do on TGOS has since been seen by hand, on the system installed from the delivered ISO
  of 0.1.6 **[VERIFIED, virtual]** (E-055, [record](../evidence/M5/0.1.6/by-hand/README.md)): the
  Portal's rollback and "update track" actions show TGOS's explanation, nothing is rebased and the PC does not restart, and the
  updater app has no rollback card and no Rebase page. Not done then: an update, a `hold` that works (the packages were still
  private: the registry answered "unauthorized", and nothing changed), and the updater app's "Start update". The packages were
  made public later that morning, and the test of the real update ("Publication" below) then ran the helper and Bazzite's
  updater on 0.1.6 in a lab VM, as root over ssh **[VERIFIED, virtual]** (E-056, [log](../evidence/M5/0.1.6/github-update.txt)):
  with 0.1.5 queued for the next start, `hold` named both versions and asked, and the answer no changed nothing; `hold` made
  the PC follow `tgos:0.1.6`, and, run again in the held version after a `bootc rollback`, it made the running version the
  next start; the plain helper ended the hold; and Bazzite's updater, started by hand (`uupd-manual.service`), asked
  `tgos:stable`, found nothing new, and its own `bootc upgrade` accepted the image under the rule. After that test, a second
  hands-on run on the system installed from the delivered ISO of 0.1.6 used `hold`, its end and the updater app's "Start update"
  in the desktop **[VERIFIED, virtual]** (E-056, [record](../evidence/M5/0.1.6/by-hand-public/README.md)). `hold` asked for
  the password in the desktop's password window and made the PC follow `tgos:0.1.6`; the plain helper asked the same way and
  made it follow `tgos:stable` again. "Start update" needed no password; the updater's system part asked `tgos:stable` and found
  nothing new, and the run ended with exit code 0. This was automated input ([what that means](overview.md#method)), no human tester.
  The test in which 0.1.7 came by itself ("Publication" below) ran the same steps on 0.1.7, as root over ssh
  **[VERIFIED, virtual]** (E-059, [log](../evidence/M5/0.1.7/github-update.txt)): `hold` named both versions and asked, and
  the answer no changed nothing; `hold` made the PC follow `tgos:0.1.7`, and in the held version after a `bootc rollback` it
  made the running version the next start; the plain helper ended the hold; and Bazzite's updater, started by hand, found
  nothing newer. There the plain helper, on a PC that already follows `stable`, said "Nothing had to be loaded, and no
  restart is needed." (0.1.6 said "Restart the computer now."). By hand in the desktop, only the updater app's "Start update"
  is shown on 0.1.7: on a physical PC it asked `tgos:stable`, accepted the signed image and found the version that already
  runs **[VERIFIED, physical]** (E-064, [record](../evidence/physical/first-start-2026-12-10.md)).
  The helper had known issues in 0.1.6, fixed in 0.1.7 (E-057, [record](../evidence/fixes/updates/review-0.1.6.md),
  [helper test](../evidence/M4/0.1.7/helper.txt)): `hold` in the newest version asked nothing; `nvidia` and `desktop`
  ended a hold; one piece of advice was wrong in a rare state; the plain `ujust tgos-updates` did nothing when the running
  version was started from the boot menu and already followed the tested versions, so the other version stayed the next
  start (fifth review, DEVELOPMENT.md E-055); it said "Restart the computer now." also when nothing was loaded; and a failed
  switch ended without a plain sentence. A PC that still runs 0.1.6 has them until it loads 0.1.7; the ways out are in
  [install-and-recovery.md §6](install-and-recovery.md#6-updates) (for the plain helper: `ujust tgos-updates hold` in the
  version started from the boot menu, a restart, then `ujust tgos-updates`).
- **Protected parameters survive updates** because they ship in `/usr/lib/bootc/kargs.d/` inside the image
  (decision D-003), not in a host-side GRUB edit that an update could drop. `rpm-ostree rebase` does not read that
  directory, so switch images with `bootc switch`. `rpm-ostree upgrade` does not read it either; it updates a PC with local
  rpm-ostree changes. Since 0.1.8 ([D-060](decisions.md#d-060), UNIT) `tgos-update-kargs` runs after the daily update and
  the updater app there and applies the difference between the two versions' kargs.d to the update they loaded, as `bootc upgrade`
  does; up to 0.1.7 a new parameter is missing after such an update (KI-08).
- **Image signatures** — since 0.1.6 the image carries one `sigstoreSigned` rule for the project's namespace
  `ghcr.io/mattgrass2001-bit` in `/etc/containers/policy.json`, with two keys (main and spare) and `matchRepository` (after 0.1.10 also a rule for the developer builds, with a key of their own: [D-360](decisions.md#d-360)). Every
  image under it, also names that Bazzite's recipes derive, needs one of those signatures; `tgos-update-rule.service` puts
  the rule back at every start, before the updater, because an older changed `policy.json` survives updates and bootc's
  "signed" origin checks only the default rule. It also removes narrower rules under the namespace, which would win. On
  0.1.9 (UNIT; KI-100, KI-101, D-072) it also puts back the two key files in `/etc/pki/containers` from the
  image's copy in `/usr/etc`, for the same reason, and reads a file with a byte that is not UTF-8 as containers/image does.
  It reads these files only if they are regular files of a sane size, without blocking, and replaces anything else, also a link, a file with a second name, one that is not root's or one that others may write (RU2-1). `tmpfiles.d/tgos-uupd-lock.conf` makes uupd's lock root's alone (RU2-2).
  TGOS's polkit rule `49-tgos-rpm-ostree.rules` (KI-96, D-071) asks for an administrator's password before rpm-ostree
  rolls back, drops a loaded update, cancels root's transaction, changes packages, upgrades (`--lock-finalization` could
  stage a version that never applies) or downloads (a busy daemon refuses root's update); Bazzite's own rule asked none.
  Bazzite's updater runs with `CONTAINERS_POLICY_JSON=/etc/containers/policy.json`, so a `policy.json` in root's home does not
  count for it. One exception in 0.1.6, fixed in 0.1.7: a PC with local rpm-ostree changes is updated by rpm-ostree's daemon,
  which in 0.1.6 does not have that setting, so the file in root's home still counts there. In 0.1.7 the daemon, bootc's own
  update service and the helper's switch have it too ([record](../evidence/fixes/updates/review-0.1.6.md), E-057). The two
  keys are TGOS's own keys for update images only. They are not in the
  boot chain (§3), which is unchanged: Microsoft, Fedora and Universal Blue keys. The installer writes
  `ghcr.io/mattgrass2001-bit/tgos:stable` as update source (`image/installer/update-source.ks`; the NVIDIA image has
  `tgos-nvidia:stable`). **[VERIFIED, virtual]** (E-057): the system installed from the 0.1.7 lab ISO has this source and
  this rule ([log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)), and the rule is in force after the update from 0.1.6,
  on a VM whose `policy.json` the lab had changed ([12 facts](../evidence/M5/0.1.7/judged-update.txt),
  [log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)). At the real address the rule has since accepted GitHub's signature
  on an installed system, and refused a signature that matches no key of the PC (for this test, the PC's two public keys were
  replaced by another key) **[VERIFIED, virtual]** (E-056, [log](../evidence/M5/0.1.6/github-update.txt); on 0.1.7 again:
  E-059, [log](../evidence/M5/0.1.7/github-update.txt)). Not shown at the real address: that an unsigned image is refused.
  The lab shows that only with a rule of the same kind for its own registry and key (`lab/release-test.sh`, "Tested on
  0.1.7" below).
- **Publication** **[IMPLEMENTED]** — `.github/workflows/image.yml` rebuilds the image on GitHub, must reach exactly the
  digest that passed the lab's release test (`release/tested-images.json`), and only then signs it; moving `stable`, forward
  or back, is a separate, manual step. The build is reproducible: the lab's rebuild with other file times gave the same image
  id ([check](../evidence/M4/0.1.7/desktop/reproducibility.txt)), and GitHub's builds for the tag `v0.1.7` gave the digests
  in `release/tested-images.json` (below). The ISOs are not reproducible. The scripts that sign and move `stable` ran in the
  lab with the real skopeo against a throw-away registry ([39 facts](../evidence/M4/0.1.7/github-scripts.txt)). On
  2026-12-10 GitHub's run for the tag `v0.1.6` (48484054212) built
  both images with the tested digests and signed them as `0.1.6`; by the job's own check the keys that 0.1.6 ships accept the
  signatures and another key does not ([lines from the job logs](../evidence/M4/0.1.6/github-publish.txt)). A developer
  branch (`dev`, not part of 0.1.6 but of 0.1.7) adds a job that builds every push and publishes it signed but untested, under
  repositories of its own (`tgos-dev`, `tgos-nvidia-dev`). The key is the same; a signature names its repository, and
  `matchRepository` accepts it only there, so a PC that follows the tested versions does not accept a developer build
  (DEVELOPMENT.md section 5a). Later on 2026-12-10 the four packages were made public, and GitHub's manual run
  48566458043 checked both images like a PC (readable without a login, the digest that passed the release test, a signature
  accepted with the keys of 0.1.6) before it set `stable` to 0.1.6 ([record](../evidence/M4/0.1.6/github-publish.txt), last
  section). **The first real update from GitHub's registry then passed** **[VERIFIED, virtual]** (E-056,
  [30 checks](../evidence/M5/0.1.6/github-update.txt)): in a lab VM, a system installed from the 0.1.5 lab ISO
  ([installation](../evidence/M5/0.1.6/github-update/)) switched once to `ghcr.io/mattgrass2001-bit/tgos:stable` (protected
  by HTTPS only, because 0.1.5 does not know the keys) and loaded the tested 0.1.6 (`sha256:6f0df29a…`) from GitHub; after
  the restart it runs 0.1.6, follows `stable` with the rule in force, and `tgos status` says `met_on_virtual_tpm`. In the
  VM, the commands of `lab/github-update-test.sh` ran over ssh as root, not in the desktop. In the desktop, `hold`, its end
  and the updater app's "Start update" were used by hand afterward, in the VM installed from the delivered ISO of 0.1.6
  ("bootc / ostree" above, [record](../evidence/M5/0.1.6/by-hand-public/README.md)). 0.1.7 was published the same way, the
  same day. GitHub's first run for the tag `v0.1.7` (48595610499) built both images identical to the tested digests but
  uploaded them to the developer address, because of a fault in the workflow's expression for that address; its sign job
  found nothing at the address of the tested versions and refused, so nothing was signed or published. After the fix
  (b6a30b4, which changes nothing that goes into the images), run 48599177880 built both images identical again and signed
  them as `0.1.7`; by the job's own check the keys of 0.1.7 and those of 0.1.6 accept each signature, and another key does
  not. The manual run 48602246947 then checked both images like a PC (readable without a login, the tested digest, a
  signature accepted with the keys of 0.1.7 and of 0.1.6) and set `stable` to 0.1.7 at 11:23 CST
  ([record](../evidence/M4/0.1.7/github-publish.txt)).
  **An installed PC then found 0.1.7 by itself** **[VERIFIED, virtual]** (E-059,
  [33 checks](../evidence/M5/0.1.7/github-update.txt)): in a lab VM, a system installed from the 0.1.6 lab ISO
  ([installation](../evidence/M5/0.1.7/github-update/)) already followed `ghcr.io/mattgrass2001-bit/tgos:stable` under the
  rule, and nothing switched it. Only its daily update ran: `uupd.service`, which `uupd.timer` starts every day at 04:00, here
  started at once by the test, over ssh as root, instead of at 04:00. It found 0.1.7, loaded it from GitHub under the rule
  (about 1.4 MB were new) and ended without an error. After the restart the PC ran 0.1.7 (`sha256:2f3b5121…`), followed
  `stable` with the rule in force, and `tgos status` gave `met_on_virtual_tpm`. On the same VM, now on 0.1.7,
  `ujust tgos-updates nvidia` (as root over ssh) then loaded the NVIDIA image of 0.1.7 from GitHub under the rule
  **[VERIFIED, virtual]** (E-059, [17 checks](../evidence/M5/0.1.7/github-nvidia.txt)). After the restart it ran with the
  tested digest (`sha256:aa0e9781…`), its five NVIDIA modules are signed by Universal Blue, and the verdict was
  `met_on_virtual_tpm` locally and remotely; `ujust tgos-updates desktop` brought the desktop image back. The VM has no
  NVIDIA card, so the driver stopped with "No such device". Not shown yet:
  an NVIDIA GPU, a version taken back on GitHub, and a change of version on a physical PC. DEVELOPMENT.md section 5a says where the
  publication stands.
- **Installer** — the delivered ISO is made by bootc-image-builder and finished by
  [lab/iso-interactive-finish.sh](../lab/iso-interactive-finish.sh). Without that step Anaconda takes itself for an automatic
  installation, because it is started with a kickstart file, and selects every disk of the PC. Installed by hand on a VM with
  two disks (0.1.5): none was preselected, and the disk that was not chosen stayed bit-identical **[VERIFIED, virtual]** (E-052,
  [record](../evidence/M5/0.1.5/by-hand/README.md)). The 0.1.6 ISO is built the same way
  ([artifacts](../evidence/M4/0.1.6/iso/artifacts.txt), [finishing step](../evidence/M4/0.1.6/iso/iso-interactive-finish.txt))
  and was installed by hand as well, on a VM with an empty disk for TGOS and one with the partitions Windows 11 makes: neither
  disk was selected, the one not chosen was unchanged bit by bit after the installation and again after the first start,
  `sudo tgos status` said `met_on_virtual_tpm`, the update source is `ghcr.io/mattgrass2001-bit/tgos:stable`, and the installed
  image has the digest that GitHub signed **[VERIFIED, virtual]** (E-055, [record](../evidence/M5/0.1.6/by-hand/README.md)).
  The 0.1.7 ISO is built the same way ([artifacts](../evidence/M4/0.1.7/iso/artifacts.txt),
  [finishing step](../evidence/M4/0.1.7/iso/iso-interactive-finish.txt)). A person installed it by hand on a physical
  PC, next to Windows, from a USB stick ([log](../evidence/physical/usb-stick-0.1.7.txt)). The first try stopped at an old
  Linux's GRUB file on the EFI partition that TGOS shares with Windows (E-062,
  [record](../evidence/physical/first-install-2026-12-10.md)); the fix, `image/installer/shared-efi.ks`, is not in the 0.1.7
  ISO. It is in both ISOs of 0.1.8. The second, without that file, went through, and TGOS started once the kernel key was
  enrolled **[VERIFIED, physical]** (E-063, E-064).
  The installer of 0.1.8 adds `image/installer/clock.ks` (the clock chip stays as a Windows beside it keeps it), a password
  rule for users and a page of its own in text mode, a page before the restart with the questions and answers of the blue
  screen (since 0.1.9, with Secure Boot off, the order in which to turn it on instead, E-137, UNIT), the kernel's key as `TGOS-KERNEL-KEY.cer` on the EFI partition, and `xconfig --startxonboot`. Shown with the 0.1.7
  ISOs and the changed files put in, in the lab **[VERIFIED, virtual]** (E-075,
  [record](../evidence/fixes/real-pc/installer/README.md)). The 0.1.8 ISO was built in its release run
  ([status.md](status.md#versions)). Since 0.1.9 the ISO builds add graphics and MediaTek Wi-Fi firmware
  ([D-114](decisions.md#d-114), [image/README.md](../image/README.md#installation-media)).
  The lab installed the unattended variant of 0.1.7 without a person, in German and with the real MokManager step:
  `met_on_virtual_tpm` locally and remotely **[VERIFIED, virtual]** (E-057,
  [judgment](../evidence/M5/0.1.7/iso/judged-install.txt), [log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). Both
  hands-on sessions (0.1.5 and 0.1.6) were automated input with mouse and keyboard, no human tester.
- **Tested on 0.1.7** **[VERIFIED, virtual]** (E-057, [summary](../evidence/M5/0.1.7/summary.txt)), with the lab's own
  registry and key: signed update from 0.1.6, rollback and roll-forward, each boot attested `met_on_virtual_tpm`
  ([12 facts](../evidence/M5/0.1.7/judged-update.txt)); both bad images refused, by the 0.1.6 system before the update
  ([6 facts](../evidence/M5/0.1.7/judged-negative.txt)); and leaving TGOS with `bootc switch` to stock Bazzite, which removes
  the protected parameters, the TGOS software and the General entries, and coming back with `bootc rollback`, which restores
  them ([10 facts](../evidence/M5/0.1.7/judged-leave.txt)). An update from GitHub's registry is not part of this; it was
  tested on its own afterward ("Publication" above).
- **Limits that stay in 0.1.7** — the first change of a PC from 0.1.5 to the project's address is protected by HTTPS only,
  because 0.1.5 does not know the keys. An older signed version is accepted, up to 0.1.10; the version after it removes one that an
  update brings ([D-304](decisions.md#d-304)). A PC with local rpm-ostree changes gets an older version only within the same Bazzite base: it is updated by
  rpm-ostree, which refuses an image whose date is older unless it is given `--allow-downgrade`, and in 0.1.7, as in 0.1.6,
  that date is the Bazzite base's, on purpose (DEVELOPMENT.md section 5a). bootc, which updates the other PCs, loads the older version even when
  its date is older. This was shown with the real bootc, ostree and rpm-ostree of the 0.1.6 image, in a container with test
  images and a test registry, not on a whole PC ([outputs](../evidence/fixes/updates/taken-back/), E-055; the test images have
  no `/usr/bin/true`, so rpm-ostree's last check ends with an error after the version is loaded). A PC that has already
  loaded a bad version starts it once. The key that signs is a secret on GitHub; [D-360](decisions.md#d-360) replaces it by new ones on USB sticks, which
  is a [step by hand](update-keys.md) ([threat-model.md](threat-model.md) §4.6 and R8 also say what a stolen key can do). The
  repository has been public since 2026-12-10. Its history holds no private key
  ([check](../evidence/M4/0.1.6/public-repository-check.txt)), but the signing key on GitHub is a repository secret that any
  workflow added by someone with push rights can read: an open item (DEVELOPMENT.md section 6). GitHub's protections for the
  repository (secret scanning and push protection, private vulnerability reporting, rules for `main` and the version tags) are on
  since 2026-12-11 ([state](../evidence/M4/0.1.7/github-protections-2026-12-11.txt)). There is no
  fixed schedule: Bazzite's security fixes reach a TGOS PC only when the project publishes a version with them. 0.1.7, like 0.1.6, was built on
  45.20261125; 0.1.8 moved to 45.20261207 with kernel 7.3.6-ogc4.1, and the version after 0.1.9 moves to 45.20261221 with kernel 7.3.9-ogc1.1 (§2). `dev` is on testing-45.20261229 with kernel 7.3.9-ogc2.1 since 2026-12-30.
  The installer ISO of 0.1.8 has been published since 2026-12-16, in three parts ([D-100](decisions.md#d-100)). The repository is under Apache-2.0 since 2026-12-15 ([D-098](decisions.md#d-098)).
- **GRUB after a rollback** — bootupd updates GRUB on the EFI partition but never downgrades it, so an older deployment may
  run with a newer GRUB than its own reference list knows. Local status therefore also accepts GRUB builds listed by any
  installed TGOS deployment, or in `/etc/tgos/grub-allowlist.d/*.json`. A remote verifier uses only its own list, which its
  operator must keep current.
- **greenboot** — boot health checks that bring back the previous deployment by themselves after a new one failed four starts. Bazzite ships
  and enables it, and it works on TGOS **[VERIFIED, virtual]** (E-057, [log](../evidence/M5/0.1.7/fallback.txt): a lab-only check made
  0.1.7 fail, and 0.1.6 came back without a person). TGOS adds no health check of its own today, so only the checks of greenboot and
  Bazzite decide. Beyond that, only a kernel that GRUB cannot start at the first start after an update brings the previous
  version back (greenboot sets GRUB's `fallback=1` when the update is loaded), and only until the daily update loads that version
  again: `tgos-failed-updates` does not note this case (D-036). A hang is counted only after a first failed check,
  because greenboot sets its counter then; a first start that never finishes the check, and a black screen on a running system,
  are not (KI-10, E-177, read in the source). Since 0.1.9 TGOS starts greenboot's count at the shutdown that writes an update into the
  boot menu, so a first start that hangs is counted too and the previous version starts at the fifth start (E-224,
  [D-112](decisions.md#d-112), UNIT; seen in a lab VM, E-204, VIRTUAL, [record](../evidence/fixes/count-starts/vm-e204/README.md)).
  Also since 0.1.9, the running version's next starts are counted from the moment when greenboot's check has passed
  ([D-135](decisions.md#d-135), [D-176](decisions.md#d-176), UNIT): `tgos-count-after-check.service` starts the count, and
  `tgos-failed-updates unfinalized` settles it at every start before greenboot's check, so that a power loss at any moment of the way
  back does not bring the broken version back. A kernel panic restarts the PC until the start's check has passed
  ([D-130](decisions.md#d-130), VIRTUAL), and after it without being counted ([D-250](decisions.md#d-250), for the version after 0.1.10). Since 0.1.8 (E-087,
  [D-036](decisions.md#d-036)) `tgos-failed-updates` remembers a version that greenboot took back, so that the daily update does not
  load it again the next day; up to 0.1.7 it does (KI-55). A person who finds that a new version causes trouble runs `ujust tgos-updates
  back` (since 0.1.9, E-170, [D-085](decisions.md#d-085)) or uses the button on the dashboard's page Updates (since 0.1.9, E-310,
  [D-155](decisions.md#d-155)): the previous version becomes the next start, and the version left goes on the same list, so that later
  versions still come. Also since 0.1.9 (UNIT): `tgos-keep-version` pins an older version at the shutdown when an extra package or a second
  update would push it off the PC (E-314, [D-157](decisions.md#d-157)), and after GRUB's fallback `tgos-failed-updates` makes the running version
  the boot menu's first entry where bootc or rpm-ostree does not (E-315, [D-158](decisions.md#d-158)).
- **Revocation** — "signed by a well-known key" also admits *old, vulnerable* signed kernels
  ([research/R3 §2.12](../research/R3-windows-platform-security-and-maa.md), SBAT cannot revoke a kernel without
  SBAT metadata). Up to 0.1.8 TGOS compares neither the kernel nor the initrd with a reference value, and it does not judge
  the parameters that select the deployment (`ostree=`, `roothash=`, `usrhash=`, `systemd.verity_*`; nor does 0.1.9). The deployment is
  therefore not pinned ([threat-model.md](threat-model.md), R10). Since 0.1.9, K-10 compares the kernel and the initrd with
  each release's on TGOS protected boots ([D-106](decisions.md#d-106)), and after 0.1.10 no other boot is `met` ([D-330](decisions.md#d-330)); `tgos verify-result --require-min-release` can
  refuse an older release's ([D-131](decisions.md#d-131)), and K-11 shows the deployment that the initramfs measured,
  without counting it ([D-121](decisions.md#d-121)); R10 stays open. Keeping current with Bazzite updates (SbatLevel, dbx)
  helps, but what Bazzite's image carries reaches a TGOS PC only in a TGOS version (limits above). A verifier-side
  deny-list of other kernels is **[PLANNED]** ([research/R4 §F10.5](../research/R4-tpm-measured-boot.md)).
  Since E-155 K-1 refuses a PCR 2 or PCR 4 digest on Microsoft's dbx list, whatever the PC's dbx holds
  ([D-078](decisions.md#d-078)); that list names boot loaders and boot managers, not kernels.

---

## 8. Windows security features → Linux mechanism, and what is missing

Condensed from [research/R3 §5.1](../research/R3-windows-platform-security-and-maa.md). TGOS must **not** fake
any Windows-only evidence (`vbsEnabled`, `hvciEnabled`, SIPA events) — doing so would be exactly the deception
the project forbids.

| Windows mechanism | TGOS / Linux mechanism | Parity |
|---|---|---|
| UEFI Secure Boot + Boot Manager | shim + GRUB + signed kernel; MOK | Good |
| Trusted Boot / ELAM | kernel + module signature verification; lockdown | Good (no ELAM veto) |
| Measured Boot (WBCL/SIPA) | firmware TCG log + shim/GRUB PCRs; IMA seals PCR 0-9 | Partial: **no typed security-config events**; TGOS proves config via the *measured command line* |
| TPM 2.0 (+ Microsoft AIK service) | kernel TPM stack, tpm2-tools; EK-cert + MakeCredential | Good; **no Microsoft-run AIK service** — TGOS uses EK certificates directly |
| Kernel DMA Protection | IOMMU translation (`intel_iommu=on`, `iommu.passthrough=0`, `iommu.strict=1`, `efi=disable_early_pci_dma`) | Good; in protected mode `tgos-protected-hardening` keeps root from downgrading a group at runtime, but that lock is not measured (threat model R2; since 0.1.9 the initramfs sets it first and K-11, not counted, shows it, D-129) |
| App Control / code signing (WHCP) | module signing; distro keys; `.machine` MOK keyring | Comparable; trust is federated across distro CAs + MOKs |
| **VBS / VTL1** | **none on bare metal** | **Missing** |
| **HVCI / memory integrity** | lockdown integrity + `STRICT_KERNEL_RWX` + module signing — **not hypervisor-enforced** | **Missing (hypervisor part)** |
| System Guard Secure Launch (DRTM) | TrenchBoot (unmerged) | Missing upstream |

### 8.1 The structural gap: no hypervisor-enforced kernel integrity on bare-metal Linux

This is the one gap TGOS **cannot** close and must be honest about
([research/R3 §5.2](../research/R3-windows-platform-security-and-maa.md), [survey](../evidence/kernel-layer/survey.md), as of 2026-12-23):

- Mainline (7.4) has **no HVCI/VBS equivalent** for a self-hosting bare-metal kernel.
- **Heki** (Hypervisor-Enforced Kernel Integrity) stalled at RFC v3 (2024), not merged.
- **LVBS for Hyper-V guests** (Microsoft, RFC 2026-09-01) and **VBS/VSM on KVM "VM planes"** (RFCs since 2026-08) are
  **guest-only** and unmerged, and what is public of them does not seal a Linux guest's kernel today.
- **pKVM for x86** runs under a bare-metal Linux, but it is out of tree, for Intel only, and leaves the host kernel's code writable.
- Conclusion: an HVCI-like guarantee would need TGOS to boot on top of a small, measured hypervisor it
  cannot modify. **No upstream path exists; TGOS waits for one and plans nothing on it for 2027**
  ([D-285](decisions.md#d-285), [D-286](decisions.md#d-286)). Trials in VMs show what such a layer stops and what it does not. Of the
  kernel's own changes of its code, the turning of a switch can be checked exactly against the signed kernel file, a changed call only
  weakly, and those of the function tracer, kprobes and BPF not at all ([record](../evidence/kernel-layer/README.md)).

Consequence for the three-way split: a title whose anti-cheat *requires* HVCI (e.g. Riot Vanguard's Memory
Integrity requirement, [research/R3 §1](../research/R3-windows-platform-security-and-maa.md)) is blocked on Linux
by **publisher authorization** — the vendor must accept a Linux profile without a hypervisor-enforced integrity
layer. No amount of TGOS engineering changes that, and TGOS will not pretend otherwise.

---

## 9. Where this leaves each EAC v2 requirement

The verdict `eac_linux_v2_platform_requirements` (decision **D-009**) counts `VERDICT_CHECKS` in
[policy/checks.py](../src/tgos/policy/checks.py):

- the **12 checks** for Epic's published list: TPM-1, MB-1, MB-2, SB-1, SB-2, SB-3, K-1 to K-5 and IO-1;
- **K-6**: no parameter on the measured command line weakens the platform or, on the protected entry, takes control of the
  boot;
- **PM-2**: the runtime enforcement of Protected Gaming Mode is in force. It applies only to boots whose measured line has
  `tgos.mode=protected`, and is n/a elsewhere;
- **K-10** (since 0.1.9; decision **D-106**): the kernel (PCR 4) and the initrd
  (PCR 9) are those of a published TGOS release (`data/reference/boot-files.json`). It compares them on protected boots; elsewhere it is
  unknown, so the verdict is not met ([D-330](decisions.md#d-330), in the version after 0.1.10; n/a up to 0.1.10).

Beside it a verifier's result judges **TGOS baseline 1** (since 0.1.9, decision **D-215**,
[policy/baseline.py](../src/tgos/policy/baseline.py)): a fixed list that does not change between releases, with each
check passed on a basis the TPM binds, the attester reporting no failure of its own, and SB-4, IO-2, K-8 and PM-1 as
well. It does not change the verdict or the exit codes.

| Verdict | Meaning | Exit code of `tgos status` |
|---|---|---|
| `met` | none of them fails, is unknown or is missing, and TPM-1 passes | 0 |
| `met_on_virtual_tpm` | the same, but the TPM is virtual or, in the version after 0.1.10, used by a virtual machine (TPM-1 is a warning) | 3 |
| `not_met` | at least one fails, is **unknown** or is **missing** | 1 |

All other checks (MB-3, SB-4, K-7, K-8, K-9, IO-2, CPU-1, PM-1, VIRT-1, and since 0.1.9 K-11, the deployment in PCR 11,
[D-121](decisions.md#d-121), K-12, the kernel modules in IMA's list, [D-133](decisions.md#d-133), K-13, the security
state the initrd measured, [D-180](decisions.md#d-180), SB-5, the published fixes the boot path's GRUB build lacks,
[D-183](decisions.md#d-183), and for 0.9 TPM-2, the flaws of the TPM's firmware, [D-367](decisions.md#d-367), and K-15, the published repairs
the kernel lacks, [D-340](decisions.md#d-340)) are informational. For the version after 0.1.10 the states behind K-13 also decide K-2 to K-5, IO-1
and IO-2 ([D-219](decisions.md#d-219), E-476), and whether the initrd's guard of the memory is in decides PM-2 where it is missing
([D-345](decisions.md#d-345), E-671). K-14, the
changed local settings that the initrd counted ([D-335](decisions.md#d-335)), is informational too.

| EAC req | TGOS checks | Basis | Status on the protected boot |
|---|---|---|---|
| 1 signed kernel + modules | K-1, K-2, SB-3 (MOKs) | measured (PCR 4/7/8/14); a reported unsigned-module taint adds a failure | **[VERIFIED, virtual]** PASS |
| 2 TPM 2.0 | TPM-1 | EK cert + AK activation + quote | **[VERIFIED, virtual]** WARN (virtual TPM) |
| 3 Secure Boot, well-known keys | SB-1, SB-2, SB-3 | measured (PCR 7/14) | **[VERIFIED, virtual]** PASS |
| 4 measured boot present | MB-1, MB-2 | log replay bound to quote; boot path; IMA seal | **[VERIFIED, virtual]** PASS |
| 5 IOMMU, no passthrough | IO-1 | measured cmdline (the request) and no "DMA Protection Disabled" event in PCR 7; reported group types can add a failure | **[VERIFIED, virtual]** PASS (emulated VT-d) |
| 6 lockdown integrity at boot | K-3 | measured cmdline | **[VERIFIED, virtual]** PASS |
| 7 kexec disabled at boot | K-4 | measured cmdline | **[VERIFIED, virtual]** PASS |
| 8 BPF LSM active | K-5 | measured `lsm=` (the request) + reported active LSMs | **[VERIFIED, virtual]** PASS |
| — (TGOS, D-009) | K-6 | measured cmdline | **[VERIFIED, virtual]** PASS |
| — (TGOS, D-009) | PM-2 | local: runtime; remote: attester-reported | **[VERIFIED, virtual]** PASS |
| — (TGOS, D-106) | K-10 | measured (PCR 4 kernel, PCR 9 files, PCR 8 `initrd` command) | UNIT: PASS on the genuine VIRTUAL vectors of the 0.1.7 base and of 0.1.8 (E-211); in releases since 0.1.9 |

The results are those of TGOS 0.1.7 (E-057, [attestation](../evidence/M5/0.1.7/update-after-0.1.7-attest.json)), except K-10.

**What K-6 does and does not do.** K-6 is a reject list, not an allowlist. It knows the parameters that switch off the
IOMMU, kernel protections or CPU mitigations, replace init, open a debugger, or steer systemd on the protected entry, for
example `iommu=pt`, `nokaslr`, `mitigations=off`, `init=` and `systemd.mask=`. It reads each one the way its own parser does.
A word that TGOS has not reviewed passes. The list is in [policy/cmdline.py](../src/tgos/policy/cmdline.py); the
[requirements matrix](requirements-matrix.md) (TGOS-K-6) describes its groups and how its completeness was checked. Some
honest settings fail on purpose, and `tgos status` names the word and the command that removes it.

**What PM-2 proves.** Locally it is read as root from the running system. A remote verifier gets the same facts only from
the attester. They can add a failure, but they never prove enforcement: the verifier cannot see a masked unit in `/etc`,
a lying attester can report "ok", and for one that reports nothing (an agent before 0.1.2, for example) PM-2 is n/a and
does not stop the verdict.

**The results in the table above are virtual-TPM only.** On a physical TPM the same boot earned `met`: one PC (Intel PTT),
one start **[VERIFIED, physical]** (E-064, [record](../evidence/physical/first-start-2026-12-10.md)). All 14 counted checks pass
there, in `tgos status` and in `tgos attest` with `hardware_trust` `physical`; the verifier ran on the same PC. The check that
runs during the start said `not_met`, because PM-2 found the boot splash still running: a fault of 0.1.7, repaired in 0.1.8
(shown in a VM, VIRTUAL, E-073, and on the development PC with 0.1.8, 0.1.9 and 0.1.10, PHYSICAL, E-280, E-492, E-497; [record](../evidence/fixes/real-pc/status/README.md)); the start of 2026-12-14 showed it again ([record](../evidence/physical/start-2026-12-14.txt)). The attacks of
the security suite that need no restart were repeated there with the real TPM: 13 passed, 0 failed **[VERIFIED, physical]**
(E-067, [record](../evidence/physical/security-2026-12-11.md)). `met` at a second start was shown with 0.1.9 (E-492). Not shown yet: General mode, the
negative tests that need a restart or must run just before one (N-08a), and any other PC (AMD fTPM, a discrete TPM, an
NVIDIA card). The protocol for those tests is [physical-validation.md](physical-validation.md).

---

## 10. Related documents

- [threat-model.md](threat-model.md) — assets, adversaries, STRIDE table, residual risks.
- [attestation-protocol.md](attestation-protocol.md) — exact message formats and cryptographic bindings.
- [protected-gaming-mode.md](protected-gaming-mode.md) — every kernel parameter and its user impact.
- [requirements-matrix.md](requirements-matrix.md) — every requirement, its Linux mechanism and how to verify it.
- [physical-validation.md](physical-validation.md) — how to validate TGOS on a physical PC.
- [research-report.md](research-report.md) — the research behind the matrix.
