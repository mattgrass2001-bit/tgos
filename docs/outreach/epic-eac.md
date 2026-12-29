# TGOS and Easy Anti-Cheat Linux v2: a brief for Epic Games

**Draft, 2026-12-15. Not sent.** For: Epic Games, the Easy Anti-Cheat Linux v2 team. From: the TGOS project,
`[sender and contact address: to fill in]`. Repository: [github.com/mattgrass2001-bit/tgos](https://github.com/mattgrass2001-bit/tgos)
(public, Apache-2.0). Each "E-" number is a row in its [DEVELOPMENT.md](../../DEVELOPMENT.md); each "KI-" number is in
[known-issues.md](../known-issues.md). Details for every point: [vendor-submission.md](../vendor-submission.md).

## In short

TGOS is Bazzite with one structural change: **Protected Gaming Mode, which turns on every EAC Linux v2 requirement on the
measured kernel command line, is the default boot entry.** It re-signs nothing. On one physical PC with TGOS 0.1.7 in
Protected Gaming Mode, Fortnite ran 8 online matches, each in its own EAC session, with no violation and no kick; two of
them, both in the short Blitz mode, were played from joining to the match's end (PHYSICAL, E-122). We do not know what Epic's servers concluded about
that PC beyond letting it play. We ask for information that would let a distribution test itself, and we offer our
evidence and findings. We do not ask for an exception.

## What TGOS does by design

- **The boot chain is Bazzite's, unchanged:** Microsoft UEFI CA, then Fedora's shim and GRUB, then the kernel and its
  out-of-tree modules signed by Universal Blue. The installer queues only the Universal Blue key as a MOK. TGOS's own two
  keys sign update images only and are not in the boot chain ([vendor-submission.md §2](../vendor-submission.md#2-distribution-and-signing-identity)).
- **Protected Gaming Mode** carries `lockdown=integrity`, `module.sig_enforce=1`, kexec disabled, the IOMMU on without
  passthrough on Intel and AMD (AMD's IOMMU never ran on real hardware, KI-36), and the BPF LSM, all on the command line
  that GRUB measures into PCR 8 ([protected-gaming-mode.md §1](../protected-gaming-mode.md#1-the-parameters)). A second
  entry, General (developer) mode, boots the same signed system without them, and PCR 8 tells the two apart. Switching is
  always a restart. General mode has been started in lab VMs only (VIRTUAL).
- **TGOS's check** (`tgos status` locally, and an attestation agent with a development verifier) counts Epic's eight
  requirements as 12 checks, plus a reject list for command-line words that weaken the platform (K-6) and TGOS's own
  runtime hardening (PM-2). Any failed, unknown or missing check gives `not_met`. In remote attestation a virtual TPM
  never gives `met`, only `met_on_virtual_tpm`, because the verifier checks the TPM's endorsement certificate
  ([attestation-protocol.md §10](../attestation-protocol.md#10-trust-levels-and-verdict-semantics)). The local check can
  only detect the VM (KI-42). A VM that has a real TPM to itself gets `met` from the verifier in every version up to 0.1.10, even when it says that it is a VM
  (UNIT, E-690). In the version after it, only when it shows no sign of being one or leaves the signs out of its report (UNIT, KI-395). No such VM was built.
- **TGOS never circumvents, patches, wraps or imitates an anti-cheat, never hides a virtual machine, and never presents
  its verifier's result as Epic's.** Every result it signs says so.

## How a verifier can check a TGOS PC

The agent sends standard TPM artifacts: the EK certificate and chain, a restricted attestation key whose residency is
proven by credential activation (from version 0.9 on also by `TPM2_Certify` with one-time keys of the verifier, which holds on
a TPM with CVE-2026-6726 too), one SHA-256 quote over PCR 0 to 15 whose nonce comes from the verifier's challenge (and
can include a game server's own nonce or, for the version after 0.1.10, a value
[tied to one player's connection](../one-pc-one-player.md)), the full TCG event log, IMA's measurement list, and the raw MOK variables. The
development verifier replays the logs against the quote, reads only digest-bound data, and returns an Ed25519-signed
result with an expiry ([attestation-protocol.md §1](../attestation-protocol.md#1-design-in-one-paragraph)). A vendor can
point the agent at its own verifier, with its own policy and EK roots; the JSON bundle around the standard artifacts is
TGOS's own, and no converter to another format has been written
([§13](../attestation-protocol.md#13-how-a-commercial-vendor-could-consume-or-replace-this)). We will follow Epic's
evidence format if Epic publishes one.

## What has been shown, and how well

| Result | Level | Evidence |
|---|---|---|
| Fortnite (EAC Linux v2): 8 online matches on Epic's servers in Protected Gaming Mode, TGOS 0.1.7, each in its own EAC session; the game's own check said "0 requirement(s), blocked from play: no"; no violation, kick or kernel refusal logged; two whole Blitz matches (under 4 minutes each) won | PHYSICAL, one PC | E-122, [record](../../evidence/physical/fortnite-2026-12-13-and-14.md) |
| All 14 counted checks `met` at the PC's first start (2026-12-10), locally after the login and by remote attestation signed by its Intel PTT, judged `hardware_trust: physical`. The check during that start said `not_met` (KI-01, below) | PHYSICAL, one PC, one start; the verifier ran on the same PC | E-064, [record](../../evidence/physical/first-start-2026-12-10.md) |
| Epic's launcher 0.133.0: "EAC readiness checked: 0 failing" on that PC | PHYSICAL | E-065, [record](../../evidence/physical/games-2026-12-11.md) |
| 0.1.8's agent and verifier, on the same PC's Intel PTT while it still ran 0.1.7: `met`, `hardware_trust: physical`, every counted check passing; an earlier 0.1.8 candidate had refused that TPM's EK chain (KI-90, fixed before the release) | PHYSICAL, one PC; the verifier ran on the same PC | E-146, [record](../../evidence/physical/ek-rules-2026-12-15.md#candidate-4-the-same-three-pairs-once-more-e-146-physical-2026-12-15-0952-utc) |
| The launcher and TGOS's check agree in 17 of 19 lab setups with one setting changed at a time | VIRTUAL | E-068, [record](../../evidence/M7/eac/launcher-check/README.md) |
| The attacks on the attestation that need no restart (another TPM's keys, replayed, late or changed evidence, a forged result) are refused with the real TPM, 13 of 13 | PHYSICAL | E-067, [record](../../evidence/physical/security-2026-12-11.md) |
| The 0.1.7 image gives `met_on_virtual_tpm` locally and remotely; remote attestation gives it also after a signed update from 0.1.6 (the lab's registry and update key), a rollback and the roll-forward | VIRTUAL | E-057, [summary](../../evidence/M5/0.1.7/summary.txt), [vendor-submission.md §3](../vendor-submission.md#3-how-tgos-meets-each-eac-linux-v2-requirement) |

## What is not shown, and known faults

- **One PC, one TPM type.** Only Intel PTT on one desktop. AMD fTPM, discrete TPMs, NVIDIA cards and any second PC never
  ran (KI-36).
- **TGOS's own verdict at match time is not recorded.** At both Fortnite starts the start-time check said `not_met`.
  The saved result of 2026-12-14 shows why: only PM-2 failed, because the boot splash still held `CAP_SYS_RAWIO` when it
  was counted (KI-01); of 2026-12-13 only the verdict line is left. This check said `not_met` at every start of 0.1.7 on
  that PC (9 of 9) and was not repeated during the sessions. The fix is in 0.1.8, released on 2026-12-15 (VIRTUAL and
  UNIT in the lab). What that PC's first start of 0.1.8 showed is in KI-01's row of [known-issues.md](../known-issues.md).
- **What Epic's service and servers check is unknown to us** (KI-33). In the lab, the launcher found nothing missing with
  a MOK enrolled that is on nobody's list, which TGOS's SB-3 refuses (VIRTUAL, E-068).
- **What boots is not pinned** in 0.1.8. An older kernel signed by a well-known key passes, and the initrd, `/usr` and `/etc` are
  not measured (KI-29; since 0.1.9, released on 2026-12-22, a TGOS protected boot needs the kernel and the initrd of a published
  release (K-10, UNIT), and `/usr` and `/etc` are still not counted). Loaded modules are measured by IMA and not
  counted in the verdict.
- **A critical fault in the released versions 0.1.5 to 0.1.7:** a MOK whose owner GUID was chosen as a DER header read as
  the Universal Blue key in TGOS's own checks (KI-47; UNIT through the real verifier; that a real shim and MokManager keep
  such a GUID is THEORETICAL). Enrolling one needs the MOK password and a person at the next start. An audit then found
  19 more faults in TGOS's checks and verifier, two of them critical (KI-60 to KI-69). The fixes are in 0.1.8, released
  on 2026-12-15, at level UNIT; some residuals stay open (KI-62, KI-68). These are faults of TGOS's own check, not of EAC.
- **Faults found after 0.1.8's release** that it has or may have, among them KI-116 (high, on an update path), KI-96 and
  KI-97 (medium) and KI-146 (low). Their fixes are in 0.1.9, released on 2026-12-22, at the level that
  each one's row gives ([known-issues.md](../known-issues.md)).
- **Updates can drop parameters** on the `rpm-ostree` path, which the PC above uses (KI-08; a fix is in 0.1.8, UNIT).
- **TGOS's update-signing keys** sign update images only, not the boot chain. The first two count as possibly copied, and the
  main one is a GitHub secret (KI-13, KI-14). New ones are prepared for the version after 0.1.10.
- **Faults outside the checks** are in [known-issues.md](../known-issues.md), for example a desktop crash that ended one
  Fortnite session in the lobby (KI-82), not a fault of the anti-cheat.

## What we ask of Epic

1. **Keys for a derived image.** TGOS reuses Universal Blue's signed kernel and modules unchanged. Does the Universal
   Blue entry on your list cover a Bazzite-derived image, or do you identify distributions by more than keys?
2. **A self-test.** A published evidence profile or conformance test (PCR selection, accepted event types, how the
   protected command line is found, EK roots, SBAT and dbx minimums) would let a distribution catch a regression before
   players do. Could a distribution see, for its own test PCs, what your server concluded?
3. **The system service.** In 8 Fortnite matches in Protected Gaming Mode the service logged no error. Does it need any
   capability, path or policy that a hardened system might remove?
4. **Handhelds, extra parameters, revocation.** How is a handheld identified for the IOMMU exemption? Which extra
   command-line parameters make v2 refuse a boot? How would you treat a vulnerable but validly signed kernel?
5. **Findings for any verifier.** Our reviews found ways to make a TPM-based verifier accept a boot it should not
   ([vendor-submission.md §6](../vendor-submission.md#6-findings-that-may-matter-to-any-linux-attestation-verifier)).
   We do not know how your verifier works and do not suggest it has these flaws. Is there a channel for such reports?
