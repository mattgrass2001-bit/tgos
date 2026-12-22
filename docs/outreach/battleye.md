# TGOS and BattlEye: a brief for BattlEye and the publishers of BattlEye titles

**Draft, 2026-12-15. Not sent.** For: BattlEye Innovations, and the publishers of BattlEye titles that are not open on
Linux. From: the TGOS project, `[sender and contact address: to fill in]`. Repository:
[github.com/mattgrass2001-bit/tgos](https://github.com/mattgrass2001-bit/tgos) (public, Apache-2.0). Each "E-" number
is a row in its [DEVELOPMENT.md](../../DEVELOPMENT.md); each "KI-" number is in [known-issues.md](../known-issues.md).

## In short

TGOS is a Linux gaming system built on Bazzite. Its default boot, Protected Gaming Mode, turns on kernel protections that
a TPM measures and that a remote verifier can check: Secure Boot with well-known keys only, signed modules only, kernel
lockdown, kexec off, the IOMMU on. BattlEye runs on Linux in user space and only for titles whose developer asked for it,
and it publishes no platform requirements for Linux. Some publishers have named cheating from Linux as their reason for
not offering a title there (press reports, for example about Rust and FOR HONOR, two Easy Anti-Cheat titles); for the
BattlEye titles that are not open on Linux, our sources give no stated reason. We offer evidence about the platform, so
that such a decision can rest on more than the name "Linux". The decision stays with BattlEye and the publishers; we do not ask for an exception.

## What TGOS does by design

- **A measured, locked-down default boot.** The boot chain is Bazzite's, unchanged: Microsoft UEFI CA, Fedora's shim and
  GRUB, the kernel and its out-of-tree modules signed by Universal Blue (in-tree modules carry the kernel's own build key,
  which the signed kernel contains). Protected Gaming Mode puts `lockdown=integrity`, `module.sig_enforce=1`, kexec off,
  the IOMMU on without passthrough (AMD's never ran on real hardware, KI-36) and the BPF LSM on the command line that GRUB
  measures into PCR 8 ([protected-gaming-mode.md §1](../protected-gaming-mode.md#1-the-parameters)). A General
  (developer) mode without them is a separate entry, and PCR 8 tells the two apart; it has been started in lab VMs only.
- **The Linux counterparts of what BattlEye refuses on Windows** (test-signing, kernel debugging, a modified kernel;
  `BE-2` in the [requirements matrix](../requirements-matrix.md)): only well-known keys for the boot chain's signatures
  and as MOKs, only signed modules, lockdown `integrity`, which also blocks the kernel-tampering paths, and a reject list for command-line
  words that weaken the platform.
- **An attestation any party can check:** a TPM quote with a nonce from the verifier (a game server's own nonce can be
  added), the EK certificate chain, the full event log and IMA's list, replayed by a verifier that returns a signed result
  ([attestation-protocol.md §1](../attestation-protocol.md#1-design-in-one-paragraph)). TGOS's verifier is a development
  tool; a vendor or publisher could run its own with its own policy
  ([§13](../attestation-protocol.md#13-how-a-commercial-vendor-could-consume-or-replace-this)). In remote attestation a
  virtual TPM never gives `met`.
- **TGOS never patches, wraps or imitates an anti-cheat, and never hides a virtual machine.**

## What has been shown, and how well

| Result | Level | Evidence |
|---|---|---|
| BattlEye's native Linux client in Unturned connected to a server of our own for 14 min 45 s in Protected Gaming Mode, with no kick; nobody played | PHYSICAL, one PC | E-065, [record](../../evidence/physical/games-2026-12-11.md) |
| Lockdown and signed modules only (the counterparts of `BE-2`) hold on that PC, and at its first start (2026-12-10) its TPM attested the boot: all 14 counted checks `met`, `hardware_trust: physical`. The check during that start said `not_met` (KI-01, below) | PHYSICAL, one PC, one start; the verifier ran on the same PC | E-064, [record](../../evidence/physical/first-start-2026-12-10.md) |
| Fortnite ran 8 online matches through its Easy Anti-Cheat Linux v2 path (not BattlEye) in Protected Gaming Mode, with no violation and no kick; two, both in the short Blitz mode, were played to the end. TGOS's own verdict at match time was not recorded | PHYSICAL, one PC | E-122, [record](../../evidence/physical/fortnite-2026-12-13-and-14.md) |
| Proton's own needs (user namespaces, `/dev/ntsync`, Wine's memory access under Yama `ptrace_scope=1`, Direct3D 9 to 12) hold in Protected Gaming Mode | VIRTUAL, software rendering | [game matrix](../game-compatibility-matrix.md#requirement-profiles) |

## What is not shown, and known faults

- **The Proton BattlEye Runtime has never run on TGOS**, and no BattlEye title was played under Proton. The Unturned run
  shows a connection, not a match.
- **One PC, one TPM type** (Intel PTT). AMD fTPM, discrete TPMs, NVIDIA cards and a second PC never ran (KI-36).
- **TGOS's check during the start said `not_met` on that PC** at every start of 0.1.7 (9 of 9): the boot splash still
  held `CAP_SYS_RAWIO` when PM-2 counted it (KI-01). Repeated after the login of the first start, the same check said
  `met`; later starts of 0.1.7 were not checked again. The fix is in 0.1.8, released on 2026-12-15. What that PC's first
  start of 0.1.8 showed is in KI-01's row of [known-issues.md](../known-issues.md).
- **No deny-list for vulnerable but validly signed kernels or modules** (the counterpart of `BE-3`): TGOS accepts an older
  kernel that a well-known key signed (KI-29), and IMA measures module loads that the verifier does not judge.
- **No hypervisor-enforced kernel integrity** like Windows' HVCI. Bare-metal Linux has nothing like it upstream.
- **Faults in TGOS's own check in the versions up to 0.1.7:** one critical, where an enrolled key with a crafted owner
  GUID read as the Universal Blue key (KI-47), and 19 found by an audit, two of them critical (KI-60 to KI-69). The fixes
  are in 0.1.8, released on 2026-12-15, at level UNIT; some residuals stay open (KI-62, KI-68).
- **Faults found after 0.1.8's release** that it has or may have, among them KI-116 (high, on an update path), KI-96 and
  KI-97 (medium) and KI-146 (low). Their fixes are in 0.1.9, released on 2026-12-22, at the level that
  each one's row gives ([known-issues.md](../known-issues.md)).

## What we ask

1. **Of BattlEye:** is platform evidence of this kind (a TPM-attested boot with lockdown, signed modules and the IOMMU on)
   something BattlEye would consider, or advise publishers to consider, when a title is enabled on Linux? If so, which
   properties would matter, and in which form?
2. **Of BattlEye:** would a public deny-list of vulnerable signed Linux kernels and modules be useful to you, and would you
   contribute to or consume one? It is the next item TGOS plans for this gap (`TGOS-REV-1`).
3. **Of BattlEye:** is anything in Protected Gaming Mode known to break the Proton BattlEye Runtime (lockdown
   `integrity`, `CAP_SYS_RAWIO` removed from the bounding set early in the boot, Yama `ptrace_scope=1`)? We will test a title that
   has the runtime enabled and report what we find.
4. **Of a publisher** whose BattlEye title is not open on Linux (for example Destiny 2, Escape from Tarkov, GTA Online,
   Marathon or Rainbow Six Siege X, as listed in our [game matrix](../game-compatibility-matrix.md#pending-publisher-authorization)):
   what would you need to see from a Linux platform before you ask BattlEye or Valve to enable it? We can provide the
   evidence above and answer questions about it.
