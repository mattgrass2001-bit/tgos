# TGOS: a brief for anti-cheat vendors and game publishers

**Draft, 2026-12-15. Not sent.** For: an anti-cheat vendor or game publisher, `[recipient: to fill in]`. From: the TGOS
project, `[sender and contact address: to fill in]`. Repository:
[github.com/mattgrass2001-bit/tgos](https://github.com/mattgrass2001-bit/tgos) (public, Apache-2.0). Each "E-" number
is a row in its [DEVELOPMENT.md](../../DEVELOPMENT.md); each "KI-" number is in [known-issues.md](../known-issues.md).
Briefs for Epic and BattlEye are next to this one.

## In short

TGOS is a Linux gaming system built on Bazzite. It asks whether a Linux PC can give an anti-cheat platform evidence of
the kind Windows anti-cheats ask for (TPM 2.0, Secure Boot, a measured boot, an IOMMU), and give it legitimately: with
real measurements, real TPMs and keys that others already trust. On one physical PC, at its first start, TGOS's own
check and its own verifier (running on the same PC) said `met` after the login, although the check during the start said
`not_met` (KI-01). Fortnite with Easy Anti-Cheat Linux v2 has run 8 online matches on that PC, two of them, short ones,
from joining to the end. It cannot give everything:
there is no counterpart of Windows' hypervisor-enforced code integrity (HVCI), and no anti-cheat kernel driver of yours
runs on Linux. We want to learn which evidence would matter to you, and which gaps you consider final.

## What TGOS does by design

- **The default boot, Protected Gaming Mode,** starts Bazzite's unchanged boot chain (Microsoft UEFI CA, Fedora's shim
  and GRUB, a kernel and out-of-tree modules signed by Universal Blue; in-tree modules carry the kernel's own build key)
  with `lockdown=integrity`, signed modules only, kexec off, the IOMMU on without passthrough (AMD's never ran on real
  hardware, KI-36), and the BPF LSM, all on the command line that the TPM measures
  ([protected-gaming-mode.md §1](../protected-gaming-mode.md#1-the-parameters)). A separate General (developer) mode
  starts without them, and the measurements tell the two apart; it has been started in lab VMs only.
- **A check with 14 counted rules** (`tgos status` on the PC, and remote attestation): Epic's published EAC Linux v2
  requirements as 12 checks, a reject list for command-line words that weaken the platform, and TGOS's own runtime
  hardening. Anything failed, unknown or missing gives `not_met`.
- **Facts outside the verdict, in 0.1.8 (released on 2026-12-15):** the TPM's type; TPM firmware and keys on public lists of
  faulty ones (versions named by AMD and Activision, ST's TPM-Fail versions, faulTPM on AMD Zen 1 to 3, ROCA keys; not
  TPM-Fail on Intel PTT); and a BIOS dated before 2025 on a chipset that its maker listed for the pre-boot DMA flaw CERT
  VU#382314 (UNIT, E-102, E-103; KI-71, KI-72).
- **TGOS never circumvents, patches or imitates an anti-cheat, never impersonates Windows, and never hides a virtual
  machine.** In remote attestation a virtual TPM never gives `met`.

## How a game can verify a TGOS PC

The PC's agent sends standard TPM artifacts to a verifier: the TPM's endorsement certificate and its chain, an attestation
key proven to live in that TPM (credential activation; from version 0.9 on also `TPM2_Certify` with one-time keys of the
verifier, which holds on a TPM with CVE-2026-6726 too), one SHA-256 quote over PCR 0 to 15 with the verifier's nonce
(and, if wanted, a game server's own), the full TCG event log, IMA's measurement list and the MOK variables. The verifier
replays the logs against the quote, reads only data bound to the measurements, classifies the TPM as physical, virtual or
untrusted from its certificate chain, and returns a signed result with an expiry
([attestation-protocol.md](../attestation-protocol.md#1-design-in-one-paragraph)). The verifier in the repository is a
development tool, not a production service, and its results say that they are not a vendor's decision. A vendor or
publisher can run its own verifier, with its own policy and trusted roots; the formats inside are standard, and the bundle
around them is TGOS's own ([§13](../attestation-protocol.md#13-how-a-commercial-vendor-could-consume-or-replace-this)).

## What has been shown, and how well

Levels: **PHYSICAL** (real hardware, evidence linked), **VIRTUAL** (a lab VM with a software TPM), **UNIT** (tests only),
**THEORETICAL** (never exercised) ([definitions](../status.md#verification-levels)).

| Result | Level | Evidence |
|---|---|---|
| Fortnite (EAC Linux v2): 8 online matches in Protected Gaming Mode, TGOS 0.1.7, each in its own EAC session, no violation, no kick; two, both in the short Blitz mode, played to the match's end. TGOS's own verdict at match time was not recorded | PHYSICAL, one PC | E-122, [record](../../evidence/physical/fortnite-2026-12-13-and-14.md) |
| At the PC's first start (2026-12-10) its TPM (Intel PTT) attested the boot: all 14 counted checks `met`, `hardware_trust: physical`. The check during that start said `not_met` (KI-01, below) | PHYSICAL, one PC, one start; the verifier ran on the same PC | E-064, [record](../../evidence/physical/first-start-2026-12-10.md) |
| Attacks on the attestation that need no restart (another TPM's keys, replayed or changed evidence, a forged result) refused with the real TPM, 13 of 13 | PHYSICAL | E-067, [record](../../evidence/physical/security-2026-12-11.md) |
| EAC through Proton in another title joined an online room for at most 33 s; BattlEye's native client in Unturned stayed connected to a server of our own for almost 15 minutes; no kick in either | PHYSICAL | E-065, [record](../../evidence/physical/games-2026-12-11.md) |
| The 0.1.7 image gives `met_on_virtual_tpm` locally and remotely; remote attestation gives it also after a signed update from 0.1.6 (the lab's registry and update key), a rollback and the roll-forward | VIRTUAL | E-057, [summary](../../evidence/M5/0.1.7/summary.txt), [vendor-submission.md §3](../vendor-submission.md#3-how-tgos-meets-each-eac-linux-v2-requirement) |

## Your published Windows requirements, and what TGOS has

| You may ask for | TGOS | Level |
|---|---|---|
| TPM 2.0, and a physical TPM | The EK chain to the TPM maker's root shows a physical TPM in remote attestation | PHYSICAL, one PC, Intel PTT only |
| Secure Boot with trusted keys only | Secure Boot on; only well-known keys for the boot chain's signatures and as MOKs | PHYSICAL, one PC |
| TPM-signed boot measurements | A quote with the replayed event log | PHYSICAL, one PC |
| IOMMU or DMA protection | The IOMMU parameters are measured; whether the hardware is active is the PC's own report | PHYSICAL for the parameters, one PC, Intel only |
| A record of drivers loaded after boot | IMA measures module loads; the verifier does not judge them | not built |
| VBS and HVCI | Nothing comparable exists upstream for bare-metal Linux | none |
| Attestation through Microsoft Azure Attestation | Not tried; its key certification is documented for Windows tools only | not tried |
| A kernel driver of yours at boot | Not possible without a Linux client from you | yours to decide |

## What is not shown, and known faults

- **One PC, one TPM type** (Intel PTT). AMD fTPM, discrete TPMs, NVIDIA cards and a second PC never ran (KI-36).
- **TGOS's check during the start said `not_met` on that PC** at every start of 0.1.7 (9 of 9): the boot splash still
  held `CAP_SYS_RAWIO` when PM-2 counted it (KI-01). Repeated after the login of the first start, the same check said
  `met`; later starts of 0.1.7 were not checked again. The fix is in 0.1.8, released on 2026-12-15. What that PC's first
  start of 0.1.8 showed is in KI-01's row of [known-issues.md](../known-issues.md).
- **What boots is not pinned.** An older kernel signed by a well-known key passes, and the initrd, `/usr` and `/etc` are
  not measured (KI-29).
- **No anti-cheat's server has been seen in a record judging a TGOS PC**, beyond letting it play (for Epic: KI-33).
- **Faults in TGOS's own check in the versions up to 0.1.7:** one critical, where an enrolled key with a crafted owner
  GUID read as the Universal Blue key (KI-47), and 19 found by an audit, two of them critical (KI-60 to KI-69). The fixes
  are in 0.1.8, released on 2026-12-15, at level UNIT; some residuals stay open (KI-62, KI-68).
- **Faults found after 0.1.8's release** that it has or may have, among them KI-116 (high, on an update path), KI-96 and
  KI-97 (medium) and KI-146 (low). Their fixes are in 0.1.9, released on 2026-12-22, at the level that
  each one's row gives ([known-issues.md](../known-issues.md)).
- **TGOS's update-signing keys** sign update images only, not the boot chain. The first two count as possibly copied, and the
  main one is a GitHub secret (KI-13, KI-14). New ones are prepared for the version after 0.1.10.

## What we ask

1. Which of the evidence above, if any, would matter to you for a Linux client or for enabling a title on Linux?
2. Which gaps do you consider final, for example HVCI or a boot-start driver, so that we stop working toward them?
3. If you use a remote attestation service today, would you accept evidence from a verifier other than it, or a converter
   into its format?
4. Is there a channel through which a distribution can report a fault it finds in its own checks that may also matter to
   yours?
