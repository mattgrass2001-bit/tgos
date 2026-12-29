# TGOS: technical submission to anti-cheat vendors (distribution maintainer)

**To:** Epic Games, Easy Anti-Cheat Linux v2 team (linux-gaming@epicgames.com). Sections 8 and 9 address
BattlEye, Valve, Activision (RICOCHET), Riot, FACEIT and EA.
**From:** the TGOS project, a development-stage distribution derived from Bazzite (Universal Blue).
**Date:** 2026-12-11, for TGOS 0.1.7 (§9 brought up to date on 2026-12-15). **Status of this document:** a draft, to
be reviewed before it is sent. Nothing has been sent to any vendor, and no vendor has accepted or reviewed TGOS. Short
briefs for Epic, BattlEye and other vendors, dated 2026-12-15, are in [outreach/](outreach/README.md); this document is
their technical annex.
**Links** point to files in the TGOS repository, and "E-0xx" is a row in its [DEVELOPMENT.md](../DEVELOPMENT.md). The
repository has been public since 2026-12-10 ([github.com/mattgrass2001-bit/tgos](https://github.com/mattgrass2001-bit/tgos)) and is under the Apache License 2.0 since 2026-12-15.

> **What this submission claims, and what it does not.** TGOS has met every published EAC Linux v2 platform
> requirement **in a lab on virtual hardware** (QEMU/KVM, OVMF Secure Boot, swtpm vTPM, emulated IOMMU) **and in the first
> start of one physical PC** ([record](../evidence/physical/first-start-2026-12-10.md), E-064), as
> judged by TGOS's own development verifier. On a virtual TPM that verifier never says more than
> `met_on_virtual_tpm`. For the physical PC it said `met`, but it ran on that same PC, and the status check that TGOS
> runs during the start had said `not_met` (§9: a fault of 0.1.7, repaired in 0.1.8, shown in a virtual machine
> (VIRTUAL), and since then on the development PC with 0.1.8, 0.1.9 and 0.1.10, PHYSICAL, E-280, E-492, E-497). Nothing here is an Epic decision. TGOS does not circumvent,
> patch, wrap or imitate any anti-cheat component, and it never conceals virtualization.

## 1. Summary

**What TGOS is.** TGOS is Bazzite (bootc/ostree image) with one structural change: **Protected Gaming Mode is the
default boot.**
- The default entry carries every kernel parameter EAC v2 asks for, on the GRUB-measured command line (PCR 8).
  The set is a strict superset of the four parameters Epic's player guide gives for Bazzite.
- A separate **General (developer) mode** entry boots the same signed system without them. It is identifiable in
  the measurements by its command line and the `tgos.mode=` marker.

**No new signing keys in the boot chain.** The boot chain is byte-for-byte Bazzite's:
- Microsoft UEFI CA → Fedora shim 16.1 → Fedora-signed GRUB;
- kernel `7.3.6-ogc4.1.fc45` (0.1.8; 0.1.7 had `7.3.5-ogc3.1.fc45`) and its out-of-tree modules signed by Universal Blue (SPKI SHA-256
  `d4a2d02f646009ad…`), which is the only MOK the user enrolls. The in-tree modules are signed with the kernel's own
  build key, whose certificate is inside the signed kernel.

Since 0.1.6 TGOS has two keys of its own, a main key and a spare. They are for update images only and are not in the
boot chain (§2).

**What we ask** (detail in §7):
1. confirm that a Bazzite-derived image that reuses Universal Blue's signed kernel is covered by the Universal Blue
   entry on the well-known list;
2. publish enough of the v2 evidence format, or a conformance test, for a distribution to self-test;
3. state what the anti-cheat system service needs from the OS;
4. define how handhelds are identified for the IOMMU exemption, and how extra kernel parameters and vulnerable signed
   kernels are treated;
5. review the verifier-design findings in §6, which may matter to any attestation verifier.

## 2. Distribution and signing identity

| Stage | Artifact | Signed by | Well-known? |
|---|---|---|---|
| Firmware → first stage | `shimx64.efi` 16.1-7 (Fedora 45), Authenticode SHA-256 `9d5c8223…357821f` | Microsoft UEFI CA 2011 and 2023 | yes (Epic list: Microsoft UEFI CA) |
| shim → GRUB | `grubx64.efi` (Fedora grub2 2.12) | Fedora Secure Boot CA (shim vendor certificate) | yes |
| GRUB → kernel | `vmlinuz-7.3.6-ogc4.1.fc45.x86_64` (Bazzite; 0.1.7: `vmlinuz-7.3.5-ogc3.1.fc45.x86_64`) | Universal Blue (MOK) | yes (Epic list: Universal Blue) |
| kernel → modules | in-tree modules + Universal Blue akmods (e.g. NVIDIA in Bazzite's NVIDIA variant) | out-of-tree: Universal Blue; in-tree: the kernel's build key | Universal Blue: yes. The build key is not on a list; it is trusted because the signed kernel contains it |
| MOK list | Universal Blue key only, queued by the installer and confirmed by the user in MokManager. shim also lists its own Fedora certificate in `MokListRT` | n/a | yes |

The base is pinned by digest:
`ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f` (Bazzite
45.20261207; 0.1.7 used `sha256:b0c3d992…`, 45.20261125). Since 0.1.9 the image build makes TGOS's own initramfs
(D-115) and leaves it out of the comparison that follows; kernel, modules, shim and GRUB stay the base's. The image build
hashes every file of the boot payload (kernel, initramfs, modules, EFI binaries) before
and after TGOS's changes and fails if anything differs ([0.1.7 build
log](../evidence/M4/0.1.7/desktop/image-build.txt): `boot path digest before=c04e053a… after=c04e053a…`). It also
refuses a shim or GRUB build that is not in TGOS's reference lists
([check](../evidence/M4/0.1.7/desktop/boot-path-refcheck.txt)).

A system installed from the ISO of 0.1.6 or 0.1.7 is set to take its updates from GitHub's registry:
`ghcr.io/mattgrass2001-bit/tgos:stable` (the NVIDIA image is `tgos-nvidia:stable`). The installer writes that address
([log of the unattended lab installation of 0.1.7](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)).
- **Rule and keys.** The image ships one signature rule in `/etc/containers/policy.json` for the whole namespace
  `ghcr.io/mattgrass2001-bit`, with two public keys, a main key and a spare
  ([rule on an installed system](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). A service puts the rule back at every
  start, and since 0.1.9 (UNIT only) also the two key files. These are TGOS's own keys, for update images only. They are not in the boot chain, which is unchanged.
- **What gets signed.** The workflow on GitHub builds both images of a version again and signs them only if their
  digests equal those that the lab recorded after its release run had passed every step
  ([release/tested-images.json](../release/tested-images.json)). GitHub's builds of the 0.1.6 and 0.1.7 sources had
  these digests (§10). On 2026-12-10 its run for the tag `v0.1.6` signed both images as `0.1.6`. The job's own check
  accepted them with the keys that 0.1.6 ships and refused another key
  ([lines from GitHub's job logs](../evidence/M4/0.1.6/github-publish.txt)). Later that day its run for the tag
  `v0.1.7` signed both images as `0.1.7`. Its check accepted them as a PC with 0.1.7 and a PC with 0.1.6 would, and
  refused another key ([lines from GitHub's job logs](../evidence/M4/0.1.7/github-publish.txt)). The first run for
  that tag had failed safely: a fault in the workflow put both images at the developer address, so the sign job found
  nothing at the address of the tested versions and refused, and nothing was signed. The fault was fixed, and the tag
  was moved to a commit that changes nothing in the images (same record). Lab VMs have loaded the desktop images of
  0.1.6 and 0.1.7 and the NVIDIA image of 0.1.7 from GitHub (below). The
  builds of the developer branch are the exception: they are signed with the same key before any test, under
  repositories of their own (`tgos-dev`, `tgos-nvidia-dev`). A signature counts only for the repository it names, so a
  PC that follows `tgos:stable` does not accept them. A test of the publishing scripts with the real skopeo, test
  images and test keys, against a throw-away registry, shows it: a developer build copied to the address of the tested
  versions was refused there ([log](../evidence/M4/0.1.7/github-scripts.txt)). A PC that follows the developer address
  accepts them. Since 0.1.7 the helper makes a PC follow them after a warning (`ujust tgos-updates dev`;
  [test of the helper](../evidence/M4/0.1.7/helper.txt), scenario `dev`, with test images).
- **Shown first, in the lab (virtual) and without GitHub.** With the lab's own registry and key: an unsigned image and
  an image signed with another key were refused as updates by a VM that still ran 0.1.5, after the test had installed a
  signature rule for the lab registry ([judgment](../evidence/M5/0.1.6/judged-negative.txt),
  [log](../evidence/M5/0.1.6/update-0.1.5-to-0.1.6.txt)). The signed update from 0.1.5 to 0.1.6 was accepted, and the
  rule that 0.1.6 ships was in place after it (same log). The scripts that sign and publish ran with the real skopeo
  against a throw-away registry, with test images and test keys ([log](../evidence/M4/0.1.6/github-scripts.txt)).
  The release test of 0.1.7 did the same from 0.1.6: both refusals, then the signed update, a rollback and the
  roll-forward ([judgment](../evidence/M5/0.1.7/judged-negative.txt),
  [log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)).
- **A real update from GitHub's registry, in the lab (virtual).** On the morning of 2026-12-10 the
  packages on GitHub's registry were made public. A manual run on GitHub then set `stable` to 0.1.6 for both images, but only
  after it had checked each image like a PC: readable without a login, the digest that passed the release test, and a
  signature accepted with the keys of 0.1.6 ([lines from GitHub's job logs](../evidence/M4/0.1.6/github-publish.txt),
  last section). A lab VM with 0.1.5, installed from its unattended lab ISO, was then switched once to
  `ghcr.io/mattgrass2001-bit/tgos:stable` and loaded 0.1.6 from GitHub (`sha256:6f0df29a…`, the image that passed the
  release test). 0.1.5 does not know TGOS's key, so this one download was protected by HTTPS only (§9). After the
  restart 0.1.6 ran with the rule that it ships in force, and the local verdict was `met_on_virtual_tpm`. Bazzite's
  updater service, started by hand, asked GitHub, found nothing new, and its own `bootc upgrade` accepted the image
  under the rule. A signature that matches no key of the PC was refused
  ("cryptographic signature verification failed"; for this test, the PC's two public keys were replaced by another key),
  and nothing waited for the next start. 30 checks passed ([log](../evidence/M5/0.1.6/github-update.txt), E-056). This
  used GitHub's real registry, signature and keys, but in a VM, and the commands were given over ssh as root, not by a
  person in the desktop. Afterward automated input ([what that means](overview.md#method), no human tester) used the desktop of
  another VM with mouse and keyboard: the one in which the delivered ISO of 0.1.6 had been installed by hand (§3). There
  `ujust tgos-updates hold` made the PC follow `ghcr.io/mattgrass2001-bit/tgos:0.1.6`, and the plain
  `ujust tgos-updates` made it follow `stable` again; each asked for the password in the desktop's password window.
  In Bazzite's updater app, "Start update" asked for no password. The app then asked GitHub for `tgos:stable`, found
  nothing new (there was no version after 0.1.6 yet) and ended with exit code 0
  ([record](../evidence/M5/0.1.6/by-hand-public/README.md), E-056).
- **A new version that an installed PC found by itself, in the lab (virtual).** At 11:23 CST the same day a manual run
  on GitHub set `stable` to 0.1.7 for both images, after the same checks like a PC; the signature had to be accepted
  with the keys of 0.1.7 and with those of 0.1.6
  ([lines from GitHub's job logs](../evidence/M4/0.1.7/github-publish.txt), last section). A lab VM with 0.1.6,
  installed from its unattended lab ISO ([log](../evidence/M5/0.1.7/github-update/tgos-iso-install.txt)), already
  followed `ghcr.io/mattgrass2001-bit/tgos:stable` under the rule. Nobody switched it. Only its daily update service
  ran: `uupd.service`, which `uupd.timer` starts every day at 04:00. The test started it at once instead, over ssh as
  root. It found 0.1.7, loaded it from GitHub under the rule (about 1.4 MB were new) and ended without an error.
  After the restart 0.1.7 ran (`sha256:2f3b5121…`, the image that passed the release test) and followed `stable` with
  the rule in force, and the local verdict was `met_on_virtual_tpm`. As with 0.1.6, `hold` asked and worked, a
  signature that matches no key of the PC was refused, and Bazzite's updater, started by hand, found nothing newer.
  33 checks passed ([log](../evidence/M5/0.1.7/github-update.txt), E-059). This is the first new version that an
  installed PC found by itself. It used GitHub's real registry, signature and keys, but in a VM, and nobody used the
  desktop.
- **The NVIDIA image from GitHub, in the lab (virtual).** On the same VM, now on 0.1.7, `ujust tgos-updates nvidia`
  (over ssh as root) loaded `ghcr.io/mattgrass2001-bit/tgos-nvidia:stable` from GitHub (2.0 GB) under the rule. After
  the restart the NVIDIA-open image of 0.1.7 ran with the tested digest (`sha256:aa0e9781…`) and followed its address
  under the rule. Its five NVIDIA modules are signed by Universal Blue, and the kernel accepted the driver's signature
  in Protected Gaming Mode. The VM has no NVIDIA card, so the driver stopped with "No such device", and systemd
  reported the state "degraded". The verdict was `met_on_virtual_tpm` locally and remotely. Then
  `ujust tgos-updates desktop` brought the desktop image back. 17 checks passed
  ([log](../evidence/M5/0.1.7/github-nvidia.txt), E-059).
- **Not shown yet:** a version taken back on GitHub; an NVIDIA card; a change of version on a physical PC. There the
  updater app's "Start update" ([record](../evidence/physical/first-start-2026-12-10.md), E-064) and the daily update,
  started by its timer ([log](../evidence/physical/first-start-2026-12-10/update-by-timer.txt), E-069), have only asked GitHub
  under the signature rule and found the version that already ran. [DEVELOPMENT.md](../DEVELOPMENT.md) section 5a
  says where it stands.
- **Not attested.** The PC checks the signature when it loads an update. A verifier does not see that check and still
  cannot tell which image ran (§5.1). The limits of the update path are in §9.

## 3. How TGOS meets each EAC Linux v2 requirement

The check IDs are TGOS's ([src/tgos/policy/checks.py](../src/tgos/policy/checks.py)). In remote attestation every row
below is decided from **TPM-bound evidence**: the EK certificate and credential activation, the quote, and the event
log that replays to it. What the attesting machine reports about its running state can add a failure and is never
enough for a pass. Rows 5 and 8 prove the measured *request* only: the state of the IOMMU hardware and the kernel
option `CONFIG_BPF_LSM` are not measured, and both checks say so in their result (basis
`measured+attester-reported`; threat-model R14). Since 0.1.9 TGOS's initrd also measures the states
into PCR 11 and K-13 shows them, not counted (D-180, E-377, UNIT; measured in lab VMs and on the development PC, judged in VMs only). From the version
after 0.1.10 on, rows 5 and 8 and the checks K-2 to K-4 take the measured states: one that contradicts the request fails the check whatever the
machine reports, and one that meets it makes the basis `measured` (D-219, E-476, UNIT).

| # | Requirement | TGOS mechanism | Where it is measured | Check | Lab result (virtual) |
|---|---|---|---|---|---|
| 1 | Kernel and modules signed with well-known keys | Unchanged Bazzite kernel and modules; `module.sig_enforce=1` + `lockdown=integrity` | PCR 7 authority events (`db`, `MokListRT`); PCR 4 Authenticode digests and order (listed shim, listed GRUB build, one kernel); PCR 8 parameters | K-1, K-2 (the keys: SB-2, SB-3) | PASS |
| 2 | TPM 2.0 | EK certificate chain classified physical / virtual / untrusted; AK residency by MakeCredential / ActivateCredential, for 0.9 also by TPM2_Certify with one-time keys, which holds on a TPM with CVE-2026-6726 ([D-365](decisions.md#d-365)) | EK cert NV index, credential activation, for 0.9 the key proof | TPM-1 | WARN = virtual (by design) |
| 3 | Secure Boot, only well-known keys | Factory keys; installer queues only the Universal Blue MOK | PCR 7 (`SecureBoot`, PK/KEK/db/dbx, authorities), PCR 14 (`MokList*`) | SB-1, SB-2, SB-3 | PASS |
| 4 | Measured boot | Firmware TCG log + shim + GRUB `tpm` module; IMA boot_aggregate seals PCR 0-9 | PCR 0-9, 14; PCR 10 (IMA) | MB-1, MB-2 | PASS |
| 5 | IOMMU on, no passthrough (non-handheld) | `intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma` | PCR 8 (parameters); PCR 7 (a firmware `DMA Protection Disabled` event fails IO-1) | IO-1 (IO-2 strict) | PASS |
| 6 | `lockdown=integrity` explicit at boot | on the measured command line (Bazzite's kernel has no automatic lockdown under Secure Boot) | PCR 8 | K-3 | PASS |
| 7 | kexec explicitly disabled at boot | `sysctl.kernel.kexec_load_disabled=1` | PCR 8 | K-4 | PASS |
| 8 | BPF LSM active | `lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe` (the kernel's own `CONFIG_LSM` plus lockdown, generated at build time) | PCR 8 (the request; `CONFIG_BPF_LSM` is not measured) | K-5 | PASS |
| FAQ | Every MOK well-known; custom keys in db | MOK hygiene check at every boot (`tgos-mok-check`); SB-3 binds the uploaded `MokListRT` to PCR 14 | PCR 14 | SB-3 | PASS |

The verdict `eac_linux_v2_platform_requirements` is stricter than this table. It counts the twelve checks above (IO-2
is informational) and two more (since 0.1.9 three):
- **K-6:** the measured command line carries no parameter known to weaken the platform or to take over the boot, such
  as `init=`, a kernel debugger, `mitigations=off` or `microcode.amd_sha_check=off`. K-6 is a reject list: a word TGOS
  has not reviewed passes (§6, finding 9).
- **PM-2**, on TGOS protected boots only: Protected Gaming Mode's runtime enforcement is in force. A remote verifier has
  only the attester's word for it. PM-2 can add a failure; it never proves enforcement. An attester that reports
  nothing about it gets `n/a`, which does not fail.
- **K-10**, since 0.1.9 and on TGOS protected boots only: the kernel and the initrd are those of a published
  TGOS release (D-106). In the version after 0.1.10 a boot without TGOS's mark is `not_met` (D-330).

Any other missing or unknown result in a counted check means `not_met`.

Lab evidence for the 0.1.7 image (all virtual, E-057):
- Protected entry: `met_on_virtual_tpm` locally and remotely, also after an unattended installation from the lab ISO,
  including the MokManager confirmation ([log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). Remote attestation gave
  the same result after the signed update from 0.1.6, after a rollback to 0.1.6 and after the roll-forward
  ([summary](../evidence/M5/0.1.7/summary.txt), [judgment](../evidence/M5/0.1.7/judged-update.txt),
  [signed result](../evidence/M5/0.1.7/update-after-0.1.7-attest.json)). That update came from the lab's registry and
  was signed with the lab's key (§2).
- Security suite: 35 tests. The 30 that can run in the lab pass, and each attestation attack is caught by a named check
  or refused ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). Five cannot run there: a real DMA device, an
  attack on a TPM's bus, a physical TPM's certificate, non-conforming vendor firmware, and a live relay to another
  machine. A relay is a known limit of TPM attestation, not only a missing test (§5.1).
- The General entry of the same image fails the requirements it drops (K-2, K-3, K-4 and IO-1 remotely).
- The delivered installer ISO of 0.1.5, used with mouse and keyboard by automated input, on an encrypted
  disk: `met_on_virtual_tpm` locally ([record](../evidence/M5/0.1.5/by-hand/README.md)). The delivered ISO of 0.1.6 was
  installed and used the same way, with the same result (E-055, [record](../evidence/M5/0.1.6/by-hand/README.md)).
  The installer ISO of 0.1.7 is built the same way. In the lab it was not installed by hand; a person did that
  on a physical PC (§9).
- An update that failed its health check at four starts was replaced by the old version without a person
  ([log](../evidence/M5/0.1.7/fallback.txt)).
- Bazzite's own EAC Linux v2 check, `ujust check-anticheat`, which this project did not write, passed 10 of 10 on the
  0.1.4 image (E-051, [picture](../evidence/M5/0.1.4/by-hand/23-bazzite-check-anticheat-10-of-10.png)). It does not say
  that the TPM is virtual, and it is not a decision of Epic.

## 4. Boot modes and transitions

- **Separate entries, measured difference.** Protected and General entries share the kernel, initramfs and
  signatures; only the command line differs. PCR 8 therefore tells them apart without any key, which is the
  separation Epic's FAQ allows.
- **No in-place transition.** `kexec_load_disabled=1` is one-way and on the measured line. A kexec'd kernel would
  still show the original boot's PCR 8 (security suite, test N-06). Switching modes is always a reboot (`tgos mode
  protected|general --reboot`, polkit-authorized).
- **Updates keep the configuration.** The parameters ship inside the image (`/usr/lib/bootc/kargs.d`), so every
  update and every rollback deployment carries them. General entries are regenerated for each TGOS deployment.

## 5. Evidence TGOS can provide to a verifier

TGOS includes an attester and a development verifier, both with source in this repository
([attestation-protocol.md](attestation-protocol.md)). The attester sends:
- the RSA EK's public key and certificate (NV `0x01C00002`, or the TPM vendor's web service if the TPM stores none), plus
  manufacturer chains stored in NV `0x01C00100+`, e.g. Intel PTT's on-die CA chain;
- a restricted RSA-2048 AK;
- a SHA-256 quote over PCR 0-15 (the policy reads PCR 0-10 and 14). The nonce is derived from a MakeCredential secret
  and an optional relying-party challenge, so a game server can bind a result to its own nonce. For the version after 0.1.10 it
  can bind the result to one player's TLS connection instead ([one-pc-one-player.md](one-pc-one-player.md));
- the full TCG event log and IMA's runtime measurement list;
- the raw `MokListRT`, `MokListXRT`, `MokListTrustedRT` and `SbatLevelRT` variables;
- facts about the running system, which the result labels as attester-reported;
- since 0.1.9, the PCR 11 records of systemd's measurement log (D-121);
- for 0.9, the TPM's own statement that the AK is in it, certified with three one-time keys of the verifier. A vendor's verifier needs such a step
  too, because since CVE-2026-6726 (August 2026) ActivateCredential alone does not show it on every TPM ([D-365](decisions.md#d-365)).

Results are Ed25519-signed, carry `expires_at`, and are authenticated against a pinned verifier key. The verifier is a
development tool, not a production service: it keeps every appraised evidence body on disk (since 0.1.9 within a size
limit, 1 GiB by default, removing the oldest; D-108), has no CPU limit per
client address, and two client addresses together can occupy all its connections (threat-model §4.5).

Three results about this evidence are physical, all from one PC. The first is EK provenance. On the development host, under Windows, the RSA and ECC EK certificates
of an Intel PTT were read and chain through Intel's on-die CA to the Intel ODCA roots in Microsoft's signed
`TrustedTpm.cab` package ([evidence](../evidence/physical/intel-ptt-ek-chain.md)). The second is the firmware's log: TGOS's replay of the log of a
Windows start equals the TPM's values in PCR 0 to 14 ([evidence](../evidence/physical/windows-precheck.md), E-053). The third is TGOS itself: in the one
start of 0.1.7 on that PC, the verifier, with only the TPM makers' roots and `--require-physical`, judged the PC's attestation `met`, with
`hardware_trust: physical` ([record](../evidence/physical/first-start-2026-12-10.md), E-064). The verifier ran on that PC too, so this shows the path
from the TPM to the verdict, not a judgment by a separate machine (§9). TGOS will align its evidence format with Epic's if Epic publishes it.

### 5.1 What this evidence does not prove

- **Which kernel and initrd ran.** Their digests are in the log but are compared with no reference value. An older
  kernel that a well-known key signed is accepted, with its known vulnerabilities, and so is a changed initrd
  (threat-model R10). Since 0.1.9, K-10 compares both with the published releases' on TGOS protected boots (UNIT on VIRTUAL
  vectors, E-211); an older release's files still pass.
- **Which operating system image ran.** `ostree=` and the verity parameters that select a deployment are not judged, and
  `/usr` and `/etc` are not measured. Since 0.1.9, K-11 reads from PCR 11 which deployment the initrd mounted; it is shown,
  not counted, and no release's deployment is listed yet (D-121).
- **What an administrator changed in the settings.** Up to 0.1.10 nothing in the evidence comes from `/etc` or `/var`. From the version after 0.1.10 the initrd
  measures how many services, drop-ins, start links, library settings and others differ from the version's own, as twelve numbers without names (K-14, D-335, E-650; shown,
  not counted). It does not say what a change does, and it proves nothing before an initrd is marked `pins_deployment`.
- **Which kernel modules were loaded after boot.** IMA records each module file in PCR 10; 0.1.8's verifier does not judge
  those entries. Since 0.1.9, K-12 compares them with the modules the release published (`data/reference/kernel-modules.json`);
  it is shown, not counted (D-133, E-374, UNIT on VIRTUAL vectors). A release can withdraw one of its modules with a known
  flaw; K-12 then names it, with the reason, where a start read it (D-134, E-376; one is withdrawn, `tls.ko` of kernel 7.3.6, D-220). A module loaded
  from memory (`init_module`) is recorded only with `ima_policy=critical_data`, which the protected entry of 0.1.9 carries since
  E-375; a lab VM has started with it once (VIRTUAL: K-12 passed, also after such a load), a PC has not. With it the IMA list also names each device-mapper mapping (for example an encrypted volume) by name and UUID (threat model §4.7).
- **The IOMMU's actual state, and kernel build options** (§6, findings 10 and 11).
- **Runtime enforcement.** A root user who masks a TGOS unit in `/etc` and then changes the attester can report that all
  is well.
- **Which machine is playing.** A quote relayed from another genuine, compliant machine verifies. For the version after
  0.1.10 TGOS has an offer for this, with an example of both sides ([one-pc-one-player.md](one-pc-one-player.md), E-680
  and E-681, UNIT and VIRTUAL, used by no game): the proof is tied to the player's own TLS connection, account and question. It refuses
  the answer of a PC whose player only visits another server, ends the game at the next question when a helping PC has left
  (up to seven minutes later with the numbers it starts with), and lets one PC carry one account at a time. A PC still
  passes if its administrator, or a program with administrator rights on it, helps one other player during the whole match.

## 6. Findings that may matter to any Linux attestation verifier

These come from repeated internal reviews of TGOS's own verifier, which tried to get a `met` verdict for a boot that
did not deserve it. Where an item describes an attack, we reproduced it unless the item says otherwise. Some attacks
ran on a lab VM. The others gave the real verifier code a genuine lab boot that we re-measured with the change. What
TGOS still accepts is in §5.1. The details are in [DEVELOPMENT.md](../DEVELOPMENT.md) (E-018 to E-044). They are about
**verifier design**. We do not know how Epic's verifier works, and we do not suggest that it has these flaws.

### 6.1 Event log and boot path

1. **Post-boot PCR extension.** Root can extend PCR 8 or 14 after boot and append a matching event. The log still
   replays to the quote. Reading the *last* `kernel_cmdline:` event therefore accepts a forged protected command line
   on an unprotected boot ([live demonstration](../evidence/fixes/append-attack-live.txt)). Fixes: take the first
   occurrence, treat duplicates as failures, and seal PCR 0-9 with IMA's `boot_aggregate`.
2. **Empty PCR 8, and a seal that can be missing.** UKI and systemd-boot paths measure no GRUB command line, so root can
   append a complete, self-consistent GRUB `linux` + `kernel_cmdline` pair. The IMA seal rejects it, but only if IMA
   extended PCR 10 at boot. `initcall_blacklist=security_initcall_late` (Linux 7.3) or `=init_ima` (older kernels)
   prevents that, and root can then fabricate a matching IMA list. The boot path therefore needs an anchor that does not
   depend on IMA. TGOS uses the order of the digests in PCR 4: a listed shim, optionally a listed MokManager, a listed
   GRUB build, then exactly one kernel.
3. **A GRUB's signer does not say what it measures.** Fedora 45 also signs `grubx64-cc.efi` (package
   `grub2-efi-x64-cc`), which measures no commands and no command line into PCR 8. The GRUB must be identified by its
   Authenticode digest, not by its signer. The price is upkeep: a genuine new GRUB build fails until it is listed.
4. **Labels are not measured.** GRUB's `grub_cmd:` / `kernel_cmdline:` prefixes, event types and PCR 14 variable names
   are outside the digests. A verifier must derive facts from digest-bound bodies and their position.
5. **Non-enforcing firmware.** Some firmware measures `SecureBoot=1` while executing unsigned images ("Always Execute"
   policies). TGOS requires that the first PCR 4 application is a listed shim (Authenticode SHA-256) and that a
   well-known `db` authority is logged in PCR 7 before shim's own `SbatLevel` event. This closes the unsigned
   pre-loader case. Tested with constructed logs, not with such firmware.
6. **Authorities with other roles.** The Microsoft Option ROM UEFI CA 2023 can appear in PCR 7 on untouched systems.
   AlmaLinux's shim mirrors its built-in `vendor_db` into `MokListRT`. Neither should fail a genuine boot, and neither
   should count as a boot authority.
7. **User MOKs.** A user-enrolled MOK can load modules even under `lockdown=integrity` (`.machine` keyring). Only an
   attested MOK list (PCR 14 + raw `MokListRT`) detects it. TGOS detects this; it does not prevent it.

### 6.2 The kernel command line

8. **Read each parameter with its own parser.** Finding the required tokens is not enough. A line can contain every
   one of them and still switch the protection off:
   - **Quoting and the end of the line.** The kernel's `next_arg()` has no escape character, so a shell tokenizer
     reads a different line. A bare `--` ends the kernel's normal parsing, but not the x86 early parser's. Programs
     in user space read `/proc/cmdline` themselves with their own rules: systemd also quotes with `'`, and kmod and dracut
     read module options and words after `--` (0.1.8 judges these readings too: [D-040](decisions.md#d-040); ports from
     memory, THEORETICAL).
   - **Prefixes.** `iommu=`, `intel_iommu=` and `amd_iommu=` elements are matched by prefix: `iommu=pt,` is
     passthrough and `intel_iommu=offline` is off.
   - **Repetition.** Neither "first wins" nor "last wins" is right. `lockdown=` can only be raised. In
     `rodata=off rodata=x` the kernel rejects the second value and keeps the first. Inside one value,
     `efi=no_disable_early_pci_dma,disable_early_pci_dma` leaves early DMA open. TGOS judges every occurrence.
   - **Names.** `-` equals `_` in parameter names, but not in `sysctl.` names.
   - **Kernel version.** `true`/`false` are booleans only since Linux 5.19 and `enabled`/`disabled` since 6.16. Older
     kernels ignore them and keep the build default.
   - **Parameters from elsewhere.** A measured `bootconfig` imports parameters from the unverified initrd.
   - **Effects on other parameters.** `initcall_blacklist=kexec_core_sysctl_init` leaves a measured
     `sysctl.kernel.kexec_load_disabled=1` without effect, because the sysctl never exists.
   - **Words for PID 1.** The kernel hands words it does not know to init. On a Fedora 45 lab VM, `container=x` on the
     protected entry ended in a root shell without a password.
9. **The parameter tables are not the whole list, and reading is not enough.**
   - **Early words.** The x86 early code, the decompressor and the EFI stub look words up outside the `__setup` and
     `kernel_param` tables. We had reviewed the tables and missed `microcode.amd_sha_check=off`. It switches off the
     kernel's SHA-256 list for AMD microcode, which the kernel takes from the unverified initrd. On Zen 1 to Zen 5
     CPUs without the firmware fix, the CPU's own signature check is broken too (EntrySign: CVE-2024-56161 and
     CVE-2024-36347). `dis_ucode_ldr`, which stops microcode updates, is another such word. We now read these words
     from the kernel's machine code
     ([list](../tests/fixtures/kernel/early-words-7.3.5-ogc3.1.fc45.x86_64.tsv), kernel 7.3.5 of 0.1.7; 0.1.8's kernel 7.3.6 has its own, E-071). We confirmed the verdict, not the
     microcode load: the lab has no AMD CPU.
   - **Values that name a physical memory address.** `earlyprintk=mmio32,<address>`, `earlycon=uart8250,<address>` and
     its `console=` form, `trace_instance=<name>@<address>:<size>` and `video=efifb:base:<address>` tell the kernel to
     map that address and write to it. `lockdown=integrity` does not check the address, so root can aim log or trace
     output at kernel memory. We booted the `earlyprintk=` and `trace_instance=` forms: the kernel accepted the
     address with lockdown on ([log](../evidence/fixes/round4c/lead/words_boot.txt)). We wrote no exploit, and the
     other forms are known from the source. The spelling matters here too. After a UART name in `earlycon=`, a bare
     `0x…` is a memory address, not an I/O port, and `earlyprintk=` finds `mmio32` at any byte of its value
     (`xmmio32,0x…` works).
   - **Booting every parameter.** We booted the TGOS kernel once per word, with several values for every name in its
     parameter tables: 4,471 words, on an emulated VT-d and again on an emulated AMD-Vi
     ([Intel](../evidence/fixes/round4c/lead/param_sweep-intel.txt),
     [AMD](../evidence/fixes/round4c/lead/param_sweep-amd.txt)). 101 words changed a state we watch. TGOS rejects 73
     of them; 28 are accepted, each for a stated reason
     ([list](../tests/fixtures/kernel/param-effects-7.3.5-ogc3.1.fc45.x86_64.tsv), kernel 7.3.5 of 0.1.7; 0.1.8's kernel 7.3.6 has its own sweep, E-071, VIRTUAL). 44 more kept the kernel from
     starting, so the sweep says nothing about them. It found one loss that the source reviews had missed:
     `nolapic`. Without the local APIC the IOMMU driver gets no interrupt and gives up, although the line still says
     `intel_iommu=on`. That sweep compared each word with a protected line typed in by hand, not with TGOS's real one
     (for example IPE was off, and `efi=disable_early_pci_dma` was missing). We ran it again on the real line, with
     4,509 words for each IOMMU type, and found no new gap in the verdict. The new accepted words touch only TGOS's own
     hardening (Yama, SELinux, Landlock, IPE and TGOS's sysctls), which the verdict reports but does not count
     ([record](../evidence/fixes/sweep-real-line/README.md), E-058).
   - **Limits.** Both sweeps test one word at a time, without EFI and without a TPM, on virtual hardware. They cover
     only the values we tried and the protections the test could observe, and not the parameters of loadable modules.
     K-6 therefore remains a reject list for one reviewed kernel and one user space. It has to be rebuilt when either
     changes.

### 6.3 What measurements cannot show

10. **IOMMU evidence is a request.**
    - No TPM measurement records that DMA remapping is active. The command line proves what the kernel was asked to
      do. IOMMU groups, domain types and the presence of a DMAR or IVRS table are reported by the attester.
    - Since 0.1.9 TGOS's initrd measures the IOMMUs, each IOMMU group's type and the PCI devices
      without a group into PCR 11, after the check that no process holds `CAP_SYS_RAWIO`, and K-13 shows them, not
      counted (D-180, E-377, UNIT). It says nothing about a device that appears later. Lab VMs have measured it (VIRTUAL), a PC has not.
      For the version after 0.1.10 IO-1 takes that state as proof, for the devices that were there (D-219, E-476, UNIT).
    - Firmware that follows Microsoft's Kernel DMA Protection requirement logs `DMA Protection Disabled` in PCR 7, and
      TGOS fails IO-1 on it. The TCG profile (PFP 1.06) defines no such event, so its absence proves nothing.
    - The same line can cancel the request: `acpi=off`, `nolapic` or `initcall_blacklist=pci_iommu_init`.
    - Interrupt remapping is a separate protection. `nointremap` disables it, and so do `noapic`, `nosmp` and
      `maxcpus=0` on VT-d, while DMA is still translated.
    - Root can switch an unbound device's IOMMU group to `identity` at runtime through
      `/sys/kernel/iommu_groups/*/type`; no lockdown check applies. TGOS blocks this in a running protected boot by
      dropping `CAP_SYS_RAWIO` from PID 1's bounding set. That step is not measured, so an anti-cheat BPF LSM should
      watch the write, or upstream should gate it.
    - An identity domain is not always tampering. Up to Linux 7.3 the AMD driver identity-maps an APU's integrated GPU
      unless `amd_iommu=force_isolation` is set; from 7.4 on it does so whatever that option says. Active memory
      encryption prevents both. We know this from the source (7.3.5 and 7.4-rc6), not from AMD hardware.
11. **Kernel build options are not measured.** `lsm=…,bpf` proves that the BPF LSM was requested. A kernel built without
    `CONFIG_BPF_LSM` skips the name silently. Only reference digests per kernel build would prove it.
12. **Handheld identity and CPU vendor are attester-reported.** The SMBIOS chassis type is not TPM-bound, so it cannot
    safely grant the IOMMU exemption on its own. For the same reason TGOS requires `intel_iommu=on` remotely whatever
    CPU vendor is reported.

### 6.4 Operation and compatibility

13. **The evidence is attacker-controlled input.** The kernel keeps 2,047 bytes of command line, but an uploaded log can
    claim megabytes. Before we bounded what is read, a crafted line kept one appraisal busy for 112 s, and another
    exhausted a 2 GiB memory limit. A client needs no genuine TPM to send one.
14. **Two compatibility constraints:**
    - `ptrace_scope=2` breaks Wine's cross-process memory APIs, so TGOS uses 1 (tested:
      [performance.md](performance.md) F1). 1 holds neither root nor, for a game in a container, the player's other programs
      ([KI-385](known-issues.md)). For the version after 0.1.10 a BPF LSM guard from the measured initrd applies the same rule to both, and lets a
      root service with the name `easyanticheat_eos.service` through ([D-345](decisions.md#d-345), [D-346](decisions.md#d-346), VIRTUAL). `met` alone does not say that it is in; the fact `memory_guard` of K-13 does.
    - `lockdown=confidentiality` removes `bpf_probe_read_kernel`, which libbpf CO-RE programs use, so integrity is the
      right level (from the kernel source). The check in Epic's own launcher does not accept `confidentiality` either
      ([record](../evidence/M7/eac/launcher-check/README.md), E-068).

## 7. Requests to Epic

1. **Key recognition for derived images.** TGOS reuses Universal Blue's signed kernel and modules unchanged.
   Does the Universal Blue entry cover Bazzite-derived images, or does Epic identify distributions by more than
   keys?
2. **Self-test.** A published evidence profile, or a conformance test, would let maintainers catch regressions
   before players do. Useful contents: PCR selection, banks, accepted event types, how the protected command line
   is located, EK roots and AK policy, and SBAT/dbx minimums. The readiness check in Epic's launcher already names what
   is missing on a PC; in our lab it agreed with TGOS's check in 17 of 19 setups (E-068,
   [record](../evidence/M7/eac/launcher-check/README.md)). The other two are questions. With a Machine Owner Key enrolled that is on
   nobody's list, the launcher finds nothing missing, although the FAQ asks for well-known keys only; and a TPM with SHA-1 registers
   only passes too. Are these judged later, by the service or on the server?
3. **System service requirements.** In our lab the EAC service (0.1.7) installed on TGOS 0.1.0 through its
   systemd-sysext path. Started by hand in Protected Gaming Mode, it ran as root (`unconfined_service_t`) without
   `CAP_SYS_RAWIO`, which TGOS removes in protected mode (E-031). On the physical PC of §9, Fortnite's own setup installed
   the service, and in 8 matches in Protected Gaming Mode it logged no error (E-122). Does the service need
   `CAP_SYS_RAWIO`, or any other capability, path or policy, while a game runs?
   TGOS will not weaken protected mode silently. If the service needs something, we want to know and say so.
4. **IOMMU and handhelds.** How does EAC v2 decide that a device is a handheld, and is that decision bound to
   measurements? Does it accept an identity-mapped integrated GPU on an AMD APU, as the Linux 7.4 driver sets it up?
5. **Command line and revocation.** Beyond the required parameters, which additional ones make EAC v2 refuse a boot?
   How would Epic react to a compromised well-known key, or to a vulnerable signed kernel? Is there a minimum SBAT
   level or a kernel deny-list?
6. **Virtual machines.** TGOS labels virtual TPMs and VMs honestly (`met_on_virtual_tpm`, VIRT-1). Epic's
   documentation says that the client part does not support virtual machines. We do not ask otherwise.

## 8. Other vendors

| Vendor | Linux situation ([requirements-matrix.md](requirements-matrix.md) §B) | What TGOS offers | What only the vendor can do |
|---|---|---|---|
| BattlEye | Runs under Proton for titles whose developer requested the per-title configuration; no platform requirements published | Proton works in protected mode on the 0.1.7 image: Direct3D 9-12 test programs pass under GE-Proton in Valve's Steam Linux Runtime container, with software rendering in a VM ([log](../evidence/M7/proton-tgos-0.1.7/protected.txt); the method is in [performance.md](performance.md) §5). The Steam client was started only up to its sign-in window (0.1.4, E-051). BattlEye's runtime and games were not run | per-title opt-in; any attestation requirement |
| Valve (Steam Deck / Steam Machine) | Epic excludes the Deck (no Secure Boot keys enrolled) | nothing on Valve hardware; TGOS's handheld variants are not a protected target (D-006) | firmware Secure Boot support and a signed SteamOS |
| Activision RICOCHET, Riot Vanguard, FACEIT, EA Javelin | Windows kernel drivers; Windows-specific attestation (TPM, Secure Boot, VBS/HVCI) | the same measured-boot and TPM evidence as above | a Linux client and a Linux-aware verifier. TGOS cannot supply hypervisor-enforced kernel integrity (no VBS/HVCI equivalent on bare-metal Linux) and will not pretend to |

## 9. Validation status and limits

- **Virtual, except the first start of one physical PC.** Every other boot result above comes from QEMU/KVM, and every other
  attestation from OVMF + swtpm (the parameter sweeps and the single-word boots of finding 9 ran without EFI and without
  a TPM). On 2026-12-10 TGOS 0.1.7 was installed by a person, by hand, at the second try (E-062, E-063), next to Windows
  on a PC with a Gigabyte Z890 board, Intel PTT and Secure Boot on, and started. In that start `sudo tgos status` said
  `met` (all 14 counted checks pass), and so did the attestation of §5
  ([record](../evidence/physical/first-start-2026-12-10.md), E-064). The limits of this result:
  - The verifier ran on the same PC. No separate machine has judged it.
  - The status check that TGOS runs during the start said `not_met`: PM-2 failed, because the boot splash had not ended
    yet; the other 13 counted checks passed. This race is a fault of 0.1.7, repaired in 0.1.8 (shown in a virtual
    machine, VIRTUAL, and since then on the development PC with 0.1.8, 0.1.9 and 0.1.10, PHYSICAL, E-280, E-492, E-497, [record](../evidence/fixes/real-pc/status/README.md)). Repeated
    after the login, the same check passed.
  - Attacks on the attestation that need no restart were repeated there with the real TPM: another TPM's keys, old, late and
    changed evidence, hidden keys, a forged result. Each was refused, by the TPM or by the verifier
    ([record](../evidence/physical/security-2026-12-11.md), E-067).
  - Not tested on a physical PC: a later start checked after the login, General mode, the negative tests that need a restart, the kernel's refusal of
    foreign modules, other firmware (threat-model R13), an AMD fTPM and a discrete TPM.
    [physical-validation.md](physical-validation.md) is the protocol.
- **No NVIDIA card and no AMD CPU.** The NVIDIA-open image boots protected and the kernel accepts the driver's Universal
  Blue signature, but the lab has no GPU ([log](../evidence/M5/0.1.7/nvidia-open.txt)). The only real graphics card that
  has drawn the TGOS desktop is the Radeon RX 9070 XT of the PC above (E-064).
- **One title played end to end.** Since 2026-12-15 Fortnite is `fully_verified`: on the PC above, with 0.1.7 in Protected
  Gaming Mode, it ran 8 online matches on 2026-12-13 and 14, each in its own EAC session, with no violation and no kick;
  two were played from joining to the match's end (E-122, [record](../evidence/physical/fortnite-2026-12-13-and-14.md)).
  TGOS's own verdict at match time was not recorded (at both starts the start-time check said `not_met`; the saved result
  of 2026-12-14 shows PM-2 as the only failure, KI-01), and Epic's verdict on a TGOS machine has never been observed in a
  record. Before that, on the same PC in
  Protected Gaming Mode ([record](../evidence/physical/games-2026-12-11.md), E-065):
  - Epic's launcher 0.133.0 for Linux, for 75 seconds, without an account and without installing anything. Its own check says
    "EAC readiness checked: 0 failing". In lab VMs the same launcher named what was missing wherever something that it looks at
    was missing ([record](../evidence/M7/eac/launcher-check/README.md), E-068).
  - EAC through Proton, the older way, in a free game (Goose Goose Duck): loaded, joined an online room for seconds, no violation.
  - BattlEye in the native client of Unturned, against a server of our own: connected for almost 15 minutes, no kick.
- **Honest boots can fail.** A GRUB build that is not listed yet fails MB-2 and K-1. So can one boot after the firmware
  lost its boot entries, when shim's fallback program recreates them (from the source, not tested). Troubleshooting or
  performance parameters such as `mitigations=off`, `memmap=` or `iommu=pt` fail on purpose, and `tgos status` names
  the word to remove. Since 0.1.9, K-10 also fails on purpose for an initramfs built on the PC, or a `root=` that is not
  `UUID=` or `LABEL=`.
- **Updates.** A real update from GitHub's registry, from 0.1.5 to 0.1.6, passed in a lab VM. Then an installed 0.1.6
  found 0.1.7 by itself with its daily update service, and on 0.1.7 the helper loaded the NVIDIA image from GitHub,
  also in a lab VM (§2). Not shown yet: a version taken back on GitHub, an NVIDIA card,
  and a change of version on a physical PC (§2). These limits stay ([threat-model.md](threat-model.md) §4.6 and R8):
  - Up to 0.1.10 an older signed version is accepted. The version after it, unreleased, removes one that an update brings ([D-304](decisions.md#d-304)); newer versions can still be withheld.
  - The first two update keys count as possibly copied, and the main one is a secret of the GitHub repository, where
    the signing job uses it. New keys, kept off every PC, were made on 2026-12-29 for the version after 0.1.10 ([D-360](decisions.md#d-360),
    [D-363](decisions.md#d-363)). GitHub's protections
    for the public repository are on since 2026-12-11 ([state](../evidence/M4/0.1.7/github-protections-2026-12-11.txt)): secret
    scanning and push protection, private vulnerability reporting, and rules for `main` and the version tags. Any workflow
    that someone with push rights adds could still read the main key (DEVELOPMENT.md section 6).
  - There is no fixed schedule. Bazzite's security fixes reach TGOS only when the project publishes a version, and
    Bazzite's stable is already at 45.20261207 with kernel 7.3.6 (DEVELOPMENT.md section 5a).
  - The first change from 0.1.5 to the published address is protected by HTTPS only, because 0.1.5 does not know the
    key.
  - Only a failed start-up health check, or a kernel that GRUB cannot start after an update, triggers the automatic way
    back; after a kernel that GRUB cannot start, the daily update loads the same version again. A new version whose first
    start hangs, and a black screen on a running system, do not trigger it (KI-10). Since 0.1.9 a first start that hangs is
    counted too (E-224, D-112, UNIT; seen in a lab VM, E-204, VIRTUAL), and so are any version's later starts that stop
    before that check (D-135, UNIT; seen in a lab VM, E-273 and again with D-176, VIRTUAL; [UNTESTED] on a PC).
  - When the project gives all PCs an older version back, a PC with local rpm-ostree changes gets it only within the
    same Bazzite base, and a PC that has already loaded the bad version starts it once.
  - The helper `ujust tgos-updates` had known issues in 0.1.6, found by the project's own fourth and fifth reviews of
    the update path ([record](../evidence/fixes/updates/review-0.1.6.md)). The installation of 0.1.6 by hand found three
    wrong or unclear texts on the screen (E-055). 0.1.7 fixes the faults of the helper and two of the texts: the
    terminal greeting no longer names Bazzite's image, and a switch that fails ends with a plain sentence (same record,
    E-057). Its release build tests the helper against the real bootc, ostree and rpm-ostree daemon, in containers with
    test images: 241 facts in 28 scenarios ([log](../evidence/M4/0.1.7/helper.txt)). For a PC that still runs 0.1.6,
    until it has loaded 0.1.7, [install-and-recovery.md](install-and-recovery.md#8-how-updates-were-tested-and-issues-of-old-versions) §8 gives the way out. Not
    fixed: Bazzite's updater app still calls the image "bazzite:stable", which belongs to the open item about Fedora's
    and Bazzite's names and logos, and it shows the date of the Bazzite base as the last update. That date is kept on
    purpose: the image's own date stays that of its base.
  - The installer ISO of 0.1.8 is published as a release on GitHub, in three parts, since 2026-12-16 ([D-100](decisions.md#d-100)); the update images go to the registry.
- **Open risks** are listed in [threat-model.md](threat-model.md) §5.

## 10. Reproducing our results

- Source, build scripts and tests: this repository (README.md).
- The lab is a container with Fedora 45 and needs Linux with `/dev/kvm` and podman; first steps are in [build-and-test.md](build-and-test.md#quick-start). The
  scripts replace older evidence files, so work on a copy.
- Image build: `lab/image-build.sh`. The base is pinned by digest and downloaded first if it is missing; the build itself
  has no network. A second build of the 0.1.7 desktop image, from the same files with other file times,
  gave the same image ID ([evidence](../evidence/M4/0.1.7/desktop/reproducibility.txt)). The ID depends on the build
  id: the release build passes `--build-id release`, and without it the script uses `dev-` and the date. Outside the
  lab the build has been repeated only on GitHub's machines: its trial build of the commit of the lab's release run
  (5e17e86, run 48471839540) and its build for the tag `v0.1.6` (run 48484054212) gave both images the digests that the
  lab recorded ([release/tested-images.json](../release/tested-images.json),
  [lines from GitHub's job logs](../evidence/M4/0.1.6/github-publish.txt), E-054, E-055). For 0.1.7 both of its runs
  for the tag `v0.1.7` (48595610499 and 48599177880) did the same
  ([lines from GitHub's job logs](../evidence/M4/0.1.7/github-publish.txt), E-059). Nobody outside the project
  has repeated it.
- Whole release: `lab/release-all.sh` (build, release test, ISOs, installation, Proton, then the digests that GitHub may
  sign; lab VMs, lab registry, lab signing key). It starts from a VM with the previous version;
  [build-and-test.md](build-and-test.md#a-release) says how to make one.
- Installer and disk images: `lab/image-iso.sh`. The ISOs are not bit-reproducible.
- Verifier and test vectors: `tests/` (`PYTHONPATH=src python3 -m pytest tests/ bench/tests/`; 1,717 pass and 1 is skipped
  at the release build of 0.1.7, [output](../evidence/M4/0.1.7/unit-tests.txt)). They include real vTPM quotes and event
  logs.
- Security suite: `lab/suite/run-suite.sh --target tgos-bootc --vm <vm> --out <folder> --revert-to <snapshot>`, as root in the
  lab, with the verifier running (`lab/verifier-start.sh`). It restarts and changes the VM, so take the snapshot first
  (`lab/vm-snapshot.sh`, VM stopped). Without `--out` it overwrites the results in `evidence/M6`.
- Parameter sweeps: [param_sweep.py](../evidence/fixes/round4c/lead/param_sweep.py) (E-044) and its copy on the real
  protected line, [param_sweep.py](../evidence/fixes/sweep-real-line/param_sweep.py) (E-058). Each needs the unpacked
  TGOS kernel at the path named in the script.
